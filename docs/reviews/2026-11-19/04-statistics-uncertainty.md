# Review 04: Statistics and Uncertainty (round 2)

Reviewer: Statistician. Commit e7412c2, branch main. Date 2026-11-19.
Lens: how uncertainty is quantified, how statistical claims are stated, and whether
the product implies more precision than the data supports.

## Grade: 6.5/10 (round 1: 6)

The uncertainty layer that did not exist in round 1 now exists, and it is good. There are
Wilson intervals (`Back-End/nba/evaluate/wilson.py:27-47`), equal-count bins with a merge
floor (`Back-End/nba/evaluate/binning.py:28-77`), a per-bucket calibration bias z
(`wilson.py:66-79`), paired per-season deltas with standard errors and confidence intervals
(`Back-End/nba/experiments/paired.py:56-98`), a selection discount by Blom's approximation
and a Bonferroni threshold (`paired.py:126-186`), a binless Spiegelhalter z
(`Back-End/nba/evaluate/track_record.py:97-109`), and a coverage gate that refuses to draw a
band it has not earned (`Back-End/nba/evaluate/intervals.py:446-526`). The grade moves half a
point because of that machinery and because the round 1 urgent defect is closed in a way I
could verify by executing the code.

It does not move further, for four reasons that are all about the state of the code today
rather than about how much changed.

First, the machinery does not reach the artifact. The shipped bundle's track record carries
`source: "reliability_tables"`, which is the degraded reconstruction path:
`by_tier.available` is `false`, `biggest_misses.available` is `false`,
`games.included` is `false` with zero rows, `overall.spiegelhalter_z` is `null`, and
`trailing_windows` is empty. The headline deliverable of batch 3, realized accuracy by
confidence tier, is absent from the bundle a user queries, and the per-game holdout
predictions my round 1 report asked for are still not persisted anywhere.

Second, `Back-End/nba/train/evaluate.py` is byte for byte unchanged since round 1 and
`metrics.json` still has exactly the six keys it had then. There is no interval, no ECE null,
no per-fold Platt pair, and no standard error on any headline metric in the artifact the
honesty panel reads. The panel still prints log loss, Brier, ECE and AUC to four decimals
(`Front-End/src/components/ModelHonestyPanel.js:91-98`) against standard errors on the order
of 0.005.

Third, the ECE the product leads with is now below what a perfectly calibrated model would
produce by chance. I re-ran the null simulation on the new build's own bin occupancies:
reported 0.0120 against a null mean of 0.0145 with sd 0.0040, z = -0.62. `START_HERE.md:6`
calls that figure "0.0120 calibration error" in the project's first paragraph.

Fourth, the negative result the project is proudest of is decided by a quantile the code
never justifies. `intervals.py:154-156` multiplies a between-season standard deviation
estimated from three seasons by a normal quantile. Recomputing the shipped coverage from the
shipped artifact: with z = 1.960 the measurement is 24 of 28 (0.857, below the 0.90 floor, so
"neither"); with t on the degrees of freedom the estimate actually has it is 26 of 28 (0.929)
or 28 of 28 (1.000), both of which pass. The verdict is a quantile choice, not a measurement.

Not lower than 6.5, because nothing here is fabricated, two negative results were shipped
rather than buried, the probability band was refused on measured grounds, and the one
user-facing statistical contradiction from round 1 is gone and stays gone across the whole
probability range.

### What would raise this by 1 point (to 7.5)

- Make the shipped bundle carry the per-game backtest, not the reconstruction. Then
  `by_tier`, `biggest_misses` and `spiegelhalter_z` are populated, and the equal-count
  calibration table replaces `strategy: "equal_width_from_metrics"`.
- Make the suite fail on a degraded shipped bundle. `Back-End/tests/test_track_record.py:472`
  accepts `reliability_tables` as a valid source for the promoted build, so today's artifact
  passes 532 tests while missing its headline section.
- Put `ece_null_mean`, `ece_null_sd`, `ece_z` and a season-block confidence interval for log
  loss, Brier, accuracy and AUC into `metrics.json`, and render the interval beside each
  number in `ModelHonestyPanel.js`.
- Replace z with the t quantile for the estimated degrees of freedom in `intervals._widen`,
  then restate the verdict as "resolved" or "not resolved at 28 pairs" rather than as a
  measured failure.
- Extend `Back-End/tests/test_docs_truth.py` to `docs/REBUILD_NOTES.md`,
  `docs/ARCHITECTURE_PLAN.md` and `docs/COMPREHENSIVE_MODEL_APPROACH.md`, all three of which
  currently assert that a superseded build is `CURRENT`.

### What would raise this by 3 points (to 9.5)

- All of the above, plus `holdout_predictions` (`game_id, season, y, p_raw, p_cal`) written
  into the build directory, so every published figure becomes recomputable by a third party.
- Regenerate the "paired SE 0.0012, roughly 7 sigma" claim at `START_HERE.md:64` from
  `experiments/paired.py` against stored predictions, or delete the sigma framing. The
  machinery to produce it honestly now exists and has not been pointed at the claim.
- Give each gate three states. `run_training.py:238-240` still prints a bare PASS or FAIL,
  and `beats_elo` at `:237` is a strict inequality with no margin that aborts the build on a
  0.0001 loss.
- Write the precision policy down and enforce it in the components: never more displayed
  precision than one third of the quantity's own standard error.
- Commit the sweep evidence. `.gitignore:30` excludes `Back-End/reports/`, so the
  45-configuration conclusion survives only as prose in `nba/config.py`.
- A drift monitor on served predictions: log each with `game_id` and `build_id`, join against
  outcomes, and alert on a trailing Spiegelhalter z above 2.

## Round 1 findings, re-checked

Where the independent skeptic narrowed a claim, I re-checked the narrowed version.

| # | Finding (round 1 section) | Verdict | Evidence |
|---|---|---|---|
| 1 | Confidence tier contradicts the probability beside it (Urgent) | **Fixed** | `api/app.py:515-518` bands on `max(p, 1-p)` at 0.55 / 0.60 / 0.68; `app.py:524-542` names the favoured side; `app.py:520,1362` gate the toss-up sentence on `abs(p-0.5) < 0.03`, not on the tier; `Front-End/src/lib/predictionFields.js:104-105,177-179` and `ProbabilitySplitBar.js:269` consume that flag. I executed `_pick_strength` over p_home 0.40 to 0.80: monotone in the favoured probability and symmetric (0.400 and 0.600 both `clear`, 0.580 `slight_lean`, 0.500 `toss_up`). `nba/evaluate/tiers.py:23-28` mirrors the bands and `tests/test_track_record.py` fails on drift. |
| 2 | Published calibration number does not describe the serving model (Urgent; skeptic narrowed to should-fix: record `calibration_n` and a completeness flag, persist per-fold Platt pairs, correct `"platt_prior_season"`, sharpen the panel sentence) | **Open**, and wider | `artifacts/20261118T162425Z_c08071d/metadata.json` keys still carry `calibration_season: 2025` with no `calibration_n` and no completeness flag; `latest_season` is also 2025, so it is still the partial current season. `metrics.json` top-level keys are still exactly `validation, validation_elo, validation_per_season, holdout, holdout_elo, holdout_per_season`: no per-fold Platt pairs. `app.py:1353` still serves `"calibration_method": "platt_prior_season"`, now joined by two prose strings saying the same wrong thing at `app.py:1276` and `app.py:1280`. `ModelHonestyPanel.js:73-75` still says "games from seasons the model never saw" with no mention of the calibration set. Shipped Platt is now a = 1.0677, b = -0.0503 (`model.json` `payload.calibration`), fixed point p = 0.678, so the skeptic's correction still holds: it shrinks below that point. Partial credit elsewhere: `README.md:44-47` now states plainly that holdout games are in-sample for the final weights. |
| 3 | Headline ECE is indistinguishable from zero and shown to four decimals (Should fix) | **Open**, and the interpretation is now worse | `nba/train/evaluate.py:46-61` unchanged, no null. I re-ran 20,000 replications of the estimator on the new build's own occupancies (5/111/368/547/825/999/969/665/379/45 at their own predicted means): null mean 0.0145, sd 0.0040, 95th percentile 0.0216. Reported 0.0120, so z = -0.62: the figure is now *below* the null mean. `ModelHonestyPanel.js:95-96` prints it to four decimals as "Calibration gap"; `START_HERE.md:6` leads with "0.0120 calibration error". Partial credit: `ModelHonestyPanel.js:52-53` replaces "lower is better" with a worst-range note when bins are present, and `Front-End/src/lib/reliability.js:109,121-122` excludes bins under 200 games from that claim, so the n = 5 bin cannot drive it. |
| 4 | Pooled ECE understates what any single season exhibits (Should fix) | **Open**, and larger | New build's `holdout_per_season` ECEs are 0.0241 / 0.0494 / 0.0327 / 0.0201, mean 0.0316 against pooled 0.0120: a ratio of 2.63, up from 2.3 in round 1. Per-season nulls (n about 1,230) are 0.0278 to 0.0298 with sd about 0.0079, so 2022 sits at z = +2.72, a real detectable miscalibration. Nothing in `metrics.json` or `ModelHonestyPanel.js` reports the season spread. |
| 5 | Not one standard error is computed anywhere, and the published ones cannot be recomputed (Should fix) | **Partly**, with real credit | Fixed in code: `experiments/paired.py:56-98` gives paired per-season deltas with `se`, `t` and `ci95`; `:126-186` adds `expected_best_of` and `bonferroni_threshold` and `survives_multiplicity`, wired into `experiments/sweeps.py:357,378`; `evaluate/wilson.py` and `evaluate/intervals.py` add Wilson intervals and a bias z. Still open: `metrics.json` has no `holdout_ci`; per-game predictions are still not persisted (`track_record.json` `segments[0].games.included = false`, zero rows); the published "paired SE 0.0012" at `START_HERE.md:64` is still produced by no tracked artifact; `nba/train/train.py:100-108` `summarize` is still dead code computing `ll.std()` at ddof=0. |
| 6 | The user-facing significance claim is a validation log loss result attached to an accuracy statement (Should fix) | **Partly** | `START_HERE.md:62-67` now names the metric, the block (validation 2013 to 2020), the paired SE, and adds "measured during the rebuild and not re-measured since". The 5-versus-7 sigma disagreement is gone: `START_HERE.md:64` and `docs/REBUILD_NOTES.md:126` both say 7. Still open: the same sentence couples "worth about a full accuracy point" to "roughly 7 sigma", which is the log loss sigma, and the figure remains unreproducible. |
| 7 | "The gap is real" is not supported by the numbers in the same file (Should fix) | **Open** | `docs/REBUILD_NOTES.md:222` reads verbatim as in round 1: "the gap is real and is driven by 2022". No standard error, no z, and the sentence now describes a superseded build. |
| 8 | Gate verdicts are printed without their own uncertainty (Should fix) | **Open** | `nba/train/run_training.py:235-240` still computes three booleans and prints PASS or FAIL with no interval and no unresolved state. `:237` is still `hold["log_loss"] < hold_elo["log_loss"]`, a bare strict inequality with no margin, and `:241-243` still raises `SystemExit` on it. |
| 9 | A published holdout metric does not match any shipped artifact (Brier 0.2153) (Should fix) | **Fixed, then regressed** | The specific number is corrected: `docs/REBUILD_NOTES.md:210` reads 0.2145 with a dated correction note at `:212-215`. But the whole section is now stale against the promoted build, and `:199` asserts the old build is "the bundle named by `Back-End/artifacts/CURRENT`" when `artifacts/CURRENT` reads `20261118T162425Z_c08071d`. See Regression 3. |
| 10 | `rotation_shape` narrated as a mechanism although a coefficient is indistinguishable from zero (Nice to fix) | **Open**, with stronger evidence | `nba/explain/narrative.py:164-170` unchanged, still asserting "A more concentrated rotation is thinner if foul trouble or an early exit hits". `metadata.json` now gives `D_n_rot = -0.00372` against `D_elo = 0.4281`. It was `+0.00189` in the previous build: the same spec refitted flipped the sign, which is about as clean a demonstration of inferential zero as this project can produce. No `distinguishable` field exists in `contributions.grouped`. |
| 11 | A contribution of exactly zero is labelled as favouring the away team (Nice to fix) | **Open** | `nba/explain/contributions.py:83` unchanged: `"favors": "home" if sums[gid] > 0 else "away"`. No third state, no tolerance. |
| 12 | The case against the pick has no magnitude threshold (Nice to fix) | **Open** | `nba/explain/narrative.py:188` still selects by direction alone: `against = [g for g in groups if (g["favors"] == "away") == (favored == hn)]`. No magnitude filter. |
| 13 | Explanation bar lengths are not comparable between matchups (Nice to fix) | **Fixed** | `Front-End/src/components/KeyFactorsPanel.js:27` sets `HALF_WIDTH`, line 189 scales against a fixed domain rather than the row maximum, the scale is drawn once above the bars (`:149`), over-scale bars are marked (`:189,193,229`), and the text at `:85-86` tells the reader the scale is fixed from minus 1 to plus 1 log-odds. |
| 14 | Permutation-control thresholds are hardcoded rather than derived from n (Nice to fix) | **Open** | `Back-End/tests/test_no_leakage.py:117-118` unchanged: `> floor - 0.005` and `< base + 0.02`, neither derived from the realised n. |
| 15 | Frequency phrase is coarse and uses round-half-to-even (Nice to fix) | **Open** | `nba/explain/narrative.py:213` still `n = round(p * 10)` and `:212` still `p_home >= 0.5`. A favoured probability of exactly 0.65 prints "about 6" because Python rounds 6.5 to the even 6. |
| 16 | Replace equal-width ECE with equal-count bins, Wilson intervals and a binless test (Improvement) | **Partly** | Implemented: `evaluate/binning.py:28-77` for equal-count bins with a 150-game merge floor, `track_record.py:97-109` for the Spiegelhalter z, `track_record.py:139-182` for an equal-count calibration table with Wilson bounds and a bias z. Not delivered: `nba/train/evaluate.py` and `metrics.json` still use ten equal-width bins only, and the *shipped* artifact records `calibration.strategy = "equal_width_from_metrics"` with `spiegelhalter_z = null`. My Spiegelhalter z on the new build's binned table is -0.355 (per season -0.05, +0.29, -1.13, +0.28): still no detectable miscalibration. |
| 17 | Make the baseline used for tiering and the split-bar tick explicit about its own variability (Improvement) | **Open** | `api/app.py:1257,1259` still fall back to a literal `0.55`, the value `evaluate.py:1-4` warns against. `ProbabilitySplitBar.js:188,264-265` still draw a one-decimal dashed line with no band, although the per-season always-home rates in the same `metrics.json` span 0.5431 to 0.5805. No `baseline_home_rate_season_sd` anywhere. The tiering itself no longer depends on the baseline, which removes the worst consequence. |
| 18 | Give the explanation layer the uncertainty it already implies (Improvement) | **Open** | No Platt parameter covariance is stored in `model.json` (`payload.calibration` is `{kind, a, b}` only), and `KeyFactorsPanel.js:67` still formats contributions with `toFixed(3)`. |
| 19 | An empirical bucket interval (New) | **Done, and done right** | `evaluate/intervals.py` builds buckets centred on the realized rate, widens by between-season dispersion, measures leave-one-season-out coverage of three constructions, and `verdict` at `:446-526` decides in code. `Front-End/src/components/BucketCheck.js:32-62` renders only the descriptive statement with no confidence level attached, and says plainly "It is not a range for tonight". `NO_BAND_ON_ESTIMATE` at `intervals.py:68-76` records the refusal to band the estimate. This is the strongest single piece of statistical work in the batch. See Regression 4 for the one defect inside it. |
| 20 | A metrics-with-intervals block, generated once and used everywhere (New) | **Not done** | `metrics.json` keys unchanged. No `holdout_ci`. No markdown-row generator; `README.md` is instead checked against the bundle by `tests/test_docs_truth.py`, which is a reasonable substitute for the front door only. |
| 21 | A calibration drift check for the serving path (New) | **Not done** | No `Back-End/scripts/check_calibration.py`; `Back-End/scripts/` holds `data_manifest.py` and `refresh_state.py` only. No served-prediction log, so no join against outcomes is possible. |
| 22 | A documented precision policy (New) | **Not done** | `ModelHonestyPanel.js:91-98` four decimals on log loss, Brier, ECE and AUC; `KeyFactorsPanel.js:67` three on log-odds; `ProbabilitySplitBar.js:188` one on percentages. |

## Regressions

### 1. The shipped backtest artifacts are the degraded reconstruction, so the tier record does not exist in the bundle

- Where: `Back-End/artifacts/20261118T162425Z_c08071d/track_record.json`
  (`segments[0].source`, `segments[0].by_tier.available`,
  `segments[0].biggest_misses.available`, `segments[0].games.included`,
  `segments[0].overall.spiegelhalter_z`), written by the degraded path in
  `Back-End/nba/evaluate/` rather than by `run_training._write_backtest_artifacts`
  (`nba/train/run_training.py:154-198`).
- What and why: I read the promoted bundle. `source` is `"reliability_tables"`,
  `by_tier.available` is `false` with an empty `tiers` list, `biggest_misses.available` is
  `false` with zero items, `games.included` is `false` with zero rows against `n: 4913`,
  `overall.spiegelhalter_z` is `null`, and `trailing_windows` is an empty list. The file
  timestamps say why: `metrics.json` was written at 11:24 and `track_record.json` at 12:12,
  so the artifacts were rebuilt from aggregates 48 minutes after the build rather than
  emitted from the walk-forward predictions in hand. Three statistical consequences. The
  realized accuracy by confidence tier, with its Wilson interval per tier, which is the one
  thing that answers "when it says Strong, how often is it right", is not in the bundle a
  user queries. Per-game holdout predictions are still not persisted, so my round 1 central
  finding (no paired comparison the project publishes can be recomputed by anyone) is
  untouched. And the binless calibration test ships as `null` although it is computable to
  three decimals from the binned table alone: I get -0.355.
- Fix: run the per-game path and promote only a bundle whose track record carries
  `source: "per_game"`. Add an assertion in `tests/test_track_record.py` that the bundle
  named by `artifacts/CURRENT` has `by_tier.available is True` and
  `games.included is True`. If the degraded path must remain for old builds, let it compute
  `spiegelhalter_z` from the bin sums, which is exact in the numerator and accurate to the
  third decimal in the denominator.

### 2. The degradation is invisible to every consumer, and the suite passes on it

- Where: `Back-End/api/app.py:1904-1921` and the shapes it returns;
  `Front-End/src/components/TrackRecordPanel.js:134,178`;
  `Front-End/src/lib/trackRecord.js:127-186`; `Back-End/tests/test_track_record.py:472,476-477`.
- What and why: I queried the live app with the Flask test client. `/api/track-record`
  returns `available: true`, `state: "present"`, `problems: []` for an artifact whose two
  substantive sections are unavailable. The artifact's own `reason` strings are written and
  are good ("this segment was rebuilt from the aggregates in metrics.json, which hold no
  per-game probability, outcome, team or date"), but the word `reason` appears zero times in
  both `TrackRecordPanel.js` and `trackRecord.js`, so nothing renders them. The panel gates
  on `record.tiers.length > 0` and `record.misses.length > 0`, so both tables silently
  vanish and the page shows a shorter panel with no indication that anything is missing. That
  is lying by omission, which is the defect the batch 2 front-end commit was titled after.
  Meanwhile `tests/test_track_record.py:472` accepts
  `seg["source"] in ("per_game", "reliability_tables")` and `:476-477` assert only that
  buckets exist and the decision is one of two strings, so the degraded bundle passes all 532
  executed tests.
- Fix: surface the degradation. Have `_artifact_response` report
  `degraded: true` plus the section reasons when any `available` flag inside the artifact is
  false, and have `TrackRecordPanel` render one line saying which sections this build cannot
  produce and why. Tighten the shipped-bundle test as in Regression 1.

### 3. Document drift was fixed on the front door and re-opened at a larger scale behind it

- Where: `docs/REBUILD_NOTES.md:199,206-215,220-222,246`;
  `docs/ARCHITECTURE_PLAN.md:7-10`; `docs/COMPREHENSIVE_MODEL_APPROACH.md:21-23`;
  guarded only at `Back-End/tests/test_docs_truth.py:25,98-241`.
- What and why: `artifacts/CURRENT` reads `20261118T162425Z_c08071d`, whose holdout is log
  loss 0.6173, accuracy 0.6609, Brier 0.2144, AUC 0.7086, ECE 0.0120. `REBUILD_NOTES.md:199`
  says "Source: build `20260908T202607Z_c08071d`, the bundle named by
  `Back-End/artifacts/CURRENT`", which is false, and the table at `:210` carries that build's
  figures (0.6176 / 0.6609 / 0.2145 / 0.7081 / 0.0148). `ARCHITECTURE_PLAN.md:7-10` states
  "The authoritative figures are in the artifact bundle named by
  `Back-End/artifacts/CURRENT`, currently `20260908T202607Z_c08071d`" with the same five
  stale numbers and the date 2026-11-18. `COMPREHENSIVE_MODEL_APPROACH.md:21-23` repeats
  0.6176 and 0.6609 "from build `20260908T202607Z_c08071d`, as of 2026-11-18". The dated
  correction note at `REBUILD_NOTES.md:212` was applied to the old table on the same day the
  new build was created and promoted. `test_docs_truth.py` reads `README.md` and
  `START_HERE.md` only, both of which are correct, so the guard exists and the drift simply
  moved to the three files it does not cover. The gate verdict at `:220-222` is also now
  arithmetically wrong for the shipped build: it says the miss is 0.0026 when `README.md:49`
  correctly computes 0.0023.
- Fix: extend `test_docs_truth.py` to assert that every file under `docs/` either names the
  build in `artifacts/CURRENT` or labels its figures with the superseded build id and the
  word "superseded". Then either refresh the three sections or relabel them as a historical
  record of a specific build, which is a legitimate thing for rebuild notes to be as long as
  they do not claim to be current.

### 4. The SHIP NEITHER verdict is decided by a normal quantile applied to a two-degree-of-freedom variance estimate

- Where: `Back-End/nba/evaluate/intervals.py:140-144` (`_between_season_sd`, `ddof=1`),
  `:147-149` (`_widen`, multiplies `tau` by `z`), `:291-305` (the leave-one-season-out loop,
  where `tau` is computed on the three remaining seasons), `:98-101` (`WHAT_COVERAGE_VALIDATES`),
  `:60-64` (`MIN_MEASURED_COVERAGE = 0.90`).
- What and why: the shipped construction widens each bucket's Wilson half width in quadrature
  with `z * tau`, where `tau` is the sample standard deviation of the bucket's rate across
  seasons at ddof=1. In `bucket_table` that is four seasons, so three degrees of freedom; in
  the leave-one-season-out measurement it is three seasons, so two. A normal quantile against
  a variance estimate on two degrees of freedom is substantially anti-conservative, and the
  correct multiplier is the t quantile for those degrees of freedom. I recomputed the whole
  leave-one-season-out measurement from the shipped artifact's own `season_rates`, which
  reproduces the published 0.8571 exactly at z, and then varied only the multiplier on the
  dispersion component:

  | multiplier on tau | covered / pairs | coverage | verdict against the 0.90 floor |
  |---|---|---|---|
  | z = 1.960 (shipped) | 24 / 28 | 0.8571 | fails, so "neither" |
  | t(3) = 3.182 | 26 / 28 | 0.9286 | passes |
  | t(2) = 4.303 (the df the estimate has here) | 28 / 28 | 1.0000 | passes |

  So the project's headline negative result flips on a quantile the module never argues for.
  `WHAT_COVERAGE_VALIDATES` is a careful and honest caveat list, and it names the noisy
  comparator problem, but it does not name this one, and this one biases the measurement in
  the same direction. Note that 28 of 28 is overcoverage, so the honest conclusion is not
  "ship it": it is that at 28 pairs with a two-degree-of-freedom dispersion estimate the
  measurement cannot resolve this construction's coverage at all, which is a different
  statement from "measured below nominal". The module's own virtue, that the rule is in code
  rather than prose, is what makes this consequential: a hardcoded `z` silently sets the gate.
- Fix: in `_widen`, take the degrees of freedom of the dispersion estimate as an argument and
  use the matching t quantile (a three-line rational approximation of the t inverse, or
  reuse `paired._norm_ppf` with a Satterthwaite effective df for the quadrature sum). Record
  the quantile and the df in the artifact's `method` block. Then restate `verdict` with a
  third outcome, "not resolved", when the measurement's own binomial spread spans the floor:
  at 28 pairs the standard error of a coverage estimate near 0.93 is about 0.05, so 0.857 and
  0.95 are under two standard errors apart.

### 5. An ECE move of 0.7 null standard deviations is reported as an improvement

- Where: the refit recorded at commit `881b498`, `README.md:34`, `START_HERE.md:6`,
  `artifacts/20261118T162425Z_c08071d/metrics.json` (`holdout.ece`).
- What and why: holdout ECE moved 0.0148 to 0.0120 across the refit. Against the null sd of
  0.0040 I measured on the shipped occupancies, that is a move of -0.70 sd, and the new value
  sits 0.62 sd *below* the null mean of 0.0145. There is no calibration improvement here to
  report, and there was no calibration defect before. The front door nevertheless prints the
  new number to four decimals as a "calibration error" (`START_HERE.md:6`) and as a
  "Calibration gap" (`ModelHonestyPanel.js:95`), which invites a reader to believe a 1.2 point
  defect exists. For contrast, the per-season figures in the same file do contain a real
  signal: 2022 is at z = +2.72 and nothing shows it.
- Fix: emit `ece_null_mean`, `ece_null_sd` and `ece_z` from `evaluate.reliability`, replace
  the `ECE < 0.020` ship gate with a gate on `ece_z` or on the Spiegelhalter z, and render
  the pair in the panel, for example "1.2 percent observed against 1.5 percent expected from
  sampling noise alone, so no detectable miscalibration pooled; 2.0 to 4.9 percent across the
  four holdout seasons, with 2022 outside noise".

### 6. The 45-configuration sweep is not in the repository

- Where: `.gitignore:30` excludes `Back-End/reports/`; `git ls-files` returns no sweep report;
  the result survives only as prose at `Back-End/nba/config.py:26-33,41-66`;
  `docs/REBUILD_NOTES.md:269-270`.
- What and why: `nba/experiments/sweeps.py` is committed and `paired.py` supplies the right
  statistics, including the selection discount at `sweeps.py:357,378`. But the output is not.
  The only sweep report on this machine lives in an unmerged worktree under
  `.claude/worktrees/`. So "45 configurations, conclusion CHANGE NOTHING" is backed by a
  commit message and by comments, which is the same species of defect as my round 1 central
  finding about the unreproducible sigmas, and it is a step back from the honest practice the
  rest of the batch shows. Partial mitigation, and it is real: the comments do carry deltas
  and t ratios (`config.py:31-33` records +0.0035 at t +3.79 for turning off the MOV
  exponent; `config.py:59-61` records +0.00069 at t +5.00 and +0.00111 at t +5.38), so a
  reader gets the magnitude even without the table. Separately,
  `REBUILD_NOTES.md:269-270` still lists "sweep the Elo hyperparameters (K, HFA, carryover
  were defaults, never tuned)" as an open next move, which batch 4 did.
- Fix: commit the sweep JSON and markdown under a tracked path such as
  `docs/experiments/`, including the per-season deltas, and strike the stale open item from
  the notes.

## What I looked at

Read in full: `Back-End/nba/evaluate/wilson.py`, `binning.py`, `intervals.py` (all 585
lines), `tiers.py`, the calibration and metric sections of `track_record.py`,
`Back-End/nba/experiments/paired.py`, `Back-End/nba/train/evaluate.py`, `run_training.py`,
`Back-End/nba/config.py:1-70`, the tier and probability sections of `Back-End/api/app.py`
(lines 505-560, 1250-1370, 1904-1960), `Back-End/nba/explain/narrative.py` (counter case,
rotation shape, uncertainty phrase), `Back-End/tests/test_docs_truth.py`,
`Front-End/src/lib/reliability.js`, `Front-End/src/components/BucketCheck.js`, and the
relevant parts of `ModelHonestyPanel.js`, `KeyFactorsPanel.js`, `ProbabilitySplitBar.js`,
`ReliabilityCurve.js`, `TrackRecordPanel.js` and `src/lib/trackRecord.js`.

Read as data: `artifacts/CURRENT`, and `metrics.json`, `metadata.json`, `model.json`,
`track_record.json` and `probability_intervals.json` for build
`20261118T162425Z_c08071d`, plus `metrics.json` for the superseded
`20260908T202607Z_c08071d` for the before-and-after comparison.

Ran: the backend suite, 532 passed and 5 skipped in 352 seconds, the skips all on "no
complete pickled bundle under artifacts/CURRENT". The front-end suite, 18 files and 224 tests
passed. The Flask app under the test client, read only: `/api/model`, `/api/track-record`,
`/api/coverage` and one `/api/predict`. And my own read-only numerical work in the project
venv: a 20,000-replication Monte Carlo of the ECE estimator under perfect calibration on the
new build's own bin occupancies, the same per season at 4,000 replications, a Spiegelhalter z
from the binned tables pooled and per season, and a full reproduction of the artifact's
leave-one-season-out coverage measurement from its own `season_rates` under four different
multipliers on the dispersion component. The reproduction matched the published 0.8571
exactly at z, which is the check that makes the rest of that table trustworthy.

Deliberately not covered: feature engineering internals, the replay harness and leak guard
beyond reading `compare.summarize`'s signature, API security, bundle integrity, front-end
accessibility and layout, the data manifest and fingerprint, and the legacy
`data_pipeline/` and `models/` directories. I ran no training, wrote nothing under `data/`
or `artifacts/`, and changed no branch.

## Strengths

### The bucket-coverage refusal is the right answer to the question six reviewers asked

- Where: `Back-End/nba/evaluate/intervals.py:1-34,68-101,446-526`,
  `Front-End/src/components/BucketCheck.js:32-62`
- What and why: the module declines to put a band on the estimate and says why
  (`NO_BAND_ON_ESTIMATE` at `:68-76`), builds the one claim a reader can check against a
  result, measures three constructions rather than one so the reader can see what the
  widening bought, and then lets the measurement decide in code whether anything is drawn.
  When nothing ships, the fallback is a purely descriptive statement whose every number is an
  observation, and `BucketCheck.js:55-59` closes with "It is not a range for tonight: this
  game is one result, and one result is either a win or a loss". `_scale_scan` at
  `intervals.py:366-394` even records the in-sample multiplier that would have reached nominal
  and marks it `shippable: False`, which is the correct handling of a number chosen on the
  data it is scored on. I disagree with the verdict's premise (Regression 4) and I would still
  rather read this module than almost any shipped calibration code.
- Fix: none needed beyond the quantile.

### The multiplicity discount exists and is wired into the sweep that needed it

- Where: `Back-End/nba/experiments/paired.py:126-186`, `nba/experiments/sweeps.py:357,378,405-413`
- What and why: `expected_best_of` computes how far below zero the best of m null
  configurations is expected to sit, by Blom's approximation, and returns it as a magnitude in
  standard errors so a winner has to clear it. For the 45-configuration sweep that threshold
  is about 2.20 standard errors. `survives_multiplicity` reports it beside a Bonferroni
  threshold and states plainly that the two answer different questions. A sweep that
  recommends changing nothing, having first computed what its own winner would have to beat,
  is the single most statistically disciplined thing in this repository.
- Fix: none needed. Commit the output (Regression 6).

### Wilson rather than the normal approximation, with the reason written down

- Where: `Back-End/nba/evaluate/wilson.py:1-12,27-47`, `Front-End/src/lib/reliability.js:96-106`
- What and why: the docstring names the exact failure it avoids, that the normal
  approximation has zero width at a rate of 0 or 1 and runs outside the unit interval at the
  bin sizes this project has. `calibration_bias` at `:66-79` puts the *predicted* rate in the
  standard error rather than the observed one, which is the right null for the calibration
  question and is the detail most implementations get wrong. The front end carries its own
  copy for the curve's interval bars, and `THIN_BIN = 200` at `reliability.js:109` keeps the
  five-game bin out of every claim the caption makes.
- Fix: none needed.

### The equal-count binner is a function of the value, not of the row order

- Where: `Back-End/nba/evaluate/binning.py:28-77,80-112`
- What and why: ties are collapsed into the lower bucket as a whole group
  (`:59-62`), so the binning is reproducible from the values alone, and any bucket under the
  floor is merged into its smaller neighbour until every bucket can support a statement
  (`:66-76`). `assignments_from_edges` exists specifically because equal-count cutting of a
  bin-mean reconstruction would mix one season's 0.4 bin with another's 0.5 bin, and the
  docstring at `:80-91` says so. Bin membership reads no outcome, which is what makes fixing
  the edges once and then validating coverage season by season legitimate, and `:10-13` makes
  that argument explicitly.
- Fix: none needed.

### The tier fix is complete, symmetric and guarded against drift

- Where: `Back-End/api/app.py:508-542`, `nba/evaluate/tiers.py:6-8,23-28`
- What and why: the adjective is now a function of the favoured side's probability alone, the
  baseline distance is reported as a number with no adjective
  (`app.py:545-556`), the toss-up sentence is gated on distance from 0.5, and the comment at
  `app.py:508-514` records exactly what was wrong before. The band table is duplicated in
  `tiers.py` so the backtest cuts the same bands the interface prints, and a test fails if the
  two drift. I probed eleven probabilities and found no state where the word fights the number.
- Fix: none needed.

## Urgent (fix now)

### The promoted bundle ships the degraded backtest and nothing says so

See Regression 1 and Regression 2 for the evidence, the fix and the file and line references.
Urgent because a reader of the page sees a shorter honesty panel and has no way to learn that
the tier record and the biggest misses are missing, and because the suite's 532 passes assert
that this is fine.

## Should fix

### The headline metrics in `metrics.json` are still bare point estimates, and the panel prints four decimals of them

- Where: `Back-End/nba/train/evaluate.py:64-81`,
  `artifacts/20261118T162425Z_c08071d/metrics.json` (six keys),
  `Front-End/src/components/ModelHonestyPanel.js:91-98`
- What and why: `evaluate()` returns the same nine fields it returned in round 1 and nothing
  downstream adds an interval. Log loss 0.6173 carries a per-game standard error near 0.0050,
  accuracy 0.6609 a binomial standard error of 0.0068 (`track_record.json` already stores the
  Wilson bounds 0.6475 to 0.6740 for it), ECE 0.0120 a null sd of 0.0040, and AUC 0.7086 about
  0.0075 at this n and class split. The panel displays all four to four decimals, so three of
  the four displayed digits are noise. For a product whose stated purpose is honesty, the
  displayed precision is part of the claim.
- Fix: add a season-block bootstrap over the four holdout seasons (B = 2000, resampling whole
  seasons) in a new `nba/train/uncertainty.py`, write it to `metrics.json` under
  `holdout_ci`, and render "66.1 percent (64.8 to 67.4)" in the panel. The accuracy interval
  already exists in `track_record.json` and could be lifted today at no cost.

### The ECE presented to users is below its own null, and the per-season spread that does contain a signal is shown nowhere

See Regression 5 for the measurement and the fix. Should fix rather than urgent because the
direction of the error is self-deprecating: the product understates how well calibrated it is.

### Gate verdicts, and the Elo promotion gate, still carry no uncertainty

- Where: `Back-End/nba/train/run_training.py:235-243`, `nba/config.py` acceptance constants
- What and why: unchanged from round 1. The log loss miss is now 0.0023 against a per-game
  standard error near 0.0050, which is under half a standard error, and the accuracy pass is
  0.0059 above its gate against a binomial standard error of 0.0068. Neither verdict is
  resolved, and the run prints FAIL and PASS. `beats_elo` at `:237` is a strict inequality
  with no margin that raises `SystemExit` at `:241-243`, so a run that lost to Elo by 0.0001
  aborts the build and one that beat it by 0.0001 is promoted. The paired machinery to fix
  this now exists in `experiments/paired.py`.
- Fix: three states per gate (PASS, FAIL, UNRESOLVED) with the unresolved band at one
  standard error, printed as `logloss 0.6173 +/- 0.0050 vs gate 0.615: INSIDE NOISE`. Give
  `beats_elo` a margin from the paired per-season standard error of the model-minus-Elo log
  loss difference.

### The three docs behind the front door assert that a superseded build is current

See Regression 3.

### The verdict's own quantile

See Regression 4.

### The calibration set is still unrecorded and three served strings still describe it wrongly

- Where: `artifacts/20261118T162425Z_c08071d/metadata.json` (`calibration_season: 2025`,
  `latest_season: 2025`, no `calibration_n`), `nba/train/run_training.py:255-262,329`,
  `api/app.py:1276,1280,1353`
- What and why: this is the skeptic's narrowed version of my round 1 urgent claim, and none of
  its four parts is done. `run_training.py:256` still falls back to the prior season only
  below 200 calibration games, and a partial 2025 season clears that, so the shipped Platt
  (a = 1.0677, b = -0.0503) is fitted on a fraction of a season while every evaluated fold
  used a complete one (`nba/train/train.py:76-78`). `:262` prints the count to stdout and
  `:329` writes only the season, so the count is not recoverable from the artifacts.
  `app.py:1353` still says `"calibration_method": "platt_prior_season"` about a current-season
  calibration, and two prose strings at `:1276` and `:1280` now say the same thing, up from
  one wrong field in round 1. None is rendered today (`calibration_note` appears in
  `Front-End/src` only in the `samplePrediction.js` fixture), so this is a wrong value in the
  API contract rather than a wrong sentence on screen, which is why it is should-fix.
- Fix: write `calibration_n` and `calibration_complete` into `metadata.json` beside
  `calibration_season`; persist the per-fold Platt pairs from `walk_forward` into
  `metrics.json` so the shipped slope can be compared against the fold range; correct the
  three strings to name the season actually used; and have `ModelHonestyPanel.js:73-75` say
  which calibration set the served model uses and how large it was.

### The published "paired SE 0.0012, roughly 7 sigma" is still produced by no tracked artifact

- Where: `START_HERE.md:62-67`, `docs/REBUILD_NOTES.md:126`,
  `Back-End/nba/experiments/paired.py:56-98`
- What and why: the claim is now honestly labelled with its metric, its block and its
  provenance, which was the larger half of the round 1 fix. What remains is that no stored
  file holds the per-season log losses for the Elo-plus-rest configuration against the full
  model, so the SE cannot be recomputed. The irony is that `experiments/harness.py` and
  `experiments/features.py` can now run exactly this comparison on the validation block
  without touching the holdout, and nobody pointed them at it. The sentence also still
  couples "worth about a full accuracy point" to a log loss sigma.
- Fix: run the ablation through the existing harness, commit the per-season table, and quote
  the confidence interval instead of the sigma. Or quote McNemar for the accuracy half and
  drop the sigma language entirely, which is what I would do: particle-physics sigma on a
  post-hoc comparison chosen after looking at validation overstates the evidential weight
  even when the arithmetic is sound.

## Nice to fix

### A group whose coefficient flipped sign on a refit is still narrated as a mechanism

- Where: `Back-End/nba/explain/narrative.py:164-170`,
  `artifacts/20261118T162425Z_c08071d/metadata.json` (`coefficients.D_n_rot = -0.00372`),
  `artifacts/20260908T202607Z_c08071d/metadata.json` (`+0.00189`)
- What and why: the round 1 argument was inferential, that a coefficient of 0.002 against
  `D_elo` at 0.428 cannot be distinguished from zero. The refit supplies a direct
  demonstration: the same feature spec refitted on corrected inputs flipped the sign of
  `D_n_rot` while `D_elo` moved by 0.0015. The group still gets its own bar, its own numeric
  label to three decimals, and a confident causal sentence.
- Fix: add a `distinguishable` field to `contributions.grouped`, set from stored coefficient
  intervals once they exist or from the sign stability across folds today, and have
  `KeyFactorsPanel.js` grey those groups and drop the causal clause.

### A contribution of exactly zero is still reported as favouring the away team

- Where: `Back-End/nba/explain/contributions.py:83`
- What and why: unchanged from round 1. `"favors": "home" if sums[gid] > 0 else "away"`
  sends an exact 0.0 down the away branch, and `narrative.counter_case` at `:188` then builds
  a case against the pick out of nothing. Reachable whenever both teams match on every
  feature in a group, which is common for `D_b2b`.
- Fix: return `"favors": "none"` when `abs(sums[gid]) < 1e-9`, exclude those groups from
  `counter_case`, and render them centred with no bar.

### The case against the pick still has no magnitude threshold

- Where: `Back-End/nba/explain/narrative.py:186-203`
- What and why: unchanged. Selection is by direction only, so the only objection on screen can
  be worth a tenth of a probability point and still read as a counterweight. The groups are
  sorted by absolute log-odds upstream, so this picks the largest opposing group, but largest
  among opposing can be arbitrarily small.
- Fix: filter to groups with `abs(logodds) >= 0.05`, and when nothing survives use a third
  branch stating that the largest opposing factor is worth under one point of probability.
  The fixed-domain bar scale added in `KeyFactorsPanel.js` makes this inconsistency more
  visible, not less: the reader can now see the bar is near zero while the sentence treats it
  as an argument.

### The permutation control's tolerances are still hardcoded

- Where: `Back-End/tests/test_no_leakage.py:117-118`
- What and why: unchanged. At the three seasons this test uses, the 0.02 accuracy tolerance is
  about 2.6 binomial standard errors and 0.005 on log loss is just under one marginal standard
  error. Sensible today, and the same species of constant that `REBUILD_NOTES.md` records
  having got wrong once already.
- Fix: derive both from the realised n inside the test.

### The frequency phrase still rounds half to even

- Where: `Back-End/nba/explain/narrative.py:206-215`
- What and why: `round(p * 10)` at `:213` sends a favoured probability of exactly 0.65 to
  "about 6" rather than 7, and `:212` switches the named side at `>=` 0.5 so 0.4999 and 0.5001
  name different teams while both print "about 5". The phrase is still the best uncertainty
  communication in the product and it still conveys outcome variance only.
- Fix: `math.floor(p * 10 + 0.5)`, or move to 20 trials for resolution. Now that
  `BucketCheck.js` exists, the natural extension is to join the two: "about 6 of 10, and of
  the 969 past games in this range the home team won 64.5 percent".

### The baseline is still a one-decimal line with a hardcoded fallback

- Where: `Back-End/api/app.py:1257,1259`,
  `Front-End/src/components/ProbabilitySplitBar.js:188,264-265`
- What and why: `fold_base = hold.get("always_home", 0.55)` with a second literal `0.55` on
  the next line, falling back to a value `evaluate.py:1-4` specifically warns against. The
  per-season always-home rates in the same `metrics.json` run 0.5431 to 0.5805, a spread of
  3.7 points, and the tick is drawn as a single dashed line labelled to one decimal. The worst
  consequence is gone now that tiering no longer pivots on this number.
- Fix: carry `baseline_home_rate_season_sd` into the bundle, draw the tick as a band of plus
  or minus one standard deviation, and return 503 rather than guessing when the bundle has no
  measured baseline.

### `summarize` is still dead code, and still computes a dispersion it calls nothing

- Where: `Back-End/nba/train/train.py:100-108`
- What and why: no caller in any tracked file (the only `summarize` calls in the repo resolve
  to `nba/replay/compare.summarize`). It computes `ll.std()` at ddof=0 across seasons, which
  is a dispersion rather than a standard error and is never divided by the root of the season
  count. `experiments/paired.py:48-53` now does this correctly.
- Fix: delete it, or wire it up and have it call `paired.se_of_mean`.

## New things to add

### An `ece_null` and a Spiegelhalter z in `metrics.json`, gated on the z rather than on the raw ECE

- Where: new fields from `Back-End/nba/train/evaluate.py:46-61,64-81`, consumed by
  `run_training.py:309-314` and `ModelHonestyPanel.js:95-96`
- What and why: the ECE gate at `< 0.020` has almost no power. A perfectly calibrated model at
  this n fails it about five percent of the time by chance (null 95th percentile 0.0216 by my
  simulation) and a materially miscalibrated one can pass. The Spiegelhalter z has an
  asymptotic null in closed form, needs no bins, is two lines of numpy, and is already
  implemented in `track_record.py:97-109`. It just is not in the metric path or the gate.
- Fix: return `ece_null_mean` and `ece_null_sd` from a 200-draw parametric bootstrap over the
  realised bin occupancies (it costs milliseconds), emit `ece_z` and `spiegelhalter_z` from
  `evaluate()`, and replace the `ECE < 0.020` gate with one on the z.

### A per-season calibration row in the honesty panel

- Where: new field from `nba/train/run_training.py:309-314`, rendered in
  `ModelHonestyPanel.js`
- What and why: the pooled-versus-season gap is the largest unreported statistical fact in the
  artifact, and it is the one that would actually change a reader's expectations: 0.0120
  pooled against a season mean of 0.0316 and a 2022 at z = +2.72. The per-season block already
  exists in `metrics.json`; nothing reads it.
- Fix: add `ece_season_mean` and the per-season z scores to the holdout block, render the
  range rather than the point, and treat the season mean as the gate quantity, since that is
  the error a user of one season's predictions faces.

### Per-game holdout predictions in the bundle

- Where: new file beside `metrics.json`, written at `nba/train/run_training.py:314`
- What and why: this was my round 1 recommendation and it remains the single highest-leverage
  change on my list. Writing `game_id, season, y, p_raw, p_cal` for the 4,913 holdout games
  (a file of a few hundred kilobytes) would make every paired comparison recomputable by a
  third party, would populate `by_tier` and `biggest_misses` and `spiegelhalter_z` in the
  track record, would let the bucket construction use equal-count bins as designed instead of
  the merged 0.1-wide fallback, and would let anyone check the 7-sigma claim. The arrays are
  already in memory at `run_training.py:224`.
- Fix: write them, and add the file to the bundle's checksum manifest so parity is enforced.

### A t quantile, or an effective degrees of freedom, for the dispersion widening

See Regression 4. Listing it here as well because it is additive rather than a repair: the
module needs one new primitive, a t inverse, and the rest follows.

## Notes for the next review

- Read the promoted bundle before reading any claim about it. `python -c` on
  `track_record.json` and check `segments[0].source`. If it says `reliability_tables`, every
  tier figure, every per-game statistic and the Spiegelhalter z are absent whatever the docs
  say, and the API will still report `available: true`.
- One grep settles whether this review's central finding moved:
  `grep -n '"holdout_ci"\|ece_null\|spiegelhalter' Back-End/artifacts/$(cat Back-End/artifacts/CURRENT)/metrics.json`.
  Today it returns nothing.
- Re-run the coverage reproduction. The artifact's `buckets[*].season_rates` hold everything
  needed to rebuild the leave-one-season-out measurement from scratch, and it reproduces the
  published 0.8571 exactly at z = 1.96. Vary only the multiplier on `between_season_sd` and
  the verdict changes at t(3). If `_widen` still takes `z`, the SHIP NEITHER conclusion has
  not been re-earned.
- Check `docs/` against `artifacts/CURRENT`, not just `README.md`. Today three files behind
  the front door name a superseded build as current while the two the test covers are right.
- My ECE null for this build is mean 0.0145, sd 0.0040 over 20,000 replications on the shipped
  occupancies; the Spiegelhalter z is -0.355 pooled, reconstructed from the binned table.
  Recompute both exactly once per-game predictions are stored, and expect shifts in the third
  decimal only. The two qualitative conclusions, that the reported ECE is at or below its null
  and that there is no detectable pooled miscalibration, have far too much margin to flip.
- The 2022 holdout season is at z = +2.72 on calibration and has been the worst season in
  every build. That is now two independent fits agreeing, so it is past the point where
  "hypothesis for the next round" is the right label. It deserves a look at what is different
  about that season's inputs.
- Suite status at review time: backend 532 passed, 5 skipped, 352 seconds; front end 18 files
  and 224 tests passed. Of the backend tests, `test_intervals.py` (31), `test_track_record.py`
  (26) and `test_experiments.py` (35) are genuine statistical tests, which is 92 more than the
  zero that existed in round 1. None of them asserts anything about the *shipped* artifact's
  completeness, which is the gap Regression 2 lives in.

## Independent verification

An independent skeptic re-checked each claim against the code, the shipped bundle and the
git history, with the instruction to refute rather than confirm. Every number below was
recomputed in the project venv. Nothing in the repository was modified except this section.

One finding applies to four of the claims and is recorded once here. The two sections this
review files under "Regressions" (1 and 2 in the list below, and the interval quantile) are
not regressions. `git ls-tree -r 4be4a16 | grep evaluate` returns only
`Back-End/nba/train/evaluate.py`: the whole `Back-End/nba/evaluate/` package, the
`/api/track-record` route and `TrackRecordPanel.js` did not exist at the round 1 commit, so
there is no earlier behaviour for them to have regressed from. These are gaps in new work,
which is a different and lesser thing than a regression.

### Claim 1: the promoted bundle ships the degraded backtest and nothing says so

Verdict: **Partly**. Corrected severity: **should-fix** (claimed urgent).

Every artifact fact checks out. In
`Back-End/artifacts/20261118T162425Z_c08071d/track_record.json`, both segments carry
`source: "reliability_tables"`, `by_tier.available false` with `tiers: []`,
`biggest_misses.available false` with `items: []`, `games.included false` with `rows: []`
against `n: 4913`, `overall.spiegelhalter_z null` and `trailing_windows: []`. The two
front-end facts check out too: a case-insensitive grep for `reason` across
`Front-End/src/components/TrackRecordPanel.js` and `Front-End/src/lib/trackRecord.js` returns
nothing, and the tables are gated at `TrackRecordPanel.js:134` and `:178`, so both vanish
without a trace on the page.

"Nothing says so" is where the claim breaks. I queried the route through the Flask test
client. `/api/track-record` does return `available: true, state: "present", problems: []`,
but those three fields describe whether the artifact file could be found and parsed, which is
what `_artifact_response` is documented to report (`Back-End/api/app.py:1846-1863`), and the
same response body carries the degradation twice over: the artifact is served unchanged at
`app.py:1894`, and the flattened `summary` block contains
`by_confidence_tier: {available: false, tiers: [], reason: "..."}` and
`biggest_misses: {available: false, n_listed: 0, reason: "..."}` with the full 187-character
reason strings. An API consumer is told plainly. The React panel is the single consumer that
drops it.

Severity drops because no wrong number is displayed, the page still shows games, accuracy
against the always-home baseline, log loss, Brier and the calibration gap, the reliability
curve is fed from the populated `metrics.json` table rather than from this artifact
(`Front-End/src/lib/reliability.js:66-73`), and the page never promises a tier table it does
not then draw. What survives is a real omission: `README.md:96` advertises `/api/track-record`
as "accuracy by strength label, and the biggest misses", and the promoted bundle has neither.

### Claim 2: the degraded bundle has no tier record, written by the degraded path

Verdict: **Partly**. Corrected severity: **should-fix**.

The artifact facts are confirmed as above, and so is the arithmetic. I recomputed
Spiegelhalter's z from the binned table alone, with every game in a bin placed at that bin's
predicted mean, using the formula at `Back-End/nba/evaluate/track_record.py:97-109`: pooled
-0.3549, per season -0.053, +0.288, -1.128, +0.279. That reproduces the review's -0.355 and
its four per-season figures exactly.

The causal story is refuted. File times are as stated (`metrics.json` 11:24:26,
`track_record.json` 12:12:53), but `model.json` and `team_state.json` are also later, at
12:14:12, so the bundle was being assembled across that window rather than patched after the
fact. More decisively, the per-game writer did not exist when this build was trained. The
refit that produced it is commit `881b498`, dated 2026-11-18 11:37:22, and
`Back-End/nba/evaluate/track_record.py` together with `run_training._write_backtest_artifacts`
first appears in commit `6aa4aa0`, dated 12:10:52. The walk-forward predictions were not "in
hand" at 12:12: the training process had exited well before the code that would have persisted
them was written. The degraded path is exactly what its own docstring says it is for, a build
trained before the package existed (`Back-End/nba/evaluate/__main__.py:1-14`,
`nba/evaluate/artifacts.py:140-155`), and it labels its output, fills a reason on every section
it cannot produce (`nba/evaluate/track_record.py:378-383`) and refits nothing.

That leaves the consequence intact and the indictment softened. The tier record is genuinely
absent from the bundle a user queries and per-game predictions are still not persisted, but
the cause is sequencing, and closing it means a fresh training run rather than a code fix.

### Claim 3: the degradation is invisible to every consumer, and the suite passes on it

Verdict: **Partly**. Corrected severity: **should-fix**.

"Every consumer" is refuted, for the reason given under claim 1: the route's own `summary`
block reports `available: false` plus the reason for both sections. The front-end half is
confirmed and is slightly worse than stated. `trackRecord.js:127-129` reads
`block.by_confidence_tier || block.by_tier`, which in the shipped shape is an availability
object rather than a row array, so `readTier` returns null for each of its keys and `tiers`
comes back empty; `readMisses` requires an array and gets an object, so `misses` is empty; and
`note` at the end of `readTrackRecord` reads `block.note`, which the segment does not carry, so
even the reason sitting in the payload has no field to land in.

The suite claim holds and I can add to it. The backend run is 532 passed, 5 skipped in 214
seconds on this machine, matching the review. `tests/test_track_record.py:472` accepts
`seg["source"] in ("per_game", "reliability_tables")`, so the promoted bundle passes the one
integration check that looks at it. On the front end, the fixtures at
`Front-End/src/components/__tests__/TrackRecordPanel.test.js:14` and
`Front-End/src/lib/__tests__/trackRecord.test.js:13` supply `by_confidence_tier` as an array of
populated rows, which is a shape the shipped artifact does not have, so no test anywhere
exercises the degraded payload.

"Lying by omission" is too strong for a panel that renders every number it was given, says in
its own alert that this is a backtest and not a live record, and makes no claim about the
sections it leaves out. The fix is cheap and worth doing; the characterisation is not
supported.

### Claim 4: document drift fixed on the front door and re-opened behind it

Verdict: **Partly**. Corrected severity: **should-fix**.

The substance is confirmed and it is genuinely new since round 1. `Back-End/artifacts/CURRENT`
reads `20261118T162425Z_c08071d`. `docs/REBUILD_NOTES.md:203` says "Source: build
`20260908T202607Z_c08071d`, the bundle named by `Back-End/artifacts/CURRENT`", which is false,
and the table at `:206-210` carries that build's figures. `docs/REBUILD_NOTES.md:7-10` repeats
the same false assertion in the provenance note at the top of the file, which this review does
not cite. `docs/ARCHITECTURE_PLAN.md:6-10` says "currently `20260908T202607Z_c08071d`" with
five stale numbers, and `docs/COMPREHENSIVE_MODEL_APPROACH.md:21-25` repeats 0.6176 and 0.6609
"as of 2026-11-18". `Back-End/tests/test_docs_truth.py:25` defines `README` and nothing else,
so the guard does not reach any of them. `git log -S` shows both banners were added by
`603b012` (2026-11-18 08:42), and neither file carried a build id at `4be4a16`, so these
assertions were true when written at 08:42 and were left behind by the 11:37 promotion.

Two corrections. The citation `REBUILD_NOTES.md:199` is wrong; line 199 is the plus-minus
boundary sentence and the false "Source:" line is 203. And the gate verdict at `:220-222` is
not arithmetically wrong: 0.6176 minus 0.615 is 0.0026, which is correct for the build that
section names. It is stale, not miscomputed. `README.md:49` correctly says 0.0023 for the
promoted build. Mitigation worth recording: `ARCHITECTURE_PLAN.md:1-4` opens by saying it is "a
design document, not a report of the shipped build", which does not excuse "currently <build
id>" but does limit what a reader takes from it.

### Claim 5: SHIP NEITHER decided by a normal quantile on a two-df variance estimate

Verdict: **Partly**. Corrected severity: **nice-to-fix**.

The mechanism is real and the arithmetic reproduces exactly. `z` is the hardcoded
`Z95 = 1.959963984540054` (`Back-End/nba/evaluate/wilson.py:20`), `_between_season_sd` uses
`ddof=1` (`intervals.py:138-148`), `_widen` multiplies `tau` by `z` in quadrature with the
Wilson half width (`intervals.py:151-153`), and the leave-one-season-out loop computes `tau` on
the three remaining seasons (`intervals.py:303-305`), so two degrees of freedom. I rebuilt the
whole measurement from the artifact's own `season_rates` and got 24 of 28 (0.8571) at z, 15 of
28 (0.5357) for wilson_only, 26 of 28 (0.9286) at t(3) = 3.182 and 28 of 28 (1.0000) at
t(2) = 4.303. Those are the review's four numbers to the digit. Two citations are off:
`WHAT_COVERAGE_VALIDATES` is at `intervals.py:82-96`, not `:98-101`, and
`MIN_MEASURED_COVERAGE` is at `:58-63`.

The conclusion is what fails. Three things in the shipped work already cover this ground.
First, the quantile is not silent: `probability_intervals.json` records `method.z = 1.959964`
and spells out the widening formula in `method.widening`. Second, the sensitivity is already
measured and already published. `coverage.measurements[0].scale_scan` records coverage at
multipliers 1.0 through 3.0 on the shipped half width, finds 0.9286 at 1.25, 0.9643 at 1.5 and
1.0 at 1.75, and marks the whole scan `in_sample: true, shippable: false` with the note that
the multiplier was "fitted on the same pairs it is scored on". Substituting t for z is a
widening of that same kind, differing in being argued from degrees of freedom rather than
chosen on the data, and it lands inside the band the scan already covers. Third, the floor
itself is set with the measurement's own noise in mind: the comment at `intervals.py:58-62`
reasons that the binomial standard error of a coverage estimate near 0.95 over about 32 pairs
is roughly 0.04, and puts the floor one standard error below nominal for that reason. The "not
resolved" point is therefore partly anticipated rather than missing.

And the verdict would not flip in any practical sense. I computed the t(2) bands from the
shipped buckets: the 23 percent bucket becomes 0.000 to 0.468 and the 58 percent bucket 0.366
to 0.791. Those are wider than `realization_widened`, which measured 1.0 coverage and which
`verdict.reason` already declines to ship on the explicit ground that it "is wide enough that a
reader would take it for a range of plausible probabilities for the game in front of them". A
t(2) construction passes the floor by being the very thing the module independently refuses.
The review concedes as much by saying 28 of 28 is overcoverage and the honest conclusion is
"not resolved". The remaining work is a sentence in `WHAT_COVERAGE_VALIDATES` and a `df` field
in `method`, which is a nice-to-fix, not a defect in the decision.

### Claim 6: an ECE move of 0.7 null standard deviations reported as an improvement

Verdict: **Partly**. Corrected severity: **nice-to-fix**.

The statistics reproduce exactly. Simulating the estimator at
`Back-End/nba/train/evaluate.py:46-61` under perfect calibration, 20,000 replications on the
shipped occupancies (5/111/368/547/825/999/969/665/379/45 at their own predicted means), I get
null mean 0.01449, sd 0.00399, 95th percentile 0.02147. The reported 0.0120 sits at z = -0.62,
the superseded 0.0148 at z = +0.08, and the move between them is -0.70 sd. Per season at 4,000
replications: 2021 z = -0.57, 2022 z = +2.65, 2023 z = +0.52, 2024 z = -1.24, so the 2022
signal is real and nothing surfaces it. There was no calibration defect before and there is no
improvement now.

The "reported as an improvement" part is only half located. Neither cited surface claims an
improvement: `README.md:34` prints `| ECE | 0.0120 | 0.0278 | n/a |` in a table and
`START_HERE.md:6` prints "0.0120 calibration error". The improvement claim exists in exactly
one place I could find, the body of commit `881b498`: "Calibration is the real gain, ECE down
19 percent." That is a true finding and it is the strongest version of this claim, but a commit
message is not a published surface, and the same message is otherwise careful ("The headline
barely moves, which is the honest result"). The user-facing part of the claim, four decimals on
a noise-level figure, is round 1 finding 3 restated and is already open at should-fix, so
counting it again here would double-count it.

### Claim 7: the 45-configuration sweep result is not in the repository

Verdict: **Confirmed**. Corrected severity: **nice-to-fix**.

All four citations hold. `.gitignore:30` is `Back-End/reports/`. `git ls-files` filtered for
sweep returns only `Back-End/nba/experiments/sweeps.py`. `Back-End/reports/` on this machine
holds no sweep output at all (dataset quality, feature correlations, feature importance, two
serve replays and validation results), and the only sweep report on disk is
`.claude/worktrees/agent-a25c4810ab5b3839f/Back-End/reports/20261118T175453Z_validation_sweep.json`
with its markdown twin, in an unmerged worktree. `Back-End/nba/config.py:26-33` and `:41-66`
carry the result as comments, including +0.0035 at t +3.79 for turning off the MOV exponent and
+0.00069 at t +5.00 and +0.00111 at t +5.38 for raising the shrinkage target, and
`docs/REBUILD_NOTES.md:268-272` does still list sweeping the Elo hyperparameters and the
player-rating shrinkage as open next moves, both of which batch 4 performed.

Severity drops to nice-to-fix for two reasons the claim does not weigh. The conclusion is
CHANGE NOTHING, so no shipped number rests on the missing table, which is the opposite of the
round 1 sigma finding where a published figure had no backing artifact. And
`sweeps.py:285,419-427` is a committed `main` with a `write_report` that emits both the JSON
and the markdown, so a third party can regenerate the table rather than being asked to take it
on trust. What is missing is the convenience of not having to.
