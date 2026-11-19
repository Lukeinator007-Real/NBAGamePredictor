"""Tests for the bucket-coverage construction: nba/evaluate/{wilson,binning,intervals}.py

Three things are being pinned here, in order of how much they matter.

1. The Wilson arithmetic, against values computed by hand and cross-checked
   against published tables. If this is wrong every interval in the product is
   wrong and nothing downstream would notice.
2. The coverage MEASUREMENT, on synthetic data whose true coverage is known in
   closed form. A coverage check that always reports 95 percent would have let
   the holdout result through, so the measurement is tested both for agreeing
   with a construction that does cover and for catching one that does not.
3. That the artifact is well-formed JSON carrying the documented keys.

None of it reads a data file, a model or a bundle.
"""
from __future__ import annotations

import json
import math

import numpy as np
import pytest

from nba.evaluate import binning, intervals
from nba.evaluate.wilson import (Z95, binomial_se, calibration_bias,
                                 combine_half_widths, wilson_interval)


# --------------------------------------------------------------------------
# 1. Wilson arithmetic against hand-computed values.
# --------------------------------------------------------------------------

def test_wilson_matches_hand_computation_for_one_of_ten():
    """k=1, n=10, z=1.96 worked through on paper:

        z^2    = 3.8416
        denom  = 10 + 3.8416          = 13.8416
        centre = (1 + 1.9208)/13.8416 = 0.2110
        half   = (1.96/13.8416) * sqrt(1*9/10 + 0.9604)
               = 0.1416024 * sqrt(1.8604) = 0.1931
        lo, hi = 0.0179, 0.4042

    which is the value standard tables give for the Wilson score interval on
    1 of 10.
    """
    lo, hi = wilson_interval(1, 10, z=1.96)
    assert round(lo, 4) == 0.0179
    assert round(hi, 4) == 0.4042


def test_wilson_matches_hand_computation_for_five_of_twenty():
    """k=5, n=20, z=1.96:

        z^2    = 3.8416
        denom  = 20 + 3.8416                               = 23.8416
        centre = (5 + 1.9208)/23.8416                      = 0.2902825
        half   = (1.96/23.8416)*sqrt(5*15/20 + 0.9604)
               = 0.08220925 * sqrt(4.7104)
               = 0.08220925 * 2.1703456            = 0.1784225
        lo, hi = 0.1119, 0.4687
    """
    lo, hi = wilson_interval(5, 20, z=1.96)
    assert round(lo, 4) == 0.1119
    assert round(hi, 4) == 0.4687
    assert (lo + hi) / 2 == pytest.approx(6.9208 / 23.8416, abs=5e-7)
    assert (hi - lo) / 2 == pytest.approx(0.1784225, abs=5e-7)


def test_wilson_is_closed_at_the_ends_not_degenerate():
    """At k=0 and k=n the interval touches the boundary exactly and keeps a
    real width on the other side, which is the whole reason for using Wilson
    rather than the normal approximation (which gives zero width here).

    For k=n the formula is exactly 1.0 at the top:
        centre + half = (n + z^2/2 + z*sqrt(z^2/4)) / (n + z^2)
                      = (n + z^2) / (n + z^2) = 1
    """
    lo, hi = wilson_interval(0, 10, z=1.96)
    assert lo == 0.0
    assert round(hi, 4) == 0.2775
    lo, hi = wilson_interval(10, 10, z=1.96)
    assert round(lo, 4) == 0.7225
    assert hi == 1.0


def test_wilson_width_shrinks_with_n_at_a_fixed_rate():
    widths = []
    for n in (50, 200, 800, 3200):
        lo, hi = wilson_interval(n // 2, n)
        widths.append(hi - lo)
    assert widths == sorted(widths, reverse=True)
    # Halving the width needs four times the games. The ratio approaches 2 from
    # below as n grows, because Wilson carries a z^2/n term the asymptotic
    # 1/sqrt(n) rule ignores, so the small-n pair is the looser of the two.
    assert widths[0] / widths[1] == pytest.approx(2.0, abs=0.06)
    assert widths[2] / widths[3] == pytest.approx(2.0, abs=0.02)


def test_wilson_rejects_impossible_counts():
    with pytest.raises(ValueError):
        wilson_interval(5, 0)
    with pytest.raises(ValueError):
        wilson_interval(11, 10)
    with pytest.raises(ValueError):
        wilson_interval(-1, 10)


def test_z95_is_the_two_sided_95_percent_quantile():
    assert round(Z95, 4) == 1.9600
    assert math.erf(Z95 / math.sqrt(2.0)) == pytest.approx(0.95, abs=1e-12)


# --------------------------------------------------------------------------
# 1b. The bias test the review actually ran.
# --------------------------------------------------------------------------

def test_reproduces_the_reviewed_bias_in_the_modal_bin():
    """The statistics review measured the modal 0.5-to-0.6 holdout bin sitting
    0.0312 above its predicted rate at 1.99 binomial standard errors, from
    predicted 0.5502, observed 0.5814, n 1003. Hand arithmetic:

        se = sqrt(0.5502 * 0.4498 / 1003) = 0.015708
        z  = 0.0312 / 0.015708            = 1.9862
    """
    bias, se, z = calibration_bias(0.5814, 0.5502, 1003)
    assert round(bias, 4) == 0.0312
    assert round(se, 4) == 0.0157
    assert round(z, 2) == 1.99
    assert abs(z) >= 1.96          # flagged at the two-sided 5 percent level


def test_binomial_se_uses_the_null_rate_and_hand_checks():
    assert binomial_se(0.5, 100) == pytest.approx(0.05, abs=1e-12)
    assert binomial_se(0.25, 1200) == pytest.approx(
        math.sqrt(0.25 * 0.75 / 1200), abs=1e-15)
    with pytest.raises(ValueError):
        binomial_se(0.5, 0)
    with pytest.raises(ValueError):
        binomial_se(1.5, 10)


def test_calibration_bias_has_no_z_where_the_null_has_no_spread():
    bias, se, z = calibration_bias(0.01, 0.0, 500)
    assert bias == pytest.approx(0.01)
    assert se is None and z is None


def test_quadrature_combination_is_a_right_triangle():
    assert combine_half_widths(3.0, 4.0) == pytest.approx(5.0)
    assert combine_half_widths(0.03, 0.0) == pytest.approx(0.03)
    assert combine_half_widths() == 0.0
    with pytest.raises(ValueError):
        combine_half_widths(-0.1)


# --------------------------------------------------------------------------
# 2. The coverage measurement, on data whose coverage is known.
# --------------------------------------------------------------------------

def test_coverage_of_counts_inclusively_and_reports_the_fraction():
    cov = intervals.coverage_of([(0.0, 1.0), (0.2, 0.4), (0.5, 0.5)],
                                [0.5, 0.9, 0.5])
    assert cov == {"pairs": 3, "covered": 2, "coverage": round(2 / 3, 4)}


def test_coverage_of_refuses_mismatched_and_inverted_input():
    with pytest.raises(ValueError):
        intervals.coverage_of([(0.0, 1.0)], [0.5, 0.5])
    with pytest.raises(ValueError):
        intervals.coverage_of([(0.9, 0.1)], [0.5])


def test_coverage_measurement_recovers_a_known_95_percent_level():
    """Intervals built as mean +- 1.96 sigma around a normal draw cover the
    draw 95 percent of the time by construction. The measurement must say so.
    """
    rng = np.random.default_rng(20261118)
    n, sigma = 20000, 0.07
    truths = rng.normal(0.5, sigma, n)
    pairs = [(0.5 - Z95 * sigma, 0.5 + Z95 * sigma)] * n
    cov = intervals.coverage_of(pairs, truths)
    assert cov["pairs"] == n
    assert cov["coverage"] == pytest.approx(0.95, abs=0.01)


def test_coverage_measurement_detects_a_band_that_is_too_narrow():
    """The same draw against a half-sigma band, whose true coverage is
    2*Phi(0.5) - 1 = 0.3829. A measurement that cannot report undercoverage is
    worthless, so this is the case that matters most.
    """
    rng = np.random.default_rng(5)
    n, sigma = 20000, 0.07
    truths = rng.normal(0.5, sigma, n)
    pairs = [(0.5 - 0.5 * sigma, 0.5 + 0.5 * sigma)] * n
    expected = math.erf(0.5 / math.sqrt(2.0))
    assert expected == pytest.approx(0.3829, abs=1e-4)
    cov = intervals.coverage_of(pairs, truths)
    assert cov["coverage"] == pytest.approx(expected, abs=0.015)


def test_coverage_measurement_detects_a_band_that_is_too_wide():
    rng = np.random.default_rng(6)
    n, sigma = 20000, 0.07
    truths = rng.normal(0.5, sigma, n)
    pairs = [(0.5 - 4.0 * sigma, 0.5 + 4.0 * sigma)] * n
    assert intervals.coverage_of(pairs, truths)["coverage"] >= 0.999


# --------------------------------------------------------------------------
# 2b. The leave-one-season-out driver, on a generator with known behaviour.
# --------------------------------------------------------------------------

def _synthetic_games(rng, seasons=8, per_season=1500, season_shift=0.0):
    """Perfectly calibrated games, optionally with a between-season shift.

    `season_shift` is the standard deviation of a per-season offset added to
    every probability in that season before the outcome is drawn, in log-odds.
    At 0.0 the seasons are exchangeable.
    """
    ys, ps, ss = [], [], []
    for i in range(seasons):
        p = rng.uniform(0.15, 0.85, per_season)
        offset = rng.normal(0.0, season_shift) if season_shift else 0.0
        odds = np.log(p / (1 - p)) + offset
        true_p = 1.0 / (1.0 + np.exp(-odds))
        ys.append((rng.random(per_season) < true_p).astype(int))
        ps.append(p)                       # the model still reports p
        ss.append(np.full(per_season, 2010 + i, dtype=int))
    return np.concatenate(ys), np.concatenate(ps), np.concatenate(ss)


def test_loso_on_exchangeable_seasons_matches_the_closed_form():
    """With no season effect the three constructions have known coverage
    against a held-out season's realized rate.

    A bucket holds about m games per season. The interval from the other k
    seasons has half width about z*sqrt(pq/km); the comparator is a mean of m
    games, so the difference has standard error sqrt(pq/m + pq/km). For k = 7
    that makes the effective multiplier z*sqrt(1/7)/sqrt(1+1/7) = 0.3536 z,
    which covers about 50 percent of the time, not 95. Adding the comparator's
    own spread (realization_widened) restores the nominal level.

    This is exactly why the holdout verdict reads the way it does, so it is
    pinned here on data where the right answer is known.
    """
    rng = np.random.default_rng(99)
    y, p, s = _synthetic_games(rng)
    _buckets, edges = intervals.bucket_table(y, p, s)
    loso = intervals.leave_one_season_out(y, p, s, edges)

    assert loso["wilson_only"]["pairs"] >= 40
    assert 0.35 <= loso["wilson_only"]["coverage"] <= 0.70
    assert loso["realization_widened"]["coverage"] >= 0.90
    # The orderings are structural: each construction contains the last.
    assert (loso["wilson_only"]["covered"]
            <= loso["season_widened"]["covered"]
            <= loso["realization_widened"]["covered"])


def test_loso_widening_helps_when_seasons_really_do_differ():
    """With a real between-season shift the pooled Wilson interval collapses
    and the dispersion widening is what recovers it. If widening ever stops
    helping here, it is not measuring what it claims to.
    """
    rng = np.random.default_rng(7)
    y, p, s = _synthetic_games(rng, season_shift=0.30)
    _buckets, edges = intervals.bucket_table(y, p, s)
    loso = intervals.leave_one_season_out(y, p, s, edges)
    assert loso["season_widened"]["coverage"] > loso["wilson_only"]["coverage"]
    assert loso["realization_widened"]["coverage"] > loso["wilson_only"]["coverage"]


def test_loso_skips_pairs_too_thin_to_be_evidence():
    rng = np.random.default_rng(11)
    y, p, s = _synthetic_games(rng, seasons=3, per_season=200)
    _buckets, edges = intervals.bucket_table(y, p, s, min_n=40)
    loso = intervals.leave_one_season_out(y, p, s, edges, min_season_n=60)
    assert loso["skipped_pairs"] > 0
    assert loso["wilson_only"]["pairs"] + loso["skipped_pairs"] >= 3


# --------------------------------------------------------------------------
# 2c. Binning.
# --------------------------------------------------------------------------

def test_equal_count_bins_are_balanced_and_respect_the_floor():
    rng = np.random.default_rng(3)
    p = rng.uniform(0.05, 0.95, 4000)
    labels, edges = binning.bin_assignments(p, n_bins=10, min_n=150)
    counts = np.bincount(labels)
    assert counts.sum() == 4000
    assert counts.min() >= 150
    assert len(edges) == counts.size + 1
    assert edges[0] == 0.0 and edges[-1] == 1.0
    assert list(edges) == sorted(edges)
    assert counts.max() - counts.min() <= 2


def test_thin_tails_are_merged_rather_than_published():
    """The shipped equal-width table has a 5-game bin. Nothing this module
    emits may be that thin, whichever strategy chose the edges.
    """
    p = np.concatenate([np.full(5, 0.05), np.full(116, 0.16),
                        np.full(363, 0.26), np.full(900, 0.55),
                        np.full(41, 0.95)])
    labels, edges = binning.assignments_from_edges(
        p, [i / 10 for i in range(11)], min_n=150)
    counts = np.bincount(labels)
    assert counts.min() >= 150
    assert counts.sum() == p.size
    assert edges[0] == 0.0 and edges[-1] == 1.0
    # Every surviving edge was one of the originals.
    assert all(round(e * 10, 6) == round(round(e * 10), 6) for e in edges)


def test_equal_values_never_straddle_a_bucket_boundary():
    p = np.concatenate([np.full(500, 0.4), np.full(500, 0.6)])
    labels, _edges = binning.bin_assignments(p, n_bins=10, min_n=100)
    assert len({int(v) for v in labels[:500]}) == 1
    assert len({int(v) for v in labels[500:]}) == 1


def test_place_puts_outside_values_in_the_end_buckets():
    edges = np.asarray([0.0, 0.3, 0.7, 1.0])
    assert list(binning.place([-0.5, 0.1, 0.5, 0.9, 1.5], edges)) == [0, 0, 1, 2, 2]


# --------------------------------------------------------------------------
# 3. The artifact.
# --------------------------------------------------------------------------

def _report(seed=2026):
    rng = np.random.default_rng(seed)
    y, p, s = _synthetic_games(rng, seasons=5, per_season=1200)
    y2, p2, s2 = _synthetic_games(rng, seasons=3, per_season=900)
    return intervals.build_interval_report("holdout", y, p, s, "test_build",
                                           other_segments=[("validation", y2, p2, s2)])


def test_interval_artifact_is_well_formed_json_with_the_documented_keys():
    report = _report()
    text = json.dumps(report, indent=2, allow_nan=False)   # no NaN tokens
    back = json.loads(text)
    for key in ("schema_version", "artifact", "build_id", "generated_utc",
                "record_kind", "is_live_record", "source", "provenance",
                "segment", "seasons", "nominal_coverage", "method",
                "bias_check", "buckets", "coverage", "verdict"):
        assert key in back, key
    assert back["artifact"] == "probability_intervals"
    assert back["record_kind"] == "backtest"
    assert back["is_live_record"] is False
    assert back["nominal_coverage"] == 0.95
    assert intervals.FILENAME == "probability_intervals.json"


def test_every_bucket_carries_its_documented_fields():
    report = _report()
    assert report["buckets"], "a report with no buckets is not a report"
    for b in report["buckets"]:
        for key in ("index", "edge_low", "edge_high", "p_low", "p_high", "n",
                    "predicted_mean", "observed_rate", "observed_k",
                    "wilson_lo", "wilson_hi", "bias", "bias_se", "bias_z",
                    "bias_flagged", "season_rates", "season_rate_min",
                    "season_rate_max", "seasons_usable", "between_season_sd",
                    "lo", "hi", "half_width", "sentence",
                    "sentence_descriptive"):
            assert key in b, key
        assert b["n"] >= binning.DEFAULT_MIN_BIN_N
        assert 0.0 <= b["lo"] <= b["observed_rate"] <= b["hi"] <= 1.0
        # The shipped bounds are never narrower than the sampling interval.
        assert b["lo"] <= b["wilson_lo"] + 1e-9
        assert b["hi"] >= b["wilson_hi"] - 1e-9
        assert b["edge_low"] <= b["p_low"] <= b["p_high"] <= b["edge_high"]


def test_buckets_partition_the_sample():
    rng = np.random.default_rng(31)
    y, p, s = _synthetic_games(rng, seasons=4, per_season=1000)
    buckets, _edges = intervals.bucket_table(y, p, s)
    assert sum(b["n"] for b in buckets) == y.size
    assert sum(b["observed_k"] for b in buckets) == int(y.sum())


def test_the_interval_is_centred_on_the_realized_rate_not_the_prediction():
    """The bias correction is the centring. A bucket that ran hot must report
    the hot rate, or the artifact is restating the model's own claim.
    """
    rng = np.random.default_rng(4)
    y, p, s = _synthetic_games(rng, seasons=4, per_season=1500)
    hot = rng.random(y.size) < 0.25
    y[hot] = 1                                     # force an upward bias
    buckets, _edges = intervals.bucket_table(y, p, s)
    assert any(b["bias_flagged"] for b in buckets)
    for b in buckets:
        centre = (b["lo"] + b["hi"]) / 2.0
        assert centre == pytest.approx(b["observed_rate"], abs=0.02)
        if b["bias_flagged"]:
            assert b["observed_rate"] > b["predicted_mean"]


def test_verdict_refuses_a_band_on_the_estimate_whatever_the_coverage():
    report = _report()
    v = report["verdict"]
    assert v["ship_band_on_estimate"] is False
    assert v["decision"] in ("bucket_coverage", "neither")
    assert "band on an estimate" in v["no_band_on_estimate"]


def test_verdict_ships_nothing_when_measured_coverage_is_short():
    loso = {"wilson_only": {"pairs": 40, "covered": 20, "coverage": 0.5},
            "season_widened": {"pairs": 40, "covered": 28, "coverage": 0.7},
            "realization_widened": {"pairs": 40, "covered": 38, "coverage": 0.95},
            "by_bucket": [{"index": 0, "seasons": 4, "covered_widened": 3,
                           "covered_wilson": 2, "covered_realization": 4,
                           "skipped": 0}]}
    v = intervals.verdict(loso)
    assert v["decision"] == "neither"
    assert v["render_interval_in_ui"] is False
    assert v["ui"]["render"] is False
    assert v["fallback"]["render"] is True       # the descriptive line survives


def test_verdict_ships_the_bucket_sentence_when_coverage_holds():
    loso = {"wilson_only": {"pairs": 40, "covered": 30, "coverage": 0.75},
            "season_widened": {"pairs": 40, "covered": 38, "coverage": 0.95},
            "realization_widened": {"pairs": 40, "covered": 40, "coverage": 1.0},
            "by_bucket": [{"index": 0, "seasons": 4, "covered_widened": 4,
                           "covered_wilson": 3, "covered_realization": 4,
                           "skipped": 0}]}
    v = intervals.verdict(loso)
    assert v["decision"] == "bucket_coverage"
    assert v["render_interval_in_ui"] is True
    assert v["ui"]["sentence_field"] == "sentence"


def test_verdict_ships_nothing_on_too_few_pairs_even_at_full_coverage():
    loso = {"wilson_only": {"pairs": 4, "covered": 4, "coverage": 1.0},
            "season_widened": {"pairs": 4, "covered": 4, "coverage": 1.0},
            "realization_widened": {"pairs": 4, "covered": 4, "coverage": 1.0},
            "by_bucket": [{"index": 0, "seasons": 2, "covered_widened": 2,
                           "covered_wilson": 2, "covered_realization": 2,
                           "skipped": 0}]}
    v = intervals.verdict(loso)
    assert v["decision"] == "neither"
    assert "usable" in v["reason"]


def test_scale_scan_is_marked_unshippable():
    report = _report()
    scan = report["coverage"]["measurements"][0]["scale_scan"]
    assert scan["in_sample"] is True and scan["shippable"] is False
    coverages = [r["coverage"] for r in scan["rows"]]
    assert coverages == sorted(coverages)        # wider never covers less


# --------------------------------------------------------------------------
# 4. The refusal is worded for what the measurement actually establishes.
# --------------------------------------------------------------------------
#
# Review round 2, section 8A. The artifact's 0.8571 leave-one-season-out
# coverage reproduces only at a standard normal quantile. The widening term is
# z times a between-season standard deviation estimated from three seasons,
# which is two degrees of freedom, and taking that term at a t quantile instead
# puts the coverage above the 0.90 accept floor. Refusing to ship is still the
# right call, and nothing user-facing was wrong, but "measured below nominal"
# claims a result the data does not support either way.
#
# T3 and T2 below are the two-sided 95 percent Student t quantiles at 3 and 2
# degrees of freedom. Spelled out for the same reason Z95 is: no scipy.
T3 = 3.182446305284261
T2 = 4.302652729911275


def _shipped_artifact():
    """The promoted bundle's probability_intervals.json, or skip."""
    from pathlib import Path

    artifacts = Path(__file__).resolve().parents[1] / "artifacts"
    ptr = artifacts / "CURRENT"
    if not ptr.is_file():
        pytest.skip("no Back-End/artifacts/CURRENT to read the verdict from")
    f = artifacts / ptr.read_text(encoding="utf-8").strip() / intervals.FILENAME
    if not f.is_file():
        pytest.skip("the CURRENT bundle carries no %s" % intervals.FILENAME)
    return json.loads(f.read_text(encoding="utf-8"))


def _loso_coverage_from_season_rates(buckets, z_wilson, z_tau):
    """Rebuild the leave-one-season-out coverage from the artifact's own rates.

    This is the recomputation the review did, written out so the claim can be
    re-run rather than taken on trust. Only the dispersion term's quantile is
    varied: a Wilson interval is a large-sample binomial construction and has
    no degrees of freedom to spend, while tau does.
    """
    pairs = covered = 0
    for b in buckets:
        rates = b.get("season_rates") or []
        for held in rates:
            rest = [r for r in rates if r["season"] != held["season"]]
            n_rest = sum(r["n"] for r in rest)
            if (held["n"] < intervals.MIN_SEASON_BUCKET_N
                    or n_rest < intervals.MIN_SEASON_BUCKET_N):
                continue
            k_rest = sum(round(r["rate"] * r["n"]) for r in rest)
            centre = k_rest / n_rest
            lo, hi = wilson_interval(int(k_rest), int(n_rest), z_wilson)
            vals = [r["rate"] for r in rest if r["usable"]]
            tau = (float(np.std(np.asarray(vals, float), ddof=1))
                   if len(vals) > 1 else 0.0)
            half = combine_half_widths(max(centre - lo, hi - centre), z_tau * tau)
            pairs += 1
            covered += int(max(0.0, centre - half) <= held["rate"]
                           <= min(1.0, centre + half))
    return pairs, (covered / pairs if pairs else None)


def test_the_shipped_coverage_figure_reproduces_only_at_the_normal_quantile():
    """The published figure is reproducible, and the published decision is the
    arithmetic on it rather than a separate claim.

    This test was written when the shipped artifact measured 0.8571 over 28
    pairs, below the 0.90 floor, and it pinned the ordering
    ``at_z < floor <= at_t3 <= at_t2``: the accept floor sat INSIDE the range
    one undefended quantile choice spans, which is why the verdict was reworded
    to "not resolved" rather than "measured below nominal".

    Holdout opening 6 moved the measurement. The promoted bundle now measures
    0.9250 over 40 pairs, so the floor no longer sits inside that range and that
    ordering is simply false of this artifact. It is re-derived here rather than
    dropped, and what replaces it is strictly more than it asserted:

    * the recomputation from the artifact's own ``season_rates`` still has to
      land on the figure the artifact published, which is the check that makes
      every other number here mean anything;
    * a wider dispersion quantile cannot cover less, so the three figures must
      be ordered, which is the quantile-sensitivity statement the old ordering
      carried, with the floor's position no longer baked in;
    * and the artifact's own ``decision`` must be exactly what comparing the
      recomputed figure against the published floor says it should be. That is
      a tie between the shipped verdict and the arithmetic that the previous
      version of this test did not make at all.

    So if a future build drops back under the floor, the last assertion is what
    notices, in either direction.
    """
    art = _shipped_artifact()
    measured = art["verdict"]["measured_coverage"]
    pairs, at_z = _loso_coverage_from_season_rates(art["buckets"], Z95, Z95)
    assert pairs == art["verdict"]["pairs"]
    assert at_z == pytest.approx(measured, abs=5e-4), (
        "the recomputation from the artifact's own season_rates must land on "
        "the figure the artifact published, or this test is measuring "
        "something else")

    _, at_t3 = _loso_coverage_from_season_rates(art["buckets"], Z95, T3)
    _, at_t2 = _loso_coverage_from_season_rates(art["buckets"], Z95, T2)
    assert at_z <= at_t3 <= at_t2, (
        "widening the dispersion term cannot cover less: measured %r at z, "
        "%r at t(3), %r at t(2)" % (at_z, at_t3, at_t2))
    assert at_z < at_t2, (
        "the measurement is supposed to be sensitive to the quantile this "
        "module does not argue for; every quantile gave %r, so the caveat in "
        "the artifact no longer describes anything" % (at_z,))

    floor = art["verdict"]["accept_floor"]
    expected = "bucket_coverage" if at_z >= floor else "neither"
    assert art["verdict"]["decision"] == expected, (
        "the artifact measured %r at the standard normal quantile against a "
        "%r floor, so its decision should be %r; it published %r"
        % (at_z, floor, expected, art["verdict"]["decision"]))
    assert art["verdict"]["render_interval_in_ui"] is (expected == "bucket_coverage")


def test_a_failing_verdict_says_not_resolved_rather_than_below_nominal():
    loso = {"wilson_only": {"pairs": 28, "covered": 15, "coverage": 0.5357},
            "season_widened": {"pairs": 28, "covered": 24, "coverage": 0.8571},
            "realization_widened": {"pairs": 28, "covered": 28, "coverage": 1.0},
            "dispersion_df": 2,
            "quantile": "standard normal",
            "by_bucket": [{"index": 0, "seasons": 4, "covered_widened": 3,
                           "covered_wilson": 2, "covered_realization": 4,
                           "skipped": 0}]}
    v = intervals.verdict(loso)
    assert v["decision"] == "neither"
    reason = v["reason"]
    assert "NOT RESOLVED" in reason
    assert "2-degree-of-freedom dispersion estimate" in reason
    assert "t quantile" in reason
    # The old wording, which asserted a measurement the data does not support.
    assert "below the 0.90 floor. A band labelled" not in reason
    assert v["dispersion_df"] == 2
    # The caveat must describe THIS measurement and no other. It used to be a
    # hardcoded constant asserting "0.9286 at t(3), 1.0000 at t(2), against
    # 0.8571 at z" and "nothing ships", which were one build's figures and that
    # build's outcome. Holdout opening 6 moved coverage to 0.9250 over 40 pairs
    # and the constant kept asserting the old trio from inside an artifact
    # whose own reason field two keys away reported the new one. So assert the
    # property rather than the words: it names its own degrees of freedom, and
    # it carries no figure that belongs to a different build.
    cav = v["quantile_caveat"]
    assert "%d degrees of freedom" % v["dispersion_df"] in cav
    # Note what is NOT banned: the coverage figure itself. 0.8571 is a perfectly
    # good thing for this caveat to say when 0.8571 is what this measurement
    # measured, which is the case here. What is banned is a figure or an outcome
    # that no longer follows from the artifact carrying the sentence: the
    # alternative-quantile trio, which was computed once on a build with seven
    # buckets, and the flat claim that nothing ships, which stopped being true
    # the moment coverage crossed the floor.
    for stale in ("t(3) = 3.182", "t(2) = 4.303", "0.9286 at t", "1.0000 at t",
                  "nothing ships", "Either way nothing ships"):
        assert stale not in cav, (
            "the quantile caveat names %r, which is a figure or an outcome from "
            "a particular build. It ships inside the artifact it describes, so "
            "anything specific in it has to be computed from that artifact." % stale)


def test_the_loso_measurement_records_its_own_degrees_of_freedom():
    report = _report()
    loso = report["coverage"]["measurements"][0]
    assert loso["name"] == "leave_one_season_out"
    # _report builds five seasons, so each pair's tau rests on four of them.
    assert loso["dispersion_df"] == 3
    assert loso["quantile"] == "standard normal"
    cav = loso["quantile_caveat"]
    # Composed from the measurement, so it states the measurement's own numbers.
    assert "%d degrees of freedom" % loso["dispersion_df"] in cav
    assert "%.4f" % loso["season_widened"]["coverage"] in cav
    assert "%d (bucket, season) pairs" % loso["season_widened"]["pairs"] in cav
    # And it still makes the point the constant existed to make.
    assert "RESOLVED ONLY TO THE EXTENT" in cav
