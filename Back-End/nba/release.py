"""Release operations: verify a build, promote it, roll back, list what is on disk.

WHY THIS FILE EXISTS. Promotion used to be three writes and a pointer flip,
with nothing between the last write and the flip. A corrupt payload, a spec
drift or an empty serving state became ``CURRENT`` and was discovered at the
next process start, by whoever started the server. Rollback was a design: no
command listed the builds, none verified one, and restoring meant typing a
build id into ``artifacts/CURRENT`` by hand. Of the five builds on disk when
this was written, three loaded and two raised ``BundleError``, and nothing in
the repository said which were which.

THE CHECKS ARE NOT NEW. The project already owned both of the ones that
matter and ran them in the wrong place:

  * ``nba.api.bundle.StateBundle.__init__`` validates the whole load contract:
    the checksummed text documents, the feature count against the live spec,
    the metadata keys the serving path indexes without a try.
  * ``api.app.health_probe`` proves a real prediction through the same
    ``_predict_payload`` that ``POST /api/predict`` calls, including the
    explanation reconciliation gate.

Both already ran at import time in ``validate_bundle_at_startup``. This module
runs them BEFORE the pointer moves instead of after. The cost is a few hundred
kilobytes of JSON and a probe measured in milliseconds, against a training run
measured in minutes.

THE THIRD CHECK IS NEW, and it is the signature of the original fatal defect.
The pre-rebuild implementation built its feature vector from one past game of
the home team alone, so five different opponents produced byte-identical
probabilities. So the probe here runs the SAME home team against two
different away teams, chosen at the extremes of the Elo distribution in the
bundle's own serving state, and requires the two probabilities to differ. A
bundle that answers identically for the best and the worst opponent in the
league is not serving a matchup, and that is now a promotion failure rather
than a thing a reviewer notices later.

THE LEDGER. ``artifacts/promotions.jsonl`` is append-only, one JSON object per
line, written after a successful flip. Without it "the previously promoted
build" is a guess from directory modification times, which is wrong as soon as
anyone copies a directory. With it, it is a recorded fact, and ``rollback``
refuses rather than guessing when the fact is not recorded.

NOTHING HERE DELETES ANYTHING. ``prune`` prints what a retention rule would
remove and stops. Deciding to remove a build is the owner's call and the owner
has a standing instruction that nothing is deleted without explicit sign-off.

Run:
    python -m nba.release list
    python -m nba.release verify <build_id>
    python -m nba.release promote <build_id> [--reason TEXT]
    python -m nba.release rollback
    python -m nba.release prune --dry-run [--keep N]
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import bundle_format, config, paths
from .api import bundle as api_bundle

# ---------------------------------------------------------------------------
# Names and constants.
# ---------------------------------------------------------------------------

#: The promotion pointer, and the append-only record of every flip.
POINTER_FILENAME = "CURRENT"
LEDGER_FILENAME = "promotions.jsonl"

#: Where the four code-identity facts live inside metadata.json.
CODE_IDENTITY_KEY = "code_identity"

#: Where a build's own ship decision lives inside metadata.json.
SHIP_DECISION_KEY = "ship_decision"

#: Said out loud for every build that predates the metadata writer recording
#: code identity. The four bundles on disk when this landed carry none of it,
#: and the absence has to read as an absence rather than as an empty string.
CODE_IDENTITY_ABSENT = (
    "NOT RECORDED: this build was written before the metadata writer recorded "
    "code identity, so its commit, its dirty flag, its config hash and its "
    "library versions are UNKNOWN and cannot be recovered from the build. Any "
    "incident on this build has to start from created_utc and the git log.")

#: The library versions worth recording. numpy and scikit-learn decide the
#: coefficients; pandas decides the frame the features were built from.
RECORDED_LIBRARIES = ("numpy", "pandas", "scikit-learn")

#: How many promoted builds a retention rule would keep beside CURRENT. Only
#: ever used to PRINT a pruning plan: see the module docstring.
DEFAULT_KEEP = 3


class ReleaseError(RuntimeError):
    """A release operation refused to proceed. The pointer was not moved."""


# ---------------------------------------------------------------------------
# Code identity.
# ---------------------------------------------------------------------------

def _git(*args):
    """One git command, as stripped text, or None when git cannot answer."""
    try:
        out = subprocess.run(("git",) + args, cwd=str(paths.BACKEND),
                             capture_output=True, text=True, timeout=20,
                             check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    return out.stdout.strip()


def _library_versions():
    versions = {}
    for name in RECORDED_LIBRARIES:
        module = {"scikit-learn": "sklearn"}.get(name, name)
        try:
            versions[name] = __import__(module).__version__
        except Exception:                             # noqa: BLE001
            versions[name] = None
    return versions


def config_sha256(path=None) -> str:
    """sha256 of nba/config.py, which is where every tunable constant lives.

    A build and an incident are separated by whatever moved in between, and the
    constants file is the cheapest high-value thing to pin: a changed Elo K or
    a changed recency half-life produces a different model from the same
    commit of every other file when the tree is dirty.
    """
    p = Path(config.__file__ if path is None else path)
    return hashlib.sha256(p.read_bytes()).hexdigest()


def code_identity() -> dict:
    """The four facts an incident asks for first, plus how they were obtained.

    Never raises. Every field that cannot be established is recorded as null
    beside the reason, because "this build did not look" and "this build looked
    and could not tell" are different facts.
    """
    commit = _git("rev-parse", "HEAD")
    porcelain = _git("status", "--porcelain")
    branch = _git("rev-parse", "--abbrev-ref", "HEAD")
    record = {
        "git_commit": commit,
        "git_commit_short": (commit[:7] if commit else None),
        "git_dirty": (None if porcelain is None else bool(porcelain.strip())),
        "git_branch": branch or None,
        "git_dirty_paths": ([line[3:] for line in porcelain.splitlines()][:50]
                            if porcelain else []),
        "config_file": "nba/config.py",
        "config_sha256": None,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "libraries": _library_versions(),
        "recorded_by": "nba.release.code_identity",
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    try:
        record["config_sha256"] = config_sha256()
    except OSError as exc:
        record["config_sha256_error"] = type(exc).__name__ + ": " + str(exc)
    if commit is None:
        record["git_unavailable"] = (
            "git did not answer in " + str(paths.BACKEND) + ", so the commit "
            "and the dirty flag are unknown for this build")
    return record


def describe_code_identity(meta) -> dict:
    """A readable code-identity record for ANY build, recorded or not.

    Callers get the same shape either way, so a reader never has to tell an
    absent record apart from an empty one by squinting at blank fields.
    """
    raw = (meta or {}).get(CODE_IDENTITY_KEY)
    if not isinstance(raw, dict) or not raw:
        return {"recorded": False, "note": CODE_IDENTITY_ABSENT,
                "git_commit": None, "git_dirty": None,
                "config_sha256": None, "libraries": {}}
    out = dict(raw)
    out["recorded"] = True
    out.setdefault("git_commit", None)
    out.setdefault("git_dirty", None)
    out.setdefault("config_sha256", None)
    out.setdefault("libraries", {})
    return out


def code_identity_line(described) -> str:
    """One line for a console listing, from a `describe_code_identity` record."""
    d = described if (described or {}).get("recorded") is not None \
        else describe_code_identity(described)
    if not d.get("recorded"):
        return "not recorded (built before code identity was written)"
    commit = d.get("git_commit_short") or (str(d["git_commit"])[:7]
                                          if d["git_commit"] else None)
    dirty = d.get("git_dirty")
    flag = "dirty" if dirty else ("clean" if dirty is not None else "dirty?")
    cfg = d.get("config_sha256")
    return (f"git {commit or '?'} ({flag})  config "
            f"{(cfg or '?')[:8]}  "
            + ", ".join(f"{k} {v}" for k, v in sorted(
                (d.get("libraries") or {}).items())))


# ---------------------------------------------------------------------------
# The acceptance comparison (Q2).
# ---------------------------------------------------------------------------
# config.py used to call these two numbers "acceptance gates (the model must
# clear these to ship)". They were printed and never read, the shipped build
# missed the log loss target by 0.0023 and promoted anyway, and metadata.json
# recorded no decision to accept that. Three options were on the table: make
# them binding, rename them to targets, or widen the constant until the model
# clears it.
#
# This implements the rename, and records the comparison. The reason is
# arithmetic rather than taste: the 0.0023 miss is about 0.22 of the
# season-level standard error of the mean of the holdout log loss, so a gate at
# that precision is not decidable and making it binding would block a ship on
# noise. Widening the constant after seeing the number it judges is the exact
# defect this review programme exists to remove, so it is not done here and
# must not be done later: the constants below are unchanged at 0.615 and 0.655.
#
# What IS binding is unchanged: a model that does not beat the raw Elo formula
# has learned nothing and raises in run_training. The targets are reported with
# their uncertainty and the verdict is written into the build.

#: Verdict vocabulary, so a consumer can branch on a string rather than parse
#: a sentence.
VERDICT_CLEARS = "clears_target"
VERDICT_WITHIN_NOISE = "misses_target_within_measurement_noise"
VERDICT_OUTSIDE_NOISE = "misses_target_beyond_measurement_noise"

#: How many season-level standard errors of the mean a miss may be and still
#: count as unresolvable at this sample size. One SE is the conventional line
#: for "this difference is not measurable", and it is declared here rather than
#: chosen per build.
NOISE_SE_MULTIPLE = 1.0

#: Key spellings a standard error may arrive under in metrics.json. Another
#: lens is adding standard errors to the evaluation output and the spelling is
#: not settled, so this reads whichever lands and computes the value locally
#: when none does.
_SE_KEYS = {
    "log_loss": ("log_loss_se", "se_log_loss", "log_loss_stderr",
                 "log_loss_standard_error"),
    "accuracy": ("accuracy_se", "se_accuracy", "accuracy_stderr",
                 "accuracy_standard_error"),
}


def _se_from_metrics(block, metric):
    """A standard error already present in a metrics block, or None."""
    if not isinstance(block, dict):
        return None, None
    for key in _SE_KEYS[metric]:
        value = block.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value), "metrics.json:" + key
    nested = block.get("standard_errors")
    if isinstance(nested, dict):
        value = nested.get(metric)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value), "metrics.json:standard_errors." + metric
    return None, None


def season_mean_se(per_season_rows, metric) -> tuple:
    """Standard error of the MEAN across seasons, and the seasons it used.

    The per-game standard error treats 4,913 games as 4,913 independent draws.
    They are not: a season shares a roster, a rule book and a calibration
    fold, so the season-to-season spread is the honest scale for "would another
    season have landed on the other side of this target". Four seasons is a
    small sample for a standard deviation and that is said out loud rather than
    hidden: the record carries n_seasons.
    """
    values = []
    for row in (per_season_rows or []):
        if isinstance(row, dict):
            v = row.get(metric)
            if isinstance(v, (int, float)) and not isinstance(v, bool) \
                    and math.isfinite(float(v)):
                values.append(float(v))
    n = len(values)
    if n < 2:
        return None, values
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values) / (n - 1)
    return math.sqrt(var) / math.sqrt(n), values


def per_game_log_loss_se(y, p) -> float:
    """Standard error of the mean of the per-game log loss terms.

    Computed from arrays the trainer already holds. It opens no holdout and
    rescores nothing: these are the predictions the walk-forward pass already
    produced.
    """
    import numpy as np                        # noqa: PLC0415 - trainer-only path
    y = np.asarray(y, dtype=float)
    p = np.clip(np.asarray(p, dtype=float), 1e-12, 1 - 1e-12)
    terms = -(y * np.log(p) + (1.0 - y) * np.log1p(-p))
    n = int(terms.size)
    if n < 2:
        return None
    return float(terms.std(ddof=1) / math.sqrt(n))


def per_game_accuracy_se(y, p) -> float:
    """Binomial standard error of the accuracy, from the same arrays."""
    import numpy as np                        # noqa: PLC0415 - trainer-only path
    y = np.asarray(y, dtype=float)
    p = np.asarray(p, dtype=float)
    correct = (p >= 0.5).astype(float) == y
    n = int(correct.size)
    if n < 2:
        return None
    acc = float(correct.mean())
    return float(math.sqrt(max(acc * (1.0 - acc), 0.0) / n))


def _one_comparison(name, measured, target, direction, se_per_game,
                    se_season, se_source, seasons):
    """One target comparison, with its miss expressed in standard errors."""
    if measured is None:
        return {"metric": name, "measured": None, "target": target,
                "verdict": "not measured",
                "note": "this segment was not scored, so there is nothing to "
                        "compare against the target"}
    clears = (measured <= target) if direction == "at_most" else (measured >= target)
    miss = 0.0 if clears else abs(float(measured) - float(target))
    rec = {
        "metric": name,
        "measured": round(float(measured), 6),
        "target": float(target),
        "direction": direction,
        "standard": "TARGET, not a gate: missing it is reported and does not "
                    "block promotion. See nba/config.py.",
        "clears_target": bool(clears),
        "miss": round(miss, 6),
        "se_per_game": (None if se_per_game is None
                        else round(float(se_per_game), 6)),
        "se_season_mean": (None if se_season is None
                           else round(float(se_season), 6)),
        "se_source": se_source,
        "n_seasons": len(seasons or []),
        "season_values": [round(v, 6) for v in (seasons or [])],
    }
    for label, se in (("miss_in_se_per_game", se_per_game),
                      ("miss_in_se_season_mean", se_season)):
        rec[label] = (None if not se else round(miss / float(se), 3))
    if clears:
        rec["verdict"] = VERDICT_CLEARS
    elif rec["miss_in_se_season_mean"] is None:
        rec["verdict"] = VERDICT_OUTSIDE_NOISE
        rec["verdict_reason"] = (
            "the target was missed and no season-level standard error could be "
            "computed, so the miss cannot be shown to be noise")
    elif rec["miss_in_se_season_mean"] <= NOISE_SE_MULTIPLE:
        rec["verdict"] = VERDICT_WITHIN_NOISE
        rec["verdict_reason"] = (
            "the miss is " + str(rec["miss_in_se_season_mean"])
            + " of the season-level standard error of the mean, so this sample "
              "cannot resolve a difference of that size and the target is not "
              "decidable at this precision")
    else:
        rec["verdict"] = VERDICT_OUTSIDE_NOISE
        rec["verdict_reason"] = (
            "the miss is " + str(rec["miss_in_se_season_mean"])
            + " season-level standard errors, which is larger than the "
              "measurement noise, so it is a real shortfall against the target")
    return rec


def acceptance_report(holdout, per_season=None, holdout_elo=None,
                      y=None, p=None) -> dict:
    """The build's own ship decision, for metadata.json and for the console.

    `y` and `p` are the holdout outcome and probability arrays when the caller
    has them, which only the trainer does. Without them the per-game standard
    error is read from metrics.json if another lens has recorded it there, and
    is otherwise reported as absent: the season-level standard error, which is
    the one the comparison is judged on, needs only the per-season rows.
    """
    holdout = holdout or {}
    ll_m, acc_m = holdout.get("log_loss"), holdout.get("accuracy")

    ll_pg, ll_src = _se_from_metrics(holdout, "log_loss")
    acc_pg, acc_src = _se_from_metrics(holdout, "accuracy")
    if ll_pg is None and y is not None and p is not None:
        ll_pg, ll_src = per_game_log_loss_se(y, p), "computed from the holdout per-game losses"
    if acc_pg is None and y is not None and p is not None:
        acc_pg, acc_src = per_game_accuracy_se(y, p), "computed from the holdout per-game outcomes"

    ll_se, ll_seasons = season_mean_se(per_season, "log_loss")
    acc_se, acc_seasons = season_mean_se(per_season, "accuracy")

    comparisons = [
        _one_comparison("log_loss", ll_m, config.TARGET_HOLDOUT_LOGLOSS,
                        "at_most", ll_pg, ll_se,
                        ll_src or "not available", ll_seasons),
        _one_comparison("accuracy", acc_m, config.TARGET_HOLDOUT_ACCURACY,
                        "at_least", acc_pg, acc_se,
                        acc_src or "not available", acc_seasons),
    ]

    elo_ll = (holdout_elo or {}).get("log_loss")
    beats_elo = (None if (ll_m is None or elo_ll is None)
                 else bool(float(ll_m) < float(elo_ll)))

    missed = [c["metric"] for c in comparisons if c.get("clears_target") is False]
    outside = [c["metric"] for c in comparisons
               if c.get("verdict") == VERDICT_OUTSIDE_NOISE]
    if not missed:
        decision, reason = "shipped", "every target was cleared"
    elif not outside:
        decision = "shipped_below_target"
        reason = ("missed " + ", ".join(missed) + " by a margin inside the "
                  "season-level measurement noise, so the shortfall is not "
                  "resolvable at this sample size")
    else:
        decision = "shipped_below_target_outside_noise"
        reason = ("missed " + ", ".join(outside) + " by more than the "
                  "season-level measurement noise; this build ships with a "
                  "real shortfall against its own target, recorded here so it "
                  "cannot be discovered later")

    return {
        "recorded_by": "nba.release.acceptance_report",
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "policy": ("TARGET_HOLDOUT_LOGLOSS and TARGET_HOLDOUT_ACCURACY are "
                   "targets, not gates. The only binding condition is beating "
                   "the raw Elo formula, which raises in run_training. A target "
                   "is never widened to a number the model clears."),
        "noise_se_multiple": NOISE_SE_MULTIPLE,
        "comparisons": comparisons,
        "binding_condition": {
            "name": "beats_raw_elo_formula",
            "model_log_loss": (None if ll_m is None else round(float(ll_m), 6)),
            "raw_elo_log_loss": (None if elo_ll is None
                                 else round(float(elo_ll), 6)),
            "passed": beats_elo,
            "on_failure": "run_training raises SystemExit and nothing is promoted",
        },
        "decision": decision,
        "decision_reason": reason,
    }


def acceptance_lines(report) -> list:
    """The console form of an acceptance report."""
    lines = []
    for c in report.get("comparisons", []):
        if c.get("measured") is None:
            lines.append(f"  TARGET {c['metric']:9s} not measured")
            continue
        arrow = "<=" if c["direction"] == "at_most" else ">="
        se = c.get("se_season_mean")
        pg = c.get("se_per_game")
        state = "MET" if c["clears_target"] else "BELOW TARGET"
        lines.append(
            f"  TARGET {c['metric']:9s} {c['measured']:.4f} {arrow} "
            f"{c['target']:.4f}  {state}")
        lines.append(
            "           standard error: "
            + (f"{se:.4f} season-level (mean of {c['n_seasons']} seasons)"
               if se else "season-level not computable")
            + (f", {pg:.4f} per game" if pg else ", per game not available"))
        if not c["clears_target"]:
            lines.append(
                f"           miss {c['miss']:.4f} = "
                + (f"{c['miss_in_se_season_mean']} season-level SE"
                   if c.get("miss_in_se_season_mean") is not None else "? SE")
                + (f", {c['miss_in_se_per_game']} per-game SE"
                   if c.get("miss_in_se_per_game") is not None else "")
                + "  -> " + str(c["verdict"]))
    bc = report.get("binding_condition") or {}
    lines.append("  BINDING  beats raw Elo "
                 + {True: "PASS", False: "FAIL", None: "not measured"}[bc.get("passed")]
                 + (f"  (model {bc['model_log_loss']} vs Elo "
                    f"{bc['raw_elo_log_loss']})"
                    if bc.get("model_log_loss") is not None else ""))
    lines.append("  DECISION " + str(report.get("decision")) + ": "
                 + str(report.get("decision_reason")))
    return lines


# ---------------------------------------------------------------------------
# Verification.
# ---------------------------------------------------------------------------

def _import_app():
    """``api.app``, with the import-time bundle validation downgraded.

    Three things are deliberate. The env var is FORCED, not defaulted, and
    forced before the import: ``api/app.py`` validates the bundle at import
    and raises when strict, so a broken ``CURRENT`` would otherwise make it
    impossible to verify the replacement that fixes it, which is precisely
    backwards. It only ever downgrades a startup failure to a warning, never
    the reverse, and it is restored afterwards so nothing else in the process
    inherits the change. And ``Back-End`` is put on the path because ``api`` is
    a namespace package beside ``nba`` rather than inside it, so importing it
    from a module under ``nba`` needs the parent directory.
    """
    previous = os.environ.get("NBA_API_EAGER_BUNDLE")
    os.environ["NBA_API_EAGER_BUNDLE"] = "0"
    backend = str(paths.BACKEND)
    if backend not in sys.path:
        sys.path.insert(0, backend)
    try:
        from api import app as app_module      # noqa: PLC0415 - see docstring
    finally:
        if previous is None:
            os.environ.pop("NBA_API_EAGER_BUNDLE", None)
        else:
            os.environ["NBA_API_EAGER_BUNDLE"] = previous
    return app_module


def probe_matchups(bundle) -> tuple:
    """(home, away_weak, away_strong) team codes from this bundle's own state.

    Chosen at the extremes of the Elo distribution in the serving state, so the
    two probabilities are required to differ by a wide margin rather than by
    rounding. Returns (None, None, None) when fewer than three teams resolve,
    which is reported as a check that could not run rather than as a pass.
    """
    from .api.teams import CODE_TO_NAME        # noqa: PLC0415 - small, local
    rated = []
    for code in sorted(CODE_TO_NAME):
        tid = bundle.resolve(CODE_TO_NAME[code])
        if tid is None:
            continue
        try:
            elo = float(bundle.teams[tid]["elo"])
        except (KeyError, TypeError, ValueError):
            continue
        if math.isfinite(elo):
            rated.append((elo, code))
    if len(rated) < 3:
        return None, None, None
    rated.sort()
    weak, strong = rated[0][1], rated[-1][1]
    middle = rated[len(rated) // 2][1]
    if middle in (weak, strong):
        middle = next(c for _, c in rated if c not in (weak, strong))
    return middle, weak, strong


#: Every check ``verify_build`` runs, in order, with what it proves. The CLI
#: prints this, so an operator reads the contract rather than inferring it.
CHECK_ORDER = (
    ("directory_present", "the build directory exists under artifacts/"),
    ("required_files_present",
     "every file nba.api.bundle.REQUIRED_FILES names is present"),
    ("size_within_ceiling",
     "the bundle is within the declared size budget"),
    ("documents_verify",
     "both checksummed documents open and score the fixed vector "
     "(nba.bundle_format.check_text_bundle)"),
    ("bundle_constructs",
     "StateBundle loads it: spec, feature count and every metadata key the "
     "serving path indexes"),
    ("health_probe_passes",
     "one real prediction completes through api.app._predict_payload, "
     "including the explanation reconciliation gate"),
    ("two_matchups_differ",
     "the same home team against the weakest and strongest opponent gives two "
     "finite probabilities in (0, 1) that are not equal, which is the "
     "signature of the original away-team-ignored defect"),
)


def verify_build(build_id, probe=True, verbose=False) -> dict:
    """Run every check against one build. Never raises; returns the report."""
    checks = {}

    def record(name, ok, detail):
        checks[name] = {"ok": bool(ok), "detail": str(detail)}
        return bool(ok)

    report = {"build_id": str(build_id), "ok": False, "checks": checks,
              "failures": [], "probe_requested": bool(probe),
              "verified_at_utc": datetime.now(timezone.utc).isoformat()}

    d = paths.ARTIFACTS / str(build_id)
    if not record("directory_present", d.is_dir(), str(d)):
        report["failures"] = ["directory_present"]
        return report

    missing = [n for n in api_bundle.REQUIRED_FILES if not (d / n).is_file()]
    record("required_files_present", not missing,
           "all present" if not missing else "missing " + ", ".join(missing))

    try:
        size = bundle_format.bundle_size_report(d)
        report["size"] = size
        record("size_within_ceiling", size["ok"], size["summary"])
    except Exception as exc:                          # noqa: BLE001
        record("size_within_ceiling", False,
               type(exc).__name__ + ": " + str(exc))

    try:
        doc_report = bundle_format.check_text_bundle(d, verbose=False)
        report["documents"] = doc_report
        record("documents_verify",
               True,
               "p at the scaler mean " + format(doc_report["p_at_scaler_mean"], ".12f")
               + ", " + str(doc_report["n_teams"]) + " teams")
    except Exception as exc:                          # noqa: BLE001
        record("documents_verify", False, type(exc).__name__ + ": " + str(exc))

    bundle = None
    try:
        bundle = api_bundle.StateBundle(str(build_id))
        record("bundle_constructs", True,
               str(len(bundle.teams)) + " teams, format "
               + str(bundle.bundle_format_used))
        report["metadata"] = {
            "created_utc": bundle.meta.get("created_utc"),
            "state_as_of": bundle.meta.get("state_as_of"),
            "feature_count": bundle.meta.get("feature_count"),
            "code_identity": describe_code_identity(bundle.meta),
            "ship_decision": bundle.meta.get(SHIP_DECISION_KEY),
        }
        hold = (bundle.metrics or {}).get("holdout") or {}
        report["holdout"] = {k: hold.get(k) for k in
                             ("n", "log_loss", "accuracy", "brier_skill", "ece")}
    except Exception as exc:                          # noqa: BLE001
        record("bundle_constructs", False, type(exc).__name__ + ": " + str(exc))

    if bundle is not None and probe:
        _verify_predictions(bundle, record, report)
    elif bundle is not None:
        record("health_probe_passes", True, "skipped: probe not requested")
        record("two_matchups_differ", True, "skipped: probe not requested")

    report["failures"] = [name for name, _ in CHECK_ORDER
                          if name in checks and not checks[name]["ok"]]
    report["ok"] = not report["failures"]
    if verbose:
        for line in verify_lines(report):
            print(line)
    return report


def _verify_predictions(bundle, record, report):
    """The two prediction checks. Isolated so an import failure is one failure."""
    try:
        app_module = _import_app()
    except Exception as exc:                          # noqa: BLE001
        record("health_probe_passes", False,
               "api.app could not be imported (" + type(exc).__name__ + ": "
               + str(exc) + ")")
        record("two_matchups_differ", False, "not run: api.app unavailable")
        return

    try:
        probe = app_module.health_probe(bundle, refresh=True)
        report["probe"] = probe
        record("health_probe_passes", probe.get("ok"),
               str(probe.get("status")) + ": " + str(probe.get("reason")
                                                     or "all checks passed")
               + " (" + str(probe.get("latency_ms")) + " ms)")
    except Exception as exc:                          # noqa: BLE001
        record("health_probe_passes", False,
               type(exc).__name__ + ": " + str(exc))
    finally:
        # The probe cache is keyed on build_id and this bundle is not the one
        # the process is serving, so leaving the record behind would let
        # /api/health report a prediction the live model never made.
        try:
            app_module.reset_probe_cache()
        except Exception:                             # noqa: BLE001
            pass

    home, weak, strong = probe_matchups(bundle)
    if home is None:
        record("two_matchups_differ", False,
               "fewer than three teams resolve from this bundle's serving "
               "state, so the away-team effect could not be exercised")
        return
    try:
        probs = []
        for away in (weak, strong):
            payload = app_module._predict_payload(
                bundle, {"homeTeam": home, "awayTeam": away})
            probs.append((payload.get("probability") or {}).get("home"))
        finite = all(isinstance(v, (int, float)) and not isinstance(v, bool)
                     and math.isfinite(float(v)) for v in probs)
        inside = finite and all(0.0 < float(v) < 1.0 for v in probs)
        differ = inside and float(probs[0]) != float(probs[1])
        report["two_matchups"] = {
            "home": home, "away_weakest": weak, "away_strongest": strong,
            "p_home_vs_weakest": probs[0], "p_home_vs_strongest": probs[1]}
        if not finite:
            detail = "a probe probability was not a finite number: " + repr(probs)
        elif not inside:
            detail = "a probe probability was outside (0, 1): " + repr(probs)
        elif not differ:
            detail = (home + " gives an IDENTICAL probability against " + weak
                      + " and " + strong + " (" + repr(probs[0]) + "), so the "
                      "away team has no effect on the output")
        else:
            detail = (home + " vs " + weak + " = " + format(probs[0], ".4f")
                      + ", vs " + strong + " = " + format(probs[1], ".4f"))
        record("two_matchups_differ", differ, detail)
    except Exception as exc:                          # noqa: BLE001
        record("two_matchups_differ", False,
               type(exc).__name__ + ": " + str(exc))


def verify_lines(report) -> list:
    """The console form of a verification report."""
    lines = ["build " + str(report["build_id"])
             + ("  VERIFIED" if report["ok"] else "  FAILED VERIFICATION")]
    for name, what in CHECK_ORDER:
        check = report["checks"].get(name)
        if check is None:
            lines.append(f"  SKIP  {name:24s} not run, an earlier check failed")
            continue
        lines.append(f"  {'PASS' if check['ok'] else 'FAIL'}  {name:24s} "
                     + check["detail"])
        if not check["ok"]:
            lines.append(f"        proves: {what}")
    meta = report.get("metadata") or {}
    if meta.get("code_identity"):
        lines.append("  code identity: "
                     + code_identity_line(meta["code_identity"]))
    return lines


def require_verified(build_id, probe=True, verbose=True) -> dict:
    """Verify, or raise ReleaseError with every failure named. Moves nothing."""
    report = verify_build(build_id, probe=probe)
    if report["ok"]:
        if verbose:
            for line in verify_lines(report):
                print(line)
        return report
    lines = ["", "=" * 74,
             "PROMOTION REFUSED: build " + str(build_id)
             + " did not verify, so artifacts/CURRENT was NOT changed.",
             "=" * 74]
    for name in report["failures"]:
        lines.append("  FAILED  " + name)
        lines.append("          " + report["checks"][name]["detail"])
        lines.append("          this check proves: "
                     + dict(CHECK_ORDER).get(name, "?"))
    current = read_pointer()
    lines.append("")
    lines.append("artifacts/CURRENT still names "
                 + (current or "(nothing, no build is promoted)"))
    lines.append("Inspect the build with `python -m nba.release verify "
                 + str(build_id) + "`.")
    raise ReleaseError("\n".join(lines))


# ---------------------------------------------------------------------------
# The pointer and the ledger.
# ---------------------------------------------------------------------------

def pointer_path() -> Path:
    return paths.ARTIFACTS / POINTER_FILENAME


def ledger_path() -> Path:
    return paths.ARTIFACTS / LEDGER_FILENAME


def read_pointer():
    """The promoted build id, or None."""
    p = pointer_path()
    if not p.is_file():
        return None
    text = p.read_text(encoding="utf-8").strip()
    return text or None


def read_ledger(path=None) -> list:
    """Every promotion record, oldest first. A junk line is reported, not fatal."""
    p = Path(ledger_path() if path is None else path)
    if not p.is_file():
        return []
    entries = []
    for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            entries.append({"line": n, "unreadable": line[:200]})
            continue
        obj["line"] = n
        entries.append(obj)
    return entries


def append_ledger(entry, path=None) -> Path:
    """Append one record. Append-only by construction: the file is opened "a"."""
    p = Path(ledger_path() if path is None else path)
    paths.assert_writable(p)
    paths.ensure_dir(p.parent)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, sort_keys=True) + "\n")
    return p


def previous_promoted(path=None):
    """The build promoted before the current one, as a recorded fact or None.

    Reads the ledger backwards for the most recent record whose build id
    differs from what CURRENT names now. Returns ``(build_id, record)``, or
    ``(None, None)`` when the ledger does not record one: a guess from
    directory modification times is worse than a refusal, because copying a
    directory rewrites its mtime and would send a rollback to the wrong build.
    """
    current = read_pointer()
    for entry in reversed(read_ledger(path)):
        if entry.get("unreadable"):
            continue
        for key in ("build_id", "previous_build_id"):
            candidate = entry.get(key)
            if candidate and candidate != current:
                return str(candidate), entry
    return None, None


def write_pointer(build_id) -> Path:
    """Flip CURRENT atomically. Deletes nothing; rollback is another flip."""
    ptr = pointer_path()
    tmp = paths.ARTIFACTS / (POINTER_FILENAME + ".tmp")
    paths.assert_writable(ptr)
    paths.ensure_dir(paths.ARTIFACTS)
    tmp.write_text(str(build_id), encoding="utf-8")
    os.replace(tmp, ptr)
    return ptr


def promote(build_id, reason=None, action="promote", probe=True,
            verbose=True) -> dict:
    """Verify, then flip CURRENT, then record the flip. In that order.

    A failed verification raises ``ReleaseError`` and leaves CURRENT where it
    was. That ordering is the whole point of this function.
    """
    build_id = str(build_id)
    report = require_verified(build_id, probe=probe, verbose=verbose)
    previous = read_pointer()
    write_pointer(build_id)
    entry = {
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "action": action,
        "build_id": build_id,
        "previous_build_id": previous,
        "reason": reason,
        "verified": {
            "ok": True,
            "checks": {k: v["ok"] for k, v in report["checks"].items()},
            "probe_latency_ms": (report.get("probe") or {}).get("latency_ms"),
            "two_matchups": report.get("two_matchups"),
        },
        "code_identity_at_promotion": {
            k: code_identity().get(k)
            for k in ("git_commit_short", "git_dirty", "config_sha256")},
        "recorded_by": "nba.release.promote",
    }
    append_ledger(entry)
    if verbose:
        print("promoted " + build_id + " to artifacts/" + POINTER_FILENAME
              + " (was " + (previous or "nothing") + ")")
        print("recorded in artifacts/" + LEDGER_FILENAME)
    return {"build_id": build_id, "previous_build_id": previous,
            "report": report, "ledger_entry": entry}


def rollback(reason=None, probe=True, verbose=True) -> dict:
    """Restore the previously promoted build, after verifying it."""
    target, record = previous_promoted()
    if target is None:
        raise ReleaseError(
            "ROLLBACK REFUSED: artifacts/" + LEDGER_FILENAME + " records no "
            "promotion before " + (read_pointer() or "(nothing)") + ", so the "
            "previously promoted build is not a recorded fact. It is not "
            "guessed from directory timestamps, because copying a build "
            "directory rewrites its timestamp and a rollback to the wrong "
            "build is worse than a refusal.\n"
            "List what is on disk with `python -m nba.release list`, then "
            "promote one explicitly with `python -m nba.release promote "
            "<build_id>`.")
    if verbose:
        print("rolling back to " + target + ", promoted at "
              + str((record or {}).get("at_utc")))
    return promote(target, reason=reason or "rollback", action="rollback",
                   probe=probe, verbose=verbose)


# ---------------------------------------------------------------------------
# Listing and pruning.
# ---------------------------------------------------------------------------

def build_ids() -> list:
    """Every build directory under artifacts/, sorted. Never the pointer file."""
    if not paths.ARTIFACTS.is_dir():
        return []
    return sorted(p.name for p in paths.ARTIFACTS.iterdir() if p.is_dir())


def describe_build(build_id, probe=False) -> dict:
    """One row for the listing. Cheap by default: no prediction is run."""
    d = paths.ARTIFACTS / str(build_id)
    row = {"build_id": str(build_id), "is_current": read_pointer() == str(build_id)}

    meta = {}
    for name in ("metadata.json", "metrics.json"):
        try:
            obj = json.loads((d / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            obj = None
        row[name] = obj is not None
        if name == "metadata.json" and isinstance(obj, dict):
            meta = obj
        if name == "metrics.json" and isinstance(obj, dict):
            hold = obj.get("holdout") or {}
            row["holdout_log_loss"] = hold.get("log_loss")
            row["holdout_accuracy"] = hold.get("accuracy")
            row["holdout_n"] = hold.get("n")

    row["created_utc"] = meta.get("created_utc")
    row["feature_count"] = meta.get("feature_count")
    row["state_as_of"] = meta.get("state_as_of")
    row["code_identity"] = describe_code_identity(meta)
    row["ship_decision"] = (meta.get(SHIP_DECISION_KEY) or {}).get("decision")
    row["missing_files"] = [n for n in api_bundle.REQUIRED_FILES
                            if not (d / n).is_file()]
    try:
        row["bytes"] = sum(f.stat().st_size for f in d.iterdir() if f.is_file())
    except OSError:
        row["bytes"] = None

    try:
        api_bundle.StateBundle(str(build_id))
        row["loads"] = True
        row["load_error"] = None
    except Exception as exc:                          # noqa: BLE001
        row["loads"] = False
        row["load_error"] = type(exc).__name__ + ": " + str(exc)

    if probe and row["loads"]:
        report = verify_build(build_id, probe=True)
        row["verified"] = report["ok"]
        row["verify_failures"] = report["failures"]
    return row


def list_builds(probe=False) -> dict:
    """Every build on disk, with the pointer and the ledger beside it."""
    rows = [describe_build(b, probe=probe) for b in build_ids()]
    return {"artifacts": str(paths.ARTIFACTS),
            "current": read_pointer(),
            "ledger": str(ledger_path()),
            "ledger_entries": len(read_ledger()),
            "builds": rows}


def list_lines(listing) -> list:
    """The console form of a listing."""
    lines = ["artifacts " + listing["artifacts"],
             "CURRENT   " + (listing["current"] or "(nothing promoted)")]
    ledger = read_ledger()
    if ledger:
        last = ledger[-1]
        lines.append("ledger    " + str(listing["ledger_entries"])
                     + " entries, last " + str(last.get("action")) + " "
                     + str(last.get("build_id")) + " at "
                     + str(last.get("at_utc")))
    else:
        lines.append("ledger    EMPTY: no promotion has been recorded, so "
                     "`rollback` has no previous build to restore")
    lines.append("")
    lines.append(f"{'':2s} {'build':30s} {'created':20s} {'loads':6s} "
                 f"{'logloss':8s} {'acc':7s} {'KiB':>6s}  code identity")
    for row in listing["builds"]:
        mark = "->" if row["is_current"] else "  "
        ll = row.get("holdout_log_loss")
        acc = row.get("holdout_accuracy")
        kib = "" if row.get("bytes") is None else f"{row['bytes'] / 1024:.0f}"
        lines.append(
            f"{mark} {row['build_id']:30s} "
            f"{str(row.get('created_utc') or '-')[:19]:20s} "
            f"{'yes' if row['loads'] else 'NO':6s} "
            f"{('-' if ll is None else format(ll, '.4f')):8s} "
            f"{('-' if acc is None else format(acc, '.4f')):7s} "
            f"{kib:>6s}  "
            + (code_identity_line(row["code_identity"])
               if row["code_identity"]["recorded"] else "NOT RECORDED"))
        if not row["loads"]:
            lines.append(f"     refuses to load: {row['load_error']}")
        if row.get("missing_files"):
            lines.append("     missing files: "
                         + ", ".join(row["missing_files"]))
        if row.get("ship_decision"):
            lines.append("     ship decision: " + str(row["ship_decision"]))
    absent = [r["build_id"] for r in listing["builds"]
              if not r["code_identity"]["recorded"]]
    if absent:
        lines.append("")
        lines.append("CODE IDENTITY, " + str(len(absent)) + " build(s): "
                     + CODE_IDENTITY_ABSENT)
    return lines


def prune_plan(keep=DEFAULT_KEEP) -> dict:
    """What a retention rule WOULD remove. Nothing is deleted, ever, here.

    The rule: keep CURRENT, keep every build named in the last `keep`
    promotions, and keep every build that loads and is one of the `keep` most
    recent by creation time. Everything else is a candidate, and a candidate is
    printed and left alone.
    """
    listing = list_builds(probe=False)
    current = listing["current"]
    promoted = []
    for entry in reversed(read_ledger()):
        bid = entry.get("build_id")
        if bid and bid not in promoted:
            promoted.append(bid)
        if len(promoted) >= keep:
            break

    rows = listing["builds"]
    loadable = [r for r in rows if r["loads"]]
    loadable.sort(key=lambda r: str(r.get("created_utc") or ""), reverse=True)
    recent = [r["build_id"] for r in loadable[:keep]]

    keep_set, candidates = set(), []
    for row in rows:
        bid = row["build_id"]
        reasons = []
        if bid == current:
            reasons.append("it is CURRENT")
        if bid in promoted:
            reasons.append("it is in the last " + str(keep) + " promotions")
        if bid in recent:
            reasons.append("it is one of the " + str(keep)
                           + " most recent builds that load")
        if reasons:
            keep_set.add(bid)
        else:
            candidates.append({
                "build_id": bid,
                "loads": row["loads"],
                "bytes": row.get("bytes"),
                "created_utc": row.get("created_utc"),
                "why": ("it does not load: " + str(row["load_error"])
                        if not row["loads"] else
                        "it loads but is outside the retention window"),
            })
    return {
        "rule": ("keep CURRENT, the last " + str(keep) + " promoted builds, "
                 "and the " + str(keep) + " most recent builds that load"),
        "keep": sorted(keep_set),
        "candidates": candidates,
        "reclaimable_bytes": sum(c["bytes"] or 0 for c in candidates),
        "deleted": [],
        "note": ("NOTHING WAS DELETED. This is a listing. Removing a build is "
                 "the owner's call and the owner's standing instruction is "
                 "that no file is moved, renamed or deleted without explicit "
                 "sign-off, so this command has no mode that deletes."),
    }


def prune_lines(plan) -> list:
    lines = ["retention rule: " + plan["rule"], ""]
    lines.append("would keep:")
    for bid in plan["keep"]:
        lines.append("  keep    " + bid)
    lines.append("")
    if not plan["candidates"]:
        lines.append("no build is outside the retention window; "
                     "there is nothing a prune would remove")
    else:
        lines.append("would remove (and does NOT):")
        for c in plan["candidates"]:
            lines.append(f"  remove  {c['build_id']:30s} "
                         f"{(c['bytes'] or 0) / 1024:7.0f} KiB  {c['why']}")
        lines.append("")
        lines.append(f"{plan['reclaimable_bytes'] / 1024:.0f} KiB would be "
                     "reclaimed")
    lines.append("")
    lines.append(plan["note"])
    return lines


# ---------------------------------------------------------------------------
# CLI.
# ---------------------------------------------------------------------------

USAGE = """usage: python -m nba.release <command> [options]

  list [--probe]                 every build on disk: created, metrics, whether
                                 it loads, its code identity, and which one
                                 CURRENT names. --probe also runs the full
                                 verification against each one.
  verify <build_id>              run every promotion check against one build
                                 and change nothing.
  promote <build_id> [--reason T]
                                 verify, then flip CURRENT, then record it. A
                                 failed verification leaves CURRENT alone.
  rollback [--reason T]          restore the previously promoted build from the
                                 ledger, after verifying it.
  prune --dry-run [--keep N]     print what a retention rule would remove.
                                 There is no mode that deletes.

  --no-probe                     skip the prediction checks (documents and the
                                 load contract only). Faster, and proves less.
"""


def _flag(argv, name):
    if name in argv:
        argv.remove(name)
        return True
    return False


def _option(argv, name, default=None):
    if name not in argv:
        return default
    i = argv.index(name)
    if i + 1 < len(argv):
        value = argv[i + 1]
        del argv[i:i + 2]
        return value
    del argv[i:i + 1]
    return default


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("help", "-h", "--help"):
        print(USAGE)
        return 0 if argv else 2

    command = argv.pop(0)
    probe = not _flag(argv, "--no-probe")
    want_probe = _flag(argv, "--probe")
    dry_run = _flag(argv, "--dry-run")
    reason = _option(argv, "--reason")
    keep = _option(argv, "--keep", str(DEFAULT_KEEP))

    try:
        if command == "list":
            for line in list_lines(list_builds(probe=want_probe)):
                print(line)
            return 0

        if command == "verify":
            if not argv:
                print("verify needs a build id. "
                      "`python -m nba.release list` shows them.")
                return 2
            report = verify_build(argv[0], probe=probe, verbose=True)
            return 0 if report["ok"] else 1

        if command == "promote":
            if not argv:
                print("promote needs a build id. "
                      "`python -m nba.release list` shows them.")
                return 2
            promote(argv[0], reason=reason, probe=probe, verbose=True)
            return 0

        if command == "rollback":
            rollback(reason=reason, probe=probe, verbose=True)
            return 0

        if command == "prune":
            plan = prune_plan(keep=int(keep))
            if not dry_run:
                print("prune has no mode that deletes. Re-run it with "
                      "--dry-run to see what a retention rule would remove.")
                print("Removing a build needs the owner's explicit sign-off.")
                return 2
            for line in prune_lines(plan):
                print(line)
            return 0
    except ReleaseError as exc:
        print(str(exc))
        return 1

    print(USAGE)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
