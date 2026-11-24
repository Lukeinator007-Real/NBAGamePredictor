"""An optional password and an optional rate limit, both OFF by default.

WHY THIS EXISTS, AND WHY IT IS OFF

Nothing in this project is deployed. It runs on one laptop, bound to
127.0.0.1, and in that setting a password is friction with nothing behind it
and a rate limit throttles the only caller there is. So both are off unless an
environment variable turns them on, local development is unchanged by the
presence of this module, and the whole test suite sees exactly the behaviour it
saw before.

They exist because the 2026-11-23 stress test measured what a public URL would
be signing up for:

  * ``POST /api/predict/batch`` returns 625 KB for 32 matchups in 116 ms. Public
    and unthrottled that is a cheap amplification target and an easy way to make
    somebody's hosting bill interesting. A rate limit is a prerequisite for a
    public URL, not a nicety.
  * ``docs/DATA-PROVENANCE.md`` records that whether the upstream licence
    permits publishing these derivations is an OPEN QUESTION. A password is the
    legitimate middle path for a portfolio: a hiring manager can be given a URL
    and credentials without the content being published to the world, and the
    licensing question can be answered before the password comes off rather
    than after.

WHAT THIS IS NOT

This is one process's own front door, not a security product. The password is a
single shared secret over HTTP Basic, so it is only as private as the transport:
behind TLS it is fine for a portfolio demo and in front of plain HTTP it is
readable by anything on the path. The rate limit is per process and in memory,
so two processes behind a load balancer each allow the full rate, and a restart
forgets everything. Both are stated here rather than discovered later, and
``docs/DEPLOYMENT.md`` says the same thing to whoever runs it.
"""
from __future__ import annotations

import base64
import hmac
import os
import threading
import time

#: Set this to a non-empty value and every request needs HTTP Basic credentials.
PASSWORD_ENV = "NBA_API_PASSWORD"

#: The username expected beside the password. Any value is accepted when this
#: is unset, because a single shared secret is what a portfolio link is, and
#: demanding a username nobody was told adds a failure mode and no security.
USERNAME_ENV = "NBA_API_USERNAME"

#: Requests per minute per client, or 0 and unset for no limit.
RATE_LIMIT_ENV = "NBA_API_RATE_LIMIT"

#: The realm the browser shows in its prompt.
REALM = "NBA Game Predictor"

#: The window the rate limit counts over, in seconds.
WINDOW_SECONDS = 60.0

#: The most clients tracked at once. A counter per source address is a
#: dictionary an unfriendly caller can grow by changing addresses, so it is
#: bounded: past this, the oldest entries go. The effect of hitting the cap is
#: that some callers get a fresh allowance, which is the right way for a
#: limiter to fail when it is also the thing being attacked.
MAX_TRACKED_CLIENTS = 4096


def password():
    """The configured password, or None when the gate is off."""
    value = os.environ.get(PASSWORD_ENV, "")
    return value if value else None


def username():
    """The configured username, or None when any username is accepted."""
    value = os.environ.get(USERNAME_ENV, "")
    return value if value else None


def rate_limit():
    """Requests per minute per client, or 0 when the limit is off."""
    raw = os.environ.get(RATE_LIMIT_ENV, "").strip()
    if not raw:
        return 0
    try:
        value = int(raw)
    except ValueError:
        return 0
    return value if value > 0 else 0


def _credentials(header):
    """The (user, password) in an Authorization header, or None.

    Parsed here rather than read off Flask's `request.authorization` so that
    this module has no Flask dependency and can be tested on strings.
    """
    if not header or not isinstance(header, str):
        return None
    parts = header.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "basic":
        return None
    try:
        raw = base64.b64decode(parts[1], validate=True).decode("utf-8")
    except Exception:
        return None
    if ":" not in raw:
        return None
    user, _, secret = raw.partition(":")
    return user, secret


def check_password(header):
    """True when this Authorization header may pass, false when it may not.

    True unconditionally when no password is configured, which is the shipped
    state and the only state local development ever sees.
    """
    expected = password()
    if expected is None:
        return True
    found = _credentials(header)
    if found is None:
        return False
    user, secret = found
    # compare_digest on both halves: a plain == on the password leaks its
    # length and its common prefix through timing, and the username check is
    # written the same way rather than two styles in four lines.
    expected_user = username()
    user_ok = True if expected_user is None else hmac.compare_digest(user, expected_user)
    secret_ok = hmac.compare_digest(secret, expected)
    return user_ok and secret_ok


class RateLimiter:
    """A fixed-window counter per client address.

    Fixed window rather than a token bucket because the thing being bounded is
    cost per minute and the failure being prevented is a flood, so the burst a
    fixed window allows at a boundary is not worth the extra state. It holds a
    lock around a dictionary, which is enough for a threaded WSGI server at the
    request rates this ever sees.
    """

    def __init__(self, limit=None, window=WINDOW_SECONDS, clock=time.monotonic):
        self._limit = limit
        self._window = float(window)
        self._clock = clock
        self._lock = threading.Lock()
        self._counts = {}

    def limit(self):
        """The limit in force, read from the environment unless one was given."""
        return self._limit if self._limit is not None else rate_limit()

    def check(self, client, cost=1):
        """Charge `cost` to `client`.

        Returns (allowed, retry_after_seconds). `retry_after` is 0 when
        allowed. `cost` is what makes the batch route pay for what it actually
        serves: one request returning 32 predictions and 625 KB is not one
        request's worth of work, and charging it as one is how a limit on
        request COUNT ends up bounding nothing that matters.
        """
        limit = self.limit()
        if limit <= 0:
            return True, 0
        now = self._clock()
        key = client or "unknown"
        with self._lock:
            if len(self._counts) > MAX_TRACKED_CLIENTS:
                self._prune(now)
            started, used = self._counts.get(key, (now, 0))
            if now - started >= self._window:
                started, used = now, 0
            if used + cost > limit:
                remaining = self._window - (now - started)
                return False, max(1, int(remaining) + 1)
            self._counts[key] = (started, used + cost)
            return True, 0

    def _prune(self, now):
        """Drop every window that has already expired. Caller holds the lock."""
        dead = [k for k, (started, _) in self._counts.items()
                if now - started >= self._window]
        for k in dead:
            del self._counts[k]
        if len(self._counts) > MAX_TRACKED_CLIENTS:
            # Still full of live windows, which means this is a flood rather
            # than a leak. Keep the oldest, which are the ones closest to
            # expiring anyway, and let the rest start fresh.
            ordered = sorted(self._counts.items(), key=lambda kv: kv[1][0])
            self._counts = dict(ordered[:MAX_TRACKED_CLIENTS // 2])

    def reset(self):
        with self._lock:
            self._counts = {}


def client_key(remote_addr, forwarded_for=None):
    """Which client a request counts against.

    `X-Forwarded-For` is read ONLY when a proxy is declared through
    NBA_API_TRUSTED_PROXY, because the header is caller-supplied: trusting it
    by default would let anyone reset their own counter by making one up, which
    is a rate limiter that limits nothing. Behind a real proxy every request
    arrives from the proxy's address instead, so the variable has to be set for
    the limit to be per client at all. Said here, and in docs/DEPLOYMENT.md,
    because getting this wrong is silent in both directions.
    """
    if os.environ.get("NBA_API_TRUSTED_PROXY", "").strip() and forwarded_for:
        first = str(forwarded_for).split(",")[0].strip()
        if first:
            return first
    return remote_addr or "unknown"
