"""Exact additive attributions for the shipped logistic model.

No SHAP dependency and none needed. For a standardised linear model,

    contribution_j = beta_j * (x_j - mean_j) / sd_j

is EXACT and sums to logit(p) - intercept. Platt calibration is itself a
logistic on the raw logit,

    logit(p_cal) = a * logit(p_raw) + b

so the identity survives calibration by scaling every contribution by `a` and
folding `b` into the base term. Attributions are reported in LOG-ODDS because
that is the only space in which they are additive; probability-unit deltas do
not sum through the logistic link, and a waterfall drawn in probability units
visibly fails to reconcile with the headline.
"""
from __future__ import annotations

import math

import numpy as np

#: Feature group -> human label, in the order the UI should display them.
GROUP_LABELS = [
    ("team_strength", "Team strength (Elo)"),
    ("player_talent", "Minutes-weighted player quality"),
    ("team_form", "Season-to-date efficiency"),
    ("rest_schedule", "Rest and schedule"),
    ("availability", "Projected availability"),
    ("rotation_shape", "Rotation depth and shape"),
]


def sigmoid(z):
    return 1.0 / (1.0 + math.exp(-z))


def logit(p):
    p = min(max(p, 1e-9), 1 - 1e-9)
    return math.log(p / (1 - p))


def contributions(x, spec, meta, platt=None):
    """Per-feature log-odds contributions that sum EXACTLY to logit(p_final).

    Returns (per_feature, base_logodds, total_logodds).
    """
    names = list(spec.names)
    mean = meta["scaler_mean"]
    scale = meta["scaler_scale"]
    coef = meta["coefficients"]
    intercept = float(meta["intercept"])

    raw = {}
    for i, n in enumerate(names):
        sd = float(scale[n]) or 1.0
        raw[n] = float(coef[n]) * (float(x[i]) - float(mean[n])) / sd

    a, b = 1.0, 0.0
    if platt is not None:
        a = float(platt.coef_[0][0])
        b = float(platt.intercept_[0])

    per = {n: a * v for n, v in raw.items()}
    base = a * intercept + b
    total = base + sum(per.values())
    return per, base, total


def grouped(per_feature, spec):
    """Aggregate per-feature contributions into display groups."""
    gmap = spec.groups
    sums = {}
    for n, v in per_feature.items():
        sums.setdefault(gmap[n], 0.0)
        sums[gmap[n]] += v
    out = []
    for gid, label in GROUP_LABELS:
        if gid not in sums:
            continue                      # never render an empty bar
        out.append({"id": gid, "label": label, "logodds": round(sums[gid], 4),
                    "favors": "home" if sums[gid] > 0 else "away"})
    out.sort(key=lambda d: -abs(d["logodds"]))
    return out


def verify_reconciliation(total, p_final, tol=1e-6):
    """The identity is the entire point of this module -- assert it every call."""
    return abs(sigmoid(total) - p_final) < tol
