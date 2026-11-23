"""What the serving path asks a schedule, and the four names rest may go by.

Source-agnostic on purpose. `nba/ingest/schedule.py` knows one CSV format; this
module knows the two questions the API has and the vocabulary it is allowed to
answer in. A fetched source is a second reader feeding the same store.

THE TWO QUESTIONS.

* Is this matchup on the schedule for this date, and if so what is its gameId?
  That is `lookup`. It is what gives the served-prediction ledger a real game
  id instead of the team-pair-plus-date triple alone.
* When did this team last have a game scheduled before this tipoff? That is
  `previous_game`, and it is what rest could be derived from.

THE FOUR NAMES, AND WHY THERE ARE FOUR. `schedule.source` in the API payload had
two values before this module existed, and neither can express what a schedule
knows. Adding a schedule without adding names would have meant calling a
scheduled game a measured one, which is defect F2a's mistake wearing a new hat:
F2a printed a clipped 347-day gap as "Days of rest: 6" under a source of
"measured", and the lesson recorded then was that the label must describe how
the number was obtained, not how confident it feels.

    assumed_neutral              No tipoff date, so no gap is computable. The
                                 model got the neutral placeholder. Unchanged.
    derived_from_last_played_game
                                 Arithmetic between the tipoff and the last game
                                 the box-score snapshot happens to hold. A
                                 derivation from a photograph, not a measurement.
                                 Unchanged, and still what is used when the
                                 schedule has no entry.
    derived_from_scheduled_game  NEW. The previous game is ON the schedule, but
                                 no result for it exists in the snapshot, so it
                                 was scheduled and is presumed played. A
                                 postponement makes this wrong and nothing here
                                 would know. Still a derivation.
    measured_from_schedule       NEW. The previous game is on the schedule AND
                                 the snapshot confirms a game was played on that
                                 date. The only one of the four that has earned
                                 the word measured.

MEASURED IS CURRENTLY UNREACHABLE, AND THAT IS THE HONEST RESULT. The box-score
snapshot ends 2025-12-07. A 2026-27 schedule contains no game the snapshot can
confirm, so every lookup that finds a previous fixture yields
`derived_from_scheduled_game`, never `measured_from_schedule`. It is implemented
and tested anyway, because the alternative is discovering the distinction later
and being tempted to skip it. What it means in plain terms: a schedule ALONE
does not make rest measured. That takes a data refresh, which is a separate
chunk with its own pre-registered holdout entry, and it is not this one.

THE GATE. Reading a schedule must not change what a reader of the app sees in
this chunk. The failure being avoided is concrete: the app showing tonight's
real fixture computed off a team state from 2025-12-07, which is a worse honesty
position than today's uniform, disclosed staleness. So serving consultation is
OFF unless NBA_SCHEDULE_SERVING is switched on. The store, the join keys and the
taxonomy are all live and tested; only the wiring into an answer is held back.
"""
from __future__ import annotations

import os

import pandas as pd

from ..ingest.schedule import ScheduleUnavailable, read_schedule

#: The four values `schedule.source` may take. Exported as names so that a test
#: and a route cannot drift apart on a spelling.
SOURCE_ASSUMED = "assumed_neutral"
SOURCE_LAST_PLAYED = "derived_from_last_played_game"
SOURCE_SCHEDULED = "derived_from_scheduled_game"
SOURCE_MEASURED = "measured_from_schedule"

#: Every value, in increasing order of what it claims to know. A test asserts
#: that the route emits nothing outside this set.
ALL_SOURCES = (SOURCE_ASSUMED, SOURCE_LAST_PLAYED, SOURCE_SCHEDULED,
               SOURCE_MEASURED)

#: The ONLY source that means the number was measured. A helper rather than a
#: comparison written out at each call site, because "is this measured" is the
#: question the honesty panel and the warnings both ask, and one place to get it
#: wrong is better than three.
def rest_is_measured(source) -> bool:
    """True only for measured_from_schedule. Everything else is a derivation."""
    return source == SOURCE_MEASURED


#: Set to 1, true, yes or on to let the serving path consult the schedule. Unset
#: or anything else means off, which is the shipped default. See THE GATE above.
SERVING_VAR = "NBA_SCHEDULE_SERVING"

_ON = {"1", "true", "yes", "on"}


def serving_enabled() -> bool:
    """Whether a route may consult the schedule when composing an answer."""
    return os.environ.get(SERVING_VAR, "").strip().lower() in _ON


def _date_key(value):
    """A YYYY-MM-DD string from a date, timestamp or string, or None.

    Everything in this module compares dates as strings. The ledger's join key
    is already a calendar-date string, the schedule reader produces one, and a
    tipoff arrives as a pandas Timestamp, so normalising once here is what keeps
    a comparison from depending on which of those three a caller happened to
    hold.
    """
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        return text[:10] if len(text) >= 10 else None
    try:
        ts = pd.Timestamp(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if ts is pd.NaT or pd.isna(ts):
        return None
    return ts.strftime("%Y-%m-%d")


def resolve_rest_source(schedule_assumed, scheduled_previous_date,
                        snapshot_last_played_date):
    """Which of the four names this answer's rest figure has earned.

    Pure, and deliberately so: it takes three facts and returns a string, which
    is why the distinction between a scheduled game and a played one can be
    pinned by a test without a bundle, a request or a running server.

    Args:
        schedule_assumed: what the existing serving path already decided, which
            is True when nothing measured tonight's rest.
        scheduled_previous_date: the team's previous game ON THE SCHEDULE, or
            None when the schedule is absent, off, or holds no earlier fixture.
        snapshot_last_played_date: the team's last PLAYED game according to the
            box-score snapshot, or None.

    Returns one of ALL_SOURCES.
    """
    sched = _date_key(scheduled_previous_date)
    if sched is None:
        # Nothing from the schedule, so the answer is exactly what it was
        # before this module existed. This branch is what makes the gate safe:
        # with the schedule off, every caller lands here.
        return SOURCE_ASSUMED if schedule_assumed else SOURCE_LAST_PLAYED
    played = _date_key(snapshot_last_played_date)
    if played is not None and played == sched:
        # The schedule says a game, and the snapshot holds a game played on that
        # same date. Both agree, so the gap is measured rather than presumed.
        return SOURCE_MEASURED
    # On the schedule, unconfirmed by any result. A postponed game looks exactly
    # like this and nothing here can tell the difference, so it is a derivation.
    return SOURCE_SCHEDULED


def combine_sources(home_source, away_source):
    """One `schedule.source` for a payload that resolved each side separately.

    THE WEAKER CLAIM WINS, always. A matchup's rest figures are two numbers and
    the payload carries one label for them, so the label has to be true of both.
    Calling a pair measured because one side was is the same class of error as
    F2a: a reader takes the label to cover what it is printed next to.

    So `measured_from_schedule` requires BOTH sides measured. If either side
    merely found a scheduled fixture, the pair is a derivation from the
    schedule. If neither side reached the schedule at all, the answer is
    whichever of the two pre-schedule values both sides already agreed on, and
    `assumed_neutral` wins there for the same reason: it claims less.
    """
    pair = {home_source, away_source}
    if pair == {SOURCE_MEASURED}:
        return SOURCE_MEASURED
    if pair & {SOURCE_MEASURED, SOURCE_SCHEDULED}:
        return SOURCE_SCHEDULED
    if SOURCE_ASSUMED in pair:
        return SOURCE_ASSUMED
    return SOURCE_LAST_PLAYED


class ScheduleStore:
    """An immutable view over schedule rows, keyed the way the ledger joins.

    The keys are not a choice this class gets to make. nba/api/ledger.py already
    writes `join.keys` as the home team id, the away team id and the calendar
    date, and a store keyed on anything else would produce a second convention
    that no join could reconcile. So: team ids as ints in NBA's 1610612xxx
    space, and the date as a YYYY-MM-DD string.
    """

    def __init__(self, frame):
        self._frame = frame
        self._by_matchup = {}
        self._by_team = {}
        for row in frame.itertuples(index=False):
            home = int(row.homeTeamId)
            away = int(row.awayTeamId)
            date = str(row.game_date)
            entry = {
                "game_id": str(row.gameId),
                "game_date": date,
                "tipoff": (None if pd.isna(row.gameDateTimeEst)
                           else str(row.gameDateTimeEst)),
                "home_team_id": home,
                "away_team_id": away,
            }
            self._by_matchup[(home, away, date)] = entry
            self._by_team.setdefault(home, []).append(entry)
            self._by_team.setdefault(away, []).append(entry)
        for games in self._by_team.values():
            games.sort(key=lambda e: e["game_date"])

    # --- the two questions ------------------------------------------------

    def lookup(self, home_team_id, away_team_id, game_date):
        """The scheduled game for this exact join key, or None.

        Home and away are NOT interchangeable. A matchup served with the teams
        the other way round is a different fixture, usually at a different
        arena on a different date, and silently matching it would put the wrong
        game id in a permanent record.
        """
        key = (_as_team_id(home_team_id), _as_team_id(away_team_id),
               _date_key(game_date))
        if None in key:
            return None
        return self._by_matchup.get(key)

    def previous_game(self, team_id, before_date):
        """This team's latest scheduled game STRICTLY before `before_date`.

        Strictly before, because a team's game on the tipoff date is the game
        being predicted, and counting it would produce a rest gap of zero, which
        derive_rest already refuses as unmeasurable: no training row carries a
        gap below one day.
        """
        tid = _as_team_id(team_id)
        cutoff = _date_key(before_date)
        if tid is None or cutoff is None:
            return None
        found = None
        for entry in self._by_team.get(tid, ()):
            if entry["game_date"] < cutoff:
                found = entry
            else:
                break
        return found

    # --- what it is, for a health endpoint or a test ----------------------

    def describe(self):
        """Facts about what was loaded. No opinions, no derived claims."""
        dates = self._frame["game_date"]
        return {
            "rows": int(len(self._frame)),
            "teams": int(len(self._by_team)),
            "first_game_date": (None if dates.empty else str(dates.min())),
            "last_game_date": (None if dates.empty else str(dates.max())),
            "dropped_rows": int(self._frame.attrs.get("dropped_rows", 0)),
            "source_file": self._frame.attrs.get("source_file"),
        }

    def __len__(self):
        return len(self._frame)


def _as_team_id(value):
    """An int team id, or None. Accepts the str ids the API layer carries."""
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def load(path=None, directory=None):
    """A ScheduleStore, or raise ScheduleUnavailable saying what to do.

    Deliberately raising rather than returning None: an absent schedule and an
    empty one are different facts and a caller must not be able to conflate them
    by forgetting a None check. `try_load` is the survivable form.
    """
    return ScheduleStore(read_schedule(path=path, directory=directory))


def try_load(path=None, directory=None):
    """(store, reason). `store` is None when none could be read, never both.

    `reason` is the sentence to show or log, already written for a person who
    has to fix it, so no caller has to compose one.
    """
    try:
        return load(path=path, directory=directory), None
    except ScheduleUnavailable as exc:
        return None, str(exc)
