"""The data-fingerprint vocabulary, shared by the build side and the read side.

WHY THIS MODULE EXISTS (round 2, regression 29). `nba/train/run_training.py`
imported `nba.api.bundle`, the SERVING loader, so the trainer depended upward
on the process that answers users. It did so for six names, five of them
constants: the payload schema, the metadata.json key, which fields are cheap
enough to check at every process start, which are recorded at build time only,
the delta pointer key, and a four-line reader for the delta pointer file.

None of that is serving. It is the vocabulary the two sides have to agree on,
which is exactly what a lower shared module is for. The writer
(`run_training.build_data_fingerprint`) and the reader
(`nba.api.bundle.check_data_fingerprint`) now both depend on this, and on
nothing of each other's.

`nba.api.bundle` re-exports every name here, so a caller that reads them off
the loader keeps working, and `Back-End/tests/test_data_fingerprint.py` needed
no change.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from . import paths

#: Fingerprint payload schemas the loader knows how to compare against.
FINGERPRINT_SCHEMA = "nba-data-fingerprint/1"
KNOWN_FINGERPRINT_SCHEMAS = (FINGERPRINT_SCHEMA,)

#: The metadata.json key the payload lives under.
FINGERPRINT_KEY = "data_fingerprint"

#: Fields cheap enough to verify at every process start. Both are one `stat()`.
CHEAP_FINGERPRINT_FIELDS = ("bytes", "mtime_utc")

#: Fields recorded at build time and never recomputed at load. Hashing 346 MB
#: on every process start would be a tax paid on every restart to detect
#: something a size and a timestamp already detect in practice.
BUILD_ONLY_FINGERPRINT_FIELDS = ("sha256", "rows")

#: How a fingerprint key's first segment maps onto a real directory. The keys
#: are the same ones `scripts/data_manifest.py` uses, so a fingerprint and a
#: manifest name the same file the same way.
FINGERPRINT_ROOTS = {
    "raw": paths.RAW,
    "processed": paths.PROCESSED,
    "interim": paths.INTERIM,
    "updates": paths.UPDATES,
}

#: Pointer whose content selects the staged delta overlay. A delta changes the
#: effective inputs without touching a single file under data/raw, so the
#: pointer is part of the fingerprint.
DELTA_POINTER_KEY = "delta_build"


def utc_stamp(ts: float) -> str:
    """A filesystem timestamp in the exact form the data manifest writes."""
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def stat_fields(path) -> dict:
    """The cheap fingerprint fields for one file. One `stat()`, no read."""
    st = Path(path).stat()
    return {"bytes": int(st.st_size), "mtime_utc": utc_stamp(st.st_mtime)}


def read_delta_build(updates_dir=None):
    """The staged delta build id, or None. Reads a pointer file of a few bytes."""
    root = Path(updates_dir) if updates_dir is not None else paths.UPDATES
    ptr = root / "delta" / "CURRENT"
    try:
        if not ptr.is_file():
            return None
    except OSError:
        return None
    try:
        return ptr.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None
