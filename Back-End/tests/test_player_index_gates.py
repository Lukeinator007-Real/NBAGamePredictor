"""The two player-index guards that used to be unreachable or uncalled.

1. `validate_player_index` checked `df.teamId.isna().any()` after an INNER
   merge, so teamId was non-null by construction and the check could never
   fire. The real signal, the join rate, was printed and thrown away. It is now
   carried out of `build_player_index` in `DataFrame.attrs` and asserted.

2. `check_plusminus_validity` was written, documented and called from nowhere,
   so the 1996 player era boundary was enforced only by a default argument that
   any caller could override. `assert_plusminus_boundary` now calls it from
   `build_player_index` on the pre-filter frame, with a threshold either side of
   the boundary.

Measured 2026-11-18 on the real file, which is what makes both thresholds safe:
the join rate is exactly 1.000000 over 920,270 rows, and the plusMinus variation
share is 0.0000 in all 50 seasons before 1996 and at least 0.9984 in all 30 from
1996. Nothing here reads that file: every frame is built below.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from nba import config
from nba.features import player_index as pi


# --------------------------------------------------------------------------
# The join rate.
# --------------------------------------------------------------------------

def _index_frame(n=50, rate=1.0, denom=None):
    """A frame shaped like build_player_index's output, with attrs set."""
    rng = np.random.default_rng(7)
    df = pd.DataFrame({
        "personId": np.arange(n),
        "gameId": ["22300001"] * n,
        "dt": pd.Timestamp("2023-10-24"),
        "season_start": 2023,
        "game_class": "2",
        "teamId": 1610612738,
        "firstName": "A", "lastName": "B",
        "minutes": rng.uniform(0, 40, n),
        "played": 1,
        "gs": rng.uniform(0, 25, n),
        "cum_min": rng.uniform(100, 5000, n),
        "career_games": 50,
        "gs36": rng.uniform(5, 20, n),
        "pm36": rng.uniform(-5, 5, n),
        "gs36_post": rng.uniform(5, 20, n),
        "pm36_post": rng.uniform(-5, 5, n),
    })
    df.attrs["join_rate"] = rate
    df.attrs["join_denominator"] = denom if denom is not None else n
    df.attrs["join_unmatched_sample"] = []
    return df


def test_a_full_join_rate_passes_and_is_reported():
    df = _index_frame(rate=1.0)
    stats = pi.validate_player_index(df, spine=None)
    assert stats["player_team_join_rate"] == 1.0


def test_a_join_rate_below_the_floor_is_refused():
    """PINS: the join-rate threshold that replaced the vacuous null check."""
    df = _index_frame(rate=0.97, denom=920_270)
    df.attrs["join_unmatched_sample"] = [("22300002", "BOSTON|CELTICS")]
    assert not df.teamId.isna().any(), (
        "the old check looked at this, and an inner merge makes it always False")
    with pytest.raises(ValueError) as exc:
        pi.validate_player_index(df, spine=None)
    msg = str(exc.value)
    assert "0.970000" in msg
    assert "920,270" in msg
    assert "BOSTON|CELTICS" in msg


def test_a_frame_without_the_measured_rate_is_refused():
    """A copy that dropped attrs must not read as a passing join."""
    df = _index_frame()
    df.attrs.clear()
    with pytest.raises(ValueError) as exc:
        pi.validate_player_index(df, spine=None)
    assert "join_rate" in str(exc.value)


def test_the_floor_sits_below_the_measured_rate():
    assert 0.99 <= config.MIN_PLAYER_TEAM_JOIN_RATE < 1.0


# --------------------------------------------------------------------------
# The 1996 boundary.
# --------------------------------------------------------------------------

def _raw_player_frame(seasons, varies: dict):
    """Raw-shaped player rows. `varies[season]` picks per-player plus-minus."""
    rows = []
    for season in seasons:
        for game in range(4):
            gid = f"2{str(season)[2:]}{game:05d}"
            for team in ("CELTICS", "KNICKS"):
                team_diff = 7 if team == "CELTICS" else -7
                for p in range(5):
                    pm = (team_diff + p) if varies[season] else team_diff
                    rows.append({
                        "personId": hash((team, p)) % 100000,
                        "gameId": gid,
                        "season_start": season,
                        "game_class": "2",
                        "playerteamName": team,
                        "numMinutes": 24.0,
                        "plusMinusPoints": float(pm),
                    })
    return pd.DataFrame(rows)


def test_the_boundary_holds_when_the_data_matches_it():
    """PINS: assert_plusminus_boundary, the call that did not exist."""
    seasons = [1994, 1995, 1996, 1997]
    varies = {1994: False, 1995: False, 1996: True, 1997: True}
    tbl = pi.assert_plusminus_boundary(_raw_player_frame(seasons, varies),
                                       min_season=1996, verbose=False)
    share = tbl.set_index("season_start")["varies_share"]
    assert share.loc[1994] == 0.0
    assert share.loc[1996] == 1.0


def test_a_season_after_the_boundary_without_variation_is_refused():
    """The case the guard exists for: a fabricated per-player impact metric."""
    seasons = [1994, 1996, 1997]
    varies = {1994: False, 1996: True, 1997: False}
    with pytest.raises(ValueError) as exc:
        pi.assert_plusminus_boundary(_raw_player_frame(seasons, varies),
                                     min_season=1996, verbose=False)
    msg = str(exc.value)
    assert "1997" in msg
    assert "fabricated" in msg


def test_a_boundary_set_later_than_the_data_requires_is_refused():
    """The other direction, which a one-sided check would miss."""
    seasons = [1994, 1995, 1996]
    varies = {1994: False, 1995: True, 1996: True}
    with pytest.raises(ValueError) as exc:
        pi.assert_plusminus_boundary(_raw_player_frame(seasons, varies),
                                     min_season=1996, verbose=False)
    assert "1995" in str(exc.value)
    assert "later than the data requires" in str(exc.value)


def test_the_boundary_check_is_actually_wired_into_the_build():
    """A build must not be able to skip the gate by accident.

    `build_player_index` loads through `readers.load_player_stats`, so the call
    is observed by replacing that with a frame the gate must reject.
    """
    seasons = [1994, 1996, 1997]
    varies = {1994: False, 1996: True, 1997: False}
    raw = _raw_player_frame(seasons, varies)
    calls = []

    class Stub:
        @staticmethod
        def load_player_stats():
            calls.append(1)
            return raw

    import nba.features.player_index as mod
    old = mod.readers
    mod.readers = Stub
    try:
        with pytest.raises(ValueError) as exc:
            mod.build_player_index(min_season=1996, verbose=False)
    finally:
        mod.readers = old
    assert calls == [1]
    assert "1997" in str(exc.value)


def test_check_plusminus_validity_is_called_from_the_package():
    """The finding was that it had exactly one reference: its own definition."""
    import inspect
    src = inspect.getsource(pi)
    assert src.count("check_plusminus_validity") >= 2


def test_the_thresholds_straddle_the_measured_cliff():
    assert config.MAX_PM_VARIES_SHARE_PRE < 0.5 < config.MIN_PM_VARIES_SHARE
    assert config.MIN_PM_VARIES_SHARE <= 0.9984
    assert config.MAX_PM_VARIES_SHARE_PRE > 0.0
