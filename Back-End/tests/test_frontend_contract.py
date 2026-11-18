"""The serving contract between POST /api/predict and the front end.

WHY THIS FILE EXISTS

``Front-End/src/lib/samplePrediction.js`` is the payload the entire front-end
suite renders against, and it was maintained by hand. It drifted from the
server in at least six fields, and because every reader in
``Front-End/src/lib/predictionFields.js`` is deliberately defensive, the drift
was silent: a field of the wrong type takes the fallback branch, so 224
front-end tests rendered the app in its FALLBACK configuration on every run
while production took the untested primary branches. The visible symptom was
the team record, which the UI accepted only as a string while the server has
sent ``{"w": .., "l": ..}`` for every one of the 870 ordered pairs.

So the fixture is generated now, not written, and this file is the gate:

* ``test_live_body_still_has_the_captured_shape`` serves a fresh body through
  the same ``_predict_payload`` the HTTP route runs and asserts every field
  name and field type in the captured fixture is still there.
* ``PATHS_THE_UI_READS`` is the enumeration the front end's own readers imply.
  Every one of them must resolve in a freshly served body. These are not
  guesses: they are the paths dereferenced in ``Front-End/src/lib`` and in the
  components, and each one has a matching front-end assertion in
  ``Front-End/src/lib/__tests__/samplePredictionContract.test.js``.
* ``test_the_generated_javascript_matches_the_captured_json`` re-renders the
  module from the checked-in JSON and compares it to the checked-in file, so
  the two halves of the fixture cannot drift apart either.

WHAT IS DELIBERATELY NOT PINNED

Rest and back-to-back are in flight: the serving state ships no schedule today,
so the API withholds them, and the fields are being reshaped. Pinning their
VALUES here would make this test a tripwire on somebody else's work in
progress, and pinning nothing would lose the field names, which is exactly the
drift this file exists to catch. So every rest field is checked for presence
and name only, and its type is allowed to be null or the primitive it carries
when a schedule is loaded. The relaxed set is ``RELAXED_LEAVES`` below and
nothing else is relaxed.

Field ADDITIONS are allowed to pass. The fixture's fields must all still be
present, with their types, but a body that carries more than the fixture is not
a failure: adding a field cannot break a reader, and failing on it would make
every unrelated backend change a front-end test failure. Removals, renames and
type changes, which do break readers, all fail here.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
BACK_END = TESTS.parent
REPO = BACK_END.parent
FIXTURE = TESTS / "fixtures" / "predict_bos_den.json"
GENERATED_JS = REPO / "Front-End" / "src" / "lib" / "samplePrediction.js"


# --------------------------------------------------------------------------
# Import the app and probe for the bundle, without failing collection.
# --------------------------------------------------------------------------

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

needs_bundle = pytest.mark.skipif(
    BUNDLE_PROBLEM is not None,
    reason=f"artifact bundle unavailable, so the API cannot serve ({BUNDLE_PROBLEM})")


# --------------------------------------------------------------------------
# The captured body, and a freshly served one.
# --------------------------------------------------------------------------

def captured():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def served(home="BOS", away="DEN", **extra):
    body = {"homeTeam": home, "awayTeam": away}
    body.update(extra)
    client = app_module.app.test_client()
    resp = client.post("/api/predict", json=body)
    assert resp.status_code == 200, resp.get_data(as_text=True)[:400]
    return json.loads(resp.get_data(as_text=True))


# --------------------------------------------------------------------------
# Shape comparison.
# --------------------------------------------------------------------------

#: Leaves whose VALUE and type are in flight while the schedule work lands.
#: Checked for presence and name; the type is allowed to be null as well as the
#: primitive it carries once a real schedule is loaded. Nothing else is relaxed.
RELAXED_LEAVES = {
    "matchup.home.rest_days", "matchup.away.rest_days",
    "matchup.home.is_back_to_back", "matchup.away.is_back_to_back",
    "matchup.home.rest_assumed", "matchup.away.rest_assumed",
    "schedule.assumed", "schedule.note", "schedule.source",
}

#: Group evidence blocks legitimately differ in their keys from group to group
#: (rest withholds its numbers, the others do not), so the walk stops at the
#: block and asserts only that it is still an object.
OPAQUE_SUBTREES = {"explanation.groups[].evidence"}


def kind(value):
    """The JSON type of a value, with int and float as one type."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def shape_problems(expected, actual, path=""):
    """Every way `actual` fails to carry the field names and types of `expected`."""
    out = []
    if path in OPAQUE_SUBTREES:
        if kind(actual) != kind(expected):
            out.append(f"{path}: expected {kind(expected)}, got {kind(actual)}")
        return out

    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return [f"{path or '<root>'}: expected object, got {kind(actual)}"]
        for key, want in expected.items():
            child = f"{path}.{key}" if path else key
            if key not in actual:
                out.append(f"{child}: field is gone from the served body")
                continue
            out.extend(shape_problems(want, actual[key], child))
        return out

    if isinstance(expected, list):
        child = f"{path}[]"
        if not isinstance(actual, list):
            return [f"{path}: expected array, got {kind(actual)}"]
        if expected and not actual:
            out.append(f"{path}: the served body has an empty array here")
            return out
        for item in actual[:1]:
            for want in expected[:1]:
                out.extend(shape_problems(want, item, child))
        return out

    if path in RELAXED_LEAVES:
        return out
    if kind(expected) != kind(actual):
        out.append(f"{path}: expected {kind(expected)}, got {kind(actual)}")
    return out


def resolve(body, dotted):
    """Follow a dotted path, where `[]` means "the first element of a list"."""
    node = body
    for part in dotted.split("."):
        if part.endswith("[]"):
            name = part[:-2]
            if not isinstance(node, dict) or name not in node:
                return None, f"{dotted}: no field named {name}"
            node = node[name]
            if not isinstance(node, list) or not node:
                return None, f"{dotted}: {name} is not a non-empty array"
            node = node[0]
            continue
        if not isinstance(node, dict) or part not in node:
            return None, f"{dotted}: no field named {part}"
        node = node[part]
    return node, None


#: Every path the front end dereferences out of a prediction payload.
#:
#: Enumerable because the readers are all in one place: `lib/predictionFields.js`
#: (the verdict, the extrapolation state, the schedule-assumed flag, the
#: rotation talent and the date fields), `lib/shareText.js` (the pasted
#: summary), `lib/coverage.js` (the bucket statement, through the verdict's
#: probability), and the direct reads in the components listed beside each
#: block below. The value is (path, kind), where kind "any" means the UI reads
#: it defensively and only the name matters.
PATHS_THE_UI_READS = [
    # ProbabilitySplitBar, App (the live region), shareText.
    ("probability.home", "number"),
    ("probability.away", "number"),
    ("probability.is_toss_up", "bool"),
    ("probability.frequency_phrase", "string"),
    ("probability.pick_strength.label", "string"),
    ("probability.pick_strength.tier", "string"),
    ("probability.pick_strength.team", "string"),
    ("probability.pick_strength.text", "string"),
    ("probability.baseline_distance.abs_points", "number"),
    ("probability.favored_side", "string"),
    ("probability.favored_team", "string"),
    ("probability.calibrated", "bool"),
    ("probability.confidence_tier", "string"),
    ("matchup.home.code", "string"),
    ("matchup.away.code", "string"),
    ("matchup.home.full_name", "string"),
    ("matchup.away.full_name", "string"),
    ("matchup.home.record.w", "number"),
    ("matchup.home.record.l", "number"),
    ("matchup.away.record.w", "number"),
    ("matchup.away.record.l", "number"),
    ("matchup.game_date", "string"),
    # predictionFields.isScheduleAssumed. Name only, see RELAXED_LEAVES.
    ("matchup.home.rest_assumed", "any"),
    ("matchup.home.rest_days", "any"),
    ("matchup.away.rest_days", "any"),
    # ModelHonestyPanel, shareText, ProbabilitySplitBar.
    ("meta.build_id", "string"),
    ("meta.model", "string"),
    ("meta.state_as_of", "string"),
    ("meta.feature_count", "number"),
    ("meta.baseline_always_home", "number"),
    ("meta.train_window.from_season", "number"),
    ("meta.train_window.to_season", "number"),
    ("meta.holdout.n", "number"),
    ("meta.holdout.accuracy", "number"),
    ("meta.holdout.always_home", "number"),
    ("meta.holdout.log_loss", "number"),
    ("meta.holdout.brier", "number"),
    ("meta.holdout.ece", "number"),
    ("meta.holdout.auc", "number"),
    # KeyFactorsPanel, shareText.topFactors.
    ("explanation.reconciles", "bool"),
    ("explanation.counter_case", "string"),
    ("explanation.groups[].id", "string"),
    ("explanation.groups[].label", "string"),
    ("explanation.groups[].logodds", "number"),
    ("explanation.groups[].sentence", "string"),
    # PlayerImpactPanel.
    ("players[].person_id", "number"),
    ("players[].name", "string"),
    ("players[].side", "string"),
    ("players[].status", "string"),
    ("players[].exp_minutes", "number"),
    ("players[].gs36", "number"),
    ("players[].contribution", "number"),
    ("players[].participation_rate", "number"),
    ("rotation.home.talent", "number"),
    ("rotation.away.talent", "number"),
    # ModelHonestyPanel's "what the model does not know".
    ("limitations[]", "string"),
]


# --------------------------------------------------------------------------
# The fixture itself.
# --------------------------------------------------------------------------

def test_the_captured_fixture_is_on_disk_and_is_a_prediction():
    body = captured()
    assert FIXTURE.exists()
    assert body["matchup"]["home"]["code"] == "bos"
    assert body["matchup"]["away"]["code"] == "den"


def test_the_generated_javascript_matches_the_captured_json():
    """The checked-in module is exactly what the generator renders.

    This is the half that catches a hand edit. Without it the JSON could be
    refreshed and the JavaScript left behind, which is the drift this whole
    file exists to stop, one directory further along.
    """
    import sys
    sys.path.insert(0, str(BACK_END))
    from scripts.gen_sample_prediction import render

    assert GENERATED_JS.read_text(encoding="utf-8") == render(captured()), (
        "Front-End/src/lib/samplePrediction.js is not what "
        "Back-End/scripts/gen_sample_prediction.py renders from "
        "Back-End/tests/fixtures/predict_bos_den.json. Re-run the generator "
        "rather than editing either file by hand.")


def test_every_ui_path_resolves_in_the_captured_fixture():
    body = captured()
    problems = []
    for dotted, want in PATHS_THE_UI_READS:
        value, missing = resolve(body, dotted)
        if missing:
            problems.append(missing)
        elif want != "any" and kind(value) != want:
            problems.append(f"{dotted}: expected {want}, got {kind(value)}")
    assert problems == [], "\n".join(problems)


def test_the_team_record_is_an_object_of_wins_and_losses():
    """The field whose drift took a shipped feature off the screen entirely.

    The fixture said '15-6'; the server sends {"w": 15, "l": 9}. The front end
    accepted only the string, so the record rendered for nobody. Pinned here as
    its own test because this is the shape the UI must keep reading.
    """
    body = captured()
    for side in ("home", "away"):
        record = body["matchup"][side]["record"]
        assert isinstance(record, dict), side
        assert isinstance(record["w"], int) and isinstance(record["l"], int)


# --------------------------------------------------------------------------
# The live body.
# --------------------------------------------------------------------------

@needs_bundle
def test_live_body_still_has_the_captured_shape():
    problems = shape_problems(captured(), served())
    assert problems == [], (
        "the served body no longer has the shape the front-end fixture was "
        "captured from. Re-run Back-End/scripts/gen_sample_prediction.py and "
        "check what the front end reads:\n" + "\n".join(problems))


@needs_bundle
def test_every_ui_path_resolves_in_a_freshly_served_body():
    body = served()
    problems = []
    for dotted, want in PATHS_THE_UI_READS:
        value, missing = resolve(body, dotted)
        if missing:
            problems.append(missing)
        elif want != "any" and kind(value) != want:
            problems.append(f"{dotted}: expected {want}, got {kind(value)}")
    assert problems == [], "\n".join(problems)


@needs_bundle
def test_the_model_facts_the_ui_prints_still_match_the_fixture():
    """The handful of VALUES the front end prints as statements of fact.

    Shape alone would not have caught four of the six drifts the review found:
    a feature count of 14 against 9, a training window of 2015-2023 against
    2000-2024, and pre-refit holdout figures are all numbers in both the old
    fixture and the live body. They are also exactly the figures the honesty
    panel prints as facts about the model, so a front-end test asserting "9
    features" against a server that says something else is a test asserting
    something false.

    `build_id` and `state_as_of` are deliberately NOT pinned: they move on
    every rebuild and every state refresh, carry no claim beyond their own
    value, and pinning them would turn an ordinary refresh into a failure in
    the front end's contract test.
    """
    live = served()["meta"]
    want = captured()["meta"]
    assert live["feature_count"] == want["feature_count"]
    assert live["train_window"] == want["train_window"]
    assert live["holdout"] == want["holdout"]
    assert live["baseline_always_home"] == want["baseline_always_home"]


@needs_bundle
def test_the_shape_holds_for_a_what_if_body_too():
    """An override response feeds exactly the same readers, so it is checked too."""
    body = served(overrides={"homeUnavailable": [], "awayUnavailable": []})
    problems = shape_problems(captured(), body)
    assert problems == [], "\n".join(problems)


@needs_bundle
def test_the_toss_up_text_the_front_end_must_print_is_in_the_payload():
    """`pick_strength.text` is the server's own composed verdict string.

    The backend composes it deliberately: a toss-up gets the label alone, with
    no team named. The front end used to reassemble the words itself and so
    named a favourite on a toss-up. It reads this field now, which is only
    safe while the field is here.
    """
    body = served()
    strength = body["probability"]["pick_strength"]
    assert isinstance(strength["text"], str) and strength["text"].strip()
    if strength["tier"] == "toss_up":
        assert strength["team"] not in strength["text"]
    else:
        assert strength["team"] in strength["text"]
