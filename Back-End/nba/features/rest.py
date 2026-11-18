"""Rest and schedule density -- purely schedule-derived, known before tipoff.

The clip at 6 days is load-bearing, not cosmetic: the raw effect is
non-monotonic. Home rest of 3 days is worth more than 5+ days (rust), so an
unclipped linear term fits the wrong shape.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

from .. import paths
from . import vintage
from .gameframe import SPINE, load_spine

OUT = paths.INTERIM / "rest.pkl"


def compute_rest(spine: pd.DataFrame) -> pd.DataFrame:
    """Per (teamId, season_start) over the team's own game calendar."""
    df = spine[["gameId", "dt", "season_start", "teamId"]].copy()
    df = df.sort_values(["teamId", "season_start", "dt", "gameId"]).reset_index(drop=True)

    # A back-to-back is a CALENDAR-day concept, not a 24-hour one: a 19:00
    # Monday tipoff followed by a 22:00 Tuesday tipoff is 1.125 raw days apart
    # and is still a back-to-back. Diff the game DATE, keeping the full
    # timestamp for ordering and for the rolling windows below.
    df["game_day"] = df["dt"].dt.normalize()
    grp = df.groupby(["teamId", "season_start"], sort=False)
    # NaN at each season boundary -- a team's opener must not inherit a 200-day gap.
    df["rest_days"] = grp["game_day"].diff().dt.days.astype(float)

    df["rest_c"] = df["rest_days"].clip(lower=0, upper=6).fillna(6.0)
    # rest_days is now whole calendar days, so <= 1 means the previous game was
    # yesterday (1) or earlier the same day (0). Season openers stay False.
    df["b2b"] = (df["rest_days"] <= 1).fillna(False).astype(int)

    # Trailing calendar-day game counts (display-only; measured zero incremental
    # model value once rest and b2b are present, but strong explanation material).
    for win in (4, 7):
        counts = []
        for _, g in df.groupby(["teamId", "season_start"], sort=False):
            s = pd.Series(1, index=pd.DatetimeIndex(g["dt"]))
            # shift(1) semantics: count games strictly BEFORE this one.
            c = s.rolling(f"{win}D").sum().to_numpy() - 1.0
            counts.append(pd.Series(c, index=g.index))
        df[f"games_in_last_{win}"] = pd.concat(counts).sort_index()

    return df[["gameId", "teamId", "rest_days", "rest_c", "b2b",
               "games_in_last_4", "games_in_last_7"]]


def main():
    print("Computing rest / schedule density...")
    t0 = time.perf_counter()
    spine = load_spine()
    rest = compute_rest(spine)

    first = rest.rest_days.isna().sum()
    print(f"  rows                  {len(rest):,}")
    print(f"  season openers (NaN)  {first:,}")
    print(f"  max rest_days         {rest.rest_days.max():.0f}")
    print(f"  b2b rate              {rest.b2b.mean():.4f}")
    assert rest.rest_c.between(0, 6).all(), "rest_c outside [0,6]"
    vintage.atomic_to_pickle(rest, OUT)
    vintage.stamp_stage("rest", rows=len(rest), seconds=time.perf_counter() - t0,
                        inputs=["interim/" + SPINE.name],
                        extra={"written_by": "nba.features.rest.main"})
    print(f"  wrote {OUT.name}")
    return rest


if __name__ == "__main__":
    main()
