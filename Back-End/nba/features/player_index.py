"""Per-player, leak-free career ratings from raw box scores.

No Basketball-Reference data is used anywhere. Every rating here comes from
raw/PlayerStatistics.csv, which means we avoid the personId->BBRef-slug
crosswalk entirely (no id bridge exists; name matching tops out near 94%) and
avoid an entire family of full-season-aggregate lookahead hazards.

Leakage control: shift(1) inside groupby(personId) sorted by (dt, gameId), so a
player's rating going into game i uses only games 1..i-1. Shrinkage toward a
league prior stops a 12-minute career from producing a +130 rating.

The plus-minus rating is TEAM-RELATIVE, not raw. Raw career plus-minus measures
the teams a player happened to play for at least as much as it measures the
player. `team_relative_pm` below says what is subtracted, what the subtraction
rests on, what was measured on the real file, and which part of the stated
identity does not hold for this dataset.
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


#: Players on court per team at every moment. The constant the identity below
#: rests on, named rather than spelled inline in a division.
PLAYERS_ON_COURT = 5.0

#: Minutes in a regulation game. This is the divisor `docs/HOLDOUT-LEDGER.md`
#: opening 5 specifies for the share of the margin a player's minutes entitle
#: him to. It is NOT the team-game's own recorded minute total, and
#: `team_relative_pm` says what that difference costs.
REGULATION_MINUTES = 48.0


def team_relative_pm(d: pd.DataFrame):
    """(team_margin, pm_rel) for rows carrying gameId, teamId, pm_played, minutes.

    Raw plus-minus is dominated by team context: a good player on a bad team
    accumulates a bad number, so a career rating built on it re-measures team
    strength that `D_elo` already carries. This subtracts the team.

    THE IDENTITY IT RESTS ON. Five players are on court at every moment and
    each is credited with the margin movement during his stint, so within one
    (gameId, teamId) the player plus-minus figures sum to five times the team
    margin. The margin is therefore recoverable from the player rows alone,
    with no extra join:

        M      = sum(pm_played) over (gameId, teamId) / 5
        pm_rel = pm_played - M * minutes / 48

    MEASURED, because that is a claim about this dataset and not a rule of
    basketball. Over all 74,102 team-games from 1996, M equals the team's real
    margin from the spine EXACTLY in 94.82 percent of them, with mean residual
    +0.0085 and sd 0.3147. So M is the margin.

    WHAT DOES NOT HOLD, and it is the stated reason for the change. The
    relative figures do NOT sum to zero within a team-game. The residual is
    exactly

        sum(pm_rel) = M * (5 - S / 48)

    where S is that team-game's total RECORDED minutes, so it vanishes only
    when S is 240. It is not 240: the source truncates numMinutes to whole
    minutes before season 2024 (see `config.MMSS_FIRST_SEASON`), which loses
    about five minutes per team-game, and S has median 235 over 1996 to 2023
    against 240 from 2024. Overtime pushes S the other way. Measured residual
    over the 74,102 team-games: mean +0.0063, sd 1.7221, max absolute 16.04,
    and only 3.52 percent of team-games within 1e-9 of zero. Regressed on M the
    residual has slope 0.1015, so about 2 percent of the raw team-margin signal
    (0.1015 of 5M) survives the transform rather than none of it.

    The divisor stays 48 because that is what the pre-registration in
    `docs/HOLDOUT-LEDGER.md` opening 5 specifies, and code does not get to
    redefine a change after measuring it. Dividing by the team-game's own S
    closes the residual to 1.97e-15, which is the obvious amendment, but it is
    an amendment and it belongs to whoever owns that ledger entry.
    `tests/test_player_index_pm_relative.py` pins both halves: the identity,
    and the residual that the 48 leaves behind.
    """
    margin = d.groupby(["gameId", "teamId"], sort=False)["pm_played"].transform(
        "sum") / PLAYERS_ON_COURT
    return margin, d.pm_played - margin * d.minutes / REGULATION_MINUTES


def build_player_index(min_season: int = config.MIN_SEASON_PLAYER,
                       verbose: bool = True,
                       check_plusminus: bool = True) -> pd.DataFrame:
    """Build the per-player index. Returns the frame, with join_rate in `attrs`.

    `attrs["join_rate"]` and `attrs["join_denominator"]` carry the measured
    player-to-team join rate out to `validate_player_index`, which asserts on
    it. They are the real signal; the frame's own teamId column cannot carry it,
    because the merge below is an inner join and so makes teamId non-null by
    construction whatever the rate was.
    """
    ps = readers.load_player_stats()
    n0 = len(ps)

    if check_plusminus:
        # The 1996 boundary, enforced on the PRE-FILTER frame rather than left
        # to the default value of min_season above. Before 1996
        # plusMinusPoints is the team differential copied onto every row, so
        # any per-player impact metric built there is fabricated.
        assert_plusminus_boundary(ps, min_season=min_season, verbose=verbose)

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
    unmatched_sample: list = []
    if rate < config.MIN_PLAYER_TEAM_JOIN_RATE:
        # Name the keys that failed. Which (gameId, k) pairs did not resolve is
        # the whole diagnosis, and recomputing it is only worth doing on the
        # failure path.
        probe = ps.merge(tk[["gameId", "k", "teamId"]], on=["gameId", "k"], how="left")
        miss = probe[probe.teamId.isna()][["gameId", "k"]].drop_duplicates()
        unmatched_sample = [tuple(r) for r in miss.head(10).itertuples(index=False,
                                                                      name=None)]

    # --- Minutes: MM.SS decode, then guards. NaN is the DNP marker. ---
    mins = decode_minutes(m.numMinutes)
    m = m.assign(minutes=mins.fillna(0.0).to_numpy(),
                 played=(mins.fillna(0.0) > 0).astype(int).to_numpy())

    m["gs"] = game_score(m).astype(float)
    m["pm"] = pd.to_numeric(m.plusMinusPoints, errors="coerce").fillna(0.0)
    # Plus-minus only accrues on games actually played.
    m["pm_played"] = m.pm * m.played

    m["team_margin"], m["pm_rel"] = team_relative_pm(m)

    # --- Career expanding sums, strictly shifted ---
    m = m.sort_values(["personId", "dt", "gameId"]).reset_index(drop=True)
    g = m.groupby("personId", sort=False)
    m["cum_min"] = g["minutes"].cumsum() - m["minutes"]
    m["cum_gs"] = g["gs"].cumsum() - m["gs"]
    m["cum_pm_rel"] = g["pm_rel"].cumsum() - m["pm_rel"]
    m["career_games"] = g.cumcount()

    K = config.SHRINK_MINUTES
    LG = config.LEAGUE_GS36
    m["gs36"] = 36.0 * (m.cum_gs + K * LG / 36.0) / (m.cum_min + K)
    m["pm36"] = 36.0 * m.cum_pm_rel / (m.cum_min + K)

    # POST-game ratings: the same quantity INCLUDING this game. Serving cannot
    # use the pre-game rating of a game that has not happened, so both the
    # training rollup and the serving rollup key off the post-game rating of a
    # player's most recent appearance. That makes the two paths provably
    # identical (tests/test_train_serve_parity.py) and is also strictly fresher.
    post_min = m.cum_min + m.minutes
    post_gs = m.cum_gs + m.gs
    post_pm = m.cum_pm_rel + m.pm_rel
    m["gs36_post"] = 36.0 * (post_gs + K * LG / 36.0) / (post_min + K)
    m["pm36_post"] = 36.0 * post_pm / (post_min + K)

    keep = ["personId", "gameId", "dt", "season_start", "game_class", "teamId",
            "firstName", "lastName", "minutes", "played",
            "gs", "cum_min", "career_games", "gs36", "pm36",
            "gs36_post", "pm36_post"]
    out = m[keep].sort_values(["dt", "gameId", "teamId"]).reset_index(drop=True)
    out.attrs["join_rate"] = float(rate)
    out.attrs["join_denominator"] = int(before)
    out.attrs["join_unmatched_sample"] = unmatched_sample
    return out


def validate_player_index(df: pd.DataFrame, spine: pd.DataFrame) -> dict:
    # The join rate, not a null check on teamId. The merge in
    # build_player_index is an inner join, so `df.teamId.isna().any()` is False
    # by construction and the check that used to stand here could never fire.
    # A delta that spells a team's city differently in PlayerStatistics than in
    # TeamStatistics drops those player rows instead of nulling them, and the
    # only place that shows is the rate.
    rate = df.attrs.get("join_rate")
    if rate is None:
        raise ValueError(
            "player index carries no join_rate; it was not produced by "
            "build_player_index, or a copy dropped DataFrame.attrs")
    if rate < config.MIN_PLAYER_TEAM_JOIN_RATE:
        sample = df.attrs.get("join_unmatched_sample") or []
        raise ValueError(
            f"player->team join rate {rate:.6f} is below "
            f"{config.MIN_PLAYER_TEAM_JOIN_RATE} over "
            f"{df.attrs.get('join_denominator', 0):,} rows. Unmatched "
            f"(gameId, UPPER(city)|UPPER(name)) keys, up to 10: {sample}")

    # gs36 must be bounded once shrunk. Unshrunk it reaches +/-130.
    lo, hi = float(df.gs36.min()), float(df.gs36.max())
    if not (-10 < lo and hi < 40):
        raise ValueError(f"gs36 out of sane range: [{lo:.1f}, {hi:.1f}]")

    return {
        "player_games": len(df),
        "player_team_join_rate": round(float(rate), 6),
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


def assert_plusminus_boundary(raw_ps: pd.DataFrame,
                              min_season: int = config.MIN_SEASON_PLAYER,
                              verbose: bool = True) -> pd.DataFrame:
    """Run check_plusminus_validity and hold MIN_SEASON_PLAYER to the data.

    Two assertions, one either side of the boundary, because a boundary that is
    only checked from above can be moved down without anything noticing:

    * every season at or after `min_season` clears MIN_PM_VARIES_SHARE
    * every season before it stays under MAX_PM_VARIES_SHARE_PRE

    Measured 2026-11-18 over all 1,639,236 raw player rows: 0.0000 in all 50
    seasons before 1996, min 0.9984 and mean 0.9999 over the 30 from 1996. Both
    thresholds therefore sit either side of a cliff.

    Returns the per-season table so a caller can print or persist it.
    """
    tbl = check_plusminus_validity(raw_ps)
    share = tbl.set_index("season_start")["varies_share"]
    post = share[share.index >= min_season]
    pre = share[share.index < min_season]

    if verbose:
        def band(s):
            if s.empty:
                return "none"
            return f"n={len(s)} min={s.min():.4f} mean={s.mean():.4f} max={s.max():.4f}"
        print(f"  plusMinus varies_share  <{min_season}: {band(pre)}")
        print(f"  plusMinus varies_share >={min_season}: {band(post)}")

    bad_post = post[post < config.MIN_PM_VARIES_SHARE]
    if not bad_post.empty:
        raise ValueError(
            f"plusMinusPoints does not vary across players in "
            f"{len(bad_post)} season(s) at or after {min_season}, so a "
            f"per-player impact metric built there is fabricated. Worst: "
            f"{ {int(k): round(float(v), 4) for k, v in bad_post.sort_values().head(5).items()} } "
            f"against a floor of {config.MIN_PM_VARIES_SHARE}")

    bad_pre = pre[pre > config.MAX_PM_VARIES_SHARE_PRE]
    if not bad_pre.empty:
        raise ValueError(
            f"plusMinusPoints already varies across players in "
            f"{len(bad_pre)} season(s) BEFORE {min_season}, so "
            f"MIN_SEASON_PLAYER is set later than the data requires. Earliest: "
            f"{ {int(k): round(float(v), 4) for k, v in bad_pre.sort_index().head(5).items()} } "
            f"against a ceiling of {config.MAX_PM_VARIES_SHARE_PRE}")
    return tbl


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
