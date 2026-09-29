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

import pandas as pd

from .. import paths
from .gameframe import load_spine

OUT = paths.INTERIM / "team_form.pkl"

EXPANDING_COLS = ["net_rtg", "ortg", "drtg", "eFG", "TOVpct", "ORBpct", "FTr"]


def compute_form(spine: pd.DataFrame) -> pd.DataFrame:
    df = spine.sort_values(["teamId", "season_start", "dt", "gameId"]).reset_index(drop=True)
    g = df.groupby(["teamId", "season_start"], sort=False)

    out = df[["gameId", "teamId", "season_start"]].copy()
    for c in EXPANDING_COLS:
        out[f"std_{c}"] = g[c].transform(
            lambda s: s.shift(1).expanding(min_periods=3).mean())

    out["r10_pd"] = g["point_diff"].transform(
        lambda s: s.shift(1).rolling(10, min_periods=5).mean())
    out["games_played"] = g.cumcount()
    out["wins_to_date"] = g["win"].transform(lambda s: s.shift(1).cumsum())
    return out


def main():
    print("Computing season-to-date team form...")
    spine = load_spine()
    form = compute_form(spine)
    print(f"  rows                  {len(form):,}")
    print(f"  std_net_rtg non-null  {form.std_net_rtg.notna().mean():.4f}")
    print(f"  r10_pd non-null       {form.r10_pd.notna().mean():.4f}")
    paths.assert_writable(OUT); form.to_pickle(OUT)
    print(f"  wrote {OUT.name}")
    return form


if __name__ == "__main__":
    main()
