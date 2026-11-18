"""Everything between a request body and a prediction payload.

Moved out of `api/app.py` (round 2, regression 29), which had grown to 1,976
lines with no decomposition. Two halves, in this order:

  * request validation. A garbage gameDate, a non-object `overrides`, a scalar
    where a list belongs or a non-integer player id all used to raise outside
    any handler and return Flask's HTML 500 page. Each one is a typed
    `RequestInvalid` here, before the body reaches pandas.
  * `_predict_payload`, the entire single-matchup serving path as a dict. It is
    called by BOTH `/api/predict` and `/api/predict/batch`, which is why it is
    a function of (bundle, body) and not of the request: the team-code check,
    the overrides type checks, the 40-per-side cap, the gameDate parse, the
    degenerate-roster 422, the out-of-support labelling and the fail-closed
    reconciliation gate are the same code for both routes by construction and
    not by review.

Nothing here touches Flask, the request object or a module-level mutable, so
none of it needs a client or a running app to test. `api/app.py` re-exports
every name, so the routes and the suite are unchanged by the move.
"""
from __future__ import annotations

import math
import sys

import numpy as np
import pandas as pd

from ... import config
from ...explain.contributions import (contributions, grouped, sigmoid,
                                      verify_reconciliation)
from ...explain.narrative import (counter_case, sentence_for,
                                  uncertainty_phrase)
from ...features.assemble import FeatureUnavailable, build_matchup_vector
from ...features.spec import (CONFIDENCE_TIER_EXTRAPOLATED,
                              REGULAR_SEASON_ONLY_LIMITATION)
from ...features.state import MatchupContext
from ...features.state_store import SCHEDULE_KNOWN_KEY, state_from_dict
from ..teams import CODE_TO_NAME
from .errors import ApiError, RequestInvalid
from .roster import _player_rows, _rotation_problem
from .shaping import _num
from .support import _extrapolation
from .staleness import state_age_days

#: A roster cannot plausibly exceed this, so a longer list is a client defect.
MAX_UNAVAILABLE_PER_SIDE = 40

#: Tolerance for the explanation identity, passed explicitly rather than left
#: to the default so the number appears in the response and in the tests.
RECONCILIATION_TOLERANCE = 1e-6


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

    # The tier is a statement about the INPUTS once they leave the fitted
    # range, so it supersedes the probability-derived adjective rather than
    # joining it. pick_strength itself is left exactly as computed, because it
    # must never contradict the number printed beside it (F6); it carries the
    # flag instead, so a client can grey the chip without reinterpreting it.
    strength["extrapolated"] = extrapolated
    confidence_tier = (CONFIDENCE_TIER_EXTRAPOLATED if extrapolated
                       else strength["tier"])
    is_calibrated = bool(b.platt is not None and not extrapolated)
    if extrapolated:
        calibration_note = (
            "A Platt calibrator fitted on the prior season was applied, but it "
            "has no support at these inputs, so this probability is NOT "
            "calibrated. See the extrapolation block.")
    elif b.platt is not None:
        calibration_note = ("Platt scaled on the prior season, with every input "
                            "inside the range that calibration was measured on.")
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
        REGULAR_SEASON_ONLY_LIMITATION,
        "Team state is as of " + str(b.meta["state_as_of"]) + ".",
    ]
    if schedule_assumed:
        limitations.append(
            "No game schedule is loaded, so days of rest and back-to-backs are "
            "ASSUMED neutral and equal for both teams. The rest and schedule "
            "factor is telling you nothing about this specific game.")
    if extrapolated:
        # Plain language, first in the list, because it qualifies the headline
        # number rather than a side panel.
        limitations.insert(0, ext["note"])

    return {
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
            # What the RUNNING PROCESS knows about itself (round 2, section 8B).
            # The loader computed all four of these at startup and printed two
            # of them to a console nobody keeps, and no route carried any of
            # them. The prediction payload is where they are needed, because it
            # is the only response a user's client actually fetches.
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
            # FALSE when the inputs left the fitted range, even though a
            # calibrator was applied: the claim "calibrated" is about whether
            # the calibration covers THIS input, not about which code ran.
            "calibrated": is_calibrated,
            "calibration_method": "platt_prior_season",
            "calibration_note": calibration_note,
            "extrapolated": extrapolated,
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
