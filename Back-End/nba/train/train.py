"""Walk-forward training with Platt calibration.

Protocol, and the reasons it is this strict:

  DEVELOPMENT  season <= 2012   free exploration
  VALIDATION   2013-2020        every hyperparameter / feature / model decision
  HOLDOUT      2021-2024        opened exactly once

For test season s: fit on regular-season games from 2000 through s-2, fit the
Platt calibrator on season s-1 ONLY, then score season s once.

FORBIDDEN, all of which the old pipeline did:
  * eval_set on the test fold
  * best-of-N selection by test accuracy
  * any imputation or variance screen computed before the split
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .. import config, paths
from ..features.assemble import build_training_frame
from ..features.design_matrix import matrix_for
from ..features.spec import default_spec
from .evaluate import evaluate, log_loss

EPS = 1e-9


def _logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def fit_fold(Xtr, ytr, wtr, Xcal, ycal):
    model = make_pipeline(
        StandardScaler(),
        # l2 is the default; naming it explicitly is deprecated in sklearn 1.8+.
        LogisticRegression(C=config.LOGIT_C, max_iter=3000, solver="lbfgs"),
    )
    model.fit(Xtr, ytr, logisticregression__sample_weight=wtr)

    platt = None
    if Xcal is not None and len(Xcal) > 50:
        raw = model.predict_proba(Xcal)[:, 1]
        platt = LogisticRegression(C=1e6, max_iter=1000)
        platt.fit(_logit(raw).reshape(-1, 1), ycal)
    return model, platt


def apply_model(model, platt, X):
    p = model.predict_proba(X)[:, 1]
    if platt is not None:
        p = platt.predict_proba(_logit(p).reshape(-1, 1))[:, 1]
    return p


def walk_forward(df, spec, test_seasons, train_from=config.TRAIN_FROM_SEASON,
                 halflife=config.RECENCY_HALFLIFE_SEASONS, calibrate=True,
                 verbose=True, require_all_rows=True):
    """One fit per test season. Returns (per-season rows, pooled y, pooled p).

    `matrix_for` replaces a bare `matrix_from_frame` for two reasons, both in
    nba/features/design_matrix.py: it accounts for the rows the matrix could not
    build instead of dropping them silently, and it builds the matrix once per
    (frame content, spec) instead of once per call.
    """
    X_all, keep = matrix_for(df, spec, label=f"walk_forward {test_seasons[0]}"
                             f"-{test_seasons[-1]}" if test_seasons else "walk_forward",
                             require_all_rows=require_all_rows, verbose=verbose)
    d = df.loc[keep].reset_index(drop=True)
    X_all = X_all[keep]
    y_all = d.h_win.to_numpy(int)
    ssn = d.season_start.to_numpy(int)
    reg = (d.game_class == config.CLASS_REGULAR).to_numpy()

    rows, ys, ps, elo_ps = [], [], [], []
    for s in test_seasons:
        tr = reg & (ssn >= train_from) & (ssn <= s - 2)
        cal = reg & (ssn == s - 1)
        te = reg & (ssn == s)
        if tr.sum() < 500 or te.sum() < 100:
            continue

        w = 0.5 ** ((s - 1 - ssn[tr]) / halflife)
        model, platt = fit_fold(X_all[tr], y_all[tr], w,
                                X_all[cal] if calibrate else None,
                                y_all[cal] if calibrate else None)
        p = apply_model(model, platt, X_all[te])
        m = evaluate(y_all[te], p, label=str(s))
        m["n_train"] = int(tr.sum())
        rows.append(m)
        ys.append(y_all[te]); ps.append(p)
        elo_ps.append(d.loc[te, "elo_p"].to_numpy())
        if verbose:
            print(f"    {s}  n={m['n']:5d}  ll={m['log_loss']:.4f}  "
                  f"brier={m['brier']:.4f}  acc={m['accuracy']:.4f}  "
                  f"(home {m['always_home']:.4f})  ece={m['ece']:.4f}")

    return rows, np.concatenate(ys), np.concatenate(ps), np.concatenate(elo_ps)


def summarize(rows, name):
    ll = np.array([r["log_loss"] for r in rows])
    acc = np.array([r["accuracy"] for r in rows])
    br = np.array([r["brier"] for r in rows])
    return {"name": name, "seasons": len(rows),
            "log_loss_mean": round(float(ll.mean()), 4), "log_loss_sd": round(float(ll.std()), 4),
            "brier_mean": round(float(br.mean()), 4),
            "accuracy_mean": round(float(acc.mean()), 4),
            "always_home_mean": round(float(np.mean([r["always_home"] for r in rows])), 4)}
