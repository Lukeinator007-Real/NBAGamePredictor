"""The realized track record: a BACKTEST, not a live log.

Read this first, because the distinction is the whole point of the artifact.

The data snapshot this project ships ends 2025-12-07. There is no future game
in it and no outcome arriving later, so a "track record" here cannot mean
logging a prediction tonight and joining the result tomorrow. Everything in
this module is computed over games the model never trained on, under the
walk-forward protocol in `nba/train/train.py`: for test season s the model is
fitted on seasons up to s-2, the Platt calibrator is fitted on s-1 only, and
season s is scored once. Those are genuine out-of-sample predictions, which is
why they are worth showing. They are not a live record, and the artifact says
so in its own `record_kind`, `is_live_record` and `disclosure` fields so that
nobody downstream can mistake one for the other.

What the artifact holds, per segment (holdout, and validation when it is
supplied):

* pooled accuracy, log loss, Brier, Brier skill, AUC, ECE, Spiegelhalter z,
  each beside that segment's own always-home base rate
* the same per season, and over trailing windows of the most recent N games
* a calibration table on equal-count buckets with Wilson intervals
* realized accuracy by confidence tier, the counts summing to the pooled total
* the biggest misses: the highest-confidence wrong calls, with teams and dates
* the row-level record itself, columnar, when it fits the shipped row cap

`build_track_record` takes per-game arrays and nothing else, so it is testable
on synthetic games with no data files present.
"""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np

from ..train.evaluate import accuracy, auc, brier, log_loss
from . import binning
from .tiers import tier_breakdown
from .wilson import Z95, calibration_bias, wilson_interval

#: Artifact file name, written next to metrics.json in the build directory.
FILENAME = "track_record.json"

#: Schema version. Bump on any change that is not purely additive.
SCHEMA_VERSION = 1

#: Row-level games are shipped only up to this many per segment. The holdout
#: (4,913 games) fits; the eight validation seasons (9,519) do not, and ship as
#: aggregates. Columnar rows at this cap cost roughly 250 KB of JSON.
MAX_ROWS_PER_SEGMENT = 6000

#: Trailing windows, in games, most recent first by date.
TRAILING_WINDOWS = (250, 500, 1000, 2000)

#: How many biggest misses to list.
N_BIGGEST_MISSES = 25

#: Column order of the columnar row-level record. Consumers must index by this
#: list rather than by position: it is the contract, and positions may change.
#: Team ids are deliberately not here. The code identifies the team, is what
#: the interface's own picker uses, and falls back to "id<team_id>" for a
#: franchise the current serving state does not know, so no identity is lost
#: and the file is a third smaller.
GAME_COLUMNS = ("game_id", "date", "season", "home_code", "away_code",
                "p_home", "home_won")

DISCLOSURE = (
    "This is a backtest, not a live record. Every probability here was produced "
    "by a model fitted only on seasons before the one being scored, under the "
    "walk-forward protocol, and then compared with the result that actually "
    "happened. The data snapshot ends 2025-12-07, so no prediction in this file "
    "was logged before tipoff and no outcome arrived after it. Read it as "
    "evidence about how the recipe behaves on unseen seasons, not as a record "
    "of calls made in public."
)


def _num(value, digits=4):
    """A JSON-safe number: rounded, or None when it is not finite.

    Nothing in this artifact may be a bare NaN or Infinity token. Those are not
    JSON, no browser parses them, and the whole point of shipping a record is
    that it can be read. A degenerate segment (one class only, so AUC is
    undefined) therefore reports null for that metric and keeps the rest.
    """
    if value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(v):
        return None
    return round(v, digits)


def spiegelhalter_z(y, p) -> float:
    """Spiegelhalter's calibration z. Asymptotically standard normal under
    perfect calibration, and needs no bins at all.

    z = sum((y-p)(1-2p)) / sqrt(sum((1-2p)^2 p(1-p)))
    """
    y = np.asarray(y, dtype=float)
    p = np.asarray(p, dtype=float)
    num = float(np.sum((y - p) * (1.0 - 2.0 * p)))
    den = float(np.sum((1.0 - 2.0 * p) ** 2 * p * (1.0 - p)))
    if den <= 0:
        return float("nan")
    return num / np.sqrt(den)


def _core_metrics(y, p, z=Z95) -> dict:
    """Pooled metrics for a set of games, each beside its own base rate."""
    y = np.asarray(y, dtype=int)
    p = np.asarray(p, dtype=float)
    n = int(y.size)
    base = float(y.mean())
    acc = accuracy(y, p)
    k_correct = int(round(acc * n))
    lo, hi = wilson_interval(k_correct, n, z)
    bs = brier(y, p)
    bs_base = brier(y, np.full_like(p, base))
    return {
        "n": n,
        "accuracy": _num(acc),
        "accuracy_wilson_lo": _num(lo),
        "accuracy_wilson_hi": _num(hi),
        "correct": k_correct,
        "log_loss": _num(log_loss(y, p)),
        "brier": _num(bs),
        "brier_skill": _num(1.0 - bs / bs_base) if bs_base > 0 else None,
        "auc": _num(auc(y, p)),
        "always_home": _num(base),
        "always_home_accuracy": _num(max(base, 1.0 - base)),
        "spiegelhalter_z": _num(spiegelhalter_z(y, p)),
    }


def calibration_block(y, p, n_bins=binning.DEFAULT_N_BINS,
                      min_n=binning.DEFAULT_MIN_BIN_N, z=Z95) -> dict:
    """Equal-count calibration table with Wilson intervals and a pooled ECE."""
    y = np.asarray(y, dtype=int)
    p = np.asarray(p, dtype=float)
    labels, edges = binning.bin_assignments(p, n_bins=n_bins, min_n=min_n)
    rows, ece = [], 0.0
    n = int(y.size)
    for b in range(int(labels.max()) + 1):
        m = labels == b
        cnt = int(m.sum())
        pm = float(p[m].mean())
        k = int(y[m].sum())
        om = k / cnt
        lo, hi = wilson_interval(k, cnt, z)
        bias, se, bz = calibration_bias(om, pm, cnt)
        rows.append({
            "index": b,
            "edge_low": round(float(edges[b]), 4),
            "edge_high": round(float(edges[b + 1]), 4),
            "p_low": round(float(p[m].min()), 4),
            "p_high": round(float(p[m].max()), 4),
            "n": cnt,
            "predicted_mean": round(pm, 4),
            "observed_rate": round(om, 4),
            "observed_k": k,
            "wilson_lo": round(lo, 4),
            "wilson_hi": round(hi, 4),
            "bias": round(bias, 4),
            "bias_se": None if se is None else round(se, 4),
            "bias_z": None if bz is None else round(bz, 4),
        })
        ece += cnt / n * abs(pm - om)
    return {
        "strategy": "equal_count",
        "requested_bins": int(n_bins),
        "min_bin_n": int(min_n),
        "bins": rows,
        "ece": round(float(ece), 4),
        "spiegelhalter_z": round(spiegelhalter_z(y, p), 4),
        "note": ("Equal-count buckets, not the equal-width bins in metrics.json. "
                 "Equal width leaves 5 games in the lowest bin, whose interval is "
                 "43 points wide and reads as catastrophic miscalibration."),
    }


def _trailing(y, p, date, windows=TRAILING_WINDOWS) -> list:
    """Metrics over the most recent N games by date, for each N in `windows`.

    Dates are ISO strings, which sort chronologically as text, so the order is
    a plain lexicographic argsort with ties left in their original (game id)
    order.
    """
    date = [str(v) for v in date]
    order = sorted(range(len(date)), key=lambda i: date[i])
    y = np.asarray(y, int)[order]
    p = np.asarray(p, float)[order]
    d = [date[i] for i in order]
    out = []
    for w in windows:
        if w > y.size:
            continue
        yy, pp, dd = y[-w:], p[-w:], d[-w:]
        row = {"window_games": int(w),
               "first_date": dd[0], "last_date": dd[-1]}
        row.update(_core_metrics(yy, pp))
        # ECE over a short window needs coarser bins than a full segment.
        n_bins = max(2, min(10, int(w // 100)))
        row["ece"] = calibration_block(
            yy, pp, n_bins=n_bins, min_n=max(25, int(w // (2 * n_bins))))["ece"]
        out.append(row)
    return out


def _per_season(y, p, season) -> list:
    out = []
    season = np.asarray(season)
    for s in sorted({int(v) for v in season}):
        m = season.astype(int) == s
        row = {"season": int(s)}
        row.update(_core_metrics(np.asarray(y, int)[m], np.asarray(p, float)[m]))
        out.append(row)
    return out


def _misses(seg, n_listed=N_BIGGEST_MISSES) -> dict:
    """The highest-confidence wrong calls, with the teams and the date.

    A track record that lists only its aggregates is flattering by omission.
    These rows are the ones a reader should check it against.
    """
    y = np.asarray(seg["y"], int)
    p = np.asarray(seg["p"], float)
    p_fav = np.maximum(p, 1.0 - p)
    wrong = (p > 0.5).astype(int) != y
    if not wrong.any():
        return {"available": True, "criterion": _MISS_CRITERION,
                "n_wrong": 0, "n_listed": 0, "items": [], "reason": None}
    idx = np.flatnonzero(wrong)
    idx = idx[np.argsort(-p_fav[idx], kind="mergesort")][:n_listed]
    eps = 1e-12
    items = []
    for i in idx:
        i = int(i)
        fav_home = bool(p[i] > 0.5)
        items.append({
            "game_id": str(seg["game_id"][i]),
            "date": str(seg["date"][i]),
            "season": int(seg["season"][i]),
            "home": _side(seg, i, "home"),
            "away": _side(seg, i, "away"),
            "p_home": round(float(p[i]), 4),
            "p_favoured": round(float(p_fav[i]), 4),
            "favoured_side": "home" if fav_home else "away",
            "favoured_team": (_side(seg, i, "home") if fav_home
                              else _side(seg, i, "away"))["name"],
            "home_won": int(y[i]),
            "winning_side": "home" if y[i] == 1 else "away",
            "log_loss": round(float(-(y[i] * np.log(max(p[i], eps))
                                      + (1 - y[i]) * np.log(max(1 - p[i], eps)))), 4),
        })
    return {"available": True, "criterion": _MISS_CRITERION,
            "n_wrong": int(wrong.sum()), "n_listed": len(items),
            "items": items, "reason": None}


_MISS_CRITERION = ("wrong calls ranked by the favoured side's probability, "
                   "highest first")


def _side(seg, i, which) -> dict:
    tid = int(seg[f"{which}_team_id"][i])
    return {"team_id": tid,
            "code": str(seg[f"{which}_code"][i]),
            "name": str(seg[f"{which}_name"][i])}


def _games_block(seg, max_rows=MAX_ROWS_PER_SEGMENT) -> dict:
    n = int(np.asarray(seg["y"]).size)
    block = {"included": False, "n": n, "columns": list(GAME_COLUMNS),
             "rows": [], "reason": None}
    if n > max_rows:
        block["reason"] = (
            f"{n} rows is over the {max_rows} row cap for a shipped artifact; "
            "the per-season, trailing-window, tier and calibration aggregates "
            "in this segment cover the same games.")
        return block
    y = np.asarray(seg["y"], int)
    p = np.asarray(seg["p"], float)
    rows = []
    for i in range(n):
        rows.append([
            str(seg["game_id"][i]),
            str(seg["date"][i]),
            int(seg["season"][i]),
            str(seg["home_code"][i]),
            str(seg["away_code"][i]),
            round(float(p[i]), 4),
            int(y[i]),
        ])
    block["included"] = True
    block["rows"] = rows
    return block


def segment_record(seg, max_rows=MAX_ROWS_PER_SEGMENT,
                   windows=TRAILING_WINDOWS) -> dict:
    """One segment of the track record, from per-game arrays.

    `seg` is a mapping with equal-length sequences under the keys
    ``y``, ``p``, ``season``, ``game_id``, ``date``, ``home_team_id``,
    ``away_team_id``, ``home_code``, ``away_code``, ``home_name``,
    ``away_name``, plus a ``name`` string. `align_segment` in
    `nba.evaluate.backtest` builds exactly that from the training frame.
    """
    y = np.asarray(seg["y"], int)
    p = np.asarray(seg["p"], float)
    date = [str(v) for v in seg["date"]]
    season = np.asarray(seg["season"]).astype(int)
    if not (y.size == p.size == len(date) == season.size) or y.size == 0:
        raise ValueError("segment arrays must be non-empty and equal length")
    return {
        "name": str(seg["name"]),
        "source": "per_game",
        "seasons": sorted({int(s) for s in season}),
        "n": int(y.size),
        "date_range": {"first": min(date), "last": max(date)},
        "overall": _core_metrics(y, p),
        "per_season": _per_season(y, p, season),
        "trailing_windows": _trailing(y, p, date, windows),
        "calibration": calibration_block(y, p),
        "by_tier": dict(tier_breakdown(y, p), available=True, reason=None),
        "biggest_misses": _misses(seg),
        "games": _games_block(seg, max_rows),
    }


def aggregate_only_segment(name, pooled, per_season) -> dict:
    """A segment built from the aggregates in `metrics.json` alone.

    Used when the per-game predictions are not available, which is the case for
    any build made before this module existed. Every section of the per-game
    shape is present, and the three that need per-game values say plainly that
    they are unavailable and why, rather than coming back as null or being
    silently estimated from bin midpoints.
    """
    seasons = [int(r["label"]) for r in per_season if str(r.get("label", "")).isdigit()]
    overall = {
        "n": int(pooled["n"]),
        "accuracy": _num(pooled.get("accuracy")),
        "accuracy_wilson_lo": None,
        "accuracy_wilson_hi": None,
        "correct": None,
        "log_loss": _num(pooled.get("log_loss")),
        "brier": _num(pooled.get("brier")),
        "brier_skill": _num(pooled.get("brier_skill")),
        "auc": _num(pooled.get("auc")),
        "always_home": _num(pooled.get("always_home")),
        "always_home_accuracy": (None if _num(pooled.get("always_home")) is None
                                 else _num(max(float(pooled["always_home"]),
                                               1.0 - float(pooled["always_home"])))),
        "spiegelhalter_z": None,
    }
    if pooled.get("accuracy") is not None:
        k = int(round(float(pooled["accuracy"]) * int(pooled["n"])))
        lo, hi = wilson_interval(k, int(pooled["n"]))
        overall.update({"correct": k, "accuracy_wilson_lo": round(lo, 4),
                        "accuracy_wilson_hi": round(hi, 4)})
    rows = []
    for r in per_season:
        if not str(r.get("label", "")).isdigit():
            continue
        row = {"season": int(r["label"]), "n": int(r["n"])}
        for key in ("accuracy", "log_loss", "brier", "brier_skill", "auc",
                    "always_home"):
            row[key] = _num(r.get(key))
        rows.append(row)
    unavailable = (
        "this segment was rebuilt from the aggregates in metrics.json, which "
        "hold no per-game probability, outcome, team or date; run "
        "`python -m nba.train.run_training` to emit the per-game record")
    return {
        "name": str(name),
        "source": "reliability_tables",
        "seasons": sorted(seasons),
        "n": int(pooled["n"]),
        "date_range": {"first": None, "last": None},
        "overall": overall,
        "per_season": rows,
        "trailing_windows": [],
        "calibration": {
            "strategy": "equal_width_from_metrics",
            "requested_bins": len(pooled.get("reliability") or []),
            "min_bin_n": None,
            "bins": _bins_from_reliability(pooled.get("reliability") or []),
            "ece": _num(pooled.get("ece")),
            "spiegelhalter_z": None,
            "note": ("copied from the equal-width reliability table in "
                     "metrics.json; the thin end bins are kept as they are "
                     "rather than merged, because merging needs the per-game "
                     "probabilities"),
        },
        "by_tier": {"available": False, "basis": "favoured_side_probability",
                    "bands": [], "tiers": [], "totals": None,
                    "reason": ("the tier bands cut the favoured side's "
                               "probability at 0.55, 0.60 and 0.68, which the "
                               "0.1-wide reliability bins cannot partition; " +
                               unavailable)},
        "biggest_misses": {"available": False, "criterion": _MISS_CRITERION,
                           "n_wrong": None, "n_listed": 0, "items": [],
                           "reason": unavailable},
        "games": {"included": False, "n": int(pooled["n"]),
                  "columns": list(GAME_COLUMNS), "rows": [],
                  "reason": unavailable},
    }


def _bins_from_reliability(rel) -> list:
    rows = []
    for i, b in enumerate(rel):
        n = int(b["n"])
        pm = float(b["predicted_mean"])
        om = float(b["observed_rate"])
        k = int(round(om * n))
        lo, hi = wilson_interval(k, n)
        bias, se, bz = calibration_bias(om, pm, n)
        rows.append({
            "index": i,
            "edge_low": float(b["bin_low"]),
            "edge_high": float(b["bin_high"]),
            "p_low": None,
            "p_high": None,
            "n": n,
            "predicted_mean": round(pm, 4),
            "observed_rate": round(om, 4),
            "observed_k": k,
            "wilson_lo": round(lo, 4),
            "wilson_hi": round(hi, 4),
            "bias": round(bias, 4),
            "bias_se": None if se is None else round(se, 4),
            "bias_z": None if bz is None else round(bz, 4),
        })
    return rows


def build_track_record(segments, build_id, protocol=None, data_snapshot_end=None,
                       max_rows=MAX_ROWS_PER_SEGMENT) -> dict:
    """The whole artifact. `segments` is a list of per-game segment mappings,
    of already-built segment records (from `aggregate_only_segment`), or a mix.
    """
    built = []
    for seg in segments:
        built.append(seg if "overall" in seg else segment_record(seg, max_rows))
    return {
        "schema_version": SCHEMA_VERSION,
        "artifact": "track_record",
        "build_id": str(build_id),
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "record_kind": "backtest",
        "is_live_record": False,
        "disclosure": DISCLOSURE,
        "data_snapshot_end": data_snapshot_end,
        "protocol": protocol or {},
        "segments": built,
    }
