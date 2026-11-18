"""The data fingerprint: does a built model still match the data it came from.

WHAT THIS IS FOR. Nothing tied a bundle to its inputs, so a rebuild on changed
data, or a data refresh under an unchanged model, was undetectable. The build
now records a fingerprint per input file into ``metadata.json``
(``nba.train.run_training.build_data_fingerprint``) and the loader compares it
at startup (``nba.api.bundle.check_data_fingerprint``).

THE THREE CLAIMS THIS MODULE HOLDS, which are the three ways the feature can be
wrong rather than merely absent:

1. A changed input file produces a warning that NAMES the file.
2. An unchanged one produces nothing at all. A check that cries wolf on a clean
   tree is worse than no check, because the next real warning is ignored.
3. A bundle built before the fingerprint existed loads in SILENCE. Every bundle
   in the repository today is one of those, so if this were wrong the warning
   would be permanent and meaningless from the day it shipped.

Plus the cost claim, which is the reason only two of the four recorded fields
are compared at load: the check must not read file CONTENT. That is asserted by
denying it the ability to, rather than by timing it.

Nothing here reads the real data tree. Every fixture is a handful of bytes in
pytest's temp directory, so the whole module runs on a checkout with no CSVs.
"""
from __future__ import annotations

import builtins
import json
import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from nba.api import bundle as bundle_mod          # noqa: E402
from nba.train import run_training as trainer     # noqa: E402

ARTIFACTS = BACKEND / "artifacts"


# ---------------------------------------------------------------------------
# Fixtures: a tiny data tree, and a fingerprint of it.
# ---------------------------------------------------------------------------

GAMES = ("gameId,gameDateTimeEst,winner\n"
         "0022300001,2023-10-24 19:30:00,1610612738\n"
         "0022300002,2023-10-25 22:00:00,1610612756\n")
TEAMS = ("gameId,teamId,win\n"
         "0022300001,1610612738,1\n"
         "0022300002,1610612756,1\n")
PLAYERS = ("personId,gameId,numMinutes\n"
           "2544,0022300001,34.5\n"
           "201939,0022300002,31.2\n")

CONTENTS = {"Games.csv": GAMES, "TeamStatistics.csv": TEAMS,
            "PlayerStatistics.csv": PLAYERS}


@pytest.fixture
def tree(tmp_path):
    """A raw directory holding the three files the model reads, plus an empty
    updates directory, so no delta is staged."""
    raw = tmp_path / "raw"
    raw.mkdir()
    for name, text in CONTENTS.items():
        (raw / name).write_text(text, encoding="utf-8", newline="")
    (tmp_path / "updates").mkdir()
    return tmp_path


def fingerprint_of(tree, **kw):
    return trainer.build_data_fingerprint(
        raw_dir=tree / "raw", updates_dir=tree / "updates", verbose=False, **kw)


def check(tree, fingerprint):
    """The loader's comparison, pointed at the temp tree."""
    meta = {bundle_mod.FINGERPRINT_KEY: fingerprint}
    return bundle_mod.check_data_fingerprint(
        meta, roots={"raw": tree / "raw", "updates": tree / "updates"},
        updates_dir=tree / "updates")


def shift_mtime(path, seconds):
    """Move a file's modification time without touching its bytes."""
    st = path.stat()
    os.utime(path, (st.st_atime, st.st_mtime + seconds))


# ---------------------------------------------------------------------------
# 1. What the build records.
# ---------------------------------------------------------------------------

def test_the_fingerprint_records_the_four_fields_per_input_file(tree):
    fp = fingerprint_of(tree)
    assert fp["schema"] == bundle_mod.FINGERPRINT_SCHEMA
    assert set(fp["files"]) == {"raw/" + n for n in CONTENTS}
    for key, rec in fp["files"].items():
        assert rec["bytes"] == (tree / "raw" / key.split("/")[1]).stat().st_size
        assert len(rec["sha256"]) == 64, rec
        assert rec["rows"] == 2, (key, rec)
        assert rec["mtime_utc"].endswith("Z")


def test_the_fingerprint_is_only_the_files_the_model_reads(tree):
    """A fingerprint of the whole 650 MB tree would cost more and prove less."""
    (tree / "raw" / "Advanced.csv").write_text("player_id,per\nx,1\n",
                                               encoding="utf-8")
    fp = fingerprint_of(tree)
    assert "raw/Advanced.csv" not in fp["files"]
    assert trainer.FINGERPRINTED_INPUTS == ("Games.csv", "TeamStatistics.csv",
                                            "PlayerStatistics.csv")


def test_the_fingerprint_is_json_serialisable(tree):
    """It is written into metadata.json, so it has to survive a round trip."""
    fp = fingerprint_of(tree)
    assert json.loads(json.dumps(fp)) == fp


def test_a_file_absent_at_build_time_is_recorded_as_absent(tree):
    (tree / "raw" / "PlayerStatistics.csv").unlink()
    fp = fingerprint_of(tree)
    assert fp["files"]["raw/PlayerStatistics.csv"] == {"absent": True}
    # And it must not then warn about a file it never saw.
    assert check(tree, fp) == []


def test_the_fingerprint_records_a_staged_delta(tree):
    delta = tree / "updates" / "delta" / "20260101T000000Z_abc1234"
    delta.mkdir(parents=True)
    (delta / "Games.csv").write_text(GAMES, encoding="utf-8", newline="")
    (tree / "updates" / "delta" / "CURRENT").write_text(
        "20260101T000000Z_abc1234", encoding="utf-8")

    fp = fingerprint_of(tree)
    assert fp[bundle_mod.DELTA_POINTER_KEY] == "20260101T000000Z_abc1234"
    assert "updates/delta/20260101T000000Z_abc1234/Games.csv" in fp["files"]
    assert check(tree, fp) == []


# ---------------------------------------------------------------------------
# 2. An unchanged tree says nothing. A changed one names what changed.
# ---------------------------------------------------------------------------

def test_an_unchanged_tree_produces_no_warning(tree):
    fp = fingerprint_of(tree)
    assert check(tree, fp) == []


def test_a_changed_input_file_warns_and_names_it(tree):
    fp = fingerprint_of(tree)
    with open(tree / "raw" / "Games.csv", "a", encoding="utf-8", newline="") as fh:
        fh.write("0022300003,2023-10-26 19:00:00,1610612747\n")

    problems = check(tree, fp)
    assert problems, "an appended input file produced no warning at all"
    named = [p for p in problems if "raw/Games.csv" in p]
    assert named, problems
    assert "bytes" in named[0], named[0]
    # And it must not implicate the two files that did not change.
    assert not [p for p in problems if "TeamStatistics" in p or "Player" in p]


def test_only_the_changed_file_is_named_when_several_exist(tree):
    fp = fingerprint_of(tree)
    (tree / "raw" / "PlayerStatistics.csv").write_text(
        PLAYERS + "203999,0022300002,12.0\n", encoding="utf-8", newline="")
    problems = check(tree, fp)
    assert [p for p in problems if "raw/PlayerStatistics.csv" in p]
    assert not [p for p in problems if "raw/Games.csv" in p]


def test_a_rewritten_file_of_the_same_length_warns_through_its_mtime(tree):
    """Same byte count, different bytes. The size check cannot see this one, so
    this is the case the modification time is carried for."""
    fp = fingerprint_of(tree)
    same_length = GAMES.replace("1610612738", "1610612739")
    assert len(same_length) == len(GAMES)
    path = tree / "raw" / "Games.csv"
    path.write_text(same_length, encoding="utf-8", newline="")
    shift_mtime(path, 7200)                    # a clearly different mtime

    problems = check(tree, fp)
    assert [p for p in problems if "raw/Games.csv" in p], problems


def test_a_touched_file_says_the_bytes_may_be_identical(tree):
    """Restoring a file from a backup changes the mtime and nothing else. The
    warning has to say so, or the first false positive teaches the reader to
    ignore the next real one."""
    fp = fingerprint_of(tree)
    shift_mtime(tree / "raw" / "TeamStatistics.csv", 86400)

    problems = check(tree, fp)
    named = [p for p in problems if "raw/TeamStatistics.csv" in p]
    assert named, problems
    assert "size is unchanged" in named[0], named[0]
    assert "re-copy" in named[0], named[0]


def test_a_missing_file_warns_that_it_is_gone(tree):
    fp = fingerprint_of(tree)
    (tree / "raw" / "Games.csv").unlink()
    problems = check(tree, fp)
    named = [p for p in problems if "raw/Games.csv" in p]
    assert named, problems
    assert "no longer there" in named[0], named[0]


def test_a_checkout_with_no_data_at_all_is_silent(tree):
    """CI is this case, and so is any clone that was never given the CSVs. The
    data is absent by design there, so a drift warning would be noise on every
    single run, and noise on every run is how a real warning gets missed."""
    fp = fingerprint_of(tree)
    for name in CONTENTS:
        (tree / "raw" / name).unlink()
    (tree / "raw").rmdir()
    assert not (tree / "raw").exists()
    assert check(tree, fp) == []


def test_a_file_missing_from_a_root_that_exists_still_warns(tree):
    """The clause above must not swallow a real deletion: the distinction is
    the ROOT being absent, not the file."""
    fp = fingerprint_of(tree)
    (tree / "raw" / "Games.csv").unlink()
    assert (tree / "raw").is_dir()
    assert [p for p in check(tree, fp) if "raw/Games.csv" in p]


def test_a_delta_staged_after_the_build_warns(tree):
    """A delta replaces base rows at gameId granularity, so staging one changes
    the effective inputs without changing a byte under data/raw."""
    fp = fingerprint_of(tree)
    (tree / "updates" / "delta").mkdir(parents=True, exist_ok=True)
    (tree / "updates" / "delta" / "CURRENT").write_text(
        "20260101T000000Z_abc1234", encoding="utf-8")

    problems = check(tree, fp)
    assert [p for p in problems if "delta" in p], problems


def test_every_warning_points_at_how_to_settle_it(tree):
    fp = fingerprint_of(tree)
    (tree / "raw" / "Games.csv").unlink()
    problems = check(tree, fp)
    tail = problems[-1]
    assert "data_manifest.py" in tail and "sha256" in tail, tail


# ---------------------------------------------------------------------------
# 3. Silence for a bundle that predates this, and for nonsense.
# ---------------------------------------------------------------------------

def test_a_bundle_with_no_fingerprint_loads_silently():
    """Every bundle in the repository today is one of these."""
    assert bundle_mod.check_data_fingerprint({}) == []
    assert bundle_mod.check_data_fingerprint({"build_id": "x"}) == []
    assert bundle_mod.check_data_fingerprint({"data_fingerprint": None}) == []
    assert bundle_mod.check_data_fingerprint({"data_fingerprint": {}}) == []
    assert bundle_mod.check_data_fingerprint(None) == []


def test_the_real_bundles_in_this_checkout_are_silent():
    """Measured, not assumed: the committed bundles carry no fingerprint, so
    they must produce no warning on any machine, whatever data is present."""
    builds = [d for d in ARTIFACTS.glob("*/") if (d / "metadata.json").is_file()]
    if not builds:
        pytest.skip("this checkout holds no build with a metadata.json")
    for d in builds:
        meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
        if bundle_mod.FINGERPRINT_KEY in meta:
            continue
        assert bundle_mod.check_data_fingerprint(meta) == [], d.name


def test_an_unknown_schema_says_it_was_not_checked_rather_than_guessing():
    problems = bundle_mod.check_data_fingerprint(
        {"data_fingerprint": {"schema": "nba-data-fingerprint/99",
                              "files": {"raw/Games.csv": {"bytes": 1}}}})
    assert len(problems) == 1, problems
    assert "NOT checked" in problems[0], problems
    # It must not claim the data changed, because it did not look.
    assert "different data" not in problems[0]


def test_an_unknown_root_is_reported_as_unchecked_not_as_changed(tree):
    problems = check(tree, {"schema": bundle_mod.FINGERPRINT_SCHEMA,
                            "files": {"somewhere/else.csv": {"bytes": 1}},
                            bundle_mod.DELTA_POINTER_KEY: None})
    assert [p for p in problems if "not checked" in p], problems


# ---------------------------------------------------------------------------
# 4. The cost claim: the load-time check must not read file content.
# ---------------------------------------------------------------------------

def test_the_load_time_check_opens_no_data_file(tree, monkeypatch):
    """The reason only size and mtime are compared is that hashing 346 MB at
    every process start is unacceptable. This asserts the shape of that promise
    rather than a timing: any attempt to open a file under the fingerprinted
    directory fails the test."""
    fp = fingerprint_of(tree)
    real_open = builtins.open
    raw = (tree / "raw").resolve()

    def guarded(file, *a, **kw):
        try:
            where = Path(file).resolve()
        except (TypeError, ValueError, OSError):
            return real_open(file, *a, **kw)
        assert raw not in where.parents, (
            "the load-time fingerprint check opened " + str(where)
            + ". It is allowed one stat() per file and nothing else: reading "
              "content here would hash about 346 MB at every startup.")
        return real_open(file, *a, **kw)

    monkeypatch.setattr(builtins, "open", guarded)
    assert check(tree, fp) == []


def test_the_payload_states_which_fields_are_checked_at_load(tree):
    """The file says what was verified and what was only recorded, so a reader
    of metadata.json does not have to infer it from the loader's source."""
    fp = fingerprint_of(tree)
    assert fp["checked_at_load"] == list(bundle_mod.CHEAP_FINGERPRINT_FIELDS)
    assert fp["recorded_only"] == list(bundle_mod.BUILD_ONLY_FINGERPRINT_FIELDS)
    assert set(fp["checked_at_load"]) == {"bytes", "mtime_utc"}
    assert "sha256" in fp["recorded_only"]
    assert fp["why_not_hashed_at_load"]


def test_the_check_never_raises_on_a_hand_edited_payload(tree):
    """A fingerprint is provenance. A malformed one must not stop the model
    answering the question it exists to answer."""
    for junk in ({"schema": bundle_mod.FINGERPRINT_SCHEMA, "files": "nonsense"},
                 {"schema": bundle_mod.FINGERPRINT_SCHEMA,
                  "files": {"raw/Games.csv": "nonsense"}},
                 {"schema": bundle_mod.FINGERPRINT_SCHEMA, "files": {}},
                 {"schema": bundle_mod.FINGERPRINT_SCHEMA,
                  "files": {"raw/Games.csv": {}}},
                 {"schema": bundle_mod.FINGERPRINT_SCHEMA,
                  "files": {"raw/Games.csv": {"bytes": "about a megabyte"}}},
                 {"schema": bundle_mod.FINGERPRINT_SCHEMA,
                  "files": {"raw/Games.csv": {"bytes": None,
                                              "mtime_utc": 17}}}):
        assert isinstance(check(tree, junk), list)


def test_an_unreadable_size_is_reported_as_unchecked(tree):
    """A hand-edited field must produce a sentence, not a traceback, and must
    not be dressed up as evidence that the data changed."""
    problems = check(tree, {"schema": bundle_mod.FINGERPRINT_SCHEMA,
                            "files": {"raw/Games.csv": {"bytes": "lots"}},
                            bundle_mod.DELTA_POINTER_KEY: None})
    assert [p for p in problems if "not checked" in p], problems
    assert not [p for p in problems if "different data" in p], problems
