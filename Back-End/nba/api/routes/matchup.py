"""Everything between a request body and a prediction payload.

Moved out of `api/app.py` (round 2, regression 29), which had grown past 2,000
lines with no decomposition. Four layers, in this order:

  * team codes and the pick-strength bands. The bands cut on the probability
    ROUNDED to a whole percent, so 0.5995 and 0.6004 cannot read differently
    while both printing "60%".
  * request validation. A garbage gameDate, a non-object `overrides`, a scalar
    where a list belongs or a non-integer player id all used to raise outside
    any handler and return Flask's HTML 500 page. Each one is a typed
    `RequestInvalid` here, before the body reaches pandas.
  * the schedule and player-layer honesty helpers: what the raw calendar gap
    is, what the clipped model input is, whether either may be stated as a
    measurement, and whether the player layer is stale for this tipoff.
  * `_predict_payload`, the entire single-matchup serving path as a dict. It is
    called by BOTH `/api/predict` and `/api/predict/batch`, which is why it is
    a function of (bundle, body) and not of the request: the team-code check,
    the overrides type checks, the 40-per-side cap, the gameDate parse, the
    degenerate-roster 422, the out-of-support labelling and the fail-closed
    reconciliation gate are the same code for both routes by construction and
    not by review.

Nothing here touches the Flask app object or a module-level mutable, so none of
it needs a client or a running app to test. `api/app.py` re-exports every name,
so the routes and the suite are unchanged by the move.
"""
from __future__ import annotations

import json
import math
import sys
from collections import namedtuple

import numpy as np
import pandas as pd
from flask import request

from ... import config
from ...explain.contributions import (contributions, grouped, sigmoid,
                                      verify_reconciliation)
from ...explain.narrative import (counter_case, sentence_for,
                                  uncertainty_phrase)
from ...features import team_form
from ...features.assemble import FeatureUnavailable, build_matchup_vector
from ...features.spec import (CONFIDENCE_TIER_EXTRAPOLATED,
                              CONFIDENCE_TIER_STALE_PLAYER_LAYER,
                              HOLDOUT_IN_SAMPLE_LIMITATION,
                              REGULAR_SEASON_ONLY_LIMITATION,
                              STALE_PLAYER_LAYER_LIMITATION)
from ...features.state import MatchupContext
from ...features import schedule_store
from ...features.state_store import (SCHEDULE_KNOWN_KEY, VINTAGE_KEY,
                                     state_from_dict)
from .. import uncertainty
from ..teams import CODE_TO_NAME
from .errors import ApiError, RequestInvalid
from .model_meta import (HOLDOUT_FIELDS, _calibration_block,
                         _calibration_limitation, _holdout_uncertainty)
from .roster import _player_rows, _rotation_problem
from .shaping import _num
from .staleness import state_age_days
from .support import _extrapolation

#: A roster cannot plausibly exceed this, so a longer list is a client defect.
MAX_UNAVAILABLE_PER_SIDE = 40

#: Tolerance for the explanation identity, passed explicitly rather than left
#: to the default so the number appears in the response and in the tests.
RECONCILIATION_TOLERANCE = 1e-6

#: First calendar month of a new NBA season, for _season_start_for(). October is
#: when seasons actually open; August is used as the cutover so a preseason or
#: early-October date still lands in the right season. See that function for the
#: one historical case this misreads and why the direction is safe.
SEASON_CUTOVER_MONTH = 8


def _team_code(x):
    if isinstance(x, dict):
        return str(x.get("team") or x.get("code") or "").lower()
    return str(x or "").lower()


def _resolve(bundle, code):
    name = CODE_TO_NAME.get(code)
    if not name:
        return None
    return bundle.resolve(name)


#: Adjective bands on the FAVOURED side's probability, monotone by construction.
#: The old single tier measured distance from the always-home base rate, which
#: made the word fight the number printed beside it: a 58/42 split read
#: "coin flip" while an exact 50/50 split never did, and the band was
#: structurally unreachable for away favourites. The useful quantity (distance
#: from the base rate) is still reported, but as a plain number with no
#: adjective, because an adjective is a statement about the probability.
PICK_STRENGTH_BANDS = ((0.55, "toss_up", "Toss-up"),
                       (0.60, "slight_lean", "Slight lean"),
                       (0.68, "clear", "Clear"),
                       (float("inf"), "strong", "Strong"))

#: The toss-up sentence is gated on distance from 0.5, never from the base rate.
TOSS_UP_HALF_WIDTH = 0.03


def _is_toss_up(p_home):
    """Is this a near-even split, measured the way the reader sees it?

    Rounded to a whole percentage first, for the same reason _pick_strength
    rounds: the page prints whole percentages, so two probabilities that reach
    the reader as the same number must not get different words under it.
    """
    return bool(abs(round(float(p_home) * 100.0) / 100.0 - 0.5) < TOSS_UP_HALF_WIDTH)


def _pick_strength(p_home, hn, an):
    """Descriptor derived from the favoured side's probability, naming that side.

    The band is cut on the probability AS THE READER SEES IT, which is a whole
    percentage: the UI rounds the pair together and prints "60%", because a
    tenth of a point is not a thing this model knows. Cutting the band on the
    unrounded figure instead made the word disagree with the number beside it:
    0.5995 and 0.6004 both print "60%" and used to read "Slight lean" and
    "Clear". Rounding first is monotone, so the ordering guarantee this
    function is built on is unaffected, and the exact probability is still
    reported in `favored_probability`.
    """
    p_fav = max(float(p_home), 1.0 - float(p_home))
    p_shown = round(p_fav * 100.0) / 100.0
    side = "home" if p_home >= 0.5 else "away"
    team = hn if side == "home" else an
    tier, label = PICK_STRENGTH_BANDS[-1][1], PICK_STRENGTH_BANDS[-1][2]
    for hi, t, lab in PICK_STRENGTH_BANDS:
        if p_shown < hi:
            tier, label = t, lab
            break
    return {
        "tier": tier,
        "label": label,
        "side": side,
        "team": team,
        "favored_probability": round(p_fav, 4),
        "basis": "favoured_side_probability",
        "text": label if tier == "toss_up" else label + ": " + team,
    }


def _baseline_distance(p_home, base):
    """Distance from the always-home base rate. A NUMBER, deliberately no adjective.

    None when there is no base rate to measure against, so the caller omits the
    block rather than publishing a distance from a number nobody measured.
    """
    if base is None or _num(base) is None:
        return None
    b = float(base)
    d = float(p_home) - b
    return {
        "baseline": round(b, 4),
        "baseline_label": "always-pick-home holdout rate",
        "signed_points": round(d * 100.0, 1),
        "abs_points": round(abs(d) * 100.0, 1),
        "direction": "home" if d >= 0 else "away",
        "units": "percentage points of home win probability",
    }


def _as_object(obj, what):
    """A JSON object or absent. Anything else is a typed 400, not a 500."""
    if obj is None:
        return {}
    if not isinstance(obj, dict):
        raise RequestInvalid(what + " must be a JSON object")
    return obj


def _person_id(x):
    if isinstance(x, bool) or x is None:
        raise RequestInvalid("player ids must be integers; got " + repr(x))
    if isinstance(x, int):
        return int(x)
    if isinstance(x, float):
        if not math.isfinite(x) or not float(x).is_integer():
            raise RequestInvalid("player ids must be integers; got " + repr(x))
        return int(x)
    if isinstance(x, str) and x.strip().isdigit():
        return int(x.strip())
    raise RequestInvalid("player ids must be integers; got " + repr(x))


def _out_list(ov, key):
    v = ov.get(key)
    if v is None:
        return []
    if isinstance(v, (str, bytes)) or not isinstance(v, (list, tuple)):
        raise RequestInvalid(key + " must be a list of integer player ids")
    if len(v) > MAX_UNAVAILABLE_PER_SIDE:
        raise RequestInvalid(key + " lists " + str(len(v)) + " players; the limit is "
                             + str(MAX_UNAVAILABLE_PER_SIDE))
    return [_person_id(x) for x in v]


#: The only keys `overrides` carries meaning for. A caller that sends anything
#: else gets it back under `overrides.ignored.unknown_keys` rather than a
#: silent 200, which is the defect this tuple exists to make impossible.
KNOWN_OVERRIDE_KEYS = ("homeUnavailable", "awayUnavailable")


def _split_on_roster(ids, team):
    """Requested player ids split into those this side can sit and those it cannot.

    An id that is on no roster in this snapshot never matched anything in
    `state_from_dict`, which builds a set and tests membership, so it changed
    nothing and said nothing. That is the honest half of the override defect:
    the key was right, the id was a legitimate integer, and the prediction came
    back as though the player were playing. Returning the unmatched ids lets
    the response say so instead of the caller assuming it worked.
    """
    on_roster = set()
    for q in team.get("roster", []):
        try:
            on_roster.add(int(q["person_id"]))
        except (TypeError, ValueError, KeyError):
            continue
    applied, unmatched = [], []
    for pid in ids:
        (applied if pid in on_roster else unmatched).append(pid)
    return applied, unmatched


#: What `_game_date` hands back. `used` is the timestamp the state and the
#: feature vector are built at; `requested` is what the caller asked for, which
#: differs only when the request was clamped; `clamped` says so in one bool.
GameDate = namedtuple("GameDate", "used requested supplied clamped")


def _game_date(raw, floor_ts):
    """Parsed tipoff, never earlier than the state it is built from.

    The clamp itself is unavoidable: the snapshot is a photograph taken at
    `floor_ts` and there is no earlier state to answer from. What was wrong
    (defect F2b) was doing it silently. A request for 2025-11-01 against a
    2025-12-07 snapshot returned HTTP 200 whose `matchup.game_date` read
    2025-12-07, with a rest gap of zero manufactured by the clamp landing on the
    same calendar day as the last played game, and nothing in the body saying a
    different question had been answered.

    So the clamp is now reported rather than hidden: the caller gets both dates,
    a flag, a warning, and a rest block that says it was not measured.

    A tipoff carrying a time zone is REFUSED here, deliberately and early. Every
    timestamp in this snapshot, `floor_ts` included, is naive: the training rows
    carry no zone and nothing in the pipeline ever attached one. Comparing an
    aware timestamp with a naive one raises inside pandas, and because the
    comparison below sits outside the parse guard that exception used to escape
    this function and surface as a 422 `StateUnavailable` quoting "Cannot
    compare tz-naive and tz-aware timestamps". That is wrong twice: the state
    was fine and the INPUT was the problem, and an internal library message
    reached the caller. A zoned tipoff is a bad request, so it is answered as
    one, with the accepted spellings named. `2026-11-23T12:00:00Z` is the
    ordinary output of JavaScript's `toISOString()`, so this is a shape real
    callers send rather than a hypothetical.
    """
    if raw is None or raw == "":
        return GameDate(used=floor_ts, requested=None, supplied=False, clamped=False)
    try:
        gd = pd.Timestamp(raw)
    except (TypeError, ValueError, OverflowError):
        raise RequestInvalid("gameDate is not a date: " + repr(raw))
    if gd is pd.NaT or pd.isna(gd):
        raise RequestInvalid("gameDate is not a date: " + repr(raw))
    if gd.tzinfo is not None:
        raise RequestInvalid(
            "gameDate carries a time zone (" + repr(raw) + "), and this build's "
            "team state is recorded without one, so a zoned tipoff cannot be "
            "placed against it. Send the date with no zone and no trailing Z, "
            "for example '2026-11-23' or '2026-11-23T19:30:00'.")
    if gd < floor_ts:
        return GameDate(used=floor_ts, requested=gd, supplied=True, clamped=True)
    return GameDate(used=gd, requested=gd, supplied=True, clamped=False)


def _season_start_for(ts):
    """The NBA season a FUTURE tipoff belongs to, as the `season_start` year.

    READ THE NEXT TWO PARAGRAPHS BEFORE REUSING THIS. `docs/ARCHITECTURE_PLAN.md`
    line 55 says, correctly, never to derive a season from a date: the season
    lives in digits 1 and 2 of the gameId, `gameDate.dt.year` is right for only
    37.3 percent of games, and a month cutover breaks on the COVID bubble. That
    rule governs every stored game, and this function must never be used on one.
    It exists for the one case the rule cannot cover: a tipoff that has not been
    played, has no gameId, and is not in any schedule table this project holds.

    What it is allowed to decide is correspondingly small. The only caller is
    _player_layer_staleness, which uses it to choose whether to add a WARNING.
    It never reaches a feature, a model input or a stored row.

    The spine's convention, measured on all 99,048 rows: season 2025 is the
    season whose first game was 2025-10-21, and `season_start` is the calendar
    year the October tipoffs fall in. An August cutover reproduces it exactly
    except on 360 team-game rows, all of them the 2019-20 season's bubble
    restart, which ran to 2020-10-11 and which this rule would call season 2020.

    That exception only ever makes this function say "a later season" when the
    truth is "the same season", which is the safe direction for its one job:
    erring this way over-discloses rather than under-discloses.
    """
    t = pd.Timestamp(ts)
    return int(t.year) if int(t.month) >= SEASON_CUTOVER_MONTH else int(t.year) - 1


def _schedule_assumed(team_dict, state):
    """True unless something upstream asserts the schedule was MEASURED.

    state_store.py is expected to grow an `assumed_schedule` flag plus a helper
    deriving rest from a real game date. Read it defensively from either the
    TeamState or the raw serving dict, because that change may not have merged.
    Until it does, the serving state hardcodes rest_c 2.0 and b2b 0 for every
    team, so the honest default is True: nothing measured tonight's rest, and
    the API must not present it as fact.
    """
    # state_store ships SCHEDULE_KNOWN_KEY ("schedule_known"), stated in the
    # positive: True means the rest values were MEASURED from a real tipoff
    # date. It is the authoritative signal, so it is read first and inverted.
    # The assumed_schedule / schedule_assumed names below are the negative
    # spelling and are kept as a fallback for any state built before that key
    # existed. A state carrying neither is treated as assumed, which is the
    # honest default: nothing measured tonight's rest.
    for src in (state, team_dict):
        known = None
        if isinstance(src, dict):
            if SCHEDULE_KNOWN_KEY in src:
                known = src[SCHEDULE_KNOWN_KEY]
        else:
            display = getattr(src, "display", None)
            if isinstance(display, dict) and SCHEDULE_KNOWN_KEY in display:
                known = display[SCHEDULE_KNOWN_KEY]
            if known is None:
                known = getattr(src, SCHEDULE_KNOWN_KEY, None)
        if known is not None:
            return not bool(known)

        flag = None
        if isinstance(src, dict):
            if "assumed_schedule" in src:
                flag = src["assumed_schedule"]
            elif "schedule_assumed" in src:
                flag = src["schedule_assumed"]
        else:
            flag = getattr(src, "assumed_schedule", None)
            if flag is None:
                flag = getattr(src, "schedule_assumed", None)
        if flag is not None:
            return bool(flag)
    return True


def _player_layer_staleness(name, st, game_date):
    """Why this side's player layer is stale for this tipoff, or None.

    Latent regression 32. See spec.STALE_PLAYER_LAYER_LIMITATION for the
    measurement; the detection is here because it needs the requested date.

    Two reachable shapes, and they are not the same one:

      * `vintage.carried_forward` is True. The league has already started a new
        season and this team has not played in it, so state_store built the
        whole state from its previous season and said so.
      * The snapshot predates the new season entirely, so every team's
        `basis_season` IS the snapshot's latest season and `carried_forward` is
        False for all of them, which is why the flag alone is not enough. What
        gives it away is the requested tipoff: a date in a later season than the
        basis season is a game whose training row would have carried the imputed
        prior for the whole player layer.

    Returns a sentence naming the team and the two seasons, or None.
    """
    vintage = (getattr(st, "display", None) or {}).get(VINTAGE_KEY)
    if not isinstance(vintage, dict):
        return None
    basis = vintage.get("basis_season")
    if basis is None:
        return None
    basis = int(basis)

    if bool(vintage.get("carried_forward")):
        return ("the player layer for " + name + " is carried forward from "
                "season " + str(basis) + ", because the team has not played in "
                "season " + str(vintage.get("league_latest_season")) + " yet")

    if game_date is not None:
        tip_season = _season_start_for(game_date)
        if tip_season > basis:
            return ("the player layer for " + name + " was built from season "
                    + str(basis) + ", and the requested tipoff falls in season "
                    + str(tip_season))
    return None


def _evidence_for(gid, home, away, schedule_assumed=False):
    """Per-group raw numbers. Every figure goes through _num, so a non-finite
    quantity becomes null rather than a bare NaN token, and rest is withheld
    entirely while the schedule is assumed rather than measured.

    `home_rest` and `away_rest` are the RAW calendar gaps, which is what the
    label means. The clipped values the model actually received are beside them
    under their own names, because they are a different quantity (defect F2a).
    """
    if gid == "rest_schedule" and schedule_assumed:
        return {"assumed": True, "home_rest": None, "away_rest": None,
                "home_b2b": None, "away_b2b": None,
                "home_rest_model_input": _num(home.rest_c),
                "away_rest_model_input": _num(away.rest_c),
                "note": ("rest and back-to-backs are assumed neutral for both "
                         "sides and are not shown; the figures beside this note "
                         "are the neutral placeholders the model received, not "
                         "measurements")}
    table = {
        "team_strength": {"home": _num(home.elo, 1), "away": _num(away.elo, 1),
                          "unit": "Elo"},
        "player_talent": {"home": _num(home.talent, 2), "away": _num(away.talent, 2),
                          "unit": "minutes-weighted Game Score per 36"},
        "availability": {"home": _num(home.avail_share, 3),
                         "away": _num(away.avail_share, 3),
                         "unit": "share of projected minutes available"},
        "rotation_shape": {"home_n_rot": _num(home.n_rot), "away_n_rot": _num(away.n_rot),
                           "home_hhi": _num(home.hhi, 3), "away_hhi": _num(away.hhi, 3)},
        "rest_schedule": {"assumed": False,
                          "home_rest": _num(_raw_rest_days(home)),
                          "away_rest": _num(_raw_rest_days(away)),
                          "home_rest_model_input": _num(home.rest_c),
                          "away_rest_model_input": _num(away.rest_c),
                          "home_b2b": bool(home.b2b), "away_b2b": bool(away.b2b),
                          "unit": "whole calendar days since the last played game"},
        "team_form": {"home": _num(home.std_net, 2), "away": _num(away.std_net, 2),
                      "unit": "net rating, season to date"},
    }
    return table.get(gid, {})


def _raw_rest_days(st):
    """The RAW calendar gap since this team's last played game, or None.

    state_store.derive_rest() computes both quantities and TeamState carries
    both: the clipped model input on `.rest_c`, and the raw gap in
    `.display["rest_days"]`. The clipped one used to be served under the name
    `rest_days` (defect F2a), which turned a 347-day layoff into "Days of rest:
    6" under a `schedule.source` of "measured". The raw gap is what that label
    means, so it is what this returns.
    """
    display = getattr(st, "display", None) or {}
    return display.get("rest_days")


def _rest_clipped(st):
    """True when the model input is NOT the raw gap, so the two must not be
    conflated. 664 training rows are clipped this way, so it is ordinary
    behaviour the model was fitted with; it is disclosed, not refused."""
    raw = _num(_raw_rest_days(st))
    model_input = _num(st.rest_c)
    return raw is not None and model_input is not None and raw != model_input


def _side_block(code, tid, name, raw, st, schedule_assumed):
    return {
        "code": code, "team_id": tid, "full_name": name,
        "record": raw.get("record"),
        "elo": _num(st.elo, 1),
        # While the schedule is assumed, rest is NOT a fact about this team, so
        # it is withheld rather than printed as one.
        "rest_days": None if schedule_assumed else _num(_raw_rest_days(st)),
        # The clipped feature value, under a name nobody can mistake for a day
        # count. Always present, because it is always a fact about the
        # computation: when rest is assumed this is the neutral placeholder the
        # model received, and `rest_assumed` is what says so.
        "rest_c_model_input": _num(st.rest_c),
        "rest_clipped": False if schedule_assumed else bool(_rest_clipped(st)),
        "is_back_to_back": None if schedule_assumed else bool(st.b2b),
        "rest_assumed": bool(schedule_assumed),
        "rest_assumed_reason": (getattr(st, "display", None) or {}).get(
            "schedule_reason") if schedule_assumed else None,
        "last_game_date": raw.get("last_game_date"),
        # The provenance block state_store already builds. Rendering it is how a
        # reader finds out that a player layer was carried across a season.
        "vintage": (getattr(st, "display", None) or {}).get(VINTAGE_KEY),
    }


def _predict_payload(b, data):
    """The entire single-matchup serving path, as a payload dict.

    Lifted out of the /api/predict view unchanged so that the batch route runs
    the SAME code rather than a second copy of it: the same validation, the
    same 404 on an unknown code, the same 422 on a degenerate roster, the same
    out-of-support labelling and the same fail-closed reconciliation check. A
    batch route built by duplicating this would be a second serving path that
    drifts, which is the defect class this programme exists to remove.

    Every refusal leaves here as an ApiError. Nothing in here touches `request`
    or returns a Flask response, so it is callable once per item in a loop.
    """
    hc = _team_code(data.get("homeTeam"))
    ac = _team_code(data.get("awayTeam"))
    if not hc or not ac:
        raise ApiError("BadRequest", "homeTeam and awayTeam are required", 400)
    if hc == ac:
        raise ApiError("BadRequest", "a team cannot play itself", 400)

    h_id = _resolve(b, hc)
    a_id = _resolve(b, ac)
    if h_id is None:
        raise ApiError("UnknownTeam", "unknown team code: " + hc, 404)
    if a_id is None:
        raise ApiError("UnknownTeam", "unknown team code: " + ac, 404)

    # Validate the body BEFORE it reaches pandas or state_from_dict: a garbage
    # gameDate, a non-dict overrides, a scalar in place of a list or a
    # non-integer player id all used to raise outside any handler and return
    # Flask's HTML 500 page.
    try:
        ov = _as_object(data.get("overrides"), "overrides")
        out_home = _out_list(ov, "homeUnavailable")
        out_away = _out_list(ov, "awayUnavailable")
    except RequestInvalid as e:
        raise ApiError("BadRequest", e.message, 400)

    # An override this build cannot act on must not leave silently. Both of
    # these used to return 200 with the baseline probability and no field a
    # caller could check, so a hand-edited or shared what-if link showed a
    # prediction that did not contain the override it was built to carry.
    unknown_override_keys = sorted(k for k in ov if k not in KNOWN_OVERRIDE_KEYS)

    ht = b.teams[h_id]
    at = b.teams[a_id]
    hn = ht["team_city"] + " " + ht["team_name"]
    an = at["team_city"] + " " + at["team_name"]

    applied_home, unmatched_home = _split_on_roster(out_home, ht)
    applied_away, unmatched_away = _split_on_roster(out_away, at)

    try:
        h0 = state_from_dict(ht, forced_out=out_home)
        a0 = state_from_dict(at, forced_out=out_away)
        as_of = max(pd.Timestamp(h0.as_of), pd.Timestamp(a0.as_of))
        when = _game_date(data.get("gameDate"), as_of)
        gd = when.used
        # Only a tipoff date the CALLER supplied licenses deriving real rest,
        # and only one the snapshot can reach. When gameDate is absent, gd falls
        # back to the snapshot date, and deriving from that would re-invent the
        # number rather than measure it. When it was CLAMPED, gd is a date the
        # caller did not ask about, and deriving from it manufactured the
        # both-sides back-to-back of defect F2b. Either way the state keeps its
        # assumed block and says so.
        supplied_date = gd if (when.supplied and not when.clamped) else None
        home = state_from_dict(ht, as_of=gd, forced_out=out_home, game_date=supplied_date)
        away = state_from_dict(at, as_of=gd, forced_out=out_away, game_date=supplied_date)
    except RequestInvalid as e:
        raise ApiError("BadRequest", e.message, 400)
    except (TypeError, ValueError, KeyError, AttributeError) as e:
        # Everything the client controls was validated above, so a failure here
        # is a state problem, not a bad request. Typed 422 rather than Flask's
        # HTML 500 page, which the front end reports as a dead backend.
        raise ApiError("StateUnavailable", "the team state could not be assembled: "
                                           + str(e), 422)

    # Fail loudly on the degenerate roster instead of serving a confident
    # probability built from all-zero differentials plus bare NaN tokens.
    for team_name, st in ((hn, home), (an, away)):
        problem = _rotation_problem(team_name, st)
        if problem is not None:
            raise ApiError("RosterUnavailable", problem, 422)

    try:
        ctx = MatchupContext(game_date=gd, home=home, away=away, game_class="2")
        x = build_matchup_vector(ctx, b.spec)
    except FeatureUnavailable as e:
        raise ApiError("FeatureUnavailable", str(e), 422)

    p_raw = float(b.model.predict_proba(x.reshape(1, -1))[0, 1])
    p = p_raw
    if b.platt is not None:
        c = float(np.clip(p_raw, 1e-6, 1 - 1e-6))
        z = float(np.log(c / (1 - c)))
        p = float(b.platt.predict_proba(np.array([[z]]))[0, 1])
    if not math.isfinite(p):
        raise ApiError("PredictionUnavailable",
                       "the model returned a non-finite probability for this matchup",
                       500)

    per, base_lo, total_lo = contributions(x, b.spec, b.meta, b.platt)
    groups = grouped(per, b.spec)

    # FAIL CLOSED on the explanation identity. See _reconciliation_residual()
    # for the argument; in one line: the contributions are computed from
    # metadata.json and the probability is computed from model.pkl, so a
    # mismatch does not mean "the explanation is broken but the number is
    # fine", it means the deployed model and its own declared parameters are
    # not the same object, and NEITHER output can be trusted. This path is
    # unreachable from any request body: only a corrupt or tampered artifact
    # gets here, which is exactly the case where nothing should be shown.
    residual = _reconciliation_residual(total_lo, p)
    if not verify_reconciliation(total_lo, p, tol=RECONCILIATION_TOLERANCE):
        sys.stderr.write(
            "MODEL INTEGRITY: the explanation does not reconcile with the "
            "served probability. build_id=" + str(b.build_id)
            + " total_logodds=" + repr(total_lo)
            + " sigmoid(total)=" + repr(sigmoid(total_lo))
            + " p_served=" + repr(p)
            + " residual=" + repr(residual)
            + " tolerance=" + repr(RECONCILIATION_TOLERANCE) + "\n")
        sys.stderr.flush()
        raise ApiError(
            "ModelIntegrity",
            "the model and its own metadata disagree: the per-factor "
            "contributions sum to a probability "
            + str(_num(residual, 6)) + " away from the one the model returned, "
            "and the tolerance is " + str(RECONCILIATION_TOLERANCE)
            + ". Refusing to serve a number whose explanation is wrong. The "
              "bundle is corrupt or was edited; rebuild it.",
            503)

    # How far this matchup sits outside the range the model was fitted on. The
    # answer is kept either way; what it is ALLOWED TO CLAIM changes.
    ext = _extrapolation(x, b.spec, b.meta)
    extrapolated = bool(ext["is_extrapolated"])

    schedule_assumed = (_schedule_assumed(ht, home) or _schedule_assumed(at, away))

    # --- the schedule -----------------------------------------------------
    # GATED OFF by default. See features/schedule_store.py, THE GATE: a loaded
    # schedule must not yet change what a reader sees, because the team state
    # is still the 2025-12-07 snapshot and narrating tonight's real fixture off
    # a year-old photograph is a worse honesty position than today's uniform,
    # disclosed staleness. With the gate shut every name below stays None,
    # resolve_rest_source returns exactly the two values this payload carried
    # before this module existed, and the response is unchanged byte for byte.
    sched_game_id = None
    sched_prev = {"home": None, "away": None}
    if schedule_store.serving_enabled():
        store, _unavailable = schedule_store.try_load()
        if store is not None:
            found = store.lookup(h_id, a_id, gd)
            sched_game_id = None if found is None else found["game_id"]
            for side, tid in (("home", h_id), ("away", a_id)):
                prev = store.previous_game(tid, gd)
                sched_prev[side] = None if prev is None else prev["game_date"]

    # One label for two sides, and the weaker claim wins: see combine_sources.
    rest_source = schedule_store.combine_sources(
        schedule_store.resolve_rest_source(
            schedule_assumed, sched_prev["home"], ht.get("last_game_date")),
        schedule_store.resolve_rest_source(
            schedule_assumed, sched_prev["away"], at.get("last_game_date")))

    # --- warnings ---------------------------------------------------------
    # One array, always present, for every way this answer is not the answer to
    # the question literally asked. It was the absence of this key that made
    # defect F2b silent: the body said 200 and nothing in it mentioned that the
    # date had moved. A client can render it without knowing what is in it.
    warnings = []
    for k in unknown_override_keys:
        warnings.append({
            "code": "override_key_unknown",
            "message": ("the overrides object carries a key this build does not "
                        "read, " + str(k) + ", so it was ignored and the "
                        "probability shown does not contain it. The keys this "
                        "build reads are "
                        + " and ".join(KNOWN_OVERRIDE_KEYS) + "."),
            "key": str(k),
            "known_keys": list(KNOWN_OVERRIDE_KEYS),
        })
    for side, key, name, miss in (("home", "homeUnavailable", hn, unmatched_home),
                                  ("away", "awayUnavailable", an, unmatched_away)):
        if not miss:
            continue
        warnings.append({
            "code": "override_player_not_on_roster",
            "message": (key + " asked to sit "
                        + ", ".join(str(i) for i in miss)
                        + ", which no player on the " + name + " roster in this "
                        "snapshot matches, so nobody was sat for it and the "
                        "probability shown is the one without that change."),
            "side": side,
            "key": key,
            "player_ids": list(miss),
        })
    if when.clamped:
        warnings.append({
            "code": "game_date_clamped",
            "message": ("the requested tipoff " + str(when.requested)
                        + " is earlier than the team state this build can serve, "
                        "which is as of " + str(gd) + ". There is no earlier "
                        "state to answer from, so the prediction was computed at "
                        + str(gd) + " instead, and rest and back-to-backs are "
                        "reported as NOT measured rather than derived from a "
                        "date you did not ask about."),
            "requested": str(when.requested),
            "used": str(gd),
        })
    for side, name, st in (("home", hn, home), ("away", an, away)):
        if schedule_assumed or not _rest_clipped(st):
            continue
        warnings.append({
            "code": "rest_gap_clipped",
            "message": (name + " last played " + str(_num(_raw_rest_days(st)))
                        + " calendar days before this tipoff. The model input is "
                        "capped at " + str(config.REST_CLIP_HI) + " days, which "
                        "is what training does too, so the model cannot tell "
                        "this apart from " + str(config.REST_CLIP_HI)
                        + " days of rest."),
            "side": side,
            "rest_days": _num(_raw_rest_days(st)),
            "rest_c_model_input": _num(st.rest_c),
        })
    stale_reasons = []
    for side, name, st in (("home", hn, home), ("away", an, away)):
        why = _player_layer_staleness(name, st, when.requested)
        if why is None:
            continue
        stale_reasons.append(why)
        warnings.append({"code": "player_layer_carried_forward",
                         "message": why, "side": side})
    player_layer_stale = bool(stale_reasons)

    # pm_weighted belongs here because the player_talent BAR sums D_talent and
    # D_pm. Without it the sentence could only describe production, and named
    # the opposite team from its own bar whenever plus-minus was the larger half.
    hs = {"elo": home.elo, "talent": home.talent, "pm_weighted": home.pm_weighted,
          "avail_share": home.avail_share,
          "n_rot": home.n_rot, "hhi": home.hhi, "rest_c": home.rest_c,
          # The sentence says "Days of rest", so it gets the RAW gap. rest_c is
          # the clipped model input and stays available under its own name.
          "rest_days": _raw_rest_days(home),
          "b2b": home.b2b, "std_net": home.std_net,
          "schedule_assumed": schedule_assumed,
          "schedule_reason": (home.display or {}).get("schedule_reason")}
    as_ = {"elo": away.elo, "talent": away.talent, "pm_weighted": away.pm_weighted,
           "avail_share": away.avail_share,
           "n_rot": away.n_rot, "hhi": away.hhi, "rest_c": away.rest_c,
           "rest_days": _raw_rest_days(away),
           "b2b": away.b2b, "std_net": away.std_net,
           "schedule_assumed": schedule_assumed,
           "schedule_reason": (away.display or {}).get("schedule_reason")}
    for g in groups:
        g["sentence"] = sentence_for(g["id"], hs, as_, hn, an, per)
        g["evidence"] = _evidence_for(g["id"], home, away, schedule_assumed)
        g["assumed"] = bool(schedule_assumed and g["id"] == "rest_schedule")

    hold = b.metrics.get("holdout", {})
    # No fallback. `api/bundle.py` refuses a bundle whose holdout block does
    # not carry `always_home`, so by the time a request reaches here the value
    # is either a real measurement or the process never started. The literal
    # 0.55 that used to sit here was printed to users as the
    # "always-pick-home holdout rate" with every other holdout figure null
    # beside it, which is a fabricated measurement rather than a default.
    fold_base = _num(hold.get("always_home"))
    favored = hn if p >= 0.5 else an

    strength = _pick_strength(p, hn, an)
    baseline = _baseline_distance(p, fold_base)

    # The tier is a statement about the INPUTS once they leave the fitted
    # range, so it supersedes the probability-derived adjective rather than
    # joining it. pick_strength itself is left exactly as computed, because it
    # must never contradict the number printed beside it (F6); it carries the
    # flag instead, so a client can grey the chip without reinterpreting it.
    strength["extrapolated"] = extrapolated
    # A stale player layer is the same kind of statement, one notch weaker, so
    # it supersedes the adjective too and yields to "extrapolated" when both
    # apply. Latent regression 32: the calibrator was fitted on rows whose
    # opening-night player layer was the imputed prior, so it does not cover a
    # matchup served with a real carried-forward one either.
    strength["player_layer_stale"] = player_layer_stale
    if extrapolated:
        confidence_tier = CONFIDENCE_TIER_EXTRAPOLATED
    elif player_layer_stale:
        confidence_tier = CONFIDENCE_TIER_STALE_PLAYER_LAYER
    else:
        confidence_tier = strength["tier"]
    is_calibrated = bool(b.platt is not None and not extrapolated
                         and not player_layer_stale)
    # Derived from the bundle, never asserted: see _calibration_block. The
    # season and the fitted game count come out of metadata.json, so a bundle
    # calibrated on seven weeks of an in-progress season cannot describe itself
    # as the prior-season construction the published figures were measured on.
    cal_block = _calibration_block(b)
    cal_where = ("season " + str(cal_block["season"])
                 if cal_block["season"] is not None else "the latest season")
    if extrapolated:
        calibration_note = (
            "A Platt calibrator fitted on " + cal_where + " was applied, but "
            "it has no support at these inputs, so this probability is NOT "
            "calibrated. See the extrapolation block.")
    elif player_layer_stale and b.platt is not None:
        calibration_note = (
            "A Platt calibrator fitted on the prior season was applied, but it "
            "was fitted on rows whose first-game-of-season player layer was the "
            "model's imputed prior, and this answer is served with a real "
            "player layer carried from an earlier season, so the probability is "
            "NOT calibrated for this matchup. See the warnings array.")
    elif b.platt is not None:
        calibration_note = ("Platt scaled on " + cal_where + ", with every "
                            "input inside the range that calibration was "
                            "measured on.")
    else:
        calibration_note = ("No calibrator is bundled, so this is the raw model "
                            "probability.")

    players = []
    roster_totals = {}
    for side, st, tid in (("home", home, h_id), ("away", away, a_id)):
        players.extend(_player_rows(side, st, tid, roster_totals))

    limitations = [
        "No injury or inactive feed exists in this dataset. Availability is "
        "PROJECTED from each player's participation in his team's last 5 games.",
        "No stint or lineup data exists, so true on/off chemistry is not "
        "computable. Rotation continuity was measured and found to add nothing "
        "beyond availability, so it is not in the model.",
        "The model sees nothing from today: no trades, no rest decisions, no "
        "late scratches.",
        # The limitations list never mentioned the refit, so nothing in the
        # served payload repaired the honesty panel's claim that the figures
        # came from games the model never saw. The weights answering this
        # request were fitted on those games.
        HOLDOUT_IN_SAMPLE_LIMITATION,
        REGULAR_SEASON_ONLY_LIMITATION,
        "Team state is as of " + str(b.meta["state_as_of"]) + ".",
    ]
    cal_limitation = _calibration_limitation(cal_block)
    if cal_limitation:
        limitations.append(cal_limitation)
    if schedule_assumed:
        limitations.append(
            "Days of rest and back-to-backs were NOT measured for this game, so "
            "they are ASSUMED neutral and equal for both teams. The rest and "
            "schedule factor is telling you nothing about this specific game. "
            + "; ".join(r for r in (
                (home.display or {}).get("schedule_reason"),
                (away.display or {}).get("schedule_reason")) if r) + ".")
    if player_layer_stale:
        limitations.insert(0, STALE_PLAYER_LAYER_LIMITATION + " "
                           + "; ".join(stale_reasons) + ".")
    if extrapolated:
        # Plain language, first in the list, because it qualifies the headline
        # number rather than a side panel.
        limitations.insert(0, ext["note"])

    return {
        "meta": {
            "build_id": b.build_id, "model": b.meta["model"],
            "state_as_of": b.meta["state_as_of"],
            "train_window": b.meta["train_window"],
            "holdout": {k: hold.get(k) for k in HOLDOUT_FIELDS},
            # Displayed precision is part of the claim, so the interval that
            # decides it travels with the figure. `method` says which of the
            # two measures it is, and is null-safe: an older bundle carrying
            # neither reports "none" rather than a fabricated width.
            "holdout_uncertainty": _holdout_uncertainty(b),
            # Pooled 0.0120 against a per-season range of 0.0201 to 0.0494 on
            # the current bundle. The block was already in metrics.json and
            # nothing read it. Compact here, because the panel renders the
            # range and the pooled figure and the four rows themselves would
            # add about a kilobyte to the largest response the API sends. The
            # rows are on GET /api/model, which is fetched once.
            "holdout_per_season": uncertainty.per_season_spread(b.metrics,
                                                                compact=True),
            "baseline_always_home": _num(fold_base),
            "feature_count": len(b.spec.names),
            "regular_season_only": True,
            # What the RUNNING PROCESS knows about itself (round 2, section 8B).
            # The loader computed all of these at startup and printed two of
            # them to a console nobody keeps, and no route carried any of them.
            # The prediction payload is where they are needed, because it is
            # the only response a user's client actually fetches.
            "state_age_days": _num(state_age_days(b), 1),
            "bundle_format": getattr(b, "bundle_format_used", None),
            "format_warnings": list(getattr(b, "format_warnings", ()) or ()),
            "data_warnings": list(getattr(b, "data_warnings", ()) or ()),
            "data_provenance": getattr(b, "data_provenance", None),
        },
        "matchup": {
            "home": _side_block(hc, h_id, hn, ht, home, schedule_assumed),
            "away": _side_block(ac, a_id, an, at, away, schedule_assumed),
            "game_date": str(gd),
            "game_date_supplied": bool(when.supplied),
            # Both dates, always, so a clamp cannot be silent. Equal unless the
            # request was earlier than the state (defect F2b).
            "game_date_requested": None if when.requested is None else str(when.requested),
            "game_date_clamped": bool(when.clamped),
        },
        "schedule": {
            "assumed": bool(schedule_assumed),
            # NOT "measured". Nothing here observed tonight's schedule: the gap
            # is arithmetic between the requested tipoff and the last game the
            # snapshot happens to hold, which is a derivation from a stale
            # photograph, and calling it a measurement is the claim defect F2a
            # was about.
            "source": rest_source,
            # The real fixture id, when a schedule was consulted AND it held
            # this exact matchup on this date. Null otherwise, which is every
            # request while the gate is shut. The ledger copies this rather
            # than looking it up again, so the record and the answer cannot
            # disagree about which game was served.
            "game_id": sched_game_id,
            "rest_days_unit": "whole calendar days since the last played game",
            "rest_c_clip": [config.REST_CLIP_LO, config.REST_CLIP_HI],
            "note": ("Rest and back-to-backs were not measured for this game, "
                     "so they are assumed neutral and equal for both teams."
                     if schedule_assumed else
                     "Rest and back-to-backs are derived by subtracting each "
                     "team's last played game in this snapshot from the "
                     "requested tipoff. rest_days is that raw calendar gap; "
                     "rest_c_model_input is the same gap clipped into the band "
                     "the model was fitted on."),
        },
        # Always present, empty when there is nothing to say, so a client can
        # render it unconditionally and a contract test can require it.
        "warnings": warnings,
        # What the overrides in the request actually did. `fully_applied` is the
        # one field a caller needs: false means the probability beside it does
        # NOT contain everything that was asked for. Always present, so a
        # shared link can be checked rather than trusted.
        "overrides": {
            "fully_applied": not (unknown_override_keys or unmatched_home
                                  or unmatched_away),
            "applied": {"homeUnavailable": list(applied_home),
                        "awayUnavailable": list(applied_away)},
            "ignored": {
                "unknown_keys": list(unknown_override_keys),
                "unmatched_player_ids": {"homeUnavailable": list(unmatched_home),
                                         "awayUnavailable": list(unmatched_away)},
            },
            "known_keys": list(KNOWN_OVERRIDE_KEYS),
            "note": ("An ignored override leaves the probability at the value it "
                     "would have had without it. Check fully_applied before "
                     "presenting this number as the answer to a what-if."),
        },
        "player_layer": {
            "stale_across_season_boundary": player_layer_stale,
            "reasons": stale_reasons,
            "note": (STALE_PLAYER_LAYER_LIMITATION if player_layer_stale else
                     "Both teams' player layers come from the season the "
                     "requested tipoff falls in."),
        },
        "probability": {
            "home": _num(p, 4), "away": _num(1 - p, 4),
            # The model's own output for the home side, BEFORE the Platt step.
            # Equal to `home` when no calibrator is bundled. It is served
            # because the served-prediction ledger records both halves of the
            # number and has to read them off this payload: logging lives at
            # the route boundary, which sees the payload and not the locals in
            # here. Six decimals, because the Platt move is often in the third.
            "home_raw": _num(p_raw, 6),
            # FALSE when the inputs left the fitted range, even though a
            # calibrator was applied: the claim "calibrated" is about whether
            # the calibration covers THIS input, not about which code ran.
            "calibrated": is_calibrated,
            # Derived from metadata.json rather than hardcoded: the shipped
            # calibrator is not the prior-season one every measured fold used.
            "calibration_method": cal_block["method"],
            "calibration": cal_block,
            "calibration_note": calibration_note,
            "extrapolated": extrapolated,
            "favored_side": strength["side"],
            "favored_team": strength["team"],
            "favored_probability": strength["favored_probability"],
            # The adjective, from the favoured side's probability only.
            "pick_strength": strength,
            # Gated on distance from 0.5, never on distance from the base rate,
            # and measured on the probability as the reader sees it (a whole
            # percentage) for the same reason _pick_strength rounds first: two
            # figures that print the same number must not get different words.
            "is_toss_up": _is_toss_up(p),
            "toss_up_half_width": TOSS_UP_HALF_WIDTH,
            # The genuinely useful quantity: a number, with no adjective.
            "baseline_distance": baseline,
            "edge_over_baseline": (None if fold_base is None
                                   else _num(abs(p - fold_base), 4)),
            # The single tier a client renders. Equal to pick_strength.tier
            # except when the inputs are out of support, where it is
            # "extrapolated" and the answer must not be presented as calibrated.
            "confidence_tier": confidence_tier,
            "frequency_phrase": uncertainty_phrase(p, hn, an),
        },
        "extrapolation": ext,
        "explanation": {
            "method": "exact_logistic_contributions",
            "units": "log_odds",
            "base_value_logodds": _num(base_lo, 4),
            "total_logodds": _num(total_lo, 4),
            # Always true, now BY CONSTRUCTION: a false value cannot be
            # returned, because the route above refuses the request instead.
            # The field stays so the existing client check keeps working (and
            # keeps being a tripwire if this ever regresses), joined by the
            # measured residual so the claim is checkable rather than asserted.
            "reconciles": True,
            "reconciliation_residual": _num(residual, 12),
            "reconciliation_tolerance": RECONCILIATION_TOLERANCE,
            "reconciliation_policy": ("the route fails closed with a typed "
                                      "ModelIntegrity error rather than "
                                      "serving a probability whose factor "
                                      "breakdown does not sum to it"),
            "prob_delta_note": ("group values sum exactly in log-odds; probability "
                                "deltas do NOT sum through the logistic link"),
            "groups": groups,
            "counter_case": counter_case(groups, hn, an, favored),
        },
        "players": players,
        "rotation": {
            "home": {"n_rotation": _num(home.n_rot), "minutes_hhi": _num(home.hhi, 3),
                     "talent": _num(home.talent, 2),
                     "availability_share": _num(home.avail_share, 3),
                     "table": roster_totals.get("home")},
            "away": {"n_rotation": _num(away.n_rot), "minutes_hhi": _num(away.hhi, 3),
                     "talent": _num(away.talent, 2),
                     "availability_share": _num(away.avail_share, 3),
                     "table": roster_totals.get("away")},
        },
        "limitations": limitations,
    }


def _reconciliation_residual(total_lo, p_served):
    """abs(sigmoid(sum of contributions) - the probability actually served).

    THE DECISION (task 2), stated here because it is the kind of choice a
    future reader will want argued rather than asserted: a reconciliation
    failure FAILS CLOSED with a typed 503, it does not return the probability
    with the explanation suppressed.

    Why. The two quantities come from two independent copies of the model. The
    probability comes from the pickled sklearn pipeline; the contributions come
    from `coefficients`, `intercept`, `scaler_mean` and `scaler_scale` in
    metadata.json, plus the Platt slope. The identity is exact arithmetic for a
    standardised linear model, so it cannot fail because of rounding at 1e-6,
    and it cannot fail because of anything in the request body: there is no
    input a caller can send that breaks it. It fails only when the two copies
    are not the same model, which means a corrupt, half-written or edited
    bundle.

    In that state, "suppress the explanation and flag it" assumes the pickle is
    the trustworthy one and the metadata is the broken one. Nothing establishes
    that. The pickle is equally likely to be the stale half, in which case the
    probability is the wrong number and the suppressed explanation was the
    honest one. Returning the probability would publish a figure of unknown
    provenance from a product whose entire claim is that the number and its
    reasons are the same arithmetic.

    It is also the consistent choice. bundle.py already refuses to START on a
    feature-count or feature-name mismatch between the model and the spec. This
    is the same class of defect, caught numerically instead of structurally, so
    it gets the same answer rather than a softer one. 503 rather than 500
    because it is a deployment condition that a rebuilt bundle fixes, which is
    how ModelNotLoaded is already reported, and /api/health runs the identical
    check on its probe matchup, so a monitor sees it before a user does.

    The cost is accepted explicitly: an artifact this broken serves nothing
    rather than something. That is the correct trade for a tool whose output is
    a claim about a real game.
    """
    try:
        return abs(sigmoid(float(total_lo)) - float(p_served))
    except (TypeError, ValueError, OverflowError):
        return float("inf")
