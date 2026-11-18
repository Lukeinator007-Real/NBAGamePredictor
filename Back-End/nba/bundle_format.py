"""Pickle-free text format for the serving bundle.

WHY THIS EXISTS

The serving bundle shipped three pickles: ``model.pkl``, ``calibrator.pkl`` and
``team_state.pkl``. Three reviewers in the 2026-11-17 round converged on the
same row (SUMMARY.md section 8, item 3; decision D5 in section 10), for three
separate reasons that one change closes together:

  1. A pickle is an arbitrary-code-execution surface. The files are committed so
     that CI can run the gated tests, which means a clone hands the reader three
     files that execute code on load.
  2. The bundle is coupled to the scikit-learn version that produced it.
     scikit-learn's cross-version unpickle check raises
     ``InconsistentVersionWarning``, not an error, so a stale pickle loads, warns
     nobody and serves subtly different numbers.
  3. There is no way to read what the model IS without executing it.

None of the three pickles is necessary. The shipped model is a standardised L2
logistic regression plus a Platt pair: nine coefficients, an intercept, a mean
and a scale per feature, and two Platt parameters. The serving state is thirty
rows of ints, floats, strings, bools and nulls. Both are plain data, and this
module stores them as plain data.

SCORING IS IMPLEMENTED HERE, NOT RECONSTRUCTED

The read path does NOT rebuild scikit-learn estimators. Scoring a standardised
logistic plus a Platt transform is a dot product and two sigmoids:

    z_raw = sum_j coef_j * (x_j - mean_j) / scale_j + intercept
    p_raw = sigmoid(z_raw)
    z_cal = log(c / (1 - c)),  c = clip(p_raw, LOGIT_CLIP, 1 - LOGIT_CLIP)
    p     = sigmoid(platt_a * z_cal + platt_b)

That is the whole model. Implementing it with numpy removes the scikit-learn
dependency and the execution surface in the same stroke. The middle step looks
redundant and is not: ``nba.train.train.apply_model`` calibrates on the CLIPPED
logit of the raw probability, so the served number is defined by that exact
sequence and this module reproduces the sequence rather than a tidier algebraic
equivalent of it.

The arithmetic here is written to mirror scikit-learn's own order of operations
(``StandardScaler.transform`` subtracts then divides in place;
``LogisticRegression.predict_proba`` dots with ``coef_.T``, adds ``intercept_``
and applies a two-branch sigmoid), so the two paths agree to floating-point
noise rather than merely to a tolerance someone chose. The measured agreement is
recorded in ``Back-End/tests/test_bundle_format.py``.

THE FILES

Two text files are written beside the pickles and nothing is deleted:

    model.json        the model card: coefficients, intercept, scaler, Platt pair
    team_state.json   the serving state: teams, rosters, vintage blocks

Both use one envelope:

    {
      "format": "nba-serving-bundle",
      "format_version": 1,
      "kind": "model_card" | "serving_state",
      "build_id": "20261118T162425Z_c08071d",
      "integrity": {"algorithm": "sha256", "payload_sha256": "..."},
      "payload": { ... }
    }

``format_version`` is the point of the envelope: a future format change is
detectable by a reader that predates it, and this reader refuses a version it
does not know instead of guessing. ``payload_sha256`` is taken over the
canonical form of ``payload`` alone, so truncation, a swapped payload or a hand
edit fails closed rather than loading with a warning nobody reads.

Output is strict JSON. Python's ``json`` writes bare ``NaN`` and ``Infinity``
tokens, which no other language's parser accepts, and the serving state carries
NaN legitimately (season-to-date net rating before it is defined). So
non-finite floats are written as ``{"$nonfinite": "nan"}`` and the writer runs
with ``allow_nan`` False: anything this module emits parses anywhere.

FLOAT PRECISION

Nothing is rounded here. ``json`` writes a float as ``repr``, which is the
shortest decimal string that reads back to the identical double, so the round
trip is bit exact, not approximate. That matters because the stored roster IS a
train/serve parity knob: ``state_store.ROSTER_ROUND_DP`` was raised to 6 because
2 and 3 decimal places moved served talent by 2.90e-4, which is 290 times the
parity tolerance. This format must never be the thing that reintroduces that,
so it stores what it is given, exactly, and the tests pin it.

CLI

    python -m nba.bundle_format convert [BUILD_ID_OR_DIR] [DEST_DIR]
    python -m nba.bundle_format check   [BUILD_ID_OR_DIR]

``convert`` reads an existing pickled bundle and writes the two text files
beside it (or into DEST_DIR). It is one command, it is idempotent, and it
deletes nothing. ``check`` loads the text files, verifies their checksums and
their agreement with each other, and scores one fixed vector, so the bundle can
be trusted without starting the API.

``pickle`` is imported INSIDE the conversion function, never at module scope.
The read path in this module cannot unpickle anything, and
``grep -n "^import pickle" nba/bundle_format.py`` says so.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import paths

#: Format marker written into every file this module produces.
FORMAT = "nba-serving-bundle"

#: Bump this when the layout of a payload changes in a way an older reader
#: cannot handle. A reader refuses an unknown version rather than guessing, so
#: the bump is the detection mechanism the brief asked for.
FORMAT_VERSION = 1

#: The two document kinds, and the file each is written to.
KIND_MODEL = "model_card"
KIND_STATE = "serving_state"
MODEL_FILE = "model.json"
STATE_FILE = "team_state.json"

#: Pickled names, read by the converter only.
PICKLED_MODEL_FILE = "model.pkl"
PICKLED_CALIBRATOR_FILE = "calibrator.pkl"
PICKLED_STATE_FILE = "team_state.pkl"

# ---------------------------------------------------------------------------
# The size budget.
# ---------------------------------------------------------------------------
# One of four numeric guards a reviewer counted and found three of missing. The
# bundle is loaded WHOLE at process start and held in memory for the life of
# the server, so its size is a startup-latency and a memory budget, not a disk
# one. It also catches the accident that actually happens: a pickle, a CSV or a
# per-game prediction dump landing in the build directory because a new
# artifact was written to the bundle path rather than beside it.
#
# THE NUMBERS, and where they come from. The five builds on disk measure 3 KiB,
# 145 KiB, 145 KiB, 145 KiB and 209 KiB; the largest single file is a 133 KiB
# team_state.json. The ceilings below are 8 MiB for the directory and 4 MiB for
# any one file, which is about 39 times the largest build today. That headroom
# is deliberate and sized against the largest planned addition: persisting the
# per-game holdout predictions is 4,913 rows of game id, season, outcome and
# two probabilities, which is a few hundred kilobytes. So the budget cannot be
# tripped by any planned work and can only be tripped by a mistake, which is
# what a guard at this altitude is for.
MAX_BUNDLE_BYTES = 8 * 1024 * 1024
MAX_BUNDLE_FILE_BYTES = 4 * 1024 * 1024


def bundle_size_report(src=None) -> dict:
    """Measure one build against the size budget. Reads no file's contents."""
    src_dir = Path(src) if src is not None else resolve_bundle_dir(None)
    files = {}
    total = 0
    for f in sorted(src_dir.iterdir()):
        if not f.is_file():
            continue
        size = f.stat().st_size
        files[f.name] = size
        total += size
    oversized = sorted(n for n, s in files.items() if s > MAX_BUNDLE_FILE_BYTES)
    over_total = total > MAX_BUNDLE_BYTES
    ok = not oversized and not over_total
    if ok:
        summary = (f"{total / 1024:.0f} KiB in {len(files)} files, within the "
                   f"{MAX_BUNDLE_BYTES / 1024 / 1024:.0f} MiB budget")
    else:
        parts = []
        if over_total:
            parts.append(f"the bundle is {total / 1024 / 1024:.2f} MiB against "
                         f"a {MAX_BUNDLE_BYTES / 1024 / 1024:.0f} MiB ceiling")
        for name in oversized:
            parts.append(f"{name} is {files[name] / 1024 / 1024:.2f} MiB "
                         f"against a "
                         f"{MAX_BUNDLE_FILE_BYTES / 1024 / 1024:.0f} MiB "
                         f"per-file ceiling")
        summary = "; ".join(parts)
    return {"bundle": str(src_dir), "ok": ok, "bytes": total,
            "files": files, "oversized_files": oversized,
            "over_total": over_total, "summary": summary,
            "max_bundle_bytes": MAX_BUNDLE_BYTES,
            "max_file_bytes": MAX_BUNDLE_FILE_BYTES}


#: Clip applied to the raw probability before the Platt logit. This is
#: ``nba.train.train._logit``'s clip and it is part of the served number's
#: definition, so it is stored in the file rather than assumed by the reader.
LOGIT_CLIP = 1e-6

#: Tag object used for a non-finite float, so output stays strict JSON.
NONFINITE_KEY = "$nonfinite"
_NONFINITE_NAMES = {"nan": float("nan"), "inf": float("inf"), "-inf": float("-inf")}

#: Keys of the serving state that are dicts keyed by integer team id. JSON
#: object keys are always strings, so these two are stored as ARRAYS and rebuilt
#: as int-keyed dicts on read. Everything else in the state is carried verbatim,
#: including keys added after this module was written.
_STATE_TEAM_KEY = "teams"
_STATE_UNAVAILABLE_KEY = "unavailable"


class BundleFormatError(ValueError):
    """A bundle file is absent, malformed, truncated, or of an unknown version.

    Deliberately a ``ValueError``. ``nba.api.bundle._LOAD_FAILURES`` already
    lists ``ValueError``, so once the serving path reads this format a malformed
    text bundle becomes a ``BundleError``, which is what ``api/app.py`` catches
    to return the designed 503 ``ModelNotLoaded`` instead of an HTML 500.
    """


# ---------------------------------------------------------------------------
# Non-finite-safe JSON encoding.
# ---------------------------------------------------------------------------

def encode_values(obj):
    """Recursively make `obj` strict-JSON writable, losing nothing.

    Non-finite floats become ``{"$nonfinite": "nan" | "inf" | "-inf"}``. Numpy
    scalars become their Python equivalents, because a future state builder
    returning ``np.float64`` must not produce a file this module cannot write.
    Tuples become lists, JSON having no tuple. Nothing else is touched, and no
    float is rounded.
    """
    if isinstance(obj, dict):
        out = {}
        for key, value in obj.items():
            if not isinstance(key, str):
                raise BundleFormatError(
                    "cannot store a JSON object with the non-string key "
                    + repr(key) + "; an int-keyed mapping must be stored as an "
                    "array of records instead")
            out[key] = encode_values(value)
        return out
    if isinstance(obj, (list, tuple)):
        return [encode_values(v) for v in obj]
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        value = float(obj)
        if math.isnan(value):
            return {NONFINITE_KEY: "nan"}
        if math.isinf(value):
            return {NONFINITE_KEY: "inf" if value > 0 else "-inf"}
        return value
    if obj is None or isinstance(obj, str):
        return obj
    raise BundleFormatError(
        "cannot store a value of type " + type(obj).__name__
        + " in a text bundle; the serving bundle must be plain data")


def decode_values(obj):
    """Inverse of `encode_values`: restore non-finite floats in place."""
    if isinstance(obj, dict):
        if len(obj) == 1 and NONFINITE_KEY in obj:
            name = obj[NONFINITE_KEY]
            if name not in _NONFINITE_NAMES:
                raise BundleFormatError(
                    "unknown non-finite marker " + repr(name)
                    + "; expected one of " + ", ".join(sorted(_NONFINITE_NAMES)))
            return _NONFINITE_NAMES[name]
        return {k: decode_values(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [decode_values(v) for v in obj]
    return obj


def _canonical(payload) -> str:
    """The byte-stable form a checksum is taken over."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False)


def payload_checksum(encoded_payload) -> str:
    """sha256 of the canonical form of an already-encoded payload."""
    return hashlib.sha256(_canonical(encoded_payload).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Envelope.
# ---------------------------------------------------------------------------

def build_envelope(kind: str, payload, build_id=None) -> dict:
    """Wrap a payload in the versioned, checksummed envelope."""
    encoded = encode_values(payload)
    return {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "kind": kind,
        "build_id": None if build_id is None else str(build_id),
        "integrity": {"algorithm": "sha256",
                      "payload_sha256": payload_checksum(encoded)},
        "payload": encoded,
    }


def _read_json(path: Path):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise BundleFormatError(
            "cannot read " + str(path) + " (" + type(exc).__name__ + ": "
            + str(exc) + "); run `python -m nba.bundle_format convert` to write "
            "the text bundle, or `python -m nba.train.run_training` to make one")\
            from exc
    if not text.strip():
        raise BundleFormatError(str(path) + " is empty")
    try:
        return json.loads(text)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise BundleFormatError(
            str(path) + " is not valid JSON, so it is truncated or corrupt ("
            + type(exc).__name__ + ": " + str(exc) + ")") from exc


def open_envelope(doc, kind: str, source="<memory>", verify_checksum=True):
    """Validate an envelope and return its decoded payload.

    Every failure mode a half-copied, hand-edited or future-version file can
    present raises ``BundleFormatError`` naming the file and the problem. None of
    them is allowed to surface as a ``KeyError`` or a ``TypeError`` from inside
    the serving path.
    """
    if not isinstance(doc, dict):
        raise BundleFormatError(
            str(source) + " holds a JSON " + type(doc).__name__
            + " where a bundle document object was expected")

    got_format = doc.get("format")
    if got_format != FORMAT:
        raise BundleFormatError(
            str(source) + " is not a " + FORMAT + " file (format is "
            + repr(got_format) + ")")

    version = doc.get("format_version")
    if not isinstance(version, int) or isinstance(version, bool):
        raise BundleFormatError(
            str(source) + " has a non-integer format_version " + repr(version))
    if version != FORMAT_VERSION:
        direction = "newer" if version > FORMAT_VERSION else "older"
        raise BundleFormatError(
            str(source) + " is format_version " + str(version) + ", which is "
            + direction + " than this reader's version " + str(FORMAT_VERSION)
            + "; refusing to guess at its layout")

    if doc.get("kind") != kind:
        raise BundleFormatError(
            str(source) + " is a " + repr(doc.get("kind")) + " document but a "
            + repr(kind) + " document was expected")

    if "payload" not in doc:
        raise BundleFormatError(str(source) + " has no payload")
    encoded = doc["payload"]
    if not isinstance(encoded, dict):
        raise BundleFormatError(
            str(source) + " has a payload of type " + type(encoded).__name__
            + " where an object was expected")

    if verify_checksum:
        integrity = doc.get("integrity") or {}
        if not isinstance(integrity, dict):
            raise BundleFormatError(str(source) + " has a malformed integrity block")
        recorded = integrity.get("payload_sha256")
        if recorded is None:
            raise BundleFormatError(
                str(source) + " carries no payload_sha256, so it cannot be "
                "verified; rewrite it with `python -m nba.bundle_format convert`")
        algorithm = integrity.get("algorithm", "sha256")
        if algorithm != "sha256":
            raise BundleFormatError(
                str(source) + " records an unsupported checksum algorithm "
                + repr(algorithm))
        actual = payload_checksum(encoded)
        if actual != recorded:
            raise BundleFormatError(
                str(source) + " failed its checksum: recorded "
                + str(recorded)[:16] + ", computed " + actual[:16]
                + ". The file has been truncated, edited or swapped; rewrite it "
                "with `python -m nba.bundle_format convert`")

    return decode_values(encoded), doc.get("build_id")


def _write_text_atomically(path: Path, text: str) -> Path:
    """Write via a temp file in the same directory, then replace.

    A half-written bundle file is the failure this avoids: a reader that arrives
    mid-write sees either the old file or the new one, never a truncated one.
    """
    path = Path(path)
    paths.assert_writable(path)
    paths.ensure_dir(path.parent)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
    return path


def write_document(path, kind: str, payload, build_id=None) -> Path:
    """Serialise one document to `path`. Returns the path written."""
    doc = build_envelope(kind, payload, build_id=build_id)
    text = json.dumps(doc, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    return _write_text_atomically(Path(path), text)


# ---------------------------------------------------------------------------
# Scoring: sigmoid and logit, matched to the paths they replace.
# ---------------------------------------------------------------------------

def sigmoid(z):
    """Two-branch logistic, the same split ``scipy.special.expit`` uses.

    ``1 / (1 + exp(-z))`` overflows for strongly negative z; the branch below
    does not, and it is what the estimator being replaced computed.
    """
    z = np.asarray(z, dtype=np.float64)
    out = np.empty_like(z)
    pos = z >= 0
    out[pos] = 1.0 / (1.0 + np.exp(-z[pos]))
    e = np.exp(z[~pos])
    out[~pos] = e / (1.0 + e)
    return out


def clipped_logit(p, clip: float = LOGIT_CLIP):
    """``nba.train.train._logit``: clip to [clip, 1 - clip], then log odds."""
    c = np.clip(np.asarray(p, dtype=np.float64), clip, 1.0 - clip)
    return np.log(c / (1.0 - c))


# ---------------------------------------------------------------------------
# The model card.
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class LinearModelCard:
    """A standardised logistic regression plus an optional Platt pair, as data.

    Everything needed to score is here and nothing else is. There is no
    estimator to reconstruct, no scikit-learn import on this path, and no code
    in the file it came from.
    """

    feature_names: tuple
    coefficients: dict
    intercept: float
    scaler_mean: dict
    scaler_scale: dict
    platt_a: float = None
    platt_b: float = None
    build_id: str = None
    model_name: str = None
    created_utc: str = None
    logit_clip: float = LOGIT_CLIP
    positive_class: int = 1
    provenance: dict = field(default_factory=dict)

    # Vectors in feature order, cached once. Frozen dataclass, so set through
    # object.__setattr__; these are derived, not independent state.
    def __post_init__(self):
        names = tuple(str(n) for n in self.feature_names)
        if not names:
            raise BundleFormatError("a model card must name at least one feature")
        if len(set(names)) != len(names):
            raise BundleFormatError("the model card repeats a feature name")
        object.__setattr__(self, "feature_names", names)

        for label, mapping in (("coefficients", self.coefficients),
                               ("scaler_mean", self.scaler_mean),
                               ("scaler_scale", self.scaler_scale)):
            if not isinstance(mapping, dict):
                raise BundleFormatError(
                    "the model card's " + label + " is a "
                    + type(mapping).__name__ + " where an object was expected")
            missing = [n for n in names if n not in mapping]
            extra = [k for k in mapping if k not in names]
            if missing or extra:
                raise BundleFormatError(
                    "the model card's " + label + " covers "
                    + str(sorted(mapping)) + " but its feature_names declare "
                    + str(sorted(names)) + ", so it refuses to load")

        coef = np.array([float(self.coefficients[n]) for n in names], dtype=np.float64)
        mean = np.array([float(self.scaler_mean[n]) for n in names], dtype=np.float64)
        scale = np.array([float(self.scaler_scale[n]) for n in names], dtype=np.float64)
        intercept = float(self.intercept)

        for label, vector in (("coefficients", coef), ("scaler_mean", mean),
                              ("scaler_scale", scale)):
            bad = [names[i] for i in range(len(names)) if not math.isfinite(vector[i])]
            if bad:
                raise BundleFormatError(
                    "the model card's " + label + " is not finite for "
                    + str(bad) + ", so it refuses to load")
        if not math.isfinite(intercept):
            raise BundleFormatError("the model card's intercept is not finite")

        zero = [names[i] for i in range(len(names)) if scale[i] == 0.0]
        if zero:
            raise BundleFormatError(
                "the model card's scaler_scale is zero for " + str(zero)
                + ", which would divide by zero at scoring time; a real "
                "StandardScaler stores 1.0 for a zero-variance feature")

        has_a = self.platt_a is not None
        has_b = self.platt_b is not None
        if has_a != has_b:
            raise BundleFormatError(
                "the model card has one Platt parameter but not the other; "
                "calibration is the pair (a, b) or nothing")
        if has_a:
            a, b = float(self.platt_a), float(self.platt_b)
            if not (math.isfinite(a) and math.isfinite(b)):
                raise BundleFormatError(
                    "the model card's Platt parameters are not finite")
            object.__setattr__(self, "platt_a", a)
            object.__setattr__(self, "platt_b", b)

        clip = float(self.logit_clip)
        if not (0.0 < clip < 0.5):
            raise BundleFormatError(
                "the model card's logit_clip is " + repr(self.logit_clip)
                + ", which is outside (0, 0.5)")
        object.__setattr__(self, "logit_clip", clip)

        if int(self.positive_class) != 1:
            raise BundleFormatError(
                "the model card's positive_class is "
                + repr(self.positive_class) + "; this format stores the "
                "probability of class 1 and nothing else")
        object.__setattr__(self, "positive_class", 1)
        object.__setattr__(self, "intercept", intercept)
        object.__setattr__(self, "_coef", coef)
        object.__setattr__(self, "_mean", mean)
        object.__setattr__(self, "_scale", scale)

    # -- shape helpers ------------------------------------------------------

    @property
    def n_features(self) -> int:
        return len(self.feature_names)

    @property
    def has_calibrator(self) -> bool:
        return self.platt_a is not None

    def _matrix(self, X) -> np.ndarray:
        a = np.array(X, dtype=np.float64, copy=True)
        if a.ndim == 1:
            a = a.reshape(1, -1)
        if a.ndim != 2:
            raise BundleFormatError(
                "a feature matrix must be 1 or 2 dimensional, got "
                + str(a.ndim) + " dimensions")
        if a.shape[1] != self.n_features:
            raise BundleFormatError(
                "this model expects " + str(self.n_features) + " features but "
                "was given " + str(a.shape[1]))
        return a

    # -- scoring ------------------------------------------------------------

    def decision_function(self, X) -> np.ndarray:
        """Raw log odds, before calibration.

        The order of operations mirrors ``StandardScaler.transform`` followed by
        ``LogisticRegression.decision_function``, deliberately: it is what keeps
        this path and the estimator it replaces agreeing to the last few bits.
        """
        Xs = self._matrix(X)
        Xs -= self._mean
        Xs /= self._scale
        scores = np.dot(Xs, self._coef.reshape(-1, 1)) + np.array([self.intercept])
        return scores.ravel()

    def predict_proba_raw(self, X) -> np.ndarray:
        """Uncalibrated P(class 1), one value per row."""
        return sigmoid(self.decision_function(X))

    def calibrate(self, p_raw) -> np.ndarray:
        """Apply the Platt pair to raw probabilities. Identity when absent."""
        p = np.asarray(p_raw, dtype=np.float64)
        if not self.has_calibrator:
            return p.copy()
        z = clipped_logit(p, self.logit_clip)
        return sigmoid(self.platt_a * z + self.platt_b)

    def predict_proba(self, X) -> np.ndarray:
        """Calibrated P(home win), one value per row. The served number."""
        return self.calibrate(self.predict_proba_raw(X))

    def predict_one(self, x) -> float:
        """Calibrated P(home win) for a single feature vector, as a float."""
        return float(self.predict_proba(x)[0])

    def contribution_vector(self, x) -> dict:
        """Per-feature log-odds contributions, ``coef_j * (x_j - mean_j) / sd_j``.

        Provided so a consumer never has to reach back into a metadata dict for
        the same three vectors. ``nba.explain.contributions`` computes exactly
        this from ``metadata.json`` today; this is the same algebra over the same
        numbers, kept here so the card is self-sufficient.
        """
        row = self._matrix(x)[0]
        scaled = (row - self._mean) / self._scale
        return {n: float(self._coef[i] * scaled[i])
                for i, n in enumerate(self.feature_names)}

    # -- serialisation ------------------------------------------------------

    def to_payload(self) -> dict:
        calibration = None
        if self.has_calibrator:
            calibration = {"kind": "platt", "a": self.platt_a, "b": self.platt_b}
        names = self.feature_names
        return {
            "model": self.model_name,
            "created_utc": self.created_utc,
            "positive_class": self.positive_class,
            "scoring": (
                "p_raw = sigmoid(sum_j coef_j * (x_j - scaler_mean_j) / "
                "scaler_scale_j + intercept); z = log(c / (1 - c)) with "
                "c = clip(p_raw, logit_clip, 1 - logit_clip); "
                "p = sigmoid(calibration.a * z + calibration.b)"),
            "logit_clip": self.logit_clip,
            "feature_names": list(self.feature_names),
            "feature_count": self.n_features,
            "coefficients": {n: float(self.coefficients[n]) for n in names},
            "intercept": self.intercept,
            "scaler_mean": {n: float(self.scaler_mean[n]) for n in names},
            "scaler_scale": {n: float(self.scaler_scale[n]) for n in names},
            "calibration": calibration,
            "provenance": dict(self.provenance or {}),
        }

    @classmethod
    def from_payload(cls, payload, build_id=None, source="<memory>"):
        if not isinstance(payload, dict):
            raise BundleFormatError(
                str(source) + " holds a model card payload of type "
                + type(payload).__name__)
        for key in ("feature_names", "coefficients", "intercept",
                    "scaler_mean", "scaler_scale"):
            if key not in payload:
                raise BundleFormatError(
                    str(source) + " is missing the required model card key "
                    + repr(key) + ", so this bundle refuses to load")
        names = payload["feature_names"]
        if not isinstance(names, list):
            raise BundleFormatError(
                str(source) + " has feature_names of type "
                + type(names).__name__ + " where a list was expected")

        calibration = payload.get("calibration")
        platt_a = platt_b = None
        if calibration is not None:
            if not isinstance(calibration, dict):
                raise BundleFormatError(
                    str(source) + " has a calibration block of type "
                    + type(calibration).__name__)
            kind = calibration.get("kind", "platt")
            if kind != "platt":
                raise BundleFormatError(
                    str(source) + " declares calibration kind " + repr(kind)
                    + ", which this reader cannot apply")
            if "a" not in calibration or "b" not in calibration:
                raise BundleFormatError(
                    str(source) + " has a Platt block without both a and b")
            platt_a = calibration["a"]
            platt_b = calibration["b"]

        declared = payload.get("feature_count")
        if declared is not None and int(declared) != len(names):
            raise BundleFormatError(
                str(source) + " declares feature_count " + str(declared)
                + " but lists " + str(len(names)) + " feature names")

        try:
            return cls(
                feature_names=tuple(names),
                coefficients=payload["coefficients"],
                intercept=payload["intercept"],
                scaler_mean=payload["scaler_mean"],
                scaler_scale=payload["scaler_scale"],
                platt_a=platt_a,
                platt_b=platt_b,
                build_id=build_id,
                model_name=payload.get("model"),
                created_utc=payload.get("created_utc"),
                logit_clip=payload.get("logit_clip", LOGIT_CLIP),
                positive_class=payload.get("positive_class", 1),
                provenance=payload.get("provenance") or {},
            )
        except BundleFormatError:
            raise
        except (TypeError, ValueError) as exc:
            raise BundleFormatError(
                str(source) + " holds a model card this reader cannot use ("
                + type(exc).__name__ + ": " + str(exc) + ")") from exc

    # -- drop-in views for the code that used the estimators ----------------

    def as_pipeline(self):
        """An object with the surface ``api/app.py`` already calls on the model.

        ``predict_proba(X) -> (n, 2)`` and
        ``named_steps["logisticregression"].n_features_in_`` both behave as the
        scikit-learn pipeline did, so the serving path and its fail-fast feature
        count contract need no change beyond where the object comes from.
        """
        return _PipelineView(self)

    def as_calibrator(self):
        """The Platt view, or None. Mirrors the calibrator the explain layer reads.

        ``nba.explain.contributions`` takes ``platt.coef_[0][0]`` and
        ``platt.intercept_[0]``; both are present here, as plain numpy arrays
        holding the two stored numbers.
        """
        return None if not self.has_calibrator else _PlattView(self)


class _ScalerView:
    """``mean_`` and ``scale_``, for code that read them off the scaler."""

    def __init__(self, card):
        self.mean_ = card._mean.copy()
        self.scale_ = card._scale.copy()
        self.n_features_in_ = card.n_features
        self.feature_names_in_ = np.array(card.feature_names, dtype=object)
        self.with_mean = True
        self.with_std = True

    def transform(self, X):
        Xs = np.array(X, dtype=np.float64, copy=True)
        if Xs.ndim == 1:
            Xs = Xs.reshape(1, -1)
        Xs -= self.mean_
        Xs /= self.scale_
        return Xs


class _LogisticView:
    """``coef_``, ``intercept_``, ``classes_``, ``n_features_in_``."""

    def __init__(self, card):
        self._card = card
        self.coef_ = card._coef.reshape(1, -1).copy()
        self.intercept_ = np.array([card.intercept], dtype=np.float64)
        self.classes_ = np.array([0, 1])
        self.n_features_in_ = card.n_features
        self.feature_names_in_ = np.array(card.feature_names, dtype=object)

    def decision_function(self, X):
        """Log odds from ALREADY SCALED rows, as the estimator's method did."""
        Xs = np.array(X, dtype=np.float64, copy=True)
        if Xs.ndim == 1:
            Xs = Xs.reshape(1, -1)
        scores = np.dot(Xs, self.coef_.T) + self.intercept_
        return scores.ravel()

    def predict_proba(self, X):
        p = sigmoid(self.decision_function(X))
        return np.vstack([1.0 - p, p]).T


class _PipelineView:
    """Scaler plus logistic, with the pipeline surface the serving path uses."""

    def __init__(self, card):
        self.card = card
        self.named_steps = {"standardscaler": _ScalerView(card),
                            "logisticregression": _LogisticView(card)}
        self.n_features_in_ = card.n_features
        self.feature_names_in_ = np.array(card.feature_names, dtype=object)

    def predict_proba(self, X):
        p = self.card.predict_proba_raw(X)
        return np.vstack([1.0 - p, p]).T

    def decision_function(self, X):
        return self.card.decision_function(X)

    def __repr__(self):
        return ("<pickle-free logistic pipeline, " + str(self.n_features_in_)
                + " features, build " + str(self.card.build_id) + ">")


class _PlattView:
    """The calibrator surface: ``predict_proba`` on a column of raw logits."""

    def __init__(self, card):
        self.card = card
        self.coef_ = np.array([[card.platt_a]], dtype=np.float64)
        self.intercept_ = np.array([card.platt_b], dtype=np.float64)
        self.classes_ = np.array([0, 1])
        self.n_features_in_ = 1

    def decision_function(self, Z):
        z = np.asarray(Z, dtype=np.float64)
        if z.ndim == 1:
            z = z.reshape(-1, 1)
        if z.ndim != 2 or z.shape[1] != 1:
            raise BundleFormatError(
                "the calibrator takes one raw logit per row, got shape "
                + str(np.shape(Z)))
        scores = np.dot(z, self.coef_.T) + self.intercept_
        return scores.ravel()

    def predict_proba(self, Z):
        p = sigmoid(self.decision_function(Z))
        return np.vstack([1.0 - p, p]).T

    def __repr__(self):
        return ("<pickle-free Platt calibrator a=" + repr(self.card.platt_a)
                + " b=" + repr(self.card.platt_b) + ">")


# ---------------------------------------------------------------------------
# Model card: from the fitted estimators, and to and from disk.
# ---------------------------------------------------------------------------

def model_card_from_estimators(model, platt, build_id=None, feature_names=None,
                               model_name=None, created_utc=None,
                               provenance=None) -> LinearModelCard:
    """Read a fitted pipeline and Platt estimator into a plain card.

    `model` is the ``make_pipeline(StandardScaler(), LogisticRegression())``
    that ``nba.train.train.fit_fold`` returns, and `platt` is its calibrator or
    None. Nothing about the estimators is kept: the card holds numbers.

    Every assumption this format makes about the estimators is CHECKED here,
    because the conversion is the only moment at which a mismatch is cheap to
    find: a scaler that is not centring, a multinomial fit, or a class ordering
    that flips which column is the home win would all make a silently wrong
    text bundle.
    """
    try:
        steps = model.named_steps
        scaler = steps["standardscaler"]
        lr = steps["logisticregression"]
    except (AttributeError, KeyError, TypeError) as exc:
        raise BundleFormatError(
            "the fitted model is not a StandardScaler plus LogisticRegression "
            "pipeline, so it cannot be stored as a linear model card ("
            + type(exc).__name__ + ": " + str(exc) + ")") from exc

    if not getattr(scaler, "with_mean", True) or not getattr(scaler, "with_std", True):
        raise BundleFormatError(
            "this format stores a centring and scaling StandardScaler; the "
            "fitted one has with_mean=" + repr(getattr(scaler, "with_mean", None))
            + " with_std=" + repr(getattr(scaler, "with_std", None)))

    coef = np.asarray(lr.coef_, dtype=np.float64)
    if coef.ndim != 2 or coef.shape[0] != 1:
        raise BundleFormatError(
            "this format stores a binary logistic regression; the fitted one "
            "has coef_ of shape " + str(coef.shape))
    classes = list(np.asarray(getattr(lr, "classes_", [0, 1])).tolist())
    if classes != [0, 1]:
        raise BundleFormatError(
            "the fitted model's classes_ are " + str(classes) + ", not [0, 1], "
            "so the probability column this format stores would not be the "
            "home win")

    names = tuple(feature_names) if feature_names is not None else None
    if names is None:
        stored = getattr(lr, "feature_names_in_", None)
        if stored is None:
            raise BundleFormatError(
                "feature_names must be given: the fitted estimator carries none, "
                "and a card whose coefficients are not named is not readable")
        names = tuple(str(n) for n in stored)
    if len(names) != coef.shape[1]:
        raise BundleFormatError(
            "the fitted model has " + str(coef.shape[1]) + " coefficients but "
            + str(len(names)) + " feature names were given")

    mean = np.asarray(scaler.mean_, dtype=np.float64)
    scale = np.asarray(scaler.scale_, dtype=np.float64)
    if mean.shape != (len(names),) or scale.shape != (len(names),):
        raise BundleFormatError(
            "the scaler covers " + str(mean.shape) + " features but "
            + str(len(names)) + " feature names were given")

    platt_a = platt_b = None
    if platt is not None:
        try:
            pa = np.asarray(platt.coef_, dtype=np.float64)
            pb = np.asarray(platt.intercept_, dtype=np.float64)
        except (AttributeError, TypeError, ValueError) as exc:
            raise BundleFormatError(
                "the calibrator does not expose coef_ and intercept_ ("
                + type(exc).__name__ + ": " + str(exc) + ")") from exc
        if pa.size != 1 or pb.size != 1:
            raise BundleFormatError(
                "a Platt calibrator is one coefficient and one intercept; this "
                "one has " + str(pa.size) + " and " + str(pb.size))
        pclasses = list(np.asarray(getattr(platt, "classes_", [0, 1])).tolist())
        if pclasses != [0, 1]:
            raise BundleFormatError(
                "the calibrator's classes_ are " + str(pclasses) + ", not [0, 1]")
        platt_a = float(pa.reshape(-1)[0])
        platt_b = float(pb.reshape(-1)[0])

    return LinearModelCard(
        feature_names=names,
        coefficients={n: float(coef[0][i]) for i, n in enumerate(names)},
        intercept=float(np.asarray(lr.intercept_, dtype=np.float64).reshape(-1)[0]),
        scaler_mean={n: float(mean[i]) for i, n in enumerate(names)},
        scaler_scale={n: float(scale[i]) for i, n in enumerate(names)},
        platt_a=platt_a,
        platt_b=platt_b,
        build_id=build_id,
        model_name=model_name,
        created_utc=created_utc,
        provenance=dict(provenance or {}),
    )


def write_model_card(dest, card: LinearModelCard) -> Path:
    """Write `card` to ``model.json`` in `dest` (a directory), or to a file path."""
    path = _target_path(dest, MODEL_FILE)
    return write_document(path, KIND_MODEL, card.to_payload(), build_id=card.build_id)


def read_model_card(src, verify_checksum=True) -> LinearModelCard:
    """Read ``model.json`` from `src` (a directory), or from a file path.

    Raises ``BundleFormatError`` for a missing, empty, truncated, mis-versioned,
    checksum-failing or structurally incomplete file. It never raises
    ``KeyError`` or ``FileNotFoundError``.
    """
    path = _target_path(src, MODEL_FILE)
    doc = _read_json(path)
    payload, build_id = open_envelope(doc, KIND_MODEL, source=path,
                                      verify_checksum=verify_checksum)
    return LinearModelCard.from_payload(payload, build_id=build_id, source=path)


# ---------------------------------------------------------------------------
# Serving state.
# ---------------------------------------------------------------------------

def serving_state_to_payload(state: dict) -> dict:
    """Turn the int-keyed serving snapshot into a JSON-shaped payload.

    ``teams`` and ``unavailable`` are keyed by integer team id, and JSON object
    keys are strings, so both become arrays. Every other top-level key is
    carried through verbatim, so a key added to ``build_serving_state`` later
    survives this format without a change here.
    """
    if not isinstance(state, dict):
        raise BundleFormatError(
            "a serving state must be a dict, got " + type(state).__name__)
    for key in (_STATE_TEAM_KEY, "latest_season"):
        if key not in state:
            raise BundleFormatError(
                "the serving state is missing the required key " + repr(key))

    teams = state[_STATE_TEAM_KEY]
    if not isinstance(teams, dict):
        raise BundleFormatError(
            "the serving state's teams is a " + type(teams).__name__
            + " where a mapping of team id to state was expected")

    out = {k: v for k, v in state.items()
           if k not in (_STATE_TEAM_KEY, _STATE_UNAVAILABLE_KEY)}
    rows = []
    for tid, team in teams.items():
        if not isinstance(team, dict):
            raise BundleFormatError(
                "the state for team " + repr(tid) + " is a "
                + type(team).__name__ + " where an object was expected")
        row = dict(team)
        row["team_id"] = int(tid)
        stored = team.get("team_id")
        if stored is not None and int(stored) != int(tid):
            raise BundleFormatError(
                "the serving state keys a team as " + repr(tid) + " but its own "
                "team_id is " + repr(stored))
        rows.append(row)
    rows.sort(key=lambda r: r["team_id"])
    out[_STATE_TEAM_KEY] = rows

    unavailable = state.get(_STATE_UNAVAILABLE_KEY) or {}
    if not isinstance(unavailable, dict):
        raise BundleFormatError(
            "the serving state's unavailable is a " + type(unavailable).__name__
            + " where a mapping of team id to reason was expected")
    out[_STATE_UNAVAILABLE_KEY] = [
        {"team_id": int(tid), "reason": reason}
        for tid, reason in sorted(unavailable.items(), key=lambda kv: int(kv[0]))
    ]
    return out


def serving_state_from_payload(payload, source="<memory>") -> dict:
    """Inverse of `serving_state_to_payload`. Returns the snapshot shape.

    The result is the dict ``pickle.load(team_state.pkl)`` produced: ``teams``
    and ``unavailable`` keyed by int, every other key as stored. That is what
    makes this a drop-in for the unpickle in ``nba/api/bundle.py``.
    """
    if not isinstance(payload, dict):
        raise BundleFormatError(
            str(source) + " holds a serving state payload of type "
            + type(payload).__name__)
    if _STATE_TEAM_KEY not in payload:
        raise BundleFormatError(str(source) + " has no teams")
    if "latest_season" not in payload:
        raise BundleFormatError(str(source) + " has no latest_season")

    rows = payload[_STATE_TEAM_KEY]
    if not isinstance(rows, list):
        raise BundleFormatError(
            str(source) + " has teams of type " + type(rows).__name__
            + " where an array of team records was expected")

    out = {k: v for k, v in payload.items()
           if k not in (_STATE_TEAM_KEY, _STATE_UNAVAILABLE_KEY)}
    teams = {}
    for row in rows:
        if not isinstance(row, dict) or "team_id" not in row:
            raise BundleFormatError(
                str(source) + " holds a team record with no team_id")
        try:
            tid = int(row["team_id"])
        except (TypeError, ValueError) as exc:
            raise BundleFormatError(
                str(source) + " holds a non-integer team_id "
                + repr(row["team_id"])) from exc
        if tid in teams:
            raise BundleFormatError(
                str(source) + " holds two records for team " + str(tid))
        teams[tid] = row
    out[_STATE_TEAM_KEY] = teams

    unavailable = {}
    for row in payload.get(_STATE_UNAVAILABLE_KEY) or []:
        if not isinstance(row, dict) or "team_id" not in row:
            raise BundleFormatError(
                str(source) + " holds an unavailable record with no team_id")
        unavailable[int(row["team_id"])] = row.get("reason")
    out[_STATE_UNAVAILABLE_KEY] = unavailable
    return out


def write_serving_state(dest, state: dict, build_id=None) -> Path:
    """Write the serving snapshot to ``team_state.json`` in `dest`."""
    path = _target_path(dest, STATE_FILE)
    return write_document(path, KIND_STATE, serving_state_to_payload(state),
                          build_id=build_id)


def read_serving_state(src, verify_checksum=True) -> dict:
    """Read ``team_state.json`` from `src`. A drop-in for the unpickle."""
    path = _target_path(src, STATE_FILE)
    doc = _read_json(path)
    payload, _ = open_envelope(doc, KIND_STATE, source=path,
                               verify_checksum=verify_checksum)
    return serving_state_from_payload(payload, source=path)


# ---------------------------------------------------------------------------
# Conversion and checking.
# ---------------------------------------------------------------------------

def _target_path(dest, filename) -> Path:
    """`dest` may be the file itself or the directory holding it.

    The rule is the suffix, not whether the path happens to exist yet: a path
    ending in ``.json`` IS the file, anything else is the directory the standard
    filename goes in. Deciding on existence instead would mean the same argument
    meant different things before and after a write.
    """
    p = Path(dest)
    if p.suffix.lower() == ".json":
        return p
    return p / filename


def resolve_bundle_dir(which=None) -> Path:
    """A build id, a directory, or None for whatever ``artifacts/CURRENT`` names."""
    if which is None:
        ptr = paths.ARTIFACTS / "CURRENT"
        if not ptr.exists():
            raise BundleFormatError(
                "no artifacts/CURRENT, so there is no current bundle to read; "
                "run `python -m nba.train.run_training`")
        which = ptr.read_text(encoding="utf-8").strip()
        if not which:
            raise BundleFormatError("artifacts/CURRENT is empty")
    p = Path(which)
    if p.is_dir():
        return p
    candidate = paths.ARTIFACTS / str(which)
    if candidate.is_dir():
        return candidate
    raise BundleFormatError("no such bundle directory: " + str(which))


def convert_pickled_bundle(src, dest=None, model_name=None,
                           created_utc=None) -> dict:
    """Read a pickled bundle and write the text format beside it.

    One command, nothing deleted: the pickles are read and left exactly where
    they are, and ``model.json`` and ``team_state.json`` appear next to them (or
    in `dest`). Re-running it is a no-op in effect, since the output is a pure
    function of the input.

    ``pickle`` is imported HERE rather than at module scope. This function is
    the migration tool and is the only thing in this module that can unpickle
    anything; importing it locally keeps the read path provably pickle free.

    Returns ``{"build_id", "model_json", "team_state_json", "n_teams",
    "has_calibrator"}``.
    """
    import pickle                     # migration only; never on the read path

    src_dir = resolve_bundle_dir(src)
    out_dir = Path(dest) if dest is not None else src_dir
    build_id = src_dir.name

    def unpickle(name):
        path = src_dir / name
        try:
            with open(path, "rb") as fh:
                return pickle.load(fh)
        except FileNotFoundError as exc:
            raise BundleFormatError(
                "cannot convert " + str(src_dir) + ": " + name + " is not there, "
                "so this bundle is incomplete") from exc
        except Exception as exc:      # a pickle can fail in any way at all
            raise BundleFormatError(
                "cannot read " + str(path) + " (" + type(exc).__name__ + ": "
                + str(exc) + "); if this is a scikit-learn version mismatch, "
                "that is the coupling the text format exists to remove, and the "
                "bundle must be retrained") from exc

    model = unpickle(PICKLED_MODEL_FILE)
    state = unpickle(PICKLED_STATE_FILE)
    platt = None
    if (src_dir / PICKLED_CALIBRATOR_FILE).exists():
        platt = unpickle(PICKLED_CALIBRATOR_FILE)

    feature_names = None
    meta = {}
    meta_path = src_dir / "metadata.json"
    if meta_path.exists():
        meta = _read_json(meta_path)
        if isinstance(meta, dict) and isinstance(meta.get("feature_names"), list):
            feature_names = tuple(str(n) for n in meta["feature_names"])

    provenance = {"written_by": "nba.bundle_format.convert_pickled_bundle",
                  "converted_from": [PICKLED_MODEL_FILE, PICKLED_CALIBRATOR_FILE,
                                     PICKLED_STATE_FILE],
                  "source_bundle": build_id}
    try:                              # provenance only, never a load gate
        import sklearn
        provenance["sklearn_version"] = sklearn.__version__
    except Exception:
        pass
    provenance["numpy_version"] = np.__version__

    meta_dict = meta if isinstance(meta, dict) else {}
    card = model_card_from_estimators(
        model, platt, build_id=build_id, feature_names=feature_names,
        model_name=model_name or meta_dict.get("model"),
        created_utc=created_utc or meta_dict.get("created_utc"),
        provenance=provenance)

    if isinstance(meta, dict) and meta.get("coefficients"):
        _warn_if_metadata_disagrees(card, meta)

    model_path = write_model_card(out_dir, card)
    state_path = write_serving_state(out_dir, state, build_id=build_id)
    return {"build_id": build_id,
            "model_json": model_path,
            "team_state_json": state_path,
            "n_teams": len(state.get(_STATE_TEAM_KEY, {})),
            "has_calibrator": card.has_calibrator}


def _warn_if_metadata_disagrees(card: LinearModelCard, meta: dict,
                                tol: float = 1e-12) -> list:
    """Compare the card against metadata.json's own copy of the same numbers.

    ``metadata.json`` has always carried the coefficients, the intercept and the
    two scaler vectors. If they disagree with the pickle the two files are from
    different fits, which is the sort of silent divergence the reviewers wanted
    detectable. The disagreement is REPORTED, not raised: the pickle is the
    authority for what was served, and conversion should still produce a file
    that says so.
    """
    problems = []
    for key, mapping in (("coefficients", card.coefficients),
                         ("scaler_mean", card.scaler_mean),
                         ("scaler_scale", card.scaler_scale)):
        theirs = meta.get(key) or {}
        for name in card.feature_names:
            if name not in theirs:
                problems.append(key + " in metadata.json has no " + name)
                continue
            if abs(float(theirs[name]) - float(mapping[name])) > tol:
                problems.append(
                    key + "[" + name + "] is " + repr(float(theirs[name]))
                    + " in metadata.json but " + repr(float(mapping[name]))
                    + " in the pickle")
    if "intercept" in meta and abs(float(meta["intercept"]) - card.intercept) > tol:
        problems.append("intercept is " + repr(float(meta["intercept"]))
                        + " in metadata.json but " + repr(card.intercept)
                        + " in the pickle")
    for line in problems:
        print("WARNING: " + line)
    return problems


def check_text_bundle(src=None, verbose=True) -> dict:
    """Load the text bundle, verify it, and score one fixed vector.

    The fixed vector is the scaler mean, for which every contribution is zero,
    so the printed probability is a function of the intercept and the Platt pair
    alone: a stable fingerprint of the model that needs no feature pipeline and
    no data to compute. A reader can trust the bundle without starting the API.
    """
    src_dir = resolve_bundle_dir(src)
    card = read_model_card(src_dir)
    state = read_serving_state(src_dir)

    at_mean = np.array([card.scaler_mean[n] for n in card.feature_names])
    p_at_mean = card.predict_one(at_mean)
    report = {
        "bundle": str(src_dir),
        "build_id": card.build_id,
        "model": card.model_name,
        "format_version": FORMAT_VERSION,
        "features": list(card.feature_names),
        "has_calibrator": card.has_calibrator,
        "p_at_scaler_mean": p_at_mean,
        "n_teams": len(state.get(_STATE_TEAM_KEY, {})),
        "latest_season": state.get("latest_season"),
        "unavailable": len(state.get(_STATE_UNAVAILABLE_KEY, {})),
    }
    # The size budget, reported here because this is the per-build verify the
    # release path calls. It does not raise: this function's job is to say
    # whether the DOCUMENTS are sound, and `nba.release.verify_build` grades
    # the size as its own named check so a failure says which one failed.
    report["size"] = bundle_size_report(src_dir)
    if verbose:
        print("bundle           " + report["bundle"])
        print("build_id         " + str(report["build_id"]))
        print("model            " + str(report["model"]))
        print("format_version   " + str(FORMAT_VERSION))
        print("features (" + str(len(card.feature_names)) + ")     "
              + ", ".join(card.feature_names))
        print("calibrated       " + ("platt a=" + repr(card.platt_a)
                                     + " b=" + repr(card.platt_b)
                                     if card.has_calibrator else "no"))
        print("p at the mean    " + format(p_at_mean, ".12f"))
        print("teams            " + str(report["n_teams"])
              + "  (latest season " + str(report["latest_season"])
              + ", " + str(report["unavailable"]) + " unavailable)")
        print("checksums        both files verified")
        print("size             " + report["size"]["summary"]
              + ("" if report["size"]["ok"] else "   OVER BUDGET"))
    return report


def main(argv=None) -> int:
    argv = list(argv if argv is not None else sys.argv[1:])
    usage = ("usage: python -m nba.bundle_format convert [BUILD_ID_OR_DIR] "
             "[DEST_DIR]\n"
             "       python -m nba.bundle_format check   [BUILD_ID_OR_DIR]")
    if not argv or argv[0] in ("help", "h"):
        print(usage)
        return 0 if argv else 2
    command, rest = argv[0], argv[1:]
    try:
        if command == "convert":
            src = rest[0] if rest else None
            dest = rest[1] if len(rest) > 1 else None
            out = convert_pickled_bundle(src, dest)
            print("wrote " + str(out["model_json"]))
            print("wrote " + str(out["team_state_json"])
                  + "  (" + str(out["n_teams"]) + " teams)")
            print("the pickles were read and left in place; nothing was deleted")
            return 0
        if command == "check":
            check_text_bundle(rest[0] if rest else None)
            return 0
    except BundleFormatError as exc:
        print("FAILED: " + str(exc))
        return 1
    print(usage)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
