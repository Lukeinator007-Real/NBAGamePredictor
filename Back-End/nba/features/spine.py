"""Team-game spine: one row per (gameId, teamId), with four-factor rates.

This replaces data/processed/game_level_features.csv for modelling purposes --
that file lacks FGA, FTA, 3PA, ORB and DRB, so it cannot produce possessions or
four factors. The original file is preserved and untouched.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

from .. import config, paths
from ..ingest import readers
from . import vintage

OUT = paths.INTERIM / "team_games.pkl"

# League-average bands for the band check in validate_spine. See the comment
# there for why these numbers and not others.
PACE_BAND = (90.0, 106.0)
ORTG_BAND = (100.0, 120.0)


def offensive_rebound_rate(orb, opp_drb):
    """ORB / (ORB + opponent DRB), the share of own misses rebounded.

    The denominator pairs a team's offensive rebounds with the OPPONENT's
    defensive rebounds, because those two numbers partition the misses of that
    one team. Pairing them with the team's own DRB would mix in the other
    team's misses. 0/0 yields NaN rather than a silent 0.
    """
    orb = np.asarray(orb, dtype=float)
    opp_drb = np.asarray(opp_drb, dtype=float)
    den = orb + opp_drb
    return np.divide(orb, den, out=np.full(den.shape, np.nan, dtype=float),
                     where=den != 0)


def possessions(fga, fgm, fta, tov, orb_pct):
    """Oliver possession estimate for ONE side of a game.

    `orb_pct` must be the offensive rebound rate of the side whose possessions
    are being counted (`offensive_rebound_rate(ORB, opponent DRB)`). Passing the
    other side's rate, or `1 - orb_pct` (which is the opponent's DEFENSIVE
    rebound rate, about 0.73 where about 0.27 is wanted), over-subtracts the
    offensive-rebound credit and understates possessions badly.
    """
    fga = np.asarray(fga, dtype=float)
    fgm = np.asarray(fgm, dtype=float)
    fta = np.asarray(fta, dtype=float)
    tov = np.asarray(tov, dtype=float)
    orb_pct = np.nan_to_num(np.asarray(orb_pct, dtype=float), nan=0.0)
    return fga + 0.44 * fta - 1.07 * orb_pct * (fga - fgm) + tov


def build_spine(min_season: int = config.MIN_SEASON_TEAM, verbose: bool = True) -> pd.DataFrame:
    ts = readers.load_team_stats()
    g = readers.load_games()

    n0 = len(ts)

    # --- Gate 1: competitive games only (drops preseason + exhibition opponents) ---
    ts = ts[ts.game_class.isin(config.COMPETITIVE_CLASSES)]
    n1 = len(ts)

    # --- Gate 2: drop placeholder games with no real result ---
    #
    # THE SEVEN MISSING 2024 GAMES, measured rather than assumed. Season 2024
    # ends up with 1,223 regular-season games against 1,230 for 2021, 2022 and
    # 2023. All seven are accounted for, and only two of them are this gate:
    #
    #   FIVE ARE ABSENT FROM THE SOURCE. Games.csv holds 1,225 regular-season
    #   rows for season_start 2024 and their sequence numbers run 1..1230 with
    #   exactly five gaps: 0022400524, 0022400532, 0022400537, 0022400538 and
    #   0022400617. The games bracketing each gap are dated between 2025-01-09
    #   and 2025-01-22, and the per-team deficits fall on the Lakers and the
    #   Hornets (two each) and on the Clippers, Spurs, Rockets, Hawks, Bucks
    #   and Pelicans (one each), so eight teams finish on 80 or 81 games. The
    #   rows are not in the file, so no gate here can be responsible for them.
    #
    #   TWO ARE DROPPED HERE. 0022400627 (Washington at Utah, 2025-03-19) and
    #   0022400988 (Orlando at San Antonio, 2025-04-01) are present in
    #   Games.csv with homeScore 0 and awayScore 0, carry a populated `winner`
    #   and a null attendance, have TeamStatistics rows whose numMinutes and
    #   every box-score column are null, and have zero PlayerStatistics rows.
    #   There is no result to model, so this gate is right to drop them.
    #
    # WHY the five are absent from the source is a question about the upstream
    # dataset, not about this code, and nothing in the data establishes it, so
    # it is not asserted here. See the report accompanying this change.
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
    opp_cols = ["gameId", "teamId", "reboundsDefensive", "reboundsOffensive",
                "fieldGoalsAttempted", "fieldGoalsMade", "freeThrowsAttempted",
                "turnovers"]
    opp = ts[opp_cols].rename(columns={
        "teamId": "opponentTeamId",
        "reboundsDefensive": "opp_DRB",
        "reboundsOffensive": "opp_ORB",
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
    oORB = ts.opp_ORB.astype(float)
    oFGA = ts.opp_FGA.astype(float)
    oFGM = ts.opp_FGM.astype(float)
    oFTA = ts.opp_FTA.astype(float)
    oTOV = ts.opp_TOV.astype(float)

    # Possessions (Oliver). Each side's possession estimate takes ITS OWN
    # offensive rebound rate, measured against the OTHER side's defensive
    # rebounds. ORB% denominators guarded against 0/0.
    orb_pct = offensive_rebound_rate(ORB, oDRB)
    opp_orb_pct = offensive_rebound_rate(oORB, DRB)
    poss = possessions(FGA, FGM, FTA, TOV, orb_pct)
    opp_poss = possessions(oFGA, oFGM, oFTA, oTOV, opp_orb_pct)
    # Symmetric by construction: the opponent's own row computes the same pair
    # the other way round, so both rows of a game share one pace.
    pace = (poss + opp_poss) / 2.0
    pace = np.where(pace == 0, np.nan, pace)

    poss = pd.Series(poss, index=df.index)
    pace = pd.Series(pace, index=df.index)
    df["poss"] = poss
    df["pace"] = pace
    df["ortg"] = 100.0 * df.teamScore / pace
    df["drtg"] = 100.0 * df.opponentScore / pace
    df["net_rtg"] = df.ortg - df.drtg
    df["eFG"] = (FGM + 0.5 * TPM) / FGA.replace(0, np.nan)
    df["TOVpct"] = TOV / (FGA + 0.44 * FTA + TOV).replace(0, np.nan)
    df["ORBpct"] = pd.Series(orb_pct, index=df.index)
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

    # --- Pace symmetry: both rows of a game must share one possession count ---
    # Each team-game's net rating is its opponent's negation, because ortg and
    # drtg are both divided by the same pace. If the two rows disagree, one
    # side's possessions were estimated with the wrong rebound rate, which is
    # precisely the defect this check exists to catch.
    agg = df[df.net_rtg.notna()].groupby("gameId")["net_rtg"].agg(["sum", "size"])
    both = agg[agg["size"] == 2]
    worst_sym = float(both["sum"].abs().max()) if len(both) else 0.0
    if worst_sym > 1e-6:
        raise ValueError(
            f"net_rtg is not antisymmetric within a game (worst |sum| {worst_sym:.6g}); "
            "the two rows of a game do not share one pace")

    # --- Band check on league averages over the most recent 10 seasons ---
    # Bands come from NBA history, not from this dataset, so a formula error
    # cannot define its own normal. Regular season only, since playoff pace
    # runs a little slower. Over any recent ten-season window, league-average
    # pace (possessions per team per 48 minutes) has sat in the high 90s: about
    # 96 in the mid-2010s rising to about 100 since 2019, never below 89 even
    # in the slowest season ever recorded (1998-99), and never above 103.
    # League-average offensive rating has run from about 105 in the mid-2010s
    # to about 115 at the 2023-25 peak, with 102 the all-time low. The bands
    # below sit a few points outside those extremes, so legitimate era drift
    # never trips them, yet they fail loudly at the magnitude of error a wrong
    # rebound rate produces: the pre-fix formula gave a mean pace of 86.4 and a
    # mean ortg of 127.4 over 2015-2025, and both are outside.
    recent = df[(df.game_class == config.CLASS_REGULAR)
                & (df.season_start >= int(df.season_start.max()) - 9)]
    mean_pace = float(recent.pace.mean())
    mean_ortg = float(recent.ortg.mean())
    if not (PACE_BAND[0] <= mean_pace <= PACE_BAND[1]):
        raise ValueError(
            f"league mean pace {mean_pace:.2f} outside plausible band {PACE_BAND}; "
            "check the possession formula before trusting any rate built on it")
    if not (ORTG_BAND[0] <= mean_ortg <= ORTG_BAND[1]):
        raise ValueError(
            f"league mean ortg {mean_ortg:.2f} outside plausible band {ORTG_BAND}; "
            "check the possession formula before trusting any rate built on it")

    return {
        "team_games": len(df),
        "games": int(df.gameId.nunique()),
        "seasons": f"{int(df.season_start.min())}-{int(df.season_start.max())}",
        "four_factor_max_null": round(maxnull, 6),
        "recent_mean_pace": round(mean_pace, 2),
        "recent_mean_ortg": round(mean_ortg, 2),
        "net_rtg_worst_abs_game_sum": round(worst_sym, 9),
        "home_win_rate_regular": round(
            float(df[(df.home == 1) & (df.game_class == config.CLASS_REGULAR)].win.mean()), 4),
    }


def main():
    print("Building team-game spine...")
    t0 = time.perf_counter()
    df = build_spine()
    stats = validate_spine(df)
    for k, v in stats.items():
        print(f"  {k:26s} {v}")
    paths.ensure_dir(paths.INTERIM)
    vintage.atomic_to_pickle(df, OUT)
    vintage.stamp_stage("spine", rows=len(df), seconds=time.perf_counter() - t0,
                        inputs=["raw/" + n for n in vintage.RAW_INPUTS],
                        extra={"written_by": "nba.features.spine.main"})
    print(f"  wrote {OUT}  ({OUT.stat().st_size/1e6:.1f} MB)")
    return df


if __name__ == "__main__":
    main()
