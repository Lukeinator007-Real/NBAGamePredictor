"""Atomicity and vintage stamping for the interim feature rebuild.

THE DEFECT THIS CLOSES. Six stages run in sequence (spine, elo, rest,
player_index, rotation, team_form) and each one used to write its pickle
straight to its final path. ``data/interim/`` is 164 MB and
``player_games.pkl`` alone is 120 MB, so a run is long enough to be
interrupted by a reboot, a full disk or a Ctrl-C. A kill after ``elo.main()``
and before ``rotation.main()`` left Elo computed from the new data sitting
beside a rotation rollup computed from the old, and ``build_training_frame``
joined the two without complaint and produced a frame that was silently wrong.
Every other pointer in this project is flipped atomically; this was the one
place the discipline was absent.

TWO MECHANISMS, both needed, and they fix different halves.

1. ``atomic_to_pickle`` / ``atomic_write_text`` write to ``<name>.tmp`` in the
   same directory and ``os.replace`` into position. A reader that arrives
   mid-write sees the previous whole file or the new whole file, never a
   truncated one. This makes each individual stage atomic. It does NOT make
   the six-stage sequence atomic, and cannot: six files cannot be replaced in
   one operation.

2. ``stamp_stage`` records, per stage, when it completed and the vintage of
   the SOURCE data it was built from, in ``data/interim/manifest.json``. That
   makes the second half detectable: ``assert_consistent_vintages`` refuses a
   join across frames whose source vintages disagree, or across a tree where
   some frames are stamped and others are not, which is exactly the shape an
   interrupted rebuild leaves behind.

WHAT A VINTAGE IS, and why it is a stat and not a hash. The source of every
interim frame is the three raw CSVs plus whatever delta is staged over them.
``source_vintage`` records each file's size and modification time and the
active delta build, and digests that. It opens no file and parses nothing, so
it costs microseconds and can be called by every stage without apology. The
expensive content hash already exists for the model bundle
(``nba.train.run_training.build_data_fingerprint``) and answers a different
question: that one settles a disagreement about CONTENT for one shipped model,
this one detects a CHANGE of inputs between two stages of one rebuild. Size
plus mtime is the right instrument for the second: if the raw tree did not
move, two stages agree, and a rebuild on unchanged inputs is idempotent, so
there is no mixed vintage to find.

WHY AN ABSENT MANIFEST IS A WARNING AND NOT A REFUSAL. Every interim tree
built before this module existed carries no stamps at all. Refusing to join an
unstamped tree would break every working checkout on the next command, to
report a condition that is unknown rather than wrong. So a wholly unstamped
tree warns loudly and proceeds, naming what is unknown and how to fix it, and
a PARTIALLY stamped tree raises, because that one is positive evidence of an
interrupted or piecemeal rebuild. ``NBA_ALLOW_MIXED_VINTAGE=1`` downgrades the
refusal to a warning for the operator who is deliberately mixing frames.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from .. import paths

#: The manifest itself. One file, one object, keyed by stage name.
MANIFEST = paths.INTERIM / "manifest.json"

#: Schema tag, so a future layout change is detectable rather than guessed at.
MANIFEST_SCHEMA = "nba-interim-manifest/1"

#: The raw inputs every interim frame ultimately derives from, in the order
#: ``nba/ingest/readers.py`` opens them. Kept as a literal here rather than
#: imported from ``run_training.FINGERPRINTED_INPUTS``: that module pulls in
#: scikit-learn and the whole training path, and a feature stage must not.
#: ``Back-End/tests/test_vintage.py`` asserts the two tuples agree, so they
#: cannot drift apart in silence.
RAW_INPUTS = ("Games.csv", "TeamStatistics.csv", "PlayerStatistics.csv")

#: The stages, in run order, with the interim file each one produces.
STAGE_OUTPUTS = {
    "spine": ("team_games.pkl",),
    "elo": ("elo.pkl", "elo_state.json"),
    "rest": ("rest.pkl",),
    "player_index": ("player_games.pkl",),
    "rotation": ("rotation.pkl",),
    "team_form": ("team_form.pkl",),
}

#: The stages whose outputs ``build_training_frame`` joins. player_index is not
#: read by the frame builder directly, but rotation is built FROM it, so a
#: rotation rollup is only as fresh as the player index under it.
FRAME_STAGES = ("spine", "elo", "rest", "player_index", "rotation", "team_form")

#: The escape hatch, for an operator deliberately joining frames of different
#: vintages. It only ever downgrades a refusal to a printed warning.
ALLOW_MIXED_ENV = "NBA_ALLOW_MIXED_VINTAGE"


class MixedVintageError(RuntimeError):
    """Raised when frames from different source vintages would be joined."""


# ---------------------------------------------------------------------------
# Atomic writes.
# ---------------------------------------------------------------------------

def atomic_to_pickle(obj, path):
    """``obj.to_pickle`` via a sibling temp file, then ``os.replace``.

    The temp file is a sibling and not in the system temp directory, because
    ``os.replace`` is only atomic within one filesystem and ``data/interim``
    can easily be on a different volume from ``%TEMP%``.
    """
    path = Path(path)
    paths.assert_writable(path)
    paths.ensure_dir(path.parent)
    tmp = path.with_name(path.name + ".tmp")
    obj.to_pickle(tmp)
    os.replace(tmp, path)
    return path


def atomic_write_text(path, text):
    """The same guarantee for a text file."""
    path = Path(path)
    paths.assert_writable(path)
    paths.ensure_dir(path.parent)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
    return path


# ---------------------------------------------------------------------------
# The source vintage.
# ---------------------------------------------------------------------------

def _stat_record(path):
    try:
        st = Path(path).stat()
    except OSError:
        return None
    return {"bytes": int(st.st_size),
            "mtime_utc": datetime.fromtimestamp(st.st_mtime,
                                                timezone.utc).isoformat()}


def _active_delta_build(updates_dir=None):
    """The staged delta build id, or None. Reuses the serving reader."""
    try:
        from ..api import bundle as api_bundle      # noqa: PLC0415 - see module docstring
        return api_bundle.read_delta_build(updates_dir)
    except Exception:                               # noqa: BLE001
        # A delta pointer that cannot be read is not a reason to fail a
        # rebuild. It is recorded as unknown, which keeps the digest honest:
        # two stages that both saw "unknown" still agree with each other.
        return None


def source_vintage(raw_dir=None, updates_dir=None) -> dict:
    """Size and modification time of this rebuild's inputs, plus a digest.

    Opens nothing and parses nothing. The digest is what stages compare.
    """
    raw = Path(paths.RAW if raw_dir is None else raw_dir)
    files = {}
    for name in RAW_INPUTS:
        rec = _stat_record(raw / name)
        files["raw/" + name] = rec if rec is not None else {"absent": True}
    delta_build = _active_delta_build(updates_dir)
    if delta_build:
        ddir = Path(paths.UPDATES if updates_dir is None
                    else updates_dir) / "delta" / delta_build
        for name in RAW_INPUTS:
            rec = _stat_record(ddir / name)
            if rec is not None:
                files["updates/delta/" + delta_build + "/" + name] = rec
    body = json.dumps({"files": files, "delta_build": delta_build},
                      sort_keys=True, separators=(",", ":"))
    return {
        "digest": hashlib.sha256(body.encode("utf-8")).hexdigest()[:12],
        "basis": "size and modification time of the raw inputs, plus the "
                 "active delta build; no file is opened",
        "delta_build": delta_build,
        "files": files,
    }


# ---------------------------------------------------------------------------
# The manifest.
# ---------------------------------------------------------------------------

def read_manifest(path=None) -> dict:
    """The manifest, or an empty one. Never raises on a missing or junk file."""
    p = Path(MANIFEST if path is None else path)
    empty = {"schema": MANIFEST_SCHEMA, "stages": {}}
    if not p.is_file():
        return empty
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return dict(empty, unreadable=str(p))
    if not isinstance(doc, dict) or not isinstance(doc.get("stages"), dict):
        return dict(empty, unreadable=str(p))
    return doc


def stamp_stage(stage, *, rows=None, seconds=None, inputs=None, extra=None,
                path=None, raw_dir=None, updates_dir=None) -> dict:
    """Record that `stage` completed, and against which source vintage.

    Called by each stage AFTER its output is in place, so an entry means the
    file beside it is whole. Read-modify-write of one small JSON object, and
    the write is atomic, so an interruption during the stamp leaves the
    previous manifest rather than a truncated one.
    """
    p = Path(MANIFEST if path is None else path)
    doc = read_manifest(p)
    doc.pop("unreadable", None)
    doc["schema"] = MANIFEST_SCHEMA
    entry = {
        "stage": str(stage),
        "outputs": list(STAGE_OUTPUTS.get(stage, ())),
        "completed_utc": datetime.now(timezone.utc).isoformat(),
        "source_vintage": source_vintage(raw_dir=raw_dir,
                                         updates_dir=updates_dir),
    }
    if rows is not None:
        entry["rows"] = int(rows)
    if seconds is not None:
        entry["build_seconds"] = round(float(seconds), 3)
    if inputs is not None:
        entry["inputs"] = list(inputs)
    if extra:
        entry.update(extra)
    doc["stages"][str(stage)] = entry
    doc["updated_utc"] = entry["completed_utc"]
    atomic_write_text(p, json.dumps(doc, indent=2) + "\n")
    return entry


# ---------------------------------------------------------------------------
# The join gate.
# ---------------------------------------------------------------------------

def vintage_status(stages=FRAME_STAGES, path=None, interim=None) -> dict:
    """Grade the interim tree. Pure: reads the manifest and stats files only.

    Returns a record with ``verdict`` in {"consistent", "unstamped",
    "partially_stamped", "mixed"} and the evidence for it.
    """
    interim = Path(paths.INTERIM if interim is None else interim)
    doc = read_manifest(path)
    entries = doc.get("stages") or {}
    stages = tuple(stages)

    present, stamped, unstamped, digests = [], [], [], {}
    for stage in stages:
        outs = STAGE_OUTPUTS.get(stage, ())
        exists = all((interim / name).is_file() for name in outs) if outs else False
        if not exists:
            continue
        present.append(stage)
        entry = entries.get(stage)
        if isinstance(entry, dict) and isinstance(entry.get("source_vintage"), dict):
            stamped.append(stage)
            digests.setdefault(
                str(entry["source_vintage"].get("digest")), []).append(stage)
        else:
            unstamped.append(stage)

    if not present:
        verdict = "unstamped"
    elif not stamped:
        verdict = "unstamped"
    elif unstamped:
        verdict = "partially_stamped"
    elif len(digests) > 1:
        verdict = "mixed"
    else:
        verdict = "consistent"

    return {
        "verdict": verdict,
        "manifest": str(Path(MANIFEST if path is None else path)),
        "manifest_unreadable": doc.get("unreadable"),
        "stages_checked": list(stages),
        "stages_present": present,
        "stages_stamped": stamped,
        "stages_unstamped": unstamped,
        "vintages": {d: sorted(v) for d, v in digests.items()},
    }


def _mixed_message(status) -> str:
    lines = []
    if status["verdict"] == "mixed":
        lines.append(
            "the interim frames were built from DIFFERENT source vintages, so "
            "joining them would produce a frame that is silently wrong:")
        for digest, stages in sorted(status["vintages"].items()):
            lines.append("    vintage " + str(digest) + "  <- "
                         + ", ".join(stages))
    else:
        lines.append(
            "the interim tree is only partly stamped, which is what an "
            "interrupted rebuild leaves behind:")
        lines.append("    stamped   " + (", ".join(status["stages_stamped"])
                                         or "(none)"))
        lines.append("    unstamped " + (", ".join(status["stages_unstamped"])
                                         or "(none)"))
    lines.append("")
    lines.append("Rebuild every stage so they share one vintage:")
    lines.append("    python scripts/refresh_state.py --rebuild")
    lines.append("Or set " + ALLOW_MIXED_ENV + "=1 to proceed anyway, which "
                 "downgrades this refusal to a warning.")
    return "\n".join(lines)


def assert_consistent_vintages(stages=FRAME_STAGES, path=None, interim=None,
                               verbose=True) -> dict:
    """Refuse a mixed-vintage join. Returns the status record when it passes.

    Raises ``MixedVintageError`` on positive evidence of a mixed or interrupted
    rebuild. Warns, and returns, when the tree carries no stamps at all: that
    is an unknown vintage rather than a wrong one, and every tree built before
    this module existed is in that state.
    """
    status = vintage_status(stages=stages, path=path, interim=interim)
    verdict = status["verdict"]

    if verdict == "consistent":
        return status

    if verdict == "unstamped":
        if verbose and status["stages_present"]:
            print("WARNING: no stage vintage stamps in "
                  + status["manifest"] + ", so the vintages of "
                  + ", ".join(status["stages_present"])
                  + " are UNKNOWN and a mixed-vintage join cannot be ruled "
                    "out here. These frames were built before stage stamping "
                    "existed. Record them with "
                    "`python scripts/refresh_state.py --rebuild`.")
        return status

    message = _mixed_message(status)
    if str(os.environ.get(ALLOW_MIXED_ENV, "")).strip().lower() in (
            "1", "true", "yes", "on"):
        if verbose:
            print("WARNING: " + message)
        return status
    raise MixedVintageError(message)
