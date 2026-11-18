"""The degradation matrix: every broken deploy state, as one executable table.

WHY THIS FILE EXISTS. Two reviewers rediscovered the bundle failure contract
by hand, in two separate rounds, with throwaway scripts that were not in the
repository. The seventeen rows below are the deploy states that actually
happen: a pointer that names nothing, a half-copied directory, a truncated
file, a file of garbage, a stale checksum, a checksum repaired over a tampered
model, and an empty ``metrics.json``. Each row asserts the status code and the
typed ``error.code`` on BOTH ``/api/health`` and ``/api/predict``, because a
monitor reads one and a user hits the other and they must agree about whether
the model works.

THE SHAPE OF THE CONTRACT, which the table makes readable at a glance:

  * A bundle that cannot LOAD is 503 ``ModelNotLoaded`` on both routes. Every
    exception class a half-copied or hand-edited bundle can produce is
    re-raised as ``BundleError`` by the loader, which is the only type the
    503 path catches; anything else became an HTML 500 on every route,
    including /api/health, which is backwards for the most likely failure.
  * A bundle that LOADS but cannot be trusted is 503 ``ModelIntegrity`` on
    /api/predict and 503 ``ModelProbeFailed`` on /api/health. The probability
    comes from ``model.json`` and the contributions come from
    ``metadata.json``, and the two must reconcile to 1e-6, so a tamper that
    defeats the checksum is still caught by the other copy of the model.
  * One row does NOT hold today, and it is marked xfail with the line that
    causes it. That row is the point of the table.

THE FAILING ROW. With ``metrics.json`` replaced by ``{}`` the API answers 200
and reports itself healthy, every ``meta.holdout`` figure null, while
``api/app.py:1257`` and ``:1259`` fall back to a hardcoded ``0.55`` which the
new ``baseline_distance`` block then labels "always-pick-home holdout rate"
and the front end prints as a measurement. The honesty panel is this product's
central claim and in that state it states a measurement that was never made.
``metrics.json`` carries no integrity envelope, unlike ``model.json`` and
``team_state.json``, so a half-written one is an ordinary deploy state rather
than a contrived one. The correct expectation is written below as the
expectation, and the fix belongs in ``api/app.py``, which this module does not
own.

HOW EACH ROW IS BUILT. A byte copy of the real promoted build into
``tmp_path``, one mutation applied, ``nba.paths.ARTIFACTS`` monkeypatched at it
and the app's bundle cache reset. Nothing here writes anywhere under the
repository's own ``artifacts/``, and the cache is reset again afterwards so the
next test in the session loads the real bundle.
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

# Must precede the api.app import: app.py validates the bundle at import and
# raises when strict, and this suite has to stay collectable in a clone with no
# bundle so these tests can skip with a reason instead of erroring at import.
os.environ.setdefault("NBA_API_EAGER_BUNDLE", "0")

from nba import bundle_format, paths                 # noqa: E402
from nba.api import bundle as api_bundle              # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
ARTIFACTS = BACKEND / "artifacts"

app_module = None
IMPORT_PROBLEM = None
try:
    from api import app as app_module                 # noqa: E402,F401
except Exception as exc:                              # pragma: no cover
    IMPORT_PROBLEM = type(exc).__name__ + ": " + str(exc)


def _promoted_build():
    """The promoted build, if it loads. These rows degrade a WORKING bundle."""
    ptr = ARTIFACTS / "CURRENT"
    if not ptr.is_file():
        return None
    name = ptr.read_text(encoding="utf-8").strip()
    if not name or not (ARTIFACTS / name).is_dir():
        return None
    try:
        api_bundle.StateBundle(name)
    except Exception:                                 # noqa: BLE001
        return None
    return name


BUILD = _promoted_build()
READY = app_module is not None and BUILD is not None
SKIP_REASON = (
    "api.app could not be imported (" + str(IMPORT_PROBLEM) + ")"
    if app_module is None else
    "artifacts/CURRENT does not name a bundle that loads, so there is no "
    "working deploy to degrade")

pytestmark = pytest.mark.skipif(not READY, reason=SKIP_REASON)

#: The typed codes this table expects. Spelled out rather than imported so a
#: rename in app.py fails this table loudly instead of silently agreeing.
NOT_LOADED = "ModelNotLoaded"
INTEGRITY = "ModelIntegrity"
PROBE_FAILED = "ModelProbeFailed"


# ---------------------------------------------------------------------------
# Mutations. Each takes (artifacts_root, build_dir) and breaks one thing.
# ---------------------------------------------------------------------------

def _remove_pointer(root, d):
    (root / "CURRENT").unlink()


def _pointer_to_nothing(root, d):
    (root / "CURRENT").write_text("20990101T000000Z_specnope000",
                                  encoding="utf-8")


def _pointer_is_a_path(root, d):
    (root / "CURRENT").write_text("../../etc", encoding="utf-8")


def _pointer_is_empty(root, d):
    (root / "CURRENT").write_text("", encoding="utf-8")


def _half_copied(root, d):
    """The state a copy interrupted part way through leaves behind."""
    for name in ("metadata.json", "metrics.json"):
        (d / name).unlink()


def _truncate_model(root, d):
    p = d / "model.json"
    p.write_bytes(p.read_bytes()[:120])


def _garbage_model(root, d):
    (d / "model.json").write_text("not json at all", encoding="utf-8")


def _remove_model(root, d):
    (d / "model.json").unlink()


def _remove_state(root, d):
    (d / "team_state.json").unlink()


def _garbage_state(root, d):
    (d / "team_state.json").write_text("{", encoding="utf-8")


def _malformed_metadata(root, d):
    (d / "metadata.json").write_text("{nope", encoding="utf-8")


def _metadata_feature_drift(root, d):
    p = d / "metadata.json"
    meta = json.loads(p.read_text(encoding="utf-8"))
    meta["feature_names"] = list(meta["feature_names"]) + ["D_invented"]
    p.write_text(json.dumps(meta, indent=2), encoding="utf-8")


def _remove_metrics(root, d):
    (d / "metrics.json").unlink()


def _empty_metrics(root, d):
    (d / "metrics.json").write_text("{}", encoding="utf-8")


def _drop_integrity(root, d):
    p = d / "model.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    doc.pop("integrity", None)
    p.write_text(json.dumps(doc, indent=2), encoding="utf-8")


def _tamper(d, repair):
    """Move one coefficient, optionally recomputing the checksum over it."""
    p = d / "model.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    name = sorted(doc["payload"]["coefficients"])[0]
    doc["payload"]["coefficients"][name] = \
        float(doc["payload"]["coefficients"][name]) + 0.25
    if repair:
        doc["integrity"]["payload_sha256"] = \
            bundle_format.payload_checksum(doc["payload"])
    p.write_text(json.dumps(doc, indent=2), encoding="utf-8")


def _stale_checksum(root, d):
    _tamper(d, repair=False)


def _repaired_checksum(root, d):
    """A cryptographically invisible tamper, defeated by the second copy of
    the model in metadata.json rather than by the checksum."""
    _tamper(d, repair=True)


# ---------------------------------------------------------------------------
# The table.
# ---------------------------------------------------------------------------
# (row id, mutation, health status, health error code, predict status,
#  predict error code). A health code of None means the route answered 200 and
#  carried no error envelope.

MATRIX = [
    ("no_current_pointer", _remove_pointer, 503, NOT_LOADED, 503, NOT_LOADED),
    ("current_names_a_missing_directory", _pointer_to_nothing,
     503, NOT_LOADED, 503, NOT_LOADED),
    ("current_is_a_path_not_a_build_id", _pointer_is_a_path,
     503, NOT_LOADED, 503, NOT_LOADED),
    ("current_is_empty", _pointer_is_empty, 503, NOT_LOADED, 503, NOT_LOADED),
    ("half_copied_directory", _half_copied, 503, NOT_LOADED, 503, NOT_LOADED),
    ("model_json_truncated", _truncate_model, 503, NOT_LOADED, 503, NOT_LOADED),
    ("model_json_garbage", _garbage_model, 503, NOT_LOADED, 503, NOT_LOADED),
    ("model_json_missing", _remove_model, 503, NOT_LOADED, 503, NOT_LOADED),
    ("team_state_json_missing", _remove_state, 503, NOT_LOADED, 503, NOT_LOADED),
    ("team_state_json_garbage", _garbage_state, 503, NOT_LOADED, 503, NOT_LOADED),
    ("metadata_json_malformed", _malformed_metadata,
     503, NOT_LOADED, 503, NOT_LOADED),
    ("metadata_json_feature_names_drifted", _metadata_feature_drift,
     503, NOT_LOADED, 503, NOT_LOADED),
    ("metrics_json_missing", _remove_metrics, 503, NOT_LOADED, 503, NOT_LOADED),
    ("model_json_integrity_block_removed", _drop_integrity,
     503, NOT_LOADED, 503, NOT_LOADED),
    ("model_json_stale_checksum", _stale_checksum,
     503, NOT_LOADED, 503, NOT_LOADED),
    ("model_json_repaired_checksum_on_a_tampered_model", _repaired_checksum,
     503, PROBE_FAILED, 503, INTEGRITY),
]

#: The row that does not hold today. Kept out of MATRIX so its xfail reason can
#: name the exact lines, and so a reader sees immediately that sixteen rows are
#: the contract and one is the finding.
EMPTY_METRICS_ROW = ("metrics_json_empty_object", _empty_metrics,
                     503, NOT_LOADED, 503, NOT_LOADED)

XFAIL_REASON = (
    "KNOWN DEFECT, not a flaky test. With metrics.json = {} the API answers "
    "200 and reports itself healthy, and api/app.py:1257 and :1259 fall back "
    "to a hardcoded 0.55 that _baseline_distance then labels "
    "'always-pick-home holdout rate' and the UI prints as a measurement. The "
    "fix is in api/app.py: validate metrics['holdout'] in "
    "StateBundle.__init__ and delete the 0.55 literal, so a missing baseline "
    "cannot be papered over. This row is the correct expectation, written "
    "down and failing on purpose until that lands.")


@pytest.fixture
def degraded(tmp_path, monkeypatch):
    """Build one degraded deploy and return a test client against it."""
    def build(mutate):
        root = tmp_path / "artifacts"
        root.mkdir(exist_ok=True)
        shutil.copytree(ARTIFACTS / BUILD, root / BUILD)
        (root / "CURRENT").write_text(BUILD, encoding="utf-8")
        mutate(root, root / BUILD)
        monkeypatch.setattr(paths, "ARTIFACTS", root)
        app_module.reset_bundle_cache()
        return app_module.app.test_client()
    yield build
    # Whatever happened, the next test in this session must load the real
    # bundle rather than a corrupted copy out of a deleted temp directory.
    app_module.reset_bundle_cache()


def _assert_row(client, health_status, health_code, predict_status, predict_code):
    h = client.get("/api/health")
    hb = h.get_json() or {}
    assert h.status_code == health_status, "GET /api/health status"
    assert (hb.get("error") or {}).get("code") == health_code, \
        "GET /api/health error.code"
    assert h.headers.get("Content-Type", "").startswith("application/json")

    p = client.post("/api/predict",
                    json={"homeTeam": "bos", "awayTeam": "lal"})
    pb = p.get_json() or {}
    assert p.status_code == predict_status, "POST /api/predict status"
    assert (pb.get("error") or {}).get("code") == predict_code, \
        "POST /api/predict error.code"
    assert p.headers.get("Content-Type", "").startswith("application/json")
    if predict_code is not None:
        assert (pb["error"].get("request_id")), \
            "every typed error carries a request_id"


@pytest.mark.parametrize(
    "row_id,mutate,health_status,health_code,predict_status,predict_code",
    MATRIX, ids=[row[0] for row in MATRIX])
def test_degraded_deploy_answers_the_declared_status_and_code(
        degraded, row_id, mutate, health_status, health_code,
        predict_status, predict_code):
    _assert_row(degraded(mutate), health_status, health_code,
                predict_status, predict_code)


@pytest.mark.xfail(reason=XFAIL_REASON, strict=True)
def test_an_empty_metrics_json_must_not_serve_an_invented_baseline(degraded):
    """The row the reviewer said would fail, written as the expectation."""
    _assert_row(degraded(EMPTY_METRICS_ROW[1]), *EMPTY_METRICS_ROW[2:])


def test_the_empty_metrics_state_is_what_the_xfail_says_it_is(degraded):
    """Pin the DEFECT as well as the expectation.

    Without this, the xfail above would keep passing as an expected failure if
    the behaviour changed into some third thing. This records exactly what is
    served today, so the day app.py is fixed, this test fails and points at
    the xfail to be removed with it.
    """
    client = degraded(_empty_metrics)

    h = client.get("/api/health")
    assert h.status_code == 200
    assert (h.get_json() or {}).get("status") == "healthy"

    p = client.post("/api/predict",
                    json={"homeTeam": "bos", "awayTeam": "lal"})
    assert p.status_code == 200
    body = p.get_json() or {}
    # The invented constant, and the two places it reaches the user.
    assert body["meta"]["baseline_always_home"] == 0.55
    assert (body["probability"].get("baseline_distance") or {}) \
        .get("baseline") == 0.55
    # And the measurement that was never made is reported as null beside it,
    # which is what makes the 0.55 a fabrication rather than a default.
    assert body["meta"]["holdout"]["log_loss"] is None


def test_a_healthy_bundle_is_the_control(degraded):
    """The table only means something if the unmutated copy passes.

    Without this, a mutation helper that silently did nothing would read as
    sixteen passing rows.
    """
    client = degraded(lambda root, d: None)
    h = client.get("/api/health")
    assert h.status_code == 200
    body = h.get_json() or {}
    assert body["status"] == "healthy"
    assert body["model_can_predict"] is True
    p = client.post("/api/predict",
                    json={"homeTeam": "bos", "awayTeam": "lal"})
    assert p.status_code == 200
    assert 0.0 < p.get_json()["probability"]["home"] < 1.0


def test_the_matrix_covers_every_required_bundle_file():
    """A completeness check, so a new REQUIRED_FILES entry cannot arrive with
    no row describing what happens when it is missing or corrupt."""
    covered = " ".join(row[0] for row in MATRIX) + " " + EMPTY_METRICS_ROW[0]
    for name in api_bundle.REQUIRED_FILES:
        stem = name.replace(".", "_")
        assert stem in covered, (
            "no degradation row covers " + name + ", which "
            "nba.api.bundle.REQUIRED_FILES says every bundle must hold")


def test_the_matrix_is_the_sixteen_states_plus_the_one_that_fails():
    assert len(MATRIX) == 16
    assert len({row[0] for row in MATRIX}) == 16
    assert EMPTY_METRICS_ROW[0] not in {row[0] for row in MATRIX}
