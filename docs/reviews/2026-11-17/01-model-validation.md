# Model Validation Audit, 2026-11-17 (reviewer 01-model-validation)

## Grade: 6/10

The protocol on paper is one of the better ones I have audited on a project this size, and the parts
that exist are mostly implemented correctly. The walk-forward split really is causal
(`Back-End/nba/train/train.py:76-78`: train through `s-2`, Platt on `s-1`, score `s` once), the Platt
calibrator really is fitted on a season disjoint from the fit window, the `StandardScaler` lives
inside the per-fold pipeline so no pre-split statistics exist (`Back-End/nba/train/train.py:41-46`),
the imputation priors are literal constants rather than data-derived means
(`Back-End/nba/features/spec.py:43-58`), and the hand-rolled log loss, Brier and AUC are numerically
exact: I checked `auc` against `sklearn.metrics.roc_auc_score` over 400 randomised trials with heavy
tie structure and the worst disagreement was 2.2e-16, including the all-tied degenerate case. The
leakage suite is real work, not decoration: `test_elo_is_strictly_pre_game` recomputes Elo on a
prefix and asserts the k-th row is identical, and the detector itself is validated against the old
leaking artifact. All 31 tests pass with nothing skipped. That is the case for 6 rather than 4.

The case against 7 is that the single number the product puts in front of the user does not describe
the model that answers the user. `Back-End/nba/train/run_training.py:80-87` fits the shipped artifact
on seasons 2000 through `last-1`, and the current bundle's own metadata records
`train_window.to_season: 2024` with `calibration_season: 2025`. The holdout is 2021, 2022, 2023, 2024
(`Back-End/nba/config.py:45`). Every one of the 4,913 holdout games is therefore inside the shipped
model's training set, while `Back-End/api/app.py:103-118` and `Back-End/api/app.py:228,251-253` hand
those holdout metrics to the client as properties of that build, and
`Front-End/src/components/ModelHonestyPanel.js:27-29` renders them under the sentence "from seasons
the model never saw during training or tuning, scored once" directly above a chip reading "trained
2000-2024". Both halves of that panel cannot be true. Separately, the artifact directory shows the
holdout was opened at least three times, not once, with two distinct result sets. And no reported
figure anywhere carries an uncertainty: the gate miss of 0.0026 is about half of the per-game
sampling standard error I estimate at 0.0049 and about a quarter of the 0.0101 season-level standard
error, so the "misses by 0.0026" story that `docs/REBUILD_NOTES.md:205-211` tells with four decimal
places is a coin flip dressed as a measurement. The case against 5 is that none of this is
concealment: the notes are candid, the failure mode is a missing final step rather than a rigged
one, and every defect below is fixable without touching the model.

### What would raise this by 1 point
1. `Back-End/nba/train/run_training.py` writes a `metrics.json` whose `holdout` block is absent, or
   explicitly marked `"describes": "walk_forward_folds_not_this_artifact"`, whenever the final fit
   window overlaps `config.HOLDOUT_SEASONS`.
2. `Front-End/src/components/ModelHonestyPanel.js:27-29` no longer claims the served model never saw
   those seasons while `meta.train_window.to_season >= 2021`.
3. `metrics.json` carries a standard error or bootstrap interval for holdout log loss, Brier and
   accuracy, and the UI prints at least the log loss interval.
4. `Back-End/nba/train/run_training.py:62-69` either enforces `ok_ll` and `ok_acc` or the gate
   constants at `Back-End/nba/config.py:49-51` are renamed to targets, with the docstring "the model
   must clear these to ship" corrected.
5. `metadata.json` records the git commit, the `config.py` hash, a row-count-plus-checksum fingerprint
   of the training frame, and the calibration set size.

### What would raise this by 3 points
1. A `holdout_runs.jsonl` append-only ledger under `Back-End/artifacts/`, written by
   `run_training.main` every time `open_holdout=True`, recording timestamp, code hash, config hash,
   spec names and the resulting metrics, plus a refusal to open the holdout when the ledger already
   has an entry for a different spec hash unless an explicit `--force-reopen` flag is passed.
2. `open_holdout` defaults to `False`, and `Back-End/scripts/refresh_state.py:96-98` calls
   `run_training.main(open_holdout=False)` so the documented refresh path cannot re-open it.
3. A shipped-artifact evaluation that is actually out of sample: either reserve the final season as a
   true untouched test for the shipped fit, or publish a prequential (rolling-origin) estimate for
   the exact fit recipe the artifact uses, including a partial-season Platt calibrator, and report
   that number in the UI instead of the fold average.
4. An ablation harness in the repo, run by `run_training`, that computes paired per-game log-loss
   deltas with bootstrap standard errors for at least: Elo-only (fitted and Platt-calibrated),
   Elo plus rest, full model, and full model plus `D_continuity` via
   `default_spec(with_continuity=True)`. The notes already quote such numbers
   (`docs/REBUILD_NOTES.md:117-119,213`) but no code in the repo produces them.
5. The raw-Elo baseline is Platt-calibrated on season `s-1` exactly as the model is, so the reported
   0.0097 log-loss edge is a feature effect and not partly a calibration effect.
6. A reliability check with equal-mass bins and a reported maximum calibration error alongside ECE,
   plus per-bin binomial intervals, so the +0.0312 deviation in the modal 0.5 to 0.6 bin is visible
   rather than averaged away.

## What I looked at

Read in full: `Back-End/nba/train/train.py`, `Back-End/nba/train/run_training.py`,
`Back-End/nba/train/evaluate.py`, `Back-End/nba/train/leakcheck.py`, `Back-End/nba/config.py`,
`Back-End/nba/features/spec.py`, `Back-End/nba/features/assemble.py` (the `build_matchup_vector`,
`build_training_frame` and `matrix_from_frame` sections), `Back-End/nba/features/elo.py:20-110`,
`Back-End/nba/api/bundle.py`, `Back-End/api/app.py`, `Back-End/tests/test_no_leakage.py`,
`Back-End/tests/conftest.py`, `Back-End/scripts/refresh_state.py:86-134`,
`Front-End/src/components/ModelHonestyPanel.js`, and the relevant sections of
`docs/REBUILD_NOTES.md`.

Ran: `.venv\Scripts\python.exe -m pytest tests/ -q` (31 passed, 0 skipped). Numerically verified
`evaluate.auc`, `evaluate.log_loss` and `evaluate.brier` against scikit-learn, and probed
`evaluate.reliability` with a constructed within-bin-cancelling predictor. Compared all four bundles
under `Back-End/artifacts/` by SHA-256 and by parsed metric values.

Deliberately not covered, because other reviewers own them: the feature engineering itself (Elo
hyperparameters, the Game Score per 36 shrinkage, rotation weighting), the explanation and narrative
layer, API shape and error handling, front-end design, data ingest correctness, and anything about
the read-only data guard. I did not run training, refresh, or anything that writes. I did not start
the Flask server, so every API claim below is from reading `Back-End/api/app.py`, not from a live
response.

## Strengths

### The walk-forward split is genuinely causal and the Platt season is genuinely disjoint
- Where: `Back-End/nba/train/train.py:76-78`, `Back-End/nba/train/train.py:49-52`
- What and why: `tr` is `ssn <= s - 2`, `cal` is `ssn == s - 1`, `te` is `ssn == s`, all intersected
  with the regular-season mask. The three sets cannot overlap by construction, so the calibrator is
  fitted on data the base model never saw and the test season is downstream of both. The forbidden
  list in the module docstring (`Back-End/nba/train/train.py:12-16`) is actually honoured: there is no
  `eval_set`, no best-of-N, and the `StandardScaler` is a pipeline step fitted inside `fit_fold`
  rather than on the full frame.
- Fix: nothing to fix. This is the part of the protocol that is right, and it should not be
  refactored casually.

### The hand-rolled metrics are numerically exact
- Where: `Back-End/nba/train/evaluate.py:13-43`
- What and why: I was asked to verify the hand-rolled AUC. It is a correct Mann-Whitney U with proper
  mid-rank tie handling (`Back-End/nba/train/evaluate.py:37-41`), and over 400 randomised trials with
  probabilities rounded to 1 to 3 decimals to force heavy ties, the worst deviation from
  `sklearn.metrics.roc_auc_score` was 2.2e-16. The all-tied case returns 0.5 correctly, and the
  degenerate single-class case returns NaN rather than a misleading number
  (`Back-End/nba/train/evaluate.py:29-31`). `log_loss` and `brier` matched scikit-learn to 0.0.
- Fix: none. Add the comparison as a regression test so a future refactor cannot silently break it
  (see "New things to add").

### The leakage controls are real tests, not assertions of intent
- Where: `Back-End/tests/test_no_leakage.py:23-47`, `Back-End/tests/test_no_leakage.py:83-94`
- What and why: validating the constancy detector against the known-bad legacy artifact before
  trusting it on new columns is the correct order of operations, and
  `test_elo_is_strictly_pre_game` proves the point-in-time property by recomputation on prefixes
  rather than by inspecting a shift. The two-pass home-side and away-side constancy check
  (`Back-End/tests/test_no_leakage.py:62-65`) closes the exact hole its own docstring describes.
- Fix: none.

### Imputation priors are declared literals, so there is no pre-split imputation leak
- Where: `Back-End/nba/features/spec.py:43-58`
- What and why: every `IMPUTE_PRIOR` feature declares `prior=0.0`, a structural constant for a
  home-minus-away differential, not a mean computed from the data. That removes a whole class of
  subtle leakage that would otherwise be invisible.
- Fix: none for the leak. See the Should-fix item about imputation being silent and unmeasured.

### The fail-fast bundle contract
- Where: `Back-End/nba/api/bundle.py:38-45`
- What and why: refusing to start when `n_features_in_` or the metadata feature names disagree with
  the live spec is the right instinct, and it would catch a column-order regression that would
  otherwise produce plausible-looking nonsense.
- Fix: none. Extend it (see Improvements).

## Urgent (fix now)

### The headline metrics do not describe the artifact being served, and the UI says the opposite
- Where: `Back-End/nba/train/run_training.py:80-87`, `Back-End/api/app.py:103-118`,
  `Back-End/api/app.py:228,251-253`, `Front-End/src/components/ModelHonestyPanel.js:27-29,63`,
  holdout definition at `Back-End/nba/config.py:45`
- What and why: this is the plain answer to the question I was asked. The holdout numbers
  (log loss 0.6176, accuracy 0.6609, Brier 0.2145, AUC 0.7081, ECE 0.0148) were produced by four
  separate per-season fits, each trained through `s-2`. The artifact actually answering `/api/predict`
  is a fifth, different model: `Back-End/artifacts/20260908T202607Z_c08071d/metadata.json` records
  `"train_window": {"from_season": 2000, "to_season": 2024, "n_games": 30017}` and
  `"calibration_season": 2025`. Seasons 2021, 2022, 2023 and 2024 are the holdout, so all 4,913
  holdout games are in-sample for the served model and there is no out-of-sample estimate of any kind
  for it. `Back-End/api/app.py:112-114` and `Back-End/api/app.py:251-253` then return that holdout
  block inside the same payload as `build_id` and `train_window`, and
  `Front-End/src/components/ModelHonestyPanel.js:27-29` renders it under the words "Measured on 4,913
  games from seasons the model never saw during training or tuning, scored once", eleven lines above
  `Front-End/src/components/ModelHonestyPanel.js:63` which renders "trained 2000-2024" from the same
  payload. The user is being told the accuracy figure is out of sample for this model. It is not.
  This is a product claim the code does not support, and it is the one claim the panel exists to make.
  Note that the fold metrics are not themselves contaminated: each fold's prediction was causal. The
  defect is attribution, not leakage.
- Fix: three changes, all small. First, in `Back-End/nba/train/run_training.py`, compute
  `overlap = set(range(config.TRAIN_FROM_SEASON, int(ssn[tr].max()) + 1)) & set(config.HOLDOUT_SEASONS)`
  after the final fit, and write into `metrics.json` a sibling key
  `"holdout_describes_artifact": not overlap` plus `"artifact_fit_seasons": [from, to]`. Second, in
  `Back-End/api/app.py:112-118` and `Back-End/api/app.py:251-253`, pass that flag through as
  `holdout.describes_served_model`. Third, in
  `Front-End/src/components/ModelHonestyPanel.js:26-29`, branch on it: when false, the sentence must
  read along the lines of "Measured by refitting the same recipe season by season on 4,913 games from
  2021 to 2024. The model you are querying was then refitted on all seasons through 2024, so these
  numbers describe the method, not this build." Do not quietly drop the numbers; they are the best
  evidence available and they just need the right label.

### "Scored once" is false: the holdout was opened at least three times, with two different results
- Where: `Back-End/nba/train/run_training.py:29,49`, `Back-End/scripts/refresh_state.py:96-98`,
  `docs/REBUILD_NOTES.md:194`, evidence in `Back-End/artifacts/`
- What and why: `main(open_holdout: bool = True)` means every invocation of
  `python -m nba.train.run_training` opens the holdout, and nothing records or restricts that.
  The artifact directory is the receipt. Three of the four bundles contain a `holdout` block.
  `20260908T201405Z_53ec040/metrics.json` and `20260908T201448Z_c08071d/metrics.json` are byte
  identical (SHA-256 `4c45ea66...`) despite shipping different feature specs (`feature_spec.json`
  hashes `bcb81a45...` with ten features including `is_playoff`, versus `9b2ba0db...` with nine) and
  different `model.pkl` files. `20260908T202607Z_c08071d/metrics.json` is a third, different holdout
  result (SHA-256 `24630576...`) from the same nine-feature spec: holdout accuracy moved 0.6607 to
  0.6609, holdout ECE 0.0146 to 0.0148, season 2021 accuracy 0.6626 to 0.6634 and ECE 0.0316 to
  0.0329, season 2024 log loss 0.5976 to 0.5975, validation ECE 0.0097 to 0.0100. So two things are
  established from the artifacts alone: the holdout was opened in at least three runs, and the
  pipeline is not bit-reproducible, because an identical spec on identical data produced different
  numbers in the third decimal (one flipped game in the 2021 fold). Meanwhile the documented
  live-refresh path at `Back-End/scripts/refresh_state.py:96-98` calls `run_training.main()` with the
  default, so every future data refresh opens the holdout again and republishes a holdout block for a
  model trained on it. `docs/REBUILD_NOTES.md:194` and the UI both say "opened once". Neither the code
  nor the artifacts support that.
- Fix: flip the default to `def main(open_holdout: bool = False)` at
  `Back-End/nba/train/run_training.py:29` and require an explicit `--open-holdout` argument. Add an
  append-only `Back-End/artifacts/holdout_runs.jsonl` written at
  `Back-End/nba/train/run_training.py:51`, one line per opening with UTC timestamp, git commit,
  `config.py` SHA-256, `spec.names`, and the resulting metrics; refuse to open when a line already
  exists for a different spec hash unless `--force-reopen` is given, and copy the ledger into every
  bundle. Change `Back-End/scripts/refresh_state.py:98` to
  `run_training.main(open_holdout=False)`. Then correct `docs/REBUILD_NOTES.md:194` to state the
  actual number of openings, and set numpy and BLAS thread counts (or pin `OMP_NUM_THREADS=1` in the
  training entry point) so a rerun is bit-identical and the ledger is meaningful.

## Should fix

### The acceptance gate is not a gate, and its margin is smaller than the noise
- Where: `Back-End/nba/config.py:49-51`, `Back-End/nba/train/run_training.py:62-69`
- What and why: `Back-End/nba/config.py:49` says "the model must clear these to ship", but
  `Back-End/nba/train/run_training.py:62-67` only prints `ok_ll` and `ok_acc`; the only condition that
  raises is `beats_elo` at line 68. The model fails the log-loss gate (0.6176 against 0.615) and ships
  anyway, promoted to `CURRENT` at `Back-End/nba/train/run_training.py:141-145`. Separately, the gate
  is not decidable at the precision it is written. From the stored reliability table I estimate the
  per-game sampling standard error of the pooled holdout log loss at 0.0049 (sum over bins of
  n_k p_k(1-p_k) logit(p_k)^2, divided by n squared, square rooted), and the four per-season log losses
  (0.6259, 0.6420, 0.6048, 0.5975) give a season-level standard error of the mean of 0.0101. The
  0.0026 miss is 0.5 and 0.26 of those respectively. Calling that a miss, or a pass, is not a
  measurement. The same applies to the 0.0097 edge over raw Elo: roughly 2 per-game standard errors
  on a marginal basis, and no paired test exists anywhere in the repo to tighten it.
- Fix: either make the gate binding (raise `SystemExit` on `not (ok_ll and ok_acc)`, and do not
  promote `CURRENT`) or rename the constants to `TARGET_HOLDOUT_LOGLOSS` and
  `TARGET_HOLDOUT_ACCURACY` and fix the docstring at `Back-End/nba/config.py:49`. Independently, add
  a `bootstrap_ci(y, p, n_boot=2000, block="season")` helper to
  `Back-End/nba/train/evaluate.py` and store `log_loss_ci`, `brier_ci` and `accuracy_ci` in every
  metrics block, and express the gate as a comparison against the interval rather than the point
  estimate. Also store paired bootstrap intervals for model-minus-Elo per-game log loss.

### The gate value traces back to a measurement that already included the holdout seasons
- Where: `Back-End/nba/config.py:50`, `docs/REBUILD_NOTES.md:109-125`
- What and why: this is the "can the holdout leak in through config constants" question, and the
  answer is yes. `docs/REBUILD_NOTES.md:109-119` records the baseline ladder as "walk-forward,
  12 test seasons 2013-2024, n=14,237", with the chosen architecture at log loss 0.6079, and
  `docs/REBUILD_NOTES.md:123` then sets "Ship target: accuracy 0.66-0.67, logloss 0.605-0.615,
  ECE < 0.020", which is `MAX_HOLDOUT_LOGLOSS = 0.615` and `MIN_HOLDOUT_ACCURACY = 0.655`. Seasons
  2021 through 2024 are inside that 12-season span. So the "pre-registered" threshold was calibrated
  against a measurement that scored the holdout seasons, which means the gate is not independent of
  the data it judges. That does not invalidate the holdout metric itself, but it does invalidate the
  gate as evidence: a threshold set to bracket a number you have already seen will be met or narrowly
  missed almost by construction. Worse, nothing in the artifact records which gate values were in
  force when a given holdout run happened, because `metadata.json` carries no config snapshot, so a
  reader cannot rule out the threshold having moved after the fact.
- Fix: state plainly in `docs/REBUILD_NOTES.md` that the 0.605 to 0.615 band derives from a Phase 1
  ladder that spanned 2013 to 2024, so it is a sanity band and not an independent pre-registration.
  For the next model version, pre-register the gate from the validation block only (2013 to 2020) and
  write it into a committed `Back-End/artifacts/preregistration.json` with the commit that created it,
  hashed into every bundle's `metadata.json`.

### The shipped model's calibrator is a kind no evaluated fold ever used
- Where: `Back-End/nba/train/run_training.py:81-88`, `Back-End/nba/train/train.py:49`
- What and why: every walk-forward fold calibrates on a complete prior season of roughly 1,230 games.
  The shipped artifact calibrates on season 2025 (`"calibration_season": 2025` in the current
  metadata), which is a partial season: the state is as of 2025-12-07, roughly seven weeks of play.
  So the shipped Platt layer is fitted on a few hundred early-season games, a window with its own
  home-advantage and variance profile, and the guard that protects against this is a bare
  `if cal.sum() < 200` at `Back-End/nba/train/run_training.py:82` plus a
  `len(Xcal) > 50` check at `Back-End/nba/train/train.py:49`. Below 50 the calibrator silently becomes
  `None` and the fold is scored uncalibrated with no record. The shipped ECE of 0.0148 was measured
  with full-season calibrators and is therefore not an estimate of the shipped calibrator's
  calibration. Note also that `metadata.json` records `calibration_season` but not the calibration
  row count, so a reader cannot even tell how thin it was.
- Fix: record `"calibration_n"` and `"calibration_is_partial_season"` in `metadata.json` at
  `Back-End/nba/train/run_training.py:129`. Raise the floor at
  `Back-End/nba/train/run_training.py:82` to something defensible (300 or more) and make the
  `platt is None` case at `Back-End/nba/train/train.py:48-52` an explicit recorded field in each
  fold's metrics row rather than a silent branch. Then add one walk-forward variant that calibrates
  on a truncated prior season of the same size as the live one, and report its ECE as the figure that
  applies to the served build.

### The raw-Elo baseline is uncalibrated while the model is calibrated, so the edge is confounded
- Where: `Back-End/nba/train/train.py:91`, `Back-End/nba/train/run_training.py:53-60`,
  `Back-End/nba/features/elo.py:25-26,54-55`
- What and why: `elo_p` is the bare logistic of the rating difference from
  `Back-End/nba/features/elo.py:25-26`, with no fitting and no Platt step, while the model gets a
  Platt layer fitted on season `s-1`. The stored numbers show the baseline is materially
  miscalibrated: holdout ECE 0.0278 for Elo against 0.0148 for the model. The reported edge, 0.6273
  minus 0.6176 equals 0.0097 nats, therefore bundles the value of eight extra features with the value
  of a calibration step that the baseline is denied. I am inferring rather than measuring the split,
  because the code does not compute it, but an ECE of 0.0278 typically costs a few thousandths of a
  nat, which is a non-trivial share of 0.0097. This matters because `beats_elo` at
  `Back-End/nba/train/run_training.py:64,68` is the only enforced gate in the pipeline, and it is
  being judged on an unfair comparison. There is also no Elo-only fitted-and-calibrated logistic
  baseline, which is the one baseline that would isolate what the player and rotation layer, described
  as the core of the model, is actually worth on the holdout.
- Fix: in `Back-End/nba/train/train.py`, add an optional `baseline_specs` argument to `walk_forward`
  so the same fold loop can fit and Platt-calibrate (a) a `D_elo`-only logistic, (b) `D_elo` plus
  `D_rest` plus `D_b2b`, and (c) raw `elo_p` passed through a Platt layer fitted on season `s-1`.
  Store all of them in `metrics.json` as a `baseline_ladder` list and have
  `Back-End/nba/train/run_training.py:55-60` print the ladder from that structure. Judge `beats_elo`
  against the calibrated Elo, not the raw one.

### No ablation or paired-test code exists for the feature decisions the project cites
- Where: `docs/REBUILD_NOTES.md:213-215`, `Back-End/nba/train/run_training.py:134`,
  `Back-End/nba/features/spec.py:107-109`
- What and why: `Back-End/nba/train/run_training.py:134` writes the claim "rotation continuity was
  measured and DROPPED: paired delta -0.00013 logloss (SE 0.00013)" into every artifact's metadata,
  and `Back-End/api/app.py:300-302` surfaces the same claim to the user as a limitation. I grepped the
  whole `Back-End` tree: nothing computes a paired delta or a paired standard error. The same applies
  to the `docs/REBUILD_NOTES.md:117-119` claim of "-0.0081 logloss over Elo+rest, paired SE 0.0012,
  ~7 sigma". `default_spec(with_continuity=True)` exists at `Back-End/nba/features/spec.py:107-109`,
  so the ablation is one flag away, but no script runs it and no artifact records the result. The
  consequence is that the feature set cannot be re-justified from the repository: a future maintainer
  who wants to revisit continuity has to redo an experiment whose fold definition and metric are not
  written down anywhere. Equally, the `is_playoff` drop happened between the run at 201405 and the run
  at 201448, both of which opened the holdout, so at least one feature-set decision was taken while
  holdout numbers were on screen. In this instance the decision was provably harmless, since the
  identical `metrics.json` proves the feature was inert under regular-season-only training, but the
  protocol permitted it and nothing recorded it.
- Fix: add `Back-End/nba/train/ablate.py` with a `paired_delta(y, p_a, p_b, n_boot=2000)` that returns
  the mean per-game log-loss difference, its bootstrap standard error and interval, and a
  `main()` that runs the ladder from the previous item plus the continuity variant over the
  VALIDATION seasons only, writing `Back-End/artifacts/<build>/ablations.json`. Have
  `Back-End/nba/train/run_training.py:132-137` derive the `notes` strings from that file rather than
  hardcoding numbers, so a stale claim cannot survive a code change.

### Rows are dropped silently during matrix construction and the drop is never measured
- Where: `Back-End/nba/features/assemble.py:131-138`, `Back-End/nba/train/train.py:67-69`,
  `Back-End/nba/train/run_training.py:74-75`
- What and why: `matrix_from_frame` swallows `FeatureUnavailable` per row and clears a `keep` bit, with
  no counter, no reason breakdown and no log line. Every metric in the project is then computed on the
  surviving subset. In the current holdout three seasons have 1,230 games and 2024 has 1,223, so seven
  games vanished without explanation. Today that is immaterial. The hazard is structural: a feature
  regression that made `D_elo` or `D_rest` unavailable for, say, early-season games or expansion teams
  would quietly shrink the evaluation set to a non-random, easier subset, and every reported number
  would improve while the product got worse. That is precisely the "broken but looks like it works"
  class the rebuild was meant to eliminate. Note also that `Back-End/nba/features/assemble.py:37-38`
  converts any `TypeError`, `ValueError` or `AttributeError` inside a feature function into NaN, which
  for the six `IMPUTE_PRIOR` features becomes a silent 0.0 at
  `Back-End/nba/features/assemble.py:42-43`, so a renamed `TeamState` attribute would turn a feature
  into a constant rather than raising.
- Fix: have `matrix_from_frame` return a third value, a `collections.Counter` of exception messages,
  and have `Back-End/nba/train/run_training.py:74-75` and `Back-End/nba/train/train.py:67` print it
  and write `"rows_dropped": {"total": n, "by_reason": {...}, "share": x}` plus a per-season breakdown
  into `metrics.json`. Add an assertion in `run_training` that the drop share is below a committed
  threshold (0.5 percent, say) and fail the build above it. Separately, narrow the except clause at
  `Back-End/nba/features/assemble.py:37` so an `AttributeError` raises instead of becoming NaN.

### No test covers the split logic, the metric implementations, or the holdout boundary
- Where: `Back-End/tests/` (four test files; nothing imports `run_training`)
- What and why: 31 tests pass and none of them touch the thing most likely to break silently. There is
  no test that `tr`, `cal` and `te` are disjoint in `walk_forward`; no test that
  `config.HOLDOUT_SEASONS` is absent from any evaluated fold's training mask; no test comparing
  `evaluate.auc` or `evaluate.reliability` against a reference implementation, so the correctness I
  verified by hand today is unprotected; and no test that the shipped artifact's `train_window`
  excludes the holdout, which is exactly the defect in the Urgent section and which a three-line test
  would have caught before it reached the UI. `Back-End/nba/train/leakcheck.py:38`
  (`as_of_violations`) is dead code: nothing in the repo calls it, so no dataset-wide as-of audit has
  ever been run. The as-of check that does run is the per-row one at
  `Back-End/nba/features/assemble.py:27-31`.
- Fix: add `Back-End/tests/test_protocol.py` with: disjointness assertions on the three masks for a
  synthetic season frame; `assert not (set(config.HOLDOUT_SEASONS) & set(seasons_in_training_mask))`
  for every validation fold; `evaluate.auc` against `sklearn.metrics.roc_auc_score` on a fixed seeded
  sample including ties; `evaluate.reliability` against a hand-computed table; and a test that loads
  `artifacts/CURRENT`'s `metadata.json` and asserts either that `train_window.to_season` is below
  `min(config.HOLDOUT_SEASONS)` or that `metrics.json` carries the
  `holdout_describes_artifact: false` flag. Also call `as_of_violations` once over the full training
  frame in `test_no_leakage.py` and assert zero.

## Nice to fix

### ECE is a single four-decimal number that averages away the error in the bin that matters most
- Where: `Back-End/nba/train/evaluate.py:46-61`, `Front-End/src/components/ModelHonestyPanel.js:36`
- What and why: the implementation is correct for what it is: ten equal-width bins, cumulative
  weighted absolute gap, right edge inclusive at the top bin only
  (`Back-End/nba/train/evaluate.py:53`). I reproduced the stored 0.0148 exactly from the shipped
  reliability table. The problem is interpretive. Equal-width ECE is blind to miscalibration that
  cancels inside a bin: I built a predictor with p uniform on [0.5, 0.6) whose true rate is 0.52 below
  0.55 and 0.58 above, a genuine mean absolute miscalibration of 0.013, and
  `reliability(y, p, n_bins=10)` returns an ECE of 0.00005, a 260-fold understatement; at 20 bins it
  returns 0.0045 and at 50 bins 0.0064. On the real holdout the bins are all populated so the estimate
  is not grossly flattering, but the single number still hides the shape. The largest bin, 0.5 to 0.6
  with 1,003 games, a fifth of the whole holdout, is predicted at 0.5501 against an observed 0.5813,
  a +0.0312 gap at 1.99 binomial standard errors; the 0.3 to 0.4 bin is -0.0330 at 1.61 standard
  errors. Those are the predictions a user sees most often, and the panel reports 0.0148 with no bin
  detail and no interval.
- Fix: have `reliability` also return equal-mass bins and a maximum calibration error, store both in
  `metrics.json`, and add per-bin Wilson intervals to the returned rows. Surface the reliability curve
  with intervals in the UI rather than only the scalar at
  `Front-End/src/components/ModelHonestyPanel.js:36`, and state the bin count beside the number.

### The live confidence tier is anchored to a 2021-2024 base rate
- Where: `Back-End/api/app.py:71-84,229,253-254`
- What and why: `_confidence(p, fold_base)` measures distance from `fold_base`, which is
  `hold.get("always_home", 0.55)`, the pooled 2021-2024 holdout home-win rate of 0.553. The served
  predictions are for the 2025-26 season. Anchoring "coin_flip" against "strong", and
  `edge_over_baseline`, to a four-year-old base rate from a different window means the tier boundaries
  drift as the league's home advantage drifts, and the UI line at
  `Front-End/src/components/ModelHonestyPanel.js:41-44` quotes that same stale rate as what
  "always picking the home team gets". The reasoning behind using the base rate rather than 0.5
  (`Back-End/api/app.py:72-76`) is sound; the source of the number is wrong.
- Fix: compute the current-season home-win rate in `build_serving_state`, store it in `metadata.json`
  as `"base_rate_current_season"` with its game count, and use that in `_confidence` and
  `edge_over_baseline`, falling back to the holdout rate only when the current season has fewer than
  200 games. Label the UI figure with the season it came from.

### `summarize` computes the per-season dispersion and is never called
- Where: `Back-End/nba/train/train.py:100-108`
- What and why: the one function in the training package that produces a dispersion measure,
  `log_loss_sd`, is dead: nothing imports or calls it (verified by grep across `Back-End`). The
  per-season rows are stored, so the number can be recovered, but it is never computed, printed or
  shipped. Had it been wired in, the 0.0203 season-level standard deviation would have been visible
  next to the 0.0026 gate margin from the first run.
- Fix: call `summarize(val_rows, "validation")` and `summarize(h_rows, "holdout")` in
  `Back-End/nba/train/run_training.py` and store both under a `dispersion` key in `metrics.json`,
  then print `log_loss_mean +/- log_loss_sd` in the gate line at
  `Back-End/nba/train/run_training.py:65-67`.

### Folds can be skipped silently
- Where: `Back-End/nba/train/train.py:79-80`
- What and why: `if tr.sum() < 500 or te.sum() < 100: continue` drops a requested test season with no
  warning and no record. The pooled metric would then silently describe fewer seasons than the label
  implies, and `metrics.json` has no field listing requested versus scored seasons. Currently all
  four holdout seasons scored, so this is latent.
- Fix: log a warning and record `"seasons_requested"` and `"seasons_scored"` in the returned summary,
  and raise if any requested holdout season was skipped.

### The Elo block is not marked UNSWEPT although the notes say it was never tuned
- Where: `Back-End/nba/config.py:22-29` against `Back-End/nba/config.py:31` and
  `docs/REBUILD_NOTES.md:254-258`
- What and why: the player-shrinkage block carries an explicit "UNSWEPT: measured result is a lower
  bound" marker; the Elo block does not, even though `docs/REBUILD_NOTES.md:256-257` says "K, HFA,
  carryover were defaults, never tuned". A reader of `config.py` alone would conclude the Elo
  constants were chosen on evidence. They were not.
- Fix: add the same UNSWEPT marker to `Back-End/nba/config.py:22`.

### A stale comment points at a feature that no longer exists
- Where: `Back-End/tests/test_no_leakage.py:72-74`
- What and why: the comment explains that playoff classes are included because `is_playoff` would
  otherwise be constant, but `is_playoff` was dropped from the spec
  (`Back-End/nba/features/spec.py:67-69` keeps it as a non-shipped constant). The widened 2010-onward
  slice is now unexplained, which will confuse the next person deciding whether it is safe to narrow.
- Fix: update the comment, or narrow the slice to the regular-season modelling window to match
  `test_new_features_are_not_season_constant`.

## Improvements to existing systems

### Make the permutation control test what readers think it tests
- Where: `Back-End/tests/test_no_leakage.py:97-118`
- What and why: this test shuffles `h_win` on the already-built frame and asserts the model cannot
  beat the base-rate entropy floor. Scoring against the measured floor rather than a hardcoded
  constant is the right call and the notes are right to flag that. But because the features are built
  before the permutation, every outcome-derived feature (Elo, `std_net`, `pm_weighted`, the Game Score
  talent layer) still carries true-outcome information; the permutation merely detaches it from the
  row's new label. The test therefore bounds only one failure mode, a feature that literally contains
  its own row's label. It cannot detect same-game or future-window contamination, which is the actual
  defect the old pipeline had (D3, full-season aggregates). The docstring's "the model must do no
  better than the base rate" invites a stronger reading than the construction supports.
- Fix: add a second control that permutes the labels on the raw spine and then rebuilds Elo, rest,
  rotation and form from the permuted outcomes, so the whole derived chain is downstream of noise.
  That version does test for future-information leakage. Keep the existing test, and tighten the
  docstring to say which mode each one covers. Also consider making the 0.005 tolerance at
  `Back-End/tests/test_no_leakage.py:117` a function of the fold size rather than a literal.

### Bind every artifact to the code, config and data that produced it
- Where: `Back-End/nba/train/run_training.py:23-26,116-138`
- What and why: `_bundle_id` hashes only `spec.names` and `n_games`, so the seven-character suffix in
  a build id is a feature-set hash, not a git commit. `metadata.json` records `spec_hash` over feature
  names, and nothing else about provenance: no git SHA, no `config.py` hash, no data fingerprint, no
  library versions. That is why I could not tell from the artifacts whether the two bundles sharing
  the suffix `53ec040` ran the same code, and why the gate thresholds in force at the time of each
  holdout run are unknowable. For a project whose entire credibility rests on protocol discipline,
  provenance is the load-bearing field.
- Fix: in `Back-End/nba/train/run_training.py:116-138`, add `"git_commit"` (from
  `git rev-parse HEAD`, plus a `"dirty": bool` flag from `git status --porcelain`),
  `"config_sha256"` over the bytes of `Back-End/nba/config.py`, `"data_fingerprint"` as
  `{rows, min_season, max_season, sha256 of a sorted gameId column}` for the training frame, and
  `"library_versions"` for numpy, pandas and scikit-learn. Include `git_commit[:7]` in `_bundle_id`
  alongside the spec hash.

### Keep the recency weighting convention identical between the evaluated folds and the shipped fit
- Where: `Back-End/nba/train/train.py:82` against `Back-End/nba/train/run_training.py:82-85`
- What and why: `walk_forward` anchors the half-life decay at `s-1`, one season past the end of its
  training window, so the newest training season carries weight `0.5**(1/6) = 0.891`. The final fit's
  normal branch anchors at `last` with `tr` running to `last-1`, which reproduces that exactly, so the
  current artifact is fine. The fallback branch at `Back-End/nba/train/run_training.py:83-84` moves
  `tr` back to `last-2` but leaves the anchor at `last`, so the newest weight becomes
  `0.5**(2/6) = 0.794` and the entire weight vector is scaled by 0.891. Because scikit-learn's
  `LogisticRegression` applies sample weights to the data term only while `C` is fixed, scaling all
  weights by a constant is equivalent to scaling `C`, so the fallback fit is regularised about 11
  percent more strongly than any evaluated fold. The fallback branch is exactly the one that fires
  during early-season refreshes, which is the common case once live updates exist.
- Fix: compute the anchor from the calibration season rather than from `last`:
  `anchor = int(ssn[cal].max())` and `w = 0.5 ** ((anchor - ssn[tr]) / config.RECENCY_HALFLIFE_SEASONS)`
  in both branches, which makes the shipped fit use the same convention as
  `Back-End/nba/train/train.py:82` in either case. Add a test asserting that the maximum sample weight
  in the shipped fit equals the maximum in a walk-forward fold.

### Extend the fail-fast bundle contract to catch a degenerate serving state
- Where: `Back-End/nba/api/bundle.py:38-45`
- What and why: the contract checks feature count and feature names. It does not check that the
  serving state produces non-degenerate feature values. Given the silent NaN-to-prior path at
  `Back-End/nba/features/assemble.py:37-43`, a serving state where, say, every team's `talent` is NaN
  would load cleanly, serve 0.0 for `D_talent`, `D_pm`, `D_avail`, `D_n_rot`, `D_hhi` and
  `D_std_net`, and return confident probabilities driven by Elo and rest alone, with the explanation
  panel showing six flat bars. The parity tests cover the current build, but nothing checks at
  startup.
- Fix: at the end of `StateBundle.__init__`, build vectors for a fixed sample of team pairs (ten,
  say), assert every spec column has more than one distinct value across them and that no column is
  entirely at its declared prior, and raise `BundleError` otherwise. Also record in the bundle, at
  build time, the share of serving teams whose `talent` and `avail_share` are NaN, and expose it on
  `/api/health`.

### Disclose imputation in the prediction response
- Where: `Back-End/nba/features/assemble.py:42-43`, `Back-End/api/app.py:199-208,287-303`
- What and why: six of the nine features impute 0.0 for the home-minus-away differential when either
  side's value is missing. Imputing zero on a differential is a claim that the two teams are equal on
  that dimension, which is a substantive assertion, not a neutral default, and the model has no
  missingness indicator so it cannot learn to widen its uncertainty on such rows. The API response
  does not say which features were imputed, and no metric in `metrics.json` is broken out by
  imputation status, so nobody knows whether the model is worse on those rows.
- Fix: have `build_matchup_vector` optionally return the list of imputed feature names (or expose a
  `build_matchup_vector_with_provenance`), include it in the `/api/predict` payload as
  `explanation.imputed_features`, show it in the honesty panel, and add an `imputed_any` stratum to
  the holdout evaluation so `metrics.json` reports log loss and ECE separately for complete and
  imputed rows.

## New things to add

### A prequential estimate for the recipe the artifact actually uses
- Where: new, alongside `Back-End/nba/train/run_training.py`
- What and why: the deepest problem in my lane is that the project has an excellent estimate of the
  wrong thing. The fold metrics estimate "how well does this recipe do when trained through s-2 and
  calibrated on a full season s-1". The served artifact is trained through `last-1` and calibrated on
  a partial `last`. Nobody has measured that. A rolling-origin prequential evaluation that replicates
  the exact shipped recipe (train through `t-1`, Platt on the partial season up to date `t`, score the
  next two weeks, roll forward) would produce a number that genuinely describes the thing being
  served, and it would be honest to put in the UI.
- Fix: add `Back-End/nba/train/prequential.py` running that loop over the last three seasons at
  two-week steps, reporting pooled log loss, Brier, accuracy and ECE with block-bootstrap intervals,
  and store it in `metrics.json` as `"shipped_recipe_prequential"`. Point
  `Front-End/src/components/ModelHonestyPanel.js` at that block instead of `holdout`.

### A probability interval that is validated before it is drawn
- Where: new; the gap is acknowledged at `docs/REBUILD_NOTES.md:259-261`
- What and why: the notes already propose constructing an 80 percent interval from the empirical
  spread of holdout outcomes per predicted-probability bin. What is new from my side is the
  measurement that shows the construction needs care: in the modal 0.5 to 0.6 bin the observed rate
  is 0.0312 above the predicted mean at 1.99 binomial standard errors, so an interval built from that
  bin's empirical spread would inherit a residual bias as well as the sampling noise. An interval must
  be built from the prequential evaluation above (so it describes the served recipe), be
  bias-corrected per bin, and then be validated by its own coverage check: the share of holdout
  outcomes inside the nominal 80 percent band should be 0.80 plus or minus its own standard error
  before the UI is allowed to draw it.
- Fix: add `Back-End/nba/train/intervals.py` producing per-bin bias-corrected bands plus a coverage
  report, store both in `metrics.json`, and gate the UI element on
  `coverage_within_tolerance == true`.

### A drift monitor on the live feature distribution
- Where: new; `Back-End/nba/features/state_store.py` and `Back-End/api/app.py` are the hooks
- What and why: the model's scaler means and scales are frozen in `metadata.json` from the
  2000-2024 fit. Nothing compares the live serving state against them. If league-wide pace, rotation
  depth or net-rating dispersion drifts, or if a data refresh changes a column's units, the features
  move away from the fitted distribution and the probabilities degrade with no signal. This is the
  silent-degradation risk that outlives every one-off validation.
- Fix: at bundle build time, store the training distribution of each feature (mean, sd, and the 5th,
  50th and 95th percentiles). At serve time compute the same statistics across all 30 by 29 possible
  matchups, expose the standardised shift per feature on `/api/health`, and warn in the UI when any
  feature's live median sits beyond, say, 1.5 training standard deviations from its training median.

### A per-season and per-stratum breakdown in the honesty panel
- Where: new, consuming the existing `holdout_per_season` rows
- What and why: `metrics.json` already stores the four per-season holdout rows, and they tell a story
  the single pooled number hides: log loss 0.6259, 0.6420, 0.6048, 0.5975, a spread of 0.0445 between
  the best and worst season, with 2022 materially worse. A user shown "log loss 0.6176" learns less
  than one shown the season range, and the spread is the most honest available expression of how much
  the number might move next season.
- Fix: return `holdout_per_season` from `/api/model`, render it as a small table or sparkline in
  `Front-End/src/components/ModelHonestyPanel.js`, and add strata (home favourite versus underdog,
  back-to-back versus rested, first 20 games of a season versus later) to the holdout evaluation so
  the panel can say where the model is weakest.

## Notes for the next review

1. The single most checkable thing: open `Back-End/artifacts/CURRENT`, read that bundle's
   `metadata.json`, and compare `train_window.to_season` against `min(config.HOLDOUT_SEASONS)`. If
   `to_season` is still 2024 or later while the UI still says "seasons the model never saw", the
   Urgent item has not been fixed, whatever else changed.
2. Count the bundles under `Back-End/artifacts/` that contain a `holdout` key in `metrics.json`. Today
   that is 3 of 4. If a `holdout_runs.jsonl` ledger now exists, read it and check whether the number
   of openings matches what `docs/REBUILD_NOTES.md` claims.
3. Re-run the pipeline twice on identical data and diff `metrics.json`. Today an identical spec on
   identical data produced different numbers in the third decimal (SHA-256 `4c45ea66...` versus
   `24630576...`). If that is still true, the thread-count fix was not applied and no metric should be
   quoted to four decimal places.
4. Numbers to carry forward for comparison: pooled holdout log loss 0.6176 with a season-level
   standard error of the mean of 0.0101 and an estimated per-game standard error of 0.0049; per-season
   log losses 0.6259, 0.6420, 0.6048, 0.5975; the 0.5 to 0.6 reliability bin at predicted 0.5501
   versus observed 0.5813 on 1,003 games; model minus raw-Elo log loss gap 0.0097. Any claimed
   improvement smaller than about 0.010 on this holdout is not distinguishable without a paired test.
5. `Back-End/nba/train/evaluate.py` AUC, log loss and Brier were verified exact against scikit-learn
   on 2026-11-17. If `Back-End/tests/test_protocol.py` now exists with those comparisons, that check
   does not need redoing; if it does not, redo it, because the implementations are hand-rolled and
   unprotected.
6. I did not start the API server, so no claim here rests on a live response. A reviewer who can run
   it should check whether any served prediction has imputed features and whether the response
   discloses it.

## Independent verification

An independent skeptic re-opened every file cited in the Urgent section and tried to break each
claim. Everything below is what was actually read or run. Nothing else in this document was changed.

### Claim 1: "The headline metrics do not describe the artifact being served, and the UI claims the opposite"

**Verdict: Partly (real, but the headline overstates it). Corrected severity: should-fix.**

Evidence, all verified:

- `Back-End/nba/train/run_training.py:80` sets `tr = reg & (ssn >= config.TRAIN_FROM_SEASON) & (ssn <= last - 1)`,
  and `:84` falls back to `last - 2` when the final season is partial. `Back-End/nba/config.py:42`
  gives `TRAIN_FROM_SEASON = 2000` and `:45` gives `HOLDOUT_SEASONS = (2021, 2022, 2023, 2024)`.
- The served bundle is `20260908T202607Z_c08071d` (`Back-End/artifacts/CURRENT`). Its
  `metadata.json` records `train_window {from_season: 2000, to_season: 2024, n_games: 30017}` and
  `calibration_season: 2025`. So all four holdout seasons sit inside the final fit. The overlap is
  real and complete, not partial.
- `Back-End/api/app.py:112-114` (the `/api/model` holdout block) and `:251-253` (the `/api/predict`
  meta holdout block) both ship the holdout numbers next to `train_window` at `:110` and `:250`.
  Both line citations are exact.
- `Front-End/src/components/ModelHonestyPanel.js:27-28` reads "from seasons the model never saw
  during training or tuning, scored once" and `:63` renders
  `trained ${meta.train_window.from_season}-${meta.train_window.to_season}`, which resolves to
  "trained 2000-2024". The contradiction is on screen at the same time, inside the same panel.
  `START_HERE.md:5` carries the same wording.
- Attempted refutation: is it disclosed anywhere else? No. `Back-End/api/app.py:296-305` lists four
  limitations (no injury feed, no lineup data, nothing from today, state as of date) and none of them
  mentions the refit. `Back-End/nba/train/leakcheck.py` contains no occurrence of "holdout" (grepped),
  and no test in `Back-End/tests/` references it either. So it is not handled elsewhere.

Why this is Partly and not Confirmed:

1. The finding's own headline, "the headline metrics do not describe the artifact being served", is
   stronger than the mechanism supports. The walk-forward protocol at `Back-End/nba/train/train.py:76-78`
   (`tr <= s-2`, `cal == s-1`, `te == s`) is an unbiased estimate of the recipe applied with data up to
   the game being predicted, which is exactly the regime the served model operates in. No number in
   `metrics.json` is inflated by the refit.
2. The games a user can actually query are in season 2025 (`metadata.json` `latest_season: 2025`,
   `state_as_of 2025-12-07`), which is outside `train_window` 2000-2024 entirely. So no user-facing
   probability is an in-sample prediction. The claim "no out-of-sample estimate of any kind exists for
   it" is literally true of the fitted coefficients, and is also true of essentially every model that
   is refit on all data before deployment, which is what `docs/ARCHITECTURE_PLAN.md:336` pre-specified
   before the holdout was ever opened. This was designed, not slipped in.
3. What survives is precisely the narrower point the finding itself concedes in its last sentence: the
   sentence at `ModelHonestyPanel.js:27-28` is false as written about the build whose `build_id` is
   printed eleven lines below it. That is a wording and attribution defect in the one panel built to be
   literally true, which is worth fixing promptly, but it does not produce a wrong answer, lose data,
   or leak anything.

The proposed fix (compute the overlap in `run_training`, pass it through as
`holdout.describes_served_model`, branch the sentence) is sound and cheap. Keep it, at should-fix.

### Claim 2: "'Scored once' is false: the holdout was opened at least three times, with two distinct results"

**Verdict: Partly. The count is right; the stated cause and the blast radius are both wrong.
Corrected severity: should-fix.**

What checks out:

- `Back-End/nba/train/run_training.py:29` is `def main(open_holdout: bool = True):`, and `:49-69` is
  the only guard: the default opens the holdout and nothing is logged, counted or refused.
- Three of the four bundles under `Back-End/artifacts/` carry a `holdout` block, written at
  `run_training.py:111-113`. Verified: `20260908T201405Z_53ec040`, `20260908T201448Z_c08071d`,
  `20260908T202607Z_c08071d`. The fourth, `20260908T201337Z_53ec040`, holds only `model.pkl`,
  `calibrator.pkl` and `feature_spec.json`, so that run died inside `build_serving_state()` at
  `run_training.py:105` before writing metrics. The holdout evaluation code therefore ran at least
  three times, while `docs/REBUILD_NOTES.md:194` and `ModelHonestyPanel.js:28` both say "once". That
  part of the claim stands.
- `sha256sum` confirms `20260908T201405Z_53ec040/metrics.json` and
  `20260908T201448Z_c08071d/metrics.json` are byte identical (`4c45ea66...`) while
  `20260908T202607Z_c08071d/metrics.json` differs (`24630576...`), exactly as stated.

What is refuted, and this is the substantive correction:

- The byte-identical pair is not an anomaly, it is the expected result, and the code says so in
  advance. `Back-End/nba/features/spec.py:61-69` documents `is_playoff` as "MEASURED INERT ...
  constant 0 in every training row and the fitted coefficient is exactly +0.0000", because
  `Back-End/nba/train/train.py:72` and `:76-78` restrict every fold to `CLASS_REGULAR`. A column that
  is identically zero in both the fit rows and the scored rows cannot move a single prediction, so the
  ten-feature and nine-feature runs must produce identical metrics. The spec change between those two
  openings was provably information-free with respect to the holdout. The finding presents this pair as
  evidence of something wrong; it is evidence of the opposite.
- The third result is NOT solver nondeterminism, so "the pipeline is not bit-reproducible" is not
  supported and `OMP_NUM_THREADS=1` would not have prevented it. Diffing the two `metadata.json`
  files shows `scaler_mean` and `scaler_scale` changed for exactly two columns, `D_talent` and
  `D_pm`, while `D_elo`, `D_avail`, `D_n_rot`, `D_hhi`, `D_rest`, `D_b2b` and `D_std_net` are
  identical to full float64 precision. A StandardScaler mean that shifts by 5.7e-5 over 30,017 rows is
  orders of magnitude too large for summation-order noise; the input column changed. Confirmed by file
  times in `Back-End/data/interim/`: `player_games.pkl` was rewritten at 16:25:52 and `rotation.pkl`
  at 16:25:57, between the second opening (bundle written 16:14:50) and the third (16:26:09), while
  `elo.pkl`, `rest.pkl`, `team_form.pkl` and `team_games.pkl` all still date from 16:02 to 16:05 and
  were untouched. The player ratings were regenerated and the holdout was then re-scored on changed
  features. Different cause, and it means the fix has to be a guard on reopening, not a threading pin.
- The blast radius is negligible, and there is positive evidence against holdout-driven selection.
  Pooled holdout log loss is 0.6176 in both results, accuracy moves 0.6607 to 0.6609 (about one game
  in 4,913), and the per-bin reliability counts move by one or two games. All three gate verdicts at
  `run_training.py:62-67` are unchanged. Critically, the shipped build has the WORSE calibration of the
  two (ECE 0.0148 against 0.0146). Anyone selecting on the holdout would have shipped the other one.
  No decision in this repository can be shown to have been made off a holdout number.
- One cited line is wrong. `Back-End/scripts/refresh_state.py:96-98` sits inside
  `def rebuild(train: bool = False)` at `:86`, and the call is gated by `if train:` at `:96`. The flag
  is wired at `:109` (`--train`) and `:130` (`rebuild(train=args.train)`). A plain `--rebuild` prints
  the message at `:100-101` and trains nothing, and `--status` or no flags returns at `:118-128`. So
  it is not true that "every future data refresh re-opens it": re-opening requires someone to type
  `--train`. The latent hazard is real, the stated trigger is not.

What should actually be done, in priority order: default `open_holdout` to `False` at
`run_training.py:29` and require an explicit flag; have `refresh_state.py:98` pass
`open_holdout=False`; add the append-only ledger so the count is a recorded fact rather than an
archaeology exercise; and correct `docs/REBUILD_NOTES.md:194` and `ModelHonestyPanel.js:28` to state
what the protocol actually guarantees, which is that no decision was made against the holdout, rather
than that the code ran once. Drop the `OMP_NUM_THREADS` item, which addresses a cause that is not
present.

### Bench notes

- `cd Back-End; .venv\Scripts\python.exe -m pytest tests/ -q` gives 31 passed in 5.10s, so neither
  issue is caught by the suite and neither breaks it.
- Every file and line citation in the two Urgent findings above resolves to the line claimed. No
  fabricated references were found.
- Both findings are documentation and labelling defects, not computational ones. The numbers in
  `Back-End/artifacts/20260908T202607Z_c08071d/metrics.json` are honestly produced by the protocol in
  `Back-End/nba/train/train.py`; what is wrong is the sentence wrapped around them.
