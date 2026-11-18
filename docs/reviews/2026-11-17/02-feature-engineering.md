# Feature pipeline review: point-in-time correctness and train/serve skew

Reviewer: 02-feature-engineering. Commit 4be4a16, branch main. 2026-11-17.
Test suite run read-only: 31 passed in 6.42s.

## Grade: 5.5/10

The two halves of my lens get opposite verdicts, and the average is what you see. Point-in-time
correctness in the offline pipeline is close to exemplary: I traced every shift, expanding and
rolling window in `nba/features/` and could not find a single one that sees the future. The team
calendar pivot in `rotation.py:51-71` is the right answer to a genuinely hard problem, the
co-appearance matrix is updated after the row is emitted (`rotation.py:109-117`) rather than
before, `team_form.py:32-38` shifts before every aggregation, `player_index.py:77-82` subtracts the
current game out of each career cumulative sum, and `elo.py:76` stores the rating before applying
the result. I went looking for leaks and found none. I also stress-tested the central parity claim
far harder than the shipped test does: `state_store._latest_roster` plus `RosterState.aggregates`
reproduces `rotation._team_season_rollup` to floating-point exactness (worst absolute difference
8.9e-15) across 8,494 team-games in seasons 2022 to 2025 on all six aggregates, not the four the
test checks. That part of the system is as good as it claims.

The serving path is where it comes apart, and it comes apart in ways that reach the user. Two of
the nine shipped features are hardcoded placeholders on every single request, which I measured at
+0.0030 holdout log loss and a flipped predicted winner on 2.65% of games, while the UI prints the
placeholders as factual statements about both teams. The NaN policy encodes "no data" as "the two
teams are identical", so marking out a team's whole rotation through the documented `overrides`
field collapses the prediction from 99.3% to 53.9%. The `n_rot` aggregate launders missing data
into a confident extreme value on 102 training rows. The served `std_net` is systematically one
game stale while Elo and the rotation are current, so the serving state has three different as-of
points. The as-of guard that the module docstring calls the structural discipline cannot fire in
either production path. The declared `lo`/`hi` ranges are set so much wider than the measured
distributions that they bound nothing: a normal matchup served today (OKC vs WAS) puts `D_pm`
outside the entire 2000 to 2024 training range with no override applied and no flag raised. None of
this is architectural: the architecture is good and every fix below is small. But three independent
defects produce wrong answers or false claims today, which is more than "clear gaps", and the
project's own headline parity test is materially weaker than both its docstring and
`docs/ARCHITECTURE_PLAN.md:270` specify.

### What would raise this by 1 point

- `api/app.py` derives `rest_c` and `b2b` per team from `last_game_date` (already in the bundle,
  `state_store.py:92`) and the request's `gameDate` (already parsed, `api/app.py:193`), and passes
  them to the `rest_c=` / `b2b=` parameters `state_from_dict` already exposes
  (`state_store.py:108`). Checkable: `POST /api/predict` with `gameDate` one day after a team's
  `last_game_date` returns `matchup.home.is_back_to_back: true`, and the `rest_schedule` group
  log-odds differ between two matchups.
- When `rest` is not derivable, the response says so instead of printing a number: the
  `rest_schedule` sentence and evidence must not assert "Days of rest: X 2, Y 2" for a value nobody
  measured.
- `RosterState.aggregates` returns `float("nan")` for `n_rot` in the `sw <= 0` branch
  (`state.py:161-163`), and `rotation.py:110` does the same when `sw == 0`. Checkable: no training
  row has `talent` NaN together with `n_rot == 0`; today 102 rows do.
- A side with no usable roster raises `FeatureUnavailable` (HTTP 422) rather than being priced as
  parity. Checkable: marking out every rotation player returns 422, not `probability.home = 0.5388`.

### What would raise this by 3 points

- All four of the above, plus:
- `rest.py:80` computes `rest_days` on calendar days, as `docs/ARCHITECTURE_PLAN.md:197` specifies,
  not on fractional timestamp differences. Checkable: `rest.pkl` has at most 8 distinct `rest_c`
  values (today 227), and the coded `b2b` rate on regular-season team-games equals the true
  calendar rate of 0.23366 (today 0.16501).
- `spec.py` `lo`/`hi` are set from the measured training distribution and persisted into
  `feature_spec.json`, and the API returns an `extrapolation` block naming any feature outside that
  range plus degrades `confidence_tier` when one is. Checkable: OKC vs WAS today reports `D_pm` as
  out of range instead of silently returning 0.9725.
- `build_serving_state` computes each team's form and continuity rows for the hypothetical next
  game instead of reading the last played game's row (`state_store.py:93-95`). Checkable: the served
  `std_net` equals the mean of all games played, not the mean excluding the last one; today the gap
  averages 0.670 net-rating points and reaches 1.488.
- The parity test does what `docs/ARCHITECTURE_PLAN.md:270` asks: a few hundred historical games,
  full vectors, through the artifact (not through `_latest_roster` directly), with
  `np.testing.assert_array_equal`. Checkable: the test fails today because of the rounding at
  `state_store.py:100-101`, so passing it proves the rounding was fixed.
- `bundle.py` verifies `metadata.json`'s `spec_hash` against a hash computed over the live spec's
  full content (policies, priors, ranges) and over the config constants the serving aggregates read,
  and refuses to boot on a mismatch, as `docs/ARCHITECTURE_PLAN.md:283` specifies.

## What I looked at

Read in full: `nba/features/assemble.py`, `spec.py`, `rotation.py`, `player_index.py`,
`state_store.py`, `state.py`, `team_form.py`, `rest.py`, `spine.py`, `elo.py`, `gameframe.py`,
`nba/ids.py`, `nba/config.py`, `nba/paths.py`, `nba/ingest/readers.py`, `nba/train/train.py`,
`run_training.py`, `leakcheck.py`, `nba/api/bundle.py`, `nba/explain/contributions.py`,
`narrative.py`, `api/app.py`, `scripts/refresh_state.py`, and all four test files. Skimmed
`docs/ARCHITECTURE_PLAN.md` and `docs/REBUILD_NOTES.md` for the stated contract.

Measured read-only against `data/interim/*.pkl` and `artifacts/20260908T202607Z_c08071d/`: full
training feature distributions and clip-binding rates; actual imputation rates per feature; the
true calendar back-to-back rate versus the coded one; an extended train/serve parity sweep over
8,494 team-games and six aggregates; the rounding error introduced by the stored roster; the served
`std_net` versus the correct as-of-now value for all 30 teams; a true walk-forward holdout
re-measurement of the cost of the serving rest placeholder (my protocol reproduces the documented
0.6176 / 0.6609 exactly, which is why I trust the delta); and live `/api/predict` behaviour under
the `overrides` field.

Deliberately not covered: model choice, calibration method, the Platt fit, the explanation maths
and its reconciliation identity, front-end code beyond confirming that
`Front-End/src/components/KeyFactorsPanel.js:59` renders the API's `sentence` verbatim, API error
taxonomy, performance, and `data/raw` ingestion correctness beyond the minutes decode. I ran no
training and wrote nothing outside this file.

## Strengths

### Every shift, expanding and rolling window is strictly prior, and I checked them individually
- Where: `rotation.py:62-71`, `team_form.py:32-38`, `player_index.py:77-82`, `elo.py:68-85`
- What and why: `rotation.py:70-71` applies `.shift(1)` before `.rolling(window).mean()`;
  `rotation.py:62-63` applies `.shift(1).ffill()` so a player's rating at team game `i` is his
  post-game rating from his most recent appearance strictly before `i`;
  `team_form.py:33` shifts before `.expanding()`; `player_index.py:79-81` subtracts the current
  game out of each cumulative sum rather than relying on a shift that a re-sort could break; and
  `elo.py:76` writes the rating into the output array before `elo.py:84-85` applies the result.
  The co-appearance matrix is the subtle one and it is right: `rotation.py:109-112` emits the row,
  then `rotation.py:114-117` accumulates the current game. I could not construct an input where any
  of these sees the future.
- Fix: none needed. Keep the `shift(1)` before every window as a review rule.

### The rotation rollup parity claim is true, and far stronger than the shipped test proves
- Where: `state_store.py:21-45` versus `rotation.py:34-119`
- What and why: I recomputed every team-game in seasons 2022 to 2025 (8,494 comparisons) through
  `_latest_roster` plus `RosterState.aggregates` and compared against `rotation.pkl` on all six
  aggregates, not the four `tests/test_train_serve_parity.py:54-59` checks. Zero mismatches above
  1e-6; worst absolute difference 8.9e-15 (`talent`), 2.7e-15 (`pm_weighted`), 4.4e-16
  (`avail_share`), 0 (`n_rot`), 9.7e-17 (`hhi`), 3.3e-16 (`top5_share`). The equivalence is also
  structural, not accidental: the serving `continue` at `state_store.py:37` drops exactly the
  players the training `in_rot` mask at `rotation.py:73-74` zeroes, and a player kept by the serving
  threshold necessarily has a row inside the window, so both paths pick the same last appearance for
  `gs36`.
- Fix: none. Promote this sweep into the test suite so the invariant stays proven.

### The team calendar pivot is the correct answer to the availability problem
- Where: `rotation.py:5-9` and `rotation.py:46-54`
- What and why: pivoting player-games onto the team's own `gameId` sequence and filling absences
  with zero, rather than rolling over a player's own appearances, is the difference between a real
  availability signal and a fictional one. `state_store.py:34-35` does the same thing with
  `.reindex(recent).fillna(0.0)`. This is the single most important design choice in the feature
  layer and it is correct in both paths.

### The declared null policy replaces scattered literals, and the REQUIRED path really does fail loudly
- Where: `spec.py:18-32`, `assemble.py:39-44`
- What and why: `null_policy` and `prior` live on the `Feature` record instead of as an
  `else: value = 0` in the serving path, and I verified that a NaN on a REQUIRED feature raises
  `FeatureUnavailable` rather than inventing a value. `matrix_from_frame` at `assemble.py:132-137`
  drops the row instead of imputing it. The intent here is right; the problems below are all in
  which features got which policy.

### Readers are a genuine chokepoint with real post-load assertions
- Where: `nba/ingest/readers.py:83-103`
- What and why: uniqueness is asserted after the delta overlay is applied, not before, so a delta
  cannot smuggle in duplicate `(personId, gameId)` rows. That matters for my lens because
  `state_store.py:34` uses `.set_index("gameId").reindex(recent)`, which raises on duplicate labels,
  while `rotation.py:53` silently keeps the last duplicate. The reader guarantee is what keeps those
  two from diverging.

### The minutes decode is safe across the era boundary, exactly as documented
- Where: `nba/ids.py:62-75`
- What and why: the docstring claims the MM.SS decode is the identity on integers so it can be
  applied unconditionally. I verified it: all 639,323 pre-2021 player appearances decode to whole
  minutes (zero fractional parts), while 29.5% of post-2021 appearances carry a fraction. The claim
  holds and the unconditional application is safe.

## Urgent (fix now)

### Rest and back-to-back are hardcoded placeholders on every request, costing 2.65% of picks
- Where: `state_store.py:88-91`, `api/app.py:189-199`
- What and why: `build_serving_state` writes `"rest_c": 2.0, "b2b": 0` for every team, and the
  comment at `state_store.py:88-89` says "The API overrides this if given one". The API never does:
  `api/app.py:196-197` calls `state_from_dict(..., as_of=gd, forced_out=...)` and never passes
  `rest_c=` or `b2b=`, even though `state_from_dict` accepts both (`state_store.py:108`). I confirmed
  all 30 teams in the current bundle carry `rest_c = 2.0` and `b2b = 0`, so `D_rest` and `D_b2b` are
  identically zero on every prediction, two of nine features dead at serve time while they carried
  real signal in training (training `D_rest` has sd 1.074 and is non-zero in 86% of rows; `D_b2b` is
  non-zero in 19%).

  The cost, measured by true walk-forward (train on 2000 to s-2, Platt on s-1, score s) over the
  4,913-game 2021 to 2024 holdout, scoring the same fitted model twice and changing only those two
  columns:

  | | log loss | accuracy | Brier |
  |---|---|---|---|
  | real schedule | 0.6176 | 0.6609 | 0.2145 |
  | as the API serves it | 0.6206 | 0.6540 | 0.2159 |

  That is +0.0030 log loss and -0.69 accuracy points. The model's entire edge over raw Elo on this
  holdout is 0.0307 log loss, so the placeholder gives back 9.8% of it, and it pushes the served
  configuration to 0.0056 past the pre-registered 0.615 gate, more than double the 0.0026 miss
  recorded in `docs/REBUILD_NOTES.md`. Per game the probability moves by 1.10 pp on average, 4.78 pp
  at p95, 12.07 pp at worst, exceeds 1 pp on 34.4% of games, and **flips the predicted winner on 130
  of 4,913 games (2.65%)**. On a live matchup (MIA vs SAS, deriving rest from the bundle's own
  `last_game_date` values and a 2025-12-08 tipoff) the prediction moves from 0.5476 to 0.5282, a
  1.94 pp swing.

  Separately, because the contribution formula is `coef * (x - mean) / sd` and the training means
  are `D_rest` +0.2314 and `D_b2b` -0.0756, serving `x = 0` applies a fixed -0.036096 log-odds to the
  home team on every request (-0.90 pp at p = 0.5). I verified the `rest_schedule` group log-odds is
  exactly -0.0361 and `favors: "away"` for BOS/DEN, LAL/GSW, MIA/SAS and OKC/WAS alike.
- Fix: in `api/app.py`, before building the states, compute per side
  `rest_days = (gameDate.normalize() - Timestamp(team["last_game_date"]).normalize()).days`,
  `rest_c = clip(rest_days, 0, 6)`, `b2b = int(rest_days <= 1)`, and pass them as
  `state_from_dict(..., rest_c=..., b2b=...)`. When `gameDate` is absent, do not substitute 2.0:
  either require it for the rest group or mark the group unavailable (see the next finding). Delete
  the `2.0` / `0` defaults from `state_store.py:90-91` so the placeholder cannot be reached silently.

### The UI states the rest placeholder as fact about both named teams
- Where: `narrative.py:38-50`, `api/app.py:155-156` and `api/app.py:260-265`,
  `Front-End/src/components/KeyFactorsPanel.js:59`
- What and why: every prediction renders, verbatim and with no qualifier, "Neither team is on a
  back-to-back. Days of rest: Boston Celtics 2, Denver Nuggets 2." The same placeholder is echoed as
  `matchup.home.rest_days: 2.0`, `matchup.home.is_back_to_back: false`, and in the group evidence as
  `{"home_rest": 2.0, "away_rest": 2.0, "home_b2b": false, "away_b2b": false}`. These are specific
  factual claims about two named teams on a stated game date, and no code measured them. The
  `limitations` array at `api/app.py:296-305` says the model sees "no rest decisions", which a reader
  will take to mean the model cannot anticipate a coach resting a star, not that the rest numbers on
  screen are invented. `contributions.py:81` deliberately refuses to "render an empty bar" for a
  group the model has no input for, which is exactly the principle being broken here: the bar is
  rendered, at a constant value, from inputs nobody measured.
- Fix: once rest is derived (above), these become true and the finding closes. Until then, omit the
  `rest_schedule` group entirely rather than rendering it at a constant, return `rest_days: null` and
  `is_back_to_back: null` in `matchup`, and make the `narrative.py` branch return "" when either
  side's `rest_c` is not measured. Add a test that the string "Days of rest" never appears in a
  response whose rest inputs are placeholders.

### Marking out a team's last rotation player inverts the prediction from 99.3% to 53.9%
- Where: `state.py:161-163`, `spec.py:43-52`, `assemble.py:42-43`
- What and why: when every slot is forced out, `sw <= 0` and `RosterState.aggregates` returns NaN
  for `talent`, `pm_weighted`, `avail_share` and `hhi`. Those four features are `IMPUTE_PRIOR` with
  `prior = 0.0`, and for a home-minus-away differential 0.0 is not a neutral default, it is the
  positive assertion "these two rosters are identical". Reproduced through the public endpoint on
  BOS vs DEN, marking out Denver's rotation one player at a time, best first:

  | marked out | p(home) | DEN talent | DEN avail | DEN n_rot |
  |---|---|---|---|---|
  | 0 | 0.4832 | 13.93 | 0.985 | 8 |
  | 7 | 0.9752 | 8.20 | 0.144 | 1 |
  | 8 | 0.9646 | 9.95 | 0.034 | 0 |
  | 9 | 0.9799 | 9.05 | 0.012 | 0 |
  | 11 | 0.9931 | 8.05 | 0.001 | 0 |
  | 12 | **0.5388** | nan | nan | 0 |

  The sequence is non-monotone at 7 to 8 and 9 to 10, and at 12 it inverts completely: removing
  Denver's twelfth and last player makes the model forget Denver was shorthanded at all. This
  contradicts `assemble.py:21` ("Fail loudly; never invent a value") and `spec.py:9-11`: the system
  invents parity. `tests/test_train_serve_parity.py:132-144` only checks that marking out one player
  moves the probability the right way, so it passes.
- Fix: in `state.py:161-163` return `float("nan")` for `n_rot` too, and in `spec.py` either change
  the four player-layer features to `REQUIRED` (so an empty roster raises `FeatureUnavailable` and
  `api/app.py:200-201` returns 422 with a message naming the override) or add a per-side
  `roster_known` precondition checked in `build_matchup_vector` before the feature loop. Add a test
  asserting `p(home)` is monotone non-decreasing as away players are marked out, best first.

### `n_rot` launders missing data into a confident extreme value
- Where: `rotation.py:110`, `state.py:162`
- What and why: when a team has no usable rotation weight, `rotation.py:109-111` returns NaN for
  `talent`, `pm_weighted`, `avail_share`, `hhi` and `top5_share` but computes `n_rot` as
  `int((wi >= rot_w).sum())`, which is a hard `0`, outside the `if sw > 0` guard.
  `state.py:162` hardcodes the same `0` at serve time. So "unknown" is correctly neutralised on four
  features and converted into the confident statement "this team has zero rotation players" on the
  fifth. Measured on the 30,371 regular-season training rows from 2000 onward: 102 rows have `talent`
  NaN on exactly one side; on all 102 that side's `n_rot` is exactly `0.0` while the opponent averages
  8.95, and `|D_n_rot| >= 5` on **100%** of them (mean -4.03, range -12 to +11) while `D_talent` is
  exactly 0.0 on all of them. The same value reaches the user: the empty-roster response above
  reports `rotation.away.n_rotation: 0.0` and `narrative.py:59-63` prints "Denver Nuggets projects 0
  (nan)".
- Fix: move the `n_rot` computation inside the `sw > 0` branch at `rotation.py:89-95` and return
  `float("nan")` otherwise; same in `state.py:161-163`. Then add the gate described in the
  improvements section so a NaN on one sibling feature cannot coexist with a real number on another.

### The response can contain bare `NaN`, which a browser cannot parse
- Where: `api/app.py:289-294` and `api/app.py:226`
- What and why: `round(float("nan"), 3)` is NaN, and Flask's `jsonify` serialises it as the bare
  token `NaN`, which is not valid JSON per RFC 8259. I reproduced it: the empty-roster request
  returns HTTP 200 with `{"availability_share":NaN,"minutes_hhi":NaN,...}` in `rotation.away`, plus
  `{"away":NaN}` in two `evidence` blocks. Python's `json.loads` accepts the non-standard token so
  the test client sees nothing wrong, but `JSON.parse` rejects it. The front end reads this through
  axios, whose default response transform is `JSON.parse`, so I expect the whole response to fail in
  the browser rather than degrade (I am inferring the client-side failure from axios's default
  transform, not from running the front end). The user would see a generic error, not a prediction
  with missing panels. The narrative also leaks the literal string: "versus nan% for Denver Nuggets"
  (`narrative.py:55-57`, which formats `avail_share` directly instead of going through the NaN-safe
  `_fmt` at `narrative.py:9-10`).
- Fix: once the empty-roster case raises 422 the common path is closed, but harden anyway: add a
  `_num(x)` helper that returns `None` for NaN and use it everywhere a float reaches `jsonify`
  (`api/app.py:144-160`, `218-223`, `237-244`, `288-295`); route every `narrative.py` numeric
  interpolation through `_fmt`; and set `app.json.allow_nan = False` so a future NaN raises in the
  API instead of shipping invalid JSON.

## Should fix

### The as-of guard cannot fire in either production path
- Where: `assemble.py:26-31`, `assemble.py:120-125`, `api/app.py:192-197`, `leakcheck.py:38-42`
- What and why: `build_matchup_vector` raises only when `side.as_of > ctx.game_date`. Both callers
  make that impossible. `context_from_row` at `assemble.py:120-125` passes the same `dt` as both the
  game date and each side's `as_of`. `api/app.py:196-198` rebuilds both states with `as_of=gd` and
  then uses `gd` as the game date. So `as_of == game_date` always and the comparison is vacuous. The
  guard is correct code that production can never trip, and
  `tests/test_assemble.py:70-75` passes because it hand-constructs a state the pipeline never
  produces, which makes the inertness invisible. `docs/ARCHITECTURE_PLAN.md:247` asked for something
  different and stronger: materialise the max source-game date behind every feature and assert it is
  strictly less than the row's own tipoff. The helper written for that, `leakcheck.as_of_violations`,
  is called from nowhere in the repo. The project's headline as-of discipline therefore has no live
  enforcement at all. It also means unbounded staleness passes silently: I asked for BOS vs DEN on
  2026-11-18 against a bundle whose state is 2025-12-07 and got the same answer as with no date,
  with `matchup.game_date` echoed as `2026-11-18 00:00:00`, which makes it look as though the model
  priced that date.
- Fix: carry a real `source_max_dt` on `TeamState`, set from the actual latest contributing game
  (the team's last game for Elo and form, the last game in the rotation window for the roster), and
  assert `source_max_dt < ctx.game_date` strictly. Add a staleness bound: if
  `game_date - source_max_dt` exceeds a configured threshold, return the
  `StaleState` 503 that `docs/ARCHITECTURE_PLAN.md:283` already defines, and populate the
  `staleness_days` block `docs/ARCHITECTURE_PLAN.md:335` specifies.

### The served `std_net` throws away each team's most recent game
- Where: `state_store.py:93-94`, `team_form.py:32-34`
- What and why: `build_serving_state` reads the form row for the team's *last played* game, and
  `team_form.py:33` defines that row as `shift(1).expanding().mean()`, that is the mean excluding
  that game. I verified for all 30 teams that the served `std_net` equals the mean of all games
  except the last (exact match), while the correct value for the next game includes it. The gap
  averages 0.670 net-rating points and reaches 1.488, which is 18.2% of the cross-team standard
  deviation (8.19). Meanwhile Elo is fully current (`state_store.py:58-59` reads the final ratings
  after all games) and the rotation aggregates are current (`_latest_roster` uses the last 5 games
  including the last one). So the serving state has three different as-of points across three feature
  families, which is train/serve skew by definition: in training, the form value at game `i` includes
  everything through `i-1`, but at serve the equivalent excludes the most recent game.
  `continuity_norm` at `state_store.py:95` has the same one-game lag (harmless today only because
  `D_continuity` is not in the shipped spec, which I confirmed from `metadata.json`).
- Fix: compute the next-game form row directly in `build_serving_state` rather than reading the last
  played game's row: for each team take the mean of `net_rtg` over all games played in the latest
  season (and the trailing-10 `point_diff` mean for `r10_pd`). Assert in a test that the served
  `std_net` equals `spine[season==latest & teamId==t].net_rtg.mean()`.

### The parity test does not test the parity that ships
- Where: `tests/test_train_serve_parity.py:23-62`, `state_store.py:99-103`, `assemble.py:5-6`
- What and why: `assemble.py:5-6` claims the test "asserts both paths produce byte-identical
  vectors". It does not. It compares 4 to 16 team-games from a single season on 4 of 6 aggregates,
  requires only `checked >= 4`, uses `pytest.approx(abs=1e-6)` rather than
  `assert_array_equal`, never builds a full feature vector, and crucially calls `_latest_roster`
  directly instead of going through the artifact. That last point hides a real divergence:
  `state_store.py:100-101` rounds the stored roster to `exp_min` 2dp, `part` 3dp, `gs36` 3dp,
  `pm36` 3dp, and `state_from_dict` at `state_store.py:116-123` rebuilds the slots from those
  rounded values and recomputes the aggregates. I measured it across all 30 teams: **zero** reproduce
  the exact rollup, max `talent` error 2.90e-4, mean 1.10e-4, max `avail_share` error 3.1e-5. The
  bundle also stores the unrounded `talent` (`state_store.py:96`) which `state_from_dict` then
  ignores whenever slots exist. The prediction impact is negligible (order 1e-5 in probability), but
  the claim is false and the test is structured so it can never discover that.
  `docs/ARCHITECTURE_PLAN.md:270` specified 200 games, full vectors, through `state_store`, with
  `assert_array_equal`.
- Fix: stop rounding in `state_store.py:100-101` (these are 30 teams times ~15 players, the file size
  does not matter), and rewrite the test as specified: sample 200 historical games across several
  seasons, build each vector through `matrix_from_frame` and again by serialising the state to the
  bundle format and back through `state_from_dict` plus `build_matchup_vector`, then
  `np.testing.assert_array_equal`.

### The declared `lo`/`hi` ranges do not bound anything, and live matchups escape the training range
- Where: `spec.py:41-58`, `assemble.py:45-46`
- What and why: the clip bounds are set far wider than the measured training distributions, so they
  never bind and never flag. Measured on 30,371 regular-season rows from 2000 onward against the
  declared bounds: `D_pm` observed [-9.265, +9.611] against a declared +/-20; `D_avail` observed
  [-0.300, +0.317] against a declared +/-1; `D_hhi` observed [-0.065, +0.058] against a declared
  +/-1; `D_talent` observed [-5.938, +5.573] against a declared +/-15. Binding rates are 0.00000
  for every feature except `D_b2b` (a genuine +/-1) and two rows of `D_std_net`. The consequence is
  that nothing stops extrapolation. A normal matchup served today, OKC vs WAS with no overrides, has
  `D_pm = 10.158`, outside the entire 2000 to 2024 training range, and returns `p = 0.9725` with no
  flag; `D_elo` 549 and `D_std_net` 35.8 sit at the training extremes. With 11 Denver players marked
  out, `D_avail = 0.911` (17.3 standard deviations from the training mean, 2.9x the observed maximum)
  and `D_hhi = -0.898` (66.5 standard deviations, 14x the observed minimum). Because the model is
  linear in standardised inputs, `D_hhi` alone then contributes +2.72 log-odds and `D_avail` +1.22,
  so the feature with nearly the smallest coefficient in the model (-0.0377) becomes the dominant
  term in the explanation, and the Platt calibrator, fit on data where `|D_avail| <= 0.32`, is
  extrapolating too. That is the mechanism behind the 0.9931 in the Urgent finding above.
- Fix: at build time, compute each feature's observed training min/max and p0.1/p99.9, write them
  into `feature_spec.json`, and load them at serve time. Clip to the observed range rather than the
  nominal one, count every clip, and return an `extrapolation: {feature, value, training_range}`
  block plus force `confidence_tier` to `coin_flip` or a new `out_of_distribution` tier when any
  feature lands outside it. This is also the honest fix for the 0.97 probabilities.

### `b2b` misses 29.4% of real back-to-backs because rest is measured in fractional days
- Where: `rest.py:80`, `rest.py:82-83`
- What and why: `rest_days` is `grp["dt"].diff().dt.total_seconds() / 86400.0`, a fractional
  difference between tipoff timestamps, and tipoff times vary (the modal hours are 20:00, 19:00,
  22:00, 21:00). `docs/ARCHITECTURE_PLAN.md:197` specifies `dt.diff().days`, integer calendar days.
  Because of the deviation, a team playing 19:00 Monday then 22:00 Tuesday gets
  `rest_days = 1.125`, so `b2b = (rest_days <= 1)` is False for a genuine back-to-back. Measured
  over 92,696 regular-season team-games: the true calendar back-to-back rate is 0.23366, the coded
  rate is 0.16501, and **6,363 true back-to-backs (29.38% of them) are coded 0**, with
  `rest_days` between 1.0104 and 1.7292. There are zero false positives, so the error is entirely
  one-directional and systematically selects the later-tipoff games. `rest_c` inherits the same
  noise: 52.3% of values carry a fractional part and there are 227 distinct values where there
  should be at most 8. The measurement error attenuates the fitted `D_b2b` coefficient toward zero,
  so the documented -0.0026 log loss for the rest family is a floor, not the effect.
- Fix: `df["rest_days"] = grp["dt"].transform(lambda s: s.dt.normalize()).diff().dt.days` (or
  normalise `dt` to midnight before the diff, keeping the original `dt` for sorting). Assert in
  `tests/` that `rest_c` takes at most 8 distinct values and that the coded `b2b` rate matches the
  calendar rate. Then refit: the `D_b2b` coefficient should grow in magnitude.

### Nothing validates the artifact against the spec that produced it
- Where: `bundle.py:35-45`, `run_training.py:102`, `run_training.py:122`
- What and why: `run_training.py:122` computes `spec_hash` as a sha256 of the feature *names* only,
  and `bundle.py` never reads it; the boot check at `bundle.py:43` compares the same names a second
  time. `feature_spec.json` is written (`run_training.py:102`) with exactly the content that matters,
  `null_policy`, `prior`, `lo`, `hi`, and is read by nothing. Worse, the serving aggregates read
  config at request time: `state_store.py:123` passes `config.ROTATION_MIN_WEIGHT` into
  `aggregates`, and `_latest_roster` defaults to `config.ROLL_WINDOW` and `config.MIN_EXP_MINUTES`.
  Change `ROTATION_MIN_WEIGHT` from 10.0 to 12.0, or `LEAGUE_GS36`, or a feature's `prior` or clip
  bound, and the bundle still boots and serves vectors built by a different spec than the model was
  trained on, with the names check passing. `docs/ARCHITECTURE_PLAN.md:283` specified "refuse to boot
  unless ... the spec hash matches metadata.json" and that is not what is implemented.
- Fix: compute `spec_hash` over `json.dumps(spec.to_json(), sort_keys=True)` plus the values of the
  config constants the feature and serving code reads (`ROLL_WINDOW`, `MIN_EXP_MINUTES`,
  `ROTATION_MIN_WEIGHT`, `SHRINK_MINUTES`, `LEAGUE_GS36`), record that list in `metadata.json`, and
  have `bundle.py` recompute and compare it, raising `BundleError` on mismatch. Also persist
  `rot_min_weight` into the serving state so `state_from_dict` uses the build-time value rather than
  whatever `config` says today.

### A broken feature function is silently converted into the declared prior
- Where: `assemble.py:37-43`
- What and why: `except (TypeError, ValueError, AttributeError): v = float("nan")` swallows the
  exception, and for an `IMPUTE_PRIOR` feature the NaN then becomes the prior. Six of the nine
  shipped features are `IMPUTE_PRIOR`. I demonstrated it: a one-letter typo in a feature's accessor
  (`h.tallent` instead of `h.talent`) returns `0.0` instead of the correct `5.0`, with no exception
  and no warning. A total failure would be caught by `tests/test_no_leakage.py:79` (the column would
  be constant), but a partial failure, an accessor that raises on some rows only or a cast that
  fails on a subset, is imputed silently and nothing counts it. And the imputation rate is never
  measured or gated anywhere: `docs/ARCHITECTURE_PLAN.md:247` asked for a build failure if any
  column is more than 50% imputed, and the line that looks like that gate,
  `tests/test_no_leakage.py:80` (`np.isnan(col).mean() < 0.5`), measures a quantity that is
  structurally zero, because `assemble.py:42-43` replaces every NaN with the prior before the matrix
  exists. I confirmed the post-build NaN share is exactly 0.0000 for all nine features while the
  real imputation rates are 1.45% (`D_talent`, `D_pm`, `D_avail`, `D_hhi`) and 4.09% (`D_std_net`).
  A data refresh that degraded the player join would raise those to 60% and nothing would notice.
- Fix: narrow the `except` to the data conditions you actually expect (or drop it and let feature
  functions return NaN explicitly), and have `build_matchup_vector` return an imputation mask
  alongside the vector. In `run_training.py`, fail the build if any feature's imputed share exceeds a
  declared threshold, and print the per-group `{n_cols, n_constant, n_null, imputed_fraction}` table
  `docs/ARCHITECTURE_PLAN.md:247` specified. At serve time, return the per-feature imputed flags in
  the response so the explanation can mark an imputed group as "no data" rather than "no edge".

## Nice to fix

### The serving state cannot be refreshed without refitting the model
- Where: `scripts/refresh_state.py:86-101`, `run_training.py:104-107`
- What and why: `--rebuild` recomputes the six feature artifacts but `build_serving_state` is called
  only from `run_training.main()`, so the only way to get new games into what the API serves is a
  full retrain and a new `build_id`. For a project whose stated next step is a live refresh, that
  couples data freshness to model refitting, and the model does not need refitting daily.
- Fix: add `--refresh-state`, which reads `artifacts/CURRENT`, mints a new `build_id`, copies
  `model.pkl`, `calibrator.pkl`, `feature_spec.json` and `metrics.json` across unchanged, writes a
  fresh `team_state.pkl` and a `metadata.json` with the new `state_as_of` plus a
  `model_build_id` pointing at the bundle the weights came from, then flips `CURRENT`. Never
  overwrite `team_state.pkl` inside an existing bundle: that would change answers under a fixed
  `build_id`.

### A new season resets every team's projected rotation to empty, with no signal
- Where: `state_store.py:61-75`
- What and why: `latest_season = spine.season_start.max()` and `pg_team` is filtered to that season,
  so on opening night `cal_games` is empty, `_latest_roster` returns `RosterState(())`, and all four
  player-layer features are imputed to 0.0 while `n_rot` is the laundered 0. Training has the same
  season-scoped grouping so there is no skew, but the product would serve Elo-only predictions
  presented identically to full ones. Today's snapshot has 21 to 25 games per team so it is not
  live, but it becomes live the moment a refresh crosses a season boundary.
- Fix: carry the previous season's last-5-game roster forward until a team has at least
  `ROLL_WINDOW` games in the new season (and do the same in `rotation.py:135`, so the two paths stay
  identical), or surface a `roster_games_available` count in the response and degrade the confidence
  tier below it.

### Participation is measured on a slightly different definition before and after 2021
- Where: `player_index.py:68-69`, `nba/ids.py:62-75`
- What and why: `played = (minutes > 0)` feeds `part`, which feeds `avail_share`. Pre-2021 minutes
  are integer, so no appearance can fall between 0 and 1 (I measured zero such rows across 639,323
  appearances), and a sub-minute cameo was recorded as either 0 (a DNP, since `fillna(0.0)` makes
  `played` 0) or 1. Post-2021 minutes resolve to the second, and 335 appearances (0.28%) have
  `0 < minutes < 1`, 144 of them below 0.5. Those count as full appearances for participation now
  and would not have pre-2021. The magnitude is small, but the holdout is drawn entirely from the
  post-2021 era while most of the training window is pre-2021.
- Fix: define `played` on a minimum threshold rather than `> 0`, for example `minutes >= 1.0`, and
  note the chosen threshold in `config.py` next to `MMSS_FIRST_SEASON`.

### Dead imports and a dead helper in the feature layer
- Where: `assemble.py:15-16`, `leakcheck.py:38-42`
- What and why: `assemble.py:15-16` imports `config`, `paths` and `ALLOW_NAN`, none of which the
  module uses, which is mildly at odds with `tests/test_assemble.py:93-98` asserting the builder is
  pure (the import of `paths` is exactly the kind of thing that test is trying to prevent, just one
  scope up). `ALLOW_NAN` is declared in `spec.py:19` and used by no feature, so the third branch of
  the null policy is untested and would push a NaN into `LogisticRegression.predict_proba`, which
  raises. `as_of_violations` is called from nowhere.
- Fix: drop the unused imports; either give `ALLOW_NAN` a user and a test or delete it; and either
  wire `as_of_violations` into the training run and the leakage test or delete it.

## Improvements to existing systems

### Promote the exhaustive parity sweep into the test suite
- Where: `tests/test_train_serve_parity.py:23-62`
- What and why: the sweep I ran (every team-season from 2022, every game index, all six aggregates,
  8,494 comparisons, exact to 1e-14) takes a few seconds and proves the single most important
  invariant in the system. The shipped test proves a thousandth of that and would not notice a
  divergence confined to `pm_weighted`, `top5_share`, or any season before the last.
- Fix: replace the `for i in (8, len(cal) - 1)` loop at `tests/test_train_serve_parity.py:43` with a
  sweep over all indices for every team-season in a configurable season range, compare all six
  aggregates, and assert zero mismatches at 1e-9 rather than `checked >= 4`.

### Make the leakage gates part of the build, not just the tests
- Where: `run_training.py:29-108`, `leakcheck.py`
- What and why: `constancy_by_group` and the constant-column check exist only in
  `tests/test_no_leakage.py`, so a training run can mint and promote a bundle without them ever
  executing. The gates that do run in `run_training.py:62-69` are performance gates, and only
  `beats_elo` actually blocks promotion: a log loss or accuracy failure prints FAIL and ships anyway.
- Fix: in `run_training.main`, before writing artifacts, run the two-pass constancy detector, the
  constant-column check, the imputed-fraction check and `as_of_violations`, print the per-group
  table, and raise `SystemExit` on any violation. Make `ok_ll` and `ok_acc` block promotion or state
  explicitly in the log that they are advisory.

### Give the explanation a way to say "no data" instead of "no edge"
- Where: `contributions.py:71-85`, `narrative.py:18-71`
- What and why: `contributions.py:79-81` already refuses to render a group the model has no input
  for, but it cannot distinguish a group whose features were imputed to the prior (contribution near
  zero because the data is missing) from a group whose features are genuinely level (contribution
  near zero because the teams match). Those read identically in the UI and they mean opposite things.
  This is the same confusion that produces the 53.9% in the Urgent finding, surfaced in the
  explanation.
- Fix: thread the per-feature imputation mask from `build_matchup_vector` into `grouped()`, add
  `"status": "measured" | "imputed" | "placeholder"` to each group, and have `narrative.py` emit a
  different sentence for an imputed group.

### Derive the rotation window parameters once, per build, and store them
- Where: `config.py:34-36`, `state_store.py:48-49`, `state_store.py:123`
- What and why: `ROLL_WINDOW`, `MIN_EXP_MINUTES` and `ROTATION_MIN_WEIGHT` are read as defaults at
  call time in both paths. That is what makes them a silent skew channel (see the spec-hash finding).
  They are also marked UNSWEPT in `config.py:31`, which means they will change.
- Fix: store the three values in the serving state at build time and have `_latest_roster` and
  `state_from_dict` read them from the bundle, not from `config`. Then a config change produces a new
  bundle rather than a quietly different serving path.

## New things to add

### A serve-path replay harness
- What and why: every Urgent finding here was found by replaying historical games through the
  *serving* code path rather than the training one. There is no harness for that, which is why they
  survived. The training replay (`matrix_from_frame`) and the serving path (`state_from_dict` plus
  `build_matchup_vector`) are only ever compared on the rotation aggregates.
- Fix: add `nba/train/serve_replay.py` that, for a sample of historical games, reconstructs the
  bundle-format team state as of the day before tipoff, runs it through `state_from_dict` and
  `build_matchup_vector`, and scores the result against the real label. Report the log loss gap
  against the training replay. That single number would have shown the rest placeholder (+0.0030)
  immediately, and it is the right regression metric for every change in this report.

### A feature drift and coverage report per build
- What and why: the pipeline measures feature quality once, at review time, by hand. There is no
  artifact recording each feature's observed range, imputation rate, null rate and distribution, so
  there is nothing to compare the next build against.
- Fix: write `artifacts/<build_id>/feature_report.json` with per-feature min, max, mean, sd,
  selected percentiles, imputed share, clip-binding share, and the same statistics restricted to the
  latest season. Fail the build when any statistic moves more than a declared tolerance from the
  previous bundle's report. This also supplies the empirical ranges the extrapolation guard needs.

### A monotonicity test suite for the override surface
- What and why: the `overrides` field is the product's interactive centrepiece and its only invariant
  test is that marking out one player moves the probability the right way
  (`tests/test_train_serve_parity.py:132-144`). The behaviour is actually non-monotone and inverts at
  the limit.
- Fix: add a test that, for several matchups, marks out away players cumulatively best-first and
  asserts `p(home)` is monotone non-decreasing at every step, and that marking out every player
  returns 422 rather than a probability. Add the mirror test for the home side.

## Notes for the next review

- The offline point-in-time work needs no re-audit. I traced it line by line and it is correct. If
  you want to re-verify cheaply, the three load-bearing lines are `rotation.py:62` and
  `rotation.py:70-71`, `team_form.py:33`, and `rotation.py:114-117` (the co-appearance update must
  stay after `rows.append`).
- The exact-parity sweep result (8,494 team-games, worst difference 8.9e-15, all six aggregates,
  seasons 2022 to 2025) is the baseline. If a future review cannot reproduce it, something in
  `rotation.py` or `state_store.py` diverged.
- Check the rest fix first and check it end to end, not just in the state builder. The failure mode
  was not a missing computation, it was a comment at `state_store.py:88-89` asserting that a caller
  would override a placeholder, and a caller that never did. Verify `matchup.*.rest_days` differs
  across two matchups with different `gameDate` values before believing it.
- Re-measure the walk-forward serving delta after the rest fix. My protocol (train 2000 to s-2,
  Platt on s-1, score s, for s in 2021 to 2024) reproduces the documented 0.6176 / 0.6609 exactly, so
  it is a reliable yardstick. The number to beat is +0.0030 log loss and 130 flipped picks, both of
  which should go to zero.
- Do not accept a 0.97 probability from this model until the extrapolation guard exists. OKC vs WAS
  returns 0.9725 today with `D_pm` outside the whole training range and no override applied. That is
  not a strong pick, it is an unmeasured one.
- I did not look at whether playoff training would fix the inert `is_playoff` feature
  (`spec.py:61-69`), at the Elo hyperparameters, or at the shrinkage constants. Those are the
  documented UNSWEPT items and they belong to the modelling lens.

## Independent verification

Verified by an independent skeptic on 2026-11-17 against commit 4be4a16. Method: read every cited
line, ran the shipped bundle `artifacts/20260908T202607Z_c08071d` through the Flask test client,
loaded `artifacts/.../team_state.pkl` and `data/interim/rotation.pkl` directly, and rebuilt the
training frame with `build_training_frame()` / `matrix_from_frame()` (read only, no training, no
writes). The test suite passes as shipped: 31 passed in 5.68s.

### Claim 1: rest and back-to-back are hardcoded placeholders on every request

Verdict: Partly. Corrected severity: should-fix.

The mechanism is exactly as described and I could not break it. `state_store.py:90-91` writes
`"rest_c": 2.0, "b2b": 0` for every team, and `state_store.py:108` does accept `rest_c=` and `b2b=`,
but a repo-wide grep for `state_from_dict` and `rest_c=` returns only `app.py:190`, `app.py:191`,
`app.py:196`, `app.py:197` (all passing `as_of` and `forced_out` only), `assemble.py:108` (the
training path), and the test file. Nothing anywhere passes those two parameters, so the comment at
`state_store.py:88-89` claiming the API overrides the placeholder is false. I confirmed all 30 teams
in the shipped bundle carry `(rest_c, b2b) == (2.0, 0)`, so `D_rest` and `D_b2b` are identically
zero on every served request, and the `rest_schedule` group came back at exactly `-0.0361` favoring
away on BOS vs DEN, matching the figure in the claim.

I also reproduced the magnitude independently and it is not overstated. Scoring the shipped model on
the 4,913 regular-season games of seasons 2021 to 2024 and changing only the `D_rest` and `D_b2b`
columns to zero: log loss 0.6161 to 0.6202 (+0.0041), accuracy 0.6644 to 0.6581, Brier 0.2137 to
0.2156, mean absolute probability move 1.76 pp, p95 7.79 pp, max 15.59 pp, above 1 pp on 44.0% of
games, 187 flipped picks. My run is partly in-sample where the reviewer's was true walk-forward, so
my numbers should read as an upper bound, but they confirm the direction and the order of magnitude.
`D_rest` is non-zero on 82.7% of those rows (the claim says 86% over the longer window).

What drops this below urgent is the counterfactual framing. The flip and log-loss figures measure a
world in which the true rest gap is known and discarded. In production it is not known: the snapshot
ends 2025-12-07, there is no forward schedule in the bundle, and `usePrediction.js:46-50` never sends
`gameDate` at all, so the only live, unconditional harm is the constant `-0.0361` log-odds (about
-0.9 pp) tilt against the home team relative to the training mean `D_rest = +0.23137`
(`metadata.json` `scaler_mean`), plus two of nine features contributing nothing. That is a real
systematic bias and two dead features, which is a should-fix, not wrong answers reaching the user.
The proposed fix also needs rework before anyone hands it to an engineer: with no `gameDate`,
`app.py:192-193` sets `gd = max(as_of)` = 2025-12-07 15:00, so deriving rest from `last_game_date`
would hand 14 teams rest 0 and `b2b = 1`, which is worse than 2.0; and because `D_rest` and `D_b2b`
are `REQUIRED` at `spec.py:53-56`, "mark the group unavailable" means a 422 on every request the
current front end makes. The front end has to start sending `gameDate` first.

### Claim 2: the UI states the rest placeholder as fact about both named teams

Verdict: Confirmed. Corrected severity: urgent.

Reproduced verbatim through the test client on BOS vs DEN with no overrides: the `rest_schedule`
group sentence is `Neither team is on a back-to-back. Days of rest: Boston Celtics 2, Denver Nuggets
2.` with no qualifier, and `KeyFactorsPanel.js:59` renders `{g.sentence}` directly. The template at
`narrative.py:49-50` formats `home['rest_c']` and `away['rest_c']` unconditionally, so there is no
branch that could suppress it. I tried to refute this on disclosure grounds and failed: grepping
`docs/REBUILD_NOTES.md`, `docs/ARCHITECTURE_PLAN.md`, `START_HERE.md` and `README.md` for
`placeholder`, `assume a normal rest` and `unscheduled` finds nothing about the serving rest value,
and `ARCHITECTURE_PLAN.md:347-351` and `:380-382` specify real per-side `rest_days` and
`is_back_to_back` in the API contract, so this is a deviation from the spec rather than a documented
limitation. `ARCHITECTURE_PLAN.md:294` ("Do not ship an empty bar for a group the model has no input
for") supports the reviewer's reading of the principle at `contributions.py:81`, although that line
itself only skips groups absent from the spec, not groups with unmeasured inputs.

Two narrowings. First, the echo is smaller than stated: `matchup.*.rest_days`, `is_back_to_back` and
the `rest_schedule` evidence block at `app.py:155-156` are all present in the JSON, but a grep of
`Front-End/src` for `rest_days` and `is_back_to_back` returns nothing and `KeyFactorsPanel.js:32-63`
renders only the label, the log-odds number, the bar and the sentence, so the user-visible surface is
the one sentence. Second, `app.py:302-303` does say "no rest decisions". Neither changes the verdict:
a specific unmeasured number about two named teams is printed as fact on every prediction, which is
the rubric's "claim the product makes that the code does not support".

### Claim 3: marking out a team's last rotation player inverts the prediction

Verdict: Partly. Corrected severity: should-fix.

The inversion is real and I reproduced it. Marking Denver out best-first by weight through
`/api/predict`: p(home) 0.4832, 0.5408, 0.7007, 0.7966, 0.8370, 0.8846, 0.8994, 0.9007, 0.9646,
0.9799, 0.9724, 0.9931, then 0.5388 at 12 of 12. I also confirmed the mechanism: with 11 out the
`rotation_shape` group is +2.7326 and `availability` +1.2232, and with 12 out they collapse to
+0.0146 and +0.0002 because `sw <= 0` returns NaN for `talent`, `pm_weighted`, `avail_share` and
`hhi`, which `assemble.py:42-43` then replaces with the `IMPUTE_PRIOR` prior 0.0 declared at
`spec.py:43-52`. A home-minus-away 0.0 does assert the rosters are identical, so the reviewer's
reading is right. The 9-to-10 non-monotonicity is also real (0.9799 to 0.9724), driven by `hhi`
falling from 0.689 to 0.500 as the last two survivors even out.

Two corrections. The citation `state.py:161-163` does not exist: `state.py` is 87 lines and the
`sw <= 0` branch is at `state.py:43-46`. More substantively, reachability is much narrower than
"a team's last rotation player" implies. `app.py:235` ships only the top 12 slots by weight, so the
UI can tick at most 12 checkboxes (`PlayerImpactPanel.js:56-58`), and I checked every team in the
bundle: only 6 of 30 have a roster where ticking the displayed 12 drives `sw` to zero (Hawks,
Nuggets, Rockets and Grizzlies at 12 slots, Timberwolves and Kings at 10). For the other 24 the
residual slots keep `sw > 0` and the NaN branch is unreachable from the UI, though a direct API
caller can always reach it. Combined with the fact that the triggering input is an entire roster
marked out, a scenario with no basketball meaning, this is a should-fix hole in the override contract
rather than wrong answers reaching ordinary users. The test gap is as described:
`test_train_serve_parity.py:132-144` only asserts one player moves it the right way.

### Claim 4: n_rot launders missing data into a confident extreme value

Verdict: Partly. Corrected severity: nice-to-fix.

The code asymmetry is exactly as described. `rotation.py:109-111` computes `int((wi >= rot_w).sum())`
outside the `if sw > 0` guard at `rotation.py:89-95`, and `state.py:45` hardcodes `"n_rot": 0`
alongside four NaN siblings. The data measurement also holds: `data/interim/rotation.pkl` has 892
team-game rows with `talent` NaN and `n_rot` is exactly 0.0 on all 892 (overall mean 8.30).
Rebuilding the training frame, 110 regular-season games have `talent` NaN on exactly one side, all
110 survive `matrix_from_frame` (nothing is dropped at all: kept 46,348, dropped 0), and
`abs(D_n_rot) >= 5` on 100% of them with mean -3.54. The serving leak is real too: the empty-roster
response returns `rotation.away.n_rotation 0.0` and the sentence reads
`Denver Nuggets projects 0 (nan)`.

What I can refute is the severity, specifically "confident extreme value". `D_n_rot`'s standardized
coefficient in `metadata.json` is 0.00189, the smallest of the nine by a factor of 20, with
`scaler_scale` 1.4225. So the 110 contaminated training rows carry a distortion of about 0.005
log-odds each, and in the empty-roster response the entire `rotation_shape` group (`D_n_rot` at the
clip limit plus `D_hhi`) totals +0.0146 log-odds, about 0.36 pp, out of a 0.9931 to 0.5388 swing. The
confident extreme at `state.py:43-46` is produced by the four imputed-to-zero features of claim 3,
not by `n_rot`. The fix is still correct and cheap (NaN is the honest value, and the
sibling-consistency gate is a good idea), but on measured effect this is a correctness-hygiene and
display item.

### Claim 5: the response can contain bare NaN, which a browser cannot parse

Verdict: Partly. Corrected severity: should-fix.

The invalid JSON is real. The empty-roster request returns HTTP 200 with 6 bare `NaN` tokens in the
body, at `rotation.away.availability_share`, `rotation.away.minutes_hhi`, `rotation.away.talent` and
in two `evidence` blocks written by `app.py:226` via `app.py:148-154`. Re-parsing that body with a
`parse_constant` hook that rejects non-standard constants fails on `NaN`, confirming it is outside
RFC 8259. The `narrative.py` leak is confirmed verbatim: `versus nan% for Denver Nuggets` from
`narrative.py:55-57`, which interpolates `avail_share` directly instead of going through `_fmt` at
`narrative.py:9-10`.

The client-side half of the claim is wrong, and the reviewer did flag it as an inference. There is no
axios in the request path: `axios` appears only at `Front-End/package.json:13` and a grep of
`Front-End/src` finds no import of it. The actual client is native `fetch` with `res.json()` at
`usePrediction.js:43-53`, which does reject `NaN`, but the rejection is caught at
`usePrediction.js:60-63` and, because the thrown error is a `SyntaxError` rather than an
`AbortError`, the user sees `Could not reach the prediction service. Is the backend running on port
5000?`. So the outcome is a misleading error message on a 200 response, not an unhandled crash: a
worse debugging experience, but a contained failure. Reachability is also narrow: I checked every
team in the shipped bundle and none has a NaN in `talent`, `pm_weighted`, `avail_share`, `hhi`,
`std_net`, `r10_pd`, `continuity_norm` or `n_rot`, so no unmodified request can emit NaN. It requires
the `sw <= 0` override path, which the UI can reach for only the 6 teams listed under claim 3. The
proposed fix (a `_num` helper, routing narrative numbers through `_fmt`, and
`app.json.allow_nan = False`) is correct and worth doing.
