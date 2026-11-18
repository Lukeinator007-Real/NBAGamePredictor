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
"""
from __future__ import annotations

import math
import os
import sys
import threading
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
from nba.api.bundle import BundleError, StateBundle, load_current
from nba.api.teams import CODE_TO_NAME
from nba.explain.contributions import contributions, grouped, verify_reconciliation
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
     resources={r"/api/*": {"origins": _cors_origins()}},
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


def reset_bundle_cache():
    """Forget the loaded bundle AND the cached failure. For tests and reloads."""
    global BUNDLE, BUNDLE_ERROR, BUNDLE_LOAD_ATTEMPTS
    with _BUNDLE_LOCK:
        BUNDLE = None
        BUNDLE_ERROR = None
        BUNDLE_LOAD_ATTEMPTS = 0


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
#:     artifacts (the pickles are gitignored).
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
        get_bundle()
    except BundleError as exc:
        STARTUP_BUNDLE_ERROR = exc
        sys.stderr.write("FATAL: the model bundle did not validate: "
                         + str(exc) + "\n")
        sys.stderr.flush()
        if strict:
            raise
        return exc
    STARTUP_BUNDLE_ERROR = None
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


def _coerce_json(obj, path="", nulled=None):
    """Deep copy of `obj` with every non-finite number replaced by None.

    Returns (clean, nulled_field_paths). numpy scalars are normalised too:
    np.float64("nan") is a float subclass, so json.dumps would write it as a
    bare NaN exactly like a builtin float.
    """
    if nulled is None:
        nulled = []
    if isinstance(obj, dict):
        clean = {}
        for k, v in obj.items():
            child = f"{path}.{k}" if path else str(k)
            clean[k] = _coerce_json(v, child, nulled)[0]
        return clean, nulled
    if isinstance(obj, (list, tuple)):
        return ([_coerce_json(v, f"{path}[{i}]", nulled)[0]
                 for i, v in enumerate(obj)], nulled)
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj), nulled
    if isinstance(obj, (int, np.integer)):
        return int(obj), nulled
    if isinstance(obj, (float, np.floating)):
        v = float(obj)
        if not math.isfinite(v):
            nulled.append(path or "<root>")
            return None, nulled
        return v, nulled
    return obj, nulled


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


def _sigma_rows(x, spec, meta):
    """Per-feature standardised distance from the TRAINING mean.

    sigma_j = (x_j - scaler_mean_j) / scaler_scale_j, which is literally the
    number the fitted pipeline feeds its logistic, so "how far outside the
    fitted range is this input" needs no new artifact: both statistics are
    already in metadata.json. Returns (rows, unscored_feature_names).
    """
    thr = float(EXTRAPOLATION_SIGMA_THRESHOLD)
    mean = meta.get("scaler_mean") or {}
    scale = meta.get("scaler_scale") or {}
    rows, unscored = [], []
    for i, name in enumerate(spec.names):
        v = _num(x[i]) if i < len(x) else None
        m = _num(mean.get(name))
        sd = _num(scale.get(name))
        if v is None or m is None or sd is None or sd <= 0.0:
            # A degenerate or absent scaler statistic cannot be turned into a
            # distance. Say so by name rather than quietly scoring it 0.
            unscored.append(name)
            continue
        z = (v - m) / sd
        try:
            feat = spec.by_name(name)
            group, desc = feat.group, feat.description
        except KeyError:                       # pragma: no cover - spec drift
            group, desc = None, ""
        rows.append({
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
        })
    return rows, unscored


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
    rows, unscored = _sigma_rows(x, spec, meta)
    scored = [r for r in rows if r["abs_sigma"] is not None]
    out = sorted([r for r in scored if r["abs_sigma"] > thr],
                 key=lambda r: -r["abs_sigma"])
    worst = max(scored, key=lambda r: r["abs_sigma"]) if scored else None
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


@app.route("/api/health", methods=["GET"])
def health():
    try:
        b = get_bundle()
    except BundleError as e:
        return _err("ModelNotLoaded", str(e), 503)
    return _emit({"status": "healthy", "model_loaded": True,
                    "build_id": b.build_id, "teams": len(b.teams)})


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

    hc = _team_code(data.get("homeTeam"))
    ac = _team_code(data.get("awayTeam"))
    if not hc or not ac:
        return _err("BadRequest", "homeTeam and awayTeam are required", 400)
    if hc == ac:
        return _err("BadRequest", "a team cannot play itself", 400)

    h_id = _resolve(b, hc)
    a_id = _resolve(b, ac)
    if h_id is None:
        return _err("UnknownTeam", "unknown team code: " + hc, 404)
    if a_id is None:
        return _err("UnknownTeam", "unknown team code: " + ac, 404)

    # Validate the body BEFORE it reaches pandas or state_from_dict: a garbage
    # gameDate, a non-dict overrides, a scalar in place of a list or a
    # non-integer player id all used to raise outside any handler and return
    # Flask's HTML 500 page.
    try:
        ov = _as_object(data.get("overrides"), "overrides")
        out_home = _out_list(ov, "homeUnavailable")
        out_away = _out_list(ov, "awayUnavailable")
    except RequestInvalid as e:
        return _err("BadRequest", e.message, 400)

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
        return _err("BadRequest", e.message, 400)
    except (TypeError, ValueError, KeyError, AttributeError) as e:
        # Everything the client controls was validated above, so a failure here
        # is a state problem, not a bad request. Typed 422 rather than Flask's
        # HTML 500 page, which the front end reports as a dead backend.
        return _err("StateUnavailable", "the team state could not be assembled: "
                                        + str(e), 422)

    # Fail loudly on the degenerate roster instead of serving a confident
    # probability built from all-zero differentials plus bare NaN tokens.
    for team_name, st in ((hn, home), (an, away)):
        problem = _rotation_problem(team_name, st)
        if problem is not None:
            return _err("RosterUnavailable", problem, 422)

    try:
        ctx = MatchupContext(game_date=gd, home=home, away=away, game_class="2")
        x = build_matchup_vector(ctx, b.spec)
    except FeatureUnavailable as e:
        return _err("FeatureUnavailable", str(e), 422)

    p_raw = float(b.model.predict_proba(x.reshape(1, -1))[0, 1])
    p = p_raw
    if b.platt is not None:
        c = float(np.clip(p_raw, 1e-6, 1 - 1e-6))
        z = float(np.log(c / (1 - c)))
        p = float(b.platt.predict_proba(np.array([[z]]))[0, 1])
    if not math.isfinite(p):
        return _err("PredictionUnavailable",
                    "the model returned a non-finite probability for this matchup", 500)

    per, base_lo, total_lo = contributions(x, b.spec, b.meta, b.platt)
    groups = grouped(per, b.spec)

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
    for side, st, tid in (("home", home, h_id), ("away", away, a_id)):
        sw = sum(s.weight for s in st.roster.players) or 1.0
        for s in sorted(st.roster.players, key=lambda q: -q.weight)[:12]:
            share = s.weight / sw
            players.append({
                "person_id": s.person_id, "name": s.name, "side": side, "team_id": tid,
                "exp_minutes": _num(s.exp_min, 1), "minute_share": _num(share, 4),
                "participation_rate": _num(s.part, 3),
                "gs36": _num(s.gs36, 2), "pm36": _num(s.pm36, 2),
                "contribution": _num(share * s.gs36, 3),
                "status": "user_marked_out" if s.is_forced_out else "projected_in_rotation",
            })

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

    return _emit({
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
            "reconciles": bool(verify_reconciliation(total_lo, p)),
            "prob_delta_note": ("group values sum exactly in log-odds; probability "
                                "deltas do NOT sum through the logistic link"),
            "groups": groups,
            "counter_case": counter_case(groups, hn, an, favored),
        },
        "players": players,
        "rotation": {
            "home": {"n_rotation": _num(home.n_rot), "minutes_hhi": _num(home.hhi, 3),
                     "talent": _num(home.talent, 2),
                     "availability_share": _num(home.avail_share, 3)},
            "away": {"n_rotation": _num(away.n_rot), "minutes_hhi": _num(away.hhi, 3),
                     "talent": _num(away.talent, 2),
                     "availability_share": _num(away.avail_share, 3)},
        },
        "limitations": limitations,
    })


@app.route("/", methods=["GET"])
def root():
    # Methods are listed, not just paths: a client discovering the API here had
    # no way to learn that /api/predict is POST-only except by receiving an
    # HTML 405. This is the cheapest API documentation there is.
    return _emit({"service": "NBA Game Predictor API",
                    "endpoints": ["/api/health", "/api/model", "/api/teams",
                                  "/api/predict"],
                    "routes": [{"path": "/api/health", "methods": ["GET"]},
                               {"path": "/api/model", "methods": ["GET"]},
                               {"path": "/api/teams", "methods": ["GET"]},
                               {"path": "/api/predict", "methods": ["POST"]}],
                    "max_content_bytes": MAX_CONTENT_BYTES})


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
