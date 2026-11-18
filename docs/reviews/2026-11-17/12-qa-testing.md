# QA and Reliability Review: NBA Game Predictor (commit 4be4a16)

Reviewer: 12-qa-testing. Date: 2026-11-17. Read-only review.

## Grade: 5.5/10

The tests that exist are unusually well designed and the happy path is genuinely
solid, but the suite covers a narrow slice of the product and almost none of the
failure surface, and there are live bugs sitting in the part it does not cover.
On the credit side: 31 tests pass in 19 seconds, and they are the right *kind* of
tests. `test_assemble.py:42` and `test_train_serve_parity.py:98` are real
regression tests pinned to a named historical defect. `test_no_leakage.py:23`
validates the leak detector against a known-bad artifact before trusting it on
clean ones, which is a discipline most projects skip.
`test_no_leakage.py:97` is a shuffled-label control. `test_assemble.py:93`
enforces purity by source inspection. I swept all 870 ordered team pairs through
`/api/predict` and got 870 clean 200s with probabilities spanning 0.0472 to
0.9725, no NaN and no crashes. That is a well-built core.
Against that: the interactive feature the product leads with, marking a player
out, is covered by exactly one test
(`test_train_serve_parity.py:132`) that removes one player and asserts the sign of
the move. Push on it and it breaks badly. Marking Denver's whole roster out
returns HTTP 200 with `"confidence_tier": "coin_flip"` and a body containing bare
`NaN`, which is not valid JSON, so the front end reports that the backend is
down. Marking 11 of 12 out returns 0.9931 from inputs 66 standard deviations
outside the training distribution, labelled "strong" and "calibrated". Five
classes of malformed request return HTTP 500 with an HTML body instead of the
structured error the API otherwise uses. Not one test exercises any error path,
any endpoint other than `/api/predict`, or any bundle failure mode. The front end
has one test and it fails, so `npm test` is red. There is no CI, so nothing runs
the 31 tests at all. And 13 of the 31 are gated on gitignored data, so a fresh
clone runs 18 and reports green. It is not a 7 because the untested surface
contains confirmed wrong answers reaching the user, not merely hypothetical risk.
It is not a 4 because the tested core is correct, fast and thoughtfully
constructed, and I could not break the happy path at all.

### What would raise this by 1 point
- `/api/predict` returns a structured 4xx, never a 500, for all five inputs in the
  Urgent section below: `gameDate` not parseable, `overrides` not an object,
  `awayUnavailable` containing a non-numeric string, `awayUnavailable` an integer,
  `awayUnavailable` containing `null`. One test per case asserting the status code
  and the `error.code`.
- No response body ever contains a bare `NaN` token. Add a test that marks every
  player on one side out and asserts `json.loads(resp.get_data(), parse_constant=...)`
  raises nothing.
- `Front-End/src/App.test.js` passes, so `CI=true npx react-scripts test --watchAll=false`
  exits 0.
- Tests exist for `/api/health`, `/api/model`, `/api/teams` and for the 400, 404
  and 503 paths.

### What would raise this by 3 points
- Everything above, plus:
- A GitHub Actions workflow that runs the Python suite and the front-end suite on
  push, and fails the build on either.
- A monotonicity invariant test: for a fixed matchup, removing players from one
  side one at a time produces a non-decreasing `probability.home`. Today this
  fails at 9 to 10 players out (0.9799 then 0.9724) and collapses at 12 (0.5388).
- An in-support guard: `/api/predict` refuses or explicitly downgrades its
  confidence when any standardised feature exceeds a declared threshold (3 sigma
  is already exceeded at 2 players out). A test asserts the downgrade fires.
- `nba/features/spine.py`, `nba/features/player_index.py` and
  `nba/ingest/readers.py` are executed by at least one test each, on a small
  fixture, so the suite cannot pass green against stale interim pickles. All three
  measured 0 percent executed today.
- Bundle failure modes return 503 from `/api/health`, not 500: truncated pickle,
  non-pickle bytes, missing `team_state.pkl`, missing `metrics.json`, malformed
  `metadata.json`. One test per case.
- Front-end component tests for the five panels plus a hook test for
  `usePrediction` covering a 500 response, a 422 response and an aborted request.

## What I looked at

Opened and read in full: all four test modules plus `conftest.py` in
`Back-End/tests/` (`test_ids.py`, `test_assemble.py`, `test_no_leakage.py`,
`test_train_serve_parity.py`), `Back-End/api/app.py`,
`Back-End/nba/api/bundle.py`, `Back-End/nba/api/teams.py`,
`Back-End/nba/features/state.py`, `Back-End/nba/features/state_store.py`,
`Back-End/nba/features/spec.py`, `Back-End/nba/features/assemble.py` (lines 1 to
120), `Back-End/nba/features/gameframe.py`, `Back-End/nba/explain/narrative.py`,
`Back-End/scripts/refresh_state.py` (lines 1 to 60),
`Front-End/src/App.test.js`, `Front-End/src/setupTests.js`,
`Front-End/src/hooks/usePrediction.js`, `Front-End/package.json`, and the
`toFixed` call sites in `Front-End/src/components/`.

Note on the brief: it describes 6 test files and 31 tests. There are 4 test
modules (`__init__.py` is empty and `conftest.py` holds 5 lines of path setup).
The 31 count is correct and I verified it against `--collect-only`.

Ran: the Python suite (31 passed, 19.22s); the front-end suite (1 failed, exit
255); a stdlib `trace`-based coverage measurement, since `pytest-cov` is not
installed and I did not modify the venv; and eight probe scripts in my scratchpad
against `app.test_client()`. Bundle-corruption probes used a copy of the artifact
bundle in my scratchpad with `paths.ARTIFACTS` monkeypatched, so nothing under
`Back-End/artifacts/` or `Back-End/data/` was written, moved or read for write.

Deliberately not covered: model quality, calibration methodology, Elo and
shrinkage hyperparameters, the leakage argument on its merits, feature selection,
front-end visual design and accessibility, and security beyond the reliability
consequences of `pickle.load`. Another reviewer owns each of those. I also did not
run training or `scripts/refresh_state.py`, per the conduct rules.

Coverage measured by stdlib `trace` over the suite (approximate statement
coverage, and note that module-level-only files such as `nba/config.py` read as 0
percent purely because they import before the tracer starts, so I disregard
those):

```
   0.0%  nba/features/player_index.py                 0/73
   0.0%  nba/features/spine.py                        0/77
   0.0%  nba/ingest/readers.py                        0/49
   0.0%  nba/train/run_training.py                    0/93
  10.4%  nba/features/rotation.py                    11/106
  22.2%  nba/features/rest.py                         8/36
  29.6%  nba/features/team_form.py                    8/27
  53.3%  nba/features/state_store.py                 32/60
  65.9%  api/app.py                                  89/135
  84.3%  nba/explain/narrative.py                    43/51
  91.0%  nba/features/assemble.py                    61/67
```

## Strengths

### The D1 regression is pinned at two layers and both tests are real
- Where: `Back-End/tests/test_assemble.py:42`, `Back-End/tests/test_train_serve_parity.py:98`
- What and why: The unit test varies nine separate away-side fields and asserts
  the vector moves for each. The HTTP test posts five different opponents and
  asserts five distinct probabilities. These are the tests that would have caught
  the original constant-per-home-team defect, and they are written so they fail
  against the old code rather than merely passing against the new.
- Fix: None needed. Keep both.

### The leak detector is validated before it is trusted
- Where: `Back-End/tests/test_no_leakage.py:23`
- What and why: The detector is run against `engineered_features.csv`, the output
  of the old leaking pipeline, and must flag more than 80 percent of the known-bad
  `season_*` and `roster_*` columns while false-positiving on none of the correctly
  shifted `rolling_*` columns. Validating an oracle against a known-bad input
  before pointing it at a clean one is the correct order of operations and is
  rarely done.
- Fix: None needed.

### Lookahead is structurally unexpressible and tested
- Where: `Back-End/nba/features/assemble.py:27`, `Back-End/tests/test_assemble.py:70`
- What and why: `build_matchup_vector` raises `FeatureUnavailable` if either side's
  `as_of` is after tipoff, and a test asserts it. Combined with the two-object
  `MatchupContext` design in `Back-End/nba/features/state.py:78`, the class of bug
  where both sides come from one row cannot be written.
- Fix: None needed.

### Purity is enforced mechanically, not by convention
- Where: `Back-End/tests/test_assemble.py:93`
- What and why: The test reads the source of `build_matchup_vector` and asserts it
  contains no `read_csv`, `read_pickle`, `open(` or `global`. Crude, but it is a
  real tripwire against the single change that would reintroduce train/serve skew.
- Fix: None needed.

### The happy path is robust across the whole input domain
- Where: `Back-End/api/app.py:163`
- What and why: I swept all 870 ordered team-code pairs. Every one returned 200,
  no response contained `NaN`, and `probability.home` spanned 0.0472 to 0.9725.
  All 30 codes in `Back-End/nba/api/teams.py:2` resolve to the team they name, so
  the loose `endswith` fallback in `Back-End/nba/api/bundle.py:58` is not
  mis-resolving anything today.
- Fix: None needed, but see the fallback note under Nice to fix.

### The fail-fast bundle contract works for the two things it checks
- Where: `Back-End/nba/api/bundle.py:38`
- What and why: I truncated `metadata.json`'s `feature_names` by one entry and both
  `/api/health` and `/api/predict` returned 503 `ModelNotLoaded` with the message
  "feature_names in metadata do not match the live spec", refusing to serve. That
  is exactly right, and it is the right instinct generalised too narrowly (see
  Should fix).
- Fix: None needed for these two checks.

### Shuffled-label control is scored against entropy, not a constant
- Where: `Back-End/tests/test_no_leakage.py:97`
- What and why: The control permutes labels and requires the model do no better
  than the base rate, scored against the measured base-rate entropy rather than a
  hardcoded threshold. Because the home-win rate is non-stationary, a fixed number
  would have been meaningless. The test comment says so explicitly.
- Fix: None needed.

## Urgent (fix now)

### Marking a full roster out returns a confident, wrong 200
- Where: `Back-End/nba/features/state.py:43`, `Back-End/api/app.py:189`, `Back-End/nba/features/spec.py:43`
- What and why: `RosterState.aggregates` returns NaN for `talent`, `pm_weighted`,
  `avail_share` and `hhi` when total weight is zero. Every one of those features is
  declared `IMPUTE_PRIOR` with `prior=0.0`, so `build_matchup_vector` substitutes
  zero, which means "the two rosters are identical". The result is that a team with
  literally nobody available is modelled as league-average. Measured, Boston at
  home versus Denver:

  ```
  n_out   p_home   tier
  0       0.4832   lean
  9       0.9799   strong
  10      0.9724   strong      <- non-monotonic, removing a player HELPED Denver
  11      0.9931   strong
  12      0.5388   coin_flip   <- entire roster out, collapses back to a coin flip
  ```

  At 12 out the API tells the user "If these two played 10 times under these
  conditions, the model expects Boston Celtics to win about 5" against a team with
  no players, with `"reconciles": true` and `"edge_over_baseline": 0.0142`. This is
  a wrong answer presented as a calibrated one. The single existing test
  (`Back-End/tests/test_train_serve_parity.py:132`) removes one player and checks
  only the sign, so it passes throughout.
- Fix: In `Back-End/api/app.py`, after building the states, detect a degenerate
  roster (`n_rot == 0` or `avail_share` NaN on either side) and return 422
  `FeatureUnavailable` with a message naming the side, rather than imputing. Change
  the `IMPUTE_PRIOR` prior semantics so "no data" and "exactly league average" are
  distinguishable: either mark the roster features `REQUIRED` at serve time, or add
  an explicit `roster_known` flag the model was trained with. Then add two tests: a
  full-roster-out case asserting 422, and a monotonicity test that removes players
  one at a time and asserts `probability.home` is non-decreasing.

### A 200 response can be invalid JSON, and the front end then says the server is down
- Where: `Back-End/api/app.py:289`, `Back-End/api/app.py:226`, `Front-End/src/hooks/usePrediction.js:53`
- What and why: `jsonify` serialises Python NaN as a bare `NaN` token, which is not
  in the JSON grammar. Verified on the wire, not in a re-serialised dict:

  ```
  HTTP status: 200 | content-type: application/json
  raw body contains bare NaN token: True
     wire bytes ... ion":{"away":{"availability_share":NaN
     wire bytes ... hhi":NaN,"n_rotation":0.0,"talent":NaN
  strict parse (browser-equivalent): REJECTED -> bare NaN
  ```

  And `node -e 'JSON.parse("{\"talent\": NaN}")'` gives
  `SyntaxError: Unexpected token 'N'`. So `await res.json()` at
  `usePrediction.js:53` throws, the throw is caught at `usePrediction.js:60`, and
  because the name is `SyntaxError` rather than `AbortError` the user is shown
  "Could not reach the prediction service. Is the backend running on port 5000?"
  from `usePrediction.js:63`. The backend is running and returned 200. The user is
  sent to debug the wrong thing.
- Fix: Set `app.json.allow_nan = False` on the Flask app so a NaN becomes a loud
  server-side error rather than a silently malformed body, and sanitise every float
  in the response through a helper that maps NaN to `None`. The round-and-emit
  sites to fix are `app.py:289` to `app.py:294` (the `rotation` block),
  `app.py:226` (`_evidence_for`), and `app.py:150` to `app.py:158`. Separately, in
  `usePrediction.js`, distinguish a JSON parse failure from a network failure and
  report them differently. Add a test asserting the response parses under a strict
  parser for the degenerate-roster case.

### Five classes of malformed request return HTTP 500 with an HTML body
- Where: `Back-End/api/app.py:189` (the `try` catches only `FeatureUnavailable`), `Back-End/api/app.py:193`, `Back-End/api/app.py:185`, `Back-End/nba/features/state_store.py:115`
- What and why: The endpoint has a careful structured error contract via `_err` at
  `app.py:53`, and these five inputs bypass it entirely and return Flask's default
  HTML 500 page:

  ```
  gameDate garbage           -> 500   ("gameDate": "not-a-date")
  overrides is a list        -> 500   ("overrides": [1,2])
  overrides is a string      -> 500   ("overrides": "none")
  outlist non-numeric        -> 500   ("awayUnavailable": ["abc"])
  outlist is an int          -> 500   ("awayUnavailable": 203999)
  outlist null member        -> 500   ("awayUnavailable": [null])
  ```

  The causes are `pd.Timestamp(data["gameDate"])` at `app.py:193` raising
  `ValueError` outside any handler, `ov.get(...)` at `app.py:186` raising
  `AttributeError` when `overrides` is not a dict, and
  `set(int(x) for x in forced_out)` at `state_store.py:115` raising `TypeError` or
  `ValueError`. Combined with the previous finding, the front end turns every one
  of these into "Is the backend running on port 5000?". No test covers any of them,
  and `api/app.py` measured 65.9 percent executed.
- Fix: Validate the request body before use. Coerce and check `gameDate` inside a
  `try` that returns 400 `BadRequest`; require `overrides` to be a dict or absent,
  else 400; require `homeUnavailable` and `awayUnavailable` to be lists of
  integers, else 400. Simplest robust form is to widen the `except` at `app.py:200`
  to `except (FeatureUnavailable, ValueError, TypeError, AttributeError, KeyError)`
  returning 422 or 400, but explicit up-front validation is better because it gives
  accurate messages. Add one test per row in the table above asserting the status
  and `error.code`.

### The override UI drives the model tens of sigma outside its training support while claiming calibration
- Where: `Back-End/api/app.py:268`, `Back-End/api/app.py:71`, `Back-End/artifacts/20260908T202607Z_c08071d/metadata.json` (`scaler_scale`)
- What and why: `D_avail` has a training standard deviation of 0.0528 and `D_hhi`
  of 0.0135. Marking players out moves these features by amounts those scales
  cannot absorb. Measured, in training standard deviations:

  ```
  n_out  p_home   tier       max|z|
  1      0.5408   coin_flip  D_hhi  z=-2.9
  2      0.7007   clear      D_hhi  z=-4.4
  3      0.7966   strong     D_avail z=+6.9
  6      0.8994   strong     D_hhi  z=-21.4
  11     0.9931   strong     D_hhi  z=-66.5
  ```

  Two players out is already 4.4 sigma outside support and shifts the call from
  0.4832 to 0.7007. The response nonetheless reports
  `"calibrated": true, "calibration_method": "platt_prior_season"` at
  `app.py:270` and a `confidence_tier` of "clear" or "strong" from `_confidence` at
  `app.py:71`. The measured ECE of 0.0148 was established on real games, where
  these features sit near zero; it says nothing about a hypothetical roster with
  three players. The product is making a calibration claim the code does not
  support for the one input the user actually manipulates.
- Fix: Compute the standardised feature vector at serve time (the means and scales
  are already in `b.meta`) and carry a `support` block in the response: the max
  absolute z, and an `in_support` boolean against a declared threshold such as 3.
  When out of support, force `confidence_tier` to a new `"extrapolated"` tier, set
  `calibrated` to false, and add a line to `limitations`. Add a test asserting that
  two or more players out flips `in_support` to false and that `calibrated` is no
  longer true.

### The explanation prints "nan" to the user and makes factually inverted claims
- Where: `Back-End/nba/explain/narrative.py:52`, `Back-End/nba/explain/narrative.py:31`, `Back-End/nba/explain/narrative.py:59`
- What and why: `_fmt` at `narrative.py:9` correctly renders NaN as "-", but it is
  applied only to the level values in two of six templates and never to any delta,
  and the availability and rotation templates bypass it completely. Worse, every
  "who is worse" decision is a bare comparison, and NaN comparisons are always
  false, so the branch silently falls through to the wrong team. Actual strings
  returned by the API with Denver's roster fully marked out:

  ```
  availability:  "Boston Celtics projects 91.2% of its usual rotation minutes
                  available versus nan% for Denver Nuggets; Boston Celtics is
                  missing more of its regular rotation."
  rotation_shape:"Boston Celtics projects 10 rotation players (concentration
                  0.102); Denver Nuggets projects 0 (nan)."
  player_talent: "... a nan-point edge to Denver Nuggets."
  ```

  Boston has ten available players and Denver has none, and the app tells the user
  Boston is missing more of its rotation and that the talent edge goes to Denver.
  `narrative.py:54` is the inversion: `worse = an if d > 0 else hn` with `d` NaN
  selects the home team. `narrative.py:33` is the same pattern for talent. The
  narrative module measured 84.3 percent executed, so the NaN branches are
  precisely what is not run.
- Fix: Guard every template on NaN before composing. Add an early
  `if any(v != v for v in (...)): return "<group> could not be computed for this
  matchup."` per template, apply `_fmt` to the deltas as well as the levels, and
  replace the `d > 0` branches with an explicit three-way check that treats NaN as
  "unknown" rather than falling through to the home team. Add a test that builds a
  degenerate state and asserts no returned sentence contains "nan" and that no
  sentence names a side as worse when that side's value is unknown.

## Should fix

### The test suite can pass green against stale interim pickles
- Where: `Back-End/nba/features/gameframe.py:11`, `Back-End/nba/features/assemble.py:78`, `Back-End/tests/test_train_serve_parity.py:29`
- What and why: Every data-dependent test reads precomputed pickles from
  `data/interim` rather than building them. Measured execution: `spine.py` 0/77,
  `player_index.py` 0/73, `readers.py` 0/49, `run_training.py` 0/93,
  `rotation.py` 11/106. So the modules that *produce* the features are never run
  by the suite, and there is no provenance or freshness check anywhere (I grepped
  for `mtime`, `sha256`, `hashlib`, `provenance`, `stale`, `fresh`: the only hits
  are `spec_hash` in `run_training.py:25` and `:122`, which hashes only the feature
  names). Someone can break `spine.py` or `player_index.py` outright and the suite
  stays green against pickles built by the old code. The train/serve parity test is
  weaker than it reads for the same reason: `test_train_serve_parity.py:30` compares
  the serving path against `rotation.pkl` on disk, not against freshly run training
  code.
- Fix: Add a small committed fixture (a few hundred synthetic team-game and
  player-game rows) and run `spine.build`, `player_index.build` and
  `rotation.build` against it in tests, asserting known outputs. Separately, write
  a `provenance.json` into `data/interim` at build time recording the git SHA of
  `nba/features/` and the source file hashes, and add a test that skips loudly (not
  silently) when the pickles were built from a different SHA than the working tree.

### Bundle corruption escapes the fail-fast contract as a 500, including on /api/health
- Where: `Back-End/nba/api/bundle.py:23`, `Back-End/api/app.py:87`
- What and why: `StateBundle.__init__` raises `BundleError` for exactly two
  conditions (missing directory, and the shape and feature-name checks at
  `bundle.py:38` to `bundle.py:45`). Everything else propagates raw, and the
  handlers at `app.py:91` and `app.py:166` only catch `BundleError`. Measured
  against a scratchpad copy of the bundle:

  ```
  no CURRENT              health 503  predict 503   (correct)
  CURRENT -> missing dir  health 503  predict 503   (correct)
  feature_names mismatch  health 503  predict 503   (correct)
  truncated model.pkl     health 500  predict 500
  garbage model.pkl       health 500  predict 500
  team_state.pkl missing  health 500  predict 500
  metadata.json malformed health 500  predict 500
  metrics.json missing    health 500  predict 500
  ```

  `/api/health` is the endpoint a load balancer or a monitor polls, and for five
  real artifact defects it returns an HTML 500 rather than the structured
  `ModelNotLoaded` 503 it was built to return. A deploy that half-copies the
  bundle directory presents as a generic crash.
- Fix: Wrap the whole body of `StateBundle.__init__` so that
  `pickle.UnpicklingError`, `EOFError`, `OSError`, `KeyError` and
  `json.JSONDecodeError` are re-raised as `BundleError` with the offending filename
  in the message. Add a test per row above asserting 503 and
  `error.code == "ModelNotLoaded"`.

### A failed bundle load is retried on every single request
- Where: `Back-End/api/app.py:46`
- What and why: `get_bundle` only caches success. `BUNDLE` stays `None` after any
  failure, so every subsequent request re-attempts the full load: two pickle loads
  plus two JSON reads. With a corrupt or missing artifact that is a repeated disk
  hit and a repeated stack trace per request, which is the worst time to add load.
- Fix: Cache the failure too. Store the exception in a module-level
  `BUNDLE_ERROR` with a timestamp and re-raise it directly for a cooldown window
  (30 to 60 seconds) before retrying. Add a test asserting the loader is invoked
  once across several failing requests.

### Bundle load has no lock, so concurrent cold-start requests each load it
- Where: `Back-End/api/app.py:46`
- What and why: `get_bundle` is a check-then-set on a module global with no
  mutex. Measured with eight concurrent `/api/health` requests against a cleared
  `BUNDLE`: `load_current` was called 8 times for 8 requests. The docstring at
  `app.py:14` recommends `waitress-serve`, which is threaded, so this is the
  deployed configuration. It is not a correctness bug because the loads are
  idempotent, but it multiplies cold-start cost and memory churn by the thread
  count at exactly the moment the service is coming up.
- Fix: Guard with a `threading.Lock` and re-check `BUNDLE` inside the lock. Better,
  load the bundle eagerly at import so a bad artifact fails the process start
  rather than the first request.

### The only front-end test fails, so npm test is red
- Where: `Front-End/src/App.test.js:4`
- What and why: The CRA default test asserts the text "learn react" is present.
  That string appears nowhere in `Front-End/src/` except the test itself, which I
  confirmed by grep. Running it:

  ```
  CI=true npx react-scripts test --watchAll=false
  FAIL src/App.test.js
    x renders learn react link (81 ms)
    TestingLibraryElementError: Unable to find an element with the text: /learn react/i
  exit code 255
  ```

  A permanently red suite is worse than no suite: it trains everyone to ignore the
  signal, which is consistent with the untested front-end bugs found in this
  review.
- Fix: Replace it with a test that reflects the app. `render(<App />)` with `fetch`
  mocked, then assert the heading "Game Predictor" and the subtitle "Calibrated win
  probability with the reasoning shown" render, both of which I verified are in the
  actual DOM output. Then build out from there.

### No CI, so nothing ever runs the 31 tests
- Where: repository root (no `.github/` directory exists)
- What and why: I checked for `.github`, and for any `*.yml`, `*.yaml`,
  `pytest.ini`, `setup.cfg` or `pyproject.toml` at depth 3. The only match in the
  whole repo is `Back-End/config/requirements.txt`. The suite is good and fast (19
  seconds) and is entirely dependent on a human remembering to run it. The red
  front-end test has presumably been red since the rebuild for exactly this reason.
- Fix: Add `.github/workflows/test.yml` running the Python suite and the front-end
  suite on push and pull request. The Python job needs the data-dependent tests
  skipped (see the next finding), so give it an explicit marker so the skip is a
  deliberate CI decision rather than an accident.

### 13 of 31 tests are environment-gated and skip silently, so a fresh clone reports green
- Where: `Back-End/tests/test_no_leakage.py:13`, `Back-End/tests/test_train_serve_parity.py:19`, `Back-End/tests/test_ids.py:76`
- What and why: `test_no_leakage.py` has a module-level `pytestmark` skipif on
  `data/interim/team_games.pkl`, covering all 5 of its tests. All 5 tests in
  `test_train_serve_parity.py` are gated on `artifacts/CURRENT` or
  `data/interim/rotation.pkl`. Three tests in `test_ids.py` are gated on
  `data/raw/Games.csv`. That is 13 of 31. The brief states that `data/raw` and
  `data/processed` are gitignored, and `artifacts/` is build output, so a fresh
  clone runs 18 tests, skips 13, and exits 0. Every leakage guard, every
  train/serve parity check and every API-level regression test is in the skipped
  set, including both D1 regression tests at the HTTP layer. The suite reports
  success in exactly the configuration where it is proving almost nothing.
- Fix: Make the gating loud. Add a `tests/test_environment.py` that reports which
  tiers are available and, when an environment variable such as
  `NBA_REQUIRE_FULL_SUITE=1` is set, fails rather than skips. Set that variable in
  the CI job that has the data, and have the no-data CI job print the skip count
  prominently. Replace `-q` in the documented command with `-q -rs` so skips are
  always listed; I had to pass `-rs` myself to see them.

### Zero tests for the API error contract or for three of the four endpoints
- Where: `Back-End/tests/test_train_serve_parity.py` (the only file touching HTTP), `Back-End/api/app.py:87`, `:97`, `:121`, `:309`
- What and why: The four HTTP tests all post a valid `/api/predict` body. Nothing
  tests `/api/health`, `/api/model`, `/api/teams` or `/`, and nothing tests any of
  the five error paths the endpoint carefully implements (400 missing teams, 400
  same team, 404 unknown code, 422 `FeatureUnavailable`, 503 `ModelNotLoaded`).
  `api/app.py` measured 65.9 percent executed and the missing third is the error
  handling. I verified by hand that the implemented paths do work (400 on empty
  body, 400 on same team including the `BOS`/`bos` case-mixed variant, 404 on
  `xyz`, 405 on GET, 400 on malformed JSON and on a form content type), so this is
  untested working code rather than untested broken code, but nothing stops it
  regressing.
- Fix: Add `tests/test_api_contract.py` covering each endpoint's success shape and
  each error code, asserting status, `error.code` and the presence of
  `error.request_id`.

### An override the server did not apply still returns 200 with no indication
- Where: `Back-End/api/app.py:185`, `Back-End/nba/features/state_store.py:115`
- What and why: Two distinct inputs produce a 200 whose prediction is byte-identical
  to the no-override baseline, with nothing in the response saying the override was
  ignored:

  ```
  "awayUnavailable": [999999999]   -> 200, p_home=0.4832, marked_out list: []
  "awayUnavailable": "203999"      -> 200, p_home=0.4832, marked_out list: []
  ```

  The first is a person_id not on the roster. The second is more insidious:
  `set(int(x) for x in "203999")` iterates the *characters*, yielding `{0,2,3,9}`,
  which match no real person_id, so the string is silently accepted and silently
  does nothing. A client that sends a scalar instead of a list gets a confident
  answer to a question it did not ask. The response has no field a caller could
  check: I confirmed the top-level keys are only `explanation`, `limitations`,
  `matchup`, `meta`, `players`, `probability`, `rotation`.
- Fix: Validate that each requested id exists on the named side's roster and return
  400 `BadRequest` naming the unknown ids, or at minimum echo an
  `overrides_applied` block listing accepted and rejected ids. Reject a non-list
  `awayUnavailable` outright rather than iterating it. Add tests for both rows.

### An empty metrics.json serves predictions with silently null quality claims
- Where: `Back-End/nba/api/bundle.py:30`, `Back-End/api/app.py:103`, `Back-End/api/app.py:228`
- What and why: With `metrics.json` replaced by `{}`, both `/api/health` and
  `/api/predict` returned 200. `/api/model` then reports every holdout figure as
  null, and `app.py:229` silently falls back to `fold_base = 0.55` for the baseline
  that `_confidence` and `edge_over_baseline` are computed against. The honesty
  panel is the product's main integrity claim and it degrades to em-dashes without
  anyone being told why. `Front-End/src/components/ModelHonestyPanel.js:32` to
  `:42` does guard on `!= null`, so it renders gracefully, which makes the
  degradation invisible rather than obvious.
- Fix: Validate in `StateBundle.__init__` that `metrics["holdout"]` exists and
  contains the keys the API advertises at `app.py:112`, and raise `BundleError`
  otherwise. Remove the `0.55` literal fallback at `app.py:229` so a missing
  baseline cannot be papered over. Add a test asserting 503 for an empty
  `metrics.json`.

### gameDate is accepted arbitrarily far in the future with rest pinned to a constant
- Where: `Back-End/api/app.py:193`, `Back-End/nba/features/state_store.py:88`
- What and why: `{"gameDate": "3000-01-01"}` returns 200 with
  `"game_date": "3000-01-01 00:00:00"`. The rest features are not recomputed for
  that date: `build_serving_state` hardcodes `"rest_c": 2.0, "b2b": 0` at
  `state_store.py:90` to `:91` because the next game is unscheduled in the
  snapshot, and `state_from_dict` only overrides them if the caller passes
  `rest_c`, which `app.py` never does. So the API labels a response with a date 974
  years out while modelling it as a normal two-day rest gap. No test covers any
  `gameDate` value.
- Fix: Bound `gameDate` to a sane window relative to `state_as_of` (for example
  `as_of` to `as_of + 14 days`) and return 400 outside it. When a date is supplied,
  derive `rest_c` and `b2b` from `last_game_date` rather than serving the
  placeholder. Add tests for an out-of-window date and for a date that should
  produce a back-to-back.

## Nice to fix

### usePrediction can leave the loading bar on forever
- Where: `Front-End/src/hooks/usePrediction.js:26`, `Front-End/src/App.js:70`
- What and why: Read from the code, not reproduced in a browser. `run` sets
  `loading` true at `usePrediction.js:38` and only clears it in the `finally` at
  `:65`, which lives inside the 350ms debounce timer. The guard at `:27` to `:31`
  returns early without touching `loading`. So if the user selects the same team
  for both sides while a debounce timer is pending, the cleanup at `:69` clears the
  timer (so the `finally` never runs) and the re-invoked `run` takes the early
  return. `loading` stays true, and `App.js:70` renders `<LinearProgress />`
  indefinitely alongside the "Pick two different teams." alert.
- Fix: Call `setLoading(false)` in the early-return branch at
  `usePrediction.js:28`. Add a hook test with fake timers covering the transition
  from a valid pair to a same-team pair mid-debounce.

### Unguarded toFixed calls will throw on a null numeric field
- Where: `Front-End/src/components/PlayerImpactPanel.js:52`, `:27`, `Front-End/src/components/KeyFactorsPanel.js:42`
- What and why: `p.exp_minutes.toFixed(1)`, `p.gs36.toFixed(1)`,
  `p.contribution.toFixed(2)`, `total.toFixed(2)` and `g.logodds.toFixed(3)` are
  called without a null check, so a null would throw a TypeError during render and
  blank the panel with no error boundary. The API currently always populates these,
  so the risk is latent rather than live, and it becomes live the moment the NaN
  sanitisation recommended above converts NaN to null.
  `ModelHonestyPanel.js:32` to `:42` shows the correct pattern already in the
  codebase.
- Fix: Apply the `ModelHonestyPanel` pattern (`x != null ? x.toFixed(n) : '-'`) at
  the five sites, and add an error boundary around the panel area. Add component
  tests rendering each panel with a null-bearing fixture.

### axios is a dependency but the app uses fetch
- Where: `Front-End/package.json` (dependencies), `Front-End/src/hooks/usePrediction.js:43`
- What and why: `axios` is declared at `^1.9.0` and the only HTTP call in the app
  uses the native `fetch` at `usePrediction.js:43`. A grep of `src/` finds no axios
  import. It is dead weight in the bundle and in the dependency audit surface.
- Fix: Remove `axios` from `package.json`, or use it and drop the hand-rolled
  abort and debounce logic.

### The bundle code resolver has a loose fallback that could mis-resolve
- Where: `Back-End/nba/api/bundle.py:58`
- What and why: After an exact lookup fails, `resolve` iterates `self._by_code` and
  returns the first key where `key.endswith(" " + s)`. Dict iteration order is
  insertion order, so if two franchises ever shared a trailing word the result
  would depend on load order rather than intent. I verified all 30 codes in
  `teams.py` currently resolve to the correct team, so this is not biting today,
  and the exact-match path at `bundle.py:56` handles all 30. It is a latent
  ambiguity with no test.
- Fix: Either drop the fallback loop and require an exact match, or collect all
  matches and raise on ambiguity rather than returning the first. Add a test with
  two synthetic teams sharing a trailing word asserting the ambiguity is detected.

### The documented test command hides skips
- Where: brief's command `cd Back-End; .venv\Scripts\python.exe -m pytest tests/ -q`
- What and why: With `-q` alone the output is `31 passed in 19.22s` and gives no
  hint that 13 tests are environment-gated. I had to add `-rs` to see the skip
  reasons. Anyone running the documented command on a machine without the data sees
  a shorter green line and no warning.
- Fix: Document `-q -rs` instead, and add a `pytest.ini` with
  `addopts = -rs --strict-markers` so this is the default. There is no pytest
  config file in the repo at all today.

## Improvements to existing systems

### Turn the swap-symmetry test into a property test
- Where: `Back-End/tests/test_assemble.py:56`
- What and why: The anti-symmetry assertion is the strongest invariant in the
  system and it is currently checked on exactly one hand-picked pair of states. A
  property test over generated states would cover the sign-flip and clipping
  interactions that a single example cannot, particularly around the `lo`/`hi`
  clamps at `Back-End/nba/features/assemble.py:46` where clipping is applied after
  the differential and could break anti-symmetry for asymmetric bounds.
- Fix: Add `hypothesis` and generate `TeamState` pairs over the declared feature
  ranges in `Back-End/nba/features/spec.py:40`, asserting that every `D_` feature
  negates under swap and that every value lands within `[lo, hi]`. Keep the
  existing example test as a fast regression.

### Make the train/serve parity test compare code to code, not code to artifact
- Where: `Back-End/tests/test_train_serve_parity.py:24`
- What and why: The test reads `rotation.pkl` from disk as the training-side truth,
  so it proves the serving path agrees with a stored file rather than with the
  training code as it exists in the working tree. Since `rotation.py` measured
  10.4 percent executed, a change to the training rollup would not be caught. The
  test's docstring claims it is "the strongest available check", which is true only
  because no fixture exists to run both paths.
- Fix: Build both sides in the test from the same small committed fixture: call the
  `rotation.py` builder directly and `_latest_roster` from `state_store.py`, then
  compare. Keep the artifact comparison as a separate, clearly labelled
  integration check.

### Record a golden response and assert against it
- Where: `Back-End/tests/test_train_serve_parity.py:66`
- What and why: The existing test asserts the API probability matches a
  recomputation from the same bundle, which catches wiring errors but not artifact
  drift: if the bundle silently changed, both sides move together and the test
  still passes. There is no recorded expected value anywhere.
- Fix: Commit a golden JSON for two or three fixed matchups (probability,
  per-group log-odds, rotation aggregates) keyed by `build_id`, and assert the
  current bundle reproduces them. When the bundle legitimately changes, the diff in
  the golden file becomes the review artifact.

### Validate the request body declaratively
- Where: `Back-End/api/app.py:170`
- What and why: `predict` does ad-hoc extraction across `app.py:170` to `:187` with
  `_team_code` at `:58` coercing anything to a string. That is why
  `{"homeTeam": ["bos"]}` produces the message "unknown team code: ['bos']", which
  leaks a Python repr into a user-facing string, and why the five 500s exist. The
  validation logic is spread across three functions and two modules.
- Fix: Define a schema (pydantic or marshmallow) for the predict request: two
  required team codes from a closed enum, optional ISO `gameDate`, optional
  `overrides` object with two optional integer-list fields. Return 400 with field
  level errors on failure. Then test the schema directly, which is far cheaper than
  testing it through HTTP.

### Add a fuzz and sweep harness to the suite
- Where: new file, exercising `Back-End/api/app.py:163`
- What and why: The 870-pair sweep I ran by hand is cheap (a few seconds in-process
  via `app.test_client()`) and it is exactly the check that would have caught the
  original D1 defect and would catch any future NaN or 500 regression across the
  input domain. It currently exists nowhere.
- Fix: Add `tests/test_sweep.py` iterating all ordered team pairs, asserting 200,
  asserting the raw body contains no bare `NaN` under a strict parser, and
  asserting `0 < probability.home < 1`. Add a second pass with a random subset of
  override combinations once the degenerate-roster fix lands.

### Strengthen the leak detector test so the threshold cannot silently rot
- Where: `Back-End/tests/test_no_leakage.py:44`
- What and why: The detector must catch more than 80 percent of known-leaking
  columns. The test does not record what it actually caught, so a slow decay from
  100 percent to 81 percent would never be noticed. The same test is also one of
  the 13 that skip without the legacy artifact present.
- Fix: Assert the caught count equals a recorded exact number for the committed
  legacy file, and print the ratio on success. If the legacy CSV is too large to
  commit, extract a few hundred rows of it as a fixture so the test stops being
  environment-gated.

## New things to add

### A front-end test suite
- Where: `Front-End/src/` (only `App.test.js` exists, and it fails)
- What and why: There are five panel components, a hook with non-trivial race
  handling, and a colour library, and the entire test budget is one broken CRA
  default. Every front-end defect in this review (the misleading network error, the
  stuck loading bar, the unguarded `toFixed` calls) is in code a basic test would
  have touched.
- Fix: Add `msw` to mock the API, then: a `usePrediction` test per branch (success,
  400 with a JSON error body, 500 with an HTML body, invalid-JSON body, abort,
  same-team guard); a render test per panel against a committed fixture response
  plus a null-bearing variant; and one integration test driving `TeamPicker` to a
  rendered probability. Wire `npm test -- --watchAll=false` into CI.

### A degenerate-input test module
- Where: new file `Back-End/tests/test_degenerate_inputs.py`
- What and why: Every bug in my Urgent section was found in under an hour by
  sending inputs nobody had tried. There is no home in the suite for that class of
  test, which is why they survived the rebuild.
- Fix: One module collecting them all: full roster out, all but one out, bogus
  person_id, scalar instead of list, non-numeric id, null id, non-dict overrides,
  unparseable `gameDate`, far-future `gameDate`, same team, unknown code, empty
  body, wrong content type. Assert status, `error.code`, strict-JSON parseability,
  and absence of "nan" in any user-facing string.

### A staleness guard on the served state
- Where: `Back-End/api/app.py:87`, `Back-End/nba/api/bundle.py:29`
- What and why: `metadata.json` records `state_as_of: 2025-12-07 15:00:00`. Today
  is 2026-11-17, so the service is answering "who wins this matchup" from Elo
  ratings and rosters 11 months old. The docs disclose that no live refresh exists,
  and `Front-End/src/components/ModelHonestyPanel.js:64` does render a
  "state as of" chip, so this is not hidden. What is new is that there is no
  code-level guard and no test: nothing in `bundle.py`, `app.py` or the suite
  asserts the served state is within any window of the current date, so the
  11-month gap and a 3-day gap are indistinguishable to the system and to
  monitoring.
- Fix: Compute `age_days = now - state_as_of` in the bundle and expose it in
  `/api/health` and in `predict`'s `meta`. Degrade `/api/health` to a warning
  status past a declared threshold (say 7 days) so a monitor can see it, and add a
  `limitations` line stating the age in days rather than only the date. Add a test
  asserting the age field is present and that the warning fires for a synthetic old
  bundle.

### Coverage measurement in the toolchain
- Where: `Back-End/config/requirements.txt`
- What and why: `pytest-cov` is not installed, so I had to measure with the stdlib
  `trace` module to produce the numbers in this report. Without coverage in the
  normal workflow, nobody could see that `rotation.py` (described in the brief as
  the core of the model) runs 11 of its 106 statements, or that the whole ingest and
  build path runs none.
- Fix: Add `pytest-cov` to requirements, add `--cov=nba --cov=api
  --cov-report=term-missing` to the `pytest.ini` addopts, and print the report in
  CI. Do not set a global threshold yet; the useful signal is the per-module table.

### A smoke test against a real server process
- Where: `Back-End/api/app.py:316`
- What and why: Every HTTP test uses `app.test_client()`, which bypasses the WSGI
  server, CORS, and the `__main__` startup path at `app.py:316` to `:323`. The
  docstring recommends `waitress-serve`, and nothing verifies the app starts under
  it or that the documented startup failure (`FATAL:` then exit 1 at `app.py:319`)
  actually behaves that way.
- Fix: Add a CI step that starts `waitress-serve --port=5000 api.app:app`, polls
  `/api/health` until ready, posts one prediction, and asserts the CORS headers the
  front end needs are present. Add a second step asserting a missing
  `artifacts/CURRENT` makes `python api/app.py` exit non-zero with the `FATAL:`
  message.

## Notes for the next review

- Commands used, so these are reproducible. Backend suite:
  `cd C:\Users\luke\CodingProjects\NBAGamePredictor\Back-End; .venv\Scripts\python.exe -m pytest tests/ -q -rs`
  gave `31 passed in 19.22s`. Front end:
  `cd C:\Users\luke\CodingProjects\NBAGamePredictor\Front-End; $env:CI="true"; npx react-scripts test --watchAll=false`
  gave `FAIL src/App.test.js`, exit 255.
- All probe scripts are in my scratchpad and are not part of the repo. They drive
  `app.test_client()` directly after `get_bundle()`. The bundle-corruption probe
  copies the live bundle into the scratchpad and monkeypatches `paths.ARTIFACTS`,
  so nothing under `Back-End/artifacts/` or `Back-End/data/` was modified. If the
  next reviewer wants them re-run, they are quick to rewrite from the tables above.
- Baseline numbers to compare against next round, all for `bos` at home versus
  `den` on build `20260908T202607Z_c08071d`: no overrides gives `p_home=0.4832`,
  tier `lean`. The full override ladder is in the Urgent section. If any of those
  numbers move, something in the serving path or the artifact changed.
- One thing I checked and cleared, so nobody re-chases it: the em dash characters
  in `Back-End/nba/explain/narrative.py:36`, `:70`, `:79` and `:90` are correct
  UTF-8 in the source. They rendered as a replacement character in my terminal
  only, not in the API response.
- Also cleared: all 30 team codes in `Back-End/nba/api/teams.py` resolve to the
  correct franchise, and `p(A@B) + p(B@A)` across all 435 unordered pairs falls in
  1.0197 to 1.1388, which is the expected consequence of a constant home-court
  offset in log-odds passing through a nonlinear link, not an asymmetry bug.
- The highest-value single change for the next round is the degenerate-roster fix,
  because it closes three of the five Urgent findings at once (the wrong answer, the
  invalid JSON, and the "nan" narrative strings) and the test for it is four lines.
- Worth watching: if the NaN sanitisation lands as "map NaN to null" without the
  front-end `toFixed` guards landing at the same time, the Urgent JSON bug converts
  into a front-end render crash. Those two changes must ship together.

## Independent verification

An independent skeptic re-ran every Urgent claim against the code at commit 4be4a16,
with the live bundle `20260908T202607Z_c08071d` and the Flask test client. Each claim
was attacked rather than confirmed. Test suite baseline: 31 passed in 4.83s
(`.venv\Scripts\python.exe -m pytest tests/ -q`).

### 1. Marking a full roster out returns a confident, wrong 200

**Verdict: Confirmed. Corrected severity: urgent.**

Reproduced exactly. Driving `/api/predict` with `homeTeam=bos`, `awayTeam=den` and
`overrides.awayUnavailable` set to the first k of Denver's 12 roster person_ids gave,
for k = 0 to 12: 0.4832 (lean), 0.5408, 0.7007, 0.7966, 0.8370, 0.8846, 0.8994, 0.9007,
0.9646, 0.9799, 0.9724, 0.9931, 0.5388 (coin_flip). Every number in the claim matches
to four decimals, including the non-monotonic step at 9 to 10.

Mechanism verified rather than inferred. `nba/features/state.py:43-46` returns NaN for
talent, pm_weighted, avail_share and hhi when total weight is zero;
`nba/features/spec.py:43-58` declares those differentials IMPUTE_PRIOR with prior 0.0;
`nba/features/assemble.py:41-43` substitutes the prior. Dumping the feature vector at
k=11 versus k=12 shows D_talent 4.049 to 0.000, D_pm 3.428 to 0.000, D_avail 0.911 to
0.000, D_hhi -0.898 to 0.000, which is the entire 0.9931 to 0.5388 collapse.

The non-monotonicity is not a rounding artifact. Denver's away HHI goes 0.6893 at k=9
to 0.5000 at k=10, because the 10th removal (Jalen Pickett, exp_min 3.84) leaves two
equal-weight players (0.63 projected minutes, 0.4 participation each), so concentration
falls. With the fitted D_hhi coefficient of -0.0377, less concentration on the away side
costs the home team. Removing a player genuinely helped Denver.

Two attempted refutations failed. First, reachability: the UI only renders the top 12
players per side (`api/app.py:238`), so I checked whether a full roster can be marked
out by clicking. Six teams have 12 or fewer roster slots (atl 12, den 12, hou 12,
mem 12, min 10, sac 10), so for those the degenerate state is reachable in 10 to 12
clicks with no crafted request. For 13 and 14 slot teams it takes two passes, because
forced-out players carry weight 0.0 and sort to the bottom of the 12-row list while the
front end keeps the ids in `forcedOut` state. Reachable either way. Second, test
coverage: `tests/test_train_serve_parity.py:132-144` removes one player and asserts only
`home > base` and `away talent < base talent`; grepping `tests/` for 422, monotonicity
or isnan finds nothing covering the degenerate case. The claim's characterisation of the
test is accurate.

One correction, which does not change the severity. The claim says all four roster
features impute to zero so "the two rosters are identical" and the team is "modelled as
league-average". `n_rot` is returned as literal `0`, not NaN (state.py:45), so D_n_rot
stays at 10.0 and is never imputed. That is why k=12 lands at 0.5388 rather than at the
no-override 0.4832: rotation depth still favours Boston. The vector is not "identical
rosters", it is "identical talent, availability and concentration, with a 10 player
depth edge". The user-facing defect is unchanged.

### 2. A 200 response can be invalid JSON, and the front end then says the server is down

**Verdict: Confirmed. Corrected severity: urgent.**

Verified on the wire, not from a re-serialised dict. The k=12 response is status 200,
`Content-Type: application/json`, and the raw body contains six bare `NaN` tokens,
including `"rotation":{"away":{"availability_share":NaN,"minutes_hhi":NaN,"n_rotation":0.0,"talent":NaN}`
(from `api/app.py:292-294`), plus `"evidence":{"away_hhi":NaN` and `"evidence":{"away":NaN`
from `_evidence_for` at `api/app.py:148-154`. Parsing that body with
`json.loads(raw, parse_constant=...)` raised on the constant, while parsing it leniently
succeeded, which is exactly why a re-serialised check would have missed this.

Independently confirmed the client side: `node -e` on `JSON.parse` of a one-key object
whose value is a bare NaN token throws `SyntaxError: Unexpected token 'N'`. Browser
`res.json()` uses the same grammar. `Front-End/src/hooks/usePrediction.js:53` awaits
`res.json()` before the `id !== seq.current` guard, so the throw happens first; the catch
at line 61 tests only for `AbortError`, and line 63 then sets "Could not reach the
prediction service. Is the backend running on port 5000?" on a 200 from a healthy
backend. Confirmed.

Narrowing worth recording. I swept all 30 teams with no overrides and found zero
responses containing `NaN`, `Infinity` or `-Infinity`, and no team carries a natural NaN
in talent, avail_share, hhi, std_net or n_rot in the shipped bundle. So the malformed
body is not a general property of the endpoint: it requires a fully marked out roster
(or any future state with an empty roster). That makes the trigger narrow but, per
finding 1, still a plain sequence of clicks. Severity stands.

### 3. Five classes of malformed request return HTTP 500 with an HTML body

**Verdict: Confirmed. Corrected severity: should-fix.**

All six listed inputs reproduce as status 500 with `Content-Type: text/html; charset=utf-8`
and a body beginning with an HTML doctype: `gameDate: "not-a-date"`, `overrides: [1,2]`,
`overrides: "none"`, `awayUnavailable: ["abc"]`, `awayUnavailable: 203999`,
`awayUnavailable: [null]`. The tracebacks confirm the stated causes, for example
`TypeError: int() argument must be ... not 'NoneType'` raised at
`nba/features/state_store.py:115` and reaching the client because the try at
`api/app.py:189` only excepts `FeatureUnavailable` at `api/app.py:200`. Controls behaved:
`overrides: null`, a past `gameDate` and a future `gameDate` all returned 200 JSON. No
test touches any of these.

I am lowering severity from urgent to should-fix, for two reasons the original finding
does not weigh. First, none of the six is reachable from the product.
`Front-End/src/App.js:20-25` is the only caller and always sends
`{homeTeam, awayTeam, overrides: {homeUnavailable: int[], awayUnavailable: int[]}}`;
`gameDate` is never sent by any front-end file. These are hand-crafted or
third-party-client inputs. Second, the stated user-facing consequence ("the front end
turns every one of these into 'Is the backend running on port 5000?'") does not hold for
these inputs: a 500 with an HTML body does fail `res.json()` the same way, but the front
end never produces such a request, so the combined failure mode is hypothetical rather
than measured. It is a real contract hole in a public JSON endpoint, worth fixing exactly
as proposed, but it does not reach the user today.

One extra, not in the original: `awayUnavailable: "203999"` (a string, not a list)
returns 200 and silently marks nobody out, because `set(int(x) for x in forced_out)` at
state_store.py:115 iterates the string into the digit set {2, 0, 3, 9}. A wrong answer
with no error at all. That strengthens the case for up-front type validation over the
proposed stopgap of widening the except clause.

### 4. The override UI drives the model outside training support while claiming calibration

**Verdict: Confirmed. Corrected severity: urgent.**

Every number checks out. `b.meta["scaler_scale"]` gives D_avail 0.052791 and D_hhi
0.013501. Computed z against `scaler_mean` and `scaler_scale` for bos vs den: k=1 D_hhi
z=-2.9; k=2 D_hhi z=-4.4 at p=0.7007 tier clear; k=3 D_avail z=+6.9 at p=0.7966 tier
strong; k=6 D_hhi z=-21.4 at p=0.8994; k=11 D_hhi z=-66.5 at p=0.9931. Identical to the
claim. `api/app.py:270-274` does report `calibrated: true`,
`calibration_method: "platt_prior_season"` and a `confidence_tier` from `_confidence`
at `api/app.py:71-84` throughout.

I tried to refute the sigma framing, on the grounds that a z score against a
heavy-tailed feature does not prove the model is extrapolating. The empirical check
makes the finding stronger, not weaker. Rebuilding the training matrix through the same
pure builder (`build_training_frame` then `matrix_from_frame`, 49,524 usable rows) gives
D_avail range [-0.3190, 0.3167] and D_hhi range [-0.0648, 0.0575]. At 3 players out the
serve vector is D_avail 0.365 and D_hhi -0.087: both strictly outside the training range,
with zero rows at least that extreme in either direction. At 2 players out, D_avail 0.221
has 36 supporting rows (0.073 percent) and D_hhi -0.060 has 4 (0.008 percent). So "2 out
is already outside support" is marginally overstated (4 rows exist, so it is the extreme
tail rather than extrapolation), but from 3 out onward the model is genuinely outside the
convex hull of its training data on two features at once, and the response still says
strong.

One correction to the stated mechanism, which does not change the verdict. The front end
never renders `probability.calibrated` or `calibration_method`: no file under
`Front-End/src/` reads either field. What the user actually sees is the tier chip
"Strong edge" (`Front-End/src/components/ProbabilitySplitBar.js:63`), the holdout ECE
0.0148 presented as "Calibration err" (`Front-End/src/components/ModelHonestyPanel.js:38`),
and the frequency phrase (`api/app.py:274`, `nba/explain/narrative.py:95-101`). So the
unsupported calibration claim reaches the user through the tier chip and the displayed
ECE rather than through the JSON flag. The proposed fix should therefore also suppress or
caveat the ECE stat and the tier chip when out of support, not only the `calibrated`
field.

### 5. The explanation prints "nan" to the user and makes factually inverted claims

**Verdict: Confirmed. Corrected severity: urgent.**

Reproduced verbatim at k=12. The three strings, read out of the live response:

- availability: "Boston Celtics projects 91.2% of its usual rotation minutes available
  versus nan% for Denver Nuggets; Boston Celtics is missing more of its regular rotation."
- rotation_shape: "Boston Celtics projects 10 rotation players (concentration 0.102);
  Denver Nuggets projects 0 (nan). A more concentrated rotation is thinner if foul
  trouble or an early exit hits."
- player_talent: "Boston Celtics' projected rotation grades 12.1 against Denver Nuggets'
  - on minutes-weighted career production (Game Score per 36), a nan-point edge to
  Denver Nuggets."

Boston has 10 available rotation players and Denver has none, so both inversions are as
described. The cited lines are exact: `nba/explain/narrative.py:54` is
`worse = an if d > 0 else hn` and NaN > 0 is False, so `worse` falls through to the home
team; `narrative.py:33` is `lead = hn if d > 0 else an` and falls through to the away
team, awarding the talent edge to the side with no players. `_fmt` at `narrative.py:9` is
applied only at lines 34-35 and 69-70 (2 of 6 templates) and never to a delta, which is
why the talent level renders as "-" while the talent delta in the same sentence renders
as "nan". The availability template (lines 52-58) and the rotation_shape template
(lines 59-64) use raw format specs and bypass `_fmt` entirely, as claimed.

Also confirmed in passing: `"reconciles": true` is returned alongside these sentences,
and the frequency phrase reads "the model expects Boston Celtics to win about 5" against
a team with no players, so the honesty surfaces all agree with each other while being
wrong together.

The coverage figures quoted in the original findings (api/app.py 65.9 percent,
nba/explain/narrative.py 84.3 percent) could not be reproduced: neither `pytest-cov` nor
`coverage` is installed in `Back-End/.venv`. This does not affect any verdict, since the
absence of tests over these paths was confirmed directly by reading `tests/`.

### Summary

Four of five Urgent claims survive as urgent (1, 2, 4, 5). Claim 3 is real and
reproducible but is not reachable from the product, and is downgraded to should-fix.
The single highest-value fix remains the degenerate-roster guard, which the evidence
confirms closes claims 1, 2 and 5 together.
