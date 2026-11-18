"""Does the serving path prove its own claims?

Two claims are under test here, and they are the same kind of claim: the API
says something about the model, and these tests check that the API had to earn
it rather than assert it.

1. /api/health says "healthy". Before this it meant "a pickle was read". It now
   means one real prediction completed through the same function POST
   /api/predict calls. So the tests that matter are the NEGATIVE ones: when the
   model raises, returns a non-finite probability, or disagrees with its own
   metadata, health must say unhealthy, name the reason, answer with 503, and
   above all still ANSWER. The endpoint whose job is to report failure cannot
   be the endpoint that dies of it.

2. `explanation.reconciles`. The per-factor contributions must sum, in
   log-odds, to the probability printed beside them. The API has always
   computed this and used to return `reconciles: false` with HTTP 200 and the
   probability anyway. It now fails closed with a typed ModelIntegrity error.
   See _reconciliation_residual in app.py for the argument.

Every test that needs the model SKIPS (never fails) when the artifact bundle is
absent, and the skip reason names what was missing.
"""
from __future__ import annotations

import contextlib
import json
import math
import os
import re

import numpy as np
import pytest

# Keep the import-time bundle validation a warning, exactly as the other API
# test modules do. It can only make a failure quieter, never louder.
os.environ.setdefault("NBA_API_EAGER_BUNDLE", "0")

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

needs_app = pytest.mark.skipif(
    app_module is None,
    reason=f"api.app could not be imported ({IMPORT_PROBLEM})")

needs_bundle = pytest.mark.skipif(
    app_module is None or BUNDLE_PROBLEM is not None,
    reason=f"artifact bundle unavailable, so the API cannot serve ({BUNDLE_PROBLEM})")

#: Bare NaN / Infinity tokens, which RFC 8259 forbids and no browser can parse.
NON_JSON_LITERAL = re.compile(r'(?<![\w"\-])(NaN|Infinity|-Infinity)(?![\w"])')


def strict_json(resp):
    raw = resp.get_data(as_text=True)
    found = NON_JSON_LITERAL.search(raw)
    assert found is None, "bare " + str(found.group(0)) + " token in body"
    return json.loads(raw)


@pytest.fixture
def client():
    return app_module.app.test_client()


# ---------------------------------------------------------------------------
# A proxy over the REAL bundle, with one piece broken.
# ---------------------------------------------------------------------------
# Breaking one attribute of a real bundle is the only way to test these paths
# honestly. A hand-built fake bundle would exercise the test's idea of the
# serving path; a proxy exercises the serving path.

class _BundleProxy:
    """Delegates everything to a real StateBundle except the given overrides."""

    def __init__(self, real, **overrides):
        self.__dict__["_real"] = real
        self.__dict__["_overrides"] = overrides

    def __getattr__(self, name):
        over = self.__dict__["_overrides"]
        if name in over:
            return over[name]
        return getattr(self.__dict__["_real"], name)


class _RaisingModel:
    def predict_proba(self, X):
        raise RuntimeError("this model is broken in exactly the way a monitor "
                           "needs to hear about")


class _NonFiniteModel:
    def predict_proba(self, X):
        return np.array([[float("nan"), float("nan")]])


class _OutOfRangeModel:
    """Returns a "probability" of 1.0, which is finite and still not usable."""

    def predict_proba(self, X):
        return np.array([[0.0, 1.0]])


@contextlib.contextmanager
def broken_bundle(**overrides):
    """Install a proxy over the live bundle, then put the real one back.

    The probe cache is cleared on the way in and on the way out: it is a
    statement about one specific bundle, and a cached pass from the real bundle
    would make every test below vacuous.
    """
    real = app_module.get_bundle()
    proxy = _BundleProxy(real, **overrides)
    app_module.BUNDLE = proxy
    app_module.reset_probe_cache()
    try:
        yield proxy
    finally:
        app_module.BUNDLE = real
        app_module.reset_probe_cache()


def _health(client, fresh=True):
    resp = client.get("/api/health?probe=fresh" if fresh else "/api/health")
    return resp, strict_json(resp)


# ---------------------------------------------------------------------------
# Health: the happy path still has to hold, and now means more.
# ---------------------------------------------------------------------------

@needs_app
@needs_bundle
def test_health_ran_a_real_prediction_and_says_so(client):
    resp, body = _health(client)
    assert resp.status_code == 200
    assert body["status"] == "healthy"
    assert body["model_loaded"] is True
    assert body["model_can_predict"] is True

    probe = body["probe"]
    assert probe["ran"] is True
    assert probe["ok"] is True
    # The probe is a PREDICTION, so it has a probability in the open interval
    # and a latency. Both are the evidence that it happened.
    assert 0.0 < probe["probability"] < 1.0
    assert probe["latency_ms"] is not None and probe["latency_ms"] >= 0.0
    assert probe["matchup"]["homeTeam"] and probe["matchup"]["awayTeam"]
    assert probe["matchup"]["homeTeam"] != probe["matchup"]["awayTeam"]
    # Every declared check passed, and the identity is one of them.
    assert all(probe["checks"].values()), probe["checks"]
    assert probe["checks"]["explanation_reconciles"] is True
    assert probe["build_id"] == body["build_id"]


@needs_app
@needs_bundle
def test_health_reports_the_state_age_as_a_number_not_only_as_a_date(client):
    _, body = _health(client)
    assert body["state_as_of"]
    age = body["state_age_days"]
    assert isinstance(age, (int, float)) and math.isfinite(float(age))
    assert age >= 0.0


@needs_app
@needs_bundle
def test_health_is_fast_and_cached_between_polls(client):
    """A monitor polling every few seconds must not pay for a prediction."""
    _, fresh = _health(client, fresh=True)
    first_latency = fresh["probe"]["latency_ms"]
    assert first_latency < 1000.0, "the probe is meant to be one prediction"

    _, cached = _health(client, fresh=False)
    # Byte-identical probe record: the second poll re-ran nothing.
    assert cached["probe"]["latency_ms"] == first_latency
    assert cached["probe"]["probability"] == fresh["probe"]["probability"]


# ---------------------------------------------------------------------------
# Health: the cases that used to report healthy.
# ---------------------------------------------------------------------------

@needs_app
@needs_bundle
def test_health_is_unhealthy_when_the_model_raises(client):
    with broken_bundle(model=_RaisingModel()):
        resp, body = _health(client)
    assert resp.status_code == 503
    assert body["status"] == "unhealthy"
    assert body["model_can_predict"] is False
    # The bundle DID load. That is the whole point: the old endpoint stopped
    # here and called it healthy.
    assert body["model_loaded"] is True
    assert "RuntimeError" in body["reason"]
    assert body["error"]["code"] == "ModelProbeFailed"
    assert body["error"]["request_id"]
    assert body["probe"]["ok"] is False


@needs_app
@needs_bundle
def test_health_is_unhealthy_when_the_probability_is_not_finite(client):
    with broken_bundle(model=_NonFiniteModel(), platt=None):
        resp, body = _health(client)
    assert resp.status_code == 503
    assert body["status"] == "unhealthy"
    assert body["model_can_predict"] is False
    # Refused by the serving path's own non-finite guard, which is the right
    # place for it to be refused.
    assert "PredictionUnavailable" in body["reason"]
    assert body["probe"]["checks"]["serving_path_completed"] is False


def _saturated_meta(real, intercept=60.0):
    """Metadata whose intercept saturates the logistic, so sigmoid(total) is
    exactly 1.0 and the identity still holds against a model returning 1.0."""
    meta = dict(real.meta)
    meta["intercept"] = float(intercept)
    return meta


@needs_app
@needs_bundle
def test_health_is_unhealthy_when_the_probability_is_outside_the_open_interval(client):
    """A finite 1.0 passes every finiteness check and is still not a usable
    probability: it is an infinite log-odds and no calibration covers it.

    The metadata is saturated to match, so the reconciliation gate is satisfied
    and this test isolates the open-interval check rather than re-testing the
    integrity gate below.
    """
    real = app_module.get_bundle()
    with broken_bundle(model=_OutOfRangeModel(), platt=None,
                       meta=_saturated_meta(real)):
        resp, body = _health(client)
    assert resp.status_code == 503
    assert body["status"] == "unhealthy"
    checks = body["probe"]["checks"]
    assert checks["serving_path_completed"] is True
    assert checks["probability_finite"] is True
    assert checks["probability_in_open_interval"] is False
    assert "probability_in_open_interval" in body["reason"]


@needs_app
@needs_bundle
def test_health_is_degraded_not_healthy_when_no_probe_matchup_resolves(client):
    """What a season rollover produces: the model is not disproved, but nothing
    was proved either, and that is neither healthy nor unhealthy."""
    with broken_bundle(resolve=lambda *a, **k: None):
        resp, body = _health(client)
    assert resp.status_code == 200
    assert body["status"] == "degraded"
    assert body["model_can_predict"] is False
    assert body["probe"]["ran"] is False
    assert body["probe"]["checks"]["probe_matchup_resolved"] is False
    assert "no probe matchup could be resolved" in body["reason"]


@needs_app
@needs_bundle
def test_the_probe_cannot_crash_the_endpoint(client):
    """A probe that explodes on its first line must still produce a report.

    This is the property that makes the whole feature safe to add: health is
    what a supervisor reads, so it must degrade to a JSON verdict rather than
    to Flask's HTML 500 page.
    """
    def _explode(*a, **k):
        raise KeyError("the team index is gone")

    with broken_bundle(resolve=_explode):
        resp, body = _health(client)
    assert resp.status_code == 503
    assert "application/json" in resp.headers.get("Content-Type", "")
    assert body["status"] == "unhealthy"
    assert "KeyError" in body["reason"]


@needs_app
@needs_bundle
def test_a_broken_probe_does_not_poison_later_polls(client):
    """The cache is per bundle, so recovery is visible without a restart."""
    with broken_bundle(model=_RaisingModel()):
        resp, _ = _health(client)
        assert resp.status_code == 503
    resp, body = _health(client)
    assert resp.status_code == 200
    assert body["status"] == "healthy"


# ---------------------------------------------------------------------------
# The reconciliation gate.
# ---------------------------------------------------------------------------

def _mismatched_meta(real, shift=0.75):
    """A copy of metadata.json whose intercept no longer matches the model.

    This is a bundle whose model.pkl and metadata.json disagree, which is the
    only state in which the identity can fail: a corrupt, half-written or
    hand-edited artifact. No request body can produce it.
    """
    meta = dict(real.meta)
    meta["intercept"] = float(meta["intercept"]) + shift
    return meta


@needs_app
@needs_bundle
def test_the_identity_holds_on_the_real_bundle_and_is_reported_with_its_residual(client):
    resp = client.post("/api/predict", json={"homeTeam": "bos", "awayTeam": "lal"})
    assert resp.status_code == 200
    body = strict_json(resp)
    ex = body["explanation"]
    assert ex["reconciles"] is True
    assert ex["reconciliation_tolerance"] == app_module.RECONCILIATION_TOLERANCE
    # The claim is now checkable rather than asserted: the measured residual is
    # in the body, and it is inside the declared tolerance.
    assert ex["reconciliation_residual"] is not None
    assert abs(ex["reconciliation_residual"]) <= ex["reconciliation_tolerance"]


@needs_app
@needs_bundle
def test_a_failing_reconciliation_is_refused_not_served(client):
    """The decision under test: fail closed, with a typed error.

    The old behaviour was HTTP 200 carrying a probability and
    `reconciles: false`, which is the explanation admitting in a side field
    that it is not describing the number printed beside it.
    """
    real = app_module.get_bundle()
    with broken_bundle(meta=_mismatched_meta(real)):
        resp = client.post("/api/predict",
                           json={"homeTeam": "bos", "awayTeam": "lal"})
        body = strict_json(resp)
    assert resp.status_code == 503
    assert set(body) == {"error"}, "no probability may survive this path"
    assert body["error"]["code"] == "ModelIntegrity"
    assert body["error"]["request_id"]
    msg = body["error"]["message"]
    assert "disagree" in msg and "Refusing" in msg
    # The message carries the measured gap, so the operator does not have to
    # reproduce it to size the problem.
    assert str(app_module.RECONCILIATION_TOLERANCE) in msg


@needs_app
@needs_bundle
def test_reconciles_false_is_now_unreachable_in_a_200_body(client):
    """Whatever else happens, no 200 may carry reconciles: false."""
    real = app_module.get_bundle()
    for shift in (1e-3, 0.5, -2.0):
        with broken_bundle(meta=_mismatched_meta(real, shift)):
            resp = client.post("/api/predict",
                               json={"homeTeam": "bos", "awayTeam": "den"})
            body = strict_json(resp)
        if resp.status_code == 200:
            assert body["explanation"]["reconciles"] is True, shift
        else:
            assert resp.status_code == 503, shift
            assert body["error"]["code"] == "ModelIntegrity", shift


@needs_app
@needs_bundle
def test_health_goes_unhealthy_on_the_same_mismatch_so_a_monitor_sees_it_first(client):
    """The gate and the probe check the same identity, deliberately.

    A bundle in this state fails every prediction, so it must be visible to a
    monitor rather than only to the user who happened to click.
    """
    real = app_module.get_bundle()
    with broken_bundle(meta=_mismatched_meta(real)):
        resp, body = _health(client)
    assert resp.status_code == 503
    assert body["status"] == "unhealthy"
    assert "ModelIntegrity" in body["reason"]


@needs_app
def test_the_residual_helper_is_total_and_never_raises():
    """It is called on the failure path, so it must not add a failure."""
    f = app_module._reconciliation_residual
    assert f(0.0, 0.5) == pytest.approx(0.0, abs=1e-12)
    assert f(float("inf"), 1.0) == pytest.approx(0.0, abs=1e-9)
    assert f(None, 0.5) == float("inf")
    assert f("not a number", 0.5) == float("inf")
    assert f(0.0, None) == float("inf")
