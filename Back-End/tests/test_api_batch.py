"""POST /api/predict/batch, and the two read-only artifact routes.

What is under test:

  * a batch of a mix of valid and invalid matchups answers EVERY valid one and
    returns a typed per-item error for each invalid one, in request order
  * the per-item error for a given matchup is the SAME code and message the
    single route returns for that matchup, which is the only check that
    actually holds the two paths together
  * the size cap and the envelope checks reject the request as a whole, because
    in those cases there is nothing to answer
  * /api/track-record and /api/coverage serve whatever a bundle carries, and
    degrade to 200 with available=false on a bundle that carries nothing, which
    is every bundle built so far

The artifact-shape tests are PURE: they build a bundle object without touching
the disk, so they run in a clone with no artifacts. The batch tests need the
real model and SKIP (never fail) without it.
"""
from __future__ import annotations

import contextlib
import json
import math
import os
import re

import pytest

os.environ.setdefault("NBA_API_EAGER_BUNDLE", "0")

app_module = None
IMPORT_PROBLEM = None
try:
    from api import app as app_module          # noqa: F401
except Exception as exc:                        # pragma: no cover - env dependent
    IMPORT_PROBLEM = f"{type(exc).__name__}: {exc}"

StateBundle = None
BUNDLE_FILE_NAMES = None
if app_module is not None:
    from nba.api.bundle import (COVERAGE_FILES, COVERAGE_KEYS,  # noqa: F401
                                TRACK_RECORD_FILES, TRACK_RECORD_KEYS,
                                StateBundle)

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

NON_JSON_LITERAL = re.compile(r'(?<![\w"\-])(NaN|Infinity|-Infinity)(?![\w"])')
NAN_IN_PROSE = re.compile(r"(?<![a-zA-Z])nan(?![a-zA-Z])", re.IGNORECASE)


def strict_json(resp):
    raw = resp.get_data(as_text=True)
    found = NON_JSON_LITERAL.search(raw)
    assert found is None, "bare " + str(found.group(0)) + " token in body"
    return json.loads(raw)


def walk(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk(v, f"{path}.{k}" if path else str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk(v, f"{path}[{i}]")
    else:
        yield path, obj


def assert_typed_error(resp, status, code):
    assert resp.status_code == status, resp.get_data(as_text=True)[:400]
    assert "application/json" in resp.headers.get("Content-Type", "")
    body = strict_json(resp)
    assert set(body) == {"error"}, body
    err = body["error"]
    assert err["code"] == code, err
    assert isinstance(err["message"], str) and err["message"]
    assert isinstance(err["request_id"], str) and err["request_id"]
    return err


def assert_item_error(entry, code, status=None):
    assert entry["ok"] is False, entry
    err = entry["error"]
    assert err["code"] == code, err
    assert isinstance(err["message"], str) and err["message"]
    assert isinstance(err["request_id"], str) and err["request_id"]
    if status is not None:
        assert err["status"] == status, err
    assert "prediction" not in entry, "a failed item must carry no prediction"
    return err


@pytest.fixture
def client():
    return app_module.app.test_client()


def _batch(client, items):
    return client.post("/api/predict/batch", json={"matchups": items})


#: One valid matchup, and a handful of items that are invalid for different
#: reasons, each of which the single route already rejects with its own code.
VALID = {"homeTeam": "bos", "awayTeam": "lal"}
INVALID_CASES = [
    ({"homeTeam": "zzz", "awayTeam": "lal"}, "UnknownTeam", 404),
    ({"homeTeam": "bos", "awayTeam": "bos"}, "BadRequest", 400),
    ({"homeTeam": "bos"}, "BadRequest", 400),
    ({"homeTeam": "bos", "awayTeam": "lal",
      "overrides": {"homeUnavailable": "7"}}, "BadRequest", 400),
    ({"homeTeam": "bos", "awayTeam": "lal",
      "overrides": {"homeUnavailable": [1.5]}}, "BadRequest", 400),
    ({"homeTeam": "bos", "awayTeam": "lal",
      "overrides": {"homeUnavailable": list(range(41))}}, "BadRequest", 400),
    ({"homeTeam": "bos", "awayTeam": "lal", "overrides": []}, "BadRequest", 400),
    ({"homeTeam": "bos", "awayTeam": "lal",
      "gameDate": "not a date"}, "BadRequest", 400),
]


# ---------------------------------------------------------------------------
# The batch route.
# ---------------------------------------------------------------------------

@needs_app
@needs_bundle
def test_a_mixed_batch_answers_every_valid_item_and_types_every_failure(client):
    items = [VALID] + [case for case, _, _ in INVALID_CASES] + [
        {"homeTeam": "den", "awayTeam": "mem"}]
    resp = _batch(client, items)
    assert resp.status_code == 200, "one bad item must not fail the request"
    body = strict_json(resp)

    assert body["count"] == len(items)
    assert body["ok_count"] == 2
    assert body["error_count"] == len(INVALID_CASES)
    assert body["max_matchups"] == app_module.MAX_BATCH_MATCHUPS

    results = body["results"]
    assert [r["index"] for r in results] == list(range(len(items))), "request order"

    # The two valid items answered in full.
    for i in (0, len(items) - 1):
        entry = results[i]
        assert entry["ok"] is True
        assert 0.0 < entry["summary"]["home_probability"] < 1.0
        assert entry["summary"]["favored_team"]
        assert entry["summary"]["confidence_tier"]
        # The per-item payload is the single route's body, not a reduction of
        # it: the same explanation, the same labelling, the same limitations.
        pred = entry["prediction"]
        for key in ("meta", "matchup", "probability", "extrapolation",
                    "explanation", "players", "rotation", "limitations"):
            assert key in pred, key
        assert pred["explanation"]["reconciles"] is True
        assert pred["warnings"] == []

    # Every invalid item carries its own typed error, in its own slot.
    for offset, (_, code, status) in enumerate(INVALID_CASES, start=1):
        assert_item_error(results[offset], code, status)


@needs_app
@needs_bundle
def test_the_slate_summary_carries_the_caveats_and_not_only_the_number(client):
    """A ranking view that cannot see a clamp warning is defect F2b again.

    The batch summary exists so a caller does not have to walk 32 full payloads
    to read 32 probabilities. If the caveats are only in the payloads, that
    caller ranks rows with nothing qualifying them.
    """
    clean = _batch(client, [VALID])
    row = strict_json(clean)["results"][0]["summary"]
    assert row["warning_codes"] == []
    assert row["rest_assumed"] is True          # no date supplied
    assert row["player_layer_stale"] is False

    past = _batch(client, [dict(VALID, gameDate="2025-11-01")])
    row = strict_json(past)["results"][0]["summary"]
    assert "game_date_clamped" in row["warning_codes"]
    assert row["rest_assumed"] is True


@needs_app
@needs_bundle
@pytest.mark.parametrize("item,code,status", INVALID_CASES)
def test_a_batch_item_fails_exactly_as_the_single_route_fails(client, item, code,
                                                              status):
    """The two paths are the same code, and this is what proves it.

    If the batch route ever grows its own copy of the validation, the message
    strings diverge first and this test fails.
    """
    single = client.post("/api/predict", json=item)
    assert single.status_code == status
    single_err = strict_json(single)["error"]

    body = strict_json(_batch(client, [item]))
    item_err = body["results"][0]["error"]

    assert item_err["code"] == single_err["code"] == code
    assert item_err["message"] == single_err["message"]
    assert item_err["status"] == single.status_code


@needs_app
@needs_bundle
def test_a_valid_batch_item_matches_the_single_route_byte_for_byte(client):
    """Same inputs, same answer. The batch route must not be a second model."""
    single = strict_json(client.post("/api/predict", json=VALID))
    batched = strict_json(_batch(client, [VALID]))["results"][0]["prediction"]
    single.pop("data_quality", None)
    assert json.dumps(batched, sort_keys=True) == json.dumps(single, sort_keys=True)


@needs_app
@needs_bundle
def test_the_batch_is_capped_and_the_cap_is_reported(client):
    cap = app_module.MAX_BATCH_MATCHUPS
    err = assert_typed_error(_batch(client, [VALID] * (cap + 1)), 400,
                             "BatchTooLarge")
    assert str(cap + 1) in err["message"] and str(cap) in err["message"]

    # Exactly at the cap is accepted, so the boundary is the declared one.
    resp = _batch(client, [VALID] * cap)
    assert resp.status_code == 200
    body = strict_json(resp)
    assert body["count"] == cap and body["ok_count"] == cap


@needs_app
@needs_bundle
def test_a_full_batch_carries_no_non_finite_number_and_no_nan_prose(client):
    """The invariant the whole suite holds, extended to the new route."""
    codes = ["bos", "lal", "den", "mem", "mil", "phx", "atl", "sac"]
    items = [{"homeTeam": codes[i], "awayTeam": codes[(i + 1) % len(codes)]}
             for i in range(len(codes))]
    body = strict_json(_batch(client, items))
    assert body["ok_count"] == len(items)
    for path, v in walk(body):
        if isinstance(v, float):
            assert math.isfinite(v), path
        if isinstance(v, str):
            assert NAN_IN_PROSE.search(v) is None, path + ": " + v
    assert body["data_quality"]["has_non_finite"] is False


@needs_app
@needs_bundle
def test_overrides_apply_per_item_rather_than_leaking_across_the_batch(client):
    """Each item must be an independent prediction.

    A shared mutable context would show up here as the marked-out roster
    changing the answer for the item beside it.
    """
    plain = strict_json(client.post("/api/predict", json=VALID))
    roster = sorted([p for p in plain["players"] if p["side"] == "home"],
                    key=lambda p: -(p["minute_share"] or 0.0))
    if len(roster) < 3:
        pytest.skip("home roster slice too short to mark anyone out")
    out = [p["person_id"] for p in roster[:3]]
    with_out = dict(VALID, overrides={"homeUnavailable": out})

    body = strict_json(_batch(client, [VALID, with_out, VALID]))
    probs = [r["summary"]["home_probability"] for r in body["results"]]
    assert probs[0] == probs[2] == plain["probability"]["home"]
    assert probs[1] != probs[0], "the override did not apply"


@needs_app
@needs_bundle
def test_a_bare_json_array_is_accepted_as_the_batch(client):
    resp = client.post("/api/predict/batch", json=[VALID])
    assert resp.status_code == 200
    body = strict_json(resp)
    assert body["count"] == 1 and body["ok_count"] == 1


@needs_app
@needs_bundle
@pytest.mark.parametrize("payload,code", [
    ({}, "BadRequest"),
    ({"matchups": {}}, "BadRequest"),
    ({"matchups": "bos"}, "BadRequest"),
    ({"matchups": []}, "BadRequest"),
    ([], "BadRequest"),
    ("bos at lal", "BadRequest"),
    (7, "BadRequest"),
])
def test_an_unusable_envelope_is_a_typed_400_for_the_whole_request(client, payload,
                                                                   code):
    assert_typed_error(client.post("/api/predict/batch", json=payload), 400, code)


@needs_app
@needs_bundle
def test_a_non_object_item_is_a_per_item_error_not_a_request_failure(client):
    body = strict_json(_batch(client, [VALID, "bos at lal", None, 7, [VALID]]))
    assert body["ok_count"] == 1
    assert body["error_count"] == 4
    for entry in body["results"][1:]:
        err = assert_item_error(entry, "BadRequest", 400)
        assert "must be a JSON object" in err["message"]
        assert entry["request"] == {"homeTeam": None, "awayTeam": None,
                                    "gameDate": None}


@needs_app
def test_the_batch_route_is_post_only_and_unknown_subpaths_still_404(client):
    assert_typed_error(client.get("/api/predict/batch"), 405, "MethodNotAllowed")
    assert_typed_error(client.get("/api/predict/extra"), 404, "NotFound")


@needs_app
def test_an_oversized_batch_body_is_refused_before_it_is_parsed(client):
    limit = app_module.MAX_CONTENT_BYTES
    body = (b'{"matchups":[{"homeTeam":"bos","awayTeam":"lal","pad":"'
            + b"x" * (limit + 1024) + b'"}]}')
    resp = client.post("/api/predict/batch", data=body,
                       content_type="application/json")
    assert_typed_error(resp, 413, "PayloadTooLarge")


@needs_app
def test_the_root_route_documents_the_batch_route_and_its_cap(client):
    body = strict_json(client.get("/"))
    routes = {r["path"]: r["methods"] for r in body["routes"]}
    assert routes["/api/predict/batch"] == ["POST"]
    assert routes["/api/track-record"] == ["GET"]
    assert routes["/api/coverage"] == ["GET"]
    assert body["max_batch_matchups"] == app_module.MAX_BATCH_MATCHUPS
    for path in ("/api/predict/batch", "/api/track-record", "/api/coverage"):
        assert path in body["endpoints"]


# ---------------------------------------------------------------------------
# The two artifact routes, pure: a bundle object built without the disk.
# ---------------------------------------------------------------------------
# These artifacts do not exist yet, so the only thing worth testing is the
# behaviour on the shapes that might land. A bundle object made with __new__
# needs no pickles, which keeps these tests running in a clone.

#: A plausible track record, in the spelling the reviews used.
TRACK_RECORD = {
    "n": 212,
    "accuracy": 0.6651,
    "log_loss": 0.5988,
    "brier": 0.2141,
    "ece": 0.0203,
    "window_start": "2026-01-04",
    "window_end": "2026-11-16",
    "by_confidence_tier": [
        {"tier": "strong", "n": 61, "accuracy": 0.8033},
        {"tier": "clear", "n": 74, "accuracy": 0.6757},
    ],
    "biggest_misses": [
        {"game_id": "0022600123", "p_home": 0.91, "home_won": False},
    ],
    "calibration": [{"bin": "0.5-0.6", "n": 44, "observed": 0.5682}],
}

#: The same payload under one of the other spellings, nested in a container.
TRACK_RECORD_ALT = {
    "summary": {"n_games": 212, "realized_accuracy": 0.6651,
                "logloss": 0.5988},
    "by_tier": {"strong": {"n": 61, "accuracy": 0.8033}},
    "something_this_code_has_never_heard_of": [1, 2, 3],
}

COVERAGE = {
    "n": 1203,
    "nominal_level": 0.95,
    "observed_coverage": 0.9418,
    "method": "wilson_per_reliability_bin",
    "validated": True,
    "buckets": [{"predicted": "0.5-0.6", "n": 44, "observed": 0.5682,
                 "wilson_lo": 0.4216, "wilson_hi": 0.7055}],
}


def _stub_bundle(extras=None, problems=None, metrics=None, build_id="test_build"):
    """A StateBundle with only the attributes these routes read. No disk."""
    b = StateBundle.__new__(StateBundle)
    b.build_id = build_id
    b.extras = dict(extras or {})
    b.extras_problems = dict(problems or {})
    b.metrics = dict(metrics or {})
    b.meta = {}
    return b


def _track(b, include="full"):
    return app_module._artifact_response(
        b, "track_record", TRACK_RECORD_FILES, TRACK_RECORD_KEYS,
        app_module._TRACK_RECORD_FIELDS, include)


def _cover(b, include="full"):
    return app_module._artifact_response(
        b, "coverage", COVERAGE_FILES, COVERAGE_KEYS,
        app_module._COVERAGE_FIELDS, include)


@needs_app
def test_an_older_bundle_degrades_to_available_false_with_a_reason():
    for body in (_track(_stub_bundle()), _cover(_stub_bundle())):
        assert body["available"] is False
        assert body["state"] == "absent"
        assert body["artifact"] is None
        assert body["problems"] == []
        assert "does not carry" in body["reason"]
        assert "test_build" in body["reason"]
        # The reason says where it looked, so the producer of the artifact can
        # check the name without reading this file.
        assert body["looked_for"]["files"]
        assert body["looked_for"]["metrics_keys"]
        # Every summary field is present and null, so a client can read
        # summary.accuracy on any bundle without a key check.
        assert set(body["summary"]) == set(
            app_module._TRACK_RECORD_FIELDS if body["kind"] == "track_record"
            else app_module._COVERAGE_FIELDS)
        assert all(v is None for v in body["summary"].values())


@needs_app
@pytest.mark.parametrize("filename", list(TRACK_RECORD_FILES))
def test_the_track_record_is_found_under_every_plausible_filename(filename):
    body = _track(_stub_bundle(extras={filename: TRACK_RECORD}))
    assert body["available"] is True
    assert body["state"] == "present"
    assert body["source"] == filename
    # Passed through untouched: the producer's shape is the client's shape.
    assert body["artifact"] == TRACK_RECORD
    assert body["summary"]["accuracy"] == 0.6651
    assert body["summary"]["n"] == 212
    assert body["summary"]["log_loss"] == 0.5988
    assert body["summary"]["ece"] == 0.0203
    assert body["summary"]["by_confidence_tier"] == TRACK_RECORD["by_confidence_tier"]
    assert body["summary"]["biggest_misses"] == TRACK_RECORD["biggest_misses"]
    assert body["keys_present"] == sorted(TRACK_RECORD)


@needs_app
@pytest.mark.parametrize("filename", list(COVERAGE_FILES))
def test_the_coverage_table_is_found_under_every_plausible_filename(filename):
    body = _cover(_stub_bundle(extras={filename: COVERAGE}))
    assert body["available"] is True
    assert body["source"] == filename
    assert body["artifact"] == COVERAGE
    assert body["summary"]["nominal_level"] == 0.95
    assert body["summary"]["observed_coverage"] == 0.9418
    assert body["summary"]["validated"] is True
    assert body["summary"]["buckets"] == COVERAGE["buckets"]


@needs_app
@pytest.mark.parametrize("key", list(TRACK_RECORD_KEYS))
def test_the_track_record_is_also_found_inside_metrics_json(key):
    """The other obvious landing spot, and one reviewer proposed exactly it."""
    body = _track(_stub_bundle(metrics={key: TRACK_RECORD}))
    assert body["available"] is True
    assert body["source"] == "metrics.json:" + key
    assert body["artifact"] == TRACK_RECORD


@needs_app
def test_an_unrecognised_spelling_still_serves_the_artifact_with_a_null_summary():
    """Recognition is a convenience. Serving the payload is the contract."""
    body = _track(_stub_bundle(extras={"track_record.json": TRACK_RECORD_ALT}))
    assert body["available"] is True
    assert body["artifact"] == TRACK_RECORD_ALT
    # Nested one level down under "summary", which _dig looks into.
    assert body["summary"]["n"] == 212
    assert body["summary"]["accuracy"] == 0.6651
    assert body["summary"]["log_loss"] == 0.5988
    assert body["summary"]["by_confidence_tier"] == TRACK_RECORD_ALT["by_tier"]
    # Not recognised, and still not lost.
    assert body["summary"]["biggest_misses"] is None
    assert "something_this_code_has_never_heard_of" in body["artifact"]


@needs_app
def test_a_top_level_array_artifact_is_served_rather_than_rejected():
    rows = [{"game_id": "1", "p_home": 0.6}, {"game_id": "2", "p_home": 0.4}]
    body = _track(_stub_bundle(extras={"backtest.json": rows}))
    assert body["available"] is True
    assert body["artifact"] == rows
    assert body["top_level_type"] == "list"
    assert body["keys_present"] is None
    assert all(v is None for v in body["summary"].values())


@needs_app
def test_a_present_but_unreadable_artifact_is_named_not_hidden():
    b = _stub_bundle(problems={"track_record.json":
                               "track_record.json is not valid JSON (line 1)"})
    body = _track(b)
    assert body["available"] is False
    assert body["state"] == "unreadable"
    assert "not valid JSON" in body["reason"]
    assert body["problems"]


@needs_app
def test_include_summary_omits_the_payload_and_says_why():
    body = _track(_stub_bundle(extras={"track_record.json": TRACK_RECORD}),
                  include="summary")
    assert body["available"] is True
    assert body["artifact"] is None
    assert "include=summary" in body["artifact_omitted"]
    assert body["summary"]["accuracy"] == 0.6651


@needs_app
def test_an_implausibly_large_artifact_is_summarised_rather_than_streamed():
    """Nothing says how big these files will be, so the route caps what it
    serves instead of handing a browser a per-game ledger."""
    original = app_module.MAX_ARTIFACT_BYTES
    app_module.MAX_ARTIFACT_BYTES = 64
    try:
        body = _track(_stub_bundle(extras={"track_record.json": TRACK_RECORD}))
    finally:
        app_module.MAX_ARTIFACT_BYTES = original
    assert body["available"] is True
    assert body["artifact"] is None
    assert "past the" in body["artifact_omitted"]
    assert body["artifact_bytes"] > 64
    assert body["summary"]["accuracy"] == 0.6651


@needs_app
def test_the_routes_never_claim_to_write():
    for body in (_track(_stub_bundle()),
                 _cover(_stub_bundle(extras={"coverage.json": COVERAGE}))):
        assert body["read_only"] is True


# ---------------------------------------------------------------------------
# The artifact routes over HTTP, against the real bundle.
# ---------------------------------------------------------------------------

@contextlib.contextmanager
def bundle_extras(extras=None, problems=None):
    """Put artifacts into the live bundle, then take them out again."""
    b = app_module.get_bundle()
    before_e, before_p = dict(b.extras), dict(b.extras_problems)
    b.extras = dict(extras or {})
    b.extras_problems = dict(problems or {})
    try:
        yield b
    finally:
        b.extras = before_e
        b.extras_problems = before_p


@needs_app
@needs_bundle
@pytest.mark.parametrize("route,kind", [("/api/track-record", "track_record"),
                                        ("/api/coverage", "coverage")])
def test_the_routes_answer_200_on_a_bundle_that_carries_nothing(client, route, kind):
    """Today's bundles carry neither artifact. That is not an error."""
    with bundle_extras():
        resp = client.get(route)
    assert resp.status_code == 200
    body = strict_json(resp)
    assert body["kind"] == kind
    assert body["available"] is False
    assert body["state"] == "absent"
    assert body["artifact"] is None
    assert body["build_id"] == app_module.get_bundle().build_id


@needs_app
@needs_bundle
def test_the_routes_serve_the_artifacts_when_a_bundle_carries_them(client):
    with bundle_extras(extras={"track_record.json": TRACK_RECORD,
                               "coverage.json": COVERAGE}):
        tr = strict_json(client.get("/api/track-record"))
        cv = strict_json(client.get("/api/coverage"))
        summary_only = strict_json(
            client.get("/api/track-record?include=summary"))

    assert tr["available"] is True and tr["source"] == "track_record.json"
    assert tr["artifact"] == TRACK_RECORD
    assert tr["summary"]["accuracy"] == 0.6651
    assert cv["available"] is True and cv["source"] == "coverage.json"
    assert cv["artifact"] == COVERAGE
    assert summary_only["artifact"] is None


@needs_app
@needs_bundle
@pytest.mark.parametrize("route", ["/api/track-record", "/api/coverage"])
def test_the_artifact_routes_are_get_only(client, route):
    assert_typed_error(client.post(route), 405, "MethodNotAllowed")


@needs_app
@needs_bundle
def test_a_bundle_carrying_a_broken_artifact_still_predicts(client):
    """The order of priority: an unreadable track record is not a reason to
    stop answering the question the model exists to answer."""
    with bundle_extras(problems={"track_record.json": "not valid JSON"}):
        tr = client.get("/api/track-record")
        pred = client.post("/api/predict", json=VALID)
        health = client.get("/api/health")
    assert tr.status_code == 200
    assert strict_json(tr)["state"] == "unreadable"
    assert pred.status_code == 200
    assert health.status_code == 200
    assert strict_json(health)["status"] == "healthy"
