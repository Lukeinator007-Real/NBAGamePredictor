"""The serving layer's shape: the factory, the package, and the two directions.

Round 2, regression 29, which was four findings in one paragraph:

  * `api/app.py` went from 323 to 1,976 lines with no decomposition, while
    `nba/api/routes/__init__.py` sat at zero bytes, tracked and imported by
    nothing, for two review rounds;
  * importing the module built a web application as a side effect, so there was
    no way to construct a second one or to construct one differently;
  * `nba/train/run_training.py` imported the SERVING loader, an upward
    dependency from the build side onto the process that answers users;
  * `sys.path` patches had gone from 3 to 7, one of which put a directory of
    loose scripts at position zero for the life of a training run.

These tests hold the shape rather than the line count, because a line count is
not the property anybody actually wants. Every one of them reads source or
imports a module, so none is gated on data or on a bundle.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from nba import paths

BACKEND = paths.BACKEND
ROUTES = BACKEND / "nba" / "api" / "routes"

app_module = None
IMPORT_PROBLEM = None
try:
    from api import app as app_module          # noqa: F401  (namespace package)
except Exception as exc:                        # pragma: no cover - env dependent
    IMPORT_PROBLEM = f"{type(exc).__name__}: {exc}"

needs_app = pytest.mark.skipif(
    app_module is None,
    reason=f"api.app could not be imported ({IMPORT_PROBLEM})")


def _code(path):
    """Source with comments stripped, so prose about a thing is not the thing."""
    return "\n".join(line.split("#")[0]
                     for line in Path(path).read_text(encoding="utf-8").splitlines())


# --------------------------------------------------------------------------
# The package that was an empty promise.
# --------------------------------------------------------------------------

def test_the_routes_package_holds_code():
    """It was zero bytes, tracked, and imported by nothing, for two rounds."""
    init = ROUTES / "__init__.py"
    assert init.is_file()
    assert init.stat().st_size > 0, (
        "nba/api/routes/__init__.py is empty again. Either it holds the "
        "serving layer or it should not be tracked: an empty tracked package "
        "is an intention, and two review rounds showed nobody acts on one.")
    modules = sorted(p.name for p in ROUTES.glob("*.py"))
    for name in ("__init__.py", "errors.py", "matchup.py", "roster.py",
                 "shaping.py", "support.py"):
        assert name in modules, (name, modules)


def test_the_routes_package_needs_no_flask_app_to_import():
    """The rule that decided what could move: pure functions, no app object."""
    from nba.api import routes

    assert routes.__all__
    for name in routes.__all__:
        assert hasattr(routes, name), name


def test_api_app_re_exports_every_name_the_package_defines():
    """What made the move a pure move: nothing that reached for api.app changed."""
    from nba.api import routes

    assert app_module is not None, IMPORT_PROBLEM
    missing = [n for n in routes.__all__ if not hasattr(app_module, n)]
    assert missing == [], (
        "api/app.py stopped re-exporting " + repr(missing) + ". The 89 API "
        "tests reach for these names on api.app, so dropping one turns a code "
        "move into a test rewrite.")


@needs_app
def test_the_moved_helpers_are_the_same_objects_not_copies():
    from nba.api.routes import matchup, roster, shaping, support

    assert app_module._num is shaping._num
    assert app_module._coerce_json is shaping._coerce_json
    assert app_module._player_rows is roster._player_rows
    assert app_module._extrapolation is support._extrapolation
    assert app_module._predict_payload is matchup._predict_payload


# --------------------------------------------------------------------------
# The factory.
# --------------------------------------------------------------------------

@needs_app
def test_create_app_builds_a_working_application():
    built = app_module.create_app(validate=False)
    assert built is not app_module.app, "the factory returned the module global"
    rules = {r.rule for r in built.url_map.iter_rules()}
    for path in ("/", "/api/health", "/api/model", "/api/teams",
                 "/api/predict", "/api/predict/batch", "/api/track-record",
                 "/api/coverage"):
        assert path in rules, (path, sorted(rules))


@needs_app
def test_two_applications_can_exist_at_once():
    """The property an import-time global cannot have."""
    a = app_module.create_app(validate=False)
    b = app_module.create_app(validate=False)
    assert a is not b
    assert {r.rule for r in a.url_map.iter_rules()} == {
        r.rule for r in b.url_map.iter_rules()}


@needs_app
def test_a_freshly_built_app_carries_the_body_cap_and_the_nan_contract():
    built = app_module.create_app(validate=False)
    assert built.config["MAX_CONTENT_LENGTH"] == app_module.MAX_CONTENT_BYTES
    assert built.json.allow_nan is False

    tiny = app_module.create_app(validate=False, max_content_bytes=16)
    assert tiny.config["MAX_CONTENT_LENGTH"] == 16


@needs_app
def test_a_freshly_built_app_answers_errors_as_json_not_html():
    """The error handlers are registered app-wide from the blueprint."""
    client = app_module.create_app(validate=False).test_client()
    for resp in (client.get("/api/nope"), client.get("/nope"),
                 client.get("/api/predict")):
        assert resp.status_code in (404, 405)
        assert resp.content_type.startswith("application/json"), resp.content_type
        assert "code" in resp.get_json()["error"]


@needs_app
def test_the_factory_honours_the_strictness_argument():
    """Strictness is an argument and a configuration value, never a sniff."""
    from nba.api.bundle import BundleError

    def failing_load():
        raise BundleError("stub: factory strictness")

    original = app_module.load_current
    original_startup = app_module.STARTUP_BUNDLE_ERROR
    try:
        app_module.load_current = failing_load
        app_module.reset_bundle_cache()
        with pytest.raises(BundleError):
            app_module.create_app(strict_startup=True)

        app_module.reset_bundle_cache()
        built = app_module.create_app(strict_startup=False)
        assert built is not None
        assert isinstance(app_module.STARTUP_BUNDLE_ERROR, BundleError)
    finally:
        # A stub left in the module global would make every later test in the
        # session predict against an object that is not a model.
        app_module.load_current = original
        app_module.reset_bundle_cache()
        app_module.STARTUP_BUNDLE_ERROR = original_startup


# --------------------------------------------------------------------------
# The two directions, and the path patches.
# --------------------------------------------------------------------------

def test_the_trainer_does_not_import_the_serving_loader():
    code = _code(BACKEND / "nba" / "train" / "run_training.py")
    for bad in ("from ..api import", "from nba.api import", "import nba.api",
                "from ..api.bundle", "from nba.api.bundle"):
        assert bad not in code, (
            "run_training.py imports the serving loader again (" + bad + "). "
            "The shared vocabulary is nba/provenance.py; the trainer must not "
            "depend upward on the process that answers users.")
    assert "provenance" in code, (
        "the trainer no longer reads the fingerprint vocabulary from anywhere, "
        "which probably means it grew its own copy of the key names")


def test_the_loader_and_the_trainer_agree_because_they_share_a_module():
    from nba import provenance
    from nba.api import bundle as loader
    from nba.train import run_training

    for name in ("FINGERPRINT_SCHEMA", "FINGERPRINT_KEY", "DELTA_POINTER_KEY",
                 "CHEAP_FINGERPRINT_FIELDS", "BUILD_ONLY_FINGERPRINT_FIELDS"):
        assert getattr(loader, name) is getattr(provenance, name), name
    assert run_training.provenance is provenance


def test_no_module_in_the_package_puts_the_scripts_directory_on_sys_path():
    """One patch inserted a directory of LOOSE SCRIPTS at position zero.

    For the rest of the process, so every later `import <anything>` in a
    training run resolved against it first. That is the one with the named
    harm, and the manifest is now loaded by path instead.

    This does NOT ban every patch, and the narrowing is deliberate rather than
    a concession. `nba/release.py` puts `Back-End` on the path because `api` is
    a namespace package BESIDE `nba` rather than inside it, which is the same
    thing every entry point in this repository already does, and it guards
    against inserting twice and restores nothing because nothing is
    temporarily changed. What the review's count of seven was really about is a
    package that installs itself somewhere surprising, so that is what is
    asserted: no scripts directory, and a ceiling of one patch, so a third has
    to be argued for in a commit rather than added in passing.
    """
    pattern = re.compile(r"sys\.path\.(?:insert|append)")
    patches = {}
    for path in sorted((BACKEND / "nba").rglob("*.py")):
        hits = [line.strip() for line in _code(path).splitlines()
                if pattern.search(line)]
        if hits:
            patches[str(path.relative_to(BACKEND))] = hits

    scripts_patchers = {f: h for f, h in patches.items()
                        if any("scripts" in line for line in h)}
    assert scripts_patchers == {}, (
        "a module inside the nba package puts a scripts directory on sys.path "
        "again: " + repr(scripts_patchers) + ". Every later import in that "
        "process then resolves against a folder of loose files first. Load the "
        "one module you want by path, as run_training does.")

    total = sum(len(h) for h in patches.values())
    assert total <= 1, (
        "the nba package now patches sys.path " + str(total) + " times: "
        + repr(patches) + ". A package should be importable, not "
        "self-installing. If a second one is genuinely needed, raise this "
        "ceiling in the same commit and say what it buys.")
    for file, hits in patches.items():
        source = _code(BACKEND / file)
        assert "not in sys.path" in source, (
            file + " patches sys.path without guarding against doing it "
            "twice, so a repeated call grows the path forever")


def test_the_manifest_loads_without_touching_sys_path_or_the_bare_name():
    """`import data_manifest` must not start working as a side effect.

    The assertion is on what the CALL changes, not on the state of sys.path,
    because `tests/test_data_manifest.py` legitimately puts the scripts
    directory on the path for its own purposes and the two must not fight.
    """
    import sys

    from nba.train import run_training

    before_path = list(sys.path)
    had_bare_name = "data_manifest" in sys.modules

    module = run_training._data_manifest_module()

    assert module.__name__ == "nba_scripts_data_manifest"
    assert hasattr(module, "ROOTS")

    # The script self-installs `Back-End` on sys.path when it executes, because
    # it has to be runnable as `python scripts/data_manifest.py`, and that is
    # one of the three legitimate patches. What must not come back is the
    # SCRIPTS directory, which is the one that made every later import in a
    # training run resolve against a folder of loose files first.
    added = [p for p in sys.path if p not in before_path]
    scripts = str((BACKEND / "scripts").resolve())
    assert scripts not in added, (
        "_data_manifest_module put the scripts directory on sys.path again: "
        + repr(added))
    assert ("data_manifest" in sys.modules) is had_bare_name, (
        "loading the manifest made `import data_manifest` start working")
