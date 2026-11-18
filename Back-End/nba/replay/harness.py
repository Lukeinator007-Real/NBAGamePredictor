"""The run: sample, reconstruct, score, compare, attribute, report.

`run_replay` is the whole harness as one call, returning the report dict that
`python -m nba.replay` writes to JSON. It is a function rather than only a CLI
so a test, a build step or a future `/api/health` field can ask the same
question without shelling out.

WHAT A RUN PROVES, AND WHAT IT DOES NOT

It proves that the probability the SERVER would have produced for a sample of
historical games, from a state reconstructed with nothing from after the day
before tipoff, differs from the training replay's probability for those same
games by the reported amount, with the reported sampling error, and that the
difference is carried mostly by the named feature.

It does not prove the model is good, and the gap is not a model metric. A gap of
zero means the two paths agree, which is the invariant this project wants; it
says nothing about whether either path predicts basketball well. The two levels
are reported next to the gap so the two questions stay separate.
"""
from __future__ import annotations

import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .. import bundle_format, config, paths
from ..features.spec import default_spec
from ..features.state_store import (SCHEDULE_KNOWN_KEY, VINTAGE_KEY,
                                    verify_bundled_feature_spec)
from . import compare, defects, reconstruct, sampling
from .leakguard import LeakGuardError, prove_no_future_dependence
from .reconstruct import (CUTOFF_RULE, ReplayUnavailable, cutoff_for,
                          replay_serving_vector, snapshot_fingerprint)

#: The report's own format, so a consumer can refuse a shape it does not know.
SCHEMA = "nba-serve-replay-report"
SCHEMA_VERSION = 1

#: Default sample size. Chosen so a run is tens of seconds rather than tens of
#: minutes: the cost per game is dominated by one league wide Elo pass plus one
#: rotation rollup for each of the two sides. Raise it when a number is going to
#: be quoted; the sampling error is reported either way.
DEFAULT_SAMPLE = 120

#: Default seasons. The holdout is what `metrics.json` describes, so a gap
#: measured over the same games can be read against the published log loss.
DEFAULT_SEASONS = tuple(config.HOLDOUT_SEASONS)

#: How many of the sampled games get the full leak proof. The proof mutilates
#: the whole source history and reruns the reconstruction, so it is the most
#: expensive thing here per game; three games spread across the sample is
#: enough to show the pipeline does not read forward, and every game gets the
#: static assertion regardless.
DEFAULT_LEAK_GAMES = 3

#: The file name a run writes under `Back-End/reports`, which is gitignored.
REPORT_STEM = "serve_replay"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _team_label(state_dict) -> str:
    city = str(state_dict.get("team_city") or "").strip()
    name = str(state_dict.get("team_name") or "").strip()
    return (city + " " + name).strip() or str(state_dict.get("team_id"))


def _skipped(reason: str, **extra) -> dict:
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "generated_utc": _utc_now(),
        "status": "skipped",
        "reason": reason,
        "cutoff_rule": CUTOFF_RULE,
        **extra,
    }


def _bundle_block(bundle_dir, card) -> dict:
    return {
        "dir": str(bundle_dir),
        "build_id": card.build_id,
        "model_name": card.model_name,
        "created_utc": card.created_utc,
        "feature_names": list(card.feature_names),
        "has_calibrator": bool(card.has_calibrator),
        "format": bundle_format.FORMAT,
        "format_version": bundle_format.FORMAT_VERSION,
        "checksum_verified": True,
        "note": (
            "the served probability comes from "
            "bundle_format.read_model_card(dir).predict_proba(X), which is the "
            "calibrated number the API returns and needs no scikit-learn object"),
    }


def _leak_proof(frames, games, trials: int, seed: int) -> dict:
    """Run the empirical proof on a spread of the sampled games."""
    per_game = []
    for row in games:
        as_of = cutoff_for(row["dt"])
        sides = (int(row["h_teamId"]), int(row["a_teamId"]))

        def rebuild(fr, _as_of=as_of, _sides=sides):
            return snapshot_fingerprint(
                reconstruct.reconstruct_snapshot(fr, _as_of, _sides))

        proof = prove_no_future_dependence(rebuild, frames, as_of,
                                           trials=trials, seed=seed)
        proof["game_id"] = str(row["gameId"])
        proof["as_of"] = str(as_of.date())
        per_game.append(proof)
    return {
        "static_assertions": [
            "every frame handed to serving_state_from_frames is checked by "
            "leakguard.assert_strictly_prior to hold no row at or after the "
            "cutoff, and the check names the offending rows rather than "
            "counting them",
            "the game frame handed to elo.compute_elo is checked the same way, "
            "so the ratings dict the state builder receives is the output of a "
            "pass over pre cutoff games only; data/interim/elo_state.json, "
            "which holds end of history ratings, is never read",
            "serving_state_from_frames, team_form.compute_form, "
            "rotation._team_season_rollup and state_store.next_game_elo open no "
            "file and read no module global other than nba.config constants, so "
            "their output is a function of the arguments above",
            "restricting the spine and the player index to the two sides is "
            "asserted equivalent per game: each side's basis season and the "
            "builder's latest_season must match what the whole league's spine "
            "gives, and a game that fails is skipped with a reason",
        ],
        "empirical_proof": per_game,
        "proved": bool(per_game) and all(p["proved"] for p in per_game),
        "games_proved": len(per_game),
        "note": (
            "the static assertions say the code cuts correctly; the empirical "
            "proof measures that it did, by mutilating every post cutoff row in "
            "the source frames and requiring the reconstructed bundle payload "
            "to come back byte identical"),
    }


def run_replay(bundle=None, interim=None, seasons=DEFAULT_SEASONS,
               date_from=None, date_to=None, n: int = DEFAULT_SAMPLE,
               seed: int = 7, min_games: int = sampling.DEFAULT_MIN_GAMES_PLAYED,
               regular_only: bool = True, leak_games: int = DEFAULT_LEAK_GAMES,
               leak_trials: int = 1, worst: int = 10, spec=None,
               progress=None, plant=None) -> dict:
    """Run the harness and return the report dict. Never writes a file.

    Args:
        bundle: a build id, a bundle directory, or None for `artifacts/CURRENT`.
        interim: a directory holding the interim pickles, or None for
            `nba.paths.INTERIM`. Read only; see `reconstruct.redirect_interim`.
        seasons: which seasons to sample, or None with `date_from` / `date_to`.
        n, seed: the sample size and the draw's seed.
        min_games: the minimum games played by both sides before tipoff.
        regular_only: restrict to regular season games, matching the protocol.
        leak_games, leak_trials: the size of the empirical leak proof.
        worst: how many worst offenders to list.
        spec: the live feature spec, defaulted from `nba.features.spec`.
        progress: an optional callable taking `(done, total)`.
        plant: the name of a defect in `nba.replay.defects` to reinject for
            this run, which is how a reader checks the harness is still
            sensitive. The report records it.

    A missing input returns a report with `status: "skipped"` and a reason
    rather than raising, so a build step can run this unconditionally. A
    detected leak raises `LeakGuardError`, because a leak invalidates every
    number the run would print.
    """
    with defects.plant(plant):
        report = _run_replay(
            bundle=bundle, interim=interim, seasons=seasons,
            date_from=date_from, date_to=date_to, n=n, seed=seed,
            min_games=min_games, regular_only=regular_only,
            leak_games=leak_games, leak_trials=leak_trials, worst=worst,
            spec=spec, progress=progress)
    if plant is not None:
        report["planted_defect"] = defects.describe(plant)
        if report.get("status") == "ok":
            report["status"] = "ok_with_planted_defect"
    return report


def _run_replay(bundle, interim, seasons, date_from, date_to, n, seed,
                min_games, regular_only, leak_games, leak_trials, worst, spec,
                progress) -> dict:
    """The run itself. See `run_replay`, which wraps it in the defect injector."""
    started = time.time()
    spec = default_spec() if spec is None else spec

    # --- the bundle -------------------------------------------------------
    try:
        bundle_dir = bundle_format.resolve_bundle_dir(bundle)
        card = bundle_format.read_model_card(bundle_dir)
    except bundle_format.BundleFormatError as exc:
        return _skipped(f"no readable text bundle to score with: {exc}")
    try:
        verify_bundled_feature_spec(bundle_dir, spec)
    except ValueError as exc:
        return _skipped(f"the bundle's feature spec does not match the live "
                        f"spec, so a replay would compare two different "
                        f"models: {exc}")
    if list(card.feature_names) != list(spec.names):
        return _skipped(
            f"the model card names {list(card.feature_names)} but the live spec "
            f"declares {list(spec.names)}")

    bundle_block = _bundle_block(bundle_dir, card)

    # --- the source frames ------------------------------------------------
    try:
        frames = reconstruct.load_frames(interim)
    except ReplayUnavailable as exc:
        return _skipped(str(exc), bundle=bundle_block)

    # --- the sample -------------------------------------------------------
    candidates, excluded = sampling.eligible_games(
        frames.spine, seasons=seasons, date_from=date_from, date_to=date_to,
        min_games_played=min_games, regular_only=regular_only)
    if candidates.empty:
        return _skipped(
            "no eligible games in the requested window, so there is nothing to "
            "replay", bundle=bundle_block,
            sample={"eligible": 0, "excluded": excluded})
    drawn, strata = sampling.stratified_sample(candidates, n, seed=seed)
    rows = drawn.to_dict("records")

    sample_block = {
        "fingerprint": sampling.sample_fingerprint(drawn.gameId, seed),
        "seed": int(seed),
        "requested": int(n),
        "eligible_population": int(len(candidates)),
        "drawn": int(len(drawn)),
        "seasons": sorted({int(s) for s in drawn.season_start}),
        "date_range": [str(pd.Timestamp(drawn.dt.min()).date()),
                       str(pd.Timestamp(drawn.dt.max()).date())],
        "min_games_played": int(min_games),
        "regular_season_only": bool(regular_only),
        "strata_key": "season and calendar month, allocated proportionally",
        "strata": strata,
        "excluded_from_population": excluded,
        "exclusion_reasons": {k: v for k, v in sampling.EXCLUSION_REASONS.items()
                              if excluded.get(k)},
        "comparability": (
            "two reports may be compared directly only when the fingerprint "
            "matches; a gap that moved between two different samples has not "
            "been shown to have moved at all"),
    }

    # --- the training replay ---------------------------------------------
    try:
        train_frame, X_train, keep = reconstruct.training_vectors(
            drawn.gameId, spec=spec, interim=interim)
    except ReplayUnavailable as exc:
        return _skipped(str(exc), bundle=bundle_block, sample=sample_block)

    by_game = {str(g): i for i, g in enumerate(train_frame.gameId.astype(str))}
    p_train_all = np.full(len(train_frame), float("nan"))
    if len(train_frame):
        finite_rows = np.isfinite(X_train).all(axis=1) & keep
        if finite_rows.any():
            p_train_all[finite_rows] = card.predict_proba(X_train[finite_rows])

    # --- the serving replay, game by game --------------------------------
    records = []
    terms_per_game = []
    dx_per_game = []
    skipped = {}
    total = len(rows)

    def _skip(reason):
        skipped[reason] = skipped.get(reason, 0) + 1

    for i, row in enumerate(rows):
        gid = str(row["gameId"])
        if progress is not None:
            progress(i, total)
        ti = by_game.get(gid)
        if ti is None:
            _skip("the training replay has no row for this game")
            continue
        if not bool(keep[ti]):
            _skip("the training replay dropped this row for an unavailable "
                  "required feature")
            continue
        if not math.isfinite(p_train_all[ti]):
            _skip("the training replay produced a non-finite probability")
            continue

        y_train = train_frame.h_win.iloc[ti]
        if pd.isna(y_train) or int(y_train) != int(row["h_win"]):
            # The identity join: the row scored must carry the outcome of the
            # game drawn. A mismatch is a bug, not a datum.
            raise ValueError(
                f"game {gid}: the training frame's outcome {y_train!r} does not "
                f"match the sampled game's {row['h_win']!r}, so the two paths "
                f"are not being compared on the same game")

        try:
            x_serve, snapshot, served, home, away = replay_serving_vector(
                frames, row["dt"], int(row["h_teamId"]), int(row["a_teamId"]),
                spec=spec, build_id=card.build_id)
        except ReplayUnavailable as exc:
            _skip(f"the serving state could not be reconstructed: {exc}")
            continue
        except bundle_format.BundleFormatError as exc:
            _skip(f"the reconstructed state is not a valid bundle document: {exc}")
            continue

        if not np.isfinite(x_serve).all():
            bad = [n for n, v in zip(spec.names, x_serve) if not math.isfinite(v)]
            _skip("the serving vector is not finite for " + ", ".join(bad))
            continue

        p_serve = float(card.predict_proba(x_serve)[0])
        p_train = float(p_train_all[ti])
        y = int(row["h_win"])

        terms = compare.logodds_divergence(card, x_serve, X_train[ti])
        dx = {n: float(x_serve[j] - X_train[ti][j])
              for j, n in enumerate(spec.names)}
        terms_per_game.append(terms)
        dx_per_game.append(dx)

        h_state = served["teams"][int(row["h_teamId"])]
        a_state = served["teams"][int(row["a_teamId"])]
        ranked = sorted(((abs(v), n) for n, v in terms.items() if n != "__total__"
                         and math.isfinite(v)), reverse=True)
        records.append({
            "game_id": gid,
            "date": str(pd.Timestamp(row["dt"]).date()),
            "season": int(row["season_start"]),
            "home_team_id": int(row["h_teamId"]),
            "away_team_id": int(row["a_teamId"]),
            "home": _team_label(h_state),
            "away": _team_label(a_state),
            "y": y,
            "p_serve": p_serve,
            "p_train": p_train,
            "probability_gap": p_serve - p_train,
            "ll_serve": float(compare.logloss_terms([p_serve], [y])[0]),
            "ll_train": float(compare.logloss_terms([p_train], [y])[0]),
            "logodds_gap": terms["__total__"],
            "top_feature": None if not ranked else ranked[0][1],
            "top_feature_logodds": None if not ranked else float(
                terms[ranked[0][1]]),
            "feature_deltas": dx,
            "home_schedule_known": bool(home.display.get(SCHEDULE_KNOWN_KEY)),
            "away_schedule_known": bool(away.display.get(SCHEDULE_KNOWN_KEY)),
            "home_vintage": (h_state.get(VINTAGE_KEY) or {}).get("rotation_source"),
            "away_vintage": (a_state.get(VINTAGE_KEY) or {}).get("rotation_source"),
        })
    if progress is not None:
        progress(total, total)

    # --- the leak proof ---------------------------------------------------
    leak = {"proved": False, "games_proved": 0,
            "note": "no games were scored, so the proof had nothing to run on"}
    if records and leak_games > 0:
        scored_ids = {r["game_id"] for r in records}
        proof_rows = [r for r in rows if str(r["gameId"]) in scored_ids]
        if proof_rows:
            k = min(int(leak_games), len(proof_rows))
            picks = [proof_rows[int(round(j * (len(proof_rows) - 1) / max(1, k - 1)))]
                     for j in range(k)] if k > 1 else [proof_rows[0]]
            seen, unique = set(), []
            for p in picks:
                if str(p["gameId"]) not in seen:
                    seen.add(str(p["gameId"]))
                    unique.append(p)
            leak = _leak_proof(frames, unique, leak_trials, seed)

    summary = compare.summarize(records,
                                population=int(len(candidates)), seed=seed)
    report = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "generated_utc": _utc_now(),
        "status": "ok" if records else "no_games_scored",
        "cutoff_rule": CUTOFF_RULE,
        "what_this_measures": (
            "the difference between the probability the SERVER would have "
            "produced for a historical game, from a state rebuilt as it stood "
            "the day before tipoff, and the probability the TRAINING replay "
            "produces for the same game; it is a train/serve agreement metric "
            "and not a measure of how well the model predicts basketball"),
        "bundle": bundle_block,
        "sample": {**sample_block, "scored": len(records),
                   "skipped": sum(skipped.values()),
                   "skip_reasons": skipped},
        "leak_guard": leak,
        **summary,
        "attribution": compare.attribute(card, terms_per_game, dx_per_game),
        "worst_offenders": compare.worst_offenders(records, worst),
        "runtime_seconds": round(time.time() - started, 2),
    }
    if records:
        report["runtime_seconds_per_game"] = round(
            report["runtime_seconds"] / len(records), 3)
    return report


def write_report(report: dict, out=None) -> Path:
    """Write `report` as JSON under `Back-End/reports` unless `out` says otherwise.

    `Back-End/reports` is gitignored, so a run leaves nothing to commit. The
    non finite safe encoder is used, because a gap distribution can legitimately
    carry a None or an infinity and a bare NaN token is not JSON.
    """
    import json

    if out is None:
        build = (report.get("bundle") or {}).get("build_id") or "unknown_build"
        stamp = report.get("generated_utc", "").replace(":", "").replace("-", "")
        out = paths.REPORTS / f"{REPORT_STEM}_{build}_{stamp}.json"
    out = Path(out)
    paths.ensure_dir(out.parent)
    paths.assert_writable(out)
    text = json.dumps(bundle_format.encode_values(report), indent=2,
                      allow_nan=False, sort_keys=False)
    out.write_text(text + "\n", encoding="utf-8")
    return out


def render_lines(report: dict) -> list:
    """The terminal summary. Short enough to read after every change."""
    lines = []
    if report.get("status") == "skipped":
        lines.append("serve-path replay SKIPPED")
        lines.append("  " + str(report.get("reason")))
        return lines

    head = report.get("headline") or {}
    sample = report.get("sample") or {}
    attribution = report.get("attribution") or {}
    leak = report.get("leak_guard") or {}
    pg = report.get("probability_gap_distribution") or {}
    paired = head.get("logloss_gap_paired") or {}

    lines.append("serve-path replay")
    planted = report.get("planted_defect")
    if planted:
        lines.append(f"  PLANTED DEFECT        {planted['name']}")
        lines.append(f"      {planted['summary']}")
        lines.append(f"      when it shipped it measured {planted['measured_when_shipped']}")
    lines.append(f"  bundle                {(report.get('bundle') or {}).get('build_id')}")
    lines.append(f"  sample                {sample.get('scored')} scored of "
                 f"{sample.get('drawn')} drawn, from a population of "
                 f"{sample.get('eligible_population')}")
    lines.append(f"  sample fingerprint    {sample.get('fingerprint')} "
                 f"(seed {sample.get('seed')})")
    if sample.get("skipped"):
        lines.append(f"  skipped               {sample.get('skipped')}")
        for reason, count in (sample.get("skip_reasons") or {}).items():
            lines.append(f"      {count:4d}  {reason}")
    lines.append(f"  leak guard            "
                 f"{'PROVED on ' + str(leak.get('games_proved')) + ' games' if leak.get('proved') else 'NOT PROVED'}")
    if head:
        lines.append(f"  log loss, serving     {head.get('logloss_serve'):.6f}")
        lines.append(f"  log loss, training    {head.get('logloss_train'):.6f}")
        gap = head.get("logloss_gap")
        se = paired.get("se_fpc") or paired.get("se")
        if se:
            lines.append(f"  GAP                   {gap:+.6f}  "
                         f"(standard error {se:.6f}, 95 percent interval "
                         f"{paired['ci95'][0]:+.6f} to {paired['ci95'][1]:+.6f})")
        else:
            lines.append(f"  GAP                   {gap:+.6f}")
        lines.append(f"  probability gap       mean abs "
                     f"{pg.get('mean_abs', float('nan')):.6f}, p99 abs "
                     f"{pg.get('p99_abs', float('nan')):.6f}, worst "
                     f"{pg.get('max_abs', float('nan')):.6f}")
        lines.append(f"  calls flipped         {head.get('calls_flipped')}")
    detect = (report.get("detectability") or {}).get("logloss")
    if detect:
        lines.append(f"  smallest gap this run could resolve at 95 percent: "
                     f"{detect['min_detectable_gap_95']:.6f}  "
                     f"(0.0030 would need n={detect['sample_needed_for']['0.0030']}, "
                     f"0.0010 would need n={detect['sample_needed_for']['0.0010']})")
    dominant = attribution.get("dominant_feature")
    if dominant:
        share = attribution.get("dominant_share_of_abs_logodds") or 0.0
        lines.append(f"  largest divergence    {dominant} "
                     f"({100.0 * share:.1f} percent of the absolute log odds "
                     f"divergence, largest in "
                     f"{dict((r['name'], r['top_contributor_games']) for r in attribution['by_feature']).get(dominant)} games)")
    else:
        lines.append("  largest divergence    none: the two paths agreed on "
                     "every feature of every game")
    worst = report.get("worst_offenders") or []
    if worst:
        lines.append("  worst offenders")
        for r in worst[:5]:
            lines.append(f"      {r['date']}  {r['away']} at {r['home']}  "
                         f"serve {r['p_serve']:.4f} vs train {r['p_train']:.4f} "
                         f"({r['probability_gap']:+.4f}), on {r['top_feature']}")
    lines.append(f"  runtime               {report.get('runtime_seconds')} s")
    return lines
