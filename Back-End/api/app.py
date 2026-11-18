"""NBA Game Predictor API.

Rewritten. The previous implementation re-read a 45.7MB CSV on every request and
built its feature vector entirely from one arbitrary past game of the HOME team,
so the away team had no effect on the output whatsoever (verified: five
different opponents produced byte-identical probabilities). Both problems are
structural here:

  * the artifact bundle is loaded ONCE at startup; requests touch no file
  * features come from build_matchup_vector(ctx, spec), the same pure function
    used to build every training row, fed from two SEPARATE team states

Run:  python api/app.py                                  (dev)
      waitress-serve --port=5000 api.app:app             (production; gunicorn
                                                          needs fcntl and does
                                                          not run on Windows)
"""
from __future__ import annotations

import math
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
from flask import Flask, jsonify, request
from flask_cors import CORS

from nba import config
from nba.api.bundle import BundleError, StateBundle, load_current
from nba.api.teams import CODE_TO_NAME
from nba.explain.contributions import contributions, grouped, verify_reconciliation
from nba.explain.narrative import counter_case, sentence_for, uncertainty_phrase
from nba.features.assemble import FeatureUnavailable, build_matchup_vector
from nba.features.spec import REGULAR_SEASON_ONLY_LIMITATION
from nba.features.state import MatchupContext
from nba.features.state_store import SCHEDULE_KNOWN_KEY, state_from_dict

app = Flask(__name__)
CORS(app)

# RFC 8259 has no NaN, Infinity or -Infinity literal, so a bare NaN token in a
# response body is unparseable by every browser JSON parser while still arriving
# as HTTP 200: the front end then reports a dead backend against a healthy one.
# Two layers stop that. _coerce_json() below replaces every non-finite number
# with null and names the field it nulled, and allow_nan=False makes anything
# that escapes that helper raise at serialisation time, which Flask turns into a
# loud 500 rather than a silently broken 200.
app.json.allow_nan = False

#: A roster cannot plausibly exceed this, so a longer list is a client defect.
MAX_UNAVAILABLE_PER_SIDE = 40

#: Fields on TeamState that must be finite for a prediction to mean anything.
ROSTER_NUMERIC_FIELDS = ("talent", "pm_weighted", "avail_share", "n_rot", "hhi")

BUNDLE = None


class RequestInvalid(ValueError):
    """A client-side defect in the request body. Becomes a typed 400."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


def get_bundle():
    global BUNDLE
    if BUNDLE is None:
        BUNDLE = load_current()
    return BUNDLE


def _num(x, nd=None):
    """Scalar -> JSON-safe number, or None when the value is not finite.

    Null-with-a-flag was chosen over a 500 for an individual display number: the
    rest of the response is still correct and useful, null is parseable by the
    browser, and the `data_quality` block names every field that was nulled, so
    the UI can print "not available" instead of a confident figure it does not
    have. The loud failure is kept as the backstop: app.json.allow_nan is False,
    so any non-finite value that bypasses this helper raises during
    serialisation and becomes a 500 instead of an invalid 200.
    """
    if x is None:
        return None
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(v):
        return None
    return round(v, nd) if nd is not None else v


def _coerce_json(obj, path="", nulled=None):
    """Deep copy of `obj` with every non-finite number replaced by None.

    Returns (clean, nulled_field_paths). numpy scalars are normalised too:
    np.float64("nan") is a float subclass, so json.dumps would write it as a
    bare NaN exactly like a builtin float.
    """
    if nulled is None:
        nulled = []
    if isinstance(obj, dict):
        clean = {}
        for k, v in obj.items():
            child = f"{path}.{k}" if path else str(k)
            clean[k] = _coerce_json(v, child, nulled)[0]
        return clean, nulled
    if isinstance(obj, (list, tuple)):
        return ([_coerce_json(v, f"{path}[{i}]", nulled)[0]
                 for i, v in enumerate(obj)], nulled)
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj), nulled
    if isinstance(obj, (int, np.integer)):
        return int(obj), nulled
    if isinstance(obj, (float, np.floating)):
        v = float(obj)
        if not math.isfinite(v):
            nulled.append(path or "<root>")
            return None, nulled
        return v, nulled
    return obj, nulled


def _emit(payload, status=200, annotate=True):
    """The ONLY place a success body is serialised. Non-finite numbers die here."""
    clean, nulled = _coerce_json(payload)
    if annotate and isinstance(clean, dict):
        clean["data_quality"] = {
            "has_non_finite": bool(nulled),
            "non_finite_fields": sorted(set(nulled)),
            "policy": ("non-finite numbers are emitted as null and listed here, "
                       "never as an unparseable JSON literal"),
        }
    return jsonify(clean), status


def _err(code, message, status):
    return _emit({"error": {"code": code, "message": message,
                            "request_id": uuid.uuid4().hex[:12]}},
                 status, annotate=False)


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


def _pick_strength(p_home, hn, an):
    """Descriptor derived from the favoured side's probability, naming that side."""
    p_fav = max(float(p_home), 1.0 - float(p_home))
    side = "home" if p_home >= 0.5 else "away"
    team = hn if side == "home" else an
    tier, label = PICK_STRENGTH_BANDS[-1][1], PICK_STRENGTH_BANDS[-1][2]
    for hi, t, lab in PICK_STRENGTH_BANDS:
        if p_fav < hi:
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
    """Distance from the always-home base rate. A NUMBER, deliberately no adjective."""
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


def _game_date(raw, floor_ts):
    """Parsed tipoff, never earlier than the state it is built from."""
    if raw is None or raw == "":
        return floor_ts
    try:
        gd = pd.Timestamp(raw)
    except (TypeError, ValueError, OverflowError):
        raise RequestInvalid("gameDate is not a date: " + repr(raw))
    if gd is pd.NaT or pd.isna(gd):
        raise RequestInvalid("gameDate is not a date: " + repr(raw))
    return floor_ts if gd < floor_ts else gd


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


def _rotation_problem(team_name, st):
    """Human message if this side's projected rotation cannot carry a prediction.

    The degenerate path (enough players marked out that no weighted player is
    left) used to return HTTP 200 with a confident probability built from
    all-zero differentials, which assert the two rosters are IDENTICAL rather
    than unknown, plus six bare NaN tokens. It must fail loudly instead.
    """
    roster = getattr(st, "roster", None)
    players = tuple(getattr(roster, "players", ()) or ())
    if players:
        total_w = 0.0
        for p in players:
            w = _num(getattr(p, "weight", 0.0))
            total_w += w or 0.0
        if total_w <= 0.0:
            return (team_name + " has no available players left: every player in its "
                    "projected rotation is marked out")
        agg = {}
        try:
            agg = roster.aggregates(config.ROTATION_MIN_WEIGHT) or {}
        except Exception:                      # a future signature change must not 500
            agg = {}
        if agg.get("has_rotation") is False:
            return (team_name + " has no usable projected rotation after the players "
                    "you marked out")
    bad = [f for f in ROSTER_NUMERIC_FIELDS if _num(getattr(st, f, None)) is None]
    if bad:
        return (team_name + " has no usable projected rotation: " + ", ".join(bad)
                + " could not be computed from the available players")
    return None


@app.route("/api/health", methods=["GET"])
def health():
    try:
        b = get_bundle()
    except BundleError as e:
        return _err("ModelNotLoaded", str(e), 503)
    return _emit({"status": "healthy", "model_loaded": True,
                    "build_id": b.build_id, "teams": len(b.teams)})


@app.route("/api/model", methods=["GET"])
def model_info():
    try:
        b = get_bundle()
    except BundleError as e:
        return _err("ModelNotLoaded", str(e), 503)
    hold = b.metrics.get("holdout", {})
    elo = b.metrics.get("holdout_elo", {})
    return _emit({
        "build_id": b.build_id,
        "model": b.meta["model"],
        "features": b.meta["feature_names"],
        "coefficients": b.meta["coefficients"],
        "train_window": b.meta["train_window"],
        "state_as_of": b.meta["state_as_of"],
        "holdout": {k: hold.get(k) for k in
                    ("n", "log_loss", "brier", "brier_skill", "ece", "auc",
                     "accuracy", "always_home")},
        "baseline_raw_elo_logloss": elo.get("log_loss"),
        "reliability": hold.get("reliability", []),
        "notes": b.meta["notes"],
    })


@app.route("/api/teams", methods=["GET"])
def teams():
    try:
        b = get_bundle()
    except BundleError as e:
        return _err("ModelNotLoaded", str(e), 503)
    out = []
    for code, name in sorted(CODE_TO_NAME.items()):
        tid = b.resolve(name)
        if tid is None:
            continue
        t = b.teams[tid]
        talent = t["talent"]
        out.append({"code": code, "team_id": tid,
                    "full_name": t["team_city"] + " " + t["team_name"],
                    "record": t["record"], "elo": round(t["elo"], 1),
                    "talent": round(talent, 2) if talent == talent else None})
    out.sort(key=lambda d: -d["elo"])
    for i, t in enumerate(out, 1):
        t["elo_rank"] = i
    return _emit({"teams": out, "as_of": b.meta["state_as_of"]})


def _evidence_for(gid, home, away, schedule_assumed=False):
    """Per-group raw numbers. Every figure goes through _num, so a non-finite
    quantity becomes null rather than a bare NaN token, and rest is withheld
    entirely while the schedule is assumed rather than measured."""
    if gid == "rest_schedule" and schedule_assumed:
        return {"assumed": True, "home_rest": None, "away_rest": None,
                "home_b2b": None, "away_b2b": None,
                "note": ("no game schedule is loaded, so rest and back-to-backs "
                         "are assumed neutral for both sides and are not shown")}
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
                          "home_rest": _num(home.rest_c), "away_rest": _num(away.rest_c),
                          "home_b2b": bool(home.b2b), "away_b2b": bool(away.b2b)},
        "team_form": {"home": _num(home.std_net, 2), "away": _num(away.std_net, 2),
                      "unit": "net rating, season to date"},
    }
    return table.get(gid, {})


def _side_block(code, tid, name, raw, st, schedule_assumed):
    return {
        "code": code, "team_id": tid, "full_name": name,
        "record": raw.get("record"),
        "elo": _num(st.elo, 1),
        # While the schedule is assumed, rest is NOT a fact about this team, so
        # it is withheld rather than printed as one.
        "rest_days": None if schedule_assumed else _num(st.rest_c),
        "is_back_to_back": None if schedule_assumed else bool(st.b2b),
        "rest_assumed": bool(schedule_assumed),
        "last_game_date": raw.get("last_game_date"),
    }


@app.route("/api/predict", methods=["POST"])
def predict():
    try:
        b = get_bundle()
    except BundleError as e:
        return _err("ModelNotLoaded", str(e), 503)

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    if not isinstance(data, dict):
        return _err("BadRequest", "the request body must be a JSON object", 400)

    hc = _team_code(data.get("homeTeam"))
    ac = _team_code(data.get("awayTeam"))
    if not hc or not ac:
        return _err("BadRequest", "homeTeam and awayTeam are required", 400)
    if hc == ac:
        return _err("BadRequest", "a team cannot play itself", 400)

    h_id = _resolve(b, hc)
    a_id = _resolve(b, ac)
    if h_id is None:
        return _err("UnknownTeam", "unknown team code: " + hc, 404)
    if a_id is None:
        return _err("UnknownTeam", "unknown team code: " + ac, 404)

    # Validate the body BEFORE it reaches pandas or state_from_dict: a garbage
    # gameDate, a non-dict overrides, a scalar in place of a list or a
    # non-integer player id all used to raise outside any handler and return
    # Flask's HTML 500 page.
    try:
        ov = _as_object(data.get("overrides"), "overrides")
        out_home = _out_list(ov, "homeUnavailable")
        out_away = _out_list(ov, "awayUnavailable")
    except RequestInvalid as e:
        return _err("BadRequest", e.message, 400)

    ht = b.teams[h_id]
    at = b.teams[a_id]
    hn = ht["team_city"] + " " + ht["team_name"]
    an = at["team_city"] + " " + at["team_name"]

    try:
        h0 = state_from_dict(ht, forced_out=out_home)
        a0 = state_from_dict(at, forced_out=out_away)
        as_of = max(pd.Timestamp(h0.as_of), pd.Timestamp(a0.as_of))
        gd = _game_date(data.get("gameDate"), as_of)
        # Only a tipoff date the CALLER supplied licenses deriving real rest.
        # When gameDate is absent, gd falls back to the snapshot date, and
        # deriving from that would re-invent the number rather than measure it,
        # so the state keeps its assumed block and says so.
        supplied_date = gd if data.get("gameDate") else None
        home = state_from_dict(ht, as_of=gd, forced_out=out_home, game_date=supplied_date)
        away = state_from_dict(at, as_of=gd, forced_out=out_away, game_date=supplied_date)
    except RequestInvalid as e:
        return _err("BadRequest", e.message, 400)
    except (TypeError, ValueError, KeyError, AttributeError) as e:
        # Everything the client controls was validated above, so a failure here
        # is a state problem, not a bad request. Typed 422 rather than Flask's
        # HTML 500 page, which the front end reports as a dead backend.
        return _err("StateUnavailable", "the team state could not be assembled: "
                                        + str(e), 422)

    # Fail loudly on the degenerate roster instead of serving a confident
    # probability built from all-zero differentials plus bare NaN tokens.
    for team_name, st in ((hn, home), (an, away)):
        problem = _rotation_problem(team_name, st)
        if problem is not None:
            return _err("RosterUnavailable", problem, 422)

    try:
        ctx = MatchupContext(game_date=gd, home=home, away=away, game_class="2")
        x = build_matchup_vector(ctx, b.spec)
    except FeatureUnavailable as e:
        return _err("FeatureUnavailable", str(e), 422)

    p_raw = float(b.model.predict_proba(x.reshape(1, -1))[0, 1])
    p = p_raw
    if b.platt is not None:
        c = float(np.clip(p_raw, 1e-6, 1 - 1e-6))
        z = float(np.log(c / (1 - c)))
        p = float(b.platt.predict_proba(np.array([[z]]))[0, 1])
    if not math.isfinite(p):
        return _err("PredictionUnavailable",
                    "the model returned a non-finite probability for this matchup", 500)

    per, base_lo, total_lo = contributions(x, b.spec, b.meta, b.platt)
    groups = grouped(per, b.spec)

    schedule_assumed = (_schedule_assumed(ht, home) or _schedule_assumed(at, away))

    # pm_weighted belongs here because the player_talent BAR sums D_talent and
    # D_pm. Without it the sentence could only describe production, and named
    # the opposite team from its own bar whenever plus-minus was the larger half.
    hs = {"elo": home.elo, "talent": home.talent, "pm_weighted": home.pm_weighted,
          "avail_share": home.avail_share,
          "n_rot": home.n_rot, "hhi": home.hhi, "rest_c": home.rest_c,
          "b2b": home.b2b, "std_net": home.std_net,
          "schedule_assumed": schedule_assumed}
    as_ = {"elo": away.elo, "talent": away.talent, "pm_weighted": away.pm_weighted,
           "avail_share": away.avail_share,
           "n_rot": away.n_rot, "hhi": away.hhi, "rest_c": away.rest_c,
           "b2b": away.b2b, "std_net": away.std_net,
           "schedule_assumed": schedule_assumed}
    for g in groups:
        g["sentence"] = sentence_for(g["id"], hs, as_, hn, an, per)
        g["evidence"] = _evidence_for(g["id"], home, away, schedule_assumed)
        g["assumed"] = bool(schedule_assumed and g["id"] == "rest_schedule")

    hold = b.metrics.get("holdout", {})
    fold_base = hold.get("always_home", 0.55)
    if _num(fold_base) is None:
        fold_base = 0.55
    favored = hn if p >= 0.5 else an

    strength = _pick_strength(p, hn, an)
    baseline = _baseline_distance(p, fold_base)

    players = []
    for side, st, tid in (("home", home, h_id), ("away", away, a_id)):
        sw = sum(s.weight for s in st.roster.players) or 1.0
        for s in sorted(st.roster.players, key=lambda q: -q.weight)[:12]:
            share = s.weight / sw
            players.append({
                "person_id": s.person_id, "name": s.name, "side": side, "team_id": tid,
                "exp_minutes": _num(s.exp_min, 1), "minute_share": _num(share, 4),
                "participation_rate": _num(s.part, 3),
                "gs36": _num(s.gs36, 2), "pm36": _num(s.pm36, 2),
                "contribution": _num(share * s.gs36, 3),
                "status": "user_marked_out" if s.is_forced_out else "projected_in_rotation",
            })

    limitations = [
        "No injury or inactive feed exists in this dataset. Availability is "
        "PROJECTED from each player's participation in his team's last 5 games.",
        "No stint or lineup data exists, so true on/off chemistry is not "
        "computable. Rotation continuity was measured and found to add nothing "
        "beyond availability, so it is not in the model.",
        "The model sees nothing from today: no trades, no rest decisions, no "
        "late scratches.",
        REGULAR_SEASON_ONLY_LIMITATION,
        "Team state is as of " + str(b.meta["state_as_of"]) + ".",
    ]
    if schedule_assumed:
        limitations.append(
            "No game schedule is loaded, so days of rest and back-to-backs are "
            "ASSUMED neutral and equal for both teams. The rest and schedule "
            "factor is telling you nothing about this specific game.")

    return _emit({
        "meta": {
            "build_id": b.build_id, "model": b.meta["model"],
            "state_as_of": b.meta["state_as_of"],
            "train_window": b.meta["train_window"],
            "holdout": {k: hold.get(k) for k in
                        ("n", "log_loss", "brier", "ece", "auc", "accuracy",
                         "always_home")},
            "baseline_always_home": _num(fold_base),
            "feature_count": len(b.spec.names),
            "regular_season_only": True,
        },
        "matchup": {
            "home": _side_block(hc, h_id, hn, ht, home, schedule_assumed),
            "away": _side_block(ac, a_id, an, at, away, schedule_assumed),
            "game_date": str(gd),
            "game_date_supplied": bool(data.get("gameDate")),
        },
        "schedule": {
            "assumed": bool(schedule_assumed),
            "source": "assumed_neutral" if schedule_assumed else "measured",
            "note": ("Rest and back-to-backs are assumed neutral for both teams "
                     "because no schedule is loaded."
                     if schedule_assumed else
                     "Rest and back-to-backs are derived from a real game date."),
        },
        "probability": {
            "home": _num(p, 4), "away": _num(1 - p, 4),
            "calibrated": b.platt is not None,
            "calibration_method": "platt_prior_season",
            "favored_side": strength["side"],
            "favored_team": strength["team"],
            "favored_probability": strength["favored_probability"],
            # The adjective, from the favoured side's probability only.
            "pick_strength": strength,
            # Gated on distance from 0.5, never on distance from the base rate.
            "is_toss_up": bool(abs(p - 0.5) < TOSS_UP_HALF_WIDTH),
            "toss_up_half_width": TOSS_UP_HALF_WIDTH,
            # The genuinely useful quantity: a number, with no adjective.
            "baseline_distance": baseline,
            "edge_over_baseline": _num(abs(p - fold_base), 4),
            # Deprecated alias of pick_strength.tier. Kept so an un-updated
            # client still renders a label that AGREES with the probability.
            "confidence_tier": strength["tier"],
            "frequency_phrase": uncertainty_phrase(p, hn, an),
        },
        "explanation": {
            "method": "exact_logistic_contributions",
            "units": "log_odds",
            "base_value_logodds": _num(base_lo, 4),
            "total_logodds": _num(total_lo, 4),
            "reconciles": bool(verify_reconciliation(total_lo, p)),
            "prob_delta_note": ("group values sum exactly in log-odds; probability "
                                "deltas do NOT sum through the logistic link"),
            "groups": groups,
            "counter_case": counter_case(groups, hn, an, favored),
        },
        "players": players,
        "rotation": {
            "home": {"n_rotation": _num(home.n_rot), "minutes_hhi": _num(home.hhi, 3),
                     "talent": _num(home.talent, 2),
                     "availability_share": _num(home.avail_share, 3)},
            "away": {"n_rotation": _num(away.n_rot), "minutes_hhi": _num(away.hhi, 3),
                     "talent": _num(away.talent, 2),
                     "availability_share": _num(away.avail_share, 3)},
        },
        "limitations": limitations,
    })


@app.route("/", methods=["GET"])
def root():
    return _emit({"service": "NBA Game Predictor API",
                    "endpoints": ["/api/health", "/api/model", "/api/teams",
                                  "/api/predict"]})


if __name__ == "__main__":
    try:
        bundle = get_bundle()
    except BundleError as exc:
        print("FATAL: " + str(exc))
        raise SystemExit(1)
    print("Loaded bundle " + bundle.build_id + " with " + str(len(bundle.teams)) + " teams")
    app.run(host="127.0.0.1", port=5000, debug=False)
