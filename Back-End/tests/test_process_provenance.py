"""What the running process says about itself, and the checks it now runs.

Three things the round 2 review listed as built and not wired, each closed
here and pinned by a test that fails before the wiring.

1. `verify_bundled_feature_spec` (state_store.py) compared a bundle's
   `feature_spec.json` against the live spec, was documented and tested, and
   was called by the offline replay harness and by nothing that answers users.
   `api/bundle.py` checked the feature count, the ordered names, the metadata
   keys and the scaler and coefficient key sets, and not `null_policy`,
   `prior`, `lo` or `hi`, all four of which `assemble.py` applies. Reproduced
   on a scratch copy before the fix: setting D_talent's prior to 5.0 loaded
   happily with an empty `format_warnings`, while the unused function named the
   field exactly, "D_talent.prior: bundle 5.0, live spec 0.0".

2. `data_warnings` and `format_warnings` were printed to stdout at load and
   reached no route, and `state_age_days` was on `/api/health` but not in the
   prediction payload, which is the only response a client fetches.

3. `data_fingerprint` has a 64-line writer, a 90-line reader and 362 lines of
   test, and the key is absent from all four metadata.json files including the
   one CURRENT names. `check_data_fingerprint` returns an empty list both for a
   bundle with no record and for one whose record verifies, so those two states
   were byte-identical silence. They are now `absent` and `verified`.

No fingerprint is fabricated for the shipped bundle. It has none, this cannot
retrain, and the state the routes report is `absent`, loudly.
"""
from __future__ import annotations

import json
import shutil

import pytest

from nba import paths, provenance

app_module = None
IMPORT_PROBLEM = None
try:
    from api import app as app_module          # noqa: F401  (namespace package)
except Exception as exc:                        # pragma: no cover - env dependent
    IMPORT_PROBLEM = f"{type(exc).__name__}: {exc}"

BUNDLE_PROBLEM = None
if app_module is None:
    BUNDLE_PROBLEM = IMPORT_PROBLEM
else:
    try:
        app_module.get_bundle()
    except Exception as exc:
        BUNDLE_PROBLEM = f"{type(exc).__name__}: {exc}"

needs_app = pytest.mark.skipif(
    app_module is None,
    reason=f"api.app could not be imported ({IMPORT_PROBLEM})")

needs_bundle = pytest.mark.skipif(
    BUNDLE_PROBLEM is not None,
    reason=f"artifact bundle unavailable, so the API cannot serve ({BUNDLE_PROBLEM})")


def _current_bundle_dir():
    ptr = paths.ARTIFACTS / "CURRENT"
    if not ptr.exists():
        return None
    d = paths.ARTIFACTS / ptr.read_text(encoding="utf-8").strip()
    return d if d.is_dir() else None


CURRENT_BUNDLE = _current_bundle_dir()

needs_current = pytest.mark.skipif(
    CURRENT_BUNDLE is None,
    reason="no bundle directory under artifacts/CURRENT to copy")


@pytest.fixture()
def client():
    app_module.app.config.update(TESTING=True)
    return app_module.app.test_client()


# --------------------------------------------------------------------------
# 1. The feature spec comparison, now on the serving path.
# --------------------------------------------------------------------------

@needs_app
@needs_current
def test_a_tampered_feature_spec_stops_the_loader(tmp_path):
    """THE GAP. D_talent's prior from 0.0 to 5.0 used to load in silence.

    Done on a scratch copy. Nothing under Back-End/artifacts is written, and
    artifacts/CURRENT is read and never changed.
    """
    from nba.api.bundle import BundleError, StateBundle

    build = CURRENT_BUNDLE.name
    shutil.copytree(CURRENT_BUNDLE, tmp_path / build)

    spec_path = tmp_path / build / "feature_spec.json"
    doc = json.loads(spec_path.read_text(encoding="utf-8"))
    features = doc["features"] if isinstance(doc, dict) else doc
    target = next(f for f in features if f.get("name") == "D_talent")
    assert target["prior"] == 0.0, target
    target["prior"] = 5.0
    spec_path.write_text(json.dumps(doc, indent=2), encoding="utf-8")

    original = paths.ARTIFACTS
    try:
        paths.ARTIFACTS = tmp_path
        with pytest.raises(BundleError) as caught:
            StateBundle(build_id=build)
    finally:
        paths.ARTIFACTS = original

    message = str(caught.value)
    assert "feature spec" in message, message
    assert "D_talent.prior" in message, message
    assert "5.0" in message, message


@needs_app
@needs_current
def test_an_absent_feature_spec_stops_the_loader_too(tmp_path):
    """It is in REQUIRED_FILES now, so absence is an incomplete bundle."""
    from nba.api.bundle import BundleError, REQUIRED_FILES, StateBundle

    assert "feature_spec.json" in REQUIRED_FILES

    build = CURRENT_BUNDLE.name
    shutil.copytree(CURRENT_BUNDLE, tmp_path / build)
    (tmp_path / build / "feature_spec.json").unlink()

    original = paths.ARTIFACTS
    try:
        paths.ARTIFACTS = tmp_path
        with pytest.raises(BundleError) as caught:
            StateBundle(build_id=build)
    finally:
        paths.ARTIFACTS = original
    assert "feature_spec.json" in str(caught.value)


@needs_app
@needs_bundle
def test_the_untampered_bundle_still_loads_and_serves(client):
    """The control: the comparison must not refuse the bundle that ships."""
    resp = client.post("/api/predict",
                       json={"homeTeam": "DEN", "awayTeam": "BOS"})
    assert resp.status_code == 200, resp.get_data(as_text=True)[:300]


# --------------------------------------------------------------------------
# 2. The warnings, and the age, on both routes.
# --------------------------------------------------------------------------

PROCESS_FIELDS = ("bundle_format", "format_warnings", "data_warnings",
                  "data_provenance")


@needs_app
@needs_bundle
def test_health_reports_what_the_loader_knows(client):
    body = client.get("/api/health").get_json()
    for field in PROCESS_FIELDS + ("state_age_days",):
        assert field in body, field
    assert isinstance(body["format_warnings"], list)
    assert isinstance(body["data_warnings"], list)
    assert body["bundle_format"] == "json"
    assert body["state_age_days"] is None or body["state_age_days"] > 0


@needs_app
@needs_bundle
def test_the_prediction_payload_carries_the_same_block(client):
    """The payload is the only response a client actually fetches."""
    meta = client.post("/api/predict",
                       json={"homeTeam": "DEN", "awayTeam": "BOS"}
                       ).get_json()["meta"]
    for field in PROCESS_FIELDS + ("state_age_days",):
        assert field in meta, field
    health = client.get("/api/health").get_json()
    assert meta["data_provenance"] == health["data_provenance"]
    assert meta["bundle_format"] == health["bundle_format"]
    assert meta["state_age_days"] == health["state_age_days"]


@needs_app
@needs_bundle
def test_the_age_is_a_number_and_matches_the_state_date(client):
    import pandas as pd

    body = client.post("/api/predict",
                       json={"homeTeam": "DEN", "awayTeam": "BOS"}).get_json()
    as_of = pd.Timestamp(body["meta"]["state_as_of"])
    expected = (pd.Timestamp.now() - as_of).total_seconds() / 86400.0
    assert body["meta"]["state_age_days"] == pytest.approx(expected, abs=0.1)


# --------------------------------------------------------------------------
# 3. Absent provenance and verified provenance are different answers.
# --------------------------------------------------------------------------

def test_absent_and_verified_are_not_the_same_silence():
    """The whole finding, in one assertion pair.

    `check_data_fingerprint` returns [] for both, by deliberate
    back-compatibility, and that return is what the loader used to publish.
    """
    from nba.api.bundle import check_data_fingerprint

    absent = {"build_id": "x"}
    assert check_data_fingerprint(absent) == []
    state = provenance.fingerprint_state(absent, [])
    assert state["state"] == provenance.FP_ABSENT
    assert state["present"] is False
    assert "no fingerprint" in state["note"]

    # A record whose one file was absent at build time, which the checker
    # skips, so it returns the same empty list as the absent case above.
    verified = {"data_fingerprint": {
        "schema": provenance.FINGERPRINT_SCHEMA,
        "files": {"raw/Games.csv": {"absent": True}}}}
    assert check_data_fingerprint(verified) == []
    ok = provenance.fingerprint_state(verified, [])
    assert ok["state"] == provenance.FP_VERIFIED
    assert ok["present"] is True
    assert ok["state"] != state["state"], (
        "a bundle with no provenance and a bundle whose provenance verifies "
        "are still reporting the same thing")


def test_a_drifted_fingerprint_is_its_own_state():
    meta = {"data_fingerprint": {"schema": provenance.FINGERPRINT_SCHEMA,
                                 "files": {"raw/Games.csv": {"bytes": 1}}}}
    state = provenance.fingerprint_state(meta, ["raw/Games.csv is 2 bytes now"])
    assert state["state"] == provenance.FP_DRIFTED
    assert state["problems"] == ["raw/Games.csv is 2 bytes now"]


def test_an_unknown_schema_is_its_own_state():
    meta = {"data_fingerprint": {"schema": "something/9"}}
    state = provenance.fingerprint_state(meta, [])
    assert state["state"] == provenance.FP_UNVERIFIABLE
    assert "something/9" in state["note"]


@needs_app
@needs_bundle
def test_the_shipped_bundle_reports_the_state_its_record_supports():
    """The shipped bundle's reported state is the one its payload earns.

    This test used to assert FP_ABSENT, because every bundle on disk predated
    the fingerprint writer and the honest report was that the record was
    missing. Its docstring said "if a future build records one, this test
    becomes the one that notices", and holdout opening 6 is that build:
    `20261119T003555Z_specc08071dc` is the first trained since the writer
    landed, so it carries a real `data_fingerprint` and reports FP_VERIFIED.

    So the assertion moved from the absent state to the verified one. It did
    NOT become weaker, which is the thing worth checking: the pairing below is
    the whole finding. A bundle with no record and a bundle whose record
    verifies must not report the same thing, and the three fields that carry
    that difference are pinned on both sides.
    """
    b = app_module.get_bundle()
    fp = b.meta.get(provenance.FINGERPRINT_KEY)
    assert isinstance(fp, dict) and fp, (
        "the promoted bundle carries no %s. Builds trained since "
        "nba.train.run_training.build_data_fingerprint landed record one, so "
        "either the bundle predates it (in which case this test should assert "
        "the absent state again, as it did before holdout opening 6) or the "
        "writer regressed." % provenance.FINGERPRINT_KEY)
    assert fp.get("schema") in provenance.KNOWN_FINGERPRINT_SCHEMAS

    assert b.data_provenance["state"] == provenance.FP_VERIFIED
    assert b.data_provenance["present"] is True
    assert b.data_provenance["problems"] == []
    assert b.data_provenance["schema"] == fp["schema"]
    assert b.data_provenance["files_recorded"] == len(fp["files"])

    # The other half of the pair, so this test keeps asserting the DIFFERENCE
    # rather than only the state that happens to ship today. Nothing is
    # fabricated for a bundle that has no record.
    absent = provenance.fingerprint_state({"build_id": "x"}, [])
    assert absent["state"] == provenance.FP_ABSENT
    assert absent["present"] is False
    assert absent["state"] != b.data_provenance["state"]
