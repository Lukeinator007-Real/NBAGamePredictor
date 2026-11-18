"""The observed training range, persisted and preferred over the sigma band.

WHAT THIS PINS. The out-of-support check had no observed range to read, so it
stood in a four-sigma band around the training mean, and that band misses in
both directions. Measured on the 30,371 rows the shipped model is fitted and
calibrated on:

  WIDER than the data   D_elo by 25.684, D_pm by 0.478, D_b2b by 0.967, so the
                        API publishes an in-support range that admits values no
                        training row ever took. D_b2b's band runs -2.236 to
                        1.967 on a feature whose only values are -1, 0 and +1,
                        which makes the guard structurally blind to it.
  NARROWER than the     D_talent, D_avail, D_n_rot, D_hhi, D_rest and
  data                  D_std_net, so it labels real training rows out of
                        support.

The build now persists the observed min and max per feature and
`spec.support_range` prefers it. Backward compatibility is part of the
contract, not an afterthought: four bundles on disk carry a feature_spec.json
written before the key existed and every one of them must still load.
"""
import json

import pytest

from nba.features import spec as sp
from nba.features.spec import (EXTRAPOLATION_SIGMA_THRESHOLD, IMPUTATION_KEY,
                               OBSERVED_RANGE_KEY, SUPPORT_BASIS_OBSERVED,
                               SUPPORT_BASIS_SIGMA, default_spec,
                               is_out_of_support, observed_features,
                               observed_range_record, support_range)
from nba.features.state_store import (FEATURE_SPEC_FILENAME,
                                      feature_spec_mismatches,
                                      verify_feature_spec)

#: Measured on the 30,371 fitted rows.
OBSERVED = {
    "D_elo": {"min": -539.192476, "max": 568.023748},
    "D_talent": {"min": -5.938062, "max": 5.572925},
    "D_pm": {"min": -9.265173, "max": 9.611102},
    "D_avail": {"min": -0.299672, "max": 0.316707},
    "D_n_rot": {"min": -12.0, "max": 11.0},
    "D_hhi": {"min": -0.064816, "max": 0.057502},
    "D_rest": {"min": -5.0, "max": 5.0},
    "D_b2b": {"min": -1.0, "max": 1.0},
    "D_std_net": {"min": -31.179531, "max": 40.0},
}

#: The shipped bundle's (scaler_mean, scaler_scale) per feature, copied from
#: artifacts/<CURRENT>/metadata.json. The whole point of the four-sigma band is
#: that it is computed from exactly these two numbers, so the comparison below
#: has to use the real ones.
SCALER = {
    "D_elo": (-0.177378, 148.471320),
    "D_talent": (-0.003657, 1.330713),
    "D_pm": (-0.014490, 2.525904),
    "D_avail": (-0.000124, 0.052791),
    "D_n_rot": (-0.018390, 1.422526),
    "D_hhi": (0.000058, 0.013501),
    "D_rest": (0.230969, 1.077342),
    "D_b2b": (-0.134357, 0.525435),
    "D_std_net": (-0.091777, 7.390177),
}

#: The three features whose four-sigma band reaches PAST the observed range,
#: with the measured overshoot on the high side.
BAND_WIDER_THAN_DATA = {"D_elo": 25.684, "D_pm": 0.478, "D_b2b": 0.967}

#: The six where it stops INSIDE the observed range, so real training rows are
#: labelled out of support.
BAND_NARROWER_THAN_DATA = ("D_talent", "D_avail", "D_n_rot", "D_hhi",
                           "D_rest", "D_std_net")


def test_the_sigma_band_admits_values_no_training_row_took():
    """The measurement this whole change exists because of.

    Not a tautology: the three bands below are computed from the shipped
    scaler statistics and compared with the observed range, and each one
    reaches past it.
    """
    thr = EXTRAPOLATION_SIGMA_THRESHOLD
    for name, overshoot in BAND_WIDER_THAN_DATA.items():
        mean, sd = SCALER[name]
        band = support_range(name, mean, sd, observed=None, threshold=thr)
        assert band["basis"] == SUPPORT_BASIS_SIGMA
        assert band["high"] > OBSERVED[name]["max"], (
            f"{name}: the sigma band stops at {band['high']:.3f} and the data "
            f"stops at {OBSERVED[name]['max']:.3f}")
        assert band["high"] - OBSERVED[name]["max"] == pytest.approx(
            overshoot, abs=0.01), f"{name}: the measured overshoot moved"
        # And a value in the gap is admitted by the stand-in and refused by
        # the measured range, which is the behaviour change in one line.
        gap = (band["high"] + OBSERVED[name]["max"]) / 2.0
        assert not is_out_of_support(gap, band)
        assert is_out_of_support(gap, support_range(name, mean, sd,
                                                    observed=OBSERVED))


def test_b2b_is_structurally_blind_under_the_sigma_band_and_is_not_under_the_range():
    """D_b2b takes only -1, 0 and +1, and its sigma band runs past both ends."""
    mean, sd = SCALER["D_b2b"]
    sigma_band = support_range("D_b2b", mean, sd)
    assert sigma_band["low"] == pytest.approx(-2.2362, abs=1e-3)
    assert sigma_band["high"] == pytest.approx(1.9669, abs=1e-3)
    # Nothing a served vector can carry is outside that, so the guard can never
    # fire on this feature.
    for v in (-1.0, 0.0, 1.0, 1.5):
        assert not is_out_of_support(v, sigma_band)

    range_band = support_range("D_b2b", mean, sd, observed=OBSERVED)
    assert (range_band["low"], range_band["high"]) == (-1.0, 1.0)
    assert is_out_of_support(1.5, range_band)
    for v in (-1.0, 0.0, 1.0):
        assert not is_out_of_support(v, range_band), (
            "a value the training data took is in support, including at the "
            "boundary")


def test_the_observed_range_stops_labelling_real_training_rows():
    """On the six features where the band is narrower than the data."""
    for name in BAND_NARROWER_THAN_DATA:
        mean, sd = SCALER[name]
        sigma_band = support_range(name, mean, sd)
        edge = OBSERVED[name]["max"]
        assert is_out_of_support(edge, sigma_band), (
            f"{name}: the sigma band already labels its own training maximum "
            f"out of support")
        assert not is_out_of_support(edge, support_range(name, mean, sd,
                                                         observed=OBSERVED))


def test_support_range_falls_back_when_the_build_persisted_nothing():
    mean, sd = SCALER["D_elo"]
    band = support_range("D_elo", mean, sd, observed={})
    assert band["basis"] == SUPPORT_BASIS_SIGMA and band["low"] is not None
    # And degenerates honestly rather than inventing a band.
    for mean, sd in ((None, None), (1.0, 0.0), ("x", "y")):
        bad = support_range("D_elo", mean, sd)
        assert bad == {"low": None, "high": None, "basis": SUPPORT_BASIS_SIGMA}
    assert not is_out_of_support(1e9, {"low": None, "high": None})
    assert not is_out_of_support(None, support_range("D_b2b", observed=OBSERVED))
    assert not is_out_of_support(float("nan"),
                                 support_range("D_b2b", observed=OBSERVED))
    assert not is_out_of_support(1.0, None)


def test_observed_features_accepts_either_shape():
    rec = observed_range_record(OBSERVED, 30371, "the fitted rows")
    assert observed_features(rec) == observed_features(OBSERVED)
    assert observed_features(None) == {} and observed_features({}) == {}
    assert support_range("D_b2b", observed=rec)["basis"] == SUPPORT_BASIS_OBSERVED


def test_the_record_says_which_rows_it_measured():
    """A range with no row basis is not a measurement anybody can use."""
    rec = observed_range_record(OBSERVED, 30371, "the 30,371 fitted rows")
    assert rec["n_rows"] == 30371
    assert "30,371" in rec["rows_basis"]
    assert rec["measured_by"].startswith("nba.features.assemble")
    assert rec["features"]["D_b2b"] == {"min": -1.0, "max": 1.0}
    assert json.loads(json.dumps(rec)) == rec, "the record must be JSON"


def test_a_none_bound_survives_the_record():
    rec = observed_range_record({"D_x": {"min": None, "max": None}}, 0, "none")
    assert rec["features"]["D_x"] == {"min": None, "max": None}
    assert support_range("D_x", 0.0, 1.0, observed=rec)["basis"] == SUPPORT_BASIS_SIGMA


# ---------------------------------------------------------------------------
# The spec payload stays backward compatible
# ---------------------------------------------------------------------------

def test_the_new_keys_are_additive_and_nothing_already_there_moves():
    spec = default_spec()
    plain = spec.to_json()
    rec = observed_range_record(OBSERVED, 30371, "fitted rows")
    widened = spec.to_json(observed=rec, imputation={"rate": {}})
    assert OBSERVED_RANGE_KEY not in plain and IMPUTATION_KEY not in plain
    assert widened[OBSERVED_RANGE_KEY] == rec
    for key in ("names", "features"):
        assert widened[key] == plain[key]


def test_an_older_spec_without_the_new_keys_still_verifies():
    """Four bundles on disk were written before these keys existed."""
    old = default_spec().to_json()
    assert feature_spec_mismatches(old) == ()
    verify_feature_spec(old)


def test_the_new_keys_cannot_make_a_bundle_refuse_to_load():
    spec = default_spec()
    widened = spec.to_json(
        observed=observed_range_record(OBSERVED, 30371, "fitted rows"),
        imputation={"rate": {n: 0.0 for n in spec.names}})
    assert feature_spec_mismatches(widened) == ()
    verify_feature_spec(widened)


def test_a_real_spec_mismatch_is_still_caught_with_the_keys_present():
    """The additive keys must not have loosened the verifier."""
    spec = default_spec()
    widened = spec.to_json(
        observed=observed_range_record(OBSERVED, 30371, "fitted rows"))
    widened["features"][0]["prior"] = 99.0
    problems = feature_spec_mismatches(widened)
    assert any("prior" in p for p in problems), problems


def test_the_filename_the_build_writes_is_the_one_the_loader_reads():
    assert FEATURE_SPEC_FILENAME == "feature_spec.json"
    assert hasattr(sp, "OBSERVED_RANGE_KEY") and hasattr(sp, "IMPUTATION_KEY")
