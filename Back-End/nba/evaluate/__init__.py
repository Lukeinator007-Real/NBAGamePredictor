"""Backtest reporting: the realized track record and bucket coverage.

Two artifacts, written into the build directory beside `metrics.json` by
`nba/train/run_training.py`:

* ``track_record.json``          per-game backtest record plus every aggregate a
                                 reader needs to check it: accuracy, log loss,
                                 Brier and calibration per season and over
                                 trailing windows, realized accuracy by
                                 confidence tier, and the highest-confidence
                                 wrong calls with their teams and dates.
* ``probability_intervals.json`` equal-count buckets with Wilson intervals, the
                                 per-bucket calibration bias test, widening by
                                 between-season dispersion, the MEASURED
                                 coverage of the construction, and the verdict
                                 on whether anything may be drawn at all.

Both are optional for every consumer. A build that predates them is a build
without them, and `artifacts.read_json` returns None rather than raising.

The one thing to carry away: these are BACKTEST records. The data snapshot ends
2025-12-07, so no prediction in either file was logged before a tipoff and no
outcome arrived afterwards. They measure a recipe on seasons it never trained
on, which is worth something, and they are not a live record of calls made in
public. Both artifacts carry ``record_kind: "backtest"`` and
``is_live_record: false`` so that nothing downstream has to infer it.

Nothing in this package reads a data file. Every function takes arrays or
dicts, which is why the tests run on a checkout with no data at all.
"""
from __future__ import annotations

from .artifacts import (INTERVALS_FILENAME, TRACK_RECORD_FILENAME, from_metrics,
                        read_for_build, read_json, write_json)
from .backtest import (AlignmentError, align_segment, pseudo_sample_from_per_season,
                       team_identity, walk_forward_index)
from .binning import bin_assignments, place
from .intervals import (build_interval_report, bucket_table, coverage_of,
                        leave_one_season_out, verdict)
from .tiers import PICK_STRENGTH_BANDS, tier_breakdown, tier_of
from .track_record import (build_track_record, calibration_block,
                           segment_record, spiegelhalter_z)
from .wilson import Z95, calibration_bias, wilson_interval

__all__ = [
    "AlignmentError", "INTERVALS_FILENAME", "PICK_STRENGTH_BANDS",
    "TRACK_RECORD_FILENAME", "Z95", "align_segment", "bin_assignments",
    "bucket_table", "build_interval_report", "build_track_record",
    "calibration_bias", "calibration_block", "coverage_of", "from_metrics",
    "leave_one_season_out", "place", "pseudo_sample_from_per_season",
    "read_for_build", "read_json", "segment_record", "spiegelhalter_z",
    "team_identity", "tier_breakdown", "tier_of", "verdict",
    "walk_forward_index", "wilson_interval", "write_json",
]
