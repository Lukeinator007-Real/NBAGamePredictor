"""The schedule store, and the line between a measurement and a derivation.

The point of most of this file is one distinction: a game that is ON THE
SCHEDULE is not a game that was PLAYED. Defect F2a shipped because a label said
"measured" over a number that had been clipped, and the fix recorded then was
that the label must describe how the number was obtained. A schedule makes that
mistake newly available, so the tests that matter here are the ones that pin
`derived_from_scheduled_game` away from `measured_from_schedule`.

No fixture CSV is committed. Every test writes the file it reads into tmp_path,
which keeps the *.csv gitignore rule from quietly deleting the fixture a future
reader is looking for, and means each test states the exact data it depends on.
"""
from __future__ import annotations

import pytest

from nba import paths
from nba.features import schedule_store as ss
from nba.ingest.schedule import (HOW_TO_PLACE_THE_SCHEDULE, SCHEDULE_COLS,
                                 ScheduleUnavailable, default_path,
                                 read_schedule)

OKC = 1610612760
LAL = 1610612747
BOS = 1610612738

HEADER = ("gameId,gameDateTimeEst,gameDay,homeTeamId,awayTeamId,"
          "homeTeamName,homeTeamCity,awayTeamName,awayTeamCity,arenaName\n")


def _row(game_id, when, home, away, day="Wed"):
    return ("%s,%s,%s,%d,%d,HomeName,HomeCity,AwayName,AwayCity,Some Arena\n"
            % (game_id, when, day, home, away))


def _write(tmp_path, rows, name="LeagueSchedule26_27.csv"):
    p = tmp_path / name
    p.write_text(HEADER + "".join(rows), encoding="utf-8")
    return p


def _three_games(tmp_path):
    """OKC play on the 3rd and the 5th; the 7th is the game being predicted."""
    return _write(tmp_path, [
        _row("22600101", "2026-11-03 20:00:00", OKC, LAL),
        _row("22600102", "2026-11-05 20:00:00", BOS, OKC),
        _row("22600103", "2026-11-07 20:00:00", OKC, BOS),
    ])


# --------------------------------------------------------------- the reader

def test_an_absent_schedule_says_what_to_do_rather_than_looking_empty(tmp_path):
    """An absent schedule and an empty one mean different things.

    Returning an empty store for a missing file would tell the serving path
    that these teams do not play, which is a claim. The reader refuses instead,
    and the message has to be usable by whoever has to fix it.
    """
    with pytest.raises(ScheduleUnavailable) as got:
        read_schedule(directory=tmp_path / "nothing-here")
    assert "Back-End/data/schedule" in str(got.value)
    assert "LeagueSchedule" in str(got.value)


def test_the_how_to_names_the_directory_and_the_capital_t():
    """The one message a person reads when this does not work."""
    assert "Back-End/data/schedule/" in HOW_TO_PLACE_THE_SCHEDULE
    assert "CAPITAL T" in HOW_TO_PLACE_THE_SCHEDULE
    assert "nothing in this repository fetches it" in HOW_TO_PLACE_THE_SCHEDULE


def test_games_csv_handed_over_by_mistake_is_named_not_just_rejected(tmp_path):
    """The capitalisation trap, which is the one real way to get this wrong.

    Games.csv and LeagueSchedule*.csv live in the same dataset and disagree on
    the spelling of the same concept: `hometeamId` with a lowercase t in one,
    `homeTeamId` with a capital T in the other. Reading one with the other's
    allowlist finds nothing. A bare list of missing columns would leave the
    reader to spot a single letter, so the error says what it thinks happened.
    """
    p = tmp_path / "Games.csv"
    p.write_text("gameId,gameDateTimeEst,hometeamId,awayteamId\n"
                 "22600101,2026-11-03 20:00:00,%d,%d\n" % (OKC, LAL),
                 encoding="utf-8")
    with pytest.raises(ScheduleUnavailable) as got:
        read_schedule(path=p)
    assert "LOWERCASE t" in str(got.value)
    assert "Games.csv" in str(got.value)


def test_the_real_column_names_parse_and_the_join_key_is_a_calendar_date(tmp_path):
    """`game_date` is a YYYY-MM-DD string because that is what the ledger joins on."""
    df = read_schedule(path=_three_games(tmp_path))
    assert list(df.columns) == SCHEDULE_COLS + ["game_date"]
    assert len(df) == 3
    assert sorted(df["game_date"]) == ["2026-11-03", "2026-11-05", "2026-11-07"]
    assert all(isinstance(d, str) for d in df["game_date"])
    # The tipoff time is kept rather than thrown away: it is real information,
    # it is just not the join key.
    assert df["gameDateTimeEst"].notna().all()


def test_a_fixture_with_undecided_teams_is_dropped_and_counted(tmp_path):
    """Measured on the dataset page: a handful of rows carry a placeholder id.

    Seven rows of 1,274 had a home team id outside the real range on
    2026-11-23. They are genuine schedule rows for fixtures whose participants
    are not decided, and they are not usable as a matchup, so they are dropped
    rather than becoming a team id nothing resolves. Dropping silently would
    make a short schedule look like a complete one, so the count is kept.
    """
    p = _write(tmp_path, [
        _row("22600101", "2026-11-03 20:00:00", OKC, LAL),
        _row("52600001", "2026-12-16 20:00:00", 0, 0),
    ])
    df = read_schedule(path=p)
    assert len(df) == 1
    assert df.attrs["dropped_rows"] == 1


def test_a_file_of_nothing_but_placeholders_refuses(tmp_path):
    p = _write(tmp_path, [_row("52600001", "2026-12-16 20:00:00", 0, 0)])
    with pytest.raises(ScheduleUnavailable) as got:
        read_schedule(path=p)
    assert "undecided participants" in str(got.value)


def test_the_newest_file_wins_so_nothing_has_to_be_deleted(tmp_path):
    """Placing this season's file beside last season's must just work.

    Deleting the owner's files is not something this project does, so the
    reader picks rather than requiring a tidy directory.
    """
    _write(tmp_path, [_row("22500101", "2025-11-03 20:00:00", OKC, LAL)],
           name="LeagueSchedule25_26.csv")
    _write(tmp_path, [_row("22600101", "2026-11-03 20:00:00", OKC, LAL)],
           name="LeagueSchedule26_27.csv")
    assert default_path(tmp_path).name == "LeagueSchedule26_27.csv"


def test_the_declared_location_is_under_data_and_is_not_protected():
    """paths.SCHEDULE is declared, and deliberately not in the read-only set.

    data/raw holds files that cannot be re-obtained, so writing there destroys
    something. A schedule can be downloaded again and a later chunk is expected
    to fetch one, so protecting it now would only have to be worked around
    then, which is the pattern paths.py exists to prevent.
    """
    assert paths.SCHEDULE.name == "schedule"
    assert paths.SCHEDULE.parent == paths.DATA
    assert not paths.is_protected(paths.SCHEDULE)
    # The directories that ARE protected stay protected.
    assert paths.is_protected(paths.RAW)
    assert paths.is_protected(paths.PROCESSED)


# ---------------------------------------------------------------- the store

def test_lookup_is_on_the_exact_join_key_the_ledger_already_committed_to(tmp_path):
    store = ss.load(path=_three_games(tmp_path))
    found = store.lookup(OKC, BOS, "2026-11-07")
    assert found["game_id"] == "22600103"
    assert found["home_team_id"] == OKC
    assert found["away_team_id"] == BOS
    assert found["game_date"] == "2026-11-07"


def test_home_and_away_are_not_interchangeable(tmp_path):
    """Reversing the teams is a different fixture, not the same one.

    Matching it would put the wrong game id in a permanent record, and the
    reversed fixture is usually at a different arena on a different date.
    """
    store = ss.load(path=_three_games(tmp_path))
    assert store.lookup(OKC, BOS, "2026-11-07") is not None
    assert store.lookup(BOS, OKC, "2026-11-07") is None


def test_lookup_accepts_a_timestamp_or_a_string_for_the_date(tmp_path):
    """The route holds a pandas Timestamp; the ledger holds a string."""
    import pandas as pd
    store = ss.load(path=_three_games(tmp_path))
    by_string = store.lookup(OKC, BOS, "2026-11-07")
    by_stamp = store.lookup(OKC, BOS, pd.Timestamp("2026-11-07 20:00:00"))
    assert by_string == by_stamp


def test_previous_game_is_strictly_before_the_tipoff(tmp_path):
    """A gap of zero is not a rest figure this model has any support for.

    derive_rest already refuses a gap below one day, because the training
    column's raw minimum is 1.0 across all 99,048 rows. Counting the tipoff
    itself as the previous game would manufacture exactly that gap.
    """
    store = ss.load(path=_three_games(tmp_path))
    prev = store.previous_game(OKC, "2026-11-07")
    assert prev["game_date"] == "2026-11-05"
    # The team's first game has nothing before it, and that is not an error.
    assert store.previous_game(OKC, "2026-11-03") is None


def test_describe_reports_what_was_loaded_without_deriving_anything(tmp_path):
    store = ss.load(path=_three_games(tmp_path))
    d = store.describe()
    assert d["rows"] == 3
    assert d["first_game_date"] == "2026-11-03"
    assert d["last_game_date"] == "2026-11-07"
    assert d["dropped_rows"] == 0
    assert d["teams"] == 3


def test_try_load_gives_a_reason_instead_of_raising(tmp_path):
    store, why = ss.try_load(directory=tmp_path / "absent")
    assert store is None
    assert "LeagueSchedule" in why


# ------------------------------------------------------------- the taxonomy

def test_with_no_schedule_the_two_old_values_come_back_unchanged():
    """The gate's safety property. With nothing from the schedule, nothing moves.

    Every caller lands here while the gate is shut, so this is what guarantees
    that adding the store changed no response.
    """
    assert ss.resolve_rest_source(True, None, None) == ss.SOURCE_ASSUMED
    assert ss.resolve_rest_source(False, None, None) == ss.SOURCE_LAST_PLAYED
    assert ss.resolve_rest_source(True, None, "2025-12-07") == ss.SOURCE_ASSUMED
    assert ss.resolve_rest_source(False, None, "2025-12-07") == ss.SOURCE_LAST_PLAYED


def test_a_scheduled_game_with_no_result_is_a_derivation_not_a_measurement():
    """THE CENTRAL ASSERTION OF THIS FILE.

    The schedule says these teams played on the 5th. Nothing confirms it
    happened. A postponement looks exactly like this from here, so the label
    must not say measured. This is the F2a mistake in its new clothes and it is
    the reason the taxonomy has four names rather than three.
    """
    got = ss.resolve_rest_source(False, "2026-11-05", None)
    assert got == ss.SOURCE_SCHEDULED
    assert not ss.rest_is_measured(got)


def test_a_scheduled_game_the_snapshot_confirms_is_measured():
    got = ss.resolve_rest_source(False, "2026-11-05", "2026-11-05")
    assert got == ss.SOURCE_MEASURED
    assert ss.rest_is_measured(got)


def test_a_snapshot_that_disagrees_with_the_schedule_is_not_measured():
    """Agreement is required, not merely the presence of both facts."""
    got = ss.resolve_rest_source(False, "2026-11-05", "2025-12-07")
    assert got == ss.SOURCE_SCHEDULED
    assert not ss.rest_is_measured(got)


def test_measured_is_the_only_source_that_claims_a_measurement():
    assert ss.rest_is_measured(ss.SOURCE_MEASURED)
    for other in (ss.SOURCE_ASSUMED, ss.SOURCE_LAST_PLAYED, ss.SOURCE_SCHEDULED):
        assert not ss.rest_is_measured(other)


def test_a_schedule_alone_cannot_make_rest_measured_without_a_refresh(tmp_path):
    """The honest consequence of keeping the refresh a separate chunk.

    The box-score snapshot ends 2025-12-07. A 2026-27 schedule contains no game
    that snapshot can confirm, so every side resolves to
    derived_from_scheduled_game. This test exists so that the day someone
    expects measured rest and does not get it, the reason is written down and
    not rediscovered.
    """
    store = ss.load(path=_three_games(tmp_path))
    prev = store.previous_game(OKC, "2026-11-07")
    snapshot_ends = "2025-12-07"
    got = ss.resolve_rest_source(False, prev["game_date"], snapshot_ends)
    assert got == ss.SOURCE_SCHEDULED
    assert not ss.rest_is_measured(got)


def test_measured_needs_both_sides_not_just_one():
    """The weaker claim wins, because one label covers two numbers."""
    both = ss.combine_sources(ss.SOURCE_MEASURED, ss.SOURCE_MEASURED)
    assert both == ss.SOURCE_MEASURED
    one = ss.combine_sources(ss.SOURCE_MEASURED, ss.SOURCE_SCHEDULED)
    assert one == ss.SOURCE_SCHEDULED
    assert not ss.rest_is_measured(one)


def test_combining_the_two_old_values_prefers_the_one_claiming_less():
    assert ss.combine_sources(ss.SOURCE_ASSUMED,
                              ss.SOURCE_LAST_PLAYED) == ss.SOURCE_ASSUMED
    assert ss.combine_sources(ss.SOURCE_LAST_PLAYED,
                              ss.SOURCE_LAST_PLAYED) == ss.SOURCE_LAST_PLAYED
    assert ss.combine_sources(ss.SOURCE_ASSUMED,
                              ss.SOURCE_ASSUMED) == ss.SOURCE_ASSUMED


def test_every_source_name_is_in_the_declared_set():
    assert set(ss.ALL_SOURCES) == {
        ss.SOURCE_ASSUMED, ss.SOURCE_LAST_PLAYED,
        ss.SOURCE_SCHEDULED, ss.SOURCE_MEASURED}
    assert len(set(ss.ALL_SOURCES)) == 4


# ----------------------------------------------------------------- the gate

def test_schedule_consultation_is_off_unless_switched_on(monkeypatch):
    """Shipped default. A loaded schedule changes no answer until this is set.

    The failure being prevented is the app narrating tonight's real fixture off
    a team state from 2025-12-07, which is a worse honesty position than the
    uniform, disclosed staleness it has today.
    """
    monkeypatch.delenv(ss.SERVING_VAR, raising=False)
    assert ss.serving_enabled() is False
    for off in ("0", "false", "no", "off", ""):
        monkeypatch.setenv(ss.SERVING_VAR, off)
        assert ss.serving_enabled() is False
    for on in ("1", "true", "yes", "on", "ON", " True "):
        monkeypatch.setenv(ss.SERVING_VAR, on)
        assert ss.serving_enabled() is True
