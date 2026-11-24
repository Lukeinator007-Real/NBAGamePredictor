"""The optional password and the optional rate limit.

BOTH ARE OFF UNLESS AN ENVIRONMENT VARIABLE TURNS THEM ON, and the first two
tests here are the ones that matter most: with nothing configured, this process
behaves exactly as it did before `nba/api/gate.py` existed. Local development
is a laptop with one caller on 127.0.0.1, where a password is friction with
nothing behind it and a limit throttles the only client there is.

They exist for the public case the 2026-11-23 stress test measured.
`POST /api/predict/batch` returns 625 KB for 32 matchups in 116 ms, which
unthrottled is a cheap amplification target, and `docs/DATA-PROVENANCE.md`
records that whether the upstream licence permits publishing these derivations
is an open question, which makes a password the honest middle path for a
portfolio link rather than a precaution.
"""
from __future__ import annotations

import base64
import json
import os

import pytest

os.environ.setdefault("NBA_API_EAGER_BUNDLE", "0")

app_module = None
gate = None
IMPORT_PROBLEM = None
try:
    from api import app as app_module
    from nba.api import gate
except Exception as exc:                        # pragma: no cover - env dependent
    IMPORT_PROBLEM = f"{type(exc).__name__}: {exc}"

pytestmark = pytest.mark.skipif(app_module is None,
                                reason=f"api.app did not import: {IMPORT_PROBLEM}")


@pytest.fixture
def client():
    app_module.RATE_LIMITER.reset()
    yield app_module.app.test_client()
    app_module.RATE_LIMITER.reset()


def basic(user, secret):
    raw = base64.b64encode(f"{user}:{secret}".encode("utf-8")).decode("ascii")
    return {"Authorization": "Basic " + raw}


def body(resp):
    return json.loads(resp.get_data(as_text=True))


# ---------------------------------------------------------------------------
# Off by default. This is the shipped state.
# ---------------------------------------------------------------------------

def test_with_nothing_configured_no_password_is_asked_for(client):
    assert os.environ.get(gate.PASSWORD_ENV, "") == ""
    resp = client.get("/api/routes")
    assert resp.status_code == 200
    assert "WWW-Authenticate" not in resp.headers


def test_with_nothing_configured_there_is_no_limit(client):
    assert gate.rate_limit() == 0
    for _ in range(50):
        assert client.get("/api/routes").status_code == 200


# ---------------------------------------------------------------------------
# The password.
# ---------------------------------------------------------------------------

def test_a_request_without_credentials_is_refused_as_typed_json(client, monkeypatch):
    monkeypatch.setenv(gate.PASSWORD_ENV, "letmein")
    resp = client.get("/api/routes")
    assert resp.status_code == 401
    assert "application/json" in resp.headers.get("Content-Type", "")
    assert body(resp)["error"]["code"] == "Unauthorized"


def test_the_refusal_makes_a_browser_prompt(client, monkeypatch):
    monkeypatch.setenv(gate.PASSWORD_ENV, "letmein")
    header = client.get("/").headers.get("WWW-Authenticate", "")
    assert header.startswith("Basic realm=")
    assert gate.REALM in header


def test_the_right_password_is_let_through(client, monkeypatch):
    monkeypatch.setenv(gate.PASSWORD_ENV, "letmein")
    resp = client.get("/api/routes", headers=basic("anyone", "letmein"))
    assert resp.status_code == 200


def test_a_wrong_password_is_refused_whatever_the_username(client, monkeypatch):
    monkeypatch.setenv(gate.PASSWORD_ENV, "letmein")
    assert client.get("/api/routes", headers=basic("anyone", "letmeout")).status_code == 401
    assert client.get("/api/routes", headers=basic("", "")).status_code == 401


def test_a_username_can_be_required_too(client, monkeypatch):
    monkeypatch.setenv(gate.PASSWORD_ENV, "letmein")
    monkeypatch.setenv(gate.USERNAME_ENV, "luke")
    assert client.get("/api/routes", headers=basic("luke", "letmein")).status_code == 200
    assert client.get("/api/routes", headers=basic("someone", "letmein")).status_code == 401


def test_the_gate_covers_every_route_including_the_page(client, monkeypatch):
    """Not just /api. A password that leaves the app readable protects nothing."""
    monkeypatch.setenv(gate.PASSWORD_ENV, "letmein")
    for path in ("/", "/api/routes", "/api/health", "/api/teams", "/static/js/x.js"):
        assert client.get(path).status_code == 401, path
    assert client.post("/api/predict", json={}).status_code == 401


def test_a_preflight_is_not_refused(client, monkeypatch):
    """A browser preflight carries no credentials by definition.

    Refusing it would make the password break CORS rather than protect
    anything, and it reveals nothing: the response is a header set and the
    request it precedes is still gated.
    """
    monkeypatch.setenv(gate.PASSWORD_ENV, "letmein")
    resp = client.options("/api/predict",
                          headers={"Origin": "http://localhost:3000",
                                   "Access-Control-Request-Method": "POST"})
    assert resp.status_code != 401


@pytest.mark.parametrize("header", [
    None, "", "Bearer letmein", "Basic", "Basic !!!not base64!!!",
    "Basic " + base64.b64encode(b"no-colon-here").decode("ascii"),
])
def test_a_malformed_authorization_header_is_a_refusal_and_not_a_crash(header, monkeypatch):
    monkeypatch.setenv(gate.PASSWORD_ENV, "letmein")
    assert gate.check_password(header) is False


# ---------------------------------------------------------------------------
# The rate limit.
# ---------------------------------------------------------------------------

def test_the_limit_refuses_once_it_is_reached(client, monkeypatch):
    monkeypatch.setenv(gate.RATE_LIMIT_ENV, "3")
    for _ in range(3):
        assert client.get("/api/routes").status_code == 200
    resp = client.get("/api/routes")
    assert resp.status_code == 429
    assert body(resp)["error"]["code"] == "RateLimited"
    assert int(resp.headers["Retry-After"]) >= 1


def test_the_window_lets_a_caller_back_in(monkeypatch):
    clock = {"t": 1000.0}
    limiter = gate.RateLimiter(limit=2, window=60.0, clock=lambda: clock["t"])
    assert limiter.check("a") == (True, 0)
    assert limiter.check("a") == (True, 0)
    assert limiter.check("a")[0] is False
    clock["t"] += 61.0
    assert limiter.check("a") == (True, 0)


def test_one_caller_cannot_spend_another_caller_s_allowance():
    limiter = gate.RateLimiter(limit=1, window=60.0, clock=lambda: 0.0)
    assert limiter.check("1.2.3.4") == (True, 0)
    assert limiter.check("1.2.3.4")[0] is False
    assert limiter.check("5.6.7.8") == (True, 0)


def test_a_batch_is_charged_for_what_it_serves():
    """THE AMPLIFICATION THE REPORT NAMED.

    32 matchups is 625 KB and about 116 ms. Counting that as one request makes
    a limit on request count bound the wrong quantity entirely: at 60 per
    minute a caller could pull 37 MB a minute and never be refused.
    """
    limiter = gate.RateLimiter(limit=10, window=60.0, clock=lambda: 0.0)
    assert limiter.check("a", cost=10) == (True, 0)
    assert limiter.check("a", cost=1)[0] is False


def test_a_cost_larger_than_the_whole_limit_is_refused_rather_than_clamped():
    limiter = gate.RateLimiter(limit=5, window=60.0, clock=lambda: 0.0)
    assert limiter.check("a", cost=32)[0] is False
    # And it spent nothing, so a smaller request still goes through.
    assert limiter.check("a", cost=1) == (True, 0)


def test_the_tracking_table_cannot_grow_without_bound():
    """A counter per source address is a dictionary an attacker can grow."""
    clock = {"t": 0.0}
    limiter = gate.RateLimiter(limit=5, window=60.0, clock=lambda: clock["t"])
    for i in range(gate.MAX_TRACKED_CLIENTS * 2):
        limiter.check(f"10.0.0.{i}")
    assert len(limiter._counts) <= gate.MAX_TRACKED_CLIENTS + 1


def test_a_forwarded_header_is_ignored_unless_a_proxy_is_declared(monkeypatch):
    """Otherwise the limit limits nothing.

    X-Forwarded-For is caller-supplied. Trusting it by default would let
    anyone reset their own counter by inventing an address, so it is read only
    when NBA_API_TRUSTED_PROXY says there really is a proxy in front.
    """
    monkeypatch.delenv("NBA_API_TRUSTED_PROXY", raising=False)
    assert gate.client_key("10.0.0.1", "203.0.113.9") == "10.0.0.1"
    monkeypatch.setenv("NBA_API_TRUSTED_PROXY", "1")
    assert gate.client_key("10.0.0.1", "203.0.113.9, 10.0.0.1") == "203.0.113.9"


def test_a_bad_limit_value_turns_the_limit_off_rather_than_crashing(monkeypatch):
    monkeypatch.setenv(gate.RATE_LIMIT_ENV, "not a number")
    assert gate.rate_limit() == 0
    monkeypatch.setenv(gate.RATE_LIMIT_ENV, "-5")
    assert gate.rate_limit() == 0
    monkeypatch.setenv(gate.RATE_LIMIT_ENV, "0")
    assert gate.rate_limit() == 0
