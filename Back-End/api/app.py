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
from collections import namedtuple
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
from flask import (Blueprint, Flask, abort, jsonify, request,
                   send_from_directory)
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

from nba import config
from nba.api import gate
from nba.api import ledger
from nba.api import uncertainty
from nba import release
from nba.api.bundle import (COVERAGE_FILES, COVERAGE_KEYS,
                            TRACK_RECORD_FILES, TRACK_RECORD_KEYS,
                            BundleError, StateBundle, load_current)
from nba.api.teams import CODE_TO_NAME
from nba.features.state_store import VINTAGE_KEY

# The serving layer proper lives in nba/api/routes/. Everything imported here
# is RE-EXPORTED deliberately: the routes below call these names, and so do the
# API tests, which reach for `api.app._num`, `api.app._player_rows` and the
# rest. Keeping the names bound here is what made the decomposition a pure move
# with no test edits. See nba/api/routes/__init__.py for what is in the package
# and, more usefully, for what is still in this file and why.
from nba.api.routes import (PLAYERS_PER_SIDE,  # noqa: F401  (re-exported)
                            ROSTER_NUMERIC_FIELDS, UNLISTED_STATUS,
                            _coerce_json, _coerce_node, _emit, _err,
                            _extrapolation, _num, _player_rows,
                            _rotation_problem, _sigma_row, _sigma_scan,
                            _trail_path, state_age_days)
from nba.api.routes.errors import ApiError, RequestInvalid  # noqa: F401
from nba.api.routes.matchup import (GameDate,  # noqa: F401
                                    MAX_UNAVAILABLE_PER_SIDE,
                                    PICK_STRENGTH_BANDS,
                                    RECONCILIATION_TOLERANCE,
                                    SEASON_CUTOVER_MONTH, TOSS_UP_HALF_WIDTH,
                                    _as_object, _baseline_distance,
                                    _evidence_for, _game_date, _is_toss_up,
                                    _out_list, _person_id, _pick_strength,
                                    _player_layer_staleness, _predict_payload,
                                    _raw_rest_days, _reconciliation_residual,
                                    _resolve, _rest_clipped, _schedule_assumed,
                                    _season_start_for, _side_block, _team_code)
from nba.api.routes.model_meta import (HOLDOUT_FIELDS,  # noqa: F401
                                       _SEGMENT_PREFERENCE,
                                       _calibration_block,
                                       _calibration_limitation, _dig,
                                       _holdout_uncertainty,
                                       _preferred_segment)

#: Kept under its old private name because this module used to own it.
_state_age_days = state_age_days

#: THE FACTORY (round 2, regression 29). The routes below are registered on a
#: Blueprint, not on a module-level Flask object, and `create_app()` at the
#: bottom of this file builds the application. Three things that buys:
#:
#:   * importing this module no longer has the side effect of constructing a
#:     web application, so a test, a script or another process can import the
#:     serving helpers without one;
#:   * a second application instance is possible, which is what a future
#:     deployment descriptor or an ASGI wrapper needs;
#:   * every piece of configuration that used to happen at import, scattered
#:     between the top of the file and the bottom, is in one function that
#:     states its arguments.
#:
#: `app = create_app()` still runs at import, because the documented production
#: entry point is `waitress-serve --port=5000 api.app:app` and that needs a
#: module-level WSGI callable. The difference is that the construction is now
#: one call that can be made again with different arguments.
api = Blueprint("api", __name__)

#: The largest legitimate body is a couple of hundred bytes: two team codes, an
#: optional date and two short id arrays. 64KB leaves three orders of magnitude
#: of headroom and still turns a 20MB body into an immediate 413 instead of a
#: multi-megabyte parse. The 413 handler below returns it as typed JSON, and the
#: per-side cap in _out_list() bounds the arrays INSIDE a legal body, which the
#: content length alone cannot do (40 ids fit in well under a kilobyte).
MAX_CONTENT_BYTES = 64 * 1024

#: The two route names the served-prediction ledger records under. Named here
#: rather than written as literals at the call sites so that the value in a
#: permanent record and the value in the route decorator cannot drift apart.
ROUTE_PREDICT = "/api/predict"
ROUTE_PREDICT_BATCH = "/api/predict/batch"

#: SERVING THE BUILT FRONT END FROM THIS PROCESS.
#:
#: The project ran on two origins: react-scripts on 3000 and this API on 5000.
#: That costs a CORS allowlist, makes the app depend on a port being free on
#: whatever machine it runs on (a clash moves the dev server and every request
#: then fails on CORS, looking identical to a dead backend), and means the one
#: shareable thing the product produces, a deep link, names a host nobody else
#: can reach. One process on one origin removes all three at once, and the
#: comment at DEFAULT_CORS_ORIGINS already anticipated it: port 5000 is in the
#: allowlist because that "is where a built static bundle would be served
#: from".
#:
#: Deep links are query strings, not paths, so `index.html` at "/" is the whole
#: of it: there is no SPA path rewriting here and none is needed. A request for
#: a path that is not a file in the build is a 404 in the ordinary typed JSON
#: shape, NOT index.html, because answering every unknown path with the app
#: would turn a mistyped API call into a 200 full of HTML, which is the exact
#: failure the front end's "answered, but not readable JSON" message exists for.
#:
#: Nothing is served until a build exists. With no `index.html` on disk this
#: process is the JSON API it has always been, "/" included, so a bare-API
#: deployment and the whole test suite are unaffected by the presence of this
#: code. NBA_STATIC_DIR overrides the location.
STATIC_DIR_ENV = "NBA_STATIC_DIR"
DEFAULT_STATIC_DIR = Path(__file__).resolve().parent.parent.parent / "Front-End" / "build"

#: Files a browser asks for by name at the root of a CRA build. Everything else
#: it needs lives under /static/ or /assets/ and is covered by the path rule.
ROOT_ASSET_NAMES = ("favicon.ico", "manifest.json", "robots.txt", "asset-manifest.json")


def _static_root():
    """The directory holding a built front end, or None when there is none.

    Resolved per request rather than at import so that a test, or a restart
    after `npm run build`, does not need a new process to see it.
    """
    raw = os.environ.get(STATIC_DIR_ENV, "").strip()
    try:
        root = Path(raw) if raw else DEFAULT_STATIC_DIR
        return root if (root / "index.html").is_file() else None
    except OSError:
        return None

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



def _install_cors(flask_app):
    """The allowlist, applied to one application. Called by create_app."""
    CORS(flask_app,
         # "/" is listed beside "/api/*" because the front end reads the route
         # list there to discover optional endpoints. Without it that request
         # is blocked and discovery silently falls back to guessing paths.
         resources={r"/api/*": {"origins": _cors_origins()},
                    r"/": {"origins": _cors_origins()}},
         methods=["GET", "POST", "OPTIONS"],
         supports_credentials=False)


#: Batch cap. Two reviewers asked for a batch route and both named roughly this
#: number: 32 covers any single night's slate (the league never plays more than
#: 15 games in a day) with headroom, and at a measured p50 of 1.05 ms per
#: prediction a full batch is about 34 ms of work, so the cap is about bounding
#: the RESPONSE and the worst-case request rather than about protecting the
#: model. The byte cap in MAX_CONTENT_BYTES still applies and is checked first.
#:
#: THE FIGURE, and what is actually known about it. 1.05 ms is the p50 over 300
#: requests after 60 warmups on the development machine, idle, with
#: tests/test_performance_budget.py keeping it from drifting. An earlier
#: version of this comment said "1.9ms per prediction" while
#: docs/REBUILD_NOTES.md said "p50 0.9 ms": two figures for the same quantity
#: in one repository with nothing measuring either.
#:
#: The round 2 review reported a 2.1x regression on this route, 0.95 ms to
#: 2.01 ms. The CAUSE it named was real and is fixed, worth a measured 15 to
#: 18 percent at the p50 on the tree as it now stands. The 2.1x itself is NOT supported by a
#: second observer: the same serving code measured p50 1.01 ms idle on this
#: machine, and 2.03 to 2.50 ms on this machine under load, which is the
#: reviewer's figure almost exactly. Treat the magnitude as unestablished and
#: the mechanism as closed.
MAX_BATCH_MATCHUPS = 32

#: The loaded bundle, or None while it is cold. Read on the fast path without
#: a lock; written only under _BUNDLE_LOCK below.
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
#: ONE deliberate escape, which downgrades the failure to a warning:
#: NBA_API_EAGER_BUNDLE=0, for inspecting the app in a clone with no artifacts,
#: and for the suite, which must stay COLLECTABLE in such a clone so the API
#: tests can skip with a reason rather than erroring at import (the behaviour
#: tests/test_api_contract.py depends on). Back-End/tests/conftest.py sets it,
#: explicitly and in one visible line.
#:
#: WHAT THIS REPLACED, and why it was a correctness defect rather than a
#: tidiness one (round 2, regression 29). The default used to be
#: `"pytest" not in sys.modules`. So the strictness production runs under was
#: the one branch the suite could never take: every test ran with pytest
#: imported, which meant every test ran the lenient branch, and the strict
#: branch, the one that decides whether a broken bundle takes the process down,
#: was exercised by nothing. A test suite cannot cover a decision that is made
#: by asking whether the test suite is running.
#:
#: It is now an explicit value with a production default, which the tests set
#: both ways: see tests/test_api_hardening.py.
EAGER_BUNDLE_ENV = "NBA_API_EAGER_BUNDLE"

#: Strictness when nothing says otherwise. True, because the production entry
#: point is the one with nobody watching: `waitress-serve api.app:app` must
#: fail to start on a broken bundle rather than serve 503s.
STRICT_STARTUP_DEFAULT = True

#: Values of EAGER_BUNDLE_ENV that mean "warn, do not raise".
_LENIENT_FLAGS = ("0", "false", "no", "off", "")

#: The BundleError seen at startup, or None. /api/health reports the same thing,
#: but this records that the check actually ran.
STARTUP_BUNDLE_ERROR = None


def _eager_startup_is_strict():
    """Whether a broken bundle fails the import. Configuration, not inference."""
    flag = os.environ.get(EAGER_BUNDLE_ENV)
    if flag is None:
        return STRICT_STARTUP_DEFAULT
    return flag.strip().lower() not in _LENIENT_FLAGS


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

@api.app_errorhandler(404)
def _handle_404(e):
    return _err("NotFound",
                "no such endpoint: " + request.method + " " + request.path
                + ". See /api/routes for the route list.", 404)


@api.app_errorhandler(405)
def _handle_405(e):
    allowed = sorted(getattr(e, "valid_methods", None) or [])
    detail = (" Allowed: " + ", ".join(allowed) + ".") if allowed else ""
    return _err("MethodNotAllowed",
                request.method + " is not allowed on " + request.path + "."
                + detail, 405)


@api.app_errorhandler(413)
def _handle_413(e):
    return _err("PayloadTooLarge",
                "the request body is larger than the " + str(MAX_CONTENT_BYTES)
                + " byte limit; a legitimate prediction request is a few "
                  "hundred bytes", 413)


@api.app_errorhandler(HTTPException)
def _handle_http_exception(e):
    """Any other Werkzeug abort, still as JSON rather than an HTML page."""
    status = int(getattr(e, "code", None) or 500)
    name = str(getattr(e, "name", "HTTPError") or "HTTPError")
    return _err(name.replace(" ", ""), str(getattr(e, "description", name)),
                status)


@api.app_errorhandler(Exception)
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


@api.before_app_request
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


@api.route("/api/health", methods=["GET"])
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
        "state_age_days": _num(state_age_days(b), 1),
        # What the loader knows about the running process, which until now it
        # printed to stdout at startup and no route carried (round 2, section
        # 8B). `data_provenance.state` is the field that distinguishes a bundle
        # with no record of its inputs from one whose record verifies; those
        # two used to be the same silence.
        "bundle_format": getattr(b, "bundle_format_used", None),
        "format_warnings": list(getattr(b, "format_warnings", ()) or ()),
        "data_warnings": list(getattr(b, "data_warnings", ()) or ()),
        "data_provenance": getattr(b, "data_provenance", None),
        # WHICH CODE BUILT THIS BUNDLE. A build id says when, and nothing said
        # from what. `describe_code_identity` gives the same shape for a build
        # that recorded it and one that predates the key, so an absent record
        # reads as absent rather than as a blank field somebody has to squint
        # at. Both figures are null on every bundle on disk today.
        # What the served-prediction ledger has done in THIS process: rows
        # written, rows lost to a failed write, and the last reason. A failed
        # write never reaches the reader of a prediction, so without this
        # block a ledger that stopped recording would look identical to one
        # that was recording nothing because nobody asked for a prediction.
        "request_ledger": ledger.stats(),
        "code_identity": release.describe_code_identity(b.meta),
        "git_commit": release.describe_code_identity(b.meta).get("git_commit"),
        "git_dirty": release.describe_code_identity(b.meta).get("git_dirty"),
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


#: The holdout fields served on every prediction. `*_se` and the per-season
#: block arrive beside them from the helpers below rather than from this list,
#: because they are not always present: see nba/api/uncertainty.py.
@api.route("/api/model", methods=["GET"])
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
        "holdout_uncertainty": _holdout_uncertainty(b),
        "holdout_per_season": uncertainty.per_season_spread(b.metrics),
        "calibration": _calibration_block(b),
        "baseline_raw_elo_logloss": elo.get("log_loss"),
        "reliability": hold.get("reliability", []),
        "notes": b.meta["notes"],
    })


@api.route("/api/teams", methods=["GET"])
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


@api.route(ROUTE_PREDICT, methods=["POST"])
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
        payload = _predict_payload(b, data)
    except ApiError as e:
        return _err(e.code, e.message, e.status)
    # The ledger write is the LAST thing before the response and it cannot
    # fail the request: see nba/api/ledger.py. Refusals are deliberately not
    # recorded, because a refusal served no probability and so there is
    # nothing about it to score later.
    ledger.record(payload, ROUTE_PREDICT)
    return _emit(payload)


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
        # A ranking view that cannot see a clamp warning is defect F2b in a
        # second route. The codes, not just a count, so a slate can say which
        # row is qualified and why without walking the full payload.
        "warning_codes": [w.get("code") for w in (payload.get("warnings") or [])],
        "rest_assumed": (payload.get("schedule") or {}).get("assumed"),
        "player_layer_stale": (payload.get("player_layer") or {}).get(
            "stale_across_season_boundary"),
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


@api.route(ROUTE_PREDICT_BATCH, methods=["POST"])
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
        # ONE ROW PER ITEM, inside the loop, carrying the item's index. A
        # single row per request would under-count the ledger exactly when
        # the app is used most, which is the whole failure this guards.
        ledger.record(payload, ROUTE_PREDICT_BATCH, index=i)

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


@api.route("/api/track-record", methods=["GET"])
def track_record():
    try:
        b = get_bundle()
    except BundleError as e:
        return _err("ModelNotLoaded", str(e), 503)
    return _emit(_artifact_response(b, "track_record", TRACK_RECORD_FILES,
                                    TRACK_RECORD_KEYS, _TRACK_RECORD_FIELDS,
                                    _artifact_include()))


@api.route("/api/coverage", methods=["GET"])
def coverage():
    try:
        b = get_bundle()
    except BundleError as e:
        return _err("ModelNotLoaded", str(e), 503)
    return _emit(_artifact_response(b, "coverage", COVERAGE_FILES,
                                    COVERAGE_KEYS, _COVERAGE_FIELDS,
                                    _artifact_include()))


def _route_list():
    # Methods are listed, not just paths: a client discovering the API here had
    # no way to learn that /api/predict is POST-only except by receiving an
    # HTML 405. This is the cheapest API documentation there is.
    return {"service": "NBA Game Predictor API",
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
                    "max_batch_matchups": MAX_BATCH_MATCHUPS}


@api.route("/api/routes", methods=["GET"])
def route_list():
    """The route list, at a name that cannot be taken by a static file.

    "/" served this and the front end read it to discover optional endpoints.
    Once "/" can be the application itself, discovery needs a home of its own,
    and under /api is the only place it cannot collide with a built asset. "/"
    still answers with exactly this body when no build is present, so the two
    can never describe different services: both call this function.
    """
    return _emit(_route_list())


@api.route("/", methods=["GET"])
def root():
    root_dir = _static_root()
    if root_dir is None:
        return _emit(_route_list())
    return send_from_directory(str(root_dir), "index.html")


#: The ONE rate limiter for this process. Module level, not per application,
#: because the thing being bounded is this process's own work and a second
#: application object built by a test must not quietly get a second allowance.
RATE_LIMITER = gate.RateLimiter()


def _request_cost():
    """What this request costs the rate limit.

    A batch is charged for the matchups it asks for rather than counted as one
    request. 32 matchups is 625 KB and about 116 ms of work, and a limit on
    request COUNT that prices that the same as a 19.8 KB single prediction
    bounds the wrong quantity, which is the amplification the report named.
    Read from the body WITHOUT parsing it as JSON here, because parsing before
    the limiter has spoken is work an unfriendly caller gets for free: the
    content length is a sound upper bound on item count and costs nothing.
    """
    if request.path != ROUTE_PREDICT_BATCH:
        return 1
    # Roughly 60 bytes is the smallest an item can be. The cap is the ceiling.
    length = request.content_length or 0
    return max(1, min(MAX_BATCH_MATCHUPS, int(length // 60) or 1))


def _install_gate(flask_app):
    """The password and the rate limit, both no-ops unless configured.

    One before_request, so there is one place that decides whether a request
    is answered at all, and it runs before any route, any bundle load and any
    body parse.
    """

    @flask_app.before_request
    def _gate():                       # noqa: ANN202  (Flask hook)
        if request.method == "OPTIONS":
            # The browser's preflight carries no credentials by definition, so
            # refusing it would make the password break CORS rather than
            # protect anything. It reveals nothing: the response is a header
            # set, and the request it precedes is still gated.
            return None
        if not gate.check_password(request.headers.get("Authorization")):
            response, status = _err(
                "Unauthorized",
                "this instance is password protected. Send HTTP Basic "
                "credentials, or open it in a browser and enter them when "
                "prompted.", 401)
            response.headers["WWW-Authenticate"] = (
                'Basic realm="' + gate.REALM + '", charset="UTF-8"')
            return response, status
        allowed, retry_after = RATE_LIMITER.check(
            gate.client_key(request.remote_addr,
                            request.headers.get("X-Forwarded-For")),
            _request_cost())
        if not allowed:
            response, status = _err(
                "RateLimited",
                "too many requests from this address. The limit is "
                + str(RATE_LIMITER.limit()) + " per minute, and a batch counts "
                "for the matchups it carries. Try again in "
                + str(retry_after) + " seconds.", 429)
            response.headers["Retry-After"] = str(retry_after)
            return response, status
        return None


def _serve_asset(relative):
    """One file out of the built front end, or an ordinary typed 404.

    Deliberately NOT a catch-all that returns index.html. A path that is not a
    file in the build is a 404, so a mistyped API call stays a typed JSON
    refusal instead of becoming 200 with a page of HTML in it, which is exactly
    the failure the front end's "answered, but the answer was not readable
    JSON" message had to be written for.
    """
    root_dir = _static_root()
    if root_dir is None:
        abort(404)
    try:
        # send_from_directory refuses to escape the directory; this is the
        # existence check, so a miss is OUR typed 404 and not Werkzeug's page.
        if not (root_dir / relative).is_file():
            abort(404)
    except (OSError, ValueError):
        abort(404)
    return send_from_directory(str(root_dir), relative)


#: THE RULES ARE EXPLICIT, AND THERE IS NO "/<path:anything>".
#:
#: A catch-all rule matches the PATH before the method is considered, so
#: registering one took GET /api/predict away from the 405 handler and answered
#: it with a 404 instead. The API's contract is that a wrong method on a real
#: route says so and lists the methods that work, and a static handler must not
#: be able to quietly cost it that. Naming the three shapes a CRA build
#: actually serves also means a file dropped into the build directory cannot
#: shadow a route or be fetched by guessing its name.
@api.route("/static/<path:asset>", methods=["GET"])
def static_bundle(asset):
    return _serve_asset("static/" + asset)


@api.route("/assets/<path:asset>", methods=["GET"])
def static_assets(asset):
    return _serve_asset("assets/" + asset)


def _root_asset_view(name):
    def view():
        return _serve_asset(name)
    return view


for _asset_name in ROOT_ASSET_NAMES:
    api.add_url_rule("/" + _asset_name,
                     "root_asset_" + _asset_name.replace(".", "_"),
                     _root_asset_view(_asset_name), methods=["GET"])


def create_app(validate=True, strict_startup=None, max_content_bytes=None):
    """Build, configure and return the Flask application.

    `validate` runs the eager bundle check; `strict_startup` overrides whether
    a broken bundle raises (None means read the configuration, see
    `_eager_startup_is_strict`). The eager check is deliberately the LAST step,
    after the routes are registered, so that a bundle failure in non-strict
    mode leaves a fully routed app able to report the failure on /api/health.

    Why validation happens at construction at all: under
    `waitress-serve --port=5000 api.app:app` the process used to start clean on
    a broken bundle, report itself healthy to a supervisor, and surface the
    mismatch as a 503 on some user first click.
    """
    # static_folder=None, so Flask registers NO rule of its own.
    #
    # Flask's default is a `/static/<path:filename>` rule serving `api/static`,
    # a directory that does not exist in this project and never has. It is
    # registered on the application before any blueprint, so it won. A built
    # front end puts its JavaScript and CSS under /static/, every request for
    # them reached Flask's rule, and every one of them 404ed against an empty
    # directory: the page loaded and the application never started. Turning the
    # default off leaves exactly one owner of that prefix, which is the
    # blueprint rule above that serves the build.
    flask_app = Flask("api.app", static_folder=None)
    flask_app.config["MAX_CONTENT_LENGTH"] = (
        MAX_CONTENT_BYTES if max_content_bytes is None else int(max_content_bytes))

    # RFC 8259 has no NaN, Infinity or -Infinity literal, so a bare NaN token
    # in a response body is unparseable by every browser JSON parser while
    # still arriving as HTTP 200: the front end then reports a dead backend
    # against a healthy one. Two layers stop that. _coerce_json() replaces
    # every non-finite number with null and names the field it nulled, and
    # allow_nan=False makes anything that escapes that helper raise at
    # serialisation time, which Flask turns into a loud 500 rather than a
    # silently broken 200.
    flask_app.json.allow_nan = False

    _install_cors(flask_app)
    _install_gate(flask_app)
    flask_app.register_blueprint(api)
    if validate:
        validate_bundle_at_startup(strict=strict_startup)
    return flask_app


#: The module-level WSGI callable the documented entry point names.
app = create_app()


if __name__ == "__main__":
    try:
        bundle = get_bundle()
    except BundleError as exc:
        print("FATAL: " + str(exc))
        raise SystemExit(1)
    print("Loaded bundle " + bundle.build_id + " with " + str(len(bundle.teams)) + " teams")
    app.run(host="127.0.0.1", port=5000, debug=False)
