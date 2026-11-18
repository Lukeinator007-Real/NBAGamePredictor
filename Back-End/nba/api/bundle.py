"""Artifact bundle loading. Loaded ONCE at startup, never per request."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .. import bundle_format, config, paths
from ..features.spec import default_spec
from ..features.state_store import verify_bundled_feature_spec
# The fingerprint VOCABULARY lives in `nba/provenance.py`, one level below both
# this loader and the trainer that writes a fingerprint. It used to live here,
# which made `nba/train/run_training.py` import the serving loader for five
# constants and a four-line file read: an upward dependency from the build side
# onto the process that answers users (round 2, regression 29). Every name is
# re-exported, so a caller that reads them off this module still works.
from ..provenance import (BUILD_ONLY_FINGERPRINT_FIELDS,  # noqa: F401
                          CHEAP_FINGERPRINT_FIELDS, DELTA_POINTER_KEY,
                          FP_ABSENT, FP_DRIFTED, FP_UNVERIFIABLE, FP_VERIFIED,
                          FINGERPRINT_KEY, FINGERPRINT_ROOTS,
                          FINGERPRINT_SCHEMA, KNOWN_FINGERPRINT_SCHEMAS,
                          fingerprint_state, read_delta_build, stat_fields,
                          utc_stamp)


class BundleError(RuntimeError):
    pass


#: Every file a bundle must contain for this loader to start it. These are the
#: pickle-free names and they are the only ones a fresh clone is expected to
#: hold: the three `.pkl` files that used to ship beside them are no longer
#: written and no longer tracked in git. Back-End/tests/test_suite_honesty.py
#: reads this tuple out of the source, so the suite's completeness check cannot
#: drift away from what the loader actually opens.
#:
#: feature_spec.json joined the list when the loader started READING it. Until
#: then the build wrote it, the offline replay harness verified against it, and
#: the one process that answers users did not look at it (round 2, section 8B).
REQUIRED_FILES = ("model.json", "team_state.json", "metadata.json",
                  "metrics.json", "feature_spec.json")

#: The superseded pickle bundle. NEVER READ. This tuple exists so the names are
#: declared in one place and can be refused by name, and so the suite can assert
#: that they have not crept back into REQUIRED_FILES.
#:
#: WHY THE READ PATH IS GONE (round 2, regression 33). Fourteen pickles entered
#: git history between the review rounds. `git rm` cleared the tree and the
#: index and not the object store, so `git show <sha>:...model.pkl` still
#: returns a live sklearn.pipeline opcode stream from any clone, and the owner
#: has decided not to rewrite history: a filter-repo would change every commit
#: SHA after the first pickle commit, and the review record in docs/reviews
#: cites about twenty of them, so purging 123 KB of the project's own weights
#: (which ship as JSON regardless) would invalidate the project's own evidence
#: trail for very little, since a host keeps unreachable objects fetchable for
#: a while anyway.
#:
#: So the other half is done instead, here: this loader has no unpickling
#: capability at all. A historical checkout plus a pickle on disk can no longer
#: produce an unpickle, because there is no code left to do it. That is a
#: stronger guarantee than a flag, which is why the path was deleted rather
#: than gated. The cost is real and is stated rather than hidden: a build made
#: before the text format existed can no longer be served by a pointer flip. No
#: such build is tracked, nothing writes one, and the one bundle `CURRENT`
#: names is text.
LEGACY_PICKLE_FILES = ("model.pkl", "calibrator.pkl", "team_state.pkl")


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
_LOAD_FAILURES = (OSError, EOFError, ValueError, KeyError, AttributeError,
                  ImportError, IndexError, TypeError)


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


# ---------------------------------------------------------------------------
# The data fingerprint.
# ---------------------------------------------------------------------------
# A bundle records, in metadata.json, what the input files looked like when it
# was trained (`nba.train.run_training.build_data_fingerprint`). This is the
# load-time half: it answers "is the data on disk still the data this model was
# built from", and it answers it in microseconds.
#
# WHAT IS CHECKED HERE, AND WHY ONLY THIS. The recorded fingerprint carries a
# SHA-256 and a row count per file as well as the size and the modification
# time. The hash is the decisive field and it is deliberately NOT recomputed
# here: the three files the model reads are about 346 MB, and the tree around
# them about 650 MB, so re-hashing them would add seconds to every single
# process start to re-derive a number that only changes when the file does.
# Size and modification time both come out of ONE `stat()` call per file, which
# reads no file content at all, and between them they catch every realistic
# change: an append, a re-export, a truncation, a replacement, a deletion.
#
# WHAT THAT MISSES, stated rather than implied. A content edit that preserves
# the byte count AND restores the original mtime is invisible to this check.
# The recorded hash is what settles that case, on demand and deliberately, by
# re-hashing with `python Back-End/scripts/data_manifest.py` and comparing
# against metadata.json, which is also what the warning text points at.
#
# A CHECKOUT WITH NO DATA IS NOT A CHANGED CHECKOUT. When a recorded file's
# whole root directory is absent, as it is on every CI runner and in every
# clone that has not been given the CSVs, there is nothing to compare and this
# says nothing. A file missing from a root that DOES exist is a real deletion
# and is reported.
#
# FALSE POSITIVES ARE EXPECTED AND SAID SO. Copying a file back from OneDrive,
# or restoring it from a backup, changes the modification time without changing
# a byte. That is why a time-only difference is reported in different words
# from a size difference, and why none of this refuses to load: a stale
# fingerprint must never stop the model answering the question it exists to
# answer. It warns, names the files, and gets out of the way.

def resolve_fingerprint_key(key, roots=None):
    """The real path a fingerprint key names, and the root it hangs off.

    A key is "<root>/<path below that root>", always with forward slashes, so a
    fingerprint written on Windows resolves anywhere else. Returns
    ``(None, None)`` when the first segment is not a root this loader knows.
    """
    table = dict(FINGERPRINT_ROOTS if roots is None else roots)
    head, _, rest = str(key).partition("/")
    base = table.get(head)
    if base is None or not rest:
        return None, None
    return Path(base).joinpath(*rest.split("/")), Path(base)


def check_data_fingerprint(meta, roots=None, updates_dir=None):
    """Compare the recorded input fingerprint against the data on disk now.

    Returns a list of plain sentences, EMPTY when everything agrees and empty
    when there is nothing to compare. Never raises and never refuses: a build
    made before the fingerprint existed carries no payload, so it loads in
    silence, which is the whole reason this returns a list instead of raising.
    """
    if not isinstance(meta, dict):
        return []
    fp = meta.get(FINGERPRINT_KEY)
    if not isinstance(fp, dict) or not fp:
        return []                      # a bundle from before this existed

    schema = fp.get("schema")
    if schema not in KNOWN_FINGERPRINT_SCHEMAS:
        return ["this build recorded its input data as " + repr(schema)
                + ", which this loader does not know how to compare, so the "
                  "inputs were NOT checked"]

    problems = []
    files = fp.get("files")
    if isinstance(files, dict):
        for key in sorted(files):
            want = files[key]
            if not isinstance(want, dict):
                continue
            if want.get("absent"):
                continue               # recorded as not present at build time
            path, root = resolve_fingerprint_key(key, roots)
            if path is None:
                problems.append(key + " was recorded by this build but its "
                                      "location is not one this loader knows, "
                                      "so it was not checked")
                continue
            if not root.is_dir():
                # The whole data root is absent, which is a checkout without
                # the inputs rather than a file someone changed. CI is exactly
                # this case, and every runner would otherwise print a drift
                # warning about data it was never given. Nothing to compare.
                continue
            try:
                got = stat_fields(path)
            except OSError as exc:
                problems.append(
                    key + " is recorded in this build's inputs but cannot be "
                    "read now (" + type(exc).__name__ + "): the model was "
                    "built from a file that is no longer there")
                continue

            try:
                recorded_bytes = int(want["bytes"]) if "bytes" in want else None
            except (TypeError, ValueError):
                # A hand-edited fingerprint. Say that it could not be read
                # rather than raising: this is provenance, and provenance must
                # never be the reason the model stops answering.
                problems.append(key + " records a size this loader cannot read "
                                + repr(want.get("bytes")) + ", so it was not "
                                                            "checked")
                continue

            if recorded_bytes is not None and recorded_bytes != got["bytes"]:
                problems.append(
                    key + " is " + f"{got['bytes']:,}" + " bytes now but was "
                    + f"{recorded_bytes:,}" + " bytes when this model was "
                    "built, so the model was trained on different data")
            elif ("mtime_utc" in want
                  and str(want["mtime_utc"]) != got["mtime_utc"]):
                problems.append(
                    key + " was modified at " + got["mtime_utc"] + " but this "
                    "model recorded " + str(want["mtime_utc"]) + "; the size is "
                    "unchanged, so this may be a re-copy of identical bytes "
                    "rather than new data")

    recorded_delta = fp.get(DELTA_POINTER_KEY)
    live_delta = read_delta_build(updates_dir)
    if (recorded_delta or None) != (live_delta or None):
        problems.append(
            "the staged delta overlay is " + repr(live_delta) + " now but was "
            + repr(recorded_delta) + " when this model was built, and a delta "
            "replaces base rows at gameId granularity")

    if problems:
        problems.append(
            "size and modification time are all that is checked at startup. To "
            "settle it on content, hash the files with `python Back-End/"
            "scripts/data_manifest.py` and compare against the sha256 values "
            "this build recorded in metadata.json, or retrain with `python -m "
            "nba.train.run_training`")
    return problems


def _no_text_bundle_error(build_id, d):
    """The refusal when a bundle has no text format. There is no fallback."""
    legacy = [n for n in LEGACY_PICKLE_FILES if (d / n).exists()]
    msg = ("bundle " + str(build_id) + " has no " + bundle_format.MODEL_FILE
           + " or " + bundle_format.STATE_FILE + ", which are the only serving "
           "format this project reads")
    if legacy:
        msg += (". It does hold " + ", ".join(legacy) + ", and those are NOT "
                "loaded: a pickle carries no checksum, nothing here can tell an "
                "intended bundle from an edited one, and unpickling executes "
                "whatever the file contains. The capability was removed from "
                "this loader rather than gated, so there is nothing to turn on")
    msg += (". Retrain with `python -m nba.train.run_training`, which writes "
            "the text bundle.")
    return BundleError(msg)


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
        # The text bundle is THE format, and the only one. It is checksummed, it
        # fails closed on a mismatch, and loading it executes no pickle. Nothing
        # writes the three `.pkl` files any more, none of them is tracked, and
        # as of this change nothing reads them either: see LEGACY_PICKLE_FILES
        # above for why the fallback was deleted rather than gated. CI runs the
        # bundle-gated tests on every pull request, so a swapped pickle used to
        # be code execution on the runner.
        text_bundle = ((d / bundle_format.MODEL_FILE).exists()
                       and (d / bundle_format.STATE_FILE).exists())
        self.format_warnings = []
        if not text_bundle:
            raise _no_text_bundle_error(self.build_id, d)
        card = bundle_format.read_model_card(d)
        self.model = card.as_pipeline()
        self.platt = card.as_calibrator()
        serving = bundle_format.read_serving_state(d)
        self.card = card
        self.bundle_format_used = "json"
        self.meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
        self.metrics = json.loads((d / "metrics.json").read_text(encoding="utf-8"))

        # THE BASELINE IS NOT OPTIONAL (round 2, the degradation matrix).
        #
        # With metrics.json replaced by `{}` the loader used to start, the
        # health probe used to pass, and the route used to fall back to a
        # hardcoded 0.55 which `_baseline_distance` then labelled
        # "always-pick-home holdout rate" and the UI printed as a measurement,
        # with every other holdout figure null beside it. A fabricated
        # measurement is worse than a missing one, and the honest place to stop
        # is here: a bundle that cannot say what the always-home rate was on
        # its own holdout cannot support the comparison the product is built
        # around, so it does not load.
        #
        # Deliberately narrow. Only `always_home` and `log_loss` are required,
        # because those two are what the serving path reads and prints; the
        # rest of the block is reported as null when absent, which is correct.
        hold = self.metrics.get("holdout") if isinstance(self.metrics, dict) else None
        if not isinstance(hold, dict):
            raise BundleError(
                "metrics.json carries no `holdout` block, so this bundle "
                "cannot say what the always-pick-home rate was on the games "
                "it was scored against. Every probability this model serves is "
                "shown against that rate, so there is nothing to show it "
                "against. Rebuild with `python -m nba.train.run_training`.")
        missing_metrics = [k for k in ("always_home", "log_loss")
                           if hold.get(k) is None]
        if missing_metrics:
            raise BundleError(
                "metrics.json holdout block is missing "
                + ", ".join(missing_metrics) + ", which the serving path reads "
                "and prints as a measured figure. Refusing to start rather "
                "than invent one. Rebuild with "
                "`python -m nba.train.run_training`.")

        # Is the data on disk still the data this model was built from? Cheap
        # and non-fatal. It used to be SILENT for a build that carries no
        # fingerprint, which made "no record exists" and "the record verifies"
        # byte-identical (round 2, regression 6). `data_provenance` is the
        # typed verdict that tells them apart, and an absent record now says so
        # out loud at load and on every route that reports the running process.
        self.data_fingerprint = self.meta.get(FINGERPRINT_KEY)
        self.data_warnings = check_data_fingerprint(self.meta)
        self.data_provenance = fingerprint_state(self.meta, self.data_warnings)
        for line in self.data_warnings:
            print("WARNING: " + line)
        if self.data_provenance["state"] == FP_ABSENT:
            print("WARNING: " + self.data_provenance["note"])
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
                f"{len(self.spec.names)}, so this bundle refuses to start")
        if list(self.meta["feature_names"]) != list(self.spec.names):
            raise BundleError("feature_names in metadata do not match the live "
                              "spec, so this bundle refuses to start")

        # The FULL spec comparison, not just the names (round 2, section 8B).
        #
        # Everything above this line checks the feature COUNT and the ordered
        # NAMES. `feature_spec.json` also carries each feature's null_policy,
        # prior, lo and hi, and `features/assemble.py` applies all four when it
        # builds a vector. So changing D_talent's prior from 0.0 to 5.0 in a
        # bundle passed every assertion this loader made while the deployed
        # model received different inputs from the ones it was fitted on, which
        # is the D1 defect class with a different cause. Reproduced before this
        # change on a scratch copy: the loader loaded it happily with an empty
        # `format_warnings`, and `verify_bundled_feature_spec` named the exact
        # field, "D_talent.prior: bundle 5.0, live spec 0.0".
        #
        # The comparison function was written, documented and tested, and
        # `nba/replay/harness.py` used it. This is the call that was missing.
        # It fails CLOSED, like the two checks above it and for the same
        # reason: a spec disagreement is not a degraded mode, it means the
        # feature builder and the model are not the same deployment.
        try:
            verify_bundled_feature_spec(d, self.spec)
        except ValueError as exc:
            raise BundleError(
                "the bundled feature spec does not match the live spec, so "
                "this bundle refuses to start: " + str(exc)) from exc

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
        raise BundleError("no artifacts/CURRENT, so no build is promoted; run "
                          "`python -m nba.train.run_training`")
    return StateBundle(ptr.read_text(encoding="utf-8").strip())
