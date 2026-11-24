"""Serving the built front end from this process, and what that must not break.

THE POINT OF THIS FILE. The project ran on two origins: react-scripts on 3000
and the API on 5000. That cost a CORS allowlist, made the app depend on a port
being free on whatever machine it runs on, and meant the one shareable thing
the product produces, a deep link, named a host nobody else could reach. One
process on one origin removes all three. The risk it introduces is the opposite
one: a static handler that answers too much, so that a mistyped API call comes
back as HTTP 200 full of HTML and the caller never learns it asked the wrong
question. Most of what is pinned below is that handler declining.

The build directory is gitignored, so it exists on a laptop and not on a CI
runner. Nothing here reads the real one: every test builds its own under
tmp_path and points NBA_STATIC_DIR at it, and conftest.py pins the variable at
a directory with no index.html for the rest of the suite, so the same assertions
hold in both places.
"""
from __future__ import annotations

import json
import os

import pytest

os.environ.setdefault("NBA_API_EAGER_BUNDLE", "0")

app_module = None
IMPORT_PROBLEM = None
try:
    from api import app as app_module
except Exception as exc:                        # pragma: no cover - env dependent
    IMPORT_PROBLEM = f"{type(exc).__name__}: {exc}"


pytestmark = pytest.mark.skipif(app_module is None,
                                reason=f"api.app did not import: {IMPORT_PROBLEM}")

INDEX = ("<!doctype html><html><head><title>NBA Game Predictor</title></head>"
         "<body><div id=\"root\"></div></body></html>")


@pytest.fixture
def built(tmp_path, monkeypatch):
    """A directory shaped like `npm run build` output, and the app pointed at it."""
    root = tmp_path / "build"
    (root / "static" / "js").mkdir(parents=True)
    (root / "assets").mkdir()
    (root / "index.html").write_text(INDEX, encoding="utf-8")
    (root / "static" / "js" / "main.abc123.js").write_text("console.log(1);\n",
                                                           encoding="utf-8")
    (root / "assets" / "app-mark.svg").write_text("<svg/>", encoding="utf-8")
    (root / "favicon.ico").write_bytes(b"\x00\x00\x01\x00")
    monkeypatch.setenv(app_module.STATIC_DIR_ENV, str(root))
    return root


@pytest.fixture
def client():
    return app_module.app.test_client()


def typed_json_error(resp, status):
    """A refusal in the API's own envelope, never a page."""
    assert resp.status_code == status, resp.get_data(as_text=True)[:300]
    assert "application/json" in resp.headers.get("Content-Type", "")
    body = json.loads(resp.get_data(as_text=True))
    assert "error" in body and "code" in body["error"]
    return body


# ---------------------------------------------------------------------------
# With no build on disk, this is the JSON API it has always been.
# ---------------------------------------------------------------------------

def test_without_a_build_the_root_is_still_the_route_list(client):
    # conftest.py points NBA_STATIC_DIR at a directory with no index.html, so
    # this is the no-build branch without any per-test setup.
    body = json.loads(client.get("/").get_data(as_text=True))
    assert body["service"] == "NBA Game Predictor API"
    assert isinstance(body["routes"], list) and body["routes"]


def test_without_a_build_an_asset_path_is_a_typed_404(client):
    typed_json_error(client.get("/static/js/main.abc123.js"), 404)


def test_a_directory_that_does_not_exist_is_not_a_crash(client, monkeypatch):
    monkeypatch.setenv(app_module.STATIC_DIR_ENV, "/no/such/place/at/all")
    body = json.loads(client.get("/").get_data(as_text=True))
    assert body["service"] == "NBA Game Predictor API"


# ---------------------------------------------------------------------------
# The route list keeps a home of its own, whichever branch "/" takes.
# ---------------------------------------------------------------------------

def test_the_route_list_has_its_own_route(client):
    body = json.loads(client.get("/api/routes").get_data(as_text=True))
    assert body["service"] == "NBA Game Predictor API"
    paths = [r["path"] for r in body["routes"]]
    assert "/api/predict" in paths
    assert "/api/teams" in paths


def test_the_two_route_lists_are_the_same_list(client):
    """"/" and /api/routes must never describe different services."""
    at_root = json.loads(client.get("/").get_data(as_text=True))
    at_api = json.loads(client.get("/api/routes").get_data(as_text=True))
    assert at_root == at_api


def test_the_route_list_survives_the_front_end_taking_the_root(client, built):
    # The front end reads this to discover optional endpoints. When "/" became
    # the application, discovery had to move or it would silently fall back to
    # guessing paths against a page of HTML.
    body = json.loads(client.get("/api/routes").get_data(as_text=True))
    assert body["service"] == "NBA Game Predictor API"


def test_a_404_points_at_the_route_list_and_not_at_the_app(client):
    body = typed_json_error(client.get("/api/nope"), 404)
    assert "/api/routes" in body["error"]["message"]


# ---------------------------------------------------------------------------
# With a build, the app is served, and only the app.
# ---------------------------------------------------------------------------

def test_the_root_serves_the_page(client, built):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers.get("Content-Type", "")
    assert "<div id=\"root\">" in resp.get_data(as_text=True)


def test_the_bundle_and_the_assets_are_served(client, built):
    js = client.get("/static/js/main.abc123.js")
    assert js.status_code == 200
    assert "console.log(1);" in js.get_data(as_text=True)
    assert client.get("/assets/app-mark.svg").status_code == 200
    assert client.get("/favicon.ico").status_code == 200


def test_an_unknown_path_is_a_typed_404_and_not_the_page(client, built):
    """NOT an SPA catch-all, deliberately.

    Deep links in this product are query strings, so index.html at "/" is the
    whole of it. Answering every unknown path with the page would turn a
    mistyped API call into 200 with HTML in it, which is precisely the failure
    the front end's "answered, but the answer was not readable JSON" message
    had to be written for.
    """
    body = typed_json_error(client.get("/whatever/not/here"), 404)
    assert "no such endpoint" in body["error"]["message"]
    assert "<html" not in body["error"]["message"].lower()


def test_a_missing_file_under_a_real_asset_prefix_is_a_typed_404(client, built):
    typed_json_error(client.get("/static/js/not-built.js"), 404)


def test_an_api_path_is_never_served_from_disk(client, built):
    """A file in the build directory cannot shadow or impersonate a route."""
    (built / "api").mkdir()
    (built / "api" / "predict").write_text("{\"probability\": 0.99}", encoding="utf-8")
    body = typed_json_error(client.get("/api/predict"), 405)
    assert "GET is not allowed" in body["error"]["message"]
    typed_json_error(client.get("/api/not-a-route"), 404)


def test_the_api_still_answers_normally_with_a_build_present(client, built):
    resp = client.get("/api/routes")
    assert resp.status_code == 200
    assert "application/json" in resp.headers.get("Content-Type", "")


@pytest.mark.parametrize("path", [
    "../package.json",
    "..%2fpackage.json",
    "static/../../package.json",
])
def test_a_path_cannot_escape_the_build_directory(client, built, path):
    resp = client.get("/" + path)
    assert resp.status_code in (400, 404), resp.get_data(as_text=True)[:200]
    assert "\"name\"" not in resp.get_data(as_text=True)


def test_a_root_level_file_not_on_the_allowed_list_is_refused(client, built):
    """Only the handful of names a browser asks for at the root are served.

    A build directory is a deployment artifact and anything can end up in it,
    including source maps and the build's own manifest of secrets-adjacent
    paths. Serving an explicit list rather than "whatever is there" is the
    cheaper half of not having to audit it.
    """
    (built / "notes.txt").write_text("internal", encoding="utf-8")
    typed_json_error(client.get("/notes.txt"), 404)
