"""Read a league schedule CSV that was placed by hand. No network, no writes.

This is the SOURCE-SPECIFIC half of the schedule feature. It knows one file
format; `nba/features/schedule_store.py` knows what the serving path wants and
does not know where the rows came from. A second source, fetched rather than
placed, is a second reader behind that same store rather than a change here.

WHY THERE IS NO DOWNLOAD IN THIS MODULE. Two separate reasons, and both are
recorded in docs/DATA-PROVENANCE.md rather than being a matter of taste.

* NBA.com's terms of use, read 2026-11-23, prohibit anything that "features a
  database (in any medium or format) of comprehensive, regularly updated
  statistics" without express prior consent, and limit use to personal and
  noncommercial purposes. So this project does not fetch from NBA.com.
* The redistribution it does read from is offered as CC0 by its uploader, who
  credits NBA.com for the data underneath and cannot license a third party's
  data. That split is open question U2, and it is not closed by writing a
  downloader.

So the file arrives because a person fetched it and put it somewhere, which is
the same footing as data/raw, and this module only reads it.

THE EXPECTED FILE. `LeagueSchedule<yy>_<yy>.csv` from the Kaggle dataset
identified in docs/DATA-PROVENANCE.md section 1, placed in
`Back-End/data/schedule/`. Measured on the dataset page on 2026-11-23: 17
columns, about 171 kB, 1,274 rows for the 2026-27 season, covering 2026-10-03
to 2027-04-11.

THE CAPITALISATION TRAP, which is the reason the allowlist is spelled out here
rather than inferred. `Games.csv` in the same dataset uses a LOWERCASE t in
`hometeamCity` and `hometeamId`; this file uses a CAPITAL T in `homeTeamCity`
and `homeTeamId`. The two files disagree inside one dataset. Reading this file
with the Games.csv spelling silently yields nothing, so the column names are
asserted on load and a mismatch is an error with both spellings in the message
rather than an empty store that looks like an empty schedule.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .. import paths
from ..ids import canonical_gameid, parse_dt

#: What a reader may expect to find, named here so the message on a mismatch can
#: show the caller what was looked for. Capital T throughout: see the module
#: docstring. These are the columns this project uses, not every column in the
#: file, which carried 17 when it was last measured.
SCHEDULE_COLS = [
    "gameId", "gameDateTimeEst", "homeTeamId", "awayTeamId",
    "homeTeamName", "homeTeamCity", "awayTeamName", "awayTeamCity",
]

#: The spelling the sibling file Games.csv uses for the same concepts. Carried
#: so that a mismatch can say "you may have handed me Games.csv" instead of
#: listing the missing columns and leaving the reader to spot the lowercase t.
GAMES_CSV_SPELLING = {"hometeamId", "awayteamId", "hometeamCity", "awayteamCity"}

#: Real NBA team ids are 1610612737 through 1610612766. The schedule file
#: contains a handful of rows whose team id is 0 or another placeholder, for
#: fixtures whose participants are not decided yet: measured on the dataset page
#: on 2026-11-23, 7 rows had a home team id outside this range and 8 an away team
#: id outside it, out of 1,274. They are real schedule rows and they are not
#: usable as a matchup, so they are dropped on load and counted, rather than
#: being allowed to become a team id nothing can resolve.
TEAM_ID_LO = 1610612737
TEAM_ID_HI = 1610612766

HOW_TO_PLACE_THE_SCHEDULE = (
    "Put the league schedule CSV in Back-End/data/schedule/. The expected file "
    "is LeagueSchedule<yy>_<yy>.csv from the Kaggle dataset recorded in "
    "docs/DATA-PROVENANCE.md section 1, downloaded by hand: nothing in this "
    "repository fetches it, and nothing writes into that directory. The file "
    "is gitignored, like data/raw, because it is a third party's data and its "
    "terms are open question U2 in that document. Expected columns are "
    + ", ".join(SCHEDULE_COLS) + ", with a CAPITAL T, which is not how the "
    "sibling file Games.csv spells them."
)


class ScheduleUnavailable(Exception):
    """No schedule could be read. Carries what to do about it, in words.

    Raised rather than returning an empty store, because an empty schedule and
    an absent schedule mean different things to the serving path: the first says
    the teams do not play, the second says nothing is known. A caller that wants
    the absent case to be survivable catches this; nothing is allowed to
    confuse the two by accident.
    """


def default_path(directory=None):
    """The schedule file to read, or None when the directory holds none.

    The newest by filename is chosen when several are present, so that placing
    LeagueSchedule26_27.csv beside last season's picks up the new one without
    anybody having to delete the old one. Deleting the owner's files is not
    something this project does.
    """
    d = Path(directory) if directory is not None else paths.SCHEDULE
    if not d.is_dir():
        return None
    found = sorted(p for p in d.glob("*.csv") if p.is_file())
    return found[-1] if found else None


def read_schedule(path=None, directory=None):
    """Read a schedule CSV into a tidy frame. Never writes, never fetches.

    Returns a DataFrame with the columns in SCHEDULE_COLS plus `game_date`, the
    calendar date as a YYYY-MM-DD string. That column exists because it is the
    join key the served-prediction ledger already committed to: see
    nba/api/ledger.py, whose join block is the team id pair plus the calendar
    date. The timestamp is kept beside it rather than replaced, because a tipoff
    time is real information and the date is what joins.

    Raises ScheduleUnavailable when there is no file, when it is empty, or when
    the columns are not the ones this reader understands.
    """
    p = Path(path) if path is not None else default_path(directory)
    if p is None:
        raise ScheduleUnavailable(
            "no schedule CSV found in "
            + str(Path(directory) if directory is not None else paths.SCHEDULE)
            + ". " + HOW_TO_PLACE_THE_SCHEDULE)
    if not p.is_file():
        raise ScheduleUnavailable(
            "no schedule CSV at " + str(p) + ". " + HOW_TO_PLACE_THE_SCHEDULE)

    try:
        df = pd.read_csv(p)
    except Exception as exc:                       # noqa: BLE001 - reported below
        raise ScheduleUnavailable(
            "the schedule CSV at " + str(p) + " could not be parsed ("
            + type(exc).__name__ + ": " + str(exc) + "). "
            + HOW_TO_PLACE_THE_SCHEDULE) from exc

    missing = [c for c in SCHEDULE_COLS if c not in df.columns]
    if missing:
        hint = ""
        if GAMES_CSV_SPELLING & set(df.columns):
            hint = (" That file spells team columns with a LOWERCASE t, which "
                    "is how Games.csv spells them, so this looks like Games.csv "
                    "rather than a LeagueSchedule file.")
        raise ScheduleUnavailable(
            "the schedule CSV at " + str(p) + " is missing "
            + ", ".join(missing) + "." + hint + " " + HOW_TO_PLACE_THE_SCHEDULE)

    out = df[SCHEDULE_COLS].copy()
    out["gameId"] = canonical_gameid(out["gameId"])
    out["gameDateTimeEst"] = parse_dt(out["gameDateTimeEst"])
    for col in ("homeTeamId", "awayTeamId"):
        out[col] = pd.to_numeric(out[col], errors="coerce").astype("Int64")

    # The calendar date, as a string, because that is the ledger's join key and
    # a string compares the same whatever dtype the caller's own date arrived as.
    out["game_date"] = out["gameDateTimeEst"].dt.strftime("%Y-%m-%d")

    usable = (out["homeTeamId"].between(TEAM_ID_LO, TEAM_ID_HI)
              & out["awayTeamId"].between(TEAM_ID_LO, TEAM_ID_HI)
              & out["game_date"].notna())
    dropped = int((~usable).sum())
    out = out[usable].reset_index(drop=True)
    out.attrs["dropped_rows"] = dropped
    out.attrs["source_file"] = str(p)

    if out.empty:
        raise ScheduleUnavailable(
            "the schedule CSV at " + str(p) + " parsed but holds no usable "
            "row: every row was missing a date or carried a team id outside "
            + str(TEAM_ID_LO) + " to " + str(TEAM_ID_HI) + ", which is what a "
            "fixture with undecided participants looks like. "
            + HOW_TO_PLACE_THE_SCHEDULE)
    return out
