"""What the bundle says about its own measurement, for /api/model and meta.

Moved out of `api/app.py` (round 2, regression 29). Pure functions of a loaded
bundle: the holdout block with its standard errors, the calibration block
derived from metadata rather than asserted, and the limitation sentence that
goes with whichever calibrator is actually in the bundle.
"""
from __future__ import annotations

from ..bundle import TRACK_RECORD_FILES, TRACK_RECORD_KEYS
from .. import uncertainty

#: Keys an artifact may hide its headline numbers under. `_dig` looks at the
#: top level and one level down through these, because the shipped artifacts
#: are not consistent about it and a reader of the API should not have to be.
_ARTIFACT_CONTAINERS = ("summary", "overall", "totals", "headline", "realized",
                        "aggregate")


HOLDOUT_FIELDS = ("n", "log_loss", "brier", "ece", "auc", "accuracy",
                  "always_home")


def _dig(obj, names):
    """First value found under any of `names`, at the top level or one down."""
    if not isinstance(obj, dict):
        return None
    for n in names:
        if obj.get(n) is not None:
            return obj[n]
    for c in _ARTIFACT_CONTAINERS:
        inner = obj.get(c)
        if isinstance(inner, dict):
            for n in names:
                if inner.get(n) is not None:
                    return inner[n]
    return None


#: Where a segmented artifact keeps its headline numbers. The track record ships
#: `segments: [{name, overall, by_tier, biggest_misses, ...}]` with one entry per
#: evaluated block, so the numbers a reader wants are two levels down rather than
#: at the root. Holdout is preferred because it is the block no decision was
#: taken on, which is the only one whose figures mean what they claim.
_SEGMENT_PREFERENCE = ("holdout", "validation")


def _preferred_segment(payload):
    """The segment whose numbers should headline, or None if there are none."""
    if not isinstance(payload, dict):
        return None
    segments = payload.get("segments")
    if not isinstance(segments, list):
        return None
    usable = [s for s in segments if isinstance(s, dict)]
    if not usable:
        return None
    for name in _SEGMENT_PREFERENCE:
        for s in usable:
            if str(s.get("name", "")).lower() == name:
                return s
    return usable[0]


def _holdout_uncertainty(b, segment="holdout"):
    """Standard errors and the accuracy interval for one segment, from `b`.

    Reads the backtest artifact for the Wilson bounds it already stores, so the
    project states accuracy's uncertainty from one place. A bundle carrying no
    track record simply gets the computed Wilson interval, and one carrying
    neither per-game standard errors nor per-season rows gets
    `method: "none"`, which is the honest answer and is what the four bundles
    predating any of this would produce.
    """
    overall = None
    try:
        _, payload = b.find_extra(TRACK_RECORD_FILES, TRACK_RECORD_KEYS)
        seg = _preferred_segment(payload)
        if isinstance(seg, dict) and isinstance(seg.get("overall"), dict):
            overall = seg["overall"]
    # NAMED exception types, not a blanket except. A hand-edited artifact is
    # not fatal here and must not be. A NameError is a different thing
    # entirely, and a blanket except turned one into a silent fallback: this
    # function lost its three helpers to a refactor, every call raised, and the
    # only visible effect was that `accuracy_interval.source` quietly stopped
    # saying "track_record.json" and started saying "computed from". Nothing
    # failed. That is what a bare except buys.
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        overall = None
    return uncertainty.holdout_uncertainty(b.metrics, segment_overall=overall,
                                           segment_key=segment)


def _calibration_block(b):
    """What the SHIPPED Platt calibrator was fitted on, as the bundle records it.

    Three served strings used to describe it as `platt_prior_season`. That is
    what every EVALUATED fold does (`nba/train/train.py`: fit on seasons up to
    s-2, calibrate on s-1, score s), and it is not what the shipped artifact
    does: the final fit calibrates on the latest season present, which for the
    current bundle is 2025 at a state_as_of of 2025-12-07, about seven weeks of
    play rather than a complete season. So the method name is now derived from
    the metadata instead of asserted, and `n_games` is reported, including as
    null for the bundles written before `calibration_n` existed, because "we do
    not know" is the true answer there and a number would be invented.
    """
    meta = b.meta or {}
    season = meta.get("calibration_season")
    n_games = meta.get("calibration_n")
    complete = meta.get("calibration_is_complete_season")
    window = meta.get("calibration_window") or {}
    if b.platt is None:
        method = "none"
    elif complete is True:
        method = "platt_prior_season"
    elif complete is False:
        method = "platt_latest_season"
    else:
        method = "platt"
    block = {
        "method": method,
        "season": season,
        "n_games": n_games if isinstance(n_games, (int, float)) else None,
        "from_date": window.get("from_date"),
        "to_date": window.get("to_date"),
        "is_complete_season": complete if isinstance(complete, bool) else None,
        "note": None,
    }
    if b.platt is None:
        block["note"] = ("No calibrator is bundled, so the probability is the "
                         "raw model output.")
    elif block["n_games"] is None:
        block["note"] = (
            "This bundle records which season the calibrator was fitted on ("
            + str(season) + ") but not how many games of it, so the size of "
            "that fit is unknown. Every fold in the published figures "
            "calibrated on a complete prior season.")
    else:
        block["note"] = (
            "The calibrator shipped here was fitted on "
            + "{:,}".format(int(block["n_games"])) + " games from season "
            + str(season) + ". Every fold in the published figures calibrated "
            "on a complete prior season of about 1,230 games, so those figures "
            "describe that construction.")
    return block


def _calibration_limitation(cal):
    """One plain sentence for `limitations` about the shipped calibrator."""
    if cal["method"] == "none":
        return ("No calibrator is bundled, so this probability is the raw "
                "model output and nothing has adjusted it.")
    if cal["is_complete_season"] is True:
        return None
    size = ("an unrecorded number of games"
            if cal["n_games"] is None
            else "{:,} games".format(int(cal["n_games"])))
    return ("The final probability adjustment was fitted on " + size
            + " from season " + str(cal["season"]) + ", which is the most "
            "recent season in this dataset rather than a complete one. The "
            "calibration gap reported above was measured with complete-season "
            "adjustments, so it describes the method and not this exact "
            "adjustment.")
