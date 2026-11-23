"""The served-prediction ledger: the row, both routes, and the fail-soft path.

What is under test, and why each part is here:

  * THE ROW'S SHAPE, pinned field by field. A ledger row is permanent, so a
    field that quietly changes meaning corrupts a record nobody can rebuild.
    The top-level key set is asserted exactly, which also fails if a request
    echo is ever added: that is the privacy guard, as an assertion rather than
    as a comment.
  * OVERRIDES AS APPLIED. A row must record what was actually done to the
    rosters, not what the request asked for, because an override this build
    could not act on left the probability where it would have been without it.
  * EVERY BATCH ITEM. One row per answered matchup, each carrying its index. A
    route that logged once per request would under-count exactly when the app
    is used most.
  * THE FAIL-SOFT PATH. A write that cannot land must cost the row and nothing
    else: still 200, still a probability, the failure counted and announced
    once.

NOTHING HERE IS GATED ON THE ARTIFACT BUNDLE, deliberately. The route tests
substitute both `get_bundle` and `_predict_payload`, which is the honest way to
test a route BOUNDARY: what is under test is that the boundary records what the
serving path returned, once per item, with the right route and index, and that
is exactly what those two substitutions leave in place. It also means these
checks execute in a clean clone and on a CI runner rather than skipping there,
which for a guard against losing rows is the point.

Every test points the ledger at a tmp_path and turns it on explicitly, because
tests/conftest.py switches it off for the suite: a test run is not a record of
what this machine answered for somebody.
"""
from __future__ import annotations

import json
import os

import pytest

os.environ.setdefault("NBA_API_EAGER_BUNDLE", "0")

from nba import paths                                    # noqa: E402
from nba.api import ledger                               # noqa: E402

app_module = None
IMPORT_PROBLEM = None
try:
    from api import app as app_module                    # noqa: E402,F401
except Exception as exc:                                  # pragma: no cover
    IMPORT_PROBLEM = f"{type(exc).__name__}: {exc}"

needs_app = pytest.mark.skipif(
    app_module is None,
    reason=f"api.app could not be imported ({IMPORT_PROBLEM})")


# ---------------------------------------------------------------------------
# A payload shaped exactly like the one the serving path returns.
# ---------------------------------------------------------------------------
# Hand-built rather than captured, because the fields this records are the
# handful the row reads and a captured body is 60KB of everything else. The
# field names here are the contract: if matchup.py renames one of them, the
# row goes null and test_api_contract.py's shape test is what catches the
# rename at the source.

def payload(**over):
    body = {
        "meta": {"build_id": "20261119T003555Z_specc08071dc",
                 "model": "logreg", "state_as_of": "2025-12-07",
                 "state_age_days": 351.0},
        "matchup": {
            "home": {"code": "okc", "team_id": 1610612760,
                     "full_name": "Oklahoma City Thunder"},
            "away": {"code": "lal", "team_id": 1610612747,
                     "full_name": "Los Angeles Lakers"},
            "game_date": "2025-12-07",
            "game_date_requested": "2025-12-07",
            "game_date_supplied": True,
            "game_date_clamped": False,
        },
        "warnings": [],
        "overrides": {"fully_applied": True,
                      "applied": {"homeUnavailable": [],
                                  "awayUnavailable": []},
                      "ignored": {"unknown_keys": [],
                                  "unmatched_player_ids": {
                                      "homeUnavailable": [],
                                      "awayUnavailable": []}}},
        "player_layer": {"stale_across_season_boundary": False},
        "probability": {"home": 0.8098, "away": 0.1902, "home_raw": 0.812345,
                        "calibrated": True, "calibration_method": "platt",
                        "extrapolated": False, "confidence_tier": "strong"},
    }
    body.update(over)
    return body


@pytest.fixture
def on(tmp_path, monkeypatch):
    """The ledger, enabled and pointed at a tmp directory."""
    monkeypatch.setenv(ledger.ENABLE_VAR, "1")
    monkeypatch.setenv(ledger.DIR_VAR, str(tmp_path))
    ledger.reset_stats()
    yield tmp_path
    ledger.reset_stats()


def rows(directory):
    """Every row in the directory, in file then line order."""
    out = []
    for path in sorted(directory.iterdir()):
        out.extend(ledger.read_rows(path))
    return out


# ---------------------------------------------------------------------------
# The row
# ---------------------------------------------------------------------------

#: Asserted as an exact set. See the module docstring: this is the privacy
#: guard as well as the schema, because anything carrying request text, a
#: client address or a header would have to appear here first.
ROW_KEYS = {
    "schema", "logged_at", "route", "batch_index", "build_id", "model",
    "state_as_of", "state_age_days", "home", "away", "game_date", "overrides",
    "what_if", "probability", "confidence_tier", "extrapolated",
    "player_layer_stale", "warning_codes", "join",
}


def test_the_row_carries_exactly_the_declared_fields():
    row = ledger.row_for(payload(), "/api/predict")
    assert set(row) == ROW_KEYS


def test_the_row_records_the_build_the_state_and_both_probabilities():
    row = ledger.row_for(payload(), "/api/predict")
    assert row["schema"] == ledger.SCHEMA
    assert row["build_id"] == "20261119T003555Z_specc08071dc"
    assert row["state_as_of"] == "2025-12-07"
    assert row["route"] == "/api/predict"
    assert row["batch_index"] is None
    assert row["probability"]["home_served"] == 0.8098
    assert row["probability"]["home_raw"] == 0.812345
    assert row["probability"]["served_is_calibrated"] is True
    assert row["confidence_tier"] == "strong"


def test_the_timestamp_is_utc_and_sorts_as_text():
    row = ledger.row_for(payload(), "/api/predict")
    stamp = row["logged_at"]
    assert stamp.endswith("Z")
    assert len(stamp) == 24, stamp
    assert stamp[4] == "-" and stamp[10] == "T"


def test_both_dates_are_recorded_so_a_clamp_cannot_be_silent():
    body = payload()
    body["matchup"]["game_date"] = "2025-12-07"
    body["matchup"]["game_date_requested"] = "2024-01-01"
    body["matchup"]["game_date_clamped"] = True
    row = ledger.row_for(body, "/api/predict")
    assert row["game_date"] == {"used": "2025-12-07", "requested": "2024-01-01",
                                "supplied": True, "clamped": True}


def test_the_row_records_the_overrides_as_applied_not_as_requested():
    """The distinction the override fix of 2026-11-23 exists to preserve.

    One id landed on a roster and one did not. A row that recorded the request
    would claim a two-player what-if that was never run.
    """
    body = payload()
    body["overrides"] = {
        "fully_applied": False,
        "applied": {"homeUnavailable": [201939], "awayUnavailable": []},
        "ignored": {"unknown_keys": ["homeOut"],
                    "unmatched_player_ids": {"homeUnavailable": [999999],
                                             "awayUnavailable": []}}}
    row = ledger.row_for(body, "/api/predict")
    assert row["overrides"]["applied"] == {"homeUnavailable": [201939],
                                           "awayUnavailable": []}
    assert row["overrides"]["applied_count"] == 1
    assert row["overrides"]["ignored_count"] == 2
    assert row["overrides"]["fully_applied"] is False
    assert row["what_if"] is True


def test_a_plain_prediction_is_not_marked_a_what_if():
    row = ledger.row_for(payload(), "/api/predict")
    assert row["what_if"] is False
    assert row["overrides"]["applied_count"] == 0
    assert row["overrides"]["fully_applied"] is True


def test_warnings_are_recorded_as_codes_and_not_as_messages():
    body = payload()
    body["warnings"] = [{"code": "game_date_clamped", "message": "x" * 400},
                        {"code": "rest_gap_clipped", "message": "y" * 400},
                        "not an object"]
    row = ledger.row_for(body, "/api/predict")
    assert row["warning_codes"] == ["game_date_clamped", "rest_gap_clipped"]
    assert "x" * 400 not in json.dumps(row)


def test_the_join_block_says_there_is_no_game_id_rather_than_inventing_one():
    row = ledger.row_for(payload(), "/api/predict")
    join = row["join"]
    assert join["game_id"] is None
    assert join["game_id_available"] is False
    assert join["keys"] == {"home_team_id": 1610612760,
                            "away_team_id": 1610612747,
                            "game_date": "2025-12-07"}
    assert "team id" in join["note"]


def test_the_join_key_is_a_calendar_date_even_when_the_tipoff_is_a_timestamp():
    """Measured on the live bundle: game_date carries a snapshot time of day.

    Three matchups served in the same second reported 15:00, 13:00 and 07:00,
    because an unsupplied date is floored to the state timestamp. A key that
    carried that would join to nothing, so the key is the calendar date and the
    timestamp is kept verbatim beside it.
    """
    body = payload()
    body["matchup"]["game_date"] = "2025-12-07 15:00:00"
    row = ledger.row_for(body, "/api/predict")
    assert row["game_date"]["used"] == "2025-12-07 15:00:00"
    assert row["join"]["keys"]["game_date"] == "2025-12-07"


def test_a_truncated_payload_still_produces_a_row_rather_than_raising():
    """Row building is on the serving path's success branch and must not raise.

    A payload missing everything is not a case that can happen today; it is the
    case where, if it ever did, the right outcome is a thin row rather than a
    500 on a prediction that was already computed.
    """
    row = ledger.row_for({}, "/api/predict")
    assert set(row) == ROW_KEYS
    assert row["build_id"] is None
    assert row["what_if"] is False
    assert row["warning_codes"] == []


# ---------------------------------------------------------------------------
# The write
# ---------------------------------------------------------------------------

def test_a_row_is_appended_as_one_json_line_per_prediction(on):
    assert ledger.record(payload(), "/api/predict") is True
    assert ledger.record(payload(), "/api/predict") is True
    files = list(on.iterdir())
    assert len(files) == 1, files
    text = files[0].read_text(encoding="utf-8")
    assert text.endswith("\n")
    assert len(text.strip().splitlines()) == 2
    assert len(rows(on)) == 2
    assert ledger.stats()["rows_written"] == 2


def test_the_filename_is_the_utc_day_so_a_day_is_one_file(on):
    from datetime import datetime, timezone
    first = datetime(2026, 11, 23, 23, 59, 0, tzinfo=timezone.utc)
    second = datetime(2026, 11, 24, 0, 1, 0, tzinfo=timezone.utc)
    ledger.record(payload(), "/api/predict", now=first)
    ledger.record(payload(), "/api/predict", now=second)
    names = sorted(p.name for p in on.iterdir())
    assert names == ["predictions-2026-11-23.jsonl",
                     "predictions-2026-11-24.jsonl"]


def test_a_truncated_last_line_does_not_cost_the_earlier_rows(on):
    """Why the format is NDJSON: a crash mid-append may cost one row, never all.

    A JSON array would have lost the whole file to a missing closing bracket.
    """
    ledger.record(payload(), "/api/predict")
    ledger.record(payload(), "/api/predict")
    target = next(iter(on.iterdir()))
    with open(target, "a", encoding="utf-8") as fh:
        fh.write('{"schema": 1, "route": "/api/pre')
    parsed = ledger.read_rows(target)
    assert len(parsed) == 2
    assert all(r["schema"] == ledger.SCHEMA for r in parsed)


def test_nothing_is_written_while_the_ledger_is_switched_off(tmp_path,
                                                            monkeypatch):
    monkeypatch.setenv(ledger.ENABLE_VAR, "0")
    monkeypatch.setenv(ledger.DIR_VAR, str(tmp_path))
    ledger.reset_stats()
    assert ledger.enabled() is False
    assert ledger.record(payload(), "/api/predict") is False
    assert list(tmp_path.iterdir()) == []
    assert ledger.stats()["write_failures"] == 0
    ledger.reset_stats()


def test_a_failed_write_is_counted_and_announced_once(on, monkeypatch, capsys):
    def boom(_stamp):
        raise OSError("No space left on device")

    monkeypatch.setattr(ledger, "path_for", boom)
    assert ledger.record(payload(), "/api/predict") is False
    assert ledger.record(payload(), "/api/predict") is False
    stats = ledger.stats()
    assert stats["rows_written"] == 0
    assert stats["write_failures"] == 2
    assert "No space left on device" in stats["last_error"]
    # Announced once, so a full disk is not filled faster by the complaint.
    err = capsys.readouterr().err
    assert err.count("the served-prediction ledger could not be written") == 1


def test_the_write_guard_still_applies_to_the_directory_override(monkeypatch):
    """The ledger may not be aimed at the owner's read-only data.

    paths.assert_writable is the one enforcement point and this writer goes
    through it, so an override naming data/raw fails soft and loses the row
    rather than writing there.
    """
    monkeypatch.setenv(ledger.ENABLE_VAR, "1")
    monkeypatch.setenv(ledger.DIR_VAR, str(paths.RAW / "ledger"))
    ledger.reset_stats()
    with pytest.raises(PermissionError):
        ledger.ledger_dir()
    assert ledger.record(payload(), "/api/predict") is False
    assert ledger.stats()["write_failures"] == 1
    assert ledger.stats()["dir"] is None
    assert ledger.stats()["dir_error"] == "PermissionError"
    ledger.reset_stats()


def test_the_declared_ledger_directory_is_writable_and_inside_the_backend():
    assert paths.assert_writable(paths.LOGS) is not None
    assert not paths.is_protected(paths.LOGS)
    assert paths.LOGS.parent == paths.BACKEND


# ---------------------------------------------------------------------------
# The route boundary
# ---------------------------------------------------------------------------

@pytest.fixture
def served(monkeypatch):
    """Both routes, with the bundle and the serving path substituted.

    What is left under test is the boundary: that a served payload is recorded
    once, with the route it was served from and its position in the batch.
    """
    seen = []

    def fake_payload(_bundle, data):
        from nba.api.routes.errors import ApiError
        code = str(data.get("homeTeam") or "")
        if code == "zzz":
            raise ApiError("UnknownTeam", "unknown team code: zzz", 404)
        body = payload()
        body["matchup"]["home"]["code"] = code
        seen.append(code)
        return body

    monkeypatch.setattr(app_module, "get_bundle", lambda: object())
    monkeypatch.setattr(app_module, "_predict_payload", fake_payload)
    return app_module.app.test_client()


@needs_app
def test_the_single_route_records_one_row_for_the_prediction_it_served(served,
                                                                      on):
    resp = served.post("/api/predict", json={"homeTeam": "okc",
                                             "awayTeam": "lal"})
    assert resp.status_code == 200
    recorded = rows(on)
    assert len(recorded) == 1
    assert recorded[0]["route"] == "/api/predict"
    assert recorded[0]["batch_index"] is None
    assert recorded[0]["home"]["code"] == "okc"
    assert recorded[0]["probability"]["home_served"] == 0.8098


@needs_app
def test_the_batch_route_records_every_item_and_not_one_row_per_request(served,
                                                                       on):
    """The under-counting failure, pinned.

    Three answered matchups and one refusal: four rows would mean a refusal was
    scored, one row would mean a slate of 32 left 31 answers unrecorded.
    """
    resp = served.post("/api/predict/batch", json={"matchups": [
        {"homeTeam": "okc", "awayTeam": "lal"},
        {"homeTeam": "zzz", "awayTeam": "lal"},
        {"homeTeam": "bos", "awayTeam": "lal"},
        {"homeTeam": "den", "awayTeam": "lal"}]})
    assert resp.status_code == 200
    body = json.loads(resp.get_data(as_text=True))
    assert body["ok_count"] == 3

    recorded = rows(on)
    assert len(recorded) == 3
    assert [r["batch_index"] for r in recorded] == [0, 2, 3]
    assert [r["home"]["code"] for r in recorded] == ["okc", "bos", "den"]
    assert {r["route"] for r in recorded} == {"/api/predict/batch"}


@needs_app
def test_a_refused_request_leaves_no_row(served, on):
    resp = served.post("/api/predict", json={"homeTeam": "zzz",
                                             "awayTeam": "lal"})
    assert resp.status_code == 404
    assert list(on.iterdir()) == []


@needs_app
def test_a_ledger_that_cannot_write_still_serves_the_prediction(served, on,
                                                                monkeypatch):
    """The fail-soft guarantee, through the route.

    A disk problem is the project's problem. The reader asked for a
    probability and must still get one, with the loss recorded where an
    operator can see it.
    """
    def boom(_stamp):
        raise OSError("No space left on device")

    monkeypatch.setattr(ledger, "path_for", boom)
    resp = served.post("/api/predict", json={"homeTeam": "okc",
                                             "awayTeam": "lal"})
    assert resp.status_code == 200
    body = json.loads(resp.get_data(as_text=True))
    assert body["probability"]["home"] == 0.8098
    assert list(on.iterdir()) == []
    assert ledger.stats()["write_failures"] == 1


@needs_app
def test_a_batch_whose_ledger_fails_still_answers_every_item(served, on,
                                                             monkeypatch):
    def boom(_stamp):
        raise OSError("read-only file system")

    monkeypatch.setattr(ledger, "path_for", boom)
    resp = served.post("/api/predict/batch", json={"matchups": [
        {"homeTeam": "okc", "awayTeam": "lal"},
        {"homeTeam": "bos", "awayTeam": "lal"}]})
    assert resp.status_code == 200
    body = json.loads(resp.get_data(as_text=True))
    assert body["ok_count"] == 2
    assert ledger.stats()["write_failures"] == 2


class FakeBundle:
    """Enough of a bundle for GET /api/health, and nothing that can predict."""

    build_id = "20261119T003555Z_specc08071dc"
    teams = {}
    metrics = {}
    meta = {"state_as_of": "2025-12-07", "model": "logreg"}


@needs_app
def test_health_reports_what_the_ledger_has_written_and_lost(served, on,
                                                             monkeypatch):
    """Rows lost to a failed write have to be visible somewhere.

    A failed write never reaches the reader of a prediction, so without this
    block a ledger that silently stopped recording would look exactly like one
    that had nothing to record.
    """
    served.post("/api/predict", json={"homeTeam": "okc", "awayTeam": "lal"})

    monkeypatch.setattr(app_module, "get_bundle", lambda: FakeBundle())
    monkeypatch.setattr(app_module, "health_probe",
                        lambda b, refresh=False: {
                            "ran": True, "ok": True, "status": "healthy",
                            "reason": None, "checks": {}, "latency_ms": 1.0})
    body = json.loads(served.get("/api/health").get_data(as_text=True))

    block = body["request_ledger"]
    for key in ("enabled", "rows_written", "write_failures", "last_error",
                "schema", "dir", "policy"):
        assert key in block, key
    assert block["rows_written"] == 1
    assert block["write_failures"] == 0
    assert block["enabled"] is True
    assert block["last_file"] is not None


def test_a_resolved_game_id_is_recorded_as_a_cross_check_not_a_new_join():
    """One join convention in the repository, not two.

    Rows written before a schedule existed carry the team id pair plus the
    calendar date and nothing else. If a game id arriving later became the join
    key, those earlier rows could never be joined to the later ones. So the
    triple stays the join and the id is a cross-check on it, and the row says
    so in its own note rather than leaving a reader to infer which it is.
    """
    body = payload()
    body["schedule"] = {"game_id": "22600103"}
    join = ledger.row_for(body, "/api/predict")["join"]
    assert join["game_id"] == "22600103"
    assert join["game_id_available"] is True
    # The keys are untouched by the id being present.
    assert join["keys"] == {"home_team_id": 1610612760,
                            "away_team_id": 1610612747,
                            "game_date": "2025-12-07"}
    assert "CROSS-CHECK" in join["note"]
    assert "not a replacement" in join["note"]


def test_both_join_notes_keep_the_same_caveat_about_a_clean_row():
    """The caveat is true with or without a game id and must not drift."""
    without = ledger.row_for(payload(), "/api/predict")["join"]["note"]
    body = payload()
    body["schedule"] = {"game_id": "22600103"}
    with_id = ledger.row_for(body, "/api/predict")["join"]["note"]
    caveat = ("A row is a clean prediction of the real game only when what_if "
              "is false")
    assert caveat in without
    assert caveat in with_id
    # Both notes name the triple, so neither can be read as a second convention.
    for note in (without, with_id):
        assert "team id pair plus game_date" in note


def test_an_empty_game_id_is_treated_as_no_game_id():
    """A blank string is not an id, and must not be recorded as one."""
    for blank in (None, "", "   "):
        body = payload()
        body["schedule"] = {"game_id": blank}
        join = ledger.row_for(body, "/api/predict")["join"]
        assert join["game_id"] is None
        assert join["game_id_available"] is False


def test_the_row_key_set_is_unchanged_by_the_schedule_block():
    """A schedule in the payload must not add a key to a permanent record."""
    body = payload()
    body["schedule"] = {"game_id": "22600103", "source": "measured_from_schedule"}
    assert set(ledger.row_for(body, "/api/predict")) == ROW_KEYS
