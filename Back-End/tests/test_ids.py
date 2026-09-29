"""Locks in the measured ground truth about gameId, dates and minutes.

Every constant here was measured on the full raw files. If one of these fails,
the data changed underneath us -- investigate before relaxing the test.
"""
import numpy as np
import pandas as pd
import pytest

from nba import config, paths
from nba.ids import decode_gameid, decode_minutes, parse_dt


# ---------- pure unit tests (no file IO) ----------

def test_decode_gameid_century_split():
    season, klass = decode_gameid(["21500001", "24600001", "10400001", "42100001"])
    assert list(season) == [2015, 1946, 2004, 2021]
    assert list(klass) == ["2", "2", "1", "4"]


def test_decode_gameid_handles_short_ids_by_zfill():
    season, klass = decode_gameid([21500001, "0021500001"[-8:]])
    assert list(season) == [2015, 2015]


def test_parse_dt_survives_mixed_offsets():
    """46 rows in the raw data carry a UTC offset; plain to_datetime raises."""
    s = ["2025-10-06 20:00:00-04:00", "2025-10-07 19:30:00", "2020-08-01 13:00:00"]
    out = parse_dt(s)
    assert out.isna().sum() == 0
    assert out.dt.tz is None
    # The offset row keeps its LOCAL wall clock -- not shifted to UTC.
    assert out.iloc[0] == pd.Timestamp("2025-10-06 20:00:00")


def test_decode_minutes_identity_on_integers():
    out = decode_minutes([0.0, 12.0, 36.0, 48.0])
    assert np.allclose(out.values, [0.0, 12.0, 36.0, 48.0])


def test_decode_minutes_mmss():
    # 30.30 means 30 minutes 30 seconds -> 30.5
    out = decode_minutes([30.30, 12.06])
    assert out.iloc[0] == pytest.approx(30.5, abs=1e-9)
    assert out.iloc[1] == pytest.approx(12.1, abs=1e-9)


def test_decode_minutes_clips_pathologies():
    out = decode_minutes([-5.0, 96.0, np.nan])
    assert out.iloc[0] == 0.0
    assert out.iloc[1] == 70.0
    assert pd.isna(out.iloc[2])          # NaN is the DNP marker; must survive


# ---------- guard tests ----------

def test_assert_writable_blocks_raw_and_processed():
    for bad in [paths.RAW / "x.csv", paths.PROCESSED / "y.csv", paths.RAW, paths.LEGACY_ENGINEERED]:
        with pytest.raises(PermissionError):
            paths.assert_writable(bad)


def test_assert_writable_allows_derived_locations():
    for ok in [paths.INTERIM / "a.pkl", paths.ARTIFACTS / "b" / "c.json", paths.DELTA / "d.csv"]:
        assert paths.assert_writable(ok) is not None


def test_guard_is_not_fooled_by_sibling_prefix():
    """`data/raw_backup` must NOT be treated as inside `data/raw`."""
    assert not paths.is_protected(paths.DATA / "raw_backup" / "f.csv")


# ---------- measured ground truth against the real files ----------

pytestmark_files = pytest.mark.skipif(
    not (paths.RAW / "Games.csv").exists(), reason="raw data not present"
)


@pytestmark_files
def test_games_file_ground_truth():
    g = pd.read_csv(paths.RAW / "Games.csv", usecols=["gameId", "gameDateTimeEst"], low_memory=False)
    assert len(g) == 72304, f"expected 72,304 games, got {len(g)}"

    ids = g["gameId"].astype(str).str.strip().str.zfill(8)
    assert (ids.str.len() == 8).all()

    season, klass = decode_gameid(g["gameId"])
    counts = klass.value_counts().to_dict()
    assert counts == {"2": 65957, "4": 4441, "1": 1873, "5": 31, "6": 2}, counts

    dt = parse_dt(g["gameDateTimeEst"])
    assert dt.isna().sum() == 0, "parse_dt produced NaT on Games.csv"

    # A known season: 2015-16 regular season is 1,230 games spanning Oct-Apr.
    m = (season == 2015) & (klass == "2")
    assert int(m.sum()) == 1230, int(m.sum())
    assert str(dt[m].min().date()) == "2015-10-27"
    assert str(dt[m].max().date()) == "2016-04-13"


@pytestmark_files
def test_date_year_is_wrong_for_most_games():
    """Documents WHY we never derive season from the date."""
    g = pd.read_csv(paths.RAW / "Games.csv", usecols=["gameId", "gameDateTimeEst"], low_memory=False)
    season, _ = decode_gameid(g["gameId"])
    year = parse_dt(g["gameDateTimeEst"]).dt.year
    agreement = (year == season).mean()
    assert agreement < 0.40, f"date-year agreed {agreement:.3f} -- unexpectedly high"


@pytestmark_files
def test_placeholder_games_are_identifiable():
    """The 2 zero-score placeholder games carry a fabricated winner."""
    g = pd.read_csv(paths.RAW / "Games.csv",
                    usecols=["gameId", "homeScore", "awayScore"], low_memory=False)
    bad = g[(g.homeScore <= 0) & (g.awayScore <= 0)]
    assert set(bad.gameId.astype(str)) == {"22400627", "22400988"}, set(bad.gameId.astype(str))
