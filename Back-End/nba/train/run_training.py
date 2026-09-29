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

from .. import config, paths
from ..features.assemble import build_training_frame, matrix_from_frame
from ..features.spec import default_spec
from ..features.state_store import build_serving_state
from .evaluate import evaluate, log_loss
from .train import apply_model, fit_fold, walk_forward


def _bundle_id(spec, n_games):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    h = hashlib.sha256(("|".join(spec.names) + f"|{n_games}").encode()).hexdigest()[:7]
    return f"{stamp}_{h}"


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
