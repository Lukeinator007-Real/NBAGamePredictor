"""Tests about the test suite itself. Not one of them skips, ever.

Every other module here is gated on inputs that are not in git, and that is the
right design: a clone without the data cannot run the data tests. The failure
mode is the reporting. A gated run prints a short green line, so a run covering
almost nothing looks exactly like a run covering everything.

This module is the floor under that. It holds the two claims that must be
checkable in any clone, on any machine, with no data and no bundle present:

1. If ``Back-End/artifacts/CURRENT`` exists, the bundle it points at is
   complete. Before this test, a pointer to an absent bundle produced four
   ``FileNotFoundError`` tracebacks out of ``test_train_serve_parity.py``,
   because the gate there checked only that the pointer existed while the
   pickles it names are gitignored. Four confusing failures in four unrelated
   looking parity tests, for one cause. Now it is one assertion that says so.

2. The suite reports a non zero count of tests that actually executed, and
   accounts for every test that did not. ``conftest.py`` keeps that tally and
   prints it at the end of every run. If the accounting breaks, the loudness
   goes away silently, so it is asserted here.

Nothing in this file reads the data, loads the bundle or starts the app, so
there is nothing for it to be gated on.
"""
from __future__ import annotations

import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ARTIFACTS = BACKEND / "artifacts"
BUNDLE_SOURCE = BACKEND / "nba" / "api" / "bundle.py"

#: The files ``StateBundle.__init__`` is known to need. The live list is read
#: out of the loader's own source below, so a new requirement is picked up
#: automatically; this set is the floor that proves the reading worked.
KNOWN_BUNDLE_FILES = {
    "model.pkl",
    "calibrator.pkl",
    "team_state.pkl",
    "metadata.json",
    "metrics.json",
}

#: ``d / "model.pkl"`` and friends, where ``d`` is the build directory in
#: ``StateBundle.__init__``.
_BUNDLE_FILE_REF = re.compile(r"""d\s*/\s*["']([^"']+)["']""")


def loader_required_files():
    """Every file name the bundle loader opens, read from its source.

    Source inspection rather than a hardcoded list, for the same reason
    ``test_assemble.py`` inspects source: the list cannot drift away from the
    code without this test noticing.
    """
    source = BUNDLE_SOURCE.read_text(encoding="utf-8")
    return set(_BUNDLE_FILE_REF.findall(source))


# --------------------------------------------------------------------------
# 1. A pointer to an incomplete bundle is one clear failure, not four.
# --------------------------------------------------------------------------

def test_the_loaders_file_list_can_be_read_from_its_source():
    """If this fails, the completeness test below is checking the wrong list."""
    assert BUNDLE_SOURCE.is_file(), f"{BUNDLE_SOURCE} is missing"
    found = loader_required_files()
    missing = KNOWN_BUNDLE_FILES - found
    assert not missing, (
        f"{BUNDLE_SOURCE.name} no longer appears to open {sorted(missing)}. "
        "Either the loader changed or the pattern reading it did. Update "
        "KNOWN_BUNDLE_FILES in this module to match the loader.")


def test_current_points_at_a_complete_bundle():
    """artifacts/CURRENT must name a bundle that can actually be loaded.

    ``CURRENT`` is tracked in git. The pickles beside it were not, so a clean
    clone had a pointer to nothing and four parity tests failed with
    ``FileNotFoundError`` instead of reporting the real problem. This is the
    one assertion that names it.
    """
    pointer = ARTIFACTS / "CURRENT"
    if not pointer.is_file():
        # A clone with no bundle at all is a coherent state: the gated tests
        # skip, loudly, and the end of run report says how many. Nothing to
        # assert, and nothing to skip over either.
        return

    build_id = pointer.read_text(encoding="utf-8").strip()
    assert build_id, f"{pointer} is empty, so no bundle can be resolved"

    build_dir = ARTIFACTS / build_id
    assert build_dir.is_dir(), (
        f"artifacts/CURRENT names build {build_id!r} but "
        f"{build_dir} does not exist. Either point CURRENT at a build that is "
        "present or remove the pointer.")

    required = sorted(KNOWN_BUNDLE_FILES | loader_required_files())
    missing = [name for name in required if not (build_dir / name).is_file()]
    assert not missing, (
        f"artifacts/CURRENT names build {build_id!r} but that bundle is "
        f"incomplete: {missing} are absent. The loader opens every one of "
        f"{required}, so the API cannot start and every bundle gated test in "
        "this suite either fails or skips. Commit the bundle, repoint CURRENT, "
        "or retrain.")


# --------------------------------------------------------------------------
# 2. The suite must report what it actually ran.
# --------------------------------------------------------------------------

def test_the_suite_reports_a_non_zero_executed_count(suite_accounting):
    """At least one test must have run its body, and the tally must know it.

    True by construction when the accounting works, because this test is itself
    a test that cannot skip. It fails if the ``conftest.py`` hooks that keep the
    count are removed or renamed, which is what would quietly restore the old
    behaviour where a run of nothing but skips reported success.
    """
    a = suite_accounting
    assert a["attempted"] >= 1, (
        "the run attempted no tests, so the accounting hooks in conftest.py "
        "are not firing")
    assert a["attempted"] > a["skipped"], (
        f"all {a['attempted']} attempted tests skipped, so this run "
        "demonstrates nothing about the project")
    assert a["executed"] == a["passed"] + a["failed"], (
        f"the tally does not add up: executed {a['executed']} against "
        f"{a['passed']} passed plus {a['failed']} failed")


def test_every_recorded_skip_carries_a_reason(suite_accounting):
    """A skip with no reason is indistinguishable from a skip that was a bug."""
    a = suite_accounting
    counted = sum(a["skip_reasons"].values())
    assert counted == a["skipped"], (
        f"{a['skipped']} tests skipped but {counted} reasons were recorded, so "
        "the grouped report at the end of the run is incomplete")
    blank = [r for r in a["skip_reasons"] if not r.strip()
             or r == "no reason given"]
    assert not blank, (
        f"these skips carry no reason, so the report cannot say what was not "
        f"covered: {blank}")


def test_the_end_of_run_report_states_the_counts(suite_report_lines, suite_accounting):
    """The report a reader sees must carry the numbers, not just a mood."""
    text = "\n".join(suite_report_lines)
    assert "WHAT THIS RUN ACTUALLY COVERED" in text
    assert str(suite_accounting["attempted"]) in text
    assert "executed" in text and "skipped" in text


def test_skip_reasons_do_not_contradict_the_checkout(suite_accounting):
    """If the bundle is present and complete, nothing may skip for lacking it.

    This is the stale guard detector. A gate that tests for the wrong file
    keeps skipping after the input arrives, and the only visible symptom is a
    skip count that nobody reads.
    """
    pointer = ARTIFACTS / "CURRENT"
    if not pointer.is_file():
        return
    build_dir = ARTIFACTS / pointer.read_text(encoding="utf-8").strip()
    required = KNOWN_BUNDLE_FILES | loader_required_files()
    if not all((build_dir / name).is_file() for name in required):
        return

    # "bundle" only. "interim artifacts not built" is a different gate, on the
    # pickles under Back-End/data/interim, which are not part of the bundle.
    offenders = [r for r in suite_accounting["skip_reasons"]
                 if "bundle" in r.lower()]
    assert not offenders, (
        "the bundle this checkout holds is complete, yet tests skipped citing "
        f"a missing bundle: {offenders}. The gate is testing for something "
        "other than what the loader needs.")
