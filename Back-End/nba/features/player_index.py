"""Per-player, leak-free career ratings from raw box scores.

No Basketball-Reference data is used anywhere. Every rating here comes from
raw/PlayerStatistics.csv, which means we avoid the personId->BBRef-slug
crosswalk entirely (no id bridge exists; name matching tops out near 94%) and
avoid an entire family of full-season-aggregate lookahead hazards.

Leakage control: shift(1) inside groupby(personId) sorted by (dt, gameId), so a
player's rating going into game i uses only games 1..i-1. Shrinkage toward a
league prior stops a 12-minute career from producing a +130 rating.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

from .. import config, paths
from ..ids import decode_minutes
from ..ingest import readers
from . import vintage
from .gameframe import SPINE, load_spine

OUT = paths.INTERIM / "player_games.pkl"


def game_score(d: pd.DataFrame) -> pd.Series:
    """Hollinger Game Score -- a per-game box-score summary on a points-like scale."""
    return (d.points
            + 0.4 * d.fieldGoalsMade
            - 0.7 * d.fieldGoalsAttempted
            - 0.4 * (d.freeThrowsAttempted - d.freeThrowsMade)
            + 0.7 * d.reboundsOffensive
            + 0.3 * d.reboundsDefensive
            + d.steals
            + 0.7 * d.assists
            + 0.7 * d.blocks
            - 0.4 * d.foulsPersonal
            - d.turnovers)


def build_player_index(min_season: int = config.MIN_SEASON_PLAYER,
                       verbose: bool = True) -> pd.DataFrame:
    ps = readers.load_player_stats()
    n0 = len(ps)

    ps = ps[ps.game_class.isin(config.COMPETITIVE_CLASSES)]
    ps = ps[ps.season_start >= min_season]
    if verbose:
        print(f"  player rows: {n0:,} -> {len(ps):,} (competitive, season>={min_season})")

    # --- Resolve teamId through the measured-exact join ---
    spine = load_spine()
    tk = spine.assign(k=readers.team_key(spine.teamCity, spine.teamName))
    tk = tk[["gameId", "k", "teamId", "dt", "season_start", "game_class"]].drop_duplicates(
        subset=["gameId", "k"])

    ps = ps.assign(gameId=ps.gameId.astype(str),
                   k=readers.team_key(ps.playerteamCity, ps.playerteamName))
    before = len(ps)
    m = ps.merge(tk[["gameId", "k", "teamId"]], on=["gameId", "k"],
                 how="inner", validate="many_to_one")
    rate = len(m) / before if before else 0.0
    if verbose:
        print(f"  player->team join: {len(m):,}/{before:,} = {100*rate:.4f}% "
              f"(rows kept; unmatched are games filtered out of the spine)")

    # --- Minutes: MM.SS decode, then guards. NaN is the DNP marker. ---
    mins = decode_minutes(m.numMinutes)
    m = m.assign(minutes=mins.fillna(0.0).to_numpy(),
                 played=(mins.fillna(0.0) > 0).astype(int).to_numpy())

    m["gs"] = game_score(m).astype(float)
    m["pm"] = pd.to_numeric(m.plusMinusPoints, errors="coerce").fillna(0.0)
    # Plus-minus only accrues on games actually played.
    m["pm_played"] = m.pm * m.played

    # --- Career expanding sums, strictly shifted ---
    m = m.sort_values(["personId", "dt", "gameId"]).reset_index(drop=True)
    g = m.groupby("personId", sort=False)
    m["cum_min"] = g["minutes"].cumsum() - m["minutes"]
    m["cum_gs"] = g["gs"].cumsum() - m["gs"]
    m["cum_pm"] = g["pm_played"].cumsum() - m["pm_played"]
    m["career_games"] = g.cumcount()

    K = config.SHRINK_MINUTES
    LG = config.LEAGUE_GS36
    m["gs36"] = 36.0 * (m.cum_gs + K * LG / 36.0) / (m.cum_min + K)
    m["pm36"] = 36.0 * m.cum_pm / (m.cum_min + K)

    # POST-game ratings: the same quantity INCLUDING this game. Serving cannot
    # use the pre-game rating of a game that has not happened, so both the
    # training rollup and the serving rollup key off the post-game rating of a
    # player's most recent appearance. That makes the two paths provably
    # identical (tests/test_train_serve_parity.py) and is also strictly fresher.
    post_min = m.cum_min + m.minutes
    post_gs = m.cum_gs + m.gs
    post_pm = m.cum_pm + m.pm_played
    m["gs36_post"] = 36.0 * (post_gs + K * LG / 36.0) / (post_min + K)
    m["pm36_post"] = 36.0 * post_pm / (post_min + K)

    keep = ["personId", "gameId", "dt", "season_start", "game_class", "teamId",
            "firstName", "lastName", "minutes", "played",
            "gs", "cum_min", "career_games", "gs36", "pm36",
            "gs36_post", "pm36_post"]
    return m[keep].sort_values(["dt", "gameId", "teamId"]).reset_index(drop=True)


def validate_player_index(df: pd.DataFrame, spine: pd.DataFrame) -> dict:
    if df.teamId.isna().any():
        raise ValueError("teamId null after join -- the 100% join guarantee broke")

    # gs36 must be bounded once shrunk. Unshrunk it reaches +/-130.
    lo, hi = float(df.gs36.min()), float(df.gs36.max())
    if not (-10 < lo and hi < 40):
        raise ValueError(f"gs36 out of sane range: [{lo:.1f}, {hi:.1f}]")

    return {
        "player_games": len(df),
        "players": int(df.personId.nunique()),
        "seasons": f"{int(df.season_start.min())}-{int(df.season_start.max())}",
        "gs36_range": f"[{lo:.2f}, {hi:.2f}]",
        "gs36_mean": round(float(df.gs36.mean()), 3),
        "minutes_mean_played": round(float(df[df.played == 1].minutes.mean()), 2),
    }


def check_plusminus_validity(raw_ps: pd.DataFrame) -> pd.DataFrame:
    """Per-season share of team-games where plusMinusPoints varies across players.

    Before 1996 it is the team point differential copied onto every row, so any
    per-player impact metric built there is fabricated. This is the guard a
    plain nunique()<=1 check would miss.
    """
    d = raw_ps[raw_ps.game_class.isin(config.COMPETITIVE_CLASSES)]
    d = d[d.numMinutes.notna()]
    g = d.groupby(["season_start", "gameId", "playerteamName"])["plusMinusPoints"].nunique()
    out = (g > 1).groupby(level=0).mean().rename("varies_share").reset_index()
    return out


def main():
    print("Building player index...")
    t0 = time.perf_counter()
    df = build_player_index()
    spine = load_spine()
    stats = validate_player_index(df, spine)
    for k, v in stats.items():
        print(f"  {k:24s} {v}")
    paths.ensure_dir(paths.INTERIM)
    vintage.atomic_to_pickle(df, OUT)
    vintage.stamp_stage("player_index", rows=len(df),
                        seconds=time.perf_counter() - t0,
                        inputs=["raw/PlayerStatistics.csv",
                                "interim/" + SPINE.name],
                        extra={"written_by": "nba.features.player_index.main"})
    print(f"  wrote {OUT.name}  ({OUT.stat().st_size/1e6:.1f} MB)")
    return df


if __name__ == "__main__":
    main()
