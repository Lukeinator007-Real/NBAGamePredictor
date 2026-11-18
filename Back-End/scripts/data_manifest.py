"""Fingerprint the preserved data tree, and tell the owner when it changes.

WHY THIS EXISTS: "did my originals change" has had no answer. data/raw and
data/processed are outside git, they are the base layer every artifact is built
from, and the refresh seam is designed to change the effective inputs through an
overlay. Nothing in the repository could tell a bundle trained on the September
snapshot from one trained on a snapshot plus a delta, and nothing could detect a
file being replaced between two builds. This script records a fingerprint per
file, and compares a fresh fingerprint against a stored one.

TWO HARD RULES, both enforced in code rather than by convention:

1. READ ONLY over the scanned directories. Every file under a scanned root is
   opened "rb" and nothing else. No temporary file, no index and no cache is
   written inside those directories.
2. The output goes somewhere else entirely. Every write in this module passes
   through nba.paths.assert_writable first, which raises PermissionError for any
   destination inside data/raw or data/processed. The default destination is
   Back-End/reports/, which is not part of the preserved tree.

MEMORY: the largest input is about 318 MB and the tree is about 650 MB, so
nothing is ever read whole. Hashing streams the file in 8 MB blocks. Row
counting and the column statistics stream through the CSV parser in row chunks,
reading only the handful of columns the statistics need, so peak memory is a
chunk of a few columns rather than a frame of 35.

ROW COUNTS: two numbers, because they answer different questions.
``rows`` comes from the CSV parser and is quote correct, so a field containing
an embedded newline cannot inflate it. ``rows_newline_count`` is the raw
newline tally from the hashing pass, kept because it is free and because a
disagreement between the two is itself worth seeing. With ``--no-stats`` there
is no parser pass, so ``rows`` falls back to the newline tally and
``rows_exact`` is false.

USAGE

    # build a manifest and write it to Back-End/reports/data_manifest.json
    python scripts/data_manifest.py

    # store the current state as the reference copy, once, deliberately
    python scripts/data_manifest.py --save-baseline

    # later: did anything change since that reference copy?
    python scripts/data_manifest.py --compare reports/data_manifest_baseline.json

    # diff two stored manifests without touching the data at all
    python scripts/data_manifest.py --manifest a.json --compare b.json

EXIT CODES: 0 nothing wrong, 1 an error, 3 drift detected in compare mode.
Exit 3 makes this usable as a gate in front of a training run or a release.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nba import config, paths

#: Bumped when the per file record changes shape, so a stale manifest is
#: recognisable rather than silently mis-compared.
SCHEMA = "nba-data-manifest/1"

#: 8 MB. Large enough that a 318 MB file is 38 reads, small enough to be
#: invisible in resident memory.
CHUNK_BYTES = 8 * 1024 * 1024

#: Rows per CSV parser chunk during the statistics pass.
ROW_CHUNK = 250_000

#: Where a date lives, by header name, in priority order. The first one present
#: in a file's header is the one reported. A file with none of these simply has
#: no date range, which is recorded as null rather than guessed at.
DATE_COLUMN_CANDIDATES = (
    "gameDateTimeEst", "gameDate", "game_date", "gameDateEst", "date",
)

#: Season columns in the Basketball-Reference style season tables. These hold an
#: integer year, not a date, so they are reported as a numeric range.
SEASON_COLUMN_CANDIDATES = ("season", "season_start", "seasonYear")

#: digit 0 of gameId is the authoritative game class. Never gameType.
CLASS_SOURCE_COLUMN = "gameId"

GAME_CLASS_NAMES = {
    config.CLASS_PRESEASON: "preseason",
    config.CLASS_REGULAR: "regular",
    config.CLASS_PLAYOFF: "playoff",
    config.CLASS_PLAYIN: "playin",
    config.CLASS_CUP_FINAL: "cup_final",
}

#: Low cardinality columns worth counting by value: the labels and the flags.
#: A change in the win rate or the home/away split between two snapshots is a
#: louder signal than a change in row count alone.
VALUE_COUNT_COLUMNS = ("winner", "win", "home", "gameType", "lg")

#: Above this many distinct values a column is summarised rather than listed, so
#: one wide column cannot make the manifest unreadable.
MAX_DISTINCT = 24

#: Which roots can be scanned, by the name used on the command line.
ROOTS = {
    "raw": paths.RAW,
    "processed": paths.PROCESSED,
}

DEFAULT_OUT = paths.REPORTS / "data_manifest.json"
BASELINE_OUT = paths.REPORTS / "data_manifest_baseline.json"


# ---------------------------------------------------------------------------
# Small helpers.
# ---------------------------------------------------------------------------

def _utc(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _mb(n: int) -> str:
    return f"{n / (1024 * 1024):.1f} MB"


class _Progress:
    """Progress to stderr, so stdout stays machine readable.

    Rewrites one line when stderr is a terminal, and prints a line per quarter
    otherwise, so a redirected log does not fill up with carriage returns.
    """

    def __init__(self, enabled: bool = True, stream=None):
        self.enabled = enabled
        self.stream = stream or sys.stderr
        self.tty = bool(getattr(self.stream, "isatty", lambda: False)())
        self._last_bucket = -1

    def start(self, label: str) -> None:
        self._last_bucket = -1
        if self.enabled:
            self.stream.write(f"{label}\n")
            self.stream.flush()

    def step(self, label: str, done: int, total: int) -> None:
        if not self.enabled:
            return
        pct = 100.0 * done / total if total else 100.0
        if self.tty:
            self.stream.write(f"\r    {label} {pct:5.1f}%   ")
            self.stream.flush()
            return
        bucket = int(pct // 25)
        if bucket > self._last_bucket:
            self._last_bucket = bucket
            self.stream.write(f"    {label} {pct:.0f}%\n")
            self.stream.flush()

    def done(self, label: str) -> None:
        if not self.enabled:
            return
        if self.tty:
            self.stream.write("\r" + " " * 60 + "\r")
        self.stream.write(f"{label}\n")
        self.stream.flush()


# ---------------------------------------------------------------------------
# Discovery. Read only, and it never descends into a symlinked directory.
# ---------------------------------------------------------------------------

def iter_data_files(roots):
    """(absolute path, manifest key) for every regular file under each root.

    The key is "<root name>/<path relative to that root>" with forward slashes,
    so a manifest built on Windows compares cleanly against one built anywhere
    else.
    """
    out = []
    for name, root in roots.items():
        root = Path(root)
        if not root.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            dirnames.sort()
            for fname in sorted(filenames):
                p = Path(dirpath) / fname
                if not p.is_file():
                    continue
                rel = p.relative_to(root).as_posix()
                out.append((p, f"{name}/{rel}"))
    return out


# ---------------------------------------------------------------------------
# Pass 1: hash and byte level counts. One read, three answers.
# ---------------------------------------------------------------------------

def hash_and_scan(path, chunk_bytes=CHUNK_BYTES, progress=None, label=""):
    """SHA-256 plus the newline tally, in a single streaming pass.

    ``has_quote_chars`` is recorded because it is the only cheap way to know
    whether the newline tally can be trusted as a record count: with no double
    quote anywhere in the file, no field can contain an embedded newline, so the
    tally is exact.
    """
    path = Path(path)
    total = path.stat().st_size
    h = hashlib.sha256()
    newlines = 0
    quotes = 0
    done = 0
    last_byte = b""
    with open(path, "rb") as fh:
        while True:
            block = fh.read(chunk_bytes)
            if not block:
                break
            h.update(block)
            newlines += block.count(b"\n")
            quotes += block.count(b'"')
            last_byte = block[-1:]
            done += len(block)
            if progress is not None:
                progress.step(f"{label} hashing", done, total)
    return {
        "bytes": total,
        "sha256": h.hexdigest(),
        "newlines": newlines,
        "has_quote_chars": quotes > 0,
        "ends_with_newline": last_byte == b"\n",
    }


def rows_from_newlines(scan):
    """Data rows implied by the newline tally, header excluded.

    None for an empty file, because "zero rows" and "no header either" are not
    the same statement.
    """
    if scan["bytes"] == 0:
        return None
    n = scan["newlines"] if scan["ends_with_newline"] else scan["newlines"] + 1
    return max(n - 1, 0)


# ---------------------------------------------------------------------------
# Header, then pass 2: the column statistics.
# ---------------------------------------------------------------------------

def read_header(path):
    """The CSV header as a list of field names, or None if it cannot be read.

    Uses the csv reader rather than a split on commas, so a quoted header
    containing a comma is handled.
    """
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as fh:
            row = next(csv.reader(fh), None)
    except (OSError, UnicodeDecodeError, csv.Error):
        return None
    if not row:
        return None
    return [c.strip() for c in row]


def _first_present(candidates, header_lower):
    for cand in candidates:
        if cand.lower() in header_lower:
            return header_lower[cand.lower()]
    return None


def plan_columns(header):
    """Which columns the statistics pass will read, and what each is for.

    Deliberately minimal: reading two columns of a 318 MB file is cheap, reading
    35 is not, and nothing here needs the other 33.
    """
    header_lower = {c.lower(): c for c in header}
    date_col = _first_present(DATE_COLUMN_CANDIDATES, header_lower)
    season_col = _first_present(SEASON_COLUMN_CANDIDATES, header_lower)
    class_col = header_lower.get(CLASS_SOURCE_COLUMN.lower())
    value_cols = [header_lower[c.lower()] for c in VALUE_COUNT_COLUMNS
                  if c.lower() in header_lower]
    wanted = []
    for col in [date_col, season_col, class_col] + value_cols:
        if col is not None and col not in wanted:
            wanted.append(col)
    if not wanted:
        # Nothing interesting in this file, but the row count still matters, so
        # read the narrowest thing available.
        wanted = [header[0]]
    return {
        "date_col": date_col,
        "season_col": season_col,
        "class_col": class_col,
        "value_cols": value_cols,
        "read": wanted,
    }


def column_stats(path, plan, progress=None, label="", row_chunk=ROW_CHUNK,
                 expected_rows=None):
    """Row count, date range, season range, class counts and value counts.

    Streams through the CSV parser in row chunks over the planned columns only.
    The row count that comes out of here is the parser's own, so it is quote
    correct and is the number reported as ``rows``.
    """
    try:
        import pandas as pd
    except ImportError as exc:             # pragma: no cover - pandas is a dep
        return {"stats_error": f"pandas unavailable: {exc}"}

    rows = 0
    date_min = date_max = None
    n_dates_unparsed = 0
    season_min = season_max = None
    class_counts = Counter()
    value_counts = {col: Counter() for col in plan["value_cols"]}
    null_counts = Counter()

    try:
        reader = pd.read_csv(
            path, usecols=plan["read"], chunksize=row_chunk, low_memory=False)
        for chunk in reader:
            rows += len(chunk)
            for col in plan["read"]:
                null_counts[col] += int(chunk[col].isna().sum())
            if plan["date_col"] is not None:
                dt = pd.to_datetime(chunk[plan["date_col"]], errors="coerce")
                n_dates_unparsed += int(dt.isna().sum())
                valid = dt.dropna()
                if len(valid):
                    lo, hi = valid.min(), valid.max()
                    date_min = lo if date_min is None or lo < date_min else date_min
                    date_max = hi if date_max is None or hi > date_max else date_max
            if plan["season_col"] is not None:
                s = pd.to_numeric(chunk[plan["season_col"]], errors="coerce").dropna()
                if len(s):
                    lo, hi = int(s.min()), int(s.max())
                    season_min = lo if season_min is None or lo < season_min else season_min
                    season_max = hi if season_max is None or hi > season_max else season_max
            if plan["class_col"] is not None:
                digit = chunk[plan["class_col"]].astype("string").str.strip().str[0]
                class_counts.update(digit.dropna().tolist())
            for col in plan["value_cols"]:
                value_counts[col].update(chunk[col].astype("string").dropna().tolist())
            if progress is not None and expected_rows:
                progress.step(f"{label} reading", rows, expected_rows)
    except Exception as exc:               # a malformed file must not kill the run
        return {"stats_error": f"{type(exc).__name__}: {exc}"}

    return {
        "rows": int(rows),
        "columns_scanned": list(plan["read"]),
        "null_counts": {k: int(v) for k, v in sorted(null_counts.items())},
        "date_column": plan["date_col"],
        "date_min": date_min.isoformat() if date_min is not None else None,
        "date_max": date_max.isoformat() if date_max is not None else None,
        "dates_unparseable": n_dates_unparsed if plan["date_col"] else None,
        "season_column": plan["season_col"],
        "season_min": season_min,
        "season_max": season_max,
        "game_class_counts": (_named_classes(class_counts)
                              if plan["class_col"] else None),
        "value_counts": {col: _cap(counter)
                         for col, counter in value_counts.items()},
    }


def _named_classes(counter):
    """digit -> count becomes name -> count, with unknown digits kept visible."""
    out = {}
    for digit, n in counter.items():
        name = GAME_CLASS_NAMES.get(str(digit), f"unknown_class_{digit}")
        out[name] = out.get(name, 0) + int(n)
    return dict(sorted(out.items()))


def _cap(counter):
    if len(counter) > MAX_DISTINCT:
        return {"n_distinct": len(counter), "listed": False}
    return {str(k): int(v)
            for k, v in sorted(counter.items(), key=lambda kv: str(kv[0]))}


# ---------------------------------------------------------------------------
# One file, then the whole tree.
# ---------------------------------------------------------------------------

def file_record(path, key, with_stats=True, chunk_bytes=CHUNK_BYTES,
                progress=None):
    """The manifest entry for one file. Opens it read only, twice at most."""
    path = Path(path)
    t0 = time.perf_counter()
    label = key
    if progress is not None:
        progress.start(f"  {key}  ({_mb(path.stat().st_size)})")

    scan = hash_and_scan(path, chunk_bytes=chunk_bytes, progress=progress,
                         label=label)
    st = path.stat()
    rec = {
        "bytes": scan["bytes"],
        "mtime_utc": _utc(st.st_mtime),
        "sha256": scan["sha256"],
        "suffix": path.suffix.lower(),
        "rows": None,
        "rows_exact": False,
        "rows_method": None,
        "rows_newline_count": rows_from_newlines(scan),
        "has_quote_chars": scan["has_quote_chars"],
        "n_columns": None,
        "columns": None,
    }

    is_csv = path.suffix.lower() in (".csv", ".tsv", ".txt")
    header = read_header(path) if is_csv else None
    if header is not None:
        rec["n_columns"] = len(header)
        rec["columns"] = header

    if scan["bytes"] == 0:
        rec["rows_method"] = "empty_file"
    elif not is_csv:
        rec["rows_method"] = "not_tabular"
    elif header is None:
        rec["rows_method"] = "header_unreadable"
    elif with_stats:
        stats = column_stats(path, plan_columns(header), progress=progress,
                             label=label,
                             expected_rows=rec["rows_newline_count"])
        if "stats_error" in stats:
            rec["stats_error"] = stats["stats_error"]
            rec["rows"] = rec["rows_newline_count"]
            rec["rows_method"] = "newline_count_after_stats_error"
        else:
            rec.update({k: v for k, v in stats.items() if k != "rows"})
            rec["rows"] = stats["rows"]
            rec["rows_exact"] = True
            rec["rows_method"] = "csv_parser"
    else:
        rec["rows"] = rec["rows_newline_count"]
        rec["rows_exact"] = not scan["has_quote_chars"]
        rec["rows_method"] = ("newline_count_quote_free"
                              if not scan["has_quote_chars"] else "newline_count")

    rec["scan_seconds"] = round(time.perf_counter() - t0, 3)
    if progress is not None:
        shown = rec["rows"] if rec["rows"] is not None else "n/a"
        progress.done(f"  {key}  sha256 {rec['sha256'][:12]}  rows {shown}")
    return rec


def build_manifest(roots=None, with_stats=True, chunk_bytes=CHUNK_BYTES,
                   progress=None):
    """Walk the chosen roots and fingerprint every file. Writes nothing."""
    if roots is None:
        roots = dict(ROOTS)
    files = iter_data_files(roots)
    records = {}
    errors = {}
    for path, key in files:
        try:
            records[key] = file_record(path, key, with_stats=with_stats,
                                       chunk_bytes=chunk_bytes,
                                       progress=progress)
        except OSError as exc:
            errors[key] = f"{type(exc).__name__}: {exc}"

    total_bytes = sum(r["bytes"] for r in records.values())
    total_rows = sum(r["rows"] for r in records.values() if r["rows"] is not None)
    return {
        "schema": SCHEMA,
        "generated_at_utc": _now(),
        "generated_by": "Back-End/scripts/data_manifest.py",
        "backend_root": str(paths.BACKEND),
        "roots": {name: str(Path(p)) for name, p in roots.items()},
        "options": {"with_stats": bool(with_stats),
                    "chunk_bytes": int(chunk_bytes)},
        "totals": {
            "n_files": len(records),
            "bytes": total_bytes,
            "rows": total_rows,
            "n_errors": len(errors),
        },
        "files": dict(sorted(records.items())),
        "errors": dict(sorted(errors.items())),
    }


# ---------------------------------------------------------------------------
# Output. Every write in this module goes through here.
# ---------------------------------------------------------------------------

#: Fields compared by name in compare mode. Order is report order.
COMPARED_FIELDS = (
    "sha256", "bytes", "rows", "n_columns", "columns", "mtime_utc",
    "date_min", "date_max", "season_min", "season_max",
    "game_class_counts", "value_counts", "null_counts",
)

#: A difference in any of these means the bytes are not the same bytes.
CONTENT_FIELDS = ("sha256", "bytes", "rows", "n_columns", "columns",
                  "date_min", "date_max", "season_min", "season_max",
                  "game_class_counts", "value_counts", "null_counts")


def write_json(obj, dest):
    """Write JSON to dest, refusing any destination inside the preserved tree.

    assert_writable raises PermissionError for data/raw, data/processed and
    data/engineered_features.csv. It is called before the parent directory is
    created, so a refused write creates nothing at all, not even a directory.
    """
    dest = Path(dest)
    paths.assert_writable(dest)
    paths.ensure_dir(dest.parent)
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, sort_keys=False)
        fh.write("\n")
    return dest


def write_text(text, dest):
    """Same guard, for the human readable report."""
    dest = Path(dest)
    paths.assert_writable(dest)
    paths.ensure_dir(dest.parent)
    with open(dest, "w", encoding="utf-8") as fh:
        fh.write(text)
    return dest


def load_manifest(src):
    src = Path(src)
    with open(src, "r", encoding="utf-8") as fh:
        obj = json.load(fh)
    if obj.get("schema") != SCHEMA:
        raise ValueError(
            f"{src} declares schema {obj.get('schema')!r}, this script writes "
            f"{SCHEMA!r}. Rebuild the stored manifest before comparing.")
    return obj


# ---------------------------------------------------------------------------
# Compare mode.
# ---------------------------------------------------------------------------

def compare_manifests(baseline, current):
    """What changed between two manifests.

    Four outcomes, kept separate on purpose:
      added / removed      a file appeared or disappeared
      content_changed      the bytes differ, or a derived fact about them differs
      metadata_only        same sha256 and size, different mtime: a touch, a
                           re-copy or a sync, not a change of content
    """
    b_files = baseline.get("files", {})
    c_files = current.get("files", {})
    b_keys, c_keys = set(b_files), set(c_files)

    added = sorted(c_keys - b_keys)
    removed = sorted(b_keys - c_keys)
    changed = []
    metadata_only = []
    unchanged = []

    for key in sorted(b_keys & c_keys):
        before, after = b_files[key], c_files[key]
        diffs = {}
        for field in COMPARED_FIELDS:
            if before.get(field) != after.get(field):
                diffs[field] = {"before": before.get(field),
                                "after": after.get(field)}
        if not diffs:
            unchanged.append(key)
            continue
        content = [f for f in diffs if f in CONTENT_FIELDS]
        entry = {"path": key, "fields": diffs,
                 "severity": "content" if content else "metadata_only"}
        if content:
            changed.append(entry)
        else:
            metadata_only.append(entry)

    drifted = bool(added or removed or changed)
    return {
        "schema": "nba-data-drift/1",
        "generated_at_utc": _now(),
        "baseline": {
            "generated_at_utc": baseline.get("generated_at_utc"),
            "n_files": baseline.get("totals", {}).get("n_files"),
            "bytes": baseline.get("totals", {}).get("bytes"),
            "source": baseline.get("_source"),
        },
        "current": {
            "generated_at_utc": current.get("generated_at_utc"),
            "n_files": current.get("totals", {}).get("n_files"),
            "bytes": current.get("totals", {}).get("bytes"),
            "source": current.get("_source"),
        },
        "verdict": ("DRIFTED" if drifted
                    else "METADATA_ONLY" if metadata_only
                    else "IDENTICAL"),
        "added": [{"path": k, "bytes": c_files[k]["bytes"],
                   "sha256": c_files[k]["sha256"], "rows": c_files[k]["rows"]}
                  for k in added],
        "removed": [{"path": k, "bytes": b_files[k]["bytes"],
                     "sha256": b_files[k]["sha256"], "rows": b_files[k]["rows"]}
                    for k in removed],
        "changed": changed,
        "metadata_only": metadata_only,
        "unchanged": unchanged,
    }


# ---------------------------------------------------------------------------
# Rendering.
# ---------------------------------------------------------------------------

def render_manifest(manifest):
    lines = []
    t = manifest["totals"]
    lines.append(f"DATA MANIFEST  {manifest['generated_at_utc']}")
    roots = ", ".join(f"{k} at {v}" for k, v in manifest["roots"].items())
    lines.append(f"roots: {roots}")
    lines.append(f"{t['n_files']} files, {_mb(t['bytes'])}, "
                 f"{t['rows']:,} counted rows")
    if not manifest["options"]["with_stats"]:
        lines.append("stats pass skipped: row counts are newline tallies and "
                     "there are no date ranges")
    lines.append("")
    for key, rec in manifest["files"].items():
        rows = f"{rec['rows']:,}" if rec["rows"] is not None else "n/a"
        exact = "" if rec["rows_exact"] else "  (row count not quote verified)"
        lines.append(f"{key}")
        lines.append(f"    {_mb(rec['bytes'])}  mtime {rec['mtime_utc']}")
        lines.append(f"    sha256 {rec['sha256']}")
        lines.append(f"    rows {rows}  cols {rec['n_columns']}{exact}")
        if rec.get("date_min"):
            lines.append(f"    dates {rec['date_min']} to {rec['date_max']}")
        if rec.get("season_min") is not None:
            lines.append(f"    seasons {rec['season_min']} to {rec['season_max']}")
        if rec.get("game_class_counts"):
            inner = ", ".join(f"{k} {v:,}"
                              for k, v in rec["game_class_counts"].items())
            lines.append(f"    game classes: {inner}")
        for col, counts in (rec.get("value_counts") or {}).items():
            if counts.get("listed") is False:
                lines.append(f"    {col}: {counts['n_distinct']} distinct values")
            else:
                inner = ", ".join(f"{k} {v:,}" for k, v in counts.items())
                lines.append(f"    {col}: {inner}")
        if rec.get("stats_error"):
            lines.append(f"    STATS ERROR {rec['stats_error']}")
    for key, err in manifest["errors"].items():
        lines.append(f"UNREADABLE {key}: {err}")
    return "\n".join(lines) + "\n"


def _short(value, limit=72):
    text = json.dumps(value, default=str)
    return text if len(text) <= limit else text[:limit - 3] + "..."


#: How many differing entries of one field are listed before the rest are
#: summarised.
MAX_LISTED_ENTRIES = 12


def _render_field(field, pair, lines, indent="    "):
    """One changed field, rendered so the change itself is visible.

    A truncated dump of two class count dicts shows two identical prefixes and
    tells the reader nothing, so dicts are reported key by key over the keys
    that actually differ, and lists as what left and what arrived.
    """
    before, after = pair["before"], pair["after"]
    if isinstance(before, dict) and isinstance(after, dict):
        keys = sorted(set(before) | set(after))
        differing = [k for k in keys if before.get(k) != after.get(k)]
        lines.append(f"{indent}{field}: {len(differing)} of {len(keys)} "
                     f"entries differ")
        for k in differing[:MAX_LISTED_ENTRIES]:
            lines.append(f"{indent}  {k}: {_short(before.get(k), 40)} "
                         f"becomes {_short(after.get(k), 40)}")
        if len(differing) > MAX_LISTED_ENTRIES:
            lines.append(f"{indent}  and {len(differing) - MAX_LISTED_ENTRIES} "
                         f"more")
        return
    if isinstance(before, list) and isinstance(after, list):
        gone = [x for x in before if x not in after]
        arrived = [x for x in after if x not in before]
        lines.append(f"{indent}{field}: {len(gone)} removed, "
                     f"{len(arrived)} added")
        if gone:
            lines.append(f"{indent}  removed: {_short(gone, 100)}")
        if arrived:
            lines.append(f"{indent}  added: {_short(arrived, 100)}")
        return
    lines.append(f"{indent}{field}: {_short(before)} becomes {_short(after)}")


def render_diff(diff):
    lines = []
    lines.append(f"DATA DRIFT REPORT  {diff['generated_at_utc']}")
    lines.append(f"baseline: {diff['baseline']['source']}  built "
                 f"{diff['baseline']['generated_at_utc']}  "
                 f"{diff['baseline']['n_files']} files")
    lines.append(f"current:  {diff['current']['source']}  built "
                 f"{diff['current']['generated_at_utc']}  "
                 f"{diff['current']['n_files']} files")
    lines.append("")
    lines.append(f"VERDICT: {diff['verdict']}")
    lines.append(f"  added {len(diff['added'])}, removed {len(diff['removed'])}, "
                 f"content changed {len(diff['changed'])}, "
                 f"metadata only {len(diff['metadata_only'])}, "
                 f"unchanged {len(diff['unchanged'])}")
    lines.append("")
    for item in diff["added"]:
        lines.append(f"ADDED    {item['path']}  {_mb(item['bytes'])}  "
                     f"sha256 {item['sha256'][:12]}")
    for item in diff["removed"]:
        lines.append(f"REMOVED  {item['path']}  {_mb(item['bytes'])}  "
                     f"sha256 {item['sha256'][:12]}")
    for item in diff["changed"]:
        lines.append(f"CHANGED  {item['path']}")
        for field, pair in item["fields"].items():
            _render_field(field, pair, lines)
    for item in diff["metadata_only"]:
        lines.append(f"TOUCHED  {item['path']}  (content identical)")
        for field, pair in item["fields"].items():
            _render_field(field, pair, lines)
    lines.append("")
    if diff["verdict"] == "IDENTICAL":
        lines.append("Every file matches the baseline on content and metadata.")
    elif diff["verdict"] == "METADATA_ONLY":
        lines.append("No content changed. Only timestamps moved, which a copy "
                     "or a sync can do on its own.")
    else:
        lines.append("The inputs are not the inputs the baseline recorded. Any "
                     "metric measured against the baseline snapshot needs "
                     "re-measuring before it is quoted again.")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# CLI.
# ---------------------------------------------------------------------------

def build_parser():
    p = argparse.ArgumentParser(
        prog="data_manifest.py",
        description="Fingerprint data/raw and data/processed, and detect drift. "
                    "Read only over those directories; output goes to "
                    "Back-End/reports/.",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--roots", nargs="+", choices=sorted(ROOTS),
                   default=sorted(ROOTS),
                   help="which data roots to scan (default: both)")
    p.add_argument("--out", type=Path, default=None,
                   help=f"manifest destination (default {DEFAULT_OUT})")
    p.add_argument("--save-baseline", action="store_true",
                   help=f"write the manifest to {BASELINE_OUT} as the reference "
                        "copy")
    p.add_argument("--compare", type=Path, default=None, metavar="BASELINE",
                   help="diff the manifest against this stored one and report "
                        "drift")
    p.add_argument("--manifest", type=Path, default=None, metavar="PATH",
                   help="use this stored manifest instead of scanning the data")
    p.add_argument("--diff-out", type=Path, default=None,
                   help="drift report destination (default "
                        "reports/data_drift_<timestamp>.json)")
    p.add_argument("--no-stats", action="store_true",
                   help="skip the CSV parser pass: faster, but no date ranges, "
                        "no class counts, and row counts become newline tallies")
    p.add_argument("--chunk-bytes", type=int, default=CHUNK_BYTES,
                   help=f"hashing block size in bytes (default {CHUNK_BYTES})")
    p.add_argument("--print-only", action="store_true",
                   help="print the result and write no file")
    p.add_argument("--quiet", action="store_true", help="no progress output")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    progress = _Progress(enabled=not args.quiet)

    if args.manifest is not None:
        current = load_manifest(args.manifest)
        current["_source"] = str(args.manifest)
    else:
        roots = {name: ROOTS[name] for name in args.roots}
        missing = [str(p) for p in roots.values() if not Path(p).exists()]
        if len(missing) == len(roots):
            sys.stderr.write(
                "No data root exists on this machine:\n  "
                + "\n  ".join(missing)
                + "\nThe raw CSVs are not in git. Restore them from the owner's "
                  "copy before fingerprinting.\n")
            return 1
        for m in missing:
            sys.stderr.write(f"note: {m} does not exist, skipping that root\n")
        current = build_manifest(roots=roots, with_stats=not args.no_stats,
                                 chunk_bytes=args.chunk_bytes,
                                 progress=progress)
        current["_source"] = "scan"

    if args.compare is None:
        sys.stdout.write(render_manifest(current))
        if not args.print_only:
            dest = args.out or (BASELINE_OUT if args.save_baseline
                                else DEFAULT_OUT)
            payload = {k: v for k, v in current.items() if k != "_source"}
            write_json(payload, dest)
            write_text(render_manifest(current), Path(dest).with_suffix(".txt"))
            sys.stdout.write(f"\nwrote {dest}\n")
        return 0

    baseline = load_manifest(args.compare)
    baseline["_source"] = str(args.compare)
    diff = compare_manifests(baseline, current)
    sys.stdout.write(render_diff(diff))
    if not args.print_only:
        stamp = diff["generated_at_utc"].replace(":", "").replace("-", "")
        dest = args.diff_out or (paths.REPORTS / f"data_drift_{stamp}.json")
        write_json(diff, dest)
        write_text(render_diff(diff), Path(dest).with_suffix(".txt"))
        sys.stdout.write(f"\nwrote {dest}\n")
    return 3 if diff["verdict"] == "DRIFTED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
