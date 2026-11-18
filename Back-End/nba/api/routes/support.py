"""The out-of-support report: how far outside its fitted range an input sits.

Moved here from `api/app.py` (round 2, regression 29). No Flask, no routing,
no globals: three functions of a feature vector, the live spec and the
bundle's metadata.

THE DECISION THIS IMPLEMENTS (review question Q1, option b): ANSWER, but label
the answer. The probability is not clamped, not hidden and not refused. What
changes is the claim made about it: `calibrated` goes false and the confidence
tier becomes `extrapolated`, because the Platt calibrator was fitted on rows
where these inputs sat near zero and has no support out here. The fully
degenerate roster is a different case and is a typed 422 from
`roster._rotation_problem`; this is the band BELOW that, which used to return a
confident, supposedly calibrated probability.
"""
from __future__ import annotations

from ...features.spec import (EXTRAPOLATION_LIMITATION_PREFIX,
                              EXTRAPOLATION_SIGMA_THRESHOLD)
from .shaping import _num


def _sigma_scan(x, spec, meta):
    """Per-feature standardised distance from the TRAINING mean, cheaply.

    sigma_j = (x_j - scaler_mean_j) / scaler_scale_j, which is literally the
    number the fitted pipeline feeds its logistic, so "how far outside the
    fitted range is this input" needs no new artifact: both statistics are
    already in metadata.json.

    This half computes only the arithmetic: (name, value, mean, sd, z) per
    scored feature, plus the names of the features no scaler statistic covers.
    `_sigma_row` below turns one of those into the published twelve-field row.
    The split is the point: the route used to build all nine rows, nested
    `in_support_range` dicts and all, on every request in order to publish an
    empty `features` list and two scalars, which is 614 bytes of output for
    nine dictionary constructions. Rows are now built only for the features
    that are actually out of support, which on a healthy request is none.
    """
    mean = meta.get("scaler_mean") or {}
    scale = meta.get("scaler_scale") or {}
    scan, unscored = [], []
    n = len(x)
    for i, name in enumerate(spec.names):
        v = _num(x[i]) if i < n else None
        m = _num(mean.get(name))
        sd = _num(scale.get(name))
        if v is None or m is None or sd is None or sd <= 0.0:
            # A degenerate or absent scaler statistic cannot be turned into a
            # distance. Say so by name rather than quietly scoring it 0.
            unscored.append(name)
            continue
        scan.append((name, v, m, sd, (v - m) / sd))
    return scan, unscored


def _sigma_row(entry, spec, thr):
    """One published out-of-support row. Built only when it is going to ship."""
    name, v, m, sd, z = entry
    try:
        feat = spec.by_name(name)
        group, desc = feat.group, feat.description
    except KeyError:                           # pragma: no cover - spec drift
        group, desc = None, ""
    return {
        "name": name,
        "group": group,
        "description": desc,
        "value": _num(v, 4),
        "training_mean": _num(m, 4),
        "training_sd": _num(sd, 4),
        "sigma": _num(z, 2),
        "abs_sigma": _num(abs(z), 2),
        "sigma_past_threshold": _num(max(abs(z) - thr, 0.0), 2),
        "direction": "above" if z >= 0 else "below",
        "in_support_range": {"low": _num(m - thr * sd, 4),
                             "high": _num(m + thr * sd, 4)},
    }


def _extrapolation(x, spec, meta):
    """Out-of-support report for one served feature vector.

    A feature is out of support when its distance strictly exceeds the declared
    threshold. See spec.EXTRAPOLATION_SIGMA_THRESHOLD for why 4.0.
    """
    thr = float(EXTRAPOLATION_SIGMA_THRESHOLD)
    scan, unscored = _sigma_scan(x, spec, meta)

    # The published `abs_sigma` is rounded to two decimals and the threshold
    # test has always been made against the rounded value, so a raw 4.001 is
    # inside support. That boundary is kept exactly, which is why the sort key
    # below is the rounded figure rather than the raw one.
    graded = [(round(abs(e[4]), 2), e) for e in scan]
    out_entries = sorted([g for g in graded if g[0] > thr], key=lambda g: -g[0])
    out = [_sigma_row(e, spec, thr) for _, e in out_entries]
    worst_abs, worst_entry = max(graded, key=lambda g: g[0]) if graded else (None, None)
    worst = ({"name": worst_entry[0], "abs_sigma": worst_abs}
             if worst_entry is not None else None)
    if out:
        phrases = [r["name"] + " is " + str(r["abs_sigma"])
                   + " training standard deviations "
                   + str(r["direction"]) + " its training average" for r in out]
        note = (EXTRAPOLATION_LIMITATION_PREFIX + "; ".join(phrases)
                + " (the labelling threshold is " + str(thr) + ").")
    else:
        note = ("Every input sits within " + str(thr) + " training standard "
                "deviations of its training average, which is the range the "
                "published calibration was measured on.")
    return {
        "is_extrapolated": bool(out),
        "threshold_sigma": thr,
        "basis": "standardised_distance_from_training_mean",
        "basis_note": ("distance is (value minus scaler_mean) divided by "
                       "scaler_scale, the same standardisation the fitted "
                       "pipeline applies, so the unit is one TRAINING standard "
                       "deviation of that feature"),
        "max_abs_sigma": worst["abs_sigma"] if worst else None,
        "max_abs_sigma_feature": worst["name"] if worst else None,
        "n_features_out_of_support": len(out),
        "features_out_of_support": [r["name"] for r in out],
        "features": out,
        "features_unscored": unscored,
        "note": note,
    }
