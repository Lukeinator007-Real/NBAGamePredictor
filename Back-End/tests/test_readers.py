"""Tests for the ingress: nba/ingest/readers.py and the delta overlay.

This file exists because the delta path had no test at all. Every round 1
finding against it was still open at round 2 and none of the 537 tests touched
`_apply_delta`, so the defects were real, latent and invisible at the same time.

Everything here builds its own CSVs under pytest's temp directory and points
`paths.RAW` and `paths.DELTA` at them, so none of it reads data/raw, none of it
writes anywhere near the originals, and the whole module runs on a checkout with
no data at all.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from nba import config, paths
from nba.ids import attach_ids, canonical_gameid
from nba.ingest import readers

# --------------------------------------------------------------------------
# Synthetic source files. Column sets are the real allowlists, so a test that
# drops one column is dropping it from a file that was otherwise complete.
# --------------------------------------------------------------------------

GAMES_ROWS = [
    # gameId, dt, home city/name/id, away city/name/id, scores, winner, type, att, arena
    ("22300001", "2023-10-24 19:30:00", "Boston", "Celtics", 1610612738,
     "New York", "Knicks", 1610612752, 108, 104, 1610612738, "Regular Season", 19156.0, 101.0),
    ("22300002", "2023-10-25 22:00:00", "Los Angeles", "Lakers", 1610612747,
     "Phoenix", "Suns", 1610612756, 95, 100, 1610612756, "Regular Season", 18997.0, 102.0),
    ("42300003", "2024-04-20 15:30:00", "Boston", "Celtics", 1610612738,
     "Miami", "Heat", 1610612748, 114, 94, 1610612738, "Playoffs", 19156.0, 101.0),
]


def _games_frame(rows=None) -> pd.DataFrame:
    return pd.DataFrame(rows if rows is not None else GAMES_ROWS,
                        columns=readers.GAMES_COLS)


def _team_frame() -> pd.DataFrame:
    base = {c: 0.0 for c in readers.TEAM_COLS}
    rows = []
    for gid, home_id, away_id, hs, as_ in (("22300001", 1610612738, 1610612752, 108, 104),
                                           ("22300002", 1610612747, 1610612756, 95, 100)):
        for side, me, opp, mine, theirs in ((1, home_id, away_id, hs, as_),
                                            (0, away_id, home_id, as_, hs)):
            r = dict(base)
            r.update(gameId=gid, gameDateTimeEst="2023-10-24 19:30:00",
                     teamCity="Boston", teamName="Celtics", teamId=me,
                     opponentTeamCity="New York", opponentTeamName="Knicks",
                     opponentTeamId=opp, home=side, win=int(mine > theirs),
                     teamScore=mine, opponentScore=theirs, numMinutes=240.0,
                     fieldGoalsMade=40.0, freeThrowsMade=10.0)
            rows.append(r)
    return pd.DataFrame(rows, columns=readers.TEAM_COLS)


def _player_frame() -> pd.DataFrame:
    base = {c: 0.0 for c in readers.PLAYER_COLS}
    rows = []
    for pid, gid in ((201939, "22300001"), (2544, "22300002")):
        r = dict(base)
        r.update(personId=pid, firstName="A", lastName="B", gameId=gid,
                 gameDateTimeEst="2023-10-24 19:30:00",
                 playerteamCity="BOSTON", playerteamName="CELTICS",
                 numMinutes=30.0, points=20.0)
        rows.append(r)
    return pd.DataFrame(rows, columns=readers.PLAYER_COLS)


def _write(path, frame, drop=()):
    cols = [c for c in frame.columns if c not in drop]
    path.parent.mkdir(parents=True, exist_ok=True)
    frame[cols].to_csv(path, index=False)


@pytest.fixture
def tree(tmp_path, monkeypatch):
    """A stand-in data tree: raw/, updates/delta/, with readers pointed at it."""
    raw = tmp_path / "raw"
    delta = tmp_path / "updates" / "delta"
    raw.mkdir(parents=True)
    delta.mkdir(parents=True)
    _write(raw / "Games.csv", _games_frame())
    _write(raw / "TeamStatistics.csv", _team_frame())
    _write(raw / "PlayerStatistics.csv", _player_frame())

    monkeypatch.setattr(paths, "RAW", raw)
    monkeypatch.setattr(paths, "DELTA", delta)
    monkeypatch.setattr(paths, "_PROTECTED_DIRS", (raw, tmp_path / "processed"))
    monkeypatch.setattr(readers, "_DELTA_POINTER", delta / "CURRENT")
    return {"root": tmp_path, "raw": raw, "delta": delta}


def _stage(tree, build: str, frames: dict, drop: dict | None = None):
    """Write a delta build and point CURRENT at it, without refresh_state."""
    drop = drop or {}
    d = tree["delta"] / build
    d.mkdir(parents=True)
    for stem, frame in frames.items():
        _write(d / f"{stem}.csv", frame, drop=drop.get(stem, ()))
    (tree["delta"] / "CURRENT").write_text(build, encoding="utf-8")
    return d


# --------------------------------------------------------------------------
# The read itself.
# --------------------------------------------------------------------------

def test_no_delta_is_a_no_op(tree):
    g = readers.load_games()
    assert len(g) == 3
    assert set(g.gameId.astype(str)) == {"22300001", "22300002", "42300003"}


def test_delta_replaces_a_base_row_at_gameid_granularity(tree):
    """Delete-then-insert: the corrected row wins and the row count is unchanged."""
    rows = list(GAMES_ROWS)
    fixed = list(rows[1])
    fixed[9] = 120                                 # awayScore 100 -> 120
    _stage(tree, "b1", {"Games": _games_frame([tuple(fixed)])})

    g = readers.load_games()
    assert len(g) == 3
    row = g[g.gameId.astype(str) == "22300002"].iloc[0]
    assert int(row.awayScore) == 120


def test_delta_missing_a_column_is_rejected_not_nan_filled(tree):
    """PINS: the explicit usecols on the delta read.

    Before the fix the delta read used `usecols=lambda c: c in usecols`, a
    filter rather than a requirement, so a delta without gameDateTimeEst simply
    did not have it and the concat NaN-filled the column. Downstream that is a
    NaT date, which rest.py reads as rest_c = 6.0 (fully rested) with b2b = 0:
    a game reaching the model with a fabricated rest profile and no error
    anywhere. The read must raise instead.
    """
    _stage(tree, "b1", {"Games": _games_frame([GAMES_ROWS[1]])},
           drop={"Games": ("gameDateTimeEst",)})
    with pytest.raises(ValueError) as exc:
        readers.load_games()
    assert "gameDateTimeEst" in str(exc.value)


def test_delta_missing_a_column_would_have_nan_filled_under_a_filter(tree):
    """The defect itself, reproduced through the old predicate.

    Keeps the finding legible: this is what the shipped reader used to do, and
    it is why the test above is worth having. If this ever stops reproducing,
    the NaN-fill path has been removed from pandas, not from this repository.
    """
    _stage(tree, "b1", {"Games": _games_frame([GAMES_ROWS[1]])},
           drop={"Games": ("gameDateTimeEst",)})
    base = pd.read_csv(tree["raw"] / "Games.csv", usecols=readers.GAMES_COLS)
    cols = readers.GAMES_COLS
    loose = pd.read_csv(tree["delta"] / "b1" / "Games.csv",
                        usecols=lambda c: c in cols)
    touched = set(loose["gameId"].astype(str))
    keep = ~base["gameId"].astype(str).isin(touched)
    merged = pd.concat([base.loc[keep], loose], ignore_index=True)
    bad = merged[merged.gameId.astype(str) == "22300002"].iloc[0]
    assert pd.isna(bad.gameDateTimeEst)
    assert pd.isna(attach_ids(merged, date_col="gameDateTimeEst")
                   .set_index("gameId").loc[22300002, "dt"])


def test_base_read_pins_the_measured_dtypes(tree):
    """PINS: RAW_DTYPES. The frame's dtypes are a recorded measurement."""
    g = readers.load_games()
    assert g.homeScore.dtype == np.dtype("int64")
    assert g.awayScore.dtype == np.dtype("int64")
    assert g.attendance.dtype == np.dtype("float64")
    ts = readers.load_team_stats()
    assert ts.teamScore.dtype == np.dtype("int64")
    assert ts.numMinutes.dtype == np.dtype("float64")
    ps = readers.load_player_stats()
    assert ps.personId.dtype == np.dtype("int64")
    assert ps.numMinutes.dtype == np.dtype("float64")


def test_a_null_in_an_int_pinned_column_fails_with_an_explanation(tree):
    """The one behaviour change the dtype pin brings, made explicit."""
    g = _games_frame()
    g.loc[0, "homeScore"] = None
    _write(tree["raw"] / "Games.csv", g)
    with pytest.raises(ValueError) as exc:
        readers.load_games()
    assert "recorded dtypes" in str(exc.value)
    assert "RAW_DTYPES" in str(exc.value)


def test_delta_read_cannot_upcast_the_base_frame(tree):
    """PINS: RAW_DTYPES on the delta read.

    A delta whose score column happens to parse as float would otherwise upcast
    the whole concatenated frame, so 72,000 base rows change dtype because of a
    file that touched one game.
    """
    row = list(GAMES_ROWS[1])
    _stage(tree, "b1", {"Games": _games_frame([tuple(row)])})
    raw_delta = (tree["delta"] / "b1" / "Games.csv").read_text(encoding="utf-8")
    (tree["delta"] / "b1" / "Games.csv").write_text(
        raw_delta.replace(",95,100,", ",95.0,100.0,"), encoding="utf-8")
    g = readers.load_games()
    assert g.homeScore.dtype == np.dtype("int64")
    assert g.awayScore.dtype == np.dtype("int64")


def test_a_second_delta_still_discards_the_first(tree):
    """CHARACTERISATION, not an endorsement: the overlay does not compose.

    `_apply_delta` reads exactly one build, so staging b2 reverts b1's
    correction. This is an open finding with no live blast radius (there is no
    fetcher) and the fix is specified in `_apply_delta.__doc__`. The test is
    here so that whoever writes the fetcher finds the behaviour stated as a fact
    rather than discovering it on live data.
    """
    corrected = list(GAMES_ROWS[1])
    corrected[9] = 120
    _stage(tree, "b1", {"Games": _games_frame([tuple(corrected)])})
    assert int(readers.load_games().set_index("gameId").loc[22300002, "awayScore"]) == 120

    added = ("22300004", "2023-10-26 19:00:00", "Denver", "Nuggets", 1610612743,
             "Utah", "Jazz", 1610612762, 110, 102, 1610612743,
             "Regular Season", 19520.0, 103.0)
    _stage(tree, "b2", {"Games": _games_frame([added])})
    g = readers.load_games().set_index("gameId")
    assert len(g) == 4                             # b2's new game landed
    assert int(g.loc[22300002, "awayScore"]) == 100, (
        "b1's correction survived, so the overlay now composes and this "
        "characterisation test should be replaced by the real one")


def test_apply_delta_documents_what_composing_would_mean():
    """The specification for the fetcher author lives in the docstring."""
    doc = readers._apply_delta.__doc__ or ""
    for phrase in ("ORDERED FOLD", "DELETE SURVIVES A LATER BUILD",
                   "IDENTICAL RESULT FROM A REPLAY"):
        assert phrase in doc


# --------------------------------------------------------------------------
# canonical_gameid
# --------------------------------------------------------------------------

def test_canonical_gameid_normalises_padding_and_type():
    got = canonical_gameid(pd.Series([22300001, " 22300001 ", "22300001"]))
    assert list(got) == ["22300001"] * 3
    assert list(canonical_gameid(pd.Series([10300001]))) == ["10300001"]
    assert list(canonical_gameid(pd.Series(["300001"]))) == ["00300001"]


# --------------------------------------------------------------------------
# validate_delta
# --------------------------------------------------------------------------

def test_validate_delta_accepts_a_complete_delta(tree):
    d = _stage(tree, "b1", {"Games": _games_frame([GAMES_ROWS[1]])})
    rep = readers.validate_delta(d)
    assert rep["ok"], rep["problems"]
    info = rep["stems"]["Games"]
    assert info["rows"] == 1
    assert info["games_touched"] == 1
    assert info["games_replacing_base"] == 1
    assert info["games_new"] == 0
    assert info["unparseable_dates"] == 0
    assert info["duplicate_keys"] == 0


def test_validate_delta_counts_a_new_game_as_new(tree):
    added = ("22300004", "2023-10-26 19:00:00", "Denver", "Nuggets", 1610612743,
             "Utah", "Jazz", 1610612762, 110, 102, 1610612743,
             "Regular Season", 19520.0, 103.0)
    d = _stage(tree, "b1", {"Games": _games_frame([added])})
    rep = readers.validate_delta(d)
    assert rep["ok"], rep["problems"]
    assert rep["stems"]["Games"]["games_new"] == 1
    assert rep["stems"]["Games"]["games_replacing_base"] == 0


def test_validate_delta_rejects_a_missing_column(tree):
    d = _stage(tree, "b1", {"Games": _games_frame([GAMES_ROWS[1]])},
               drop={"Games": ("homeScore",)})
    rep = readers.validate_delta(d)
    assert not rep["ok"]
    assert any("homeScore" in p for p in rep["problems"])
    assert rep["stems"]["Games"]["missing_columns"] == ["homeScore"]


def test_validate_delta_rejects_an_unparseable_date(tree):
    bad = list(GAMES_ROWS[1])
    bad[1] = "not a date"
    d = _stage(tree, "b1", {"Games": _games_frame([tuple(bad)])})
    rep = readers.validate_delta(d)
    assert not rep["ok"]
    assert rep["stems"]["Games"]["unparseable_dates"] == 1
    assert any("does not" in p and "parse" in p for p in rep["problems"])


def test_validate_delta_rejects_a_duplicate_key(tree):
    d = _stage(tree, "b1", {"Games": _games_frame([GAMES_ROWS[1], GAMES_ROWS[1]])})
    rep = readers.validate_delta(d)
    assert not rep["ok"]
    assert rep["stems"]["Games"]["duplicate_keys"] == 1


def test_validate_delta_rejects_an_unknown_game_class(tree):
    bad = list(GAMES_ROWS[1])
    bad[0] = "92300002"                            # class digit 9
    d = _stage(tree, "b1", {"Games": _games_frame([tuple(bad)])})
    rep = readers.validate_delta(d)
    assert not rep["ok"]
    assert rep["stems"]["Games"]["unknown_classes"] == ["9"]
    assert "9" not in config.KNOWN_CLASSES


def test_validate_delta_rejects_an_empty_file(tree):
    d = _stage(tree, "b1", {"Games": _games_frame([])})
    rep = readers.validate_delta(d)
    assert not rep["ok"]
    assert any("0 rows" in p for p in rep["problems"])


def test_validate_delta_rejects_a_directory_with_no_delta_files(tree, tmp_path):
    empty = tmp_path / "nothing"
    empty.mkdir()
    rep = readers.validate_delta(empty)
    assert not rep["ok"]
    assert any("no delta file" in p for p in rep["problems"])


def test_validate_delta_rejects_a_path_that_is_not_a_directory(tmp_path):
    f = tmp_path / "a-file"
    f.write_text("x", encoding="utf-8")
    rep = readers.validate_delta(f)
    assert not rep["ok"]
    assert any("not a directory" in p for p in rep["problems"])


def test_validate_delta_validates_all_three_stems(tree):
    d = _stage(tree, "b1", {"Games": _games_frame([GAMES_ROWS[1]]),
                            "TeamStatistics": _team_frame(),
                            "PlayerStatistics": _player_frame()})
    rep = readers.validate_delta(d)
    assert rep["ok"], rep["problems"]
    assert set(rep["stems"]) == {"Games", "TeamStatistics", "PlayerStatistics"}


def test_validate_delta_report_formats_without_raising(tree):
    d = _stage(tree, "b1", {"Games": _games_frame([GAMES_ROWS[1]])},
               drop={"Games": ("homeScore",)})
    text = readers.format_delta_report(readers.validate_delta(d))
    assert "REFUSED" in text
    assert "PROBLEM" in text


def test_validate_delta_never_writes_anything(tree):
    """Validation inspects. It does not stage, flip or create."""
    d = _stage(tree, "b1", {"Games": _games_frame([GAMES_ROWS[1]])})
    before = {p: p.stat().st_mtime_ns for p in sorted(tree["root"].rglob("*")) if p.is_file()}
    readers.validate_delta(d)
    after = {p: p.stat().st_mtime_ns for p in sorted(tree["root"].rglob("*")) if p.is_file()}
    assert before == after


# --------------------------------------------------------------------------
# attach_ids copy semantics, which the read peak depends on.
# --------------------------------------------------------------------------

def test_attach_ids_copies_by_default_and_can_be_told_not_to():
    df = _games_frame()
    out = attach_ids(df, date_col="gameDateTimeEst")
    assert "season_start" not in df.columns, "the default must not mutate the caller's frame"
    assert "season_start" in out.columns

    df2 = _games_frame()
    out2 = attach_ids(df2, date_col="gameDateTimeEst", copy=False)
    assert out2 is df2
    assert "season_start" in df2.columns
    assert list(out.season_start) == list(out2.season_start)
    assert list(out.game_class) == list(out2.game_class)
