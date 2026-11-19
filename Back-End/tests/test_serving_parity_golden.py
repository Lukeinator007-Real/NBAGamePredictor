"""The text bundle must still score exactly what the pickled model scored.

WHY THIS FILE EXISTS. Batch 3 replaced the pickled serving bundle with a
checksummed JSON format and measured the two at 1.665e-16 on the served
probability, which is one ulp at 0.5. Batch 4 then removed the pickles from the
repository, because they were tracked in git and CI runs on pull requests, so a
pull request that swapped one would have had its code executed on the runner.

Removing them cost something real: the five tests that scored the JSON bundle
against the pickled one became gated on a pickle being present, so they now skip
everywhere, and the parity figure turned into a historical measurement rather
than an enforced one.

This fixture restores the guarantee without putting a pickle back. The expected
probabilities in tests/fixtures/serving_parity_golden.json are what the TRAINING
side scores: a real scikit-learn pipeline, the one ``nba.train.train.fit_fold``
builds, with its fitted attributes set from the promoted build's own model card
and run through ``nba.train.train.apply_model``. The text bundle's
``nba.bundle_format`` card is a hand-rolled numpy implementation of the same
algebra, so scoring one against the other is the train/serve comparison the
original pickle made, with the reference stored as plain numbers instead of as
executable code.

Regenerating it is correct in exactly one circumstance, and holdout opening 6 is
the first time it has arisen: the model itself changed, so the probabilities
legitimately moved (mean absolute 0.0193, max 0.2121 over the 210 vectors) while
the property the fixture protects, that training and serving agree, did not. The
order matters. ``test_train_serve_parity.py``'s exhaustive sweep is what
establishes the property still holds; only then may these numbers be rewritten.
Regenerating because this file failed, without that sweep passing, would hide a
real defect rather than record a legitimate move.

The vectors are deliberately mixed: every ordered pair of twelve real teams
built through the production feature builder, a fixed-seed random spread, and
both declared extremes of every feature's valid range, so a coefficient that
moved in its last stored digit fails here rather than only on inputs nobody
sends.
"""
from __future__ import annotations

import json

import numpy as np
import pytest

from nba import paths

FIXTURE = paths.BACKEND / "tests" / "fixtures" / "serving_parity_golden.json"


def _fixture():
    if not FIXTURE.exists():
        pytest.skip("golden parity fixture is absent")
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _current_build_dir():
    ptr = paths.ARTIFACTS / "CURRENT"
    if not ptr.exists():
        return None
    d = paths.ARTIFACTS / ptr.read_text(encoding="utf-8").strip()
    return d if d.exists() else None


def test_the_fixture_is_well_formed():
    """Never skips on content: a corrupt fixture must fail, not quietly pass."""
    fx = _fixture()
    n = fx["n_vectors"]
    assert n > 100, "too few vectors to be a meaningful guarantee"
    assert len(fx["vectors"]) == n
    assert len(fx["expected_calibrated"]) == n
    assert len(fx["expected_raw"]) == n
    assert len(fx["labels"]) == n
    assert all(len(v) == len(fx["feature_names"]) for v in fx["vectors"])
    assert all(0.0 <= p <= 1.0 for p in fx["expected_calibrated"])


def test_the_fixture_matches_the_live_feature_spec():
    """A renamed or reordered feature invalidates every stored vector."""
    from nba.features.spec import default_spec
    fx = _fixture()
    assert list(fx["feature_names"]) == list(default_spec().names), (
        "the feature spec changed since the fixture was generated, so the stored "
        "vectors no longer mean what they meant. Regenerate the fixture from a "
        "bundle built with the current spec, and say so in the commit.")


def test_the_text_bundle_reproduces_the_pickled_models_probabilities():
    """The parity guarantee, enforced rather than remembered."""
    fx = _fixture()
    d = _current_build_dir()
    if d is None:
        pytest.skip("no promoted bundle to score")

    from nba import bundle_format
    if not (d / bundle_format.MODEL_FILE).exists():
        pytest.skip("the promoted bundle carries no text model card")

    meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
    if meta.get("build_id") != fx["generated_from_build"]:
        pytest.skip(
            "the promoted build is " + str(meta.get("build_id")) + " but the fixture "
            "was generated from " + str(fx["generated_from_build"]) + ". A refit "
            "changes the coefficients, so the stored probabilities no longer apply. "
            "Regenerate the fixture in the same commit as the refit.")

    card = bundle_format.read_model_card(d)
    X = np.asarray(fx["vectors"], dtype=float)
    got = np.asarray(card.predict_proba(X), dtype=float)
    want = np.asarray(fx["expected_calibrated"], dtype=float)

    delta = np.abs(got - want)
    worst = int(np.argmax(delta))
    assert delta.max() <= fx["tolerance"], (
        "the text bundle no longer scores what the pickled model scored. Worst "
        "vector is " + str(fx["labels"][worst]) + ": expected "
        + repr(float(want[worst])) + ", got " + repr(float(got[worst]))
        + ", difference " + repr(float(delta[worst])))


def test_the_uncalibrated_path_matches_too():
    """Platt is monotone, so it can mask a coefficient error the raw score shows."""
    fx = _fixture()
    d = _current_build_dir()
    if d is None:
        pytest.skip("no promoted bundle to score")
    from nba import bundle_format
    if not (d / bundle_format.MODEL_FILE).exists():
        pytest.skip("the promoted bundle carries no text model card")
    meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
    if meta.get("build_id") != fx["generated_from_build"]:
        pytest.skip("fixture was generated from a different build")

    card = bundle_format.read_model_card(d)
    got = np.asarray(card.predict_proba_raw(np.asarray(fx["vectors"], dtype=float)))
    want = np.asarray(fx["expected_raw"], dtype=float)
    assert np.abs(got - want).max() <= fx["tolerance"]
