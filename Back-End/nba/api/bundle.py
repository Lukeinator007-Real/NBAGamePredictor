"""Artifact bundle loading. Loaded ONCE at startup, never per request."""
from __future__ import annotations

import json
import pickle
import re

import pandas as pd

from .. import config, paths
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
        with open(d / "model.pkl", "rb") as f:
            self.model = pickle.load(f)
        with open(d / "calibrator.pkl", "rb") as f:
            self.platt = pickle.load(f)
        with open(d / "team_state.pkl", "rb") as f:
            serving = pickle.load(f)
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

        self._by_code = {}
        for tid, t in self.teams.items():
            self._by_code[str(t["team_name"]).upper()] = int(tid)
            self._by_code[f"{t['team_city']} {t['team_name']}".upper()] = int(tid)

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
