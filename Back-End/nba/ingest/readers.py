"""The ONLY module permitted to read data/raw and data/processed.

Two rules make this the single ingress point:

* usecols is always an explicit ALLOWLIST. A blocklist is how the 2024-only
  "rich detail" columns (benchPoints, pointsInThePaint, ...) creep back in and
  silently become 98%-null model features.
* Reads are base + delta. The frozen originals under data/raw are the base
  layer and are opened read-only forever. If data/updates/delta/CURRENT exists,
  its rows REPLACE the base rows at gameId granularity (delete-then-insert),
  because upsert-only dedup cannot express a removed row and would strand stale
  player rows indefinitely.
"""
from __future__ import annotations

import pandas as pd

from .. import config, paths
from ..ids import attach_ids, parse_dt

# --- Explicit allowlists -----------------------------------------------------

GAMES_COLS = [
    "gameId", "gameDateTimeEst", "hometeamCity", "hometeamName", "hometeamId",
    "awayteamCity", "awayteamName", "awayteamId", "homeScore", "awayScore",
    "winner", "gameType", "attendance", "arenaId",
]

TEAM_COLS = [
    "gameId", "gameDateTimeEst", "teamCity", "teamName", "teamId",
    "opponentTeamCity", "opponentTeamName", "opponentTeamId",
    "home", "win", "teamScore", "opponentScore",
    "assists", "blocks", "steals",
    "fieldGoalsAttempted", "fieldGoalsMade",
    "threePointersAttempted", "threePointersMade",
    "freeThrowsAttempted", "freeThrowsMade",
    "reboundsDefensive", "reboundsOffensive", "reboundsTotal",
    "foulsPersonal", "turnovers", "plusMinusPoints", "numMinutes",
]

PLAYER_COLS = [
    "personId", "firstName", "lastName", "gameId", "gameDateTimeEst",
    "playerteamCity", "playerteamName", "numMinutes",
    "points", "assists", "blocks", "steals",
    "fieldGoalsAttempted", "fieldGoalsMade",
    "threePointersAttempted", "threePointersMade",
    "freeThrowsAttempted", "freeThrowsMade",
    "reboundsDefensive", "reboundsOffensive",
    "foulsPersonal", "turnovers", "plusMinusPoints",
]

_DELTA_POINTER = paths.DELTA / "CURRENT"


def _read_base(filename: str, usecols: list[str]) -> pd.DataFrame:
    path = paths.RAW / filename
    if not path.exists():
        raise FileNotFoundError(f"Required source file missing: {path}")
    return pd.read_csv(path, usecols=usecols, low_memory=False)


def _apply_delta(base: pd.DataFrame, stem: str, usecols: list[str]) -> pd.DataFrame:
    """Delete-then-insert at gameId granularity. No-op when no delta is staged."""
    if not _DELTA_POINTER.exists():
        return base
    build = _DELTA_POINTER.read_text(encoding="utf-8").strip()
    if not build:
        return base
    dpath = paths.DELTA / build / f"{stem}.csv"
    if not dpath.exists():
        return base
    delta = pd.read_csv(dpath, usecols=lambda c: c in usecols, low_memory=False)
    if delta.empty:
        return base
    touched = set(delta["gameId"].astype(str))
    keep = ~base["gameId"].astype(str).isin(touched)
    return pd.concat([base.loc[keep], delta], ignore_index=True)


def load_games() -> pd.DataFrame:
    df = _apply_delta(_read_base("Games.csv", GAMES_COLS), "Games", GAMES_COLS)
    df = attach_ids(df, date_col="gameDateTimeEst")
    if df["gameId"].duplicated().any():
        raise ValueError("Games: gameId is not unique after delta application")
    return df


def load_team_stats() -> pd.DataFrame:
    df = _apply_delta(_read_base("TeamStatistics.csv", TEAM_COLS), "TeamStatistics", TEAM_COLS)
    df = attach_ids(df, date_col="gameDateTimeEst")
    dup = df.duplicated(subset=["gameId", "teamId"]).sum()
    if dup:
        raise ValueError(f"TeamStatistics: {dup} duplicate (gameId, teamId) rows")
    return df


def load_player_stats() -> pd.DataFrame:
    df = _apply_delta(_read_base("PlayerStatistics.csv", PLAYER_COLS), "PlayerStatistics", PLAYER_COLS)
    df = attach_ids(df, date_col="gameDateTimeEst")
    dup = df.duplicated(subset=["personId", "gameId"]).sum()
    if dup:
        raise ValueError(f"PlayerStatistics: {dup} duplicate (personId, gameId) rows")
    return df


def team_key(city, name) -> pd.Series:
    """The join key measured at 100.0000% between player and team rows.

    UPPER(city)|UPPER(name). The processed CSVs disagree on case -- player rows
    are UPPERCASE, team rows are Title Case -- which is exactly why all 108
    player_* columns in the old engineered_features.csv are constant 0.0.
    """
    c = pd.Series(city).astype(str).str.strip().str.upper()
    n = pd.Series(name).astype(str).str.strip().str.upper()
    return c + "|" + n
