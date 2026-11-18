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


_GROUP_KEYS = ["teamId", "season_start"]


def _restore_row_order(res: pd.DataFrame | pd.Series) -> pd.DataFrame | pd.Series:
    """Undo the group-major order of a groupby-rolling result.

    GroupBy.expanding and GroupBy.rolling return a frame indexed by
    (*group keys, original position), laid out one group after another. With
    ``sort=False`` and a frame already sorted by the group keys those two orders
    coincide, so dropping the index would happen to work, but relying on that is
    how a later change to the sort silently permutes a feature column. Sorting
    on the positional level makes the row order explicit instead.
    """
    return res.droplevel(_GROUP_KEYS).sort_index()


def compute_form(spine: pd.DataFrame) -> pd.DataFrame:
    """Season-to-date team efficiency, shift(1) before every aggregation.

    SHIFT ONCE, THEN AGGREGATE PER GROUP. The earlier formulation ran
    ``transform(lambda s: s.shift(1).expanding(min_periods=3).mean())``, which
    calls back into Python once per (teamId, season_start) group per column:
    seven columns times roughly 2,900 team-seasons. Shifting every column in one
    vectorised pass and then letting pandas run its own expanding kernel over
    the groups is the same arithmetic in the same order, so it is BIT-IDENTICAL,
    not merely close. Measured on the 99,048-row spine: 2.873 s before, 0.155 s
    after, 18.6x, with every one of the eleven output columns comparing equal
    under a uint64 view of its bits, NaN positions included.

    This matters more than it looks. compute_form is on the training path AND on
    the serving path (`nba/features/state_store.py` calls it to derive
    `std_net_rtg` for a served team), so the two paths have to agree exactly or
    train/serve parity breaks. A cumsum-over-count formulation was measured too:
    4.6x faster, but it disagrees with the shipped values by up to 3.553e-15 on
    std_net_rtg, which is the one column fed to the model. That is a feature
    change, so it was rejected.
    """
    # EXPANDING_COLS is read HERE, not at import time: nba/experiments/inputs.py
    # `pace_form` adds "pace" to the module global around its own call so that
    # the candidate feature goes through this exact shift-then-expand code, and
    # a list captured at import would silently ignore it.
    expanding_cols = list(EXPANDING_COLS)
    shift_cols = expanding_cols + ["point_diff", "win"]

    df = spine.sort_values(["teamId", "season_start", "dt", "gameId"]).reset_index(drop=True)
    g = df.groupby(_GROUP_KEYS, sort=False)

    out = df[["gameId", "teamId", "season_start"]].copy()

    shifted = g[shift_cols].shift(1)
    shifted[_GROUP_KEYS] = df[_GROUP_KEYS]
    gs = shifted.groupby(_GROUP_KEYS, sort=False)

    expanded = _restore_row_order(gs[expanding_cols].expanding(min_periods=3).mean())
    for c in expanding_cols:
        out[f"std_{c}"] = expanded[c].to_numpy()

    rolled = _restore_row_order(gs[["point_diff"]].rolling(10, min_periods=5).mean())
    out["r10_pd"] = rolled["point_diff"].to_numpy()

    out["games_played"] = g.cumcount()
    # GroupBy.cumsum is a transform, not a windowed aggregation: it keeps the
    # caller's index and row order, so it needs no reordering. It also skips
    # NaN, which is what makes the leading shifted row NaN and the rest the
    # running count, exactly as the shift-then-cumsum lambda did.
    out["wins_to_date"] = gs["win"].cumsum().to_numpy()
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
