# Model Validation Audit, round 2, 2026-11-19 (reviewer 01-model-validation)

Reviewing commit `e7412c2` on `main`. Round 1 reviewed `4be4a16` and graded 6/10.

## Grade: 6.5/10 (round 1: 6)

The project's ability to MEASURE improved a great deal. The project's claims ABOUT its
measurements did not move at all on the surface a user sees.

What earns the half point is real and it is in my lane. `Back-End/nba/experiments/guard.py:56-100`
enforces three separate ways that no tuning run may read seasons 2021 to 2024, and
`Back-End/tests/test_experiments.py:49-65` asserts it including the case of a caller who asks for a
holdout season by name. `Back-End/nba/experiments/paired.py:56-123` is a correct paired per-season
delta with the standard error of the mean, and `paired.py:126-145` adds a selection discount via
Blom's approximation to the expected maximum order statistic, so a sweep winner has to beat the
noise of having looked. `Back-End/nba/evaluate/intervals.py:446-526` puts a shipping decision in
code rather than in prose and then refuses to ship, on a leave-one-season-out coverage of 0.8571
against a 0.95 nominal level over 28 bucket-season pairs
(`Back-End/artifacts/20261118T162425Z_c08071d/probability_intervals.json`, `verdict`). The replay
harness is the best statistical engineering in the repository: the clean run at
`Back-End/reports/serve_replay_20261118T162425Z_c08071d_20261118T180102Z.json` measures the server
and the training path agreeing to a maximum probability gap of 1.43e-8 over 60 stratified games,
with a paired standard error, a finite-population correction, a 4,000-draw bootstrap interval, a
minimum detectable effect and a sample-size table, plus an empirical leak proof that mutilates every
post-cutoff row and requires the reconstructed bundle to come back byte identical.
`Back-End/tests/test_docs_truth.py:98-229` pins the README's figures to the bundle, and it works:
the refit commit updated README because that test forced it.

What holds the grade down is that every one of my five round 1 "raise it by 1" items except the data
fingerprint is untouched, and the two I called Urgent are still live on the surfaces that matter.
`Front-End/src/components/ModelHonestyPanel.js:74-76` still reads "Measured on 4,913 games from
seasons the model never saw during training or tuning, scored once", and
`Front-End/src/components/ModelHonestyPanel.js:161-164` still renders the chip "trained 2000-2024"
from the same payload. The served weights were fitted through 2024
(`Back-End/artifacts/20261118T162425Z_c08071d/metadata.json`, `train_window.to_season: 2024`), so
all 4,913 holdout games are in-sample for them. README.md:42-45 now says this plainly and correctly.
The product does not. `Back-End/nba/train/run_training.py:201` is still
`def main(open_holdout: bool = True)`, there is still no ledger under `Back-End/artifacts/`, and
four bundles now carry a `holdout` block rather than three. The acceptance gate at
`Back-End/nba/config.py:104-106` still says "the model must clear these to ship" while
`Back-End/nba/train/run_training.py:235-243` only prints `ok_ll` and `ok_acc` and raises on nothing
but `beats_elo`; the model still fails the log-loss gate and still ships. No metric in
`metrics.json` carries a standard error, an interval or a dispersion figure, and
`Back-End/nba/train/train.py:100-108` (`summarize`, the only function in the training package that
computes `log_loss_sd`) is still dead code.

And the project's own tools now refute the project's own headline. Feeding the two holdout
`metrics.json` files to `Back-End/nba/experiments/paired.py`, the refit's paired per-season delta is
log loss -0.00033 (SE 0.00027, t -1.22, 2 seasons better and 2 worse) and ECE -0.00290 (SE 0.00208,
t -1.39). By `paired.verdict`'s own two-standard-error rule both are "inside the noise". Commit
`881b498` says "Calibration is the real gain, ECE down 19 percent". That claim does not survive the
test the same repository shipped two batches later.

I am not grading on effort, and I am not rounding up for the volume of work. Nineteen agents built
good instruments and pointed almost none of them at the numbers this project prints.

### What would raise this by 1 point

1. `Back-End/nba/train/run_training.py:309-314` writes `"holdout_describes_artifact": false` and
   `"artifact_fit_seasons": [2000, 2024]` into `metrics.json`; `Back-End/api/app.py:1037-1039` and
   `:1326-1328` pass it through; `Front-End/src/components/ModelHonestyPanel.js:74-76` branches on it
   and stops claiming the served build never saw those seasons. README.md:42-45 already has the
   correct wording to copy.
2. `Back-End/nba/train/run_training.py:201` defaults `open_holdout` to `False` and requires an
   explicit flag; `Back-End/scripts/refresh_state.py:98` passes `open_holdout=False`; an append-only
   `Back-End/artifacts/holdout_runs.jsonl` records every opening. Then correct the four places that
   say "once": `Back-End/nba/config.py:100`, README.md:26, START_HERE.md:5-6 and
   `Front-End/src/components/ModelHonestyPanel.js:76`, to the statement the protocol actually
   supports, which is the one `track_record.json` already uses.
3. `Back-End/nba/config.py:104` either becomes binding at
   `Back-End/nba/train/run_training.py:235-240` or the constants are renamed to
   `TARGET_HOLDOUT_LOGLOSS` and `TARGET_HOLDOUT_ACCURACY` and the docstring is corrected.
4. `metrics.json` carries a season-level standard error for holdout log loss, Brier and accuracy, and
   the honesty panel prints at least the log loss figure with its spread. The arithmetic already
   exists at `Back-End/nba/train/train.py:100-108` and
   `Back-End/nba/experiments/paired.py:48-54`; nothing calls either on the holdout rows.
5. `docs/REBUILD_NOTES.md:201-224` and `:266-275` are brought back into agreement with
   `Back-End/artifacts/CURRENT`, and a test pins them the way `test_docs_truth.py` pins README.

### What would raise this by 3 points

1. A measured estimate for the recipe that is actually served: trained through `last-1` and
   Platt-calibrated on a partial `last`. Nothing in the repository measures this. The walk-forward
   folds calibrate on a complete prior season (`Back-End/nba/train/train.py:77`), the final fit
   calibrates on season 2025 as of 2025-12-07
   (`Back-End/nba/train/run_training.py:255-256`), and `metadata.json` does not even record how many
   games that was. The shipped ECE of 0.0120 is not an estimate of the shipped calibrator.
2. The continuity ablation run from code rather than asserted. `Back-End/api/app.py:1303-1305` tells
   every user "Rotation continuity was measured and found to add nothing beyond availability" and
   `Back-End/nba/train/run_training.py:334` writes the number into every artifact. Nothing computes
   it. `Back-End/nba/features/spec.py:169-170` takes `with_continuity=True` and
   `Back-End/nba/experiments/harness.py` plus `paired.py` would turn it into a two-line sweep.
3. A Platt-calibrated Elo baseline, so the only enforced gate is judged fairly. `elo_p` at
   `Back-End/nba/train/train.py:91` is still the bare logistic of the rating difference, with holdout
   ECE 0.0278 against the model's 0.0120, and the claimed 0.0100 log-loss edge still bundles nine
   features with a calibration step the baseline is denied.
4. A protocol test file. There is still no test that `tr`, `cal` and `te` are disjoint in
   `walk_forward`, no test that `config.HOLDOUT_SEASONS` is absent from any evaluated fold's training
   mask, no comparison of the hand-rolled `Back-End/nba/train/evaluate.py:27-61` against
   scikit-learn, and no test that the promoted bundle's `train_window` either excludes the holdout or
   carries the flag from item 1 above.
5. The leakage controls run in CI. `Back-End/tests/test_no_leakage.py:13-14` gates all five on
   `data/interim/team_games.pkl`, which is not in git, so `.github/workflows/ci.yml:57-66` records
   them among the 18 expected skips. The Elo pre-game recomputation, the constancy detector
   validation and the permutation control execute only on a machine with the OneDrive data.
6. Per-game backtest artifacts in the promoted bundle, so the tier table and the biggest misses the
   front door advertises actually exist (see Regressions).

## Round 1 findings, re-checked

Severities below are the round 1 severities as the independent skeptic left them, not my originals.

| # | Finding (round 1 section) | Verdict | Evidence |
|---|---|---|---|
| U1 | Headline metrics do not describe the served artifact; the UI says the opposite. Narrowed by the skeptic to: the sentence in the honesty panel is false as written about the build whose `build_id` is printed below it. Should-fix. | **Partly** | Docs fixed: README.md:42-45 now reads "Holdout games are therefore in-sample for the final weights: the holdout numbers estimate the recipe, measured walk-forward, not that particular fit", and START_HERE.md:11-13 says the same. The narrowed defect is OPEN: `Front-End/src/components/ModelHonestyPanel.js:74-76` still says "seasons the model never saw during training or tuning, scored once" and `:161-164` still renders "trained 2000-2024". `metrics.json` top keys are `validation, validation_elo, validation_per_season, holdout, holdout_elo, holdout_per_season` with no overlap flag; `Back-End/api/app.py:1037-1039` and `:1326-1328` still ship the bare block. |
| U2 | "Scored once" is false; the holdout was opened at least three times. Narrowed: count right, cause and blast radius wrong; fix is a default flip plus a ledger, not a threading pin. Should-fix. | **Open, and worse** | `Back-End/nba/train/run_training.py:201` is still `def main(open_holdout: bool = True)`. No `--open-holdout` argument anywhere in that file. `ls Back-End/artifacts/*.jsonl` returns nothing. Four bundles now carry a `holdout` block: `20260908T201405Z` (0.6176/0.6607/0.0146), `20260908T201448Z` (identical), `20260908T202607Z` (0.6176/0.6609/0.0148), `20261118T162425Z` (0.6173/0.6609/0.0120). `Back-End/scripts/refresh_state.py:96-98` still calls `run_training.main()` with the default under `if train:`. |
| S1 | The acceptance gate is not a gate, and its margin is smaller than the noise. | **Partly** | Gate still advisory: `Back-End/nba/config.py:104` still reads "the model must clear these to ship"; `Back-End/nba/train/run_training.py:235-240` prints `ok_ll` and `ok_acc` and `:241-243` raises only on `beats_elo`. The honesty half improved: README.md:49-50 now states the miss and that it was not retuned. The noise half is untouched: the miss is 0.0023 against a per-game standard error I recompute at 0.00488 from the shipped reliability table and a season-level standard error of the mean of 0.0102 (per-season log losses 0.6249, 0.6421, 0.6049, 0.5970). No interval is stored anywhere. |
| S2 | The gate value traces back to a measurement that already included the holdout seasons. | **Open** | `docs/REBUILD_NOTES.md:115-116` still records the ladder as "walk-forward, 12 test seasons 2013-2024, n=14,237" and `:130` still sets "Ship target: ... logloss 0.605-0.615" from it, with no note that the band is therefore a sanity band rather than an independent pre-registration. README.md:49 calls 0.615 "the pre-registered gate". No `preregistration.json` under `Back-End/artifacts/`. |
| S3 | The shipped model's calibrator is a kind no evaluated fold ever used. | **Open** | `Back-End/nba/train/run_training.py:255-258` still calibrates on `ssn == last` behind a bare `cal.sum() < 200`, and `Back-End/nba/train/train.py:49` still silently sets `platt = None` below 51 rows with no recorded field. `metadata.json` records `calibration_season: 2025` and `state_as_of: 2025-12-07` but still no `calibration_n` and no partial-season flag, so a reader still cannot tell how thin it was. |
| S4 | The raw-Elo baseline is uncalibrated while the model is calibrated, so the edge is confounded. | **Open** | `Back-End/nba/train/train.py:91` still appends `d.loc[te, "elo_p"]`, the bare logistic from `Back-End/nba/features/elo.py`. `Back-End/nba/train/run_training.py:226-230` still prints a two-rung ladder with no fitted or calibrated Elo variant. Shipped holdout ECE: model 0.0120, `holdout_elo` 0.0278. The 0.0100 gap is still confounded, and `beats_elo` is still the only condition that raises. |
| S5 | No ablation or paired-test code exists for the feature decisions the project cites. | **Partly** | Machinery now exists and is good: `Back-End/nba/experiments/paired.py:56-123` (paired per-season delta, SE, t, verdict), `:126-145` (selection discount), `Back-End/nba/experiments/sweeps.py:129-249` (four sweeps), `Back-End/nba/experiments/guard.py` (holdout closed). The specific claim is still unreproducible: `Back-End/nba/train/run_training.py:334` still hardcodes "rotation continuity was measured and DROPPED: paired delta -0.00013 logloss (SE 0.00013)" into every bundle, `Back-End/api/app.py:1303-1305` still shows it to users, and a grep for `continuity` across `Back-End/nba/experiments/` finds it only in the input-column lists, never as a sweep variant. |
| S6 | Rows are dropped silently during matrix construction and the drop is never measured. | **Open** | `Back-End/nba/features/assemble.py:141-151` still returns only `(X, keep)` with no counter, no reason breakdown and no log line. `Back-End/nba/train/run_training.py:248-249` and `Back-End/nba/train/train.py:67-69` still discard that information. Season 2024 still holds 1,223 games against 1,230 for the other three, so the same seven games are still missing with no recorded reason. `assemble.py:45-46` still converts `AttributeError` into NaN, which for the six `IMPUTE_PRIOR` features becomes a silent 0.0 at `:53-54`. |
| S7 | No test covers the split logic, the metric implementations, or the holdout boundary. | **Partly** | Big improvements elsewhere: 537 collected, 532 executed, 5 skipped, 0 failed. New protocol tests do exist, but for the experiments package, not the trainer: `Back-End/tests/test_experiments.py:49-65` asserts the holdout guard and `Back-End/tests/test_track_record.py:338-344` pins the 500-row fold rule. Still absent: any disjointness assertion on `tr`/`cal`/`te`, any assertion that `config.HOLDOUT_SEASONS` is outside an evaluated training mask, any comparison of `evaluate.auc`/`reliability` against a reference (grep for `roc_auc_score` across `Back-End/tests/` finds nothing), and any check on the promoted bundle's `train_window`. `Back-End/nba/train/leakcheck.py:38` (`as_of_violations`) is still called from nowhere. |
| N1 | ECE is a single four-decimal number that averages away the error in the bin that matters most. | **Partly** | Addressed in new code, absent from the shipped bundle. `Back-End/nba/evaluate/binning.py` gives equal-count bins, `Back-End/nba/evaluate/wilson.py` gives per-bin Wilson intervals and a bias z, `Back-End/nba/evaluate/track_record.py:97,173` give equal-count calibration and a Spiegelhalter z. But `Back-End/nba/train/evaluate.py:46-61` is byte-for-byte the round 1 equal-width implementation with no maximum calibration error, and the promoted `track_record.json` reports `calibration.strategy: "equal_width_from_metrics"` with `spiegelhalter_z: null`. The UI improved honestly: `ModelHonestyPanel.js:51-54` names the worst range, and `Front-End/src/lib/reliability.js:121-126` correctly excludes bins under 200 games from that pick, so it reports the [0.5, 0.6) bin and not the five-game tail. |
| N2 | The live confidence tier is anchored to a 2021-2024 base rate. | **Mostly fixed** | `Back-End/api/app.py:524-542` now derives the tier from the favoured side's probability alone, and `:1362` gates `is_toss_up` on distance from 0.5. The stale rate survives only as a labelled number: `Back-End/api/app.py:545-556` calls it "always-pick-home holdout rate" with no adjective. Residual: `Back-End/api/app.py:1257` still sources `fold_base` from the holdout block and `:1366` still publishes `edge_over_baseline` against it, unlabelled by season. |
| N3 | `summarize` computes the per-season dispersion and is never called. | **Open** | `Back-End/nba/train/train.py:100-108` is unchanged. A grep for `summarize` and `log_loss_sd` across `Back-End/nba`, `Back-End/tests` and `docs` finds the definition and my round 1 report, and no caller. The 0.0203 season-level standard deviation is still computable and still never computed. |
| N4 | Folds can be skipped silently. | **Partly** | `Back-End/nba/train/train.py:79-80` still `continue`s with no warning and no record, and the returned summary still has no `seasons_requested`/`seasons_scored`. The rule is at least now mirrored and tested outside the trainer: `Back-End/nba/evaluate/backtest.py` `walk_forward_index` and `Back-End/tests/test_track_record.py:338-344`. |
| N5 | The Elo block is not marked UNSWEPT although the notes say it was never tuned. | **Fixed, and better than asked** | `Back-End/nba/config.py:26-33` now carries "SWEPT 2026-11-18 on the validation block, 20 configurations, no change", with the two findings that survived. The shrinkage block got the same treatment at `:41-45`, and `:48-63` corrects the `LEAGUE_GS36` comment defect rather than the constant. Caveat in Nice to fix below: the report behind these comments is not in the repository. |
| N6 | A stale comment points at a feature that no longer exists. | **Open** | `Back-End/tests/test_no_leakage.py:72-74` still reads "Include playoff classes: is_playoff is by construction constant within a regular-season-only slice", and `is_playoff` is still not in the shipped spec. The widened 2010-onward slice at `:74` is still unexplained. |
| I1 | Make the permutation control test what readers think it tests. | **Open** | `Back-End/tests/test_no_leakage.py:97-118` is unchanged: labels are still permuted on the already-built frame at `:108-112`, so every outcome-derived feature still carries true-outcome information. No second control rebuilds Elo, rest, rotation and form from permuted outcomes. The docstring at `:98` still invites the stronger reading, and the 0.005 tolerance at `:117` is still a literal. |
| I2 | Bind every artifact to the code, config and data that produced it. | **Partly** | The data third is done well: `Back-End/nba/train/run_training.py:83-151` builds a per-input-file fingerprint (size, mtime, row count, SHA-256, delta overlay), `Back-End/nba/api/bundle.py:213` reads it back at load, and `Back-End/tests/test_data_fingerprint.py` pins the pair together. The code and config thirds are not: `metadata.json` still has no `git_commit`, no `dirty` flag, no `config_sha256` and no training-time library versions, and `_bundle_id` at `run_training.py:28-31` still hashes only `spec.names` and `n_games`, which is why two 2026-09-08 bundles still share the suffix `c08071d`. `model.json`'s `payload.provenance` does record `sklearn_version 1.9.0` and `numpy_version 2.5.3`, but those are the pickle converter's versions, not the fit's. |
| I3 | Keep the recency weighting convention identical between the evaluated folds and the shipped fit. | **Open** | `Back-End/nba/train/train.py:82` still anchors at `s - 1`. `Back-End/nba/train/run_training.py:259` still anchors at `last` in both branches, while `:258` moves `tr` back to `last - 2` in the fallback. The fallback therefore still scales the whole weight vector by 0.891, which with a fixed `C` is equivalent to about 11 percent more regularisation than any evaluated fold. The current build took the normal branch (`calibration_season: 2025`), so the shipped artifact is unaffected today; the branch that fires on an early-season refresh is still wrong. |
| I4 | Extend the fail-fast bundle contract to catch a degenerate serving state. | **Mostly fixed** | Better than my proposal, and at request time rather than by sampling: `Back-End/api/app.py:186` declares `ROSTER_NUMERIC_FIELDS = ("talent", "pm_weighted", "avail_share", "n_rot", "hhi")` and `:772-775` refuses the request when any is non-finite, so the all-NaN-talent state I described now returns a typed error instead of six flat bars. `Back-End/api/app.py:860-933` adds a real prediction probe with five named checks, `:973-1019` publishes `model_can_predict` and serves 503 on failure, and `:308-353` runs it at startup. Residual hole in Should fix: `std_net` is not in that tuple. |
| I5 | Disclose imputation in the prediction response. | **Open** | `Back-End/nba/features/assemble.py:32-60` still returns a bare array with no imputed-name list. A grep across `Back-End/api/app.py` finds no `imputed` field in the payload, and `metrics.json` has no imputation stratum. The adjacent gap was addressed differently and well: `Back-End/api/app.py:559-649` reports per-feature standardised distance from the training mean and flips `calibrated` to false past 4 sigma. |
| A1 | New: a prequential estimate for the recipe the artifact actually uses. | **Partly, different object** | `Back-End/nba/replay/harness.py` and the two reports under `Back-End/reports/` replay the SERVE path against the TRAINING path on 60 stratified holdout games, and the report says in its own `what_this_measures` field that it "is a train/serve agreement metric and not a measure of how well the model predicts basketball". That is a different and genuinely valuable thing. The prequential number for the shipped recipe, trained through `last-1` and calibrated on a partial `last`, still does not exist. |
| A2 | New: a probability interval that is validated before it is drawn. | **Fixed, as a negative result** | `Back-End/nba/evaluate/intervals.py` builds bucket statements rather than bands on the estimate (`:69-77`), centres each on the realized rate so bucket bias is already inside it (`:21-24`), widens by between-season dispersion in quadrature, measures leave-one-season-out coverage, and `:446-526` refuses to ship below a 0.90 floor. The promoted artifact records `decision: "neither"`, `render_interval_in_ui: false`, measured coverage 0.8571 over 28 pairs, `wilson_only` 0.5357 and `realization_widened` 1.0. This is exactly what I asked for, including the gate. One caveat in Should fix about what it was measured on. |
| A3 | New: a drift monitor on the live feature distribution. | **Partly** | `Back-End/api/app.py:559-600` computes the standardised distance of every served feature from its training mean, `:603-649` labels the answer when any exceeds 4 sigma, and `Front-End/src/components/ModelHonestyPanel.js:79-85` says the panel's figures do not describe an extrapolated prediction. That is the per-request half. The league-level half is absent: nothing compares the live state across all matchups against the training distribution, and `/api/health` (`app.py:990-1007`) publishes no feature-distribution statistic and no NaN share. |
| A4 | New: a per-season and per-stratum breakdown in the honesty panel. | **Fixed for per-season** | `Back-End/nba/evaluate/track_record.py` emits `per_season` rows and the promoted `track_record.json` carries all four holdout seasons with accuracy, log loss, Brier, Brier skill, AUC and the season's own always-home rate, plus a Wilson interval on pooled accuracy (0.6475 to 0.6740), which is the first uncertainty figure shipped anywhere in this project. `Front-End/src/components/TrackRecordPanel.js` renders it. Strata (favourite versus underdog, back-to-back versus rested, early season versus late) are still absent, and so is the tier table, for the reason in Regressions. |

## Regressions

### `docs/REBUILD_NOTES.md` now contradicts the bundle it claims to quote, and sends a reader to redo finished work

- Where: `docs/REBUILD_NOTES.md:201-224` and `docs/REBUILD_NOTES.md:266-275`, against
  `Back-End/artifacts/CURRENT` and `Back-End/nba/config.py:26-45`
- What and why: this is the project's measurement log, the one document a future maintainer opens to
  learn what has been measured and what has not. It is now wrong in five ways, all introduced
  between the rounds. `:203` reads "Source: build `20260908T202607Z_c08071d`, the bundle named by
  `Back-End/artifacts/CURRENT`. Figures re-read from its `metrics.json` on 2026-11-18." `CURRENT`
  contains `20261118T162425Z_c08071d`. `:210` carries the pre-refit row, log loss 0.6176, Brier
  0.2145, AUC 0.7081, ECE 0.0148, against the promoted 0.6173, 0.2144, 0.7086, 0.0120. `:220-224`
  says "Log loss 0.6176 misses the <=0.615 gate by 0.0026" and "the validation block reads 0.6078";
  the current figures are 0.6173, 0.0023 and 0.6074, and README.md:49 has them right. `:260` says
  "31 tests pass" against a measured 532 executed. Worst, `:268-272` lists as "Still open" the three
  pieces of work batch 4 completed, naming the Elo sweep, the shrinkage sweep and the interaction
  terms, while `Back-End/nba/config.py:26` and `:41` record all three as SWEPT on 2026-11-18 with
  the conclusion that nothing should change; and `:274-275` says "No 80% probability interval yet.
  The honest construction is the empirical spread of holdout outcomes per predicted-probability bin;
  it must be built and validated before the UI draws one", which is precisely the construction that
  `Back-End/nba/evaluate/intervals.py` built, measured at 0.8571 coverage and refused. A reader
  following this file would reopen the holdout to redo a sweep that said change nothing, and would
  build an interval the project has already decided not to ship.
  The mechanism is clear from git: `git log -3 -- docs/REBUILD_NOTES.md` shows the last touch is
  `603b012` from batch 1, while `git show --stat 881b498` shows the refit updated README.md and
  START_HERE.md and nothing else in docs. README is covered by
  `Back-End/tests/test_docs_truth.py`; REBUILD_NOTES is covered by nothing. The file even carries a
  dated "Correction, 2026-11-18" at `:212-215` about a stale Brier figure, so someone corrected this
  table hours before the refit obsoleted it again.
- Fix: rewrite `:201-224` from `Back-End/artifacts/CURRENT` the way README.md:24-45 already is;
  delete the three completed items from `:266-275` and replace them with one line pointing at
  `Back-End/nba/config.py:26-63` and the refused interval verdict; correct `:260`. Then extend
  `Back-End/tests/test_docs_truth.py` to parse the `:206-210` table the same way it parses README's,
  so this cannot drift a third time, and add an assertion that any build id named in that file is
  the one in `CURRENT`.

### The promoted bundle's backtest artifacts are aggregate reconstructions, and the front door advertises the parts that are missing

- Where: `Back-End/artifacts/20261118T162425Z_c08071d/track_record.json`
  (`segments[].source: "reliability_tables"`), against README.md:11-13 and START_HERE.md:82-84
- What and why: `README.md:12` promises "a backtest record by strength label" and
  `START_HERE.md:83` promises "the backtest record by strength label including its biggest misses".
  In the promoted artifact, the holdout segment reports `by_tier.available: false` with the reason
  "this segment was rebuilt from the aggregates in metrics.json, which hold no per-game probability,
  outcome, team or date", `biggest_misses.available: false`, `trailing_windows: []`,
  `date_range: {first: null, last: null}`, `overall.spiegelhalter_z: null` and
  `calibration.strategy: "equal_width_from_metrics"`. The same is true of
  `probability_intervals.json`, whose `provenance.rebuilt_from` is "metrics.json holdout_per_season
  reliability tables". The cause is ordering: `metrics.json` is dated 11:24 and both backtest files
  12:12, so the promoted build was trained by `881b498` before the `nba.evaluate` package existed
  and the artifacts were reconstructed afterwards by `python -m nba.evaluate`. The front end degrades
  honestly (`Front-End/src/lib/trackRecord.js:126-135` yields an empty tier list from that shape and
  `Front-End/src/components/TrackRecordPanel.js:134` hides the section), so nothing renders garbage.
  What is wrong is that the two front-door documents describe a feature the shipped bundle cannot
  serve, and `Back-End/tests/test_docs_truth.py` checks only the numeric table, so nothing catches
  it. There is a real tension underneath that deserves naming rather than papering over: the per-game
  holdout track record can only come from `Back-End/nba/train/run_training.py:356-359`, which gets
  `yh` and `ph` from the holdout pass, so producing it means a fifth holdout opening.
- Fix: cheapest honest option, soften README.md:12 and START_HERE.md:83 to the validation segment, or
  say that the strength-label table is available for the validation block and not for the promoted
  holdout. Better option, have `run_training` persist `yh`, `ph` and the game index alongside
  `metrics.json` under `open_holdout`, so the per-game artifacts can be rebuilt forever without
  rescoring. Either way, add an assertion to `test_docs_truth.py` that every capability the two
  documents name is `available: true` in the promoted `track_record.json`.

### `python -m nba.evaluate` can silently downgrade a richer artifact

- Where: `Back-End/nba/evaluate/__main__.py:53-58`
- What and why: the module docstring at `:1-14` is explicit that this entry point is "for the other
  case: a build that was trained before this package existed", and that it labels its output
  `source: "reliability_tables"` "because that is all it had". Nothing enforces it.
  `artifacts.write_json(out, artifacts.TRACK_RECORD_FILENAME, track)` at `:55-58` overwrites
  unconditionally, so running the command on a build that already carries the per-game track record
  replaces it with the aggregate reconstruction, losing the tier table, the biggest misses, the
  trailing windows, the date range and the Spiegelhalter z. The docstring's reassurance at `:13-14`
  ("It never touches `model.pkl`, `metrics.json`, `metadata.json` or the CURRENT pointer. It writes
  exactly two new files") is what makes this easy to run by mistake: the two files it writes are not
  always new.
- Fix: read any existing `track_record.json` first and refuse when its `segments[].source` is not
  `reliability_tables`, unless an explicit `--overwrite-richer` flag is given, and name in the
  refusal what would be lost. One assertion in `Back-End/tests/test_track_record.py`.

### Not a regression, recorded so the next reviewer does not chase it

The b2b train/serve divergence in
`Back-End/reports/serve_replay_20261118T162425Z_c08071d_20261118T180138Z.json` is deliberate. That
run has `status: "ok_with_planted_defect"` and `planted_defect.name: "rest_placeholder"`, so its
`attribution.dominant_feature: "D_b2b"` at an 83 percent share and its 0.0796 worst-game probability
gap describe the reinjected F1 defect, not the build. The clean run is the `180102Z` file, and it
measures a maximum absolute probability gap of 1.43e-8 over the same 60 games.

## What I looked at

Read in full: `Back-End/nba/train/run_training.py`, `Back-End/nba/train/train.py`,
`Back-End/nba/train/evaluate.py`, `Back-End/nba/config.py`, `Back-End/nba/experiments/guard.py`,
`Back-End/nba/experiments/paired.py`, `Back-End/nba/evaluate/__main__.py`,
`Back-End/tests/test_no_leakage.py`, `Back-End/tests/test_serving_parity_golden.py`,
`Front-End/src/components/ModelHonestyPanel.js`, `Front-End/src/lib/trackRecord.js:90-214`,
`Front-End/src/lib/reliability.js:109-128`, `.github/workflows/ci.yml:46-122`,
`Back-End/scripts/refresh_state.py:86-100`.

Read in part: `Back-End/nba/evaluate/intervals.py:1-140,446-526`,
`Back-End/nba/evaluate/track_record.py`, `Back-End/nba/experiments/sweeps.py:91-250,415-460`,
`Back-End/nba/features/assemble.py:20-60,141-151`, `Back-End/api/app.py:146-200,301-660,746-1046`
and `:1250-1410`, `Back-End/nba/api/bundle.py` (the validation and fingerprint sections),
`Back-End/tests/test_docs_truth.py`, `README.md`, `START_HERE.md`, `docs/REBUILD_NOTES.md:108-275`.

Artifacts parsed: all five bundles under `Back-End/artifacts/`, comparing `metrics.json`,
`metadata.json`, `model.json`, `track_record.json` and `probability_intervals.json`; both serve
replay reports under `Back-End/reports/`; `git show --stat` on `881b498` and
`git log -- docs/REBUILD_NOTES.md README.md`.

Ran and measured:
- `Back-End\.venv\Scripts\python.exe -m pytest Back-End/tests/ -q`: 537 collected, 532 executed, 532
  passed, 0 failed, 5 skipped (0.9 percent), all five on "no complete pickled bundle under
  artifacts/CURRENT", in 350.70s. The grouped skip report at the end is accurate and useful.
- Verified `model.json`'s nine coefficients, intercept, scaler mean and scaler scale against
  `metadata.json` to full float64 precision. They agree exactly, so the text bundle serves the
  weights the metadata describes.
- Recomputed the per-game sampling standard error of the pooled holdout log loss from the shipped
  reliability table at 0.00488, and the season-level standard error of the mean at 0.0102.
- Fed the old and new holdout per-season rows to `Back-End/nba/experiments/paired.py` (the project's
  own tool) to grade the refit: log loss -0.00033 (SE 0.00027, t -1.22, inside the noise), ECE
  -0.00290 (SE 0.00208, t -1.39, inside the noise), accuracy +0.00000 (inside the noise), Brier
  -0.00017 (SE 0.00007, t -2.33, better), AUC +0.00055 in all four seasons.
- Recomputed every holdout reliability bin's gap and binomial z, old build against new.
- Traced `readTiers`/`readTier` by hand over the promoted `by_tier` object to confirm the UI yields
  an empty list rather than junk rows.

Deliberately not covered, because other reviewers own them: feature engineering itself, the
narrative and explanation layer, API shape and HTTP semantics beyond what the metrics payload
carries, front-end design and accessibility, data ingest correctness, dependency and supply-chain
posture, and the licensing of the removed logos. I did not run training, the sweeps, the replay
harness or anything that writes to `data/` or `artifacts/`. I did not start the Flask server, so
every API claim is from reading `Back-End/api/app.py`.

## Strengths

### The holdout guard is the best protocol addition this project has made

- Where: `Back-End/nba/experiments/guard.py:56-100`, `Back-End/tests/test_experiments.py:49-65`
- What and why: a sweep over 45 configurations overfits the block it runs on by construction, and the
  only defence is that the block is expendable. This module makes that structural rather than
  aspirational: `assert_seasons_allowed` refuses any test season that is not in
  `VALIDATION_SEASONS`, which is stricter than "not in the holdout" and correctly also rejects a
  development season used as a test fold; `filter_to_experiment_window` physically drops the rows so
  a holdout game is absent from memory rather than merely unscored; and
  `assert_frame_excludes_holdout` re-checks at the point of use. The docstring at `:6-12` states the
  reason rather than the rule, which is why the three checks are consistent with each other.
- Fix: none. Promote this pattern to the trainer, which is the one place it is still missing.

### The interval work is a correctly executed negative result, with the decision in code

- Where: `Back-End/nba/evaluate/intervals.py:1-34,446-526`, and the promoted
  `probability_intervals.json`
- What and why: the module declines to put a band on the probability at all, for the right reason
  (`:69-77`: the output is already a distribution over a binary outcome, so a band on it is a band on
  an estimate and a reader will read it as a range of scorelines), and substitutes the frequentist
  claim that can be checked. It then centres each bucket on its realized rate rather than its
  predicted mean, so bucket bias is inside the number shown rather than corrected after the fact, and
  it widens by between-season dispersion in quadrature because games in different seasons are not
  exchangeable. `WHAT_COVERAGE_VALIDATES` at `:80-96` states, before the measurement, that the only
  comparator available is one noisy season and that the proxy therefore understates the coverage of a
  long-run claim; the module still treats a failing proxy as disqualifying, which is the conservative
  direction and is the right call. The verdict then refuses, at 0.8571 against a 0.90 floor, and the
  `fallback` block at `:513-526` is careful to say what the descriptive statement does not claim,
  including that "a fourth season falls inside the range of the other three only about half the time
  by construction".
- Fix: none to the reasoning. One caveat about what it was measured on, in Should fix.

### The serve-path replay harness measures a real quantity, with real detectability analysis

- Where: `Back-End/nba/replay/harness.py`, `Back-End/nba/replay/leakguard.py`, and the clean report
  `Back-End/reports/serve_replay_20261118T162425Z_c08071d_20261118T180102Z.json`
- What and why: it states plainly that it is a train/serve agreement metric and not a performance
  claim, which is the distinction most projects get wrong. It reports a paired standard error with a
  finite-population correction alongside a bootstrap interval, so a reader can see the error on the
  difference rather than on either level; it publishes a minimum detectable gap and a sample-size
  table ("0.0030": 1473, "0.0010": 13251); it recommends gating on the mean absolute probability
  difference rather than on log loss because that statistic does not depend on which way an outcome
  fell; it fingerprints the sample so two reports cannot be compared across different draws; and it
  proves the leak guard empirically by mutilating every post-cutoff row and requiring the
  reconstructed bundle payload back byte identical, rather than asserting that the code cuts
  correctly. The clean run measures agreement at a maximum of 1.43e-8 over 60 games with 0 calls
  flipped, and the planted-defect run proves the harness can actually fail.
- Fix: none to the method. Get the reports into the repository (Should fix).

### The sweep conclusion is a refusal, and the config comments record the shape of the response

- Where: `Back-End/nba/config.py:26-33`, `:41-45`, `:48-63`
- What and why: a 45-configuration sweep that concludes "change nothing" is the honest outcome most
  of the time and almost never the reported one. The comments do better than record the verdict: they
  record which knobs are inert and which are load-bearing (HFA moves validation log loss by 0.00002
  because the home term is absorbed by the intercept once `D_elo` is present; `ELO_MOV_EXPONENT` at
  0.0 costs +0.0035 at t +3.79 and both 0.6 and 1.2 measure worse, so 0.8 sits near the optimum of a
  curved response). `:48-63` is the best entry: a reviewer proposed correcting `LEAGUE_GS36` to the
  measured league mean, the sweep measured that direction as the only unambiguously bad one in 45
  configurations, and the resolution was to fix the comment and keep the number, with the measured
  mean stored beside it at `:65` as "the thing LEAGUE_GS36 is NOT".
- Fix: none. Commit the report behind it (Should fix).

### The skip report, and a floor that is a ratchet

- Where: `Back-End/tests/conftest.py:95-162`, `.github/workflows/ci.yml:53-72`
- What and why: "532 executed, 5 skipped, grouped by reason, a skip is not a pass" is the correct
  accounting for a suite half of which is gated on data that is not in git, and
  `NBA_MIN_EXECUTED: "415"` makes a quietly widened gate fail the job. The comment at `:57-66`
  derives the number from a measured clean checkout and states why the gap is eleven rather than
  zero, including that it is smaller than the smallest gated module so any one of them falling behind
  a gate fails rather than shrinking the evidence silently. It also records that the previous floor
  of 100 had stopped being a floor at all.
- Fix: none, except that the leakage controls are on the wrong side of the gate (Should fix).

## Urgent (fix now)

### The honesty panel still makes the one claim it exists to make, and it is still false

- Where: `Front-End/src/components/ModelHonestyPanel.js:74-76` against `:161-164`;
  `Back-End/artifacts/20261118T162425Z_c08071d/metadata.json` `train_window.to_season: 2024`;
  `Back-End/nba/config.py:100`
- What and why: this was my round 1 Urgent item, narrowed by an independent skeptic to exactly this
  sentence in exactly this file, and it is unchanged. The panel says the figures are "Measured on
  4,913 games from seasons the model never saw during training or tuning, scored once", and ninety
  lines later renders a chip reading "trained 2000-2024" from the same payload. The holdout is 2021
  to 2024 (`Back-End/nba/config.py:100`). Both halves cannot be true. The sting in round 2 is that
  the project now knows this and has written the correct sentence down twice: README.md:42-45 says
  "Holdout games are therefore in-sample for the final weights: the holdout numbers estimate the
  recipe, measured walk-forward, not that particular fit", and START_HERE.md:11-13 agrees. So the
  only surface still carrying the defect is the one the review flagged, and the only audience still
  being misled is the user, who does not read README. The second clause is false too: four bundles
  under `Back-End/artifacts/` carry a `holdout` block, so "scored once" is wrong by a count of three
  whatever reading is applied. Nothing is computationally wrong; the numbers in `metrics.json` are
  honestly produced. The sentence wrapped around them is the product claim, and it is not supported.
- Fix: three small changes, unchanged from round 1 because none of them were made. In
  `Back-End/nba/train/run_training.py` after the final fit, compute
  `overlap = set(range(config.TRAIN_FROM_SEASON, int(ssn[tr].max()) + 1)) & set(config.HOLDOUT_SEASONS)`
  and write `"holdout_describes_artifact": not overlap` plus `"artifact_fit_seasons"` into
  `metrics.json` at `:309-314`. Pass it through `Back-End/api/app.py:1037-1039` and `:1326-1328` as
  `holdout.describes_served_model`. Branch on it at
  `Front-End/src/components/ModelHonestyPanel.js:73-77`, using README.md:42-45 as the copy. Keep the
  numbers; they are the best evidence available and they need the right label. Then add a front-end
  test that the panel cannot render the "never saw" wording while `train_window.to_season` is at or
  above `min(HOLDOUT_SEASONS)`, so this cannot survive a fourth round.

### `open_holdout` still defaults to True, there is still no ledger, and the count is now four

- Where: `Back-End/nba/train/run_training.py:201`, `Back-End/scripts/refresh_state.py:96-98`,
  `Back-End/artifacts/` (four bundles with a `holdout` block), README.md:26, START_HERE.md:5-6,
  `Back-End/nba/config.py:100`
- What and why: `def main(open_holdout: bool = True)` means every invocation of
  `python -m nba.train.run_training` opens the holdout, nothing records it, and nothing refuses. The
  four bundles that now carry holdout metrics are the receipt: 0.6176/0.6607/0.0146,
  0.6176/0.6607/0.0146, 0.6176/0.6609/0.0148 and 0.6173/0.6609/0.0120. `refresh_state.py:98` still
  calls `run_training.main()` with the default, so `--train` opens it again. Four documents still say
  it was opened once. The one accurate statement in the whole repository is in the artifact:
  `track_record.json` `protocol.holdout_opened` reads "once, for the whole fix batch", which is both
  true and the right framing. I want to be fair about severity, because the skeptic was right in
  round 1 and is still right: there is positive evidence that no decision was taken against the
  holdout. The refit's own commit message declines to retune on a failed gate, batch 4's sweeps ran
  behind `guard.py` on the validation block only, and the shipped build has the better ECE of the two
  2026-09-08 candidates rather than the better anything-else. The defect is that this is provable
  only by archaeology across five bundle directories, which is exactly what a ledger is for, and that
  the protocol's central guarantee rests on a default that points the wrong way.
- Fix: flip the default at `run_training.py:201` to `False` and require an explicit `--open-holdout`;
  pass `open_holdout=False` from `refresh_state.py:98`; write one line per opening to an append-only
  `Back-End/artifacts/holdout_runs.jsonl` with UTC timestamp, git commit, `config.py` SHA-256,
  `spec.names` and the resulting pooled metrics, and copy it into every bundle; refuse to open when a
  line already exists for a different spec hash unless `--force-reopen` is passed. Then replace
  "once" at `config.py:100`, README.md:26, START_HERE.md:5-6 and `ModelHonestyPanel.js:76` with the
  wording `track_record.json` already uses, which is a claim about decisions rather than about
  invocations.

## Should fix

### The project's headline refit improvement is inside the noise by the project's own test

- Where: `Back-End/artifacts/20261118T162425Z_c08071d/metrics.json` against
  `Back-End/artifacts/20260908T202607Z_c08071d/metrics.json`, graded by
  `Back-End/nba/experiments/paired.py:56-123`; the claim is in commit `881b498` and at
  `docs/REBUILD_NOTES.md` is absent entirely
- What and why: the refit is presented as log loss 0.6176 to 0.6173 and ECE 0.0148 to 0.0120, with
  the commit message concluding "Calibration is the real gain, ECE down 19 percent". I fed the four
  paired per-season rows to the repository's own `paired_delta`, which is the correct test because
  both models scored the same games in the same folds. Log loss: mean delta -0.00033, SE 0.00027, t
  -1.22, two seasons better and two worse, verdict "inside the noise". ECE: mean delta -0.00290, SE
  0.00208, t -1.39, verdict "inside the noise". Accuracy: mean delta exactly 0.00000. Only Brier
  clears two standard errors, at -0.00017 (SE 0.00007, t -2.33). The honest summary of the refit is
  the one the commit message itself gives first, "the headline barely moves", and the ECE sentence
  three lines later contradicts it. This matters beyond tidiness: the refit's real justification is
  that it corrected two features that were measuring the wrong thing, which is a correctness argument
  and does not need a performance claim. Attaching an unsupported one spends the credibility the
  correctness argument earns. The same applies to the worst reliability bin, which the panel now
  surfaces: [0.5, 0.6) moved from a +0.0312 gap at z 1.99 to +0.0272 at z 1.73 on 999 games, which is
  no measurable change in the bin that holds a fifth of the holdout.
- Fix: run `paired_delta` on the two builds' per-season rows inside `run_training` whenever a
  previous build exists, store the result in `metrics.json` as `"paired_vs_previous_build"`, and
  print its verdict in the gate line. Then correct the ECE sentence wherever it is repeated. Separately,
  store a season-level standard error for holdout log loss, Brier, accuracy and ECE, so that the next
  time someone wants to call a 0.0003 move an improvement the number to beat is already on the page.

### Nothing measures the calibrator the product actually serves, and nothing records how thin it is

- Where: `Back-End/nba/train/run_training.py:255-262`, `Back-End/nba/train/train.py:48-53`,
  `Back-End/artifacts/20261118T162425Z_c08071d/metadata.json`
- What and why: unchanged from round 1 and still the deepest unmeasured thing in my lane. Every
  evaluated fold calibrates on a complete prior season of roughly 1,230 games
  (`train.py:77`). The shipped artifact calibrates on season 2025 with `state_as_of 2025-12-07`,
  which is about seven weeks of play, behind a bare `if cal.sum() < 200` at `run_training.py:256`.
  `metadata.json` records `calibration_season: 2025` and still no `calibration_n`, so a reader cannot
  tell whether that was 210 games or 400, and `run_training.py:262` prints the number to a console
  nobody keeps. Below 51 rows `train.py:49` silently leaves `platt = None` and the fold is scored
  uncalibrated with no recorded field. The consequence is specific: the ECE of 0.0120 that
  `ModelHonestyPanel.js:95-96` prints as this model's calibration gap was measured with full-season
  calibrators, so it is not an estimate of the calibrator in the bundle. The replay harness does not
  help, because it scores the same model card on both sides.
- Fix: record `"calibration_n"` and `"calibration_is_partial_season"` in `metadata.json` at
  `run_training.py:316-337`; raise the floor at `:256` to something defensible and make the
  `platt is None` branch at `train.py:48-52` an explicit field in each fold's metrics row. Then add
  one walk-forward variant that truncates each calibration season to the same number of games the
  live one has, and report its ECE as the figure that applies to the served build.

### The acceptance gate is still not a gate, and the model still fails it and ships

- Where: `Back-End/nba/config.py:104-106`, `Back-End/nba/train/run_training.py:235-243` and
  `:365-372`
- What and why: `config.py:104` reads "Acceptance gates (the model must clear these to ship)".
  `run_training.py:238-240` prints PASS or FAIL for `ok_ll` and `ok_acc`; `:241-243` raises only when
  the model fails to beat raw Elo; `:365-372` then promotes `CURRENT` unconditionally. Holdout log
  loss is 0.6173 against `MAX_HOLDOUT_LOGLOSS = 0.615`, so the model fails and ships, for the second
  round running. README.md:49-50 now discloses this, which is a real improvement and the reason this
  is should-fix rather than urgent, but a constant whose docstring says "must" and whose code says
  "note" is a trap for the next person who adds a third gate and assumes it binds. The second half of
  the round 1 finding also stands: the miss of 0.0023 is 0.47 of the per-game standard error I
  recompute at 0.00488 and 0.22 of the season-level standard error of the mean at 0.0102, so the
  four-decimal miss is not a measurement in either direction. And the threshold is still not
  independent of the data it judges: `docs/REBUILD_NOTES.md:115-116` sets the 0.605 to 0.615 band
  from a ladder that spanned test seasons 2013 to 2024, which contains the holdout.
- Fix: either `raise SystemExit` on `not (ok_ll and ok_acc)` and do not promote, or rename the two
  constants to `TARGET_HOLDOUT_*` and correct `config.py:104`. Add the season-level standard error to
  the gate line so the comparison is stated against the interval. State at
  `docs/REBUILD_NOTES.md:130` that the band derives from a 2013 to 2024 ladder and is a sanity band,
  not an independent pre-registration, and for the next model version pre-register from the
  validation block only into a committed `Back-End/artifacts/preregistration.json`.

### The 0.857 coverage verdict was measured on a reconstruction, on buckets the shipping construction would not use

- Where: `Back-End/artifacts/20261118T162425Z_c08071d/probability_intervals.json`
  (`source: "reliability_tables"`, `method.binning.strategy: "fixed_edges_merged"`) against
  `Back-End/nba/evaluate/intervals.py:13-18` and `Back-End/nba/evaluate/binning.py:28`
- What and why: the module's own design says equal-count buckets, "so no bucket is too thin to
  speak" (`intervals.py:17`). The promoted artifact's `method.binning` records
  `strategy: "fixed_edges_merged"` with seven buckets at edges
  `[0.0, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0]`, and `provenance.note` explains honestly that
  equal-count cutting was impossible because "every game in a rebuilt bin carries that bin's mean".
  I believe the coverage number itself is close to exact for these edges, because bucket membership is
  the reliability bins' own membership, and both the Wilson half width and the between-season
  dispersion depend only on counts and rates that the per-season reliability tables carry exactly.
  But the verdict that ships, "neither", is a verdict about a construction nobody intends to ship,
  and the two constants that decide it were sized for a different one: `MIN_COVERAGE_PAIRS = 12` and
  the 0.90 floor are justified at `intervals.py:57-62` against "about 32 pairs", and this run got 28.
  Refusing is the safe direction, so nothing user-facing is wrong today. What is wrong is that the
  project's most prominent negative result is provisional and is not labelled as such anywhere a
  reader will look.
- Fix: add a `verdict.measured_on` field that states the binning strategy and the data source, and
  have `verdict.reason` say in one clause that the equal-count construction has not been measured.
  When the per-game predictions are next persisted (see the Regressions item), re-measure and record
  both.

### The leakage controls never run in CI

- Where: `Back-End/tests/test_no_leakage.py:13-14`, `.github/workflows/ci.yml:57-66`
- What and why: `pytestmark = pytest.mark.skipif(not INTERIM_READY, ...)` gates all five leakage
  tests on `data/interim/team_games.pkl`, which is gitignored. The CI comment at `:59-61` records the
  measured clean-checkout shape as "426 of 444 collected tests executed; the 18 skips are 10 gated on
  the interim pickles, 5 on a pickled bundle that is no longer shipped, and 3 on the raw CSVs". So
  the detector validation against the old leaking artifact, the two-pass constancy check, the Elo
  pre-game recomputation and the permutation control, which are the four checks that stand between
  this project and the defect class it was rebuilt to eliminate, execute only on a machine with the
  OneDrive data. Every other load-bearing guarantee got CI this round. This one did not.
- Fix: commit a small synthetic or sampled spine under `Back-End/tests/fixtures/` that is large
  enough to carry the Elo recomputation at three prefixes and the constancy check over a handful of
  team-seasons, and parametrise the five tests over "fixture" and "real interim", skipping only the
  second. The golden parity fixture at `Back-End/tests/fixtures/serving_parity_golden.json` is the
  precedent, and it works well.

### `std_net` is the one serving field that can go all-NaN and still serve

- Where: `Back-End/api/app.py:186` and `:772-775`, against
  `Back-End/nba/features/spec.py` and `metadata.json` `coefficients.D_std_net: 0.1563`
- What and why: the round 1 improvement item is mostly closed, and well:
  `ROSTER_NUMERIC_FIELDS = ("talent", "pm_weighted", "avail_share", "n_rot", "hhi")` must all be
  finite or `_rotation_problem` refuses the request, so the all-NaN-talent state I described now
  fails loudly. `std_net` is not in that tuple, and nothing else checks it: a grep for `std_net`
  across `Back-End/api/app.py` and `Back-End/nba/api/bundle.py` finds only the three places that
  read it for display and for the feature vector. So a serving state whose team-form layer came back
  empty would impute `D_std_net = 0.0` through
  `Back-End/nba/features/assemble.py:53-54`, which asserts the two teams are equal on
  season-to-date efficiency, and would serve. It would also pass the extrapolation check, because
  0.0 sits 0.012 standard deviations from the fitted mean of -0.0918, and it would pass the health
  probe, which would then publish `model_can_predict: true`. `D_std_net` carries the third largest
  coefficient in the model.
- Fix: add `std_net` to `ROSTER_NUMERIC_FIELDS` at `Back-End/api/app.py:186` if a missing team-form
  row should refuse the request, or, if imputation is the intended behaviour there, record the
  imputed feature names in the response and in `/api/health` so the flat bar is disclosed rather
  than silent. Either way, add a test that constructs a state with no team-form layer and asserts the
  chosen behaviour.

### The continuity claim is still hardcoded, still shown to users, and the harness to compute it now exists

- Where: `Back-End/nba/train/run_training.py:334`, `Back-End/api/app.py:1303-1305`,
  `docs/REBUILD_NOTES.md:228-230`, against `Back-End/nba/features/spec.py:169-170` and
  `Back-End/nba/experiments/`
- What and why: every bundle's `metadata.json` carries "rotation continuity was measured and DROPPED:
  paired delta -0.00013 logloss (SE 0.00013)", and every prediction response tells the user "Rotation
  continuity was measured and found to add nothing beyond availability, so it is not in the model".
  Nothing in the repository computes it. In round 1 that was a gap. In round 2 it is a choice: the
  project built `paired.py`, `harness.py`, `inputs.py` and four sweeps, ran 45 configurations, and did
  not spend two lines on the one ablation whose result it asserts to users.
  `default_spec(with_continuity=True)` exists at `spec.py:169-170` and
  `guard.filter_to_experiment_window` would keep it legal.
- Fix: add the continuity variant to `Back-End/nba/experiments/sweeps.py` as a fifth sweep, write the
  measured paired delta into the report, and have `run_training.py:332-336` derive the note string
  from that file rather than from a literal, so a stale claim cannot survive a code change.

### The measured results that justify the config are not in the repository

- Where: `.gitignore:35` (`Back-End/reports/`), against `Back-End/nba/config.py:26-63` and
  `Back-End/nba/experiments/sweeps.py:419-430`
- What and why: `sweeps.write_report` writes `<stamp>_validation_sweep.json` and `.md` into
  `paths.REPORTS`, and `Back-End/reports/` is gitignored, so `git ls-files Back-End/reports/` returns
  nothing. The same is true of both serve replay reports. The consequence is that the headline
  outputs of batch 4, a 45-configuration sweep concluding "change nothing" and a train/serve
  agreement measured at 1.43e-8, exist in the repository only as prose in `config.py` comments and
  in commit messages. This is the same defect I raised in round 1 about the continuity delta, one
  level up: the evidence cannot be re-read, the per-season deltas behind "+0.0035 at t +3.79" cannot
  be checked, and a future maintainer who wants to revisit `ELO_MOV_EXPONENT` has to rerun an
  eight-season sweep to see a number that was already computed.
- Fix: write both report families into a tracked directory, for example
  `Back-End/artifacts/experiments/` and `Back-End/artifacts/replay/`, or negate them in `.gitignore`
  the way the bundle JSON now is. They are small text files. Then reference the committed path from
  the `config.py` comments, so a reader of the constant can reach the measurement in one hop.

## Nice to fix

### `summarize` is still dead, and the dispersion it computes is still the missing number

- Where: `Back-End/nba/train/train.py:100-108`
- What and why: unchanged from round 1. `log_loss_sd` is the one dispersion figure the training
  package can produce and nothing imports it. Had it been wired in, the 0.0203 season-level standard
  deviation would have sat beside the 0.0023 gate margin from the first run, and the refit's
  "improvement" would have been visibly smaller than one season's noise without anyone needing to do
  the arithmetic by hand.
- Fix: call `summarize(val_rows, "validation")` and `summarize(h_rows, "holdout")` from
  `Back-End/nba/train/run_training.py:309-314`, store both under a `dispersion` key, and print
  `log_loss_mean +/- log_loss_sd` in the gate line at `:238-240`.

### `paired.verdict` hardcodes lower-is-better with no guard

- Where: `Back-End/nba/experiments/paired.py:98-123`
- What and why: `verdict` returns "better" when `mean_delta < -k * se` and "worse" when it exceeds
  `+k * se`, with no direction parameter and no check on the metric. Today the only caller is
  `Back-End/nba/experiments/sweeps.py:106`, which passes `log_loss_by_season`, so nothing is wrong.
  But I hit the trap myself while grading the refit: passing AUC gives mean delta +0.00055 with all
  four seasons improving and a verdict of "worse". A future caller grading accuracy, AUC or Brier
  skill will get a silently inverted conclusion from a function whose output is a word rather than a
  number.
- Fix: add `lower_is_better: bool = True` to `verdict` and to `paired_delta`, carry it into the
  returned dict as `"direction"`, and raise when a caller passes a metric name the module recognises
  as higher-is-better with the default still set. One test per direction.

### The round-trip parity tolerance is a decade looser than its own derivation

- Where: `Back-End/tests/test_train_serve_parity.py:281-302` (as changed by `881b498`)
- What and why: the comment derives the bound properly, "the numerator and denominator each
  accumulate about 15 * 5e-7, which propagates to a few times 1e-8 in the ratio", and records that
  the old bound failed on a real bundle at 1.4e-9. The assertion was then set to `1e-7`, roughly ten
  times the derived bound and seventy times the observed failure. The comment even ends "do not
  simply widen these numbers", which is the right instruction and is slightly at odds with the
  number chosen.
- Fix: set `abs=1e-8` for `hhi` and `avail_share`, which is above the derivation and still an order
  of magnitude tighter, or keep `1e-7` and add one clause saying why the extra decade is wanted.

### The stale `is_playoff` comment is still there

- Where: `Back-End/tests/test_no_leakage.py:72-74`
- What and why: the comment explains the widened 2010-onward slice by reference to `is_playoff`,
  which is not in the shipped spec. The slice is now unexplained, which will confuse the next person
  deciding whether it is safe to narrow.
- Fix: update the comment, or narrow the slice to the regular-season modelling window to match
  `test_new_features_are_not_season_constant` at `:57-58`.

### `edge_over_baseline` is still measured against a four-year-old base rate, unlabelled

- Where: `Back-End/api/app.py:1257` and `:1366`
- What and why: the confidence tier no longer depends on this, which was the substance of the round 1
  finding, and `_baseline_distance` at `:545-556` labels its own figure honestly as the
  "always-pick-home holdout rate". But `edge_over_baseline` at `:1366` is a bare number computed
  against the pooled 2021-2024 rate of 0.553, served for 2025-26 games, with no season label beside
  it. The per-season rates in the shipped `metrics.json` run from 0.5431 to 0.5805, so the choice of
  window moves this quantity by up to 3.7 points.
- Fix: compute the current-season home-win rate in `build_serving_state`, store it in `metadata.json`
  as `"base_rate_current_season"` with its game count, use it when at least 200 games exist and fall
  back to the holdout rate otherwise, and label whichever was used in the payload.

### Rows are still dropped silently, and seven 2024 games are still missing

- Where: `Back-End/nba/features/assemble.py:141-151` and `:45-46`
- What and why: unchanged from round 1 and still latent rather than live, which is why it sits here
  rather than higher. `matrix_from_frame` swallows `FeatureUnavailable` per row and clears a `keep`
  bit, with no counter and no reason. The shipped `holdout_per_season` still shows 1,230, 1,230,
  1,230 and 1,223. Today immaterial; the hazard is that a feature regression affecting early-season
  games or expansion teams would shrink every evaluation set to an easier subset and improve every
  reported number. `:45-46` still turns an `AttributeError` into NaN, so a renamed `TeamState`
  attribute turns a feature into a constant rather than raising.
- Fix: return a third value, a `Counter` of exception messages; print it and store
  `"rows_dropped": {"total", "by_reason", "share"}` plus a per-season breakdown in `metrics.json`;
  fail the build above a committed drop share. Narrow the except at `:45` so `AttributeError`
  propagates.

## New things to add

### A prequential estimate for the recipe that is actually served

- Where: new, alongside `Back-End/nba/train/run_training.py`; the pieces now exist in
  `Back-End/nba/replay/`
- What and why: this was my round 1 top addition and it is still the deepest gap. The fold metrics
  estimate "this recipe trained through s-2 and calibrated on a full season s-1". The served artifact
  is trained through `last-1` and calibrated on a partial `last`. Nobody has measured that, and the
  replay harness explicitly measures something else. What has changed is that the hard part is built:
  `Back-End/nba/replay/reconstruct.py` already rebuilds the serving state as of a cutoff and
  `Back-End/nba/replay/leakguard.py` already proves the cut empirically. A rolling-origin loop that
  refits through date t, Platt-calibrates on the partial season up to t, scores the next two weeks
  and rolls forward would reuse both and would produce the one number that is honest to put in the
  honesty panel.
- Fix: add `Back-End/nba/train/prequential.py` running that loop over the validation seasons at
  two-week steps (the holdout stays closed, by `guard.py`'s rule), report pooled log loss, Brier,
  accuracy and ECE with block-bootstrap intervals, store it as
  `"shipped_recipe_prequential"`, and point `ModelHonestyPanel.js` at it.

### A protocol test file for the trainer

- Where: new, `Back-End/tests/test_protocol.py`
- What and why: `Back-End/tests/test_experiments.py` proves the experiments package cannot read the
  holdout. Nothing proves the equivalent for the trainer, which is the code that actually opens it.
  Five assertions would close the gap, and one of them would have caught the Urgent item above before
  it reached the UI in round 1.
- Fix: assert `tr`, `cal` and `te` are pairwise disjoint in `walk_forward` on a synthetic season
  frame; assert `set(config.HOLDOUT_SEASONS)` is absent from every validation fold's training mask;
  compare `Back-End/nba/train/evaluate.py:27-43` against `sklearn.metrics.roc_auc_score` on a fixed
  seeded sample with heavy ties and `log_loss`/`brier` against their scikit-learn equivalents;
  compare `reliability` against a hand-computed table; and assert that the bundle named by
  `artifacts/CURRENT` either has `train_window.to_season < min(config.HOLDOUT_SEASONS)` or carries
  `holdout_describes_artifact: false`. Also call `Back-End/nba/train/leakcheck.py:38`
  (`as_of_violations`) once over the full training frame and assert zero, so that helper stops being
  dead code for a third round.

### A second permutation control that rebuilds the derived chain

- Where: new, beside `Back-End/tests/test_no_leakage.py:97-118`
- What and why: unchanged from round 1. The existing control permutes labels on the already-built
  frame, so Elo, `std_net`, `pm_weighted` and the talent layer still carry true-outcome information;
  the test bounds only the failure mode where a feature contains its own row's label. It cannot
  detect same-game or future-window contamination, which is the defect the old pipeline actually had.
- Fix: add a control that permutes outcomes on the raw spine and then rebuilds Elo, rest, rotation
  and form from the permuted results, so the whole derived chain is downstream of noise. Keep the
  existing test and tighten both docstrings to say which mode each covers. Make the 0.005 tolerance
  at `:117` a function of fold size.

### A league-level distribution check on the serving state

- Where: new; `Back-End/nba/features/state_store.py` and `Back-End/api/app.py:973-1019` are the hooks
- What and why: the per-request half of this is done and done well (`app.py:559-649`). The
  population half is missing: nothing compares the live serving state as a whole against the fitted
  distribution. If league-wide pace or rotation depth drifts, or a data refresh changes a column's
  units, every individual prediction can still sit inside 4 sigma while the distribution has moved.
  The scaler means and scales in `metadata.json` are frozen at the 2000-2024 fit and are the natural
  reference.
- Fix: at bundle build time store each feature's training mean, standard deviation and 5th, 50th and
  95th percentiles. At serve time compute the same statistics across all 30 by 29 matchups, expose
  the standardised shift per feature and the NaN share of `talent`, `avail_share` and `std_net` on
  `/api/health`, and warn when a feature's live median sits beyond about 1.5 training standard
  deviations from its training median.

## Notes for the next review

1. The single most checkable thing, unchanged from round 1 and still unfixed: open
   `Front-End/src/components/ModelHonestyPanel.js:74-76`. If it still says "seasons the model never
   saw during training or tuning, scored once" while
   `Back-End/artifacts/CURRENT`'s `metadata.json` has `train_window.to_season >= 2021`, the Urgent
   item has not been fixed, whatever else changed. README.md:42-45 has the correct sentence; the fix
   is to copy it.
2. Count the bundles under `Back-End/artifacts/` whose `metrics.json` has a `holdout` key. Round 1:
   3 of 4. Round 2: 4 of 5. If `holdout_runs.jsonl` now exists, read it and compare its count against
   the bundle count and against README.md:26.
3. Grade any claimed improvement with the project's own tool before believing it:
   `Back-End/nba/experiments/paired.py::paired_delta` over the two builds' `holdout_per_season` rows.
   Note the direction trap: it assumes lower is better, so an AUC improvement reads as "worse".
4. Numbers to carry forward. Pooled holdout log loss 0.6173 with a season-level standard error of the
   mean of 0.0102 and a per-game standard error of 0.00488; per-season log losses 0.6249, 0.6421,
   0.6049, 0.5970; accuracy 0.6609 with a Wilson interval of 0.6475 to 0.6740; ECE 0.0120; the worst
   reliability bin still [0.5, 0.6), predicted 0.5514 against observed 0.5786 on 999 games, z 1.73;
   the gate miss 0.0023. The refit against the previous build: log loss -0.00033 (SE 0.00027), ECE
   -0.00290 (SE 0.00208), accuracy 0.00000, Brier -0.00017 (SE 0.00007), AUC +0.00055. Anything
   smaller than about 0.0006 on a paired per-season basis, or 0.010 on a marginal one, is not
   distinguishable on this holdout.
5. `Back-End/nba/train/evaluate.py` is byte-identical to the round 1 version, which I verified exact
   against scikit-learn on 2026-11-17. That verification still stands and need not be redone, but it
   is still unprotected: there is no `test_protocol.py` and no `roc_auc_score` anywhere in
   `Back-End/tests/`. Re-check whether one exists before trusting the hand-rolled metrics after any
   refactor.
6. Read `docs/REBUILD_NOTES.md:201-275` against `Back-End/artifacts/CURRENT` before reading anything
   else in that file. As of this round it names the wrong bundle, carries pre-refit numbers, and lists
   completed work as open.
7. Check whether the promoted `track_record.json` still reports `by_tier.available: false`. If it
   does, README.md:12 and START_HERE.md:83 are still advertising a table the product cannot draw.
8. I did not start the API server. Every claim about `/api/predict`, `/api/model` and `/api/health`
   here is from reading `Back-End/api/app.py`. A reviewer who can run it should check whether any
   served prediction has imputed features and whether anything in the response says so.

---

## Independent verification

A second reviewer, working read only, tried to break each of the five load-bearing claims above.
Method: open every cited line, read the surrounding code, compare commit 4be4a16 against e7412c2 with
`git show` and `git diff` before accepting any claim of newness, and run code in an isolated sandbox
where a claim could be executed. Nothing in the repository was modified except this section.

### Claim 1: the honesty panel still makes the one claim it exists to make, and it is still false

**Verdict: Confirmed.** Severity stands at **urgent**.

Evidence. `Front-End/src/components/ModelHonestyPanel.js:74-75` renders "Measured on {h.n} games from
seasons the model never saw during training or tuning, scored once", where `h` is `meta.holdout` from
the served payload (`:84`). `:161-163` renders the chip `trained ${trained.from_season}-${trained.to_season}`
from `meta.train_window` on the same payload (`:85`).
`Back-End/artifacts/20261118T162425Z_c08071d/metadata.json` gives
`train_window = {from_season: 2000, to_season: 2024, n_games: 30017}`, and
`Back-End/nba/config.py:100` gives `HOLDOUT_SEASONS = (2021, 2022, 2023, 2024)`. The two chips
therefore describe the same 4,913 games as both unseen and trained on. `README.md:43` states the
correct version, "Holdout games are therefore in-sample for the final weights", and `START_HERE.md:13`
agrees, so the reviewer's point that the repository has written the right sentence everywhere except
the one surface a user reads is exact.

Three attempts to break it, all failed. First, the chip could have been computed from something other
than the served bundle: it is not, both values come from `prediction.meta` at `:84-85`. Second, the
API's `limitations` list could carry the in-sample caveat and repair the panel in context: it does
not. `Back-End/api/app.py:1301-1315` lists the injury feed, the lineup data, same-day news, the state
date and the schedule placeholder, and says nothing about the refit. Third, a test could be pinning
the sentence, which would raise the cost of the fix: `grep -rn "scored once" Front-End/src` returns
exactly the one line in the component, so the fix is a one line edit with no test to update.

One sub-clause is weaker than the review states, and I record it so the owner does not treat it as a
second defect. The review says "scored once" is "wrong by a count of three on any reading". Four
bundles do carry a holdout block, and I confirmed their figures: `20260908T201405Z` and
`20260908T201448Z` both read 0.6176/0.6607/0.0146, `20260908T202607Z` reads 0.6176/0.6609/0.0148 and
`20261118T162425Z` reads 0.6173/0.6609/0.0120. So the holdout was scored at least four times. But the
sentence sits beside this build's numbers, and read as "these numbers came from one scoring pass" it
is true. The clause that is unambiguously false is the first one, and that is enough. This is not a
regression: `git show 4be4a16:Front-End/src/components/ModelHonestyPanel.js` carries the identical
sentence at its line 28, so the defect is unchanged from round 1 rather than new.

### Claim 2: `open_holdout` still defaults to True, there is still no ledger, and the count is now four

**Verdict: Confirmed on every code fact. Corrected severity: should fix, not urgent.**

Evidence. `Back-End/nba/train/run_training.py:201` is `def main(open_holdout: bool = True):`, and the
module's only entry point is `if __name__ == "__main__": main()` at the end of the file, with no
argument parsing anywhere, so `python -m nba.train.run_training` opens the holdout with no way to
decline. `:222-243` is the holdout block that default reaches. `Back-End/scripts/refresh_state.py:96-98`
is `if train: from nba.train import run_training; run_training.main()`, so the trainer flag inherits
the default. A grep for `ledger` and `holdout_opened` across the Python sources finds no ledger of any
kind: the only two hits are the string "once, for the whole fix batch" in
`Back-End/nba/evaluate/artifacts.py:140` and its copy in the promoted `track_record.json:31`. Four
documents do still say once: `README.md:26`, `START_HERE.md:5-6`, `Back-End/nba/config.py:100` and the
trainer's own print at `run_training.py:223`. The four bundle figures above are the receipt and match
the review exactly.

Why I lower the severity. I went looking for evidence of an actual tuning decision taken against the
holdout and found the opposite, which is what the reviewer also reports.
`Back-End/nba/experiments/guard.py:1-25` enforces the closure three separate ways for everything in
the experiments package, so batch 4's 45 configuration sweep could not have read a holdout season even
by accident, and `Back-End/tests/test_experiments.py` asserts all three. The shipped 2026-09-08
candidate had the worse of the two ECEs, which is not what selection against the holdout looks like.
And the gate at `run_training.py:236-243` only raises when the model fails to beat raw Elo, so nothing
in the trainer consumes a holdout number to choose anything. The result is a protocol hazard with no
measured contamination behind it, and no number in the repository is invalidated by it. That is should
fix, not fix now. The cheap half is still worth doing in the same sitting: flip the default to False,
require an explicit opt in, and append one line per opening to a tracked file.

### Claim 3: `docs/REBUILD_NOTES.md` now contradicts the bundle it claims to quote

**Verdict: Confirmed, and undercounted. Corrected severity: should fix.**

Evidence, each checked against the live bundle. `docs/REBUILD_NOTES.md:203` names build
`20260908T202607Z_c08071d` as "the bundle named by `Back-End/artifacts/CURRENT`";
`Back-End/artifacts/CURRENT` contains `20261118T162425Z_c08071d`. `:210` carries 0.6176, 0.6609,
0.2145, 0.7081, 0.0148; the promoted `metrics.json` holdout block reads 0.6173, 0.6609, 0.2144,
0.7086, 0.0120. `:220-222` says the gate miss is 0.0026 and validation is 0.6078; I computed 0.6173
less 0.615 as 0.0023 and read validation log loss 0.6074 out of the promoted `metrics.json`, and
`README.md:49` has both right. `:260` says "31 tests pass"; a collect only run of the backend suite
collects 537, and the suite's own skip report prints "Nothing was skipped". `:268-272` lists the Elo
sweep, the shrinkage sweep and the interaction terms as "Still open", and `:274-275` says no
probability interval has been built, while `Back-End/nba/evaluate/intervals.py` built one, measured
0.8571 leave one season out coverage over 28 pairs, and recorded `decision: "neither"` with
`render_interval_in_ui: false` in `probability_intervals.json`.

The mechanism is as described. `git show 4be4a16:docs/REBUILD_NOTES.md` has no metric provenance
paragraph at all, so the one now at `:5-10` was added by `603b012` in batch 1, when `CURRENT` genuinely
was `20260908T202607Z_c08071d` (confirmed by `git show 4be4a16:Back-End/artifacts/CURRENT`). The refit
`881b498` landed at 11:37 the same day and touched only README.md and START_HERE.md in docs. So the
contradiction is genuinely introduced between the rounds. `Back-End/tests/test_docs_truth.py` has
functions for README and START_HERE only, so the review is right that nothing covers this file.

Two corrections, both of which make the finding larger rather than smaller. The review cites
`Back-End/nba/config.py:26` and `:41` as recording all three sweeps; those two lines record the Elo
sweep and the shrinkage sweep only. The interaction sweep lives in
`Back-End/nba/experiments/features.py:1-22` and `:173-188`, which define six named candidates, and its
conclusion is in the `7485e24` commit message, not in `config.py`. Separately, the review stops at
`:201-275` and misses two more stale surfaces: the provenance paragraph at `:5-10` repeats the wrong
build id, and `docs/FUTURE_IMPROVEMENTS.md:15` still lists interaction terms under "Still untested".

One mitigation and one overstated consequence. `:9-10` tells the reader "Anywhere this file and that
bundle's `metrics.json` disagree, the bundle wins", which blunts the numeric table half of the finding
although not the "Still open" half, since no deference clause rescues a to do list. And the stated
consequence, that a reader following this file "would reopen the holdout to redo a sweep", does not
hold: a sweep run through the sanctioned path is a sweep in `nba.experiments`, and `guard.py`
physically drops every row at or after 2021 before a frame reaches it. The wasted work is real; the
holdout exposure is not. Internal documentation with nothing shipped behind it, so should fix.

### Claim 4: the promoted bundle's backtest artifacts are aggregate reconstructions

**Verdict: Confirmed. Corrected severity: should fix.** The proposed cheapest fix does not work.

Evidence, read out of `Back-End/artifacts/20261118T162425Z_c08071d/track_record.json`: the holdout
segment has `source: "reliability_tables"`, `by_tier.available: false`,
`biggest_misses.available: false`, `trailing_windows: []`, `date_range: {first: null, last: null}`,
`overall.spiegelhalter_z: null` and `calibration.strategy: "equal_width_from_metrics"`.
`probability_intervals.json` carries
`provenance.rebuilt_from: "metrics.json holdout_per_season reliability tables"`, with
`not_recoverable` naming the spread of probabilities inside a bin, per game log loss and Brier, and
game identity. `README.md:12` does promise "a backtest record by strength label" and `START_HERE.md:83`
"the backtest record by strength label including its biggest misses".

The ordering account is exact. File times in that directory are `metrics.json` at 11:24:26 and both
backtest files at 12:12:53, and `git log` dates `881b498` (the refit) at 11:37 and `6aa4aa0` (which
adds `Back-End/nba/evaluate/`) at 12:10, and a `git merge-base` ancestry check confirms the refit came
first. So the build was trained before the package that writes the per game record existed.

The front end does degrade honestly, and I checked the mechanism rather than taking it on trust.
`Front-End/src/lib/trackRecord.js:126-135` picks `block.by_tier`, which here is an object, and maps its
keys through `readTier` at `:95-122`; `readTier` returns null unless a label, an `n` and an accuracy are
all present, and none of `available`, `basis`, `bands`, `tiers`, `totals` or `reason` supplies an `n`,
so the list is empty and `Front-End/src/components/TrackRecordPanel.js:134` hides the section.
`Back-End/tests/test_docs_truth.py` has no assertion touching `track_record.json`, so nothing catches
the overclaim.

The correction that matters for the fix. The review says the holdout segment is the unavailable one and
offers, as the cheapest option, softening the two documents "to the validation segment". The validation
segment in that same file is also `source: "reliability_tables"` with `by_tier.available: false` and
`biggest_misses.available: false`. There is no segment in the promoted bundle that can serve a strength
label table, so the cheap fix as written would replace one false sentence with another. The honest
cheap fix is to drop the strength label and biggest misses promises from `README.md:12` and
`START_HERE.md:83` until a build carries them. The reviewer's tension underneath is real and I
confirmed it: the per game path runs at `Back-End/nba/train/run_training.py:356-359`, and `scored`
includes the holdout tuple only when `hold` is set, which happens only under `open_holdout`.

### Claim 5: `python -m nba.evaluate` can silently downgrade a richer artifact

**Verdict: Confirmed, and reproduced. Corrected severity: nice to fix.** It is not a regression.

Evidence. `Back-End/nba/evaluate/__main__.py:25-62` never reads an existing `track_record.json`; it
reads `metrics.json`, calls `artifacts.from_metrics`, then writes through `artifacts.write_json` at
`:53-58`. `Back-End/nba/evaluate/artifacts.py:90-102` is a plain temp then `os.replace`, and the only
check in it is `paths.assert_writable`, which `Back-End/nba/paths.py:48-56` shows refuses writes inside
`data/raw` and `data/processed` only. So there is no overwrite guard, and
`Back-End/nba/evaluate/track_record.py:322` confirms the richer label `source: "per_game"` that would
be lost.

I reproduced it rather than inferring it. In an isolated sandbox directory outside the repository, with
`nba.paths.ARTIFACTS` pointed at that directory and only `metrics.json` and `metadata.json` copied in,
I wrote a `track_record.json` carrying `source: "per_game"`, an available tier table, an available
biggest misses list, a trailing window, a populated date range and a Spiegelhalter z, then called
`nba.evaluate.__main__.main([])`. It printed two "wrote" lines and the interval verdict, returned exit
code 0, and the file afterwards read `source: reliability_tables`, `by_tier.available: False`,
`biggest_misses.available: False`, `trailing_windows: []`, `date_range: {first: None, last: None}` and
`spiegelhalter_z: None`. No warning, no refusal. Nothing was written inside the repository.

Why nice to fix rather than a regression. The whole `Back-End/nba/evaluate/` package is new code added
by `6aa4aa0` between the rounds, so no behaviour got worse; this is a latent footgun in an addition,
not a regression, and listing it under Regressions overstates it. It is also unreachable except by
hand: a grep for `nba.evaluate` across the repository finds no caller in any script, test or CI
workflow, only the module itself and two comments at `run_training.py:353,363` recommending it for
exactly the recovery case the docstring describes, and no bundle in the repository currently carries a
`per_game` record, so today there is nothing to lose. What keeps it worth fixing at all is the recovery
cost: regenerating a per game holdout record means another holdout opening, which is the one thing this
project guards. A read, compare and refuse at `:53`, plus one assertion in
`Back-End/tests/test_track_record.py`, which already checks `seg["source"]` at `:472`, is the whole fix.

### Summary of changes to this review's grading inputs

Nothing here is refuted outright. Two severities come down: claim 2 from urgent to should fix, because
the protocol hazard has no measured contamination behind it and the sweeps that posed the real risk ran
behind an enforced guard; and claim 5 from a regression to a nice to fix hazard in new code, because
nothing regressed and nothing calls it. Claims 1, 3 and 4 survive intact, with claim 3 larger than
written (two further stale surfaces) and claim 4's recommended cheap fix needing to change, because the
validation segment cannot serve the strength label table either.
