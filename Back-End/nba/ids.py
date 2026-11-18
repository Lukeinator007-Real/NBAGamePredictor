"""gameId decoding and safe timestamp parsing.

Two facts drive this module, both measured on the full 72,304-game file:

1. `gameId` is the authoritative source of both season and game class.
   Deriving season from the date is wrong for 62.7% of games and breaks
   outright on the 2020 COVID bubble.
2. `pd.to_datetime` raises "Mixed timezones detected" on this data: 46 rows
   across 2 gameIds carry a UTC offset while the rest are naive.
"""
import numpy as np
import pandas as pd

from . import config


def decode_gameid(game_id):
    """Decode gameId -> (season_start, game_class).

    Layout (8 chars, zero-padded):
        [0]   game class: 1 preseason, 2 regular, 4 playoff, 5 play-in, 6 cup final
        [1:3] season START year, two digits: yy>=46 -> 1900+yy, else 2000+yy
        [3:]  sequence within the season

    Returns a (season_start:int64, game_class:object) tuple of Series.
    """
    s = pd.Series(game_id).astype(str).str.strip().str.zfill(8)
    game_class = s.str[0]
    yy = pd.to_numeric(s.str[1:3], errors="coerce")
    season_start = np.where(yy >= 46, 1900 + yy, 2000 + yy)
    season_start = pd.Series(season_start, index=s.index).astype("Int64")
    return season_start, game_class


def parse_dt(values):
    """Parse NBA timestamps to naive local datetimes.

    Truncating to the first 19 chars drops the offset on the 46 offset-bearing
    rows, keeping every game on its local wall clock. Using utc=True instead
    would shift only those 2 games by 4-5h and corrupt their rest-day diffs.
    """
    s = pd.Series(values).astype(str).str.slice(0, 19)
    return pd.to_datetime(s, format="ISO8601", errors="coerce")


def attach_ids(df, game_id_col="gameId", date_col=None, copy=True):
    """Add season_start / game_class (and parsed `dt`) to a frame in place-ish.

    `copy=False` adds the columns to the caller's own frame instead of to a
    copy. It exists for one caller, `nba.ingest.readers`, where the frame was
    just read from disk and nothing else holds a reference: copying a 713 MB
    player frame to add three columns was 527 MB of the measured read peak
    (1,108 MB with the copy, 581 MB without). Every other caller should leave
    this alone, because the copy is what stops a feature module from quietly
    mutating a frame it was handed.
    """
    out = df.copy() if copy else df
    season_start, game_class = decode_gameid(out[game_id_col])
    out["season_start"] = season_start.values
    out["game_class"] = game_class.values
    if date_col is not None and date_col in out.columns:
        out["dt"] = parse_dt(out[date_col]).values
    return out


def is_competitive(game_class):
    """Boolean mask: real games only (excludes preseason and exhibitions)."""
    return pd.Series(game_class).isin(config.COMPETITIVE_CLASSES)


def canonical_gameid(values):
    """One canonical string form for a gameId: stripped, zero-padded to 8.

    The delete half of the delta's delete-then-insert compares the base and the
    delta gameId columns. Both sides reach that comparison through
    ``astype(str)``, so the match depends on pandas inferring the same dtype for
    the same id in two different files: an int64 column gives "22400061" and an
    object column carrying a quoted or space-padded value gives something else,
    and the row then fails to delete and duplicates instead. Normalising both
    sides removes the dtype from the comparison.
    """
    s = pd.Series(values).astype(str).str.strip()
    return s.str.zfill(8)


def decode_minutes(values):
    """Decode PlayerStatistics.numMinutes, which is MM.SS from season 2024.

    floor(m) + (m-floor(m))*100/60 is the identity on integers, so it is safe to
    apply unconditionally to player minutes. NEVER apply it to
    TeamStatistics.numMinutes, which is a clean integer team total.

    The boundary is season 2024, not 2021: the fractional share of non-null
    numMinutes is 0.0000 in 2021, 2022 and 2023, 0.9726 in 2024 and 0.9786 in
    2025, with zero non-integer values in the 1,346,319 non-null rows before
    2021. See the measurement recorded at config.MMSS_FIRST_SEASON.

    Guards on measured pathologies: 3 negatives (min -5.0), 9 values >70 (max 96.0).
    NaN is preserved. It is the DNP marker and callers distinguish it from 0.
    """
    m = pd.to_numeric(pd.Series(values), errors="coerce")
    whole = np.floor(m)
    decoded = whole + (m - whole) * 100.0 / 60.0
    return decoded.clip(lower=0.0, upper=70.0)
