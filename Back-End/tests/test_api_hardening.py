"""Startup, serving and out-of-support hardening tests for the Flask API.

Three halves, in order of how much they need:

  * Pure tests over `_extrapolation` and the sigma arithmetic. These need
    nothing but the source and the live feature spec, so they run in any clone.
  * Test-client tests that need the app but NOT the model: the bundle loader is
    replaced with a stub, which is also the only honest way to assert "one load
    under concurrency" and "a failed load is not retried".
  * Test-client tests against the real model. The artifact pickles are
    gitignored, so these SKIP (never fail) when the bundle is absent, and the
    skip reason names what was missing.

What is under test, in one line each:
  - a cold app under concurrent load calls load_current() exactly once
  - a FAILED load is remembered, not retried on every request
  - an unknown route and a wrong method return the typed JSON envelope
  - an oversized body is refused with a typed 413 before anything parses it
  - leaving the fitted input range sets `calibrated: false` and the
    `extrapolated` tier, and names the features that left, with distances
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import sys
import threading
import time

import pytest

# Downgrade the import-time bundle validation to a warning. api/app.py already
# does this when pytest is in sys.modules, so this only matters if this module
# is somehow imported first by something that is not pytest. It can never make
# a failure louder, only quieter.
os.environ.setdefault("NBA_API_EAGER_BUNDLE", "0")

app_module = None
IMPORT_PROBLEM = None
try:
    from api import app as app_module          # noqa: F401  (namespace package)
except Exception as exc:                        # pragma: no cover - env dependent
    IMPORT_PROBLEM = f"{type(exc).__name__}: {exc}"

#: Captured at COLLECTION time, before any test has run and before the probe
#: below, because the question "did the eager startup check run at import?"
#: cannot be asked later: the loader stubs in this file reset the counter.
IMPORT_TIME_LOAD_ATTEMPTS = (None if app_module is None
                             else app_module.BUNDLE_LOAD_ATTEMPTS)
IMPORT_TIME_SETTLED = (None if app_module is None
                       else (app_module.BUNDLE is not None
                             or app_module.BUNDLE_ERROR is not None))

BundleError = None
if app_module is not None:
    from nba.api.bundle import BundleError      # noqa: F401
    from nba.features.spec import (EXTRAPOLATION_SIGMA_THRESHOLD,
                                   default_spec)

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
    """Parse a response the way a browser does: no NaN, no Infinity, ever."""
    raw = resp.get_data(as_text=True)
    found = NON_JSON_LITERAL.search(raw)
    assert found is None, "bare " + str(found.group(0)) + " token in body"
    return json.loads(raw)


def assert_typed_error(resp, status, code):
    assert resp.status_code == status, resp.get_data(as_text=True)[:400]
    ctype = resp.headers.get("Content-Type", "")
    assert "application/json" in ctype, "non-JSON error body: " + ctype
    body = strict_json(resp)
    assert set(body) == {"error"}, body
    err = body["error"]
    assert err["code"] == code, err
    assert isinstance(err["message"], str) and err["message"]
    assert isinstance(err["request_id"], str) and err["request_id"]
    return err


@contextlib.contextmanager
def stub_loader(fn):
    """Replace the bundle loader, with the cache cleared before AND after.

    Clearing afterwards matters: a stub left in the module global would make
    every later test in the session, in this file or any other, predict against
    an object that is not a model.
    """
    original = app_module.load_current
    original_startup = app_module.STARTUP_BUNDLE_ERROR
    app_module.reset_bundle_cache()
    app_module.load_current = fn
    try:
        yield
    finally:
        app_module.load_current = original
        app_module.reset_bundle_cache()
        app_module.STARTUP_BUNDLE_ERROR = original_startup


@pytest.fixture
def client():
    return app_module.app.test_client()


# ---------------------------------------------------------------------------
# Pure: the out-of-support arithmetic, no model and no Flask needed.
# ---------------------------------------------------------------------------

def _flat_meta(names, mean=0.0, sd=1.0):
    return {"scaler_mean": {n: mean for n in names},
            "scaler_scale": {n: sd for n in names}}


@needs_app
def test_threshold_is_declared_and_plausible():
    # Declared next to the spec, not buried in the API, and in the band the
    # review round argued for: above the 2.9 sigma of one player marked out,
    # below the 6.9 sigma of three.
    assert 3.0 < float(EXTRAPOLATION_SIGMA_THRESHOLD) < 5.0


@needs_app
def test_centred_vector_is_not_extrapolated():
    spec = default_spec()
    names = list(spec.names)
    x = [0.0] * len(names)
    ext = app_module._extrapolation(x, spec, _flat_meta(names))
    assert ext["is_extrapolated"] is False
    assert ext["n_features_out_of_support"] == 0
    assert ext["features"] == []
    assert ext["features_out_of_support"] == []
    assert ext["max_abs_sigma"] == 0.0
    assert ext["threshold_sigma"] == float(EXTRAPOLATION_SIGMA_THRESHOLD)


@needs_app
def test_one_feature_past_the_threshold_is_named_with_its_distance():
    spec = default_spec()
    names = list(spec.names)
    thr = float(EXTRAPOLATION_SIGMA_THRESHOLD)
    target = names[3]
    x = [0.0] * len(names)
    x[3] = thr + 0.5                      # 0.5 sigma past the line, upwards
    ext = app_module._extrapolation(x, spec, _flat_meta(names))
    assert ext["is_extrapolated"] is True
    assert ext["features_out_of_support"] == [target]
    assert ext["max_abs_sigma_feature"] == target
    row = ext["features"][0]
    assert row["name"] == target
    assert row["direction"] == "above"
    assert row["abs_sigma"] == pytest.approx(thr + 0.5, abs=0.01)
    assert row["sigma_past_threshold"] == pytest.approx(0.5, abs=0.01)
    assert row["training_mean"] == 0.0
    assert row["training_sd"] == 1.0
    assert row["in_support_range"]["low"] == pytest.approx(-thr, abs=0.01)
    assert row["in_support_range"]["high"] == pytest.approx(thr, abs=0.01)
    # The plain-language note names the feature, so the limitations array does
    # not have to be read alongside a table to mean anything.
    assert target in ext["note"]
    assert "EXTRAPOLATION" in ext["note"]


@needs_app
def test_exactly_at_the_threshold_is_still_in_support():
    """The threshold is a strict boundary, and the sign is not what decides it."""
    spec = default_spec()
    names = list(spec.names)
    thr = float(EXTRAPOLATION_SIGMA_THRESHOLD)
    for signed in (thr, -thr):
        x = [0.0] * len(names)
        x[0] = signed
        ext = app_module._extrapolation(x, spec, _flat_meta(names))
        assert ext["is_extrapolated"] is False, signed
    for signed in (thr + 0.01, -(thr + 0.01)):
        x = [0.0] * len(names)
        x[0] = signed
        ext = app_module._extrapolation(x, spec, _flat_meta(names))
        assert ext["is_extrapolated"] is True, signed
        assert ext["features"][0]["direction"] == ("above" if signed > 0 else "below")


@needs_app
def test_features_are_ordered_worst_first_and_sorted_by_distance():
    spec = default_spec()
    names = list(spec.names)
    thr = float(EXTRAPOLATION_SIGMA_THRESHOLD)
    x = [0.0] * len(names)
    x[1] = thr + 1.0
    x[5] = -(thr + 9.0)
    ext = app_module._extrapolation(x, spec, _flat_meta(names))
    assert ext["features_out_of_support"] == [names[5], names[1]]
    assert ext["max_abs_sigma_feature"] == names[5]
    assert ext["n_features_out_of_support"] == 2


@needs_app
def test_a_missing_scaler_statistic_is_reported_not_scored_as_zero():
    spec = default_spec()
    names = list(spec.names)
    meta = _flat_meta(names)
    del meta["scaler_scale"][names[2]]
    meta["scaler_scale"][names[4]] = 0.0          # degenerate, cannot divide
    x = [0.0] * len(names)
    ext = app_module._extrapolation(x, spec, meta)
    assert sorted(ext["features_unscored"]) == sorted([names[2], names[4]])
    assert ext["is_extrapolated"] is False


# ---------------------------------------------------------------------------
# Startup and serving robustness, with a stubbed loader (no model needed).
# ---------------------------------------------------------------------------

@needs_app
def test_concurrent_cold_requests_load_the_bundle_exactly_once():
    """The old lazy global was a check-then-act race: eight concurrent cold
    requests called load_current() eight times, each unpickling three files."""
    n_threads = 8
    calls = []
    calls_lock = threading.Lock()
    sentinel = object()
    barrier = threading.Barrier(n_threads, timeout=10)

    def slow_load():
        with calls_lock:
            calls.append(1)
        time.sleep(0.05)                   # widen the race window on purpose
        return sentinel

    results, errors = [], []

    def worker():
        try:
            barrier.wait()
            results.append(app_module.get_bundle())
        except Exception as exc:           # pragma: no cover - failure path
            errors.append(exc)

    with stub_loader(slow_load):
        threads = [threading.Thread(target=worker) for _ in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15)
        assert not errors, errors
        assert len(calls) == 1, "load_current called " + str(len(calls)) + " times"
        assert app_module.BUNDLE_LOAD_ATTEMPTS == 1
        # Every caller must hold the SAME instance, not one of several.
        assert len(results) == n_threads
        assert all(r is sentinel for r in results)


@needs_app
def test_a_failed_load_is_cached_and_not_retried(client):
    calls = []

    def failing_load():
        calls.append(1)
        raise BundleError("stub: no artifacts here")

    with stub_loader(failing_load):
        for _ in range(3):
            with pytest.raises(BundleError):
                app_module.get_bundle()
        # Three requests, one load attempt.
        for _ in range(3):
            err = assert_typed_error(client.get("/api/health"), 503, "ModelNotLoaded")
            assert "stub" in err["message"]
        assert len(calls) == 1, "a broken bundle was retried " + str(len(calls)) + " times"
        assert app_module.BUNDLE_LOAD_ATTEMPTS == 1
        # And the cache is clearable, which is what a reload endpoint needs.
        app_module.reset_bundle_cache()
        with pytest.raises(BundleError):
            app_module.get_bundle()
        assert len(calls) == 2


@needs_app
def test_a_non_bundle_error_is_normalised_to_bundle_error_and_cached():
    """Every 503 path catches BundleError only, so a FileNotFoundError from a
    half-copied artifact directory used to become an HTML 500 on every route."""
    calls = []

    def exploding_load():
        calls.append(1)
        raise FileNotFoundError(2, "No such file or directory", "model.pkl")

    with stub_loader(exploding_load):
        with pytest.raises(BundleError):
            app_module.get_bundle()
        with pytest.raises(BundleError):
            app_module.get_bundle()
        assert len(calls) == 1


@needs_app
def test_startup_validation_is_strict_when_asked_and_warns_when_not():
    def failing_load():
        raise BundleError("stub: startup check")

    with stub_loader(failing_load):
        with pytest.raises(BundleError):
            app_module.validate_bundle_at_startup(strict=True)
    with stub_loader(failing_load):
        problem = app_module.validate_bundle_at_startup(strict=False)
        assert isinstance(problem, BundleError)
        assert app_module.STARTUP_BUNDLE_ERROR is problem


@needs_app
def test_startup_strictness_is_configuration_not_a_pytest_sniff(monkeypatch):
    """Round 2, regression 29, and the reason it was a correctness defect.

    `_eager_startup_is_strict` used to end in `"pytest" not in sys.modules`. So
    the strictness production runs under was the one branch the suite could
    never take: every test runs with pytest imported, so every test took the
    lenient path and the strict path, the one that decides whether a broken
    bundle takes the process down, was exercised by nothing at all.

    It is now an explicit value with a production default, and this test sets
    it both ways, which is the thing that was impossible before.
    """
    env = app_module.EAGER_BUNDLE_ENV

    # Unset: the production default, which is strict. `pytest` is very much in
    # sys.modules right now, and that is exactly the point.
    assert "pytest" in sys.modules
    monkeypatch.delenv(env, raising=False)
    assert app_module._eager_startup_is_strict() is True
    assert app_module.STRICT_STARTUP_DEFAULT is True

    for lenient in ("0", "false", "no", "off", "", "  OFF  "):
        monkeypatch.setenv(env, lenient)
        assert app_module._eager_startup_is_strict() is False, lenient

    for strict in ("1", "true", "yes", "on", "anything else"):
        monkeypatch.setenv(env, strict)
        assert app_module._eager_startup_is_strict() is True, strict


@needs_app
def test_the_app_source_does_not_branch_on_the_test_runner():
    """Asserted on source, because the defect was a branch, not a value.

    Any `sys.modules` test for a test runner makes production behaviour
    untestable by construction, so the shape is banned rather than the one
    instance being fixed.
    """
    from nba import paths

    source = (paths.BACKEND / "api" / "app.py").read_text(encoding="utf-8")
    code = "\n".join(line.split("#")[0] for line in source.splitlines())
    for token in ("sys.modules", "PYTEST_CURRENT_TEST", "pytest"):
        assert token not in code, (
            "api/app.py decides something by looking for the test runner "
            "again (" + token + "). Production strictness is configuration: "
            "see STRICT_STARTUP_DEFAULT and EAGER_BUNDLE_ENV.")


@needs_app
def test_the_strict_branch_really_raises_through_the_default(monkeypatch):
    """End to end on the default, with no `strict=` argument supplied."""
    monkeypatch.delenv(app_module.EAGER_BUNDLE_ENV, raising=False)

    def failing_load():
        raise BundleError("stub: production default")

    with stub_loader(failing_load):
        with pytest.raises(BundleError):
            app_module.validate_bundle_at_startup()

    monkeypatch.setenv(app_module.EAGER_BUNDLE_ENV, "0")
    with stub_loader(failing_load):
        problem = app_module.validate_bundle_at_startup()
    assert isinstance(problem, BundleError)


@needs_app
def test_startup_validation_runs_at_import_not_on_first_request():
    """Under `waitress-serve api.app:app` the bundle must be touched at import.

    The counter is the evidence: importing the module already attempted a load,
    so a broken bundle is known before any request arrives.
    """
    assert IMPORT_TIME_LOAD_ATTEMPTS == 1
    assert IMPORT_TIME_SETTLED is True


@needs_app
@pytest.mark.parametrize("path", ["/api/nope", "/nope", "/api/predict/extra"])
def test_unknown_routes_return_typed_json_not_html(client, path):
    err = assert_typed_error(client.get(path), 404, "NotFound")
    assert path in err["message"]


@needs_app
@pytest.mark.parametrize("method,path", [
    ("get", "/api/predict"),
    ("delete", "/api/predict"),
    ("put", "/api/predict"),
    ("post", "/api/health"),
    ("post", "/api/teams"),
])
def test_wrong_method_returns_typed_json_not_html(client, method, path):
    err = assert_typed_error(getattr(client, method)(path), 405, "MethodNotAllowed")
    assert path in err["message"]


@needs_app
def test_root_lists_methods_so_a_client_need_not_discover_405(client):
    body = strict_json(client.get("/"))
    routes = {r["path"]: r["methods"] for r in body["routes"]}
    assert routes["/api/predict"] == ["POST"]
    assert routes["/api/health"] == ["GET"]


@needs_app
def test_oversized_body_is_refused_with_a_typed_413(client):
    limit = app_module.MAX_CONTENT_BYTES
    assert app_module.app.config["MAX_CONTENT_LENGTH"] == limit
    body = b'{"homeTeam":"bos","awayTeam":"den","pad":"' + b"x" * (limit + 1024) + b'"}'
    resp = client.post("/api/predict", data=body, content_type="application/json")
    err = assert_typed_error(resp, 413, "PayloadTooLarge")
    assert str(limit) in err["message"]


@needs_app
def test_the_overrides_array_is_still_bounded_inside_a_legal_body(client):
    """A body can be well under the size limit and still carry an absurd array."""
    cap = app_module.MAX_UNAVAILABLE_PER_SIDE
    payload = {"homeTeam": "bos", "awayTeam": "den",
               "overrides": {"homeUnavailable": list(range(cap + 1))}}
    raw = json.dumps(payload).encode("utf-8")
    assert len(raw) < app_module.MAX_CONTENT_BYTES
    resp = client.post("/api/predict", json=payload)
    if resp.status_code == 503:
        pytest.skip("no bundle, so the request never reaches body validation")
    err = assert_typed_error(resp, 400, "BadRequest")
    assert str(cap) in err["message"]


@needs_app
def test_cors_is_an_allowlist_not_a_mirror(client):
    """Bare CORS(app) reflected any Origin, so any page in any tab could read
    the full prediction and every model coefficient from localhost:5000."""
    assert "http://localhost:3000" in app_module._cors_origins()
    hostile = client.open("/api/teams", method="OPTIONS",
                          headers={"Origin": "https://evil.example",
                                   "Access-Control-Request-Method": "GET"})
    assert hostile.headers.get("Access-Control-Allow-Origin") != "https://evil.example"
    friendly = client.open("/api/teams", method="OPTIONS",
                           headers={"Origin": "http://localhost:3000",
                                    "Access-Control-Request-Method": "GET"})
    assert friendly.headers.get("Access-Control-Allow-Origin") == "http://localhost:3000"
    # Credentials stay off: there are none to send, and allowing them would
    # make a future cookie exploitable by default.
    assert friendly.headers.get("Access-Control-Allow-Credentials") is None


# ---------------------------------------------------------------------------
# Against the real model. These skip without the artifact bundle.
# ---------------------------------------------------------------------------

def _predict(client, home, away, home_out=()):
    resp = client.post("/api/predict",
                       json={"homeTeam": home, "awayTeam": away,
                             "overrides": {"homeUnavailable": list(home_out)}})
    assert resp.status_code == 200, resp.get_data(as_text=True)[:400]
    return strict_json(resp)


def _assert_label_invariants(body, calibrator_present):
    """`calibrated` is false EXACTLY when the extrapolated tier is set."""
    prob = body["probability"]
    ext = body["extrapolation"]
    flagged = ext["is_extrapolated"]
    assert isinstance(flagged, bool)
    assert prob["extrapolated"] is flagged
    assert (prob["confidence_tier"] == "extrapolated") is flagged
    assert prob["pick_strength"]["extrapolated"] is flagged
    if flagged:
        assert prob["calibrated"] is False
    else:
        assert prob["calibrated"] is bool(calibrator_present)
    # The probability is kept either way: never refused, never clamped.
    assert 0.0 < prob["home"] < 1.0
    assert prob["home"] + prob["away"] == pytest.approx(1.0, abs=5e-4)
    # pick_strength still describes the probability and never contradicts it.
    fav = prob["pick_strength"]["favored_probability"]
    assert fav == pytest.approx(max(prob["home"], prob["away"]), abs=5e-4)


@pytest.fixture(scope="module")
def mid_table_sweep():
    """Every pairing of the six mid-table teams, scored by worst distance.

    Deliberately NOT "any matchup with no overrides": review 02 measured the
    league's most lopsided real game at D_pm 10.158, outside the entire
    training range, so a no-override matchup is not automatically in support
    and flagging that one is correct. The claim under test is narrower and
    stronger: an evenly matched real game, which is what most requests are,
    must not be labelled.
    """
    if app_module is None or BUNDLE_PROBLEM is not None:
        pytest.skip("artifact bundle unavailable")
    client = app_module.app.test_client()
    teams = strict_json(client.get("/api/teams"))["teams"]
    assert len(teams) >= 6
    mid = teams[max(0, len(teams) // 2 - 3):len(teams) // 2 + 3]
    scored = []
    for i, h in enumerate(mid):
        for a in mid[i + 1:]:
            body = _predict(client, h["code"], a["code"])
            scored.append((body["extrapolation"]["max_abs_sigma"],
                           h["code"], a["code"], body))
    scored.sort(key=lambda row: row[0])
    return scored


@needs_bundle
def test_an_evenly_matched_real_game_is_not_flagged_as_extrapolated(mid_table_sweep):
    worst_sigma, home, away, body = mid_table_sweep[0]
    ext = body["extrapolation"]
    assert ext["is_extrapolated"] is False, (
        "the best matched of " + str(len(mid_table_sweep)) + " mid-table games ("
        + home + " vs " + away + ") was flagged: "
        + str(ext["features_out_of_support"]))
    assert ext["features"] == []
    assert ext["features_out_of_support"] == []
    assert worst_sigma <= ext["threshold_sigma"]
    assert body["probability"]["confidence_tier"] != "extrapolated"
    assert body["probability"]["calibrated"] is True
    assert not any("EXTRAPOLATION" in s for s in body["limitations"])


@needs_bundle
def test_the_label_invariants_hold_across_every_mid_table_matchup(mid_table_sweep):
    calibrator = app_module.get_bundle().platt is not None
    for _, _, _, body in mid_table_sweep:
        _assert_label_invariants(body, calibrator_present=calibrator)


@needs_bundle
def test_marking_out_enough_players_flags_the_answer_and_names_the_features(
        client, mid_table_sweep):
    _, home, away, base = mid_table_sweep[0]
    roster = sorted([p for p in base["players"] if p["side"] == "home"],
                    key=lambda p: -(p["minute_share"] or 0.0))
    if len(roster) < 5:
        pytest.skip("home roster slice too short to mark out five players")
    ids = [p["person_id"] for p in roster]
    thr = base["extrapolation"]["threshold_sigma"]
    calibrator = app_module.get_bundle().platt is not None

    flagged_at = {}
    for k in range(0, 6):
        body = _predict(client, home, away, home_out=ids[:k])
        ext = body["extrapolation"]
        flagged_at[k] = ext["is_extrapolated"]
        _assert_label_invariants(body, calibrator_present=calibrator)
        for row in ext["features"]:
            assert row["abs_sigma"] > thr
            assert row["sigma_past_threshold"] == pytest.approx(
                row["abs_sigma"] - thr, abs=0.02)
            assert row["direction"] in ("above", "below")
            assert row["training_sd"] > 0
            assert row["name"] in ext["features_out_of_support"]
            assert row["name"] in ext["note"]

    assert flagged_at[0] is False, "a no-override matchup must not be flagged"
    assert flagged_at[4] is True, (
        "four players marked out is far outside the fitted range and must be "
        "labelled; flags were " + str(flagged_at))


@needs_bundle
def test_the_extrapolated_answer_says_so_in_plain_language(client, mid_table_sweep):
    _, home, away, base = mid_table_sweep[0]
    roster = sorted([p for p in base["players"] if p["side"] == "home"],
                    key=lambda p: -(p["minute_share"] or 0.0))
    if len(roster) < 5:
        pytest.skip("home roster slice too short to mark out five players")
    body = _predict(client, home, away,
                    home_out=[p["person_id"] for p in roster[:5]])
    ext = body["extrapolation"]
    assert ext["is_extrapolated"] is True
    # The honesty sentence is in limitations, where the UI already reads prose,
    # and it leads the list because it qualifies the headline number.
    assert body["limitations"][0] == ext["note"]
    assert "EXTRAPOLATION" in body["limitations"][0]
    assert "--" not in body["limitations"][0]
    assert body["probability"]["calibrated"] is False
    assert body["probability"]["calibration_note"]
    assert "not" in body["probability"]["calibration_note"].lower()


@needs_bundle
def test_health_and_model_still_answer_with_the_loaded_bundle(client):
    body = strict_json(client.get("/api/health"))
    assert body["status"] == "healthy"
    assert body["model_loaded"] is True
    assert app_module.BUNDLE_LOAD_ATTEMPTS >= 1
    before = app_module.BUNDLE_LOAD_ATTEMPTS
    strict_json(client.get("/api/model"))
    strict_json(client.get("/api/teams"))
    # Still one load: the cache is a cache, not a per-request reload.
    assert app_module.BUNDLE_LOAD_ATTEMPTS == before
