"""Metrics. Log loss and Brier lead; accuracy is reported last and always beside
that fold's OWN always-home rate, because the home-win base rate is
non-stationary (0.600 in 1985+, 0.5516 in 2020+). A single hardcoded baseline
would flatter or damn the model depending on the era it was tested in.
"""
from __future__ import annotations

import numpy as np

EPS = 1e-12


def log_loss(y, p):
    p = np.clip(np.asarray(p, dtype=float), EPS, 1 - EPS)
    y = np.asarray(y, dtype=float)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def brier(y, p):
    return float(np.mean((np.asarray(p, float) - np.asarray(y, float)) ** 2))


def accuracy(y, p, thresh=0.5):
    return float(((np.asarray(p, float) > thresh).astype(int) == np.asarray(y, int)).mean())


def auc(y, p):
    y = np.asarray(y, int); p = np.asarray(p, float)
    n_pos, n_neg = int(y.sum()), int((1 - y).sum())
    if n_pos == 0 or n_neg == 0:
        return float("nan")
    order = np.argsort(p, kind="mergesort")
    ranks = np.empty(len(p), dtype=float)
    sp = p[order]
    i = 0
    r = np.arange(1, len(p) + 1, dtype=float)
    while i < len(sp):                      # average ranks within ties
        j = i
        while j + 1 < len(sp) and sp[j + 1] == sp[i]:
            j += 1
        ranks[order[i:j + 1]] = r[i:j + 1].mean()
        i = j + 1
    return float((ranks[y == 1].sum() - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg))


def reliability(y, p, n_bins=10):
    """Equal-width bins. Returns (rows, ECE)."""
    y = np.asarray(y, float); p = np.asarray(p, float)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    rows, ece, n = [], 0.0, len(y)
    for k in range(n_bins):
        lo, hi = edges[k], edges[k + 1]
        m = (p >= lo) & (p < hi) if k < n_bins - 1 else (p >= lo) & (p <= hi)
        cnt = int(m.sum())
        if cnt == 0:
            continue
        pm, om = float(p[m].mean()), float(y[m].mean())
        rows.append({"bin_low": round(lo, 2), "bin_high": round(hi, 2),
                     "predicted_mean": round(pm, 4), "observed_rate": round(om, 4), "n": cnt})
        ece += cnt / n * abs(pm - om)
    return rows, float(ece)


def evaluate(y, p, label=""):
    y = np.asarray(y, int); p = np.asarray(p, float)
    base = float(y.mean())
    rel, ece = reliability(y, p)
    bs = brier(y, p)
    bs_base = brier(y, np.full_like(p, base))
    return {
        "label": label,
        "n": int(len(y)),
        "log_loss": round(log_loss(y, p), 4),
        "brier": round(bs, 4),
        "brier_skill": round(1.0 - bs / bs_base, 4) if bs_base > 0 else float("nan"),
        "ece": round(ece, 4),
        "auc": round(auc(y, p), 4),
        "accuracy": round(accuracy(y, p), 4),
        "always_home": round(base, 4),
        "reliability": rel,
    }
