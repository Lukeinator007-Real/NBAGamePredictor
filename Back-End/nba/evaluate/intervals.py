"""Bucket coverage: the honest answer to "where is the uncertainty band".

Six reviewers asked for a probability interval and were explicit that it must
be validated by its own measured coverage before any interface draws it.
Several argued that the object itself is wrong, and they are right: the model's
output is already a full distribution over a binary outcome, so a band around
that number is a band on an estimate, not on anything the reader can check, and
a reader will read it as a range of plausible scorelines. What is checkable is
the bucket statement: of the games this model called near 65 percent, this is
the share the favoured side actually won, and this is how wide that share's
interval is.

So this module builds buckets, not bands on a probability, and then does the
part that decides whether anything ships at all:

1. equal-count buckets (`binning`), so no bucket is too thin to speak
2. a Wilson 95 percent interval on each bucket's realized rate
3. a bias test per bucket: observed minus predicted over the binomial standard
   error under the predicted rate, which is the measurement the review flagged
   at +0.0312 and z = 1.99 in the modal bucket
4. bias correction by construction: the interval is centred on the bucket's
   REALIZED rate, never on its predicted mean, so any calibration bias in the
   bucket is already inside the number being shown
5. widening by between-season dispersion, because games inside a season are not
   exchangeable with games in another one, measured as the standard deviation
   of the bucket's rate across seasons and added in quadrature
6. a measurement of the realized coverage of exactly the interval that would
   ship, leave-one-season-out, plus a cross-segment check as a regime-shift
   stress test

`verdict` then decides between shipping the bucket sentence and shipping
nothing, from the measured coverage and nothing else. A band whose measured
coverage does not reach its nominal level is worse than no band, so the rule is
in code, not in prose.
"""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np

from . import binning
from .wilson import Z95, calibration_bias, combine_half_widths, wilson_interval

#: Artifact file name, written next to metrics.json in the build directory.
FILENAME = "probability_intervals.json"

SCHEMA_VERSION = 1

#: Nominal two-sided level of everything in this module.
NOMINAL = 0.95

#: A (bucket, season) pair is only a coverage test when the held-out season has
#: at least this many games in the bucket. Below it the season's own rate is
#: too noisy to be evidence either way, and the pair is recorded as skipped.
MIN_SEASON_BUCKET_N = 25

#: Measured coverage must reach this to ship. The gap to the 0.95 nominal level
#: is the tolerance for a measurement made on 4 seasons: with about 32 pairs,
#: the binomial standard error of a coverage estimate near 0.95 is about 0.04,
#: so a floor at 0.90 is roughly one standard error below nominal. Anything
#: under it ships nothing.
MIN_MEASURED_COVERAGE = 0.90

#: And a coverage measurement itself needs this many usable pairs to count.
MIN_COVERAGE_PAIRS = 12

#: Why an interval on the estimate is not built here, recorded in the artifact
#: so the decision travels with the data.
NO_BAND_ON_ESTIMATE = (
    "No interval is placed around the predicted probability itself. The "
    "prediction is already a distribution over a binary outcome, so a band "
    "around it is a band on an estimate rather than on anything a reader can "
    "check against a result, and it reads as a range of plausible scorelines. "
    "The bucket statement below is the frequentist claim that can be checked, "
    "and it is the one that was measured."
)


#: The quantile this module applies, and the honest name for what the
#: measurement therefore establishes.
#:
#: Every widened interval here combines a Wilson half width with `z * tau`,
#: where tau is the between-season standard deviation of a bucket's rate. In
#: the leave-one-season-out measurement tau is estimated from three seasons,
#: which is TWO degrees of freedom, and `z` is a standard normal quantile. A
#: normal quantile on a two-degree-of-freedom scale estimate is too small, and
#: the measured coverage is sensitive to exactly that choice: recomputed from
#: the shipped artifact's own `season_rates`, the 0.8571 figure reproduces at
#: z = 1.960, rises to 0.9286 when the dispersion term alone is taken at
#: t(3) = 3.182, and to 1.0000 at t(2) = 4.303. The 0.90 accept floor sits
#: inside that range.
#:
#: So the measurement does not establish that the construction undercovers. It
#: establishes that at 28 pairs, with a dispersion estimate this thin, the
#: question is not resolved. Refusing to ship is still the right call, for the
#: reason it always was: a band labelled 95 percent must have demonstrated 95
#: percent, and this one has not. The wording is what changes, because
#: "measured below nominal" claims a result the data does not support either.
#:
#: The fix is not a bigger quantile chosen to pass. It is more seasons, or a
#: construction whose width does not rest on a three-point standard deviation.
def quantile_caveat(loso) -> str:
    """The quantile limitation, composed from THIS measurement's own figures.

    This was a hardcoded constant and it became the exact defect this project
    exists to catch. It asserted "0.9286 at t(3), 1.0000 at t(2), against
    0.8571 at z" and "nothing ships", which were the 2026-11-18 build's
    numbers and that build's outcome. Holdout opening 6 persisted the per-game
    predictions, which gave ten buckets instead of seven and moved measured
    coverage from 0.8571 over 28 pairs to 0.9250 over 40. The constant went on
    asserting the old trio from inside an artifact whose own `reason` field
    two keys away reported the new one, so a single artifact stated both.

    Composing it from the measurement removes the whole class: there is no
    longer a number here that can be right for one build and wrong for the
    next, because every number comes from the measurement being described.
    """
    df = loso.get("dispersion_df")
    pairs = (loso.get("season_widened") or {}).get("pairs")
    measured = (loso.get("season_widened") or {}).get("coverage")
    df_phrase = ("%d degrees of freedom" % df if isinstance(df, int) and df > 0
                 else "a dispersion estimate too thin to state degrees of freedom for")
    parts = [
        "The widening term is z times a between-season standard deviation, and "
        "z here is a standard normal quantile applied to a scale estimate with "
        + df_phrase + ". A normal quantile on a scale estimate that thin is too "
        "small, so this construction's width is sensitive to a choice this "
        "module does not argue for, and the sensitivity has been measured at "
        "roughly five coverage points per quantile step on an earlier build.",
    ]
    if measured is not None and pairs is not None:
        parts.append(
            "This measurement is %.4f over %d (bucket, season) pairs."
            % (float(measured), int(pairs)))
    parts.append(
        "Read a coverage number here as RESOLVED ONLY TO THE EXTENT the pair "
        "count and the degrees of freedom allow. A figure under the floor is "
        "not a demonstration that the construction undercovers, and a figure "
        "over it is not a demonstration that it covers: an interval labelled "
        "%.0f percent has to have demonstrated %.0f percent."
        % (NOMINAL * 100, NOMINAL * 100))
    return " ".join(parts)


#: The limit of the coverage measurement, recorded in the artifact because it
#: is the reason the verdict is what it is.
WHAT_COVERAGE_VALIDATES = (
    "The only comparator this data has for a bucket's rate is one season's "
    "realized rate in that bucket, which is itself about 250 games and carries "
    "a binomial spread of roughly 3 points. So an interval on the bucket's "
    "LONG-RUN rate cannot be validated here directly: tested against a noisy "
    "comparator it will appear to undercover even when it is correct. That is "
    "why three constructions are measured rather than one. wilson_only and "
    "season_widened are claims about the long-run rate and the measurement "
    "understates them; realization_widened is a claim about what a single "
    "season of about that many games will realize, and the held-out season's "
    "rate is a fair draw from it, so its measured coverage is the one that can "
    "be read straight. A failing proxy measurement is still treated as "
    "disqualifying: the error this product refuses to make is printing a "
    "confidence level it has not demonstrated."
)


def coverage_of(intervals, truths) -> dict:
    """Realized coverage of a set of intervals against their own truths.

    `intervals` is a sequence of (lo, hi) and `truths` the matching values.
    Returns {pairs, covered, coverage}. This is the measurement primitive, kept
    separate from everything that builds an interval so that it can be checked
    on synthetic data whose true coverage is known
    (`Back-End/tests/test_intervals.py`).
    """
    intervals = list(intervals)
    truths = list(truths)
    if len(intervals) != len(truths):
        raise ValueError(f"{len(intervals)} intervals against {len(truths)} truths")
    covered = 0
    for (lo, hi), t in zip(intervals, truths):
        if lo > hi:
            raise ValueError(f"interval is inverted: ({lo}, {hi})")
        if lo <= t <= hi:
            covered += 1
    pairs = len(truths)
    return {"pairs": pairs, "covered": covered,
            "coverage": round(covered / pairs, 4) if pairs else None}


def _season_rates(y, p, season, in_bucket, min_season_n=MIN_SEASON_BUCKET_N):
    """[(season, n, rate)] for one bucket, seasons below the floor included."""
    out = []
    season = np.asarray(season).astype(int)
    for s in sorted(set(season.tolist())):
        m = in_bucket & (season == s)
        n = int(m.sum())
        if n == 0:
            continue
        out.append({"season": int(s), "n": n,
                    "rate": round(float(np.asarray(y, int)[m].mean()), 4),
                    "usable": n >= min_season_n})
    return out


def _between_season_sd(rates) -> float:
    """Standard deviation of a bucket's rate across usable seasons, ddof=1.

    Zero when fewer than two seasons are usable: with one season there is no
    between-season component to measure, and inventing one would be the kind of
    fabricated width this whole module exists to avoid.
    """
    vals = [r["rate"] for r in rates if r["usable"]]
    if len(vals) < 2:
        return 0.0
    return float(np.std(np.asarray(vals, dtype=float), ddof=1))


def _widen(centre, lo, hi, tau, z) -> tuple:
    half = combine_half_widths(max(centre - lo, hi - centre), z * tau)
    return (max(0.0, centre - half), min(1.0, centre + half)), half


def bucket_table(y, p, season, n_bins=binning.DEFAULT_N_BINS,
                 min_n=binning.DEFAULT_MIN_BIN_N, z=Z95,
                 min_season_n=MIN_SEASON_BUCKET_N, edges=None):
    """Buckets with Wilson intervals, bias test, dispersion and final bounds.

    Equal-count buckets by default. Pass `edges` to hold the boundaries fixed
    instead, which the degraded reliability-table path does.

    Returns `(buckets, edges)`. `edges` places a probability from any other
    sample into the same bucket scheme through `binning.place`.
    """
    y = np.asarray(y, dtype=int)
    p = np.asarray(p, dtype=float)
    season = np.asarray(season).astype(int)
    if not (y.size == p.size == season.size) or y.size == 0:
        raise ValueError("y, p and season must be non-empty and equal length")
    if edges is None:
        labels, edges = binning.bin_assignments(p, n_bins=n_bins, min_n=min_n)
    else:
        labels, edges = binning.assignments_from_edges(p, edges, min_n=min_n)
    buckets = []
    for b in range(int(labels.max()) + 1):
        m = labels == b
        n = int(m.sum())
        k = int(y[m].sum())
        pm = float(p[m].mean())
        rate = k / n
        lo, hi = wilson_interval(k, n, z)
        bias, se, bz = calibration_bias(rate, pm, n)
        rates = _season_rates(y, p, season, m, min_season_n)
        tau = _between_season_sd(rates)
        (wlo, whi), half = _widen(rate, lo, hi, tau, z)
        usable = [r for r in rates if r["usable"]]
        buckets.append({
            "index": b,
            "edge_low": round(float(edges[b]), 4),
            "edge_high": round(float(edges[b + 1]), 4),
            "p_low": round(float(p[m].min()), 4),
            "p_high": round(float(p[m].max()), 4),
            "n": n,
            "predicted_mean": round(pm, 4),
            "observed_rate": round(rate, 4),
            "observed_k": k,
            "wilson_lo": round(lo, 4),
            "wilson_hi": round(hi, 4),
            "bias": round(bias, 4),
            "bias_se": None if se is None else round(se, 4),
            "bias_z": None if bz is None else round(bz, 4),
            "bias_flagged": bool(bz is not None and abs(bz) >= z),
            "season_rates": rates,
            "season_rate_min": round(min(r["rate"] for r in usable), 4) if usable else None,
            "season_rate_max": round(max(r["rate"] for r in usable), 4) if usable else None,
            "seasons_usable": len(usable),
            "between_season_sd": round(tau, 4),
            "lo": round(wlo, 4),
            "hi": round(whi, 4),
            "half_width": round(half, 4),
            "sentence": _sentence(n, pm, rate, wlo, whi),
            "sentence_descriptive": _descriptive(n, pm, rate, usable),
        })
    return buckets, edges


def _sentence(n, predicted_mean, rate, lo, hi) -> str:
    """The sentence a 95 percent claim would use. Printed only if the measured
    coverage earns it; `verdict` decides, not this function."""
    return (f"Of the {n} backtest games this model put near "
            f"{predicted_mean * 100:.0f} percent, {rate * 100:.1f} percent went "
            f"that way (95 percent interval {lo * 100:.1f} to {hi * 100:.1f}).")


def _descriptive(n, predicted_mean, rate, usable) -> str:
    """The same bucket with no confidence level attached: counts and the spread
    the seasons actually showed. Every number in it is an observation, so it
    cannot overstate its own coverage, and it is deliberately phrased about the
    seasons measured rather than about the next one."""
    head = (f"Of the {n} backtest games this model put near "
            f"{predicted_mean * 100:.0f} percent, {rate * 100:.1f} percent went "
            f"that way.")
    if len(usable) < 2:
        return head
    lo = min(r["rate"] for r in usable) * 100
    hi = max(r["rate"] for r in usable) * 100
    return (head + f" Taken one season at a time, the {len(usable)} seasons in "
                   f"this backtest ran from {lo:.1f} to {hi:.1f} percent.")


def bias_check(buckets, z=Z95) -> dict:
    """The calibration bias test across buckets, flagged bins listed."""
    flagged = [{"index": b["index"], "p_low": b["p_low"], "p_high": b["p_high"],
                "n": b["n"], "predicted_mean": b["predicted_mean"],
                "observed_rate": b["observed_rate"], "bias": b["bias"],
                "bias_se": b["bias_se"], "bias_z": b["bias_z"]}
               for b in buckets if b["bias_flagged"]]
    zs = [abs(b["bias_z"]) for b in buckets if b["bias_z"] is not None]
    return {
        "buckets_tested": len(buckets),
        "flag_threshold_z": round(float(z), 4),
        "flagged": flagged,
        "max_abs_z": round(max(zs), 4) if zs else None,
        "correction": ("none applied to the number shown, because none is "
                       "needed: every interval here is centred on the bucket's "
                       "realized rate, not on its predicted mean, so a bucket "
                       "that ran hot reports the hot rate. The bias column is "
                       "kept as the size of the correction that centring on the "
                       "predicted mean would have required."),
    }


def leave_one_season_out(y, p, season, edges, z=Z95,
                         min_season_n=MIN_SEASON_BUCKET_N) -> dict:
    """Measured coverage of the shipped construction, season by season.

    For every (bucket, season) pair: build the bucket's interval from the OTHER
    seasons only, then ask whether the held-out season's own rate in that
    bucket falls inside it. The held season contributes nothing to the interval
    it is tested against, which is what makes this a coverage measurement
    rather than a restatement of the fit.

    Both constructions are measured, so the artifact can show what the
    dispersion widening bought: ``wilson_only`` and ``season_widened``.
    """
    y = np.asarray(y, dtype=int)
    p = np.asarray(p, dtype=float)
    season = np.asarray(season).astype(int)
    labels = binning.place(p, edges)
    seasons = sorted(set(season.tolist()))

    per_bucket = {}
    wilson_pairs, wide_pairs, real_pairs, truths = [], [], [], []
    skipped = 0
    for b in sorted(set(labels.tolist())):
        in_b = labels == b
        per_bucket[b] = {"index": int(b), "seasons": 0, "covered_wilson": 0,
                         "covered_widened": 0, "covered_realization": 0,
                         "skipped": 0}
        for s in seasons:
            held = in_b & (season == s)
            rest = in_b & (season != s)
            n_held, n_rest = int(held.sum()), int(rest.sum())
            if n_held < min_season_n or n_rest < min_season_n:
                skipped += 1
                per_bucket[b]["skipped"] += 1
                continue
            k_rest = int(y[rest].sum())
            centre = k_rest / n_rest
            lo, hi = wilson_interval(k_rest, n_rest, z)
            rates = _season_rates(y, p, season, rest, min_season_n)
            tau = _between_season_sd(rates)
            (wlo, whi), half = _widen(centre, lo, hi, tau, z)
            # Third construction: a band on what ONE season will realize, which
            # also carries that season's own binomial spread. The season size
            # comes from the other seasons' median count in this bucket, so no
            # property of the held season is used.
            n_typical = float(np.median([r["n"] for r in rates])) if rates else n_rest
            se_real = np.sqrt(max(centre * (1.0 - centre), 0.0) / max(n_typical, 1.0))
            half_real = combine_half_widths(half, z * se_real)
            rlo = max(0.0, centre - half_real)
            rhi = min(1.0, centre + half_real)
            truth = float(y[held].mean())
            wilson_pairs.append((lo, hi))
            wide_pairs.append((wlo, whi))
            real_pairs.append((rlo, rhi))
            truths.append(truth)
            per_bucket[b]["seasons"] += 1
            per_bucket[b]["covered_wilson"] += int(lo <= truth <= hi)
            per_bucket[b]["covered_widened"] += int(wlo <= truth <= whi)
            per_bucket[b]["covered_realization"] += int(rlo <= truth <= rhi)

    measurement = {
        "name": "leave_one_season_out",
        "description": ("each season's own rate in a bucket, tested against the "
                        "interval built from the other seasons of the same "
                        "segment"),
        "nominal": NOMINAL,
        "min_season_bucket_n": int(min_season_n),
        "skipped_pairs": skipped,
        # Each pair's dispersion term is estimated from the seasons OTHER than
        # the held one, so the degrees of freedom are two below the season
        # count. Recorded because the quantile applied to it is a normal one:
        # see quantile_caveat().
        "dispersion_df": max(len(seasons) - 2, 0),
        "quantile": "standard normal",
        "wilson_only": coverage_of(wilson_pairs, truths),
        "season_widened": coverage_of(wide_pairs, truths),
        "realization_widened": coverage_of(real_pairs, truths),
        "constructions": {
            "wilson_only": "Wilson 95 percent on the other seasons' pooled rate",
            "season_widened": ("the shipped construction: Wilson half width and "
                               "z times the between-season sd, in quadrature"),
            "realization_widened": ("the same, plus one season's own binomial "
                                    "spread; this is a band on what a single "
                                    "season will realize, not on the long-run "
                                    "bucket rate, and it is the only one of the "
                                    "three that the held-out season's rate is a "
                                    "fair draw from"),
        },
        "scale_scan": _scale_scan(wide_pairs, truths),
        "by_bucket": [per_bucket[b] for b in sorted(per_bucket)],
    }
    # Composed from the measurement rather than asserted beside it, so the
    # caveat cannot describe a different build than the one it ships in.
    measurement["quantile_caveat"] = quantile_caveat(measurement)
    return measurement


def _scale_scan(pairs, truths, scales=(1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0)):
    """How much wider the shipped construction would have to be to cover.

    Diagnostic only. The factor that first reaches the nominal level is chosen
    on the very pairs it is then measured on, so it is an in-sample number and
    must not be shipped as a width. It is here to answer "how far off is it",
    which is the question the next round will ask.
    """
    rows = []
    for s in scales:
        widened = []
        for lo, hi in pairs:
            centre = (lo + hi) / 2.0
            half = (hi - lo) / 2.0 * float(s)
            widened.append((max(0.0, centre - half), min(1.0, centre + half)))
        cov = coverage_of(widened, truths)
        rows.append({"scale": float(s), "coverage": cov["coverage"],
                     "covered": cov["covered"], "pairs": cov["pairs"]})
    reaching = [r for r in rows if r["coverage"] is not None
                and r["coverage"] >= NOMINAL]
    return {
        "in_sample": True,
        "shippable": False,
        "note": ("the multiplier on the shipped half width needed to reach the "
                 "nominal level, fitted on the same pairs it is scored on"),
        "rows": rows,
        "first_scale_reaching_nominal": reaching[0]["scale"] if reaching else None,
    }


def cross_segment(buckets, edges, y2, p2, season2,
                  min_season_n=MIN_SEASON_BUCKET_N, name="cross_segment") -> dict:
    """Stress test: the shipped buckets against another segment's seasons.

    The validation seasons sit in a different home-court regime from the
    holdout (0.5752 against 0.5530 always-home), so this is not a fair coverage
    estimate for the shipped interval and is not used for the verdict. It is
    recorded because it says how far a regime shift of that size pushes the
    bucket rates, which is the failure mode the widening is meant to absorb.
    """
    y2 = np.asarray(y2, dtype=int)
    p2 = np.asarray(p2, dtype=float)
    season2 = np.asarray(season2).astype(int)
    labels = binning.place(p2, edges)
    by_index = {b["index"]: b for b in buckets}
    wilson_pairs, wide_pairs, truths = [], [], []
    skipped = 0
    for b in sorted(set(labels.tolist())):
        if b not in by_index:
            continue
        bucket = by_index[b]
        in_b = labels == b
        for s in sorted(set(season2.tolist())):
            held = in_b & (season2 == s)
            if int(held.sum()) < min_season_n:
                skipped += 1
                continue
            truths.append(float(y2[held].mean()))
            wilson_pairs.append((bucket["wilson_lo"], bucket["wilson_hi"]))
            wide_pairs.append((bucket["lo"], bucket["hi"]))
    return {
        "name": name,
        "description": ("the shipped buckets, tested against each season of a "
                        "different segment; a regime-shift stress test, not a "
                        "coverage estimate for the shipped interval"),
        "nominal": NOMINAL,
        "min_season_bucket_n": int(min_season_n),
        "skipped_pairs": skipped,
        "wilson_only": coverage_of(wilson_pairs, truths),
        "season_widened": coverage_of(wide_pairs, truths),
        "used_for_verdict": False,
    }


#: Reviewer 04's own stated acceptance test, recorded because it was named
#: explicitly and because it reaches a different answer from the pooled one.
PER_BUCKET_RULE = "covers at least 3 of 4 held-out seasons in every bucket"


def _per_bucket_rule(loso, need=3) -> dict:
    rows = [b for b in loso["by_bucket"] if b["seasons"] >= need]
    passing = [b for b in rows if b["covered_widened"] >= need]
    return {
        "rule": PER_BUCKET_RULE,
        "buckets_tested": len(rows),
        "buckets_passing": len(passing),
        "passes": bool(rows) and len(passing) == len(rows),
        "note": ("3 of 4 is a 0.75 bar, not a 0.95 one. A construction can pass "
                 "this rule in every bucket and still cover well under its "
                 "nominal level overall, so this is recorded and is not the "
                 "gate. The clause that used to end this sentence, 'which is "
                 "what happened here', was a claim about one build's outcome "
                 "hardcoded into a description of the rule."),
    }


def verdict(loso, min_coverage=MIN_MEASURED_COVERAGE,
            min_pairs=MIN_COVERAGE_PAIRS) -> dict:
    """Ship the bucket interval, or ship nothing. Decided from the measurement.

    Three outcomes are possible and all three are acceptable: an interval on
    the estimate, a bucket-coverage statement, or nothing. The first is refused
    unconditionally and the artifact says why (`NO_BAND_ON_ESTIMATE`). Between
    the other two, the measured leave-one-season-out coverage of the widened
    construction decides, against `min_coverage`.

    When nothing ships, the `fallback` block still points at the descriptive
    bucket sentence, which carries counts and the spread the seasons actually
    showed and attaches no confidence level at all. That is not a weaker
    interval; it is a different kind of statement, and every number in it is an
    observation rather than an inference, so it cannot overstate itself.
    """
    measured = loso["season_widened"]["coverage"]
    pairs = loso["season_widened"]["pairs"]
    enough = pairs >= min_pairs and measured is not None
    ok = bool(enough and measured >= min_coverage)
    if not enough:
        reason = (f"only {pairs} usable (bucket, season) coverage pairs, under "
                  f"the {min_pairs} needed for the measurement to mean "
                  "anything. Nothing ships until there are more.")
    elif ok:
        reason = (f"measured leave-one-season-out coverage {measured:.4f} "
                  f"against a {NOMINAL:.2f} nominal level over {pairs} "
                  f"(bucket, season) pairs, at or above the {min_coverage:.2f} "
                  "floor, so the bucket sentence ships and the interface may "
                  "draw it.")
    else:
        real = loso.get("realization_widened", {}).get("coverage")
        df = loso.get("dispersion_df")
        df_phrase = (f"a {df}-degree-of-freedom dispersion estimate"
                     if isinstance(df, int) and df > 0
                     else "a dispersion estimate this thin")
        # NOT "measured below nominal". The leave-one-season-out figure
        # reproduces at a normal quantile and clears the floor at a t quantile
        # on the same dispersion term, so the data does not establish
        # undercoverage either: see QUANTILE_CAVEAT.
        reason = ("NOT RESOLVED at " + str(pairs) + " (bucket, season) pairs "
                  "with " + df_phrase + f": leave-one-season-out coverage came "
                  f"out at {measured:.4f} against a {NOMINAL:.2f} nominal "
                  f"level, under the {min_coverage:.2f} floor, but the figure "
                  "moves above that floor if the dispersion term is taken at a "
                  "t quantile rather than the standard normal one this module "
                  "applies, and nothing here argues for either. Nothing ships, "
                  "because a band labelled 95 percent has to have demonstrated "
                  "95 percent and this one has not. The construction that does "
                  f"cover at its nominal level here (measured {real}) is "
                  "realization_widened, which is a band on the share one "
                  "season of games in the bucket will realize rather than on "
                  "this bucket's rate, and it is wide enough that a reader "
                  "would take it for a range of plausible probabilities for "
                  "the game in front of them. The descriptive statement in "
                  "`fallback` is what ships instead. What would resolve it is "
                  "more seasons, or a width that does not rest on a "
                  "three-point standard deviation.")
    return {
        "decision": "bucket_coverage" if ok else "neither",
        "render_interval_in_ui": ok,
        "nominal": NOMINAL,
        "measured_coverage": measured,
        "wilson_only_coverage": loso["wilson_only"]["coverage"],
        "realization_widened_coverage": loso.get("realization_widened", {}).get("coverage"),
        "pairs": pairs,
        "accept_floor": min_coverage,
        "min_pairs": int(min_pairs),
        "dispersion_df": loso.get("dispersion_df"),
        "quantile": loso.get("quantile", "standard normal"),
        "quantile_caveat": quantile_caveat(loso),
        "ship_band_on_estimate": False,
        "no_band_on_estimate": NO_BAND_ON_ESTIMATE,
        "per_bucket_rule": _per_bucket_rule(loso),
        "reason": reason,
        "ui": {
            "render": True,
            "bucket_lookup": "edge_low <= p_home < edge_high, last bucket closed",
            "sentence_field": "sentence",
            "bounds_fields": ["lo", "hi"],
            "note": ("the sentence is about the bucket, not about one game; do "
                     "not render it as a band around the printed probability"),
        } if ok else {"render": False},
        "fallback": {
            "render": True,
            "statement_field": "sentence_descriptive",
            "fields": ["n", "observed_rate", "season_rates",
                       "season_rate_min", "season_rate_max"],
            "claims": ("what this bucket's games did, and what each backtest "
                       "season in it did, as counts and rates"),
            "does_not_claim": ("any coverage level, and nothing about the next "
                               "season: the season range is the spread of four "
                               "observations, not a prediction interval, and a "
                               "fourth season falls inside the range of the "
                               "other three only about half the time by "
                               "construction"),
        },
    }


def build_interval_report(segment_name, y, p, season, build_id,
                          other_segments=(), n_bins=binning.DEFAULT_N_BINS,
                          min_n=binning.DEFAULT_MIN_BIN_N, z=Z95,
                          source="per_game", provenance=None, edges=None) -> dict:
    """The whole artifact, buckets through verdict.

    `other_segments` is an iterable of (name, y, p, season) tuples used only for
    the cross-segment stress test. `edges` holds the bucket boundaries fixed
    instead of choosing equal-count ones.
    """
    strategy = "equal_count" if edges is None else "fixed_edges_merged"
    buckets, edges = bucket_table(y, p, season, n_bins=n_bins, min_n=min_n, z=z,
                                  edges=edges)
    loso = leave_one_season_out(y, p, season, edges, z=z)
    measurements = [loso]
    for name, y2, p2, s2 in other_segments:
        measurements.append(cross_segment(buckets, edges, y2, p2, s2,
                                          name="cross_segment_" + str(name)))
    seasons = sorted({int(s) for s in np.asarray(season).astype(int).tolist()})
    return {
        "schema_version": SCHEMA_VERSION,
        "artifact": "probability_intervals",
        "build_id": str(build_id),
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "record_kind": "backtest",
        "is_live_record": False,
        "source": source,
        "provenance": provenance or {},
        "segment": str(segment_name),
        "seasons": seasons,
        "nominal_coverage": NOMINAL,
        "method": {
            "object": "bucket_coverage",
            "centre": ("the bucket's realized outcome rate, never its predicted "
                       "mean, so calibration bias inside the bucket is already "
                       "in the number shown"),
            "binning": {"strategy": strategy,
                        "requested_bins": int(n_bins),
                        "min_bin_n": int(min_n), "buckets": len(buckets),
                        "edges": [round(float(e), 4) for e in edges]},
            "widening": ("Wilson 95 percent half width combined in quadrature "
                         "with z times the between-season standard deviation of "
                         "the bucket's rate"),
            "z": round(float(z), 6),
            "no_band_on_estimate": NO_BAND_ON_ESTIMATE,
        },
        "bias_check": bias_check(buckets, z=z),
        "buckets": buckets,
        "coverage": {
            "nominal": NOMINAL,
            "primary": "leave_one_season_out/season_widened",
            "measurements": measurements,
            "what_this_can_and_cannot_validate": WHAT_COVERAGE_VALIDATES,
        },
        "verdict": verdict(loso),
    }
