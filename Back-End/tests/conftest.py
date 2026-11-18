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

Three environment variables steer it, all optional:

``NBA_MIN_EXECUTED``
    A floor on the number of tests that must actually execute. If fewer run, the
    session fails even when nothing failed. CI sets this, so CI cannot go green
    on a checkout where the gated half silently skipped.

``NBA_TEST_SUMMARY``
    A file to append the report to, as Markdown.

``GITHUB_STEP_SUMMARY``
    Used as the destination when ``NBA_TEST_SUMMARY`` is unset, so the report
    lands on the GitHub Actions run summary page with no extra wiring.
"""
from __future__ import annotations

import os
import re
import sys
from collections import Counter
from pathlib import Path

import pytest

# Make the Back-End package importable without installation.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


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


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    lines = render_report()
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
    """Fail the session when too little of it actually ran."""
    floor = _floor()
    if floor is not None and ACCOUNTING["executed"] < floor:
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
