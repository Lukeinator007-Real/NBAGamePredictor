"""Wilson score intervals and the binomial bias test, in one place.

Why Wilson and not the normal approximation: p_hat +- z*sqrt(p_hat(1-p_hat)/n)
is degenerate at p_hat = 0 or 1 (zero width) and routinely runs outside [0, 1]
at the bin sizes this project has (the thinnest shipped reliability bin holds 5
games). The Wilson score interval is the inversion of the score test, stays
inside [0, 1] by construction, and keeps a usable width at the tails.

Nothing here reads a file, a model or a data frame. These are arithmetic
functions over counts, so they are testable against hand-computed values with
no data present at all (Back-End/tests/test_intervals.py).
"""
from __future__ import annotations

import math

#: Two-sided standard normal quantile for 95 percent. Spelled out rather than
#: imported from scipy: the project does not depend on scipy and this is the
#: only quantile any of this code needs.
Z95 = 1.959963984540054

#: The two-sided 90 percent value, kept only so a caller can ask for a
#: narrower nominal level explicitly rather than inventing a constant.
Z90 = 1.6448536269514722


def wilson_interval(k, n, z: float = Z95):
    """Wilson score interval for `k` successes in `n` trials.

    centre = (k + z^2/2) / (n + z^2)
    half   = z / (n + z^2) * sqrt(k(n-k)/n + z^2/4)

    Returns `(lo, hi)` as plain floats. Both bounds are inside [0, 1] for every
    legal input, so the clamp below never binds; it is there only to absorb
    floating point noise at k = 0 and k = n.
    """
    n = float(n)
    k = float(k)
    if n <= 0:
        raise ValueError("wilson_interval needs n > 0, got " + repr(n))
    if k < 0 or k > n:
        raise ValueError(f"wilson_interval needs 0 <= k <= n, got k={k} n={n}")
    z2 = z * z
    denom = n + z2
    centre = (k + z2 / 2.0) / denom
    half = (z / denom) * math.sqrt(k * (n - k) / n + z2 / 4.0)
    return (max(0.0, centre - half), min(1.0, centre + half))


def binomial_se(p: float, n) -> float:
    """Standard error of an observed rate under the null that the true rate is `p`.

    The null rate, not the observed rate, belongs in this formula when the
    question is "is the observed rate further from the predicted rate than
    sampling noise explains", which is the calibration question.
    """
    n = float(n)
    if n <= 0:
        raise ValueError("binomial_se needs n > 0, got " + repr(n))
    p = float(p)
    if not 0.0 <= p <= 1.0:
        raise ValueError("binomial_se needs 0 <= p <= 1, got " + repr(p))
    return math.sqrt(p * (1.0 - p) / n)


def calibration_bias(observed_rate, predicted_mean, n):
    """(bias, se, z) for one calibration bin.

    bias is observed minus predicted, se is the binomial standard error under
    the predicted rate, and z is bias / se. A |z| at or above 1.96 is the
    two-sided 5 percent flag. se and z come back as None when the predicted
    rate is exactly 0 or 1, where the null has no spread and the ratio is
    undefined.
    """
    bias = float(observed_rate) - float(predicted_mean)
    se = binomial_se(predicted_mean, n)
    if se == 0.0:
        return (bias, None, None)
    return (bias, se, bias / se)


def combine_half_widths(*half_widths) -> float:
    """Quadrature sum of independent half widths: sqrt(sum of squares).

    Used to widen a bin's sampling interval by a between-season component.
    Adding the two linearly would overstate the width whenever the two sources
    are close to independent, which is the assumption the artifact records.
    """
    total = 0.0
    for h in half_widths:
        h = float(h)
        if h < 0:
            raise ValueError("half widths must be non-negative, got " + repr(h))
        total += h * h
    return math.sqrt(total)
