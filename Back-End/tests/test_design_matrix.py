"""nba/features/design_matrix.py: the keep audit, and one build per frame.

Two defects, both of which were silent by construction:

1. `matrix_from_frame` clears a bit in a `keep` mask for every row whose
   REQUIRED features could not be built, and both callers then did `df.loc[keep]`
   and reported nothing. A delta missing a column NaN-fills its rows, those rows
   raise FeatureUnavailable, and the games disappear from training and from the
   published sample size with no message. The measured drop on the real frame is
   0 of 49,524, which is exactly why asserting it is free.
2. The matrix was built three times per training run on the same frame and the
   same spec, at a measured 1.048 s each.

Everything here builds its own frames, so nothing reads the interim pickles.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from nba.features import design_matrix as dm
from nba.features.assemble import FeatureUnavailable, matrix_from_frame
from nba.features.spec import default_spec

SPEC = default_spec()

#: Every column `context_from_row` reads, for one side.
_SIDE = {
    "teamId": 1610612738, "games_played": 20, "rest_c": 2.0, "b2b": 0,
    "std_net_rtg": 3.5, "talent": 12.0, "pm_weighted": 1.5, "avail_share": 0.9,
    "n_rot": 9.0, "hhi": 0.14, "continuity_norm": 0.8,
}


def one_row(game_id="22300001", **over):
    row = {"gameId": game_id, "dt": pd.Timestamp("2023-10-24 19:30:00"),
           "season_start": 2023, "game_class": "2", "h_win": 1,
           "elo_home": 1550.0, "elo_away": 1500.0, "elo_p": 0.57}
    for side in ("h", "a"):
        for k, v in _SIDE.items():
            row[f"{side}_{k}"] = v
    row["a_teamId"] = 1610612752
    row.update(over)
    return row


def frame(n=8, **over):
    return pd.DataFrame([one_row(f"223000{i:02d}", **over) for i in range(n)])


@pytest.fixture(autouse=True)
def fresh_cache():
    dm.clear_cache()
    yield
    dm.clear_cache()


# --------------------------------------------------------------------------
# The keep audit.
# --------------------------------------------------------------------------

def test_a_clean_frame_drops_nothing_and_reports_it(capsys):
    df = frame()
    X, keep = dm.matrix_for(df, SPEC, label="clean")
    assert keep.all()
    assert X.shape == (len(df), len(SPEC.features))
    out = capsys.readouterr().out
    assert "dropped 0" in out


def test_a_row_with_an_unbuildable_required_feature_is_refused_loudly():
    """PINS: the keep-mask assertion.

    D_rest is REQUIRED, so a NaN rest_c makes the row unbuildable. Before this,
    the row vanished from training with no message. Now it raises, and the
    message names the count and the feature.
    """
    df = frame(4)
    df.loc[2, "h_rest_c"] = np.nan

    # the underlying builder still drops it silently
    _X, keep = matrix_from_frame(df, SPEC)
    assert int(keep.sum()) == 3

    with pytest.raises(FeatureUnavailable) as exc:
        dm.matrix_for(df, SPEC, label="one bad row")
    msg = str(exc.value)
    assert "1 of 4 rows" in msg
    assert "D_rest" in msg


def test_dropping_rows_can_be_opted_into_explicitly():
    df = frame(4)
    df.loc[2, "h_rest_c"] = np.nan
    X, keep = dm.matrix_for(df, SPEC, require_all_rows=False, verbose=False)
    assert int(keep.sum()) == 3
    assert X.shape[0] == 4


def test_the_audit_names_which_feature_was_unavailable():
    df = frame(6)
    df.loc[1, "a_rest_c"] = np.nan
    df.loc[4, "a_rest_c"] = np.nan
    _X, keep = matrix_from_frame(df, SPEC)
    reasons = dm.unavailable_reasons(df, SPEC, keep)
    assert sum(reasons.values()) == 2
    assert any("D_rest" in msg for msg in reasons)


def test_an_impute_prior_feature_does_not_drop_a_row():
    """Only a REQUIRED feature drops a row, and the audit must agree."""
    df = frame(3)
    df.loc[0, "h_std_net_rtg"] = np.nan          # IMPUTE_PRIOR
    _X, keep = matrix_from_frame(df, SPEC)
    assert keep.all(), "an IMPUTE_PRIOR feature must not drop a row"
    assert dm.audit_keep(df, SPEC, keep, verbose=False) == 0


def test_audit_keep_returns_the_dropped_count():
    df = frame(5)
    df.loc[0, "h_rest_c"] = np.nan
    _X, keep = matrix_from_frame(df, SPEC)
    assert dm.audit_keep(df, SPEC, keep, require_all_rows=False, verbose=False) == 1


# --------------------------------------------------------------------------
# One build per (frame content, spec).
# --------------------------------------------------------------------------

def test_the_same_frame_and_spec_build_once():
    """PINS: the matrix cache. Three calls, one build, identical arrays."""
    df = frame(12)
    X1, k1 = dm.matrix_for(df, SPEC, verbose=False)
    X2, k2 = dm.matrix_for(df, SPEC, verbose=False)
    X3, k3 = dm.matrix_for(df, SPEC, verbose=False)
    assert dm.STATS == {"builds": 1, "hits": 2}
    assert X2 is X1 and X3 is X1
    assert k2 is k1 and k3 is k1


def test_the_cached_matrix_equals_an_uncached_build_bit_for_bit():
    df = frame(12)
    X_cached, k_cached = dm.matrix_for(df, SPEC, verbose=False)
    X_plain, k_plain = matrix_from_frame(df, SPEC)
    assert (X_cached.view(np.uint64) == X_plain.view(np.uint64)).all()
    assert np.array_equal(k_cached, k_plain)


def test_a_different_frame_is_a_different_key():
    dm.matrix_for(frame(8), SPEC, verbose=False)
    dm.matrix_for(frame(9), SPEC, verbose=False)
    assert dm.STATS["builds"] == 2
    assert dm.STATS["hits"] == 0


def test_a_mutated_frame_is_rebuilt_not_served_from_the_cache():
    """The cache is content addressed, so an in-place edit cannot be stale."""
    df = frame(6)
    X1, _ = dm.matrix_for(df, SPEC, verbose=False)
    df.loc[3, "elo_home"] = 1700.0
    X2, _ = dm.matrix_for(df, SPEC, verbose=False)
    assert dm.STATS["builds"] == 2
    assert X2[3, 0] != X1[3, 0]


def test_an_equal_but_distinct_frame_hits_the_cache():
    a, b = frame(7), frame(7)
    assert a is not b
    dm.matrix_for(a, SPEC, verbose=False)
    dm.matrix_for(b, SPEC, verbose=False)
    assert dm.STATS == {"builds": 1, "hits": 1}


def test_a_different_spec_is_a_different_key():
    df = frame(6)
    wide = default_spec(with_continuity=True)
    dm.matrix_for(df, SPEC, verbose=False)
    dm.matrix_for(df, wide, verbose=False)
    assert dm.STATS["builds"] == 2
    assert dm.frame_digest(df) == dm.frame_digest(df)
    assert dm.spec_digest(SPEC) != dm.spec_digest(wide)


def test_use_cache_false_always_builds():
    df = frame(6)
    dm.matrix_for(df, SPEC, use_cache=False, verbose=False)
    dm.matrix_for(df, SPEC, use_cache=False, verbose=False)
    assert dm.STATS == {"builds": 2, "hits": 0}


def test_the_cache_is_bounded():
    for n in range(dm._MAX_ENTRIES + 3):
        dm.matrix_for(frame(4 + n), SPEC, verbose=False)
    assert len(dm._CACHE) <= dm._MAX_ENTRIES


def test_column_order_change_changes_the_digest():
    df = frame(5)
    flipped = df[list(df.columns)[::-1]]
    assert dm.frame_digest(df) != dm.frame_digest(flipped)


def test_clear_cache_resets_the_counters():
    dm.matrix_for(frame(4), SPEC, verbose=False)
    assert dm.STATS["builds"] == 1
    dm.clear_cache()
    assert dm.STATS == {"builds": 0, "hits": 0}
    assert dm._CACHE == {}
