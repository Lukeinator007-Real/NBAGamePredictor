"""The per-build feature report, and the gate that reads it.

WHY THIS EXISTS. Six of the nine shipped features are IMPUTE_PRIOR, so a
non-finite measured value silently becomes the declared prior. Measured on the
30,371 rows the shipped model is fitted and calibrated on, the pre-impute rates
are 1.4455 percent for D_talent, D_pm, D_avail and D_hhi and 4.0894 percent for
D_std_net, and the post-build NaN share is exactly 0.0 for all nine, because the
imputation happens before the matrix exists. Nothing recorded those rates and
nothing compared them to anything, so a refresh that degraded the player join
and took them to 60 percent would have produced a model that trained and served
and looked no different. docs/ARCHITECTURE_PLAN.md:247 asked for this gate.

WHAT IT DOES. `build_feature_report` turns a `MatrixBuild` into a JSON payload:
per feature the imputation rate, the post-build NaN share, the distinct-value
count and the observed min and max, plus the row and drop accounting. `gate`
reads that payload and answers with two lists:

  HARD findings  an obviously-broken build. The caller is expected to stop.
  SOFT findings  movement against the previous build that a human should look
                 at. The caller is expected to print them and continue.

The thresholds below are measured, not guessed, and each one says what it was
measured against.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .spec import ALLOW_NAN, FeatureSpec

#: The filename inside a build directory.
REPORT_FILENAME = "feature_report.json"

#: Schema tag, so a future reader can tell which shape it is holding.
REPORT_SCHEMA = "feature_report/1"

# ---------------------------------------------------------------------------
# Hard gate thresholds: a build past one of these is broken, not drifting.
# ---------------------------------------------------------------------------

#: Imputation rate per feature at which the build is called broken.
#:
#: Measured: inside the fitted window the highest rate is 0.0409 (D_std_net),
#: and the only slice where any feature reaches a quarter is one that includes
#: seasons before 1996, where no player data exists at all (0.2620 over all
#: 49,524 rows from 1985). The fitted window starts in 2000, so there is no
#: legitimate route to a quarter of its rows being imputed, and the degraded
#: player join the review describes lands at 0.60. 0.25 sits in the empty
#: space between 0.0409 and 0.60.
HARD_IMPUTATION_RATE = 0.25

#: Share of rows the builder refused at which the build is called broken.
#: Measured 0 dropped rows today, on every slice, so a hard gate at 1 percent
#: is two orders of magnitude above the observed value and still well below a
#: structural failure of the join.
HARD_DROP_SHARE = 0.01

#: Distinct non-NaN values a feature must take. A constant column carries no
#: information and a fitted coefficient on it is noise.
HARD_MIN_DISTINCT = 2

#: A feature whose null policy is not ALLOW_NAN must not be NaN in the matrix
#: at all: REQUIRED raises and IMPUTE_PRIOR substitutes, so any NaN means the
#: policy was not applied. Exact, not a tolerance.
HARD_MAX_NAN_SHARE = 0.0

# ---------------------------------------------------------------------------
# Soft gate thresholds: movement against the previous build.
# ---------------------------------------------------------------------------

#: Absolute movement in a feature's imputation rate, against the previous
#: build, that is worth a human looking at. One percentage point: the shipped
#: rates are 0.0145 and 0.0409 and a refresh that adds one season to 25 moves
#: them by far less than that, so a full point is drift that has a cause.
SOFT_IMPUTATION_MOVEMENT = 0.01

#: Movement of an observed bound, as a share of the PREVIOUS observed span.
#: A quarter of the span is far more than a season of new games can add to a
#: differential that already covers 25 seasons.
SOFT_RANGE_MOVEMENT_SHARE = 0.25

#: Any dropped row at all is news, because the measured count is 0.
SOFT_DROP_ROWS = 0


@dataclass(frozen=True)
class GateResult:
    """The verdict on one report."""

    hard: tuple = ()
    soft: tuple = ()
    compared_to: str = None

    @property
    def ok(self) -> bool:
        return not self.hard

    def summary(self) -> str:
        if self.hard:
            return f"BROKEN: {len(self.hard)} hard finding(s)"
        if self.soft:
            return f"pass, with {len(self.soft)} movement finding(s)"
        return "pass"


def build_feature_report(mb, spec: FeatureSpec, build_id: str = None,
                         rows_basis: str = None) -> dict:
    """The JSON payload for one design matrix build.

    `mb` is a `nba.features.assemble.MatrixBuild`. `rows_basis` is a sentence
    saying which rows were measured, because every rate and range below is
    meaningless without it.
    """
    rates = mb.imputation_rate()
    nans = mb.nan_share()
    ranges = mb.observed_range()
    distinct = mb.n_distinct()
    policies = {f.name: f.null_policy for f in spec.features}
    priors = {f.name: f.prior for f in spec.features}

    features = {}
    for name in mb.names:
        features[name] = {
            "null_policy": policies.get(name),
            "prior": priors.get(name),
            "imputation_rate": round(float(rates[name]), 6),
            "imputed_rows": int(round(rates[name] * mb.n_kept)),
            "nan_share": round(float(nans[name]), 6),
            "n_distinct": int(distinct[name]),
            "observed_min": ranges[name]["min"],
            "observed_max": ranges[name]["max"],
        }

    return {
        "schema": REPORT_SCHEMA,
        "build_id": build_id,
        "rows_basis": rows_basis,
        "n_rows_in": mb.n_rows,
        "n_rows_kept": mb.n_kept,
        "n_rows_dropped": mb.n_dropped,
        "drop_share": round(mb.n_dropped / mb.n_rows, 6) if mb.n_rows else 0.0,
        "drop_reasons": mb.drop_reasons(),
        "names": list(mb.names),
        "features": features,
    }


def observed_ranges(report: dict) -> dict:
    """``{name: {"min", "max"}}`` out of a report, for spec.support_range."""
    return {name: {"min": f.get("observed_min"), "max": f.get("observed_max")}
            for name, f in (report.get("features") or {}).items()}


def imputation_rates(report: dict) -> dict:
    """``{name: rate}`` out of a report."""
    return {name: f.get("imputation_rate")
            for name, f in (report.get("features") or {}).items()}


def _hard_findings(report: dict) -> list:
    out = []
    drop_share = float(report.get("drop_share") or 0.0)
    if drop_share > HARD_DROP_SHARE:
        out.append(
            f"the builder refused {report.get('n_rows_dropped')} of "
            f"{report.get('n_rows_in')} rows ({drop_share:.4f}), above the "
            f"hard limit {HARD_DROP_SHARE}; reasons "
            f"{report.get('drop_reasons')}")
    for name, f in (report.get("features") or {}).items():
        rate = float(f.get("imputation_rate") or 0.0)
        if rate > HARD_IMPUTATION_RATE:
            out.append(
                f"{name}: imputation rate {rate:.4f} is above the hard limit "
                f"{HARD_IMPUTATION_RATE}; this feature is mostly the prior "
                f"{f.get('prior')!r} rather than a measurement")
        if int(f.get("n_distinct") or 0) < HARD_MIN_DISTINCT:
            out.append(
                f"{name}: only {f.get('n_distinct')} distinct value(s) in the "
                f"matrix, so the column is constant and any fitted "
                f"coefficient on it is noise")
        nan = float(f.get("nan_share") or 0.0)
        if f.get("null_policy") != ALLOW_NAN and nan > HARD_MAX_NAN_SHARE:
            out.append(
                f"{name}: NaN share {nan:.6f} under null policy "
                f"{f.get('null_policy')!r}, which must leave no NaN in the "
                f"matrix at all, so the policy was not applied")
    return out


def _soft_findings(report: dict, previous: dict) -> list:
    out = []
    if int(report.get("n_rows_dropped") or 0) > SOFT_DROP_ROWS:
        out.append(
            f"{report.get('n_rows_dropped')} row(s) were refused by the "
            f"builder; the measured count on the shipped data is 0, so this "
            f"has a cause. Reasons: {report.get('drop_reasons')}")
    if not previous:
        return out

    prev_f = previous.get("features") or {}
    for name, f in (report.get("features") or {}).items():
        p = prev_f.get(name)
        if not p:
            out.append(f"{name}: no entry in the previous build's report, so "
                       f"nothing to compare against")
            continue
        now = float(f.get("imputation_rate") or 0.0)
        was = float(p.get("imputation_rate") or 0.0)
        if abs(now - was) > SOFT_IMPUTATION_MOVEMENT:
            out.append(
                f"{name}: imputation rate moved {was:.4f} -> {now:.4f}, more "
                f"than {SOFT_IMPUTATION_MOVEMENT} against build "
                f"{previous.get('build_id')}")
        span = None
        if p.get("observed_min") is not None and p.get("observed_max") is not None:
            span = float(p["observed_max"]) - float(p["observed_min"])
        if span and span > 0:
            for bound in ("observed_min", "observed_max"):
                if f.get(bound) is None or p.get(bound) is None:
                    continue
                moved = abs(float(f[bound]) - float(p[bound]))
                if moved / span > SOFT_RANGE_MOVEMENT_SHARE:
                    out.append(
                        f"{name}: {bound} moved {float(p[bound]):.4f} -> "
                        f"{float(f[bound]):.4f}, which is "
                        f"{moved / span:.2f} of the previous observed span")
    for name in prev_f:
        if name not in (report.get("features") or {}):
            out.append(f"{name}: present in the previous build's report and "
                       f"absent from this one")
    return out


def gate(report: dict, previous: dict = None) -> GateResult:
    """Judge one report, optionally against the previous build's.

    Hard findings are properties of this build alone, so they are returned
    whether or not there is anything to compare against. Soft findings need a
    previous report for everything except the drop count.
    """
    return GateResult(hard=tuple(_hard_findings(report)),
                      soft=tuple(_soft_findings(report, previous)),
                      compared_to=(previous or {}).get("build_id"))


def write_report(out_dir, report: dict) -> Path:
    """Write REPORT_FILENAME into a build directory."""
    from .. import paths
    path = paths.assert_writable(Path(out_dir) / REPORT_FILENAME)
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return path


def read_report(path) -> dict:
    """Read one report. Returns {} when it is absent or unreadable.

    Unreadable is treated as absent on purpose: a missing or corrupt PREVIOUS
    report must cost the soft comparison, never the build.
    """
    p = Path(path)
    if p.is_dir():
        p = p / REPORT_FILENAME
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def previous_report(artifacts_dir=None, exclude_build_id: str = None) -> dict:
    """The newest other build's report under `artifacts_dir`.

    Build directories are named with a UTC timestamp first, so a reverse
    lexicographic sort is chronological. Builds without a report are skipped,
    which is every build made before this file existed.
    """
    from .. import paths
    root = Path(paths.ARTIFACTS if artifacts_dir is None else artifacts_dir)
    if not root.is_dir():
        return {}
    for d in sorted((p for p in root.iterdir() if p.is_dir()),
                    key=lambda p: p.name, reverse=True):
        if exclude_build_id and d.name == exclude_build_id:
            continue
        rep = read_report(d)
        if rep:
            return rep
    return {}


def render(report: dict, verdict: GateResult = None) -> list:
    """The report as console lines, for a training run's stdout."""
    lines = [
        f"  rows {report.get('n_rows_kept')} kept of {report.get('n_rows_in')}"
        f" ({report.get('n_rows_dropped')} refused)",
        f"  {'feature':14s} {'impute':>8s} {'nan':>6s} {'distinct':>9s}"
        f" {'observed min':>14s} {'observed max':>14s}",
    ]
    for name in report.get("names") or []:
        f = (report.get("features") or {}).get(name) or {}
        lo, hi = f.get("observed_min"), f.get("observed_max")
        lines.append(
            f"  {name:14s} {float(f.get('imputation_rate') or 0.0):8.4f}"
            f" {float(f.get('nan_share') or 0.0):6.3f}"
            f" {int(f.get('n_distinct') or 0):9d}"
            f" {('n/a' if lo is None else f'{lo:.4f}'):>14s}"
            f" {('n/a' if hi is None else f'{hi:.4f}'):>14s}")
    if verdict is not None:
        lines.append(f"  gate: {verdict.summary()}"
                     + (f" (compared to build {verdict.compared_to})"
                        if verdict.compared_to else " (no previous report)"))
        for s in verdict.soft:
            lines.append("  SOFT: " + s)
        for h in verdict.hard:
            lines.append("  HARD: " + h)
    return lines
