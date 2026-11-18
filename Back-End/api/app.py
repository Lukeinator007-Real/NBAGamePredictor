"""NBA Game Predictor API.

Rewritten. The previous implementation re-read a 45.7MB CSV on every request and
built its feature vector entirely from one arbitrary past game of the HOME team,
so the away team had no effect on the output whatsoever (verified: five
different opponents produced byte-identical probabilities). Both problems are
structural here:

  * the artifact bundle is loaded ONCE at startup; requests touch no file
  * features come from build_matchup_vector(ctx, spec), the same pure function
    used to build every training row, fed from two SEPARATE team states

Run:  python api/app.py                                  (dev)
      waitress-serve --port=5000 api.app:app             (production; gunicorn
                                                          needs fcntl and does
                                                          not run on Windows)

The bundle is validated at IMPORT, so either entry point fails loudly at
startup on a broken or incomplete bundle rather than on the first request. Set
NBA_API_EAGER_BUNDLE=0 to downgrade that to a warning.

OUT-OF-SUPPORT CONTRACT (new). Marking players out moves the standardised
inputs far outside anything the model was fitted on, and the Platt calibrator
has no support there. The degenerate roster is a 422 (see _rotation_problem),
but the band below it used to return a confident, supposedly calibrated
probability. /api/predict now answers and LABELS the answer:

  extrapolation.is_extrapolated   bool, the single flag to branch a UI on
  extrapolation.threshold_sigma   4.0, the declared labelling threshold
  extrapolation.max_abs_sigma     worst standardised distance, always present
  extrapolation.features          the features past the threshold, with their
                                  value, training mean, training sd, signed
                                  sigma, and how far past the threshold
  extrapolation.note              one plain-language sentence, also prepended
                                  to `limitations`
  probability.calibrated          FALSE when extrapolating
  probability.extrapolated        mirror of the flag, inside `probability`
  probability.confidence_tier     "extrapolated", superseding the adjective
  probability.pick_strength       UNCHANGED (it describes the probability and
                                  must never contradict it), plus an
                                  `extrapolated` flag so the chip can be greyed

The probability itself is never clamped, hidden or refused.

PROVED HEALTH (new). /api/health used to answer "healthy" as soon as the bundle
object existed, having never called predict_proba. It now runs one fixed
internal matchup through _predict_payload(), the same function POST
/api/predict calls, and reports:

  status                "healthy" (a real prediction completed), "degraded"
                        (the probe could not be set up, so nothing was proved
                        either way) or "unhealthy", which is served as 503
  model_can_predict     the claim a supervisor should alert on
  probe.checks          the named checks, each pass or fail
  probe.latency_ms      what the probe cost
  state_age_days        the staleness of the serving state as a NUMBER

The result is cached per build_id, so polling is free; ?probe=fresh forces a
new run. The probe cannot crash the endpoint: every step is inside a try and a
failure becomes a reason string.

RECONCILIATION FAILS CLOSED (new). The per-factor contributions must sum, in
log-odds, to the probability printed beside them. A failure used to return
HTTP 200 with the probability and `reconciles: false`. It now raises a typed
503 ModelIntegrity and serves no number at all. See
_reconciliation_residual() for the argument.

BATCH (new). POST /api/predict/batch takes {"matchups": [...]} (or a bare
array), up to MAX_BATCH_MATCHUPS, and returns per-item results in request
order with per-item typed errors, so one bad matchup costs the caller only
that matchup. Each item goes through the same _predict_payload(), so there is
one serving path, not two.

TRACK RECORD AND COVERAGE (new). /api/track-record and /api/coverage serve two
JSON artifacts that are being added to the build by separate work. They find
the artifact under any plausible filename or metrics.json key, pass the payload
through untouched, and answer 200 with available=false on a bundle that carries
none of it, which is every bundle built so far.
"""
from __future__ import annotations

import json
import math
import os
import sys
import threading
import time
import traceback
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
from flask import Flask, jsonify, request
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

from nba import config
from nba.api.bundle import (COVERAGE_FILES, COVERAGE_KEYS,
                            TRACK_RECORD_FILES, TRACK_RECORD_KEYS,
                            BundleError, StateBundle, load_current)
from nba.api.teams import CODE_TO_NAME
from nba.explain.contributions import (contributions, grouped, sigmoid,
                                       verify_reconciliation)
from nba.explain.narrative import counter_case, sentence_for, uncertainty_phrase
from nba.features.assemble import FeatureUnavailable, build_matchup_vector
from nba.features.spec import (CONFIDENCE_TIER_EXTRAPOLATED,
                               EXTRAPOLATION_LIMITATION_PREFIX,
                               EXTRAPOLATION_SIGMA_THRESHOLD,
                               REGULAR_SEASON_ONLY_LIMITATION)
from nba.features.state import MatchupContext
from nba.features.state_store import SCHEDULE_KNOWN_KEY, state_from_dict

app = Flask(__name__)

#: The largest legitimate body is a couple of hundred bytes: two team codes, an
#: optional date and two short id arrays. 64KB leaves three orders of magnitude
#: of headroom and still turns a 20MB body into an immediate 413 instead of a
#: multi-megabyte parse. The 413 handler below returns it as typed JSON, and the
#: per-side cap in _out_list() bounds the arrays INSIDE a legal body, which the
#: content length alone cannot do (40 ids fit in well under a kilobyte).
MAX_CONTENT_BYTES = 64 * 1024
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_BYTES

#: CORS allowlist. This is a LOCAL app: the API binds 127.0.0.1 and holds no
#: credential, cookie or private datum, so the old bare CORS(app) was not a
#: breach. It was, though, an open door: it reflected any Origin, so any page in
#: any tab could POST to localhost:5000, read the full prediction and every
#: model coefficient from /api/model, and confirm that this app was running on
#: the machine. The allowlist is the two origins that legitimately call this
#: API, both spellings of each because a browser treats them as distinct:
#:   * :3000, the react-scripts dev server (Front-End/src/hooks/usePrediction.js
#:     defaults to http://localhost:5000, so the dev server is the caller)
#:   * :5000, this process itself, which is where a built static bundle would be
#:     served from, and which also keeps a same-origin fetch working
#: A future deployment sets NBA_API_CORS_ORIGINS (comma separated) rather than
#: editing code. Credentials stay off explicitly: there are none to send, and
#: allowing them would make a future cookie exploitable by default.
DEFAULT_CORS_ORIGINS = ("http://localhost:3000", "http://127.0.0.1:3000",
                        "http://localhost:5000", "http://127.0.0.1:5000")
CORS_ORIGINS_ENV = "NBA_API_CORS_ORIGINS"


def _cors_origins():
    raw = os.environ.get(CORS_ORIGINS_ENV, "")
    picked = tuple(o.strip() for o in raw.split(",") if o.strip())
    return list(picked or DEFAULT_CORS_ORIGINS)


CORS(app,
     # "/" is listed beside "/api/*" because the front end reads the route list
     # there to discover optional endpoints. Without it that request is blocked
     # and discovery silently falls back to guessing paths.
     resources={r"/api/*": {"origins": _cors_origins()},
                r"/": {"origins": _cors_origins()}},
     methods=["GET", "POST", "OPTIONS"],
     supports_credentials=False)

# RFC 8259 has no NaN, Infinity or -Infinity literal, so a bare NaN token in a
# response body is unparseable by every browser JSON parser while still arriving
# as HTTP 200: the front end then reports a dead backend against a healthy one.
# Two layers stop that. _coerce_json() below replaces every non-finite number
# with null and names the field it nulled, and allow_nan=False makes anything
# that escapes that helper raise at serialisation time, which Flask turns into a
# loud 500 rather than a silently broken 200.
app.json.allow_nan = False

#: A roster cannot plausibly exceed this, so a longer list is a client defect.
MAX_UNAVAILABLE_PER_SIDE = 40

#: Batch cap. Two reviewers asked for a batch route and both named roughly this
#: number: 32 covers any single night's slate (the league never plays more than
#: 15 games in a day) with headroom, and at the measured p50 of 1.0 ms per
#: prediction a full batch is about 32 ms of work, so the cap is about bounding
#: the RESPONSE and the worst-case request rather than about protecting the
#: model. The byte cap in MAX_CONTENT_BYTES still applies and is checked first.
#:
#: The 1.0 ms figure is measured, not asserted: it is the p50 over 300 requests
#: after warmup on the development machine, and tests/test_performance_budget.py
#: is what keeps it from drifting. An earlier version of this comment said
#: "1.9ms per prediction" while docs/REBUILD_NOTES.md said "p50 0.9 ms", two
#: figures for the same quantity in one repository with nothing measuring
#: either.
MAX_BATCH_MATCHUPS = 32

#: Tolerance for the explanation identity, passed explicitly rather than left
#: to the default so the number appears in the response and in the tests.
RECONCILIATION_TOLERANCE = 1e-6

#: Fields on TeamState that must be finite for a prediction to mean anything.
ROSTER_NUMERIC_FIELDS = ("talent", "pm_weighted", "avail_share", "n_rot", "hhi")

BUNDLE = None

#: The cached FAILURE. A broken bundle is not a transient condition: every
#: retry unpickles nothing, fails the same way and costs the same file IO, so
#: the first BundleError is remembered and replayed. Cleared only by
#: reset_bundle_cache(), which is what a reload endpoint or a test would call.
BUNDLE_ERROR = None

#: Count of load ATTEMPTS. Exists so the one-load-under-concurrency property is
#: testable rather than asserted in a comment: the old lazy global really did
#: call load_current() eight times for eight concurrent cold requests.
BUNDLE_LOAD_ATTEMPTS = 0

#: Guards the check-then-act above. Flask's dev server is threaded by default
#: and so is waitress, so without this two cold requests both see BUNDLE is
#: None and both unpickle three files and reassign the global.
_BUNDLE_LOCK = threading.Lock()


class RequestInvalid(ValueError):
    """A client-side defect in the request body. Becomes a typed 400."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class ApiError(Exception):
    """A typed error raised from inside the serving path.

    This exists so the serving path can be ONE function called by both
    /api/predict and /api/predict/batch. The single route turns it into the
    typed error envelope with its own status; the batch route turns it into a
    per-item error and keeps going, which is the whole point of a batch route:
    one unknown team code must not cost the caller the other 31 answers.
    """

    def __init__(self, code, message, status):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = int(status)


def reset_bundle_cache():
    """Forget the loaded bundle AND the cached failure. For tests and reloads.

    The health probe result is forgotten too: it is a statement about one
    specific bundle, so keeping it across a reload would let /api/health report
    a prediction that the currently loaded model never made.
    """
    global BUNDLE, BUNDLE_ERROR, BUNDLE_LOAD_ATTEMPTS
    with _BUNDLE_LOCK:
        BUNDLE = None
        BUNDLE_ERROR = None
        BUNDLE_LOAD_ATTEMPTS = 0
    reset_probe_cache()


def get_bundle():
    """The loaded bundle, or BundleError. Loads at most once per process.

    Double-checked locking: the fast path is a plain read of an already-set
    global (no lock on the request path at all), and only a cold or failed
    cache takes the lock, re-checks, and loads. Every failure is normalised to
    BundleError, because the 503 ModelNotLoaded path catches that type only.
    """
    global BUNDLE, BUNDLE_ERROR, BUNDLE_LOAD_ATTEMPTS
    if BUNDLE is not None:
        return BUNDLE
    if BUNDLE_ERROR is not None:
        raise BundleError(str(BUNDLE_ERROR))
    with _BUNDLE_LOCK:
        if BUNDLE is not None:
            return BUNDLE
        if BUNDLE_ERROR is not None:
            raise BundleError(str(BUNDLE_ERROR))
        BUNDLE_LOAD_ATTEMPTS += 1
        try:
            BUNDLE = load_current()
        except BundleError as exc:
            BUNDLE_ERROR = exc
            raise
        except Exception as exc:            # belt and braces: bundle.py wraps
            BUNDLE_ERROR = BundleError(
                "the model bundle could not be loaded ("
                + type(exc).__name__ + ": " + str(exc) + ")")
            raise BundleError(str(BUNDLE_ERROR)) from exc
    return BUNDLE


#: Startup validation policy. The bundle contract in bundle.py says "refusing to
#: start", and before this it did not: get_bundle() was only called eagerly
#: inside the __main__ block, so under the documented production entry point
#: (waitress-serve --port=5000 api.app:app) the process started clean, reported
#: itself healthy to a supervisor, and surfaced a model/spec mismatch as a 503
#: on some user's first click. Validation now runs at import, so a broken bundle
#: fails the import and the WSGI server refuses to serve.
#:
#: Two deliberate escapes, both of which only downgrade the failure to a warning:
#:   * NBA_API_EAGER_BUNDLE=0, for inspecting the app in a clone with no
#:     artifacts. The bundle itself is tracked JSON, so a clone has it.
#:   * running under pytest, detected by pytest being in sys.modules at import.
#:     The suite must stay COLLECTABLE in a clone with no bundle so the API
#:     tests can skip with a reason instead of erroring at import, which is the
#:     behaviour tests/test_api_contract.py already depends on.
EAGER_BUNDLE_ENV = "NBA_API_EAGER_BUNDLE"

#: The BundleError seen at startup, or None. /api/health reports the same thing,
#: but this records that the check actually ran.
STARTUP_BUNDLE_ERROR = None


def _eager_startup_is_strict():
    flag = os.environ.get(EAGER_BUNDLE_ENV)
    if flag is not None:
        return flag.strip().lower() not in ("0", "false", "no", "off", "")
    return "pytest" not in sys.modules


def validate_bundle_at_startup(strict=None):
    """Load and validate the bundle NOW. Returns the BundleError, or None.

    Raises when strict, which is what makes `waitress-serve api.app:app` fail
    loudly at startup rather than on the first request.
    """
    global STARTUP_BUNDLE_ERROR
    if strict is None:
        strict = _eager_startup_is_strict()
    try:
        b = get_bundle()
    except BundleError as exc:
        STARTUP_BUNDLE_ERROR = exc
        sys.stderr.write("FATAL: the model bundle did not validate: "
                         + str(exc) + "\n")
        sys.stderr.flush()
        if strict:
            raise
        return exc
    STARTUP_BUNDLE_ERROR = None

    # Prove at startup that the loaded bundle can actually PREDICT, not merely
    # that it unpickled. The result is cached, so the first /api/health answers
    # from it rather than doing the work on a monitor's clock.
    #
    # Deliberately NOT fatal, even in strict mode. A failing probe means every
    # prediction will fail, so refusing to start is defensible, but a dead
    # process can only be diagnosed from a log, while a running one answers
    # /api/health with 503, the failing check named, and the probe latency. The
    # endpoint whose job is to report failure has to stay reachable to do it.
    # The stderr line below is what a supervisor greps for.
    try:
        probe = health_probe(b, refresh=True)
        if not probe.get("ok"):
            sys.stderr.write(
                "WARNING: the startup prediction probe did not pass ("
                + str(probe.get("status")) + "): "
                + str(probe.get("reason")) + "\n"
                + "/api/health will report this. The bundle loaded, but it is "
                  "not proved able to predict.\n")
            sys.stderr.flush()
    except Exception as exc:                  # noqa: BLE001 - never block boot
        sys.stderr.write("WARNING: the startup prediction probe could not run ("
                         + type(exc).__name__ + ": " + str(exc) + ")\n")
        sys.stderr.flush()
    return None


def _num(x, nd=None):
    """Scalar -> JSON-safe number, or None when the value is not finite.

    Null-with-a-flag was chosen over a 500 for an individual display number: the
    rest of the response is still correct and useful, null is parseable by the
    browser, and the `data_quality` block names every field that was nulled, so
    the UI can print "not available" instead of a confident figure it does not
    have. The loud failure is kept as the backstop: app.json.allow_nan is False,
    so any non-finite value that bypasses this helper raises during
    serialisation and becomes a 500 instead of an invalid 200.
    """
    if x is None:
        return None
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(v):
        return None
    return round(v, nd) if nd is not None else v


#: Bounds for the finiteness test in _coerce_node. The chained comparison
#: `-_INF < v < _INF` is false for NaN, inf and -inf alike and costs no
#: function call, which math.isfinite does at every one of the 483 nodes.
_INF = float("inf")


def _trail_path(trail):
    """A dotted field path from a descent trail. Called only on a real null.

    Segments are dict keys as strings and list indices as integers, so the
    walk itself allocates nothing but a list append and a pop per node. The
    f-string this replaces was built at EVERY node, 483 of them per request,
    to name a field list that is empty on every healthy response: measured at
    221 microseconds a request, 31 percent of the route, for 0 bytes of output.
    """
    parts = []
    for seg in trail:
        if isinstance(seg, int):
            parts.append("[" + str(seg) + "]")
        elif parts:
            parts.append("." + seg)
        else:
            parts.append(seg)
    return "".join(parts) or "<root>"


def _coerce_node(obj, trail, nulled):
    """One node of _coerce_json. `trail` is pushed and popped, never formatted.

    The dispatch is on exact type first, because the overwhelming majority of
    nodes in a response are builtin str, float, int, bool, None, dict and list,
    and the isinstance chain underneath it existed only for the numpy scalars
    and tuples that a few of them really are.
    """
    t = type(obj)
    if t is str or obj is None:
        return obj
    if t is float:
        if not -_INF < obj < _INF:                     # NaN, inf, -inf
            nulled.append(_trail_path(trail))
            return None
        return obj
    if t is bool or t is int:
        return obj
    if t is dict:
        clean = {}
        push, pop = trail.append, trail.pop
        for k, v in obj.items():
            push(k)
            clean[k] = _coerce_node(v, trail, nulled)
            pop()
        return clean
    if t is list:
        clean = []
        push, pop = trail.append, trail.pop
        for i, v in enumerate(obj):
            push(i)
            clean.append(_coerce_node(v, trail, nulled))
            pop()
        return clean

    # Everything that is not an exact builtin: numpy scalars, tuples, dict and
    # list subclasses, Decimal, enums.
    if isinstance(obj, dict):
        clean = {}
        for k, v in obj.items():
            trail.append(str(k))
            clean[k] = _coerce_node(v, trail, nulled)
            trail.pop()
        return clean
    if isinstance(obj, (list, tuple)):
        clean = []
        for i, v in enumerate(obj):
            trail.append(i)
            clean.append(_coerce_node(v, trail, nulled))
            trail.pop()
        return clean
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        v = float(obj)
        if not math.isfinite(v):
            nulled.append(_trail_path(trail))
            return None
        return v
    return obj


def _coerce_json(obj, path="", nulled=None):
    """Deep copy of `obj` with every non-finite number replaced by None.

    Returns (clean, nulled_field_paths). numpy scalars are normalised too:
    np.float64("nan") is a float subclass, so json.dumps would write it as a
    bare NaN exactly like a builtin float.

    The field paths are built LAZILY, only for a value that is actually nulled.
    See _trail_path.
    """
    if nulled is None:
        nulled = []
    trail = [path] if path else []
    return _coerce_node(obj, trail, nulled), nulled


def _emit(payload, status=200, annotate=True):
    """The ONLY place a success body is serialised. Non-finite numbers die here."""
    clean, nulled = _coerce_json(payload)
    if annotate and isinstance(clean, dict):
        clean["data_quality"] = {
            "has_non_finite": bool(nulled),
            "non_finite_fields": sorted(set(nulled)),
            "policy": ("non-finite numbers are emitted as null and listed here, "
                       "never as an unparseable JSON literal"),
        }
    return jsonify(clean), status


def _err(code, message, status):
    return _emit({"error": {"code": code, "message": message,
                            "request_id": uuid.uuid4().hex[:12]}},
                 status, annotate=False)


# ---------------------------------------------------------------------------
# Error handlers. This is a JSON API, so it must never answer with HTML.
# ---------------------------------------------------------------------------
# Confirmed before this change: GET /api/predict and DELETE /api/predict
# returned 405, GET /api/nope returned 404, and POST /api/health returned 405,
# all with Content-Type: text/html and Werkzeug's generic page. The front end
# calls res.json() before checking res.ok, so an HTML body throws in the parser
# and the user is told the backend is unreachable while it is answering fine.
# Every error now carries the same {error: {code, message, request_id}} shape as
# a typed 4xx raised inside a route.

@app.errorhandler(404)
def _handle_404(e):
    return _err("NotFound",
                "no such endpoint: " + request.method + " " + request.path
                + ". See / for the route list.", 404)


@app.errorhandler(405)
def _handle_405(e):
    allowed = sorted(getattr(e, "valid_methods", None) or [])
    detail = (" Allowed: " + ", ".join(allowed) + ".") if allowed else ""
    return _err("MethodNotAllowed",
                request.method + " is not allowed on " + request.path + "."
                + detail, 405)


@app.errorhandler(413)
def _handle_413(e):
    return _err("PayloadTooLarge",
                "the request body is larger than the " + str(MAX_CONTENT_BYTES)
                + " byte limit; a legitimate prediction request is a few "
                  "hundred bytes", 413)


@app.errorhandler(HTTPException)
def _handle_http_exception(e):
    """Any other Werkzeug abort, still as JSON rather than an HTML page."""
    status = int(getattr(e, "code", None) or 500)
    name = str(getattr(e, "name", "HTTPError") or "HTTPError")
    return _err(name.replace(" ", ""), str(getattr(e, "description", name)),
                status)


@app.errorhandler(Exception)
def _handle_unexpected(e):
    """A bug, not a bad request. Typed 500 out, traceback to the console only.

    The request id is printed with the traceback, so the line the user can read
    out loud identifies the server-side record. The exception text itself is
    NOT returned: error bodies were disclosing the absolute project path and the
    OS username to any origin that could reach a broken install.
    """
    rid = uuid.uuid4().hex[:12]
    sys.stderr.write("ERROR " + rid + " " + request.method + " " + request.path
                     + "\n" + "".join(traceback.format_exception(
                         type(e), e, e.__traceback__)))
    sys.stderr.flush()
    return _emit({"error": {"code": "InternalError",
                            "message": "the server failed to handle this "
                                       "request; the details are in the server "
                                       "log under this request id",
                            "request_id": rid}}, 500, annotate=False)


def _team_code(x):
    if isinstance(x, dict):
        return str(x.get("team") or x.get("code") or "").lower()
    return str(x or "").lower()


def _resolve(bundle, code):
    name = CODE_TO_NAME.get(code)
    if not name:
        return None
    return bundle.resolve(name)


#: Adjective bands on the FAVOURED side's probability, monotone by construction.
#: The old single tier measured distance from the always-home base rate, which
#: made the word fight the number printed beside it: a 58/42 split read
#: "coin flip" while an exact 50/50 split never did, and the band was
#: structurally unreachable for away favourites. The useful quantity (distance
#: from the base rate) is still reported, but as a plain number with no
#: adjective, because an adjective is a statement about the probability.
PICK_STRENGTH_BANDS = ((0.55, "toss_up", "Toss-up"),
                       (0.60, "slight_lean", "Slight lean"),
                       (0.68, "clear", "Clear"),
                       (float("inf"), "strong", "Strong"))

#: The toss-up sentence is gated on distance from 0.5, never from the base rate.
TOSS_UP_HALF_WIDTH = 0.03


def _pick_strength(p_home, hn, an):
    """Descriptor derived from the favoured side's probability, naming that side."""
    p_fav = max(float(p_home), 1.0 - float(p_home))
    side = "home" if p_home >= 0.5 else "away"
    team = hn if side == "home" else an
    tier, label = PICK_STRENGTH_BANDS[-1][1], PICK_STRENGTH_BANDS[-1][2]
    for hi, t, lab in PICK_STRENGTH_BANDS:
        if p_fav < hi:
            tier, label = t, lab
            break
    return {
        "tier": tier,
        "label": label,
        "side": side,
        "team": team,
        "favored_probability": round(p_fav, 4),
        "basis": "favoured_side_probability",
        "text": label if tier == "toss_up" else label + ": " + team,
    }


def _baseline_distance(p_home, base):
    """Distance from the always-home base rate. A NUMBER, deliberately no adjective."""
    b = float(base)
    d = float(p_home) - b
    return {
        "baseline": round(b, 4),
        "baseline_label": "always-pick-home holdout rate",
        "signed_points": round(d * 100.0, 1),
        "abs_points": round(abs(d) * 100.0, 1),
        "direction": "home" if d >= 0 else "away",
        "units": "percentage points of home win probability",
    }


def _sigma_scan(x, spec, meta):
    """Per-feature standardised distance from the TRAINING mean, cheaply.

    sigma_j = (x_j - scaler_mean_j) / scaler_scale_j, which is literally the
    number the fitted pipeline feeds its logistic, so "how far outside the
    fitted range is this input" needs no new artifact: both statistics are
    already in metadata.json.

    This half computes only the arithmetic: (name, value, mean, sd, z) per
    scored feature, plus the names of the features no scaler statistic covers.
    _sigma_row() below turns one of those into the published twelve-field row.
    The split is the point: the route used to build all nine rows, nested
    `in_support_range` dicts and all, on every request in order to publish an
    empty `features` list and two scalars, which is 614 bytes of output for
    nine dictionary constructions. Rows are now built only for the features
    that are actually out of support, which on a healthy request is none.
    """
    mean = meta.get("scaler_mean") or {}
    scale = meta.get("scaler_scale") or {}
    scan, unscored = [], []
    n = len(x)
    for i, name in enumerate(spec.names):
        v = _num(x[i]) if i < n else None
        m = _num(mean.get(name))
        sd = _num(scale.get(name))
        if v is None or m is None or sd is None or sd <= 0.0:
            # A degenerate or absent scaler statistic cannot be turned into a
            # distance. Say so by name rather than quietly scoring it 0.
            unscored.append(name)
            continue
        scan.append((name, v, m, sd, (v - m) / sd))
    return scan, unscored


def _sigma_row(entry, spec, thr):
    """One published out-of-support row. Built only when it is going to ship."""
    name, v, m, sd, z = entry
    try:
        feat = spec.by_name(name)
        group, desc = feat.group, feat.description
    except KeyError:                           # pragma: no cover - spec drift
        group, desc = None, ""
    return {
        "name": name,
        "group": group,
        "description": desc,
        "value": _num(v, 4),
        "training_mean": _num(m, 4),
        "training_sd": _num(sd, 4),
        "sigma": _num(z, 2),
        "abs_sigma": _num(abs(z), 2),
        "sigma_past_threshold": _num(max(abs(z) - thr, 0.0), 2),
        "direction": "above" if z >= 0 else "below",
        "in_support_range": {"low": _num(m - thr * sd, 4),
                             "high": _num(m + thr * sd, 4)},
    }


def _extrapolation(x, spec, meta):
    """Out-of-support report for one served feature vector.

    The decision this implements (review question Q1, option b): ANSWER, but
    label the answer. The probability is not clamped, not hidden and not
    refused. What changes is the claim made about it: `calibrated` goes false
    and the confidence tier becomes `extrapolated`, because the Platt
    calibrator was fitted on rows where these inputs sat near zero and has no
    support out here. The fully-degenerate roster is a different case and is
    still a 422 from _rotation_problem(); this is the band BELOW that, which
    used to return a confident, supposedly calibrated probability.

    A feature is out of support when its distance strictly exceeds the declared
    threshold. See spec.EXTRAPOLATION_SIGMA_THRESHOLD for why 4.0.
    """
    thr = float(EXTRAPOLATION_SIGMA_THRESHOLD)
    scan, unscored = _sigma_scan(x, spec, meta)

    # The published `abs_sigma` is rounded to two decimals and the threshold
    # test has always been made against the rounded value, so a raw 4.001 is
    # inside support. That boundary is kept exactly, which is why the sort key
    # below is the rounded figure rather than the raw one.
    graded = [(round(abs(e[4]), 2), e) for e in scan]
    out_entries = sorted([g for g in graded if g[0] > thr], key=lambda g: -g[0])
    out = [_sigma_row(e, spec, thr) for _, e in out_entries]
    worst_abs, worst_entry = max(graded, key=lambda g: g[0]) if graded else (None, None)
    worst = ({"name": worst_entry[0], "abs_sigma": worst_abs}
             if worst_entry is not None else None)
    if out:
        phrases = [r["name"] + " is " + str(r["abs_sigma"])
                   + " training standard deviations "
                   + str(r["direction"]) + " its training average" for r in out]
        note = (EXTRAPOLATION_LIMITATION_PREFIX + "; ".join(phrases)
                + " (the labelling threshold is " + str(thr) + ").")
    else:
        note = ("Every input sits within " + str(thr) + " training standard "
                "deviations of its training average, which is the range the "
                "published calibration was measured on.")
    return {
        "is_extrapolated": bool(out),
        "threshold_sigma": thr,
        "basis": "standardised_distance_from_training_mean",
        "basis_note": ("distance is (value minus scaler_mean) divided by "
                       "scaler_scale, the same standardisation the fitted "
                       "pipeline applies, so the unit is one TRAINING standard "
                       "deviation of that feature"),
        "max_abs_sigma": worst["abs_sigma"] if worst else None,
        "max_abs_sigma_feature": worst["name"] if worst else None,
        "n_features_out_of_support": len(out),
        "features_out_of_support": [r["name"] for r in out],
        "features": out,
        "features_unscored": unscored,
        "note": note,
    }


def _as_object(obj, what):
    """A JSON object or absent. Anything else is a typed 400, not a 500."""
    if obj is None:
        return {}
    if not isinstance(obj, dict):
        raise RequestInvalid(what + " must be a JSON object")
    return obj


def _person_id(x):
    if isinstance(x, bool) or x is None:
        raise RequestInvalid("player ids must be integers; got " + repr(x))
    if isinstance(x, int):
        return int(x)
    if isinstance(x, float):
        if not math.isfinite(x) or not float(x).is_integer():
            raise RequestInvalid("player ids must be integers; got " + repr(x))
        return int(x)
    if isinstance(x, str) and x.strip().isdigit():
        return int(x.strip())
    raise RequestInvalid("player ids must be integers; got " + repr(x))


def _out_list(ov, key):
    v = ov.get(key)
    if v is None:
        return []
    if isinstance(v, (str, bytes)) or not isinstance(v, (list, tuple)):
        raise RequestInvalid(key + " must be a list of integer player ids")
    if len(v) > MAX_UNAVAILABLE_PER_SIDE:
        raise RequestInvalid(key + " lists " + str(len(v)) + " players; the limit is "
                             + str(MAX_UNAVAILABLE_PER_SIDE))
    return [_person_id(x) for x in v]


def _game_date(raw, floor_ts):
    """Parsed tipoff, never earlier than the state it is built from."""
    if raw is None or raw == "":
        return floor_ts
    try:
        gd = pd.Timestamp(raw)
    except (TypeError, ValueError, OverflowError):
        raise RequestInvalid("gameDate is not a date: " + repr(raw))
    if gd is pd.NaT or pd.isna(gd):
        raise RequestInvalid("gameDate is not a date: " + repr(raw))
    return floor_ts if gd < floor_ts else gd


def _schedule_assumed(team_dict, state):
    """True unless something upstream asserts the schedule was MEASURED.

    state_store.py is expected to grow an `assumed_schedule` flag plus a helper
    deriving rest from a real game date. Read it defensively from either the
    TeamState or the raw serving dict, because that change may not have merged.
    Until it does, the serving state hardcodes rest_c 2.0 and b2b 0 for every
    team, so the honest default is True: nothing measured tonight's rest, and
    the API must not present it as fact.
    """
    # state_store ships SCHEDULE_KNOWN_KEY ("schedule_known"), stated in the
    # positive: True means the rest values were MEASURED from a real tipoff
    # date. It is the authoritative signal, so it is read first and inverted.
    # The assumed_schedule / schedule_assumed names below are the negative
    # spelling and are kept as a fallback for any state built before that key
    # existed. A state carrying neither is treated as assumed, which is the
    # honest default: nothing measured tonight's rest.
    for src in (state, team_dict):
        known = None
        if isinstance(src, dict):
            if SCHEDULE_KNOWN_KEY in src:
                known = src[SCHEDULE_KNOWN_KEY]
        else:
            display = getattr(src, "display", None)
            if isinstance(display, dict) and SCHEDULE_KNOWN_KEY in display:
                known = display[SCHEDULE_KNOWN_KEY]
            if known is None:
                known = getattr(src, SCHEDULE_KNOWN_KEY, None)
        if known is not None:
            return not bool(known)

        flag = None
        if isinstance(src, dict):
            if "assumed_schedule" in src:
                flag = src["assumed_schedule"]
            elif "schedule_assumed" in src:
                flag = src["schedule_assumed"]
        else:
            flag = getattr(src, "assumed_schedule", None)
            if flag is None:
                flag = getattr(src, "schedule_assumed", None)
        if flag is not None:
            return bool(flag)
    return True


def _rotation_problem(team_name, st):
    """Human message if this side's projected rotation cannot carry a prediction.

    The degenerate path (enough players marked out that no weighted player is
    left) used to return HTTP 200 with a confident probability built from
    all-zero differentials, which assert the two rosters are IDENTICAL rather
    than unknown, plus six bare NaN tokens. It must fail loudly instead.
    """
    roster = getattr(st, "roster", None)
    players = tuple(getattr(roster, "players", ()) or ())
    if players:
        total_w = 0.0
        for p in players:
            w = _num(getattr(p, "weight", 0.0))
            total_w += w or 0.0
        if total_w <= 0.0:
            return (team_name + " has no available players left: every player in its "
                    "projected rotation is marked out")
        agg = {}
        try:
            agg = roster.aggregates(config.ROTATION_MIN_WEIGHT) or {}
        except Exception:                      # a future signature change must not 500
            agg = {}
        if agg.get("has_rotation") is False:
            return (team_name + " has no usable projected rotation after the players "
                    "you marked out")
    bad = [f for f in ROSTER_NUMERIC_FIELDS if _num(getattr(st, f, None)) is None]
    if bad:
        return (team_name + " has no usable projected rotation: " + ", ".join(bad)
                + " could not be computed from the available players")
    return None


@app.before_request
def _reject_oversized_body():
    """Refuse an oversized body before anything reads or parses it.

    MAX_CONTENT_LENGTH alone only raises when the stream is READ, which happens
    inside the view and therefore after the bundle check, so a 20MB body
    against a cold server produced a 503 rather than the 413 it earned. The
    declared Content-Length is enough to decide, so decide here.
    """
    n = request.content_length
    if n is not None and n > MAX_CONTENT_BYTES:
        return _handle_413(None)
    return None


# ---------------------------------------------------------------------------
# Health, proved rather than asserted.
# ---------------------------------------------------------------------------
# Before this, /api/health answered {"status": "healthy", "model_loaded": true}
# as soon as the bundle OBJECT existed. It never called predict_proba, never
# touched the calibrator and never built a feature vector, so a bundle that
# unpickles but raises on a real vector, or whose metadata no longer matches
# its model, reported itself healthy and failed every prediction. A monitor
# polling it learned only that a file had been read.
#
# Health now proves the claim it makes: one fixed internal matchup is run
# through _predict_payload(), which is the same function POST /api/predict
# calls, so the probe exercises state assembly, the feature builder, the
# model, the Platt calibrator, the contribution algebra and the fail-closed
# reconciliation gate. "healthy" means the model answered.
#
# Three properties this has to have:
#   * FAST. The probe is one prediction, measured at about 2ms, and the result
#     is cached per build_id, so repeated polling costs nothing. ?probe=fresh
#     forces a new run for the caller who wants a live measurement.
#   * CANNOT CRASH THE ENDPOINT. Every step is inside a try, including the
#     matchup lookup, and any exception becomes a reason string rather than a
#     500 from the one route whose job is to report failures.
#   * HONEST ABOUT WHAT IT DID NOT DO. A probe that could not even be set up
#     (no resolvable matchup, which is what a season rollover produces) is
#     reported as `degraded`, not as healthy and not as unhealthy: nothing was
#     disproved, but nothing was proved either.

#: The probe matchup, as team codes. Fixed rather than random so that two
#: consecutive polls measure the same work, and chosen only because both
#: franchises have carried the same city and name for the whole dataset. If
#: either stops resolving, _probe_codes() falls back to the first two codes
#: this bundle can actually resolve, because the POINT is to exercise the model
#: rather than to insist on these two teams.
PROBE_MATCHUP = ("bos", "lal")

HEALTH_HEALTHY = "healthy"
HEALTH_DEGRADED = "degraded"
HEALTH_UNHEALTHY = "unhealthy"

#: Query values that force a fresh probe instead of the cached one.
PROBE_REFRESH_VALUES = ("fresh", "force", "1", "true", "yes", "now")

_PROBE_LOCK = threading.Lock()

#: {"build_id": str, "record": dict} for the last probe, or None.
_PROBE_CACHE = None


def reset_probe_cache():
    """Forget the cached probe. Called by reset_bundle_cache and by tests."""
    global _PROBE_CACHE
    _PROBE_CACHE = None


def _probe_codes(b):
    """The two team codes to probe with, or (None, None) if none resolve."""
    hc, ac = PROBE_MATCHUP
    if _resolve(b, hc) is not None and _resolve(b, ac) is not None:
        return hc, ac
    usable = [c for c in sorted(CODE_TO_NAME) if _resolve(b, c) is not None]
    if len(usable) >= 2:
        return usable[0], usable[1]
    return None, None


def _probe_record(b):
    """Run one real prediction and grade it. Returns a record, never raises."""
    started = time.perf_counter()
    checks = {
        "probe_matchup_resolved": False,
        "serving_path_completed": False,
        "probability_finite": False,
        "probability_in_open_interval": False,
        "explanation_reconciles": False,
    }
    rec = {
        "ran": False,
        "ok": False,
        "status": HEALTH_UNHEALTHY,
        "reason": None,
        "build_id": getattr(b, "build_id", None),
        "matchup": None,
        "probability": None,
        "calibrated": None,
        "latency_ms": None,
        "checks": checks,
        "basis": ("one fixed internal matchup with no overrides, run through "
                  "the same _predict_payload() that POST /api/predict calls, "
                  "including the reconciliation gate"),
    }
    try:
        hc, ac = _probe_codes(b)
        if hc is None:
            rec["status"] = HEALTH_DEGRADED
            rec["reason"] = ("no probe matchup could be resolved from this "
                             "bundle's team state, so the model was never "
                             "exercised; it is not known to be broken and it "
                             "is not known to work")
            return rec
        checks["probe_matchup_resolved"] = True
        rec["matchup"] = {"homeTeam": hc, "awayTeam": ac}
        rec["ran"] = True

        payload = _predict_payload(b, {"homeTeam": hc, "awayTeam": ac})
        checks["serving_path_completed"] = True

        prob = payload.get("probability") or {}
        p = prob.get("home")
        rec["probability"] = p
        rec["calibrated"] = prob.get("calibrated")
        checks["probability_finite"] = bool(
            isinstance(p, (int, float)) and not isinstance(p, bool)
            and math.isfinite(float(p)))
        checks["probability_in_open_interval"] = bool(
            checks["probability_finite"] and 0.0 < float(p) < 1.0)
        checks["explanation_reconciles"] = bool(
            (payload.get("explanation") or {}).get("reconciles") is True)

        failed = [k for k, v in checks.items() if not v]
        if failed:
            rec["reason"] = ("the probe prediction ran but failed these checks: "
                             + ", ".join(failed))
        else:
            rec["ok"] = True
            rec["status"] = HEALTH_HEALTHY
    except ApiError as exc:
        # The serving path refused its own canned matchup. That is a real
        # failure of the model, not of the caller: there is no request body
        # here to be wrong.
        rec["reason"] = ("the serving path refused the probe matchup ("
                         + str(exc.code) + ": " + str(exc.message) + ")")
    except Exception as exc:                  # noqa: BLE001 - health must not 500
        rec["reason"] = ("the probe prediction raised " + type(exc).__name__
                         + ": " + str(exc))
        sys.stderr.write("HEALTH PROBE FAILED: " + rec["reason"] + "\n")
        sys.stderr.flush()
    finally:
        rec["latency_ms"] = round((time.perf_counter() - started) * 1000.0, 3)
    return rec


def health_probe(b, refresh=False):
    """The probe record for this bundle, cached per build_id."""
    global _PROBE_CACHE
    build = getattr(b, "build_id", None)
    cached = _PROBE_CACHE
    if not refresh and cached is not None and cached.get("build_id") == build:
        return cached["record"]
    with _PROBE_LOCK:
        cached = _PROBE_CACHE
        if not refresh and cached is not None and cached.get("build_id") == build:
            return cached["record"]
        rec = _probe_record(b)
        _PROBE_CACHE = {"build_id": build, "record": rec}
    return rec


def _state_age_days(b):
    """Age of the served state in days, or None if the date cannot be read.

    Reported because a monitor cannot act on a date embedded in a sentence,
    and because the snapshot can be a long way behind today. It is deliberately
    NOT part of the status: staleness is a property of the DATA, while healthy
    and unhealthy here are claims about whether the model can answer at all.
    Mixing them would make the endpoint read unhealthy on a machine whose model
    is working perfectly.
    """
    try:
        as_of = pd.Timestamp(b.meta.get("state_as_of"))
        if as_of is pd.NaT or pd.isna(as_of):
            return None
        now = (pd.Timestamp.now(tz=as_of.tz) if as_of.tz is not None
               else pd.Timestamp.now())
        return float((now - as_of).total_seconds()) / 86400.0
    except Exception:                         # noqa: BLE001 - never break health
        return None


@app.route("/api/health", methods=["GET"])
def health():
    try:
        b = get_bundle()
    except BundleError as e:
        return _err("ModelNotLoaded", str(e), 503)

    try:
        wanted = str(request.args.get("probe", "")).strip().lower()
        probe = health_probe(b, refresh=wanted in PROBE_REFRESH_VALUES)
    except Exception as exc:                  # noqa: BLE001 - belt and braces
        probe = {"ran": False, "ok": False, "status": HEALTH_UNHEALTHY,
                 "reason": ("the health probe itself failed ("
                            + type(exc).__name__ + ": " + str(exc) + ")"),
                 "checks": {}, "latency_ms": None}

    status = probe.get("status") or HEALTH_UNHEALTHY
    body = {
        "status": status,
        # Kept, and kept meaning exactly what it says: the bundle loaded.
        "model_loaded": True,
        # The new claim, and the one a supervisor should alert on.
        "model_can_predict": bool(probe.get("ok")),
        "build_id": b.build_id,
        "teams": len(b.teams),
        "state_as_of": b.meta.get("state_as_of"),
        "state_age_days": _num(_state_age_days(b), 1),
        "reason": probe.get("reason"),
        "probe": probe,
        "statuses": [HEALTH_HEALTHY, HEALTH_DEGRADED, HEALTH_UNHEALTHY],
        "policy": ("healthy means one real prediction completed through the "
                   "serving path, not merely that the bundle unpickled; "
                   "degraded means the probe could not be set up; unhealthy "
                   "means the probe ran and failed, and is served as 503"),
    }
    if status == HEALTH_UNHEALTHY:
        # 503, so a monitor or a load balancer sees it without parsing the
        # body, and the typed envelope as well, so the front end's error
        # branch has the same shape here as everywhere else.
        body["error"] = {
            "code": "ModelProbeFailed",
            "message": (probe.get("reason")
                        or "the model could not produce a usable prediction"),
            "request_id": uuid.uuid4().hex[:12],
        }
        return _emit(body, 503)
    return _emit(body, 200)


@app.route("/api/model", methods=["GET"])
def model_info():
    try:
        b = get_bundle()
    except BundleError as e:
        return _err("ModelNotLoaded", str(e), 503)
    hold = b.metrics.get("holdout", {})
    elo = b.metrics.get("holdout_elo", {})
    return _emit({
        "build_id": b.build_id,
        "model": b.meta["model"],
        "features": b.meta["feature_names"],
        "coefficients": b.meta["coefficients"],
        "train_window": b.meta["train_window"],
        "state_as_of": b.meta["state_as_of"],
        "holdout": {k: hold.get(k) for k in
                    ("n", "log_loss", "brier", "brier_skill", "ece", "auc",
                     "accuracy", "always_home")},
        "baseline_raw_elo_logloss": elo.get("log_loss"),
        "reliability": hold.get("reliability", []),
        "notes": b.meta["notes"],
    })


@app.route("/api/teams", methods=["GET"])
def teams():
    try:
        b = get_bundle()
    except BundleError as e:
        return _err("ModelNotLoaded", str(e), 503)
    out = []
    for code, name in sorted(CODE_TO_NAME.items()):
        tid = b.resolve(name)
        if tid is None:
            continue
        t = b.teams[tid]
        talent = t["talent"]
        out.append({"code": code, "team_id": tid,
                    "full_name": t["team_city"] + " " + t["team_name"],
                    "record": t["record"], "elo": round(t["elo"], 1),
                    "talent": round(talent, 2) if talent == talent else None})
    out.sort(key=lambda d: -d["elo"])
    for i, t in enumerate(out, 1):
        t["elo_rank"] = i
    return _emit({"teams": out, "as_of": b.meta["state_as_of"]})


def _evidence_for(gid, home, away, schedule_assumed=False):
    """Per-group raw numbers. Every figure goes through _num, so a non-finite
    quantity becomes null rather than a bare NaN token, and rest is withheld
    entirely while the schedule is assumed rather than measured."""
    if gid == "rest_schedule" and schedule_assumed:
        return {"assumed": True, "home_rest": None, "away_rest": None,
                "home_b2b": None, "away_b2b": None,
                "note": ("no game schedule is loaded, so rest and back-to-backs "
                         "are assumed neutral for both sides and are not shown")}
    table = {
        "team_strength": {"home": _num(home.elo, 1), "away": _num(away.elo, 1),
                          "unit": "Elo"},
        "player_talent": {"home": _num(home.talent, 2), "away": _num(away.talent, 2),
                          "unit": "minutes-weighted Game Score per 36"},
        "availability": {"home": _num(home.avail_share, 3),
                         "away": _num(away.avail_share, 3),
                         "unit": "share of projected minutes available"},
        "rotation_shape": {"home_n_rot": _num(home.n_rot), "away_n_rot": _num(away.n_rot),
                           "home_hhi": _num(home.hhi, 3), "away_hhi": _num(away.hhi, 3)},
        "rest_schedule": {"assumed": False,
                          "home_rest": _num(home.rest_c), "away_rest": _num(away.rest_c),
                          "home_b2b": bool(home.b2b), "away_b2b": bool(away.b2b)},
        "team_form": {"home": _num(home.std_net, 2), "away": _num(away.std_net, 2),
                      "unit": "net rating, season to date"},
    }
    return table.get(gid, {})


def _side_block(code, tid, name, raw, st, schedule_assumed):
    return {
        "code": code, "team_id": tid, "full_name": name,
        "record": raw.get("record"),
        "elo": _num(st.elo, 1),
        # While the schedule is assumed, rest is NOT a fact about this team, so
        # it is withheld rather than printed as one.
        "rest_days": None if schedule_assumed else _num(st.rest_c),
        "is_back_to_back": None if schedule_assumed else bool(st.b2b),
        "rest_assumed": bool(schedule_assumed),
        "last_game_date": raw.get("last_game_date"),
    }


#: How many real player rows one side's table carries.
PLAYERS_PER_SIDE = 12

#: Status string on the synthetic row that carries whatever the listed players
#: do not. The front end keys its rendering off this, so it is a constant.
UNLISTED_STATUS = "minutes_not_listed"


def _player_rows(side, st, tid, totals):
    """One side's player table, reconciled to the talent the model used.

    THE DEFECT THIS REPLACES (round 2, F7). The old loop shared each player's
    minutes on `PlayerSlot.weight`, which is ZERO for a slot the user marked
    out, and priced the share at `gs36` rather than `effective_gs36`. Both
    halves of `RosterState.aggregates` were therefore contradicted at the API
    boundary:

      * the denominator shrank by the sat player's minutes, so every remaining
        row's share rose. Sitting Jokic raised all eleven Denver teammates'
        printed Rating points by 17.3 percent on unchanged projected minutes,
        which told a fan that benching the MVP made his team-mates better.
      * the rows then summed to 12.09 against a model talent of 11.42, so the
        caption reported that 12 listed players accounted for more than the
        whole rating with -0.67 coming from players outside a list that was
        already complete.

    Minutes are conserved (see `RosterState.aggregates`): a sat player's
    minutes are played by a replacement-level body, they are not deleted. So
    the share is `nominal_weight / sum(nominal_weight)`, exactly the weight
    vector the model used, and the rating attached to it is `effective_gs36`,
    exactly the rating the model used. The column then sums to `talent` by
    construction rather than by luck, and the only residual left is genuine:
    the slots past PLAYERS_PER_SIDE that the table does not list, which get one
    visible row of their own so the column still adds up on screen.

    Sorting is on `nominal_weight` too, so a marked-out player keeps his place
    in the table instead of sorting to zero and falling off the list.

    `totals[side]` records the reconciliation for the response, so the front
    end never has to re-derive it.
    """
    slots = list(st.roster.players)
    sw = sum(s.nominal_weight for s in slots) or 1.0
    ordered = sorted(slots, key=lambda q: -q.nominal_weight)
    listed = ordered[:PLAYERS_PER_SIDE]
    unlisted = ordered[PLAYERS_PER_SIDE:]

    rows = []
    listed_share = 0.0
    listed_contribution = 0.0
    for s in listed:
        share = s.nominal_weight / sw
        contribution = share * s.effective_gs36
        listed_share += share
        listed_contribution += contribution
        rows.append({
            "person_id": s.person_id, "name": s.name, "side": side, "team_id": tid,
            "exp_minutes": _num(s.exp_min, 1), "minute_share": _num(share, 4),
            "participation_rate": _num(s.part, 3),
            "gs36": _num(s.gs36, 2), "pm36": _num(s.pm36, 2),
            # What the model actually prices these minutes at. Equal to gs36
            # for everyone who plays; capped at REPLACEMENT_GS36 for a slot the
            # user sat, because somebody off the bench plays those minutes.
            "effective_gs36": _num(s.effective_gs36, 2),
            "contribution": _num(contribution, 3),
            "status": "user_marked_out" if s.is_forced_out else "projected_in_rotation",
        })

    unlisted_share = sum(s.nominal_weight for s in unlisted) / sw
    unlisted_contribution = sum(
        (s.nominal_weight / sw) * s.effective_gs36 for s in unlisted)
    if unlisted:
        rows.append({
            "person_id": None,
            "name": ("Replacement and bench minutes ("
                     + str(len(unlisted)) + " players not listed)"),
            "side": side, "team_id": tid,
            "exp_minutes": _num(sum(s.exp_min for s in unlisted), 1),
            "minute_share": _num(unlisted_share, 4),
            "participation_rate": None,
            "gs36": None, "pm36": None, "effective_gs36": None,
            "contribution": _num(unlisted_contribution, 3),
            "status": UNLISTED_STATUS,
        })

    totals[side] = {
        "n_slots": len(slots),
        "n_listed": len(listed),
        "n_not_listed": len(unlisted),
        "n_marked_out": sum(1 for s in slots if s.is_forced_out),
        "listed_minute_share": _num(listed_share, 4),
        "listed_contribution": _num(listed_contribution, 3),
        "not_listed_minute_share": _num(unlisted_share, 4),
        "not_listed_contribution": _num(unlisted_contribution, 3),
        "replacement_gs36": _num(config.REPLACEMENT_GS36, 2),
        "basis": ("contribution is minute_share times the rating of whoever "
                  "plays those minutes, so the rows sum to talent"),
    }
    return rows


def _predict_payload(b, data):
    """The entire single-matchup serving path, as a payload dict.

    Lifted out of the /api/predict view unchanged so that the batch route runs
    the SAME code rather than a second copy of it: the same validation, the
    same 404 on an unknown code, the same 422 on a degenerate roster, the same
    out-of-support labelling and the same fail-closed reconciliation check. A
    batch route built by duplicating this would be a second serving path that
    drifts, which is the defect class this programme exists to remove.

    Every refusal leaves here as an ApiError. Nothing in here touches `request`
    or returns a Flask response, so it is callable once per item in a loop.
    """
    hc = _team_code(data.get("homeTeam"))
    ac = _team_code(data.get("awayTeam"))
    if not hc or not ac:
        raise ApiError("BadRequest", "homeTeam and awayTeam are required", 400)
    if hc == ac:
        raise ApiError("BadRequest", "a team cannot play itself", 400)

    h_id = _resolve(b, hc)
    a_id = _resolve(b, ac)
    if h_id is None:
        raise ApiError("UnknownTeam", "unknown team code: " + hc, 404)
    if a_id is None:
        raise ApiError("UnknownTeam", "unknown team code: " + ac, 404)

    # Validate the body BEFORE it reaches pandas or state_from_dict: a garbage
    # gameDate, a non-dict overrides, a scalar in place of a list or a
    # non-integer player id all used to raise outside any handler and return
    # Flask's HTML 500 page.
    try:
        ov = _as_object(data.get("overrides"), "overrides")
        out_home = _out_list(ov, "homeUnavailable")
        out_away = _out_list(ov, "awayUnavailable")
    except RequestInvalid as e:
        raise ApiError("BadRequest", e.message, 400)

    ht = b.teams[h_id]
    at = b.teams[a_id]
    hn = ht["team_city"] + " " + ht["team_name"]
    an = at["team_city"] + " " + at["team_name"]

    try:
        h0 = state_from_dict(ht, forced_out=out_home)
        a0 = state_from_dict(at, forced_out=out_away)
        as_of = max(pd.Timestamp(h0.as_of), pd.Timestamp(a0.as_of))
        gd = _game_date(data.get("gameDate"), as_of)
        # Only a tipoff date the CALLER supplied licenses deriving real rest.
        # When gameDate is absent, gd falls back to the snapshot date, and
        # deriving from that would re-invent the number rather than measure it,
        # so the state keeps its assumed block and says so.
        supplied_date = gd if data.get("gameDate") else None
        home = state_from_dict(ht, as_of=gd, forced_out=out_home, game_date=supplied_date)
        away = state_from_dict(at, as_of=gd, forced_out=out_away, game_date=supplied_date)
    except RequestInvalid as e:
        raise ApiError("BadRequest", e.message, 400)
    except (TypeError, ValueError, KeyError, AttributeError) as e:
        # Everything the client controls was validated above, so a failure here
        # is a state problem, not a bad request. Typed 422 rather than Flask's
        # HTML 500 page, which the front end reports as a dead backend.
        raise ApiError("StateUnavailable", "the team state could not be assembled: "
                                           + str(e), 422)

    # Fail loudly on the degenerate roster instead of serving a confident
    # probability built from all-zero differentials plus bare NaN tokens.
    for team_name, st in ((hn, home), (an, away)):
        problem = _rotation_problem(team_name, st)
        if problem is not None:
            raise ApiError("RosterUnavailable", problem, 422)

    try:
        ctx = MatchupContext(game_date=gd, home=home, away=away, game_class="2")
        x = build_matchup_vector(ctx, b.spec)
    except FeatureUnavailable as e:
        raise ApiError("FeatureUnavailable", str(e), 422)

    p_raw = float(b.model.predict_proba(x.reshape(1, -1))[0, 1])
    p = p_raw
    if b.platt is not None:
        c = float(np.clip(p_raw, 1e-6, 1 - 1e-6))
        z = float(np.log(c / (1 - c)))
        p = float(b.platt.predict_proba(np.array([[z]]))[0, 1])
    if not math.isfinite(p):
        raise ApiError("PredictionUnavailable",
                       "the model returned a non-finite probability for this matchup",
                       500)

    per, base_lo, total_lo = contributions(x, b.spec, b.meta, b.platt)
    groups = grouped(per, b.spec)

    # FAIL CLOSED on the explanation identity. See _reconciliation_residual()
    # for the argument; in one line: the contributions are computed from
    # metadata.json and the probability is computed from model.pkl, so a
    # mismatch does not mean "the explanation is broken but the number is
    # fine", it means the deployed model and its own declared parameters are
    # not the same object, and NEITHER output can be trusted. This path is
    # unreachable from any request body: only a corrupt or tampered artifact
    # gets here, which is exactly the case where nothing should be shown.
    residual = _reconciliation_residual(total_lo, p)
    if not verify_reconciliation(total_lo, p, tol=RECONCILIATION_TOLERANCE):
        sys.stderr.write(
            "MODEL INTEGRITY: the explanation does not reconcile with the "
            "served probability. build_id=" + str(b.build_id)
            + " total_logodds=" + repr(total_lo)
            + " sigmoid(total)=" + repr(sigmoid(total_lo))
            + " p_served=" + repr(p)
            + " residual=" + repr(residual)
            + " tolerance=" + repr(RECONCILIATION_TOLERANCE) + "\n")
        sys.stderr.flush()
        raise ApiError(
            "ModelIntegrity",
            "the model and its own metadata disagree: the per-factor "
            "contributions sum to a probability "
            + str(_num(residual, 6)) + " away from the one the model returned, "
            "and the tolerance is " + str(RECONCILIATION_TOLERANCE)
            + ". Refusing to serve a number whose explanation is wrong. The "
              "bundle is corrupt or was edited; rebuild it.",
            503)

    # How far this matchup sits outside the range the model was fitted on. The
    # answer is kept either way; what it is ALLOWED TO CLAIM changes.
    ext = _extrapolation(x, b.spec, b.meta)
    extrapolated = bool(ext["is_extrapolated"])

    schedule_assumed = (_schedule_assumed(ht, home) or _schedule_assumed(at, away))

    # pm_weighted belongs here because the player_talent BAR sums D_talent and
    # D_pm. Without it the sentence could only describe production, and named
    # the opposite team from its own bar whenever plus-minus was the larger half.
    hs = {"elo": home.elo, "talent": home.talent, "pm_weighted": home.pm_weighted,
          "avail_share": home.avail_share,
          "n_rot": home.n_rot, "hhi": home.hhi, "rest_c": home.rest_c,
          "b2b": home.b2b, "std_net": home.std_net,
          "schedule_assumed": schedule_assumed}
    as_ = {"elo": away.elo, "talent": away.talent, "pm_weighted": away.pm_weighted,
           "avail_share": away.avail_share,
           "n_rot": away.n_rot, "hhi": away.hhi, "rest_c": away.rest_c,
           "b2b": away.b2b, "std_net": away.std_net,
           "schedule_assumed": schedule_assumed}
    for g in groups:
        g["sentence"] = sentence_for(g["id"], hs, as_, hn, an, per)
        g["evidence"] = _evidence_for(g["id"], home, away, schedule_assumed)
        g["assumed"] = bool(schedule_assumed and g["id"] == "rest_schedule")

    hold = b.metrics.get("holdout", {})
    fold_base = hold.get("always_home", 0.55)
    if _num(fold_base) is None:
        fold_base = 0.55
    favored = hn if p >= 0.5 else an

    strength = _pick_strength(p, hn, an)
    baseline = _baseline_distance(p, fold_base)

    # The tier is a statement about the INPUTS once they leave the fitted
    # range, so it supersedes the probability-derived adjective rather than
    # joining it. pick_strength itself is left exactly as computed, because it
    # must never contradict the number printed beside it (F6); it carries the
    # flag instead, so a client can grey the chip without reinterpreting it.
    strength["extrapolated"] = extrapolated
    confidence_tier = (CONFIDENCE_TIER_EXTRAPOLATED if extrapolated
                       else strength["tier"])
    is_calibrated = bool(b.platt is not None and not extrapolated)
    if extrapolated:
        calibration_note = (
            "A Platt calibrator fitted on the prior season was applied, but it "
            "has no support at these inputs, so this probability is NOT "
            "calibrated. See the extrapolation block.")
    elif b.platt is not None:
        calibration_note = ("Platt scaled on the prior season, with every input "
                            "inside the range that calibration was measured on.")
    else:
        calibration_note = ("No calibrator is bundled, so this is the raw model "
                            "probability.")

    players = []
    roster_totals = {}
    for side, st, tid in (("home", home, h_id), ("away", away, a_id)):
        players.extend(_player_rows(side, st, tid, roster_totals))

    limitations = [
        "No injury or inactive feed exists in this dataset. Availability is "
        "PROJECTED from each player's participation in his team's last 5 games.",
        "No stint or lineup data exists, so true on/off chemistry is not "
        "computable. Rotation continuity was measured and found to add nothing "
        "beyond availability, so it is not in the model.",
        "The model sees nothing from today: no trades, no rest decisions, no "
        "late scratches.",
        REGULAR_SEASON_ONLY_LIMITATION,
        "Team state is as of " + str(b.meta["state_as_of"]) + ".",
    ]
    if schedule_assumed:
        limitations.append(
            "No game schedule is loaded, so days of rest and back-to-backs are "
            "ASSUMED neutral and equal for both teams. The rest and schedule "
            "factor is telling you nothing about this specific game.")
    if extrapolated:
        # Plain language, first in the list, because it qualifies the headline
        # number rather than a side panel.
        limitations.insert(0, ext["note"])

    return {
        "meta": {
            "build_id": b.build_id, "model": b.meta["model"],
            "state_as_of": b.meta["state_as_of"],
            "train_window": b.meta["train_window"],
            "holdout": {k: hold.get(k) for k in
                        ("n", "log_loss", "brier", "ece", "auc", "accuracy",
                         "always_home")},
            "baseline_always_home": _num(fold_base),
            "feature_count": len(b.spec.names),
            "regular_season_only": True,
        },
        "matchup": {
            "home": _side_block(hc, h_id, hn, ht, home, schedule_assumed),
            "away": _side_block(ac, a_id, an, at, away, schedule_assumed),
            "game_date": str(gd),
            "game_date_supplied": bool(data.get("gameDate")),
        },
        "schedule": {
            "assumed": bool(schedule_assumed),
            "source": "assumed_neutral" if schedule_assumed else "measured",
            "note": ("Rest and back-to-backs are assumed neutral for both teams "
                     "because no schedule is loaded."
                     if schedule_assumed else
                     "Rest and back-to-backs are derived from a real game date."),
        },
        "probability": {
            "home": _num(p, 4), "away": _num(1 - p, 4),
            # FALSE when the inputs left the fitted range, even though a
            # calibrator was applied: the claim "calibrated" is about whether
            # the calibration covers THIS input, not about which code ran.
            "calibrated": is_calibrated,
            "calibration_method": "platt_prior_season",
            "calibration_note": calibration_note,
            "extrapolated": extrapolated,
            "favored_side": strength["side"],
            "favored_team": strength["team"],
            "favored_probability": strength["favored_probability"],
            # The adjective, from the favoured side's probability only.
            "pick_strength": strength,
            # Gated on distance from 0.5, never on distance from the base rate.
            "is_toss_up": bool(abs(p - 0.5) < TOSS_UP_HALF_WIDTH),
            "toss_up_half_width": TOSS_UP_HALF_WIDTH,
            # The genuinely useful quantity: a number, with no adjective.
            "baseline_distance": baseline,
            "edge_over_baseline": _num(abs(p - fold_base), 4),
            # The single tier a client renders. Equal to pick_strength.tier
            # except when the inputs are out of support, where it is
            # "extrapolated" and the answer must not be presented as calibrated.
            "confidence_tier": confidence_tier,
            "frequency_phrase": uncertainty_phrase(p, hn, an),
        },
        "extrapolation": ext,
        "explanation": {
            "method": "exact_logistic_contributions",
            "units": "log_odds",
            "base_value_logodds": _num(base_lo, 4),
            "total_logodds": _num(total_lo, 4),
            # Always true, now BY CONSTRUCTION: a false value cannot be
            # returned, because the route above refuses the request instead.
            # The field stays so the existing client check keeps working (and
            # keeps being a tripwire if this ever regresses), joined by the
            # measured residual so the claim is checkable rather than asserted.
            "reconciles": True,
            "reconciliation_residual": _num(residual, 12),
            "reconciliation_tolerance": RECONCILIATION_TOLERANCE,
            "reconciliation_policy": ("the route fails closed with a typed "
                                      "ModelIntegrity error rather than "
                                      "serving a probability whose factor "
                                      "breakdown does not sum to it"),
            "prob_delta_note": ("group values sum exactly in log-odds; probability "
                                "deltas do NOT sum through the logistic link"),
            "groups": groups,
            "counter_case": counter_case(groups, hn, an, favored),
        },
        "players": players,
        "rotation": {
            "home": {"n_rotation": _num(home.n_rot), "minutes_hhi": _num(home.hhi, 3),
                     "talent": _num(home.talent, 2),
                     "availability_share": _num(home.avail_share, 3),
                     "table": roster_totals.get("home")},
            "away": {"n_rotation": _num(away.n_rot), "minutes_hhi": _num(away.hhi, 3),
                     "talent": _num(away.talent, 2),
                     "availability_share": _num(away.avail_share, 3),
                     "table": roster_totals.get("away")},
        },
        "limitations": limitations,
    }


def _reconciliation_residual(total_lo, p_served):
    """abs(sigmoid(sum of contributions) - the probability actually served).

    THE DECISION (task 2), stated here because it is the kind of choice a
    future reader will want argued rather than asserted: a reconciliation
    failure FAILS CLOSED with a typed 503, it does not return the probability
    with the explanation suppressed.

    Why. The two quantities come from two independent copies of the model. The
    probability comes from the pickled sklearn pipeline; the contributions come
    from `coefficients`, `intercept`, `scaler_mean` and `scaler_scale` in
    metadata.json, plus the Platt slope. The identity is exact arithmetic for a
    standardised linear model, so it cannot fail because of rounding at 1e-6,
    and it cannot fail because of anything in the request body: there is no
    input a caller can send that breaks it. It fails only when the two copies
    are not the same model, which means a corrupt, half-written or edited
    bundle.

    In that state, "suppress the explanation and flag it" assumes the pickle is
    the trustworthy one and the metadata is the broken one. Nothing establishes
    that. The pickle is equally likely to be the stale half, in which case the
    probability is the wrong number and the suppressed explanation was the
    honest one. Returning the probability would publish a figure of unknown
    provenance from a product whose entire claim is that the number and its
    reasons are the same arithmetic.

    It is also the consistent choice. bundle.py already refuses to START on a
    feature-count or feature-name mismatch between the model and the spec. This
    is the same class of defect, caught numerically instead of structurally, so
    it gets the same answer rather than a softer one. 503 rather than 500
    because it is a deployment condition that a rebuilt bundle fixes, which is
    how ModelNotLoaded is already reported, and /api/health runs the identical
    check on its probe matchup, so a monitor sees it before a user does.

    The cost is accepted explicitly: an artifact this broken serves nothing
    rather than something. That is the correct trade for a tool whose output is
    a claim about a real game.
    """
    try:
        return abs(sigmoid(float(total_lo)) - float(p_served))
    except (TypeError, ValueError, OverflowError):
        return float("inf")


@app.route("/api/predict", methods=["POST"])
def predict():
    try:
        b = get_bundle()
    except BundleError as e:
        return _err("ModelNotLoaded", str(e), 503)

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    if not isinstance(data, dict):
        return _err("BadRequest", "the request body must be a JSON object", 400)

    try:
        return _emit(_predict_payload(b, data))
    except ApiError as e:
        return _err(e.code, e.message, e.status)


# ---------------------------------------------------------------------------
# Batch predict.
# ---------------------------------------------------------------------------
# The bundle is resident and one prediction measures about 2ms, so "show me
# tonight's whole slate" costs the client N round trips for work the server
# could do in one. Two reviewers asked for this independently.
#
# The shape, in full:
#
#   POST /api/predict/batch
#   {"matchups": [{"homeTeam": "bos", "awayTeam": "lal",
#                  "gameDate": "2026-11-18",            (optional)
#                  "overrides": {"homeUnavailable": [], (optional)
#                                "awayUnavailable": []}}, ...]}
#
#   A bare JSON array of the same objects is also accepted, because that is
#   what half of callers will send.
#
#   200 {"count": n, "ok_count": k, "error_count": n-k, "max_matchups": 32,
#        "results": [{"index": 0, "ok": true, "request": {...},
#                     "summary": {...}, "prediction": {<the /api/predict body>}},
#                    {"index": 1, "ok": false, "request": {...},
#                     "error": {"code": ..., "message": ..., "status": ...,
#                               "request_id": ...}}]}
#
# PER-ITEM errors are the whole point: one unknown team code or one fully
# marked-out roster must not cost the caller the other 31 answers. The HTTP
# status therefore describes the BATCH, not the items. A 4xx comes back only
# when the envelope itself is unusable (not an object or array, no matchups
# key, empty, or past the cap), because in that case there is nothing to
# answer. Every item result carries the same typed code the single route would
# have returned for that matchup, with the status it would have carried.
#
# Validation is not re-implemented here. Each item goes through
# _predict_payload(), so the team-code check, the overrides type checks, the
# 40-per-side cap, the gameDate parse, the degenerate-roster 422, the
# out-of-support labelling and the fail-closed reconciliation gate are the same
# code, by construction and not by review.

#: The one accepted key for the array, when the body is an object.
BATCH_KEY = "matchups"

#: Echoed request fields are truncated to this, so a 60KB string in homeTeam
#: cannot be reflected back 32 times inside a response.
BATCH_ECHO_CHARS = 16


def _batch_error(code, message, status, request_id=None):
    return {"code": code, "message": message, "status": int(status),
            "request_id": request_id or uuid.uuid4().hex[:12]}


def _echo_request(item):
    """The identifying fields of one request item, bounded and normalised.

    Echoed so a caller holding 32 results does not have to zip them back
    against its own request to know which is which. `index` already does that,
    but a human reading the response needs the codes.
    """
    if not isinstance(item, dict):
        return {"homeTeam": None, "awayTeam": None, "gameDate": None}
    gd = item.get("gameDate")
    if isinstance(gd, str):
        gd_out = gd[:64]
    elif isinstance(gd, (int, float)) and not isinstance(gd, bool):
        gd_out = str(gd)
    else:
        gd_out = None
    out = {"homeTeam": None, "awayTeam": None, "gameDate": gd_out}
    for key in ("homeTeam", "awayTeam"):
        code = _team_code(item.get(key))
        out[key] = code[:BATCH_ECHO_CHARS] if code else None
    return out


def _batch_summary(payload):
    """The handful of fields a slate view actually renders, lifted to the top.

    The full single-matchup body is still returned under `prediction`; this is
    so a caller ranking 32 matchups does not have to walk 32 full payloads to
    read 32 probabilities.
    """
    prob = payload.get("probability") or {}
    matchup = payload.get("matchup") or {}
    groups = (payload.get("explanation") or {}).get("groups") or []
    top = groups[0] if groups else None
    return {
        "home_team": (matchup.get("home") or {}).get("full_name"),
        "away_team": (matchup.get("away") or {}).get("full_name"),
        "home_probability": prob.get("home"),
        "away_probability": prob.get("away"),
        "favored_side": prob.get("favored_side"),
        "favored_team": prob.get("favored_team"),
        "favored_probability": prob.get("favored_probability"),
        "confidence_tier": prob.get("confidence_tier"),
        "calibrated": prob.get("calibrated"),
        "extrapolated": prob.get("extrapolated"),
        "is_toss_up": prob.get("is_toss_up"),
        "top_factor": (None if top is None else
                       {"id": top.get("id"), "label": top.get("label"),
                        "logodds": top.get("logodds"),
                        "favors": top.get("favors")}),
    }


def _batch_items(data):
    """The item list, or an ApiError describing why the envelope is unusable."""
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        if BATCH_KEY not in data:
            raise ApiError("BadRequest",
                           'the request body must carry a "' + BATCH_KEY
                           + '" array of matchup objects, or be a bare JSON '
                             'array of them', 400)
        items = data.get(BATCH_KEY)
        if not isinstance(items, list):
            raise ApiError("BadRequest",
                           '"' + BATCH_KEY + '" must be a JSON array of '
                           'matchup objects', 400)
    else:
        raise ApiError("BadRequest",
                       'the request body must be a JSON object with a "'
                       + BATCH_KEY + '" array, or a bare JSON array', 400)
    if not items:
        raise ApiError("BadRequest",
                       "this batch carries no matchups; send at least one", 400)
    if len(items) > MAX_BATCH_MATCHUPS:
        raise ApiError("BatchTooLarge",
                       "this batch carries " + str(len(items))
                       + " matchups and the limit is "
                       + str(MAX_BATCH_MATCHUPS)
                       + "; split it into smaller requests", 400)
    return items


@app.route("/api/predict/batch", methods=["POST"])
def predict_batch():
    try:
        b = get_bundle()
    except BundleError as e:
        return _err("ModelNotLoaded", str(e), 503)

    data = request.get_json(silent=True)
    if data is None:
        return _err("BadRequest",
                    'the request body must be JSON: an object with a "'
                    + BATCH_KEY + '" array, or a bare JSON array of matchups',
                    400)
    try:
        items = _batch_items(data)
    except ApiError as e:
        return _err(e.code, e.message, e.status)

    results = []
    ok_count = 0
    for i, item in enumerate(items):
        entry = {"index": i, "ok": False, "request": _echo_request(item)}
        if not isinstance(item, dict):
            entry["error"] = _batch_error(
                "BadRequest", "each matchup must be a JSON object; item "
                + str(i) + " is a " + type(item).__name__, 400)
            results.append(entry)
            continue
        try:
            payload = _predict_payload(b, item)
        except ApiError as exc:
            entry["error"] = _batch_error(exc.code, exc.message, exc.status)
            results.append(entry)
            continue
        except Exception as exc:              # noqa: BLE001 - see below
            # A bug on one item must not take the batch down with it: the other
            # 31 answers are still correct and still useful. The traceback goes
            # to the log under a request id, exactly as the global 500 handler
            # does, and the item carries the id so the two can be joined.
            rid = uuid.uuid4().hex[:12]
            sys.stderr.write("ERROR " + rid + " batch item " + str(i) + "\n"
                             + "".join(traceback.format_exception(
                                 type(exc), exc, exc.__traceback__)))
            sys.stderr.flush()
            entry["error"] = _batch_error(
                "InternalError", "this matchup failed; the details are in the "
                "server log under this request id", 500, rid)
            results.append(entry)
            continue
        entry["ok"] = True
        entry["summary"] = _batch_summary(payload)
        entry["prediction"] = payload
        ok_count += 1
        results.append(entry)

    return _emit({
        "count": len(results),
        "ok_count": ok_count,
        "error_count": len(results) - ok_count,
        "max_matchups": MAX_BATCH_MATCHUPS,
        "max_content_bytes": MAX_CONTENT_BYTES,
        "order": ("results are in request order, and each carries the index of "
                  "the item it answers"),
        "status_policy": ("200 means the batch was accepted, not that every "
                          "item succeeded; branch on the per-item ok flag and "
                          "read the per-item error code, which is the same "
                          "code POST /api/predict would have returned for that "
                          "matchup"),
        "results": results,
    })


# ---------------------------------------------------------------------------
# Read-only routes over two artifacts that do not exist yet.
# ---------------------------------------------------------------------------
# A realized backtest track record (accuracy, log loss, calibration, biggest
# misses, accuracy by confidence tier) and a probability-interval or
# bucket-coverage table are being added to the build by separate work. Neither
# is in any bundle on disk today and every bundle built before they land will
# never carry them, so the ONLY contract these routes can safely offer is:
#
#   * find the artifact under any of the plausible names, as a file in the
#     bundle directory or as a top-level key in metrics.json (see bundle.py)
#   * pass the payload through UNTOUCHED, so whatever shape the producer chose
#     is what the client receives, with no field renamed and none dropped
#   * additionally lift the handful of fields that can be recognised by name
#     into a `summary` block, so a client can render something without knowing
#     the producer's exact spelling. Every field there may be null.
#   * return 200 with available=false and a reason when the bundle has none of
#     it. An older bundle is a normal condition, not an error, and a UI should
#     hide a panel rather than show a failure.
#
# What was ASSUMED about the shapes, stated so it can be checked against the
# real artifacts when they land, and so a mismatch is a one-line fix here:
#   1. Both artifacts are JSON objects at the top level. A top-level ARRAY is
#      also handled: it is passed through and the summary is left null.
#   2. Nothing in them is required. Every recognised key is optional and a
#      missing one yields null rather than an error.
#   3. Recognised spellings are listed in _TRACK_RECORD_FIELDS and
#      _COVERAGE_FIELDS below. Unrecognised keys are NOT dropped; they are in
#      the raw payload.
#   4. Values may be nested one level inside a container such as "summary",
#      "overall", "totals" or "headline", which is why _dig looks there too.
#   5. The payloads are small, in the kilobytes. A payload past
#      MAX_ARTIFACT_BYTES (a per-game ledger, say) is summarised and the raw
#      body is withheld with a reason rather than streamed to a browser.
#   6. These routes are READ ONLY and never write to the bundle.

#: Containers a summary figure might be nested inside.
_ARTIFACT_CONTAINERS = ("summary", "overall", "totals", "headline", "realized",
                        "all", "aggregate", "metrics")

#: canonical name -> accepted spellings, in preference order.
_TRACK_RECORD_FIELDS = {
    "n": ("n", "n_games", "n_predictions", "count", "games", "resolved"),
    "accuracy": ("accuracy", "realized_accuracy", "acc", "hit_rate",
                 "win_rate"),
    "log_loss": ("log_loss", "logloss", "realized_log_loss", "nll"),
    "brier": ("brier", "brier_score", "realized_brier"),
    "ece": ("ece", "calibration_error", "expected_calibration_error"),
    "baseline_accuracy": ("baseline_accuracy", "always_home", "baseline",
                          "always_home_accuracy"),
    "window_start": ("window_start", "since", "start", "start_date", "from",
                     "first_game"),
    "window_end": ("window_end", "through", "end", "end_date", "to",
                   "last_game"),
    "by_confidence_tier": ("by_confidence_tier", "by_tier", "tiers",
                           "accuracy_by_tier", "confidence_tiers",
                           "realized_by_tier"),
    "biggest_misses": ("biggest_misses", "worst_misses", "misses",
                       "largest_errors", "worst", "biggest_errors"),
    "calibration": ("calibration", "reliability", "reliability_bins", "bins",
                    "calibration_bins"),
}

#: canonical name -> accepted spellings, in preference order.
_COVERAGE_FIELDS = {
    "n": ("n", "n_games", "count", "games"),
    "buckets": ("buckets", "bins", "rows", "table", "coverage_by_bucket",
                "bucket_coverage"),
    "nominal_level": ("nominal_level", "level", "nominal", "nominal_coverage",
                      "confidence", "alpha"),
    "observed_coverage": ("observed_coverage", "coverage", "realized_coverage",
                          "empirical_coverage"),
    "method": ("method", "interval_method", "basis", "estimator"),
    "validated": ("validated", "gate_passed", "passes", "ok", "coverage_ok"),
    "window_start": ("window_start", "since", "start", "start_date", "from"),
    "window_end": ("window_end", "through", "end", "end_date", "to"),
}

#: A payload larger than this is summarised rather than served whole.
MAX_ARTIFACT_BYTES = 2 * 1024 * 1024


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


def _artifact_summary(payload, fields):
    """{canonical: value or None} over the spellings this code recognises.

    Looks at the root first, then at the preferred segment and its `overall`
    block, so a segmented artifact still yields a flat summary. Without this the
    summary came back entirely null on a perfectly good track record, because
    every number sat under segments[0].overall and nothing descended into it.
    """
    segment = _preferred_segment(payload)
    scopes = [payload]
    if segment is not None:
        scopes.append(segment)
        overall = segment.get("overall")
        if isinstance(overall, dict):
            scopes.append(overall)

    out = {}
    for canon, names in fields.items():
        value = None
        for scope in scopes:
            value = _dig(scope, names)
            if value is not None:
                break
        out[canon] = value
    if segment is not None:
        out["segment"] = segment.get("name")
    return out


def _artifact_size(payload):
    """Serialised size in bytes, or None when it cannot be measured."""
    try:
        return len(json.dumps(payload, default=str))
    except (TypeError, ValueError):
        return None


def _artifact_response(b, kind, filenames, metrics_keys, fields, include):
    """One read-only artifact, present or absent, always as a 200 body."""
    source, payload = b.find_extra(filenames, metrics_keys)
    problems = b.extra_problems(filenames)
    looked_for = {"files": list(filenames), "metrics_keys": list(metrics_keys)}

    if payload is None:
        if problems:
            state, reason = "unreadable", (
                "this bundle carries the " + kind + " artifact but it could "
                "not be read: " + "; ".join(str(p) for p in problems))
        else:
            state, reason = "absent", (
                "build " + str(b.build_id) + " does not carry a " + kind
                + " artifact. Bundles built before that artifact existed never "
                  "will, which is expected and not an error.")
        return {
            "kind": kind, "available": False, "state": state,
            "build_id": b.build_id, "source": None, "reason": reason,
            "looked_for": looked_for, "problems": problems,
            "summary": {canon: None for canon in fields},
            "artifact": None,
            "read_only": True,
        }

    size = _artifact_size(payload)
    oversized = bool(size is not None and size > MAX_ARTIFACT_BYTES)
    body = {
        "kind": kind, "available": True, "state": "present",
        "build_id": b.build_id, "source": source, "reason": None,
        "looked_for": looked_for, "problems": problems,
        "keys_present": (sorted(payload) if isinstance(payload, dict)
                         else None),
        "top_level_type": type(payload).__name__,
        "summary": (_artifact_summary(payload, fields)
                    if isinstance(payload, dict)
                    else {canon: None for canon in fields}),
        "summary_note": ("every field here is optional and may be null: it is "
                         "lifted from the artifact by recognising a key name, "
                         "and the artifact itself is served unchanged under "
                         "`artifact`"),
        "artifact_bytes": size,
        "read_only": True,
    }
    if include == "summary":
        body["artifact"] = None
        body["artifact_omitted"] = "the caller asked for include=summary"
    elif oversized:
        body["artifact"] = None
        body["artifact_omitted"] = (
            "the artifact is " + str(size) + " bytes, past the "
            + str(MAX_ARTIFACT_BYTES) + " byte limit for this route; read it "
            "from the bundle directly")
    else:
        body["artifact"] = payload
        body["artifact_omitted"] = None
    return body


def _artifact_include():
    want = str(request.args.get("include", "")).strip().lower()
    return "summary" if want in ("summary", "meta", "none") else "full"


@app.route("/api/track-record", methods=["GET"])
def track_record():
    try:
        b = get_bundle()
    except BundleError as e:
        return _err("ModelNotLoaded", str(e), 503)
    return _emit(_artifact_response(b, "track_record", TRACK_RECORD_FILES,
                                    TRACK_RECORD_KEYS, _TRACK_RECORD_FIELDS,
                                    _artifact_include()))


@app.route("/api/coverage", methods=["GET"])
def coverage():
    try:
        b = get_bundle()
    except BundleError as e:
        return _err("ModelNotLoaded", str(e), 503)
    return _emit(_artifact_response(b, "coverage", COVERAGE_FILES,
                                    COVERAGE_KEYS, _COVERAGE_FIELDS,
                                    _artifact_include()))


@app.route("/", methods=["GET"])
def root():
    # Methods are listed, not just paths: a client discovering the API here had
    # no way to learn that /api/predict is POST-only except by receiving an
    # HTML 405. This is the cheapest API documentation there is.
    return _emit({"service": "NBA Game Predictor API",
                    "endpoints": ["/api/health", "/api/model", "/api/teams",
                                  "/api/predict", "/api/predict/batch",
                                  "/api/track-record", "/api/coverage"],
                    "routes": [
                        {"path": "/api/health", "methods": ["GET"],
                         "note": ("proves the model can predict by running one "
                                  "fixed matchup through the serving path; "
                                  "?probe=fresh forces a new run")},
                        {"path": "/api/model", "methods": ["GET"]},
                        {"path": "/api/teams", "methods": ["GET"]},
                        {"path": "/api/predict", "methods": ["POST"],
                         "note": "one matchup"},
                        {"path": "/api/predict/batch", "methods": ["POST"],
                         "note": ('{"matchups": [...]} or a bare array, up to '
                                  + str(MAX_BATCH_MATCHUPS) + " items, with "
                                  "per-item errors and results in request "
                                  "order")},
                        {"path": "/api/track-record", "methods": ["GET"],
                         "note": ("realized backtest record if this bundle "
                                  "carries one; 200 with available=false when "
                                  "it does not")},
                        {"path": "/api/coverage", "methods": ["GET"],
                         "note": ("probability-interval or bucket-coverage "
                                  "table if this bundle carries one; 200 with "
                                  "available=false when it does not")},
                    ],
                    "max_content_bytes": MAX_CONTENT_BYTES,
                    "max_batch_matchups": MAX_BATCH_MATCHUPS})


# Eager validation, at IMPORT, below the routes. Under
# `waitress-serve --port=5000 api.app:app` a broken bundle now fails the import
# and the server refuses to serve, instead of starting clean, reporting itself
# healthy and surfacing the mismatch as a 503 on a user's first click.
validate_bundle_at_startup()


if __name__ == "__main__":
    try:
        bundle = get_bundle()
    except BundleError as exc:
        print("FATAL: " + str(exc))
        raise SystemExit(1)
    print("Loaded bundle " + bundle.build_id + " with " + str(len(bundle.teams)) + " teams")
    app.run(host="127.0.0.1", port=5000, debug=False)
