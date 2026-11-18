"""Atomicity and vintage stamping for the six-stage interim rebuild.

WHAT THIS PINS. The feature rebuild was the one step in the project with no
atomicity. Six stages run in sequence, ``data/interim/`` is 164 MB and
``player_games.pkl`` alone is 120 MB, so the run is long enough to be
interrupted, and every stage wrote its pickle straight to the final path. A
kill after ``elo.main()`` and before ``rotation.main()`` left Elo from the new
data beside a rotation rollup from the old, with no manifest and no vintage
stamp, and ``build_training_frame`` joined the two without complaint.

Three groups:

  atomic writes    ``<name>.pkl.tmp`` then ``os.replace``, so a reader that
                   arrives mid-write sees a whole file or the previous whole
                   file, never a truncated one.
  the stamps       Each stage records when it completed and the vintage of the
                   source data it was built from.
  the join gate    A mixed or partially stamped tree is REFUSED. A wholly
                   unstamped tree, which is every tree built before this
                   existed, warns and proceeds, because an unknown vintage is
                   not a wrong one.

Nothing in this file needs the raw data, the interim pickles or a bundle: the
vintages are synthesised in ``tmp_path``. The source-contract test at the end
reads the six stage modules as text, which is the assertion that would have
caught the omission in the first place.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from nba.features import vintage
from nba.train import run_training

BACKEND = Path(__file__).resolve().parents[1]
FEATURES = BACKEND / "nba" / "features"

#: Every stage, with the module that implements it and the frame it writes.
STAGE_MODULES = {
    "spine": "spine.py",
    "elo": "elo.py",
    "rest": "rest.py",
    "player_index": "player_index.py",
    "rotation": "rotation.py",
    "team_form": "team_form.py",
}


def _raw_tree(tmp_path, name, size):
    """A fake raw directory whose file sizes define its vintage."""
    d = tmp_path / name
    d.mkdir()
    for f in vintage.RAW_INPUTS:
        (d / f).write_bytes(b"x" * size)
    return d


def _tree(tmp_path, stages, raw, manifest=None):
    """An interim directory holding `stages`, each stamped against `raw`."""
    interim = tmp_path / "interim"
    interim.mkdir(exist_ok=True)
    mpath = manifest or (interim / "manifest.json")
    for stage in stages:
        for name in vintage.STAGE_OUTPUTS[stage]:
            (interim / name).write_bytes(b"frame")
        vintage.stamp_stage(stage, path=mpath, raw_dir=raw,
                            updates_dir=tmp_path / "no-updates")
    return interim, mpath


# ---------------------------------------------------------------------------
# Atomic writes.
# ---------------------------------------------------------------------------

def test_atomic_to_pickle_lands_the_whole_frame_and_leaves_no_temp(tmp_path):
    df = pd.DataFrame({"a": [1, 2, 3], "b": ["x", "y", "z"]})
    out = tmp_path / "team_games.pkl"

    vintage.atomic_to_pickle(df, out)

    assert out.is_file()
    assert not (tmp_path / "team_games.pkl.tmp").exists()
    pd.testing.assert_frame_equal(pd.read_pickle(out), df)


def test_atomic_to_pickle_never_truncates_the_previous_file(tmp_path):
    """The failure this removes: a half-written pickle at the final path.

    A write that raises part way through must leave the file that was there,
    because the next stage reads that path and a truncated pickle is an
    unpickling error in a stage that has nothing to do with the one that died.
    """
    out = tmp_path / "rest.pkl"
    vintage.atomic_to_pickle(pd.DataFrame({"a": [1]}), out)
    before = out.read_bytes()

    class Exploding:
        def to_pickle(self, path):
            Path(path).write_bytes(b"half a frame")
            raise OSError("disk full")

    with pytest.raises(OSError):
        vintage.atomic_to_pickle(Exploding(), out)

    assert out.read_bytes() == before
    pd.testing.assert_frame_equal(pd.read_pickle(out), pd.DataFrame({"a": [1]}))


def test_atomic_write_text_gives_a_text_file_the_same_guarantee(tmp_path):
    out = tmp_path / "elo_state.json"
    vintage.atomic_write_text(out, json.dumps({"k": 1}))
    assert json.loads(out.read_text(encoding="utf-8")) == {"k": 1}
    assert not (tmp_path / "elo_state.json.tmp").exists()


def test_the_temp_file_is_a_sibling_so_the_replace_is_atomic(tmp_path):
    """os.replace is only atomic within one filesystem, and data/interim can
    be on a different volume from the system temp directory."""
    source = (FEATURES / "vintage.py").read_text(encoding="utf-8")
    assert "path.with_name(path.name" in source
    assert "tempfile" not in source


# ---------------------------------------------------------------------------
# The stamps.
# ---------------------------------------------------------------------------

def test_the_source_vintage_opens_nothing_and_still_changes_with_the_inputs(
        tmp_path):
    small = _raw_tree(tmp_path, "small", 10)
    large = _raw_tree(tmp_path, "large", 20)

    a = vintage.source_vintage(raw_dir=small, updates_dir=tmp_path / "none")
    b = vintage.source_vintage(raw_dir=large, updates_dir=tmp_path / "none")

    assert a["digest"] != b["digest"]
    assert a["digest"] == vintage.source_vintage(
        raw_dir=small, updates_dir=tmp_path / "none")["digest"]
    for name in vintage.RAW_INPUTS:
        assert a["files"]["raw/" + name]["bytes"] == 10
    assert "no file is opened" in a["basis"]


def test_an_absent_raw_file_is_recorded_as_absent_not_omitted(tmp_path):
    vint = vintage.source_vintage(raw_dir=tmp_path / "nothing-here",
                                  updates_dir=tmp_path / "none")
    for name in vintage.RAW_INPUTS:
        assert vint["files"]["raw/" + name] == {"absent": True}


def test_stamp_stage_records_the_completion_and_the_vintage(tmp_path):
    raw = _raw_tree(tmp_path, "raw", 10)
    _, mpath = _tree(tmp_path, ["spine"], raw)

    doc = json.loads(mpath.read_text(encoding="utf-8"))
    assert doc["schema"] == vintage.MANIFEST_SCHEMA
    entry = doc["stages"]["spine"]
    assert entry["stage"] == "spine"
    assert entry["outputs"] == ["team_games.pkl"]
    assert entry["completed_utc"]
    assert entry["source_vintage"]["digest"]


def test_stamping_one_stage_leaves_the_others_intact(tmp_path):
    raw = _raw_tree(tmp_path, "raw", 10)
    _, mpath = _tree(tmp_path, ["spine", "elo"], raw)
    vintage.stamp_stage("rest", path=mpath, raw_dir=raw,
                        updates_dir=tmp_path / "none")
    doc = json.loads(mpath.read_text(encoding="utf-8"))
    assert set(doc["stages"]) == {"spine", "elo", "rest"}


def test_an_unreadable_manifest_is_reported_and_then_rewritten(tmp_path):
    mpath = tmp_path / "manifest.json"
    mpath.write_text("{ truncated", encoding="utf-8")
    assert vintage.read_manifest(mpath)["unreadable"] == str(mpath)

    raw = _raw_tree(tmp_path, "raw", 10)
    vintage.stamp_stage("spine", path=mpath, raw_dir=raw,
                        updates_dir=tmp_path / "none")
    doc = vintage.read_manifest(mpath)
    assert "unreadable" not in doc
    assert "spine" in doc["stages"]


# ---------------------------------------------------------------------------
# The join gate.
# ---------------------------------------------------------------------------

def test_one_vintage_across_every_stage_is_consistent(tmp_path):
    raw = _raw_tree(tmp_path, "raw", 10)
    interim, mpath = _tree(tmp_path, list(vintage.FRAME_STAGES), raw)

    status = vintage.assert_consistent_vintages(path=mpath, interim=interim)

    assert status["verdict"] == "consistent"
    assert sorted(status["stages_stamped"]) == sorted(vintage.FRAME_STAGES)
    assert len(status["vintages"]) == 1


def test_two_vintages_in_one_tree_are_refused(tmp_path):
    """The exact failure: Elo from the new data beside a rotation rollup from
    the old, joined without complaint."""
    old = _raw_tree(tmp_path, "old", 10)
    new = _raw_tree(tmp_path, "new", 20)
    interim, mpath = _tree(tmp_path, ["spine", "rest", "player_index",
                                      "rotation", "team_form"], old)
    _tree(tmp_path, ["elo"], new, manifest=mpath)

    with pytest.raises(vintage.MixedVintageError) as exc:
        vintage.assert_consistent_vintages(path=mpath, interim=interim)

    message = str(exc.value)
    assert "DIFFERENT source vintages" in message
    assert "elo" in message and "rotation" in message
    assert "refresh_state.py --rebuild" in message
    assert vintage.vintage_status(path=mpath, interim=interim)["verdict"] == "mixed"


def test_a_partly_stamped_tree_is_refused(tmp_path):
    """What an interrupted rebuild leaves: the stages that finished are
    stamped and the stages that did not are the previous run's output."""
    raw = _raw_tree(tmp_path, "raw", 10)
    interim, mpath = _tree(tmp_path, ["spine", "elo"], raw)
    # rotation.pkl is on disk from an earlier run and carries no stamp.
    (interim / "rotation.pkl").write_bytes(b"older frame")

    with pytest.raises(vintage.MixedVintageError) as exc:
        vintage.assert_consistent_vintages(path=mpath, interim=interim)

    message = str(exc.value)
    assert "only partly stamped" in message
    assert "rotation" in message


def test_a_wholly_unstamped_tree_warns_and_proceeds(tmp_path, capsys):
    """Every interim tree built before stamping existed is in this state.

    Refusing it would break every working checkout on the next command, to
    report a condition that is unknown rather than wrong.
    """
    interim = tmp_path / "interim"
    interim.mkdir()
    for stage in vintage.FRAME_STAGES:
        for name in vintage.STAGE_OUTPUTS[stage]:
            (interim / name).write_bytes(b"frame")

    status = vintage.assert_consistent_vintages(
        path=tmp_path / "absent-manifest.json", interim=interim)

    assert status["verdict"] == "unstamped"
    out = capsys.readouterr().out
    assert "WARNING" in out
    assert "UNKNOWN" in out
    assert "refresh_state.py --rebuild" in out


def test_an_empty_interim_tree_is_not_an_error(tmp_path):
    """A clone with no interim data must not raise here. The frame builder's
    own missing-file error is the right message for that case."""
    interim = tmp_path / "interim"
    interim.mkdir()
    status = vintage.assert_consistent_vintages(
        path=tmp_path / "none.json", interim=interim)
    assert status["verdict"] == "unstamped"
    assert status["stages_present"] == []


def test_the_escape_hatch_downgrades_the_refusal(tmp_path, monkeypatch, capsys):
    old = _raw_tree(tmp_path, "old", 10)
    new = _raw_tree(tmp_path, "new", 20)
    interim, mpath = _tree(tmp_path, ["spine"], old)
    _tree(tmp_path, ["elo"], new, manifest=mpath)

    monkeypatch.setenv(vintage.ALLOW_MIXED_ENV, "1")
    status = vintage.assert_consistent_vintages(path=mpath, interim=interim)

    assert status["verdict"] == "mixed"
    assert "WARNING" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# Source contracts.
# ---------------------------------------------------------------------------

def test_every_stage_writes_atomically_and_stamps_itself():
    """The assertion that would have caught this in the first place."""
    for stage, filename in STAGE_MODULES.items():
        source = (FEATURES / filename).read_text(encoding="utf-8")
        assert "vintage.atomic_to_pickle(" in source, (
            filename + " still writes its pickle to the final path")
        assert ".to_pickle(OUT)" not in source, (
            filename + " still calls to_pickle on the final path directly")
        assert 'vintage.stamp_stage("' + stage + '"' in source, (
            filename + " does not stamp its vintage, so an interrupted "
            "rebuild leaves it indistinguishable from a complete one")


def test_the_elo_state_json_write_is_atomic_too():
    source = (FEATURES / "elo.py").read_text(encoding="utf-8")
    assert "vintage.atomic_write_text(STATE_OUT" in source
    assert "STATE_OUT.write_text(" not in source


def test_every_stage_in_the_rebuild_sequence_has_a_declared_output():
    """refresh_state.py runs six stages. All six must be in STAGE_OUTPUTS, or
    a stage can be interrupted with nothing watching it."""
    driver = (BACKEND / "scripts" / "refresh_state.py").read_text(encoding="utf-8")
    for stage in STAGE_MODULES:
        assert stage + "." in driver or stage in driver, stage
        assert stage in vintage.STAGE_OUTPUTS, stage
    assert set(vintage.FRAME_STAGES) <= set(vintage.STAGE_OUTPUTS)


def test_the_raw_inputs_agree_with_the_trainers_fingerprinted_inputs():
    """Two modules name the same three files for different reasons. They must
    not drift apart: a file in one and not the other is a file whose change
    moves a model without moving a vintage, or the reverse."""
    assert tuple(vintage.RAW_INPUTS) == tuple(run_training.FINGERPRINTED_INPUTS)
