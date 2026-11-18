# Review 07: API and backend engineering, round 2

Reviewer lens: backend engineer. Scope: `Back-End/api/app.py`, `Back-End/nba/api/bundle.py`,
`Back-End/nba/features/state_store.py`, `Back-End/nba/features/state.py` and the serving path
they call. Commit e7412c2 on `main`. Date 2026-11-19. Round 1 reviewed 4be4a16 and graded 5.5.

Everything below was produced by driving the real app against the live bundle
`20261118T162425Z_c08071d`, both through the Flask test client and through a real
`waitress-serve` process on port 5057, which I started and stopped. No file in the repository
was created, modified, moved or deleted except this report.

## Grade: 7.5/10 (round 1: 5.5)

Every defect that held this at 5.5 is closed, and I verified each one by reproducing my round 1
probe rather than by reading a commit message. The bare `NaN` body is gone: 870 ordered matchups
and all 30 full-roster mark-outs parse under a strict `json.loads` with `parse_constant` raising,
with zero bare tokens. The degenerate roster is a typed 422 for all 30 teams, not just the six
reachable through the UI. All 27 malformed request shapes I could invent come back as typed JSON
4xx, and I could not produce a single `text/html` response from any route, status or method,
including 404, 405, 413 and a forced 500. The startup contract is real: `api.app` imported from
`Back-End/` leaves `BUNDLE` set (`app.py:1966`), and the documented `waitress-serve` command now
works because `waitress==3.0.2` is pinned and installed. Eight concurrent cold requests call
`load_current()` exactly once, measured, where round 1 measured eight. `StateBundle` normalises
every failure mode to `BundleError` and refuses a `CURRENT` pointer of `../..`. CORS is an
allowlist and it holds under waitress. Zero files are opened on the request path, still, which
remains the best structural property this service has. Round 1 had zero tests touching the API;
there are now 89 across four modules in a suite of 532 executed tests with 5 skips.

What holds it to 7.5 is four things I can reproduce in minutes. First, there is no request
logging of any kind: no `logging` import, no `after_request`, and the `request_id` reaches a log
only in the 500 handler, so under waitress (now the real entry point, and silent by default) a
production process keeps no record of any request it answered. Second, the `gameDate` branch is
the one branch with no test anywhere, and it is dishonest in three distinct ways: it reports the
clipped model input `rest_c` under the key `rest_days`, it labels the result `source: "measured"`
regardless, and it silently clamps a date earlier than the state and still calls it supplied and
measured. That is the exact honesty property batch 1 was built to establish, broken in the branch
nobody looked at. Third, `/api/coverage` lifts the interval numbers into its `summary` block but
drops the artifact's `verdict`, which is the refusal, so the one field that says "do not use
these intervals" is the one field the summary does not carry. Fourth,
`verify_bundled_feature_spec` exists, is tested, and is called by the replay harness, but the
serving loader never calls it, so the feature semantics check I asked for in round 1 is written
and unwired.

It is not higher because an API with no request log and an untested branch that prints a clipped
number as a measured fact is not yet an 8. It is not lower because the error taxonomy, startup
fail-fast, bundle failure normalisation, concurrency, request bounds, CORS and API test coverage
are all genuinely finished, and I checked each of them myself.

### What would raise this by 1 point

- One structured log line per request, to stdout, carrying method, path, status, duration and a
  `request_id` minted once per request in a `before_request` hook onto `flask.g`, with `_err`
  (`app.py:424`) reading it instead of minting a fresh one. Checkable: a request to
  `/api/predict` produces exactly one line containing the same id the body carries.
- The `gameDate` branch made honest and tested: report the real unclipped gap from
  `state.display["rest_days"]` (`state_store.py:777`) under `rest_days`, keep `rest_c` under its
  own name, and either reject a `gameDate` earlier than `state_as_of` with a typed 400 or report
  `game_date_clamped: true` with the requested value. Checkable: `gameDate: "2026-11-19"` reports
  347 rest days and not 6.0; `gameDate: "1900-01-01"` does not answer `source: "measured"` with
  `rest_days: 0.0`.
- `_COVERAGE_FIELDS` (`app.py:1744`) recognises `verdict` and `decision`, and `summary` carries a
  boolean that is false for this bundle. Checkable: `GET /api/coverage` has
  `summary.validated is False` or an explicit `summary.decision == "neither"`.
- `StateBundle._load` calls `verify_bundled_feature_spec(d, self.spec)` (`state_store.py:678`).
  Checkable: editing a `prior`, `lo`, `hi` or `null_policy` in `nba/features/spec.py` makes
  `import api.app` raise.

### What would raise this by 3 points

- Everything above, plus:
- `/api/health` reports `bundle_format_used`, `format_warnings` and `data_warnings`
  (`bundle.py:355, 364, 381`), which today are printed to stdout at load and reachable from no
  route. Checkable: a bundle loaded from pickles reports the unverified-format warning over HTTP.
- A `create_app(bundle=None)` factory with `app = create_app()` at module scope, an
  `Back-End/api/__init__.py`, and the `sys.path.insert` at `app.py:97` removed. Checkable:
  `import api.app` succeeds from the repository root, and a test builds an app on a deliberately
  broken bundle without monkeypatching module globals.
- A checked-in JSON Schema for the `/api/predict` body plus a golden response fixture for one
  fixed matchup, asserted in `tests/test_api_contract.py`. Checkable: renaming any key the front
  end reads fails a backend test.
- `POST /api/admin/reload`, loopback or shared-secret gated, that loads and validates a new
  bundle into a local variable and only then swaps the global under `_BUNDLE_LOCK`, returning the
  old and new `build_id`. Checkable: a bad new `CURRENT` leaves the old bundle serving.
- `PICK_STRENGTH_BANDS` and `TOSS_UP_HALF_WIDTH` (`app.py:515, 520`) moved into `nba/config.py`,
  and the `hold.get("always_home", 0.55)` fallback at `app.py:1257` deleted in favour of a
  `BundleError` at load. Checkable: a bundle whose `metrics.json` lacks `always_home` refuses to
  start rather than shifting every baseline distance by 0.003.
- `state_age_days` and a `staleness` enum in the `/api/predict` `meta` block, not only in
  `/api/health`. Checkable: the predict response reports the number a client needs to warn the
  user, without parsing a date out of a sentence.

## Round 1 findings, re-checked

Verdicts use the narrowed form where the round 1 skeptic narrowed my claim.

| Finding | Section | Verdict | Evidence |
| --- | --- | --- | --- |
| Reachable user action returns HTTP 200 with invalid JSON | Urgent (narrowed to should fix) | **Fixed** | `app.py:168` sets `app.json.allow_nan = False`; `_coerce_json` (`app.py:380`) nulls every non-finite and names it in `data_quality`. I re-ran the exact round 1 probe: all 30 teams with every listed `person_id` marked out, plus all 870 ordered matchups, parse under `json.loads(raw, parse_constant=raise)` with zero bare `NaN` or `Infinity` tokens. The six teams named in round 1 (`atl`, `den`, `hou`, `mem`, `min`, `sac`) now return 422. |
| Empty rotation silently imputed to league parity | Urgent (narrowed to should fix) | **Fixed** | `_rotation_problem` (`app.py:746`) sums `PlayerSlot.weight` and returns a message when the total is zero; `_predict_payload` (`app.py:1194-1197`) raises `ApiError("RosterUnavailable", ..., 422)`. Measured: marking out the full bundle roster returns 422 for all 30 teams, including the 24 that round 1 could only reach with a crafted request. Separately `RosterState.aggregates` (`state.py:107-121`) now conserves minutes, so the all-out case is replacement-level rather than NaN. |
| Ten malformed request bodies return an HTML 500 | Urgent (narrowed to should fix) | **Fixed** | `_as_object` (`app.py:652`), `_person_id` (`app.py:661`), `_out_list` (`app.py:676`) and `_game_date` (`app.py:687`) validate before pandas; handlers registered at `app.py:441, 448, 457, 465, 474`. All 14 shapes from round 1 plus 13 more I added return typed JSON 400/404/413. I could not produce a `text/html` body from any route. |
| Startup fail-fast does not run under the production entry point | Should fix | **Fixed** | `validate_bundle_at_startup()` is called at module scope (`app.py:1966`). `import api.app` from `Back-End/` leaves `BUNDLE` not None. Verified end to end: `waitress-serve --listen=127.0.0.1:5057 api.app:app` started, served `/api/health` 200 in 4.3ms and `/api/predict` 200 in 4.0ms. |
| `StateBundle` raises non-`BundleError` exceptions | Should fix | **Fixed** | `__init__` wraps `_load` in `_LOAD_FAILURES` (`bundle.py:334`) and validates the pointer against `BUILD_ID_RE` first (`bundle.py:324`). Measured on the real artifact tree: the incomplete `20260908T201337Z_53ec040` yields `BundleError`, so does `20260908T201405Z_53ec040` (feature count 10 against 9), and so do `../..`, `..\..`, `a/b`, `""`, `"  "` and `nope`. With a synthetic `BUNDLE_ERROR` set, all six GET routes and both POST routes return 503 `ModelNotLoaded` as JSON. |
| Zero tests exercise the API | Should fix | **Fixed** | `tests/test_api_contract.py` (27 tests), `test_api_hardening.py` (22), `test_api_batch.py` (26), `test_health_contract.py` (14). `test_api_contract.py:306` asserts the documented shape under a strict parse; `:474` pins the degenerate 422; `:519` sweeps many matchups. Full suite: 532 executed, 532 passed, 5 skipped, all five on the absent legacy pickle bundle. |
| Global `BUNDLE` lazily initialised with no lock | Should fix | **Fixed** | Double-checked locking at `app.py:247-272` with `_BUNDLE_LOCK` (`app.py:203`) and a testable `BUNDLE_LOAD_ATTEMPTS` counter. Measured: `reset_bundle_cache()` then 8 concurrent `/api/health` threads gives `BUNDLE_LOAD_ATTEMPTS == 1`. Round 1 measured 8. |
| `waitress` documented but neither installed nor declared | Should fix | **Partly** | `config/requirements.txt:20` pins `waitress==3.0.2` and `find_spec("waitress")` resolves in `.venv`. But `api/` still has no `__init__.py` and `app.py:97` still mutates `sys.path`, so `api.app:app` resolves only when the process starts in `Back-End/`, and no document states that: `Back-End/README.md:66-69` documents `python api\app.py` only, and the waitress line lives solely in the `app.py:13-16` docstring. There is still no `scripts/serve.py`. |
| CORS reflects any origin | Should fix | **Fixed** | Allowlist at `app.py:139-166`, `supports_credentials=False`, overridable by `NBA_API_CORS_ORIGINS`. Measured through the test client and through real waitress: `Origin: https://evil.example` gets no `Access-Control-Allow-Origin` on preflight or on POST; `http://localhost:3000` gets it. |
| No request size or overrides length limit | Should fix | **Fixed** | `MAX_CONTENT_BYTES = 64 * 1024` (`app.py:124-125`), `MAX_UNAVAILABLE_PER_SIDE = 40` (`app.py:171`) enforced in `_out_list` (`app.py:676`), and `_reject_oversized_body` (`app.py:780`) decides on `Content-Length` before the bundle check. Measured: a 200KB body returns 413 JSON, and 413 while the bundle is cold still returns 413 rather than 503. A 41-element array returns 400. |
| 404 and 405 escape as HTML | Should fix | **Fixed** | `app.py:441, 448`. Measured: `GET /api/predict` 405, `DELETE /api/predict` 405, `GET /api/nope` 404, `POST /api/health` 405, `PUT /api/predict/batch` 405, all `application/json` with an `error.code`. The 405 body names the allowed methods, and `/` lists methods per route (`app.py:1944-1962`). |
| Fail-fast validates feature names only, not feature semantics | Should fix | **Partly** | The metadata half landed: `bundle.py:404-418` requires nine metadata keys and asserts `scaler_mean`, `scaler_scale` and `coefficients` cover exactly the spec names, which closes the `contributions()` KeyError path I flagged. The semantics half did not. `feature_spec.json` is written by `run_training.py:272` and sits in the bundle; `verify_bundled_feature_spec` exists at `state_store.py:678` and is called by `nba/replay/harness.py:208`; `bundle.py` never calls it. `spec_hash` is still `sha256("|".join(spec.names))` (`run_training.py:322`) and is verified nowhere, while `docs/ARCHITECTURE_PLAN.md:301` still promises "the spec hash matches metadata.json" at startup. |
| `request_id` is minted and then thrown away | Nice to fix | **Partly** | `_handle_unexpected` (`app.py:475`) now prints the id with the traceback, so a 500 is traceable. Everything else is unchanged: `_err` (`app.py:424`) still mints a fresh `uuid4().hex[:12]` per error with no log and no correlation, and the success payload's `meta` block carries no id (measured keys: `baseline_always_home`, `build_id`, `feature_count`, `holdout`, `model`, `regular_season_only`, `state_as_of`, `train_window`). |
| No request logging at all | Nice to fix | **Open** | No `import logging`, no `app.logger` call and no `after_request` anywhere in `app.py` (grepped). The only `before_request` is the 413 guard at `app.py:779`. Confirmed under real waitress: five requests produced one line of output, `INFO:waitress:Serving on http://127.0.0.1:5057`, and nothing else. |
| Non-integer and unknown player ids silently coerced or ignored | Nice to fix | **Partly** | The coercion is fixed: `_person_id` (`app.py:661`) rejects bools, non-integral floats and non-digit strings, so `[1.5]`, `["abc"]`, `[null]` and `[{"x":1}]` are all typed 400. The silence is not: `homeUnavailable: [999999999]` still returns 200 having marked out nobody, and there is still no `overrides_applied` block in `meta` saying which ids resolved and which were ignored. Note `_person_id` also accepts a digit string, so `"123"` is accepted by a validator whose own error text says ids must be integers. |
| `_confidence` thresholds and the baseline fallback are unexplained literals | Nice to fix | **Partly** | The tiering was rebuilt and is now documented in place with the reasoning (`app.py:508-522`), and it is pinned by `test_api_contract.py:144-188`. But the four literals still live in `app.py`, not in `nba/config.py` beside the project's other tunables, and `fold_base = hold.get("always_home", 0.55)` at `app.py:1257` still hardcodes a fallback that differs from the bundle's measured 0.553. |
| API-served prose contains em dashes | Nice to fix | **Fixed** | Grepped `Back-End/nba/explain/narrative.py` for U+2014: no hits. |
| `/api/health` reports healthy without proving it can predict | Improvement | **Fixed** | `_probe_record` (`app.py:873`) runs a fixed matchup through the same `_predict_payload` and grades five named checks; result cached per `build_id` with `?probe=fresh` to force. Measured: patching `_predict_payload` to raise gives 503 with `status: "unhealthy"`, `model_can_predict: false`, `error.code: "ModelProbeFailed"` and the reason in the body; restoring it gives 200 `healthy`. `state_age_days` is reported as a number. |
| Expose staleness as a first-class field | Improvement | **Partly** | `/api/health` reports `state_age_days` (`app.py:997`). The `/api/predict` `meta` block, which is where my round 1 finding located the need, still carries only `state_as_of` and the prose limitation. No `staleness` enum anywhere. |
| Skip the planned LRU cache, and record why | Improvement | **Open** | `docs/ARCHITECTURE_PLAN.md:301` still reads "Add an LRU capped at 2,000 entries ... Target p50 under 15ms" with no note that it was measured unnecessary. There is still no cache, which is correct: I measured p50 2.5ms and p95 4.4ms over all 870 matchups in process, and 4.0ms for one predict over real HTTP through waitress. |
| Keep the fuzzy branch in `resolve` or delete it, but decide deliberately | Improvement | **Open** | `bundle.py:484-486` still returns the first dict-order suffix match, and the condition grew a redundant `or key == s` arm that the exact-match check two lines above already covers. No test records a decision either way. |
| Register routes through a factory | Improvement | **Open** | No `create_app` in `app.py` (grepped). `app` is still a module-level singleton, `sys.path.insert` is still at `app.py:97`, and `Back-End/api/` still contains only `app.py` and `__pycache__`. Confirmed behaviourally: `import api.app` succeeds from `Back-End/` and fails with `ModuleNotFoundError: No module named 'api'` from the repository root. |
| A bundle reload endpoint | New thing | **Partly** | `reset_bundle_cache()` (`app.py:230`) now exists and is the right primitive, and `_BUNDLE_LOCK` is in place, but no route calls it. `grep` for `admin/reload` in `app.py`: no hits. A running server still never notices a `CURRENT` flip. |
| A contract test that the front-end response shape cannot drift | New thing | **Partly** | `test_api_contract.py:306` asserts the top-level keys, the probability invariants and the pick-strength agreement, which is real protection and more than round 1 had. There is still no JSON Schema and no golden predict-response fixture: `tests/fixtures/` holds only `serving_parity_golden.json`, which pins the bundle format, not the HTTP body. |
| A `/api/predict/batch` route, or a decision not to have one | New thing | **Fixed** | `app.py:1591` with `MAX_BATCH_MATCHUPS = 32`, per-item typed errors and every item routed through the same `_predict_payload`. Measured: a mixed batch of five returns 200 with `ok_count` 2 and per-item `UnknownTeam`, `BadRequest`, `BadRequest`; 32 items return 200; 33 return 400 `BatchTooLarge`. |

## Regressions

### The `gameDate` branch claims the schedule was measured and then prints numbers that are not

- What: supplying `gameDate` flips `schedule.assumed` to false, `schedule.source` to `"measured"`
  and the note to "Rest and back-to-backs are derived from a real game date", after which
  `matchup.<side>.rest_days` and `.is_back_to_back` are printed as facts. Three things are wrong
  with those facts.
  1. `rest_days` is not rest days. `_side_block` (`app.py:1104`) emits `_num(st.rest_c)`, and
     `rest_c` is the model input clipped to `[config.REST_CLIP_LO, config.REST_CLIP_HI]` =
     `[0.0, 6.0]` by `derive_rest` (`state_store.py:175`). The real unclipped gap is computed in
     the same function as `rest_days` and stored at `state_store.py:777`, and `app.py` discards
     it. Measured on `den` at home to `lal`: `gameDate: "2025-12-20"` reports `rest_days: 6.0`
     when the true gap is 13 days, and `gameDate: "2026-11-19"` reports `rest_days: 6.0` when the
     true gap is 347 days. `_evidence_for` (`app.py:1088`) repeats the same value as
     `home_rest` and `away_rest`.
  2. A `gameDate` earlier than the state is silently replaced. `_game_date` returns
     `floor_ts if gd < floor_ts else gd` (`app.py:697`). Measured: `gameDate: "1900-01-01"`
     answers 200 with `matchup.game_date: "2025-12-07 14:30:00"`, `game_date_supplied: true`,
     `schedule.source: "measured"`, `rest_days: 0.0` and `is_back_to_back: true` for both sides.
     Nothing in the body says the requested date was discarded. A caller cannot tell a clamp from
     an answer.
  3. The claim "measured" is unqualified even though rest here is derived from each team's last
     game in a frozen snapshot, not from a schedule. Every team's `last_game_date` is between
     2025-12-05 and 2025-12-07, so for any `gameDate` more than six days past the snapshot both
     sides clip to 6.0 and the differential is identically zero. Measured on `den` at home to
     `lal`: p is 0.7009 for 2026-11-19, 2030-01-01, 2200-01-01 and 1900-01-01 alike. Rest does
     carry signal for pairs whose last games differ (`den` at home to `ind` moves 0.7824 at
     2025-12-08 against 0.8352 at 2025-12-20), so this is a narrowing of the claim, not a
     dismissal: the number is informative near the snapshot and inert away from it, and the
     response says "measured" in both cases.
- Where: `Back-End/api/app.py:697`, `:1104-1106`, `:1163-1165`, `:1339-1346`;
  `Back-End/nba/features/state_store.py:175, 777`
- Why it matters: this is a regression of the exact property batch 1's F1 fix was built to
  establish. Round 1 the server hardcoded `rest_c = 2.0` and the UI printed the placeholder as
  fact, which was the fix-now item. The fix correctly taught the assumed branch to withhold the
  number (`app.py:1104`, verified: `rest_days` is null when assumed, and
  `test_api_contract.py:343` pins it). It then opened a second branch that asserts a measurement,
  and that branch prints a clipped value under a name that promises an unclipped one, accepts a
  date it does not use, and never qualifies the claim. The front end does not send `gameDate`, so
  the cost falls on any other consumer and on whoever next wires a real schedule and believes
  this field.
- Why it survived: there is no test anywhere that sends a well-formed `gameDate`. Grepping
  `Back-End/tests/` for `gameDate` returns only malformed-input cases
  (`test_api_batch.py:132`, `test_api_contract.py:446`) and unrelated CSV column names.
  `test_assumed_schedule_is_never_presented_as_fact` (`test_api_contract.py:343`) exercises only
  the assumed branch, and the one assertion about measured values is
  `blk["rest_assumed"] == assumed`, which is satisfied by a wrong number.
- Fix: in `_side_block`, read `st.display["rest_days"]` for the `rest_days` key and report
  `rest_c` separately as `rest_days_clipped` or `rest_model_input`, with the clip band named. In
  `_game_date`, either raise `RequestInvalid` when `gd < floor_ts` or keep the clamp and add
  `game_date_clamped: true` plus `game_date_requested` to the `matchup` block. Soften
  `schedule.source` to `derived_from_last_played_game` and say in the note that the gap is to each
  team's last game in the snapshot, not to a scheduled fixture. Add tests that send a real
  `gameDate` and assert the reported gap equals the calendar difference, that a pre-state date is
  refused or flagged, and that `rest_days` is never the clip bound when the true gap exceeds it.

### `/api/coverage` lifts the interval numbers into its summary and drops the refusal

- What: `_COVERAGE_FIELDS["validated"]` (`app.py:1753`) recognises the spellings `validated`,
  `gate_passed`, `passes`, `ok` and `coverage_ok`. The artifact this bundle actually ships,
  `probability_intervals.json`, records its decision under `verdict`, as
  `{"accept_floor": 0.9, "decision": "neither", ...}`. Measured on `GET /api/coverage`:
  `available: true`, `summary.nominal_level: 0.95`, `summary.buckets` populated with the full
  seven-bucket table and `summary.observed_coverage` populated with the measurement blob, while
  `summary.validated` is `null`.
- Where: `Back-End/api/app.py:1744-1755`, consumed by `_artifact_summary` (`app.py:1803`) and
  `_artifact_response` (`app.py:1840`)
- Why it matters: the route's own `summary_note` tells a client that the summary exists so it need
  not know the producer's spelling, and the only field in that summary that matters here is the
  one it drops. The whole point of this artifact is a negative result: leave-one-season-out
  coverage of 0.857 against a nominal 0.95, so the intervals were refused. A client that renders
  `summary` gets a nominal level, a bucket table and an observed-coverage block with no signal
  that the thing was rejected, which is the single most misleading shape this payload could take.
  The raw `verdict` is present under `artifact`, so nothing is lost on the wire, but the summary
  is the part designed to be read without knowing the schema.
- Fix: add `verdict`, `decision`, `accepted` and `shipped` to the `validated` spellings, and
  normalise a `verdict` object to a boolean plus a canonical `decision` field, so
  `summary.validated` is `false` and `summary.decision` is `"neither"` for this bundle. Add a
  test that asserts a coverage artifact carrying a refusal reports it in `summary`.

### The loader's own warnings are reachable from no route

- What: `StateBundle` computes `format_warnings` (`bundle.py:355, 364`), `bundle_format_used`
  (`bundle.py:370, 378`), `data_warnings` (`bundle.py:381`) and `data_fingerprint`
  (`bundle.py:380`). Grepping `Back-End/api/app.py` for all four returns nothing: they are
  printed to stdout once at load and exposed by no endpoint.
- Where: `Back-End/nba/api/bundle.py:355-381`; absent from `Back-End/api/app.py`
- Why it matters: the two conditions these warnings describe are the two an operator most needs to
  know. "This bundle has no `model.json`, so it is being loaded from pickles, which carry no
  checksum" is a security-relevant statement about the running process, and I reproduced it: a
  `CURRENT` pointing at a pre-text-format build prints exactly that and then serves. "The data on
  disk is not the data this model was built from" is the entire purpose of the fingerprint. Both
  belong in `/api/health`, which already returns a `probe` block and a `policy` string, and
  neither is in it. Combined with the absence of request logging, a stdout line at process start
  is the only record, and it is lost under any supervisor that does not capture stdout.
- Fix: add a `bundle` block to the `/api/health` body carrying `format` (`json` or `pickle`),
  `format_warnings`, `data_warnings` and the fingerprint schema and delta pointer. Do not change
  `status` on either condition: both are provenance, not an inability to answer, and the existing
  comment at `app.py:948-957` already makes that argument for staleness.

## What I looked at

Read in full: `Back-End/api/app.py` (1976 lines), `Back-End/nba/api/bundle.py` (495),
`Back-End/nba/features/state.py` (154), `Back-End/config/requirements.txt`,
`Back-End/tests/test_api_contract.py:300-530`, the `test_api_hardening.py` test inventory,
`Back-End/README.md:50-75`.

Read in part: `Back-End/nba/features/state_store.py` (the rest derivation at 129-200, the
`feature_spec` verification at 577-690, `state_from_dict` at 691-781),
`Back-End/nba/bundle_format.py` (the envelope and checksum path),
`Back-End/nba/config.py` (the rest and replacement constants),
`Back-End/nba/replay/harness.py:200-215`, `Back-End/nba/train/run_training.py:272, 322`,
`docs/ARCHITECTURE_PLAN.md:301`, and `Front-End/src/lib/predictionFields.js:185-210` solely to
establish what the client does with `rest_days`.

Ran, all read-only: the full backend suite (`532 passed, 5 skipped in 367.76s`), and seven
purpose-written in-process probe scripts covering the strict-JSON sweep over all 870 ordered
matchups, every team's full roster and every team's twelve listed players marked out, 27 malformed
request bodies, five method and path errors, a 200KB body, CORS preflight and simple requests from
a hostile origin, eight-thread cold-start concurrency, a `builtins.open` spy over all seven
routes, twelve `StateBundle` construction failure modes including path-traversal pointers, a
synthetic `BUNDLE_ERROR` across every route, a forced health-probe failure and recovery, 400
random override subsets measuring the reconciliation residual, seven `gameDate` values including
pre-state and year-2200, and a real `waitress-serve` process on port 5057 which I started and
stopped.

Deliberately not covered: model quality, calibration, feature engineering, training protocol,
leak checks, front-end code quality, the data pipeline and the backtest methodology. Other
reviewers hold those. I ran no training and nothing that writes to `data/` or `artifacts/`.

## Strengths

### The serving path is one function, and the batch route proves it

- Where: `Back-End/api/app.py:1111` (`_predict_payload`), called from `app.py:1465` (single),
  `app.py:1631` (batch) and `app.py:908` (the health probe)
- What and why: three callers, one path. The batch route gets the team-code 404, the overrides
  type checks, the 40-per-side cap, the `gameDate` parse, the degenerate-roster 422, the
  out-of-support labelling and the fail-closed reconciliation gate by construction, and I verified
  it: a mixed five-item batch returned exactly the codes the single route returns for the same
  bodies. Health exercising the same function is the part most projects skip, and it means
  "healthy" is a statement about the code a user hits.
- Fix: none needed.

### Fail-closed reconciliation, and it does not misfire

- Where: `Back-End/api/app.py:1227-1250`, argued at `app.py:1452`
- What and why: refusing to serve a probability whose factor breakdown does not sum to it is the
  right call for this product, and the docstring argues it properly instead of asserting it. The
  risk with a 1e-6 gate is a spurious 503 on a legitimate request, so I stress-tested it: 400
  random home and away override subsets across random team pairs produced zero 503s and a worst
  observed residual of exactly 0.0. The gate is tight and it does not fire on anything a caller
  can send.
- Fix: none needed.

### Every bundle failure is a 503 with a code, and the pointer cannot escape

- Where: `Back-End/nba/api/bundle.py:324, 334`, `_LOAD_FAILURES` at `bundle.py:46-49`
- What and why: this was my sharpest round 1 operability finding and it is thoroughly closed.
  `BUILD_ID_RE` rejects `../..`, `..\..` and `a/b` before any path is joined, and nine exception
  classes are normalised. I pointed a constructor at every artifact directory on disk plus six
  junk ids and got a `BundleError` every time, never a bare `FileNotFoundError`. With a failure
  cached, all eight routes answer 503 `ModelNotLoaded` as JSON, and the failure is remembered
  rather than retried (`app.py:261-272`).
- Fix: none needed.

### Zero file IO on the request path, still

- Where: `Back-End/api/app.py:247-272`, `Back-End/nba/features/assemble.py`
- What and why: the single most valuable structural property of this service survived four
  batches, 19 agents and a complete rewrite of the file. I wrapped `builtins.open` with a
  recording spy and issued one request to each of the seven routes including the batch route:
  zero opens. The optional artifacts are parsed once at load into `b.extras`
  (`bundle.py:425-440`) rather than read per request, which is why `/api/track-record` and
  `/api/coverage` did not reintroduce it.
- Fix: none needed. This deserves the regression test it still does not have.

### Bounds are set where they can actually be enforced

- Where: `Back-End/api/app.py:124-125, 171, 179`, `app.py:780`
- What and why: the 64KB cap is checked on the declared `Content-Length` in `before_request`, so a
  20MB body is refused before it is read and before the bundle check, which is why a 413 against a
  cold server is a 413 and not a 503. I measured that case specifically. The per-side array cap
  bounds what the byte cap cannot, and the batch cap bounds the worst-case request. All three
  return the typed envelope.
- Fix: none needed.

## Urgent (fix now)

Nothing in this lane. I could not find a request that produces an unparseable body, an HTML
response, a wrong probability presented as calibrated, or a crash.

## Should fix

### There is no request logging, under the entry point that is now real

- What: `Back-End/api/app.py` has no `import logging`, no `app.logger` call and no
  `after_request` hook. The only `before_request` is the 413 guard (`app.py:779`). A `request_id`
  is minted fresh inside `_err` (`app.py:424`) for every error and is logged nowhere; the only id
  that reaches a log is the one `_handle_unexpected` prints with a traceback (`app.py:484-487`).
- Where: `Back-End/api/app.py:424, 475-487`; absence confirmed by grep across the file
- Why it matters: in round 1 this was a nice-to-fix because the only runnable configuration was
  the Flask dev server, which prints an access line per request. That is no longer true. Waitress
  is now installed, pinned and documented, and it logs no requests by default. I started it and
  issued five requests: the process emitted one line, `INFO:waitress:Serving on
  http://127.0.0.1:5057`, and nothing more. So the blessed way to run this service keeps no record
  of what it answered, how long it took, or how often it refused. A user reporting "I got
  request_id a1b2c3d4e5f6" still cannot be helped, and the 4xx rate, the 503 rate and the
  reconciliation failures the code is careful to detect are all invisible to the operator.
- Fix: mint the id once in a `before_request` hook onto `flask.g`, have `_err` and
  `_handle_unexpected` read it, add an `after_request` hook logging one line with method, path,
  status, duration in ms and the id, and configure `logging.basicConfig` at import so the format
  is the same under both entry points. Add the id to the `/api/predict` `meta` block so the
  string the user reads out loud exists on the server too.

### `feature_spec.json` is verified by the replay harness and not by the loader

- What: the serving loader checks the feature count and the ordered feature names
  (`bundle.py:395-403`) and now also the metadata key set and the scaler and coefficient key sets
  (`bundle.py:404-418`). It does not check the fields that change what the served vector
  contains: each `Feature` carries a `null_policy`, a `prior`, a `lo` and a `hi`, and
  `assemble.py` applies all four. Change `D_talent`'s `prior` from 0.0 to 5.0, or its clip from
  `(-15, 15)` to `(-30, 30)`, and every assertion in `bundle.py` still passes while the deployed
  model receives different inputs than it was trained on.
- Where: `Back-End/nba/api/bundle.py:395-418`; the check that exists and is not called is
  `Back-End/nba/features/state_store.py:678` (`verify_bundled_feature_spec`), called by
  `Back-End/nba/replay/harness.py:208`; `spec_hash` written at
  `Back-End/nba/train/run_training.py:322`
- Why it matters: this is the same train/serve skew class the rebuild exists to prevent, one level
  down from the one it does catch, and it is now a wiring gap rather than a design gap. The
  bundle carries `feature_spec.json` (`run_training.py:272`; present in
  `artifacts/20261118T162425Z_c08071d/`), the comparison function is written, documented and
  tested, and the offline harness uses it. The one process that answers users does not. Separately
  `spec_hash` is still `sha256` over the joined names only, so even verifying it would add nothing
  over the name comparison, while `docs/ARCHITECTURE_PLAN.md:301` still tells a reader that
  startup refuses to boot unless "the spec hash matches metadata.json".
- Fix: call `verify_bundled_feature_spec(d, self.spec)` from `StateBundle._load` immediately after
  the feature-name check, letting its `SpecMismatch` be normalised to `BundleError` by the
  existing wrapper. Widen `spec_hash` to hash `spec.to_json()` so the cheap check and the deep
  check agree, and correct or delete the plan's claim.

### There is no create_app, so the import path is position-dependent and undocumented

- What: `app` is a module-level singleton built after a `sys.path.insert`, `Back-End/api/` has no
  `__init__.py`, and there is no factory. Verified: `import api.app` succeeds from `Back-End/` and
  raises `ModuleNotFoundError: No module named 'api'` from the repository root.
  `Back-End/README.md:66-69` documents only `python api\app.py`; the `waitress-serve` command
  appears only in the `app.py:13-16` docstring, with no statement that it must be run from
  `Back-End/`, and there is still no `Back-End/scripts/serve.py`.
- Where: `Back-End/api/app.py:97`, `app.py:120`, `app.py:1966-1976`; `Back-End/README.md:62-75`
- Why it matters: the documented production command works now, which it did not in round 1, but
  only from one directory, and the one place a reader would look does not say so. A supervisor
  unit or a container `CMD` written from the docstring will fail in a way that looks like a
  missing dependency. The factory is also what a test needs in order to construct an app against a
  deliberately broken bundle without patching module globals, which is still the only way to reach
  those paths (`test_api_hardening.py:275-330` does exactly that patching).
- Fix: add `Back-End/api/__init__.py`, drop the `sys.path.insert` in favour of a minimal
  `Back-End/pyproject.toml` or an editable install, add `def create_app(bundle=None)` with
  `app = create_app()` at module scope, and document one blessed command with its working
  directory in `Back-End/README.md`.

### `Back-End/README.md` describes a requirements file that was replaced two batches ago

- What: `Back-End/README.md:57-61` reads "`config/requirements.txt` is still the pre-rebuild list
  and includes packages the maintained code does not import (xgboost, matplotlib, seaborn) ...
  Replacing that file with an accurate manifest is an open item." The file it describes no longer
  exists: `config/requirements.txt` is now a 20-line pinned serving manifest with six packages
  (`Flask`, `flask-cors`, `pandas`, `numpy`, `scikit-learn`, `waitress`) and no xgboost,
  matplotlib or seaborn, with training and dev split into `requirements-train.txt` and
  `requirements-dev.txt`.
- Where: `Back-End/README.md:57-61` against `Back-End/config/requirements.txt:15-20`
- Why it matters: this is the install instruction for the serving dependency set, and it tells a
  new operator that the manifest is wrong, that waitress is optional, and that fixing it is open
  work. All three statements are now false, and the second is the one that cost me a finding in
  round 1. `tests/test_docs_truth.py` audits only the top-level `README.md`'s metric figures
  (`test_docs_truth.py:25, 98-157`), so nothing checks this paragraph.
- Fix: rewrite the paragraph to describe the three pinned files and their split, and state that
  `requirements.txt` is the serving set and includes waitress. Consider extending
  `test_docs_truth.py` to assert that the packages `Back-End/README.md` names agree with the
  manifests, since the same drift will happen again.

## Nice to fix

### Unknown override ids are still accepted in silence

- What: `homeUnavailable: [999999999]` returns 200 having marked out nobody, with nothing in the
  body saying so. Measured. The only signal remains `players[].status`, which a caller must diff
  against its own request.
- Where: `Back-End/api/app.py:676` (`_out_list`), `app.py:1296-1308` (the `players` block)
- Why it matters: a client with a stale roster silently gets an unmodified prediction while
  believing it asked for a modified one. The validator is now strict about types and indifferent
  about resolution.
- Fix: add `"overrides_applied": {"home": [...], "away": [...], "ignored": [...]}` to the response
  `meta` block, resolved against the roster, and decide explicitly whether an unresolvable id is a
  400 or a reported no-op. Either is defensible; silence is not.

### The `always_home` fallback and the tier bands are still literals in `app.py`

- What: `fold_base = hold.get("always_home", 0.55)` (`app.py:1257`) silently substitutes 0.55 for
  the bundle's measured 0.553, shifting `baseline_distance` and `edge_over_baseline` by 0.3 points
  if the key ever goes missing. `PICK_STRENGTH_BANDS` and `TOSS_UP_HALF_WIDTH`
  (`app.py:515-520`) are now well documented in place but still live in the route module rather
  than beside the project's other tunables in `nba/config.py`.
- Where: `Back-End/api/app.py:515-520, 1257`
- Why it matters: `bundle.py:404-418` already insists that nine metadata keys exist. A metric the
  user-facing baseline comparison depends on deserves the same treatment rather than a silent
  default, and the bands drive user-facing language from a file nobody looks in for constants.
- Fix: require `metrics["holdout"]["always_home"]` at load and delete the default; move the four
  band literals into `nba/config.py` with the comment that is already written for them.

### `summary` on the two artifact routes is nearly the artifact

- What: `/api/coverage?include=summary` returns 12,357 bytes of a 26,990 byte artifact, because
  `summary.buckets` is 7,222 bytes and `summary.observed_coverage` 3,788. `/api/track-record`
  `summary.calibration` is 2,860 bytes. Measured.
- Where: `Back-End/api/app.py:1722-1755` (the field tables), `app.py:1803` (`_artifact_summary`)
- Why it matters: `_batch_summary`'s docstring states the principle correctly, that a summary
  exists so a caller does not walk the full payload. These two tables include whole nested
  structures under `buckets`, `calibration`, `biggest_misses` and `observed_coverage`, so
  `include=summary` saves about half the bytes and all of the convenience.
- Fix: split the field tables into scalar fields, which `summary` lifts, and structured fields,
  which stay in `artifact` and get a count and a presence flag in `summary` instead.

### `resolve`'s suffix branch is unexercised, non-deterministic and grew a redundant arm

- What: `bundle.py:484-486` iterates `_by_code` and returns the first entry where
  `key.endswith(" " + s) or key == s`. The `key == s` arm is dead, since the exact-match check two
  lines above already returned. The loop itself is unreachable from the only caller, `_resolve`
  (`app.py:435`), which passes a full name from `CODE_TO_NAME`. If the serving state ever held two
  franchises sharing a name suffix, the winner would be dict insertion order.
- Where: `Back-End/nba/api/bundle.py:478-487`
- Why it matters: the same observation as round 1, now with a redundant condition added, and still
  no test recording a decision either way.
- Fix: delete the loop, or collect all matches and return a hit only when exactly one exists,
  raising on ambiguity. Add the test either way.

### `_person_id` accepts a digit string from a validator that says it will not

- What: `_person_id` (`app.py:661-671`) rejects bools, non-integral floats, `None` and non-digit
  strings with "player ids must be integers", and then accepts `"123"` via
  `isinstance(x, str) and x.strip().isdigit()`.
- Where: `Back-End/api/app.py:669-670`
- Why it matters: a small inconsistency between the contract the error text states and the one the
  code enforces, in the function whose whole job is to be the contract. `"0123"` and `" 7 "` are
  also accepted.
- Fix: either reject strings and match the message, or keep the leniency and say so in the message
  and in the route documentation. Pick one deliberately.

## New things to add

### A bundle reload route, now that the primitive exists

- Where: `Back-End/api/app.py:230` (`reset_bundle_cache`), `app.py:203` (`_BUNDLE_LOCK`),
  `Back-End/scripts/refresh_state.py` (writes a new `CURRENT`)
- What and why: round 1 asked for this and the groundwork landed without the route.
  `reset_bundle_cache` forgets both the bundle and the probe, the lock is in place, and
  `validate_bundle_at_startup` already shows how to load and grade a bundle before trusting it. A
  running server still never notices a `CURRENT` flip, so after a refresh the operator must
  restart and nothing in a response says the user is looking at pre-refresh state.
- Fix: `POST /api/admin/reload` that calls `load_current()` into a local, runs the probe against
  it, and only then swaps the globals under `_BUNDLE_LOCK`, returning the old and new `build_id`
  and the probe record. Gate it on a shared secret from the environment or bind it to loopback,
  since it is the one state-changing route.

### A JSON Schema for the predict body and a golden response fixture

- Where: the boundary between `Back-End/api/app.py:1321-1407` and
  `Front-End/src/lib/predictionFields.js`
- What and why: `test_api_contract.py:306` pins the top-level keys and the probability invariants,
  which is real, but the payload is a large nested object and five front-end modules index into it
  by key. A renamed key three levels down is a blank panel with no failing test on either side.
  The `rest_days` defect in Regressions is a live example of a field whose name promises one thing
  and whose value is another, with both sides passing their own checks.
- Fix: check in a JSON Schema for the predict response, validate every response against it in
  `tests/test_api_contract.py`, and check in a golden body for one fixed matchup so a shape change
  shows up as a reviewable diff. `tests/fixtures/serving_parity_golden.json` is the pattern; this
  is the HTTP equivalent.

### A regression test for the zero-file-IO property

- Where: `Back-End/api/app.py` request path
- What and why: I have now measured this property twice, across a rewrite that took `app.py` from
  323 lines to 1976 and added four routes, and it is still the single most valuable structural
  guarantee this service makes. Nothing enforces it. The next route that reads a file per request
  will cost 0.6 seconds and no test will notice.
- Fix: a test that wraps `builtins.open` with a recording spy, issues one request to every
  registered route, and asserts zero opens. About fifteen lines, and it belongs next to
  `test_api_hardening.py:236`, which already proves the one-load property the same way.

### A response size bound on the batch route

- Where: `Back-End/api/app.py:1591-1680`
- What and why: the request is capped at 64KB and the batch at 32 items, but each item returns the
  full single-matchup payload. Measured: a 32-item batch returns 409,884 bytes from a request of
  about 1.5KB, a 270-fold amplification. On a loopback tool this is a sizing observation rather
  than an attack surface, but the route already computes a compact `summary` per item and has no
  way to ask for only that.
- Fix: accept `include=summary` on the batch route, as the artifact routes already do
  (`app.py:1836`), and document the full-payload size in the route note at `app.py:1936-1941` so a
  caller can choose.

## Notes for the next review

- The `gameDate` branch is the only reachable code path in this API with no test coverage of a
  well-formed input. If the regression above is fixed, re-check it by sending a real date and
  asserting the reported gap equals the calendar difference, and by sending a date before
  `state_as_of` and asserting the response either refuses or says it clamped. Do not trust
  `rest_assumed == assumed`: that assertion passes on a wrong number.
- My reconciliation stress test was 400 random override subsets with residual 0.0 throughout. If
  the Platt calibrator is ever refitted or replaced with anything non-logistic, re-run that sweep
  before trusting the 1e-6 gate, because a spurious `ModelIntegrity` 503 would take every
  prediction down and the gate is deliberately unforgiving.
- Latency: p50 2.5ms and p95 4.4ms over all 870 matchups through the test client, and 4.0ms for
  one predict and 4.3ms for one health over real HTTP through `waitress-serve`. The round 1
  numbers were 1.9ms and 2.9ms in process; the payload grew from about 9.4KB to 12.5KB, which
  accounts for most of it. Still an order of magnitude inside the plan's own 15ms target with no
  cache.
- Five suite skips, all on "no complete pickled bundle under artifacts/CURRENT". The pickle path
  in `bundle.py:363-375` is therefore the one loader branch the suite does not execute, and I
  reached it only by constructing `StateBundle("20260908T201337Z_53ec040")` by hand, where it
  printed the three warning lines and then failed on a missing `model.pkl`. Whoever retires that
  branch should retire the skips with it.
- `/api/model` serves the full coefficient vector and intercept to any allowlisted origin. That is
  a deliberate transparency feature and I am not flagging it, but it is worth stating once in
  `SECURITY.md` so a future deployment past loopback makes the decision knowingly.
- Cross-lane, for whoever holds docs: `docs/ARCHITECTURE_PLAN.md:301` still promises a startup
  spec-hash assertion that does not exist, a `create_app()` that does not exist, and an LRU cache
  that was measured unnecessary. Round 1 raised the LRU line and it is unchanged. The round 1
  Brier disagreement is resolved: the bundle, `/api/model` and the brief now all say 0.2144.

## Independent verification

An independent skeptic re-ran the three claims in the Regressions section above against the same
commit (e7412c2) and the same bundle (`20261118T162425Z_c08071d`), with the goal of refuting each
one. Verdicts, evidence and corrected severity follow. Nothing outside this section was altered.

### Claim 1: the `gameDate` branch claims the schedule was measured and then prints numbers that are not

**Verdict: Partly.** All three measured behaviours reproduce exactly. The "regression" framing does
not survive, and one of the three sub-defects is byte for byte the same code that shipped at
4be4a16.

What reproduced, through the Flask test client against the live bundle:

- `Back-End/api/app.py:1104` is `"rest_days": None if schedule_assumed else _num(st.rest_c)`, and
  `Back-End/nba/features/state_store.py:175` is
  `"rest_c": float(np.clip(gap, config.REST_CLIP_LO, config.REST_CLIP_HI))` with the band
  `[0.0, 6.0]` at `Back-End/nba/config.py:81-82`. The unclipped gap is kept at
  `Back-End/nba/features/state_store.py:779` (`"rest_days": rest["rest_days"]`) inside
  `TeamState.display` and the API never reads it. Measured on `den` at home to `lal`:
  `gameDate 2025-12-20` returns `rest_days 6.0` against a true gap of 13 days, and
  `gameDate 2026-11-19` returns `rest_days 6.0` against 347 days. `_evidence_for`
  (`Back-End/api/app.py:1069`, rest row at `:1089`) repeats `_num(home.rest_c)` as `home_rest`
  with `"assumed": False`.
- The clamp at `Back-End/api/app.py:697` reproduces. `gameDate 1900-01-01` answers 200 with
  `matchup.game_date 2025-12-07 14:30:00`, `game_date_supplied true`, `schedule.source measured`,
  `rest_days 0.0` and `is_back_to_back true` on both sides.
- The inertness reproduces. `den` at home to `lal` gives `p` 0.7009 at 2025-12-08, 2025-12-20,
  2026-11-19, 2030-01-01, 2200-01-01 and 1900-01-01 alike, while `den` at home to `ind` moves
  0.7824 at 2025-12-08 (home rest 1.0, away rest 3.0) against 0.8352 at 2025-12-20 (both clipped to
  6.0). The narrowing the reviewer offered is correct and it is the right narrowing.
- The test gap reproduces. `grep -rn gameDate Back-End/tests/` returns only
  `test_api_batch.py:132`, `test_api_batch.py:298` (a null), `test_api_contract.py:449` and
  unrelated CSV column names. `test_assumed_schedule_is_never_presented_as_fact`
  (`Back-End/tests/test_api_contract.py:342`) posts no `gameDate`, so only the assumed branch runs.
  `grep -rn gameDate Front-End/src/` returns nothing, so no shipped client reaches this branch.

One piece of supporting evidence the reviewer did not cite, which strengthens sub-defect 1:
`docs/ARCHITECTURE_PLAN.md:133` and `:215` define the project's own vocabulary as
`rest_c = clip(rest_days, 0, 6)`, and the plan's own example response at `:365` shows
`"rest_days": 2` in the matchup block. The two names are specified to mean different things and
the API emits the wrong one, so this is a contract breach against the plan, not only a loose label.

Why the framing fails:

- Sub-defect 1 is not new. At 4be4a16 the matchup block was `"rest_days": home.rest_c` with no
  `rest_assumed` flag and no `schedule` block (`git show 4be4a16:Back-End/api/app.py`, lines 260
  and 264), and `rest_c` was the literal `2.0` hardcoded at
  `git show 4be4a16:Back-End/nba/features/state_store.py` line 90. The identical
  `rest_days = rest_c` substitution shipped in round 1. What changed is that the value is now
  sometimes a real derived gap rather than always a placeholder, so the field is strictly more
  truthful today than it was at 4be4a16, not less.
- The honesty property batch 1's F1 fix established is intact, not regressed. When the schedule is
  assumed the number is withheld (`Back-End/api/app.py:1104-1105`), the evidence row is withheld
  (`:1072-1077`), and `Back-End/tests/test_api_contract.py:342` pins it. The new branch is a new
  and narrower labelling defect, not a reversal of the fixed one.
- The response carries both operands of the arithmetic it is accused of hiding.
  `matchup.<side>.last_game_date` is in the same block (measured: `2025-12-07 13:00:00` for `den`)
  and `matchup.game_date` echoes the date actually used, so a client can compute the true gap and
  can detect the clamp by comparing the echo to its own request. There is no explicit
  `game_date_clamped` flag, which is the reviewer's point, but "a caller cannot tell a clamp from
  an answer" overstates it: the echoed `game_date` differs from the request.
- `schedule.note` says "Rest and back-to-backs are derived from a real game date", which is
  literally accurate: they are derived from the real date the caller supplied. Only the one word
  `schedule.source: "measured"` is loose, and the thing it fails to qualify is the staleness of the
  snapshot, which `/api/health` reports as `state_age_days 346.0`.

The clamp itself is genuinely new: `git log -S "floor_ts if gd < floor_ts"` attributes it to
690dfc0, the batch 1 F2/F6 commit.

**Corrected severity: should fix, not a regression.** The misnamed field is real, reproducible, in
breach of the plan's own vocabulary, and a one line fix, but no shipped client reaches it, the clip
only bites above a six day gap, and both operands are in the same response body.

### Claim 2: `/api/coverage` lifts the interval numbers into its summary and drops the refusal verdict

**Verdict: Partly.** The measured facts are exact. The characterisation of the consequence is
overstated in three ways, and the item is not a regression.

Reproduced on `GET /api/coverage`: `available true`, `summary.nominal_level 0.95`,
`summary.buckets` a seven row list, `summary.observed_coverage` a four key dict,
`summary.method` a six key dict, and `summary.validated` null. `summary.n`, `summary.window_start`
and `summary.window_end` are null too. `_COVERAGE_FIELDS["validated"]` at
`Back-End/api/app.py:1753` is `("validated", "gate_passed", "passes", "ok", "coverage_ok")` and the
artifact records its decision under `verdict` as
`{"accept_floor": 0.9, "decision": "neither", ...}`, so `_dig` finds nothing. Both cites are
correct.

Why the consequence is overstated:

- `summary` is not devoid of the refusal. `summary.observed_coverage` carries `nominal: 0.95`,
  `primary: "leave_one_season_out/season_widened"`, the per bucket and per construction coverage
  counts, the string `0.8571`, and a `what_this_can_and_cannot_validate` paragraph that ends "the
  error this product refuses to make is printing a confidence level it has not demonstrated". A
  client rendering `summary` gets the nominal level and the measured coverage side by side. What it
  does not get is a machine readable boolean, which is a real but much smaller gap than "no signal
  that the thing was rejected".
- The `summary_note` does not promise what the claim says it promises. Measured verbatim: "every
  field here is optional and may be null: it is lifted from the artifact by recognising a key name,
  and the artifact itself is served unchanged under `artifact`". That is a disclaimer plus a
  pointer to the raw payload, not an assurance that a client need not know the producer's spelling.
  The response also carries `keys_present`, which on this bundle lists `verdict` explicitly, so
  schema discovery is available without reading the artifact.
- The only client that exists reads the verdict correctly and fails safe.
  `Front-End/src/lib/coverage.js` builds its roots as
  `[payload, payload.artifact, payload.summary, payload.coverage]` (`rootsOf`), `verdictOf` finds
  `payload.artifact.verdict`, and `readCoverage` sets
  `renderInterval: verdict.render_interval_in_ui === true || verdict.render === true`. On this
  bundle `render_interval_in_ui` is false, so no band is drawn. More to the point, the default is
  false, so even a hypothetical client that read `summary` alone and found no verdict would not
  draw the refused interval. The dangerous rendering the claim describes is not reachable through
  the code in this repository.

What remains true and is worth fixing: `summary.buckets` rows carry `lo`, `hi` and `half_width`,
and `summary.nominal_level` is 0.95, so a new consumer written against `summary` alone could pair
them into a 95 percent band that the producer refused. That is the honest statement of the risk.

This cannot be a regression. `/api/coverage` is at `Back-End/api/app.py:1915` and did not exist at
4be4a16, whose only routes were `/api/health`, `/api/model`, `/api/teams`, `/api/predict` and `/`
(`git show 4be4a16:Back-End/api/app.py`). The artifact `probability_intervals.json` is likewise
new, and appears only under `Back-End/artifacts/20261118T162425Z_c08071d/`.

**Corrected severity: nice to fix, not a regression.** Adding `verdict` and `decision` to the
spellings is a two line change and worth making, but nothing on the wire is lost, the shipped
client reads the refusal, and the fail safe default is already the safe one.

### Claim 3: the loader's own warnings about an unverified bundle and drifted data are reachable from no route

**Verdict: Partly.** The code facts are confirmed exactly. The operator impact is substantially
overstated, and the reviewer's own reproduction claim contradicts the reviewer's own notes.

Confirmed: `Back-End/nba/api/bundle.py` sets `self.format_warnings` at `:355` and `:364`,
`self.bundle_format_used` at `:362` and `:374`, `self.data_fingerprint` at `:380` and
`self.data_warnings` at `:381`, printing the last two groups to stdout at `:365-366` and
`:382-383`. Grepping `Back-End/api/app.py` for all four names returns no hits, and the eight routes
are `/api/health`, `/api/model`, `/api/teams`, `/api/predict`, `/api/predict/batch`,
`/api/track-record`, `/api/coverage` and `/`. None exposes any of the four. Two of the six line
cites are off: `bundle_format_used` is assigned at `:362` and `:374`, not `:370` and `:378`.

Why the impact is overstated:

- The reproduction does not hold. Constructing `StateBundle("20260908T201337Z_53ec040")` prints the
  three warning lines and then raises
  `BundleError: artifact bundle ... (FileNotFoundError: ... model.pkl)`. It does not serve. No
  build under `Back-End/artifacts/` contains `model.pkl`, `calibrator.pkl` or `team_state.pkl`, no
  `.pkl` is tracked at either e7412c2 or 4be4a16 (verified with `git ls-tree -r`), and the comment at
  `Back-End/nba/api/bundle.py:340-349` states that nothing writes those three files any more.
  Reaching the pickle serve path requires a build directory someone populates with pickles by hand.
  The reviewer's own Notes section already says this correctly, that it "printed the three warning
  lines and then failed on a missing `model.pkl`", so the Regressions wording "prints exactly that
  and then serves" contradicts the report's own evidence.
- The pickle condition is already gated, not only logged.
  `Back-End/tests/test_train_serve_parity.py:323` is
  `test_the_promoted_bundle_serves_from_the_text_format`, which asserts
  `b.bundle_format_used == "json"` and `b.format_warnings == []` on `load_current()`. It executes
  and passes today, and it runs on pull requests, so a promoted bundle on the pickle path fails CI
  before anyone needs a route to notice.
- Both warning channels are empty on the running process. On the live bundle
  `20261118T162425Z_c08071d`, `format_warnings` is `[]`, `data_warnings` is `[]` and
  `data_fingerprint` is `None`. `data_fingerprint` is null in all four `metadata.json` files under
  `Back-End/artifacts/`, and `check_data_fingerprint` returns `[]` for a payload free bundle by
  design (pinned at `Back-End/tests/test_data_fingerprint.py:262-266`). So the fingerprint channel
  has no live subject, and exposing these fields on `/api/health` today would add two empty lists
  and a null. That makes this a forward looking hardening item rather than a thing an operator
  currently cannot see.
- `/api/health` is not silent about data vintage. It already returns `state_as_of`
  `2025-12-07 15:00:00` and `state_age_days` `346.0`, which is the staleness an operator reads
  first. The fingerprint answers a different and narrower question, whether the files on disk still
  match the build, and that question is unanswerable on this tree because no build recorded an
  answer.

This is not a regression either: `format_warnings`, `data_warnings`, `bundle_format_used` and
`data_fingerprint` are all new since 4be4a16, so nothing that used to be visible stopped being
visible.

**Corrected severity: nice to fix, not a regression.** The right fix is the one the reviewer
proposes and it is cheap, but it should be sequenced after a build that actually carries a
fingerprint, which reviews 05 and 14 both flag independently; until then the block it would add is
empty.

### Summary of corrections

| Claim | Reviewer's framing | Verdict | Corrected severity |
| --- | --- | --- | --- |
| 1. `gameDate` prints `rest_c` as `rest_days`, clamps silently, says "measured" | Regression | Partly | Should fix. Sub-defect 1 shipped identically at 4be4a16 and the field is more truthful today, not less. The clamp and the "measured" label are new. |
| 2. `/api/coverage` summary drops the refusal | Regression | Partly | Nice to fix. Route and artifact are both new, `summary.observed_coverage` carries the 0.8571 measurement, and the shipped client reads `artifact.verdict` and defaults to not drawing a band. |
| 3. Loader warnings reachable from no route | Regression | Partly | Nice to fix. Code facts exact, but the pickle path cannot serve on this tree, CI gates it, and both channels are empty because no build carries a fingerprint. |

None of the three is a regression in the sense of a previously correct behaviour that broke. All
three are worth fixing, and claim 1 is the one with a real contract breach behind it.
