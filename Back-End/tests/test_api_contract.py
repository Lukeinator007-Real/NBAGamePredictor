"""Response-contract tests for the Flask API.

Two halves:

  * Pure-function tests that need nothing but the source. They run in any
    clone, including one without the artifact bundle.
  * Test-client tests against the real app. The artifact bundle is gitignored,
    so these SKIP (never fail) when it is absent, and the skip reason names the
    missing bundle so a green run with skips is not mistaken for coverage.

The contract under test, in one line: the body is always strictly parseable
JSON with no non-finite number anywhere, and a request the model cannot answer
gets a typed error rather than a confident 200.
"""
from __future__ import annotations

import json
import math
import re

import pandas as pd
import pytest

from nba import config

# --------------------------------------------------------------------------
# Import the app, and probe for the bundle, without failing collection.
# --------------------------------------------------------------------------

app_module = None
IMPORT_PROBLEM = None
try:
    from api import app as app_module          # noqa: F401  (namespace package)
except Exception as exc:                        # pragma: no cover - env dependent
    IMPORT_PROBLEM = f"{type(exc).__name__}: {exc}"

BUNDLE_PROBLEM = None
if app_module is None:
    BUNDLE_PROBLEM = IMPORT_PROBLEM
else:
    try:
        app_module.get_bundle()
    except Exception as exc:
        BUNDLE_PROBLEM = f"{type(exc).__name__}: {exc}"

needs_app = pytest.mark.skipif(
    app_module is None,
    reason=f"api.app could not be imported ({IMPORT_PROBLEM})")

needs_bundle = pytest.mark.skipif(
    BUNDLE_PROBLEM is not None,
    reason=f"artifact bundle unavailable, so the API cannot serve ({BUNDLE_PROBLEM})")

#: Bare NaN / Infinity tokens, which RFC 8259 forbids and no browser can parse.
NON_JSON_LITERAL = re.compile(r'(?<![\w"\-])(NaN|Infinity|-Infinity)(?![\w"])')

#: "nan" as a word, which is what a NaN interpolated into a sentence looks like.
NAN_IN_PROSE = re.compile(r"(?<![a-zA-Z])nan(?![a-zA-Z])", re.IGNORECASE)


# --------------------------------------------------------------------------
# Shared assertions.
# --------------------------------------------------------------------------

def _reject_constant(token):
    raise AssertionError("response body contains the non-JSON literal " + token)


def strict_json(resp):
    """Parse a response the way a browser does: no NaN, no Infinity, ever."""
    raw = resp.get_data(as_text=True)
    found = NON_JSON_LITERAL.search(raw)
    assert found is None, "bare " + str(found.group(0)) + " token in body: " + raw[:400]
    return json.loads(raw, parse_constant=_reject_constant)


def walk(obj, path=""):
    """Yield (path, value) for every scalar in a parsed body."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk(v, f"{path}.{k}" if path else str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk(v, f"{path}[{i}]")
    else:
        yield path, obj


def assert_all_finite(body):
    for path, v in walk(body):
        if isinstance(v, float):
            assert math.isfinite(v), f"non-finite number at {path}"


def assert_no_nan_prose(body):
    for path, v in walk(body):
        if isinstance(v, str):
            assert NAN_IN_PROSE.search(v) is None, f"'nan' printed to the user at {path}: {v}"


# --------------------------------------------------------------------------
# Pure functions. No bundle required.
# --------------------------------------------------------------------------

@needs_app
def test_allow_nan_is_disabled_so_an_escaped_nan_is_loud():
    assert app_module.app.json.allow_nan is False


@needs_app
def test_num_coerces_every_non_finite_to_none():
    assert app_module._num(float("nan")) is None
    assert app_module._num(float("inf")) is None
    assert app_module._num(float("-inf")) is None
    assert app_module._num(None) is None
    assert app_module._num("not a number") is None
    assert app_module._num(1.23456, 2) == 1.23
    assert app_module._num(7) == 7.0


@needs_app
def test_coerce_json_nulls_non_finite_and_names_the_field():
    payload = {"a": float("nan"),
               "b": {"c": 1.5, "d": float("inf")},
               "e": [1.0, float("nan")],
               "f": "text", "g": True}
    clean, nulled = app_module._coerce_json(payload)
    assert clean["a"] is None
    assert clean["b"] == {"c": 1.5, "d": None}
    assert clean["e"] == [1.0, None]
    assert clean["f"] == "text" and clean["g"] is True
    assert set(nulled) == {"a", "b.d", "e[1]"}


@needs_app
def test_emit_body_is_strictly_parseable_even_when_fed_nan():
    with app_module.app.test_request_context():
        resp, status = app_module._emit({"x": float("nan"), "y": 2.0})
        assert status == 200
        body = strict_json(resp)
    assert body["x"] is None
    assert body["data_quality"]["has_non_finite"] is True
    assert body["data_quality"]["non_finite_fields"] == ["x"]


@needs_app
def test_pick_strength_is_monotone_in_the_favoured_probability():
    """The adjective must track the number printed beside it, not the base rate."""
    order = {"toss_up": 0, "slight_lean": 1, "clear": 2, "strong": 3}
    rows = []
    for i in range(30, 71):
        p = i / 100.0
        s = app_module._pick_strength(p, "Home Team", "Away Team")
        rows.append((max(p, 1 - p), order[s["tier"]]))
    rows.sort()
    for (p_a, rank_a), (p_b, rank_b) in zip(rows, rows[1:]):
        assert rank_b >= rank_a, f"tier fell as the favoured probability rose: {p_a} -> {p_b}"


@needs_app
def test_pick_strength_names_the_favoured_side_on_both_sides_of_half():
    home = app_module._pick_strength(0.72, "Home Team", "Away Team")
    away = app_module._pick_strength(0.28, "Home Team", "Away Team")
    assert home["side"] == "home" and home["team"] == "Home Team"
    assert away["side"] == "away" and away["team"] == "Away Team"
    # Symmetric: mirrored probabilities must carry the same adjective.
    assert home["tier"] == away["tier"] == "strong"
    assert home["favored_probability"] == away["favored_probability"] == 0.72


@needs_app
def test_even_split_is_a_toss_up_and_a_58_42_split_is_not():
    """The exact defect: 50/50 was never a toss-up and 58/42 was."""
    assert app_module._pick_strength(0.5, "H", "A")["tier"] == "toss_up"
    assert abs(0.5 - 0.5) < app_module.TOSS_UP_HALF_WIDTH
    assert app_module._pick_strength(0.583, "H", "A")["tier"] != "toss_up"
    assert not abs(0.583 - 0.5) < app_module.TOSS_UP_HALF_WIDTH


@needs_app
def test_two_probabilities_that_print_the_same_percentage_get_the_same_word():
    """The band is cut where the reader can see the cut, not a decimal earlier.

    The UI prints whole percentages, deliberately: a tenth of a point is not
    something this model resolves. So 0.5995 and 0.6004 both reach the page as
    "60%", and while the bands were cut on the unrounded figure they read
    "Slight lean" and "Clear" respectively. Two readers comparing screens
    showing the same number would have seen different words for it.
    """
    for lo, hi in ((0.5995, 0.6004), (0.5495, 0.5504), (0.6795, 0.6804)):
        a = app_module._pick_strength(lo, "H", "A")
        b = app_module._pick_strength(hi, "H", "A")
        assert round(lo * 100) == round(hi * 100)
        assert a["tier"] == b["tier"], f"{lo} and {hi} both print as one number"
        assert a["label"] == b["label"]
    # And the same for the toss-up sentence, which is the same kind of band.
    for lo, hi in ((0.5295, 0.5304), (0.4695, 0.4704)):
        assert round(lo * 100) == round(hi * 100)
        assert app_module._is_toss_up(lo) == app_module._is_toss_up(hi)


@needs_app
def test_no_toss_up_state_is_paired_with_a_split_wider_than_52_48():
    for i in range(0, 1001):
        p = i / 1000.0
        is_toss_up = abs(p - 0.5) < app_module.TOSS_UP_HALF_WIDTH
        tier = app_module._pick_strength(p, "H", "A")["tier"]
        if is_toss_up or tier == "toss_up":
            assert max(p, 1 - p) <= 0.55, f"toss-up language at {p:.3f}"


@needs_app
def test_baseline_distance_is_a_number_with_no_adjective():
    d = app_module._baseline_distance(0.58, 0.553)
    assert d["signed_points"] == 2.7
    assert d["abs_points"] == 2.7
    assert d["direction"] == "home"
    joined = " ".join(str(v) for v in d.values()).lower()
    for adjective in ("toss", "coin", "lean", "clear", "strong", "confiden"):
        assert adjective not in joined, "the base-rate distance must carry no adjective"


@needs_app
def test_person_id_and_override_list_validation():
    assert app_module._person_id(203999) == 203999
    assert app_module._person_id("203999") == 203999
    assert app_module._person_id(203999.0) == 203999
    for bad in ("abc", 1.5, None, True, [1], {"a": 1}, float("nan")):
        with pytest.raises(app_module.RequestInvalid):
            app_module._person_id(bad)

    assert app_module._out_list({}, "homeUnavailable") == []
    assert app_module._out_list({"homeUnavailable": [1, "2"]}, "homeUnavailable") == [1, 2]
    for bad in ({"homeUnavailable": "none"}, {"homeUnavailable": 203999},
                {"homeUnavailable": [None]},
                {"homeUnavailable": list(range(app_module.MAX_UNAVAILABLE_PER_SIDE + 1))}):
        with pytest.raises(app_module.RequestInvalid):
            app_module._out_list(bad, "homeUnavailable")


def test_narrative_never_prints_nan_and_names_no_side_when_unknown():
    from nba.explain import narrative

    home = {"avail_share": 0.912, "talent": 11.0, "elo": 1500.0, "std_net": 1.0,
            "n_rot": 9, "hhi": 0.12, "rest_c": 2.0, "b2b": 0}
    away = dict(home, avail_share=float("nan"), talent=float("nan"),
                std_net=float("nan"))
    for gid in ("availability", "player_talent", "team_form", "rotation_shape",
                "team_strength", "rest_schedule"):
        s = narrative.sentence_for(gid, home, away, "Boston Celtics", "Denver Nuggets", {})
        assert NAN_IN_PROSE.search(s) is None, s
    avail = narrative.sentence_for("availability", home, away,
                                   "Boston Celtics", "Denver Nuggets", {})
    # The old bare `d > 0` made the NaN comparison False and named the WRONG team.
    assert "is missing more of its regular rotation" not in avail
    assert narrative.UNKNOWN in avail


def test_narrative_names_the_short_handed_side_correctly():
    from nba.explain import narrative

    home = {"avail_share": 0.60, "talent": 11.0, "elo": 1500.0, "std_net": 0.0,
            "n_rot": 9, "hhi": 0.12, "rest_c": 2.0, "b2b": 0}
    away = dict(home, avail_share=0.95)
    s = narrative.sentence_for("availability", home, away, "Home Team", "Away Team", {})
    assert "Home Team is missing more of its regular rotation" in s
    flipped = narrative.sentence_for("availability", away, home,
                                     "Home Team", "Away Team", {})
    assert "Away Team is missing more of its regular rotation" in flipped
    tied = narrative.sentence_for("availability", home, dict(home), "H", "A", {})
    assert "same share" in tied


def test_rest_sentence_is_suppressed_while_the_schedule_is_assumed():
    from nba.explain import narrative

    home = {"rest_c": 2.0, "b2b": 0, "schedule_assumed": True}
    away = {"rest_c": 2.0, "b2b": 0, "schedule_assumed": True}
    s = narrative.sentence_for("rest_schedule", home, away,
                              "Boston Celtics", "Denver Nuggets", {})
    assert "Days of rest" not in s
    assert "assumed" in s.lower()
    measured = narrative.sentence_for("rest_schedule",
                                      {"rest_c": 1.0, "b2b": 1, "schedule_assumed": False},
                                      {"rest_c": 3.0, "b2b": 0, "schedule_assumed": False},
                                      "Boston Celtics", "Denver Nuggets", {})
    assert "Boston Celtics is on the second night" in measured


def test_rest_sentence_prints_the_raw_gap_and_not_the_clipped_model_input():
    """F2a: "Days of rest" must be the day count, not the feature value.

    rest_c is clipped into [REST_CLIP_LO, REST_CLIP_HI], so printing it after
    those words turned a 346-day layoff into "Days of rest: 6" in a factual
    sentence about two named teams.
    """
    from nba.explain import narrative

    home = {"rest_c": 6.0, "rest_days": 346.0, "b2b": 0, "schedule_assumed": False}
    away = {"rest_c": 3.0, "rest_days": 3.0, "b2b": 0, "schedule_assumed": False}
    s = narrative.sentence_for("rest_schedule", home, away,
                               "Boston Celtics", "Denver Nuggets", {})
    assert "Boston Celtics 346" in s
    assert "Boston Celtics 6," not in s
    # And the clip is disclosed in the same sentence, naming only the side it
    # applies to.
    assert "capped at 6 days" in s
    assert "Boston Celtics apart from" in s
    assert "Denver Nuggets apart from" not in s


def test_an_assumed_rest_sentence_says_why_rather_than_guessing_the_reason():
    """F2b: the fixed wording "No game schedule is loaded" described a request
    the caller had not made. The reason the state carries is printed instead."""
    from nba.explain import narrative

    why = "the tipoff is 0 days after this team's last played game"
    s = narrative.sentence_for(
        "rest_schedule",
        {"rest_c": 2.0, "rest_days": None, "b2b": 0,
         "schedule_assumed": True, "schedule_reason": why},
        {"rest_c": 2.0, "rest_days": None, "b2b": 0, "schedule_assumed": True},
        "Boston Celtics", "Denver Nuggets", {})
    assert "Days of rest" not in s
    assert "not measured" in s
    assert "0 days after this team's last played game" in s


@needs_app
def test_game_date_reports_a_clamp_instead_of_performing_one_silently():
    """F2b, at the helper. The clamp is unavoidable; hiding it was the defect."""
    floor = pd.Timestamp("2025-12-07 13:00:00")

    absent = app_module._game_date(None, floor)
    assert absent.used == floor and absent.supplied is False
    assert absent.clamped is False and absent.requested is None

    future = app_module._game_date("2025-12-20", floor)
    assert future.used == pd.Timestamp("2025-12-20")
    assert future.supplied is True and future.clamped is False

    past = app_module._game_date("2025-11-01", floor)
    assert past.used == floor                      # still clamped
    assert past.requested == pd.Timestamp("2025-11-01")   # and still reported
    assert past.clamped is True and past.supplied is True


@needs_app
def test_season_start_for_matches_the_spine_convention():
    """Checked against the shipped spine: season 2025 opened 2025-10-21."""
    assert app_module._season_start_for("2025-10-21") == 2025
    assert app_module._season_start_for("2025-12-07") == 2025
    assert app_module._season_start_for("2026-06-20") == 2025
    assert app_module._season_start_for("2026-10-20") == 2026
    # The cutover sits in the off season, so a July date belongs to the season
    # that is ending rather than the one that has not opened.
    assert app_module._season_start_for("2026-07-15") == 2025


@needs_app
def test_player_layer_staleness_catches_both_shapes_of_the_rollover():
    """Latent regression 32's detector, on both reachable shapes.

    `carried_forward` alone is not enough: when the snapshot predates the new
    season, every team's basis_season IS the snapshot's latest season and the
    flag is False for all 30 of them. The requested tipoff is what gives that
    case away, which is why the detector takes a date.
    """
    class _St:
        def __init__(self, vintage):
            self.display = {"vintage": vintage}

    carried = _St({"basis_season": 2024, "league_latest_season": 2025,
                   "next_game_season": 2025, "carried_forward": True})
    why = app_module._player_layer_staleness("Old Guard", carried, None)
    assert why is not None and "carried forward from season 2024" in why

    current = _St({"basis_season": 2025, "league_latest_season": 2025,
                   "next_game_season": 2025, "carried_forward": False})
    # Same season as the state: nothing to disclose.
    assert app_module._player_layer_staleness("X", current, None) is None
    assert app_module._player_layer_staleness(
        "X", current, pd.Timestamp("2025-12-20")) is None
    # A tipoff in the NEXT season, which the flag cannot see.
    across = app_module._player_layer_staleness(
        "X", current, pd.Timestamp("2026-11-18"))
    assert across is not None
    assert "built from season 2025" in across and "season 2026" in across

    # A snapshot too old to carry the block at all is not guessed about.
    assert app_module._player_layer_staleness("X", _St(None),
                                              pd.Timestamp("2026-11-18")) is None


def test_regular_season_limitation_text_exists_in_the_spec():
    from nba.features import spec

    assert spec.REGULAR_SEASON_ONLY is True
    text = spec.REGULAR_SEASON_ONLY_LIMITATION.lower()
    assert "regular season" in text
    assert "playoff" in text or "play-in" in text


# --------------------------------------------------------------------------
# Test client. Needs the artifact bundle; skips without it.
# --------------------------------------------------------------------------

@pytest.fixture()
def client():
    app_module.app.config.update(TESTING=True)
    return app_module.app.test_client()


def _codes_and_rosters():
    """(code, team_id, roster) for every team the bundle can resolve."""
    from nba.api.teams import CODE_TO_NAME

    b = app_module.get_bundle()
    out = []
    for code, name in sorted(CODE_TO_NAME.items()):
        tid = b.resolve(name)
        if tid is None:
            continue
        out.append((code, int(tid), list(b.teams[tid].get("roster", []))))
    return out


def _two_codes():
    rows = _codes_and_rosters()
    assert len(rows) >= 2, "bundle resolves fewer than two teams"
    return rows[0][0], rows[1][0]


@needs_app
@needs_bundle
def test_well_formed_prediction_has_the_documented_shape(client):
    hc, ac = _two_codes()
    resp = client.post("/api/predict", json={"homeTeam": hc, "awayTeam": ac})
    assert resp.status_code == 200, resp.get_data(as_text=True)[:400]
    body = strict_json(resp)
    assert_all_finite(body)
    assert_no_nan_prose(body)

    for key in ("meta", "matchup", "schedule", "probability", "explanation",
                "players", "rotation", "limitations", "data_quality"):
        assert key in body, "missing top-level key " + key

    prob = body["probability"]
    assert 0.0 < prob["home"] < 1.0
    assert abs(prob["home"] + prob["away"] - 1.0) < 1e-6
    assert prob["favored_side"] in ("home", "away")
    assert prob["pick_strength"]["tier"] in ("toss_up", "slight_lean", "clear", "strong")
    assert prob["pick_strength"]["basis"] == "favoured_side_probability"
    assert prob["confidence_tier"] == prob["pick_strength"]["tier"]
    assert isinstance(prob["is_toss_up"], bool)
    assert "signed_points" in prob["baseline_distance"]
    # The model's own output, before the Platt step. Served so the
    # served-prediction ledger can record both halves of the number off this
    # payload instead of re-running the model at the route boundary.
    assert isinstance(prob["home_raw"], float)
    assert 0.0 < prob["home_raw"] < 1.0

    # The adjective must agree with the number shown, and "shown" is a whole
    # percentage: the UI rounds the pair together, so the band is cut on the
    # rounded figure and this assertion is made against the same one.
    p_fav = max(prob["home"], prob["away"])
    p_shown = round(p_fav * 100.0) / 100.0
    assert prob["favored_probability"] == pytest.approx(p_fav, abs=1e-4)
    if prob["pick_strength"]["tier"] == "toss_up":
        assert p_shown < 0.55
    else:
        assert p_shown >= 0.55

    assert body["data_quality"]["has_non_finite"] is False
    # Honesty line for out-of-distribution postseason games.
    assert any("REGULAR SEASON" in line for line in body["limitations"])


@needs_app
@needs_bundle
def test_assumed_schedule_is_never_presented_as_fact(client):
    hc, ac = _two_codes()
    body = strict_json(client.post("/api/predict",
                                   json={"homeTeam": hc, "awayTeam": ac}))
    assumed = body["schedule"]["assumed"]
    for side in ("home", "away"):
        blk = body["matchup"][side]
        assert blk["rest_assumed"] == assumed
        if assumed:
            assert blk["rest_days"] is None
            assert blk["is_back_to_back"] is None
    groups = {g["id"]: g for g in body["explanation"]["groups"]}
    if assumed and "rest_schedule" in groups:
        g = groups["rest_schedule"]
        assert g["assumed"] is True
        assert "Days of rest" not in g["sentence"]
        assert g["evidence"]["home_rest"] is None


@needs_app
@needs_bundle
def test_every_body_carries_a_warnings_array(client):
    """A key that only appears when there is something to say is a key no client
    renders and no test can require. F2b was invisible partly because of it."""
    hc, ac = _two_codes()
    body = strict_json(client.post("/api/predict",
                                   json={"homeTeam": hc, "awayTeam": ac}))
    assert body["warnings"] == []
    assert body["player_layer"]["stale_across_season_boundary"] is False
    assert body["matchup"]["game_date_clamped"] is False
    assert body["matchup"]["game_date_requested"] is None


@needs_app
@needs_bundle
def test_rest_days_is_the_raw_gap_and_the_source_claims_no_measurement(client):
    """F2a, through the route.

    Both halves of the defect in one test: the field named `rest_days` carried
    the clipped model input, and `schedule.source` called it "measured". A
    tipoff a long way past the snapshot is the case that separates the two
    numbers.
    """
    hc, ac = _two_codes()
    body = strict_json(client.post("/api/predict", json={
        "homeTeam": hc, "awayTeam": ac, "gameDate": "2026-11-18"}))

    sched = body["schedule"]
    assert sched["assumed"] is False
    assert sched["source"] == "derived_from_last_played_game"
    assert sched["source"] != "measured"

    for side in ("home", "away"):
        blk = body["matchup"][side]
        gap = (pd.Timestamp("2026-11-18").normalize()
               - pd.Timestamp(blk["last_game_date"]).normalize()).days
        assert blk["rest_days"] == float(gap)
        assert blk["rest_days"] > config.REST_CLIP_HI
        assert blk["rest_c_model_input"] == config.REST_CLIP_HI
        assert blk["rest_clipped"] is True

    g = {x["id"]: x for x in body["explanation"]["groups"]}["rest_schedule"]
    assert str(int(gap)) in g["sentence"]
    assert g["evidence"]["home_rest"] > config.REST_CLIP_HI
    assert g["evidence"]["home_rest_model_input"] == config.REST_CLIP_HI

    codes = [w["code"] for w in body["warnings"]]
    assert codes.count("rest_gap_clipped") == 2


@needs_app
@needs_bundle
def test_a_past_game_date_is_reported_rather_than_silently_answered(client):
    """F2b, through the route.

    A date the state cannot support used to return 200 with `matchup.game_date`
    quietly moved to the snapshot day, `rest_days 0.0` and `is_back_to_back
    true` on BOTH sides, the sentence "Both teams are on the second night of a
    back-to-back", and no warnings key anywhere in the body.
    """
    hc, ac = _two_codes()
    resp = client.post("/api/predict", json={
        "homeTeam": hc, "awayTeam": ac, "gameDate": "2025-11-01"})
    assert resp.status_code == 200, resp.get_data(as_text=True)[:400]
    body = strict_json(resp)
    assert_all_finite(body)

    assert body["matchup"]["game_date_clamped"] is True
    assert body["matchup"]["game_date_requested"].startswith("2025-11-01")
    assert body["matchup"]["game_date"] != body["matchup"]["game_date_requested"]

    clamp = [w for w in body["warnings"] if w["code"] == "game_date_clamped"]
    assert len(clamp) == 1
    assert clamp[0]["requested"].startswith("2025-11-01")
    assert clamp[0]["used"] == body["matchup"]["game_date"]

    # And the rest claim is withheld rather than manufactured by the clamp.
    assert body["schedule"]["assumed"] is True
    assert body["schedule"]["source"] == "assumed_neutral"
    for side in ("home", "away"):
        blk = body["matchup"][side]
        assert blk["rest_days"] is None
        assert blk["is_back_to_back"] is None
        assert blk["rest_assumed"] is True
    g = {x["id"]: x for x in body["explanation"]["groups"]}["rest_schedule"]
    assert "back-to-back" not in g["sentence"] or "not measured" in g["sentence"]
    assert "Days of rest" not in g["sentence"]


@needs_app
@needs_bundle
def test_a_same_day_tipoff_never_reports_zero_days_of_rest(client):
    """F2c, through the route. rest_c 0 is a value no training row contains."""
    hc, ac = _two_codes()
    body = strict_json(client.post("/api/predict",
                                   json={"homeTeam": hc, "awayTeam": ac}))
    same_day = str(pd.Timestamp(body["matchup"]["home"]["last_game_date"]).date())

    body = strict_json(client.post("/api/predict", json={
        "homeTeam": hc, "awayTeam": ac, "gameDate": same_day}))
    for side in ("home", "away"):
        blk = body["matchup"][side]
        assert blk["rest_days"] is None
        assert blk["is_back_to_back"] is None
        assert blk["rest_c_model_input"] != config.REST_CLIP_LO
        assert blk["rest_c_model_input"] == config.ASSUMED_REST_C
    assert body["schedule"]["assumed"] is True

    # And the two sides are EQUAL, which is the invariant that matters for the
    # number. The old branch refused only when a gap was uncomputable, so a date
    # landing on one team's last game and not the other's gave that side rest_c
    # 0 against the other's 2, a fabricated two-day differential plus a
    # one-sided back-to-back. Measured across all 435 pairings, that moved the
    # served probability on 263 of them, by up to 8.56 percentage points. Equal
    # placeholders make D_rest and D_b2b exactly zero, which is what "this
    # factor is telling you nothing about this game" has to mean.
    assert (body["matchup"]["home"]["rest_c_model_input"]
            == body["matchup"]["away"]["rest_c_model_input"])


@needs_app
@needs_bundle
def test_a_tipoff_in_a_later_season_marks_the_player_layer_stale(client):
    """Latent regression 32, through the route.

    rotation.py groups its rollup by (teamId, season_start), so a team's first
    game of a season carries NaN talent that assemble.py imputes to 0.0.
    state_store builds the whole state from the team's latest season of play
    instead, so across a boundary it serves a real player layer where training
    wrote the prior. Measured on the shipped data: 30 of 30 teams finite served
    talent against 30 of 30 NaN training rows, mean absolute served D_talent
    2.074 and max 6.276, which is 0.326 and 0.988 log-odds. Serving must say so.
    """
    hc, ac = _two_codes()
    body = strict_json(client.post("/api/predict", json={
        "homeTeam": hc, "awayTeam": ac, "gameDate": "2026-11-18"}))

    layer = body["player_layer"]
    assert layer["stale_across_season_boundary"] is True
    assert len(layer["reasons"]) == 2
    assert any("season 2026" in r for r in layer["reasons"])

    codes = [w["code"] for w in body["warnings"]]
    assert codes.count("player_layer_carried_forward") == 2

    assert body["probability"]["confidence_tier"] == "stale_player_layer"
    assert body["probability"]["confidence_tier"] != body["probability"]["pick_strength"]["tier"]
    assert body["probability"]["calibrated"] is False
    assert body["probability"]["pick_strength"]["player_layer_stale"] is True
    assert any("CARRIED FORWARD" in line for line in body["limitations"])
    # And the provenance block it is derived from is on the wire.
    assert body["matchup"]["home"]["vintage"]["basis_season"] == 2025


@needs_app
@needs_bundle
@pytest.mark.parametrize("body,expected", [
    (None, 400),
    ([1, 2], 400),
    ({}, 400),
    ({"homeTeam": "bos"}, 400),
])
def test_malformed_body_is_a_typed_400(client, body, expected):
    if body is None:
        resp = client.post("/api/predict", data="{not json",
                           content_type="application/json")
    else:
        resp = client.post("/api/predict", data=json.dumps(body),
                           content_type="application/json")
    assert resp.status_code == expected
    parsed = strict_json(resp)
    assert parsed["error"]["code"] == "BadRequest"
    assert parsed["error"]["message"]


@needs_app
@needs_bundle
def test_form_content_type_is_a_400_not_a_500(client):
    resp = client.post("/api/predict", data={"homeTeam": "bos", "awayTeam": "den"})
    assert resp.status_code == 400
    assert strict_json(resp)["error"]["code"] == "BadRequest"


@needs_app
@needs_bundle
def test_unknown_team_code_is_a_404(client):
    _, ac = _two_codes()
    resp = client.post("/api/predict", json={"homeTeam": "xyz", "awayTeam": ac})
    assert resp.status_code == 404
    assert strict_json(resp)["error"]["code"] == "UnknownTeam"


@needs_app
@needs_bundle
def test_identical_home_and_away_is_a_400(client):
    hc, _ = _two_codes()
    resp = client.post("/api/predict", json={"homeTeam": hc, "awayTeam": hc})
    assert resp.status_code == 400
    body = strict_json(resp)
    assert body["error"]["code"] == "BadRequest"
    assert "itself" in body["error"]["message"]


@needs_app
@needs_bundle
def test_oversized_overrides_array_is_a_400(client):
    hc, ac = _two_codes()
    too_many = list(range(1, app_module.MAX_UNAVAILABLE_PER_SIDE + 2))
    resp = client.post("/api/predict", json={
        "homeTeam": hc, "awayTeam": ac,
        "overrides": {"homeUnavailable": too_many}})
    assert resp.status_code == 400
    body = strict_json(resp)
    assert body["error"]["code"] == "BadRequest"
    assert "limit" in body["error"]["message"]


@needs_app
@needs_bundle
@pytest.mark.parametrize("overrides", [
    {"homeUnavailable": ["abc"]},
    {"homeUnavailable": [1.5]},
    {"homeUnavailable": [None]},
    {"homeUnavailable": 203999},
    {"homeUnavailable": "none"},
    "none",
    [1, 2],
])
def test_non_integer_person_id_and_bad_override_shapes_are_400(client, overrides):
    hc, ac = _two_codes()
    resp = client.post("/api/predict", json={
        "homeTeam": hc, "awayTeam": ac, "overrides": overrides})
    assert resp.status_code == 400, resp.get_data(as_text=True)[:300]
    assert strict_json(resp)["error"]["code"] == "BadRequest"


@needs_app
@needs_bundle
def test_garbage_game_date_is_a_400(client):
    hc, ac = _two_codes()
    resp = client.post("/api/predict", json={"homeTeam": hc, "awayTeam": ac,
                                             "gameDate": "not-a-date"})
    assert resp.status_code == 400
    assert strict_json(resp)["error"]["code"] == "BadRequest"


#: Spellings of a tz-aware tipoff that a real client sends. The first is what
#: JavaScript's Date.toISOString() emits, which is why this shape matters.
TZ_AWARE_GAME_DATES = ("2026-11-23T12:00:00Z",
                       "2026-11-23T12:00:00+00:00",
                       "2026-11-23T12:00:00-05:00")


@needs_app
@needs_bundle
def test_a_zoned_game_date_is_a_400_and_leaks_no_library_message(client):
    """A tz-aware tipoff is a bad request, not a broken state.

    Every timestamp in the snapshot is naive, so comparing an aware tipoff with
    the state floor raises inside pandas. That comparison sits outside the parse
    guard, so the exception used to escape `_game_date` and be served as a 422
    `StateUnavailable` whose message was the raw pandas string "Cannot compare
    tz-naive and tz-aware timestamps". Two separate defects: the wrong code, and
    an internal library message reaching the caller. Both are pinned here.
    """
    hc, ac = _two_codes()
    for raw in TZ_AWARE_GAME_DATES:
        resp = client.post("/api/predict", json={"homeTeam": hc, "awayTeam": ac,
                                                 "gameDate": raw})
        assert resp.status_code == 400, (raw, resp.status_code)
        err = strict_json(resp)["error"]
        assert err["code"] == "BadRequest", (raw, err)
        # The point of the fix: no pandas internals on the wire, and the caller
        # is told what to send instead.
        assert "tz-naive" not in err["message"], (raw, err["message"])
        assert "tz-aware" not in err["message"], (raw, err["message"])
        assert "time zone" in err["message"], (raw, err["message"])
        assert "2026-11-23T19:30:00" in err["message"], (raw, err["message"])


@needs_app
@needs_bundle
def test_the_naive_form_of_the_same_tipoff_still_serves(client):
    """The refusal must cost nothing to a caller sending a naive timestamp."""
    hc, ac = _two_codes()
    for raw in ("2026-11-23", "2026-11-23T12:00:00", "2026-11-23 12:00:00"):
        resp = client.post("/api/predict", json={"homeTeam": hc, "awayTeam": ac,
                                                 "gameDate": raw})
        assert resp.status_code == 200, (raw, resp.status_code)
        body = strict_json(resp)
        assert body["matchup"]["game_date_supplied"] is True, raw
        assert str(body["matchup"]["game_date"]).startswith("2026-11-23"), raw


@needs_app
@needs_bundle
def test_a_zoned_game_date_is_a_per_item_400_in_a_batch(client):
    """The batch route refuses the item, not the request, with the same code."""
    hc, ac = _two_codes()
    resp = client.post("/api/predict/batch", json={"matchups": [
        {"homeTeam": hc, "awayTeam": ac},
        {"homeTeam": hc, "awayTeam": ac, "gameDate": TZ_AWARE_GAME_DATES[0]},
    ]})
    assert resp.status_code == 200
    body = strict_json(resp)
    assert body["ok_count"] == 1 and body["error_count"] == 1
    good, bad = body["results"]
    assert good["ok"] is True
    assert bad["ok"] is False
    assert bad["error"]["code"] == "BadRequest", bad["error"]
    assert bad["error"]["status"] == 400, bad["error"]
    assert "tz-naive" not in bad["error"]["message"]


@needs_app
@needs_bundle
def test_single_mark_out_still_parses_strictly(client):
    rows = [r for r in _codes_and_rosters() if r[2]]
    assert rows, "no team in the bundle has a roster"
    code, _, roster = rows[0]
    other = next(r[0] for r in _codes_and_rosters() if r[0] != code)
    pid = int(roster[0]["person_id"])
    resp = client.post("/api/predict", json={
        "homeTeam": code, "awayTeam": other,
        "overrides": {"homeUnavailable": [pid]}})
    assert resp.status_code == 200, resp.get_data(as_text=True)[:400]
    body = strict_json(resp)
    assert_all_finite(body)
    assert_no_nan_prose(body)
    assert body["data_quality"]["has_non_finite"] is False


@needs_app
@needs_bundle
def test_degenerate_roster_is_a_typed_422_not_a_confident_200(client):
    """Marking out every weighted player must fail loudly.

    It used to return 200 with a probability built from all-zero differentials
    (which assert the rosters are IDENTICAL, not unknown) plus six bare NaN
    tokens, so the browser could not parse the body at all.
    """
    rows = [r for r in _codes_and_rosters()
            if 0 < len(r[2]) <= app_module.MAX_UNAVAILABLE_PER_SIDE]
    if not rows:
        pytest.skip("no bundle roster fits inside the override cap")
    code, _, roster = rows[0]
    other = next(r[0] for r in _codes_and_rosters() if r[0] != code)
    all_ids = [int(p["person_id"]) for p in roster]

    resp = client.post("/api/predict", json={
        "homeTeam": code, "awayTeam": other,
        "overrides": {"homeUnavailable": all_ids}})
    assert resp.status_code == 422, resp.get_data(as_text=True)[:400]
    body = strict_json(resp)
    assert body["error"]["code"] == "RosterUnavailable"
    assert_no_nan_prose(body)
    # The message must name the team, not just the failure.
    assert body["error"]["message"]

    # Same again with the away side, so the check is not home-only.
    resp2 = client.post("/api/predict", json={
        "homeTeam": other, "awayTeam": code,
        "overrides": {"awayUnavailable": all_ids}})
    assert resp2.status_code == 422
    assert strict_json(resp2)["error"]["code"] == "RosterUnavailable"


@needs_app
@needs_bundle
@pytest.mark.parametrize("route", ["/", "/api/health", "/api/model", "/api/teams"])
def test_every_get_route_is_strictly_parseable(client, route):
    resp = client.get(route)
    assert resp.status_code in (200, 503)
    body = strict_json(resp)
    assert_all_finite(body)


@needs_app
@needs_bundle
def test_many_matchups_all_parse_strictly_with_no_non_finite_number(client):
    """The invariant, swept: no reachable body carries a non-finite number."""
    codes = [r[0] for r in _codes_and_rosters()]
    pairs = [(codes[i], codes[(i + 1) % len(codes)]) for i in range(len(codes))]
    for hc, ac in pairs:
        if hc == ac:
            continue
        resp = client.post("/api/predict", json={"homeTeam": hc, "awayTeam": ac})
        assert resp.status_code in (200, 422), (hc, ac, resp.status_code)
        body = strict_json(resp)
        assert_all_finite(body)
        assert_no_nan_prose(body)


# --------------------------------------------------------------------------
# An override this build cannot act on must say so.
#
# THE DEFECT THESE REPLACE. An unrecognised key, and a legitimate integer
# player id that is on no roster here, both returned HTTP 200 carrying the
# BASELINE probability with no field a caller could check. A hand-edited or
# shared what-if link therefore showed a confident number and presented it as
# the answer to a question the server had silently declined to answer. The
# contract now is: still 200, because the number is a real prediction of
# something, plus `overrides.fully_applied` false and a warning that says what
# was dropped.
# --------------------------------------------------------------------------

def _roster_pair():
    """(home_code, away_code, a real home person_id)."""
    rows = [r for r in _codes_and_rosters() if r[2]]
    assert len(rows) >= 2, "bundle resolves fewer than two teams with rosters"
    return rows[0][0], rows[1][0], int(rows[0][2][0]["person_id"])


def _baseline_probability(client, hc, ac):
    resp = client.post("/api/predict", json={"homeTeam": hc, "awayTeam": ac})
    assert resp.status_code == 200
    return strict_json(resp)["probability"]["home"]


@needs_app
@needs_bundle
def test_the_overrides_block_is_always_present_and_empty_by_default(client):
    hc, ac = _two_codes()
    resp = client.post("/api/predict", json={"homeTeam": hc, "awayTeam": ac})
    assert resp.status_code == 200
    ov = strict_json(resp)["overrides"]
    assert ov["fully_applied"] is True
    assert ov["applied"] == {"homeUnavailable": [], "awayUnavailable": []}
    assert ov["ignored"]["unknown_keys"] == []
    assert ov["ignored"]["unmatched_player_ids"] == {
        "homeUnavailable": [], "awayUnavailable": []}
    assert set(ov["known_keys"]) == {"homeUnavailable", "awayUnavailable"}


@needs_app
@needs_bundle
def test_a_real_player_id_applies_and_moves_the_probability(client):
    hc, ac, pid = _roster_pair()
    base = _baseline_probability(client, hc, ac)
    resp = client.post("/api/predict", json={
        "homeTeam": hc, "awayTeam": ac,
        "overrides": {"homeUnavailable": [pid]}})
    assert resp.status_code == 200
    body = strict_json(resp)
    ov = body["overrides"]
    assert ov["fully_applied"] is True
    assert ov["applied"]["homeUnavailable"] == [pid]
    assert ov["ignored"]["unknown_keys"] == []
    # Sitting a rostered player has to change something, or "applied" is a lie.
    assert body["probability"]["home"] != base
    assert not [w for w in body["warnings"] if w["code"].startswith("override_")]


@needs_app
@needs_bundle
@pytest.mark.parametrize("key", ["homeOut", "awayOut", "unavailable", "HomeUnavailable"])
def test_an_unknown_override_key_is_reported_and_not_silently_dropped(client, key):
    hc, ac, pid = _roster_pair()
    base = _baseline_probability(client, hc, ac)
    resp = client.post("/api/predict", json={
        "homeTeam": hc, "awayTeam": ac, "overrides": {key: [pid]}})
    # Still a 200: the probability is a real prediction, of the game with
    # nobody sat. What changes is that the body now admits that.
    assert resp.status_code == 200
    body = strict_json(resp)
    ov = body["overrides"]
    assert ov["fully_applied"] is False, "an unread key must not report success"
    assert key in ov["ignored"]["unknown_keys"]
    assert ov["applied"] == {"homeUnavailable": [], "awayUnavailable": []}
    # The number is the baseline, which is exactly why it needed saying.
    assert body["probability"]["home"] == base
    hit = [w for w in body["warnings"] if w["code"] == "override_key_unknown"]
    assert len(hit) == 1
    assert key in hit[0]["message"]
    assert hit[0]["key"] == key


@needs_app
@needs_bundle
def test_a_player_id_on_no_roster_is_reported_and_not_silently_dropped(client):
    hc, ac = _two_codes()
    base = _baseline_probability(client, hc, ac)
    ghost = 99999999
    resp = client.post("/api/predict", json={
        "homeTeam": hc, "awayTeam": ac,
        "overrides": {"homeUnavailable": [ghost]}})
    assert resp.status_code == 200
    body = strict_json(resp)
    ov = body["overrides"]
    assert ov["fully_applied"] is False
    assert ov["ignored"]["unmatched_player_ids"]["homeUnavailable"] == [ghost]
    assert ov["applied"]["homeUnavailable"] == []
    assert body["probability"]["home"] == base
    hit = [w for w in body["warnings"]
           if w["code"] == "override_player_not_on_roster"]
    assert len(hit) == 1
    assert hit[0]["side"] == "home"
    assert hit[0]["player_ids"] == [ghost]


@needs_app
@needs_bundle
def test_one_sides_player_id_sent_to_the_other_side_is_reported_per_side(client):
    """The case a shared link actually produces: a right id on the wrong side.

    The home list sits him and says so; the away list cannot and says so. A
    single global flag would have hidden half of this.
    """
    hc, ac, pid = _roster_pair()
    resp = client.post("/api/predict", json={
        "homeTeam": hc, "awayTeam": ac,
        "overrides": {"homeUnavailable": [pid], "awayUnavailable": [pid]}})
    assert resp.status_code == 200
    ov = strict_json(resp)["overrides"]
    assert ov["fully_applied"] is False
    assert ov["applied"]["homeUnavailable"] == [pid]
    assert ov["applied"]["awayUnavailable"] == []
    assert ov["ignored"]["unmatched_player_ids"]["awayUnavailable"] == [pid]
    assert ov["ignored"]["unmatched_player_ids"]["homeUnavailable"] == []


@needs_app
@needs_bundle
def test_every_player_row_says_whether_it_can_be_marked_out(client):
    """The aggregate row is not a player, and the payload now says so.

    A sweep over `players` sent that row as a player and got a 400 back,
    because the only signal was a status string whose meaning was undocumented.
    """
    hc, ac = _two_codes()
    resp = client.post("/api/predict", json={"homeTeam": hc, "awayTeam": ac})
    assert resp.status_code == 200
    rows = strict_json(resp)["players"]
    assert rows, "no player rows came back"
    for r in rows:
        assert "markable" in r, "a player row with no markable flag: " + repr(r["name"])
        unlisted = r["status"] == "minutes_not_listed"
        assert r["markable"] is (not unlisted)
        # The flag has to agree with what the id can actually carry.
        assert (r["person_id"] is None) is unlisted


@needs_app
@needs_bundle
def test_schedule_source_is_always_one_of_the_four_declared_names(client):
    """A route must not invent a fifth name for how rest was obtained.

    The label is what a reader uses to decide whether to believe the number, so
    the set of things it may say is closed and declared in one place.
    """
    from nba.features import schedule_store as ss
    hc, ac = _two_codes()
    body = strict_json(client.post("/api/predict",
                                   json={"homeTeam": hc, "awayTeam": ac}))
    assert body["schedule"]["source"] in ss.ALL_SOURCES


@needs_app
@needs_bundle
def test_the_schedule_is_not_consulted_while_the_gate_is_shut(client):
    """The shipped default changes no answer, which is what makes 1a safe.

    A real schedule on disk must not yet move what a reader sees, because the
    team state is still the 2025-12-07 snapshot: narrating tonight's real
    fixture off a year-old photograph is a worse honesty position than the
    uniform, disclosed staleness the app has today. With the gate shut the
    source may only be one of the two values that existed before a schedule
    did, and no fixture id is resolved.
    """
    from nba.features import schedule_store as ss
    assert ss.serving_enabled() is False, (
        "the suite must run with schedule consultation off, or this test is "
        "asserting the wrong branch")
    hc, ac = _two_codes()
    body = strict_json(client.post("/api/predict",
                                   json={"homeTeam": hc, "awayTeam": ac,
                                         "gameDate": "2026-11-07"}))
    sched = body["schedule"]
    assert sched["source"] in (ss.SOURCE_ASSUMED, ss.SOURCE_LAST_PLAYED)
    assert sched["game_id"] is None
    assert not ss.rest_is_measured(sched["source"])
