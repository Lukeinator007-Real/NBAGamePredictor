"""Training entry point. Evaluates, then fits the shipped model and writes artifacts.

Run:  python -m nba.train.run_training
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .. import bundle_format, config, paths
from ..api import bundle as api_bundle
from ..evaluate import artifacts as backtest_artifacts
from ..evaluate import backtest, intervals, track_record
from ..features.assemble import build_training_frame, matrix_from_frame
from ..features.spec import default_spec
from ..features.state_store import build_serving_state
from .evaluate import evaluate, log_loss
from .train import apply_model, fit_fold, walk_forward


def _bundle_id(spec, n_games):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    h = hashlib.sha256(("|".join(spec.names) + f"|{n_games}").encode()).hexdigest()[:7]
    return f"{stamp}_{h}"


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

    Imported here and not at module scope: a training run can want it, the
    serving path never does, and the load-time check is deliberately built so
    that nothing on the serving side needs this file at all.
    """
    scripts = str(paths.BACKEND / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import data_manifest                      # noqa: PLC0415 - see docstring
    return data_manifest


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

    delta_build = api_bundle.read_delta_build(updates_dir)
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
        "schema": api_bundle.FINGERPRINT_SCHEMA,
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "recorded_by": "nba.train.run_training.build_data_fingerprint",
        "tool": "Back-End/scripts/data_manifest.py::file_record",
        "checked_at_load": list(api_bundle.CHEAP_FINGERPRINT_FIELDS),
        "recorded_only": list(api_bundle.BUILD_ONLY_FINGERPRINT_FIELDS),
        "why_not_hashed_at_load": (
            "the fingerprinted inputs are about 346 MB, so re-hashing them on "
            "every process start would add seconds to each one to re-derive a "
            "value that changes only when size or modification time does"),
        api_bundle.DELTA_POINTER_KEY: delta_build,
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
    print(f"Games: {len(df):,}  seasons {df.season_start.min()}-{df.season_start.max()}")

    # ---------- Validation block (all decisions were made here) ----------
    print(f"\nVALIDATION {config.VALIDATION_SEASONS[0]}-{config.VALIDATION_SEASONS[-1]}")
    val_rows, yv, pv, elo_v = walk_forward(df, spec, list(config.VALIDATION_SEASONS))
    val = evaluate(yv, pv, "validation")
    val_elo = evaluate(yv, elo_v, "elo")
    print(f"  pooled: ll {val['log_loss']:.4f}  acc {val['accuracy']:.4f}  "
          f"auc {val['auc']:.4f}  ece {val['ece']:.4f}")

    # ---------- Holdout: opened exactly once ----------
    hold = hold_elo = None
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

        ok_ll = hold["log_loss"] <= config.MAX_HOLDOUT_LOGLOSS
        ok_acc = hold["accuracy"] >= config.MIN_HOLDOUT_ACCURACY
        beats_elo = hold["log_loss"] < hold_elo["log_loss"]
        print(f"\n  GATES: logloss<={config.MAX_HOLDOUT_LOGLOSS} {'PASS' if ok_ll else 'FAIL'}"
              f" | acc>={config.MIN_HOLDOUT_ACCURACY} {'PASS' if ok_acc else 'FAIL'}"
              f" | beats raw Elo {'PASS' if beats_elo else 'FAIL'}")
        if not beats_elo:
            raise SystemExit("Model does not beat the raw Elo formula, so it has "
                             "learned nothing.")

    # ---------- Final fit on everything available ----------
    print("\nFitting shipped model on all seasons through "
          f"{int(df.season_start.max())}...")
    X, keep = matrix_from_frame(df, spec)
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

    (out / "feature_spec.json").write_text(json.dumps(spec.to_json(), indent=2), encoding="utf-8")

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
        "state_as_of": max(t["as_of"] for t in serving["teams"].values()),
        "latest_season": serving["latest_season"],
        "notes": [
            "availability is projected from prior-5-game participation; there is no injury feed in this dataset",
            "rotation continuity was measured and DROPPED: paired delta -0.00013 logloss (SE 0.00013)",
            "no stint or lineup data exists, so true on/off chemistry is not computable",
        ],
    }
    if data_fingerprint is not None:
        meta[api_bundle.FINGERPRINT_KEY] = data_fingerprint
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

    # Atomic promotion; rollback is a pointer flip and deletes nothing.
    ptr = paths.ARTIFACTS / "CURRENT"
    tmp = paths.ARTIFACTS / "CURRENT.tmp"
    tmp.write_text(build_id, encoding="utf-8")
    import os
    os.replace(tmp, ptr)

    print(f"\nWrote artifacts/{build_id}/  and promoted to CURRENT")
    print("\nCoefficients (standardised, log-odds per SD):")
    for n, c in sorted(meta["coefficients"].items(), key=lambda kv: -abs(kv[1])):
        print(f"    {n:14s} {c:+.4f}")
    return build_id


if __name__ == "__main__":
    main()
