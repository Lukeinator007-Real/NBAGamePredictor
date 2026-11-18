"""Every published headline figure has to arrive with its own uncertainty.

Review round 2, section 8A: `nba/train/evaluate.py` returned nine fields and
not one of them was a standard error, `metrics.json` had six keys, and
`ModelHonestyPanel.js` printed four decimals of each against per-game standard
errors near 0.005. Three of the four printed digits were noise.

Four things are pinned here, each of which failed before the change:

  1. `evaluate()` returns a standard error for log loss, Brier, accuracy and
     AUC, and each one matches a value computed here from first principles
     rather than from the implementation.
  2. `nba/api/uncertainty.py` prefers the per-game standard errors when a
     bundle has them, falls back to the between-season standard error of the
     mean when it does not, NAMES which of the two it returned, and prefers
     the Wilson accuracy bounds already stored in `track_record.json` over
     computing a second interval.
  3. The per-season spread is reported with the pooled figure beside it and
     labelled, because a pooled ECE of 0.0120 against a per-season range of
     0.0201 to 0.0494 is two answers to two different questions.
  4. The serving path publishes both, publishes what the shipped Platt
     calibrator was actually fitted on, and carries the holdout-is-in-sample
     sentence in `limitations`.

The arithmetic half needs no data and no bundle. The served half skips when
there is no bundle, and says so.
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from nba.api import uncertainty
from nba.features.spec import HOLDOUT_IN_SAMPLE_LIMITATION
from nba.train.evaluate import (accuracy, accuracy_se, auc, auc_se, brier_se,
                                evaluate, log_loss_se)

# --------------------------------------------------------------------------
# App, without failing collection when the bundle is absent.
# --------------------------------------------------------------------------

app_module = None
IMPORT_PROBLEM = None
try:
    from api import app as app_module          # noqa: F401
except Exception as exc:                        # pragma: no cover - env dependent
    IMPORT_PROBLEM = f"{type(exc).__name__}: {exc}"

BUNDLE_PROBLEM = IMPORT_PROBLEM
if app_module is not None:
    try:
        app_module.get_bundle()
        BUNDLE_PROBLEM = None
    except Exception as exc:
        BUNDLE_PROBLEM = f"{type(exc).__name__}: {exc}"

needs_bundle = pytest.mark.skipif(
    BUNDLE_PROBLEM is not None,
    reason=f"artifact bundle unavailable, so the API cannot serve ({BUNDLE_PROBLEM})")


@pytest.fixture()
def client():
    app_module.app.config.update(TESTING=True)
    return app_module.app.test_client()


# A deterministic fold: 400 games, probabilities on a grid, outcomes fixed by a
# seeded generator so every number below is reproducible without a model.
def _fold(n=400, seed=7):
    rng = np.random.default_rng(seed)
    p = np.linspace(0.08, 0.92, n)
    y = (rng.random(n) < p).astype(int)
    return y, p


# --------------------------------------------------------------------------
# 1. The standard errors themselves.
# --------------------------------------------------------------------------


def test_log_loss_se_is_the_standard_error_of_the_per_game_loss():
    y, p = _fold()
    terms = -(y * np.log(p) + (1 - y) * np.log(1 - p))
    expected = float(terms.std(ddof=1) / math.sqrt(len(terms)))
    assert log_loss_se(y, p) == pytest.approx(expected, rel=1e-12)


def test_brier_se_is_the_standard_error_of_the_per_game_squared_error():
    y, p = _fold()
    terms = (p - y) ** 2
    expected = float(terms.std(ddof=1) / math.sqrt(len(terms)))
    assert brier_se(y, p) == pytest.approx(expected, rel=1e-12)


def test_accuracy_se_is_the_binomial_standard_error():
    y, p = _fold()
    a = accuracy(y, p)
    assert accuracy_se(y, p) == pytest.approx(
        math.sqrt(a * (1 - a) / len(y)), rel=1e-12)


def test_auc_se_is_hanley_mcneil():
    y, p = _fold()
    a = auc(y, p)
    n1, n0 = int(y.sum()), int((1 - y).sum())
    q1 = a / (2 - a)
    q2 = 2 * a * a / (1 + a)
    expected = math.sqrt((a * (1 - a) + (n1 - 1) * (q1 - a * a)
                          + (n0 - 1) * (q2 - a * a)) / (n1 * n0))
    assert auc_se(y, p) == pytest.approx(expected, rel=1e-12)


def test_standard_errors_shrink_with_the_square_root_of_n():
    """The only property a reader actually relies on, so it is asserted."""
    small_y, small_p = _fold(n=250, seed=3)
    big_y, big_p = _fold(n=4000, seed=3)
    ratio = log_loss_se(small_y, small_p) / log_loss_se(big_y, big_p)
    assert ratio == pytest.approx(math.sqrt(4000 / 250), rel=0.25)


def test_evaluate_publishes_all_four_standard_errors_and_names_the_method():
    y, p = _fold()
    m = evaluate(y, p, label="fold")
    for key in ("log_loss_se", "brier_se", "auc_se", "accuracy_se"):
        assert key in m, (
            "evaluate() must publish %s. A point estimate with no interval is "
            "what let the UI print four decimals of a figure resolved to two."
            % key)
        assert m[key] > 0
    assert m["se_method"] == "per_game"


def test_a_single_game_gets_a_zero_standard_error_rather_than_a_crash():
    """Degenerate but reachable, and inventing a width here is the one thing
    this project refuses."""
    assert log_loss_se([1], [0.6]) == 0.0
    assert brier_se([1], [0.6]) == 0.0


def test_auc_se_is_nan_when_one_class_is_absent():
    assert math.isnan(auc_se([1, 1, 1], [0.4, 0.5, 0.6]))


# --------------------------------------------------------------------------
# 2. Choosing between the two measures, and naming the choice.
# --------------------------------------------------------------------------

#: The shipped bundle's own holdout block and per-season rows, as four seasons.
HOLDOUT = {"label": "holdout", "n": 4913, "log_loss": 0.6173, "brier": 0.2144,
           "ece": 0.012, "auc": 0.7086, "accuracy": 0.6609,
           "always_home": 0.553}

PER_SEASON = [
    {"label": "2021", "n": 1230, "log_loss": 0.6249, "brier": 0.2173,
     "ece": 0.0241, "auc": 0.7028, "accuracy": 0.6593},
    {"label": "2022", "n": 1230, "log_loss": 0.6421, "brier": 0.2254,
     "ece": 0.0494, "auc": 0.6638, "accuracy": 0.6407},
    {"label": "2023", "n": 1230, "log_loss": 0.6049, "brier": 0.2089,
     "ece": 0.0327, "auc": 0.7328, "accuracy": 0.6683},
    {"label": "2024", "n": 1223, "log_loss": 0.597, "brier": 0.2059,
     "ece": 0.0201, "auc": 0.7372, "accuracy": 0.6754},
]

METRICS = {"holdout": HOLDOUT, "holdout_per_season": PER_SEASON}


def test_per_game_standard_errors_are_preferred_when_the_bundle_has_them():
    metrics = {"holdout": dict(HOLDOUT, log_loss_se=0.005, brier_se=0.0024,
                               auc_se=0.0075, accuracy_se=0.0068,
                               se_method="per_game"),
               "holdout_per_season": PER_SEASON}
    out = uncertainty.holdout_uncertainty(metrics)
    assert out["method"] == "per_game"
    assert out["standard_errors"]["log_loss"] == 0.005
    assert out["standard_errors"]["auc"] == 0.0075


def test_a_bundle_without_them_falls_back_and_says_which_measure_it_gave():
    out = uncertainty.holdout_uncertainty(METRICS)
    assert out["method"] == "between_season", (
        "the four bundles on disk carry no per-game standard error, and a "
        "between-season one must not be served as if it were one")
    assert out["n_seasons"] == 4
    # Hand-computed: mean 0.617225, sample sd 0.0203184, over sqrt(4).
    assert out["standard_errors"]["log_loss"] == pytest.approx(0.01016, abs=1e-5)


def test_a_bundle_with_neither_reports_none_rather_than_a_width():
    out = uncertainty.holdout_uncertainty({"holdout": HOLDOUT})
    assert out["method"] == "none"
    assert out["standard_errors"] == {}


def test_the_stored_wilson_bounds_are_preferred_over_recomputing_them():
    overall = {"accuracy": 0.6609, "accuracy_wilson_lo": 0.6475,
               "accuracy_wilson_hi": 0.674}
    out = uncertainty.holdout_uncertainty(METRICS, segment_overall=overall)
    ci = out["accuracy_interval"]
    assert (ci["lo"], ci["hi"]) == (0.6475, 0.674)
    assert "track_record.json" in ci["source"]


def test_accuracy_falls_back_to_a_computed_wilson_interval_not_a_normal_one():
    out = uncertainty.holdout_uncertainty(METRICS)
    ci = out["accuracy_interval"]
    assert ci["method"] == "wilson"
    # Wilson is asymmetric about the point estimate; the normal approximation
    # is not, and substituting one for the other is the "second method" this
    # module exists to avoid.
    assert ci["lo"] < 0.6609 < ci["hi"]
    assert (0.6609 - ci["lo"]) != pytest.approx(ci["hi"] - 0.6609, abs=1e-6)


# --------------------------------------------------------------------------
# 3. The per-season spread, with the pooled figure labelled beside it.
# --------------------------------------------------------------------------


def test_the_per_season_ece_spread_is_reported_against_the_pooled_figure():
    out = uncertainty.per_season_spread(METRICS)
    ece = out["spread"]["ece"]
    assert (ece["min"], ece["max"]) == (0.0201, 0.0494)
    assert ece["season_mean"] == pytest.approx(0.031575, abs=1e-6)
    assert ece["pooled"] == 0.012
    assert ece["n_seasons"] == 4
    assert out["n_seasons"] == 4


def test_the_spread_block_says_which_number_is_which():
    out = uncertainty.per_season_spread(METRICS)
    assert "pooled" in out["note"] and "one season at a time" in out["note"]


def test_a_bundle_with_no_per_season_block_yields_none():
    assert uncertainty.per_season_spread({"holdout": HOLDOUT}) is None


def test_the_per_season_rows_travel_so_a_client_can_render_them():
    out = uncertainty.per_season_spread(METRICS)
    assert [r["season"] for r in out["seasons"]] == ["2021", "2022", "2023", "2024"]
    assert out["seasons"][1]["ece"] == 0.0494


# --------------------------------------------------------------------------
# 4. The served payloads.
# --------------------------------------------------------------------------


@needs_bundle
def test_api_model_serves_the_uncertainty_and_the_spread(client):
    body = client.get("/api/model").get_json()
    unc = body["holdout_uncertainty"]
    assert unc["method"] in ("per_game", "between_season", "none")
    assert unc["note"]
    spread = body["holdout_per_season"]
    assert spread is not None, (
        "metrics.json carries holdout_per_season and nothing read it; "
        "/api/model must publish it")
    assert spread["spread"]["ece"]["max"] > spread["spread"]["ece"]["pooled"]


@needs_bundle
def test_predict_carries_the_uncertainty_and_the_spread(client):
    r = client.post("/api/predict", json={"homeTeam": "bos", "awayTeam": "den"})
    assert r.status_code == 200
    meta = r.get_json()["meta"]
    assert meta["holdout_uncertainty"]["method"] in (
        "per_game", "between_season", "none")
    assert meta["holdout_per_season"]["spread"]["ece"]["min"] is not None


@needs_bundle
def test_predict_states_that_the_holdout_is_in_sample_for_the_served_weights(client):
    """Review F1: the panel claimed the figures came from games the model never
    saw, while the same payload rendered a `trained 2000-2024` chip. The served
    limitations never mentioned the refit, so nothing repaired it in context."""
    r = client.post("/api/predict", json={"homeTeam": "bos", "awayTeam": "den"})
    limitations = r.get_json()["limitations"]
    assert HOLDOUT_IN_SAMPLE_LIMITATION in limitations
    assert "refitted" in HOLDOUT_IN_SAMPLE_LIMITATION
    assert "never saw" not in " ".join(limitations)


@needs_bundle
def test_the_served_calibration_method_is_not_asserted_as_prior_season(client):
    """`platt_prior_season` was hardcoded at three sites. Every evaluated fold
    calibrates on a complete prior season; the shipped artifact calibrates on
    the latest season present, which for the current bundle is a partial 2025.
    """
    r = client.post("/api/predict", json={"homeTeam": "bos", "awayTeam": "den"})
    prob = r.get_json()["probability"]
    cal = prob["calibration"]
    meta_season = app_module.get_bundle().meta.get("calibration_season")
    assert cal["season"] == meta_season
    if cal["is_complete_season"] is not True:
        assert prob["calibration_method"] != "platt_prior_season", (
            "the served method name must come from the metadata, not from a "
            "literal that describes the walk-forward folds instead")
        assert "prior season" not in prob["calibration_note"]
    assert cal["note"]


@needs_bundle
def test_an_absent_calibration_n_is_reported_as_unknown_not_invented(client):
    """The four bundles on disk predate `calibration_n`. A reader must be able
    to see that the size is unrecorded rather than be given a number."""
    b = app_module.get_bundle()
    cal = app_module._calibration_block(b)
    if "calibration_n" in b.meta:
        assert isinstance(cal["n_games"], int)
    else:
        assert cal["n_games"] is None
        assert "not how many games" in cal["note"]


@needs_bundle
def test_a_partial_season_calibrator_is_disclosed_in_limitations(client):
    r = client.post("/api/predict", json={"homeTeam": "bos", "awayTeam": "den"})
    body = r.get_json()
    cal = body["probability"]["calibration"]
    if cal["is_complete_season"] is True or cal["method"] == "none":
        pytest.skip("this bundle's calibrator is a complete prior season")
    joined = " ".join(body["limitations"])
    assert "most recent season in this dataset" in joined
