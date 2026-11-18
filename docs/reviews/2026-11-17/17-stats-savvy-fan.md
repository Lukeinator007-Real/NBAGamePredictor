# Review: 17-stats-savvy-fan (analytics-literate fan)

## Grade: 6/10

The scaffolding around this model is better than almost anything a hobbyist ships: walk-forward
folds with a one-shot holdout, a pre-registered gate the author then refused to retune against
(docs/REBUILD_NOTES.md:205-209), per-fold base rates instead of one hardcoded 55%
(Back-End/nba/train/evaluate.py:1-5), a raw-Elo "has it learned anything" gate that aborts the build
on failure (Back-End/nba/train/run_training.py:68-69), and an explanation layer whose arithmetic
actually reconciles with the headline (Back-End/nba/explain/contributions.py:44-68). Pooled
calibration is close to honest: the two most populated reliability bins are off by 3.1 and 0.15
points of win probability (artifacts/20260908T202607Z_c08071d/metrics.json, holdout reliability rows
0.5-0.6 and 0.6-0.7). That is a real model, not a demo. But the thing this product sells, the player
layer, is a toy wearing a serious pipeline's clothes. Player quality is career-cumulative Hollinger
Game Score per 36 with no aging curve, no recency weight, no opponent adjustment, no teammate
adjustment and no replacement baseline (Back-End/nba/features/player_index.py:25-98). The
consequences are visible in the shipped serving state, not hypothetical: Kevin Love is rated the
best player on the Jazz (16.55 GS/36 against Markkanen's 15.99), Chris Paul is the 14th-best player
in the league and Russell Westbrook is the Kings' best. Worse, because team strength is a
minutes-weighted *mean* of per-36 rates with the absent player's minutes simply deleted rather than
backfilled (Back-End/nba/features/state.py:34-55), marking a below-average rotation player out
makes the team's talent number go UP, and the measured mark-out impacts invert: on Denver, removing
26-minute starter Spencer Jones costs 1.19 points of win probability while removing 12-minute backup
Jonas Valanciunas costs 3.02. The "Why" panel then narrates that improvement in plain English as a
rotation upgrade. A model that mis-orders which players matter, inside the panel built to explain
which players matter, cannot score above the middle no matter how clean the folds are. It is not
lower than 6 because the headline probability is still a calibrated, Elo-beating number with a
visible counter-case and a confidence tier measured from the base rate rather than from 50%
(Back-End/api/app.py:71-84), and because the honesty panel genuinely refuses to oversell
(Front-End/src/components/ModelHonestyPanel.js:40-45).

### What would raise this by 1 point
- `RosterState.aggregates` conserves 240 team minutes: a removed player's minutes are reassigned to
  a replacement-level slot (or pro-rata to the remaining players), so no mark-out can raise
  `talent` (Back-End/nba/features/state.py:34-55). Checkable: for every team in the serving state
  and every player on it, `talent_after <= talent_before` whenever the player's gs36 is above
  replacement, and the Denver ordering (Spencer Jones out against Valanciunas out) reverses.
- A recency or aging weight on the player rating, so `gs36` reflects roughly the last one to two
  seasons instead of a whole career (Back-End/nba/features/player_index.py:79-87). Checkable: Kevin
  Love is no longer the Jazz's top-rated player, and Chris Paul is no longer top-20 league wide.
- `D_pm` is either removed or moved out of the `player_talent` group, because at r=0.849 with
  `D_elo` (measured on the 4,913 holdout games) it is mostly team strength being billed to players
  (Back-End/nba/features/spec.py:45, Back-End/nba/explain/contributions.py:25-32).
- The Players tab's "rating" chip equals the model's `talent` for all 30 teams, which today it does
  not for 24 of them (Front-End/src/components/PlayerImpactPanel.js:88,95; Back-End/api/app.py:235).
- The "Rest and schedule" bar stops appearing with the same constant value on every matchup
  (Back-End/nba/features/state_store.py:88-91).

### What would raise this by 3 points
- A player rating that is opponent-adjusted and role-aware: at minimum a per-possession box-score
  rating with a replacement baseline (BPM/VORP style, which already exist in
  data/processed/player_season_features.csv), at best a ridge-regularised plus-minus. The gate is a
  measurement, not a vibe: it must beat the current `D_talent` on validation log loss with the
  existing walk-forward harness, reported as a paired delta with an SE, exactly as
  docs/REBUILD_NOTES.md:118-122 did for the player layer itself.
- Schedule-adjusted team form instead of raw season-to-date net rating
  (Back-End/nba/features/team_form.py:32-34), reported alongside the raw figure so a fan can see
  the strength-of-schedule correction.
- A served margin estimate (point spread) derived from the same model family and validated against
  actual margins, not reverse-engineered from the win probability.
- Per-team and per-season accuracy plus a browsable backtest: pick a team, see its last 50 games,
  the model's pre-game probability, and the result.
- The serving snapshot moves within the current season, and the Elo season-carryover regression is
  applied at serve time when the requested date crosses a season boundary
  (Back-End/nba/features/elo.py:63-66 against Back-End/nba/features/state_store.py:87).

## What I looked at

Read in full: Back-End/nba/features/player_index.py, rotation.py, elo.py, spec.py, state.py,
state_store.py, assemble.py, team_form.py, rest.py, spine.py; Back-End/nba/train/train.py,
run_training.py, evaluate.py, leakcheck.py; Back-End/nba/explain/contributions.py, narrative.py;
Back-End/nba/api/bundle.py, teams.py; Back-End/api/app.py; Back-End/nba/config.py, paths.py;
Front-End/src/App.js, hooks/usePrediction.js, components/KeyFactorsPanel.js,
ProbabilitySplitBar.js, PlayerImpactPanel.js, ModelHonestyPanel.js; docs/REBUILD_NOTES.md;
README.md and START_HERE.md (claims only).

Measured read-only against the shipped bundle artifacts/20260908T202607Z_c08071d: the metadata
coefficients and scaler, the Platt calibrator (slope 1.0836, intercept -0.0601), metrics.json
per-season and reliability rows, and team_state.pkl (all 30 rosters). Computed the 9x9 feature
correlation matrix on the 4,913 holdout games via `build_training_frame` plus `matrix_from_frame`
(reads only, no fitting), and ran the shipped model forward on hand-built matchups to measure
mark-out effects. Ran the test suite: 31 passed.

Deliberately not covered: general code organisation, API surface design, front-end styling,
accessibility, devops, security, and the generic uncertainty-quantification argument (other
reviewers hold those lenses). I did not retrain anything and did not write to data/ or artifacts/.

## Strengths

### The leakage discipline is real and it is testable
- Where: Back-End/nba/train/train.py:9-16, Back-End/nba/features/elo.py:6-9,
  Back-End/nba/features/rotation.py:4-9
- What and why: Fit on seasons through s-2, calibrate on s-1, score s once. Elo is a single
  sequential pass that stores the pre-game rating. The rotation rollup pivots players onto the
  team's calendar so absences become zeros rather than being skipped, which is the one detail most
  public rotation models get wrong. The holdout log loss (0.6176) sitting worse than validation
  (0.6078) is itself evidence the protocol was honoured.
- Fix: nothing. Keep it.

### Game Score per 36 is at least a defensible shrunk estimator, and the shrinkage is explicit
- Where: Back-End/nba/features/player_index.py:84-98, Back-End/nba/config.py:32-33
- What and why: `36*(cum_gs + K*LG/36)/(cum_min + K)` with K=400 minutes is a proper
  empirical-Bayes shrink toward a stated league prior, and `validate_player_index` asserts the
  output stays in a sane range (player_index.py:111-114). A 12-minute career cannot produce a +130
  rating, which is the failure mode of every naive per-36 leaderboard.
- Fix: nothing structural, but see the aging finding below.

### The pre-1996 plus-minus guard is the kind of check almost nobody writes
- Where: Back-End/nba/features/player_index.py:126-137, Back-End/nba/config.py:18
- What and why: Before 1996 `plusMinusPoints` is the team differential copied onto every player
  row. The guard measures the share of team-games where it varies across players, rather than a
  `nunique()<=1` check that would miss it. That is exactly the right test, and it correctly cuts
  the player layer off at 1996.
- Fix: nothing.

### Attributions are in log-odds and the identity is asserted on every request
- Where: Back-End/nba/explain/contributions.py:1-17,88-90, Back-End/api/app.py:281
- What and why: Probability-unit waterfalls do not sum through the logistic link, and nearly every
  consumer-facing model UI gets this wrong. This one refuses to, and surfaces a warning banner if
  reconciliation fails (Front-End/src/components/KeyFactorsPanel.js:26-31).
- Fix: nothing.

### Confidence is measured from the home base rate, not from 50%
- Where: Back-End/api/app.py:71-84, Front-End/src/components/ProbabilitySplitBar.js:84-91,121-126
- What and why: A 58% home pick is almost exactly the always-home baseline, and the UI draws that
  baseline as a tick on the same axis. This is the single most fan-literate decision in the product.
- Fix: nothing.

## Urgent (fix now)

### Marking a player out raises his team's talent rating, and the panel narrates the improvement
- Where: Back-End/nba/features/state.py:34-55 (`aggregates`),
  Back-End/nba/explain/narrative.py:31-37
- What and why: `talent` is `sum(w*gs36)/sum(w)` over the players still available. Removing a player
  whose `gs36` is below the team's weighted mean removes a below-average term, so the mean rises,
  and the removed minutes are never backfilled by anyone. Measured on the shipped bundle (Jazz home
  against Kings): base talent 11.82; mark out Ace Bailey (30.2 projected minutes) and talent rises
  to 12.18; mark out Svi Mykhailiuk (25.6 minutes) and it rises to 12.10; mark out Isaiah Collier
  and it rises to 11.97. Five of the seven Jazz players I tested raise the number when removed. The
  "Why" panel's player_talent sentence then reads that the team's rotation now grades higher, with
  the edge assigned to the team that just lost a starter. The net win probability still falls, but
  only because `D_avail` falls, so the headline is roughly right for the wrong reason and the stated
  reason is backwards. Ordering breaks too (Denver home against Boston): out Spencer Jones, 26.3
  minutes, -1.19 points; out Jonas Valanciunas, 12.5 minutes, -3.02 points. The model says a
  12-minute backup matters more than a 26-minute starter. For the one interactive feature in the
  product, that is a wrong answer reaching the user.
- Fix: conserve team minutes in `aggregates`. Keep `exp_total` fixed (it already sums to about 240
  per game) and fill the removed weight with a replacement-level slot: `w_repl = exp_total - sum(w)`
  at `gs36 = REPLACEMENT_GS36` (a new config constant, estimated as the minutes-weighted gs36 of
  players in the 0.5 to 10 projected-minute band, roughly 7 to 8 on the current data), then compute
  `talent` over the available players plus that slot. Add a test asserting that for every team in
  team_state.pkl and every player with `gs36 > REPLACEMENT_GS36`, forcing him out does not increase
  `talent` and does not increase the home probability when he is on the home side.

### The player rating has no aging curve, so retired-level veterans rate as stars
- Where: Back-End/nba/features/player_index.py:79-87,94-98 (plain `cumsum` over the whole career),
  Back-End/nba/config.py:31-34 (no half-life for player ratings)
- What and why: `cum_gs`/`cum_min` are career-to-date totals with every season weighted equally, so
  a 2008 prime season counts exactly as much as last week. With K=400 minutes of shrinkage, any
  player with a long career is pinned to his career average and cannot move. Observed in the shipped
  serving state: Kevin Love 16.55 GS/36 is the Jazz's highest-rated player (above Markkanen 15.99)
  on 9.6 projected minutes; Chris Paul 18.36 is 14th in the league on 5.2 projected minutes; Russell
  Westbrook 18.07 is the Kings' top-rated player; Marvin Bagley III 15.31 is the Wizards'. Meanwhile
  Anthony Edwards (17.35) rates below Chris Paul and Jaylen Brown (15.28) is Boston's best. Any
  reader who follows the league loses confidence in the Players tab in about four seconds, and the
  mis-rating is not cosmetic: those ratings are the `D_talent` feature, the second-largest
  contributor in the model (mean absolute contribution 0.213 log-odds on the holdout, against 0.367
  for Elo).
- Fix: replace the career cumulative sums with an exponentially weighted career rating. Keep the
  same shrinkage form but decay by minutes played: maintain `ewm_gs` and `ewm_min` per player with a
  half-life expressed in minutes (start at roughly 2,500, about one full season of starter minutes)
  and shrink that toward `LEAGUE_GS36` with the same K. This is a tunable, so sweep it on the
  validation block (2013-2020) and report the paired log-loss delta with an SE before shipping.
  Expose the chosen half-life in metadata.json so the panel can say what window the rating covers.

### The Players tab claims its numbers add up exactly, and for 24 of 30 teams they do not
- Where: Back-End/api/app.py:235 (`[:12]` truncation),
  Front-End/src/components/PlayerImpactPanel.js:78-80,88,95,147-149
- What and why: The API returns at most 12 players per side. In the shipped serving state, 24 of 30
  teams have more than 12 projected rotation slots (Suns, Raptors and Wizards have 16). The panel
  sums the rows it received and prints the total as "rating X.XX", next to prose stating that these
  add up exactly to the team rating shown. Measured gaps: Warriors display 12.008 against the
  model's 12.379, Bulls 11.824 against 12.194, a 0.37 GS/36 error on a league spread of 10.82 to
  14.46. So the Players tab and the "Why" tab print two different team ratings for the same team,
  and the panel that advertises itself as the most literally honest view in the product is the one
  that is wrong. Separately, a forced-out player's weight drops to 0, so he sorts last and falls
  outside the top 12: on any team with 13 or more slots, ticking "Out" makes the player's row (and
  his checkbox) vanish, while `forcedOut` in App.js:18 still holds him. The prediction stays shifted
  and the only way to undo it is to re-pick a team (App.js:41-42).
- Fix: return every slot, or return the top N by weight plus an explicit "others" row carrying the
  residual weight and its weighted gs36, and have the panel display the API's
  `rotation.<side>.talent` as the chip rather than re-summing rows. Keep forced-out players in the
  returned list unconditionally (sort by `exp_min`, not by `weight`, so an out player keeps his
  position), and assert in a test that `sum(minute_share*gs36)` equals `rotation.<side>.talent` to
  1e-6 for all 30 teams, with and without a mark-out.

## Should fix

### `D_pm` is billed as player quality but is 85% team strength
- Where: Back-End/nba/features/spec.py:45 (group `player_talent`),
  Back-End/nba/features/player_index.py:87,98 (`pm36` from raw `plusMinusPoints`),
  Back-End/nba/explain/contributions.py:25-32 (group labels)
- What and why: `pm36` is raw on-court plus-minus per 36 with no teammate or opponent adjustment, so
  it mostly measures the quality of the teams a player has played on. Measured on the 4,913 holdout
  games, `corr(D_pm, D_elo)` is 0.849 and `corr(D_pm, D_std_net)` is 0.748. Because `D_pm` is
  grouped under `player_talent`, the "Minutes-weighted player quality" bar carries 0.113 log-odds of
  mean absolute contribution that is largely Elo under another name, on top of `D_talent`'s 0.213.
  The panel therefore overstates how much of the pick is about players.
- Fix: either drop `D_pm` (test the paired validation delta first; given the collinearity it is
  likely within noise), or move it to its own group labelled honestly, for example "On-court margin
  of the projected rotation (team-dependent)", and say in the sentence that it is not adjusted for
  teammates or opponents.

### The explanation panel presents four mutually collinear strength measures as separate exact factors
- Where: Front-End/src/components/KeyFactorsPanel.js:4-12,22-24,
  Back-End/nba/explain/contributions.py:1-17, Back-End/nba/config.py:47 (`LOGIT_C = 0.05`)
- What and why: Measured feature correlations on the holdout: `D_elo` with `D_std_net` 0.882,
  `D_elo` with `D_pm` 0.849, `D_elo` with `D_talent` 0.634, `D_talent` with `D_pm` 0.674. With
  strong L2 (C=0.05) the shared signal is split across the correlated features roughly in proportion
  to the penalty, not in proportion to any basketball fact. The decomposition is exact for *this*
  model (the identity holds, and that part of the docstring is correct), but the panel's copy,
  "Each bar is that factor's exact contribution", invites the reader to interpret the split
  causally. Drop `D_std_net` and most of its 0.132 log-odds would reappear inside the Elo bar.
- Fix: add one sentence under the bars saying these are this model's weights and that the strength
  measures overlap heavily (quote the Elo against net-rating correlation, recomputed at training
  time and written into metadata.json so the number cannot go stale). Optionally group
  team_strength, team_form and the plus-minus part of player_talent under one "team strength"
  heading with sub-bars, which is closer to what the model actually knows.

### "Rest and schedule" shows the same constant value on every served prediction
- Where: Back-End/nba/features/state_store.py:88-91 (`rest_c` hardcoded 2.0, `b2b` 0),
  Front-End/src/hooks/usePrediction.js:170-174 (no `gameDate` sent),
  Back-End/nba/explain/narrative.py:38-50
- What and why: Serving state pins both teams to 2 days rest and no back-to-back, and the front end
  never sends a game date, so `D_rest` and `D_b2b` are exactly 0 on every request. Because the
  features are mean-centred and the average real game has the home team with +0.231 days of rest
  (metadata.json `scaler_mean.D_rest`), equal rest is below average *for the home team*: the group
  contributes a fixed `0.0775*(0-0.2314)/1.0756` plus `-0.0950*(0+0.0756)/0.4316`, scaled by the
  Platt slope 1.0836, which is -0.036 log-odds (about 0.9 points of win probability) against the
  home team in 100% of UI predictions. The panel draws it as a matchup factor with a confident
  sentence ("Neither team is on a back-to-back. Days of rest: 2, 2"), and the user has no way to
  know it is a placeholder. Two of nine features are inert in the product.
- Fix: send the intended game date from the front end, derive each side's `rest_c` and `b2b` from
  `last_game_date` (already in the serving state, state_store.py:92) and let the user adjust it.
  Until then, suppress the `rest_schedule` group in `grouped()` when both sides are at the default
  and say "rest not modelled for a hypothetical date" instead of drawing a bar.

### Season-to-date net rating is not schedule-adjusted, and the sentence states it as fact
- Where: Back-End/nba/features/team_form.py:32-34 (plain shifted expanding mean),
  Back-End/nba/explain/narrative.py:65-70, Back-End/api/app.py:157-158
- What and why: `std_net_rtg` is a raw expanding mean of per-100 net rating with no opponent
  correction, feeding `D_std_net` (mean absolute contribution 0.132 log-odds, third largest). Elo
  handles strength of schedule; this feature actively reintroduces the bias, and the two are
  correlated 0.882, so the model cannot separate them. The narrative sentence reports the raw figure
  to two decimals as though it were a quality measure. In the first quarter of a season, which is
  exactly where the shipped snapshot sits (2025, about 25 games in), schedule imbalance dominates
  raw net rating.
- Fix: compute an opponent-adjusted form term from data you already have: for each team-game, the
  shifted expanding mean of `point_diff` minus the shifted expanding mean of opponent pre-game Elo
  mapped to an expected margin (Elo diff over 25 is the usual conversion), or run a proper SRS over
  games played to date. Keep the raw figure on the panel beside the adjusted one so the fan sees the
  correction.

### The raw-Elo baseline is handicapped by a 1990s home-court constant
- Where: Back-End/nba/config.py:25 (`ELO_HFA = 65.0`), Back-End/nba/features/elo.py:71-75,
  Back-End/nba/train/run_training.py:57,64-69
- What and why: `ELO_HFA = 65` implies a 59.3% home win rate between evenly matched teams
  (1/(1+10^(-65/400))). The holdout seasons' actual home rate is 55.30% (metrics.json
  `holdout.always_home`), and docs/REBUILD_NOTES.md:143-147 already records that the base rate is
  non-stationary and has fallen. So the `elo_p` baseline is systematically about 4 points too
  home-leaning in exactly the seasons used to judge the model. The shipped model wins by 0.0097 log
  loss (0.6273 against 0.6176). A mean bias of 0.04 on a binary with base 0.553 costs roughly
  `0.04^2/(2*0.25)` which is 0.003 log loss on its own (my estimate from the quadratic
  approximation, not a measurement), so plausibly a third of the model's headline edge over raw Elo
  is the baseline's untuned constant rather than the model's skill. The gate at
  run_training.py:68-69 and the START_HERE framing both lean on that comparison. The model's own
  feature correctly excludes the home term (spec.py:41), so this is baseline fairness, not a leak.
- Fix: either make `ELO_HFA` era-aware (fit it per season on prior seasons only, or decay it) and
  re-report the baseline, or keep the constant and add a second baseline, "Elo with HFA fitted on
  the training window", as the gate the model must beat. Report both in metrics.json and in
  /api/model so the honesty panel can show the harder comparison.

### Availability is applied twice, and a long-term injury makes a team read as 100% healthy
- Where: Back-End/nba/features/state.py:27 (`weight = exp_min * part`),
  Back-End/nba/features/state_store.py:34-38 (`exp_min` is the mean over 5 team games with absences
  as 0, slots dropped at `exp_min <= 0.5`), Back-End/api/app.py:150-152,
  Back-End/nba/explain/narrative.py:52-57
- What and why: `exp_min` already folds absences in as zeros (that is the stated design,
  rotation.py:4-9). Multiplying it by `part` applies the same discount a second time: for a player
  who plays M minutes when available at rate q, `exp_min` is qM, `part` is q, and the weight is
  q^2*M. So the panel shows Giannis at 10.7 "Proj min" and then weights him as 6.4. Worse, once a
  player has missed all of the last 5 games his `exp_min` falls below 0.5 and he is dropped from the
  roster entirely, so `avail_share`, which is `sum(q^2 M)/sum(q M)`, returns toward 1.0 and the
  sentence says the team projects 100.0% of its usual rotation minutes available with its best
  player out for the season. Observed: Kings and Timberwolves both read `avail_share` 1.000 on
  10-slot rotations, while the Thunder read 0.842 on 15 slots, so the metric is tracking rotation
  churn, not health. It also explains why the oracle gap was only 0.0008
  (docs/REBUILD_NOTES.md:155-158): the feature carries very little real availability information.
- Fix: separate the quantities. Define `base_min` as the player's minutes per game *in games he
  played* over the window (not over the team's calendar), keep `part` as the participation rate, use
  `w = base_min * part` so availability is applied once, and label the panel column "minutes when
  available". Compute `avail_share` against a fixed 240-minute denominator so dropped players show
  up as missing minutes rather than disappearing. Re-measure on validation before shipping, since
  this changes a model feature.

### README still advertises the model this rebuild deleted
- Where: README.md:3,11,107,115
- What and why: "XGBoost classification", "XGBoost classifier with 62%+ accuracy", "Accuracy: ~62%
  on test set". The shipped model is `logistic_l2_C0.05+platt` (metadata.json) and XGBoost was
  explicitly rejected on measurement (docs/REBUILD_NOTES.md:151-152). The 62% figure came from the
  pipeline with test-set selection and season-aggregate leakage. The repo's front door therefore
  states a methodology and a number that the code does not support, and a stats-minded reader who
  starts at README will conclude the project does not know what it ships.
- Fix: rewrite those four lines to match metadata.json: logistic regression with L2 and Platt
  scaling, 9 features, 66.1% accuracy and 0.6176 log loss on the 2021-2024 holdout against a 55.3%
  always-home baseline, and point to START_HERE.md and docs/REBUILD_NOTES.md.

## Nice to fix

### `D_n_rot` is as inert as the feature the project dropped for being inert
- Where: Back-End/nba/features/spec.py:49-52 and 61-69, metadata.json `coefficients.D_n_rot`
  (+0.0019)
- What and why: The project removed `is_playoff` on the principle that a feature with a near-zero
  coefficient would put an empty bar in the UI. `D_n_rot`'s standardised coefficient is +0.0019,
  giving a mean absolute contribution of 0.0015 log-odds on the holdout (about 0.04 points of win
  probability). The "Rotation depth and shape" group is effectively `D_hhi` alone (0.032), yet the
  sentence leads with the rotation-player count, which is the part that does nothing.
- Fix: either drop `D_n_rot` by the project's own stated rule, or keep it and rewrite the
  rotation_shape sentence to lead with concentration, noting that depth itself was measured and is
  near zero once concentration is present.

### The pooled ECE in the honesty panel is better than any single season's
- Where: Back-End/nba/train/evaluate.py:46-61, metrics.json `holdout_per_season`,
  Front-End/src/components/ModelHonestyPanel.js:36
- What and why: Per-season holdout ECE is 0.0329 (2021), 0.0512 (2022), 0.0317 (2023), 0.0221
  (2024), mean 0.0345; the pooled figure displayed as "Calibration err 0.0148" is lower than all
  four. Part of that is the upward small-sample bias of a 10-bin ECE at n=1,230, so the pooled
  number is the better estimate of the truth, but a reader is being shown four decimal places on a
  statistic whose sampling noise is comparable to its value, with no interval and no per-season
  view. The 2022 miss (home rate 0.5805 against roughly 0.544 in the other three) is the interesting
  part: it is a home-advantage regime the model could not track, which ties back to the fixed
  `ELO_HFA`.
- Fix: show a bootstrap interval on ECE (resample games, 1,000 draws) and render the per-season row
  from `holdout_per_season`, which is already in metrics.json and already served at /api/model.

### `calibration_method` says "platt_prior_season" but the shipped calibrator used the current partial season
- Where: Back-End/api/app.py:271, Back-End/nba/train/run_training.py:81-87, metadata.json
  `calibration_season: 2025`
- What and why: For the walk-forward folds the label is accurate (calibrate on s-1). For the shipped
  bundle the final season 2025 had at least 200 regular-season games, so the fallback branch at
  run_training.py:82 did not fire and Platt was fit on partial-2025 games only (the snapshot ends
  2025-12-07, roughly the first seven weeks). The fitted slope is 1.0836 and the intercept -0.0601,
  and that slope multiplies every contribution shown in the "Why" panel (contributions.py:60-67). So
  the explanation bars are scaled by a two-parameter fit on a few hundred October and November
  games, from the part of the season where Elo has just been regressed to the mean and
  season-to-date net rating has the fewest games behind it.
- Fix: require a full season for calibration (raise the threshold at run_training.py:82 from 200 to
  roughly 800, so a partial final season falls back to season `last-1`), and report the actual
  calibration window and n in metadata.json and in the API response rather than a hardcoded string.

## Improvements to existing systems

### The four factors and pace are computed, shifted, stored, and then thrown away
- Where: Back-End/nba/features/spine.py:94-104 (pace, eFG, TOVpct, ORBpct, FTr),
  Back-End/nba/features/team_form.py:23,31-33 (`std_eFG`, `std_TOVpct`, `std_ORBpct`, `std_FTr`,
  `std_ortg`, `std_drtg`, all computed leak-free), Back-End/nba/features/assemble.py:60 (only
  `std_net_rtg`, `r10_pd`, `games_played`, `wins_to_date` are joined), Back-End/api/app.py:157-158
- What and why: Every number a Cleaning the Glass reader actually wants is already in
  data/interim/team_form.pkl, point-in-time correct, and none of it reaches the user. The product
  explains a basketball game with one aggregate (net rating) when it holds offensive and defensive
  rating, pace, and all four factors for both teams.
- Fix: join the remaining `std_*` columns through `_side_frame`, carry them on `TeamState.display`
  (no spec change, so no model change and no retraining), and add a four-factor comparison table to
  the "Why" tab: home and away values for eFG%, TOV%, ORB%, FT rate, ORtg, DRtg and pace, each with
  a league rank. Label it "context the model does not use", which is both true and exactly the kind
  of honesty this project already practises.

### The reliability table is computed and served and never drawn
- Where: Back-End/nba/train/evaluate.py:46-61, Back-End/api/app.py:116 (returned by /api/model) and
  app.py:251-253 (omitted from /api/predict, which is what the UI reads),
  Front-End/src/components/ModelHonestyPanel.js:14,32-38
- What and why: The honesty panel is built on `prediction.meta.holdout`, which deliberately selects
  seven scalar keys and excludes `reliability`. So the one chart that would let a reader check the
  calibration claim themselves (predicted rate against observed rate, with bin counts) exists in the
  artifact, is exposed on a different endpoint, and is never rendered.
- Fix: have ModelHonestyPanel fetch /api/model once (or add `reliability` to the predict response)
  and draw the 10-bin reliability diagram with the diagonal, bin counts as bar widths or labels, and
  Wilson intervals on the observed rates. The data is already in the right shape.

### Player rows show a positive "contribution" for players who drag the team down
- Where: Back-End/api/app.py:242 (`"contribution": round(share * s.gs36, 3)`),
  Front-End/src/components/PlayerImpactPanel.js:104,122
- What and why: `share * gs36` is non-negative for every player in the league (the minimum gs36 in
  the shipped serving state is 4.87), so every row reads as a positive contribution, including
  players well below their own team's weighted mean. A fan wants to know who is helping and who is
  being carried. Under the column heading "Share of rating" that is defensible as arithmetic, but it
  is the wrong decomposition for the question the panel is asking.
- Fix: add a second column, `share * (gs36 - team_talent)`, labelled "pulls the rating up or down",
  and colour it by sign. It sums to exactly zero across a team, which is a clean and checkable
  property, and it is the number that correctly identifies Peyton Watson at 31.4 minutes and 10.41
  GS/36 as a drag on a 13.93 team.

### The serving snapshot is eleven months stale and the Elo season boundary is never crossed
- Where: Back-End/nba/features/state_store.py:61-62,87 (latest season only, Elo read straight from
  `elo_state["ratings"]`), Back-End/nba/features/elo.py:63-66 (carryover regression applies at a
  season change), Back-End/api/app.py:193-198 (`gameDate` accepted, season never advanced),
  metadata.json `state_as_of: 2025-12-07`
- What and why: Reviewed on 2026-11-17, every prediction is built from Elo ratings and rosters as of
  2025-12-07, across an entire offseason, draft and trade deadline. The panel does state the as-of
  date, which is honest, but there is a second and quieter problem: if a caller passes a `gameDate`
  in a later season, the Elo used is still the December 2025 value with no carryover regression
  applied, while the training-time definition of that feature would have regressed it to
  `1505 + 0.75*(elo - 1505)` at the season boundary. That is a train/serve inconsistency that
  triggers on every request made today, and it leaves the spread between good and bad teams about a
  third wider than the trained feature would be.
- Fix: in `build_serving_state`, record the season the ratings belong to and the number of games
  behind them. In the API, when the requested `gameDate` falls in a later season than
  `latest_season`, apply the carryover regression once per intervening season before building the
  vector, and return an explicit staleness warning in the response that the UI renders above the
  probability. Longer term this is what scripts/refresh_state.py is for.

## New things to add

### A point spread and a total, derived and validated, not reverse-engineered
- Where: new module, alongside Back-End/nba/train/train.py; `margin` already exists on the game
  frame (Back-End/nba/features/assemble.py:85) and is already used for the Elo MOV update
  (Back-End/nba/features/elo.py:78-82)
- What and why: The first question any analytics-literate fan asks a win-probability model is "what
  spread is that?". The label is already in the pipeline, the features are already built, and a
  ridge regression on the same 9 features would give a margin estimate with an honest residual SD
  (NBA game margins have an SD of about 13 points, so the interval will be wide, which is itself the
  most educational thing the product could show).
- Fix: fit `margin ~ X` with the identical walk-forward protocol, report holdout MAE and RMSE
  against an always-home baseline and against the Elo-implied margin (Elo diff over 25), and display
  "model line: home -3.5, typical game lands within plus or minus 13" beside the probability. Do not
  derive the spread from the probability, and do not ship it until the backtest is in metrics.json.

### Per-team and per-season accuracy, served and displayed
- Where: Back-End/nba/train/run_training.py:109-114 (metrics.json already stores
  `validation_per_season` and `holdout_per_season`), Back-End/api/app.py:112-116
- What and why: Pooled accuracy hides exactly what a fan wants to know: which teams the model is bad
  at. A model that is 72% on the Thunder and 58% on the Clippers is a different product from one
  that is 66% everywhere, and the second-order structure (overconfident on tanking teams,
  underconfident on injury-ravaged ones) is where a reader learns something.
- Fix: during the holdout walk-forward, accumulate per-team records (games, accuracy, mean predicted
  probability, mean outcome, log loss) and per-season rows into metrics.json, expose them at
  /api/model, and add a sortable table to the "Model" tab. The walk-forward loop already has every
  prediction in hand (train.py:86-91), so this is bookkeeping, not new modelling.

### A browsable backtest: pick a game, see what the model said before it
- Where: new endpoint plus a new tab, built from the same walk-forward predictions
- What and why: This is the single addition that would change my answer to "would I use this over a
  public model". Right now I am asked to trust four aggregate numbers. Let me scroll the 4,913
  holdout games, filter to one team, and see pre-game probability against result, with the biggest
  misses ranked. Every credible public model offers this and it is the cheapest possible trust
  mechanism, because the predictions already exist.
- Fix: persist the holdout per-game predictions (gameId, date, teams, p_home, outcome, and the nine
  contributions) to a parquet or sqlite file in artifacts/<build_id>/, serve a paginated, filterable
  endpoint over it, and add a "Track record" tab with a team filter and a "worst misses" sort. Mark
  clearly that these are backtest predictions from the walk-forward protocol, not the shipped
  bundle's own predictions.

### A probability interval built from the holdout, plus head-to-head context
- Where: metrics.json `holdout.reliability` already holds the bin structure;
  Back-End/nba/explain/narrative.py:94-99 currently rounds to "about 6 of 10"
- What and why: docs/REBUILD_NOTES.md:259-260 already names the honest construction (the empirical
  spread of outcomes per predicted-probability bin). What is new from my side: pair it with the two
  things a fan reaches for next, which the data supports and the product does not show. First,
  head-to-head: the spine has every prior meeting, so "these two have met 14 times since 2021, home
  team 9-5" is a two-line query against data/interim/team_games.pkl. Second, each team's record
  against similarly rated opponents.
- Fix: compute the bin-level outcome intervals at training time (Wilson on each reliability bin) and
  store them in metadata.json so the UI can render "the model says 64%, and games it called 60 to
  70% landed 64.5% of the time, plus or minus 3.0". Add a head-to-head block to /api/predict sourced
  from the spine, clearly labelled as historical context the model does not use.

### A way to mark a player IN
- Where: Front-End/src/components/PlayerImpactPanel.js:123-127 (only an "Out" checkbox),
  Back-End/nba/features/state_store.py:36-38 (slots below 0.5 projected minutes are dropped)
- What and why: A player who has missed the last five games does not appear in the roster at all, so
  the most common real question of the season, "what if the star is back tonight?", cannot be asked.
  Zion Williamson appears at 6.2 projected minutes and 0.2 participation; a player two weeks further
  into an absence would not appear at all.
- Fix: return the team's full season roster (not just the 5-game window) with a `projected_in` flag,
  let the user tick a player in and supply expected minutes (default to his season average when
  available), and renormalise the rotation to 240 minutes through the same minutes-conserving
  `aggregates` the Urgent fix introduces.

## Notes for the next review

- The three Urgent items are all testable without retraining: load artifacts/CURRENT, iterate the
  30 teams in team_state.pkl, and check (a) no mark-out raises `talent` for a player above
  replacement level, (b) `sum(minute_share*gs36)` equals `rotation.<side>.talent` for all 30 teams,
  (c) a forced-out player is still present in the returned `players` list. I ran (a) and (b) by hand
  and both fail today.
- My reproducible measurements, for comparison next round. Holdout feature correlations (n=4,913,
  regular season 2021-2024, via `build_training_frame` plus `matrix_from_frame`): D_elo/D_std_net
  0.882, D_elo/D_pm 0.849, D_pm/D_std_net 0.748, D_elo/D_talent 0.634, D_talent/D_pm 0.674,
  D_rest/D_b2b -0.526, D_n_rot/D_hhi -0.566. Mean absolute standardised contribution in log-odds,
  including the Platt slope 1.0836: D_elo 0.367, D_talent 0.213, D_std_net 0.132, D_pm 0.113,
  D_avail 0.071, D_rest 0.054, D_b2b 0.054, D_hhi 0.032, D_n_rot 0.0015.
- Measured mark-out deltas to re-check after the minutes-conservation fix. Jazz home against Kings,
  base p_home 0.43354: Cody Williams -0.06 points (talent rises to 11.864), Ace Bailey -3.27 points
  (talent rises to 12.183), Markkanen -5.81 points (talent falls to 11.386). Nuggets home against
  Celtics, base 0.6516: Cameron Johnson -5.41, Jokic -14.55, Spencer Jones -1.19, Valanciunas -3.02.
  Any fix should leave the Jokic number roughly intact while making the Jones and Valanciunas pair
  order correctly.
- Two test files referenced in the code and docs do not exist: `test_elo.py` (cited at
  Back-End/nba/features/elo.py:9) and the HTTP-layer D1 test (cited at
  docs/REBUILD_NOTES.md:239-240). The suite is 4 test files and 31 tests, all passing. The Elo
  pre-game ordering and the five-opponents assertion are the two most important invariants in the
  project and neither is covered by a test in the repo, so a refactor could silently reintroduce D1.
- I did not evaluate the shipped artifact's own predictive performance, and nobody has: the holdout
  numbers in metrics.json come from the walk-forward fits (train through s-2, calibrate on s-1),
  while the bundle serving predictions was fit on 2000-2024 and calibrated on partial 2025
  (metadata.json `train_window`, `calibration_season`). That is standard practice and the holdout
  figure is the right estimate to quote, but the honesty panel presents it as measured without
  saying it was measured on a sibling of the deployed model rather than on the deployed model
  itself. One clarifying sentence at Front-End/src/components/ModelHonestyPanel.js:26-29 would close
  it.
- Still-open items from docs/REBUILD_NOTES.md that I confirmed are genuinely still open, ranked as I
  would do them: (1) the player-rating shrinkage and aging sweep, now with a much stronger reason
  than "unswept", (2) Elo hyperparameters, where HFA specifically is not just unswept but measurably
  wrong for the modern era, (3) playoff training, (4) the probability interval.

## Independent verification

Verifier: independent skeptic, brief was to refute each urgent claim. Read-only. Everything below was
reproduced against the shipped bundle `artifacts/20260908T202607Z_c08071d` (the target of
`Back-End/artifacts/CURRENT`) through `nba.api.bundle.load_current`, `state_from_dict` and
`api.app.app.test_client()`, with no file writes. The repo test suite passes unchanged
(`Back-End/.venv/Scripts/python.exe -m pytest tests/ -q`: 31 passed in 8.71s).

### Claim 1: Marking a player out raises his team's talent rating, and the panel narrates the improvement

Verdict: **Confirmed**. Corrected severity: **urgent**.

What I read and ran:

- `Back-End/nba/features/state.py:40-55`: `aggregates` divides by `sw = sum(ws)`, and `ws` comes from
  `PlayerSlot.weight` (`state.py:24-27`), which returns 0.0 for a forced-out player. So the denominator
  shrinks with the numerator and nothing backfills the vacated minutes. `exp_total` is computed at
  `state.py:42` but is used only for `avail_share` at `state.py:51`, never for `talent`.
- Reproduced the Jazz home against Kings table exactly. Base Jazz talent 11.8214, p_home 0.4335. Out
  Ace Bailey (30.2 projected minutes, gs36 9.58): talent 12.183, p_home 0.4009. Out Svi Mykhailiuk
  (25.6): talent 12.096. Out Isaiah Collier (14.7): talent 11.974. Seven of the 13 Jazz slots raise
  talent when removed (Bailey +0.361, Mykhailiuk +0.274, Clayton +0.228, Collier +0.153, Williams
  +0.043, Sensabaugh +0.027, Hendricks +0.022).
- Swept all 30 teams as the home side against a rotated opponent: 410 single-player mark-outs, of
  which **250 raise the home team's talent number**. This is not a Jazz artifact, it is the general case.
- The narration is real. With Bailey marked out, `sentence_for("player_talent", ...)` returns
  "Utah Jazz's projected rotation grades 12.2 against Sacramento Kings' 13.4 ... a 1.22-point edge to
  Sacramento Kings", against 11.8 and a 1.58-point edge at base, and the `player_talent` group's
  log-odds moves from -0.4237 to -0.3551. The Why tab renders that string verbatim
  (`Front-End/src/components/KeyFactorsPanel.js:59`). So the player-talent factor visibly improves for
  the team that just lost a 30-minute starter.
- Ordering inversion reproduced exactly (Denver home against Boston, base p_home 0.6516): out Spencer
  Jones, 26.3 minutes, -1.19 points, talent 13.926 to 14.712; out Jonas Valanciunas, 12.5 minutes,
  -3.02 points, talent 13.926 to 13.769. Also out Peyton Watson, 31.4 minutes, -2.77 points, which is
  smaller than the 12.5-minute backup.
- The claim is not covered by the existing tests. `Back-End/tests/test_assemble.py:101-109` only removes
  the *best* player of three, where talent does fall, and
  `Back-End/tests/test_train_serve_parity.py:131-144` only marks out the single top contributor
  (Jokic), the one case where the arithmetic behaves. So the suite passes while the defect is live.

Where I tried to break it and could not: the only genuine narrowing is one the review already states
itself. I checked the headline probability direction over the same 410 home mark-outs plus every away
mark-out in those matchups and found **zero direction violations**: forcing a home player out never
raises p_home, and forcing an away player out never lowers it. So no wrong *pick* reaches the user; the
defect is confined to the stated reason, the displayed rotation grade, and the relative magnitudes. I
still rate it urgent because the product's whole proposition is the explanation, and the explanation
currently tells a user that a team improved by losing a starter. The proposed replacement-level fix is
the right shape; note for the owner that the second half of the proposed test assertion (p_home must
not rise) already holds today, so that test will only catch the talent half until the fix lands.

### Claim 2: The player rating has no aging curve, so retired-level veterans rate as stars

Verdict: **Partly**. Corrected severity: **should-fix**.

What survives:

- The mechanism is exactly as described. `Back-End/nba/features/player_index.py:79-87` is a plain
  `cumsum` per `personId` with no time decay, and `:94-96` repeats it for the post-game rating.
  `Back-End/nba/config.py:32-33` has `SHRINK_MINUTES = 400.0` and `LEAGUE_GS36 = 8.0` and no half-life
  anywhere in the file. A 2008 minute and a 2025 minute carry identical weight. That is not in dispute.
- Every cited number is correct in the shipped serving state: Kevin Love 16.55 is the Jazz's
  highest-rated slot (Markkanen 15.99), Chris Paul 18.36 ranks 14th of 410 slots league wide on 5.2
  projected minutes, Russell Westbrook 18.07 is the Kings' top-rated, Marvin Bagley III 15.31 is the
  Wizards' top-rated, Anthony Edwards is 17.35 (rank 24) and Jaylen Brown 15.28 is Boston's best.
- `D_talent` really is the second-largest standardized coefficient (`metadata.json` coefficients:
  D_elo 0.4266, D_talent 0.2106, D_std_net 0.1555, D_pm 0.1183), so the "not cosmetic" framing is fair.

Where it is overstated:

- "Retired-level veterans rate as stars" does not survive a look at the whole distribution. The top 14
  slots league wide are Jokic 24.53, Embiid 24.10, Doncic 23.16, Antetokounmpo 22.45, Williamson 22.14,
  Davis 22.13, Gilgeous-Alexander 21.52, James 21.16, Durant 20.40, Harden 19.89, Towns 19.81, Leonard
  19.17, Mitchell 18.45, then Paul 18.36. Thirteen of the top 14 are current stars. Of the 30 per-team
  top-rated players, the ones a fan would dispute are a handful (Love, Bagley, plus low-minute cases
  like Porzingis at 4.1 minutes and Williamson at 6.2), not the league.
- The two headline examples carry almost no weight in the feature they are accused of corrupting.
  Minute-weight shares in the serving state: Kevin Love 2.64 percent of Utah's rotation weight, Chris
  Paul 0.93 percent of the Clippers'. Love's entire contribution to Utah's 11.82 is 0.44; replacing his
  16.55 with a replacement-level 8.0 would move D_talent by about 0.23, which at coefficient 0.2106 is
  about 0.05 log-odds, roughly one percentage point. Westbrook (11.97 percent) and Bagley (7.93 percent)
  do carry real weight, but Bagley is a current 26-year-old, so that example is a thin-roster artifact,
  not an aging artifact.
- The specific figures "mean absolute contribution 0.213 log-odds on the holdout, against 0.367 for
  Elo" are not reproducible from what ships. The bundle contains no holdout feature matrix and no
  per-feature contribution summary (`artifacts/20260908T202607Z_c08071d/` holds only model.pkl,
  calibrator.pkl, team_state.pkl, feature_spec.json, metadata.json and metrics.json, and metrics.json
  carries only validation/holdout score blocks). I could verify the ranking from the standardized
  coefficients but not those two numbers.
- Nothing the product says is contradicted by the code. The column is labelled "GS/36" under prose
  reading "career production per 36 minutes"
  (`Front-End/src/components/PlayerImpactPanel.js:78-80`) and the API unit string is
  "minutes-weighted career Game Score per 36" (`Back-End/api/app.py:137-139`). The rating is exactly
  what it is advertised to be, and the holdout it supports was scored once and is well calibrated.

So this is a real and undisclosed model limitation with a concrete improvement path, not a defect
producing wrong answers today. The cheap half of the fix is honesty: nothing in the limitations list
(`Back-End/api/app.py:285-293`), in ModelHonestyPanel, or in docs/REBUILD_NOTES.md mentions aging at
all (a grep for "aging", "age curve", "career average" and "decline" across REBUILD_NOTES,
ARCHITECTURE_PLAN, README and START_HERE returns nothing). The expensive half, the half-life sweep, is
a validation-block experiment with an unknown payoff, which is should-fix work rather than
drop-everything work.

### Claim 3: The Players tab claims its numbers add up exactly, and for 24 of 30 teams they do not

Verdict: **Partly**. Corrected severity: **should-fix**.

What survives, and it is the sharper half of the claim:

- `Back-End/api/app.py:235` is the `[:12]` truncation, and the roster lengths in the shipped state are
  16 for the Wizards, Raptors and Suns, 15 for seven more teams, and above 12 for **24 of 30**, exactly
  as claimed. Ten of the 30 (Sacramento and Minnesota at 10, four teams at 12) are unaffected.
- The chip is the sum of the returned rows (`Front-End/src/components/PlayerImpactPanel.js:22`), so it
  is not the model's input. Reproducing the API's own rounding: Warriors chip 12.011 against
  `rotation.home.talent` 12.379, Bulls 11.826 against 12.194, both 0.368 off, matching the review's
  12.008 and 11.824 to rounding. Across all 30 teams the median absolute gap is 0.045, the maximum is
  0.368, and 6 teams are off by more than 0.15.
- The vanishing checkbox is real and I reproduced it end to end through the Flask test client. Utah has
  13 slots; `POST /api/predict` with `homeUnavailable=[Ace Bailey]` returns 12 home rows with Bailey
  absent from the list, while p_home stays at 0.4009 and `rotation.home.talent` stays at 12.18. With
  `forcedOut` held in `Front-End/src/App.js:18` and reset only in `pickHome`/`pickAway`
  (`App.js:41-42`), the user has no way to untick him. On a 12-slot team the same request keeps the row
  with `status: "user_marked_out"` (verified with Denver and Jokic), which is why this never shows up in
  casual testing. This is a genuine dead-end state.

Where it is overstated:

- The user-facing sentence is defensible as written. `PlayerImpactPanel.js:78-80` says the share values
  "add up exactly to the team rating shown beside each name", and they do: the chip at
  `PlayerImpactPanel.js:28` is literally the sum of the rows displayed, to 2-decimal rounding. The
  statement that is false is the component docstring at `PlayerImpactPanel.js:10-13` ("minute_share *
  gs36 sums EXACTLY to the team's talent number, so the arithmetic shown is the arithmetic the model
  used"), which is a developer-facing comment, plus the implied cross-tab consistency. "The panel
  claims X and X is false for 24 teams" overstates what a user is actually told.
- The cross-tab discrepancy is narrower than 24 teams in practice. The Why tab prints talent at one
  decimal through `_fmt(..., 1)` (`Back-End/nba/explain/narrative.py:34-36`), so the two tabs round to
  different displayed values for **15 of 30** teams, not 24, and the 0.37-scale case is 2 teams. The
  Players chip and the Why sentence are also never on screen together (they are separate tabs,
  `App.js:90-109`), so noticing it takes deliberate comparison.
- No prediction is affected. The truncation is display-only: `build_matchup_vector` is fed from
  `TeamState.talent`, computed over the full roster in `state_from_dict`
  (`Back-End/nba/features/state_store.py:110-141`), not from the `players` list. The model never sees
  the 12-row view.

The fix list in the claim is right, and I would reorder it: the unrecoverable checkbox is the part worth
doing first, because it leaves a user stuck with a shifted prediction and no visible cause.

### Summary

| Claim | Verdict | Corrected severity |
| --- | --- | --- |
| 1. Mark-out raises team talent and the panel narrates it | Confirmed | Urgent |
| 2. No aging curve in the player rating | Partly | Should fix |
| 3. Players tab totals and the vanishing checkbox | Partly | Should fix |

One claim of three survives as urgent. Claims 2 and 3 are real and worth fixing, but neither produces a
wrong prediction and neither contradicts a statement the product makes to a user.
