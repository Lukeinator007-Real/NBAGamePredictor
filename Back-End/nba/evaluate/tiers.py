"""Realized accuracy by confidence tier.

The honest question a reader has about a labelled prediction is "when it says
Strong, how often is it right". That is answerable only by cutting the backtest
on the same bands the interface prints, so the bands live here as a mirror of
`Back-End/api/app.py`'s `PICK_STRENGTH_BANDS`, and
`Back-End/tests/test_track_record.py` fails if the two drift apart.

The call this module scores is the one the metric layer already scores:
`nba/train/evaluate.py:accuracy` counts a prediction as home when p > 0.5, so
an exact 0.5 counts as an away call. Keeping that rule means the per-tier
correct counts sum to the pooled correct count exactly, which is asserted in
the tests rather than assumed.
"""
from __future__ import annotations

import numpy as np

from .wilson import Z95, wilson_interval

#: Upper bound on the FAVOURED side's probability, tier key, display label.
#: Mirror of api/app.py PICK_STRENGTH_BANDS. Keep the two in step.
PICK_STRENGTH_BANDS = (
    (0.55, "toss_up", "Toss-up"),
    (0.60, "slight_lean", "Slight lean"),
    (0.68, "clear", "Clear"),
    (float("inf"), "strong", "Strong"),
)


def favoured_probability(p_home):
    """max(p, 1-p): the probability the interface prints beside the adjective."""
    p = np.asarray(p_home, dtype=float)
    return np.maximum(p, 1.0 - p)


def tier_of(p_home) -> str:
    """Tier key for one probability, by the favoured side's probability."""
    p_fav = float(max(float(p_home), 1.0 - float(p_home)))
    for hi, tier, _label in PICK_STRENGTH_BANDS:
        if p_fav < hi:
            return tier
    return PICK_STRENGTH_BANDS[-1][1]


def _band_bounds():
    lo = 0.5
    for hi, tier, label in PICK_STRENGTH_BANDS:
        top = 1.0 if hi == float("inf") else float(hi)
        yield tier, label, lo, top
        lo = top


def tier_breakdown(y, p, z: float = Z95) -> dict:
    """Realized record per confidence tier.

    Returns a dict with:

      ``basis``   the quantity the bands cut, for the record
      ``bands``   [{tier, label, p_fav_low, p_fav_high}] including empty tiers
      ``tiers``   one row per tier, in band order, empty tiers included
      ``totals``  {n, correct, accuracy} over every tier

    Each tier row carries n, share of the segment, correct, wrong,
    accuracy with its Wilson 95 percent interval, wrong_per_10 (the plain
    statement of what the label has cost), mean favoured probability, and the
    tier's own log loss and Brier score.

    The sum of `tiers[*].n` equals `totals.n` and the sum of `tiers[*].correct`
    equals `totals.correct` by construction: the bands partition [0.5, 1] and
    every prediction has exactly one favoured-side probability.
    """
    y = np.asarray(y, dtype=int)
    p = np.asarray(p, dtype=float)
    if y.shape != p.shape:
        raise ValueError(f"y and p must align, got {y.shape} and {p.shape}")
    n = y.size
    if n == 0:
        raise ValueError("tier_breakdown needs at least one game")

    p_fav = favoured_probability(p)
    called_home = p > 0.5                      # same rule as evaluate.accuracy
    correct = called_home.astype(int) == y

    rows = []
    bands = []
    for tier, label, lo, hi in _band_bounds():
        bands.append({"tier": tier, "label": label,
                      "p_fav_low": round(lo, 4), "p_fav_high": round(hi, 4)})
        m = (p_fav >= lo) & (p_fav < hi) if hi < 1.0 else (p_fav >= lo) & (p_fav <= hi)
        cnt = int(m.sum())
        row = {
            "tier": tier,
            "label": label,
            "p_fav_low": round(lo, 4),
            "p_fav_high": round(hi, 4),
            "n": cnt,
            "share": round(cnt / n, 4),
        }
        if cnt == 0:
            row.update({"correct": 0, "wrong": 0, "accuracy": None,
                        "accuracy_wilson_lo": None, "accuracy_wilson_hi": None,
                        "wrong_per_10": None, "mean_p_fav": None,
                        "log_loss": None, "brier": None, "sentence": None})
            rows.append(row)
            continue
        k = int(correct[m].sum())
        acc = k / cnt
        lo_w, hi_w = wilson_interval(k, cnt, z)
        yy = y[m].astype(float)
        pp = np.clip(p[m], 1e-12, 1 - 1e-12)
        row.update({
            "correct": k,
            "wrong": cnt - k,
            "accuracy": round(acc, 4),
            "accuracy_wilson_lo": round(lo_w, 4),
            "accuracy_wilson_hi": round(hi_w, 4),
            "wrong_per_10": round(10.0 * (1.0 - acc), 2),
            "mean_p_fav": round(float(p_fav[m].mean()), 4),
            "log_loss": round(float(-np.mean(yy * np.log(pp) + (1 - yy) * np.log(1 - pp))), 4),
            "brier": round(float(np.mean((pp - yy) ** 2)), 4),
            "sentence": (f"{label}: {k} of {cnt} backtest calls were right "
                         f"({acc * 100:.1f} percent), so about "
                         f"{10.0 * (1.0 - acc):.1f} of every 10 were wrong."),
        })
        rows.append(row)

    total_correct = int(correct.sum())
    return {
        "basis": "favoured_side_probability",
        "bands": bands,
        "tiers": rows,
        "totals": {"n": n, "correct": total_correct,
                   "accuracy": round(total_correct / n, 4)},
    }
