# QA and Reliability Review: NBA Game Predictor (commit e7412c2)

Reviewer: 12-qa-testing. Date: 2026-11-19. Read-only review.

## Grade: 7.5/10 (round 1: 5.5)

The failure surface that was completely untested in round 1 is now tested, and it
holds under my own adversarial probing rather than merely under its own tests.
I re-ran every attack from round 1 and built new ones: 870 ordered team pairs,
400 randomised override combinations, 29 malformed request classes, 16 bundle
corruption modes, and a tampered model with a repaired checksum. I found zero
genuine defects in the paths round 1 broke open. Four of round 1's five Urgent
findings are fixed outright, and so is the fifth, which an independent skeptic
had narrowed to should-fix.

Specifically, and all measured today rather than read from a commit message:
every one of the five malformed inputs that returned an HTML 500 now returns a
typed JSON 400 (`Back-End/api/app.py:1138`); no response body anywhere in the
reachable domain carries a bare `NaN` token, verified by strict parse over all
870 pairs; the degenerate roster is a typed 422 (`app.py:746`); the override
ladder is now monotone non-decreasing from 0 to 11 players out, where round 1
measured a reversal at 9 to 10; 11 of 11 bundle corruption modes return 503
`ModelNotLoaded` on both `/api/health` and `/api/predict`, where round 1
measured 5 of them at 500; eight concurrent cold requests now cause exactly one
bundle load, where round 1 measured eight; and the front-end suite went from one
failing test to 224 passing across 18 files with a clean warnings-as-errors
build. A clean checkout runs 512 tests in 12.9 seconds and exits 0.

The integrity story is the strongest thing here and better than most projects
manage. Tampering with a coefficient in `model.json` is caught by the checksum;
repairing the checksum so the tamper is invisible is still caught, because the
served probability and the per-factor contributions come from two independent
copies of the model and must reconcile. I verified both: stale checksum gives
503 `ModelNotLoaded`, repaired checksum gives 503 `ModelIntegrity`.

It is not an 8.5 for four reasons, each verified. First, there is no coverage
measurement in the toolchain at all: `pytest-cov`, `coverage` and `hypothesis`
are all absent from the venv and `requirements-dev.txt` contains only `pytest`,
so nobody, me included, can say what those 537 tests actually execute. In round
1 I measured it with the stdlib `trace` module and found whole modules at zero
percent. I cannot repeat that measurement cheaply now, and the suite has grown
17-fold. Second, CI's headline guarantee is currently false: the
minimum-executed floor is 415 against 512 tests that actually execute on a
runner-shaped checkout, so two entire API test modules could fall behind a gate
and the job would still pass green. The file calls that number a ratchet and the
ratchet was not advanced when 93 tests were added after it was set. Third, three
reachable honesty defects remain, including a fabricated 0.55 baseline that the
UI prints as a measured holdout rate. Fourth, the explanation text now contradicts
itself on marked-out rosters.

It is not a 7 because the untested surface that justified 5.5 is genuinely
closed, and because the negative controls are real: the parity sweep has a
planted-divergence test that proves the sweep can fail
(`Back-End/tests/test_train_serve_parity.py:256`), and the replay harness has one
too. A test that cannot fail is not evidence, and this suite mostly knows that.

### What would raise this by 1 point
- Advance the CI ratchet and make it self-maintaining. Set `NBA_MIN_EXECUTED` to
  within about 10 of the 512 that actually execute, and add a test that reads
  `.github/workflows/ci.yml` and fails when the floor drifts more than that
  below the executed count. Today's slack is 97 tests.
- Add `pytest-cov` to `requirements-dev.txt`, print a per-module report in CI,
  and set no global threshold yet. The useful signal is the module table.
- Validate `metrics["holdout"]` in `StateBundle.__init__` and delete the `0.55`
  literal at `Back-End/api/app.py:1257` and `:1259`, so a partial `metrics.json`
  is a 503 rather than a fabricated baseline the UI presents as measured.
- Bound `gameDate` to a window around `state_as_of` and stop claiming
  `schedule.source: "measured"` for a date the schedule cannot cover.
- Echo an `overrides_applied` block naming accepted and rejected ids, so a
  client can tell that its override did nothing.
- Reword the `rotation_shape` sentence so it does not assert a rotation count
  that mark-outs deliberately no longer move.

### What would raise this by 3 points
- Everything above, plus:
- A real-process smoke test in CI: start `waitress-serve --port=5000 api.app:app`,
  poll `/api/health` until ready, post one prediction, assert the CORS headers
  the front end needs, and assert that a missing `artifacts/CURRENT` makes the
  documented entry point exit non-zero with its `FATAL:` line. Nothing in CI
  exercises the documented production entry point today.
- Make the exhaustive train/serve parity sweep runnable in CI. It is the
  strongest check in the project and at 291 seconds it runs on exactly one
  laptop, because it is gated on interim pickles that are not in git. Commit a
  reduced frame fixture so a meaningful version of it runs on every pull request.
- Coverage gates per module once the baseline is known, plus mutation testing on
  `nba/features/assemble.py` and `nba/explain/contributions.py`. With 537 tests
  and no coverage number, mutation score is the only honest measure of whether
  the suite would catch a regression.
- Property tests. `Back-End/tests/test_assemble.py:56` still checks swap
  antisymmetry on one hand-picked pair. Generate `TeamState` pairs with
  `hypothesis` over the declared feature ranges and assert every `D_` feature
  negates under swap and lands inside its declared bounds.
- Record an exact caught-count in the leak detector test. It still asserts a
  ratio above 0.8 (`Back-End/tests/test_no_leakage.py:44`), so a decay from 100
  percent to 81 percent would pass silently.

## Round 1 findings, re-checked

Every finding from every section of my round 1 report, in its original order.
Where the independent skeptic narrowed a claim, I re-checked the narrowed version.

### Urgent

| Finding | Verdict | Evidence |
|---|---|---|
| Marking a full roster out returns a confident, wrong 200 | **Fixed** | `app.py:746` `_rotation_problem` returns a message when total weight is zero; `app.py:1180` raises `ApiError("RosterUnavailable", ..., 422)`. Measured: 12 of 12 Denver players out gives 422 `RosterUnavailable`, "Denver Nuggets has no available players left". The round 1 ladder is now 0.4830, 0.5754, 0.7269, 0.8062, 0.8421, 0.8725, 0.8890, 0.9080, 0.9205, 0.9235, 0.9247, 0.9248, then 422. Monotone non-decreasing throughout; the round 1 reversal at 9 to 10 (0.9799 then 0.9724) is gone. Mechanism: `nba/features/state.py:105` conserves minutes, so a mark-out can only lower ratings. |
| A 200 response can be invalid JSON, and the front end then says the server is down | **Fixed** | Two layers, both verified. `app.py:168` sets `app.json.allow_nan = False`; `app.py:380` `_coerce_json` nulls every non-finite value and names the field in a `data_quality` block. Strict-parsed all 870 ordered pairs and 400 override combinations: zero bare `NaN`, `Infinity` or `-Infinity` tokens, zero parse failures. |
| Five classes of malformed request return HTTP 500 with an HTML body (skeptic narrowed to should-fix: real but not reachable from the product) | **Fixed** | Validation moved ahead of pandas at `app.py:1138`. All six round 1 rows now return 400 `BadRequest` with `Content-Type: application/json`: `gameDate` garbage, `overrides` as list, `overrides` as string, non-numeric id, scalar int, null id. The skeptic's extra case, `awayUnavailable: "203999"` returning 200 and silently marking nobody out, is also fixed: `_out_list` at `app.py:675` rejects a string outright. |
| The override UI drives the model tens of sigma outside support while claiming calibration | **Fixed** | `_extrapolation` at `app.py:603` against a declared 4.0 sigma threshold. Measured: 2 players out gives `is_extrapolated: true`, `max_abs_sigma: 4.19`, `confidence_tier: "extrapolated"`, `calibrated: false`, and the note prepended to `limitations`. Across 400 random override combinations the invariant `is_extrapolated == (tier == "extrapolated")` and "never calibrated while extrapolated" held with zero violations. The skeptic's addition is also honoured: `Front-End/src/components/ProbabilitySplitBar.js:246` renders the sigma distance to the user. |
| The explanation prints "nan" and makes factually inverted claims | **Fixed** | `narrative.py` now guards every template. Driving the module directly with NaN talent, avail_share and hhi gives "versus not available for Denver Nuggets; one of the two could not be computed, so neither team is named", and "grades 12.1 against Denver Nuggets' - ... but one of the two could not be computed". No `nan` prose anywhere in 870 pairs plus 400 override combinations. Pinned by `tests/test_api_contract.py:216`. |

### Should fix

| Finding | Verdict | Evidence |
|---|---|---|
| The suite can pass green against stale interim pickles | **Partly** | Real progress: `tests/test_spine_math.py` (16 tests) and `tests/test_roster_math.py` (14) exercise the builders on fixtures, and `test_train_serve_parity.py:248` runs parity code-to-code on hand-built frames with a planted-divergence control at `:256`. A data fingerprint now ties a build to its inputs (`tests/test_data_fingerprint.py`, 23 tests). Still open: no coverage tool, so I cannot confirm the round 1 zero-percent modules are now executed. That claim is unverifiable today, which is itself the gap. |
| Bundle corruption escapes as a 500, including on /api/health | **Fixed** | Probed 11 modes against a scratchpad copy with `paths.ARTIFACTS` monkeypatched. All 11 return 503 `ModelNotLoaded` on both endpoints: no CURRENT, CURRENT pointing at a missing directory, `model.json` truncated / garbage / missing, `team_state.json` missing / garbage, `metadata.json` malformed, `metrics.json` missing, `feature_names` mismatch, `integrity` block removed. Round 1 had 5 of these at 500. |
| A failed bundle load is retried on every request | **Fixed** | `BUNDLE_ERROR` at `app.py:194` caches the failure and `get_bundle` at `app.py:252` replays it without touching disk. Pinned by `tests/test_api_hardening.py:275`. |
| Bundle load has no lock, so concurrent cold-start requests each load it | **Fixed** | `_BUNDLE_LOCK` at `app.py:204` with double-checked locking at `app.py:247`. Measured: 8 concurrent cold `/api/health` requests give `BUNDLE_LOAD_ATTEMPTS == 1`, against 8 in round 1. Pinned by `tests/test_api_hardening.py:236`. Also eagerly validated at import (`app.py:308`). |
| The only front-end test fails, so npm test is red | **Fixed** | `CI=true npx react-scripts test --watchAll=false`: 18 suites, 224 tests, all passed, exit 0. `CI=true npx react-scripts build` compiles clean with warnings as errors, exit 0. |
| No CI, so nothing ever runs the tests | **Fixed** | `.github/workflows/ci.yml`, on push and pull request, two jobs: backend suite on Windows and front-end test plus build on Linux. It also fails if jest discovers zero test files (`ci.yml:157`), which is the right paranoia. See Regressions for the floor. |
| Environment-gated tests skip silently, so a fresh clone reports green | **Fixed** | `tests/conftest.py` prints a grouped end-of-run report naming every skip and its reason, warns when half the run skipped, and writes the report to the CI summary. `NBA_MIN_EXECUTED` can fail a run that proved too little; I verified the mechanism exits 1 when breached. This is better than the `-rs` I asked for. The floor's *value* is a separate problem, in Regressions. |
| Zero tests for the API error contract or three of four endpoints | **Fixed** | `tests/test_api_contract.py` (35 tests), `test_api_hardening.py` (20), `test_health_contract.py` (14), `test_api_batch.py` (50). Error codes, typed 404/405/413, strict parseability per route, CORS allowlist. |
| An override the server did not apply still returns 200 with no indication | **Open** | `{"awayUnavailable": [999999999]}` still returns 200 with `p_home` byte-identical to the no-override baseline (0.483) and no marked-out player. Top-level keys are `data_quality, explanation, extrapolation, limitations, matchup, meta, players, probability, rotation, schedule`: there is still no `overrides_applied` field a caller could check. The scalar-string half of this finding is fixed; the unknown-id half is not. |
| An empty metrics.json serves predictions with silently null quality claims | **Open, and now worse** | With `metrics.json` replaced by `{}`: `/api/health` 200 "healthy", `/api/predict` 200. Every `meta.holdout` figure null. `app.py:1257` and `:1259` still carry the `0.55` literal. See Regressions: the new `baseline_distance` block now labels that invented constant "always-pick-home holdout rate", and the UI prints it as a measurement. |
| gameDate accepted arbitrarily far in the future with rest pinned to a constant | **Partly** | Better: rest is now derived from a real date, and the no-date case is labelled honestly (`schedule.assumed: true`, and a `limitations` line). Verified the derivation works: 2025-12-08 gives 1 day rest and `b2b: true`; 2025-12-09 gives 2 days. Still open: `gameDate` is unbounded, and `"3000-01-01"` returns 200 with `schedule.assumed: false`, `source: "measured"`, "Rest and back-to-backs are derived from a real game date", and a sentence reading "Days of rest: Boston Celtics 6, Denver Nuggets 6". The 6 is a silent clamp, so the model input is safe, but the response asserts a measurement it does not have. |

### Nice to fix

| Finding | Verdict | Evidence |
|---|---|---|
| usePrediction can leave the loading bar on forever | **Fixed** | `Front-End/src/hooks/usePrediction.js:71`: `setLoading(false); // the guard must release the indicator it skipped`. Exactly the fix proposed. |
| Unguarded toFixed calls will throw on a null numeric field | **Fixed** | Two layers. Normalisers return number-or-null (`Front-End/src/lib/trackRecord.js:18` `num`, `lib/predictionFields.js:12` `firstNumber`), and every call site guards: `TrackRecordPanel.js:124` is inside `record.logLoss != null &&`; `PlayerImpactPanel.js:59` derives `rating` from a guarded reduce so it is always finite. An `ErrorBoundary` now wraps the prediction and each panel (`App.js:282`, `:310`). |
| axios is a dependency but the app uses fetch | **Open** | Still declared at `Front-End/package.json:13` as `"axios": "^1.9.0"`. No import under `src/`. |
| The bundle code resolver has a loose fallback that could mis-resolve | **Partly** | Still a latent ambiguity with no dedicated ambiguity test. Not biting: all 870 ordered pairs resolve and return 200, so all 30 codes still hit the exact-match path. |
| The documented test command hides skips | **Partly** | The substance is fixed and better than asked: `conftest.py` always prints the grouped skip report, so `-q` alone can no longer hide a gated run. Still open: there is no `pytest.ini`, `pyproject.toml` or `setup.cfg` anywhere in the repo, so no `addopts` and no `--strict-markers`. |

### Improvements to existing systems

| Finding | Verdict | Evidence |
|---|---|---|
| Turn the swap-symmetry test into a property test | **Open** | `tests/test_assemble.py:56` is still a single hand-picked pair. `hypothesis` is not installed and is in no requirements file. |
| Make the train/serve parity test compare code to code | **Fixed** | `test_train_serve_parity.py:248` builds both sides from hand-built frames, and `:256` plants a divergence to prove the sweep can fail. Both run in a clean checkout. |
| Record a golden response and assert against it | **Partly** | `tests/fixtures/serving_parity_golden.json` pins 210 vectors at 1e-9 against the pre-removal pickled model, and I confirmed it is live: its `generated_from_build` equals the promoted `20261118T162425Z_c08071d`, so the two load-bearing tests execute rather than skip. That is stronger than I asked for at the model layer. No golden full API response is pinned, so response-shape drift is still only covered by the documented-shape test. |
| Validate the request body declaratively | **Partly** | Validation is now centralised, ordered before pandas, and typed (`_as_object` `app.py:652`, `_person_id` `:661`, `_out_list` `:675`, `_game_date` `:687`), which closes the 500s. It is still hand-rolled rather than a schema, and the round 1 repr leak survives: `{"homeTeam": ["bos"]}` returns 404 with the message `unknown team code: ['bos']`. |
| Add a fuzz and sweep harness to the suite | **Partly** | `test_api_contract.py:519` sweeps strict parseability and finiteness, but over a 30-pair ring rather than the domain. I measured the full 870-pair sweep at 1.3 seconds in-process, so the ring is a cheap approximation of something already cheap. No override fuzz in the suite; my 400-combination fuzz took 1.1 seconds. |
| Strengthen the leak detector so the threshold cannot silently rot | **Open** | `tests/test_no_leakage.py:44` still asserts `len(caught) / max(len(leaky), 1) > 0.8` with no recorded exact count. Still gated on the legacy artifact. |

### New things to add

| Finding | Verdict | Evidence |
|---|---|---|
| A front-end test suite | **Fixed** | 18 files, 224 tests: 11 component suites, 6 lib suites, a theme suite, plus `App.test.js`. An `ErrorBoundary` component and test now exist. |
| A degenerate-input test module | **Fixed** | Distributed rather than one file, but present and thorough: `test_api_contract.py:370` to `:474` covers malformed bodies, form content type, unknown code, same team, oversized override arrays, non-integer ids, garbage `gameDate` and the degenerate roster as a typed 422. |
| A staleness guard on the served state | **Partly** | `state_age_days` is exposed as a number (`app.py:999`), measured at 345.9 today, so a monitor can act on it. The decision not to fold it into `status` is argued explicitly at `app.py:952`, and I accept the argument: staleness is a property of the data, not of whether the model can answer. Still open: no threshold is declared anywhere, so every consumer invents one. |
| Coverage measurement in the toolchain | **Open** | `pytest_cov`, `coverage` and `hypothesis` all absent from `Back-End/.venv`. `requirements-dev.txt` contains only `pytest>=8.0`. No coverage step in CI. This is the single biggest hole in my lens. |
| A smoke test against a real server process | **Open** | `ci.yml` has no `waitress` step and no process-level test. `waitress` is installed locally, but nothing verifies the documented production entry point starts, serves, sets the CORS headers the front end needs, or exits non-zero on a missing bundle. |

## Regressions

### 1. CI's minimum-executed floor has gone slack, and the guarantee it documents is now false
- **Where**: `.github/workflows/ci.yml:72` (`NBA_MIN_EXECUTED: "415"`), and the
  justification at `ci.yml:56` to `:71`.
- **What and why**: The floor exists so that "a change that quietly puts part of
  the suite behind a data gate cannot pass here as green". The comment states
  its own measurement and the guarantee that follows: "426 of 444 collected
  tests executed ... The floor is 415, which is eleven below measured ... it is
  smaller than every module in the suite that is gated on the bundle (the
  smallest is 14 tests), so any one of them falling behind a gate fails the job
  rather than quietly shrinking the evidence."

  I measured a runner-shaped checkout directly, by exporting `HEAD` with
  `git archive` into a scratch directory, which reproduces exactly what the CI
  job checks out: bundle present, no raw CSVs, no interim pickles.

  ```
  collected and attempted : 537
  executed (body ran)     : 512  (512 passed, 0 failed)
  skipped (body never ran): 25
  512 passed, 25 skipped in 12.91s     (NBA_MIN_EXECUTED=415 -> passes)
  ```

  So the real slack is 97 tests, not 11, and the stated guarantee fails by
  roughly a factor of seven. `test_api_batch.py` (50 tests) and
  `test_bundle_format.py` (47) could *both* fall entirely behind a gate and the
  job would still clear 415 exactly. Any single bundle-gated module can vanish
  silently: `test_api_contract.py` is 35, `test_track_record.py` 26,
  `test_intervals.py` 31, `test_health_contract.py` 14.

  The cause is precise and attributable. The floor was set to 415 in `84cb35c`.
  Three commits after it added three modules: `test_experiments.py` (38 tests)
  in `1f5dba2` and `7485e24`, `test_replay.py` (51) in `b836095`, and
  `test_serving_parity_golden.py` (4) in `026e52c`. That is 93 tests, which
  matches the 537 minus 444 gap exactly. The file calls the number "a ratchet,
  not a constant" and instructs "Raise this with the suite". Three later batches
  did not. Nothing enforces it: `grep` for `NBA_MIN_EXECUTED` across
  `Back-End/tests/` hits only `conftest.py`'s own implementation, and
  `test_docs_truth.py` checks README and START_HERE numbers but never `ci.yml`.
- **Fix**: Set the floor to about 500, and make it self-maintaining rather than a
  number someone must remember. Add a test to `tests/test_suite_honesty.py` that
  parses `NBA_MIN_EXECUTED` out of `.github/workflows/ci.yml` and fails when it
  is more than about 15 below the session's executed count, with a message
  naming the new value to use. That turns the ratchet into something the suite
  advances rather than something a reviewer catches a round later. Also correct
  the stale measurement in the comment (444 collected, 426 executed) to 537 and
  512, since the argument is built on those numbers.

### 2. The rotation sentence now contradicts the availability sentence beside it
- **Where**: `Back-End/nba/explain/narrative.py:164` to `:170`, rendered to the
  user at `Front-End/src/components/KeyFactorsPanel.js:246`. Root cause
  documented at `Back-End/nba/features/state.py:90` to `:93`.
- **What and why**: Batch 1 correctly fixed the mark-out override by conserving
  minutes: a marked-out player's minutes are played by a replacement-level body
  rather than deleted, so `talent` can only fall. A deliberate consequence,
  stated in the docstring, is that `n_rot`, `hhi` and `top5_share` describe the
  minutes distribution, which is conserved, so they "no longer move on a
  mark-out". I verified this holds absolutely:

  ```
  k   n_rot  hhi     talent  avail_share
  0   8.0    0.124   13.93   0.985
  6   8.0    0.124    8.45   0.190
  10  8.0    0.124    7.50   0.002
  11  8.0    0.124    7.50   0.001
  12  8.0    0.124    7.50   0.000   -> 422
  ```

  The modelling is defensible and the non-monotonic `hhi` excursion round 1
  found is gone because of it. The problem is that the English was not updated
  with the arithmetic. At 11 of 12 Denver players marked out, one response
  contains both of these sentences:

  - rotation_shape: "Boston Celtics projects 10 rotation players (concentration
    0.102); Denver Nuggets projects 8 (0.124)."
  - availability: "Boston Celtics projects 91.2% of its usual rotation minutes
    available versus 0.1% for Denver Nuggets; Denver Nuggets is missing more of
    its regular rotation."

  "Denver projects 8 rotation players" and "0.1% of its rotation minutes are
  available" cannot both be true to a reader. The word "projects" reads as a
  forward-looking availability claim about tonight, which is exactly what the
  number deliberately no longer is. Nothing guards this: the only test
  mentioning `rotation_shape` is `test_api_contract.py:223`, which checks the
  group exists, and no test compares the two sentences for coherence. This is
  the clearest case of a lens nobody held: each change was individually correct
  and the user-facing result is self-contradictory.
- **Fix**: Make the sentence say what the number now means, for example
  "Of its usual minutes distribution, Denver Nuggets concentrates them across 8
  rotation players (concentration 0.124); this describes the shape of the
  rotation and does not change when players are marked out." Better still, when
  `avail_share` is far below its own no-override value, suppress the sentence or
  append a clause pointing at the availability factor. Then add a test that
  marks out most of one roster and asserts the rotation sentence does not assert
  a count that conflicts with the availability figure in the same payload.

### 3. The fabricated 0.55 baseline is now given a provenance label and shown to the user
- **Where**: `Back-End/api/app.py:1257` and `:1259` (the literal),
  `app.py:545` `_baseline_distance` (the label), rendered at
  `Front-End/src/components/ProbabilitySplitBar.js:188` and `:264`.
- **What and why**: Round 1 reported that a missing `metrics["holdout"]`
  silently falls back to `fold_base = 0.55`. That is unchanged, and
  `nba/api/bundle.py:376` still only calls `json.loads` on `metrics.json` with
  no completeness check. What changed is the exposure. Round 1 the constant fed
  only `edge_over_baseline`. Batch 2 added a `baseline_distance` block that
  wraps it in a provenance claim. Measured with `metrics.json` set to `{}`:

  ```
  meta.holdout         : every figure null
  baseline_always_home : 0.55
  baseline_distance    : {"baseline": 0.55,
                          "baseline_label": "always-pick-home holdout rate",
                          "signed_points": -6.7, ...}
  data_quality         : has_non_finite false, non_finite_fields []
  limitations          : no line mentions the missing metrics
  /api/health          : 200 "healthy", model_can_predict true
  ```

  So an invented constant is labelled "always-pick-home holdout rate" and
  reported as 6.7 percentage points of measured edge, and the front end prints
  "Always picking the home team wins 55.0% of the time" and "home-court
  baseline 55.0%". Note `metrics.json` carries no integrity envelope, unlike
  `model.json` and `team_state.json`, so a half-written one is a realistic
  deploy state rather than a contrived one. The honesty panel is this product's
  central claim, and in this state it states a measurement that was never made.
- **Fix**: Validate in `StateBundle.__init__` that `metrics["holdout"]` exists
  and carries the keys `/api/model` advertises, and raise `BundleError`
  otherwise, which the probes above show already yields a clean 503 on both
  endpoints. Delete the `0.55` literal at `app.py:1257` and `:1259` so a missing
  baseline cannot be papered over, and have `_baseline_distance` return null
  with the block omitted when there is no measured baseline. Add a test
  asserting 503 for `metrics.json` of `{}`.

### 4. Local suite runtime went from 19 seconds to 6 minutes 22 seconds
- **Where**: `Back-End/tests/test_train_serve_parity.py:186`
  (`test_serving_rollup_reproduces_training_rollup_exhaustively`).
- **What and why**: On the machine that has the data, the suite is now 382
  seconds and one test is 291 of them, 76 percent of the run. The next three are
  `test_experiments.py` at 25.6, 17.9 and 9.4 seconds. In round 1 the whole
  suite was 19 seconds, which is the difference between a suite you run on every
  save and one you run before a commit if you remember.

  I am rating this mild rather than severe, because I checked who pays. The slow
  tests are all gated on interim pickles, so CI never runs them: a
  runner-shaped checkout completes in 12.9 seconds. The cost falls entirely on
  the one machine with the data, which is the machine where the work happens.
- **Fix**: Keep the exhaustive sweep, and stop charging it to every run. Put it
  behind a registered marker (for example `slow`), add a `pytest.ini` with
  `addopts = -rs --strict-markers` and the marker declared, and run the fast set
  by default with a documented command for the full one. Then make CI run the
  slow set on a schedule or on the main branch only, which also fixes the
  separate problem that this check currently runs nowhere but one laptop.

### 5. Five tests are now permanently unrunnable, and their skip reason reads like a missing input
- **Where**: `Back-End/tests/test_bundle_format.py:437`, `:500`, `:824`, `:853`,
  `:864`.
- **What and why**: These five scored the JSON bundle against the pickled one.
  Batch 4 deliberately deleted the pickles from the repository, and
  `git ls-files | grep '\.pkl$'` confirms none are tracked and `.gitignore:17`
  now excludes them with "No exceptions". So the gate can never open again, on
  any machine. They skip with "no complete pickled bundle under
  artifacts/CURRENT", which reads as a build step somebody forgot rather than a
  format the project removed on purpose. They are 5 of only 5 skips on a
  developer machine, so they are 100 percent of the skip report there, and a
  skip report whose every line is permanent trains readers to ignore it. That
  directly undercuts the loud-skip mechanism batch 2 built.

  The guarantee itself is not lost: `test_serving_parity_golden.py` replaces it
  with a stored-number fixture, and I confirmed that fixture is live and
  enforcing against the promoted build. So this is report hygiene, not lost
  coverage. `ci.yml:29` does document the decision.
- **Fix**: Delete the five tests and point a comment at
  `test_serving_parity_golden.py` as their replacement, or if they are kept for
  a hypothetical old build, change the reason to say so explicitly, for example
  "the pickled bundle format was removed in batch 4; parity is now enforced by
  tests/fixtures/serving_parity_golden.json". A skip report is only useful while
  every line on it is actionable.

## What I looked at

Read in full: `Back-End/tests/conftest.py`, `.github/workflows/ci.yml`,
`Back-End/nba/features/state.py`, `Back-End/nba/explain/narrative.py` (the
templates and comparison helpers), `Back-End/tests/test_serving_parity_golden.py`,
`.gitignore`. Read in part: `Back-End/api/app.py` (all 1976 lines across the
module docstring, the bundle and startup machinery, the JSON coercion and error
handlers, the validation helpers, `_extrapolation`, `_rotation_problem`, the
health endpoint, `_predict_payload` and `_reconciliation_residual`),
`Back-End/nba/api/bundle.py`, `Back-End/nba/bundle_format.py` (the integrity
envelope), `Back-End/tests/test_api_contract.py`,
`Back-End/tests/test_api_hardening.py`, `Back-End/tests/test_train_serve_parity.py`,
`Back-End/tests/test_suite_honesty.py`, `Back-End/tests/test_docs_truth.py`,
`Back-End/tests/test_no_leakage.py`, `Back-End/tests/test_assemble.py`,
`Front-End/src/hooks/usePrediction.js`, `Front-End/src/lib/predictionFields.js`,
`Front-End/src/lib/trackRecord.js`, `Front-End/src/components/TrackRecordPanel.js`,
`Front-End/src/components/PlayerImpactPanel.js`,
`Front-End/src/components/KeyFactorsPanel.js`, `Front-End/package.json`.

Ran:

```
# backend, on the working tree (has raw data and interim pickles)
.venv\Scripts\python.exe -m pytest Back-End/tests/ -q -rs --durations=15
  -> 532 passed, 5 skipped in 382.34s

# backend, on a clean export of HEAD (reproduces the CI checkout shape)
git archive HEAD | tar -x -C <scratch>/clean
cd <scratch>/clean && NBA_MIN_EXECUTED=415 ... -m pytest Back-End/tests -q -rs
  -> 512 passed, 25 skipped in 12.91s, exit 0
  -> with NBA_MIN_EXECUTED=600, exit 1 (floor mechanism verified working)

# front end
cd Front-End && CI=true npx react-scripts test --watchAll=false
  -> 18 suites, 224 tests, all passed, exit 0
cd Front-End && CI=true npx react-scripts build
  -> Compiled successfully, exit 0 (warnings are errors under CI)
```

Twelve probe scripts in my scratchpad against `app.test_client()`, covering: the
full override ladder from 0 to 12 players out with strict JSON parsing at each
step; 29 malformed request and method classes; `gameDate` across eight values
from one day out to the year 3000; roster aggregates traced through
`state_from_dict` directly as well as through HTTP; the narrative module driven
with NaN inputs directly, since the API now refuses the degenerate case before
the narrative sees it; 16 bundle corruption and tamper modes; eight concurrent
cold requests; an empty `metrics.json`; all 870 ordered team pairs; and 400
seeded random override combinations checking the extrapolation, tier and
calibration invariants together.

Nothing under `Back-End/artifacts/` or `Back-End/data/` was written. The bundle
corruption probes copy the live bundle into the scratchpad and monkeypatch
`paths.ARTIFACTS` and `nba.api.bundle.paths.ARTIFACTS`. `git status` is clean
after this review, including after the front-end build, whose output directory
is gitignored. I did not run training, `scripts/refresh_state.py`, or any
sweep or refit.

Deliberately not covered, because another reviewer owns each: model quality and
the holdout numbers on their merits, the calibration methodology, the Elo and
shrinkage constants, the leakage argument itself, feature selection, the two
negative results as statistics, front-end visual design and accessibility, and
security beyond its reliability consequences.

Two corrections to my own round 1 report, for the record. First, my round 1
coverage table cannot be reproduced and should not be cited: the skeptic was
right that no coverage tool is installed, and the stdlib `trace` numbers I
published were not reproducible by anyone else. That is a process failure on my
part and it is why "add coverage to the toolchain" is now my highest-value
request rather than a nice-to-have. Second, my first pass this round reported 90
"nan prose" failures across the sweep; all 90 were my own regex matching real
player names ("Konan", "Nance") case-insensitively without boundaries. The
corrected count is zero. I mention it because a reviewer's false positive costs
the same engineer time as a real defect.

## Strengths

### The negative controls are real, which is what makes the rest of the suite evidence
- Where: `Back-End/tests/test_train_serve_parity.py:256`
  (`test_the_sweep_fails_on_a_planted_divergence`),
  `Back-End/tests/test_replay.py` (`test_a_whole_run_catches_a_planted_defect`),
  `Back-End/tests/test_no_leakage.py:23`, `:97`.
- What and why: Four separate mechanisms in this suite are validated against a
  known-bad input before being trusted on a clean one: the parity sweep, the
  replay harness, the leak detector and the shuffled-label control. Most
  projects have none. A check that has never been shown to fail is an assertion
  about the author's confidence, not a measurement, and this suite consistently
  knows the difference.
- Fix: None needed. This is the single best thing about the project's QA posture
  and it should be the pattern every new guard follows.

### Defence in depth on artifact integrity, verified against a competent tamper
- Where: `Back-End/nba/bundle_format.py:271` (`open_envelope`, checksum verify),
  `Back-End/api/app.py:1409` (`_reconciliation_residual`).
- What and why: I tampered with a coefficient in `model.json` and left the
  checksum stale: 503 `ModelNotLoaded`. I then recomputed the checksum with the
  project's own `payload_checksum`, so the tamper was cryptographically
  invisible: still 503, `ModelIntegrity`, because the probability comes from
  `model.json` and the contributions come from `metadata.json` and the two must
  reconcile to 1e-6. Two independent copies of the model cross-checking each
  other catches an attacker who defeats the checksum. `/api/health` reports it
  as `ModelProbeFailed`, so a monitor sees it before a user does.
- Fix: None needed.

### The error contract is complete and I could not find a hole in it
- Where: `Back-End/api/app.py:441` to `:493` (the handlers), `:1138` (validation
  before pandas).
- What and why: 29 malformed request, method and content-type classes, and not
  one returned HTML or an untyped 500. Every response carried
  `{error: {code, message, request_id}}` with `Content-Type: application/json`.
  The `before_request` hook at `app.py:779` is a genuinely good catch: it
  refuses an oversized body on the declared `Content-Length` before the bundle
  check, so a 20MB body against a cold server gives 413 rather than 503.
- Fix: None needed.

### Fail-closed on the explanation identity, with the decision argued rather than asserted
- Where: `Back-End/api/app.py:1409`, the 30-line docstring.
- What and why: When the contributions do not sum to the served probability the
  route serves no number at all. The docstring argues why, including the
  counter-argument it rejects: suppressing the explanation and keeping the
  probability would assume the pickle is the trustworthy half, and nothing
  establishes that. A reviewer can disagree with the conclusion but cannot
  mistake what was decided or why. More of this, please.

### A clean checkout runs 512 tests in 13 seconds and the suite says what it did not do
- Where: `Back-End/tests/conftest.py`, `.github/workflows/ci.yml`.
- What and why: Round 1's worst structural finding was that a fresh clone ran 18
  tests, skipped 13 and exited 0 with no indication. Now a fresh clone runs 512,
  skips 25, prints every skip grouped by reason, warns when the skipped share
  passes 50 percent, and writes the report to the CI summary page. The
  mechanism is also tested rather than trusted
  (`tests/test_suite_honesty.py:217` to `:259`).
- Fix: None needed for the mechanism. The floor's value is Regression 1.

### The whole reachable input domain is clean
- Where: `Back-End/api/app.py:1453`.
- What and why: 870 ordered pairs in 1.3 seconds, all 200, `probability.home`
  spanning 0.0483 to 0.9716, every body strictly parseable with no non-finite
  number and no NaN prose. 400 random override combinations in 1.1 seconds, all
  200 or 422, with the extrapolation, tier and calibration invariants holding
  together in every single case and zero violations. In round 1 I could sweep the
  happy path and it was clean; now the override path is clean too, which is the
  part that was broken.

## Urgent (fix now)

Nothing. For the first time there is no finding in this section: I could not
produce a wrong answer, an unparseable body, an untyped 500 or a crash from any
input I tried. Round 1 had five. The items below matter, but none of them puts a
confidently wrong number in front of a user through a reachable sequence of
clicks, which is the bar I use for this section.

## Should fix

### CI's minimum-executed floor is 97 tests slack, so its stated guarantee does not hold
- Where: `.github/workflows/ci.yml:72`.
- Why it matters: The mechanism that is supposed to stop the suite silently
  shrinking currently permits two whole API modules to disappear.
- Fix: As in Regression 1: raise to about 500 and add a test that enforces the
  ratchet against `ci.yml` so it cannot drift again.

### A partial metrics.json serves a fabricated baseline the UI presents as measured
- Where: `Back-End/api/app.py:1257`, `:1259`, `Back-End/nba/api/bundle.py:376`.
- Why it matters: The honesty panel states a measurement that was never made,
  and `metrics.json` has no integrity envelope, so this is a realistic deploy
  state.
- Fix: As in Regression 3: validate `metrics["holdout"]` in the bundle, delete
  the literal, omit the block when there is no measured baseline.

### The strongest check in the project runs on exactly one machine
- Where: `Back-End/tests/test_train_serve_parity.py:186`, gated on
  `INTERIM_READY` at `:185`.
- Why it matters: The exhaustive train/serve rollup sweep is the check that
  would catch the defect class this whole programme exists to remove, and
  because it is gated on interim pickles that are not in git, CI can never run
  it. The condition CI was created to end, that only one laptop has ever run the
  tests, still holds for the one test that matters most.
- Fix: Commit a reduced frame fixture (a few hundred team-game and player-game
  rows) and run a meaningful version of the sweep on every pull request, keeping
  the full one as a scheduled or main-branch-only job. The code-to-code tests at
  `:248` and `:256` already prove the pattern works without the real data.

### gameDate is unbounded, and a date the schedule cannot cover is still labelled "measured"
- Where: `Back-End/api/app.py:687` (`_game_date`), `app.py:700`
  (`_schedule_assumed`).
- Why it matters: `"3000-01-01"` returns 200 with `schedule.assumed: false`,
  `source: "measured"`, the note "Rest and back-to-backs are derived from a real
  game date", and a sentence stating 6 days of rest for both teams. The 6 is a
  silent clamp, so the model input is safe and the prediction is unaffected, but
  the response makes a provenance claim it cannot support. The honest default
  built for the no-date case is bypassed by any date at all.
- Fix: Bound `gameDate` to a declared window relative to `state_as_of` (for
  example `as_of` to `as_of + 14 days`) and return 400 outside it. Where the
  derived rest hits the clamp, report `source: "derived_clamped"` with the clamp
  named rather than "measured". Add tests for an out-of-window date and for a
  date whose derived rest clamps.

### No test exercises the documented production entry point
- Where: `.github/workflows/ci.yml:119`, `Back-End/api/app.py` module docstring
  line 14.
- Why it matters: Every HTTP test uses `app.test_client()`, which bypasses the
  WSGI server, the real CORS preflight and the import-time startup validation
  path. The docs recommend `waitress-serve`, `waitress` is installed, and
  nothing verifies the process starts, serves, or fails loudly on a broken
  bundle as `app.py:308` promises.
- Fix: Add a CI step that starts `waitress-serve --port=5000 api.app:app`, polls
  `/api/health` until ready, posts one prediction, asserts the CORS headers, and
  a second step asserting a missing `artifacts/CURRENT` makes the entry point
  exit non-zero with its `FATAL:` line.

### Unknown override ids are silently ignored with no field a caller can check
- Where: `Back-End/api/app.py:675` (`_out_list`), `app.py:1143`.
- Why it matters: `{"awayUnavailable": [999999999]}` returns 200 with a
  probability byte-identical to the baseline and nothing marked out. A client
  that sends a stale or wrong id gets a confident answer to a question it did
  not ask. Validation now correctly rejects malformed ids; it does not reject
  ids that are well formed and absent.
- Fix: Add an `overrides_applied` block listing accepted and rejected ids per
  side, or return 400 naming the unknown ids. Add a test for both.

## Nice to fix

### No pytest configuration file exists anywhere in the repository
- Where: no `pytest.ini`, `pyproject.toml`, `setup.cfg` or `tox.ini` at any
  depth.
- Why it matters: No `addopts`, so the useful defaults live in a CI file and in
  reviewers' memories, and no `--strict-markers`, so a typo in a marker name is
  a silently uncollected test rather than an error. This also blocks the clean
  fix for the slow-suite problem, which wants a registered marker.
- Fix: Add `Back-End/pytest.ini` with `addopts = -rs --strict-markers`, the
  `slow` marker declared, and `testpaths = tests`.

### Five permanently unrunnable tests are 100 percent of the skip report on a dev machine
- Where: `Back-End/tests/test_bundle_format.py:437`, `:500`, `:824`, `:853`,
  `:864`.
- Why it matters: As in Regression 5, a skip report whose every line is
  permanent teaches people to stop reading it, which defeats the mechanism
  batch 2 built.
- Fix: Delete them and cite `test_serving_parity_golden.py` as the replacement,
  or rewrite the reason so it names the removed format rather than implying a
  missing build step.

### The golden parity fixture degrades to a skip on the next refit
- Where: `Back-End/tests/test_serving_parity_golden.py:87` and `:118`.
- Why it matters: The two load-bearing tests skip when the promoted `build_id`
  differs from the fixture's. The skip message is excellent and tells the next
  engineer exactly what to do. But the only thing that would notice two tests
  turning into skips is the executed-count floor, which currently has 97 tests
  of slack, so in practice a refit silently removes the project's only enforced
  parity guarantee.
- Fix: Keep the skip, and add a companion test that is not build-gated and fails
  rather than skips when the fixture's `generated_from_build` does not match the
  promoted build, so the staleness is loud. Fixing the floor also helps.

### One React act() warning in the front-end run
- Where: `Front-End/src/hooks/useModelInfo.js:84`, surfaced by the suite run.
- Why it matters: The suite is green but prints a warning on every run, and
  `act()` warnings are how genuinely flaky async-state tests announce
  themselves before they start failing intermittently.
- Fix: Wrap the state settle in the test, or await an assertion that depends on
  the settled state, so the hook's async completion is inside `act`.

### Round 1's smaller open items
- `axios` is still declared at `Front-End/package.json:13` and never imported;
  remove it.
- `Back-End/tests/test_no_leakage.py:44` still asserts a ratio above 0.8 with no
  recorded exact count, so a slow decay to 81 percent passes silently; assert
  the exact caught count for the committed legacy file.
- `{"homeTeam": ["bos"]}` returns the message `unknown team code: ['bos']`,
  leaking a Python repr into user-facing text (`app.py:495` coerces any value to
  a string); reject non-string team codes with a typed 400 before resolution.
- `docs/REBUILD_NOTES.md:260` still says "31 tests pass", the round 1 number
  against 537 collected today. `test_docs_truth.py` guards README and
  START_HERE only; extend it to this file or drop the count.
- The all-pairs sweep at `tests/test_api_contract.py:519` covers a 30-pair ring;
  I measured the full 870 at 1.3 seconds, so widen it and add an override fuzz
  pass, which I measured at 1.1 seconds for 400 combinations.

## New things to add

### Coverage measurement, as the highest-priority addition
- Where: `Back-End/config/requirements-dev.txt` (currently one line, `pytest>=8.0`).
- What and why: There are 537 tests and no way to know what they execute. In
  round 1 I measured whole modules at zero percent with the stdlib `trace`
  module; those numbers were not reproducible by the skeptic and I am not
  standing behind them, which is exactly the problem. With a suite this size,
  "532 passed" tells you nothing about which code is defended. This is the
  largest blind spot in my lens and the cheapest to close.
- Fix: Add `pytest-cov` to `requirements-dev.txt`, add
  `--cov=nba --cov=api --cov-report=term-missing` to the `pytest.ini` addopts,
  and print the report in the CI job summary. Set no global threshold in the
  first pass; publish the per-module table and let it inform where tests go next.

### Mutation testing on the three modules that carry the product's claim
- Where: new CI job; targets `Back-End/nba/features/assemble.py`,
  `Back-End/nba/explain/contributions.py`, `Back-End/nba/features/state.py`.
- What and why: Coverage says a line ran; mutation score says a wrong line would
  have been caught. These three modules are where a silent arithmetic change
  would alter every prediction while leaving the response shape intact, which is
  precisely what the existing shape and contract tests cannot see.
- Fix: Add `mutmut` or `cosmic-ray` against those three modules only, on a
  schedule rather than per push. Record the baseline score in the repository and
  treat a drop as a finding.

### A property test suite over the feature builder
- Where: new file, `Back-End/tests/test_assemble_properties.py`.
- What and why: `test_assemble.py:56` checks swap antisymmetry on one pair. The
  interesting failures live where the clamps in
  `Back-End/nba/features/assemble.py` interact with the differential, which a
  single example cannot reach.
- Fix: Add `hypothesis`, generate `TeamState` pairs over the declared ranges in
  `nba/features/spec.py`, and assert that every `D_` feature negates under swap
  and lands inside its declared bounds. Keep the example test as a fast
  regression.

### A coherence test across the explanation sentences
- Where: new tests beside `Back-End/tests/test_api_contract.py:216`.
- What and why: Regression 2 exists because each sentence is tested in isolation
  and nothing tests them against each other. The product's claim is that the
  number and its reasons are the same arithmetic, so the reasons must also not
  contradict one another.
- Fix: For a payload with most of one roster marked out, assert that no sentence
  asserts a rotation count or availability figure that conflicts with another
  sentence or with the `rotation` block in the same response. Start with the
  availability and rotation_shape pair, since that is the live failure.

### A degradation matrix as an executable table
- Where: new file, `Back-End/tests/test_degradation_matrix.py`.
- What and why: I rediscovered the bundle failure contract this round by hand,
  for the second time, with a scratchpad script that is not in the repository.
  The 16 rows I probed are the deploy states that actually happen: a
  half-copied directory, a truncated file, a stale checksum, an empty
  `metrics.json`. The answers are good today and nothing pins most of them.
- Fix: One parametrised test whose table is the 16 rows, each asserting the
  status and `error.code` on both `/api/health` and `/api/predict`, built from a
  copied bundle in `tmp_path`. The empty `metrics.json` row will fail today,
  which is the point.

## Notes for the next review

- Commands, so this is reproducible. Backend, on a machine with the data:
  `.venv\Scripts\python.exe -m pytest Back-End/tests/ -q -rs --durations=15`
  gave 532 passed, 5 skipped in 382.34s. To reproduce the CI checkout shape
  without a clone, `git archive HEAD | tar -x -C <scratch>` then run the suite
  from the export: 512 passed, 25 skipped in 12.91s. Front end:
  `cd Front-End; $env:CI="true"; npx react-scripts test --watchAll=false` gave
  18 suites, 224 tests, exit 0, and `npx react-scripts build` compiled clean.
- The `git archive` trick is the highest-value thing I did this round and the
  next reviewer should start with it. Every claim about what CI proves is a
  claim about that tree, not about the working tree, and the two now differ by
  25 tests and 369 seconds. It is how I found the floor regression.
- Baseline numbers for build `20261118T162425Z_c08071d`, `bos` at home versus
  `den`: no overrides gives `p_home = 0.4830`, tier `toss_up`,
  `max_abs_sigma 1.64`, not extrapolated. The override ladder is 0.4830, 0.5754,
  0.7269, 0.8062, 0.8421, 0.8725, 0.8890, 0.9080, 0.9205, 0.9235, 0.9247,
  0.9248, then 422 at 12 of 12. Extrapolation first fires at 2 players out.
  Across all 870 ordered pairs `p_home` spans 0.0483 to 0.9716. If any of these
  move, the serving path or the artifact changed.
- Worth watching, and a decision for the owner rather than a defect: 256 of my
  400 random override combinations came back `extrapolated`, so the product's
  headline interactive feature usually produces an answer the product itself
  says is not calibrated. The labelling is honest and the decision to answer and
  label was made deliberately. Whether a feature that is usually out of support
  should be presented as the primary interaction is a product question, and it
  is now measurable.
- Cleared, so nobody re-chases it: all 30 team codes resolve correctly, so the
  loose `endswith` fallback at `nba/api/bundle.py` is still not mis-resolving;
  the `n_rot` and `hhi` constancy under mark-outs is deliberate and documented at
  `nba/features/state.py:90`, not a bug, and only its prose is wrong; the five
  `test_bundle_format.py` skips are a deliberate consequence of removing the
  pickles, not a broken build; and the clamped 6-day rest on a far-future
  `gameDate` keeps the model input inside its training range, so only the
  provenance label is wrong, not the prediction.
- If only one thing is fixed before the next round, fix the CI floor. Every
  other guarantee in this report is enforced by the suite, and the suite's own
  shrink-protection is the one mechanism currently not doing its job. A project
  this well tested can afford to lose a module silently for exactly one round
  before someone trusts a green check that means less than it did.

## Independent verification

An independent skeptic re-ran each claim above against commit `e7412c2`, with
the standing instruction to refute rather than confirm, and to check every
asserted regression against `4be4a16` with `git show` instead of taking the
report's word for it. Four of the five survive; one survives as a defect but
loses its regression framing.

### Claim 1: the CI floor is 97 tests slack

**Verdict: Confirmed.** Corrected severity: should fix, unchanged.

Reproduced the runner shape independently with `git archive HEAD` into a scratch
directory (bundle present, `Back-End/data` holding only `interim/elo_state.json`,
no raw CSVs, no interim pickles) and ran `pytest Back-End/tests -q -rs` with
`NBA_MIN_EXECUTED=415`:

```
collected and attempted : 537
executed (body ran)     : 512  (512 passed, 0 failed)
skipped (body never ran): 25
512 passed, 25 skipped in 11.26s     exit 0
```

512 minus the floor at `.github/workflows/ci.yml:72` is 97 exactly, against the
eleven the comment at `ci.yml:56` to `:71` claims. The comment was accurate when
it was written: `git archive 84cb35c` collects 444 tests, which is the number it
states, so this is drift and not a figure that was ever wrong.

The two-module demonstration holds, with different arithmetic than the report
gives. Collected counts measured per module are `test_api_batch.py` 54 (not 50),
`test_bundle_format.py` 47, `test_api_contract.py` 39 (not 35),
`test_intervals.py` 31, `test_track_record.py` 26, `test_health_contract.py` 14.
On a runner-shaped checkout `test_bundle_format.py` executes 42 of its 47, so the
two largest modules together are 96 executed tests, and 512 minus 96 is 416,
which still clears 415. The conclusion survives on the corrected numbers.

Two attribution details in the report are loose and do not change the finding.
`1f5dba2` and `b836095` are not descendants of `84cb35c`; `git merge-base` with
the is-ancestor flag puts them on parallel worktree branches merged afterwards,
so "three commits after it" should read "three branches merged after it". The
93-test gap itself checks out: 38 plus 51 plus 4 is 93, and 537 minus 444 is 93.

The enforcement gap is real. `grep` for `NBA_MIN_EXECUTED` under
`Back-End/tests/` returns only `conftest.py:17,174,175,187`, which is the
implementation. `Back-End/tests/test_suite_honesty.py:217` asserts the executed
count is non-zero and nothing more. `test_docs_truth.py` reads only `README.md`.
Nothing in the repository compares the floor to a measured count.

### Claim 2: the rotation sentence contradicts the availability sentence

**Verdict: Confirmed.** Corrected severity: should fix.

Reproduced through the Flask test client against the promoted bundle, marking out
`k` of Denver's 12 projected players by `person_id` via
`overrides.awayUnavailable`. The rotation sentence is byte-identical for every
`k` from 0 to 11 while the availability sentence falls monotonically:

```
k=0   ROT: ... Denver Nuggets projects 8 (0.124).   AVL: ... versus 98.5% for Denver Nuggets
k=4   ROT: ... Denver Nuggets projects 8 (0.124).   AVL: ... versus 41.6% for Denver Nuggets
k=6   ROT: ... Denver Nuggets projects 8 (0.124).   AVL: ... versus 19.0% for Denver Nuggets
k=11  ROT: ... Denver Nuggets projects 8 (0.124).   AVL: ... versus 0.1% for Denver Nuggets
k=12  HTTP 422 RosterUnavailable
```

The regression is genuine rather than assumed. At `4be4a16`,
`Back-End/nba/features/state.py` computed `n_rot` as
`sum(1 for w in ws if w >= rot_min_weight)` over `ws = [p.weight ...]`, and
`PlayerSlot.weight` returned `0.0` for a forced-out player, so `n_rot` and `hhi`
did fall on a mark-out and the pair of sentences was coherent. The sentence text
at `narrative.py:164` to `:170` is unchanged from `4be4a16` of the same file,
lines `:59` to `:63`, so the arithmetic moved underneath fixed prose. That is the
report's account and it is correct.

No front-end gate saves it: `KeyFactorsPanel.js:246` renders `g.sentence` for
every group with no filtering, and `grep` for `rotation_shape` across
`Front-End/src` returns nothing, so there is no suppression anywhere.

One correction to the report. The single test touching `rotation_shape`,
`test_api_contract.py:223`, does not check that the group exists; it sits inside
`test_narrative_never_prints_nan_and_names_no_side_when_unknown` and asserts the
prose carries no NaN. The substantive point stands: nothing compares the two
sentences.

Severity is set at should fix rather than lower because the oddity does not need
the extreme case. Four players out is an ordinary injury report, and at `k=4` the
payload already pairs 41.6 percent of minutes available with an unmoved
projection of 8 rotation players.

### Claim 3: the fabricated 0.55 baseline is now labelled and shown to the user

**Verdict: Partly.** Corrected severity: should fix as a defect, but it is a
persisting round 1 finding, not a regression.

The defect reproduces exactly. With `metrics.json` replaced by `{}` in a scratch
copy of the bundle:

```
meta.holdout              : n, log_loss, brier, ece, auc, accuracy, always_home all null
meta.baseline_always_home : 0.55
probability.baseline_distance : {"baseline": 0.55,
                                 "baseline_label": "always-pick-home holdout rate",
                                 "signed_points": -6.7, "abs_points": 6.7, ...}
probability.edge_over_baseline : 0.067
data_quality              : has_non_finite false, non_finite_fields []
limitations               : no line mentions the missing metrics
/api/health               : 200 healthy, model_can_predict true
/api/model                : 200
```

`app.py:1257` and `:1259` are the literal, `app.py:1328` is the field the front
end reads, and `bundle.py:376` is still a bare `json.loads` with `metrics.json`
listed in `REQUIRED_FILES` at `bundle.py:26` for presence only. `grep` for
`metrics` in `Back-End/nba/bundle_format.py` returns nothing, so the report is
right that `metrics.json` carries no checksum envelope while `model.json` and
`team_state.json` do.

What does not survive is the regression framing, and specifically the sentence
"Round 1 the constant fed only `edge_over_baseline`". At `4be4a16`,
`Back-End/api/app.py:229` already read `fold_base = hold.get("always_home", 0.55)`
and `:254` already emitted `"baseline_always_home": fold_base`, and
`4be4a16` of `Front-End/src/components/ProbabilitySplitBar.js` already read
`meta.baseline_always_home` at `:26` and already printed
`home-court baseline {(base * 100).toFixed(1)}%` at `:53`. The fabricated
constant was therefore already rendered to the user in round 1, in the same
words the report quotes as new. What is genuinely new is narrower: the
`baseline_distance` block and its `baseline_label` string at `app.py:545` to
`:556`, and the plain-text restatement at `ProbabilitySplitBar.js:262` to `:267`.
Those make an existing problem read worse; they did not create the exposure.

So the item belongs in the round 1 re-check table as not fixed, and should not be
counted against the inter-round work as a new regression. The fix proposed is
right either way.

### Claim 4: local suite runtime went from 19 seconds to 6 minutes 22 seconds

**Verdict: Partly.** Corrected severity: nice to fix.

The measurement reproduces. On the working tree, which has the raw data and the
interim pickles, `pytest Back-End/tests/ -q` with the durations flag gives
`532 passed, 5 skipped in 390.26s (0:06:30)`, and the slowest entries are
`test_train_serve_parity.py::test_serving_rollup_reproduces_training_rollup_exhaustively`
at 304.38s, then `test_experiments.py` at 22.54s, 13.17s and 9.51s. One test is
78 percent of the run. The claim that CI never pays it also holds: the test is
behind the `INTERIM_READY` gate at `test_train_serve_parity.py:185` and skips on
a runner-shaped checkout, which finishes in 11.26s.

The framing is what does not hold. The round 1 baseline of 19 seconds was
`31 passed in 19.22s`, stated at line 89 of the round 1 report. That is 0.62
seconds per test. Today, with the one exhaustive sweep excluded, 531 tests run in
about 86 seconds, which is 0.16 seconds per test. Per unit of evidence the suite
got roughly four times faster; what happened is that one deliberately exhaustive
new check was added at full cost. "Runtime went from 19 seconds to 6 minutes 22
seconds" compares a 31-test suite to a 537-test one and reads as a performance
regression in the suite, which the numbers do not support. The actionable part,
that one check should sit behind a registered marker, is sound and is why this
stays on the list at all.

### Claim 5: five tests are permanently unrunnable and their skip reason misleads

**Verdict: Confirmed.** Corrected severity: nice to fix, unchanged.

Every component checks out. The five gates are the `skipif` decorators at
`test_bundle_format.py:438`, `:501`, `:825`, `:854` and `:865`, all reading
`PICKLED_BUNDLE is None` with
`reason="no complete pickled bundle under artifacts/CURRENT"`. Listing tracked
files and filtering for the pickle extension returns nothing. No pickled bundle
exists in any of the five build directories under `Back-End/artifacts` on the
developer machine either, so the gate is closed locally as well as in CI.
`test_suite_honesty.py:158` asserts by source inspection that `run_training.py`
contains no `pickle.dump` and names none of the retired bundle files, so no
future build can reopen the gate. A full run on the machine with the data gives
`532 passed, 5 skipped`, and all five skips carry that one reason, so the
"100 percent of the skip report" figure is exact.

Coverage is not lost, as the report says: `test_serving_parity_golden.py` collects
4 tests and all 4 executed in both runs, on the working tree and on the
runner-shaped checkout.

One citation slip. The ignore rule is `.gitignore:20` (`*.pkl`); line 17 is inside
the comment block whose first line, at `.gitignore:12`, is the "No exceptions"
sentence the report quotes.
