"""Training entry point. Evaluates, then fits the shipped model and writes artifacts.

Run:  python -m nba.train.run_training
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .. import bundle_format, config, paths, release
# The fingerprint vocabulary, from the shared module rather than from the
# serving loader. The trainer has no business importing the process that
# answers users (round 2, regression 29).
from .. import provenance
from ..evaluate import artifacts as backtest_artifacts
from ..evaluate import backtest, intervals, track_record
from ..features import feature_report as freport
from ..features.assemble import build_training_frame
from ..features.design_matrix import build_for
from ..features.spec import (IMPUTATION_KEY, OBSERVED_RANGE_KEY, default_spec,
                             observed_range_record)
from ..features.state_store import build_serving_state
from .evaluate import evaluate, log_loss
from .leakcheck import training_frame_as_of_report
from .train import apply_model, fit_fold, walk_forward


#: Label on the digest half of a build id. The digest used to be seven bare
#: hex characters, which reads exactly like a git short sha and is not one:
#: `git cat-file -t c08071d` answers "Not a valid object name", and two
#: different 2026-09-08 builds shared that same suffix because the digest is
#: over the feature spec and the row count, not over the tree. A reader in an
#: incident will try to check it out. The prefix makes the digest say what it
#: is, and `metadata.json` carries the real commit under
#: `nba.release.CODE_IDENTITY_KEY`.
BUNDLE_ID_DIGEST_PREFIX = "spec"

#: What the digest is taken over, recorded in the build so a reader does not
#: have to find this function to learn it.
BUNDLE_ID_DIGEST_BASIS = ("sha256 of the feature spec names joined by '|', "
                          "plus the training row count")


def _bundle_id(spec, n_games):
    """``<utc stamp>_spec<8 hex>``. The digest is NOT a git commit.

    The commit, the dirty flag, the config hash and the library versions are
    recorded in metadata.json instead, because a dirty tree would make a commit
    embedded in a directory name a half-truth and the name has to stay stable.
    """
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    h = hashlib.sha256(("|".join(spec.names) + f"|{n_games}").encode()).hexdigest()[:8]
    return f"{stamp}_{BUNDLE_ID_DIGEST_PREFIX}{h}"


def bundle_id_parts(build_id, spec, n_games) -> dict:
    """The build id, taken apart, so nobody has to guess what its halves mean."""
    stamp, _, digest = str(build_id).partition("_")
    return {
        "build_id": str(build_id),
        "stamp_utc": stamp,
        "digest": digest,
        "digest_prefix": BUNDLE_ID_DIGEST_PREFIX,
        "digest_basis": BUNDLE_ID_DIGEST_BASIS,
        "digest_inputs": {"feature_names": list(spec.names),
                          "n_training_rows": int(n_games)},
        "is_a_git_commit": False,
        "warning": ("the digest is NOT a git object. Do not try to check it "
                    "out. The commit this build was made from is recorded "
                    "under the " + repr(release.CODE_IDENTITY_KEY) + " key."),
    }


#: Fewest games the shipped Platt calibrator will be fitted on before the final
#: fit falls back to the prior, complete season instead.
#:
#: Named, because the number decides what the shipped calibrator IS and the
#: product prints its calibration gap. Every EVALUATED fold calibrates on a
#: complete prior season of about 1,230 games (`train.walk_forward`), so a
#: shipped calibrator fitted on the first weeks of an in-progress season is a
#: different object from the one every measurement describes. 200 is roughly
#: seven weeks of a league-wide season, and clearing it is not evidence that a
#: calibrator matches the measured ones. That is why `calibration_n` and the
#: calibration date range are now recorded in metadata.json: not to defend the
#: threshold, but so a reader can see which side of it the build fell on
#: instead of having to infer it from a console line nobody kept.
MIN_CALIBRATION_GAMES = 200


# ---------------------------------------------------------------------------
# The input data fingerprint.
# ---------------------------------------------------------------------------
# Nothing used to tie a built model to the data it was built from, so a rebuild
# on changed inputs was undetectable. This records, per input file, the four
# fields `scripts/data_manifest.py::file_record` produces: size, modification
# time, row count and SHA-256. `nba.api.bundle.check_data_fingerprint` reads it
# back at load time and compares the two cheap fields only; the constants and
# the key spellings are imported from that module rather than restated here, so
# the writer and the reader cannot drift apart.
#
# WHAT IS FINGERPRINTED, and why not everything. Only the three files the model
# actually reads (`nba/ingest/readers.py` opens exactly these, under explicit
# column allowlists), plus the staged delta overlay that replaces rows in them.
# The other sixteen files in the data tree are read by nothing in the modelling
# or serving path, so a change in them cannot change a coefficient, and
# including them would triple the hashing cost to record facts about files this
# build never opened. `scripts/data_manifest.py` is the tool for the whole
# tree; this is the fingerprint of one model's inputs.
#
# COST, measured in the shape of the work rather than guessed: one streaming
# SHA-256 pass over about 346 MB, in 8 MB blocks, with no CSV parser pass
# (`with_stats=False`), against a training run that parses those same files
# into frames and fits a model. It is reported in seconds on the console so it
# cannot become a silent tax.

#: The files `nba/ingest/readers.py` opens under data/raw, in read order.
FINGERPRINTED_INPUTS = ("Games.csv", "TeamStatistics.csv", "PlayerStatistics.csv")


def _data_manifest_module():
    """`scripts/data_manifest.py`, which is a script rather than a package.

    Loaded here and not at module scope: a training run can want it, the
    serving path never does, and the load-time check is deliberately built so
    that nothing on the serving side needs this file at all.

    Loaded BY PATH rather than by putting `Back-End/scripts` on `sys.path`
    (round 2, regression 29, which counted seven `sys.path` patches). The old
    version inserted that directory at position zero for the life of the
    process, so every later `import <anything>` in a training run resolved
    against a directory of loose scripts first. A path load has the same
    result for this one module and that side effect for none of the others.
    """
    path = paths.BACKEND / "scripts" / "data_manifest.py"
    spec = importlib.util.spec_from_file_location("nba_scripts_data_manifest",
                                                  path)
    if spec is None or spec.loader is None:    # pragma: no cover - broken tree
        raise ImportError("cannot load the data manifest from " + str(path))
    module = importlib.util.module_from_spec(spec)
    # Registered under its own private name so a second call is cheap and so
    # anything inside it that looks itself up by __name__ still works. The
    # name is deliberately not "data_manifest": nothing should be able to
    # `import data_manifest` as a side effect of a training run.
    sys.modules.setdefault(spec.name, module)
    spec.loader.exec_module(module)
    return module


#: Fields carried per file. The first two are what the loader checks; the last
#: three are the build-time record that settles a disagreement on content.
_FINGERPRINT_FIELDS = ("bytes", "mtime_utc", "sha256", "rows", "rows_method")


def build_data_fingerprint(raw_dir=None, updates_dir=None, names=None,
                           verbose=True):
    """Fingerprint this build's input files. Returns the metadata.json payload.

    Pure with respect to the data tree: every file is opened read only and
    nothing is written anywhere by this function.
    """
    dm = _data_manifest_module()
    raw = Path(paths.RAW if raw_dir is None else raw_dir)
    names = FINGERPRINTED_INPUTS if names is None else tuple(names)
    t0 = time.perf_counter()

    files = {}
    scanned = 0
    for name in names:
        path = raw / name
        key = "raw/" + name
        if not path.is_file():
            # Recorded as absent rather than omitted: "this build never saw
            # this file" and "this build forgot to look" are different facts,
            # and the loader skips an absent record instead of warning on it.
            files[key] = {"absent": True}
            continue
        rec = dm.file_record(path, key, with_stats=False)
        files[key] = {f: rec[f] for f in _FINGERPRINT_FIELDS if f in rec}
        scanned += int(rec.get("bytes") or 0)

    delta_build = provenance.read_delta_build(updates_dir)
    if delta_build:
        # A staged delta is small and it replaces base rows, so it is part of
        # the identity of the inputs and gets the same treatment.
        updates = Path(paths.UPDATES if updates_dir is None else updates_dir)
        ddir = updates / "delta" / delta_build
        for name in names:
            path = ddir / name
            if not path.is_file():
                continue
            key = "updates/delta/" + delta_build + "/" + name
            rec = dm.file_record(path, key, with_stats=False)
            files[key] = {f: rec[f] for f in _FINGERPRINT_FIELDS if f in rec}
            scanned += int(rec.get("bytes") or 0)

    seconds = round(time.perf_counter() - t0, 3)
    payload = {
        "schema": provenance.FINGERPRINT_SCHEMA,
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "recorded_by": "nba.train.run_training.build_data_fingerprint",
        "tool": "Back-End/scripts/data_manifest.py::file_record",
        "checked_at_load": list(provenance.CHEAP_FINGERPRINT_FIELDS),
        "recorded_only": list(provenance.BUILD_ONLY_FINGERPRINT_FIELDS),
        "why_not_hashed_at_load": (
            "the fingerprinted inputs are about 346 MB, so re-hashing them on "
            "every process start would add seconds to each one to re-derive a "
            "value that changes only when size or modification time does"),
        provenance.DELTA_POINTER_KEY: delta_build,
        "scan_seconds": seconds,
        "scanned_bytes": scanned,
        "files": files,
    }
    if verbose:
        present = [k for k, v in files.items() if not v.get("absent")]
        print(f"  data fingerprint: {len(present)} input files, "
              f"{scanned / 1e6:.1f} MB hashed in {seconds:.1f}s"
              + (f", delta {delta_build}" if delta_build else ""))
        for key in sorted(present):
            rec = files[key]
            print(f"    {key:34s} {str(rec.get('sha256'))[:12]}  "
                  f"{rec.get('rows')} rows")
    return payload


def _write_backtest_artifacts(out, build_id, d, serving, meta, scored):
    """Emit track_record.json and probability_intervals.json into the build.

    `scored` is a sequence of (name, test_seasons, y, p) for each walk-forward
    pass already run, holdout first when it was opened. Nothing is refitted and
    the holdout is not reopened: these are the predictions that pass already
    produced, joined back to the games they were made for.
    """
    names = backtest.team_identity(serving)
    snapshot = str(meta.get("state_as_of") or "")[:10] or None
    segments, by_name = [], {}
    for name, seasons, y, p in scored:
        seg = backtest.align_segment(name, d, seasons, y, p, team_names=names)
        segments.append(seg)
        by_name[name] = seg
        print(f"  backtest segment {name}: {len(seg['y']):,} games joined to "
              f"their teams and dates")

    record = track_record.build_track_record(
        segments, build_id, protocol=backtest_artifacts.protocol_record(),
        data_snapshot_end=snapshot)
    backtest_artifacts.write_json(out, backtest_artifacts.TRACK_RECORD_FILENAME,
                                  record)

    # The interval report is built on the holdout when there is one, because a
    # coverage claim has to be made on seasons no decision was taken on.
    primary = by_name.get("holdout") or segments[0]
    others = [(s["name"], s["y"], s["p"], s["season"])
              for s in segments if s["name"] != primary["name"]]
    report = intervals.build_interval_report(
        primary["name"], primary["y"], primary["p"], primary["season"],
        build_id, other_segments=others,
        provenance={"from": "walk-forward per-game predictions",
                    "segment": primary["name"]})
    backtest_artifacts.write_json(out, backtest_artifacts.INTERVALS_FILENAME,
                                  report)

    v = report["verdict"]
    print(f"  wrote {backtest_artifacts.TRACK_RECORD_FILENAME} and "
          f"{backtest_artifacts.INTERVALS_FILENAME}")
    print(f"  interval verdict: {v['decision']}  (measured coverage "
          f"{v['measured_coverage']} against {v['nominal']} nominal over "
          f"{v['pairs']} bucket-season pairs)")
    if not v["render_interval_in_ui"]:
        print("  no interval may be drawn: " + v["reason"])


def _calibration_record(d, cal, ssn, complete_season: bool) -> dict:
    """What the shipped Platt calibrator was actually fitted on.

    `metadata.json` recorded `calibration_season` and nothing else, so a reader
    could not tell whether that season contributed 210 games or 1,230. Every
    consumer of this block treats it as optional, because the four bundles
    already on disk were written before it existed.

    `from_date` and `to_date` are the first and last tipoff in the calibration
    rows, which is the span a reader needs to judge "seven weeks" against "a
    season". They are formatted as plain dates, and are None when the frame
    carries no usable date column rather than guessed at.
    """
    n = int(cal.sum())
    season = int(ssn[cal].max()) if n else None
    lo = hi = None
    if n and "dt" in getattr(d, "columns", ()):
        dts = pd.to_datetime(d.loc[cal, "dt"], errors="coerce").dropna()
        if len(dts):
            lo = str(dts.min().date())
            hi = str(dts.max().date())
    return {
        "season": season,
        "n_games": n,
        "from_date": lo,
        "to_date": hi,
        "is_complete_season": bool(complete_season),
        "min_games_threshold": MIN_CALIBRATION_GAMES,
        "note": ("the Platt calibrator shipped in this bundle was fitted on "
                 "these games only. Every fold in metrics.json calibrated on a "
                 "complete prior season, so the calibration gap reported there "
                 "describes that construction and not necessarily this one"),
    }


def main(open_holdout: bool = True):
    spec = default_spec()
    print("=" * 74)
    print("NBA GAME PREDICTOR, TRAINING")
    print("=" * 74)
    print(f"Features ({len(spec.features)}): {', '.join(spec.names)}")

    df = build_training_frame()

    # The as_of gate, once, over the WHOLE frame (round 2, section 8B).
    # `leakcheck.as_of_violations` was written for the check
    # docs/ARCHITECTURE_PLAN.md step 9 specified and then called from nowhere
    # for two review rounds. It is called here, before a single fold is fitted,
    # and it is a SystemExit rather than a warning: a state row dated at or
    # after the tipoff it informs is the D1 defect class itself, and there is
    # no version of "train anyway" that is worth having.
    as_of = training_frame_as_of_report(df)
    print("  as_of gate             " + repr(as_of["violations"])
          + " over " + f"{as_of['rows']:,}" + " rows")
    if not as_of["clean"]:
        raise SystemExit(
            "LEAKAGE GATE: the training frame carries " + repr(as_of)
            + ". A state row dated at or after the tipoff it informs means the "
              "feature saw the game it is predicting. Refusing to train.")
    print(f"Games: {len(df):,}  seasons {df.season_start.min()}-{df.season_start.max()}")

    # ---------- Validation block (all decisions were made here) ----------
    print(f"\nVALIDATION {config.VALIDATION_SEASONS[0]}-{config.VALIDATION_SEASONS[-1]}")
    val_rows, yv, pv, elo_v = walk_forward(df, spec, list(config.VALIDATION_SEASONS))
    val = evaluate(yv, pv, "validation")
    val_elo = evaluate(yv, elo_v, "elo")
    print(f"  pooled: ll {val['log_loss']:.4f}  acc {val['accuracy']:.4f}  "
          f"auc {val['auc']:.4f}  ece {val['ece']:.4f}")

    # ---------- Holdout: opened exactly once ----------
    hold = hold_elo = ship = None
    yh = ph = None
    if open_holdout:
        print(f"\nHOLDOUT {config.HOLDOUT_SEASONS[0]}-{config.HOLDOUT_SEASONS[-1]}  (opened once)")
        h_rows, yh, ph, elo_h = walk_forward(df, spec, list(config.HOLDOUT_SEASONS))
        hold = evaluate(yh, ph, "holdout")
        hold_elo = evaluate(yh, elo_h, "elo_holdout")
        base = evaluate(yh, np.full_like(ph, yh.mean()), "always_home")
        print("\n  BASELINE LADDER on the holdout:")
        print(f"    always-home       ll {base['log_loss']:.4f}  acc {base['accuracy']:.4f}")
        print(f"    raw Elo formula   ll {hold_elo['log_loss']:.4f}  acc {hold_elo['accuracy']:.4f}")
        print(f"    MODEL             ll {hold['log_loss']:.4f}  acc {hold['accuracy']:.4f}  "
              f"auc {hold['auc']:.4f}  ece {hold['ece']:.4f}")
        print(f"    brier skill vs base  {hold['brier_skill']:.4f}")

        # The acceptance comparison, with its uncertainty, and the verdict.
        #
        # This used to be a banner printing PASS or FAIL for two thresholds
        # that nothing ever read again, above a pointer flip that happened
        # regardless. A repository-wide grep for either name returned only
        # those lines. The thresholds are now named TARGET_HOLDOUT_* because
        # that is what they are, the comparison carries both standard errors so
        # a reader can see whether a miss is resolvable at all, and
        # `ship_decision` is written into metadata.json below so the build
        # carries its own decision rather than leaving it in a console
        # scrollback. See nba/config.py for why this is reported rather than
        # enforced, and why the numbers are NOT widened to something the model
        # clears.
        #
        # `yh` and `ph` are the predictions this walk-forward pass already
        # produced. Passing them here opens no holdout and rescores nothing; it
        # is what makes the per-game standard error computable at all.
        ship = release.acceptance_report(hold, per_season=h_rows,
                                         holdout_elo=hold_elo, y=yh, p=ph)
        print("")
        for line in release.acceptance_lines(ship):
            print(line)
        if ship["binding_condition"]["passed"] is False:
            raise SystemExit("Model does not beat the raw Elo formula, so it has "
                             "learned nothing.")

    # ---------- Final fit on everything available ----------
    print("\nFitting shipped model on all seasons through "
          f"{int(df.season_start.max())}...")
    # `build_for`, not `build_design_matrix`: walk_forward already built this
    # exact matrix for this exact frame and spec twice, and the pure builder
    # costs 1.048 s per pass over 49,524 rows. The cache is content addressed,
    # so this is the same object only when the frame and the spec really are
    # the same. See nba/features/design_matrix.py.
    build = build_for(df, spec, label="final fit")
    X, keep = build.X, build.keep
    d = df.loc[keep].reset_index(drop=True); X = X[keep]
    ssn = d.season_start.to_numpy(int)
    reg = (d.game_class == config.CLASS_REGULAR).to_numpy()
    last = int(ssn.max())

    tr = reg & (ssn >= config.TRAIN_FROM_SEASON) & (ssn <= last - 1)
    cal = reg & (ssn == last)
    calibration_season_is_complete = False
    if cal.sum() < MIN_CALIBRATION_GAMES:     # partial final season -> calibrate on the prior one
        cal = reg & (ssn == last - 1)
        tr = reg & (ssn >= config.TRAIN_FROM_SEASON) & (ssn <= last - 2)
        calibration_season_is_complete = True

    # ---------- The feature report, and the gate on it ----------
    # Measured on the rows this model is fitted and calibrated on, which is the
    # only slice the numbers mean anything about: over the whole frame the
    # imputation rates are 26 percent because no player data exists before
    # 1996, and over the fitted rows they are 1.4455 and 4.0894 percent. The
    # hard gate runs BEFORE the fit, so an obviously-broken build costs no
    # training time and writes no artifact. See nba/features/feature_report.py
    # for every threshold and what it was measured against.
    fit_rows = np.zeros(len(df), dtype=bool)
    fit_rows[np.flatnonzero(keep)[tr | cal]] = True
    rows_basis = (f"regular-season games {config.TRAIN_FROM_SEASON} to "
                  f"{int(ssn[cal].max())}, the rows this build fits and "
                  f"calibrates on")
    report = freport.build_feature_report(build.select(fit_rows), spec,
                                          rows_basis=rows_basis)
    prev = freport.previous_report()
    verdict = freport.gate(report, prev)
    print("\nFEATURE REPORT")
    for line in freport.render(report, verdict):
        print(line)
    if not verdict.ok:
        raise SystemExit(
            "Feature gate FAILED, so nothing was fitted and nothing was "
            "written:\n  " + "\n  ".join(verdict.hard))

    w = 0.5 ** ((last - ssn[tr]) / config.RECENCY_HALFLIFE_SEASONS)
    model, platt = fit_fold(X[tr], d.h_win.to_numpy(int)[tr], w,
                            X[cal], d.h_win.to_numpy(int)[cal])
    calibration = _calibration_record(d, cal, ssn,
                                      complete_season=calibration_season_is_complete)
    print(f"  train n={int(tr.sum()):,}  calibration n={calibration['n_games']:,}"
          f"  season {calibration['season']}"
          f"  {calibration['from_date']} to {calibration['to_date']}")
    if not calibration["is_complete_season"]:
        print("  NOTE: the shipped calibrator is fitted on a season still in "
              "progress. Every evaluated fold calibrated on a complete prior "
              "season, so no measurement in metrics.json describes this "
              "calibrator. metadata.json records calibration_n so a reader "
              "can see that.")

    # ---------- Artifacts ----------
    build_id = _bundle_id(spec, int(tr.sum()))
    out = paths.ARTIFACTS / build_id
    paths.ensure_dir(out)

    lr = model.named_steps["logisticregression"]
    sc = model.named_steps["standardscaler"]

    # The feature report, written with the build id it belongs to, and the
    # observed training range carried into the spec. Both are ADDITIVE: an
    # older feature_spec.json without the two new keys still loads, and
    # nba/features/state_store.py::feature_spec_mismatches compares only the
    # per-feature semantic fields.
    report["build_id"] = build_id
    freport.write_report(out, report)
    observed = observed_range_record(freport.observed_ranges(report),
                                     report["n_rows_kept"], rows_basis)
    imputation = {
        "measured_by": "nba.features.assemble.MatrixBuild.imputation_rate",
        "rows_basis": rows_basis,
        "n_rows": report["n_rows_kept"],
        "rate": freport.imputation_rates(report),
    }
    (out / "feature_spec.json").write_text(
        json.dumps(spec.to_json(observed=observed, imputation=imputation),
                   indent=2), encoding="utf-8")

    print("Building serving state...")
    serving = build_serving_state()

    # The text bundle, and nothing else. It is checksummed, it fails closed on
    # a mismatch, and loading it executes no pickle.
    #
    # model.pkl, calibrator.pkl and team_state.pkl are no longer written. They
    # were tracked in git so that a fresh clone could serve, which meant a pull
    # request could swap one and have its code run on the CI runner at the next
    # unpickle. Every retained build that has a serving state has been
    # converted, parity on the served probability is measured at 1.665e-16, and
    # nba/api/bundle.py prefers these two files. It still READS the pickles, so
    # an older unconverted build loads, and it says loudly that it is doing so.
    card = bundle_format.model_card_from_estimators(
        model, platt, build_id=build_id, feature_names=list(spec.names),
        model_name=f"logistic_l2_C{config.LOGIT_C}+platt",
        created_utc=datetime.now(timezone.utc).isoformat(),
        provenance={"written_by": "nba.train.run_training"})
    bundle_format.write_model_card(out, card)
    bundle_format.write_serving_state(out, serving, build_id=build_id)

    # What this model was built from. Wrapped, because a fingerprint is a
    # provenance record and the model is the product: a failure to hash must
    # not cost a trained build. A build with no fingerprint is a legal build
    # and the loader treats its absence as silence, not as a problem.
    print("Fingerprinting the input data...")
    try:
        data_fingerprint = build_data_fingerprint()
    except Exception as exc:                       # noqa: BLE001 - see above
        print(f"  WARNING: no data fingerprint recorded "
              f"({type(exc).__name__}: {exc})")
        print("  The bundle is unaffected, but nothing will tie it to its "
              "inputs.")
        data_fingerprint = None

    metrics = {"validation": val, "validation_elo": val_elo,
               "validation_per_season": val_rows}
    if hold:
        metrics.update({"holdout": hold, "holdout_elo": hold_elo,
                        "holdout_per_season": h_rows})
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    meta = {
        "build_id": build_id,
        "model": f"logistic_l2_C{config.LOGIT_C}+platt",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "feature_names": list(spec.names),
        "feature_count": len(spec.names),
        "spec_hash": hashlib.sha256("|".join(spec.names).encode()).hexdigest()[:16],
        "coefficients": {n: float(c) for n, c in zip(spec.names, lr.coef_[0])},
        "intercept": float(lr.intercept_[0]),
        "scaler_mean": {n: float(m) for n, m in zip(spec.names, sc.mean_)},
        "scaler_scale": {n: float(s) for n, s in zip(spec.names, sc.scale_)},
        "train_window": {"from_season": config.TRAIN_FROM_SEASON,
                         "to_season": int(ssn[tr].max()), "n_games": int(tr.sum())},
        "calibration_season": int(ssn[cal].max()),
        # The rest of the calibration provenance. `calibration_season` alone
        # cannot distinguish 210 games from 1,230, and the shipped calibrator
        # is the one object in the bundle that no measurement describes.
        "calibration_n": calibration["n_games"],
        "calibration_window": {"from_date": calibration["from_date"],
                               "to_date": calibration["to_date"]},
        "calibration_is_complete_season": calibration["is_complete_season"],
        "calibration_note": calibration["note"],
        # The measured in-support range, in the file the serving loader already
        # reads, so the out-of-support check can prefer a fact over the
        # four-sigma stand-in without a loader change. Absent from every bundle
        # built before this key existed, which is what spec.support_range's
        # fallback is for.
        OBSERVED_RANGE_KEY: observed,
        IMPUTATION_KEY: imputation,
        "state_as_of": max(t["as_of"] for t in serving["teams"].values()),
        "latest_season": serving["latest_season"],
        "notes": [
            "availability is projected from prior-5-game participation; there is no injury feed in this dataset",
            "rotation continuity was measured and DROPPED: paired delta -0.00013 logloss (SE 0.00013)",
            "no stint or lineup data exists, so true on/off chemistry is not computable",
        ],
    }
    if data_fingerprint is not None:
        meta[provenance.FINGERPRINT_KEY] = data_fingerprint

    # WHAT CODE MADE THIS BUILD. The first question in any incident, and until
    # now the repository could not answer it: metadata.json carried no commit,
    # no dirty flag, no config hash and no library versions, while the only
    # hash in the build id was over the feature spec and read exactly like a
    # git short sha without being one. All four are recorded here, the build id
    # is taken apart beside them, and every build that predates this carries
    # `nba.release.CODE_IDENTITY_ABSENT` when read through
    # `nba.release.describe_code_identity`, so an absence reads as an absence.
    #
    # Wrapped for the same reason the data fingerprint is: provenance must not
    # cost a trained model. A build with no code identity is a legal build and
    # every reader treats it as not recorded.
    try:
        meta[release.CODE_IDENTITY_KEY] = release.code_identity()
        meta["build_id_parts"] = bundle_id_parts(build_id, spec, int(tr.sum()))
    except Exception as exc:                       # noqa: BLE001 - see above
        print(f"  WARNING: no code identity recorded "
              f"({type(exc).__name__}: {exc})")
        print("  The bundle is unaffected, but nothing will tie it to a commit.")

    # The build's own ship decision: what it measured, what it was aiming at,
    # how big the difference is in standard errors, and the verdict. Written
    # here so a build can be asked later why it shipped.
    if ship is not None:
        meta[release.SHIP_DECISION_KEY] = ship
    else:
        meta[release.SHIP_DECISION_KEY] = {
            "decision": "not assessed",
            "decision_reason": ("the holdout was not opened on this run, so "
                                "there is no holdout measurement to compare "
                                "against the targets"),
            "recorded_by": "nba.train.run_training",
        }
    (out / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    # ---------- Backtest artifacts (optional, never fatal) ----------
    # The realized track record and the bucket-coverage report, from the
    # walk-forward predictions already in hand. No refit: the identity of each
    # scored game is recovered from the same frame the walk-forward used, and
    # the join is asserted against the outcome vector before anything is
    # written (nba/evaluate/backtest.py).
    #
    # Wrapped, and deliberately: these two files are reporting, the model is
    # the product, and a defect in reporting must not cost a trained build or
    # block the promotion below. A build without them is a legal build and
    # every consumer treats them as optional. The failure prints loudly
    # instead, and `python -m nba.evaluate <build_id>` can rebuild what it can
    # from metrics.json afterwards.
    try:
        scored = ((("holdout", list(config.HOLDOUT_SEASONS), yh, ph),) if hold
                  else ())
        scored += (("validation", list(config.VALIDATION_SEASONS), yv, pv),)
        _write_backtest_artifacts(out, build_id, d, serving, meta, scored)
    except Exception as exc:                        # noqa: BLE001 - see above
        print(f"\n  WARNING: backtest artifacts not written ({type(exc).__name__}: {exc})")
        print("  The model bundle is unaffected. Rebuild what is recoverable with")
        print(f"  `python -m nba.evaluate {build_id}`.")

    # VERIFY, THEN PROMOTE. The sequence used to be write, write, write, flip,
    # with nothing between the last write and the flip: a corrupt payload, a
    # spec drift or an empty serving state became CURRENT and was discovered at
    # the next process start, by whoever started the server. `release.promote`
    # constructs the bundle through the real loader, runs the health probe
    # through the real serving path, and requires the same home team against
    # the weakest and the strongest opponent to give two different
    # probabilities, which is the signature of the original away-team-ignored
    # defect. On any failure it raises, CURRENT is left exactly where it was,
    # and this run exits non-zero naming the build so it can be inspected.
    #
    # The build directory is NOT removed on a failed verification: a bundle
    # that failed its checks is the evidence, and nothing in this project
    # deletes an artifact.
    try:
        release.promote(build_id, reason="written by nba.train.run_training",
                        verbose=True)
    except release.ReleaseError as exc:
        print(str(exc))
        raise SystemExit(
            "the new build did not verify, so artifacts/CURRENT was not "
            "changed. The build is on disk at artifacts/" + build_id
            + " for inspection: `python -m nba.release verify " + build_id
            + "`.") from exc

    print(f"\nWrote artifacts/{build_id}/  and promoted to CURRENT")
    print("\nCoefficients (standardised, log-odds per SD):")
    for n, c in sorted(meta["coefficients"].items(), key=lambda kv: -abs(kv[1])):
        print(f"    {n:14s} {c:+.4f}")
    return build_id


if __name__ == "__main__":
    main()
