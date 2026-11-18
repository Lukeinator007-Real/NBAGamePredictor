"""The serving path has no unpickling capability. Asserted, not claimed.

WHY THIS FILE EXISTS (round 2, regression 33). Fourteen pickles entered git
history between the review rounds. `881b498` committed them and `84cb35c`
removed them with `git rm`, which clears the tree and the index and not the
object store, so `git show 881b498:Back-End/artifacts/.../model.pkl` still
returns a live `sklearn.pipeline` opcode stream from any clone, and those
commits are on the default branch. The owner decided not to rewrite history,
for a reason worth recording: a filter-repo would change every commit SHA after
the first pickle commit, the review record under `docs/reviews` cites about
twenty of them, and a host keeps unreachable objects fetchable for a while
after a rewrite anyway, so purging 123 KB of the project's own weights (which
ship as JSON regardless) would cost the project its own evidence trail and buy
less than it looks like.

So the other half was done instead: the code that could turn a pickle on disk
into a live object is gone, not gated. A historical checkout plus a pickle is
then inert, whatever anyone points `artifacts/CURRENT` at.

These tests read SOURCE, which is the right level for this claim. A runtime
test can only prove that one path did not unpickle on one input; the source
check proves there is no path at all. Nothing here is gated on data or on a
bundle, so it runs in every clone and on the CI runner.

WHAT IS DELIBERATELY NOT COVERED. `Back-End/data/interim/*.pkl` is a build
cache that the feature pipeline writes and reads, on this machine, from files
this machine produced. It is not an artifact that ships, it is not tracked, and
it is not a bundle anyone can swap in a pull request, so `pandas.read_pickle`
in `nba/features/` and `nba/experiments/` is left alone: breaking it would
break the build to no end. The boundary this file polices is the ARTIFACT
boundary, which is the one a stranger's bytes can cross.
"""
from __future__ import annotations

import re

import pytest

from nba import paths

#: The unpickling entry points. `read_pickle` covers pandas, `joblib.load`
#: covers the other common sklearn convention, and the bare `pickle` /
#: `cPickle` imports cover everything else, because you cannot call
#: `pickle.load` without naming the module somewhere.
_ENTRY_POINTS = (
    re.compile(r"\bpickle\s*\.\s*load\b"),
    re.compile(r"\bpickle\s*\.\s*loads\b"),
    re.compile(r"\bUnpickler\b"),
    re.compile(r"\bread_pickle\b"),
    re.compile(r"\bjoblib\s*\.\s*load\b"),
    re.compile(r"^\s*import\s+pickle\b", re.M),
    re.compile(r"^\s*from\s+pickle\s+import\b", re.M),
    re.compile(r"^\s*import\s+joblib\b", re.M),
    re.compile(r"^\s*from\s+joblib\s+import\b", re.M),
    re.compile(r"^\s*import\s+(?:_pickle|cPickle)\b", re.M),
)

#: Every module that is reachable from the process that answers users. The API
#: package, the bundle loader and the bundle format. `nba/features/` is NOT in
#: this set and the module docstring says why.
SERVING_SOURCES = (
    paths.BACKEND / "api" / "app.py",
    paths.BACKEND / "nba" / "api" / "bundle.py",
    paths.BACKEND / "nba" / "api" / "teams.py",
    paths.BACKEND / "nba" / "bundle_format.py",
)


def _code_only(source):
    """The source with comments and docstrings removed.

    A comment or a docstring saying the word `pickle` is this project
    explaining itself, which is wanted. Only executable code counts.
    """
    out = []
    in_doc = None
    for line in source.splitlines():
        stripped = line.strip()
        if in_doc is not None:
            if in_doc in stripped:
                in_doc = None
            continue
        for q in ('"""', "'''"):
            if stripped.startswith(q) or stripped.startswith("r" + q):
                body = stripped.split(q, 1)[1]
                if q not in body:
                    in_doc = q
                line = ""
                break
        out.append(line.split("#")[0])
    return "\n".join(out)


@pytest.mark.parametrize("path", SERVING_SOURCES, ids=lambda p: p.name)
def test_no_serving_module_can_unpickle_anything(path):
    assert path.is_file(), f"{path} is missing, so this test proves nothing"
    code = _code_only(path.read_text(encoding="utf-8"))
    found = [pattern.pattern for pattern in _ENTRY_POINTS
             if pattern.search(code)]
    assert not found, (
        f"{path.name} names an unpickling entry point again: {found}. "
        "Fourteen pickled model artifacts are still reachable in this "
        "repository's git history, so any code able to load one is a live "
        "arbitrary-code-execution path from a historical checkout. The "
        "serving bundle is checksummed JSON; there is nothing to unpickle.")


def test_the_whole_api_package_is_clean_not_just_the_files_named_above():
    """A new module in api/ must not reintroduce what the named four lost."""
    offenders = {}
    for path in sorted((paths.BACKEND / "nba" / "api").rglob("*.py")):
        code = _code_only(path.read_text(encoding="utf-8"))
        found = [p.pattern for p in _ENTRY_POINTS if p.search(code)]
        if found:
            offenders[path.name] = found
    assert offenders == {}, offenders


def test_the_loader_refuses_a_pickle_only_bundle_by_name(tmp_path):
    """A bundle holding only pickles is a typed refusal that names them.

    It used to be a load. The refusal has to SAY that the pickles were seen and
    not read, or the next person to hit it will go looking for the flag that
    turns the old behaviour back on, and there isn't one.
    """
    from nba.api.bundle import LEGACY_PICKLE_FILES, _no_text_bundle_error

    for name in LEGACY_PICKLE_FILES:
        (tmp_path / name).write_bytes(b"not actually a pickle")
    exc = _no_text_bundle_error("20260908T201405Z_53ec040", tmp_path)
    text = str(exc)
    assert "model.json" in text and "team_state.json" in text
    for name in LEGACY_PICKLE_FILES:
        assert name in text, (name, text)
    lowered = text.lower()
    assert "not loaded" in lowered or "are not" in lowered, text
    assert "run_training" in text, text


def test_the_loader_has_no_pickle_fallback_left_to_call():
    """The helper that built the fallback warning is gone with the fallback."""
    from nba.api import bundle as bundle_mod

    assert not hasattr(bundle_mod, "_pickle_fallback_warning")
    assert "pickle" not in getattr(bundle_mod, "__dict__", {})


def test_the_bundle_format_module_has_no_converter():
    """`convert_pickled_bundle` read three pickles. It is gone, not renamed."""
    from nba import bundle_format

    assert not hasattr(bundle_format, "convert_pickled_bundle")
    # The CLI still recognises the word, so somebody typing the documented
    # command gets an explanation rather than a usage dump.
    assert bundle_format.main(["convert"]) == 1


def test_the_retired_names_are_still_declared_so_they_can_be_refused():
    """Deleting the constants would make the refusal message vaguer, not safer."""
    from nba.api.bundle import LEGACY_PICKLE_FILES, REQUIRED_FILES

    assert set(LEGACY_PICKLE_FILES) == {"model.pkl", "calibrator.pkl",
                                        "team_state.pkl"}
    assert not set(REQUIRED_FILES) & set(LEGACY_PICKLE_FILES)
