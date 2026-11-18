"""The top-level README must agree with the artifact bundle it claims to quote.

Audit finding F7 was that README.md advertised a model this rebuild deleted, at an
accuracy that pipeline produced through leakage. The fix was to rewrite README.md from
the live bundle. This test is what stops it drifting again: it parses the headline table
out of README.md and asserts every figure against
``Back-End/artifacts/<CURRENT>/metrics.json`` and ``metadata.json``.

If a retrain moves a metric and nobody updates README.md, this fails.

It skips, rather than fails, when there is no bundle to check against. The bundle is tracked
JSON now, so a fresh clone normally does have one; the skip covers the case where
``artifacts/CURRENT`` points at a build that is not present, such as a locally trained build
that was never committed.
"""
import json
import math
import re
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
README = REPO / "README.md"
ARTIFACTS = BACKEND / "artifacts"

#: Strings that described the deleted pre-rebuild product. They must not come back.
RETIRED_CLAIMS = ("XGBoost", "62%", "62 %", "saved_models", "5,882", "1,477")


# --------------------------------------------------------------------------- bundle


def _bundle():
    """The CURRENT bundle's (build_id, metrics, metadata), or skip if unavailable."""
    ptr = ARTIFACTS / "CURRENT"
    if not ptr.is_file():
        pytest.skip("no Back-End/artifacts/CURRENT, nothing to check the docs against")
    build_id = ptr.read_text(encoding="utf-8").strip()
    if not build_id:
        pytest.skip("Back-End/artifacts/CURRENT is empty")
    d = ARTIFACTS / build_id
    metrics, metadata = d / "metrics.json", d / "metadata.json"
    if not (metrics.is_file() and metadata.is_file()):
        pytest.skip("bundle %s has no metrics.json/metadata.json" % build_id)
    return (build_id,
            json.loads(metrics.read_text(encoding="utf-8")),
            json.loads(metadata.read_text(encoding="utf-8")))


def _readme():
    if not README.is_file():
        pytest.skip("no README.md at the repository root")
    return README.read_text(encoding="utf-8")


# ---------------------------------------------------------------------- parse helpers


def _quoted(text, label):
    """The number README prints for `label`, as the literal string it printed.

    Matches a markdown table row whose first cell is `label`, e.g.

        | Log loss | 0.6176 | 0.6273 | 0.6875 |

    Returns the list of cell strings after the label, so a caller can compare at the
    precision the document actually states.
    """
    pat = re.compile(r"^\|\s*" + re.escape(label) + r"\s*\|(.+)\|\s*$",
                     re.MULTILINE | re.IGNORECASE)
    m = pat.search(text)
    assert m, ("README.md has no headline table row for %r. The table is the contract "
               "this test checks; if it was reformatted, update this test too." % label)
    return [c.strip() for c in m.group(1).split("|")]


def _assert_same(printed, actual, label, column):
    """Assert the printed string equals `actual` rounded to the precision printed."""
    printed = printed.replace(",", "")
    try:
        shown = float(printed)
    except ValueError:
        pytest.fail("README.md %s / %s is not a number: %r" % (label, column, printed))
    places = len(printed.split(".")[1]) if "." in printed else 0
    expected = round(float(actual), places)
    assert shown == pytest.approx(expected, abs=10 ** -places / 2), (
        "README.md says %s / %s = %s, but the CURRENT bundle says %r "
        "(%.*f at the precision README states). Update README.md, or if the number "
        "really did change, update it and say so." % (
            label, column, printed, actual, places, expected))


# ----------------------------------------------------------------------------- tests


def test_readme_names_the_current_build_id():
    build_id, _, _ = _bundle()
    text = _readme()
    assert build_id in text, (
        "README.md quotes metrics but never names build %s. Every metric in the docs has "
        "to say which build it came from, or the docs can drift silently." % build_id)


def test_readme_states_an_as_of_date():
    _bundle()
    text = _readme()
    assert re.search(r"as of \d{4}-\d{2}-\d{2}", text, re.IGNORECASE), (
        "README.md must say 'as of <YYYY-MM-DD>' next to its figures, so a reader can "
        "tell how old they are.")


def test_readme_holdout_table_matches_metrics_json():
    _, metrics, _ = _bundle()
    text = _readme()

    hold = metrics["holdout"]
    elo = metrics["holdout_elo"]

    # (README row label, metrics.json key)
    rows = [("Accuracy", "accuracy"),
            ("Log loss", "log_loss"),
            ("Brier", "brier"),
            ("AUC", "auc"),
            ("ECE", "ece")]

    for label, key in rows:
        cells = _quoted(text, label)
        assert len(cells) >= 2, (
            "README.md row %r should have a shipped-model and a raw-Elo column" % label)
        _assert_same(cells[0], hold[key], label, "shipped model")
        if cells[1].lower() not in ("n/a", "na", "-", ""):
            _assert_same(cells[1], elo[key], label, "raw Elo formula")

    # The always-home column: accuracy is the home win rate; log loss is the base-rate
    # entropy at that rate, which is the floor a probabilistic model has to beat.
    base = float(hold["always_home"])
    _assert_same(_quoted(text, "Accuracy")[2], base, "Accuracy", "always pick home")
    entropy = -(base * math.log(base) + (1 - base) * math.log(1 - base))
    _assert_same(_quoted(text, "Log loss")[2], entropy, "Log loss", "always pick home")


def test_readme_holdout_game_count_and_seasons_match():
    _, metrics, _ = _bundle()
    text = _readme()
    n = int(metrics["holdout"]["n"])
    assert "{:,}".format(n) in text or str(n) in text, (
        "README.md does not state the holdout game count %d from metrics.json" % n)

    seasons = sorted(str(r["label"]) for r in metrics["holdout_per_season"])
    for s in seasons:
        assert s in text, (
            "README.md does not mention holdout season %s, which metrics.json scored" % s)


def test_readme_brier_skill_matches():
    _, metrics, _ = _bundle()
    text = _readme()
    m = re.search(r"[Bb]rier skill[^\n:]*:?\s*([0-9]*\.[0-9]+)", text)
    if m is None:
        pytest.skip("README.md does not quote Brier skill")
    _assert_same(m.group(1), metrics["holdout"]["brier_skill"], "Brier skill", "holdout")


def test_readme_validation_block_matches():
    _, metrics, _ = _bundle()
    text = _readme()
    val = metrics["validation"]

    m = re.search(r"Validation[^\n]*?([0-9,]+)\s+games", text)
    if m is None:
        pytest.skip("README.md does not quote the validation block")
    _assert_same(m.group(1), val["n"], "Validation", "games")

    for label, key in (("log loss", "log_loss"), ("accuracy", "accuracy"),
                       ("Brier", "brier"), ("AUC", "auc"), ("ECE", "ece")):
        m = re.search(r"Validation.{0,400}?\b" + label + r"\s+([0-9]*\.[0-9]+)",
                      text, re.DOTALL | re.IGNORECASE)
        assert m, "README.md validation sentence does not quote %s" % label
        _assert_same(m.group(1), val[key], "Validation", label)


def test_readme_model_description_matches_metadata():
    _, _, meta = _bundle()
    text = _readme()

    n_features = int(meta["feature_count"])
    assert re.search(r"\b%d\s+differential\s+features\b" % n_features, text), (
        "README.md should say the model has %d differential features, which is "
        "metadata.json feature_count" % n_features)

    # metadata.json model name is e.g. "logistic_l2_C0.05+platt"
    name = str(meta["model"])
    m = re.search(r"logistic_l2_C([0-9.]+)\+platt", name)
    assert m, "unexpected model name in metadata.json: %r" % name
    c = m.group(1)
    assert "logistic regression" in text.lower(), (
        "README.md should name the model family as logistic regression")
    assert c in text, (
        "README.md should state the regularisation constant C = %s from metadata.json" % c)
    assert "platt" in text.lower(), "README.md should say the model is Platt calibrated"

    tw = meta["train_window"]
    assert "{:,}".format(int(tw["n_games"])) in text, (
        "README.md should state the training set size %d from metadata.json "
        "train_window" % int(tw["n_games"]))
    assert str(int(tw["from_season"])) in text and str(int(tw["to_season"])) in text, (
        "README.md should state the training window %s to %s"
        % (tw["from_season"], tw["to_season"]))

    as_of = str(meta["state_as_of"]).split(" ")[0]
    assert as_of in text, (
        "README.md should state the data snapshot date %s from metadata.json "
        "state_as_of" % as_of)


def test_readme_does_not_readvertise_the_deleted_product():
    """F7 itself: the front door must not describe the pre-rebuild pipeline again."""
    text = _readme()
    found = [c for c in RETIRED_CLAIMS if c.lower() in text.lower()]
    assert not found, (
        "README.md mentions %s. Those described the pre-rebuild XGBoost pipeline, whose "
        "accuracy was produced by season-aggregate leakage and test-set selection. If a "
        "mention is genuinely needed, phrase it so none of these exact strings appear."
        % ", ".join(repr(f) for f in found))


def test_start_here_names_the_current_build_id():
    """START_HERE.md is the documented entry point and quotes the same figures."""
    build_id, _, _ = _bundle()
    p = REPO / "START_HERE.md"
    if not p.is_file():
        pytest.skip("no START_HERE.md")
    text = p.read_text(encoding="utf-8")
    if not re.search(r"\b0\.\d{4}\b", text):
        pytest.skip("START_HERE.md quotes no metrics")
    assert build_id in text, (
        "START_HERE.md quotes metrics but never names build %s" % build_id)
    assert re.search(r"as of \d{4}-\d{2}-\d{2}", text, re.IGNORECASE), (
        "START_HERE.md must say 'as of <YYYY-MM-DD>' next to its figures")


# ------------------------------------------------------- uncertainty and spread
#
# Review round 2, section 8A. The table above is a set of point estimates and
# the docs used to print nothing else, so every figure read as if it were
# resolved to four decimals. These tests pin the three statements that were
# added instead of loosening anything: the per-season calibration spread, the
# accuracy interval the bundle already stores, and the paired comparison of the
# refit against the build it replaced.


def _per_season_eces(metrics):
    return [float(r["ece"]) for r in metrics["holdout_per_season"]]


def test_readme_states_the_per_season_ece_spread_not_only_the_pooled_one():
    """The pooled 0.0120 beside a season mean of 0.0316 is the single largest
    unreported statistical fact in the artifact. Both have to be stated."""
    _, metrics, _ = _bundle()
    text = _readme()
    eces = _per_season_eces(metrics)
    pooled = float(metrics["holdout"]["ece"])
    for value in eces:
        assert ("%.4f" % value) in text, (
            "README.md does not state the holdout per-season ECE %.4f, which "
            "metrics.json holdout_per_season carries. The pooled %.4f alone "
            "understates the error a reader of one season faces by a factor "
            "of %.1f." % (value, pooled, (sum(eces) / len(eces)) / pooled))
    mean = sum(eces) / len(eces)
    assert ("%.4f" % mean) in text, (
        "README.md must state the per-season mean ECE %.4f beside the pooled "
        "%.4f and say which is which" % (mean, pooled))


def test_start_here_states_the_per_season_ece_range():
    _, metrics, _ = _bundle()
    p = REPO / "START_HERE.md"
    if not p.is_file():
        pytest.skip("no START_HERE.md")
    text = p.read_text(encoding="utf-8")
    eces = _per_season_eces(metrics)
    for value in (min(eces), max(eces)):
        assert ("%.4f" % value) in text, (
            "START_HERE.md quotes the pooled calibration error and not the "
            "per-season range; %.4f is missing" % value)


def test_the_quoted_accuracy_interval_is_the_one_the_bundle_stores():
    """`track_record.json` already holds Wilson bounds on holdout accuracy.
    The docs must quote those rather than a second interval of their own."""
    build_id, _, _ = _bundle()
    f = ARTIFACTS / build_id / "track_record.json"
    if not f.is_file():
        pytest.skip("the CURRENT bundle carries no track_record.json")
    payload = json.loads(f.read_text(encoding="utf-8"))
    segments = [s for s in payload.get("segments", []) if isinstance(s, dict)]
    holdout = next((s for s in segments
                    if str(s.get("name", "")).lower() == "holdout"), None)
    if holdout is None or not isinstance(holdout.get("overall"), dict):
        pytest.skip("track_record.json has no holdout segment")
    overall = holdout["overall"]
    lo, hi = overall.get("accuracy_wilson_lo"), overall.get("accuracy_wilson_hi")
    if lo is None or hi is None:
        pytest.skip("this track record stores no Wilson bounds on accuracy")
    text = _readme()
    for bound in (lo, hi):
        assert ("%.4f" % float(bound)) in text, (
            "README.md should quote the stored Wilson bound %.4f on holdout "
            "accuracy rather than leaving the figure bare or inventing a "
            "second interval" % float(bound))


#: The build this one replaced, which README names when it compares the two.
#: Both are scored on the same four holdout seasons, so the comparison is a
#: paired one and `nba.experiments.paired` is the project's own test for it.
PREVIOUS_BUILD = "20260908T202607Z_c08071d"


def test_readme_refit_claim_matches_the_paired_test_on_the_two_bundles():
    """Recomputed here, not quoted. If the refit paragraph drifts from what
    the paired test says about the two bundles, this fails."""
    from nba.experiments.paired import paired_delta

    build_id, metrics, _ = _bundle()
    prev = ARTIFACTS / PREVIOUS_BUILD / "metrics.json"
    if not prev.is_file() or build_id == PREVIOUS_BUILD:
        pytest.skip("the previous build %s is not on disk to compare against"
                    % PREVIOUS_BUILD)
    old = json.loads(prev.read_text(encoding="utf-8"))
    text = _readme()

    def by_season(m, key):
        return {int(r["label"]): float(r[key]) for r in m["holdout_per_season"]}

    for key, label in (("log_loss", "log loss"), ("ece", "ECE")):
        r = paired_delta(by_season(old, key), by_season(metrics, key), label=key)
        assert r["verdict"] == "inside the noise", (
            "the paired %s delta is now %r, so the README paragraph that calls "
            "it inside the noise needs rewriting rather than this test "
            "loosening" % (label, r["verdict"]))
        assert ("%.5f" % r["mean_delta"]) in text, (
            "README.md should state the paired %s delta %.5f it claims to "
            "quote" % (label, r["mean_delta"]))
        assert ("%.5f" % r["se"]) in text, (
            "README.md should state the standard error %.5f on the paired %s "
            "delta" % (r["se"], label))

    acc = paired_delta(by_season(old, "accuracy"),
                       by_season(metrics, "accuracy"), label="accuracy")
    assert acc["mean_delta"] == pytest.approx(0.0, abs=5e-7)
    assert "0.00000" in text


#: The refit's retired performance claim, which came from a commit message and
#: is one season's noise by the project's own paired test. README may QUOTE it
#: in order to withdraw it, and may not assert it.
RETIRED_REFIT_CLAIMS = ("ece down 19 percent", "calibration is the real gain",
                        "19 percent better calibrated")

#: Any one of these, within 200 characters after the quotation, is what makes
#: it a withdrawal rather than a restatement.
WITHDRAWAL_MARKERS = ("not supported", "inside the noise", "withdrawn",
                       "no longer claimed", "is not a measured")


def test_readme_withdraws_the_refit_calibration_claim_rather_than_asserting_it():
    """The commit message read "Calibration is the real gain, ECE down 19
    percent". The paired per-season test puts that delta at -0.00290 with a
    standard error of 0.00208, which is inside the noise, so the front door
    may repeat the sentence only to retract it."""
    text = _readme().lower()
    for phrase in RETIRED_REFIT_CLAIMS:
        at = text.find(phrase)
        if at < 0:
            continue
        window = text[at:at + len(phrase) + 200]
        assert any(m in window for m in WITHDRAWAL_MARKERS), (
            "README.md repeats %r without withdrawing it in the same "
            "sentence. The paired per-season test puts the refit's ECE delta "
            "at -0.00290 with a standard error of 0.00208, which is inside "
            "the noise. Lean on the correctness argument instead." % phrase)
    assert "inside the noise" in text, (
        "README.md must say in plain words that the refit's headline movement "
        "is inside the noise, since that is what the paired test reports")


def test_readme_states_that_the_shipped_calibrator_is_unmeasured():
    """Every evaluated fold calibrates on a complete prior season; the shipped
    artifact does not, and nothing in the table describes it."""
    _, _, meta = _bundle()
    text = _readme()
    assert str(meta["calibration_season"]) in text, (
        "README.md should name the season the shipped calibrator was fitted "
        "on (metadata.json calibration_season = %s)"
        % meta["calibration_season"])
    assert "calibration_n" in text, (
        "README.md should say that the fitted size is recorded as "
        "`calibration_n`, and that the existing bundles predate it, rather "
        "than leaving a reader to assume a full season")
