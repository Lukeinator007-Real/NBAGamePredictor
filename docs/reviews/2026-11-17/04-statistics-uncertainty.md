# Review 04: Statistics and Uncertainty

Reviewer: Statistician. Commit 4be4a16, branch main. Date 2026-11-17.
Lens: how uncertainty is quantified, how statistical claims are stated, and whether
the product implies more precision than the data supports.

## Grade: 6/10

The measurement protocol is genuinely strong and the metric code is correct. Walk-forward
with one fit per test season, a pre-registered dev/validation/holdout split, a holdout
opened once, Platt fit strictly on the prior season, every fold scored against its own
always-home rate, Brier skill against the fold base rate, a correct tie-averaged AUC, and a
shuffled-label control scored against base-rate entropy rather than a hardcoded constant.
That part is 8-level work. The uncertainty layer is 4-level, and the grade is the average.
There is not one standard error, confidence interval, bootstrap, or interval of any kind in
any tracked `.py` or `.js` file in this repository; I grepped every tracked source file for
`paired|sigma|\bse\b|bootstrap|sqrt|interval|ci_` and the only hits are substring accidents
(`assemble`, `rest.py`) plus one unused `.std()` in `nba/train/train.py:105`. Every
significance claim the project publishes, the "paired SE 0.0012, ~7 sigma" at
`docs/REBUILD_NOTES.md:119`, the "SE 0.0006" at `:152`, the "SE 0.00013" at `:213`, and the
"roughly 5 sigma" shipped to the user at `START_HERE.md:46`, is produced by no code, stored
in no artifact, asserted by no test, and cannot be recomputed because per-game predictions
are never persisted (`nba/train/run_training.py:109-114` stores aggregates only). Worse, the
two user-facing uncertainty devices actively contradict each other: the confidence tier calls
a 58 percent home pick a "Coin flip" and prints "This is essentially a toss-up" beside a
58.0 / 42.0 split bar, while calling a 60 percent away favourite a "Strong edge" and a
70 percent home favourite only a "Clear edge". And the headline calibration number is
reported at a precision it does not possess: I simulated the ECE estimator under perfect
calibration using the shipped bins and occupancies and it returns 0.0145 with sd 0.0039,
so the reported 0.0148 is exactly at the null mean. The model is in fact beautifully
calibrated (Spiegelhalter z = -0.22, p = 0.82 on the holdout, my computation), which makes
it more galling that the UI renders this as "Calibration err 0.0148, lower is better" as if
there were something left to improve. Not higher, because a probability product whose own
confidence label contradicts its own probability, and whose only published significance
figures are unreproducible and mutually inconsistent (5 sigma in one doc, 7 sigma in the
other, for the same measurement), has not finished the statistics. Not lower, because
nothing here is fabricated or leaking: the numbers that exist are honest, correctly computed,
and the one gate the model missed was reported rather than tuned away.

### What would raise this by 1 point
- Make the confidence tier agree with the probability beside it. No state exists in which
  the UI shows a 58/42 split and the words "essentially a toss-up".
- Report every headline metric with an interval. Concretely: accuracy 0.6609 (95 percent CI
  0.6477 to 0.6741), log loss 0.6176 (95 percent CI about 0.6078 to 0.6274), ECE 0.0148
  against a null of 0.0145 (sd 0.0039). Store them in `metrics.json` and render them in
  `ModelHonestyPanel.js`.
- Persist per-game holdout predictions (`game_id, y, p_raw, p_cal, season`) in the bundle so
  any paired comparison can be recomputed by a third party.
- Correct `docs/REBUILD_NOTES.md:200` (Brier 0.2153) to the value in every shipped artifact
  (0.2145), and reconcile `START_HERE.md:46` ("5 sigma") with `REBUILD_NOTES.md:119`
  ("~7 sigma").

### What would raise this by 3 points
- All of the above, plus a season-block bootstrap (`B >= 2000`, resampling whole seasons,
  not games) that produces CIs for log loss, Brier, accuracy, AUC, ECE, and for every one of
  the nine coefficients, written into `metrics.json` and `metadata.json`.
- Replace the single ECE scalar with a rendered reliability diagram using equal-count
  (decile) bins and Wilson intervals, plus the null-ECE reference value, plus a binless
  calibration test (Spiegelhalter z) that has an exact null distribution at this n.
- Ship an empirical bucket interval in place of nothing: for a prediction of p, show the
  holdout bucket it falls in, that bucket's observed rate, its Wilson interval, and its n.
  The exact table to use is in "New things to add" below.
- Re-measure the shipped calibrator. Right now the evaluated pipeline calibrates on a full
  prior season (1,230 games) while the served bundle calibrates on a partial one
  (`calibration_season: 2025`, snapshot ends 2025-12-07, Platt slope a = 1.0836 which
  sharpens rather than tempers). The published ECE does not describe the model that answers
  requests.
- Suppress or explicitly mark any explanation group whose bootstrap coefficient interval
  crosses zero, instead of narrating it as a mechanism.

## What I looked at

Opened and read in full: `Back-End/nba/train/evaluate.py`, `nba/train/train.py`,
`nba/train/run_training.py`, `nba/train/leakcheck.py`, `nba/explain/contributions.py`,
`nba/explain/narrative.py`, `Back-End/api/app.py`, `nba/config.py`,
`nba/features/spec.py`, `Front-End/src/components/ModelHonestyPanel.js`,
`ProbabilitySplitBar.js`, `KeyFactorsPanel.js`, `Front-End/src/App.js`,
`Front-End/src/hooks/usePrediction.js`, `docs/REBUILD_NOTES.md`, `START_HERE.md`,
`README.md`, and the test list plus `tests/test_no_leakage.py:95-118`.

Inspected as data (read only): `Back-End/artifacts/CURRENT`, and `metrics.json` plus
`metadata.json` for all three tracked builds, plus `calibrator.pkl` of the current build
(Platt a = 1.0835902569238083, b = -0.0600959443022065).

Ran: `.venv\Scripts\python.exe -m pytest tests/ -q`, 31 passed in 6.01s. Also ran my own
read-only numerical work in the project venv: a Monte Carlo of the ECE estimator under
perfect calibration using the shipped bin occupancies, Wilson intervals per reliability bin,
binomial SE for accuracy, a per-game log loss SE reconstructed from the binned reliability
table, and a Spiegelhalter calibration z. The last two are reconstructions from binned
summaries because per-game predictions are not stored, so treat them as accurate to about
the third decimal rather than exact. I flag each one below.

Deliberately not covered: feature engineering internals (`elo.py`, `rotation.py`,
`player_index.py`, `spine.py`, `team_form.py`), the leakage audit itself beyond reading it,
API security and performance, front-end accessibility and layout, data pipeline hygiene, and
the `data_pipeline/` and `models/` legacy directories. I did not run training, refresh state,
or write anything outside this report.

## Strengths

### The metric module is correct and era-aware
- Where: `Back-End/nba/train/evaluate.py:1-81`
- What and why: `log_loss` clips at 1e-12 rather than letting a 0 blow up. `brier` is the
  plain mean squared error. `auc` is a hand-rolled Mann-Whitney with proper rank averaging
  inside ties (`evaluate.py:37-42`), which most hand-rolled AUCs get wrong. Every result
  carries `always_home` for that fold (`evaluate.py:79`) and `brier_skill` is computed
  against that fold's own base rate (`evaluate.py:69`), not a constant. The module docstring
  names the exact reason (non-stationary home advantage, 0.600 in 1985+ versus 0.5516 in
  2020+). This is the single most important statistical decision in the project and it is
  right.
- Fix: none needed.

### The train/test protocol is pre-registered and respected
- Where: `Back-End/nba/train/train.py:1-16`, `nba/config.py:42-51`, `nba/train/train.py:76-86`
- What and why: `tr = ssn <= s-2`, `cal = ssn == s-1`, `te = ssn == s`, one fit per test
  season, calibrator never sees the test fold. The forbidden list in the docstring names the
  three specific sins of the old pipeline. `config.py:50-51` holds the acceptance gates as
  constants rather than as prose, which is what makes "pre-registered" a checkable statement
  instead of a claim.
- Fix: none needed.

### The holdout gate miss was reported rather than tuned away
- Where: `docs/REBUILD_NOTES.md:205-209`
- What and why: log loss 0.6176 against a 0.615 gate, stated plainly, with the reason for
  not retuning (that is the D2 defect) and the identification of 2022 as the driver. This is
  the correct response to a missed pre-registered gate and it is rarer than it should be.
  My own arithmetic strengthens the case: the miss is 0.0026 against a per-game log loss SE
  of about 0.0050 (my reconstruction), so it is half of one standard error and is noise.
- Fix: none needed, but see "Gate verdicts are printed without their own uncertainty".

### The attribution identity is exact, and asserted on every request
- Where: `Back-End/nba/explain/contributions.py:44-68,88-90`, `Back-End/api/app.py:281`
- What and why: `contribution_j = beta_j * (x_j - mean_j) / sd_j`, every term scaled by the
  Platt slope `a` and the Platt intercept `b` folded into the base term
  (`contributions.py:60-67`). That is mathematically exact for this model class, needs no
  SHAP, and survives calibration. `verify_reconciliation` is called per request and the
  front-end renders a warning if it ever fails (`KeyFactorsPanel.js:26-31`). Reporting in
  log-odds rather than probability points, with the reason stated
  (`contributions.py:13-16`), is the correct call and most products get it wrong.
- Fix: none needed.

### Calibration is, in fact, excellent
- Where: `Back-End/artifacts/20260908T202607Z_c08071d/metrics.json` holdout reliability block
- What and why: the model deserves credit here, not just a caveat. My Spiegelhalter z on the
  holdout is -0.22 (two-sided p = 0.82), computed from the binned reliability table, so
  there is no detectable miscalibration at n = 4,913. The reliability rows track the diagonal
  closely across the whole populated range (predicted 0.2553 observed 0.2727, predicted
  0.6460 observed 0.6445, predicted 0.8395 observed 0.8364). Platt on the prior season was
  the right choice over isotonic at this n.
- Fix: none needed. The problem is that the product understates this result by reporting a
  number that is indistinguishable from the null, rather than saying so.

### The shuffled-label control uses the right null
- Where: `Back-End/tests/test_no_leakage.py:97-118`
- What and why: the floor is the base-rate entropy computed on the same fold
  (`test_no_leakage.py:116`) rather than a hardcoded 0.68. `REBUILD_NOTES.md:219-222` records
  that the first version made exactly the hardcoded-constant mistake and that it was found
  and fixed. That is the correct null for a permutation control.
- Fix: none needed.

## Urgent (fix now)

### The confidence tier contradicts the probability printed beside it
- Where: `Back-End/api/app.py:71-84`, `Front-End/src/components/ProbabilitySplitBar.js:5-10,62-72`
- What and why: `_confidence` measures `abs(p - base)` with `base = 0.553`, then the UI
  renders the result as "Coin flip", "Slight lean", "Clear edge", "Strong edge" plus, for
  the coin_flip tier, the sentence "This is essentially a toss-up. The model is barely
  separating these two." I executed the tier function against the shipped baseline and the
  shipped frequency phrase. The results are contradictory on screen:
  - p_home = 0.580: tier `coin_flip`. The user sees "58.0% / 42.0%", a chip reading "Coin
    flip", a warning in `warning.main` colour reading "essentially a toss-up", and the
    sentence "the model expects Boston to win about 6" in the same component. The model has
    separated these teams by 16 points and the product calls it a toss-up.
  - p_home = 0.400 (away team a 60 percent favourite): tier `strong`, labelled "Strong edge".
  - p_home = 0.700 (home team a 70 percent favourite): tier `clear`, labelled "Clear edge".
    A weaker pick carries a stronger label, purely because the baseline sits on the home side.
  - p_home = 0.470: tier `clear`, labelled "Clear edge", on a 53/47 game.
  The underlying quantity (edge over the always-home baseline) is a defensible and useful
  statistic. The labels and the warning sentence are statements about the probability, and
  they are wrong. This is a wrong answer reaching the user on the single most prominent
  element of the page.
- Fix: separate the two axes and label each for what it is. Keep the probability as the
  headline and derive its own descriptor from `max(p, 1-p)` (for example toss-up below 0.55,
  slight below 0.60, clear below 0.68, strong above). Render the baseline distance as a
  second, separately labelled chip, "edge over home-court baseline: +2.7 pts", with no
  adjective. Delete the "essentially a toss-up" sentence from the coin_flip branch of
  `ProbabilitySplitBar.js:68-72` or gate it on `Math.abs(pHome - 0.5) < 0.03` instead of on
  the tier. Add a unit test over a grid of p from 0.30 to 0.70 in 0.01 steps asserting that
  the probability descriptor is monotone in `max(p, 1-p)` and that no state pairs a
  "toss-up" string with a split wider than 52/48.

### The published calibration number does not describe the model that serves requests
- Where: `Back-End/nba/train/run_training.py:80-88`, `Back-End/artifacts/20260908T202607Z_c08071d/metadata.json` (`calibration_season: 2025`), `Front-End/src/components/ModelHonestyPanel.js:26-38`
- What and why: every evaluated fold calibrates Platt on one full prior season, 1,230 games
  (`nba/train/train.py:77,82-85`). The shipped bundle does not. `run_training.py:81-84` sets
  `cal = (ssn == last)` where `last` is 2025, and the data snapshot ends 2025-12-07, so the
  shipped calibrator was fitted on a partial season; the only floor in the code is
  `cal.sum() < 200` at `run_training.py:82`, with `fit_fold` itself accepting anything above
  50 (`nba/train/train.py:49`). I read the shipped calibrator: a = 1.0836, b = -0.0601. A
  slope above 1 sharpens the raw probabilities, which is the opposite direction to the
  validation-era finding recorded at `REBUILD_NOTES.md:154-155` ("the model is overconfident
  by 1.5-3.3 points in every bin above 0.35"), where the correct repair is a slope below 1.
  Early-season games are also the noisiest state the pipeline produces (short rolling
  windows, Elo carryover regression at `config.py:26`). Meanwhile `ModelHonestyPanel.js:26-29`
  tells the user these numbers were "Measured on 4,913 games from seasons the model never
  saw", which is true of the folds and false of the served calibrator. The honesty panel is
  the one place the product asks to be trusted, and the claim it makes there is not supported
  by the artifact.
- Fix: two separable changes. (1) Raise the calibration-set floor from 200 to a full season
  and record the decision: in `run_training.py:81-84`, prefer the last COMPLETE season for
  `cal`, falling back to the partial one only if no complete season exists, and write
  `calibration_n` and `calibration_complete: true|false` into `metadata.json`. (2) Persist
  the per-fold Platt `(a, b)` pairs from `walk_forward` into `metrics.json` so the shipped
  slope can be compared against the fold slopes, and fail the build, or at minimum emit a
  warning into `metadata["notes"]` that the panel renders, when the shipped slope falls
  outside the fold range. Then make `ModelHonestyPanel.js` say which calibration set the
  served model uses and how large it was.

## Should fix

### The headline ECE is statistically indistinguishable from zero and is shown to four decimals
- Where: `Back-End/nba/train/evaluate.py:46-61,76`, `Front-End/src/components/ModelHonestyPanel.js:36`, `docs/REBUILD_NOTES.md:123`
- What and why: I ran 4,000 Monte Carlo replications of this exact estimator (10 equal-width
  bins, the shipped bin occupancies 5/116/363/541/817/1003/976/666/385/41, outcomes drawn
  from each bin's own predicted mean, so perfect calibration by construction). Result: ECE
  mean 0.0145, sd 0.0039, 95th percentile 0.0215. The reported 0.0148 sits at the null mean.
  The estimator is positively biased by construction (it averages absolute deviations, so
  sampling noise can only push it up), and at this n the bias is roughly the whole reported
  value. Three consequences: the UI's "Calibration err 0.0148, lower is better" invites the
  reader to believe there is a 1.5-point calibration defect that does not exist; the
  four-decimal display implies resolution of 1e-4 on a quantity whose own sd is 3.9e-3; and
  the `ECE < 0.020` ship gate at `REBUILD_NOTES.md:123` has almost no power, since a
  perfectly calibrated model fails it about 5 percent of the time by chance and a materially
  miscalibrated one can pass. Note the estimator itself is implemented correctly, including
  the closed final bin at `evaluate.py:53` and the skip of empty bins at `evaluate.py:55-56`.
  The problem is interpretation, not arithmetic.
- Fix: in `evaluate.reliability`, also return `ece_null_mean` and `ece_null_sd` from a quick
  parametric bootstrap over the realised bin occupancies (200 draws is plenty, it costs
  milliseconds), and have `evaluate()` emit `ece`, `ece_null_mean`, `ece_null_sd` and
  `ece_z = (ece - null_mean)/null_sd`. Replace the 0.020 gate with a gate on `ece_z` (for
  example `ece_z < 2`) or on the Spiegelhalter z described below. In
  `ModelHonestyPanel.js:36`, render two decimals of percentage with the null beside it, for
  example "1.5% observed vs 1.5% expected from sampling noise alone, no detectable
  miscalibration", instead of a bare 0.0148 with "lower is better".

### Pooled ECE understates the calibration error any single season actually exhibits
- Where: `Back-End/nba/train/run_training.py:52`, `Back-End/artifacts/20260908T202607Z_c08071d/metrics.json` (`holdout_per_season`)
- What and why: pooled holdout ECE is 0.0148. The four per-season ECEs stored in the same
  file are 0.0329, 0.0512, 0.0317, 0.0221, mean 0.0345, which is 2.3 times the pooled figure.
  Pooling cancels opposite-signed deviations across seasons inside the same bin, so the
  headline describes a four-season average that no user ever experiences. The pooled
  reliability table is also a mixture over four separately fitted and separately calibrated
  models, none of which is the shipped one. Running the same null simulation per season
  (n about 1,230) gives null means of 0.0281 to 0.0297 with sd about 0.0080, so three of the
  four seasons are within noise but 2022 is at z = 2.79, a real and detectable
  miscalibration in the season the notes already identify as the worst
  (`REBUILD_NOTES.md:208`).
- Fix: report both. Add `ece_pooled` and `ece_season_mean` plus the per-season z scores to
  the holdout block in `run_training.py:52-54`, and surface the season spread in
  `ModelHonestyPanel.js` as a range rather than a point ("calibration error 1.5% pooled,
  2.2% to 5.1% across the four holdout seasons"). Treat the season-mean, not the pooled
  value, as the gate quantity, since that is the error a user of one season's predictions
  faces.

### Not one standard error is computed anywhere, and the published ones cannot be recomputed
- Where: `Back-End/nba/train/run_training.py:109-114,132-136`, `Back-End/nba/train/train.py:100-106`, `docs/REBUILD_NOTES.md:119-121,152-153,213-214`
- What and why: `metrics.json` stores only point estimates plus the reliability table
  (verified: keys are `validation`, `validation_elo`, `validation_per_season`, `holdout`,
  `holdout_elo`, `holdout_per_season`). No per-game predictions, no fold coefficients, no
  Platt parameters, no resampling. So the three paired SEs the project publishes, 0.0012 with
  "~7 sigma" for the player layer (`REBUILD_NOTES.md:119`), 0.0006 for logistic versus
  XGBoost (`:152`), and 0.00013 for the dropped continuity feature (`:213`, also baked into
  the shipped artifact at `run_training.py:134` and therefore served to the UI through
  `app.py:117`), are unverifiable by anyone including the author. The one function that looks
  statistical, `summarize` at `train.py:100-106`, is dead code (no caller in any tracked
  file) and in any case computes `ll.std()` with ddof=0 across seasons, which is a dispersion,
  not a standard error, and is never divided by sqrt(n).
- Fix: add `nba/train/uncertainty.py` with two functions and call them from
  `run_training.main`. (1) `paired_delta(y, p_a, p_b)` returning the mean per-game log loss
  difference, its paired SE `sd(d)/sqrt(n)`, and a season-block bootstrap CI; this is the
  function that should have produced every number above. (2) `block_bootstrap(y, p, seasons,
  B=2000)` resampling whole seasons and returning CIs for log loss, Brier, accuracy, AUC and
  ECE; season blocks, not game blocks, because the per-season spread documented above shows
  games within a season are not exchangeable. Write both into `metrics.json`. Separately,
  dump `holdout_predictions.parquet` with `game_id, season, y, p_raw, p_cal` into the bundle
  directory at `run_training.py:114` so every claim becomes reproducible. Delete or wire up
  `summarize`.

### The user-facing significance claim is a validation-era log-loss result attached to an accuracy statement
- Where: `START_HERE.md:45-46`, `docs/REBUILD_NOTES.md:116-121`
- What and why: `START_HERE.md:45-46` tells the reader the player layer is "worth about a
  full accuracy point over Elo-plus-rest, significant at roughly 5 sigma", eight lines below
  a headline (`START_HERE.md:5-7`) that quotes holdout figures. Three problems compound.
  First, the sigma is not the accuracy sigma: `REBUILD_NOTES.md:119` derives it from the log
  loss delta, -0.0081 with SE 0.0012, which is 6.75 sigma. An accuracy difference of 1.04
  points is a different statistic with a much larger relative SE; a McNemar test on roughly
  14,000 games with a 1-point accuracy gap lands nearer 3 to 4 sigma (my inference, I cannot
  compute it without the per-game predictions). Second, the two docs disagree on the number
  for the same measurement: "roughly 5 sigma" at `START_HERE.md:46` versus "~7 sigma" at
  `REBUILD_NOTES.md:119`. Third, the measurement is from the validation block (2013-2020,
  n = 14,237 per `REBUILD_NOTES.md:108`) and was never re-run on the holdout, yet it sits
  beside holdout numbers with no label, so a reader concludes it was measured on never-seen
  games. Importing particle-physics sigma language onto a post-hoc comparison chosen after
  looking at validation, with no multiplicity adjustment across the several gates the notes
  describe, overstates the evidential weight even if the arithmetic were reproducible.
- Fix: in `START_HERE.md:45-46`, state the metric, the block, and the n: "on the validation
  block (2013-2020, n = 14,237) the player layer improved log loss by 0.0081, paired SE
  0.0012". Drop "sigma" in favour of the CI. If the accuracy claim is kept, compute McNemar
  on the stored per-game predictions and quote that interval, or remove the accuracy framing.
  Re-measure the delta on the holdout once the predictions are persisted, since that
  comparison re-scores existing folds and opens nothing new.

### "The gap is real" is not supported by the numbers in the same file
- Where: `docs/REBUILD_NOTES.md:205-209`
- What and why: the note says the validation-to-holdout log loss gap (0.6078 to 0.6176, so
  0.0098) "is real". Using my reconstructed per-game loss sd of about 0.3515, the SEs are
  about 0.0036 at n = 9,519 and about 0.0050 at n = 4,913, giving a difference SE of about
  0.0062 and z of about 1.6, two-sided p about 0.11. Treating the two blocks as independent
  season samples instead of independent games makes it weaker still, since the between-season
  sd is 0.0203 across the four holdout seasons (SE 0.0101). The honest statement is that the
  gap is the expected size of sampling variation at these n and cannot be distinguished from
  zero. The attribution to 2022 at `:208` is a reasonable hypothesis but 2022's log loss of
  0.6420 is 1.2 between-season sd from the holdout mean, which is unremarkable.
- Fix: change the sentence to state the difference, its SE and the resulting z, and say the
  gap is not statistically resolved at this n. Keep the 2022 observation but label it as a
  hypothesis for the next validation round, not a finding.

### Gate verdicts are printed without their own uncertainty
- Where: `Back-End/nba/train/run_training.py:62-69`, `nba/config.py:50-51`
- What and why: the run prints `logloss<=0.615 FAIL` and `acc>=0.655 PASS` with no interval.
  The log loss miss is 0.0026 against a per-game SE of about 0.0050, that is 0.5 SE. The
  accuracy pass is 0.0059 above the gate against a binomial SE of 0.0068 (95 percent CI
  0.6477 to 0.6741), that is 0.87 SE. Neither verdict is resolved. In this run the human
  interpreted them correctly and did not retune, which is to the author's credit, but a
  future operator reading "FAIL" will be tempted to act on noise, which is precisely the
  failure mode the protocol exists to prevent. The `beats_elo` gate at `run_training.py:64,69`
  raises `SystemExit` on a strict inequality with no margin at all, so a future run that beat
  Elo by 0.0001 would be promoted and one that lost by 0.0001 would abort the build.
- Fix: print the gate comparison with its uncertainty, for example
  `logloss 0.6176 +/- 0.0050 vs gate 0.615: INSIDE NOISE (0.5 SE)`, and give each gate three
  states (PASS, FAIL, UNRESOLVED) with the unresolved band set at 1 SE. Give the `beats_elo`
  check a margin derived from the paired SE of the model-minus-Elo log loss difference rather
  than a bare `<`, so that promotion requires the model to beat Elo by more than noise.

### A published holdout metric does not match any shipped artifact
- Where: `docs/REBUILD_NOTES.md:200` versus `Back-End/artifacts/*/metrics.json`
- What and why: the holdout table publishes Brier 0.2153. I read all three tracked builds and
  every one stores `brier: 0.2145` (`20260908T201405Z_53ec040`, `20260908T201448Z_c08071d`,
  and the current `20260908T202607Z_c08071d`). The 0.2153 figure exists in no artifact. Every
  other number in that row reconciles exactly. The front-end reads Brier from the bundle
  (`app.py:252`, `ModelHonestyPanel.js:35`) so the UI shows 0.2145 while the documentation
  shows 0.2153, and the figure has already propagated into downstream summaries. Related and
  smaller: `REBUILD_NOTES.md:232` asserts the train/serve parity fix left "Metrics unchanged
  (0.6176/0.6609)", but comparing the pre-fix build to the current one, accuracy moved
  0.6607 to 0.6609 and holdout ECE moved 0.0146 to 0.0148. The conclusion (a correctness fix,
  not a performance hack) is sound; the word "unchanged" is not, and it only held because
  exactly the two quoted metrics happened not to move.
- Fix: correct `REBUILD_NOTES.md:200` to 0.2145. Replace the hand-typed table with a snippet
  generated from `metrics.json` (a tiny script that renders the markdown row) so documentation
  cannot drift from the artifact again. Reword `:232` to "accuracy 0.6607 to 0.6609, ECE
  0.0146 to 0.0148, log loss unchanged at 0.6176: all within noise, consistent with a
  correctness fix".

## Nice to fix

### An explanation group is narrated as a mechanism although one of its coefficients is indistinguishable from zero
- Where: `Back-End/nba/features/spec.py:49-52`, `Back-End/nba/explain/narrative.py:59-63`, `Back-End/artifacts/20260908T202607Z_c08071d/metadata.json` (coefficients)
- What and why: the `rotation_shape` group is `D_n_rot` (fitted standardised coefficient
  +0.00189) and `D_hhi` (-0.03773). For scale, `D_elo` is +0.4266. A one-SD difference in
  rotation depth (1.42 players, per `scaler_scale`) moves the log-odds by 0.0019, which is
  under 0.05 probability points. With no coefficient SEs published I cannot test it formally,
  but a standardised logistic on 30,017 games has a coefficient SE on the order of 0.01
  before collinearity inflation and before the strong L2 shrinkage at `config.py:47`
  (C = 0.05), so `D_n_rot` is inferentially zero. The group nevertheless gets its own bar,
  its own numeric label, and a confident causal sentence at `narrative.py:59-63` ("A more
  concentrated rotation is thinner if foul trouble or an early exit hits"), which asserts a
  mechanism the fit does not evidence.
- Fix: once coefficient bootstrap CIs exist, mark any group whose interval crosses zero. In
  `contributions.grouped` add a `distinguishable: bool` field and have `KeyFactorsPanel.js`
  render those groups greyed with the label "no measurable effect in this model" and suppress
  the causal clause of the sentence.

### A contribution of exactly zero is labelled as favouring the away team
- Where: `Back-End/nba/explain/contributions.py:83`
- What and why: `"favors": "home" if sums[gid] > 0 else "away"`. A group summing to exactly
  0.0 (reachable whenever both teams are identical on every feature in the group, which is
  common for `D_b2b` and for `D_n_rot` when both rotations are the same size) is reported as
  favouring the away team. `narrative.counter_case` then consumes `favors`
  (`narrative.py:76`) and can build "the case against" out of a zero.
- Fix: add a third state. Return `"favors": "none"` when `abs(sums[gid]) < 1e-9`, exclude
  those groups from `counter_case`, and render them centred with no bar.

### The case against the pick has no magnitude threshold
- Where: `Back-End/nba/explain/narrative.py:74-91`
- What and why: `counter_case` selects by direction only. The groups are sorted by absolute
  log-odds at `contributions.py:84`, so it does pick the three largest opposing groups, but
  largest among opposing can still be tiny: if the only group pointing away from the pick is
  `rotation_shape` at -0.004 log-odds (0.1 probability points), the user reads "The case
  against Boston: rotation depth and shape points the other way" with no indication that the
  objection is worth a tenth of a point. That overstates the balance of evidence in exactly
  the direction a cautious reader will take seriously.
- Fix: filter `against` to groups with `abs(logodds) >= 0.05` (about 1.2 probability points
  near p = 0.5). If nothing survives, use a third branch: "Nothing in the model's inputs
  argues materially against X. The largest opposing factor is worth under 1 point of
  probability", then keep the existing caution about late scratches.

### Explanation bar lengths are not comparable between matchups
- Where: `Front-End/src/components/KeyFactorsPanel.js:16,34`
- What and why: `max = Math.max(...groups.map(abs), 0.01)` then `w = abs/max * 48`. The
  largest factor always fills the bar, so "Team strength (Elo)" looks identical in a 0.05
  log-odds mismatch and a 1.5 log-odds blowout. A reader flipping between matchups reads bar
  length as magnitude and will conclude the factors matter equally in both.
- Fix: scale against a fixed domain, for example `w = Math.min(abs/1.5, 1) * 48`, draw a tick
  and label at a reference value, and keep the per-matchup normalisation only as a fallback
  when every group is below the smallest tick.

### Permutation-control thresholds are hardcoded rather than derived from n
- Where: `Back-End/tests/test_no_leakage.py:117-118`
- What and why: `assert log_loss(y, p) > floor - 0.005` and
  `assert accuracy < base + 0.02`. At the three seasons this test uses (n about 3,690) the
  binomial SE of accuracy is 0.0078, so the 0.02 tolerance is 2.6 SE, and 0.005 on log loss
  is slightly under 1 marginal SE. These happen to be sensible today, but they are the same
  species of hardcoded constant that `REBUILD_NOTES.md:219-222` records having already got
  wrong once, and they will silently change meaning if the test's season list changes.
- Fix: derive both from the realised n inside the test: `tol_acc = 3 * sqrt(base*(1-base)/n)`
  and for log loss use the paired SE of the per-game loss difference against the base-rate
  prediction, asserting the standardised difference rather than a raw one.

### The frequency phrase is the only uncertainty device and it is coarse in a way that can mislead
- Where: `Back-End/nba/explain/narrative.py:94-99`
- What and why: "the model expects X to win about N [of 10]" with `n = round(p * 10)`. It is
  the best uncertainty communication in the product, since a frequency framing beats a bare
  percentage for most readers, but it communicates only outcome variance, never estimation
  uncertainty, and Python's round-half-to-even makes neighbouring probabilities jump
  unintuitively: p_home = 0.47 prints "Denver about 5" while p_home = 0.43 prints "Denver
  about 6", a change of a whole game in ten for a 4-point move. It also silently reverses the
  subject at p = 0.5 (`narrative.py:96` uses `>=`), so 0.4999 and 0.5001 name different teams
  while both print "about 5".
- Fix: use 20 trials rather than 10 for resolution (`n = round(p * 20)` out of 20), or keep 10
  but switch to `math.floor(p*10 + 0.5)` for predictable half-up behaviour. When the bucket
  interval described below exists, extend the phrase: "about 6 of 10, and in the holdout,
  games we called this confidently went 6.4 of 10 (n = 976)".

### The top-level README still advertises a model that is not shipped
- Where: `README.md:11,115`
- What and why: "XGBoost classifier with 62%+ accuracy" and "Accuracy: ~62% on test set".
  The shipped artifact is `logistic_l2_C0.05+platt` (`metadata.json` `model`) at 0.6609
  holdout accuracy, and `REBUILD_NOTES.md:152` records that XGBoost lost the comparison.
  This is a statistical claim about a model the code does not contain. It understates rather
  than overstates, so it is not dangerous, but the first file a reader opens describes a
  different product. Flagging because it is a statistical claim; the general docs sweep is
  another reviewer's lane.
- Fix: replace both lines with the holdout figures and their intervals, generated from
  `metrics.json` by the same snippet proposed above.

## Improvements to existing systems

### Replace equal-width ECE with equal-count bins, Wilson intervals, and a binless test
- Where: `Back-End/nba/train/evaluate.py:46-61`
- What and why: ten equal-width bins at n = 4,913 produce an unusable tail: the 0.0 to 0.1
  bin holds 5 games (observed rate 0.0000, Wilson 95 percent interval 0.000 to 0.435) and the
  0.9 to 1.0 bin holds 41 (Wilson 0.806 to 0.975). These contribute almost nothing to ECE
  because it is n-weighted, but they are published verbatim through `app.py:116`, and
  "predicted 8.4 percent, observed 0.0 percent" would read as catastrophic miscalibration to
  anyone who rendered it. Equal-count deciles give about 491 games per bin, stabilise every
  bin estimate, and reduce the positive bias of the estimator. ECE should also not be the only
  calibration measure at any n: it has no null distribution in closed form, which is why the
  null had to be simulated to interpret it at all.
- Fix: add an `n_bins` strategy `"quantile"` to `reliability` and make it the default for
  reported metrics, keeping equal-width as an option for the diagram. Add
  `spiegelhalter_z(y, p)` to `evaluate.py`: `z = sum((y-p)(1-2p)) / sqrt(sum((1-2p)^2
  p(1-p)))`, which is asymptotically standard normal under perfect calibration, needs no bins
  and is two lines of numpy. On the current holdout it gives z = -0.22 (p = 0.82, my
  reconstruction from binned data, so recompute exactly once per-game predictions are
  stored). Report both in `evaluate()` and gate on the z.

### Make the baseline used for tiering and for the split-bar tick explicit about its own variability
- Where: `Back-End/api/app.py:229,254`, `Front-End/src/components/ProbabilitySplitBar.js:26,50-54`
- What and why: `fold_base = hold.get("always_home", 0.55)` is the pooled 2021-2024 home-win
  rate, 0.553, and it is drawn as a dashed line labelled "home-court baseline 55.3%" to one
  decimal. The per-season rates inside that same holdout range from 0.5439 to 0.5805
  (`metrics.json` `holdout_per_season`), a spread of 3.7 points, and the model serves 2025-26
  games whose base rate is unmeasured here. The first tier boundary is 0.03, so a plausible
  base-rate shift of 2.7 points can move a prediction between `coin_flip` and `lean` without
  the prediction changing at all. The hardcoded `0.55` default is also a silent fallback to a
  value the module docstring at `evaluate.py:1-4` specifically warns against.
- Fix: carry the season-to-season spread into the bundle (`baseline_home_rate`,
  `baseline_home_rate_season_sd`) and draw the tick as a shaded band of plus or minus one sd
  rather than a one-decimal line. Remove the `0.55` literal default and return a 503 if the
  bundle has no measured baseline, consistent with how the project treats missing features
  elsewhere (`spec.py:9-11`).

### Give the explanation layer the uncertainty it already implies
- Where: `Back-End/nba/explain/contributions.py:60-67`
- What and why: every contribution is multiplied by the Platt slope `a`
  (`contributions.py:65`), and `a` is a fitted parameter from a two-parameter logistic on a
  few hundred games (see the Urgent item above). Its sampling error, plausibly 10 percent of
  its value at that n, scales every bar in the panel, and the panel reports each bar to three
  decimals (`KeyFactorsPanel.js:42`). The identity is exact given `a`; the panel presents it
  as exact full stop.
- Fix: store the Platt fit's parameter covariance alongside the calibrator, and either widen
  the displayed precision to two decimals or add one line under the bars stating that all
  contributions carry a common multiplicative uncertainty from calibration, with the figure.

## New things to add

### An empirical bucket interval, which is the right answer to "no probability interval"
- Where: new field in `Back-End/api/app.py:268-275`, rendered in `Front-End/src/components/ProbabilitySplitBar.js`
- What and why: `REBUILD_NOTES.md:259-260` already names the honest construction (empirical
  spread of holdout outcomes per predicted-probability bin) and correctly says it must be
  built and validated first. What is new here is that an 80 percent interval on the
  probability is the wrong object and should not be built: the model's output is already a
  distribution over a binary outcome, so an interval around it is an interval on an estimate,
  not on an outcome, and readers will misread it as a range of plausible scorelines. The right
  object is the frequentist coverage statement for the bucket, and it needs no new modelling
  because `metrics.json` already holds the table. From the shipped holdout reliability block,
  with Wilson 95 percent intervals I computed:

  | predicted | n | observed | Wilson 95% |
  |---|---|---|---|
  | 0.166 | 116 | 0.147 | 0.094 to 0.222 |
  | 0.255 | 363 | 0.273 | 0.230 to 0.321 |
  | 0.353 | 541 | 0.320 | 0.282 to 0.360 |
  | 0.453 | 817 | 0.449 | 0.415 to 0.484 |
  | 0.550 | 1003 | 0.581 | 0.551 to 0.611 |
  | 0.646 | 976 | 0.645 | 0.614 to 0.674 |
  | 0.747 | 666 | 0.734 | 0.699 to 0.766 |
  | 0.840 | 385 | 0.836 | 0.796 to 0.870 |

  (The 0.0 to 0.1 bin, n = 5, and the 0.9 to 1.0 bin, n = 41, are too thin to show and
  should be merged into their neighbours, which is a further argument for quantile bins.)
- Fix: at startup, build a lookup from the bundle's `holdout.reliability` to
  `(observed_rate, wilson_lo, wilson_hi, n)` using quantile bins, add it to the `probability`
  block of the predict response, and render one line under the split bar: "Of 976 holdout
  games the model called near 65%, 64.5% were won by the favoured side (95% CI 61.4% to
  67.4%)." Widen the interval by the between-season dispersion documented above before
  showing it, since the per-season ECE spread proves games within a season are not
  exchangeable. Validate by checking that the interval covers each held-out season's observed
  rate for that bucket in at least 3 of 4 seasons before shipping it.

### A metrics-with-intervals block, generated once and used everywhere
- Where: new `Back-End/nba/train/uncertainty.py`, consumed by `run_training.py:109-114`, `app.py:112-116`, `ModelHonestyPanel.js:31-38`
- What and why: every number this product shows is currently a point estimate, and every doc
  that quotes one has drifted at least once (the Brier case above). A single generated block
  containing estimate, SE, and CI for log loss, Brier, accuracy, AUC, ECE and the ECE null,
  plus the nine coefficient intervals, would fix the false-precision problem, the
  unreproducible-sigma problem and the documentation-drift problem in one change.
- Fix: season-block bootstrap with `B = 2000` over the holdout seasons, written to
  `metrics.json` under `holdout_ci`. Render as "66.1% (64.8% to 67.4%)" in the honesty panel.
  Add a markdown-row generator so `README.md`, `START_HERE.md` and `REBUILD_NOTES.md` quote
  the generated text rather than hand-typed numbers.

### A calibration drift check for the serving path
- Where: new `Back-End/scripts/check_calibration.py`, beside `Back-End/scripts/refresh_state.py`
- What and why: the model is served with state as of 2025-12-07 and a calibrator fitted on a
  partial 2025 season, and nothing in the system will notice if the league's home advantage
  or the model's sharpness drifts. The home rate is already documented as non-stationary
  (`evaluate.py:1-4`, `REBUILD_NOTES.md:143`). Once outcomes exist for games the model has
  predicted, a running Spiegelhalter z and a running pooled-versus-season ECE comparison
  would detect drift with no retraining.
- Fix: log every served prediction with its `game_id` and `build_id`; join against outcomes
  when the data refresh lands; report running log loss, accuracy, the Spiegelhalter z and
  the observed-minus-predicted mean, with an alert when the z exceeds 2 over the trailing
  200 games. This is the natural first consumer of the `refresh_state.py` seam.

### A documented precision policy
- Where: new short section in `docs/ARCHITECTURE_PLAN.md`, enforced in the front-end components
- What and why: the product currently shows four decimals on log loss, Brier, ECE and AUC
  (`ModelHonestyPanel.js:34-37`), three on log-odds contributions
  (`KeyFactorsPanel.js:42`), one on percentages (`ProbabilitySplitBar.js:25`), and sixteen
  significant digits on coefficients through `/api/model` (`app.py:109`). The SEs are on the
  order of 0.005 for log loss, 0.007 for accuracy, 0.004 for ECE and 0.007 for AUC (the last
  from Hanley-McNeil at this n and class split, my inference). So three of the four displayed
  decimals are noise. For a product whose stated purpose is honesty, displayed precision is
  part of the claim.
- Fix: one rule, written down: never display more precision than one third of the quantity's
  own standard error. That gives two decimals on log loss and Brier, one decimal on
  percentages, two on AUC, and coefficients rounded to three decimals with their CI in the
  API response.

## Notes for the next review

- Checkable in one command: does `grep -rn "paired\|bootstrap\|_se\|confidence_interval"` over
  tracked `.py` files return anything other than substring accidents? Today it does not. That
  single grep is the fastest test of whether this review's central finding was addressed.
- Does `Back-End/artifacts/<build>/metrics.json` contain a `holdout_ci` block and a
  per-game predictions file? If the predictions file exists, recompute the paired SE for the
  player layer and check it against `REBUILD_NOTES.md:119`. I could not.
- Run the tier probe I used: for p_home in 0.40, 0.47, 0.50, 0.58, 0.70, check that the label
  never contradicts the split. Today 0.58 yields "Coin flip" plus "essentially a toss-up",
  and 0.40 outranks 0.70.
- Compare `metadata.json` `calibration_season` and the Platt slope against the per-fold
  slopes. Today the folds' slopes are not stored at all, and the shipped slope is 1.0836,
  which sharpens, against a validation-era diagnosis of overconfidence.
- Confirm `docs/REBUILD_NOTES.md:200` says Brier 0.2145 and that the table is generated
  rather than typed.
- Reliability data is still computed and served (`app.py:116`) and still rendered nowhere:
  nothing in `Front-End/src/` references `/api/model`, `/api/teams` or `/api/health`
  (verified by grep), and `TeamPicker.js` sources teams from the static
  `src/data/team_info.json`. If a reliability diagram appears, check that it uses quantile
  bins and that the n = 5 bin is merged away.
- My per-game log loss SE (0.0050), the Spiegelhalter z (-0.22) and the null ECE (0.0145,
  sd 0.0039) were reconstructed from the binned reliability table because per-game
  predictions are not persisted. Recompute all three exactly once they are, and expect small
  shifts in the third decimal. The qualitative conclusions, that the 0.615 gate miss is
  noise and that the reported ECE is at the null mean, have far too much margin to flip.
- Test suite status at review time: 31 passed in 6.01s. None of the 31 tests asserts anything
  about an interval, a standard error, or a calibration null, and `tests/test_no_leakage.py`
  is the only file that computes a statistic at all.

---

## Independent verification

An independent skeptic re-opened both urgent claims, read the cited lines, and executed the
shipped artifacts through the real Flask app with the test client. Read-only throughout: no
training, no writes to `data/` or `artifacts/`.

### Claim 1: "The confidence tier contradicts the probability printed beside it"

**Verdict: Confirmed. Corrected severity: urgent.**

Every numeric assertion reproduces, and the defect is worse than the claim states.

- `Back-End/api/app.py:71-84` computes the tier from `abs(p - base)` with cutoffs 0.03 / 0.08
  / 0.15. `base` is `fold_base = hold.get("always_home", 0.55)` (`app.py:229`), and
  `artifacts/20260908T202607Z_c08071d/metrics.json` carries `holdout.always_home = 0.553`,
  so the pivot really is 0.553 in the shipped bundle, not a hypothetical.
- Re-executing the tier function on that base: p = 0.580 gives `coin_flip`, p = 0.470 gives
  `clear`, p = 0.400 gives `strong`, p = 0.700 gives only `clear`. The `coin_flip` band is
  p in [0.523, 0.583).
- `Front-End/src/components/ProbabilitySplitBar.js:5-10` maps `coin_flip` to the word
  "Coin flip", line 62 renders it as a chip, lines 64-66 render
  `probability.frequency_phrase` immediately beside it, and lines 68-72 render
  "This is essentially a toss-up. The model is barely separating these two." gated on the
  tier alone. `frequency_phrase` comes from `nba/explain/narrative.py:94-99`, which uses
  `max(p, 1-p)` and `round(p * 10)`, so the 58 percent case genuinely prints "about 6".
- The component is live, not dead code: `Front-End/src/App.js:6,86`.

Two things I found that the claim did not say, both of which cut against the design rather
than for it:

- A literal 50/50 game is **not** labelled a coin flip. p = 0.500 gives `lean`, so it renders
  "Slight lean" with no toss-up warning, while 58.3/41.7 renders "Coin flip" plus the
  warning. The ordering is inverted at the exact point where the warning matters most.
- Reachability is not theoretical. I posted all 870 ordered team pairs to `/api/predict`
  against the shipped bundle: 62 of 870 (7.1 percent) return `coin_flip`, the widest being
  58.3/41.7 (for example `ind@dal`, `lac@mia`), each one pairing the "Coin flip" chip and the
  toss-up warning with "expects Dallas Mavericks to win about 6". All 33 matchups inside
  50.0 plus or minus 1.0 return `lean`, so not one of the genuinely close games gets the
  warning.

Attempts to break the claim, and why they fail. The underlying quantity is defensible and
documented (`app.py:72-76`, `ProbabilitySplitBar.js:12-20`), the true split is printed at the
largest weight on the card (lines 35, 40), and the baseline tick is drawn on the same axis
with its value spelled out (lines 50-54), so an attentive reader has the material to decode
it. That mitigates the chip wording. It does not rescue lines 68-72: "essentially a toss-up"
and "barely separating these two" are assertions about the probability, the code's own output
for those states is 58/42, and 7.1 percent of real matchups hit it. Nothing in
`Back-End/tests/` asserts anything about the tier (grep for `confidence`, `coin`, `toss`
returns no hits in the four test files; suite status 31 passed in 4.82s). This meets the
report's own urgent bar of a claim the product makes that the code does not support.

### Claim 2: "The published calibration number does not describe the model that serves requests"

**Verdict: Partly. Corrected severity: should-fix.**

The factual core holds. The headline framing and two of the supporting inferences do not.

Confirmed by reading and by counting:

- `nba/train/train.py:76-78` calibrates each evaluated fold on `ssn == s - 1`, a complete
  prior season. `nba/train/run_training.py:80-84` calibrates the shipped bundle on
  `ssn == last`, the final season in the snapshot.
- Actual sizes, counted from `readers.load_games()` restricted to `game_class == "2"`: 2021
  to 2023 are 1,230 each, 2024 is 1,225, and **2025 is 354**. So the shipped calibrator saw
  354 games, 29 percent of a season, against 1,059 to 1,230 in every fold. The
  `cal.sum() < 200` guard at `run_training.py:82` does not fire at 354.
- The shipped calibrator really is a = 1.08359026, b = -0.06009594 (unpickled from
  `artifacts/20260908T202607Z_c08071d/calibrator.pkl`).
- `metadata.json` records `calibration_season: 2025` and no count. `run_training.py:88`
  prints `calibration n=` to stdout and `run_training.py:129` writes only the season, so the
  354 is not recoverable from the artifacts. `metrics.json` keys are validation,
  validation_elo, validation_per_season, holdout, holdout_elo, holdout_per_season: no
  per-fold Platt pairs, as the claim says.
- `docs/REBUILD_NOTES.md:154-155` is quoted accurately.

Where the claim overstates:

1. **"A slope above 1 sharpens, the opposite direction to the diagnosis" is wrong over the
   range that matters.** Reading the slope without the intercept inverts the conclusion. I
   applied the actual map `sigma(1.0836 * logit(p) - 0.0601)`: it has a fixed point at
   p = 0.672 and *reduces* p everywhere below it (0.60 to 0.594, 0.553 to 0.543, 0.50 to
   0.485). Home favourites in the 0.50 to 0.67 band, which is where most predictions live,
   are shrunk toward the base rate, which is the direction the overconfidence diagnosis asks
   for. Sharpening only begins above 0.672.
2. **The slope is not distinguishable from identity at n = 354.** Reconstructing
   sd(logit p) from the holdout reliability table gives 0.80 (a lower bound, between-bin
   only), so the asymptotic SE of a Platt slope on 354 games is roughly 0.135 and 1.0836
   sits 0.62 SE from 1.0. Even at 1,230 games it would be 1.15 SE. This is an inference from
   the binned table, not from the calibration set itself, which is not persisted. It supports
   the claim's premise that a partial season gives a noisy calibrator, and it refutes the
   reading of that particular slope as evidence of a wrong-direction fit.
3. **The practical cost to the user is small.** Across p from 0.10 to 0.90 the calibrator
   moves the probability by at most 2.7 pp, and it changes which team is favoured only for
   raw p in [0.500, 0.514), a 1.4 pp window.
4. **The "only floor" framing is wrong.** `train.py:49`'s `len(Xcal) > 50` is unreachable on
   the shipping path: `run_training.py:82-83` either keeps a set of at least 200 or falls
   back to a full prior season. The 50 is dead code here.
5. **The headline is true of the whole model, not of the calibrator.** The shipped
   `train_window` is seasons 2000 to 2024 with 30,017 games (`metadata.json`), which
   *includes* the 2021 to 2024 holdout. So the served coefficients, not only the served
   calibrator, were fitted on the 4,913 games the panel describes. That is the ordinary
   evaluate-walk-forward-then-refit-on-everything gap, present in any such deployment, and it
   does not touch the published numbers themselves: `walk_forward` computes them end to end
   and never consults the shipped bundle. Framing it as a calibration defect is narrower than
   what is actually there.
6. **The proposed fix rests on a false premise.** "metadata['notes'], which the panel already
   renders" is not correct. `bundle.meta["notes"]` is served only by `/api/model`
   (`app.py:117`); `/api/predict`'s `meta` has no `notes` key (verified on a live response:
   keys are baseline_always_home, build_id, feature_count, holdout, model, state_as_of,
   train_window), `ModelHonestyPanel.js:50-57` renders `limitations`, and
   `Front-End/src/hooks/usePrediction.js:43` is the only fetch in the app and calls
   `/api/predict`. A warning written into `notes` would reach nobody.

One wrong label the claim missed, which is real but not user-facing: `app.py:271` reports
`"calibration_method": "platt_prior_season"` while the shipped bundle calibrated on the
*current* season, 2025. Nothing in `Front-End/src/` consumes that field, so it is a wrong
value in the API contract rather than a wrong statement on screen.

What survives as work worth doing, at should-fix and not urgent: write `calibration_n` and a
completeness flag into `metadata.json` next to `calibration_season` (`run_training.py:129`),
persist the per-fold Platt pairs into `metrics.json`, correct the `"platt_prior_season"`
string at `app.py:271`, and sharpen the `ModelHonestyPanel.js:26-29` sentence, which the chip
at line 72 ("trained 2000-2024") already contradicts on the same screen. Whether to prefer
the last complete season for calibration is a genuine trade-off rather than a bug fix: the
current choice is the only in-season data available and the folds offer no precedent either
way, so it should be measured before it is changed.
