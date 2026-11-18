"""Precomputed per-team serving state.

The old API re-read a 45.7MB CSV on EVERY request. This builds the ~30 rows the
API actually needs once, at training time, so a request is two dict lookups plus
pure arithmetic.

REST IS NOT KNOWABLE AT SNAPSHOT TIME. A team's rest and back-to-back status
depend on the NEXT game's date, which the snapshot does not have. Every per-team
dict therefore carries `schedule_known` (False in the snapshot) alongside the
placeholder rest_c / b2b and the real `last_game_date`. A caller that knows the
tipoff calls `derive_rest()`, or passes `game_date=` to `state_from_dict()`, to
get the measured values. Callers must suppress any factual rest claim while
`schedule_known` is False. See defect F1: the placeholder was previously printed
as a statement about two named teams, and left two of nine model features at a
constant zero contribution for every matchup.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .. import config, paths
from .elo import STATE_OUT as ELO_STATE
from .gameframe import load_spine
from .rotation import CONTINUITY_TOP_N
from .state import PlayerSlot, RosterState, TeamState

PLAYER_IDX = paths.INTERIM / "player_games.pkl"

#: Key carried by every per-team serving dict and by TeamState.display.
#: False means rest_c and b2b are ASSUMED placeholders, not measurements.
SCHEDULE_KNOWN_KEY = "schedule_known"


def derive_rest(last_game_date, game_date) -> dict:
    """Derive rest_c and b2b for a tipoff, from the team's previous game date.

    This is the SERVING half of the rule that nba/features/rest.py applies to the
    training column. Both read the band from nba.config so there is one source of
    truth: clip the day gap to [config.REST_CLIP_LO, config.REST_CLIP_HI] and set
    b2b when the gap is config.B2B_MAX_GAP_DAYS days or fewer.

    If either date is missing the gap is not computable, so this returns the
    assumed_rest() block (schedule_known False) rather than guessing. That is a
    deliberate difference from rest.py, which fills a season opener's NaN gap
    with REST_CLIP_HI: in training the opener really has no prior game, whereas
    here a missing date means we simply do not know yet.

    Args:
        last_game_date: the team's most recent played game, or None/NaT.
        game_date: the tipoff of the game being predicted, or None/NaT.

    Returns a dict, always with the same keys:
        schedule_known (bool): True only when BOTH dates were usable, so the
            values below are measured. False means they are assumptions and the
            caller must not state them as fact.
        rest_days (float or None): the raw, unclipped day gap. None when unknown.
        rest_c (float): the clipped model input.
        b2b (int): 0 or 1.

    Gaps are whole CALENDAR days between the two dates, the same arithmetic
    rest.py uses (``grp["game_day"].diff().dt.days`` over normalised dates).
    """
    if last_game_date is None or game_date is None:
        return assumed_rest(last_game_date=None)["rest"]

    last = pd.Timestamp(last_game_date)
    tip = pd.Timestamp(game_date)
    if pd.isna(last) or pd.isna(tip):
        return assumed_rest(last_game_date=None)["rest"]

    # Whole CALENDAR days, matching rest.py's grp["game_day"].diff().dt.days.
    # A back to back is a calendar-day concept in basketball: a 7pm game followed
    # by a 5pm game the next day is 22 hours apart and is still a back to back,
    # while two games on one calendar day are zero days apart. Measuring raw
    # elapsed hours here miscoded 29.4 percent of real back to backs as rested.
    gap = float((tip.normalize() - last.normalize()).days)
    return {
        SCHEDULE_KNOWN_KEY: True,
        "rest_days": gap,
        "rest_c": float(np.clip(gap, config.REST_CLIP_LO, config.REST_CLIP_HI)),
        "b2b": int(gap <= config.B2B_MAX_GAP_DAYS),
    }


def assumed_rest(last_game_date=None) -> dict:
    """The rest block for a team whose next game is not on the schedule yet.

    Returns ``{"rest": <same shape as derive_rest>, "last_game_date": str|None}``
    with schedule_known False and rest_days None. The values are usable so the
    feature vector still builds, but the flag records that they were invented.
    """
    lgd = None
    if last_game_date is not None and not pd.isna(pd.Timestamp(last_game_date)):
        lgd = str(pd.Timestamp(last_game_date))
    return {
        "rest": {
            SCHEDULE_KNOWN_KEY: False,
            "rest_days": None,
            "rest_c": float(config.ASSUMED_REST_C),
            "b2b": int(config.ASSUMED_B2B),
        },
        "last_game_date": lgd,
    }


def _latest_roster(pg_team, cal_games, window, min_exp):
    """Projected roster for the team's NEXT game, from its last `window` games."""
    recent = cal_games[-window:]
    sub = pg_team[pg_team.gameId.isin(set(recent))]
    if sub.empty:
        return RosterState(())

    n_recent = len(recent)
    slots = []
    for pid, grp in sub.groupby("personId"):
        # Absences count as zeros: reindex onto the team's calendar, not the
        # player's own appearances. This is the whole availability signal.
        played_games = set(grp.gameId)
        mins = grp.set_index("gameId").minutes.reindex(recent).fillna(0.0)
        played = grp.set_index("gameId").played.reindex(recent).fillna(0.0)
        exp_min = float(mins.mean())
        if exp_min <= min_exp:
            continue
        last = grp.sort_values(["dt", "gameId"]).iloc[-1]
        name = f"{last.firstName} {last.lastName}".strip()
        slots.append(PlayerSlot(person_id=int(pid), name=name,
                                exp_min=exp_min, part=float(played.mean()),
                                gs36=float(last.gs36_post), pm36=float(last.pm36_post)))
    slots.sort(key=lambda s: -s.exp_min)
    return RosterState(tuple(slots))


def build_serving_state(window: int = config.ROLL_WINDOW,
                        min_exp: float = config.MIN_EXP_MINUTES) -> dict:
    """Latest TeamState per team, as of each team's most recent observed game."""
    import json

    spine = load_spine()
    pg = pd.read_pickle(PLAYER_IDX)
    rest = pd.read_pickle(paths.INTERIM / "rest.pkl")
    form = pd.read_pickle(paths.INTERIM / "team_form.pkl")
    rot = pd.read_pickle(paths.INTERIM / "rotation.pkl")
    elo_state = json.loads(ELO_STATE.read_text(encoding="utf-8"))
    ratings = {int(k): float(v) for k, v in elo_state["ratings"].items()}

    latest_season = int(spine.season_start.max())
    recent = spine[spine.season_start == latest_season]

    states = {}
    for tid, g in recent.groupby("teamId"):
        g = g.sort_values(["dt", "gameId"])
        last = g.iloc[-1]
        cal_games = list(g.gameId)

        r = rest[(rest.teamId == tid) & (rest.gameId == last.gameId)]
        f = form[(form.teamId == tid) & (form.gameId == last.gameId)]
        ro = rot[(rot.teamId == tid) & (rot.gameId == last.gameId)]

        pg_team = pg[(pg.teamId == tid) & (pg.season_start == latest_season)]
        roster = _latest_roster(pg_team, cal_games, window, min_exp)
        agg = roster.aggregates(config.ROTATION_MIN_WEIGHT)

        wins = int(g.win.sum()); losses = int(len(g) - wins)
        # The next game is unscheduled in this snapshot, so rest and b2b are not
        # knowable here. Carry the ASSUMPTION plus the flag that says so plus the
        # real last_game_date, and let a caller that knows the tipoff recompute
        # the truth with derive_rest(). Do not present the placeholder as a fact.
        assumed = assumed_rest(last_game_date=last["dt"])
        states[int(tid)] = {
            "team_id": int(tid),
            "as_of": str(last["dt"]),
            "season_start": latest_season,
            "games_played": int(len(g)),
            "record": {"w": wins, "l": losses},
            "team_city": str(last.teamCity),
            "team_name": str(last.teamName),
            "elo": ratings.get(int(tid), config.ELO_INIT),
            SCHEDULE_KNOWN_KEY: assumed["rest"][SCHEDULE_KNOWN_KEY],
            "rest_c": assumed["rest"]["rest_c"],
            "b2b": assumed["rest"]["b2b"],
            "rest_days": assumed["rest"]["rest_days"],
            "last_game_date": assumed["last_game_date"],
            "std_net": float(f.std_net_rtg.iloc[0]) if len(f) and pd.notna(f.std_net_rtg.iloc[0]) else float("nan"),
            "r10_pd": float(f.r10_pd.iloc[0]) if len(f) and pd.notna(f.r10_pd.iloc[0]) else float("nan"),
            "continuity_norm": float(ro.continuity_norm.iloc[0]) if len(ro) else float("nan"),
            "talent": agg["talent"], "pm_weighted": agg["pm_weighted"],
            "avail_share": agg["avail_share"], "n_rot": agg["n_rot"],
            "hhi": agg["hhi"], "top5_share": agg["top5_share"],
            "roster": [
                {"person_id": s.person_id, "name": s.name, "exp_min": round(s.exp_min, 2),
                 "part": round(s.part, 3), "gs36": round(s.gs36, 3), "pm36": round(s.pm36, 3)}
                for s in roster.players
            ],
        }
    return {"latest_season": latest_season, "teams": states}


def state_from_dict(d: dict, as_of=None, rest_c=None, b2b=None,
                    forced_out=(), game_date=None) -> TeamState:
    """Rehydrate a TeamState, applying any user 'mark out' overrides.

    Overrides flow through RosterState.aggregates -- the SAME arithmetic the
    training features were built with -- rather than through a parallel path.

    REST AND B2B, three cases, in precedence order:

    1. ``rest_c`` / ``b2b`` passed explicitly: used as given and treated as
       measured (schedule_known True). The caller is asserting it knows.
    2. ``game_date`` passed (and the stored last_game_date is usable): rest_c and
       b2b are DERIVED by derive_rest() from the real gap, so they match what the
       training pipeline would have computed for that tipoff. schedule_known True.
    3. Neither: the stored placeholder is used so the feature vector still
       builds, and schedule_known is False.

    Note that ``as_of`` alone does NOT trigger derivation. ``as_of`` is the
    timestamp stamped on the state, and callers legitimately pass the snapshot
    date there when no real tipoff is known; deriving from it would reintroduce
    the invented value this contract exists to prevent. Pass ``game_date``
    explicitly, and only when it is a real scheduled tipoff.

    The returned TeamState exposes, in ``.display``:
        schedule_known (bool): False means .rest_c and .b2b are assumptions.
            Suppress any sentence or field that states rest or back-to-back as
            fact when this is False.
        rest_days (float or None): raw unclipped gap, None when not known.
        last_game_date (str or None): the team's previous game.
    """
    out = set(int(x) for x in forced_out)
    slots = tuple(
        PlayerSlot(person_id=int(p["person_id"]), name=p["name"], exp_min=float(p["exp_min"]),
                   part=float(p["part"]), gs36=float(p["gs36"]), pm36=float(p["pm36"]),
                   is_forced_out=int(p["person_id"]) in out)
        for p in d.get("roster", [])
    )
    roster = RosterState(slots)
    agg = roster.aggregates(config.ROTATION_MIN_WEIGHT) if slots else {
        "talent": d["talent"], "pm_weighted": d["pm_weighted"],
        "avail_share": d["avail_share"], "n_rot": d["n_rot"], "hhi": d["hhi"]}

    last_game_date = d.get("last_game_date")
    if rest_c is not None or b2b is not None:
        rest = {
            SCHEDULE_KNOWN_KEY: True,
            "rest_days": None,
            "rest_c": float(d.get("rest_c", config.ASSUMED_REST_C)
                            if rest_c is None else rest_c),
            "b2b": int(d.get("b2b", config.ASSUMED_B2B) if b2b is None else b2b),
        }
    elif game_date is not None and last_game_date is not None:
        rest = derive_rest(last_game_date, game_date)
    else:
        # Fall back to whatever the snapshot stored, and trust its own flag. An
        # older snapshot without the flag is treated as NOT known, which is the
        # safe direction: it suppresses the claim rather than asserting a guess.
        rest = {
            SCHEDULE_KNOWN_KEY: bool(d.get(SCHEDULE_KNOWN_KEY, False)),
            "rest_days": d.get("rest_days"),
            "rest_c": float(d.get("rest_c", config.ASSUMED_REST_C)),
            "b2b": int(d.get("b2b", config.ASSUMED_B2B)),
        }

    return TeamState(
        team_id=int(d["team_id"]),
        as_of=pd.Timestamp(as_of) if as_of is not None else pd.Timestamp(d["as_of"]),
        season_start=int(d["season_start"]),
        games_played=int(d["games_played"]),
        elo=float(d["elo"]),
        rest_c=rest["rest_c"],
        b2b=rest["b2b"],
        std_net=float(d["std_net"]),
        talent=float(agg["talent"]), pm_weighted=float(agg["pm_weighted"]),
        avail_share=float(agg["avail_share"]), n_rot=float(agg["n_rot"]),
        hhi=float(agg["hhi"]),
        continuity_norm=float(d.get("continuity_norm", float("nan"))),
        roster=roster,
        display={"record": d.get("record"), "team_city": d.get("team_city"),
                 "team_name": d.get("team_name"), "r10_pd": d.get("r10_pd"),
                 "top5_share": d.get("top5_share"),
                 "last_game_date": last_game_date,
                 SCHEDULE_KNOWN_KEY: rest[SCHEDULE_KNOWN_KEY],
                 "rest_days": rest["rest_days"]},
    )
