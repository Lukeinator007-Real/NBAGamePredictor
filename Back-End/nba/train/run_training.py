"""Training entry point. Evaluates, then fits the shipped model and writes artifacts.

Run:  python -m nba.train.run_training
"""
from __future__ import annotations

import hashlib
import json
import pickle
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from .. import bundle_format, config, paths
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


def main(open_holdout: bool = True):
    spec = default_spec()
    print("=" * 74)
    print("NBA GAME PREDICTOR -- TRAINING")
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
            raise SystemExit("Model does not beat the raw Elo formula -- it has learned nothing.")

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
    if cal.sum() < 200:                       # partial final season -> calibrate on the prior one
        cal = reg & (ssn == last - 1)
        tr = reg & (ssn >= config.TRAIN_FROM_SEASON) & (ssn <= last - 2)
    w = 0.5 ** ((last - ssn[tr]) / config.RECENCY_HALFLIFE_SEASONS)
    model, platt = fit_fold(X[tr], d.h_win.to_numpy(int)[tr], w,
                            X[cal], d.h_win.to_numpy(int)[cal])
    print(f"  train n={int(tr.sum()):,}  calibration n={int(cal.sum()):,}")

    # ---------- Artifacts ----------
    build_id = _bundle_id(spec, int(tr.sum()))
    out = paths.ARTIFACTS / build_id
    paths.ensure_dir(out)

    lr = model.named_steps["logisticregression"]
    sc = model.named_steps["standardscaler"]

    with open(out / "model.pkl", "wb") as f:
        pickle.dump(model, f)
    with open(out / "calibrator.pkl", "wb") as f:
        pickle.dump(platt, f)
    (out / "feature_spec.json").write_text(json.dumps(spec.to_json(), indent=2), encoding="utf-8")

    print("Building serving state...")
    serving = build_serving_state()
    with open(out / "team_state.pkl", "wb") as f:
        pickle.dump(serving, f)

    # Write the text bundle beside the pickles. This is what the API actually
    # loads: it is checksummed, fails closed, and loading it executes no pickle.
    # Both formats are written for now so that a pointer flip back to a build
    # that predates this change still works; once every retained build has been
    # converted, the three pickle writes above come out.
    card = bundle_format.model_card_from_estimators(
        model, platt, build_id=build_id, feature_names=list(spec.names),
        model_name=f"logistic_l2_C{config.LOGIT_C}+platt",
        created_utc=datetime.now(timezone.utc).isoformat(),
        provenance={"written_by": "nba.train.run_training"})
    bundle_format.write_model_card(out, card)
    bundle_format.write_serving_state(out, serving, build_id=build_id)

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
        "state_as_of": max(t["as_of"] for t in serving["teams"].values()),
        "latest_season": serving["latest_season"],
        "notes": [
            "availability is projected from prior-5-game participation; there is no injury feed in this dataset",
            "rotation continuity was measured and DROPPED: paired delta -0.00013 logloss (SE 0.00013)",
            "no stint or lineup data exists, so true on/off chemistry is not computable",
        ],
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
