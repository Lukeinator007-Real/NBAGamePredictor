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


#: The four states a bundle's data provenance can be in. Two of them used to be
#: indistinguishable (round 2, regression 6): `check_data_fingerprint` returns
#: an empty list both when a bundle records no fingerprint at all and when the
#: fingerprint it records verifies against the data on disk, so "we have no
#: idea what this model was trained on" and "we checked, it matches" produced
#: byte-identical silence. Those two are the states that most need telling
#: apart, because the whole point of the fingerprint is to answer the question
#: the first one cannot.
FP_ABSENT = "absent"
FP_VERIFIED = "verified"
FP_DRIFTED = "drifted"
FP_UNVERIFIABLE = "unverifiable"

#: Said out loud at load and published on /api/health. It names what is not
#: known, which is the only honest thing to say about a bundle that carries no
#: record of its own inputs.
#:
#: Kept to one sentence on purpose. A response body is fetched on every user
#: action and is not the place for a paragraph; the argument lives in this
#: module's comments, where a reader who needs it will be.
FP_ABSENT_NOTE = (
    "this bundle records no fingerprint of its inputs, so nothing can tell "
    "whether the files on disk are the ones it was trained on")


def fingerprint_state(meta, problems=None) -> dict:
    """A typed verdict on one bundle's data provenance. Never raises.

    `problems` is whatever `nba.api.bundle.check_data_fingerprint` returned for
    the same metadata, passed in rather than recomputed so this stays free of
    the filesystem and of the loader.

    The return value is the whole point: `state` distinguishes absent from
    verified, which a list of problems cannot, because both are empty.
    """
    fp = meta.get(FINGERPRINT_KEY) if isinstance(meta, dict) else None
    problems = [str(p) for p in (problems or [])]

    if not isinstance(fp, dict) or not fp:
        return {
            "state": FP_ABSENT,
            "present": False,
            "schema": None,
            "files_recorded": 0,
            "delta_build": None,
            "problems": [],
            "note": FP_ABSENT_NOTE,
        }

    schema = fp.get("schema")
    files = fp.get("files") if isinstance(fp.get("files"), dict) else {}
    if schema not in KNOWN_FINGERPRINT_SCHEMAS:
        state = FP_UNVERIFIABLE
        note = ("this build recorded its inputs under schema " + repr(schema)
                + ", which this loader cannot compare, so they were not "
                  "checked")
    elif problems:
        state = FP_DRIFTED
        note = ("the input files on disk do not match what this build "
                "recorded; the differences are listed in `problems`")
    else:
        state = FP_VERIFIED
        # Only the cheap fields are compared at load; sha256 and rows are
        # recorded at build time and settle a disagreement on content without
        # being rehashed on every process start. Said here rather than in the
        # body, which would carry the same 180 characters on every request.
        note = ("every recorded input file is present with the "
                + " and ".join(CHEAP_FINGERPRINT_FIELDS) + " this build "
                "recorded")
    return {
        "state": state,
        "present": True,
        "schema": schema,
        "files_recorded": len(files),
        "delta_build": fp.get(DELTA_POINTER_KEY),
        "problems": problems,
        "note": note,
    }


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
