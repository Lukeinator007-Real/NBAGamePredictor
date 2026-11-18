"""Promotion, verification, rollback, code identity and the size budget.

WHAT EACH GROUP PINS, so a future reader can tell which finding each assertion
is holding down.

  verify-before-flip   Promotion was write, write, write, flip, with nothing
                       between the last write and the flip. A bundle that
                       cannot load, or that answers identically for the best
                       and the worst opponent in the league, must not become
                       CURRENT, and a refusal must leave the pointer exactly
                       where it was.
  the operator CLI     Of five builds on disk, three loaded and two raised
                       BundleError and nothing said which were which. list,
                       verify, promote, rollback and prune are asserted here.
  the ledger           "The previously promoted build" has to be a recorded
                       fact. Rollback with an empty ledger must refuse rather
                       than guess from directory timestamps.
  code identity        metadata.json had no commit, no dirty flag, no config
                       hash and no library versions, and the build id's digest
                       read exactly like a git short sha without being one.
  the size budget      One of four numeric guards a reviewer counted and found
                       three of missing.
  the acceptance targets
                       Two constants called gates that nothing enforced, missed
                       by the shipped build, with no recorded decision to accept
                       the miss. They are targets now, they are NOT widened, and
                       the comparison carries the standard error that makes the
                       miss unresolvable.

GATING. Most of this file needs no data and no bundle: the promotion tests
build a synthetic artifacts tree in ``tmp_path`` with ``paths.ARTIFACTS``
monkeypatched, which is also the only honest way to test a FAILED promotion
without breaking the real pointer. The three tests that need the real bundle
skip with a reason naming what was missing, and no test in this file writes
anywhere under the repository's own ``artifacts/``.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

# Downgrade the import-time bundle validation in api/app.py to a warning.
# nba.release does the same thing before it imports the app, for the same
# reason: a broken CURRENT must not make it impossible to verify the
# replacement that fixes it.
os.environ.setdefault("NBA_API_EAGER_BUNDLE", "0")

from nba import bundle_format, config, paths, release    # noqa: E402
from nba.api import bundle as api_bundle                 # noqa: E402
from nba.train import run_training                       # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
ARTIFACTS = BACKEND / "artifacts"
RELEASE_SOURCE = BACKEND / "nba" / "release.py"
TRAINER_SOURCE = BACKEND / "nba" / "train" / "run_training.py"
CONFIG_SOURCE = BACKEND / "nba" / "config.py"


# ---------------------------------------------------------------------------
# Helpers.
# ---------------------------------------------------------------------------

def _loadable_build():
    """A build under the real artifacts/ that StateBundle accepts, or None."""
    if not ARTIFACTS.is_dir():
        return None
    ptr = ARTIFACTS / "CURRENT"
    order = []
    if ptr.is_file():
        order.append(ptr.read_text(encoding="utf-8").strip())
    order += sorted(p.name for p in ARTIFACTS.iterdir() if p.is_dir())
    for name in order:
        if not name or not (ARTIFACTS / name).is_dir():
            continue
        try:
            api_bundle.StateBundle(name)
            return name
        except Exception:                             # noqa: BLE001
            continue
    return None


REAL_BUILD = _loadable_build()
needs_bundle = pytest.mark.skipif(
    REAL_BUILD is None,
    reason="no artifact bundle under artifacts/ loads, so the real-bundle "
           "release checks cannot run")


@pytest.fixture
def fake_artifacts(tmp_path, monkeypatch):
    """A scratch artifacts tree, with every module that reads one pointed at it.

    ``paths.ARTIFACTS`` is read at CALL time by the loader and by
    ``nba.release``, so one monkeypatch covers both. Nothing in this fixture
    touches the repository's own artifacts directory.
    """
    root = tmp_path / "artifacts"
    root.mkdir()
    monkeypatch.setattr(paths, "ARTIFACTS", root)
    return root


def _make_build(root, build_id, loads=True):
    """A build directory that either loads or does not, on demand.

    A loading build is a byte copy of a real one that loads. A non-loading one
    is a directory with the right names and junk inside, which is the
    half-copied deploy state.
    """
    dest = root / build_id
    dest.mkdir(parents=True, exist_ok=True)
    if loads:
        src = ARTIFACTS / REAL_BUILD
        for f in src.iterdir():
            if f.is_file():
                dest.joinpath(f.name).write_bytes(f.read_bytes())
        meta = json.loads((dest / "metadata.json").read_text(encoding="utf-8"))
        meta["build_id"] = build_id
        (dest / "metadata.json").write_text(json.dumps(meta, indent=2),
                                            encoding="utf-8")
    else:
        for name in api_bundle.REQUIRED_FILES:
            dest.joinpath(name).write_text("{}", encoding="utf-8")
    return dest


# ---------------------------------------------------------------------------
# Verify before the flip.
# ---------------------------------------------------------------------------

@needs_bundle
def test_verify_passes_on_a_build_that_loads_and_can_predict():
    """Every named check runs and passes on a real build."""
    report = release.verify_build(REAL_BUILD, probe=True)
    assert report["ok"], report["failures"]
    for name, _what in release.CHECK_ORDER:
        assert report["checks"][name]["ok"] is True, name


@needs_bundle
def test_verify_runs_two_different_matchups_and_requires_different_answers():
    """The signature of the original defect: the away team must matter.

    The pre-rebuild implementation built its vector from one past game of the
    home team alone, so five different opponents gave byte-identical
    probabilities. This asserts the check actually exercises two opponents and
    got two different numbers, rather than passing vacuously.
    """
    report = release.verify_build(REAL_BUILD, probe=True)
    pair = report["two_matchups"]
    assert pair["away_weakest"] != pair["away_strongest"]
    assert pair["p_home_vs_weakest"] != pair["p_home_vs_strongest"]
    for p in (pair["p_home_vs_weakest"], pair["p_home_vs_strongest"]):
        assert 0.0 < float(p) < 1.0


@needs_bundle
def test_promotion_refuses_a_build_that_cannot_load_and_leaves_current_alone(
        fake_artifacts):
    """THE fix for "nothing verifies a bundle before the pointer flips".

    Before the change, promotion was a pointer write with no check in front of
    it, so this bundle would have become CURRENT and the next process start
    would have found it.
    """
    good = "20000101T000000Z_specgood000"
    bad = "20000101T000001Z_specbad0000"
    _make_build(fake_artifacts, good, loads=True)
    _make_build(fake_artifacts, bad, loads=False)
    release.write_pointer(good)

    with pytest.raises(release.ReleaseError) as exc:
        release.promote(bad, verbose=False)

    assert release.read_pointer() == good, "CURRENT was moved by a failed promote"
    message = str(exc.value)
    assert "PROMOTION REFUSED" in message
    assert bad in message
    assert "bundle_constructs" in message or "documents_verify" in message
    # The build is evidence and must survive the refusal.
    assert (fake_artifacts / bad).is_dir()


@needs_bundle
def test_promotion_verifies_then_flips_then_records(fake_artifacts):
    """The order matters: verified, flipped, recorded. Not flipped, verified."""
    first = "20000101T000000Z_specaaaaaaa"
    second = "20000102T000000Z_specbbbbbbb"
    _make_build(fake_artifacts, first, loads=True)
    _make_build(fake_artifacts, second, loads=True)

    release.promote(first, reason="first", verbose=False)
    assert release.read_pointer() == first

    out = release.promote(second, reason="second", verbose=False)
    assert release.read_pointer() == second
    assert out["previous_build_id"] == first

    ledger = release.read_ledger()
    assert [e["build_id"] for e in ledger] == [first, second]
    assert ledger[-1]["previous_build_id"] == first
    assert ledger[-1]["verified"]["ok"] is True
    assert ledger[-1]["verified"]["checks"]["two_matchups_differ"] is True


@needs_bundle
def test_the_ledger_is_append_only(fake_artifacts):
    """Each promotion adds a line and rewrites none of the earlier ones."""
    a = "20000101T000000Z_specaaaaaaa"
    b = "20000102T000000Z_specbbbbbbb"
    _make_build(fake_artifacts, a, loads=True)
    _make_build(fake_artifacts, b, loads=True)

    release.promote(a, verbose=False)
    after_one = release.ledger_path().read_text(encoding="utf-8")
    release.promote(b, verbose=False)
    after_two = release.ledger_path().read_text(encoding="utf-8")

    assert after_two.startswith(after_one)
    assert len(after_two.splitlines()) == len(after_one.splitlines()) + 1


# ---------------------------------------------------------------------------
# Rollback.
# ---------------------------------------------------------------------------

@needs_bundle
def test_rollback_restores_the_previously_promoted_build(fake_artifacts):
    a = "20000101T000000Z_specaaaaaaa"
    b = "20000102T000000Z_specbbbbbbb"
    _make_build(fake_artifacts, a, loads=True)
    _make_build(fake_artifacts, b, loads=True)
    release.promote(a, verbose=False)
    release.promote(b, verbose=False)

    release.rollback(verbose=False)

    assert release.read_pointer() == a
    last = release.read_ledger()[-1]
    assert last["action"] == "rollback"
    assert last["build_id"] == a
    assert last["previous_build_id"] == b


def test_rollback_refuses_rather_than_guessing_when_the_ledger_is_empty(
        fake_artifacts):
    """A guess from directory timestamps would send a rollback to the wrong
    build as soon as anyone copied a directory, so there is no guess."""
    release.write_pointer("20000101T000000Z_specaaaaaaa")
    assert release.read_ledger() == []

    with pytest.raises(release.ReleaseError) as exc:
        release.rollback(verbose=False)

    assert "ROLLBACK REFUSED" in str(exc.value)
    assert release.read_pointer() == "20000101T000000Z_specaaaaaaa"


@needs_bundle
def test_rollback_verifies_its_target_too(fake_artifacts):
    """A rollback to a build that will not start is the worst case: the
    operator finds out when the API refuses to come back up."""
    good = "20000101T000000Z_specaaaaaaa"
    broken = "20000102T000000Z_specbbbbbbb"
    _make_build(fake_artifacts, good, loads=True)
    _make_build(fake_artifacts, broken, loads=True)
    release.promote(good, verbose=False)
    release.promote(broken, verbose=False)
    # The earlier build rots after it was promoted, which is the realistic case.
    (fake_artifacts / good / "model.json").write_text("{", encoding="utf-8")

    with pytest.raises(release.ReleaseError):
        release.rollback(verbose=False)

    assert release.read_pointer() == broken


# ---------------------------------------------------------------------------
# Listing and pruning.
# ---------------------------------------------------------------------------

@needs_bundle
def test_list_builds_says_which_load_which_does_not_and_which_is_current(
        fake_artifacts):
    good = "20000101T000000Z_specaaaaaaa"
    bad = "20000102T000000Z_specbbbbbbb"
    _make_build(fake_artifacts, good, loads=True)
    _make_build(fake_artifacts, bad, loads=False)
    release.write_pointer(good)

    listing = release.list_builds()
    rows = {r["build_id"]: r for r in listing["builds"]}

    assert listing["current"] == good
    assert rows[good]["loads"] is True
    assert rows[good]["is_current"] is True
    assert rows[bad]["loads"] is False
    assert "BundleError" in rows[bad]["load_error"]
    assert rows[good]["holdout_log_loss"] is not None
    assert rows[good]["bytes"] > 0

    text = "\n".join(release.list_lines(listing))
    assert good in text and bad in text
    assert "NO" in text


@needs_bundle
def test_prune_names_the_dead_builds_and_deletes_nothing(fake_artifacts):
    keep = "20000105T000000Z_speckeep000"
    dead = "20000101T000000Z_specdead000"
    _make_build(fake_artifacts, keep, loads=True)
    _make_build(fake_artifacts, dead, loads=False)
    release.promote(keep, verbose=False)

    plan = release.prune_plan(keep=1)

    assert plan["deleted"] == []
    assert keep in plan["keep"]
    assert [c["build_id"] for c in plan["candidates"]] == [dead]
    assert "does not load" in plan["candidates"][0]["why"]
    # And the point of the whole thing: it is all still there.
    assert (fake_artifacts / dead).is_dir()
    assert (fake_artifacts / keep).is_dir()


def test_prune_has_no_mode_that_deletes():
    """A source-level assertion, because this is a standing instruction from
    the owner rather than a preference: nothing is deleted without sign-off."""
    source = RELEASE_SOURCE.read_text(encoding="utf-8")
    for forbidden in ("shutil.rmtree", "os.remove", "os.unlink",
                      ".rmdir(", ".unlink("):
        assert forbidden not in source, (
            "nba/release.py contains " + forbidden + ", and no release "
            "operation may delete an artifact")


def test_prune_without_dry_run_refuses_and_says_why(capsys, fake_artifacts):
    assert release.main(["prune"]) == 2
    out = capsys.readouterr().out
    assert "no mode that deletes" in out
    assert "sign-off" in out


# ---------------------------------------------------------------------------
# Code identity.
# ---------------------------------------------------------------------------

def test_code_identity_records_the_four_facts_an_incident_asks_for():
    ident = release.code_identity()
    # The commit and the dirty flag come from git, which is present in this
    # repository; a machine without git records them as null plus a reason.
    assert "git_commit" in ident and "git_dirty" in ident
    if ident["git_commit"] is not None:
        assert re.fullmatch(r"[0-9a-f]{40}", ident["git_commit"])
        assert isinstance(ident["git_dirty"], bool)
    else:
        assert ident.get("git_unavailable")
    assert re.fullmatch(r"[0-9a-f]{64}", ident["config_sha256"])
    assert ident["python_version"]
    assert set(release.RECORDED_LIBRARIES) <= set(ident["libraries"])
    for name in release.RECORDED_LIBRARIES:
        assert ident["libraries"][name], name


def test_config_sha256_follows_the_config_file():
    """A changed constant must change the hash, or the hash pins nothing."""
    first = release.config_sha256()
    assert first == release.config_sha256()
    assert first != release.config_sha256(RELEASE_SOURCE)


def test_an_absent_code_identity_reads_as_absent_not_as_empty():
    """The four builds on disk predate this and will never have the keys.

    The requirement is that the absence is readable: a caller must be able to
    tell "not recorded" from "recorded as blank" without squinting.
    """
    described = release.describe_code_identity({})
    assert described["recorded"] is False
    assert "NOT RECORDED" in described["note"]
    assert "UNKNOWN" in described["note"]
    assert "not recorded" in release.code_identity_line({}).lower()

    recorded = release.describe_code_identity(
        {release.CODE_IDENTITY_KEY: release.code_identity()})
    assert recorded["recorded"] is True


def test_every_build_on_disk_reports_its_code_identity_state():
    """Whatever is in artifacts/, each build says recorded or not recorded."""
    for row in release.list_builds()["builds"]:
        state = row["code_identity"]
        assert state["recorded"] in (True, False)
        if state["recorded"] is False:
            assert release.CODE_IDENTITY_ABSENT == state["note"]


def test_the_build_id_digest_cannot_be_mistaken_for_a_git_commit():
    """`git cat-file -t c08071d` answers "Not a valid object name", and two
    different 2026-09-08 builds shared that suffix. A reader in an incident
    will try to check it out, so the digest has to say what it is."""
    class _Spec:
        names = ("a", "b", "c")

    build_id = run_training._bundle_id(_Spec(), 12345)
    stamp, _, digest = build_id.partition("_")
    assert re.fullmatch(r"\d{8}T\d{6}Z", stamp)
    assert digest.startswith(run_training.BUNDLE_ID_DIGEST_PREFIX)
    assert not re.fullmatch(r"[0-9a-f]{7,40}", digest), (
        "the digest still reads exactly like a git short sha: " + digest)

    parts = run_training.bundle_id_parts(build_id, _Spec(), 12345)
    assert parts["is_a_git_commit"] is False
    assert "NOT a git object" in parts["warning"]
    assert parts["digest_basis"]


def test_the_trainer_writes_code_identity_and_the_ship_decision():
    """A source contract, because running the trainer needs the raw data and
    a refit, and this is the assertion that would have caught the omission."""
    source = TRAINER_SOURCE.read_text(encoding="utf-8")
    assert "meta[release.CODE_IDENTITY_KEY] = release.code_identity()" in source
    assert "meta[release.SHIP_DECISION_KEY]" in source
    assert 'meta["build_id_parts"] = bundle_id_parts(' in source
    # And the flip goes through the verifying promotion, not a bare os.replace.
    assert "release.promote(build_id" in source
    assert 'tmp.write_text(build_id, encoding="utf-8")' not in source, (
        "run_training still flips CURRENT with an unverified pointer write")


# ---------------------------------------------------------------------------
# The size budget.
# ---------------------------------------------------------------------------

def test_the_bundle_size_ceiling_is_a_declared_number():
    assert bundle_format.MAX_BUNDLE_BYTES == 8 * 1024 * 1024
    assert bundle_format.MAX_BUNDLE_FILE_BYTES == 4 * 1024 * 1024
    assert bundle_format.MAX_BUNDLE_FILE_BYTES < bundle_format.MAX_BUNDLE_BYTES


@needs_bundle
def test_every_build_on_disk_is_inside_the_size_budget():
    """The guard, against the real artifacts. The bundle is loaded whole at
    process start and held for the life of the server, so its size is a
    startup-latency and a memory budget."""
    for name in sorted(p.name for p in ARTIFACTS.iterdir() if p.is_dir()):
        report = bundle_format.bundle_size_report(ARTIFACTS / name)
        assert report["ok"], name + ": " + report["summary"]
        assert report["bytes"] > 0


@needs_bundle
def test_an_oversized_file_in_a_build_fails_the_budget_and_fails_verification(
        fake_artifacts):
    """The accident this catches: an artifact written to the bundle path
    rather than beside it."""
    build = "20000101T000000Z_specaaaaaaa"
    _make_build(fake_artifacts, build, loads=True)
    assert release.verify_build(build, probe=False)["checks"][
        "size_within_ceiling"]["ok"] is True

    (fake_artifacts / build / "per_game_predictions.json").write_bytes(
        b"0" * (bundle_format.MAX_BUNDLE_FILE_BYTES + 1))

    report = bundle_format.bundle_size_report(fake_artifacts / build)
    assert report["ok"] is False
    assert "per_game_predictions.json" in report["oversized_files"]
    assert "per-file ceiling" in report["summary"]

    verified = release.verify_build(build, probe=False)
    assert verified["ok"] is False
    assert "size_within_ceiling" in verified["failures"]


@needs_bundle
def test_the_size_report_rides_along_with_the_document_check():
    report = bundle_format.check_text_bundle(ARTIFACTS / REAL_BUILD,
                                             verbose=False)
    assert report["size"]["ok"] is True
    assert report["size"]["bytes"] > 0


# ---------------------------------------------------------------------------
# The acceptance targets (Q2).
# ---------------------------------------------------------------------------

def test_the_targets_are_named_targets_and_are_not_widened():
    """Both halves matter. The names must stop claiming to be gates, and the
    numbers must be the originals: moving a threshold after seeing the number
    it judges is the defect this programme exists to remove."""
    assert config.TARGET_HOLDOUT_LOGLOSS == 0.615
    assert config.TARGET_HOLDOUT_ACCURACY == 0.655
    assert not hasattr(config, "MAX_HOLDOUT_LOGLOSS")
    assert not hasattr(config, "MIN_HOLDOUT_ACCURACY")

    source = CONFIG_SOURCE.read_text(encoding="utf-8")
    assert "Acceptance gates (the model must clear these to ship)" not in source
    assert "not gates" in source


def test_the_season_level_standard_error_is_the_mean_of_the_season_values():
    rows = [{"log_loss": 0.6249}, {"log_loss": 0.6421},
            {"log_loss": 0.6049}, {"log_loss": 0.5970}]
    se, values = release.season_mean_se(rows, "log_loss")
    assert values == [0.6249, 0.6421, 0.6049, 0.5970]
    # sd of the four, over sqrt(4).
    assert se == pytest.approx(0.010160, abs=5e-6)
    # Fewer than two seasons cannot have a standard error, and says so.
    assert release.season_mean_se([{"log_loss": 0.6}], "log_loss")[0] is None
    assert release.season_mean_se([], "log_loss")[0] is None


def test_the_per_game_standard_error_comes_from_the_per_game_losses():
    """Computable from arrays the trainer already holds, so it costs no
    holdout opening and no rescoring."""
    y = [1, 0, 1, 1, 0, 1, 0, 0]
    # p[3] is on the wrong side of 0.5, so the accuracy is 7 of 8 rather than
    # a degenerate 8 of 8, whose binomial standard error is exactly zero.
    p = [0.7, 0.3, 0.8, 0.45, 0.45, 0.6, 0.4, 0.2]
    se = release.per_game_log_loss_se(y, p)
    assert se is not None and se > 0
    # A perfectly uniform set of losses has no spread, so no standard error.
    assert release.per_game_log_loss_se([1, 1, 1], [0.6, 0.6, 0.6]) == \
        pytest.approx(0.0)
    assert release.per_game_accuracy_se(y, p) > 0


def test_a_miss_inside_the_season_noise_is_reported_as_undecidable():
    """The shipped figures: 0.6173 against a 0.615 target is 0.0023, which is
    0.22 of the season-level standard error of the mean. A gate at that
    precision is not decidable, which is why this is a target."""
    hold = {"log_loss": 0.6173, "accuracy": 0.6609, "n": 4913}
    per_season = [{"log_loss": 0.6249, "accuracy": 0.6593},
                  {"log_loss": 0.6421, "accuracy": 0.6407},
                  {"log_loss": 0.6049, "accuracy": 0.6683},
                  {"log_loss": 0.5970, "accuracy": 0.6754}]
    report = release.acceptance_report(hold, per_season=per_season,
                                       holdout_elo={"log_loss": 0.6273})

    ll = next(c for c in report["comparisons"] if c["metric"] == "log_loss")
    assert ll["clears_target"] is False
    assert ll["miss"] == pytest.approx(0.0023, abs=1e-6)
    assert ll["se_season_mean"] == pytest.approx(0.0102, abs=5e-4)
    assert ll["miss_in_se_season_mean"] == pytest.approx(0.226, abs=0.01)
    assert ll["verdict"] == release.VERDICT_WITHIN_NOISE

    acc = next(c for c in report["comparisons"] if c["metric"] == "accuracy")
    assert acc["clears_target"] is True

    assert report["binding_condition"]["passed"] is True
    assert report["decision"] == "shipped_below_target"
    assert "not resolvable" in report["decision_reason"]

    printed = "\n".join(release.acceptance_lines(report))
    assert "standard error" in printed
    assert "season-level" in printed
    assert "DECISION" in printed


def test_a_miss_outside_the_season_noise_is_reported_as_a_real_shortfall():
    """The verdict is not a rubber stamp: a shortfall larger than the noise is
    named as one, in the build, where it cannot be discovered later."""
    hold = {"log_loss": 0.70, "accuracy": 0.60}
    per_season = [{"log_loss": 0.699, "accuracy": 0.60},
                  {"log_loss": 0.700, "accuracy": 0.60},
                  {"log_loss": 0.701, "accuracy": 0.60},
                  {"log_loss": 0.700, "accuracy": 0.60}]
    report = release.acceptance_report(hold, per_season=per_season,
                                       holdout_elo={"log_loss": 0.75})
    ll = next(c for c in report["comparisons"] if c["metric"] == "log_loss")
    assert ll["verdict"] == release.VERDICT_OUTSIDE_NOISE
    assert report["decision"] == "shipped_below_target_outside_noise"


def test_the_binding_condition_is_still_beating_raw_elo():
    report = release.acceptance_report(
        {"log_loss": 0.63, "accuracy": 0.66},
        per_season=[{"log_loss": 0.63}, {"log_loss": 0.64}],
        holdout_elo={"log_loss": 0.62})
    assert report["binding_condition"]["passed"] is False
    assert "SystemExit" in report["binding_condition"]["on_failure"]
    source = TRAINER_SOURCE.read_text(encoding="utf-8")
    assert 'if ship["binding_condition"]["passed"] is False:' in source


def test_a_standard_error_already_in_metrics_is_read_rather_than_recomputed():
    """Another lens is adding standard errors to the evaluation output. When
    one lands under any of the spellings, it is used and its source is named."""
    for key in ("log_loss_se", "se_log_loss", "log_loss_stderr"):
        hold = {"log_loss": 0.62, "accuracy": 0.66, key: 0.004}
        report = release.acceptance_report(hold, per_season=[])
        ll = next(c for c in report["comparisons"] if c["metric"] == "log_loss")
        assert ll["se_per_game"] == 0.004
        assert ll["se_source"] == "metrics.json:" + key

    nested = {"log_loss": 0.62, "accuracy": 0.66,
              "standard_errors": {"log_loss": 0.005}}
    ll = next(c for c in release.acceptance_report(nested)["comparisons"]
              if c["metric"] == "log_loss")
    assert ll["se_per_game"] == 0.005


@needs_bundle
def test_the_shipped_build_can_be_asked_why_it_shipped():
    """The real metrics, through the real report. Before this, the answer lived
    in a console line from a run nobody kept."""
    metrics = json.loads((ARTIFACTS / REAL_BUILD / "metrics.json")
                         .read_text(encoding="utf-8"))
    hold = metrics.get("holdout")
    if not hold:
        pytest.skip("build " + REAL_BUILD + " has no holdout block")
    report = release.acceptance_report(
        hold, per_season=metrics.get("holdout_per_season"),
        holdout_elo=metrics.get("holdout_elo"))
    assert report["decision"] in ("shipped", "shipped_below_target",
                                 "shipped_below_target_outside_noise")
    assert report["decision_reason"]
    assert report["policy"].startswith("TARGET_HOLDOUT_LOGLOSS")


# ---------------------------------------------------------------------------
# The CLI surface.
# ---------------------------------------------------------------------------

def test_the_cli_names_every_operation_a_rollback_needs(capsys):
    assert release.main(["help"]) == 0
    out = capsys.readouterr().out
    for command in ("list", "verify", "promote", "rollback", "prune"):
        assert command in out


@needs_bundle
def test_the_cli_verify_exit_code_is_the_verdict(capsys, fake_artifacts):
    good = "20000101T000000Z_specaaaaaaa"
    bad = "20000102T000000Z_specbbbbbbb"
    _make_build(fake_artifacts, good, loads=True)
    _make_build(fake_artifacts, bad, loads=False)
    assert release.main(["verify", good]) == 0
    assert release.main(["verify", bad]) == 1
    out = capsys.readouterr().out
    assert "VERIFIED" in out and "FAILED VERIFICATION" in out
