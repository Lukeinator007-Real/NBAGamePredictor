"""Path setup, plus the accounting that makes a skipped run look skipped.

Two jobs.

1. Make the ``Back-End`` package importable without installation.

2. Keep an honest tally of what the run actually did, and print it at the end.
   Most of this suite is gated on files that are not in git: the raw CSVs, the
   interim pickles built from them, and the trained artifact bundle. Those gates
   are correct, but ``pytest -q`` reports a gated run as a short green line, so a
   run that proved almost nothing reads exactly like a run that proved
   everything. The report below is the fix: every run states how many tests
   executed, how many skipped, and why, grouped by reason.

3. Hold the suite's size to a ratchet, in both directions. See the long note
   above ``RATCHET_FILE``: the numbers live in ``suite_ratchet.json`` beside
   this file, they are the same on every machine, and the run fails both when
   the suite shrinks and when it grows past the ratchet without the ratchet
   being raised. That second direction is the one that was missing.

Four environment variables steer it, all optional:

``NBA_MIN_EXECUTED``
    A floor on the number of tests that must actually execute. If fewer run, the
    session fails even when nothing failed. An extra floor on top of the
    ratchet, for pinning a specific number for one run.

``NBA_RATCHET_WRITE``
    Set to 1 to rewrite ``suite_ratchet.json`` from this run instead of
    failing on it. Never raises the skip ceiling.

``NBA_TEST_SUMMARY``
    A file to append the report to, as Markdown.

``GITHUB_STEP_SUMMARY``
    Used as the destination when ``NBA_TEST_SUMMARY`` is unset, so the report
    lands on the GitHub Actions run summary page with no extra wiring.
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

import pytest

# Make the Back-End package importable without installation.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Startup strictness is CONFIGURATION, and this is the suite configuring it.
#
# `api/app.py` validates the bundle at import and, by default, raises, so that
# the documented production entry point refuses to serve on a broken bundle.
# The suite must stay collectable in a clone that has no artifacts, so the API
# tests can skip with a reason instead of erroring at import. So the suite asks
# for the lenient branch, here, in one visible line.
#
# What this replaced: `api/app.py` used to decide strictness by testing whether
# `pytest` was in `sys.modules`, which meant the branch production takes was the
# one branch the suite could never take. setdefault, not a plain assignment, so
# `NBA_API_EAGER_BUNDLE=1 python -m pytest ...` still exercises the strict path
# end to end, and tests/test_api_hardening.py sets the value both ways directly.
os.environ.setdefault("NBA_API_EAGER_BUNDLE", "0")

# The served-prediction ledger is OFF for the suite, and this is the suite
# saying so in one visible line.
#
# Every API test that posts a matchup serves a real prediction, so with the
# ledger on a full run would append a few hundred rows of test traffic to
# Back-End/logs/ and create that directory in a clone that has no business
# having one. The ledger is a record of what this machine actually answered
# for somebody, and a test run is not that. setdefault, not an assignment, so
# NBA_PREDICTION_LEDGER=1 python -m pytest still exercises the writing branch
# end to end, and tests/test_prediction_ledger.py turns it on deliberately,
# per test, pointed at a tmp_path.
os.environ.setdefault("NBA_PREDICTION_LEDGER", "0")

# The built front end is NOT served to the suite, and this is the suite saying
# so in one visible line.
#
# `api/app.py` serves `Front-End/build` at "/" when that directory holds an
# `index.html`, and falls back to the JSON route list when it does not. Both
# branches are real and both are tested, but which one a given machine takes
# must not depend on whether somebody has run `npm run build` in this checkout:
# `Front-End/build` is gitignored, so it exists on a developer's laptop and not
# on a CI runner, and without this line the same suite would assert two
# different things in the two places. Pointed at a directory inside the test
# tree that holds no index.html, so _static_root() returns None. The static
# tests in tests/test_api_static.py set the variable themselves, per test,
# pointed at a tmp_path they build.
os.environ.setdefault("NBA_STATIC_DIR",
                      str(Path(__file__).resolve().parent / "fixtures" / "no_static_build"))


# --------------------------------------------------------------------------
# The tally.
# --------------------------------------------------------------------------

#: Live counts for the session. Tests read this through the ``suite_accounting``
#: fixture; ``Back-End/tests/test_suite_honesty.py`` asserts against it.
ACCOUNTING = {
    "attempted": 0,      # tests whose setup started, skips included
    "executed": 0,       # tests that ran their body to a verdict
    "passed": 0,
    "failed": 0,
    "skipped": 0,
    "xfailed": 0,
    "skip_reasons": Counter(),
}

#: Node ids already counted as skipped, so a skip reported at two phases
#: (setup and teardown) is not counted twice.
_SEEN_SKIPS = set()

#: An *absolute* path inside a skip reason, Windows or POSIX, allowing the
#: doubled backslashes that come from a repr. Collapsed to the bare file name so
#: that one gate does not present as twenty distinct reasons just because the
#: checkout lives at a different path on each machine. Relative paths are left
#: alone, because a reason naming "Back-End/data/raw" is naming a real location.
_ABS_PATH = re.compile(
    r"(?:[A-Za-z]:[\\/]+|(?<![\w.])[\\/])(?:[^\\/\s'\"]+[\\/]+)+([^\\/\s'\"]+)")


def _tidy(reason):
    """One line, no machine specific paths, suitable for grouping."""
    text = " ".join(str(reason).split())
    if text.startswith("Skipped: "):
        text = text[len("Skipped: "):]
    return _ABS_PATH.sub(r"\1", text)


def _reason_of(report):
    """The skip reason on a report, whatever shape pytest used to carry it."""
    longrepr = getattr(report, "longrepr", None)
    if isinstance(longrepr, tuple) and len(longrepr) == 3:
        return _tidy(longrepr[2])
    if longrepr:
        return _tidy(longrepr)
    return "no reason given"


def pytest_runtest_logstart(nodeid, location):
    ACCOUNTING["attempted"] += 1


def pytest_runtest_logreport(report):
    if report.when == "call" and not report.skipped:
        ACCOUNTING["executed"] += 1
        if report.passed:
            ACCOUNTING["passed"] += 1
        elif report.failed:
            ACCOUNTING["failed"] += 1
    elif report.failed:
        # An error in setup or teardown. The body never ran, so it is not
        # executed coverage, but it must not be invisible either.
        ACCOUNTING["failed"] += 1
    if report.skipped and report.nodeid not in _SEEN_SKIPS:
        _SEEN_SKIPS.add(report.nodeid)
        if getattr(report, "wasxfail", None) is not None:
            ACCOUNTING["xfailed"] += 1
        else:
            ACCOUNTING["skipped"] += 1
            ACCOUNTING["skip_reasons"][_reason_of(report)] += 1


# --------------------------------------------------------------------------
# The report.
# --------------------------------------------------------------------------

def render_report(acct=None):
    """The end of run report, as plain lines. Shared by the terminal and CI."""
    a = ACCOUNTING if acct is None else acct
    attempted = a["attempted"]
    executed = a["executed"]
    skipped = a["skipped"]
    share = (100.0 * skipped / attempted) if attempted else 0.0

    lines = ["", "=" * 72, "WHAT THIS RUN ACTUALLY COVERED", "=" * 72]
    lines.append(f"collected and attempted : {attempted}")
    lines.append(
        f"executed (body ran)     : {executed}  "
        f"({a['passed']} passed, {a['failed']} failed)")
    lines.append(
        f"skipped (body never ran): {skipped}  "
        f"({share:.1f} percent of attempted)")
    if a["xfailed"]:
        lines.append(f"expected failures       : {a['xfailed']}")

    if skipped:
        lines.append("")
        lines.append("Skipped, grouped by reason:")
        for reason, n in a["skip_reasons"].most_common():
            lines.append(f"  {n:4d}  {reason}")
        lines.append("")
        lines.append(
            "A skip is not a pass. Each line above is a check this run did not")
        lines.append(
            "make. The usual cause is a gate on a file that is not in git: the")
        lines.append(
            "raw CSVs under Back-End/data/raw, the interim pickles built from")
        lines.append(
            "them, or a trained artifact bundle under Back-End/artifacts.")
    else:
        lines.append("")
        lines.append("Nothing was skipped. Every collected test ran its body.")

    if attempted and executed == 0:
        lines.append("")
        lines.append(
            "WARNING: not one test executed. This run demonstrates nothing.")
    elif attempted and share >= 50.0:
        lines.append("")
        lines.append(
            f"WARNING: {share:.0f} percent of this run was skipped. Do not read")
        lines.append("a green result here as evidence that the project works.")
    lines.append("=" * 72)
    return lines


def _as_markdown(lines):
    body = "\n".join(line for line in lines if set(line) - {"=", " "})
    return "## Test coverage honesty report\n\n```\n" + body.strip("\n") + "\n```\n"


def _floor():
    """The NBA_MIN_EXECUTED floor, or None when it is unset or not a number."""
    raw = os.environ.get("NBA_MIN_EXECUTED", "").strip()
    return int(raw) if raw.isdigit() else None


# --------------------------------------------------------------------------
# The ratchet.
# --------------------------------------------------------------------------
#
# WHY THIS REPLACED A NUMBER IN THE WORKFLOW FILE (round 2, regression 28).
# ``.github/workflows/ci.yml`` carried ``NBA_MIN_EXECUTED: "415"``, chosen when
# 444 tests were collected, with its own comment calling it a ratchet whose gap
# was "eleven below measured" and "smaller than every module in the suite that
# is gated on the bundle". By round 2 the suite collected 537, a runner-shaped
# checkout executed 512, and the real slack was about 97: ``test_api_batch.py``
# (50) and ``test_bundle_format.py`` (47) could both have vanished entirely and
# the job would still have passed. The one mechanism that existed to stop the
# evidence quietly shrinking had stopped being one, and nothing noticed because
# nothing was watching the gap.
#
# Three changes, and the first is the one that matters.
#
# 1. The numbers moved to RATCHET_FILE, tracked beside the tests, so there is
#    one place to read them and the diff that changes them is reviewable.
# 2. The quantities are environment-INDEPENDENT. ``collected`` counts what
#    pytest attempted, which does not depend on whether this machine holds the
#    raw CSVs, and ``max_skipped`` caps the skips, which can only be lower on a
#    machine with more data. So the same two numbers bind on a CI runner and on
#    the one laptop with the data, and the executed floor the old variable
#    expressed falls out of them as collected minus max_skipped.
# 3. Drift FAILS LOUDLY IN BOTH DIRECTIONS. Below ``collected`` means tests
#    disappeared. More than ``collected_slack`` above it means the suite grew
#    and nobody moved the ratchet, which is exactly how 415 came to sit 97
#    below the truth. The failure message carries the number to write, and
#    NBA_RATCHET_WRITE=1 writes it, so raising the ratchet is a command and a
#    commit rather than an edit somebody has to think to make.
#
# NBA_MIN_EXECUTED is still honoured, as an extra floor for anyone who wants to
# pin a specific number for one run.

RATCHET_FILE = Path(__file__).resolve().parent / "suite_ratchet.json"

#: What a malformed or missing ratchet file means: no ratchet, and a loud line
#: in the report rather than a silent pass.
_RATCHET_PROBLEM = None


def _read_ratchet():
    global _RATCHET_PROBLEM
    try:
        with open(RATCHET_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
        return {"collected": int(data["collected"]),
                "max_skipped": int(data["max_skipped"]),
                "collected_slack": int(data["collected_slack"])}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        _RATCHET_PROBLEM = f"{type(exc).__name__}: {exc}"
        return None


def _write_ratchet(collected, max_skipped, slack):
    payload = {
        "collected": int(collected),
        "max_skipped": int(max_skipped),
        "collected_slack": int(slack),
        "note": (
            "The suite's own ratchet. See Back-End/tests/conftest.py. "
            "`collected` is how many tests pytest attempts on a full run and "
            "is the same on every machine. `max_skipped` is the ceiling on "
            "skips, which a machine with the data only ever beats, so "
            "collected minus max_skipped is the executed floor. Raise "
            "`collected` with the suite: NBA_RATCHET_WRITE=1 python -m pytest "
            "Back-End/tests writes it. `max_skipped` going UP is a decision, "
            "because it means a new check went behind a data gate."),
    }
    with open(RATCHET_FILE, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, indent=2)
        fh.write("\n")


#: Set false by pytest_collection_modifyitems when the run was narrowed by a
#: path, -k, -m or --deselect. A partial run proves nothing about the totals,
#: so the ratchet stays out of its way.
_FULL_RUN = False

#: The modules on disk, and the ones this run collected. Reported on a mismatch
#: so "the run was narrowed" never has to be guessed at.
_COLLECTED_MODULES = set()


def pytest_configure(config):
    """Register the markers this suite uses.

    There is no pytest.ini, setup.cfg or pyproject.toml in this repository and
    the suite is invoked as `python -m pytest Back-End/tests` from the
    repository root, so this is the one place a marker can be declared without
    adding a config file whose only content would be one line.
    """
    config.addinivalue_line(
        "markers",
        "slow: a test that takes tens of seconds. Deselect with -m 'not slow' "
        "while iterating, never in a run that is about to be committed.")


def pytest_collection_modifyitems(session, config, items):
    global _FULL_RUN
    for item in items:
        _COLLECTED_MODULES.add(Path(str(item.fspath)).name)
    narrowed = bool(getattr(config.option, "keyword", "")
                    or getattr(config.option, "markexpr", "")
                    or getattr(config.option, "deselect", None)
                    or getattr(config.option, "lf", False)
                    or getattr(config.option, "failedfirst", False))
    on_disk = {p.name for p in Path(__file__).resolve().parent.glob("test_*.py")}
    _FULL_RUN = (not narrowed) and _COLLECTED_MODULES == on_disk


def _ratchet_lines(acct=None):
    """The ratchet verdict as report lines, plus whether the run must fail.

    `acct` exists so a test can pass its own counts. Mutating the live
    ACCOUNTING to exercise this would corrupt the tally of the very run doing
    the exercising, which is a funny way to test an honesty mechanism.
    """
    if not _FULL_RUN:
        return [], False
    ratchet = _read_ratchet()
    if ratchet is None:
        return ["", f"RATCHET UNREADABLE: {RATCHET_FILE.name} ({_RATCHET_PROBLEM}).",
                "The suite size is therefore unguarded. Fix the file."], True

    a = ACCOUNTING if acct is None else acct
    collected = a["attempted"]
    skipped = a["skipped"]
    lines, bad = [], False
    ceiling = ratchet["collected"] + ratchet["collected_slack"]

    if collected < ratchet["collected"]:
        bad = True
        lines += [
            "",
            f"FAILING THE RUN: {collected} tests were collected against a "
            f"ratchet of {ratchet['collected']}.",
            f"{ratchet['collected'] - collected} checks left the suite. If "
            "that was deliberate, lower the ratchet in the same commit and "
            "say which tests went and why."]
    elif collected > ceiling:
        bad = True
        lines += [
            "",
            f"FAILING THE RUN: {collected} tests were collected against a "
            f"ratchet of {ratchet['collected']} plus {ratchet['collected_slack']} "
            "of slack.",
            "The suite grew and the ratchet did not follow, which is how the "
            "old floor came to sit 97 tests below the truth.",
            f"Raise it: set \"collected\" to {collected} in "
            f"{RATCHET_FILE.name}, or run",
            "  NBA_RATCHET_WRITE=1 python -m pytest Back-End/tests",
            "and commit the result."]

    if skipped > ratchet["max_skipped"]:
        bad = True
        lines += [
            "",
            f"FAILING THE RUN: {skipped} tests skipped against a ceiling of "
            f"{ratchet['max_skipped']}.",
            "A skip is not a pass, so a new check that lands behind a data "
            "gate shrinks the evidence this run provides.",
            "Raising the ceiling is a decision, not a maintenance step: say "
            "in the commit which check went behind which gate."]

    if not bad:
        lines += [
            "",
            f"Suite ratchet: {collected} collected against {ratchet['collected']} "
            f"(+{ratchet['collected_slack']} slack), {skipped} skipped against "
            f"{ratchet['max_skipped']}."]
    return lines, bad


def _ratchet_wants_writing():
    return os.environ.get("NBA_RATCHET_WRITE", "").strip().lower() in (
        "1", "true", "yes", "on")


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    lines = render_report()

    ratchet_lines, _ = _ratchet_lines()
    lines += ratchet_lines

    if _FULL_RUN and _ratchet_wants_writing():
        existing = _read_ratchet() or {"max_skipped": ACCOUNTING["skipped"],
                                       "collected_slack": 12}
        try:
            _write_ratchet(ACCOUNTING["attempted"],
                           min(existing["max_skipped"], ACCOUNTING["skipped"])
                           if ACCOUNTING["skipped"] <= existing["max_skipped"]
                           else existing["max_skipped"],
                           existing["collected_slack"])
            lines += ["", f"NBA_RATCHET_WRITE: {RATCHET_FILE.name} now records "
                          f"{ACCOUNTING['attempted']} collected. Commit it.",
                      "max_skipped is never raised automatically; a new skip "
                      "is a decision."]
        except OSError as exc:
            lines += ["", f"(could not write {RATCHET_FILE}: {exc})"]

    for line in lines:
        terminalreporter.write_line(line)

    floor = _floor()
    if floor is not None and ACCOUNTING["executed"] < floor:
        terminalreporter.write_line(
            f"FAILING THE RUN: NBA_MIN_EXECUTED is {floor} but only "
            f"{ACCOUNTING['executed']} tests executed.")
        terminalreporter.write_line(
            "A checkout missing the gated inputs cannot stand in for one that "
            "has them.")

    dest = os.environ.get("NBA_TEST_SUMMARY") or os.environ.get("GITHUB_STEP_SUMMARY")
    if dest:
        try:
            with open(dest, "a", encoding="utf-8") as fh:
                fh.write(_as_markdown(lines))
        except OSError as exc:        # never let reporting break the run
            terminalreporter.write_line(f"(could not write {dest}: {exc})")


def pytest_sessionfinish(session, exitstatus):
    """Fail the session when too little of it actually ran, or the suite drifted."""
    floor = _floor()
    if floor is not None and ACCOUNTING["executed"] < floor:
        session.exitstatus = 1
    if _ratchet_wants_writing():
        return
    _, bad = _ratchet_lines()
    if bad:
        session.exitstatus = 1


# --------------------------------------------------------------------------
# Fixture.
# --------------------------------------------------------------------------

@pytest.fixture
def suite_accounting():
    """The live tally, so a test can assert the accounting is working."""
    return ACCOUNTING


@pytest.fixture
def suite_report_lines():
    """The report as it stands mid run, so a test can assert it is readable."""
    return render_report()
