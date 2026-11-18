"""Tests for scripts/refresh_state.py, and in particular for stage_delta.

The load-bearing group is the first one. `stage_delta` used to compute
`dest = paths.DELTA / src.name` and then run an unconditional
`shutil.rmtree(dest)`. `Path(".").name` is the empty string and
`paths.DELTA / "" == paths.DELTA`, so `--stage-delta .` removed the whole
staging tree, every staged build and the CURRENT pointer, permanently and not to
the Recycle Bin. `paths.assert_writable` did not help, because
`data/updates/delta` is not a protected path.

Nothing here touches the real data tree: every test builds its own
`updates/delta` under pytest's temp directory.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))

import refresh_state as rs            # noqa: E402

from nba import paths                 # noqa: E402
from nba.ingest import readers        # noqa: E402

from tests.test_readers import (GAMES_ROWS, _games_frame,  # noqa: E402
                                _player_frame, _team_frame, _write)


@pytest.fixture
def tree(tmp_path, monkeypatch):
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


def _good_src(tmp_path, name="20261119T1200Z", rows=None):
    src = tmp_path / "incoming" / name
    src.mkdir(parents=True)
    _write(src / "Games.csv", _games_frame(rows or [GAMES_ROWS[1]]))
    return src


# --------------------------------------------------------------------------
# The rmtree footgun.
# --------------------------------------------------------------------------

def test_staging_dot_is_refused_and_the_staging_tree_survives(tree, tmp_path,
                                                              monkeypatch):
    """PINS: the unconditional rmtree on a path derived from src.name.

    `Path(".").name` is "", so the old code resolved dest to the staging root
    itself and removed it. Both halves are asserted: the refusal, and that
    everything already staged is still there afterwards.
    """
    existing = tree["delta"] / "b0"
    existing.mkdir()
    _write(existing / "Games.csv", _games_frame([GAMES_ROWS[1]]))
    (tree["delta"] / "CURRENT").write_text("b0", encoding="utf-8")

    # Exactly what `--stage-delta .` hands stage_delta: Path("."), whose .name
    # is "", not a normalised absolute path.
    cwd = tmp_path / "somewhere"
    cwd.mkdir()
    _write(cwd / "Games.csv", _games_frame([GAMES_ROWS[1]]))
    monkeypatch.chdir(cwd)
    assert Path(".").name == ""
    with pytest.raises(SystemExit) as exc:
        rs.stage_delta(Path("."))
    assert "build name" in str(exc.value)

    assert tree["delta"].is_dir()
    assert (existing / "Games.csv").exists()
    assert (tree["delta"] / "CURRENT").read_text(encoding="utf-8") == "b0"


def test_a_dest_equal_to_the_staging_root_is_refused_outright(tree):
    """The second guard, tested directly: even a name that passes the pattern
    must not resolve to the staging root or outside it."""
    with pytest.raises(SystemExit):
        rs._resolved_build_dest("")
    with pytest.raises(SystemExit):
        rs._resolved_build_dest("..")
    with pytest.raises(SystemExit) as exc:
        rs._resolved_build_dest("sub/deeper")
    assert "not directly inside" in str(exc.value) or "build name" in str(exc.value)


@pytest.mark.parametrize("name", ["", ".", "..", "a", "ab", "/abs", "..\\up",
                                  "has space", "x" * 65, "-leading"])
def test_unusable_build_names_are_refused(tree, name):
    with pytest.raises(SystemExit):
        rs._resolved_build_dest(name)


def test_a_usable_build_name_resolves_inside_the_staging_root(tree):
    dest = rs._resolved_build_dest("20261119T1200Z")
    assert dest.parent == tree["delta"].resolve()
    assert dest.name == "20261119T1200Z"


# --------------------------------------------------------------------------
# Refuse rather than delete.
# --------------------------------------------------------------------------

def test_restaging_an_existing_build_is_refused_without_force(tree, tmp_path):
    src = _good_src(tmp_path)
    rs.stage_delta(src)
    marker = tree["delta"] / src.name / "Games.csv"
    stamp = marker.stat().st_mtime_ns

    with pytest.raises(SystemExit) as exc:
        rs.stage_delta(src)
    assert "already exists" in str(exc.value)
    assert marker.stat().st_mtime_ns == stamp, "the existing build was touched"


def test_force_moves_the_existing_build_aside_and_deletes_nothing(tree, tmp_path):
    src = _good_src(tmp_path)
    rs.stage_delta(src)
    old_text = (tree["delta"] / src.name / "Games.csv").read_text(encoding="utf-8")

    rows = list(GAMES_ROWS[1])
    rows[9] = 120
    _write(src / "Games.csv", _games_frame([tuple(rows)]))
    rs.stage_delta(src, force=True)

    aside = [p for p in tree["delta"].iterdir() if ".superseded-" in p.name]
    assert len(aside) == 1, "the previous build must still be on disk"
    assert (aside[0] / "Games.csv").read_text(encoding="utf-8") == old_text
    assert "120" in (tree["delta"] / src.name / "Games.csv").read_text(encoding="utf-8")


def test_an_existing_dest_that_is_not_provably_ours_is_refused_even_with_force(tree, tmp_path):
    src = _good_src(tmp_path)
    squatter = tree["delta"] / src.name
    squatter.mkdir(parents=True)
    (squatter / "notes.txt").write_text("someone else's directory", encoding="utf-8")

    with pytest.raises(SystemExit) as exc:
        rs.stage_delta(src, force=True)
    assert "not provably a staged delta" in str(exc.value)
    assert (squatter / "notes.txt").exists()


def test_a_dest_holding_a_subdirectory_is_not_provably_ours(tree):
    dest = tree["delta"] / "20261119T1200Z"
    (dest / "inner").mkdir(parents=True)
    why = rs._prove_own_staging_dir(dest)
    assert any("subdirectory" in w for w in why)


def test_a_clean_staged_dest_is_provably_ours(tree, tmp_path):
    src = _good_src(tmp_path)
    rs.stage_delta(src)
    assert rs._prove_own_staging_dir(tree["delta"] / src.name) == []


def test_stage_delta_calls_no_rmtree(monkeypatch, tree, tmp_path):
    """Belt and braces: staging must not reach shutil.rmtree at all."""
    def boom(*a, **k):
        raise AssertionError("stage_delta called shutil.rmtree")
    monkeypatch.setattr(rs.shutil, "rmtree", boom)
    src = _good_src(tmp_path)
    rs.stage_delta(src)
    rows = list(GAMES_ROWS[1]); rows[9] = 120
    _write(src / "Games.csv", _games_frame([tuple(rows)]))
    rs.stage_delta(src, force=True)


# --------------------------------------------------------------------------
# Validation is a precondition of promotion.
# --------------------------------------------------------------------------

def test_a_failing_delta_is_not_promoted(tree, tmp_path):
    src = tmp_path / "incoming" / "20261119T1200Z"
    src.mkdir(parents=True)
    _write(src / "Games.csv", _games_frame([GAMES_ROWS[1]]),
           drop=("gameDateTimeEst",))
    with pytest.raises(SystemExit) as exc:
        rs.stage_delta(src)
    assert "problem" in str(exc.value)
    assert not (tree["delta"] / src.name).exists()
    assert not (tree["delta"] / "CURRENT").exists()


def test_force_promotes_a_failing_delta_and_says_so(tree, tmp_path, capsys):
    src = tmp_path / "incoming" / "20261119T1200Z"
    src.mkdir(parents=True)
    _write(src / "Games.csv", _games_frame([GAMES_ROWS[1]]),
           drop=("gameDateTimeEst",))
    rs.stage_delta(src, force=True)
    out = capsys.readouterr().out
    assert "--force" in out
    assert (tree["delta"] / "CURRENT").read_text(encoding="utf-8") == src.name


def test_a_source_with_stray_files_is_refused(tree, tmp_path):
    src = _good_src(tmp_path)
    (src / "README.md").write_text("notes", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        rs.stage_delta(src)
    assert "README.md" in str(exc.value)
    assert not (tree["delta"] / src.name).exists()


def test_the_happy_path_flips_current_atomically(tree, tmp_path):
    src = _good_src(tmp_path)
    build = rs.stage_delta(src)
    assert build == src.name
    assert (tree["delta"] / "CURRENT").read_text(encoding="utf-8") == build
    assert not (tree["delta"] / "CURRENT.tmp").exists()
    assert (tree["delta"] / build / "Games.csv").exists()
    # and the overlay is live through the reader
    g = readers.load_games()
    assert len(g) == 3


def test_watermark_reads_through_the_overlay(tree, tmp_path):
    # Later than every base row, so the watermark must move onto it.
    src = _good_src(tmp_path, rows=[
        ("22300004", "2024-05-01 19:00:00", "Denver", "Nuggets", 1610612743,
         "Utah", "Jazz", 1610612762, 110, 102, 1610612743,
         "Regular Season", 19520.0, 103.0)])
    rs.stage_delta(src)
    wm = rs.watermark()
    assert wm["n_games_total"] == 4
    assert wm["last_completed_gameId"] == "22300004"
    assert pd.Timestamp(wm["refetch_from"]) == (
        pd.Timestamp("2024-05-01 19:00:00") - pd.Timedelta(days=rs.LOOKBACK_DAYS))
