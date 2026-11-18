# Feature pipeline review, round 2: point-in-time correctness and train/serve skew

Reviewer: 02-feature-engineering. Commit e7412c2, branch main. 2026-11-19.
Backend suite run read-only: 537 collected, 532 executed, 532 passed, 5 skipped, 346s.
All measurements below were taken read-only against `Back-End/data/interim/*.pkl` and
`Back-End/artifacts/20261118T162425Z_c08071d/`. No training was run and nothing outside this
file was written.

## Grade: 7/10 (round 1: 5.5)

The grade moved because every defect I called urgent in round 1 either no longer exists or no
longer lies about itself, and because the one invariant this system depends on is now enforced
exactly where I said it had to be. I reran my own round 1 parity sweep and it reproduces to the
digit: 8,494 team-game comparisons across seasons 2022 to 2025, all six aggregates, zero
failures, worst absolute delta 8.88e-15 on `talent` against the 8.9e-15 I recorded. Nothing in
`rotation.py` or `state_store.py` diverged, and that sweep is now a shipped test
(`tests/test_train_serve_parity.py:186-197`) with two further tests that cover the sweep logic
itself and prove it can fail (`:248-267`). The served `std_net` vintage skew is gone and provably
so: I measured the served value against the mean over all games played for all 30 teams and it
matches to 1.8e-15, where the old lagged value differed by 0.597 on average and 1.344 at worst.
The calendar back-to-back fix landed and is exact: on the same 92,696 regular-season team-games I
used in round 1, the coded rate is 0.23366 against a true calendar rate of 0.23366, zero missed
and zero false positives, `rest_c` down from 227 distinct values to six. The refit moved
`D_b2b` from -0.0947 to -0.1458, the direction I predicted. The mark-out inversion is gone,
replaced by a minutes-conservation model with a closed-form drop and real tests; I swept Denver
out one player at a time through the public endpoint and got a strictly monotone 0.483 to 0.9248
with a typed 422 at twelve of twelve, against the 0.9931 to 0.5388 inversion of round 1. And the
serve-path replay harness I asked for exists and is better than what I asked for: it has a leak
guard that scrambles and separately deletes every post-cutoff row and requires the rebuilt bundle
payload to come back byte identical, and it measures a train/serve log loss gap of 3.5e-10 with
zero flipped calls.

The grade did not move further for three reasons, and none of them is about effort. First, the
measurement discipline that catches the next defect is still almost entirely absent. The real
imputation rates are 1.4455 percent on `D_talent`, `D_pm`, `D_avail` and `D_hhi` and 4.0894
percent on `D_std_net`, and nothing in this repository measures, records or gates them; the one
line that looks like that gate still measures a quantity that is structurally zero. There is no
per-build feature report, so there is nothing for the next build to be compared against. Second,
the as-of guard that the architecture calls the structural discipline is still inert in both
production paths, `leakcheck.as_of_violations` is still called from nowhere, and a request for a
game 346 days past the snapshot still returns an unqualified answer with the requested date
echoed back. Third, and most important, this round introduced one genuine new train/serve skew at
the season boundary, of exactly the class this project exists to prevent, and it did so by
applying half of my own round 1 fix suggestion while skipping the sentence that said to apply the
other half.

### What would raise this by 1 point

- Close the season-rollover skew (Regression 1). Either carry the previous season's rotation
  forward in `rotation.py:135` as well, so the training row for a team's first game of a season
  carries the same projection the server serves, or refuse to serve a carried state unlabelled:
  name it in the response and degrade the confidence tier. Checkable: a test that truncates the
  spine the night before a season's first game, builds the snapshot, and asserts each served
  component equals what `_team_season_rollup` writes for that team's first game of the new
  season. Today 30 of 30 teams fail that assertion.
- Surface the `vintage` block in `/api/predict` (Regression 2). It is computed at
  `state_store.py:514-527`, stored in the bundle, rehydrated into `TeamState.display` at
  `state_store.py:780`, and then read by nothing: `grep -n vintage Back-End/api/app.py` returns
  no hits. Checkable: `carried_forward`, `rotation_source` and `reason` appear in the response.
- Write `artifacts/<build_id>/feature_report.json` with each feature's observed min, max,
  selected percentiles, imputed share and clip-binding share, persist the observed range into
  `feature_spec.json`, and have the extrapolation guard read that range instead of a four-sigma
  band. Checkable: the `in_support_range` the API returns for `D_pm` is 9.611, the observed
  maximum, not 10.089.
- Have `build_matchup_vector` return a per-feature imputation mask and fail the build when any
  feature's imputed share exceeds a declared threshold. Checkable: the build prints 1.4455
  percent for `D_talent` and 4.0894 percent for `D_std_net`, and a planted join break fails it.

### What would raise this by 3 points

- All four of the above, plus:
- A real as-of guard: carry `source_max_dt` on `TeamState`, set from the actual latest
  contributing game, and assert it is strictly less than the tipoff. Then add a staleness bound:
  `/api/health` already computes `state_age_days` (345.9 today), so put the same number in every
  prediction and degrade or refuse past a declared threshold. Wire `leakcheck.as_of_violations`
  into the training run or delete it.
- Put the config constants the serving aggregates read into the spec contract. `spec_hash` at
  `run_training.py:322` is still a hash of feature names only, `metadata.json` records none of
  `ROLL_WINDOW`, `MIN_EXP_MINUTES`, `ROTATION_MIN_WEIGHT`, `SHRINK_MINUTES` or `LEAGUE_GS36`, and
  `state_store.py:734` plus `api/app.py:766` still read `config.ROTATION_MIN_WEIGHT` at request
  time. Persist them into the serving state and verify them at boot.
- Return `float("nan")` for `n_rot` in both paths (`rotation.py:110`, `state.py:112`) and add the
  sibling-consistency gate: no row may carry a NaN on one rotation aggregate and a real number on
  another. Today 892 rows in `rotation.pkl` do exactly that.
- Thread the imputation mask into `contributions.grouped()` so an imputed group reads as "no
  data" rather than "no edge". The rest group can say this now; nothing else can.
- A data source. The snapshot still ends 2025-12-07 and the pipeline cannot be refreshed without
  a refit, because `build_serving_state` is still called only from `run_training.main`.

## Round 1 findings, re-checked

Where the independent skeptic narrowed a claim, I re-checked the narrowed version.

| # | Round 1 finding | Verdict | Evidence |
|---|---|---|---|
| S1 | Every shift, expanding and rolling window is strictly prior | Holds | `git diff 4be4a16..e7412c2` touches none of `rotation.py`, `team_form.py`, `player_index.py`, `elo.py`, `gameframe.py`, `ids.py`, `readers.py`. The three load-bearing lines are unchanged: `rotation.py:62`, `rotation.py:70-71`, `rotation.py:114-117` (co-appearance still accumulated after `rows.append`), `team_form.py:32-33`. |
| S2 | The rotation rollup parity claim is true and stronger than the test | Holds, now enforced | I reran the sweep: 8,494 compared, 0 failures, worst `talent` 8.881784197e-15, `pm_weighted` 2.66e-15, `avail_share` 4.44e-16, `n_rot` 0, `hhi` 9.71e-17, `top5_share` 3.33e-16. Identical to round 1. Now shipped at `tests/test_train_serve_parity.py:123-197`. |
| S3 | The team calendar pivot is the correct answer | Holds | `rotation.py:46-56` and `state_store.py:373-374` unchanged. |
| S4 | Declared null policy, REQUIRED fails loudly | Holds, improved | `assemble.py:50-59` now routes infinity down the same path as NaN, and clips only finite values. |
| S5 | Readers are a genuine chokepoint | Holds | `nba/ingest/readers.py` unchanged in the diff. |
| S6 | The minutes decode is safe across the era boundary | Holds | `nba/ids.py` unchanged. |
| U1 | Rest and b2b hardcoded on every request (skeptic: should-fix, the unconditional harm is the constant tilt plus two dead features) | **Partly** | The derivation landed and works: `derive_rest` at `state_store.py:129-177`, three-case precedence at `state_store.py:698-712`, plumbed at `api/app.py:1158-1165`. Measured through the test client, BOS vs DEN: `gameDate` 2025-12-08 gives rest 1 and 1 with b2b true, 2025-12-12 gives 5 and 5 with b2b false, and OKC vs WAS at 2025-12-08 gives rest 1 and 2 with a `rest_schedule` group of -0.365 against -0.0452 for BOS vs DEN, so the group is live and matchup-specific. BUT `Front-End/src/hooks/usePrediction.js:86-92` still sends only `homeTeam`, `awayTeam` and `overrides`, and `grep -rn "gameDate" Front-End/src` finds it only in test fixtures, with no date input anywhere. For every real user `D_rest` and `D_b2b` are still identically zero and the constant -0.0452 log-odds tilt still applies on every prediction. The honesty half is fixed; the capability half is unused. |
| U2 | The UI states the rest placeholder as fact about both named teams | **Fixed** | `narrative.py:125-133` returns the assumed sentence when either side carries `schedule_assumed`; `api/app.py:1236` computes it and `:1245`, `:1250` pass it in; `_side_block` at `:1097-1108` returns `rest_days: null` and `is_back_to_back: null`; `_evidence_for` at `:1069-1076` withholds the numbers with a note. Reproduced: with no `gameDate` the sentence is "No game schedule is loaded, so rest and back-to-backs are assumed neutral and equal for both teams", and `matchup.home.rest_days` is `null` with `rest_assumed: true`. |
| U3 | Marking out the last rotation player inverts 99.3 to 53.9 (skeptic: should-fix, reachable on 6 of 30 teams) | **Fixed**, by a better mechanism than I proposed | `state.py:30-60` and `:105-122` conserve team minutes: a marked-out player's weight stays in the denominator and only his rating falls, to `config.REPLACEMENT_GS36 = 7.5`. Swept Denver best-first through `/api/predict`: 0.483, 0.5754, 0.7269, 0.8062, 0.8421, 0.8725, 0.889, 0.908, 0.9205, 0.9235, 0.9247, 0.9248, then HTTP 422 `RosterUnavailable`. Strictly monotone at every step. The `hhi` excursion is gone too: it stays at 0.124 throughout, because the minutes distribution is conserved. `api/app.py:746-776` is the 422. |
| U4 | `n_rot` launders missing data into a confident extreme (skeptic: nice-to-fix) | **Open** | `rotation.py:110` still computes `int((wi >= rot_w).sum())` outside the `if sw > 0` guard at `rotation.py:89-95`; `state.py:112` still hardcodes `"n_rot": 0` beside four NaN siblings. Measured today: `rotation.pkl` has 892 rows with NaN `talent`, and `n_rot` is exactly 0.0 on all 892 against an overall mean of 8.295, with `hhi`, `top5_share` and `avail_share` all NaN on the same rows. `D_n_rot`'s observed minimum on the training matrix is exactly -12.000, the clip limit. The serving leak is closed only because the 422 fires first. |
| U5 | The response can contain bare NaN (skeptic: should-fix, misleading error not a crash) | **Fixed** | `api/app.py:168` sets `app.json.allow_nan = False`; `_num` at `:356-377` returns `None` for non-finite; `data_quality` at the top level names every nulled field; `narrative.py:30-36` routes every number through `_fmt` or `_pct`, which print `-` or "not available". The degenerate roster is now a 422, so the common path is closed as well as hardened. |
| F1 | The as-of guard cannot fire in either production path | **Open** | `assemble.py:35-39` still raises only when `side.as_of > ctx.game_date`; `assemble.py:133-138` still passes the same `dt` as game date and as both sides' `as_of`; `api/app.py:1164-1165` still passes `as_of=gd` with `ctx.game_date=gd` at `:1183`. So `as_of == game_date` always. No `source_max_dt` exists: `grep -rn source_max_dt Back-End` is empty. `leakcheck.as_of_violations` (`nba/train/leakcheck.py:38`) is still called from nowhere. Staleness is partly addressed: `/api/health` returns `state_age_days: 345.9`, but `/api/predict` does not, and a request for 2026-11-19 returns `matchup.game_date: "2026-11-19 00:00:00"` with `game_date_supplied: true`, an unchanged probability, no staleness number and no tier change. |
| F2 | The served `std_net` throws away each team's most recent game | **Fixed** | `_with_next_game_sentinel` at `state_store.py:260-273` and `next_game_form` at `:276-300` run `team_form`'s own transforms over the played games plus a sentinel for the unplayed one. Measured for all 30 teams: served `std_net` minus the mean of `net_rtg` over all games played is at most 1.78e-15; against the old lagged value the gap averages 0.597 and reaches 1.344. `r10_pd` matches the trailing-ten mean exactly (max error 0.0). |
| F3 | The parity test does not test the parity that ships | **Mostly fixed** | The sampling loop is gone. `tests/test_train_serve_parity.py:186-197` sweeps every team-game from 2022 on all six aggregates at 1e-9; `:248-252` covers the sweep on hand-built frames so it never skips; `:256-267` plants a 1e-3 divergence and asserts it is caught; `:271-280` guards against the sweep shrinking again; `:284-320` goes through the stored roster and `state_from_dict`, which is the path a request takes. Rounding went from 2 and 3 decimal places to `ROSTER_ROUND_DP = 6` (`state_store.py:112`): I measured the end-to-end served state against the training rollup for the sentinel row on all 30 teams and the worst `talent` error is 2.18e-7 against the 2.90e-4 of round 1, with 30 of 30 inside 1e-6 where 0 of 30 reproduced before. Still not `assert_array_equal` on full vectors, and `assemble.py:5-6` still claims the test "asserts both paths produce byte-identical vectors", which is not what the approx tolerances assert. |
| F4 | The declared lo/hi bound nothing, live matchups escape the training range | **Partly** | The guard exists and fires honestly. `spec.py:83-131` declares a four-sigma threshold with its justification; `api/app.py:559-645` computes per-feature sigma, names the offenders, supersedes the tier with `extrapolated` and sets `calibrated: false`. OKC vs WAS, the most lopsided real matchup, now returns 0.9716 with `is_extrapolated: true`, `D_std_net` at 4.33 sigma and `D_pm` at 4.03 sigma both named, and the calibration note says the Platt fit has no support there. Two away players out reaches 4.19 sigma and is labelled. BUT the declared bounds still bound nothing and the observed range is still not persisted: measured on 30,371 regular-season rows, the binding rate is 0.0000 for seven of nine features, `D_pm` observed [-9.265, 9.611] against a declared +/-20, `D_hhi` [-0.065, 0.058] against +/-1, `D_avail` [-0.300, 0.317] against +/-1. `feature_spec.json` carries only the nominal `lo`/`hi`. `spec.py:111-114` says a tighter test needs exactly that, and it is still not there. See Nice to fix 1 for what the stand-in costs. |
| F5 | `b2b` misses 29.4 percent of real back-to-backs | **Fixed** | `rest.py:27-35` normalises the timestamp to the calendar day before diffing, keeping `dt` for ordering. Measured on the same 92,696 regular-season team-games: true calendar rate 0.23366, coded rate 0.23366, 0 missed, 0 false positives. `rest_c` now takes six distinct values, 1 through 6, against 227 before, and `rest_days` has no fractional part except the season openers. The refit coefficient grew from -0.0947 to -0.14577555 (`metadata.json`), which is the attenuation I predicted being removed. |
| F6 | Nothing validates the artifact against the spec that produced it | **Partly** | `feature_spec.json` is now read and compared field-by-field: `state_store.py:574` declares `SPEC_SEMANTIC_FIELDS = ("group","null_policy","prior","lo","hi")`, `:598-646` reports every mismatch, `:660-686` is the fail-fast loader form, and `tests/test_state_vintage.py:508-601` covers a changed prior, a changed bound, extra and missing features, a corrupt file and the live bundle. That closes the half I cared most about. The config half is untouched: `run_training.py:322` still hashes only the feature names, `metadata.json` records no config constants (I printed every key), and `state_store.py:734` plus `api/app.py:766` still read `config.ROTATION_MIN_WEIGHT` at request time while `_latest_roster` and `next_game_rotation` still take `config` defaults at call time. |
| F7 | A broken feature function is silently converted into the declared prior | **Open** | `assemble.py:45-46` still swallows `TypeError`, `ValueError` and `AttributeError` into NaN, and `:53-54` still turns that into the prior for the six `IMPUTE_PRIOR` features. No imputation mask exists. `run_training.py` has no imputed-fraction gate and prints no per-group table. Measured today: the post-build NaN share is exactly 0.0 for all nine features, so `tests/test_no_leakage.py:80` (`np.isnan(col).mean() < 0.5`) still measures a structurally-zero quantity, while the real pre-impute rates are 1.4455 percent for `D_talent`, `D_pm`, `D_avail` and `D_hhi` and 4.0894 percent for `D_std_net`. |
| N1 | The serving state cannot be refreshed without refitting | **Open** | `scripts/refresh_state.py:104-110` offers `--status`, `--rebuild`, `--train` and `--stage-delta`. There is no state-only path, and `build_serving_state` is still invoked only from the training run. |
| N2 | A new season resets every team's rotation to empty | **Fixed in the serving path, and that created Regression 1** | `state_store.py:389-451` now builds each team's state from the latest season in which that team has played, carries the whole state forward with `vintage.carried_forward` and a reason string, and carries a single rotation row as a unit when player rows are absent (`carry_forward` at `:218-255`). I asked for this and also said "do the same in `rotation.py:135`, so the two paths stay identical". `rotation.py:135` is unchanged. See Regressions. |
| N3 | Participation is measured on a different definition before and after 2021 | **Open** | `player_index.py:68-69` still defines `played=(mins.fillna(0.0) > 0)`. No minimum-minutes threshold constant exists in `config.py`. |
| N4 | Dead imports and a dead helper in the feature layer | **Open, marginally worse** | `assemble.py:15-17` imports `config`, `paths`, `default_spec`, `PlayerSlot` and `RosterState`; I checked each name against the module body and none is referenced. `ALLOW_NAN` is declared at `spec.py:19` and still has no feature; its only other use is `tests/test_state_vintage.py:517`, which uses the string to construct a spec mismatch, so the policy branch at `assemble.py:55` remains unexercised. `as_of_violations` is still uncalled. |
| I1 | Promote the exhaustive parity sweep into the test suite | **Fixed** | See F3. |
| I2 | Make the leakage gates part of the build, not just the tests | **Open** | `constancy_by_group` and the constant-column check still appear only in `tests/test_no_leakage.py:41-80`. `run_training.py:235-242` still runs only performance gates, and only `beats_elo` raises `SystemExit` at `:242`; a log loss or accuracy failure still prints FAIL and ships. Partial mitigation outside my lens: `.github/workflows` now runs the suite on push and pull request with a minimum-executed-tests floor, so the gates at least execute somewhere. |
| I3 | Give the explanation a way to say "no data" instead of "no edge" | **Partly** | The rest group can now say it: `assumed: true` on the group, the dedicated sentence, and the evidence note. No per-feature imputation mask exists, so an imputed player layer or an imputed `D_std_net` still reads identically to two level teams. Made worse by Regression 2: the `vintage` block that records `form_available` and `rotation_source` is dropped at the API boundary. |
| I4 | Derive the rotation window parameters once per build and store them | **Open** | See F6. `config.py:66-68` still marks the three values as the live source, and both paths read them at call time. |
| A1 | A serve-path replay harness | **Fixed, and better than I asked for** | `nba/replay/` is 2,149 lines across eight modules. `reconstruct.py` rebuilds each side's state as of midnight on the tipoff date and pushes it through the bundle format; `leakguard.py` scrambles and separately deletes every post-cutoff row and requires the rebuilt payload to be byte identical, which passed on 10,878 spine rows and 141,950 player rows for both mutilations; `harness.py` attributes the divergence per feature. Measured in `reports/serve_replay_20261118T162425Z_c08071d_20261118T180102Z.json`: log loss gap 3.49e-10, mean absolute probability gap 3.73e-9, 0 calls flipped over 60 stratified games. A second run with a planted defect records that reinjecting the rest placeholder moves the mean absolute probability gap to 0.018752 at about seven standard errors, so the harness is demonstrated sensitive to the exact defect it was built for. |
| A2 | A feature drift and coverage report per build | **Open** | No `feature_report.json` exists in any bundle directory; the five bundles under `artifacts/` hold `feature_spec.json`, `metadata.json`, `metrics.json`, `model.json`, `probability_intervals.json`, `team_state.json` and `track_record.json`. Nothing records a feature's observed range, imputed share or distribution, so there is still nothing for the next build to be compared against. |
| A3 | A monotonicity test suite for the override surface | **Partly** | `tests/test_roster_math.py:176-184` asserts cumulative mark-outs never raise `talent`, `:164-174` pins the sub-replacement case, `:187-199` pins the closed form, and `:209-230` pins the ordering. All at the aggregate level. Nothing asserts the property at the HTTP layer, and `tests/test_train_serve_parity.py:409-421` still checks only that one player moves it the right way. I verified by hand that the full twelve-step sweep is monotone and ends in 422; nothing pins it. |

Items from my round 1 "Notes for the next review": the baseline sweep reproduces exactly (S2);
the rest fix is verified end to end and not just in the state builder (U1); the walk-forward
delta I asked to be re-measured is now measured continuously and better by the replay harness
(A1); and the 0.97 probability I said not to accept is now labelled an extrapolation with both
offending features named (F4). The `is_playoff`, Elo and shrinkage items I deferred to the
modelling lens were swept on the validation block and left alone, which is outside my scope.

## Regressions

### 1. The season-rollover fix serves last season's player layer where training codes zero

- Where: `state_store.py:427-451` (basis-season selection and the carry), against
  `rotation.py:135` (`cal.groupby(["teamId", "season_start"])`) and `rotation.py:70-71`
  (`shift(1).rolling(...)` inside the season), with `assemble.py:53-54` doing the imputation.
  The convention this breaks is stated at `state_store.py:33-41`.
- What and why: `state_store.py` declares its own contract in a testable form: "each component
  equals the value the training pipeline would have written on the row for that team's next game,
  had it been played." At a season boundary that is now false for every team. `rotation.py`
  groups by `(teamId, season_start)`, so at a team's first game of a season `shift(1)` yields no
  prior row, `exp_min` is 0 for everybody, `sw == 0`, and the row carries NaN `talent`,
  `pm_weighted`, `avail_share`, `hhi` and `top5_share`, which `assemble.py:53-54` imputes to the
  declared prior 0.0. `team_form` does the same for `std_net_rtg`. The serving builder now does
  the opposite: it picks `basis_season` as the latest season in which that team has played and
  builds the whole state from it, so on opening night it serves a full, real player layer.

  I measured it on the real data. Truncating the spine and the player index to everything before
  the first 2025 tipoff (2025-10-21 19:30) and building the snapshot gives 30 of 30 teams a
  finite served `talent` between 9.39 and 15.67, a finite `avail_share` between 0.726 and 0.995,
  and a finite `std_net` between -12.29 and +11.50, while the row `rotation.py` actually wrote
  for each of those teams' first 2025 game carries NaN `talent` and NaN `avail_share` on all 30.
  Across the 435 possible opening-night pairings the served `|D_talent|` averages 2.074, reaches
  4.671 at p95 and 6.276 at worst, which at the fitted coefficient 0.2094 and scale 1.3307 is
  0.326 log-odds on average and 0.988 at worst, roughly 8 and 24 percentage points, on a feature
  the model was fitted with coded as exactly 0.0 for that game class. `D_avail` and `D_std_net`
  add to it in the same direction.

  The extrapolation guard cannot catch this, because it measures distance from the mean of the
  whole training distribution and these values sit near that mean; it is the opening-night
  subpopulation they are far from. `tests/test_state_vintage.py:329-359`, the test named "THE
  PROPERTY", covers only the within-season case and asserts `carried_forward is False` at `:358`.
  The rollover test at `:435-456` asserts the opposite behaviour for the carried case, including
  `assert np.isfinite(st["talent"])` at `:456`, so the file's own headline property is
  contradicted by its own rollover test and nothing records that.

  This is not live today: the snapshot is mid-season and all 30 teams have `carried_forward:
  false`. It becomes live the first time a refresh crosses a season boundary, which is the
  project's stated next step.
- Fix: the clean fix is the one my round 1 note asked for and that was half applied. Carry the
  previous season's last-window rotation forward in `rotation.py` too, so a team's first game of
  a season carries the same projection the server serves; that is known before tipoff and is not
  leakage, and it needs a refit. The cheap fix is to keep the serving behaviour and declare it:
  put `vintage.carried_forward` in the response (Regression 2), add a sentence saying the player
  layer is carried from the previous season and was coded as neutral in training, and degrade the
  confidence tier while it is true. Either way, add the missing test: truncate the spine the night
  before a season's first game, build the snapshot, and compare every component against what
  `_team_season_rollup` and `team_form.compute_form` write for that team's first game of the new
  season.

### 2. The vintage provenance block is computed, stored, rehydrated, and then dropped

- Where: built at `state_store.py:514-527`, stored per team in `team_state.json`, rehydrated into
  `TeamState.display[VINTAGE_KEY]` at `state_store.py:780`, and read by nothing.
  `grep -n "vintage\|VINTAGE" Back-End/api/app.py` returns no hits.
- What and why: `vintage` carries `basis_season`, `carried_forward`, `elo_carryover_applied`,
  `form_available`, `r10_available`, `rotation_source` and a human `reason` string. It is the
  entire apparatus batch 2 built to make the rollover honest, and it is the only thing that could
  tell a user that a team's state was carried whole from last season or that its rotation
  aggregates came from one carried-forward row. I confirmed it is present in the bundle
  (`vintage.rotation_source: "projected_roster"`, `reason: null` for a current team) and absent
  from the prediction: the response's top-level keys are `data_quality`, `explanation`,
  `extrapolation`, `limitations`, `matchup`, `meta`, `players`, `probability`, `rotation` and
  `schedule`, and `matchup` holds only `home`, `away`, `game_date` and `game_date_supplied`. So
  the one case where the served state knowingly differs from what training saw is flagged in the
  data and silent at the boundary. This is the same principle as U2: a state that knows it is an
  assumption must not be presented as a measurement, and `schedule_known` got that treatment
  while `vintage` did not.
- Fix: add `vintage` to `_side_block` (`api/app.py:1097-1108`) alongside `rest_assumed`, append
  the `reason` string to `limitations` when it is not None, and treat `carried_forward` the way
  `schedule_assumed` is treated: it degrades what the answer claims.

### 3. `derive_rest` can produce a `rest_c` of 0, which no training row contains

- Where: `state_store.py:171-176`, with `config.REST_CLIP_LO = 0.0` and
  `config.B2B_MAX_GAP_DAYS = 1.0`, against `rest.py:30-35`.
- What and why: the training column's `rest_days` has a minimum of 1.0 and `rest_c` takes exactly
  six values, with counts 1.0 at 21,727, 2.0 at 53,972, 3.0 at 15,640, 4.0 at 4,044, 5.0 at 1,132
  and 6.0 at 2,533. There are zero rows with `rest_c == 0`, because no team in this dataset plays
  twice on one calendar day. The serving derivation clips to `[0, 6]` and sets `b2b` when the gap
  is at most 1, so a caller who passes a `gameDate` equal to a team's last game date gets
  `rest_c = 0.0` and `b2b = 1`. I reproduced it: `gameDate: "2025-12-07"` on BOS vs DEN returns
  `rest_days: 0.0` for both sides, `is_back_to_back: true` for both, and the narrative sentence
  "Both teams are on the second night of a back-to-back", for a game on the same calendar day as
  the previous one, which is not a back-to-back. The guard does not fire because a symmetric
  `D_rest` of 0 is 0.23 sigma from the mean; in the asymmetric case (one side played that day,
  one did not) `D_rest` is built from a value class the model never saw. This arrived with the
  rest fix, so it is new.
- Fix: reject a `gameDate` that is not strictly after both sides' `last_game_date`, with a typed
  400, rather than flooring it at `api/app.py:697` and deriving from the floor. Alternatively set
  `REST_CLIP_LO = 1.0` to match the training support and say why in `config.py:81`. Add the test
  that `derive_rest` never returns a `rest_c` outside the set of values `rest.pkl` contains.

## What I looked at

Read in full at this commit: `nba/features/spec.py`, `assemble.py`, `state.py`, `state_store.py`,
`rotation.py`, `rest.py`, `team_form.py`, `nba/config.py`, `nba/train/leakcheck.py`,
`nba/replay/__init__.py` and `leakguard.py`, `tests/test_train_serve_parity.py`, and the rollover
and vintage halves of `tests/test_state_vintage.py`. Read in part: `api/app.py` (the predict
path, `_num`, `_sigma_rows`, `_rotation_problem`, `_evidence_for`, `_side_block`, `_game_date`,
`_schedule_assumed`), `nba/explain/narrative.py`, `nba/train/run_training.py`,
`tests/test_roster_math.py`, `tests/test_no_leakage.py`, `tests/test_serving_state.py`,
`tests/test_serving_parity_golden.py`, `nba/experiments/features.py`. Diffed 4be4a16 against
e7412c2 across `nba/features/`, `nba/ids.py`, `nba/ingest/`, `nba/train/`, `nba/explain/`,
`nba/api/` and `api/app.py` to find what in my lens changed, and confirmed `player_index.py`,
`elo.py`, `gameframe.py`, `ids.py` and `readers.py` were untouched.

Measured read-only: the full round 1 parity sweep rerun (8,494 comparisons, six aggregates);
`_latest_roster` aggregates against `next_game_rotation` at the sentinel row for all 30 teams;
the end-to-end served state through the JSON bundle and `state_from_dict` against the training
rollup for all 30 teams; served `std_net` and `r10_pd` against the mean over all games played;
the true calendar back-to-back rate against the coded rate on 92,696 regular-season team-games;
`rest_c`'s value distribution; `rotation.pkl`'s NaN-talent rows and their `n_rot`; observed range,
clip-binding rate and pre-impute imputation rate for all nine features on 30,371 regular-season
rows; the four-sigma band against the observed range per feature; a twelve-step cumulative
mark-out sweep through `/api/predict`; rest derivation across four `gameDate` values and four
matchups; every ordered pair of the 30 teams to find the most lopsided real matchup; and a
truncated-spine reconstruction of the night before the first 2025 tipoff to measure the rollover
skew.

Deliberately not covered, as in round 1: model choice, the Platt fit, the probability-interval
refusal, the hyperparameter sweep's statistics, the backtest track record, the explanation
reconciliation identity, API error taxonomy, security, performance, and the front end beyond
confirming what the request body contains. I did not run the front-end suite; nothing in my lens
depends on it.

## Strengths

### The train/serve parity invariant is now proven rather than asserted
- Where: `tests/test_train_serve_parity.py:123-197` and `:248-320`
- What and why: this is the single most important invariant in the system and it now has four
  layers: an exhaustive sweep over every team-game from 2022 on all six aggregates, the same
  sweep run on hand-built frames so it never skips in a bare checkout, a planted 1e-3 divergence
  that must be caught, and a coverage guard asserting at least 30 teams and three seasons are in
  the window. I reran the sweep myself and it reproduces my round 1 numbers to the digit. A test
  that cannot fail is not a test, and `:256-267` is the line that makes this one real.

### The vintage convention is a genuine piece of engineering, and it is testable
- Where: `state_store.py:24-46`, `:260-331`
- What and why: the fix for the one-game-stale `std_net` is not an arithmetic patch. It appends a
  sentinel row for the unplayed game and runs `team_form`'s and `rotation`'s own functions over
  it, so there is still exactly one definition of each quantity and the serving value is the
  training value by construction rather than by coincidence. The convention is stated in one
  sentence, stored in the snapshot, and asserted in the testable form at
  `tests/test_state_vintage.py:329-359`. I measured it: 1.8e-15 on `std_net`, 0.0 on `r10_pd`.
  My only complaint is that the convention is now false in the one case the same module
  introduced, which is Regression 1.

### Minutes conservation is a better answer than the one I proposed
- Where: `state.py:30-60`, `:63-122`, `config.py:108-124`
- What and why: I proposed making the four player features REQUIRED so an empty roster raises.
  This is better basketball and better arithmetic: a marked-out player's minutes are played by a
  replacement body rather than deleted, so the weight vector does not shrink, `talent` can only
  fall, the drop has the closed form `share * (rating - replacement)` which is what makes the
  panel explainable, and `n_rot`, `hhi` and `top5_share` stop moving on a mark-out because the
  minutes distribution really is conserved. The `min()` in `effective_gs36` at `state.py:51-53`
  is the detail that makes it sound: a team cannot upgrade by sitting someone. `config.py:108-124`
  states the two replacement constants as judgement values and says what bounds them.
  `tests/test_roster_math.py` pins the legacy equivalence at zero mark-outs, which is what keeps
  the trained model valid.

### The serve-path replay harness is the best thing in this round
- Where: `nba/replay/`, `reports/serve_replay_20261118T162425Z_c08071d_*.json`
- What and why: every serving defect this project has found was invisible to the training-side
  tests. This measures the difference directly, and the part I did not ask for is the part that
  makes it trustworthy: `leakguard.prove_no_future_dependence` mutilates every post-cutoff row,
  twice and in two different ways, and requires the rebuilt bundle payload to come back byte
  identical. A harness that tests the pipeline rather than the intention. The second report, with
  a defect planted deliberately, records that the log loss gap cannot resolve the rest placeholder
  while the mean absolute probability gap sees it at about seven standard errors, and then
  recommends gating on the statistic that works. That is the right conclusion and almost nobody
  writes it down.

### The feature spec is now a verified contract, not a file nobody reads
- Where: `state_store.py:566-686`, `tests/test_state_vintage.py:508-601`
- What and why: in round 1, `feature_spec.json` recorded `null_policy`, `prior`, `lo` and `hi` and
  was read by nothing, so editing a prior served vectors a different spec would build with every
  assertion still passing. It is now compared field by field with `description` deliberately
  excluded so a wording fix cannot refuse to boot, and the tests cover a changed prior, a changed
  bound, extra features, missing features, a corrupt file and the live bundle. The remaining hole
  is the config constants, which is F6.

### The honest-assumption pattern is applied consistently where it was applied at all
- Where: `state_store.py:48-56`, `:129-198`, `:698-712`, `api/app.py:1069-1108`,
  `narrative.py:125-133`
- What and why: `schedule_known` travels from the snapshot through `state_from_dict` into
  `TeamState.display`, and every consumer suppresses the claim rather than printing the
  placeholder. The three-case precedence in `state_from_dict`'s docstring is exactly right,
  including the note that `as_of` alone must not trigger derivation because callers legitimately
  pass the snapshot date there. This is the pattern Regression 2 shows is not yet applied to
  `vintage`.

## Urgent (fix now)

Nothing in my lens produces a wrong answer or a false claim to a user today. The three items from
round 1 that did are closed. Regression 1 is the one I would put at the top of the queue, and it
is in Regressions above because it is not yet reachable.

## Should fix

### The imputation rate is still measured by nobody, and the line that looks like the gate measures zero
- Where: `assemble.py:45-46` and `:53-54`, `tests/test_no_leakage.py:80`, `run_training.py:201-242`
- What and why: six of nine shipped features are `IMPUTE_PRIOR`, so a NaN becomes the prior
  silently, and a bare `except (TypeError, ValueError, AttributeError)` means a partially broken
  accessor is indistinguishable from missing data. The real rates today are 1.4455 percent for
  `D_talent`, `D_pm`, `D_avail` and `D_hhi` and 4.0894 percent for `D_std_net`. The post-build NaN
  share is exactly 0.0 for all nine, which is why `np.isnan(col).mean() < 0.5` at
  `tests/test_no_leakage.py:80` can never fire: the imputation happens before the matrix exists.
  A data refresh that degraded the player join would take those rates to 60 percent and nothing in
  this repository would notice. For a feature pipeline this is the most important missing health
  metric, and `docs/ARCHITECTURE_PLAN.md:247` asked for it.
- Fix: have `build_matchup_vector` return a per-feature imputation mask alongside the vector.
  Narrow the `except` to the data conditions actually expected, or drop it and let feature
  functions return NaN explicitly. In `run_training.main`, before writing artifacts, print the
  per-group `{n_cols, n_constant, n_null, imputed_fraction}` table and raise `SystemExit` when any
  feature's imputed share exceeds a declared threshold. At serve time return the per-feature flags
  so the explanation can mark an imputed group as "no data" rather than "no edge".

### The observed training range is still not persisted, and the four-sigma stand-in is wrong in both directions
- Where: `spec.py:40-59` and `:111-114`, `api/app.py:559-607`, `feature_spec.json`
- What and why: the extrapolation guard is a real improvement and `spec.py:111-114` is honest that
  it stands in for the observed range. The cost of the stand-in is measurable. Comparing the
  four-sigma band from `metadata.json` against the observed range on 30,371 regular-season rows:

  | feature | observed min | observed max | band lo | band hi | band hi minus obs max | percent of training rows outside the band |
  |---|---|---|---|---|---|---|
  | D_elo | -539.192 | 568.024 | -594.063 | 593.708 | +25.684 | 0.0000 |
  | D_talent | -5.938 | 5.573 | -5.327 | 5.319 | -0.254 | 0.0099 |
  | D_pm | -9.265 | 9.611 | -10.118 | 10.089 | +0.478 | 0.0000 |
  | D_avail | -0.300 | 0.317 | -0.211 | 0.211 | -0.106 | 0.1515 |
  | D_n_rot | -12.000 | 11.000 | -5.708 | 5.672 | -5.328 | 0.3358 |
  | D_hhi | -0.065 | 0.058 | -0.054 | 0.054 | -0.003 | 0.0132 |
  | D_rest | -5.000 | 5.000 | -4.078 | 4.540 | -0.460 | 0.6256 |
  | D_b2b | -1.000 | 1.000 | -2.236 | 1.967 | +0.967 | 0.0000 |
  | D_std_net | -31.180 | 40.000 | -29.652 | 29.469 | -10.531 | 0.0296 |

  So the band is wider than the data for `D_elo`, `D_pm` and `D_b2b`, and the API publishes that
  as `in_support_range`: OKC vs WAS reports `D_pm`'s support as reaching 10.089 when no training
  row exceeded 9.611. For `D_b2b` the band is [-2.236, 1.967] on a feature whose only values are
  -1, 0 and +1, so the guard is structurally blind to it. In the other direction the band is
  narrower than the data on six features and labels real training rows as out of support: 0.63
  percent of rows on `D_rest`, 0.34 percent on `D_n_rot`, 0.15 percent on `D_avail`. Separately,
  the declared `lo`/`hi` still bound nothing: the binding rate is 0.0000 for seven of nine, and
  the two exceptions are `D_b2b` (a genuine +/-1) and two rows of `D_std_net`.
- Fix: at build time compute each feature's observed min, max, p0.1 and p99.9 on the training
  block, write them into `feature_spec.json`, load them at serve time, clip to the observed range
  rather than the nominal one, count every clip, and have `_sigma_rows` report the observed range
  as `in_support_range` with the sigma distance beside it rather than in place of it.

### The as-of guard is still decoration, and staleness is still unbounded in the prediction path
- Where: `assemble.py:34-39`, `assemble.py:133-138`, `api/app.py:1164-1165` and `:1183`,
  `nba/train/leakcheck.py:38-42`
- What and why: `build_matchup_vector` raises only when a side's `as_of` is after tipoff, and both
  callers make `as_of == game_date` by construction, so the comparison is vacuous. It passes
  `tests/test_assemble.py` because that test hand-constructs a state the pipeline never produces,
  which makes the inertness invisible. `as_of_violations`, written for the stronger check
  `docs/ARCHITECTURE_PLAN.md:247` specified, is called from nowhere. The consequence is unchanged
  from round 1: I asked for BOS vs DEN on 2026-11-19 against a state dated 2025-12-07 and got the
  same probability as with no date, with `matchup.game_date` echoed as the requested date and
  `game_date_supplied: true`. `/api/health` knows the answer (`state_age_days: 345.9`); the
  prediction does not say it.
- Fix: carry a real `source_max_dt` on `TeamState`, set from the actual latest contributing game
  (the team's last game for Elo and form, the last game in the rotation window for the roster),
  and assert it is strictly less than `ctx.game_date`. Put `state_age_days` and
  `game_date_minus_state_as_of` in every prediction, and degrade the tier or return the
  `StaleState` 503 that `docs/ARCHITECTURE_PLAN.md:283` defines past a declared threshold. Wire
  `as_of_violations` into the training run or delete it.

### The config constants the serving aggregates read are still a silent skew channel
- Where: `run_training.py:322`, `state_store.py:734`, `api/app.py:766`, `state_store.py:303-305`
  and `:392-394`, `config.py:66-68`
- What and why: `spec_hash` is still `sha256("|".join(spec.names))`, and I printed every key of
  `metadata.json`: none of `ROLL_WINDOW`, `MIN_EXP_MINUTES`, `ROTATION_MIN_WEIGHT`,
  `SHRINK_MINUTES` or `LEAGUE_GS36` is recorded. `state_from_dict` passes
  `config.ROTATION_MIN_WEIGHT` into `aggregates` at request time and `_rotation_problem` does the
  same at `api/app.py:766`, while `_latest_roster` and `next_game_rotation` take `config` defaults
  at call time. Change `ROTATION_MIN_WEIGHT` from 10.0 to 12.0 and the bundle still boots, the
  spec check still passes because nothing in the spec moved, and the served `n_rot` is built by a
  different rule than the model was trained with. The sweep that just ran did not change these
  values, which is luck rather than protection, and `config.py:41-45` records that the window was
  swept and could have moved.
- Fix: record the constants the feature and serving code reads in `metadata.json`, include them
  in `spec_hash`, have the loader recompute and compare, and persist `rot_min_weight`,
  `roll_window` and `min_exp_minutes` into the serving state so `state_from_dict` and
  `_latest_roster` read the build-time values rather than whatever `config` says today.

### `n_rot` still launders missing data in the training table
- Where: `rotation.py:110` against the guard at `rotation.py:89-95`, and `state.py:112`
- What and why: when a team has no usable rotation weight, `rotation.py` returns NaN for five
  aggregates and a hard `0` for the sixth, because the `n_rot` computation sits outside the
  `if sw > 0` branch. Measured today: 892 rows of `rotation.pkl` carry NaN `talent`, and `n_rot`
  is exactly 0.0 on all 892 against an overall mean of 8.295, with `avail_share`, `hhi` and
  `top5_share` all NaN on the same rows. `D_n_rot`'s observed minimum in the training matrix is
  exactly -12.000, the clip limit, which is a laundered row at the bound. The serving half is
  closed only because the 422 fires first, so `state.py:112` is currently unreachable rather than
  fixed. The measured effect is small, as the skeptic established in round 1, but the asymmetry is
  a correctness defect in the table everything else is built from.
- Fix: move the `n_rot` computation inside the `sw > 0` branch and return `float("nan")`
  otherwise; the same in `state.py:110-113`. Then add the sibling-consistency gate: no row may
  carry NaN on one rotation aggregate and a real number on another, asserted on `rotation.pkl` in
  the test suite.

### The front end never sends a game date, so the rest derivation it earned goes unused
- Where: `Front-End/src/hooks/usePrediction.js:86-92`
- What and why: the request body is `{homeTeam, awayTeam, overrides}`. `grep -rn "gameDate"
  Front-End/src` finds it only in test fixtures, and there is no date input in the component tree.
  So every prediction a user sees runs the assumed-schedule path: `D_rest` and `D_b2b` are
  identically zero, two of nine features contribute nothing, and the constant tilt I measured in
  round 1 is still applied on every request. I measured it again at -0.0452 log-odds on the
  `rest_schedule` group, about 1.1 percentage points against the home team at p = 0.5, which is
  correct behaviour for a centred model given a zero differential but is built from a value nobody
  measured. The server side is ready: supplying a date makes the group live and matchup-specific
  (-0.365 for OKC vs WAS against -0.0688 for MIA vs SAS).
- Fix: add a date field to the picker, default it to today, and send it. Then check the
  Regression 3 boundary at the same time, because the first thing a user will do is leave it on a
  date the snapshot cannot support.

## Nice to fix

### Participation is still measured on a slightly different definition before and after 2021
- Where: `player_index.py:68-69`, `nba/ids.py:62-75`
- What and why: `played=(mins.fillna(0.0) > 0)` feeds `part`, which feeds `avail_share`. Pre-2021
  minutes are whole, so nothing falls between 0 and 1; post-2021 minutes resolve to the second
  and sub-minute cameos count as full appearances. The holdout is drawn entirely from the
  post-2021 era while most of the training window is pre-2021. Unchanged since round 1.
- Fix: define `played` on a threshold, for example `minutes >= 1.0`, and put the chosen threshold
  in `config.py` next to `MMSS_FIRST_SEASON` with the measured counts beside it.

### Dead imports, a dead policy and a dead helper in the feature layer
- Where: `assemble.py:15-17`, `spec.py:19`, `nba/train/leakcheck.py:38-42`
- What and why: `config`, `paths`, `default_spec`, `PlayerSlot` and `RosterState` are imported and
  unused. The import of `paths` in particular is exactly what `tests/test_assemble.py:93-98` is
  trying to prevent one scope up, since that test asserts the builder is pure. `ALLOW_NAN` still
  has no feature, so the third branch of the null policy at `assemble.py:55` is unexercised and
  would push a NaN into `predict_proba`. `as_of_violations` is uncalled.
- Fix: drop the five unused imports. Either give `ALLOW_NAN` a user and a test or delete it. Wire
  `as_of_violations` in or delete it.

### `assemble.py`'s docstring still claims a parity the test does not assert
- Where: `assemble.py:5-6`
- What and why: it says `test_train_serve_parity.py` "asserts both paths produce byte-identical
  vectors". The sweep asserts agreement to 1e-9 and the through-the-artifact test to 1e-6 on
  `talent`, with the tolerance derived from `ROSTER_ROUND_DP = 6` and documented honestly at
  `tests/test_train_serve_parity.py:304-314`. The code is now right and the docstring overstates
  it, which is the smaller version of the round 1 defect where a comment asserted a caller would
  override a placeholder and no caller did.
- Fix: say what the test asserts. "Agrees to 1e-9 on the rotation rollup and to the storage
  precision through the artifact" is both true and more informative.

### The rest band is spelled out twice
- Where: `rest.py:32-35` against `config.py:70-84`
- What and why: `config.py:74-76` records the follow-up itself: `rest.py` still writes `0`, `6`
  and `1` inline while `derive_rest` reads `REST_CLIP_LO`, `REST_CLIP_HI` and `B2B_MAX_GAP_DAYS`.
  This is pinned rather than silent, by `tests/test_serving_state.py:203-212`, so a config change
  fails a test instead of drifting. Worth closing anyway, because the pin is a test and the
  duplication is in the code.
- Fix: point `rest.py` at the three constants.

### The parity sweep skips the degenerate rows
- Where: `tests/test_train_serve_parity.py:150-151`
- What and why: `if want.talent != want.talent: continue` skips every row where the training
  rollup produced NaN, which is exactly the 892 rows where the two paths' NaN policies could
  diverge. The sweep therefore proves parity on the easy rows and says nothing about the hard
  ones.
- Fix: compare the NaN pattern instead of skipping: assert that the serving path produces NaN on
  precisely the aggregates the training path does, which would also catch the `n_rot` asymmetry.

## New things to add

### A per-build feature report, and a build gate on it
- What and why: this was A2 in round 1 and it is still the biggest hole in my lens. The pipeline
  measures feature quality once, at review time, by hand, which is why both of my rounds have
  consisted of measurements that nothing in the repository takes. There is no artifact recording
  each feature's observed range, imputation rate, null rate or distribution, so there is nothing
  for the next build to be compared against and no way to notice a degraded join.
- Fix: write `artifacts/<build_id>/feature_report.json` with per-feature min, max, mean, sd,
  selected percentiles, imputed share and clip-binding share, plus the same restricted to the
  latest season, plus the per-group table `docs/ARCHITECTURE_PLAN.md:247` asked for. Fail the
  build when a statistic moves more than a declared tolerance from the previous bundle's report.
  This also supplies the observed ranges the extrapolation guard needs, so it closes two findings
  at once.

### A rollover replay case in the existing harness
- What and why: `nba/replay/` is already the right machine for this, and its 60-game stratified
  sample is drawn from mid-season games with at least 10 games played
  (`nba/replay/sampling.py:37` deliberately excludes the thin early season). So the one case where
  the serving state knowingly differs from training is the one case the harness does not sample.
  Regression 1 would have shown up as a large per-feature attribution on `D_talent` within one run.
- Fix: add a stratum, or a separate mode, that replays each team's first three games of a season
  and reports the gap separately. Keep it separate rather than pooling it, so the mid-season
  number stays clean and the boundary number is visible.

### An override monotonicity test at the HTTP layer
- What and why: A3 from round 1 is half done. The aggregate-level invariants are well covered in
  `tests/test_roster_math.py`, but the property a user can reach, that p(home) never steps back as
  away players are marked out best-first and that the full sweep ends in a 422, is pinned nowhere.
  I verified both by hand today; nothing stops them regressing tomorrow, and the behaviour they
  replace was non-monotone and inverted at the limit.
- Fix: for several matchups, mark out away players cumulatively in descending projected-minutes
  order and assert p(home) is monotone non-decreasing at every step, that the last step returns
  422, and the mirror for the home side.

### A sibling-consistency gate on the interim tables
- What and why: `carry_forward` at `state_store.py:218-255` already states the right principle,
  that values must come from one row as a unit or be all NaN, because a column-by-column fill
  manufactures a row that never existed. The training tables do not have that guarantee: 892 rows
  of `rotation.pkl` carry five NaNs and one hard zero.
- Fix: assert in the test suite that each interim table's related columns are NaN together, and
  run it as a build gate rather than only as a test.

## Notes for the next review

- The offline point-in-time work still needs no re-audit. `rotation.py`, `team_form.py`,
  `player_index.py`, `elo.py`, `gameframe.py`, `ids.py` and `readers.py` are byte-identical to
  4be4a16 in the diff I took. If you want to re-verify cheaply, the load-bearing lines are
  `rotation.py:62`, `rotation.py:70-71`, `rotation.py:114-117` and `team_form.py:32-33`.
- The baseline parity sweep now reproduces at two points, not one. Round 1 and round 2 both give
  8,494 comparisons, 0 failures, worst `talent` 8.881784197e-15. If a future review cannot
  reproduce that, something in `rotation.py` or `state_store.py` diverged. The end-to-end figure
  through the bundle is worst `talent` 2.18e-7, bounded by `ROSTER_ROUND_DP = 6`; if that moves,
  check the rounding first.
- Check Regression 1 before anything else, and check it by truncating the spine rather than by
  reading the vintage flags. The flags are correct; they say `carried_forward` and give a reason.
  What they do not say is that the value differs from what the training row for that game carries,
  and the test file's own headline property asserts the opposite of its own rollover test. The
  measurement to repeat: truncate to before the first tipoff of the latest season, build the
  snapshot, and compare each component against `_team_season_rollup` and
  `team_form.compute_form` on the full frame for that team's first game of the new season. Today
  30 of 30 disagree.
- Do not read the `in_support_range` the API publishes as the observed training range. It is a
  four-sigma band and I have tabulated how far it misses in both directions. `D_b2b`'s band can
  never fire; `D_rest`'s fires on 0.63 percent of the rows the model was fitted on.
- The rest derivation is correct and verified end to end, but the front end does not use it, so
  any claim about the rest family's live contribution must be qualified by that. Verify what the
  request body contains before believing a measurement taken through the test client with a
  `gameDate`.
- I did not re-measure the walk-forward serving delta by hand. The replay harness now measures
  the same thing continuously and reports 3.49e-10 log loss with 0 flipped calls, and its
  planted-defect run demonstrates it can see the defect I used that protocol to find. Use the
  harness; the hand protocol is no longer the better instrument.
- Unchanged from round 1 and still outside my lens: `is_playoff`, the Elo hyperparameters, the
  shrinkage constants, the calibration method and the probability-interval refusal.

## Independent verification

Read-only. Nothing outside this section of this file was altered. Every number below was
reproduced with `Back-End/.venv/Scripts/python.exe` against `Back-End/data/interim/*.pkl`,
`Back-End/artifacts/20261118T162425Z_c08071d/` and the Flask test client. No training was run.

### Claim 1: the season-rollover fix serves last season's player layer where training codes zero

**Verdict: Partly. The mechanism and every measured number are correct. The "regression" label
is wrong, because the behaviour is byte identical at commit 4be4a16.**

Evidence, mechanism confirmed. `Back-End/nba/features/rotation.py:135` does group by
`["teamId", "season_start"]` and `rotation.py:70-71` does `shift(1).rolling(...)` inside that
group, so the first row of every team-season carries no prior minutes. Measured on
`data/interim/rotation.pkl`: 892 rows have NaN `talent`, and all 892 sit at within-season game
index 0; the count of index-0 rows is also exactly 892, so the rule is total rather than
statistical. `pm_weighted`, `avail_share`, `hhi` and `top5_share` are NaN on those same 892
rows, `n_rot` is a literal 0 and `continuity_norm` is 0. `assemble.py:50-54` routes them to
`v = float(f.prior)`, and `Back-End/nba/features/spec.py:43-57` declares `prior = 0.0` for
`D_talent`, `D_pm`, `D_avail`, `D_n_rot`, `D_hhi` and `D_std_net`. I also checked the refutation
route the claim does not mention: `assemble.py:141-150` applies no minimum-games filter and
drops only rows that raise `FeatureUnavailable`, which needs a missing REQUIRED feature, so
those opener rows really are in the fit with the differentials coded 0.0.

Evidence, measurements reproduce exactly. Truncating the spine and the player index to
`dt < 2025-10-21 19:30` and calling `serving_state_from_frames` gives 30 of 30 teams a finite
served `talent` in 9.3927 to 15.6689, `avail_share` in 0.7264 to 0.9954 and `std_net` in
-12.2850 to 11.5008, while the `rotation.pkl` row for each of those 30 teams' first 2025 game
has NaN `talent` and NaN `avail_share`, and the `team_form.pkl` row has NaN `std_net_rtg` on all
30. Across the 435 pairings mean `|D_talent|` is 2.0737, p95 4.6713 and max 6.2762, giving
0.3263 and 0.9875 log odds at coefficient 0.2094 and scale 1.3307. Every figure in the claim
matches to the digit.

Evidence that refutes "regression". I reimplemented the 4be4a16 serving path, which is
`git show 4be4a16:Back-End/nba/features/state_store.py:62-78` (latest season only,
`_latest_roster` then `RosterState.aggregates`), and ran it on the same truncated frames. The
old code serves all 30 teams, all 30 with finite talent, range 9.3927 to 15.6689, and the
per-team difference against today's served values is **0.0 on `talent` and 0.0 on
`avail_share`**. `std_net` differs by 0.1832 on average, which is the already credited
one-game-lag fix, in the direction of less skew rather than more. The reason is structural: at a
snapshot taken before the new season's first tipoff, `latest_season` is still the old season, so
`basis_season == latest_season` for every team and `carried_forward` is False on all 30. The
truncation protocol the claim uses is therefore precisely a case where old and new agree
exactly. What genuinely changed is only case 2 at `state_store.py:404-411`: a team with zero
games in the league's latest season used to be absent from `states` and unservable, and is now
served from its own last season with a reason string. The new skew replaces "no answer", not "a
correct answer", so this is an uncovered pre-existing gap rather than a regression introduced
this round.

Two corrections to the claim's detail. First, the cheap fix it proposes does not work for the
case it measured: in the truncated snapshot `vintage.carried_forward` is False on all 30,
`reason` is None on all 30, and `next_game_season` reads 2024 while the next game is in fact in
2025, so surfacing `carried_forward` would label nothing. The condition that matters is "the
next game is in a later season than the last played game", which the builder never evaluates
because it has no next-game date. Second, "the extrapolation guard cannot catch it" is true on
average and false at the tail: `app.py:559-595` standardises per feature against `scaler_mean`
and `scaler_scale` at a 4.0 threshold, and 9 of the 435 pairings exceed it on `D_talent` alone,
max `abs_sigma` 4.7192, which includes the 6.2762 worst case the claim cites as 24 points. The
"same direction" assertion holds for 320 of 435 pairings on `D_avail` and 356 of 435 on
`D_std_net`, so it is a tendency and not an additive rule; the combined effect of the three
features is 0.5161 log odds on average and 1.3598 at worst, which is larger than the claim
states. The test observation is sound but over-stated:
`tests/test_state_vintage.py:329` is single-season and asserts `carried_forward is False` at
`:358`, and no test asserts THE PROPERTY across a boundary, but `:435` asserts single-vintage
carry rather than the negation of THE PROPERTY, so "contradicted by its own rollover test" is
rhetoric rather than a finding.

**Corrected severity: should-fix.** A real and unclosed train/serve gap, worth the test the
claim asks for, latent today (0 of 30 teams carried, snapshot mid-season) and not new, so not
the top of any queue and not a reason to withhold credit for this round.

### Claim 2: the vintage provenance block is computed, stored, rehydrated, then dropped at the API boundary

**Verdict: Partly. The API omission is confirmed. "Read nowhere" is false, and it is not a
regression.**

Evidence, confirmed. The block is built at `state_store.py:514-527` with `convention`,
`basis_season`, `league_latest_season`, `next_game_season`, `games_played`, `as_of`,
`carried_forward`, `elo_carryover_applied`, `form_available`, `r10_available`,
`rotation_source` and `reason`. It is present in
`artifacts/20261118T162425Z_c08071d/team_state.json` for all 30 teams, each with
`carried_forward: false`, `rotation_source: "projected_roster"` and `reason: null`. It is
rehydrated at `state_store.py:780`. `grep -n "vintage\|VINTAGE" Back-End/api/app.py` returns
nothing, and `_side_block` at `api/app.py:1097-1107` emits only `code`, `team_id`, `full_name`,
`record`, `elo`, `rest_days`, `is_back_to_back`, `rest_assumed` and `last_game_date`. I
confirmed the response keys through the test client: `data_quality`, `explanation`,
`extrapolation`, `limitations`, `matchup`, `meta`, `players`, `probability`, `rotation`,
`schedule`, with `matchup` holding only `home`, `away`, `game_date` and `game_date_supplied`.
The `limitations` list at `api/app.py:1300-1310` carries a flat "Team state is as of ..." line
and nothing about basis season or carry. `grep -rn vintage Front-End/src/` returns nothing. So
the API boundary omission stands as stated.

Evidence that refutes the rest. "Read by nothing" is wrong:
`Back-End/nba/replay/harness.py:33` imports `VINTAGE_KEY` and `:360-361` writes `home_vintage`
and `away_vintage` from `rotation_source` into the replay report, so the block has one real
consumer. And nothing was dropped relative to round 1, because `VINTAGE_KEY` does not exist at
4be4a16 at all: `git show 4be4a16:Back-End/nba/features/state_store.py` contains no `vintage`.
This is an incompletely plumbed new facility, not a behaviour that got worse. Its practical
value today is also lower than the claim implies, for the reason established under claim 1: in
the snapshot that most needs the warning, the one built before a new season's first tipoff,
`carried_forward` is False and `reason` is None on every team, so plumbing the block through
unchanged would print nothing.

**Corrected severity: nice-to-fix.** Worth doing when the block is first made able to describe
the case it exists for. Not a regression, and not a correctness defect in any snapshot
buildable from today's data.

### Claim 3: derive_rest can produce a rest_c of 0, which no training row contains

**Verdict: Partly. The reproduction is exact. The model-skew framing is refuted, because the
model input stays inside its training support and the probability does not move.**

Evidence, confirmed. `rest.pkl` has 99,048 rows, `rest_days` minimum 1.0 with 1,177 NaN, and
`rest_c` takes exactly the six values the claim lists with exactly the counts it lists (1.0 at
21,727, 2.0 at 53,972, 3.0 at 15,640, 4.0 at 4,044, 5.0 at 1,132, 6.0 at 2,533), and zero rows
at 0. `state_store.py:171-176` clips with `config.REST_CLIP_LO = 0.0` (`config.py:81`) and sets
b2b at `config.B2B_MAX_GAP_DAYS = 1.0` (`config.py:84`). Through the test client,
`{"homeTeam":"bos","awayTeam":"den","gameDate":"2025-12-07"}` returns `rest_days: 0.0` and
`is_back_to_back: true` for both sides plus the sentence "Both teams are on the second night of
a back-to-back. Days of rest: Boston Celtics 0, Denver Nuggets 0." I found the trigger is wider
than the claim says: `_game_date` at `api/app.py:687-697` floors any earlier date to the
snapshot `as_of`, so `gameDate: "2020-01-01"` produces the identical zero-rest answer. It is
also genuinely new, since 4be4a16 had no `derive_rest` and hardcoded `rest_c` 2.0.

Evidence that refutes the harm. `rest_c` is not a model input. `spec.py:53-55` feeds the model
only `D_rest` and `D_b2b`, home minus away. I enumerated all 435 pairings against the floored
snapshot date and the following thirteen calendar days using the bundle's own `last_game_date`
values: the maximum reachable `|D_rest|` is 2.0 and the maximum `|D_b2b|` is 1, both
comfortably inside the training support of [-5, 5] and [-1, 1], because the 30 teams' last game
dates span only 2025-12-05 to 2025-12-07. The claim's asymmetric case, where `D_rest` reaches
the untrained plus or minus 6, is not reachable from this bundle at all. The symmetric case it
reproduced costs nothing measurable: the home win probability is 0.517 for `gameDate`
2025-12-07, 0.517 for 2025-12-08, 0.517 for 2025-12-15 and 0.517 with no `gameDate`, because
`D_rest` and `D_b2b` are 0 in all four. Even at the hypothetical boundary the stake is small:
the fitted `D_rest` coefficient is 0.0237 against a scale of 1.0773, so one unit past the
support is 0.022 log odds, roughly half a percentage point. Reachability is also narrow:
`grep -rn gameDate Front-End/src/` returns nothing, so no shipped UI path can trigger it, only
a direct API call whose date is at or before a snapshot that is already a year stale.

**Corrected severity: nice-to-fix.** What is left once the model argument is removed is a wrong
sentence and a wrong `is_back_to_back` flag for a request about a date already played. That is
worth the typed 400 the claim proposes, mostly because the same validation would also stop the
silent flooring of any past date. It is not a skew in the model input.
