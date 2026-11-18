"""Season-to-date team efficiency.

Honest accounting: added on top of Elo + rest + the player layer, this whole
family moved log loss by -0.0007 with SE 0.0004. It earns its place on the
explanation panels, not on the model's resume. Only D_std_net is fed to the
model; the rest is display.

This permanently replaces the 188 leaking home_season_*/away_season_* columns.
data/processed/team_level_features.csv is never read again -- every row in it is
a completed-full-season aggregate, which is precisely the D3 lookahead.

The discipline is shift(1) BEFORE expanding/rolling, reset at (teamId, season).
"""
from __future__ import annotations

import time

import pandas as pd

from .. import paths
from . import vintage
from .gameframe import SPINE, load_spine

OUT = paths.INTERIM / "team_form.pkl"

EXPANDING_COLS = ["net_rtg", "ortg", "drtg", "eFG", "TOVpct", "ORBpct", "FTr"]

#: Games a team must have PLAYED before the season-to-date expanding mean is
#: defined. Named because two other places need to know it: the serving state
#: has to tell "this season is three games old" apart from "the form layer
#: returned nothing", and only this number separates them.
EXPANDING_MIN_PERIODS = 3

#: Same, for the 10-game rolling point differential.
ROLLING_WINDOW = 10
ROLLING_MIN_PERIODS = 5

#: Form layer verdicts. `classify_form` is the one place that decides which of
#: the three a (std_net, games_played) pair is, so the serving state, the
#: TeamState and the API cannot disagree about it.
FORM_AVAILABLE = "available"
FORM_TOO_FEW_GAMES = "too_few_games"
FORM_EMPTY = "empty"


def classify_form(std_net, games_played,
                  min_games: int = EXPANDING_MIN_PERIODS) -> str:
    """Which of the three states a team's form layer is in.

    A finite std_net is FORM_AVAILABLE. A non-finite one with fewer than
    `min_games` games played is FORM_TOO_FEW_GAMES, which is the honest and
    parity-preserving answer: an early-season training row carried the same NaN
    and the spec imputes it to the declared prior. A non-finite one with
    `min_games` or more games played is FORM_EMPTY, which is a DEFECT: the
    transform above had enough games and still produced nothing, so the form
    layer came back empty and D_std_net would be imputed to 0.0, asserting the
    two teams equal on season-to-date efficiency on the feature with the third
    largest coefficient.
    """
    try:
        v = float(std_net)
    except (TypeError, ValueError):
        v = float("nan")
    if v == v and v not in (float("inf"), float("-inf")):
        return FORM_AVAILABLE
    try:
        n = int(games_played)
    except (TypeError, ValueError):
        n = 0
    return FORM_TOO_FEW_GAMES if n < int(min_games) else FORM_EMPTY


def compute_form(spine: pd.DataFrame) -> pd.DataFrame:
    df = spine.sort_values(["teamId", "season_start", "dt", "gameId"]).reset_index(drop=True)
    g = df.groupby(["teamId", "season_start"], sort=False)

    out = df[["gameId", "teamId", "season_start"]].copy()
    for c in EXPANDING_COLS:
        out[f"std_{c}"] = g[c].transform(
            lambda s: s.shift(1).expanding(min_periods=EXPANDING_MIN_PERIODS).mean())

    out["r10_pd"] = g["point_diff"].transform(
        lambda s: s.shift(1).rolling(ROLLING_WINDOW,
                                     min_periods=ROLLING_MIN_PERIODS).mean())
    out["games_played"] = g.cumcount()
    out["wins_to_date"] = g["win"].transform(lambda s: s.shift(1).cumsum())
    return out


def main():
    print("Computing season-to-date team form...")
    t0 = time.perf_counter()
    spine = load_spine()
    form = compute_form(spine)
    print(f"  rows                  {len(form):,}")
    print(f"  std_net_rtg non-null  {form.std_net_rtg.notna().mean():.4f}")
    print(f"  r10_pd non-null       {form.r10_pd.notna().mean():.4f}")
    vintage.atomic_to_pickle(form, OUT)
    vintage.stamp_stage("team_form", rows=len(form),
                        seconds=time.perf_counter() - t0,
                        inputs=["interim/" + SPINE.name],
                        extra={"written_by": "nba.features.team_form.main"})
    print(f"  wrote {OUT.name}")
    return form


if __name__ == "__main__":
    main()
