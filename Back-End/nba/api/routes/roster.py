"""The player table and the roster viability gate.

Moved here from `api/app.py` (round 2, regression 29). Both functions are pure
functions of a `TeamState`, so neither needs Flask, a request or a global.
"""
from __future__ import annotations

from ... import config
from .shaping import _num

#: Fields on TeamState that must be finite for a prediction to mean anything.
ROSTER_NUMERIC_FIELDS = ("talent", "pm_weighted", "avail_share", "n_rot", "hhi")


#: How many real player rows one side's table carries.
PLAYERS_PER_SIDE = 12

#: Status string on the synthetic row that carries whatever the listed players
#: do not. The front end keys its rendering off this, so it is a constant.
UNLISTED_STATUS = "minutes_not_listed"


def _player_rows(side, st, tid, totals):
    """One side's player table, reconciled to the talent the model used.

    THE DEFECT THIS REPLACES (round 2, F7). The old loop shared each player's
    minutes on `PlayerSlot.weight`, which is ZERO for a slot the user marked
    out, and priced the share at `gs36` rather than `effective_gs36`. Both
    halves of `RosterState.aggregates` were therefore contradicted at the API
    boundary:

      * the denominator shrank by the sat player's minutes, so every remaining
        row's share rose. Sitting Jokic raised all eleven Denver teammates'
        printed Rating points by 17.3 percent on unchanged projected minutes,
        which told a fan that benching the MVP made his team-mates better.
      * the rows then summed to 12.09 against a model talent of 11.42, so the
        caption reported that 12 listed players accounted for more than the
        whole rating with -0.67 coming from players outside a list that was
        already complete.

    Minutes are conserved (see `RosterState.aggregates`): a sat player's
    minutes are played by a replacement-level body, they are not deleted. So
    the share is `nominal_weight / sum(nominal_weight)`, exactly the weight
    vector the model used, and the rating attached to it is `effective_gs36`,
    exactly the rating the model used. The column then sums to `talent` by
    construction rather than by luck, and the only residual left is genuine:
    the slots past PLAYERS_PER_SIDE that the table does not list, which get one
    visible row of their own so the column still adds up on screen.

    Sorting is on `nominal_weight` too, so a marked-out player keeps his place
    in the table instead of sorting to zero and falling off the list.

    `totals[side]` records the reconciliation for the response, so the front
    end never has to re-derive it.
    """
    slots = list(st.roster.players)
    sw = sum(s.nominal_weight for s in slots) or 1.0
    ordered = sorted(slots, key=lambda q: -q.nominal_weight)
    listed = ordered[:PLAYERS_PER_SIDE]
    unlisted = ordered[PLAYERS_PER_SIDE:]

    rows = []
    listed_share = 0.0
    listed_contribution = 0.0
    for s in listed:
        share = s.nominal_weight / sw
        contribution = share * s.effective_gs36
        listed_share += share
        listed_contribution += contribution
        rows.append({
            "person_id": s.person_id, "name": s.name, "side": side, "team_id": tid,
            "exp_minutes": _num(s.exp_min, 1), "minute_share": _num(share, 4),
            "participation_rate": _num(s.part, 3),
            "gs36": _num(s.gs36, 2), "pm36": _num(s.pm36, 2),
            # What the model actually prices these minutes at. Equal to gs36
            # for everyone who plays; capped at REPLACEMENT_GS36 for a slot the
            # user sat, because somebody off the bench plays those minutes.
            "effective_gs36": _num(s.effective_gs36, 2),
            "contribution": _num(contribution, 3),
            "status": "user_marked_out" if s.is_forced_out else "projected_in_rotation",
            # A positive signal for "this row can be sat". Without it a caller
            # has to know that the synthetic row below means "not a player",
            # which the payload never advertised, and a sweep over this list
            # sent the aggregate row as a player and got a 400 back.
            "markable": True,
        })

    unlisted_share = sum(s.nominal_weight for s in unlisted) / sw
    unlisted_contribution = sum(
        (s.nominal_weight / sw) * s.effective_gs36 for s in unlisted)
    if unlisted:
        rows.append({
            "person_id": None,
            "name": ("Replacement and bench minutes ("
                     + str(len(unlisted)) + " players not listed)"),
            "side": side, "team_id": tid,
            "exp_minutes": _num(sum(s.exp_min for s in unlisted), 1),
            "minute_share": _num(unlisted_share, 4),
            "participation_rate": None,
            "gs36": None, "pm36": None, "effective_gs36": None,
            "contribution": _num(unlisted_contribution, 3),
            "status": UNLISTED_STATUS,
            "markable": False,
        })

    totals[side] = {
        "n_slots": len(slots),
        "n_listed": len(listed),
        "n_not_listed": len(unlisted),
        "n_marked_out": sum(1 for s in slots if s.is_forced_out),
        "listed_minute_share": _num(listed_share, 4),
        "listed_contribution": _num(listed_contribution, 3),
        "not_listed_minute_share": _num(unlisted_share, 4),
        "not_listed_contribution": _num(unlisted_contribution, 3),
        "replacement_gs36": _num(config.REPLACEMENT_GS36, 2),
        "basis": ("contribution is minute_share times the rating of whoever "
                  "plays those minutes, so the rows sum to talent"),
    }
    return rows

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
    # The FORM layer, before the roster fields, because an empty form layer is
    # the one serving field that could go all-NaN and still serve: D_std_net
    # would be imputed to its prior, which asserts the two teams equal on
    # season-to-date efficiency, and would then sit 0.012 standard deviations
    # from the fitted mean, so the extrapolation check passes, the health probe
    # passes and the number ships. On the feature with the third largest
    # coefficient. `TeamState.form_defect` is None for the honest early-season
    # case, where NaN is what the training rows carried too, so this cannot
    # fire on a team two games into a season.
    defect = getattr(st, "form_defect", None)
    if defect:
        return team_name + " " + str(defect)

    bad = [f for f in ROSTER_NUMERIC_FIELDS if _num(getattr(st, f, None)) is None]
    if bad:
        return (team_name + " has no usable projected rotation: " + ", ".join(bad)
                + " could not be computed from the available players")
    return None
