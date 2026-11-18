"""Typed errors the serving layer raises, and what each one becomes.

Moved out of `api/app.py` (round 2, regression 29). `api/app.py` re-exports
both classes, so the error handlers and every `except app_module.RequestInvalid`
in the suite are unchanged by the move.
"""
from __future__ import annotations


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
