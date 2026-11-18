# Performance and Resource Review, Round 2: NBA Game Predictor

Reviewer: 13-performance (performance engineer). Commit e7412c2 on main, 2026-11-19.
Round 1 reviewed 4be4a16 on 2026-11-17 and graded 7.5.

Measurement environment: Windows 11, `Back-End/.venv` Python 3.14, pandas 3.0.5, numpy 2.5.3.
Latency figures are medians over 100 to 3,000 iterations after warmup, through the Flask test
client. Pipeline stage timings are single observations on a warm page cache. Peak memory is
Windows `PeakWorkingSetSize` read per process via `kernel32.K32GetProcessMemoryInfo`. I wrote
nothing outside this file: no training run, no `refresh_state.py`, no writes under `data/` or
`artifacts/`. I did run the front-end test suite, which writes nothing, and I measured the
already-present `Front-End/build` rather than rebuilding it.

## Grade: 7.0/10 (round 1: 7.5)

The grade moved down half a point, and it moved for one reason: the single number this project
publishes about its own speed regressed by 2.1x, nobody noticed, and the document that states it
is now wrong. Measured `/api/predict` p50 is **2.01 ms** (p95 2.59, max 3.83, n=300 after 20 warm
calls, response 13.4 KB). Round 1 measured 0.95 ms at 9.4 KB. `docs/REBUILD_NOTES.md:259` still
advertises "server-side p50 **0.9 ms**", while a comment added during this programme at
`Back-End/api/app.py:175` says "the measured 1.9ms per prediction". Two numbers for the same
quantity live in one repository and the published one is false. In round 1 I wrote that "a
performance claim in the docs that nothing in the running system measures is a claim that will
quietly rot". It rotted inside two days, in exactly the way predicted, because the one structural
safeguard I asked for, a latency assertion in the suite, was not built. I grepped
`Back-End/tests/` for `perf_counter`, `latency`, `median` and `budget`: the only hits are
`test_health_contract.py:160`, which asserts the probe's self-reported latency is not negative.
Nothing in 537 tests would notice a 10x regression, and something close to a 2x one got through.

It is still a 7 and not a 5 because the architecture is intact and two large resource facts moved
hard in the right direction. The pickle-free bundle removed scikit-learn and scipy from the
serving process entirely (verified: `sys.modules` after `import api.app` contains no `sklearn` or
`scipy` key). Resident set at rest fell from 168.6 MB to **88.9 MB**, cold startup from about
5.1 s to **1.83 s**, and `load_current()` from 166.8 ms to **10 ms**. The leak probe is still
clean: 12,200 `/api/predict` calls with a `gc.collect()` every 2,000 plateau at 94.9 to 95.8 MB
from request 2,000 onward. The analytic-versus-model equivalence check I left for this round came
back at **3.33e-16** over all 870 ordered matchups, against 2.22e-16 last time and a 1e-12
threshold, so no fast path has drifted. And 2.01 ms is still 7.5x inside the project's own 15 ms
target at `docs/ARCHITECTURE_PLAN.md:301`.

What keeps it from rising despite that: every build-side finding from round 1 is untouched, with
the numbers reconfirmed rather than merely assumed. `pd.read_csv(..., low_memory=False)` at
`Back-End/nba/ingest/readers.py:59` still peaks at **1,559 MB** to parse a 318 MB file.
`compute_form` is still 4.07 s of transform-lambda. `rotation.py:133` still duplicates the whole
282 MB player frame to iterate 892 groups, and that exact line was then copied into new code at
`Back-End/nba/experiments/inputs.py:187`. `matrix_from_frame` is still built three times per
training run. `player_games.pkl` is still 120 MB on disk and 282 MB deep. No document states a
minimum RAM figure or a rebuild cost; `rebuild()` at `Back-End/scripts/refresh_state.py:86` still
prints six banners and no cost. And the development loop went from 6 s to **5 minutes 20 seconds**,
59 percent of it inside one test whose own docstring says "seconds to run".

### What would raise this by 1 point
- Make `_coerce_json` at `Back-End/api/app.py:380` stop paying for path strings it discards.
  Measured: 304 us on the predict payload (483 nodes); a path-free deep copy of the identical
  object is 82.9 us, so 221 us, 11 percent of the route, is f-string bookkeeping thrown away in
  the normal case where nothing is non-finite.
- Compute `_sigma_rows` at `Back-End/api/app.py:559` only for features that actually breach the
  threshold, or at least stop building the 12-field row for the eight that do not. It runs on
  every request and contributes 614 bytes to the response.
- Cache the two artifact routes. `/api/track-record` and `/api/coverage` serialise the same
  immutable file three times per request (see Should fix). p50 1.41 and 1.27 ms against 0.51 ms
  for `/api/model`.
- Correct `docs/REBUILD_NOTES.md:259` to the measured figure and delete the contradicting number
  at `Back-End/api/app.py:175`, or make one of them the single source.
- Add the latency assertion. A test that warms the client, times 200 calls and fails above a
  generous ceiling. 5 ms would have caught this regression and will not flake on a loaded runner.

### What would raise this by 3 points
- Everything above, with p50 back under 1 ms and a test that fails if it is not.
- Pass an explicit `dtype=` map in `_read_base` and drop `low_memory=False`. Verify peak working
  set for `load_player_stats()` falls below 400 MB from the measured 1,559 MB.
- Vectorise `compute_form` to group cumsum. Round 1 measured the equivalent formulation at 0.41 s
  against 3.04 s with `std_net_rtg` matching to 7.1e-15; the current measurement is 4.07 s.
- Stop materialising all 892 groups at `rotation.py:133` and at `experiments/inputs.py:187`.
  Measured today: resident set 292 MB to 423 MB, and the groups hold 290 MB against the frame's
  own 282 MB, a complete redundant copy.
- Call `matrix_from_frame` once in `run_training.main` and pass `X`/`keep` into `walk_forward`.
  Measured 1.61 s per call, three calls per run.
- Narrow the dtypes in `player_index.py` before the pickle write. Round 1 measured 54 MB on disk
  and 56 MB deep against today's 120 MB and 282 MB.
- Speed up `_latest_roster` at `Back-End/nba/features/state_store.py:355`. I measured a 2.7x
  counterfactual with bit-identical aggregates (see Regressions), which takes the 187.7 s parity
  test under 70 s and widens what the replay harness can afford to sample.
- Instrument `rebuild()` with per-stage seconds and peak working set, and write a minimum-RAM line
  into `README.md`. Measured stages today: spine load 0.03 s, `compute_form` 4.07 s, player frame
  read 0.22 s, `build_rotation` 6.79 s, `build_training_frame` 1.18 s, `matrix_from_frame` 1.61 s,
  peak 681 MB on top of a 1,559 MB read peak.
- A front-end budget: `GENERATE_SOURCEMAP=false`, a gzipped ceiling asserted in CI, and
  `reportWebVitals` given a callback. main.js grew 13.8 percent gzipped between rounds with
  nothing watching.

## Round 1 findings, re-checked

Where a skeptic narrowed a round 1 claim, I re-checked the narrowed version.

| # | Finding (round 1 section) | Verdict | Evidence |
|---|---|---|---|
| 1 | `pd.read_csv(low_memory=False)` peaks at 1,635 MB (Should fix) | **Open** | `readers.py:59` byte-identical, still `low_memory=False`, no dtype map. Re-measured in a fresh process: `pd.read_csv` of PlayerStatistics.csv 4.92 s, peak **1,559 MB**, deep 680 MB; via `load_player_stats()` 8.82 s, peak 1,559 MB, deep 784 MB. Same binding constraint. |
| 2 | 36 percent of the request is a redundant scikit-learn call (Should fix) | **Partly, and effectively retired** | The redundancy survives: `app.py:1188` and `:1193` compute the probability, then `:1199` recomputes it analytically via `contributions`. But the cost collapsed. The bundle is now a numpy model card (`bundle_format.py:722` `_PipelineView`), and the two-stage path measures **25.2 us**, down from 277.4 us, against 3.9 us for `contributions` alone. At 1.3 percent of the route this is no longer worth the surgery. Equivalence over all 870 matchups: **3.33e-16**. |
| 3 | `matrix_from_frame` rebuilt three times per training run (Should fix) | **Open** | `train.py:67` still calls it at the top of `walk_forward`; `run_training.py:213` and `:224` call `walk_forward` twice; `run_training.py:248` calls it a third time directly. No `X`/`keep` parameter was added. Measured 1.61 s per call on 49,524 rows. |
| 4 | `compute_form` is 7.4x slower than a cumsum formulation (Should fix) | **Open** | `team_form.py:32-33` still `g[c].transform(lambda s: s.shift(1).expanding(min_periods=3).mean())` for seven columns, and `:38` still a lambda for `wins_to_date`. Measured 4.07 s (round 1: 3.04 s; inside the 30 percent noise band I declared, so unchanged, not regressed). |
| 5 | Whole player frame duplicated to iterate 892 groups (Should fix) | **Open, and propagated** | `rotation.py:133` unchanged. Measured: constructing the dict takes 0.16 s and moves resident set 292 MB to 423 MB; the 892 groups hold 290 MB deep against `pg`'s own 282 MB. The `isin` filter at `:140` is also unchanged. See Regressions for the copy at `experiments/inputs.py:187`. |
| 6 | 350 ms of client debounce (Should fix) | **Fixed, well** | `Front-End/src/hooks/usePrediction.js:11` is `const DEBOUNCE_MS = 0;` with a docstring that gives the right reason. Better than asked: `PROGRESS_DELAY_MS = 400` at `:18` and the `showProgress` effect at `:148` hold the progress bar back so a 2 ms answer no longer flashes a spinner, which was the second half of the round 1 complaint. The `AbortController` and the `seq` guard survived at `:79` and `:76`. |
| 7 | Four `TeamState` objects built where two would do (Nice to fix) | **Open, slightly worse in share** | `app.py:1155-1156` still builds `h0`/`a0` only to read `.as_of` at `:1157`, then `:1164-1165` builds `home`/`away` again. cProfile of 400 requests: 1,600 entries to `state_from_dict`, four per request, 0.255 s cumulative, which is 15 percent of the route against 9 percent in round 1 because the route around it got cheaper. 30.6 us per call measured directly. |
| 8 | `player_games.pkl` is 121 MB where 54 MB suffices (Nice to fix) | **Open** | `ls -la Back-End/data/interim/`: 120,582,435 bytes. Loaded: 920,270 rows, **282 MB deep**. No dtype narrowing in `player_index.py`. |
| 9 | 2.3 MB of source maps beside the bundle (Nice to fix) | **Open, and larger** | `Front-End/build/static/js/main.6a7b381d.js.map` is **2,558,724 bytes**, up from 2,312 kB. No `.env` or `.env.production` exists in `Front-End/` and `GENERATE_SOURCEMAP` appears nowhere in the tracked tree (only inside round 1 review copies under `.claude/worktrees/`). |
| 10 | requirements installs 92.5 MB nothing imports, omits waitress (Nice to fix) | **Fixed** | Split into three files. `Back-End/config/requirements.txt` is five pins plus `waitress==3.0.2`; `xgboost`, `matplotlib` and `seaborn` moved to `requirements-train.txt`; `pytest>=8.0` in `requirements-dev.txt`. Pins are exact, which also addresses the reproducibility half. One residue noted in Should fix: `scikit-learn==1.9.0` is still a serving pin that the serving process no longer imports. |
| 11 | `allTeams()` re-sorts with Intl collation every render (Nice to fix) | **Fixed** | `Front-End/src/lib/teamColors.js:29-31` sorts once at module scope into `ALL_TEAMS`; `allTeams()` at `:33` returns it. The comment names the reason correctly. |
| 12 | 5 s startup is 99 percent library import, 44 percent pandas (Improvements) | **Mostly fixed, for a different reason** | Measured per-step, fresh process: numpy 334 ms / 29.0 MB, pandas 1,045 ms / 73.0 MB, flask plus flask-cors 400 ms / 86.4 MB, `nba.api.bundle` 12 ms, `load_current()` **10 ms**, `api.app` 29 ms. Total about **1.83 s and 88.9 MB**, against 5.1 s and 168.6 MB. scikit-learn's 1.6 s and 79 MB are gone because the bundle is JSON plus numpy. pandas remains, still for three `pd.Timestamp` uses at `app.py:1157`, `:692` and `:963`, so 1.0 s and 44 MB of the remaining 1.8 s is still avoidable. |
| 13 | The planned LRU cache was never built (Improvements) | **Open** | `docs/ARCHITECTURE_PLAN.md:301` still reads "Add an LRU capped at 2,000 entries ... there are only 870 ordered matchups". Grep of `Back-End/api` and `Back-End/nba` for `lru_cache`: zero hits. The plan line was still not struck and no note retires it. My round 1 recommendation stands: strike the line rather than build the cache, though see Should fix for two routes where a cache is now genuinely warranted. |
| 14 | Rotation's per-game loop will matter the day someone sweeps (Improvements) | **Fixed, and done the way I suggested** | The sweep landed and avoids the trap. `experiments/inputs.py:98` `reshrink_player_frame` inverts the shrinkage algebraically from the cached pickle (`cum_gs = gs36 * (cum_min + K0) / 36 - K0 * LG0 / 36`) with a 1e-9 round-trip assertion at `:138-147`, so 45 candidates cost one pickle read, not 45 CSV reads. `sweeps.py:318` reads `player_games.pkl` once and `del pg` at `:322`. That is the cumulative-sum observation from my round 1 fix note, implemented. |
| 15 | A measured performance budget in CI (New things) | **Open** | Grep of `Back-End/tests/` for `perf_counter`, `latency`, `budget`, `median`: only `test_health_contract.py:160`, which asserts `probe["latency_ms"] >= 0.0`. `test_replay.py`'s "leak guard" is a data-leakage guard (`nba/replay/leakguard.py`), not a memory one. `.github/workflows/ci.yml` has a test-count floor (`NBA_MIN_EXECUTED: "415"`) and no timing or size assertion. This is the finding whose absence let item 20 below happen. |
| 16 | Peak-memory instrumentation on the rebuild path (New things) | **Open** | `refresh_state.py:86-100`: `rebuild()` prints `[1/6]` through `[6/6]` and nothing else. No `perf_counter`, no memory call. Partial credit elsewhere: `nba/replay` does record its own cost (`runtime_seconds` 26.46, `runtime_seconds_per_game` 0.441 in `Back-End/reports/serve_replay_20261118T162425Z_c08071d_20261118T180138Z.json`), and `sweeps.py:341` prints its wall time. The rebuild path itself is still silent. |
| 17 | Real client-side timing (New things) | **Open** | `Front-End/src/index.js:17` is still `reportWebVitals();` with no argument, and `reportWebVitals.js` still guards on `onPerfEntry instanceof Function`, so the body never runs and the 4,470-byte `453.c78bc6a8.chunk.js` web-vitals chunk is never fetched. No `performance.now()` pair around the fetch at `usePrediction.js:86`. The app still measures nothing about what the user experiences. |
| 18 | A stated minimum machine for a rebuild (New things) | **Open** | Grep of `docs/*.md`, `README.md` and `START_HERE.md` for "free RAM", "minimum RAM", "peak memory", "GB of RAM", "working set": zero hits. `data/interim/` is 163 MB today across seven pickles. |
| 19 | Unguarded lazy global could load the bundle twice (Notes for next review) | **Fixed** | `app.py:204` `_BUNDLE_LOCK = threading.Lock()`, `get_bundle()` at `:245` is double-checked locking with the fast path an unlocked global read, the failure is cached at `:198`, and `BUNDLE_LOAD_ATTEMPTS` at `:199` exists so the one-load property is testable rather than asserted. Better than I asked for. |
| 20 | The equivalence check to re-run after touching the probability path (Notes) | **Ran clean** | Built the vector for all 870 ordered matchups and compared `sigmoid(total_lo)` against the served two-stage probability: worst absolute difference **3.33e-16**, against 2.22e-16 last round and the 1e-12 threshold I set. The scaler in the model card and the `scaler_mean`/`scaler_scale` in metadata.json have not drifted. |

## Regressions

### `/api/predict` p50 went from 0.95 ms to 2.01 ms, and `_emit` is 40 percent of the route
- Where: `Back-End/api/app.py:380` (`_coerce_json`), `:411` (`_emit`), `:559` (`_sigma_rows`)
- What and why: measured p50 **2.01 ms**, p95 2.59, max 3.83 over 300 calls after 20 warm, body
  13.4 KB. Round 1: 0.95 ms and 9.4 KB. cProfile over 400 requests apportions it: route 1.648 s
  cumulative, `_predict_payload` 0.939 s (57 percent), `_emit` 0.659 s (40 percent), of which
  `_coerce_json` alone is 0.519 s (31 percent of the route) and `jsonify` 0.136 s.
  `_coerce_json` is entered **193,200 times for 400 requests**, 483 per request, one per node of
  the payload, and it builds an f-string path at every single node. Direct measurement on the real
  payload: `_coerce_json` 304.3 us; an identical deep copy with the path argument removed, 82.9 us.
  So 221 us per request, 11 percent of the route, buys a list of field names that is empty on
  every healthy request. `isinstance` is called 1,048,000 times (2,620 per request) and `round`
  116,400 times, almost all of it inside `_coerce_json` and `_num`. Separately, `_sigma_rows`
  builds all nine features as twelve-field dicts with seven `_num` calls each, every request, to
  emit 614 bytes of `extrapolation` (4.6 percent of the body). The architecture is not at fault
  here: the request still touches no file and the model call is now 25 us. The cost is entirely in
  response shaping that was added for good reasons by agents with narrow briefs and measured by
  nobody.
- Fix: make the path argument lazy. Walk once without building paths, and only if a non-finite
  value is found, re-walk the subtree that contained it to name the field. Or keep a list of path
  SEGMENTS and join only on a hit, which is a two-line change: pass `path` as a tuple and do
  `".".join(path)` inside the non-finite branch only. Gate `_sigma_rows` on
  `abs(z) > EXTRAPOLATION_SIGMA_THRESHOLD` before constructing the row dict. Then add the latency
  test so the next one gets caught in CI rather than in a review.

### The published latency figure is now false, and a second, different figure contradicts it
- Where: `docs/REBUILD_NOTES.md:259` against `Back-End/api/app.py:175`
- What and why: REBUILD_NOTES says "**Latency**: server-side p50 **0.9 ms**". Measured 2.01 ms, so
  the document overstates the product by 2.2x. Meanwhile a comment added during this programme at
  `app.py:175` reasons about the batch cap "at the measured 1.9ms per prediction", which is close
  to right. Someone measured the true number, wrote it in a code comment, and left the document
  alone. `Back-End/tests/test_docs_truth.py` exists and checks README against the artifact bundle,
  but grep shows it checks no timing claim. README.md and START_HERE.md make no latency claim at
  all, which is the right call, so the fix is small.
- Fix: replace the figure at `REBUILD_NOTES.md:259` with the measured one and the date it was
  measured, and have the new latency test print the number it measured so the document has a
  source. Delete or cross-reference the second figure at `app.py:175`.

### One test is 187.7 s, and its docstring says "seconds to run"
- Where: `Back-End/tests/test_train_serve_parity.py:186`, docstring at `:189`, hot spot at
  `Back-End/nba/features/state_store.py:355`
- What and why: the full suite is **532 passed, 5 skipped in 320.10 s**, against 31 passed in
  5.98 s in round 1. `--durations=25` on a 233 s run names
  `test_serving_rollup_reproduces_training_rollup_exhaustively` at **187.71 s**, which is 80
  percent of everything above 1 s and the bulk of the whole run. The next three are
  `test_experiments.py` at 12.20, 6.97 and 5.18 s. The docstring claims "About 8,494 comparisons,
  seconds to run"; the comparison count is right and the timing is wrong by about 30x. cProfile
  of the sweep puts **359.1 s of 368.4 s (97.5 percent) inside `_latest_roster`**, at 42 ms per
  call under the profiler and 17.2 ms unprofiled, for 8,494 calls. Inside it, 257,487 `set_index`
  calls (30 per call) and 114,505 `sort_values` (13.5 per call): `state_store.py:373-374` does
  `grp.set_index("gameId")` twice per player when once would do, and `:377` sorts each player's
  rows just to read the last one. This test is gated on the interim pickles so CI skips it, which
  is why nothing flagged it; the cost lands entirely on whoever runs the suite locally, and a
  5-minute loop is how test discipline erodes. The same function bounds the replay harness, which
  records 0.441 s per game, so replaying the full 4,288-game eligible population would be about
  31 minutes.
- Fix: in `_latest_roster`, hoist `sub = sub.sort_values(["dt", "gameId"])` out of the loop and
  index positionally instead of calling `set_index` twice and `sort_values` once per player. I
  wrote that version and measured it on 400 real cases: **17.2 ms to 6.4 ms per call, 2.7x**, with
  the worst absolute difference across all six aggregates exactly **0.0**. Three of 400 cases
  differ in slot ORDER, not value, because `exp_min` ties are currently broken by groupby sort
  order; add `key=lambda s: (-s.exp_min, s.person_id)` at `state_store.py:383`, which makes the
  order deterministic regardless and is worth doing on its own. That takes the parity test under
  70 s. Then correct the docstring at `:189` to the measured figure.

### `/api/track-record` and `/api/coverage` serialise the same immutable file three times per request
- Where: `Back-End/api/app.py:1832` (`_artifact_size`), `:1865`, `:1895`, called from `:1904` and
  `:1916`
- What and why: both artifacts are read once at startup into `StateBundle.extras`
  (`nba/api/bundle.py:412-425`) and never change for the life of the process. Each request then
  (1) calls `_artifact_size`, which does a full `json.dumps(payload, default=str)` purely to count
  bytes, (2) hands the payload to `_emit`, which deep-copies all of it through `_coerce_json`, and
  (3) lets `jsonify` serialise the copy. Measured: `/api/track-record` p50 **1.405 ms** for
  15,668 bytes and `/api/coverage` p50 **1.269 ms** for 26,990 bytes, against 0.513 ms for
  `/api/model` and 0.432 ms for `/api/teams`. `_coerce_json` alone on those payloads is 331.9 us
  (568 nodes) and 224.2 us (541 nodes). This was fine in round 1 because the routes did not exist.
- Fix: this is the one place a cache is unambiguously correct, because the input is immutable for
  the process. Build each route's response body once per `(build_id, include)` and keep it on the
  bundle object, so a repeat request is a dict lookup and one `jsonify`. Compute `artifact_bytes`
  at load time in `bundle.py` next to the parse, where the JSON text is already in hand and the
  length is free.

### Page load makes four serialised round trips to reach a route the server advertises
- Where: `Front-End/src/hooks/useModelInfo.js:88-115`
- What and why: the hook awaits `/api/model`, then `/api/coverage`, then `/`, then walks up to
  three advertised candidates, each `await` blocking the next. I confirmed the chain actually runs
  to its end: `/api/model` returns keys `['baseline_raw_elo_logloss', 'build_id', 'coefficients',
  'data_quality', 'features', 'holdout', 'model', 'notes', 'reliability', 'state_as_of',
  'train_window']`, so `readTrackRecord(model)` misses; `/` lists
  `/api/track-record`, which matches `RECORD_HINT`, so the record arrives on request four. That is
  **four sequential HTTP round trips** to fetch something whose path is settled in the server's own
  route table at `app.py:1904`, and it pulls about 49 KB of JSON while doing it. On localhost the
  cost is a few milliseconds and invisible. At a 50 ms RTT it is 200 ms of pure serialisation
  before the track-record panel can render, and the discovery mechanism exists to tolerate a
  filename that is no longer unsettled. The comment at `:108-109` defends the loop as sequential
  because "the first hit ends the search", which is sound for the probe loop and does not justify
  `/api/model`, `/api/coverage` and `/` being serialised against each other when they are
  independent.
- Fix: `Promise.all` the three independent fetches, then keep the probe loop sequential as a
  fallback. Put `/api/track-record` first in `FALLBACK_PATHS` at `:25` now that it is a real route,
  so the common case is one round trip even when `/` is unreachable.

### The front-end bundle grew 13.8 percent gzipped with nothing watching
- Where: `Front-End/build/static/js/main.6a7b381d.js`, `Front-End/package.json:17`
- What and why: measured **541,171 bytes raw and 162,753 gzipped**, against 474 kB raw and 143 kB
  gzipped in round 1: plus 13.8 percent gzipped, plus 19.5 kB. Source map 2,558,724 bytes, up from
  2,312 kB, still written next to the bundle. The source tree went to 4,226 lines with eleven
  panel components totalling 1,831 lines, none of them wrapped in `React.memo`, so every App state
  change (including the `notice` string and the `tab` index) re-renders all of them. I am not
  calling the re-render a user-visible problem: I did not profile React render time and at this
  component count it is probably microseconds, which is the same honest caveat I gave the
  `allTeams()` finding in round 1. The bundle growth is the measured part. 162 kB gzipped is still
  defensible for React 19 plus MUI; what is not defensible is that it moved 13.8 percent in two
  days with no ceiling anywhere and `axios` still declared at `package.json:11` with no importer.
- Fix: add `GENERATE_SOURCEMAP=false` in `Front-End/.env.production` and a CI step that gzips
  `build/static/js/main.*.js` and fails above a ceiling, say 180 kB, so the next 20 kB is a
  decision rather than a side effect. Drop `axios`, and move the four `@testing-library` entries
  and `web-vitals` to `devDependencies`.

### The round 1 memory anti-pattern was copied into new code
- Where: `Back-End/nba/experiments/inputs.py:187`, mirroring
  `Back-End/nba/features/rotation.py:133`
- What and why: `rotation_at` reproduces `groups = dict(list(pg.groupby(["teamId",
  "season_start"], sort=False)))` verbatim, and the comment at `:178-181` explains why the loop was
  duplicated (the shipped `build_rotation` reads from a fixed path) without noticing that the line
  it copied is the one that duplicates a 282 MB frame. Measured on the shipped frame: the dict
  moves resident set 292 MB to 423 MB and the groups hold 290 MB deep against `pg`'s own 282 MB.
  `reshrink_player_frame` at `:148` also does `out = pg.copy()` per candidate, another full copy.
  The sweep is sequential so these do not accumulate across the 45 configurations, and a 45-config
  sweep did complete on this machine, so this is a ceiling finding rather than a failure. It is in
  Regressions because round 1 identified the line and new code adopted it anyway, which means the
  finding will keep spreading until the original is fixed.
- Fix: fix `rotation.py:133` first, with `pg.groupby([...]).indices` plus `.iloc` slicing or a
  calendar merge, then have `inputs.py:187` call the shared helper instead of carrying a third
  copy of the loop. Drop the `out = pg.copy()` to a projection of only the four columns the
  reshrink rewrites.

## What I looked at

Read in full: `Back-End/api/app.py` (the serving path, `_emit`/`_coerce_json`/`_num`,
`_sigma_rows`, `_extrapolation`, `_artifact_response`, `_artifact_size`, bundle caching and the
lock), `Back-End/nba/api/bundle.py`, `Back-End/nba/bundle_format.py` (interfaces and the
`_PipelineView` layer), `Back-End/nba/features/state_store.py` (`_latest_roster`,
`serving_state_from_frames`, `state_from_dict`), `Back-End/nba/ingest/readers.py`,
`Back-End/nba/features/{team_form,rotation}.py`, `Back-End/nba/train/{train,run_training}.py`,
`Back-End/nba/experiments/{inputs,sweeps}.py`, `Back-End/scripts/refresh_state.py`,
`Back-End/tests/test_train_serve_parity.py`, `Back-End/config/requirements*.txt`,
`.github/workflows/ci.yml`, `Front-End/src/{App.js,index.js}`,
`Front-End/src/hooks/{usePrediction,useModelInfo}.js`, `Front-End/src/lib/teamColors.js`,
`Front-End/package.json`.

Measured, all read-only:
- Per-endpoint latency and response size through the Flask test client, 100 to 300 iterations each
  after warmup, plus two cProfile runs of 400 `/api/predict` calls sorted by tottime and cumtime.
- Direct micro-benchmarks of `_predict_payload`, `_coerce_json`, `json.dumps`, a path-free deep
  copy of the same payload, `state_from_dict`, `build_matchup_vector`, `contributions`, and the
  two-stage model-card probability path.
- A per-key byte breakdown of the predict response.
- A 12,200-request leak probe with `gc.collect()` and a working-set sample every 2,000.
- Cold interpreter startup decomposed per import with resident set after each, in a fresh process.
- `pd.read_csv` of PlayerStatistics.csv and `load_player_stats()`, each in its own process for a
  clean peak.
- Stage timings and resident-set deltas for `load_spine`, `compute_form`, the player-frame read,
  the `rotation.py:133` groups dict, `build_rotation`, `build_training_frame` and
  `matrix_from_frame`.
- A cProfile of the 8,494-comparison parity sweep, and a hand-written faster `_latest_roster`
  checked for aggregate equivalence over 400 real cases.
- The analytic-versus-served probability check over all 870 ordered matchups.
- Front-end production bundle raw and gzip sizes and source map sizes, from the committed build.
- Both test suites: backend 532 passed, 5 skipped in 320.10 s, with `--durations=25`; front end
  224 passed in 30.6 s.

Deliberately not covered: I did not run `run_training.main` or any model fit, so the cost of the
fits in a full training run is still the one pipeline number I do not have. I did not run the
45-configuration sweep or the replay harness, and read their recorded `runtime_seconds` instead.
I did not benchmark concurrency under waitress. I did not profile React render time with the
Profiler, so the `React.memo` observation is code-level, not a render trace.

## Strengths

### The pickle-free bundle halved the serving footprint and removed two heavy imports
- Where: `Back-End/nba/bundle_format.py:722`, `Back-End/nba/api/bundle.py:347`
- What and why: `card.as_pipeline()` returns a numpy view implementing `predict_proba` and
  `decision_function`, so nothing in the serving process imports scikit-learn. Verified directly:
  after `import api.app`, `sys.modules` holds no `sklearn` or `scipy` key. The consequences are
  large and measured: resident set at rest 168.6 MB to **88.9 MB**, cold startup about 5.1 s to
  **1.83 s**, `load_current()` 166.8 ms to **10 ms**, and the two-stage probability 277.4 us to
  **25.2 us**. This was done for security reasons and I am not grading the motive, only the
  result, which is the largest single resource improvement in the project's history and it also
  retired a Should-fix of mine as a side effect.

### The request path still touches no file, and still does not leak
- Where: `Back-End/api/app.py:1111`, `:245`
- What and why: the cProfile of 400 requests contains no file operation in the route. 12,200 calls
  with a collect every 2,000 give 95.2, 95.2, 95.8, 94.9, 94.9, 94.9 MB: flat from request 2,000
  on. And `get_bundle()` is now properly guarded, with an unlocked fast-path read, a lock on the
  cold path, a cached failure, and a load-attempt counter so the property is testable. That last
  one was a Notes item from round 1 and it was fixed better than I asked.

### The sweep did the expensive thing cheaply, by the route I suggested
- Where: `Back-End/nba/experiments/inputs.py:98`, `Back-End/nba/experiments/sweeps.py:318`
- What and why: a naive shrinkage sweep would re-run `build_player_index` and `build_rotation` per
  candidate, which round 1 priced at roughly 5.6 minutes and 20 repeats of a 1,559 MB read peak
  for a 20-point grid. Instead `reshrink_player_frame` inverts the shrinkage algebraically from
  the cached pickle and asserts the round trip to 1e-9 before using it, and the driver reads the
  player frame once and deletes it. That is the cumulative-sum observation from my round 1 report,
  implemented correctly, and it is why 45 configurations were affordable at all.

### The one thing in this project that measures its own cost
- Where: `Back-End/reports/serve_replay_20261118T162425Z_c08071d_20261118T180138Z.json`
- What and why: the replay report records `runtime_seconds` 26.46 and
  `runtime_seconds_per_game` 0.441 as first-class fields, and `sweeps.py:341` prints its wall
  time. That is the only instrumentation in the repository that will stay true without a human
  re-measuring it, and it is the pattern the rebuild path and the serving path both still lack.

### The explanation identity has not drifted
- Where: `Back-End/nba/explain/contributions.py:44`, `Back-End/api/app.py:1199`
- What and why: 870 of 870 ordered matchups agree between `sigmoid(total_lo)` and the served
  probability to **3.33e-16**. The model representation was rewritten from a pickled sklearn
  pipeline to a hand-rolled numpy card between rounds, which is exactly the change that breaks
  this kind of identity, and it did not break. The `verify_reconciliation` call at `app.py:1216`
  now fails closed as a 503, so a future drift stops the number being served rather than
  decorating it with a flag.

## Urgent (fix now)

None.

Stated plainly, as in round 1: nothing in my lens produces a wrong answer or loses data. The
closest call is `docs/REBUILD_NOTES.md:259`, which states a false number, but a stale latency
figure in a rebuild note does not reach a user as a wrong prediction, and the regression it
misreports leaves the product at 2 ms, which is 7.5x inside the project's own target. The 1,559 MB
read peak remains the one hard failure mode and it still fails loudly with a MemoryError rather
than degrading silently.

## Should fix

### `_coerce_json` pays 221 us per request for path strings it discards
- Where: `Back-End/api/app.py:380`, called from `:411`
- What and why: see Regressions for the full apportionment. The short version: 483 recursive calls
  and an f-string per node, 304.3 us measured against 82.9 us for the same deep copy without the
  path argument, 11 percent of a 2.01 ms route spent naming fields that are never non-finite. It
  runs on every route, so `/api/coverage` pays 224 us of it and `/api/track-record` 332 us.
- Fix: carry `path` as a tuple of segments and `".".join(...)` it only inside the non-finite
  branch, which is a change of three lines and preserves the field names exactly. Or walk once
  without paths and re-walk only on a hit.

### `_sigma_rows` builds nine full rows every request to publish 614 bytes
- Where: `Back-End/api/app.py:559`, called from `_extrapolation` at `:603`
- What and why: nine features, each a twelve-field dict with seven `_num` calls and an
  `in_support_range` sub-dict, constructed unconditionally. cProfile: `_sigma_rows` 0.109 s and
  `_extrapolation` 0.115 s cumulative over 400 requests, so about 0.28 ms, 14 percent of the
  route. The emitted `extrapolation` block is 614 bytes of a 13.4 KB body, because only the
  features past 4 sigma survive into the response. The work is correct and the output is right;
  it is the ratio that is wrong.
- Fix: compute `z` for all nine (that is nine subtractions and nine divisions, free), then build
  the row dict only for `abs(z) > thr`. Keep `max_abs_sigma` from the raw `z` values so the
  always-present field stays present.

### Two routes serialise an immutable artifact three times per request
- Where: `Back-End/api/app.py:1832`, `:1865`, `:1895`
- What and why: `json.dumps` for the byte count, `_coerce_json` for the deep copy, `jsonify` for
  the output, all over a file parsed once at startup and never mutated. Measured p50 1.405 ms
  (`/api/track-record`, 15,668 bytes) and 1.269 ms (`/api/coverage`, 26,990 bytes) against 0.513
  ms for `/api/model`. Full detail in Regressions.
- Fix: memoise the response body per `(build_id, include)` on the bundle object and compute
  `artifact_bytes` at load time in `nba/api/bundle.py` where the text is already in hand.

### `scikit-learn` is still a serving pin that the serving process no longer imports
- Where: `Back-End/config/requirements.txt:20`, header at `:1-13`
- What and why: the split into serving and training requirements was done well and is marked Fixed
  above. One line did not follow the logic. `scikit-learn==1.9.0` is in the SERVING file, and the
  header's justification for pinning it, "the model artifact is unpickled by scikit-learn", is no
  longer true: `bundle.py` prefers the JSON card and I verified `sklearn` is absent from
  `sys.modules` after importing the app. scikit-learn plus its scipy dependency is well over
  100 MB installed, which is most of what a serving deployment now downloads. The legacy pickle
  path at `bundle.py:363-370` does still need sklearn to unpickle an old bundle, so this is a
  judgement call rather than a clear deletion.
- Fix: move `scikit-learn` to `requirements-train.txt`, and have the pickle fallback at
  `bundle.py:363` raise a clear BundleError naming the conversion command when the import fails,
  which it already recommends in `_pickle_fallback_warning`. Correct the header sentence either
  way, because it is the stated reason for a pin and it is false.

### pandas costs 1.0 s and 44 MB of a 1.83 s startup for three `Timestamp` calls
- Where: `Back-End/api/app.py:95`, used at `:692`, `:963` and `:1157`
- What and why: measured per-import, fresh process: numpy 334 ms / 29.0 MB, **pandas 1,045 ms /
  44.0 MB incremental**, flask 400 ms / 13.4 MB, everything of this project's own 51 ms / 2.5 MB.
  Now that sklearn is gone, pandas is 57 percent of what remains and the whole of what is
  avoidable. What it is used for in the serving path is parsing and comparing ISO timestamps,
  which `datetime.datetime.fromisoformat` does, plus `pd.isna`/`pd.NaT` guards that become plain
  `is None` checks. `state_store.py:691` `state_from_dict` and `nba/features/assemble.py` would
  need the same treatment. This was an Improvements item in round 1 and the sklearn half of it
  landed; this is the other half, and it is now the larger half.
- Fix: replace the three `pd.Timestamp` uses with `datetime.fromisoformat`, chase the import out of
  `state_store` and `assemble` on the serving path, and assert in a test that
  `"pandas" not in sys.modules` after `import api.app`. That assertion is what keeps it out.

## Nice to fix

### Four `TeamState` objects per request where two would do
- Where: `Back-End/api/app.py:1155-1157` and `:1164-1165`
- What and why: `h0`/`a0` exist only so `:1157` can read `.as_of`, and the dict already carries
  that string: `b.teams[h_id]["as_of"]` is the value `state_store.py` parsed out. cProfile:
  1,600 `state_from_dict` entries for 400 requests, 0.255 s cumulative, 15 percent of the route,
  30.6 us per call measured directly. The share grew from 9 percent in round 1 only because the
  route around it got cheaper, so this is unchanged work that is now a bigger fraction.
- Fix: read `as_of` from the two dicts directly at `:1157` and delete `:1155-1156`. The
  `forced_out` argument must stay on the surviving calls at `:1164-1165`.

### Eleven panels, no `React.memo`, and a `matchMedia` call in the render body
- Where: `Front-End/src/App.js:113`, `Front-End/src/components/*.js`
- What and why: `prefersReducedMotion()` at `App.js:41` is a plain function called from the render
  body at `:113`, so it constructs a `MediaQueryList` on every render, two lines below
  `useMediaQuery` being used correctly for the dark-mode query at `:102`. None of the eleven panel
  components (1,831 lines) is memoised, so setting `notice` or changing `tab` re-renders all of
  them. As in round 1 for `allTeams()`, I am inferring the render cost rather than measuring it:
  at this component count it is almost certainly microseconds, so this is hygiene, not a
  user-visible problem. It is worth doing because the `matchMedia` fix is one line and makes the
  reduced-motion setting reactive as a bonus.
- Fix: `const reduceMotion = useMediaQuery('(prefers-reduced-motion: reduce)')`. Wrap
  `ReliabilityCurve`, `TrackRecordPanel` and `PlayerImpactPanel` in `React.memo` if a profile ever
  shows they matter; do not do it speculatively.

### The LRU cache line in the plan is still there, and the cache is still not
- Where: `docs/ARCHITECTURE_PLAN.md:301`
- What and why: unchanged from round 1 and reconfirmed: zero `lru_cache` hits in `Back-End/api` or
  `Back-End/nba`, and the plan still tells a reader a 2,000-entry LRU exists. My recommendation is
  the same and now better supported, because the latency regression shows where the real work is:
  a cache would mask the `_coerce_json` cost instead of removing it, and a cache keyed on overrides
  is surface area for a stale-answer bug.
- Fix: strike the sentence and add one line to `docs/REBUILD_NOTES.md` recording that the cache was
  not needed, with the measured p50. The two static artifact routes are the exception and are
  filed separately above.

## New things to add

### A latency and size budget in the suite
- Where: a new `Back-End/tests/test_performance_budget.py`
- What and why: this is the same item as round 1 and it is now the most valuable thing on the list,
  because the gap it describes has since been demonstrated rather than predicted. 537 tests, not
  one of them timing anything. A 2.1x regression on the published figure passed CI green.
- Fix: three assertions. Warm the test client, time 200 `/api/predict` calls, assert the median is
  under 5 ms (2.4x headroom over today's 2.01 ms, enough not to flake on a loaded runner). Assert
  `len(response.data)` is under 20 KB, so the response cannot quietly double again. Assert
  `Path(artifacts/CURRENT/team_state.json).stat().st_size` is under 300 KB (it is 136,456 bytes
  today), so the serving state cannot grow out of the two-dict-lookup design. All three are
  bundle-gated, which CI satisfies, and all three are cheap.

### Per-stage cost printing in `rebuild()`
- Where: `Back-End/scripts/refresh_state.py:86`
- What and why: unchanged from round 1. The person running a rebuild still sees six banners and no
  cost, while the measured reality is about 13 s of feature stages on top of a 1,559 MB read peak
  and a 681 MB working-set peak. The replay harness already proves the project knows how to record
  its own runtime; the rebuild path just does not.
- Fix: wrap each `main()` call in a `perf_counter` pair and a peak-working-set read, and print a
  table at the end. On Windows that is `ctypes` against `kernel32.K32GetProcessMemoryInfo` (I used
  exactly this for every memory figure in this report and it is about fifteen lines); portably it
  is `psutil` with `resource.getrusage` on POSIX. Then write the printed table into
  `docs/REBUILD_NOTES.md` and a minimum-RAM line into `README.md`, which closes two round 1 items
  at once.

### A gzipped bundle ceiling in CI
- Where: `.github/workflows/ci.yml`, new step in the front-end job
- What and why: the bundle moved 13.8 percent gzipped in two days and the only reason anyone knows
  is that I gzipped it. The workflow already has a test-count ratchet (`NBA_MIN_EXECUTED`), so the
  idea of a numeric floor in CI is established here; it just has no size or time equivalent.
- Fix: after the production build, gzip `build/static/js/main.*.js` and fail above 180 kB. Set
  `GENERATE_SOURCEMAP=false` in the same step so the 2.56 MB map stops being produced at all,
  which also removes it from anything that serves `build/`.

### Client-side timing, since the server number now moves
- Where: `Front-End/src/index.js:17`, `Front-End/src/hooks/usePrediction.js:86`
- What and why: unchanged from round 1 and more pointed now. `reportWebVitals()` still takes no
  argument, so the web-vitals chunk is built (4,470 bytes) and never fetched, and the app measures
  nothing. The server number moved 2.1x this round without anyone noticing; the end-to-end number
  the user actually experiences has never been measured at all.
- Fix: pass `console.log` in development, and bracket the fetch at `usePrediction.js:86` with a
  `performance.now()` pair. Note that web-vitals 2.1.4 at `package.json:14` exposes `getCLS`/
  `getFID` while the current library is `onCLS`/`onINP`, so an upgrade means rewriting
  `reportWebVitals.js`; the dev-console callback is the cheap first step and does not need the
  upgrade.

## Notes for the next review

- Numbers to diff against. `/api/predict` p50 **2.01 ms**, p95 2.59, max 3.83, body 13.4 KB
  (serialised) / 12,514 bytes (test client). `/api/health` 0.450 ms, `/api/model` 0.513,
  `/api/teams` 0.432, `/api/track-record` 1.405, `/api/coverage` 1.269. Batch of 20, 23.5 ms
  (1.18 ms per matchup). Serving RSS 88.9 MB at rest, 94.9 MB steady after 12,200 requests. Cold
  startup 1.83 s, of which pandas 1.045 s. `load_current()` 10 ms. PlayerStatistics.csv read peak
  **1,559 MB**. Stages: `compute_form` 4.07 s, `build_rotation` 6.79 s, `build_training_frame`
  1.18 s, `matrix_from_frame` 1.61 s, pipeline peak 681 MB. `player_games.pkl` 120,582,435 bytes
  on disk, 282 MB deep. `team_state.json` 136,456 bytes. Front end main.js 541,171 raw /
  162,753 gzipped, map 2,558,724. Backend suite 532 passed, 5 skipped in 320.10 s, slowest test
  187.71 s. Front-end suite 224 passed in 30.6 s.
- Single-observation timings here: all pipeline stage numbers. A stage that moves under 30 percent
  is noise. The latency medians (100 to 300 iterations) and the memory peaks (fresh process per
  variant) are solid.
- Re-run the equivalence check. Build the vector for all 870 ordered matchups and compare
  `sigmoid(total_lo)` against the served two-stage probability. It was 2.22e-16 at 4be4a16 and
  **3.33e-16** at e7412c2, across a complete rewrite of the model representation. If it ever
  exceeds about 1e-12, the card at `bundle_format.py` and the `scaler_mean`/`scaler_scale` in
  metadata.json have drifted apart, which corrupts every explanation panel as well as the
  probability.
- The thing to check first next round is whether a latency test exists. If it still does not, do
  not spend the time I spent re-deriving p50 by hand; just report that the project has published a
  speed claim for three rounds with nothing measuring it, and grade accordingly. If it does exist,
  check that its ceiling was not set above the then-current measurement, which is the standard way
  a budget test becomes decoration.
- I still have no number for the model-fitting cost, because running training is outside this
  review's permissions, and that is now two rounds running. Someone with permission should time
  `run_training.main` once and write it down. If the fits dominate, the three-times-redundant
  `matrix_from_frame` matters less than I have been claiming and fold-level caching matters more.
- pyarrow is still not installed, so `engine="pyarrow"` for the CSV read is still unmeasured. The
  explicit dtype map remains the better change regardless, because it also shrinks the resident
  frame and every downstream pickle, but someone should price the pyarrow option before committing.
- Not covered by me, two rounds running: concurrency under waitress. It is now installed and
  pinned at `requirements.txt:21`, so the measurement is finally possible. The bundle global is
  properly locked, so the question is no longer correctness but throughput, and the answer matters
  because `_coerce_json` is pure CPU under the GIL.

## Independent verification

An independent skeptic re-ran the measurements on the same machine and the same commit (e7412c2),
read every cited line, and tried to break each claim. Method notes that matter for reading the
numbers below: the backend suite was run with
`Back-End/.venv/Scripts/python.exe -m pytest Back-End/tests/ -q`, the API was driven through
`app.test_client()` exactly as above, and `tasklist` showed seven concurrent `python.exe`
processes from the rest of the panel during this window, so absolute wall times here are if
anything pessimistic rather than optimistic.

### Claim 1: `/api/predict` p50 went from 0.95 ms to 2.01 ms, and response shaping is 40 percent of the route

**Verdict: Partly.** The apportionment is confirmed and the headline number is not reproducible.

Confirmed. cProfile over 400 requests through the test client: `predict` at
`Back-End/api/app.py:1453` 0.810 s cumulative, `_predict_payload` at `:1111` 0.454 s (56 percent),
`_emit` at `:411` 0.333 s (41 percent), `_coerce_json` at `:380` 0.268 s (33 percent of the route),
`jsonify` 0.064 s. `_coerce_json` is entered **193,200 times for 400 requests**, exactly the figure
in the finding, 483 per request, and `isinstance` is called 1,046,800 times against the claimed
1,048,000. The body is 13,295 bytes by `json.dumps` and 12,418 on the wire, against the round 1
note at `docs/reviews/2026-11-17/13-performance.md:478` recording 9.4 KB, so the payload really did
grow about 41 percent. `_sigma_rows` at `:559` does build a row for all nine features
unconditionally (11 keys each, not twelve), `_extrapolation` at `:619` then keeps only the breaching
ones, the served `extrapolation.features` list is empty on a healthy matchup, and the block is 616
bytes or 4.6 percent of the body, matching the finding's 614 bytes and 4.6 percent. Measured
directly, `_sigma_rows` is **183.7 us** per call, a larger share of the route than this review
implies.

Refuted, first part. p50 2.01 ms did not reproduce. Three independent runs of 300 calls after 20
warm calls gave p50 **1.031, 1.066 and 1.125 ms**, p95 1.19 to 1.41, max 1.77 to 2.27. The
`/api/health` probe, which times one real prediction through the serving path, self-reports 0.559,
1.022 and 1.171 ms. Round 1 recorded p95 1.49 ms, which is above every round 2 p95 measured here,
and that is not consistent with a 2.1x regression in the median. The honest figure is about
**1.05 ms, roughly 10 percent above round 1**, most of it explained by the 41 percent larger body.

Refuted, second part. "221 us per request, 11 percent of the route, buys a field-name list" is
overstated by about 7x. An exact clone of `_coerce_json` with only the `path` bookkeeping removed,
keeping the tuple return and the `nulled` list, costs 148.9 us against 177.7 us for the shipped
function: the path strings cost **28.8 us**, 16 percent of `_coerce_json` and about 2.7 percent of
the route. `copy.deepcopy` of the same payload measures 82.6 us, within noise of the "82.9 us"
quoted in the finding, so the 221 us appears to be `_coerce_json` minus `copy.deepcopy`, which
charges the path argument for C level deepcopy speed.

**Corrected severity: should fix**, for the shaping cost only. `_emit` at 41 percent of the route
and `_sigma_rows` at 183.7 us are real and worth the two small changes proposed. The regression
framing is not supported.

### Claim 2: the published latency figure is now false, and a second figure contradicts it

**Verdict: Partly.** Both figures exist where stated. The word "false" does not survive, and the
two numbers are not two measurements of one quantity.

Confirmed. `docs/REBUILD_NOTES.md:259` reads "**Latency**: server-side p50 **0.9 ms**" and is
byte-identical to the same line at `4be4a16:docs/REBUILD_NOTES.md:244`, so it is untouched rather
than newly written. The comment at `Back-End/api/app.py:175` does say "at the measured 1.9ms per
prediction", and `git log -S` puts it in 106ee99 (2026-11-18), which `git merge-base` confirms is
not an ancestor of 4be4a16, so it is new in this programme.
`Back-End/tests/test_docs_truth.py:1` scopes itself to README against the bundle and asserts
nothing about timing.

Refuted. Against the measured 1.05 ms the document is about 15 percent optimistic, not
"overstates the product by 2.2x"; that multiple comes entirely from the 2.01 ms figure refuted
above. The two numbers also describe different things: `app.py:175` reasons about per prediction
cost inside a 32 matchup batch, and the batch route measures p50 **26.74 ms for 32 matchups, or
0.836 ms per prediction**, so 1.9 ms is a conservative bound for the capacity argument it is making
rather than a truer reading of the single request p50. One correction to the review's own grep:
besides `Back-End/tests/test_health_contract.py:160`, line `:185` asserts
`first_latency < 1000.0`, which is a real latency ceiling, merely a very loose one. The point that
nothing would catch a 10x move stands; "nothing in the running system measures it" does not, since
`/api/health` reports `probe.latency_ms` on every call.

**Corrected severity: nice to fix.** One stale number in a rebuild note, about 15 percent out, with
a second number elsewhere that is measuring something else.

### Claim 3: one test is 187.7 s, its docstring says "seconds to run", and the local suite went from 6 s to 5m20s

**Verdict: Confirmed, and understated here.** This is the strongest of the seven.

My own run: **532 passed, 5 skipped in 403.92 s**, with the durations report naming
`test_serving_rollup_reproduces_training_rollup_exhaustively` at **314.01 s**, 78 percent of the
whole run, against the review's 187.71 s of 320.10 s. Profiling the 2024 slice of the same sweep
(3,276 comparisons, 103.4 s unprofiled) apportions it almost exactly as claimed: `_latest_roster`
at `Back-End/nba/features/state_store.py:355` is **171.2 s of 175.7 s, 97.4 percent**, with
100,821 `set_index` calls (30.8 per call against the claimed 30) and 44,875 `sort_values` (13.7 per
call against 13.5). The double `set_index("gameId")` is at `:373` and `:374` as cited; the per
player sort is at `:378`, not `:377`. The docstring at `:189` says "seconds to run" and the module
docstring at `:14` repeats "runs in seconds", so the wrong figure appears twice. The CI claim
holds: the gate is `@pytest.mark.skipif(not INTERIM_READY, ...)` at `:185`, and
`.github/workflows/ci.yml` states and shows that the runner checks out no `Back-End/data/interim`.
The cost is genuinely new: `git log -S` puts the exhaustive test in 68a6bd6, after 4be4a16, where
the same file carried only a sampling `test_serving_rollup_reproduces_training_rollup`.
`_latest_roster` itself is not new, so what regressed is how often the suite calls it, which is the
right reading. The replay arithmetic checks out too:
`Back-End/reports/serve_replay_20261118T162425Z_c08071d_20261118T180138Z.json` holds
`runtime_seconds_per_game 0.441` and `eligible_population 4288`, which is 31.5 minutes.

**Corrected severity: should fix**, unchanged.

### Claim 4: `/api/track-record` and `/api/coverage` serialise the same immutable file three times per request

**Verdict: Confirmed on the mechanism, Partly on the magnitude.**

Confirmed. `_artifact_size` at `Back-End/api/app.py:1832` is a bare
`len(json.dumps(payload, default=str))` called at `:1865` only to fill `artifact_bytes`; `_emit`
then deep copies the same payload through `_coerce_json`; `jsonify` serialises the copy. The
artifacts really are parsed once at startup (`Back-End/nba/api/bundle.py:423` onward reads
`OPTIONAL_JSON_FILES` into `self.extras`) and `find_extra` at `:445` is a dict lookup, so all three
passes are per request work on immutable input. Measured `_coerce_json` cost on the two payloads:
332.2 us for track record, matching the review's 331.9 us, and **504.7 us for coverage, more than
double the 224.2 us claimed**, so the coverage half is understated. The byte counting pass alone is
116.6 us and 147.2 us.

Partly. The route latencies did not reproduce: p50 **0.881 and 0.825 ms** for `/api/track-record`
and **1.031 and 1.071 ms** for `/api/coverage`, against the claimed 1.405 and 1.269, with
`/api/model` at 0.243 to 0.402 ms and `/api/teams` at 0.387 ms. The ordering and the roughly 2x to
3x gap against `/api/model` hold; the absolute numbers are inflated like the rest of this review's
timings. Unmentioned mitigations exist but do not cancel the finding: `include=summary` drops the
artifact entirely and an oversized artifact is omitted at `:1888`.

**Corrected severity: nice to fix.** Both routes are once per page load, not per keystroke, and the
whole waste is about half a millisecond of server CPU per call. The suggested `(build_id, include)`
cache is correct and cheap, but nothing here reaches a user.

### Claim 5: page load makes four serialised round trips to reach a route the server advertises

**Verdict: Confirmed.**

I traced the chain rather than taking it on trust. `readCoverage` cannot match the `/api/model`
payload: `bucketRows` in `Front-End/src/lib/coverage.js:53-59` only looks for keys named
`buckets`, `bins`, `rows`, `table`, `coverage_by_bucket` or `bucket_coverage` on
`payload`/`artifact`/`summary`/`coverage`, and the model payload carries its bucket shaped rows
under `reliability` (verified: ten rows of `bin_low`, `bin_high`, `n`, `observed_rate`,
`predicted_mean`), so `/api/coverage` is always requested. `readTrackRecord(model)` then misses, so
`/` is requested, and `/` advertises `/api/track-record`, which matches `RECORD_HINT` at
`Front-End/src/hooks/useModelInfo.js:18` and is absent from `KNOWN` at `:8`, so the record arrives
on request four. Four awaits, each blocking the next, at `:88-115` as cited. Measured bytes for the
chain: 2,045 plus 26,990 plus 1,181 plus 15,668 equals **45,884 bytes, 44.8 KB**, slightly under
the "about 49 KB" claimed. The 50 ms RTT arithmetic is sound, and the point that the comment at
`:108-109` justifies only the probe loop is fair.

**Corrected severity: nice to fix.** Three of the four trips are avoidable with one `Promise.all`,
the cost is zero on localhost and about 150 ms of avoidable serialisation on a real network, and no
correctness property depends on the order.

### Claim 6: the front-end bundle grew 13.8 percent gzipped with no ceiling anywhere

**Verdict: Partly.** Today's numbers are exact. The growth figure rests on a baseline that cannot
be re-derived from this repository.

Confirmed. `Front-End/build/static/js/main.6a7b381d.js` is **541,171 bytes raw** and **162,753
gzipped** at level 6, exactly as claimed (162,341 at level 9). The source map is 2,558,724 bytes and
sits beside the bundle. The source tree excluding tests is **4,226 lines**. Grep of `Front-End/src`
finds zero `React.memo` and zero `axios` importers. `.github/workflows/ci.yml` builds the front end
and asserts no size and no timing, only `NBA_MIN_EXECUTED` and a jest discovery count, so "no
ceiling anywhere" is accurate.

Not verifiable. `Front-End/build` is untracked (`git ls-files Front-End/build` is empty), so the
round 1 474 kB and 143 kB cannot be recovered at 4be4a16, and rebuilding the old tree is outside
read only. The 13.8 percent therefore rests on the previous review's own note rather than on
anything in the repository. Two citation slips: `axios` is at `Front-End/package.json:13`, not
`:11`, and the `Where` line cites `package.json:17`, which is `web-vitals`.

**Corrected severity: nice to fix**, which is roughly where the finding puts itself: it concedes
162 kB is defensible for React 19 plus MUI and explicitly disclaims the re-render half.

### Claim 7: the round 1 memory anti-pattern was copied verbatim into new code

**Verdict: Partly.** The copy is real and is new code. The measured ceiling is about 15 percent
smaller than stated, because the frame the sweep actually passes is not the shipped frame, and
"regression" is the wrong shelf for it.

Confirmed. `Back-End/nba/experiments/inputs.py:187` and `Back-End/nba/features/rotation.py:133` are
the same line of text, `groups = dict(list(pg.groupby(["teamId", "season_start"], sort=False)))`,
and the comment at `:178-181` explains the duplicated loop without noticing it.
`git cat-file -e 4be4a16:Back-End/nba/experiments/inputs.py` fails, so the file is new since
round 1. `reshrink_player_frame` does `out = pg.copy()` at `:146`, not `:148`. Measured on the
shipped frame: 920,270 rows, **296.2 MB deep**, and the 892 group dict holds **303.6 MB**, so the
duplication is real and is marginally larger than the frame itself.

Partly refuted on magnitude. The sweep never hands `rotation_at` the shipped frame.
`Back-End/nba/experiments/sweeps.py:319-320` applies `guard.filter_to_experiment_window` before
`sweep_shrinkage`, which cuts the frame to seasons 1996 to 2020: **773,204 rows, 248.8 MB deep,
742 groups holding 255.0 MB**. So the real ceiling in the real code path is about 250 MB
duplicated, not the "292 MB to 423 MB" measured on a frame this path never sees.

Refuted on classification. Nothing in a shipped path got heavier between 4be4a16 and e7412c2:
`rotation.py:133` is unchanged, and the new copy is in a developer only sweep script that the
review itself records as having completed on this machine. A new script adopting an existing
pattern is propagation, not regression, and no user or build output is worse than it was.

**Corrected severity: nice to fix.** Worth fixing at the source so it stops spreading, as the
finding argues, but it is a headroom note on a script that runs by hand.

### Summary of this pass

Three of the seven survive intact or nearly so: claim 3, claim 5, and claim 4's mechanism. Claim 3
is confirmed and if anything understated. The two findings built on the 2.01 ms measurement, claims
1 and 2, do not survive in that form: the measured p50 on this machine is about 1.05 ms, the
`/api/health` probe agrees, round 1's own p95 exceeds round 2's, and the 221 us attributed to path
strings is 28.8 us when measured against the same function with only the path removed. Response
shaping is genuinely 41 percent of the route and `_sigma_rows` is genuinely 184 us, so the fixes
proposed are still worth making; the regression that motivated the half point grade cut is not
there. Claims 6 and 7 are accurate about today's code and overstated about the delta since round 1.
