"""The ONLY module permitted to read data/raw and data/processed.

Two rules make this the single ingress point:

* usecols is always an explicit ALLOWLIST. A blocklist is how the 2024-only
  "rich detail" columns (benchPoints, pointsInThePaint, ...) creep back in and
  silently become 98%-null model features.
* Reads are base + delta. The frozen originals under data/raw are the base
  layer and are opened read-only forever. If data/updates/delta/CURRENT exists,
  its rows REPLACE the base rows at gameId granularity (delete-then-insert),
  because upsert-only dedup cannot express a removed row and would strand stale
  player rows indefinitely.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .. import config, paths
from ..ids import attach_ids, canonical_gameid, parse_dt

# --- Explicit allowlists -----------------------------------------------------

GAMES_COLS = [
    "gameId", "gameDateTimeEst", "hometeamCity", "hometeamName", "hometeamId",
    "awayteamCity", "awayteamName", "awayteamId", "homeScore", "awayScore",
    "winner", "gameType", "attendance", "arenaId",
]

TEAM_COLS = [
    "gameId", "gameDateTimeEst", "teamCity", "teamName", "teamId",
    "opponentTeamCity", "opponentTeamName", "opponentTeamId",
    "home", "win", "teamScore", "opponentScore",
    "assists", "blocks", "steals",
    "fieldGoalsAttempted", "fieldGoalsMade",
    "threePointersAttempted", "threePointersMade",
    "freeThrowsAttempted", "freeThrowsMade",
    "reboundsDefensive", "reboundsOffensive", "reboundsTotal",
    "foulsPersonal", "turnovers", "plusMinusPoints", "numMinutes",
]

PLAYER_COLS = [
    "personId", "firstName", "lastName", "gameId", "gameDateTimeEst",
    "playerteamCity", "playerteamName", "numMinutes",
    "points", "assists", "blocks", "steals",
    "fieldGoalsAttempted", "fieldGoalsMade",
    "threePointersAttempted", "threePointersMade",
    "freeThrowsAttempted", "freeThrowsMade",
    "reboundsDefensive", "reboundsOffensive",
    "foulsPersonal", "turnovers", "plusMinusPoints",
]

# --- Explicit dtypes --------------------------------------------------------
#
# WHY THESE EXIST, and why they are not a tuning knob.
#
# `low_memory=False` makes pandas read every row of a file before it infers a
# single dtype, so parsing the 318 MB PlayerStatistics.csv peaked at 1,637 MB of
# working set to produce a 713 MB frame. On a small machine that is not slow, it
# is a MemoryError. Stating the dtype removes the inference pass: measured on
# this machine, 2.28 s and a 413 MB peak against 12.47 s and 1,637 MB, for a
# frame that is identical column for column and bit for bit (verified with
# `.equals()` on all three files, and a uint64 view comparison on every float
# column, so the NaN positions and payloads match too).
#
# EVERY VALUE HERE IS A MEASUREMENT, not a preference: it is the dtype pandas
# infers from the current file, recorded. Scores are int64 and the box score
# counts are float64 because that is what the data is, nulls and all. Narrowing
# any of these to a smaller width would change a feature value and break
# train/serve parity, so do not "optimise" them.
#
# The one behaviour change: a future file with a NULL in a column pinned to
# int64 now raises instead of quietly widening to float64. That is the same
# bargain as the usecols allowlist above, and _read_base turns the raise into a
# message that names the file and the column.
_GAMES_DTYPES = {
    "gameId": "int64", "hometeamId": "int64", "awayteamId": "int64",
    "homeScore": "int64", "awayScore": "int64", "winner": "int64",
    "attendance": "float64", "arenaId": "float64",
}
_TEAM_DTYPES = {
    "gameId": "int64", "teamId": "int64", "opponentTeamId": "int64",
    "home": "int64", "win": "int64",
    "teamScore": "int64", "opponentScore": "int64",
    **{c: "float64" for c in (
        "assists", "blocks", "steals",
        "fieldGoalsAttempted", "fieldGoalsMade",
        "threePointersAttempted", "threePointersMade",
        "freeThrowsAttempted", "freeThrowsMade",
        "reboundsDefensive", "reboundsOffensive", "reboundsTotal",
        "foulsPersonal", "turnovers", "plusMinusPoints", "numMinutes")},
}
_PLAYER_DTYPES = {
    "personId": "int64", "gameId": "int64",
    **{c: "float64" for c in (
        "numMinutes", "points", "assists", "blocks", "steals",
        "fieldGoalsAttempted", "fieldGoalsMade",
        "threePointersAttempted", "threePointersMade",
        "freeThrowsAttempted", "freeThrowsMade",
        "reboundsDefensive", "reboundsOffensive",
        "foulsPersonal", "turnovers", "plusMinusPoints")},
}
#: Keyed by the stem of the source file. Text columns are deliberately absent:
#: pandas infers its own string dtype for them and pinning it here would couple
#: the reader to a pandas release.
RAW_DTYPES = {
    "Games": _GAMES_DTYPES,
    "TeamStatistics": _TEAM_DTYPES,
    "PlayerStatistics": _PLAYER_DTYPES,
}

_DELTA_POINTER = paths.DELTA / "CURRENT"


def _read_base(filename: str, usecols: list[str]) -> pd.DataFrame:
    path = paths.RAW / filename
    if not path.exists():
        raise FileNotFoundError(f"Required source file missing: {path}")
    dtypes = RAW_DTYPES[Path(filename).stem]
    try:
        return pd.read_csv(path, usecols=usecols, dtype=dtypes)
    except ValueError as exc:
        raise ValueError(
            f"{path.name} does not match the recorded dtypes for its columns: "
            f"{exc}\nThese dtypes are what pandas infers from the frozen "
            "originals, pinned so the read does not need an inference pass over "
            "the whole file. A column that has gained a null, or text where a "
            "number belongs, lands here. Fix the data, or re-measure and update "
            "RAW_DTYPES in this module, which is a feature-moving change."
        ) from exc


def _apply_delta(base: pd.DataFrame, stem: str, usecols: list[str]) -> pd.DataFrame:
    """Delete-then-insert at gameId granularity. No-op when no delta is staged.

    WHAT COMPOSING WOULD HAVE TO MEAN, for whoever writes the fetcher.

    This function reads exactly one build, the one named in
    ``data/updates/delta/CURRENT``, and ``scripts/refresh_state.stage_delta``
    repoints ``CURRENT`` at each new build. So the overlay is a single snapshot,
    not an accumulating log: staging a second delta discards the first build's
    corrections silently. With ``LOOKBACK_DAYS = 7`` in ``refresh_state``, a
    weekly fetch would also lose any correction to a game that has fallen out of
    the 7-day window.

    A composing overlay has to satisfy three properties, and they are the
    specification for the replacement, not a sketch:

    1. ORDERED FOLD. ``CURRENT`` holds an ordered list of build ids, oldest
       first, and the folder applies them in that order, each build's own
       delete-then-insert running against the frame the previous builds already
       produced. Order is the build order, never a directory listing or a
       lexical sort of build names.
    2. DELETE SURVIVES A LATER BUILD. A build that drops a game's rows (a
       postponed game whose player rows vanish upstream) must keep them deleted
       when a later build that does not mention that game is folded on top. That
       is why the unit is delete-then-insert per ``gameId`` and not an upsert: an
       upsert cannot express a removed row. A build therefore has to declare the
       ``gameId`` set it owns, which today is inferred from the rows it carries
       and so cannot express "this game has no rows any more".
    3. IDENTICAL RESULT FROM A REPLAY. Folding builds 1..n must give the same
       frame as rebuilding from the base and folding 1..n again, for any n, so
       that the pointer flip stays the whole rollback mechanism. That makes the
       fold a pure function of (base, ordered build list) and is the property to
       pin with a test on two builds that touch the same game.

    Until that lands, ``stage_delta`` refuses to overwrite a staged build, so a
    second build is a new directory and the discarded one is still on disk.
    """
    if not _DELTA_POINTER.exists():
        return base
    build = _DELTA_POINTER.read_text(encoding="utf-8").strip()
    if not build:
        return base
    dpath = paths.DELTA / build / f"{stem}.csv"
    if not dpath.exists():
        return base
    # The SAME explicit allowlist as _read_base, not `lambda c: c in usecols`.
    # A filter accepts a delta that is missing a column and lets the concat
    # below NaN-fill it, which reaches the model as a fabricated feature: a
    # Games delta without gameDateTimeEst gives `dt = NaT`, and rest.py then
    # reads the NaN gap as rest_c = 6.0 (fully rested) with b2b = 0. An explicit
    # list makes pandas raise on the missing column instead. RAW_DTYPES is here
    # for the same reason: without it the delta's own columns are inferred
    # independently, and a single differently typed column upcasts the whole
    # concatenated frame, so the BASE rows change dtype because of a file that
    # only touched a handful of games.
    delta = pd.read_csv(dpath, usecols=usecols, dtype=RAW_DTYPES[stem])
    if delta.empty:
        return base
    touched = set(delta["gameId"].astype(str))
    keep = ~base["gameId"].astype(str).isin(touched)
    return pd.concat([base.loc[keep], delta], ignore_index=True)


def load_games() -> pd.DataFrame:
    df = _apply_delta(_read_base("Games.csv", GAMES_COLS), "Games", GAMES_COLS)
    df = attach_ids(df, date_col="gameDateTimeEst", copy=False)
    if df["gameId"].duplicated().any():
        raise ValueError("Games: gameId is not unique after delta application")
    return df


def load_team_stats() -> pd.DataFrame:
    df = _apply_delta(_read_base("TeamStatistics.csv", TEAM_COLS), "TeamStatistics", TEAM_COLS)
    df = attach_ids(df, date_col="gameDateTimeEst", copy=False)
    dup = df.duplicated(subset=["gameId", "teamId"]).sum()
    if dup:
        raise ValueError(f"TeamStatistics: {dup} duplicate (gameId, teamId) rows")
    return df


def load_player_stats() -> pd.DataFrame:
    df = _apply_delta(_read_base("PlayerStatistics.csv", PLAYER_COLS), "PlayerStatistics", PLAYER_COLS)
    df = attach_ids(df, date_col="gameDateTimeEst", copy=False)
    dup = df.duplicated(subset=["personId", "gameId"]).sum()
    if dup:
        raise ValueError(f"PlayerStatistics: {dup} duplicate (personId, gameId) rows")
    return df


# --- Delta validation ---------------------------------------------------------

#: Every stem a delta may carry: its source filename, its allowlist, the key
#: that must be unique inside the file, and the date column that must parse.
DELTA_STEMS = {
    "Games": {
        "filename": "Games.csv",
        "usecols": GAMES_COLS,
        "key": ["gameId"],
        "date_col": "gameDateTimeEst",
    },
    "TeamStatistics": {
        "filename": "TeamStatistics.csv",
        "usecols": TEAM_COLS,
        "key": ["gameId", "teamId"],
        "date_col": "gameDateTimeEst",
    },
    "PlayerStatistics": {
        "filename": "PlayerStatistics.csv",
        "usecols": PLAYER_COLS,
        "key": ["personId", "gameId"],
        "date_col": "gameDateTimeEst",
    },
}


def _base_gameids(stem: str) -> set[str]:
    """Canonical gameId set of the BASE file for one stem, nothing else.

    One column of a 318 MB file, read in chunks, so the impact counts below cost
    a column scan rather than a full parse.
    """
    spec = DELTA_STEMS[stem]
    path = paths.RAW / spec["filename"]
    if not path.exists():
        raise FileNotFoundError(f"Required source file missing: {path}")
    out: set[str] = set()
    for chunk in pd.read_csv(path, usecols=["gameId"], chunksize=250_000,
                             low_memory=False):
        out.update(canonical_gameid(chunk["gameId"]).tolist())
    return out


def validate_delta(src, *, count_base_impact: bool = True) -> dict:
    """Inspect a prepared delta directory and report everything wrong with it.

    Promotion is the natural checkpoint. Without this, every way a delta can be
    malformed is discovered either much later as a NaN feature or as a
    ValueError from a reader in the middle of the next rebuild, with the
    pointer already flipped.

    Checks, per stem present:

    * the column set covers the stem's allowlist (a missing column is the defect
      an explicit ``usecols`` turns into a raise, caught here before promotion)
    * the file has at least one row
    * every ``gameId`` canonicalises to 8 characters and its class digit is one
      ``config.KNOWN_CLASSES`` knows
    * the date column parses with zero ``NaT``
    * the stem's key is unique inside the file
    * how many base rows the delta would delete and how many it would insert

    Returns a report. ``ok`` is False when ``problems`` is non-empty. Nothing is
    raised and nothing is written: the caller decides what a failure means.

    A delta is NOT required to carry all three stems. A Games-only delta is a
    legitimate schedule correction. Empty of all three is not: that is reported
    as a problem, because flipping CURRENT at it would be a silent no-op.
    """
    src = Path(src)
    report: dict = {"dir": str(src), "ok": False, "stems": {}, "problems": []}
    problems = report["problems"]

    if not src.is_dir():
        problems.append(f"not a directory: {src}")
        return report

    present = [s for s in DELTA_STEMS if (src / f"{s}.csv").exists()]
    report["stems_present"] = present
    if not present:
        wanted = ", ".join(f"{s}.csv" for s in DELTA_STEMS)
        problems.append(f"no delta file found in {src}; expected any of {wanted}")
        return report

    for stem in present:
        spec = DELTA_STEMS[stem]
        path = src / f"{stem}.csv"
        info: dict = {"file": str(path)}
        report["stems"][stem] = info

        try:
            header = list(pd.read_csv(path, nrows=0).columns)
        except Exception as exc:                  # unparseable header
            problems.append(f"{stem}: cannot read header: {exc}")
            continue
        missing = [c for c in spec["usecols"] if c not in header]
        info["columns"] = len(header)
        info["missing_columns"] = missing
        info["extra_columns"] = [c for c in header if c not in spec["usecols"]]
        if missing:
            problems.append(
                f"{stem}: missing {len(missing)} allowlisted column(s): "
                f"{', '.join(missing)}")
            continue                              # the read below would raise

        try:
            # The same dtypes the reader will use, so a column that has gained
            # a null is reported here rather than mid-rebuild.
            d = pd.read_csv(path, usecols=spec["usecols"],
                            dtype=RAW_DTYPES[stem])
        except Exception as exc:
            problems.append(
                f"{stem}: cannot parse with the recorded dtypes: {exc}")
            continue
        info["rows"] = len(d)
        if d.empty:
            problems.append(f"{stem}: 0 rows; a delta with no rows is a no-op")
            continue

        gid = canonical_gameid(d["gameId"])
        bad_len = int((gid.str.len() != 8).sum())
        info["gameid_wrong_length"] = bad_len
        if bad_len:
            sample = gid[gid.str.len() != 8].head(5).tolist()
            problems.append(
                f"{stem}: {bad_len} gameId value(s) are not 8 characters, "
                f"e.g. {sample}")

        classes = sorted(set(gid.str[0]))
        unknown = [c for c in classes if c not in config.KNOWN_CLASSES]
        info["game_classes"] = classes
        info["unknown_classes"] = unknown
        if unknown:
            problems.append(
                f"{stem}: unknown game class digit(s) {unknown}; known are "
                f"{list(config.KNOWN_CLASSES)}")

        dt = parse_dt(d[spec["date_col"]])
        nat = int(dt.isna().sum())
        info["unparseable_dates"] = nat
        if nat:
            problems.append(
                f"{stem}: {nat} row(s) have a {spec['date_col']} that does not "
                "parse; a NaT date reaches the model as a fabricated rest profile")
        else:
            info["dt_min"] = str(dt.min())
            info["dt_max"] = str(dt.max())

        dup = int(d.duplicated(subset=spec["key"]).sum())
        info["duplicate_keys"] = dup
        if dup:
            problems.append(
                f"{stem}: {dup} duplicate {tuple(spec['key'])} row(s); the "
                "reader raises on this after the pointer has already flipped")

        touched = set(gid)
        info["games_touched"] = len(touched)
        info["rows_inserted"] = len(d)
        if count_base_impact:
            try:
                base_ids = _base_gameids(stem)
            except FileNotFoundError as exc:
                problems.append(f"{stem}: {exc}")
            else:
                info["games_new"] = len(touched - base_ids)
                info["games_replacing_base"] = len(touched & base_ids)

    report["ok"] = not problems
    return report


def format_delta_report(report: dict) -> str:
    """The report as console text, for --stage-delta to print before it decides."""
    lines = [f"delta: {report['dir']}",
             f"verdict: {'OK' if report['ok'] else 'REFUSED'}"]
    for stem, info in report.get("stems", {}).items():
        lines.append(f"  {stem}")
        for k in ("rows", "games_touched", "games_new", "games_replacing_base",
                  "dt_min", "dt_max", "game_classes", "extra_columns"):
            if k in info:
                lines.append(f"    {k:24s} {info[k]}")
    for p in report.get("problems", []):
        lines.append(f"  PROBLEM: {p}")
    return "\n".join(lines)


def team_key(city, name) -> pd.Series:
    """The join key measured at 100.0000% between player and team rows.

    UPPER(city)|UPPER(name). The processed CSVs disagree on case, player rows
    are UPPERCASE and team rows are Title Case, which is exactly why all 108
    player_* columns in the old engineered_features.csv are constant 0.0.
    """
    c = pd.Series(city).astype(str).str.strip().str.upper()
    n = pd.Series(name).astype(str).str.strip().str.upper()
    return c + "|" + n
