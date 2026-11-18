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

THE BAND IS NOT ALWAYS GAUSSIAN ANY MORE. `spec.support_range` prefers the
OBSERVED training range when the build persisted one, because "no training row
took this value" is a fact, while the four-sigma band around the mean is an
assumption that was measured to be wider than the data on three features and
narrower on six. No bundle on disk carries `OBSERVED_RANGE_KEY` yet, so this
is inert until the next refit; it is wired now so the next refit does not need
a code change to be believed.
"""
from __future__ import annotations

from ...features.spec import (EXTRAPOLATION_LIMITATION_PREFIX,
                              EXTRAPOLATION_SIGMA_THRESHOLD,
                              OBSERVED_RANGE_KEY, is_out_of_support,
                              support_range)
from .shaping import _num


def _sigma_scan(x, spec, meta):
    """Per-feature distance from the TRAINING mean, and the in-support band.

    sigma_j = (x_j - scaler_mean_j) / scaler_scale_j, which is literally the
    number the fitted pipeline feeds its logistic, so "how far outside the
    fitted range is this input" needs no new artifact: both statistics are
    already in metadata.json.

    This half computes only the arithmetic: (name, value, mean, sd, z, band)
    per scored feature, plus the names of the features no scaler statistic
    covers. `_sigma_row` below turns one of those into the published
    twelve-field row. The split is the point: the route used to build all nine
    rows, nested `in_support_range` dicts and all, on every request in order to
    publish an empty `features` list and two scalars, which is 614 bytes of
    output for nine dictionary constructions. Rows are now built only for the
    features that are actually out of support, which on a healthy request is
    none.
    """
    thr = float(EXTRAPOLATION_SIGMA_THRESHOLD)
    mean = meta.get("scaler_mean") or {}
    scale = meta.get("scaler_scale") or {}
    observed = meta.get(OBSERVED_RANGE_KEY)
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
        band = support_range(name, m, sd, observed, thr)
        scan.append((name, v, m, sd, (v - m) / sd, band))
    return scan, unscored


def _sigma_row(entry, spec, thr):
    """One published out-of-support row. Built only when it is going to ship."""
    name, v, m, sd, z, band = entry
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
        # `basis` says which of the two the band came from, so a reader can
        # tell a measured range from a four-sigma stand-in.
        "in_support_range": {"low": _num(band.get("low"), 4),
                             "high": _num(band.get("high"), 4),
                             "basis": band.get("basis")},
    }


def _extrapolation(x, spec, meta):
    """Out-of-support report for one served feature vector.

    A feature is out of support when its value lies strictly outside the band
    `spec.support_range` gives it. See spec.EXTRAPOLATION_SIGMA_THRESHOLD for
    why four sigma is the stand-in when no observed range was persisted.
    """
    thr = float(EXTRAPOLATION_SIGMA_THRESHOLD)
    scan, unscored = _sigma_scan(x, spec, meta)

    # The test is `spec.is_out_of_support` rather than a sigma comparison made
    # here, so one function decides it for the API, the feature report and the
    # trainer. Strictly outside: a value equal to the observed minimum WAS
    # observed and is in support, which is also what "exactly at the threshold
    # is still in support" meant when the band was always Gaussian.
    graded = [(round(abs(e[4]), 2), is_out_of_support(e[1], e[5]), e)
              for e in scan]
    out = [_sigma_row(e, spec, thr)
           for _, flagged, e in sorted([g for g in graded if g[1]],
                                       key=lambda g: -g[0])]
    worst = max(graded, key=lambda g: g[0]) if graded else None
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
        "max_abs_sigma": worst[0] if worst else None,
        "max_abs_sigma_feature": worst[2][0] if worst else None,
        "n_features_out_of_support": len(out),
        "features_out_of_support": [r["name"] for r in out],
        "features": out,
        "features_unscored": unscored,
        "note": note,
    }
