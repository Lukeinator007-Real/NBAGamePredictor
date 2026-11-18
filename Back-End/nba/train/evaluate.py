"""Metrics. Log loss and Brier lead; accuracy is reported last and always beside
that fold's OWN always-home rate, because the home-win base rate is
non-stationary (0.600 in 1985+, 0.5516 in 2020+). A single hardcoded baseline
would flatter or damn the model depending on the era it was tested in.

Every headline metric is returned WITH a standard error, because a point
estimate printed to four decimals is a claim about four digits and this model
resolves two of them. The four standard errors are each the textbook one for
the statistic, and each is a per-game quantity over the fold being scored:

  log loss   the sample standard deviation of the per-game log loss, over
             sqrt(n). Log loss is a mean of n per-game terms, so this is just
             the standard error of that mean.
  Brier      the same construction over the per-game squared errors.
  accuracy   the binomial standard error sqrt(a(1-a)/n). Where a Wilson
             interval is wanted rather than a symmetric one, use
             `nba.evaluate.wilson`: the serving path prefers the Wilson bounds
             already stored in track_record.json over recomputing anything, so
             the project states accuracy's uncertainty one way only.
  AUC        Hanley and McNeil (1982), which is the standard error of the
             Mann-Whitney statistic this `auc` already computes.

These are sampling errors over the games in the fold. They are NOT the
season-to-season spread, which is a larger and different quantity: see the
per-season rows the walk-forward emits, and `nba.experiments.paired` for the
paired-by-season test that treats seasons as the unit.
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


def _se_of_mean(values):
    """Standard error of the mean of a per-game vector, ddof=1.

    Zero for fewer than two observations: with one game there is no dispersion
    to measure and inventing one would be the fabricated width this project
    refuses elsewhere.
    """
    v = np.asarray(values, dtype=float)
    if v.size < 2:
        return 0.0
    return float(v.std(ddof=1) / np.sqrt(v.size))


def log_loss_se(y, p):
    """Standard error of the log loss, from the per-game log loss terms."""
    p = np.clip(np.asarray(p, dtype=float), EPS, 1 - EPS)
    y = np.asarray(y, dtype=float)
    return _se_of_mean(-(y * np.log(p) + (1 - y) * np.log(1 - p)))


def brier_se(y, p):
    """Standard error of the Brier score, from the per-game squared errors."""
    return _se_of_mean((np.asarray(p, float) - np.asarray(y, float)) ** 2)


def accuracy_se(y, p, thresh=0.5):
    """Binomial standard error of the accuracy, sqrt(a(1-a)/n)."""
    y = np.asarray(y, int)
    n = int(y.size)
    if n == 0:
        return float("nan")
    a = accuracy(y, p, thresh)
    return float(np.sqrt(max(a * (1.0 - a), 0.0) / n))


def auc_se(y, p):
    """Hanley and McNeil (1982) standard error of the AUC.

    A is the AUC itself; Q1 and Q2 are the probabilities that two randomly
    drawn positives both outrank a negative, and that a positive outranks two
    negatives, under the exponential approximation that paper derives. It needs
    only the AUC and the two class counts, so it costs nothing on top of the
    statistic already computed.
    """
    y = np.asarray(y, int)
    n_pos, n_neg = int(y.sum()), int((1 - y).sum())
    if n_pos == 0 or n_neg == 0:
        return float("nan")
    a = auc(y, p)
    if not np.isfinite(a):
        return float("nan")
    q1 = a / (2.0 - a)
    q2 = 2.0 * a * a / (1.0 + a)
    var = (a * (1.0 - a)
           + (n_pos - 1) * (q1 - a * a)
           + (n_neg - 1) * (q2 - a * a)) / float(n_pos * n_neg)
    return float(np.sqrt(max(var, 0.0)))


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
        # Six decimals, not four: these sit near 0.005 and four decimals would
        # quote the thing that decides the headline's precision at one
        # significant figure.
        "log_loss_se": round(log_loss_se(y, p), 6),
        "brier_se": round(brier_se(y, p), 6),
        "auc_se": round(auc_se(y, p), 6),
        "accuracy_se": round(accuracy_se(y, p), 6),
        "se_method": "per_game",
        "reliability": rel,
    }
