"""Paired per-season deltas with standard errors, and the multiplicity discount.

The house style, and why. A sweep compares two configurations on the SAME games
in the SAME folds, so the two log losses are not independent samples: they are a
matched pair per season. The honest summary is therefore the mean of the eight
per-season differences and the standard error of that mean, not the difference
of two pooled point estimates. A pooled difference hides the fact that a
0.002 log loss gap is routinely one season's noise.

Every function here is arithmetic over numbers. Nothing reads a file, a frame
or a model, so `Back-End/tests/test_experiments.py` checks all of it against
values computed by hand.

On multiplicity. `bonferroni_threshold` and `expected_best_of` exist so a report
cannot quietly present the winner of forty configurations as if it were the
only one tried. The second is the more useful of the two: under the null that
every configuration is identical to the baseline, the best of `m` draws from a
mean-zero normal sits about `E[max]` standard errors below zero purely by
selection, and that is the number a winning delta has to clear before it means
anything.
"""
from __future__ import annotations

import math

#: Two-sided standard normal quantile for 95 percent. Same value as
#: nba/evaluate/wilson.py uses; spelled out for the same reason (no scipy).
Z95 = 1.959963984540054


def mean(xs) -> float:
    xs = [float(x) for x in xs]
    if not xs:
        raise ValueError("mean of an empty sequence")
    return sum(xs) / len(xs)


def sample_sd(xs) -> float:
    """Sample standard deviation, ddof=1. Zero for a single observation."""
    xs = [float(x) for x in xs]
    n = len(xs)
    if n < 2:
        return 0.0
    m = sum(xs) / n
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))


def se_of_mean(xs) -> float:
    """Standard error of the mean, ddof=1. Zero for a single observation."""
    xs = list(xs)
    if len(xs) < 2:
        return 0.0
    return sample_sd(xs) / math.sqrt(len(xs))


def paired_delta(baseline_by_season, variant_by_season, label: str = "",
                 lower_is_better: bool = True) -> dict:
    """The paired per-season delta of `variant` against `baseline`.

    Both arguments are mappings {season: metric}. The sign convention is
    variant minus baseline, so for log loss a NEGATIVE delta is an improvement.

    `lower_is_better` exists because that convention is a trap for the one
    metric in this project where it is false. Feeding ACCURACY to the default
    reports a drop of 0.00345 as "better", which is exactly backwards, and it
    happened during holdout opening 6: the figure was right and the word on it
    was wrong. Pass False for accuracy, AUC, Brier skill or any other
    higher-is-better quantity, and the verdict and the seasons_better count
    flip with it. The delta itself is always variant minus baseline and does
    not move.

    Returns the per-season differences, their mean, the standard error of that
    mean, the t ratio, and a plain-language verdict at two standard errors. The
    verdict is deliberately coarse: with eight seasons there is no power to say
    anything finer than "outside the noise" or "inside it".
    """
    bk = set(baseline_by_season)
    vk = set(variant_by_season)
    if bk != vk:
        raise ValueError(
            "paired_delta needs the same seasons on both sides; baseline has "
            f"{sorted(bk)} and variant has {sorted(vk)}")
    seasons = sorted(bk)
    if not seasons:
        raise ValueError("paired_delta needs at least one season")

    deltas = {s: float(variant_by_season[s]) - float(baseline_by_season[s])
              for s in seasons}
    d = [deltas[s] for s in seasons]
    m = mean(d)
    se = se_of_mean(d)
    t = (m / se) if se > 0 else float("inf") if m != 0 else 0.0
    better = sum(1 for x in d if (x < 0) == lower_is_better and x != 0)

    return {
        "label": label,
        "seasons": seasons,
        "n_seasons": len(seasons),
        "per_season": deltas,
        "baseline_mean": mean([baseline_by_season[s] for s in seasons]),
        "variant_mean": mean([variant_by_season[s] for s in seasons]),
        "mean_delta": m,
        "se": se,
        "t": t,
        "ci95": (m - Z95 * se, m + Z95 * se) if se > 0 else (m, m),
        "seasons_better": better,
        "seasons_worse": len(d) - better,
        "verdict": verdict(m, se, n_seasons=len(d),
                           lower_is_better=lower_is_better),
        "lower_is_better": bool(lower_is_better),
    }


def verdict(mean_delta: float, se: float, k: float = 2.0, n_seasons=None,
            lower_is_better: bool = True) -> str:
    """"better", "worse" or "inside the noise", at `k` standard errors.

    The degenerate case is real and has to be handled explicitly. A variant
    that moves every season by the same amount has zero dispersion and
    therefore zero standard error, which is the strongest evidence this test
    can produce, not the weakest. So a zero standard error reads off the sign
    once there are at least two seasons to disagree and none of them did. With
    one season there is no pairing at all and nothing can be concluded, and a
    zero mean is inside the noise however many seasons produced it (that is the
    harness controls, which rebuild an input layer at its shipped constants and
    must come back to exactly zero).
    """
    good, bad = ("better", "worse") if lower_is_better else ("worse", "better")
    if se <= 0:
        if mean_delta == 0 or (n_seasons is not None and n_seasons < 2):
            return "inside the noise"
        return good if mean_delta < 0 else bad
    if mean_delta < -k * se:
        return good
    if mean_delta > k * se:
        return bad
    return "inside the noise"


def expected_best_of(m: int) -> float:
    """How far below zero the best of `m` null configurations is expected to sit.

    Returned as a POSITIVE MAGNITUDE in standard errors, so a winning run with
    t ratio `t` has beaten selection noise only when `-t > expected_best_of(m)`.

    Under the null that every one of `m` configurations is identical to the
    baseline, each paired delta is a mean-zero draw with standard error SE, and
    the best one is the minimum of `m` such draws. By symmetry the magnitude of
    its expectation is E[max of m], which is what a winner must beat before
    "it beat the baseline" says anything beyond "we looked m times".

    Blom's approximation for the expected maximum order statistic is used:
    E[max] ~= Phi^-1((m - 0.375) / (m + 0.25)). It is accurate to better than
    one percent for m >= 2, which is far inside the precision this discount is
    quoted to. m = 1 returns 0: nothing was selected, so nothing is discounted.
    """
    m = int(m)
    if m < 1:
        raise ValueError("expected_best_of needs m >= 1, got " + repr(m))
    if m == 1:
        return 0.0
    return _norm_ppf((m - 0.375) / (m + 0.25))


def bonferroni_threshold(m: int, alpha: float = 0.05) -> float:
    """Two-sided critical value in SE units after a Bonferroni correction over `m`."""
    m = int(m)
    if m < 1:
        raise ValueError("bonferroni_threshold needs m >= 1, got " + repr(m))
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0, 1), got " + repr(alpha))
    return _norm_ppf(1.0 - alpha / (2.0 * m))


def survives_multiplicity(mean_delta: float, se: float, m: int,
                          alpha: float = 0.05) -> dict:
    """Does a winning delta survive having been chosen out of `m` candidates?

    Reports both discounts side by side, because they answer slightly different
    questions: `expected_best_of` is "how good would the best of m look if
    nothing worked at all", and `bonferroni_threshold` is "what would it take to
    reject the null for this one comparison, having made m of them".

    Both thresholds are positive magnitudes in standard errors, and `mean_delta`
    is a log loss difference where negative is better, so the quantity compared
    against them is `-t`.
    """
    se = float(se)
    selection = expected_best_of(m)
    bonf = bonferroni_threshold(m, alpha)
    t = (mean_delta / se) if se > 0 else float("-inf")
    return {
        "m": int(m),
        "t": t,
        "selection_discount_se": selection,
        "bonferroni_se": bonf,
        "beats_selection_noise": (-t) > selection,
        "beats_bonferroni": (-t) > bonf,
    }


def _norm_ppf(p: float) -> float:
    """Inverse standard normal CDF. Acklam's rational approximation.

    Max relative error about 1.15e-9 over (0, 1), which is far more than this
    module needs, and it keeps the package free of scipy like the rest of the
    codebase.
    """
    p = float(p)
    if not 0.0 < p < 1.0:
        raise ValueError("_norm_ppf needs 0 < p < 1, got " + repr(p))

    a = (-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00)
    b = (-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01)
    c = (-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00)
    d = (7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00)
    plow, phigh = 0.02425, 1 - 0.02425

    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
               ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > phigh:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
               ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
           (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)
