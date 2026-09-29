"""Artifact bundle loading. Loaded ONCE at startup, never per request."""
from __future__ import annotations

import json
import pickle

import pandas as pd

from .. import config, paths
from ..features.spec import default_spec


class BundleError(RuntimeError):
    pass


class StateBundle:
    def __init__(self, build_id: str):
        self.build_id = build_id
        d = paths.ARTIFACTS / build_id
        if not d.exists():
            raise BundleError(f"artifact bundle not found: {d}")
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
