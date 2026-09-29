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


def attach_ids(df, game_id_col="gameId", date_col=None):
    """Add season_start / game_class (and parsed `dt`) to a frame in place-ish."""
    out = df.copy()
    season_start, game_class = decode_gameid(out[game_id_col])
    out["season_start"] = season_start.values
    out["game_class"] = game_class.values
    if date_col is not None and date_col in out.columns:
        out["dt"] = parse_dt(out[date_col]).values
    return out


def is_competitive(game_class):
    """Boolean mask: real games only (excludes preseason and exhibitions)."""
    return pd.Series(game_class).isin(config.COMPETITIVE_CLASSES)


def decode_minutes(values):
    """Decode PlayerStatistics.numMinutes, which is MM.SS from season 2021.

    floor(m) + (m-floor(m))*100/60 is the identity on integers, so it is safe to
    apply unconditionally to player minutes. NEVER apply it to
    TeamStatistics.numMinutes, which is a clean integer team total.

    Guards on measured pathologies: 3 negatives (min -5.0), 9 values >70 (max 96.0).
    NaN is preserved -- it is the DNP marker and callers distinguish it from 0.
    """
    m = pd.to_numeric(pd.Series(values), errors="coerce")
    whole = np.floor(m)
    decoded = whole + (m - whole) * 100.0 / 60.0
    return decoded.clip(lower=0.0, upper=70.0)
