"""Response shaping: the layer between a payload dict and an HTTP body.

Moved here from `api/app.py`, which went from 323 to 1,976 lines between the
review rounds with no decomposition (round 2, regression 29). This module is
the first cut and it is the right first cut, because it is the one layer with
no Flask routing in it and no model in it: every function here is a pure
function of its arguments, except the two that call `jsonify`, and those are
pure given a request context.

THE CONTRACT THIS LAYER EXISTS FOR. RFC 8259 has no NaN, Infinity or -Infinity
literal, so a bare NaN token in a response body is unparseable by every browser
JSON parser while still arriving as HTTP 200: the front end then reports a dead
backend against a healthy one. Two layers stop that. `_coerce_json` replaces
every non-finite number with null and names the field it nulled, and the app
sets `json.allow_nan = False` so anything that escapes this helper raises at
serialisation time, which Flask turns into a loud 500 rather than a silently
broken 200.

`api/app.py` re-exports every name here, so the route code and the 89 API tests
that reach for `api.app._num` and friends are untouched by the move.
"""
from __future__ import annotations

import math
import uuid

import numpy as np
from flask import jsonify

#: Bounds for the finiteness test in `_coerce_node`. The chained comparison
#: `-_INF < v < _INF` is false for NaN, inf and -inf alike and costs no
#: function call, which `math.isfinite` does at every one of the ~540 nodes in
#: a prediction body.
_INF = float("inf")


def _num(x, nd=None):
    """Scalar -> JSON-safe number, or None when the value is not finite.

    Null-with-a-flag was chosen over a 500 for an individual display number:
    the rest of the response is still correct and useful, null is parseable by
    the browser, and the `data_quality` block names every field that was
    nulled, so the UI can print "not available" instead of a confident figure
    it does not have. The loud failure is kept as the backstop: the app sets
    `json.allow_nan = False`, so any non-finite value that bypasses this helper
    raises during serialisation and becomes a 500 instead of an invalid 200.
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


def _trail_path(trail):
    """A dotted field path from a descent trail. Called only on a real null.

    Segments are dict keys as strings and list indices as integers, so the walk
    itself allocates nothing but a list append and a pop per node. The f-string
    this replaces was built at EVERY node, 483 of them per request, to name a
    field list that is empty on every healthy response: measured at 221
    microseconds a request, 31 percent of the route, for 0 bytes of output.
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
    """One node of `_coerce_json`. `trail` is pushed and popped, never formatted.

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
    bare NaN exactly like a builtin float, and np.int64 is not an int subclass
    at all, so json.dumps raises on one.

    The field paths are built LAZILY, only for a value that is actually nulled.
    See `_trail_path`.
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
    """The ONLY place an error body is serialised. Same envelope, every route."""
    return _emit({"error": {"code": code, "message": message,
                            "request_id": uuid.uuid4().hex[:12]}},
                 status, annotate=False)
