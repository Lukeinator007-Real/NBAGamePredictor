"""Canonical paths plus the read-only guard.

data/raw and data/processed are the user's originals. Nothing in this codebase
may ever write inside them. `assert_writable` is the enforcement point.
"""
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
DATA = BACKEND / "data"

RAW = DATA / "raw"
PROCESSED = DATA / "processed"
INTERIM = DATA / "interim"
UPDATES = DATA / "updates"
DELTA = UPDATES / "delta"
ARTIFACTS = BACKEND / "artifacts"
REPORTS = BACKEND / "reports"

#: Operational records written by the running process, not by the pipeline:
#: today the served-prediction ledger (nba/api/ledger.py), one newline-delimited
#: JSON file per UTC day. Declared here rather than assembled inside the writer
#: so that there is exactly one place that says where the API may write, and so
#: that assert_writable sees it like every other derived location. Gitignored:
#: these rows are a record of what this machine answered, they are not
#: reproducible from the repo, and nothing in the repo reads them yet.
LOGS = BACKEND / "logs"

#: Where the league schedule CSV is placed BY HAND, read by nba/ingest/schedule.py
#: and never written by anything in this repository today. Declared here for the
#: same reason LOGS is: one place says where a new kind of data lives, and
#: assert_writable sees it like every other location rather than it being
#: assembled inside a reader.
#:
#: It is NOT in _PROTECTED_DIRS, and that is deliberate rather than an oversight.
#: data/raw holds files that cannot be re-obtained, so writing there destroys
#: something; a schedule file can be downloaded again, and a later chunk is
#: expected to fetch one into this directory. Protecting it now would have to be
#: worked around then, which is the pattern paths.py exists to prevent. Nothing
#: in this chunk writes here, and the reader has no write path at all.
#:
#: Gitignored: the contents are a third party's data, they are not reproducible
#: from this repository, and their terms are the open question recorded in
#: docs/DATA-PROVENANCE.md. See HOW_TO_PLACE_THE_SCHEDULE in nba/ingest/schedule.py
#: for what goes here and where it comes from.
SCHEDULE = DATA / "schedule"

#: Legacy artifact that lives at data/ rather than under raw/. Also protected --
#: it is the output of the old leaking pipeline and must not be silently rewritten.
LEGACY_ENGINEERED = DATA / "engineered_features.csv"

_PROTECTED_DIRS = (RAW, PROCESSED)


def _norm(p):
    return Path(p).resolve()


def is_protected(path) -> bool:
    """True if `path` is inside a read-only data directory, or is a protected file.

    Uses resolved-parent containment rather than string startswith: startswith is
    case-sensitive (wrong on Windows) and would also match sibling directories
    such as ``data/raw_backup``.
    """
    p = _norm(path)
    if p == _norm(LEGACY_ENGINEERED):
        return True
    parents = set(p.parents)
    for prot in _PROTECTED_DIRS:
        pr = _norm(prot)
        if p == pr or pr in parents:
            return True
    return False


def assert_writable(path):
    """Raise if `path` is inside the preserved data tree. Call before every write."""
    if is_protected(path):
        raise PermissionError(
            f"Refusing to write to protected path: {path}\n"
            "data/raw and data/processed are the user's originals and are read-only. "
            "Write derived artifacts to data/interim/ or artifacts/ instead."
        )
    return Path(path)


def ensure_dir(path):
    """mkdir -p on a directory, after the writability check."""
    p = assert_writable(path)
    p.mkdir(parents=True, exist_ok=True)
    return p
