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
