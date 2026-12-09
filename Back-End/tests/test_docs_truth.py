"""The documents must agree with the tree and the bundle they claim to quote.

Audit finding F7 was that README.md advertised a model this rebuild deleted, at an
accuracy that pipeline produced through leakage. The fix was to rewrite README.md from
the live bundle. This test is what stops it drifting again: it parses the headline table
out of README.md and asserts every figure against
``Back-End/artifacts/<CURRENT>/metrics.json`` and ``metadata.json``.

If a retrain moves a metric and nobody updates README.md, this fails.

THE SECOND HALF OF THIS FILE EXISTS BECAUSE THE FIRST HALF WORKED TOO WELL. It read
README.md and START_HERE.md only, both of which stayed correct, so the 2026-11-19 review
round found the drift had simply moved to the documents it does not read: a superseded
build id and its figures in three files, a legal notice describing artwork removed the day
before, a dependency risk that had been fixed, a "Still open" list naming three finished
pieces of work, and a code map that described under half the package. Eight of that round's
regressions were the same pattern, which is why documentation drift is now a test failure
rather than a review finding.

How to extend it, which is the point of the design. Most checks are driven by directives
written as HTML comments in the documents themselves, so they render as nothing and sit next
to the prose they pin. Adding a check to a new document means adding one comment, not editing
this file:

    <!-- docs-truth: metrics-begin holdout log_loss accuracy -->
    ... prose quoting those figures ...
    <!-- docs-truth: metrics-end -->

    <!-- docs-truth: dir Front-End/public/assets = app-mark.svg -->
    <!-- docs-truth: lines Back-End/nba/evaluate = 1942 -->
    <!-- docs-truth: testmodules 22 -->
    <!-- docs-truth: path Back-End/nba/evaluate/intervals.py -->
    <!-- docs-truth: absent Back-End/saved_models -->

Inside a ``metrics-begin``/``metrics-end`` region every named figure must appear at the
precision ``metrics.json`` is printed to, and no figure another build produced may appear.
Outside a region nothing is checked, which is deliberate: a running log has to be able to
record what a number used to be.

A paragraph whose text carries one of ``HISTORICAL_MARKERS`` is exempt from the retired
claim and superseded build checks, because deleting the record of a correction is worse than
keeping it. That exemption is a convention with teeth: a paragraph about the past has to say
so in its own words.

Everything skips, rather than fails, when there is no bundle to check against. The bundle is
tracked JSON now, so a fresh clone normally does have one; the skip covers the case where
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


# ===========================================================================
# Drift across the rest of the documentation
# ===========================================================================

#: Every document this file reads. A new document goes here, and then carries
#: whatever directives it needs. Paths are repository-relative.
DOCS = (
    "README.md",
    "START_HERE.md",
    "LICENSE",
    "SECURITY.md",
    "Back-End/README.md",
    "Front-End/README.md",
    "docs/README.MD",
    "docs/PROJECT_STRUCTURE.md",
    "docs/REBUILD_NOTES.md",
    "docs/ARCHITECTURE_PLAN.md",
    "docs/COMPREHENSIVE_MODEL_APPROACH.md",
    "docs/DATA-PROVENANCE.md",
    "docs/QUICK_START.md",
    "docs/NEXT_STEPS_AFTER_TRAINING.md",
    "docs/FUTURE_IMPROVEMENTS.md",
    "docs/INSTALL_NODEJS.md",
    "docs/PYCHARM_SETUP.md",
)

#: The operator-facing scripts. These are read under pressure, by someone whose
#: app will not start, so a false sentence in one costs more than the same
#: sentence in a design document. They get no historical exemption: a .bat file
#: has no business recording what used to be true.
SCRIPTS = (
    "scripts/start_backend.bat",
    "scripts/start_frontend.bat",
    "scripts/install_dependencies.bat",
    "scripts/install_frontend_dependencies.bat",
    "scripts/fix_npm_errors.bat",
    "scripts/install_nodejs.bat",
    "scripts/refresh_path.bat",
)

#: A build id exactly as `nba.train.run_training` mints it.
BUILD_ID_RE = re.compile(r"\b20\d{6}T\d{6}Z_[0-9a-f]{7}\b")

#: A figure at the precision metrics.json is printed to.
FOUR_DP_RE = re.compile(r"(?<![\d.])0\.\d{4}(?!\d)")

#: Words that mark a paragraph as talking about the past. A superseded build id,
#: a superseded figure or a retired claim may appear in such a paragraph. This is
#: the convention that lets a running log stay a running log: a paragraph about
#: the past says so, in words a reader sees too.
#: Deliberately specific. A bare "historical" was in this list once and silently
#: exempted a paragraph that happened to call itself a historical plan while
#: quoting a live build id, which is the failure this whole file exists to stop.
#: A marker has to be a phrase someone would only write about the past.
HISTORICAL_MARKERS = (
    "superseded", "previously", "no longer", "used to", "had been", "pre-refit",
    "pre-rebuild", "historical record", "what it was", "went stale",
    "earlier version", "removed on", "retired because", "correction,",
    # A paragraph that compares this build against the one before it has to name
    # that one, and naming it is the whole point: the paired refit comparison in
    # README.md would be unreadable without the id it was measured against.
    # These phrases say "the build I am naming is not the current one" as plainly
    # as "superseded" does, which is the standard this exemption asks for.
    "the previous build", "previous build (", "earlier build", "prior build",
)

#: Claims that were true once, are false now, and would send a reader to redo
#: finished work or to distrust a document that is otherwise exact. Each row is
#: (string, why it is wrong now).
RETIRED_DOC_CLAIMS = (
    ("31 tests pass",
     "the suite is 537 collected, not 31; that was the September 2026 count"),
    ("still the pre-rebuild list",
     "Back-End/config/requirements.txt was pinned in commit 27584fc"),
    ("pre-rebuild dependency list",
     "Back-End/config/requirements.txt was pinned in commit 27584fc"),
    ("artifact .pkl files are gitignored",
     "no .pkl file is tracked and the bundle is checksummed JSON, so a fresh "
     "clone serves without retraining"),
    ("expect to replace those assets",
     "no club or league artwork ships; the logos went in commit 0754e3d"),
    ("flask-cors>=4.0.2",
     "flask-cors is pinned at 6.0.5, so quoting the old floor as live is wrong"),
    ("shipped thirty NBA team logos",
     "Front-End/public/assets holds app-mark.svg alone"),
)

#: ("Still open" phrase, the file whose existence closes it). A list of open work
#: that names something already built is the most expensive kind of stale
#: document: a reader follows it and redoes the work.
CLOSED_WORK = (
    ("No 80% probability interval yet", "Back-End/nba/evaluate/intervals.py"),
    ("must be built and validated before the UI draws one",
     "Back-End/nba/evaluate/intervals.py"),
    ("K, HFA, carryover were defaults, never tuned",
     "Back-End/nba/experiments/sweeps.py"),
    ("were chosen by inspection", "Back-End/nba/experiments/sweeps.py"),
)

#: Backticked paths a document may name although a checkout does not hold them.
#: Each needs a reason, and the reason has to be about the tree, not about the
#: document being inconvenient to fix.
PATH_EXEMPT = {
    # Deliberately absent, and the documents say so where they name them.
    "saved_models", "saved_models/", "Back-End/saved_models",
    # A directory the legacy tree might be moved to. Named as a proposal.
    "legacy", "legacy/",
}

#: Prefixes of the same kind, for whole trees that arrive outside git.
PATH_EXEMPT_PREFIXES = (
    # The input data is about 346 MB and arrives outside git, so a fresh clone
    # has none of it. docs/DATA-PROVENANCE.md is the record of what it is.
    "data/", "Back-End/data/",
    # Generated reports and analysis outputs are gitignored.
    "reports/", "Back-End/reports",
    # The served-prediction ledger. Written by the RUNNING API and gitignored
    # for the same reason reports/ is, so a clone that has never served a
    # prediction correctly has no such directory. See nba/api/ledger.py.
    "logs/", "Back-End/logs",
    # The virtual environment is per machine.
    "Back-End/.venv", ".venv/",
    # The production front end bundle. `npm run build` writes it and .gitignore
    # excludes it, so a fresh clone or a CI runner has none until someone builds
    # it; conftest.py pins NBA_STATIC_DIR at an empty directory for the same
    # reason. A document may say what Flask does with it when it exists.
    "Front-End/build",
    # Git refs are not filesystem paths, and they contain a slash.
    "origin/", "refs/",
)

#: Which documents must have their backticked paths checked. These are the ones
#: that make present-tense claims about where things are. A design document that
#: quotes a path from a plan is not asserting that the path exists today.
STRUCTURAL_DOCS = (
    "README.md", "START_HERE.md", "LICENSE", "SECURITY.md",
    "Back-End/README.md", "docs/PROJECT_STRUCTURE.md",
    "docs/DATA-PROVENANCE.md", "docs/QUICK_START.md",
    "docs/NEXT_STEPS_AFTER_TRAINING.md",
)


# ----------------------------------------------------------------- reading docs


def _doc(rel):
    """(text, lines) for a repository-relative document, or None if absent."""
    p = REPO / rel
    if not p.is_file():
        return None
    text = p.read_text(encoding="utf-8")
    return text, text.splitlines()


def _paragraphs(lines):
    """[(first_line_number, text)] for each blank-line separated block."""
    out, start, buf = [], 1, []
    for i, line in enumerate(lines, start=1):
        if line.strip():
            if not buf:
                start = i
            buf.append(line)
        elif buf:
            out.append((start, "\n".join(buf)))
            buf = []
    if buf:
        out.append((start, "\n".join(buf)))
    return out


def _is_historical(paragraph):
    low = paragraph.lower()
    return any(m in low for m in HISTORICAL_MARKERS)


DIRECTIVE_RE = re.compile(r"<!--\s*docs-truth:\s*(.+?)\s*-->")


def _directives(lines):
    """[(line_number, words)] for every docs-truth directive in a document."""
    out = []
    for i, line in enumerate(lines, start=1):
        for m in DIRECTIVE_RE.finditer(line):
            out.append((i, m.group(1).strip()))
    return out


def _metric_regions(rel, lines):
    """[(first_line, last_line, blocks, keys)] for each metrics-begin region.

    `blocks` is a tuple, because one region often quotes the holdout and the
    validation block in the same breath. Regions do not nest.
    """
    regions, open_at = [], None
    for num, body in _directives(lines):
        words = body.split()
        if words and words[0] == "metrics-begin":
            assert open_at is None, (
                "%s:%d opens a docs-truth metrics region while %s:%d is still "
                "open. Regions do not nest." % (rel, num, rel, open_at[0]))
            assert len(words) >= 3, (
                "%s:%d: a metrics-begin directive needs at least one "
                "metrics.json block and one key, e.g. "
                "'metrics-begin holdout,validation log_loss'" % (rel, num))
            blocks = tuple(b for b in words[1].split(",") if b)
            open_at = (num, blocks, tuple(words[2:]))
        elif words and words[0] == "metrics-end":
            assert open_at is not None, (
                "%s:%d closes a docs-truth metrics region that was never "
                "opened" % (rel, num))
            regions.append((open_at[0], num, open_at[1], open_at[2]))
            open_at = None
    assert open_at is None, (
        "%s:%d opens a docs-truth metrics region that is never closed. Add "
        "'<!-- docs-truth: metrics-end -->'." % (rel, open_at[0] if open_at else 0))
    return regions


def _superseded_figures(build_id, keys):
    """4dp strings another build produced for `keys` that CURRENT did not.

    Self maintaining on purpose. The repository retains one directory per build,
    so the set of figures that belong to a superseded build is a fact about the
    tree rather than a list somebody has to remember to update after a retrain.
    """
    live, stale = set(), set()
    for d in sorted(ARTIFACTS.iterdir()):
        p = d / "metrics.json" if d.is_dir() else None
        if p is None or not p.is_file():
            continue
        blocks = json.loads(p.read_text(encoding="utf-8"))
        target = live if d.name == build_id else stale
        for block in blocks.values():
            if not isinstance(block, dict):
                continue
            for k in keys:
                v = block.get(k)
                if isinstance(v, (int, float)):
                    target.add("%.4f" % float(v))
    return stale - live


def _line_of(lines, needle, first=1):
    for i in range(first - 1, len(lines)):
        if needle in lines[i]:
            return i + 1
    return 0


# ------------------------------------------------------------- the build id


def test_no_document_presents_a_superseded_build_as_current():
    """A document may record an old build id; it may not pass one off as live."""
    build_id, _, _ = _bundle()
    bad = []
    for rel in DOCS:
        doc = _doc(rel)
        if doc is None:
            continue
        for start, para in _paragraphs(doc[1]):
            others = {b for b in BUILD_ID_RE.findall(para) if b != build_id}
            if not others or _is_historical(para):
                continue
            for b in sorted(others):
                bad.append("%s:%d names build %s" % (
                    rel, start + para[:para.index(b)].count("\n"), b))
    assert not bad, (
        "artifacts/CURRENT names build %s, but these documents present another "
        "build's id without saying it is superseded:\n  %s\n"
        "Either update the id, or say in that paragraph that it is superseded "
        "(see HISTORICAL_MARKERS in this file)." % (build_id, "\n  ".join(bad)))


def test_documents_that_quote_live_figures_name_the_current_build():
    """A metrics region has to say which build its figures came from."""
    build_id, _, _ = _bundle()
    missing = []
    for rel in DOCS:
        doc = _doc(rel)
        if doc is None:
            continue
        text, lines = doc
        if not _metric_regions(rel, lines):
            continue
        if build_id not in text:
            missing.append(rel)
    assert not missing, (
        "these documents declare a docs-truth metrics region but never name "
        "build %s, so a reader cannot tell which bundle the figures came "
        "from: %s" % (build_id, ", ".join(missing)))


# --------------------------------------------------------------- the figures


def test_declared_metric_regions_match_the_bundle():
    """Every figure a region declares must appear, at metrics.json precision."""
    _, metrics, _ = _bundle()
    problems = []
    for rel in DOCS:
        doc = _doc(rel)
        if doc is None:
            continue
        _, lines = doc
        for begin, end, blocks, keys in _metric_regions(rel, lines):
            region = "\n".join(lines[begin:end - 1])
            for block in blocks:
                if block not in metrics:
                    problems.append(
                        "%s:%d names metrics.json block %r, which does not "
                        "exist (have: %s)"
                        % (rel, begin, block, ", ".join(sorted(metrics))))
                    continue
                for k in keys:
                    if k not in metrics[block]:
                        problems.append(
                            "%s:%d names key %r in block %r, which does not "
                            "exist" % (rel, begin, k, block))
                        continue
                    want = "%.4f" % float(metrics[block][k])
                    if want not in region:
                        problems.append(
                            "%s:%d-%d declares %s/%s but the region does not "
                            "print %s" % (rel, begin, end, block, k, want))
    assert not problems, (
        "documentation figures disagree with the CURRENT bundle:\n  %s"
        % "\n  ".join(problems))


def test_no_metric_region_quotes_a_superseded_builds_figures():
    """The exact drift of 2026-11-19: three files still printed 0.6176."""
    build_id, _, _ = _bundle()
    problems = []
    for rel in DOCS:
        doc = _doc(rel)
        if doc is None:
            continue
        _, lines = doc
        for begin, end, _blocks, keys in _metric_regions(rel, lines):
            stale = _superseded_figures(build_id, keys)
            if not stale:
                continue
            for n in range(begin, end - 1):
                line = lines[n]
                for found in FOUR_DP_RE.findall(line):
                    if found in stale:
                        problems.append(
                            "%s:%d prints %s, which no block of build %s "
                            "produced but an earlier build did"
                            % (rel, n + 1, found, build_id))
    assert not problems, (
        "a metrics region is quoting a superseded build's figures:\n  %s\n"
        "Re-read the figures from the CURRENT bundle, or move the sentence "
        "outside the region if it is a record of what the number used to be."
        % "\n  ".join(problems))


def test_the_stated_gate_miss_is_the_arithmetic():
    """0.0026 was the miss for the old build. It is 0.0023 for this one."""
    _, metrics, _ = _bundle()
    expected = round(float(metrics["holdout"]["log_loss"]) - 0.615, 4)
    patterns = (re.compile(r"gate[^.\n]{0,40}?by \*{0,2}([0-9]*\.[0-9]+)"),
                re.compile(r"landed \*{0,2}([0-9]*\.[0-9]+)\*{0,2} outside"))
    problems = []
    for rel in DOCS:
        doc = _doc(rel)
        if doc is None:
            continue
        _, lines = doc
        for n, line in enumerate(lines, start=1):
            for pat in patterns:
                for found in pat.findall(line):
                    if abs(float(found) - expected) > 5e-5:
                        problems.append(
                            "%s:%d says the pre-registered log loss gate is "
                            "missed by %s; %0.4f - 0.615 = %.4f"
                            % (rel, n, found,
                               float(metrics["holdout"]["log_loss"]), expected))
    assert not problems, "\n  ".join([""] + problems)


# ------------------------------------------------------- listings and counts


def test_declared_directory_listings_match_the_tree():
    """F6's lesson: "verified by listing the files" has to be checkable."""
    problems = []
    for rel in DOCS:
        doc = _doc(rel)
        if doc is None:
            continue
        for num, body in _directives(doc[1]):
            words = body.split()
            if not words or words[0] != "dir":
                continue
            assert "=" in body, (
                "%s:%d: a dir directive reads "
                "'dir <path> = <name>, <name>'" % (rel, num))
            target, _, listed = body.partition("=")
            target = target.split(None, 1)[1].strip()
            want = sorted(n.strip() for n in listed.split(",") if n.strip())
            d = REPO / target
            if not d.is_dir():
                problems.append("%s:%d claims %s is a directory; it is not"
                                % (rel, num, target))
                continue
            # Build products and editor droppings are not contents a document
            # should have to enumerate: __pycache__ appears the moment anything
            # imports the package, so including it would make this check pass or
            # fail depending on whether the suite had been run before, which is
            # the opposite of what a drift check is for.
            have = sorted(p.name for p in d.iterdir()
                          if p.name != "__pycache__" and not p.name.startswith("."))
            if have != want:
                problems.append(
                    "%s:%d lists %s as %s, but it holds %s"
                    % (rel, num, target, ", ".join(want), ", ".join(have)))
    assert not problems, (
        "a document lists a directory's contents and the tree disagrees:\n  %s"
        % "\n  ".join(problems))


def test_declared_line_counts_match_the_tree():
    """A document that quotes a size has to be able to be wrong about it."""
    problems = []
    for rel in DOCS:
        doc = _doc(rel)
        if doc is None:
            continue
        for num, body in _directives(doc[1]):
            words = body.split()
            if not words or words[0] != "lines":
                continue
            target, _, want = body.partition("=")
            target = target.split(None, 1)[1].strip()
            d = REPO / target
            if not d.is_dir():
                problems.append("%s:%d counts lines under %s, which is not a "
                                "directory" % (rel, num, target))
                continue
            total = sum(len(p.read_text(encoding="utf-8").splitlines())
                        for p in sorted(d.rglob("*.py")))
            if total != int(want.strip()):
                problems.append("%s:%d says %s is %s lines of Python; it is %d"
                                % (rel, num, target, want.strip(), total))
    assert not problems, "\n  ".join([""] + problems)


def test_declared_test_module_count_matches_the_suite():
    problems = []
    actual = len(sorted((BACKEND / "tests").glob("test_*.py")))
    for rel in DOCS:
        doc = _doc(rel)
        if doc is None:
            continue
        for num, body in _directives(doc[1]):
            words = body.split()
            if not words or words[0] != "testmodules":
                continue
            if int(words[1]) != actual:
                problems.append("%s:%d says %s test modules; Back-End/tests "
                                "holds %d" % (rel, num, words[1], actual))
    assert not problems, "\n  ".join([""] + problems)


def test_declared_paths_exist_or_are_declared_absent():
    problems = []
    for rel in DOCS + SCRIPTS:
        doc = _doc(rel)
        if doc is None:
            continue
        for num, body in _directives(doc[1]):
            words = body.split()
            if not words or words[0] not in ("path", "absent"):
                continue
            p = REPO / words[1]
            if words[0] == "path" and not p.exists():
                problems.append("%s:%d names %s, which does not exist"
                                % (rel, num, words[1]))
            if words[0] == "absent" and p.exists():
                problems.append("%s:%d says %s is gone, but it exists"
                                % (rel, num, words[1]))
    assert not problems, "\n  ".join([""] + problems)


#: A backticked token that is unambiguously a repository path: it carries a
#: directory separator. A bare `metrics.json` is deliberately not matched, since
#: it names a file inside a build directory rather than a path from the root,
#: and guessing which would make this check noisy instead of useful. An optional
#: `:12` or `:12-18` line reference and an optional `::symbol` suffix are
#: stripped before the path is resolved.
PATHISH_RE = re.compile(
    r"`([A-Za-z0-9_.-]+/[A-Za-z0-9_./-]*"
    r"(?::[0-9]+(?:-[0-9]+)?)?(?:::[A-Za-z0-9_]+)?)`")


def test_backticked_paths_in_structural_documents_exist():
    """A code map that names a file which is not there is worse than no map."""
    problems = []
    for rel in STRUCTURAL_DOCS:
        doc = _doc(rel)
        if doc is None:
            continue
        _, lines = doc
        for start, para in _paragraphs(lines):
            if _is_historical(para):
                continue
            for raw in PATHISH_RE.findall(para):
                token = raw.split("::")[0]
                token = re.sub(r":[0-9]+(?:-[0-9]+)?$", "", token)
                token = token.rstrip("/")
                if not token or token in PATH_EXEMPT:
                    continue
                if token.startswith(PATH_EXEMPT_PREFIXES):
                    continue
                if "<" in token or "*" in token:
                    continue
                candidates = [REPO / token, BACKEND / token,
                              (REPO / rel).parent / token]
                if any(c.exists() for c in candidates):
                    continue
                problems.append("%s:%d names `%s`, which does not exist"
                                % (rel, start + para[:para.index(raw)].count("\n"),
                                   raw))
    assert not problems, (
        "a document names a repository path that is not in the tree:\n  %s\n"
        "Either fix the path, say in that paragraph that it was removed (see "
        "HISTORICAL_MARKERS), or add it to PATH_EXEMPT with a reason."
        % "\n  ".join(problems))


# ------------------------------------------------- claims that went stale


def test_retired_claims_do_not_come_back():
    problems = []
    for rel in DOCS:
        doc = _doc(rel)
        if doc is None:
            continue
        for start, para in _paragraphs(doc[1]):
            if _is_historical(para):
                continue
            low = para.lower()
            for claim, why in RETIRED_DOC_CLAIMS:
                if claim.lower() in low:
                    problems.append("%s:%d still says %r: %s"
                                    % (rel, start, claim, why))
    for rel in SCRIPTS:
        doc = _doc(rel)
        if doc is None:
            continue
        low = doc[0].lower()
        for claim, why in RETIRED_DOC_CLAIMS:
            if claim.lower() in low:
                problems.append("%s says %r: %s"
                                % (rel, claim, why))
    assert not problems, (
        "these claims were true once and are false now:\n  %s" % "\n  ".join(problems))


def test_rebuild_notes_still_open_names_no_finished_work():
    """A reader who follows a stale 'Still open' list redoes finished work."""
    doc = _doc("docs/REBUILD_NOTES.md")
    if doc is None:
        pytest.skip("no docs/REBUILD_NOTES.md")
    text, lines = doc
    m = re.search(r"^#{2,4}\s*Still open\s*$", text, re.MULTILINE)
    assert m, ("docs/REBUILD_NOTES.md has no 'Still open' heading. If it was "
               "renamed, update this test: the list is the contract.")
    after = text[m.end():]
    nxt = re.search(r"^#{2,4}\s", after, re.MULTILINE)
    section = after[:nxt.start()] if nxt else after
    first = text[:m.start()].count("\n") + 1
    problems = []
    for phrase, proof in CLOSED_WORK:
        if phrase in section and (REPO / proof).exists():
            problems.append(
                "the 'Still open' list below docs/REBUILD_NOTES.md:%d says %r, "
                "but %s exists" % (first, phrase, proof))
    assert not problems, (
        "'Still open' names work the tree has already done:\n  %s\n"
        "Move it to a 'Closed since this list was written' section and say "
        "which file settles it." % "\n  ".join(problems))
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
#: This moves with every promotion, because a paragraph comparing this build
#: against "the previous build" has to be measured against the build that was
#: actually previous. It was `20260908T202607Z_c08071d` until holdout opening 6
#: promoted `20261119T003555Z_specc08071dc` over `20261118T162425Z_c08071d`.
PREVIOUS_BUILD = "20261118T162425Z_c08071d"

#: Accuracy is the one metric here where lower is NOT better, and feeding it to
#: `paired_delta` on the default convention reported opening 6's DROP as
#: "better". That is recorded in docs/HOLDOUT-LEDGER.md as a defect in the
#: measuring instrument. The flag below is the fix; naming the metrics it
#: applies to here keeps this test from reintroducing the same mistake.
HIGHER_IS_BETTER = ("accuracy", "auc", "brier_skill")


def test_readme_refit_claim_matches_the_paired_test_on_the_two_bundles():
    """Recomputed here, not quoted. If the refit paragraph drifts from what
    the paired test says about the two bundles, this fails.

    Holdout opening 6 changed what this paragraph has to say. Until then the
    comparison was "no measurable movement either way", and accuracy moved by
    exactly 0.00000. This build is slightly LESS accurate than the one it
    replaced and the paired test resolves it, so the assertions below now pin
    the drop, its sign and its verdict as well as the probability-quality
    deltas that are still inside the noise. The README paragraph has to carry
    all of it: a document that quoted only the four quiet metrics would be
    true line by line and misleading as a whole.
    """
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

    def delta(key, label):
        return paired_delta(by_season(old, key), by_season(metrics, key),
                            label=label,
                            lower_is_better=key not in HIGHER_IS_BETTER)

    for key, label in (("log_loss", "log loss"), ("ece", "ECE")):
        r = delta(key, label)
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

    acc = delta("accuracy", "accuracy")
    assert acc["lower_is_better"] is False, (
        "accuracy was fed to paired_delta on the lower-is-better convention, "
        "which is the defect holdout opening 6 found in the instrument")
    assert ("%.5f" % abs(acc["mean_delta"])) in text, (
        "README.md should state the paired accuracy delta %.5f it claims to "
        "quote" % acc["mean_delta"])
    assert ("%.5f" % acc["se"]) in text, (
        "README.md should state the standard error %.5f on the paired "
        "accuracy delta" % acc["se"])

    if acc["verdict"] == "worse":
        low = text.lower()
        assert acc["seasons_worse"] == acc["n_seasons"], (
            "this assertion assumes the drop was unanimous across seasons, "
            "which is what makes it resolvable; it is now %d of %d"
            % (acc["seasons_worse"], acc["n_seasons"]))
        assert "not noise" in low or "is not noise" in low, (
            "the paired accuracy delta is %.5f at t = %.2f, which the module "
            "calls WORSE, so README.md has to say in plain words that the "
            "drop is not noise rather than leaving it among the quiet metrics"
            % (acc["mean_delta"], acc["t"]))
        assert not re.search(r"\bmore accurate\b|\baccuracy improved\b", low), (
            "accuracy fell; README.md must not read as if it rose")
    else:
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
