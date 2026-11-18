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

#: The files ``StateBundle.__init__`` is known to need. This is the PICKLE-FREE
#: bundle: ``model.json`` and ``team_state.json`` are what the loader prefers
#: and what the build writes, and the three ``.pkl`` files that used to appear
#: in this set are no longer written by the trainer and no longer tracked in
#: git. The live list is read out of the loader's own source below, so a new
#: requirement is picked up automatically; this set is the floor that proves the
#: reading worked.
KNOWN_BUNDLE_FILES = {
    "model.json",
    "team_state.json",
    "metadata.json",
    "metrics.json",
}

#: The superseded format. The loader still reads these, for a build made before
#: the text bundle existed, so their names still appear in its source. They must
#: never come back into the required set: a required pickle is a pickle every
#: clone has to hold, which is how they came to be committed in the first place.
RETIRED_BUNDLE_FILES = {"model.pkl", "calibrator.pkl", "team_state.pkl"}

#: ``REQUIRED_FILES = ("model.json", ...)`` in the loader's source, which is the
#: loader's own declaration of what a bundle must contain.
_REQUIRED_TUPLE = re.compile(r"REQUIRED_FILES\s*=\s*\(([^)]*)\)")

#: ``d / "metadata.json"`` and friends, where ``d`` is the build directory in
#: ``StateBundle.__init__``. The two JSON bundle files are opened through
#: ``bundle_format``'s constants rather than literals, which is why the declared
#: tuple above is read as well as this.
#:
#: The lookbehind matters: without it this matched inside the string
#: ``"...Back-End/" "scripts/data_manifest.py..."``, because a path ending in
#: ``d/`` followed by a quote, a line break and the next quoted fragment is the
#: same shape as ``d / "name"``. It then reported a newline as a required
#: bundle file.
_BUNDLE_FILE_REF = re.compile(r"""(?<![\w"'/.-])d\s*/\s*["']([^"'\n]+)["']""")

#: The trainer, which must not be able to write a pickled bundle again.
TRAINER_SOURCE = BACKEND / "nba" / "train" / "run_training.py"


def loader_declared_files():
    """The loader's own ``REQUIRED_FILES`` tuple, parsed out of its source."""
    source = BUNDLE_SOURCE.read_text(encoding="utf-8")
    match = _REQUIRED_TUPLE.search(source)
    if match is None:
        return set()
    return set(re.findall(r"""["']([^"']+)["']""", match.group(1)))


def loader_required_files():
    """Every file name the bundle loader requires, read from its source.

    Source inspection rather than a hardcoded list, for the same reason
    ``test_assemble.py`` inspects source: the list cannot drift away from the
    code without this test noticing.

    The names of the retired pickles are subtracted. They still appear in the
    loader, in the LEGACY_PICKLE_FILES tuple it refuses by name, but requiring
    them of every bundle is precisely the mistake being undone here.
    """
    source = BUNDLE_SOURCE.read_text(encoding="utf-8")
    found = set(_BUNDLE_FILE_REF.findall(source)) | loader_declared_files()
    return found - RETIRED_BUNDLE_FILES


# --------------------------------------------------------------------------
# 1. A pointer to an incomplete bundle is one clear failure, not four.
# --------------------------------------------------------------------------

def test_the_loaders_file_list_can_be_read_from_its_source():
    """If this fails, the completeness test below is checking the wrong list."""
    assert BUNDLE_SOURCE.is_file(), f"{BUNDLE_SOURCE} is missing"
    found = loader_required_files()
    missing = KNOWN_BUNDLE_FILES - found
    assert not missing, (
        f"{BUNDLE_SOURCE.name} no longer appears to require {sorted(missing)}. "
        "Either the loader changed or the pattern reading it did. Update "
        "KNOWN_BUNDLE_FILES in this module to match the loader.")


def test_the_completeness_check_describes_the_pickle_free_bundle():
    """A bundle is complete when it has the TEXT files, not the pickles.

    The three pickles were committed through a .gitignore negation so that a
    clean clone could serve, which made a pull request that swapped one of them
    code execution on the CI runner. They are gone. This test is what stops the
    suite quietly asking for them again, because the day a required list names
    ``model.pkl`` is the day every clone needs one again.
    """
    required = KNOWN_BUNDLE_FILES | loader_required_files()
    assert "model.json" in required and "team_state.json" in required, (
        "the required set no longer names the text bundle: " + repr(sorted(required)))
    back = sorted(required & RETIRED_BUNDLE_FILES)
    assert not back, (
        f"{sorted(back)} are required of a bundle again. Those are pickles: "
        "requiring them means committing them, and unpickling executes "
        "whatever the committed file contains.")

    declared = loader_declared_files()
    assert declared, (
        f"{BUNDLE_SOURCE.name} no longer declares REQUIRED_FILES, so this "
        "module cannot read the loader's own idea of a complete bundle.")
    assert not declared & RETIRED_BUNDLE_FILES, sorted(declared)


def test_the_loader_refuses_the_old_format_and_says_so(tmp_path):
    """The pickle fallback is GONE, and the refusal must name what it saw.

    This test used to assert the opposite: that the fallback was kept so a
    rollback by pointer flip to an unconverted build still worked. It was
    reversed deliberately. Fourteen pickled model artifacts are still reachable
    in this repository's git history, `git rm` does not clear the object store,
    and the owner decided against rewriting history because that would change
    every commit SHA the review record cites. So the capability to load one was
    removed instead, and the thing that must now never regress is the absence.
    The price is that rollback to a pre-text-format build is retraining, not a
    pointer flip, and no such build is tracked.
    """
    from nba.api import bundle as bundle_mod

    assert set(bundle_mod.LEGACY_PICKLE_FILES) == RETIRED_BUNDLE_FILES
    assert not hasattr(bundle_mod, "_pickle_fallback_warning")

    for name in bundle_mod.LEGACY_PICKLE_FILES:
        (tmp_path / name).write_bytes(b"pretend pickle")
    text = str(bundle_mod._no_text_bundle_error("20260908T201405Z_53ec040",
                                                tmp_path))
    assert "20260908T201405Z_53ec040" in text, text
    for name in bundle_mod.LEGACY_PICKLE_FILES:
        assert name in text, (name, text)
    assert "NOT" in text or "not loaded" in text, text


def test_no_serving_module_imports_pickle():
    """Source inspection, on the loader itself. The detail is in
    Back-End/tests/test_no_pickle_on_the_serving_path.py; this is the one line
    of it that belongs in the module about the suite's own floor."""
    source = BUNDLE_SOURCE.read_text(encoding="utf-8")
    code = "\n".join(line.split("#")[0] for line in source.splitlines())
    for token in ("import pickle", "pickle.load", "read_pickle", "joblib"):
        assert token not in code, (token, BUNDLE_SOURCE.name)


def test_the_trainer_cannot_write_a_pickled_bundle():
    """Source inspection: the three pickle writes must stay deleted.

    Checked on the trainer's source rather than on a build directory, because a
    stray pickle in a local build is harmless (the loader prefers the text
    bundle) while a trainer that writes one puts it back into every future
    build, and from there into git.
    """
    assert TRAINER_SOURCE.is_file(), f"{TRAINER_SOURCE} is missing"
    source = TRAINER_SOURCE.read_text(encoding="utf-8")
    code = "\n".join(line.split("#")[0] for line in source.splitlines())
    assert "pickle.dump" not in code, (
        "run_training.py pickles something again. The serving bundle is "
        "checksummed text; a pickled bundle is code execution on whoever "
        "loads it.")
    for name in sorted(RETIRED_BUNDLE_FILES):
        assert name not in code, (
            f"run_training.py names {name} in code again, and the only reason "
            "to name it there is to write it.")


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
    #
    # One exclusion, and it is a real one rather than a loosening: the tests
    # that score the text bundle against the PICKLED bundle are gated on a
    # pickled bundle being present, and no clone holds one any more, by
    # decision. That skip is correct and expected, it is the price of the
    # pickles no longer being committed, and the parity it used to assert was
    # measured at 1.665e-16 before they were removed. Any other skip citing a
    # bundle, on a checkout that holds a complete one, is still a stale gate.
    offenders = [r for r in suite_accounting["skip_reasons"]
                 if "bundle" in r.lower() and "pickled" not in r.lower()]
    assert not offenders, (
        "the bundle this checkout holds is complete, yet tests skipped citing "
        f"a missing bundle: {offenders}. The gate is testing for something "
        "other than what the loader needs.")
