"""A latency and response-size budget for /api/predict.

WHY THIS FILE EXISTS. Round 1 asked for it and nobody built it. Between the
rounds nothing in the repository had an opinion about either the route's
latency or its response size, so neither had to be argued for, and 537 tests
noticed nothing because not one of them contained a timing assertion.

WHAT THE REVIEW CLAIMED, AND WHAT A SECOND OBSERVER MEASURED. The review
reported a 2.1x latency regression, p50 0.95 ms at 4be4a16 to 2.01 ms at
e7412c2. The CAUSE it identified was real and is fixed: response shaping was
40 percent of the route, `_coerce_json` built an f-string field path at every
one of about 540 nodes to name a list that is empty on every healthy response,
and `_sigma_rows` built nine twelve-field dictionaries per request in order to
publish an empty list and two scalars. Removing both is worth a measured 18 to
19 percent at the latency floor, A/B in one process, interleaved: 15 to 18 percent at the
p50 and 10 to 15 percent at the floor on the fully merged tree, and 18 to 19
percent before seven other agents' round 2 work landed in the same route.

The 2.1x figure itself is NOT supported by a second observer and should not be
repeated as though it were. Measured on the development machine at 704e372,
which is the same serving code the review graded: p50 1.01 ms idle, against
the reported 2.01. The same code on the same machine under load measured p50
2.03 to 2.50 ms and a floor of 1.69 to 1.85 ms, which is the reviewer's number
almost exactly. One machine, one observer, no calibration: the most likely
reading is that the "before" and "after" figures were taken under different
load. That is precisely what this file's machine factor exists to prevent, and
it is why the floor rather than the mean is the assertion.

HOW A TIMING TEST HERE AVOIDS BEING FLAKY. Three things, in order of how much
they matter.

1. The assertion is on the MINIMUM of many requests, not the mean or a high
   percentile. Load, a noisy neighbour on a shared runner and a garbage
   collection pause can only push a measurement UP, so the floor over a few
   hundred requests is the quantity that moves when the code gets slower and
   stays put when the machine is busy. A p50 budget is also asserted, three
   times looser, as a net for a regression that is slow on every request.
2. The budget is scaled by a measured MACHINE FACTOR rather than being an
   absolute number of milliseconds. `_reference_seconds()` times a fixed
   interpreter-bound loop; the budget is multiplied by how much slower that
   loop is here than on the machine the budgets were set on. This is not
   theoretical: during development this file's own reference loop measured
   0.0076 s on an idle machine and 0.0193 s on the same machine under load,
   and the route's floor moved 0.90 ms to 1.85 ms with it, which is 1.9x
   against the factor's 2.5x.
3. The warmup is explicit and generous, so the first-request bundle load,
   the import of the JSON encoder and the CPU's own ramp are all outside the
   measurement.

WHAT THE BUDGETS ARE WORTH. The floor budget is a little over twice the figure
measured when it was set, so it catches a doubling. It does NOT catch a 20
percent regression, and it is not meant to: a budget that tight on a laptop
and a shared CI runner at once does not exist, and the 15 percent win this
batch measured would itself have been invisible to it. That is the honest
limit of a timing assertion here, and it is why the two deterministic tests at
the bottom of this file exist: they pin the two fixes directly, cost no timing
at all, and cannot flake.
"""
from __future__ import annotations

import json
import statistics
import time

import pytest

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

# --------------------------------------------------------------------------
# The budgets, and the measurements they were set from.
# --------------------------------------------------------------------------

#: `_reference_seconds()` on the development machine, idle, 2026-11-18.
#: Python 3.14, Windows. Anchored on the FASTEST reading observed, 0.0076 s
#: over several runs, because a factor computed against a slow baseline would
#: silently widen every budget below. Re-measure when the budgets are next
#: revised, and say on what.
REFERENCE_SECONDS = 0.0076

#: Never scale the budget DOWN on a faster machine: a fast machine gets a
#: tighter effective budget than the one the numbers were set on, which would
#: turn a hardware upgrade into a test failure. And do not let an absurdly
#: slow reading disable the test altogether.
MACHINE_FACTOR_CAP = 6.0

#: Measured floor over 300 requests after warmup, on the machine above: 0.919
#: to 0.924 ms across runs, with every fix in this batch and every other
#: agent's work in the tree. The budget is well over 2x that, so it catches a
#: doubling and tolerates ordinary variation.
#:
#: It was 2.0 against a floor of 0.84 to 0.91 before this tree merged seven
#: other agents' work, which added the warnings array, the player-layer block,
#: the rest disclosure, the holdout uncertainty and the calibration block. The
#: route does more now and the budget says so, which is the mechanism working.
PREDICT_FLOOR_BUDGET_MS = 2.2

#: Measured p50 over the same runs: 1.03 to 1.07 ms idle, and 2.03 to 2.50 ms
#: on the same machine under load, which is what the factor is for. The budget
#: is loose because a percentile on a shared runner is a noisy statistic and
#: this assertion exists only to catch a regression that is slow on EVERY
#: request; the floor above is the tight one.
PREDICT_P50_BUDGET_MS = 4.5

#: Measured body, compact JSON, DEN at home to BOS with no overrides:
#: 18,173 bytes. The reviewer measured 9.4 KB at 4be4a16 and 13.4 KB at
#: e7412c2, a 43 percent growth nothing had an opinion about; it has roughly
#: doubled again since, and this is the first number that will object.
#: 19,500 is about 7 percent of headroom: a new field is fine, another 40
#: percent is not, and raising this is meant to be a decision somebody writes
#: down.
#:
#: Where the growth went, so the next person to raise it knows what they are
#: raising it past. About 4 KB of it is other agents' round 2 work, all of it
#: load bearing: the always-present `warnings` array, the `player_layer` block,
#: the rest disclosure (raw gap, clipped model input and the reason), the
#: holdout standard errors and the calibration block. About 1.8 KB is this
#: batch: `effective_gs36` and the reconciliation table the Players tab needs
#: to add up (F7), and `state_age_days`, `bundle_format`, `data_warnings`,
#: `format_warnings` and `data_provenance`, which are what the running process
#: knows about itself and reached no route before. Both of mine were trimmed
#: before the number moved: the provenance notes are one sentence each and the
#: per-table prose went from 230 characters to 100. The fat left is the
#: `explanation` block, not these.
PREDICT_BODY_BUDGET_BYTES = 19500

#: Requests timed, and requests thrown away first.
SAMPLES = 300
WARMUP = 60


def _reference_work():
    """A fixed interpreter-bound loop. No imports, no allocation to speak of."""
    total = 0
    for i in range(200000):
        total += i * i % 7
    return total


def _reference_seconds(reps=7):
    """The best of `reps` runs of the reference loop. Best, not mean: the same
    argument as for the latency floor."""
    best = None
    for _ in range(reps):
        t0 = time.perf_counter()
        _reference_work()
        dt = time.perf_counter() - t0
        if best is None or dt < best:
            best = dt
    return best


def _machine_factor():
    return min(MACHINE_FACTOR_CAP,
               max(1.0, _reference_seconds() / REFERENCE_SECONDS))


@pytest.fixture()
def client():
    app_module.app.config.update(TESTING=True)
    return app_module.app.test_client()


def _timed_predict(client, body, n=SAMPLES, warmup=WARMUP):
    """(sorted millisecond timings, last response body) for n POSTs."""
    for _ in range(warmup):
        client.post("/api/predict", json=body)
    times = []
    payload = b""
    for _ in range(n):
        t0 = time.perf_counter()
        resp = client.post("/api/predict", json=body)
        times.append((time.perf_counter() - t0) * 1000.0)
        assert resp.status_code == 200, resp.get_data(as_text=True)[:300]
        payload = resp.get_data()
    times.sort()
    return times, payload


# --------------------------------------------------------------------------
# The budgets.
# --------------------------------------------------------------------------

@needs_app
@needs_bundle
def test_predict_stays_inside_its_latency_budget(client):
    factor = _machine_factor()
    times, _ = _timed_predict(client, {"homeTeam": "DEN", "awayTeam": "BOS"})
    floor = times[0]
    p50 = times[len(times) // 2]
    p95 = times[int(0.95 * len(times))]
    detail = ("floor %.3f ms, p50 %.3f ms, p95 %.3f ms, mean %.3f ms over %d "
              "requests; machine factor %.2f against a reference of %.4f s"
              % (floor, p50, p95, statistics.mean(times), len(times), factor,
                 REFERENCE_SECONDS))

    assert floor <= PREDICT_FLOOR_BUDGET_MS * factor, (
        "POST /api/predict is over its floor budget of %.2f ms: %s. The floor "
        "is the statistic load cannot inflate, so this is the route getting "
        "slower, not the machine getting busier. If the slowdown is wanted, "
        "raise PREDICT_FLOOR_BUDGET_MS and say in the commit what was bought "
        "with it." % (PREDICT_FLOOR_BUDGET_MS * factor, detail))

    assert p50 <= PREDICT_P50_BUDGET_MS * factor, (
        "POST /api/predict is over its p50 budget of %.2f ms: %s"
        % (PREDICT_P50_BUDGET_MS * factor, detail))


@needs_app
@needs_bundle
def test_predict_stays_inside_its_response_size_budget(client):
    resp = client.post("/api/predict",
                       json={"homeTeam": "DEN", "awayTeam": "BOS"})
    assert resp.status_code == 200
    size = len(resp.get_data())
    assert size <= PREDICT_BODY_BUDGET_BYTES, (
        "the /api/predict body is %d bytes against a budget of %d. The body "
        "grew 43 percent between review rounds with no ceiling anywhere, "
        "which is what this number is for. Raise it deliberately or send less."
        % (size, PREDICT_BODY_BUDGET_BYTES))


@needs_app
@needs_bundle
def test_a_marked_out_roster_does_not_blow_the_budget(client):
    """The expensive path: overrides, and the extrapolation block populated."""
    factor = _machine_factor()
    body = client.post("/api/predict",
                       json={"homeTeam": "DEN", "awayTeam": "BOS"}).get_json()
    ids = [p["person_id"] for p in body["players"]
           if p["side"] == "home" and p["person_id"] is not None][:4]
    times, payload = _timed_predict(
        client, {"homeTeam": "DEN", "awayTeam": "BOS",
                 "overrides": {"homeUnavailable": ids}},
        n=120, warmup=30)
    # Four players out populates `extrapolation.features`, so this path really
    # does build the rows the healthy path no longer builds.
    assert times[0] <= PREDICT_FLOOR_BUDGET_MS * 1.5 * factor, (
        "four mark-outs cost %.3f ms at the floor against a budget of %.2f"
        % (times[0], PREDICT_FLOOR_BUDGET_MS * 1.5 * factor))
    assert len(payload) <= PREDICT_BODY_BUDGET_BYTES * 1.4, (
        "the marked-out body is %d bytes" % len(payload))


# --------------------------------------------------------------------------
# The deterministic half. No timing, so these cannot flake, and they pin the
# two specific fixes rather than their consequence.
# --------------------------------------------------------------------------

@needs_app
def test_coerce_json_builds_no_field_path_on_a_healthy_payload(monkeypatch):
    """_coerce_json used to build an f-string path at EVERY node.

    483 nodes a request, measured at 221 microseconds and 31 percent of the
    route, to name a field list that is empty on every healthy response. The
    path is now built only for a value that is actually nulled.
    """
    # Patched on the module that OWNS the function, not on api.app, which only
    # re-exports it: `_coerce_node` resolves `_trail_path` in its own globals.
    from nba.api.routes import shaping

    calls = []
    real = shaping._trail_path
    monkeypatch.setattr(shaping, "_trail_path",
                        lambda trail: calls.append(list(trail)) or real(trail))

    clean, nulled = app_module._coerce_json(
        {"a": 1.5, "b": {"c": [1, 2.0, "x", True, None]}, "d": [{"e": 0.25}]})
    assert nulled == []
    assert calls == [], (
        "a path was built for a payload with nothing to null: " + repr(calls))

    # And it is still built, correctly, when there is something to name.
    clean, nulled = app_module._coerce_json(
        {"a": 1.5, "b": {"c": [1.0, float("nan")]}})
    assert nulled == ["b.c[1]"]
    assert clean["b"]["c"] == [1.0, None]
    assert len(calls) == 1


@needs_app
def test_coerce_json_still_names_every_shape_of_nulled_field():
    """The laziness must not cost the paths their accuracy."""
    clean, nulled = app_module._coerce_json({
        "top": float("inf"),
        "nest": {"deep": {"x": float("-inf")}},
        "arr": [1.0, {"y": float("nan")}, [float("nan")]],
    })
    assert sorted(nulled) == ["arr[1].y", "arr[2][0]", "nest.deep.x", "top"]
    assert clean["top"] is None
    assert clean["nest"]["deep"]["x"] is None

    # A bare scalar at the root, and an explicit prefix, both still work.
    assert app_module._coerce_json(float("nan"))[1] == ["<root>"]
    assert app_module._coerce_json(float("nan"), "prefix")[1] == ["prefix"]


@needs_app
@needs_bundle
def test_the_extrapolation_block_builds_no_rows_when_nothing_is_out_of_support():
    """_sigma_rows built nine twelve-field rows on every request to publish an
    empty `features` list and two scalars."""
    # Patched on the module that owns it, for the same reason as above.
    from nba.api.routes import support

    b = app_module.get_bundle()
    calls = []
    real = support._sigma_row

    def counting(entry, spec, thr):
        calls.append(entry[0])
        return real(entry, spec, thr)

    support._sigma_row = counting
    try:
        with app_module.app.test_client() as client:
            body = client.post("/api/predict",
                               json={"homeTeam": "DEN", "awayTeam": "BOS"}).get_json()
    finally:
        support._sigma_row = real
    assert support._sigma_row is real, "the patch was not restored"

    ext = body["extrapolation"]
    assert ext["is_extrapolated"] is False
    assert ext["features"] == []
    assert calls == [], (
        "rows were built for features that are not out of support: " + repr(calls))
    # The two scalars the healthy response does publish are still there.
    assert ext["max_abs_sigma"] is not None
    assert ext["max_abs_sigma_feature"] in b.spec.names


@needs_app
@needs_bundle
def test_the_extrapolation_block_still_describes_a_real_excursion():
    """The gating must not cost an out-of-support request its report."""
    with app_module.app.test_client() as client:
        body = client.post("/api/predict",
                           json={"homeTeam": "DEN", "awayTeam": "BOS"}).get_json()
        ids = [p["person_id"] for p in body["players"]
               if p["side"] == "home" and p["person_id"] is not None][:4]
        out = client.post("/api/predict",
                          json={"homeTeam": "DEN", "awayTeam": "BOS",
                                "overrides": {"homeUnavailable": ids}}).get_json()

    ext = out["extrapolation"]
    assert ext["is_extrapolated"] is True, json.dumps(ext)[:400]
    assert ext["features"], "an extrapolating request published no rows"
    for row in ext["features"]:
        assert row["abs_sigma"] > ext["threshold_sigma"]
        for key in ("name", "group", "description", "value", "training_mean",
                    "training_sd", "sigma", "sigma_past_threshold",
                    "direction", "in_support_range"):
            assert key in row, "a published row lost the field " + key
    # The worst feature is one of the published ones, as it was before.
    assert ext["max_abs_sigma_feature"] == ext["features"][0]["name"]
