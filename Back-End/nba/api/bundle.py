"""Artifact bundle loading. Loaded ONCE at startup, never per request."""
from __future__ import annotations

import json
import pickle
import re

import pandas as pd

from .. import bundle_format, config, paths
from ..features.spec import default_spec


class BundleError(RuntimeError):
    pass


#: A build id is a directory name under artifacts/, never a path. Validating it
#: before joining stops a CURRENT file containing "../.." from loading pickles
#: from outside the artifacts tree, and turns a junk pointer into a BundleError
#: naming the pointer rather than a FileNotFoundError naming a path nobody meant.
BUILD_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")

#: Every exception class a half-copied, truncated or hand-edited bundle can
#: produce. All of them are re-raised as BundleError, because the API's 503
#: ModelNotLoaded path catches BundleError only: anything else became an HTML
#: 500 on every route, including /api/health, which is exactly backwards for
#: the most likely failure in a fresh clone (the pickles are gitignored).
_LOAD_FAILURES = (OSError, pickle.UnpicklingError, EOFError, ValueError,
                  KeyError, AttributeError, ImportError, IndexError, TypeError)


# ---------------------------------------------------------------------------
# Optional, forward-compatible JSON artifacts.
# ---------------------------------------------------------------------------
# Two artifacts are being added to the build by separate work: a realized
# backtest track record, and a probability-interval / bucket-coverage table.
# Neither is in any bundle on disk today, every bundle built before they land
# will never have them, and the exact filename each one ships under is not
# settled. So this loader does three things and no more:
#
#   * it looks for EVERY plausible filename, not one
#   * it also accepts the same payload as a top-level key inside metrics.json,
#     because "add it to metrics.json" is the other obvious landing spot and one
#     reviewer proposed exactly that
#   * it NEVER fails the bundle. A missing file is absence. A present but
#     unreadable or non-JSON file is recorded as a problem string and the
#     bundle still loads and still serves predictions, because a broken
#     track-record table is not a reason to stop answering the question the
#     model exists to answer.
#
#: Candidate filenames for the realized backtest track record.
TRACK_RECORD_FILES = ("track_record.json", "backtest_track_record.json",
                      "backtest.json", "realized.json",
                      "realized_track_record.json")

#: Candidate top-level keys for the same payload inside metrics.json.
TRACK_RECORD_KEYS = ("track_record", "backtest_track_record", "backtest",
                     "realized", "realized_track_record")

#: Candidate filenames for the probability-interval / bucket-coverage table.
COVERAGE_FILES = ("coverage.json", "bucket_coverage.json",
                  "interval_coverage.json", "intervals.json",
                  "probability_intervals.json", "buckets.json")

#: Candidate top-level keys for the same payload inside metrics.json.
COVERAGE_KEYS = ("coverage", "bucket_coverage", "interval_coverage",
                 "intervals", "probability_intervals", "buckets")

#: Every optional file this loader will open. Order is preference order.
OPTIONAL_JSON_FILES = TRACK_RECORD_FILES + COVERAGE_FILES


def _read_optional_json(path):
    """(parsed, None) or (None, problem_string). Never raises."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return None, (path.name + " could not be read ("
                      + type(exc).__name__ + ": " + str(exc) + ")")
    try:
        return json.loads(text), None
    except ValueError as exc:
        return None, path.name + " is not valid JSON (" + str(exc) + ")"


class StateBundle:
    def __init__(self, build_id: str):
        self.build_id = build_id
        if not BUILD_ID_RE.match(str(build_id or "")):
            raise BundleError(
                "artifacts/CURRENT does not name a build: " + repr(build_id))
        d = paths.ARTIFACTS / build_id
        if not d.exists():
            raise BundleError(f"artifact bundle not found: {d}")
        try:
            self._load(d)
        except BundleError:
            raise
        except _LOAD_FAILURES as e:
            raise BundleError(
                f"artifact bundle {build_id} is incomplete or unreadable "
                f"({type(e).__name__}: {e}); run "
                f"`python -m nba.train.run_training`") from e

    def _load(self, d):
        # Prefer the text bundle. It is checksummed, fails closed on a mismatch,
        # and loading it executes no pickle, which matters because the pickles
        # are tracked in git and CI runs the bundle-gated tests on pull requests:
        # a swapped pickle would otherwise have its code run on the runner.
        # The pickles stay readable so that older builds, and a pointer flip
        # back to one of them, keep working until every retained build has been
        # converted. Parity is measured at 1.665e-16 on the served probability.
        text_bundle = ((d / bundle_format.MODEL_FILE).exists()
                       and (d / bundle_format.STATE_FILE).exists())
        if text_bundle:
            card = bundle_format.read_model_card(d)
            self.model = card.as_pipeline()
            self.platt = card.as_calibrator()
            serving = bundle_format.read_serving_state(d)
            self.card = card
            self.bundle_format_used = "json"
        else:
            with open(d / "model.pkl", "rb") as f:
                self.model = pickle.load(f)
            with open(d / "calibrator.pkl", "rb") as f:
                self.platt = pickle.load(f)
            with open(d / "team_state.pkl", "rb") as f:
                serving = pickle.load(f)
            self.card = None
            self.bundle_format_used = "pickle"
        self.meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
        self.metrics = json.loads((d / "metrics.json").read_text(encoding="utf-8"))
        self.spec = default_spec()
        self.teams = serving["teams"]
        self.latest_season = serving["latest_season"]

        # Fail-fast contract: a shape or spec mismatch means the deployed model
        # and the deployed feature builder disagree. That is exactly the class of
        # defect that produced D1, so refuse to start rather than serve nonsense.
        lr = self.model.named_steps["logisticregression"]
        if lr.n_features_in_ != len(self.spec.names):
            raise BundleError(
                f"model expects {lr.n_features_in_} features but the spec declares "
                f"{len(self.spec.names)} -- refusing to start")
        if list(self.meta["feature_names"]) != list(self.spec.names):
            raise BundleError("feature_names in metadata do not match the live spec "
                              "-- refusing to start")

        # The routes and the explanation layer index these by feature name
        # outside any try, and the out-of-support check reads the same two
        # scaler dicts. A thin or hand-edited metadata.json must therefore fail
        # HERE, at load, not as a 500 on a user's first request.
        for key in ("model", "feature_names", "coefficients", "intercept",
                    "scaler_mean", "scaler_scale", "train_window", "state_as_of",
                    "notes"):
            if key not in self.meta:
                raise BundleError("metadata.json is missing the required key "
                                  + repr(key) + ", so this bundle refuses "
                                                "to start")
        want = set(self.spec.names)
        for key in ("scaler_mean", "scaler_scale", "coefficients"):
            got = set(self.meta[key] or {})
            if got != want:
                raise BundleError(
                    "metadata.json " + key + " covers " + str(sorted(got))
                    + " but the live spec declares " + str(sorted(want))
                    + ", so this bundle refuses to start")

        # Optional artifacts, last and non-fatally. See the block above: the
        # whole point of this is that an older bundle, which carries none of
        # them, loads and serves exactly as it does today.
        self.extras = {}
        self.extras_problems = {}
        try:
            for name in OPTIONAL_JSON_FILES:
                f = d / name
                if not f.exists():
                    continue
                obj, problem = _read_optional_json(f)
                if problem is not None:
                    self.extras_problems[name] = problem
                else:
                    self.extras[name] = obj
        except Exception as exc:          # a glob or stat failure is not fatal
            self.extras_problems["<scan>"] = (
                "the optional artifacts could not be scanned ("
                + type(exc).__name__ + ": " + str(exc) + ")")

        self._by_code = {}
        for tid, t in self.teams.items():
            self._by_code[str(t["team_name"]).upper()] = int(tid)
            self._by_code[f"{t['team_city']} {t['team_name']}".upper()] = int(tid)

    def find_extra(self, filenames=(), metrics_keys=(), meta_keys=()):
        """First present optional artifact, as (source, payload).

        Returns ``(None, None)`` when the bundle carries none of them, which is
        the expected answer for every bundle built before these artifacts
        existed. `source` names where the payload came from, so a caller can
        report which spelling it found rather than guessing.
        """
        for name in filenames:
            if name in getattr(self, "extras", {}):
                return name, self.extras[name]
        for key in metrics_keys:
            try:
                if isinstance(self.metrics, dict) and self.metrics.get(key) is not None:
                    return "metrics.json:" + key, self.metrics[key]
            except Exception:             # a hand-edited metrics.json
                continue
        for key in meta_keys:
            try:
                if isinstance(self.meta, dict) and self.meta.get(key) is not None:
                    return "metadata.json:" + key, self.meta[key]
            except Exception:
                continue
        return None, None

    def extra_problems(self, filenames=()):
        """Problem strings for the named files that are present but unreadable."""
        probs = getattr(self, "extras_problems", {}) or {}
        out = [probs[n] for n in filenames if n in probs]
        if "<scan>" in probs:
            out.append(probs["<scan>"])
        return out

    def resolve(self, code_or_name, alias_map=None):
        s = str(code_or_name).strip().upper()
        if alias_map and s.lower() in alias_map:
            s = alias_map[s.lower()].upper()
        if s in self._by_code:
            return self._by_code[s]
        for key, tid in self._by_code.items():
            if key.endswith(" " + s) or key == s:
                return tid
        return None


def load_current() -> StateBundle:
    ptr = paths.ARTIFACTS / "CURRENT"
    if not ptr.exists():
        raise BundleError("no artifacts/CURRENT -- run `python -m nba.train.run_training`")
    return StateBundle(ptr.read_text(encoding="utf-8").strip())
