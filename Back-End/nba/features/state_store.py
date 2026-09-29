"""Precomputed per-team serving state.

The old API re-read a 45.7MB CSV on EVERY request. This builds the ~30 rows the
API actually needs once, at training time, so a request is two dict lookups plus
pure arithmetic.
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
        states[int(tid)] = {
            "team_id": int(tid),
            "as_of": str(last["dt"]),
            "season_start": latest_season,
            "games_played": int(len(g)),
            "record": {"w": wins, "l": losses},
            "team_city": str(last.teamCity),
            "team_name": str(last.teamName),
            "elo": ratings.get(int(tid), config.ELO_INIT),
            # Next game is unscheduled in this snapshot: assume a normal rest gap
            # rather than inventing a date. The API overrides this if given one.
            "rest_c": 2.0,
            "b2b": 0,
            "last_game_date": str(last["dt"]),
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
                    forced_out=()) -> TeamState:
    """Rehydrate a TeamState, applying any user 'mark out' overrides.

    Overrides flow through RosterState.aggregates -- the SAME arithmetic the
    training features were built with -- rather than through a parallel path.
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

    return TeamState(
        team_id=int(d["team_id"]),
        as_of=pd.Timestamp(as_of) if as_of is not None else pd.Timestamp(d["as_of"]),
        season_start=int(d["season_start"]),
        games_played=int(d["games_played"]),
        elo=float(d["elo"]),
        rest_c=float(d["rest_c"] if rest_c is None else rest_c),
        b2b=int(d["b2b"] if b2b is None else b2b),
        std_net=float(d["std_net"]),
        talent=float(agg["talent"]), pm_weighted=float(agg["pm_weighted"]),
        avail_share=float(agg["avail_share"]), n_rot=float(agg["n_rot"]),
        hhi=float(agg["hhi"]),
        continuity_norm=float(d.get("continuity_norm", float("nan"))),
        roster=roster,
        display={"record": d.get("record"), "team_city": d.get("team_city"),
                 "team_name": d.get("team_name"), "r10_pd": d.get("r10_pd"),
                 "top5_share": d.get("top5_share"),
                 "last_game_date": d.get("last_game_date")},
    )
