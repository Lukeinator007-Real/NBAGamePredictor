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


#: (state date column, tipoff column) per side of a wide training frame.
#: `assemble._side_frame` carries the team-game date through as `h_dt` and
#: `a_dt`, and `assemble._state_from_row` sets each `TeamState.as_of` to it, so
#: these two columns ARE the as_of the architecture plan's step 9 invariant
#: talks about: "every TeamState carries as_of and the builder asserts every
#: contributing source record is strictly earlier".
TRAINING_AS_OF_PAIRS = (("h_dt", "dt"), ("a_dt", "dt"))


def training_frame_as_of_report(df, pairs=TRAINING_AS_OF_PAIRS):
    """Per-side as_of violation counts for a wide training frame, plus n.

    WHY THIS WRAPPER EXISTS. `as_of_violations` above was written for the check
    `docs/ARCHITECTURE_PLAN.md` step 9 specified and then called from nowhere
    for two review rounds. A detector nothing calls is not a control, it is a
    comment with a test. This is the one-call form, so the trainer and
    `tests/test_no_leakage.py` run the same thing rather than each assembling
    the column names for themselves.

    `rows` is in the report on purpose: zero violations over zero rows is the
    answer a silently emptied frame gives, and it is not the same answer.
    """
    report = {"rows": int(len(df)), "violations": {}}
    for as_of_col, tipoff_col in pairs:
        if as_of_col not in df.columns or tipoff_col not in df.columns:
            report["violations"][as_of_col] = None   # the column is not there
            continue
        report["violations"][as_of_col] = as_of_violations(df, as_of_col,
                                                           tipoff_col)
    report["clean"] = (report["rows"] > 0
                       and all(v == 0 for v in report["violations"].values()))
    return report
