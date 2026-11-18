"""Writing and rebuilding the two backtest artifacts.

Both files land in the build directory beside `metrics.json`, so they version
with the model that produced them and a rollback to an older pointer rolls them
back too. Nothing in the serving path is required to read them: a build that
predates them, or one whose generation failed, is a build without these two
files, and every consumer is expected to treat them as optional.

Filenames, which two other consumers depend on:

    track_record.json            the realized backtest record
    probability_intervals.json   the bucket-coverage construction and its verdict
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .. import config, paths
from . import intervals as intervals_mod
from . import track_record as track_mod
from .backtest import pseudo_sample_from_per_season

TRACK_RECORD_FILENAME = track_mod.FILENAME
INTERVALS_FILENAME = intervals_mod.FILENAME


#: Placeholder token used while compacting rows. It is written and removed
#: inside `dumps`, never stored, and cannot collide with any value here.
_MARK = "@@nba_compact_{}@@"


class _Compact:
    """A value to be written on one line inside an otherwise indented file."""

    __slots__ = ("value",)

    def __init__(self, value):
        self.value = value


class _Encoder(json.JSONEncoder):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.compacted = []

    def default(self, o):
        if isinstance(o, _Compact):
            self.compacted.append(json.dumps(o.value, separators=(",", ":"),
                                             allow_nan=False))
            return _MARK.format(len(self.compacted) - 1)
        return super().default(o)


def _wrap_flat_lists(obj):
    """Copy `obj`, marking every list of flat lists for one-line output.

    The row-level game record is a list of nine-element rows. Indented at two
    spaces, json puts each of those nine values on its own line, which turns a
    280 KB artifact into 1.1 MB of mostly whitespace. Marking those rows keeps
    the aggregates readable and diffable while the rows stay one per line.
    """
    if isinstance(obj, dict):
        return {k: _wrap_flat_lists(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        items = list(obj)
        if items and all(isinstance(r, (list, tuple))
                         and not any(isinstance(v, (list, tuple, dict)) for v in r)
                         for r in items):
            return [_Compact(list(r)) for r in items]
        return [_wrap_flat_lists(v) for v in items]
    return obj


def dumps(payload) -> str:
    """The artifact as JSON text: indented, with the row arrays one per line.

    `allow_nan=False` throughout, deliberately: a bare NaN token is not JSON
    and no browser can parse it, and an artifact is worth nothing if it cannot
    be read. A NaN here raises at write time instead.
    """
    encoder = _Encoder(indent=2, allow_nan=False)
    text = encoder.encode(_wrap_flat_lists(payload))
    for i, compact in enumerate(encoder.compacted):
        text = text.replace('"' + _MARK.format(i) + '"', compact)
    return text


def write_json(out_dir, filename, payload):
    """Write one artifact, through the read-only data guard, atomically.

    The temp-then-replace is for the same reason the artifact pointer uses it:
    a consumer reading the directory while a build writes it must never see a
    half-written JSON file.
    """
    out_dir = paths.assert_writable(out_dir)
    dest = paths.assert_writable(out_dir / filename)
    tmp = out_dir / (filename + ".tmp")
    tmp.write_text(dumps(payload), encoding="utf-8")
    os.replace(tmp, dest)
    return dest


def read_json(build_dir, filename):
    """One artifact out of a build directory, or None when it is not there.

    The defensive read every consumer should be doing: a missing, truncated or
    hand-edited artifact is a build without that artifact, never an exception
    out of a request.
    """
    try:
        return json.loads((Path(build_dir) / filename).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None


def read_for_build(build_id, filename):
    """The same read, addressed by build id under `artifacts/`."""
    return read_json(paths.ARTIFACTS / str(build_id), filename)


def protocol_record() -> dict:
    """The walk-forward protocol, from config, for the artifact's own record.

    Stated in the artifact so a reader does not have to take "out of sample" on
    trust: it names the training window, what the calibrator saw, and the fact
    that each test season is scored once.
    """
    return {
        "name": "walk_forward",
        "description": ("for test season s the model is fitted on regular "
                        "season games from TRAIN_FROM_SEASON through s-2, the "
                        "Platt calibrator is fitted on season s-1 only, and "
                        "season s is then scored once"),
        "train_from_season": int(config.TRAIN_FROM_SEASON),
        "recency_halflife_seasons": float(config.RECENCY_HALFLIFE_SEASONS),
        "validation_seasons": list(config.VALIDATION_SEASONS),
        "holdout_seasons": list(config.HOLDOUT_SEASONS),
        "holdout_opened": "once, for the whole fix batch",
        "scored_games": "regular season only",
        "not_a_live_log": ("no probability here was recorded before a tipoff; "
                           "the snapshot has no future games in it"),
    }


def from_metrics(metrics, build_id, data_snapshot_end=None, protocol=None):
    """Rebuild both artifacts from a `metrics.json` alone, in degraded mode.

    This is the path for a build whose training run predates this package. The
    track record comes back with its aggregate sections filled and its
    per-game sections marked unavailable with a reason; the interval report is
    computed from the per-season reliability tables through
    `pseudo_sample_from_per_season`, which reproduces every bin rate exactly,
    and is labelled ``source: "reliability_tables"``.

    Returns `(track_record, interval_report)`, either of which may be None when
    `metrics.json` does not carry what it needs.
    """
    segments = []
    for pooled_key, season_key, name in (("holdout", "holdout_per_season", "holdout"),
                                         ("validation", "validation_per_season",
                                          "validation")):
        pooled = metrics.get(pooled_key)
        if not pooled:
            continue
        segments.append(track_mod.aggregate_only_segment(
            name, pooled, metrics.get(season_key) or []))
    track = None
    if segments:
        track = track_mod.build_track_record(
            segments, build_id, protocol=protocol or protocol_record(),
            data_snapshot_end=data_snapshot_end)
        for seg in track["segments"]:
            seg.setdefault("source", "reliability_tables")

    report = None
    hold_seasons = metrics.get("holdout_per_season") or []
    if hold_seasons:
        y, p, s = pseudo_sample_from_per_season(hold_seasons)
        others = []
        val_seasons = metrics.get("validation_per_season") or []
        if val_seasons:
            y2, p2, s2 = pseudo_sample_from_per_season(val_seasons)
            others.append(("validation", y2, p2, s2))
        report = intervals_mod.build_interval_report(
            "holdout", y, p, s, build_id, other_segments=others,
            source="reliability_tables", edges=_reliability_edges(hold_seasons),
            provenance={
                "rebuilt_from": "metrics.json holdout_per_season reliability tables",
                "exact_for": ["bin counts", "bin predicted means",
                              "bin observed rates", "between-season bin rates"],
                "not_recoverable": ["the spread of probabilities inside a bin",
                                    "per-game log loss and Brier",
                                    "game identity"],
                "note": ("the bucket edges here are the reliability table's own "
                         "0.1-wide edges with the thin tails merged, not "
                         "equal-count ones: every game in a rebuilt bin carries "
                         "that bin's mean, so equal-count cutting would mix one "
                         "season's bin with another season's. A training run "
                         "emits the per-game, equal-count version."),
            })
    return track, report


def _reliability_edges(per_season_rows):
    """The equal-width edges the reliability tables were built on."""
    edges = {0.0, 1.0}
    for row in per_season_rows:
        for b in row.get("reliability") or []:
            edges.add(round(float(b["bin_low"]), 6))
            edges.add(round(float(b["bin_high"]), 6))
    return sorted(edges)
