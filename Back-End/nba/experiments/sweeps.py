"""The four sweeps, pre-registered, and the report they write.

Run:  python -m nba.experiments.sweeps

The grids below are DECLARED AS CONSTANTS, and the count of candidate
configurations is computed from them and printed in the report header, because
the number of things tried is part of the result. A sweep that reports only its
winner is not a measurement, it is a selection, and the two are told apart by
knowing `m`. Nothing in this file searches adaptively or widens a grid after
seeing a number: the grids are coarse on purpose, since every extra
configuration costs statistical power rather than compute (one configuration
runs in about two seconds).

Order, which is the order of expected value stated in the brief:

  A. Elo hyperparameters                   (one factor at a time, plus one cross)
  B. Player shrinkage and the rolling window
  C. Interaction terms                     (chosen for stated basketball reasons)
  D. The start of the training window

Three CONTROL runs sit alongside them: the Elo layer rebuilt at its shipped
constants, the rotation layer rebuilt at its shipped constants, and the core
spec run with the pace plumbing active. Each must reproduce the baseline to
numerical noise. They are harness checks, not candidates, and they are excluded
from `m`.

THE HOLDOUT IS NOT READ. Every run here goes through `harness.run_config`,
which refuses any test season outside the validation block, over a frame from
`harness.load_validation_frame`, which has already dropped every row at or
after 2021.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from .. import config
from ..features.spec import default_spec
from . import features as feat_mod
from . import guard, harness, inputs, paired

# --------------------------------------------------------------------------
# The grids. Pre-registered: edit them before a run, never during one.
# --------------------------------------------------------------------------

ELO_DEFAULTS = dict(k=config.ELO_K, hfa=config.ELO_HFA,
                    carryover=config.ELO_CARRYOVER,
                    mov_exponent=config.ELO_MOV_EXPONENT)

#: One factor at a time around the shipped point. A full 4-way cross would be
#: 625 cells against eight seasons, which is a fishing licence, not a sweep.
ELO_OFAT = {
    "k": (10.0, 14.0, 28.0, 36.0),
    "hfa": (40.0, 50.0, 80.0, 95.0),
    "carryover": (0.60, 0.70, 0.85, 1.00),
    "mov_exponent": (0.0, 0.6, 1.0, 1.2),
}

#: One small cross, declared in advance, to catch a K-by-HFA interaction that
#: the one-at-a-time passes cannot see.
ELO_CROSS = tuple((k, h) for k in (14.0, 28.0) for h in (50.0, 80.0))

#: Shrinkage. LEAGUE_GS36 values 11.91 and 13.78 are the minute-weighted league
#: means measured by review 03 (pooled, and 2020-2025); 10.0 sits between them
#: and the shipped 8.0.
SHRINK_MINUTES_GRID = (100.0, 200.0, 800.0, 1600.0)
LEAGUE_GS36_GRID = (10.0, 11.91, 13.78)
ROLL_WINDOW_GRID = (3, 8, 12)
#: Two crosses plus the combination review 03 actually argues for.
SHRINK_CROSS = ((200.0, 11.91), (800.0, 11.91))
SHRINK_REVIEW_PICK = dict(shrink_minutes=400.0, league_gs36=11.91, roll_window=8)

#: Interactions, singly, then the pair that ARCHITECTURE_PLAN names together.
INTERACTION_SINGLES = ("X_talent_avail", "X_eff_talent", "X_pace_rest",
                       "X_pacegap_rest", "X_depth_b2b", "X_elo_b2b")
INTERACTION_COMBO = ("X_talent_avail", "X_pacegap_rest")

#: Training window starts. 1996 is the first season with per-player plus-minus
#: (config.MIN_SEASON_PLAYER); 1990 is below it, so the player layer there is
#: entirely imputed prior and the run is flagged as such rather than read as a
#: clean test of the window.
TRAIN_FROM_GRID = (1990, 1996, 1998, 2004, 2008)

#: Seasons below this have no per-player ratings at all.
PLAYER_DATA_FROM = int(config.MIN_SEASON_PLAYER)


def candidate_count() -> int:
    """`m`: how many candidate configurations a full run tries. Controls excluded."""
    return (sum(len(v) for v in ELO_OFAT.values()) + len(ELO_CROSS)
            + len(SHRINK_MINUTES_GRID) + len(LEAGUE_GS36_GRID)
            + len(ROLL_WINDOW_GRID) + len(SHRINK_CROSS) + 1
            + len(INTERACTION_SINGLES) + 1
            + len(TRAIN_FROM_GRID))


# --------------------------------------------------------------------------
# Running one sweep
# --------------------------------------------------------------------------

def _record(run, baseline, params, family, kind="candidate", note=""):
    harness.assert_same_games(baseline, run)
    d = paired.paired_delta(baseline["log_loss_by_season"],
                            run["log_loss_by_season"], label=run["name"])
    return {
        "name": run["name"],
        "family": family,
        "kind": kind,
        "params": params,
        "note": note,
        "pooled_log_loss": run["pooled_log_loss"],
        "pooled_accuracy": run["pooled_accuracy"],
        "n_games": run["n_games"],
        "mean_delta": d["mean_delta"],
        "se": d["se"],
        "t": d["t"],
        "verdict": d["verdict"],
        "seasons_better": d["seasons_better"],
        "seasons_worse": d["seasons_worse"],
        "per_season_delta": {str(s): v for s, v in d["per_season"].items()},
        "log_loss_by_season": {str(s): v for s, v in run["log_loss_by_season"].items()},
        "seconds": run["seconds"],
    }


def sweep_elo(df, spine, baseline, log):
    out = []
    base_elo = inputs.elo_at(spine, **ELO_DEFAULTS)
    control = harness.run_config(inputs.frame_with_elo(df, base_elo), default_spec(),
                                 name="control: Elo rebuilt at shipped constants")
    out.append(_record(control, baseline, dict(ELO_DEFAULTS), "elo", kind="control",
                       note="must reproduce the baseline to numerical noise"))
    log(out[-1])

    for knob, values in ELO_OFAT.items():
        for v in values:
            params = dict(ELO_DEFAULTS)
            params[knob] = v
            elo = inputs.elo_at(spine, **params)
            run = harness.run_config(inputs.frame_with_elo(df, elo), default_spec(),
                                     name=f"elo {knob}={v:g}")
            out.append(_record(run, baseline, params, "elo"))
            log(out[-1])

    for k, h in ELO_CROSS:
        params = dict(ELO_DEFAULTS)
        params["k"], params["hfa"] = k, h
        elo = inputs.elo_at(spine, **params)
        run = harness.run_config(inputs.frame_with_elo(df, elo), default_spec(),
                                 name=f"elo k={k:g} hfa={h:g}")
        out.append(_record(run, baseline, params, "elo"))
        log(out[-1])
    return out


def _shrink_run(df, spine, pg, shrink_minutes, league_gs36, roll_window, name):
    pg2 = inputs.reshrink_player_frame(pg, shrink_minutes, league_gs36)
    rot = inputs.rotation_at(pg2, spine, window=roll_window, league_gs36=league_gs36)
    return harness.run_config(inputs.frame_with_rotation(df, rot, spine),
                              default_spec(), name=name)


def sweep_shrinkage(df, spine, pg, baseline, log):
    out = []
    shipped = dict(shrink_minutes=float(config.SHRINK_MINUTES),
                   league_gs36=float(config.LEAGUE_GS36),
                   roll_window=int(config.ROLL_WINDOW))
    control = _shrink_run(df, spine, pg, name="control: rotation rebuilt at shipped constants",
                          **shipped)
    out.append(_record(control, baseline, shipped, "shrinkage", kind="control",
                       note="must reproduce the baseline to numerical noise"))
    log(out[-1])

    for km in SHRINK_MINUTES_GRID:
        p = dict(shipped, shrink_minutes=km)
        out.append(_record(_shrink_run(df, spine, pg, name=f"shrink K={km:g} min", **p),
                           baseline, p, "shrinkage"))
        log(out[-1])
    for lg in LEAGUE_GS36_GRID:
        p = dict(shipped, league_gs36=lg)
        out.append(_record(_shrink_run(df, spine, pg, name=f"league prior GS36={lg:g}", **p),
                           baseline, p, "shrinkage"))
        log(out[-1])
    for w in ROLL_WINDOW_GRID:
        p = dict(shipped, roll_window=w)
        out.append(_record(_shrink_run(df, spine, pg, name=f"roll window={w}", **p),
                           baseline, p, "shrinkage"))
        log(out[-1])
    for km, lg in SHRINK_CROSS:
        p = dict(shipped, shrink_minutes=km, league_gs36=lg)
        out.append(_record(_shrink_run(df, spine, pg, name=f"shrink K={km:g} prior={lg:g}", **p),
                           baseline, p, "shrinkage"))
        log(out[-1])
    p = dict(SHRINK_REVIEW_PICK)
    out.append(_record(_shrink_run(df, spine, pg, name="review 03 combination", **p),
                       baseline, p, "shrinkage",
                       note="measured league prior plus an 8-game window"))
    log(out[-1])
    return out


def sweep_interactions(df, spine, baseline, log):
    out = []
    pace, prev = inputs.pace_form(spine)
    dfp = inputs.frame_with_pace(df, pace, prev, spine)

    with feat_mod.pace_context():
        control = harness.run_config(dfp, default_spec(),
                                     name="control: core spec with pace plumbing active")
    out.append(_record(control, baseline, {}, "interaction", kind="control",
                       note="must be bit-identical to the baseline"))
    log(out[-1])

    for name in INTERACTION_SINGLES:
        names = (name,)
        spec = feat_mod.spec_with(names)
        if feat_mod.needs_pace(names):
            with feat_mod.pace_context():
                run = harness.run_config(dfp, spec, name=f"+ {name}")
        else:
            run = harness.run_config(dfp, spec, name=f"+ {name}")
        out.append(_record(run, baseline, {"added": list(names)}, "interaction"))
        log(out[-1])

    names = INTERACTION_COMBO
    with feat_mod.pace_context():
        run = harness.run_config(dfp, feat_mod.spec_with(names),
                                 name="+ " + " + ".join(names))
    out.append(_record(run, baseline, {"added": list(names)}, "interaction",
                       note="the pair ARCHITECTURE_PLAN names together"))
    log(out[-1])
    return out


def sweep_window(df, baseline, log):
    out = []
    for start in TRAIN_FROM_GRID:
        note = ("below MIN_SEASON_PLAYER, so the player layer is imputed prior "
                "for the added seasons") if start < PLAYER_DATA_FROM else ""
        run = harness.run_config(df, default_spec(), name=f"train from {start}",
                                 train_from=start)
        out.append(_record(run, baseline, {"train_from": start}, "window", note=note))
        log(out[-1])
    return out


def diagnose_best_interaction(df, spine, results) -> dict:
    """Standardised coefficients for the best-measuring interaction candidate.

    Run after the sweep, on the winner the sweep already picked, and reported
    as a diagnostic rather than a result. The question it answers is whether a
    term that lowered log loss did so with the sign its stated basketball claim
    predicts. A term that helps with the wrong sign has found something, but
    not the thing it was proposed for, and that distinction has to survive into
    the report.
    """
    rows = [r for r in results
            if r["family"] == "interaction" and r["kind"] == "candidate"
            and len(r["params"].get("added", [])) == 1]
    if not rows:
        return {}
    best = min(rows, key=lambda r: r["mean_delta"])
    names = tuple(best["params"]["added"])

    pace, prev = inputs.pace_form(spine)
    dfp = inputs.frame_with_pace(df, pace, prev, spine)
    spec = feat_mod.spec_with(names)
    with feat_mod.pace_context():
        coefs = harness.coefficients(dfp, spec)

    want = feat_mod.expected_sign(names[0])
    got = coefs[names[0]]
    agrees = bool((got > 0) == (want > 0)) and got != 0.0
    return {"_candidate": names[0], "_expected_sign": want,
            "_fitted_coefficient": got, "_sign_agrees": agrees, **coefs}


# --------------------------------------------------------------------------
# Driver
# --------------------------------------------------------------------------

def main(interim_dir=None, out_dir=None) -> Path:
    t_start = time.time()
    print("=" * 74)
    print("VALIDATION-BLOCK SWEEP: measures only, changes nothing")
    print("=" * 74)
    print(guard.why())
    print()

    df, used_interim = harness.load_validation_frame(interim_dir)
    spine = inputs.load_experiment_spine()

    baseline = harness.run_config(df, default_spec(), name="baseline (shipped constants)")
    print(f"  baseline pooled log loss {baseline['pooled_log_loss']:.6f} over "
          f"{baseline['n_games']:,} games, {baseline['seconds']:.1f}s")
    elo_floor = harness.elo_baseline(baseline)
    print("  per-season baseline: " + "  ".join(
        f"{s}:{baseline['log_loss_by_season'][s]:.4f}" for s in baseline["seasons"]))
    print(f"  m (candidate configurations) = {candidate_count()}")
    print()

    results = []

    def log(rec):
        mark = "ctl" if rec["kind"] == "control" else "   "
        print(f"  {mark} {rec['name']:<46s} ll {rec['pooled_log_loss']:.5f}  "
              f"delta {rec['mean_delta']:+.5f} +- {rec['se']:.5f}  "
              f"t {rec['t']:+.2f}  {rec['verdict']}")

    print("A. Elo hyperparameters")
    results += sweep_elo(df, spine, baseline, log)

    print("\nB. Player shrinkage and the rolling window")
    import pandas as pd
    pg = pd.read_pickle(Path(used_interim) / "player_games.pkl")
    pg = guard.filter_to_experiment_window(pg)
    guard.assert_frame_excludes_holdout(pg)
    results += sweep_shrinkage(df, spine, pg, baseline, log)
    del pg

    print("\nC. Interaction terms")
    results += sweep_interactions(df, spine, baseline, log)

    print("\nD. Training window start")
    results += sweep_window(df, baseline, log)

    print("\nE. Post hoc sign diagnostic on the best interaction candidate")
    signs = diagnose_best_interaction(df, spine, results)
    if signs:
        print(f"      candidate: {signs['_candidate']}  expected sign "
              f"{signs['_expected_sign']:+d}  fitted "
              f"{signs['_fitted_coefficient']:+.4f}  "
              f"{'AGREES' if signs['_sign_agrees'] else 'CONTRADICTS the claim'}")
        for name, coef in signs.items():
            if not name.startswith("_"):
                print(f"      {name:<20s} standardised coefficient {coef:+.4f}")

    elapsed = time.time() - t_start
    report = build_report(baseline, elo_floor, results, elapsed, used_interim,
                          sign_diagnostic=signs)
    path = write_report(report, out_dir)
    print(f"\nWrote {path}")
    print(f"Total wall time {elapsed/60:.1f} min for "
          f"{len([r for r in results if r['kind'] == 'candidate'])} candidates "
          f"plus {len([r for r in results if r['kind'] == 'control'])} controls")
    return path


def build_report(baseline, elo_floor, results, elapsed, interim_dir,
                 sign_diagnostic=None) -> dict:
    cands = [r for r in results if r["kind"] == "candidate"]
    m = len(cands)
    best = min(cands, key=lambda r: r["mean_delta"]) if cands else None
    disc = (paired.survives_multiplicity(best["mean_delta"], best["se"], m)
            if best else None)
    controls = {r["name"]: abs(r["mean_delta"]) for r in results
                if r["kind"] == "control"}
    return {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "holdout_policy": guard.why(),
        "seasons_scored": [int(s) for s in baseline["seasons"]],
        "max_season_read": guard.MAX_EXPERIMENT_SEASON,
        "interim_dir": str(interim_dir),
        "baseline": {
            "pooled_log_loss": baseline["pooled_log_loss"],
            "pooled_accuracy": baseline["pooled_accuracy"],
            "n_games": baseline["n_games"],
            "log_loss_by_season": {str(s): v for s, v
                                   in baseline["log_loss_by_season"].items()},
            "n_by_season": {str(s): v for s, v in baseline["n_by_season"].items()},
        },
        "raw_elo_floor_by_season": {str(s): v for s, v in elo_floor.items()},
        "m_candidates": m,
        "declared_m": candidate_count(),
        "selection_discount_se": paired.expected_best_of(m) if m else 0.0,
        "bonferroni_se": paired.bonferroni_threshold(m) if m else 0.0,
        "best_candidate": best["name"] if best else None,
        "best_multiplicity": disc,
        "control_max_abs_delta": controls,
        "sign_diagnostic": sign_diagnostic or {},
        "verdict": _verdict(best, disc, m),
        "results": results,
        "wall_seconds": elapsed,
    }


def _verdict(best, disc, m) -> str:
    """The honest one-paragraph conclusion, written from the numbers only."""
    if best is None:
        return "No candidate configurations were run, so there is nothing to conclude."
    head = (f"The best of {m} candidate configurations was {best['name']!r} at a "
            f"paired per-season delta of {best['mean_delta']:+.5f} log loss "
            f"(SE {best['se']:.5f}, t {best['t']:+.2f}, better in "
            f"{best['seasons_better']} of "
            f"{best['seasons_better'] + best['seasons_worse']} seasons). ")
    if disc["beats_bonferroni"]:
        return head + (
            "It clears a Bonferroni threshold over the whole family, so it is a "
            "real improvement rather than the winner of a search.")
    if disc["beats_selection_noise"]:
        return head + (
            f"It is larger than the {disc['selection_discount_se']:.2f} standard "
            f"errors the best of {m} null configurations would be expected to "
            "reach by selection alone, but it does not clear a Bonferroni "
            f"threshold of {disc['bonferroni_se']:.2f}. That is suggestive and "
            "not a result: it would need a confirmation on seasons that took "
            "part in no sweep, and the only such block is the closed holdout.")
    return head + (
        f"The best of {m} null configurations would be expected to reach "
        f"{disc['selection_discount_se']:.2f} standard errors below zero by "
        "selection alone, which this does not, so nothing in this sweep beats "
        "the shipped constants by more than the noise of having looked "
        f"{m} times. Leave the constants alone.")


def write_report(report, out_dir=None) -> Path:
    from .. import paths

    d = Path(out_dir) if out_dir else paths.REPORTS
    paths.ensure_dir(d)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = d / f"{stamp}_validation_sweep.json"
    path.write_text(json.dumps(report, indent=2, default=float), encoding="utf-8")
    (d / f"{stamp}_validation_sweep.md").write_text(render_markdown(report),
                                                    encoding="utf-8")
    return path


def render_markdown(report) -> str:
    L = []
    A = L.append
    A("# Validation-block sweep")
    A("")
    A(f"Generated {report['generated_utc']}. "
      f"Wall time {report['wall_seconds']/60:.1f} min.")
    A("")
    A("## The holdout")
    A("")
    A(report["holdout_policy"])
    A("")
    A(f"Highest season read by any run: {report['max_season_read']}. "
      f"Seasons scored: {report['seasons_scored'][0]} to "
      f"{report['seasons_scored'][-1]}.")
    A("")
    b = report["baseline"]
    A("## Baseline")
    A("")
    A(f"Shipped constants, pooled log loss {b['pooled_log_loss']:.6f}, "
      f"accuracy {b['pooled_accuracy']:.4f}, over {b['n_games']:,} games.")
    A("")
    A("| season | n | model log loss | raw Elo log loss |")
    A("| --- | --- | --- | --- |")
    for s in sorted(b["log_loss_by_season"], key=int):
        A(f"| {s} | {b['n_by_season'][s]:,} | {b['log_loss_by_season'][s]:.6f} | "
          f"{report['raw_elo_floor_by_season'][s]:.6f} |")
    A("")
    A("## Verdict")
    A("")
    A(report["verdict"])
    A("")
    A("## Multiplicity")
    A("")
    A(f"Candidate configurations tried: {report['m_candidates']}. Under the null "
      f"that every one of them is identical to the baseline, the best of "
      f"{report['m_candidates']} sits about "
      f"{report['selection_discount_se']:.2f} standard errors below zero by "
      f"selection alone. A Bonferroni threshold over the same family is "
      f"{report['bonferroni_se']:.2f} standard errors.")
    A("")
    A("## Harness controls")
    A("")
    A("Each control rebuilds an input layer at its shipped constants and must "
      "come back to the baseline. A non-zero number here invalidates the "
      "corresponding sweep.")
    A("")
    A("| control | max abs paired delta |")
    A("| --- | --- |")
    for name, v in report["control_max_abs_delta"].items():
        A(f"| {name} | {v:.2e} |")
    A("")
    sd = report.get("sign_diagnostic") or {}
    if sd:
        A("## Post hoc sign diagnostic")
        A("")
        A(f"Standardised coefficients from one fit of the core spec plus "
          f"`{sd['_candidate']}`, the best measuring single interaction. A "
          "diagnostic, not a result: it says whether the term helped with the "
          "sign its basketball claim predicts.")
        A("")
        A(f"`{sd['_candidate']}` was pre-registered with expected sign "
          f"{sd['_expected_sign']:+d} and fitted at "
          f"{sd['_fitted_coefficient']:+.4f}, which "
          + ("AGREES with the claim it was proposed for."
             if sd["_sign_agrees"] else
             "CONTRADICTS the claim it was proposed for. Whatever it is "
             "fitting, it is not the stated mechanism, so a marginal log loss "
             "gain from it should not be acted on."))
        A("")
        A("| feature | standardised coefficient |")
        A("| --- | --- |")
        for name, coef in sd.items():
            if not name.startswith("_"):
                A(f"| {name} | {coef:+.4f} |")
        A("")
    A("## Out of scope for this sweep")
    A("")
    A("Two open questions that this package deliberately did not answer, so "
      "that they are not mistaken for having been measured.")
    A("")
    A("1. PLAYOFF HOME ADVANTAGE. Training is regular-season-only, and "
      "`nba/train/train.py` builds its training, calibration and test masks "
      "from one `game_class == CLASS_REGULAR` filter, so playoff games cannot "
      "be added to the training folds without changing that file. Relabelling "
      "them in the frame instead would also move them into the scored folds, "
      "which would change the population every paired delta is measured on. "
      "This needs a separate training mask, not a sweep.")
    A("")
    A("2. HOME ORB% AGAINST AWAY DRB%. No defensive rebound rate exists "
      "anywhere in the pipeline, and `assemble.py` does not carry the "
      "offensive one into the training frame. Testing it means adding a "
      "feature family, not an interaction.")
    A("")
    for family, title in (("elo", "A. Elo hyperparameters"),
                          ("shrinkage", "B. Player shrinkage and rolling window"),
                          ("interaction", "C. Interaction terms"),
                          ("window", "D. Training window start")):
        rows = [r for r in report["results"] if r["family"] == family]
        if not rows:
            continue
        A(f"## {title}")
        A("")
        A("| configuration | pooled ll | paired delta | SE | t | seasons better | verdict |")
        A("| --- | --- | --- | --- | --- | --- | --- |")
        for r in rows:
            A(f"| {r['name']} | {r['pooled_log_loss']:.5f} | "
              f"{r['mean_delta']:+.5f} | {r['se']:.5f} | {r['t']:+.2f} | "
              f"{r['seasons_better']}/{r['seasons_better'] + r['seasons_worse']} | "
              f"{r['verdict']} |")
        A("")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main(os.environ.get(harness.INTERIM_ENV))
