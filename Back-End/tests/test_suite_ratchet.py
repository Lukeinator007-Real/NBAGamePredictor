"""The ratchet that stops the evidence quietly shrinking, or quietly lagging.

Round 2, regression 28. `.github/workflows/ci.yml` carried
`NBA_MIN_EXECUTED: "415"`, chosen when 444 tests were collected, with a comment
calling itself a ratchet whose gap was "eleven below measured". By round 2 the
suite collected 537, a runner-shaped checkout executed 512, and the real slack
was about 97 tests: `test_api_batch.py` (50) and `test_bundle_format.py` (47)
could both have vanished entirely and the job would still have passed.

The number was not wrong when it was written. What was missing is that nothing
watched the GAP, so the one mechanism that existed to stop the evidence
shrinking stopped being one without anybody noticing. These tests are what
watch it now: the file's own consistency with the suite on disk, and the
verdict function's behaviour in every direction that matters.

Nothing here is gated on data or on a bundle.
"""
from __future__ import annotations

import json

import pytest

from nba import paths

#: The live conftest module, as pytest imported it. Taken from sys.modules
#: rather than imported again, because a second module object would have its
#: own ACCOUNTING dict and these tests would then be exercising a copy of the
#: mechanism rather than the one that runs.
conftest = next(m for name, m in list(__import__("sys").modules.items())
                if m is not None and name.split(".")[-1] == "conftest"
                and getattr(m, "RATCHET_FILE", None) is not None)

RATCHET = paths.BACKEND / "tests" / "suite_ratchet.json"


def _ratchet():
    return json.loads(RATCHET.read_text(encoding="utf-8"))


def test_the_ratchet_file_exists_and_is_readable():
    """An unreadable ratchet leaves the suite size unguarded, so it fails."""
    assert RATCHET.is_file(), (
        str(RATCHET) + " is missing. Without it the suite's size is "
        "unguarded, which is the state regression 28 described.")
    data = _ratchet()
    for key in ("collected", "max_skipped", "collected_slack"):
        assert isinstance(data[key], int), key
    assert data["collected"] > 0
    assert data["note"], "the file should say what it is for"


def test_the_ratchet_is_consistent_with_the_test_files_on_disk():
    """A ratchet far below the module count would be the old defect again."""
    modules = sorted(p.name for p in (paths.BACKEND / "tests").glob("test_*.py"))
    data = _ratchet()
    # Not a tight bound, deliberately: the point is that the recorded figure is
    # of the same order as the suite, so a stale ratchet from three batches ago
    # cannot sit here looking plausible.
    assert data["collected"] >= 4 * len(modules), (
        str(len(modules)) + " test modules against a ratchet of "
        + str(data["collected"]) + ", which is too few to be the real count")
    assert data["collected_slack"] <= 20, (
        "the slack is the gap that stopped being watched last time. Keeping it "
        "under 20 keeps it smaller than every module in this suite, so a "
        "module falling behind a gate fails the job rather than fitting "
        "inside the tolerance.")


def test_the_executed_floor_the_ratchet_implies_is_what_ci_sets():
    """One number, derived, rather than two numbers to keep in sync."""
    import re

    data = _ratchet()
    implied = data["collected"] - data["max_skipped"]
    workflow = (paths.BACKEND.parent / ".github" / "workflows"
                / "ci.yml").read_text(encoding="utf-8")
    found = re.search(r'NBA_MIN_EXECUTED:\s*"(\d+)"', workflow)
    assert found, "ci.yml no longer sets NBA_MIN_EXECUTED"
    assert int(found.group(1)) == implied, (
        "ci.yml sets NBA_MIN_EXECUTED to " + found.group(1) + " while the "
        "ratchet implies " + str(implied) + " (collected minus max_skipped). "
        "Two numbers for one quantity is how the old one drifted 97 low.")


# --------------------------------------------------------------------------
# The verdict function, in every direction.
# --------------------------------------------------------------------------

@pytest.fixture()
def ratchet_bed(monkeypatch, tmp_path):
    """A full run and a ratchet file of 100 collected, 10 skipped, 12 slack.

    Returns a callable taking (attempted, skipped) and giving back the verdict.
    The live ACCOUNTING is NOT touched: mutating the tally of the run that is
    doing the exercising would corrupt the number this very suite prints.
    """
    path = tmp_path / "suite_ratchet.json"
    path.write_text(json.dumps({"collected": 100, "max_skipped": 10,
                                "collected_slack": 12}), encoding="utf-8")
    monkeypatch.setattr(conftest, "RATCHET_FILE", path)
    monkeypatch.setattr(conftest, "_FULL_RUN", True)

    def verdict(attempted, skipped):
        return conftest._ratchet_lines({"attempted": attempted,
                                        "skipped": skipped})

    return verdict


def test_a_run_inside_the_ratchet_passes(ratchet_bed):
    lines, bad = ratchet_bed(100, 10)
    assert bad is False
    assert any("Suite ratchet" in line for line in lines)


def test_a_shrinking_suite_fails(ratchet_bed):
    """The direction the old mechanism did cover."""
    lines, bad = ratchet_bed(90, 10)
    assert bad is True
    text = " ".join(lines)
    assert "FAILING THE RUN" in text
    assert "10 checks left the suite" in text


def test_a_suite_that_outgrew_its_ratchet_fails_and_names_the_new_number(
        ratchet_bed):
    """THE DIRECTION THAT WAS MISSING, and the whole of regression 28."""
    lines, bad = ratchet_bed(200, 10)
    assert bad is True
    text = " ".join(lines)
    assert "the ratchet did not follow" in text
    assert "set \"collected\" to 200" in text
    assert "NBA_RATCHET_WRITE=1" in text


def test_growth_inside_the_slack_is_tolerated(ratchet_bed):
    _, bad = ratchet_bed(112, 10)
    assert bad is False
    _, bad = ratchet_bed(113, 10)
    assert bad is True


def test_a_new_skip_fails_because_a_skip_is_not_a_pass(ratchet_bed):
    lines, bad = ratchet_bed(100, 11)
    assert bad is True
    text = " ".join(lines)
    assert "11 tests skipped against a ceiling of 10" in text
    assert "a decision" in text


def test_fewer_skips_is_always_fine(ratchet_bed):
    """A machine with the data runs more, so the ceiling binds everywhere."""
    _, bad = ratchet_bed(100, 0)
    assert bad is False


def test_an_unreadable_ratchet_fails_rather_than_passing_silently(
        monkeypatch, tmp_path):
    monkeypatch.setattr(conftest, "RATCHET_FILE", tmp_path / "nope.json")
    monkeypatch.setattr(conftest, "_FULL_RUN", True)
    lines, bad = conftest._ratchet_lines({"attempted": 1, "skipped": 0})
    assert bad is True
    assert any("RATCHET UNREADABLE" in line for line in lines)


def test_a_narrowed_run_is_left_alone(monkeypatch):
    """`pytest -k something` proves nothing about the totals."""
    monkeypatch.setattr(conftest, "_FULL_RUN", False)
    lines, bad = conftest._ratchet_lines({"attempted": 1, "skipped": 0})
    assert (lines, bad) == ([], False)


def test_the_writer_never_raises_the_skip_ceiling(tmp_path):
    """Raising it means a new check went behind a data gate. That is a
    decision somebody writes down, not a maintenance step."""
    path = tmp_path / "suite_ratchet.json"
    original = {"collected": 100, "max_skipped": 10, "collected_slack": 12}
    path.write_text(json.dumps(original), encoding="utf-8")

    before = conftest.RATCHET_FILE
    try:
        conftest.RATCHET_FILE = path
        conftest._write_ratchet(140, 25, 12)
        written = json.loads(path.read_text(encoding="utf-8"))
    finally:
        conftest.RATCHET_FILE = before
    # _write_ratchet records exactly what it is given; the caller in
    # pytest_terminal_summary is what refuses to pass a higher ceiling, and
    # that is asserted by reading the source below, because the caller runs
    # only at the end of a session.
    assert written["collected"] == 140
    source = (paths.BACKEND / "tests" / "conftest.py").read_text(encoding="utf-8")
    assert "max_skipped is never raised automatically" in source
