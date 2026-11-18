# Performance and Resource Review: NBA Game Predictor

Reviewer: 13-performance (performance engineer). Commit 4be4a16 on main, 2026-11-17.

Measurement environment: Windows 11, Back-End/.venv Python 3.14.4, pandas 3.0.5, numpy 2.5.3,
scikit-learn 1.9.0. Latency figures are medians over 50 to 3,000 iterations. Pipeline stage
timings are single observations on a warm OS page cache unless marked cold. Peak memory is
Windows `PeakWorkingSetSize` read per process via `psapi.GetProcessMemoryInfo`. I wrote nothing
outside this file: no training run, no `refresh_state.py`, no writes to `data/` or `artifacts/`.

## Grade: 7.5/10

The serving path is the best part of this codebase and it is not close. Measured `/api/predict`
p50 is 0.95 ms (p95 1.49 ms, 9.4 KB response), which independently confirms the 0.9 ms claim at
docs/REBUILD_NOTES.md:244 and clears the project's own 15 ms target at
docs/ARCHITECTURE_PLAN.md:283 by more than an order of magnitude. The architecture that gets it
there is correct rather than lucky: Back-End/nba/features/state_store.py:1 precomputes 36.5 KB of
per-team state so the request path touches no file, and Back-End/api/app.py:46 loads the bundle
once. I drove 12,200 requests through the route looking for a leak and found none (resident set
plateaus at +5.7 MB after roughly 4,200 requests and then stops moving). That is genuinely strong
work and it is why this is not a 6.

It is not an 8 or 9 because the build side was never measured at all, and the single largest
resource fact in the project is undocumented: `pd.read_csv(..., low_memory=False)` at
Back-End/nba/ingest/readers.py:59 peaks at 1,635 MB of working set to parse a 318 MB CSV, and
passing explicit dtypes on the same call cuts that to 261 MB at the same wall time (measured, both
directions). A 6.3x avoidable memory ceiling that nobody wrote down is exactly the gap this lens
exists to find, and it cascades: player_games.pkl is 121 MB where 54 MB does the job, and its
resident footprint is 296 MB where 56 MB does. Three further redundancies are each measured and
each cheap to remove: `matrix_from_frame` is rebuilt three times per training run
(Back-End/nba/train/train.py:67 twice plus Back-End/nba/train/run_training.py:74),
`compute_form` is 7.4x slower than a cumsum formulation that produces identical output to 7.1e-15,
and the request path spends 36% of its time on a scikit-learn `predict_proba` pair that is
bit-identical (2.22e-16 across all 870 ordered matchups) to the `contributions()` arithmetic the
same route already performs. On the client, DEBOUNCE_MS at Front-End/src/hooks/usePrediction.js:4
adds 350 ms to every prediction, 368 times the server p50, for a reason (per-keystroke requests)
that does not apply to a MUI `Select`. None of this is broken and none of it reaches a user as a
wrong answer, which is why it is not a 6: it is a fast product with an unmeasured build and three
or four obvious wins left on the table.

### What would raise this by 1 point
- Pass an explicit `dtype=` mapping in `_read_base` at Back-End/nba/ingest/readers.py:59 and drop
  `low_memory=False`. Verify peak working set for a `load_player_stats()` call falls below 400 MB.
- Write the measured rebuild cost into docs/REBUILD_NOTES.md: per-stage seconds, peak memory, and
  a stated minimum RAM to rebuild. Today no document states any of the three.
- Hoist the two redundant `state_from_dict` calls out of Back-End/api/app.py:190 and :191.
  Verify `state_from_dict` is entered twice per request, not four times.
- Call `matrix_from_frame` once in `run_training.main` and pass `X` into `walk_forward`. Verify
  the profile shows one call, not three.
- Remove `xgboost`, `matplotlib` and `seaborn` from Back-End/config/requirements.txt (92.5 MB
  installed, zero references in Python source) and add `waitress`, which app.py:14 documents as the
  production server but which is absent from requirements and not installed in .venv.

### What would raise this by 3 points
- Everything above, plus: replace the scikit-learn call at Back-End/api/app.py:203 and :208 with
  `sigmoid(total_lo)` from the contributions already computed at :210. Verify p50 drops below
  0.5 ms and that a test asserts agreement with a stored sklearn reference to 1e-12.
- Cut DEBOUNCE_MS to 0 for `Select` changes at Front-End/src/hooks/usePrediction.js:4 (keep the
  AbortController and the sequence guard, which are the parts that actually prevent races).
  Verify with a timed interaction that a team change to rendered probability completes under 50 ms.
- Vectorise the expanding means in Back-End/nba/features/team_form.py:31 to groupby cumsum.
  Verify `compute_form` under 0.6 s and `std_net_rtg` identical to the current output to 1e-12
  with the same null pattern.
- Stop materialising all 892 groups at Back-End/nba/features/rotation.py:133. Verify resident set
  during `build_rotation` stays within 50 MB of the loaded frame rather than the measured +144 MB.
- Add real instrumentation: a server-side duration log or `Server-Timing` header per request, and
  pass a callback to `reportWebVitals` at Front-End/src/index.js:17, which is currently called
  with no argument so the app collects zero client telemetry. A performance claim in the docs that
  nothing in the running system measures is a claim that will quietly rot.
- Commit a measured regression budget: a test that fails if p50 exceeds some ceiling and if peak
  rebuild memory exceeds some ceiling. Right now nothing would notice a 10x regression.

## What I looked at

Read in full: Back-End/nba/ingest/readers.py, Back-End/nba/ids.py, Back-End/nba/paths.py,
Back-End/nba/config.py, Back-End/nba/features/{spine,gameframe,elo,rest,team_form,player_index,
rotation,state_store,assemble}.py, Back-End/nba/explain/contributions.py,
Back-End/nba/api/bundle.py, Back-End/api/app.py, Back-End/nba/train/{train,run_training}.py,
Back-End/scripts/refresh_state.py, Front-End/src/{App.js,index.js,reportWebVitals.js},
Front-End/src/hooks/usePrediction.js, Front-End/src/lib/teamColors.js,
Front-End/src/components/TeamPicker.js, Front-End/package.json,
Back-End/config/requirements.txt, .gitignore.

Measured (all read-only, nothing written outside this report):
- Per-endpoint latency and response size through the Flask test client, plus a cProfile of 400
  `/api/predict` calls.
- Micro-benchmarks of `state_from_dict`, `build_matchup_vector`, `contributions`,
  `model.predict_proba`, `platt.predict_proba`.
- Equivalence of the sklearn path and the analytic path over all 870 ordered matchups.
- A 12,200-request leak probe with per-2,000-request working set sampling.
- Interpreter startup decomposed per import, and resident set after each import.
- `pd.read_csv` of PlayerStatistics.csv in four variants (current, explicit dtypes, chunked,
  pyarrow) each in its own process for a clean peak.
- Stage timings for `build_spine`, `build_player_index`, `compute_elo`, `compute_rest`,
  `compute_form`, `build_rotation`, `build_training_frame`, `matrix_from_frame`,
  `build_serving_state`, plus internal decomposition of `load_player_stats`,
  `_team_season_rollup` and the rotation grouping.
- A vectorised `compute_form` counterfactual, checked for output equivalence.
- Pickle write/read cost and size for player_games.pkl as shipped versus category and narrow dtypes.
- Front-End production bundle raw and gzip sizes, source map sizes, and bundle content greps.
- The test suite: 31 passed in 5.98 s.

Deliberately not covered: I did not run `run_training.main` or any model fit, so the cost of the
13 lbfgs fits in a full training run is the one pipeline number I do not have. I did not benchmark
concurrency under waitress (it is not installed). I did not profile React render time with the
Profiler, so my front-end findings are code-level plus bundle measurement, not render traces. I did
not measure network transfer since the app is localhost-only.

## Strengths

### The request path really is two dict lookups and arithmetic
- Where: Back-End/nba/features/state_store.py:1, Back-End/api/app.py:46
- What and why: the serving state is 36.5 KB holding 30 teams and 410 roster slots, built once at
  training time. Measured `/api/predict` p50 0.95 ms, p95 1.49 ms, max 1.70 ms over 50 calls after
  warmup. `/api/health` 0.15 ms, `/api/model` 0.17 ms, `/api/teams` 0.25 ms. The docstring at
  app.py:9 claims requests touch no file and the profile confirms it: zero file operations in the
  route. This is the single most valuable performance decision in the project and it is correct.

### No memory leak in the request path
- Where: Back-End/api/app.py:163
- What and why: I drove 12,200 `/api/predict` calls with a `gc.collect()` and a working set sample
  every 2,000. Resident set went 170.9 MB, 173.9, 176.5, then 176.5 four times in a row. It
  plateaus at +5.7 MB and stays there. For a route that builds four dataclass trees, a numpy array
  and a 9.4 KB JSON document per call, that is a clean result worth recording.

### The rotation inner loop is numpy, not Python, where it counts
- Where: Back-End/nba/features/rotation.py:46-76
- What and why: `_team_season_rollup` builds dense (n_games x n_players) matrices and does the
  shift/ffill/rolling work in pandas and numpy rather than looping players. Only the outer
  per-game accumulation at rotation.py:84 is Python. Measured 4.10 ms per team-season across 892
  groups, roughly 49 us per team-game. Had the player dimension also been a Python loop this stage
  would be minutes, not seconds.

### Startup refuses to serve a mismatched model
- Where: Back-End/nba/api/bundle.py:38-45
- What and why: not a speed property but a resource one. The shape and feature-name assertions cost
  microseconds at load and remove any need for per-request validation of the model contract, which
  is how some codebases end up paying that cost 1,000 times a second. `load_current()` measured at
  166.8 ms total.

### Pipeline cost is modest in absolute terms
- Where: Back-End/scripts/refresh_state.py:90-95
- What and why: measured sum of the six rebuild stages is roughly 21.5 s warm (spine 0.86,
  elo 0.14, rest 0.67, player index 10.63, rotation 6.17, form 3.04). `build_serving_state` adds
  1.37 s. A rebuild is a coffee-free operation, which makes the idempotent full-recompute choice
  documented at refresh_state.py:19 a good trade rather than an expensive one.

## Urgent (fix now)

None.

Stated plainly: nothing in my lens produces a wrong answer, loses data, or is broken while looking
like it works. The one candidate was the 1,635 MB read peak, and I am not calling it urgent because
it fails loudly with a MemoryError rather than silently degrading, and on a machine with enough RAM
it is invisible. The equivalence check I ran across all 870 matchups also rules out the worst class
of performance bug in this kind of code, a fast path that disagrees with the slow path: there is no
fast path yet, and when one is added the check is already written down below.

## Should fix

### pd.read_csv peaks at 1,635 MB to parse a 318 MB file
- Where: Back-End/nba/ingest/readers.py:59
- What and why: `pd.read_csv(path, usecols=usecols, low_memory=False)` is the entry point for all
  three raw readers. Measured on PlayerStatistics.csv (318 MB, 1,639,236 rows, 23 allowlisted
  columns), in its own process: 2.88 s, resulting frame 713 MB deep, resident 382 MB, **peak
  working set 1,635 MB**. `low_memory=False` is the direct cause: it forces pandas to buffer the
  whole file before inferring a dtype per column. I measured three alternatives on the same call,
  each in a fresh process: explicit dtypes 2.71 s / 327 MB deep / 240 MB resident / **peak 261 MB**;
  chunked at 200k rows 3.27 s / peak 684 MB; pyarrow engine unavailable (pyarrow is not installed).
  So the explicit-dtype variant is 6.3x cheaper in peak memory, 55% smaller resident, and very
  slightly faster. This is the binding resource constraint on anyone rebuilding from scratch and it
  is nowhere in the docs. The dtype breakdown shows why the current read is so large: 16 columns
  come back as float64 for box-score counts that never exceed about 100, and gameId carries 72,302
  distinct values across 1.64 M rows.
- Fix: add a module-level dtype map beside each allowlist in readers.py and pass it to
  `_read_base`, then delete `low_memory=False` (it is meaningless once dtypes are explicit). For
  PLAYER_COLS: `personId` int32, every box-score count float32 (they must stay float because
  `numMinutes` NaN is the load-bearing DNP marker per Back-End/nba/ids.py:69), and
  `firstName`/`lastName`/`playerteamCity`/`playerteamName` as `category` (1,873 / 3,230 / 51 / 43
  distinct). Keep `gameId` as string at read time since Back-End/nba/ingest/readers.py:76 and
  Back-End/nba/features/player_index.py:56 both do `.astype(str)` on it. Then record the measured
  peak and a minimum-RAM line in docs/REBUILD_NOTES.md.

### 36% of the request is a scikit-learn call the route has already done by hand
- Where: Back-End/api/app.py:203-208, with the equivalent arithmetic at
  Back-End/nba/explain/contributions.py:44-68 invoked at Back-End/api/app.py:210
- What and why: the route calls `b.model.predict_proba` (measured 158.9 us for a single row) then
  `b.platt.predict_proba` (65.6 us), then at :210 calls `contributions()`, which recomputes the
  same quantity analytically from `meta["scaler_mean"]`, `meta["scaler_scale"]`,
  `meta["coefficients"]`, `meta["intercept"]` and the Platt `a`/`b` in 3.4 us. The route then
  asserts the two agree at :281 via `verify_reconciliation`. In the cProfile of 400 requests, the
  sklearn pipeline accounts for 0.224 s of a 0.621 s route, and `validate_data`/`check_array` is
  entered 1,200 times (three per request) to validate a 1-by-9 array. I checked the equivalence
  directly over all 870 ordered matchups: **max absolute difference 2.22e-16**, which is one unit
  in the last place of a float64, and no feature vector contained a NaN (the default spec at
  Back-End/nba/features/spec.py:41-57 is entirely REQUIRED or IMPUTE_PRIOR, so NaN cannot reach the
  model). Measured side by side: sklearn two-stage path 277.4 us per request, analytic path 3.7 us,
  a 75x difference on that step. The project is paying 36% of its latency budget to compute a
  number it already has, and carrying a sklearn import into the serving process to do it.
- Fix: in `predict`, call `contributions(x, b.spec, b.meta, b.platt)` first, then set
  `p = sigmoid(total_lo)` using the `sigmoid` already in contributions.py:35, and delete lines
  203-208. Keep `verify_reconciliation` but re-point it at a stored reference: add a test that
  builds the vector for a fixed matchup, runs the pickled sklearn pipeline once, and asserts the
  analytic probability matches to 1e-12. That keeps the fail-fast guarantee that
  Back-End/nba/api/bundle.py:38 was written to protect while removing the per-request cost.

### matrix_from_frame is rebuilt three times per training run
- Where: Back-End/nba/train/train.py:67, called from Back-End/nba/train/run_training.py:41 and :51,
  plus a third direct call at Back-End/nba/train/run_training.py:74
- What and why: `walk_forward` begins by calling `matrix_from_frame(df, spec)` on the full frame,
  and `run_training.main` calls `walk_forward` twice (validation, then holdout) and then calls
  `matrix_from_frame` again for the final fit. Measured: `matrix_from_frame` is 1.19 s for 49,524
  games (23.9 us per row, of which `df.to_dict("records")` is 0.40 s and the per-row work is
  14.0 us with `context_from_row` and 5.3 us for `build_matchup_vector` alone). So roughly 2.4 s of
  the training run is spent producing a matrix that is byte-identical to one already in memory,
  plus a transient 293 MB peak for the records list each time. It is not large today. It is pure
  waste, it scales with every season added, and it triples under any hyperparameter sweep.
- Fix: compute `X, keep = matrix_from_frame(df, spec)` once in `run_training.main` before the
  validation block and add optional `X`/`keep` parameters to `walk_forward` so it uses them when
  supplied. Keep the current self-contained behaviour when they are omitted so the existing tests
  and any ad hoc call still work.

### compute_form is 7.4x slower than an equivalent cumsum formulation
- Where: Back-End/nba/features/team_form.py:31-38
- What and why: seven columns each go through
  `g[c].transform(lambda s: s.shift(1).expanding(min_periods=3).mean())`, which is a Python-level
  call per group per column. The spine has 99,048 rows in 1,177 `(teamId, season_start)` groups, so
  that is 8,239 lambda invocations each constructing an expanding window object. Measured
  `compute_form` 3.04 s, the second largest share of the non-player pipeline. I wrote the cumsum
  equivalent (group cumsum minus the current row, divided by a prior non-null count masked below
  min_periods) and measured it at **0.41 s, a 7.4x speedup**, with `std_net_rtg` matching the
  current output to a max absolute difference of 7.105e-15 and an identical null pattern. Only
  `D_std_net` reaches the model per the comment at team_form.py:9, so the blast radius of the
  change is small and verifiable.
- Fix: replace the expanding-mean loop with group cumsum arithmetic as above. `wins_to_date` at
  team_form.py:38 can lose its lambda the same way (`g["win"].cumsum() - df["win"]`), which is
  already the pattern used correctly at Back-End/nba/features/player_index.py:79-81. Leave
  `r10_pd` on `rolling(10)` since a fixed window has no cheap cumsum form worth the complexity.
  Assert equivalence against the current output in a test before deleting the old code.

### The whole player frame is duplicated in memory to iterate 892 groups
- Where: Back-End/nba/features/rotation.py:133, with a second per-group copy at
  Back-End/nba/features/rotation.py:140
- What and why: `groups = dict(list(pg.groupby(["teamId", "season_start"], sort=False)))`
  materialises every group as a standalone DataFrame and holds all 892 simultaneously for the whole
  build. Measured: the dict costs only 0.13 s to construct, but resident set goes from 363 MB to
  507 MB and the sum of group deep memory is 304 MB against 296 MB for `pg` itself, so this is a
  complete redundant copy of the frame held for the duration. Line 140 then builds another copy per
  group via `sub[sub.gameId.isin(set(cal_games))]` (0.24 s total, 0.26 ms per group). On top of the
  1,635 MB read peak this is the second avoidable memory multiplier in the build.
- Fix: iterate the grouping lazily instead of materialising it. Either merge the team calendar onto
  `pg` once on `(teamId, season_start, gameId)` and then iterate a single `groupby`, or keep a dict
  of integer index arrays (`pg.groupby([...]).indices`) and slice with `.iloc` inside the loop. The
  `isin` filter at :140 becomes unnecessary once the calendar is joined rather than intersected.

### 350 ms of client debounce on an interaction that cannot produce keystrokes
- Where: Front-End/src/hooks/usePrediction.js:4 and :41
- What and why: `DEBOUNCE_MS = 350` delays every `/api/predict` call. The justification in the
  docstring at usePrediction.js:11 is "so flipping through the dropdown does not fire a request per
  keystroke", but the control is a MUI `Select` at Front-End/src/components/TeamPicker.js:29-41,
  which fires `onChange` once per committed selection. There are no keystrokes to coalesce. Against
  a measured server p50 of 0.95 ms, the debounce is 368x the work it is protecting, so roughly 99.7%
  of the wait between picking a team and seeing a probability is this timer. It also applies to the
  player toggles at Front-End/src/App.js:28-38, which is the interaction where responsiveness
  matters most: marking a player out is the app's one exploratory gesture and it costs 350 ms
  every time. `LinearProgress` at Front-End/src/App.js:70 is shown for that whole window because
  `setLoading(true)` fires at usePrediction.js:38 before the timer, so the user is shown a progress
  bar for a request that has not started.
- Fix: drop `DEBOUNCE_MS` to 0 (or delete the `setTimeout` wrapper). Keep the `AbortController` at
  usePrediction.js:34 and the monotonic `seq` guard at :33, which are the mechanisms that actually
  prevent a stale response from overwriting a newer one and which the docstring correctly identifies
  as load-bearing. If a debounce is wanted later for a future free-text search control, scope it to
  that control rather than to the shared hook.

## Nice to fix

### Each request builds four TeamStates where two would do
- Where: Back-End/api/app.py:190-191 and :196-197
- What and why: `h0`/`a0` are constructed at :190-191 solely to read `.as_of` at :192, then `home`
  and `away` are constructed again at :196-197 with the resolved game date. The cProfile confirms
  it: 1,600 entries to `state_from_dict` for 400 requests, four per request, 0.111 s total. At
  28.7 us per call that is roughly 57 us of waste per request, about 9% of the route. The dict
  already carries the value: `b.teams[h_id]["as_of"]` is the same string that
  Back-End/nba/features/state_store.py:129 parses back out.
- Fix: read `as_of` directly from the two dicts at :192 with `pd.Timestamp(b.teams[h_id]["as_of"])`
  and delete lines 190-191, keeping only the `home`/`away` construction at :196-197. Note the
  `forced_out` argument must stay on the surviving calls.

### player_games.pkl is 121 MB where 54 MB is sufficient
- Where: Back-End/nba/features/player_index.py:100-104 and :149
- What and why: the shipped pickle is 121 MB on disk and 296 MB deep in memory for 920,270 rows.
  Per-column deep memory shows where it goes: gameId 52.5 MB, lastName 51.1 MB, firstName 50.0 MB,
  game_class 46.0 MB, so roughly 200 MB of the 296 MB is repeated strings over small distinct sets
  (3,230 surnames, 1,873 forenames, 4 game classes). Every float column is float64 for values that
  are minutes, game scores and per-36 rates. I measured the rewrite: category dtypes on those four
  columns plus float32 on the seven rate columns and narrow ints on the rest gives **54 MB on disk
  (down from 121 MB), 56 MB deep (down from 296 MB), and to_pickle in 0.02 s instead of 0.27 s**.
  This is the file every downstream stage loads, so the saving is paid back in
  Back-End/nba/features/rotation.py:126 and Back-End/nba/features/state_store.py:54 as well.
- Fix: narrow the dtypes in the `keep` projection at player_index.py:100 before the return. float32
  is ample for `gs36`-family values which `validate_player_index` at player_index.py:112 already
  bounds to roughly [-10, 40]. If `firstName`/`lastName` become categories, check
  Back-End/nba/features/state_store.py:40, which formats them with an f-string and will work
  unchanged. Note that `minutes` must keep NaN-capable float semantics per
  Back-End/nba/ids.py:69.

### 2.3 MB of source maps sit beside a 143 kB bundle
- Where: Front-End/package.json:17 (`"build": "react-scripts build"`), output at
  Front-End/build/static/js/main.d63d66ee.js.map
- What and why: measured production build: main.d63d66ee.js is 474 kB raw and **143 kB gzipped**,
  the lazy chunk is 4 kB raw / 1 kB gzipped, and CSS is under 1 kB. Alongside them CRA writes
  main.d63d66ee.js.map at **2,312 kB**, 16x the gzipped bundle and 74% of the 3.1 MB build
  directory. A static host serving `build/` serves those maps to anyone who requests them. The
  bundle itself is reasonable for React 19 plus MUI (I confirmed MUI is the bulk: MuiSelect,
  MuiTabs, MuiTooltip and MuiButtonBase class markers are all present), so the bundle is not the
  problem; the maps are.
- Fix: set `GENERATE_SOURCEMAP=false` for the production build, or keep the maps but exclude
  `*.map` at the serving layer. If maps are wanted for debugging, upload them somewhere
  authenticated rather than next to the bundle.

### requirements.txt installs 92.5 MB that nothing imports, and omits the documented server
- Where: Back-End/config/requirements.txt:6-8, against the run instructions at
  Back-End/api/app.py:14
- What and why: `xgboost` (57 MB installed), `matplotlib` (33 MB) and `seaborn` (2.5 MB) appear in
  requirements and are referenced nowhere in Back-End/nba, Back-End/api, Back-End/tests or
  Back-End/scripts (grepped for the package names and `pyplot`: zero hits). That is 92.5 MB of
  download and install that everyone rebuilding from scratch pays for. Meanwhile app.py:14-16
  documents `waitress-serve` as the production command and explains why gunicorn will not work on
  Windows, but `waitress` is not in requirements and is not installed in Back-End/.venv, so the
  documented production path cannot be executed as written. The file also pins nothing upward:
  `pandas>=2.2.0` resolved to pandas 3.0.5 here, whose string dtype change is exactly what the
  memory figures in this report depend on, so a fresh install months apart will not reproduce them.
- Fix: delete lines 6-8, add `waitress`, and add upper bounds or a lockfile so the measured numbers
  stay reproducible. Also remove `axios` from Front-End/package.json:10: I grepped the production
  bundle and `axios` appears 0 times because the hook uses `fetch` at
  Front-End/src/hooks/usePrediction.js:43, so it is a declared dependency with no importer. The
  four `@testing-library` entries and `web-vitals` belong in `devDependencies` rather than
  `dependencies` for the same reason.

### allTeams() re-sorts with Intl collation on every render
- Where: Front-End/src/lib/teamColors.js:13-15, called at Front-End/src/components/TeamPicker.js:36
- What and why: `allTeams()` does `teamAssets.teams.slice().sort((a, b) => a.full_name.localeCompare(b.full_name))`
  and is invoked inside the render body of both TeamPickers, so every App render performs two
  copies and two locale-aware sorts of 30 items plus 30 `MenuItem` element creations. The list is
  static (Front-End/src/data/team_info.json is 7 kB and never changes at runtime). I am inferring
  the render cost here rather than measuring it: at 30 elements this is almost certainly
  microseconds and invisible, so it is listed as hygiene, not as a user-visible problem. It is
  worth doing because the fix is one line and it removes a repeated `Intl.Collator` construction
  from a hot path for free.
- Fix: compute the sorted array once at module scope next to the `byCode` map at teamColors.js:6
  and return that frozen array from `allTeams()`.

## Improvements to existing systems

### The 5 s startup is 99% library import, and 44% of it is pandas for three Timestamp calls
- Where: Back-End/api/app.py:26-27, Back-End/nba/features/state_store.py:129,
  Back-End/nba/features/assemble.py:29-31
- What and why: measured cold interpreter startup for the serving process: numpy 960 ms,
  pandas 2,194 ms, sklearn 1,565 ms, flask plus flask-cors 234 ms, `nba.api.bundle` 5.6 ms,
  `load_current()` 167 ms, `api.app` 16.8 ms. Roughly 4.95 s of the 5.1 s is third-party import.
  Resident set tracks the same story: bare interpreter 16.2 MB, +numpy 30.4, +pandas 76.7,
  +sklearn.linear_model 155.7, +flask 166.1, +bundle 168.6 MB. So pandas costs 2.2 s and 46 MB and
  sklearn costs 1.6 s and 79 MB, while the bundle itself costs 167 ms and 2.5 MB. What pandas is
  actually used for in the serving path is `pd.Timestamp` parsing and comparison at app.py:192-197,
  state_store.py:129 and assemble.py:29-31, all of which `datetime.datetime.fromisoformat` does.
  sklearn is needed only for the `predict_proba` calls that the Should-fix item above shows are
  redundant, although unpickling the model object at Back-End/nba/api/bundle.py:23 will still
  import sklearn unless the artifact is changed to store plain coefficient arrays.
- Fix: in order of payoff and risk. First, replace the three `pd.Timestamp` uses in the serving path
  with `datetime.fromisoformat` and drop `import pandas` from api/app.py, which saves about 2.2 s and
  46 MB (the training path keeps pandas, which is correct). Second, once the analytic probability
  lands, change `run_training` to also write the coefficients as a small JSON or .npz so the serving
  bundle need not unpickle a sklearn estimator; that releases a further 1.6 s and 79 MB and makes
  the serving process dependent on numpy alone. This matters more than 5 s sounds: it is the
  startup the user watches every time they run `python api/app.py`, and it is also the per-worker
  cost under any multi-process server.

### The LRU cache the build spec called for was never built, and the number of distinct answers is 870
- Where: docs/ARCHITECTURE_PLAN.md:283 versus Back-End/api/app.py:163
- What and why: the plan specifies "an LRU capped at 2,000 entries keyed on (build_id, home_id,
  away_id, date, overrides_hash) - there are only 870 ordered matchups". I grepped
  Back-End/api and Back-End/nba for `lru_cache` and `cache`: zero hits. The cache is absent. I
  deliberately do not file this as a Should-fix, because the thing it was meant to achieve (the
  15 ms p50 target on the same line of the plan) is already met 15x over without it, and adding a
  cache keyed on build_id and overrides is real surface area for a stale-answer bug. What is worth
  recording is that the plan item was silently dropped rather than consciously retired, so the next
  person reading ARCHITECTURE_PLAN.md:283 will believe a cache exists.
- Fix: either add it narrowly (`functools.lru_cache` on a pure helper taking
  `(build_id, h_id, a_id, date_str, overrides_tuple)` and returning the response dict, with the
  cache created per bundle load so a new build cannot serve stale entries), or, better, strike the
  line from ARCHITECTURE_PLAN.md and add a sentence to docs/REBUILD_NOTES.md saying the cache was
  not needed because p50 came in at 0.95 ms. The second option is one sentence and is more honest
  than code nobody needs.

### Rotation's per-game loop does not matter today, but it will the day someone sweeps
- Where: Back-End/nba/features/rotation.py:84-117, and the unswept-constants note at
  docs/REBUILD_NOTES.md:256
- What and why: the lens asked whether the per-group Python loop matters. Measured answer: the outer
  loop over 892 team-seasons is not the cost (the grouping itself is 0.13 s and the `isin` filter
  0.24 s); `_team_season_rollup` is 3.66 s of the 6.17 s stage, i.e. the inner
  `for i in range(n_games)` over 74,102 team-games at roughly 49 us each. The remaining 2.5 s is
  the pickle load and frame setup. At 6.17 s absolute it does not matter, and I would not touch it
  for its own sake. What changes the arithmetic is the plan at docs/REBUILD_NOTES.md:256 to sweep
  `ROLL_WINDOW`, `SHRINK_MINUTES` and `LEAGUE_GS36`: `ROLL_WINDOW` is consumed at rotation.py:70-71
  so a window sweep re-runs the whole stage per candidate, and the shrinkage constants are consumed
  at Back-End/nba/features/player_index.py:84-98, so sweeping those re-runs `build_player_index`
  (10.63 s) plus rotation (6.17 s) per candidate. A modest 20-point grid is therefore about 5.6
  minutes of recompute and, more importantly, 20 repeats of the 1,635 MB read peak. The honest
  framing is that this loop is not a problem, it is a problem waiting for the next piece of planned
  work.
- Fix: before the sweep, not now. Cache the raw `load_player_stats()` result once per sweep session
  so the CSV is parsed a single time, parameterise `build_player_index` so the shrinkage constants
  are applied as a cheap final transform on cached cumulative sums rather than re-reading
  (cum_min, cum_gs, cum_pm at player_index.py:79-81 do not depend on K or LG at all, so every
  candidate can reuse them), and only then consider whether the rotation loop needs numba or a
  stride-tricks rewrite. The cumulative-sum observation alone turns a shrinkage sweep from 20 full
  rebuilds into one rebuild plus 20 cheap transforms.

## New things to add

### A measured performance budget in CI
- Where: new test beside Back-End/tests/test_assemble.py
- What and why: there is no test anywhere that would notice a performance regression. The suite is
  31 tests in 5.98 s and all of them are correctness. Given that the product's public claim at
  docs/REBUILD_NOTES.md:244 is a latency number, a regression in that number is a regression in a
  documented claim and nothing checks it.
- Fix: add a test that warms the Flask test client, times 200 `/api/predict` calls, and asserts the
  median is under a generous ceiling (5 ms leaves 5x headroom over the measured 0.95 ms and will not
  flake on a loaded CI box). Add a second that asserts `len(pickle.dumps(build_serving_state()))`
  stays under, say, 200 KB, so the serving state cannot quietly grow into something that no longer
  fits the two-dict-lookup design.

### Peak-memory instrumentation on the rebuild path
- Where: Back-End/scripts/refresh_state.py:86-95
- What and why: `rebuild()` prints six stage banners and no cost information at all. The project's
  most important resource fact (1,635 MB peak) is invisible to the person running it, and the second
  most important (which stage dominates) is too. Everything needed is one function call per stage.
- Fix: have `rebuild()` record `time.perf_counter()` and peak working set around each `main()` call
  and print a summary table at the end. On Windows this is `ctypes` against
  `psapi.GetProcessMemoryInfo`; portably it is `psutil.Process().memory_info().rss` with
  `resource.getrusage` for the peak on POSIX. Then the stage table in docs/REBUILD_NOTES.md stays
  true automatically instead of being a one-time measurement in a review document.

### Real client-side timing, since the server number is already known
- Where: Front-End/src/index.js:17 and Front-End/src/hooks/usePrediction.js:41-67
- What and why: `reportWebVitals()` is called with no argument, and reportWebVitals.js:2 guards on
  `onPerfEntry instanceof Function`, so the body never runs and the lazily-split web-vitals chunk
  (the 4 kB `453.c78bc6a8.chunk.js` in the build) is never even fetched. The app therefore measures
  nothing about what the user experiences, which is precisely the gap that let a 350 ms debounce sit
  in front of a 0.95 ms server without anyone noticing the ratio.
- Fix: pass a callback to `reportWebVitals` that logs to the console in development, and wrap the
  fetch at usePrediction.js:43 in a `performance.now()` pair so the panel can show, or at least the
  console can log, the real end-to-end time. Note that web-vitals 2.1.4 exposes `getCLS`/`getFID`
  and the current library has moved to `onCLS`/`onINP`, so upgrading means rewriting
  reportWebVitals.js; the dev-console callback is the cheap first step.

### A stated minimum machine for a rebuild
- Where: docs/REBUILD_NOTES.md, README.md:50, docs/QUICK_START.md:20
- What and why: the setup documents tell a new user to pip install and run, and say nothing about
  needing roughly 2 GB of free RAM for the player-statistics read or about 460 MB of free disk for
  data/interim (measured: 163 MB today across seven pickles, of which player_games.pkl is 121 MB).
  A rebuild on a small machine will fail with a MemoryError that looks like a bug in the code.
- Fix: one paragraph in README.md next to the install step stating measured peak memory, measured
  rebuild wall time, and interim disk use, with the caveat that the first run is slower because of
  cold disk cache (measured: PlayerStatistics.csv took 10.02 s cold against 2.88 s warm, so a cold
  first rebuild is roughly 7 s longer than the warm 21.5 s).

## Notes for the next review

- Single-observation timings in this report: all the pipeline stage numbers. If you re-measure and
  see a stage move by less than 30%, treat it as noise rather than a regression. The latency figures
  (medians of 50 to 3,000 iterations) and the memory peaks (fresh process per variant) are solid.
- The equivalence check worth re-running after any change to Back-End/api/app.py:203-210 or
  Back-End/nba/explain/contributions.py: build the vector for all 870 ordered matchups and compare
  `sigmoid(total_lo)` against the sklearn two-stage result. It was 2.22e-16 at this commit. If it
  ever exceeds about 1e-12, the scaler in the pickled pipeline and the `scaler_mean`/`scaler_scale`
  in metadata.json have drifted apart, which would also silently corrupt every explanation panel.
- Numbers to diff against next round: `/api/predict` p50 0.95 ms, p95 1.49 ms, response 9.4 KB;
  serving RSS 168.6 MB at rest and 176.5 MB steady after 12,200 requests; cold interpreter startup
  about 5.1 s of which 4.95 s is imports; `load_current()` 166.8 ms; read peak for
  PlayerStatistics.csv 1,635 MB; feature rebuild about 21.5 s warm (spine 0.86, elo 0.14, rest 0.67,
  player index 10.63, rotation 6.17, form 3.04); `build_serving_state` 1.37 s;
  `build_training_frame` 0.98 s; `matrix_from_frame` 1.19 s; player_games.pkl 121 MB on disk and
  296 MB deep; front-end main.js 474 kB raw and 143 kB gzipped with a 2,312 kB source map; test
  suite 31 passed in 5.98 s.
- I could not measure the model-fitting cost because running training is outside this review's
  permissions. With 9 features and roughly 30,000 training rows an lbfgs fit should be well under a
  second and 13 folds should not change the picture, but that is an inference and someone should put
  a number on it. If it turns out to be large, the three-times-redundant `matrix_from_frame` finding
  gets proportionally less important and fold-level caching gets more.
- pyarrow is not installed, so I could not test `engine="pyarrow"` for the CSV read. It is usually
  2x to 4x faster than the C engine on a file this shape and would make a stronger recommendation
  than explicit dtypes alone. Worth installing and measuring before committing to the dtype-map fix,
  though the dtype map is the better change regardless because it also shrinks the resident frame
  and every downstream pickle.
- Not covered by me and worth someone's time: concurrency behaviour. `waitress` is not installed so
  I could not measure multi-threaded throughput, and there is an unguarded lazy global at
  Back-End/api/app.py:43-50 where two concurrent first requests could each call `load_current()`.
  The consequence is 167 ms of duplicated work, not corruption, so it is minor, but a thread-safety
  reviewer should look at whether `BUNDLE` wants a lock or simply eager initialisation at import.
