"""How uncertain the published headline figures are, for the serving path.

The project could measure beautifully and published almost none of it with
uncertainty attached: `metrics.json` carried six keys, no headline metric
carried a standard error, and the honesty panel printed four decimals of each
against per-game standard errors near 0.005, so three of the four digits were
noise rendered in the most confident typeface in the product.

This module is the read side of that fix. It answers two questions from an
already-built bundle and nothing else:

  1. How wide is the interval on each headline figure (`holdout_uncertainty`)?
  2. How much did that figure move from one holdout season to the next
     (`per_season_spread`)?

TWO METHODS, NAMED RATHER THAN BLENDED
--------------------------------------
A build written by `nba.train.evaluate.evaluate` carries per-game standard
errors and `se_method: "per_game"`. Those are the sampling errors of these
games, and they are what this returns when they are there.

The four bundles already on disk were written before those keys existed, and
retraining to acquire them is not an option: it would reopen the holdout. For
those, the standard error of the mean of the per-season rows is returned
instead, labelled `between_season`, with the number of seasons it rests on. It
is a real measurement over the artifact's own numbers rather than a
reconstruction, and it is the LARGER and more conservative of the two, because
games inside a season are not exchangeable with games in another one. It is
also the error that matters to someone reading one upcoming season's
predictions. What it is never allowed to do is appear as if it were the
per-game figure, which is why `method` travels with the numbers and the UI
prints it.

ACCURACY IS A SPECIAL CASE, DELIBERATELY
----------------------------------------
Accuracy is a proportion, so it gets a Wilson interval rather than a symmetric
one, for the reasons in `nba/evaluate/wilson.py`. The backtest artifact already
stores those bounds (`accuracy_wilson_lo`, `accuracy_wilson_hi`), so they are
PREFERRED here and only computed when a bundle carries no track record. The
project states accuracy's uncertainty one way, from one place, and says which.

Nothing here reads a file or a model. It is arithmetic over two dicts, so
`Back-End/tests/test_uncertainty.py` checks all of it against values computed
by hand.
"""
from __future__ import annotations

import math

from ..evaluate.wilson import Z95, wilson_interval
from ..experiments.paired import se_of_mean

#: Nominal two-sided level of every interval this module reports.
LEVEL = 0.95

#: The headline figures that carry a standard error, and the metrics.json key
#: each per-game standard error is stored under.
SE_KEYS = {"log_loss": "log_loss_se", "brier": "brier_se",
           "auc": "auc_se", "accuracy": "accuracy_se"}

#: Metrics whose per-season spread is summarised. ECE leads because its spread
#: is the largest in the artifact: pooled 0.0120 against a season mean of
#: 0.0316, a ratio of 2.63.
SPREAD_KEYS = ("ece", "log_loss", "brier", "auc", "accuracy")

PER_GAME_NOTE = (
    "Each figure is followed by the standard error of that measurement over "
    "the games it was scored on. Digits beyond it are noise.")

BETWEEN_SEASON_NOTE = (
    "This build does not carry per-game standard errors, so the interval shown "
    "is the standard error of the mean of the holdout seasons. It is the wider "
    "of the two measures and it is the one that describes a new season rather "
    "than these particular games.")

NO_SE_NOTE = (
    "No standard error is published for this build, so the figures are shown "
    "at the precision the project can defend and no further.")


def _finite(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _rows(metrics, per_season_key):
    rows = (metrics or {}).get(per_season_key)
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def accuracy_interval(segment_overall, accuracy, n):
    """The 95 percent interval on accuracy, preferring the stored bounds.

    `segment_overall` is a `track_record.json` segment's `overall` block, or
    None. Returns None when neither a stored interval nor a computable one is
    available, which is the right answer for a bundle with neither.
    """
    if isinstance(segment_overall, dict):
        lo = _finite(segment_overall.get("accuracy_wilson_lo"))
        hi = _finite(segment_overall.get("accuracy_wilson_hi"))
        if lo is not None and hi is not None and lo <= hi:
            return {"lo": lo, "hi": hi, "level": LEVEL,
                    "method": "wilson",
                    "source": "track_record.json accuracy_wilson_lo/hi"}
    a, nn = _finite(accuracy), _finite(n)
    if a is None or nn is None or nn < 1 or not 0.0 <= a <= 1.0:
        return None
    lo, hi = wilson_interval(round(a * nn), int(nn), Z95)
    return {"lo": round(lo, 4), "hi": round(hi, 4), "level": LEVEL,
            "method": "wilson",
            "source": "computed from the holdout accuracy and game count"}


def holdout_uncertainty(metrics, segment_overall=None,
                        segment_key="holdout", per_season_key=None):
    """Standard errors for one segment's headline figures.

    `metrics` is a parsed `metrics.json`. `segment_overall` is the matching
    `track_record.json` segment's `overall` block when the bundle has one.
    Always returns a dict; `method` is "per_game", "between_season" or "none"
    and is the field a caller must read before using the numbers.
    """
    seg = (metrics or {}).get(segment_key) or {}
    if per_season_key is None:
        per_season_key = segment_key + "_per_season"

    out = {"level": LEVEL, "segment": segment_key, "n": seg.get("n"),
           "accuracy_interval": accuracy_interval(segment_overall,
                                                  seg.get("accuracy"),
                                                  seg.get("n"))}

    stored = {m: _finite(seg.get(k)) for m, k in SE_KEYS.items()}
    if any(v is not None for v in stored.values()):
        out.update({"method": "per_game", "note": PER_GAME_NOTE,
                    "n_seasons": None,
                    "standard_errors": {m: v for m, v in stored.items()
                                        if v is not None}})
        return out

    rows = _rows(metrics, per_season_key)
    ses = {}
    for metric in SE_KEYS:
        vals = [_finite(r.get(metric)) for r in rows]
        vals = [v for v in vals if v is not None]
        if len(vals) >= 2:
            ses[metric] = round(se_of_mean(vals), 6)
    if ses:
        out.update({"method": "between_season", "note": BETWEEN_SEASON_NOTE,
                    "n_seasons": len(rows), "standard_errors": ses})
        return out

    out.update({"method": "none", "note": NO_SE_NOTE, "n_seasons": None,
                "standard_errors": {}})
    return out


def per_season_spread(metrics, segment_key="holdout", per_season_key=None,
                      keys=SPREAD_KEYS, compact=False):
    """One segment's per-season rows, plus the spread of each headline figure.

    The pooled figure and the per-season range are both reported, and which is
    which is named in the payload rather than left to the reader: a pooled ECE
    of 0.0120 beside a season range of 0.0201 to 0.0494 is the single largest
    unreported fact in the artifact, and the two numbers answer different
    questions. Returns None when the bundle carries no per-season block, so a
    caller can omit the field rather than publish an empty one.

    `compact=True` drops the per-season rows and keeps the summary, which is
    the form the prediction payload carries: the panel renders the range and
    the pooled figure, and the rows would add about a kilobyte to a response
    that is already the largest thing the API sends. The full version is on
    GET /api/model, which is fetched once.
    """
    if per_season_key is None:
        per_season_key = segment_key + "_per_season"
    rows = _rows(metrics, per_season_key)
    if not rows:
        return None
    seg = (metrics or {}).get(segment_key) or {}

    seasons = []
    for r in rows:
        row = {"season": str(r.get("label")) if r.get("label") is not None else None,
               "n": r.get("n")}
        for k in keys:
            row[k] = _finite(r.get(k))
        seasons.append(row)

    spread = {}
    for k in keys:
        vals = [s[k] for s in seasons if s[k] is not None]
        if not vals:
            continue
        spread[k] = {
            "min": round(min(vals), 6),
            "max": round(max(vals), 6),
            "season_mean": round(sum(vals) / len(vals), 6),
            "pooled": _finite(seg.get(k)),
            "n_seasons": len(vals),
        }

    out = {"n_seasons": len(seasons), "spread": spread,
           "note": ("`pooled` is the figure measured over all the games at "
                    "once; `min`, `max` and `season_mean` describe the same "
                    "figure recomputed one season at a time, which is the "
                    "spread a reader of a single season faces")}
    if not compact:
        out["seasons"] = seasons
    return out
