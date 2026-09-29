"""Leakage detectors, usable both as a library and from pytest."""
from __future__ import annotations

import numpy as np
import pandas as pd


def constancy_by_group(df: pd.DataFrame, group_cols, value_cols, threshold=0.05):
    """Share of groups in which each column is constant.

    A point-in-time feature evolves game to game within a team-season. A feature
    derived from a COMPLETED-season aggregate is by construction identical for
    every game of that team's season -- so it is constant within the group.

    This must be run TWICE on a wide frame -- once grouped by the home team over
    home columns, once by the away team over away columns. The single-pass form
    silently passes half the leaking columns, because an away-derived column does
    vary across the games of a given HOME team's season.

    An ENTIRELY NULL group is a coverage gap, not a leakage signal, and the two
    must not be conflated: counting all-null groups as "constant" both raises
    false alarms (pre-1996 team-seasons have no player data at all) and could
    mask a real leak behind a coverage number. Null groups are excluded from the
    constancy ratio and reported separately.
    """
    out, nulls = {}, {}
    g = df.groupby(group_cols, sort=False)
    for c in value_cols:
        nun = g[c].nunique(dropna=False)
        populated = g[c].count() > 0
        nulls[c] = float((~populated).mean())
        out[c] = float((nun[populated] <= 1).mean()) if populated.any() else 0.0
    s = pd.Series(out, name="constant_share").sort_values(ascending=False)
    s.attrs["null_group_share"] = nulls
    return s, s[s > threshold]


def as_of_violations(df, as_of_col, tipoff_col):
    """Count rows whose contributing state is dated at or after tipoff."""
    a = pd.to_datetime(df[as_of_col])
    t = pd.to_datetime(df[tipoff_col])
    return int((a > t).sum())
