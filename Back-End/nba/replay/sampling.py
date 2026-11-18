"""Choosing which games to replay, and saying what the choice costs.

A replay has to be cheap enough to run after every change, so it samples. A
sample has a sampling error, and a harness that reports a gap without it is
inviting a reader to chase noise. Three decisions, all recorded in the report.

STRATIFY BY SEASON AND MONTH. The quantities that drive the gap are seasonal:
rest patterns differ between October and April, rotations settle as a season
goes on, and season to date form is undefined early and stable late. A simple
random sample over four seasons can land 40 percent of its draw in one month. A
proportional allocation over (season, month) cells cannot, so the estimate is
both less variable and comparable between runs.

BE DETERMINISTIC AND SAY SO. The sample is a pure function of the eligible
population, the size and the seed, and the report carries a fingerprint of the
drawn game ids. Two reports may only be compared directly when that
fingerprint matches, because a gap that moved by 0.001 between two different
samples has said nothing. The fingerprint is how a reader can tell.

EXCLUDE WHAT CANNOT BE REPLAYED HONESTLY, AND COUNT IT. Every exclusion below
narrows what the headline number describes, so each one is counted and named in
the report rather than quietly applied.
"""
from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd

from .. import config
from ..features.gameframe import to_game_frame

#: A team needs some games behind it before its state is substantive: season to
#: date net rating needs 3 for `team_form`'s expanding mean and the 10 game
#: rolling mean needs 5, and the rotation rollup's 5 game windows need to be
#: full. Below this the state is mostly imputed priors on BOTH paths, so those
#: games would dilute the gap towards zero while looking like coverage.
DEFAULT_MIN_GAMES_PLAYED = 10

#: Why a game was left out. The report prints these verbatim.
EXCLUSION_REASONS = {
    "not_regular_season": (
        "the model is trained on regular season games only, and the training "
        "replay covers the same population, so a playoff or play in game "
        "would be compared out of distribution on both sides"),
    "outside_window": "outside the requested season or date window",
    "too_few_games_played": (
        "one or both sides had fewer than the minimum games played in the "
        "season before tipoff, so most of the state would be an imputed prior "
        "on both paths and the game would dilute the gap towards zero"),
    "two_games_same_day": (
        "a side has another game on the tipoff date, so a cutoff at midnight "
        "at the start of that date would not be that side's own game boundary"),
}


def _games_played_before(spine: pd.DataFrame) -> pd.DataFrame:
    """Per team game, how many games that team had already played that season.

    `team_form.compute_form` derives the same quantity with the same grouping
    and the same sort; this is the gameId keyed version of it, used only to
    choose a sample.
    """
    df = spine[["gameId", "teamId", "season_start", "dt"]].copy()
    df = df.sort_values(["teamId", "season_start", "dt", "gameId"])
    df["games_played_before"] = df.groupby(["teamId", "season_start"],
                                           sort=False).cumcount()
    return df


def eligible_games(spine: pd.DataFrame, seasons=None, date_from=None,
                   date_to=None, min_games_played: int = DEFAULT_MIN_GAMES_PLAYED,
                   regular_only: bool = True):
    """The population a sample may be drawn from, plus the exclusion tally.

    Returns `(candidates, excluded)`. `candidates` is one row per game with
    `gameId`, `dt`, `season_start`, `game_class`, `h_teamId`, `a_teamId`,
    `h_win` and the two sides' games played counts. `excluded` maps a key of
    `EXCLUSION_REASONS` to the number of games it removed, counted in the order
    the filters are applied so the numbers sum to the games considered.
    """
    games = to_game_frame(spine)
    excluded = {}

    n0 = len(games)
    if regular_only:
        games = games.loc[games.game_class == config.CLASS_REGULAR]
        excluded["not_regular_season"] = int(n0 - len(games))

    n1 = len(games)
    if seasons:
        wanted = {int(s) for s in seasons}
        games = games.loc[games.season_start.isin(wanted)]
    if date_from is not None:
        games = games.loc[games.dt >= pd.Timestamp(date_from)]
    if date_to is not None:
        games = games.loc[games.dt <= pd.Timestamp(date_to)]
    excluded["outside_window"] = int(n1 - len(games))

    gp = _games_played_before(spine)
    for side, prefix in (("h_teamId", "h"), ("a_teamId", "a")):
        merged = games.merge(
            gp[["gameId", "teamId", "games_played_before"]]
            .rename(columns={"teamId": side,
                             "games_played_before": prefix + "_games_played"}),
            on=["gameId", side], how="left", validate="one_to_one")
        games = merged

    n2 = len(games)
    enough = ((games.h_games_played >= int(min_games_played))
              & (games.a_games_played >= int(min_games_played)))
    games = games.loc[enough.fillna(False)]
    excluded["too_few_games_played"] = int(n2 - len(games))

    # A midnight cutoff is only that side's own game boundary when the side does
    # not also play earlier on the tipoff date. Measured on the shipped spine
    # this removes nothing, but it is asserted rather than assumed.
    per_team_day = (spine.assign(day=spine.dt.dt.normalize())
                    .groupby(["teamId", "day"], sort=False).size()
                    .rename("games_that_day").reset_index())
    doubles = per_team_day.loc[per_team_day.games_that_day > 1]
    n3 = len(games)
    if len(doubles) and len(games):
        bad = set(zip(doubles.teamId.astype(int), doubles.day))
        day = games.dt.dt.normalize()
        hit = np.array([((h, d) in bad) or ((a, d) in bad) for h, a, d in
                        zip(games.h_teamId.astype(int),
                            games.a_teamId.astype(int), day)], dtype=bool)
        games = games.loc[~hit]
    excluded["two_games_same_day"] = int(n3 - len(games))

    games = games.sort_values(["dt", "gameId"]).reset_index(drop=True)
    games["gameId"] = games.gameId.astype(str)
    games["month"] = games.dt.dt.month.astype(int)
    return games, excluded


def _allocate(sizes, n: int) -> list:
    """Proportional allocation with largest remainders. Sums to exactly `n`."""
    total = int(sum(sizes))
    if total <= 0 or n <= 0:
        return [0] * len(sizes)
    n = min(int(n), total)
    exact = [n * s / total for s in sizes]
    base = [int(np.floor(v)) for v in exact]
    # No cell may be allocated more than it holds.
    base = [min(b, s) for b, s in zip(base, sizes)]
    left = n - sum(base)
    order = sorted(range(len(sizes)), key=lambda i: (-(exact[i] - np.floor(exact[i])),
                                                     -sizes[i], i))
    i = 0
    while left > 0 and any(b < s for b, s in zip(base, sizes)):
        idx = order[i % len(order)]
        if base[idx] < sizes[idx]:
            base[idx] += 1
            left -= 1
        i += 1
        if i > 8 * len(order) + n:          # cannot happen; never loop forever
            break
    return base


def stratified_sample(candidates: pd.DataFrame, n: int, seed: int = 0):
    """Draw `n` games, allocated proportionally over (season, month) cells.

    Returns `(sample, strata)`. `sample` is the drawn rows in chronological
    order. `strata` is one record per cell with its population and the number
    drawn, which is what lets a reader see that the draw actually spread.

    Deterministic: each cell's draw uses a seed derived from the global seed and
    the cell's own key, so the same request gives the same games and a change in
    one cell does not reshuffle the others.
    """
    if candidates is None or len(candidates) == 0:
        return candidates, []
    keys = list(candidates.groupby(["season_start", "month"], sort=True).groups.items())
    sizes = [len(idx) for _, idx in keys]
    quota = _allocate(sizes, n)

    picked = []
    strata = []
    for (key, idx), size, want in zip(keys, sizes, quota):
        season, month = int(key[0]), int(key[1])
        if want > 0:
            cell_seed = int(hashlib.sha256(
                f"{int(seed)}|{season}|{month}".encode("utf-8")
            ).hexdigest()[:12], 16)
            rng = np.random.default_rng(cell_seed)
            chosen = rng.choice(np.asarray(idx), size=want, replace=False)
            picked.extend(chosen.tolist())
        strata.append({"season": season, "month": month,
                       "population": int(size), "drawn": int(want)})
    sample = candidates.loc[sorted(picked)].sort_values(["dt", "gameId"])
    return sample.reset_index(drop=True), strata


def sample_fingerprint(game_ids, seed: int) -> str:
    """A short, stable id for a drawn sample.

    Two reports are only directly comparable when this matches: a headline that
    moved by 0.001 between two different samples has measured nothing. The
    report prints it so a reader can check rather than assume.
    """
    blob = "|".join(sorted(str(g) for g in game_ids)) + f"#seed={int(seed)}"
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]
