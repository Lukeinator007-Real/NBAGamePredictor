"""Collapse the team-game spine into one row per game (home/away oriented)."""
from __future__ import annotations

import pandas as pd

from .. import paths

SPINE = paths.INTERIM / "team_games.pkl"


def load_spine() -> pd.DataFrame:
    if not SPINE.exists():
        raise FileNotFoundError(f"{SPINE} missing -- run `python -m nba.features.spine` first")
    return pd.read_pickle(SPINE)


def to_game_frame(spine: pd.DataFrame) -> pd.DataFrame:
    """One row per gameId with h_/a_ prefixed team columns.

    Sorted by (dt, gameId). Never sort by gameId as a chronological proxy --
    it has thousands of date-order violations.
    """
    keep = ["gameId", "dt", "season_start", "game_class", "teamId", "teamScore",
            "arenaId", "attendance", "win"]
    home = spine[spine.home == 1][keep].rename(columns={
        "teamId": "h_teamId", "teamScore": "h_score", "win": "h_win"})
    away = spine[spine.home == 0][["gameId", "teamId", "teamScore"]].rename(columns={
        "teamId": "a_teamId", "teamScore": "a_score"})
    g = home.merge(away, on="gameId", how="inner", validate="one_to_one")
    g["margin"] = g.h_score - g.a_score
    g = g.sort_values(["dt", "gameId"]).reset_index(drop=True)
    return g
