"""Team-game spine: one row per (gameId, teamId), with four-factor rates.

This replaces data/processed/game_level_features.csv for modelling purposes --
that file lacks FGA, FTA, 3PA, ORB and DRB, so it cannot produce possessions or
four factors. The original file is preserved and untouched.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .. import config, paths
from ..ingest import readers

OUT = paths.INTERIM / "team_games.pkl"


def build_spine(min_season: int = config.MIN_SEASON_TEAM, verbose: bool = True) -> pd.DataFrame:
    ts = readers.load_team_stats()
    g = readers.load_games()

    n0 = len(ts)

    # --- Gate 1: competitive games only (drops preseason + exhibition opponents) ---
    ts = ts[ts.game_class.isin(config.COMPETITIVE_CLASSES)]
    n1 = len(ts)

    # --- Gate 2: drop placeholder games with no real result ---
    scores = g[["gameId", "homeScore", "awayScore", "attendance", "arenaId",
                "hometeamId", "awayteamId"]]
    ts = ts.merge(scores, on="gameId", how="inner", validate="many_to_one")
    ts = ts[(ts.homeScore > 0) & (ts.awayScore > 0)]
    n2 = len(ts)

    # --- Gate 3: era with complete box scores ---
    ts = ts[ts.season_start >= min_season]
    n3 = len(ts)

    # --- Gate 4: malformed team-games (before any per-possession rate) ---
    ts = ts[pd.to_numeric(ts.numMinutes, errors="coerce") >= config.MIN_TEAM_MINUTES]
    n4 = len(ts)

    if verbose:
        print(f"  spine gates: {n0:,} raw -> {n1:,} competitive -> {n2:,} scored "
              f"-> {n3:,} season>={min_season} -> {n4:,} minutes>={config.MIN_TEAM_MINUTES}")

    # --- Opponent side, via self-merge on the flipped key ---
    opp_cols = ["gameId", "teamId", "reboundsDefensive", "fieldGoalsAttempted",
                "fieldGoalsMade", "freeThrowsAttempted", "turnovers"]
    opp = ts[opp_cols].rename(columns={
        "teamId": "opponentTeamId",
        "reboundsDefensive": "opp_DRB",
        "fieldGoalsAttempted": "opp_FGA",
        "fieldGoalsMade": "opp_FGM",
        "freeThrowsAttempted": "opp_FTA",
        "turnovers": "opp_TOV",
    })
    ts = ts.merge(opp, on=["gameId", "opponentTeamId"], how="inner", validate="one_to_one")

    df = pd.DataFrame({
        "gameId": ts.gameId.astype(str),
        "dt": ts.dt,
        "season_start": ts.season_start.astype(int),
        "game_class": ts.game_class,
        "teamId": ts.teamId.astype(int),
        "teamCity": ts.teamCity,
        "teamName": ts.teamName,
        "opponentTeamId": ts.opponentTeamId.astype(int),
        "home": ts.home.astype(int),
        "win": ts.win.astype(int),
        "teamScore": ts.teamScore.astype(float),
        "opponentScore": ts.opponentScore.astype(float),
        "arenaId": pd.to_numeric(ts.arenaId, errors="coerce"),
        "attendance": pd.to_numeric(ts.attendance, errors="coerce"),
    })
    df["point_diff"] = df.teamScore - df.opponentScore

    FGA = ts.fieldGoalsAttempted.astype(float)
    FGM = ts.fieldGoalsMade.astype(float)
    FTA = ts.freeThrowsAttempted.astype(float)
    TPM = ts.threePointersMade.astype(float)
    ORB = ts.reboundsOffensive.astype(float)
    DRB = ts.reboundsDefensive.astype(float)
    TOV = ts.turnovers.astype(float)
    oDRB = ts.opp_DRB.astype(float)

    # Possessions (Oliver). ORB% denominator guarded against 0/0.
    orb_den = (ORB + oDRB).replace(0, np.nan)
    orb_pct = ORB / orb_den
    poss = FGA + 0.44 * FTA - 1.07 * orb_pct.fillna(0.0) * (FGA - FGM) + TOV
    opp_poss = (ts.opp_FGA.astype(float) + 0.44 * ts.opp_FTA.astype(float)
                - 1.07 * (1.0 - orb_pct.fillna(0.0)) * (ts.opp_FGA.astype(float) - ts.opp_FGM.astype(float))
                + ts.opp_TOV.astype(float))
    pace = ((poss + opp_poss) / 2.0).replace(0, np.nan)

    df["poss"] = poss
    df["pace"] = pace
    df["ortg"] = 100.0 * df.teamScore / pace
    df["drtg"] = 100.0 * df.opponentScore / pace
    df["net_rtg"] = df.ortg - df.drtg
    df["eFG"] = (FGM + 0.5 * TPM) / FGA.replace(0, np.nan)
    df["TOVpct"] = TOV / (FGA + 0.44 * FTA + TOV).replace(0, np.nan)
    df["ORBpct"] = orb_pct
    df["FTr"] = FTA / FGA.replace(0, np.nan)

    df = df.sort_values(["dt", "gameId", "teamId"]).reset_index(drop=True)
    return df


def validate_spine(df: pd.DataFrame) -> dict:
    """Structural assertions. Raises on violation; returns a stats dict."""
    per_game = df.groupby("gameId").size()
    bad = per_game[per_game != 2]
    if len(bad):
        raise ValueError(f"{len(bad)} games do not have exactly 2 team rows (e.g. {list(bad.index[:5])})")

    homes = df.groupby("gameId")["home"].sum()
    badh = homes[homes != 1]
    if len(badh):
        raise ValueError(f"{len(badh)} games do not have exactly one home team")

    four_factor = ["eFG", "TOVpct", "ORBpct", "FTr"]
    maxnull = float(df[four_factor].isna().mean().max())
    if maxnull > 0.002:
        raise ValueError(f"four-factor max null rate {maxnull:.4f} exceeds 0.002")

    return {
        "team_games": len(df),
        "games": int(df.gameId.nunique()),
        "seasons": f"{int(df.season_start.min())}-{int(df.season_start.max())}",
        "four_factor_max_null": round(maxnull, 6),
        "home_win_rate_regular": round(
            float(df[(df.home == 1) & (df.game_class == config.CLASS_REGULAR)].win.mean()), 4),
    }


def main():
    print("Building team-game spine...")
    df = build_spine()
    stats = validate_spine(df)
    for k, v in stats.items():
        print(f"  {k:26s} {v}")
    paths.ensure_dir(paths.INTERIM)
    paths.assert_writable(OUT)
    df.to_pickle(OUT)
    print(f"  wrote {OUT}  ({OUT.stat().st_size/1e6:.1f} MB)")
    return df


if __name__ == "__main__":
    main()
