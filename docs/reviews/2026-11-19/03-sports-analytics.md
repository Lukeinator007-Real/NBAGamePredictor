# Basketball Analytics Review, round 2: NBA Game Predictor (commit e7412c2)

Reviewer: 03-sports-analytics. Date: 2026-11-19. Lens: is this a good basketball model?

## Grade: 7/10 (round 1: 6.5)

Two genuine basketball errors were corrected between the rounds, and I can verify both against the
sport rather than against a commit message.

The possession estimate was wrong, and I had praised it. Round 1 I wrote that possessions "use
Oliver's formula with the opponent's rebound side, not the textbook shortcut". That reading was
mistaken and another reviewer caught the real defect. Today `Back-End/nba/features/spine.py:132-137`
pairs each side's own offensive rebounds with the opponent's defensive rebounds
(`offensive_rebound_rate(ORB, oDRB)`, `spine.py:23-35`), and the result lands on the real league:
measured from the spine, regular-season mean pace is 99.91 and mean offensive rating 114.35 for
2023, against roughly 98.5 and 115.3 in the actual league, where the pre-fix formula gave pace 86.4
and ortg 127.4. That error sat underneath `ortg`, `drtg`, `net_rtg`, `ORBpct` and therefore
`D_std_net`, the third largest feature in the model. `validate_spine` now asserts that the two rows
of a game share one pace to 1e-6 (`spine.py:181-187`), so it cannot come back quietly.

Back-to-back is now measured as a calendar-day concept
(`Back-End/nba/features/rest.py:23-35`), which is what a basketball person means by the term, and
the fitted effect grew with the correction: the per-unit `D_b2b` coefficient is now -0.2775
log-odds (-0.14578 standardised over a scale of 0.52543,
`Back-End/artifacts/20261118T162425Z_c08071d/metadata.json`) against -0.2202 in round 1. And rest
now reaches the model. I called `/api/predict` for OKC against IND with a real `gameDate` of
2025-12-08, when OKC's `last_game_date` is 2025-12-07 and IND's is 2025-12-05: the probability
moves from 0.9051 to 0.8713, 3.4 points, in the right direction and at a plausible size. Round 1
that number was byte-identical at every date.

It is not higher for one reason that dominates everything else: the player layer, where every error
I measured in round 1 lives, is unchanged. `Back-End/nba/features/player_index.py:87` still builds
`pm36` as raw career plus-minus shrunk toward zero, with no team adjustment. I re-measured the
correlation I reported in round 1 and it reproduced: corr(`pm_weighted`, pre-game Elo) is 0.8363 on
dev-season team-games (n=30,784) and 0.8442 across the full 2000-2024 training window (n=59,288).
There is no defensive component, no recency term and no age term. And the mark-out fix, which is
real and which I verify below, has made that stale plus-minus visible as a wrong answer on the
product's single most interesting interaction: marking out Shai Gilgeous-Alexander costs OKC
0.3793 log-odds, while marking out Chet Holmgren costs 0.4119 and Jalen Williams 0.4025. The model
ranks the reigning MVP third among his own team's top three. That is the kind of answer a
basketball reader rejects on sight, and it is now one click away.

It is not lower because the measurement discipline in this project is better than most
professional work I see, and because of two negative results I want to credit specifically. The
probability interval I asked for in round 1 was built, measured at 0.857 leave-one-season-out
coverage against a 0.95 nominal level over 28 (bucket, season) pairs, and REFUSED
(`probability_intervals.json`, `verdict.decision = "neither"`). That is the right call and a better
answer than the one I asked for. And my own round 1 claim that `LEAGUE_GS36 = 8.0` should move to
the measured league mean was swept and shown to be wrong: 11.91 costs +0.00069 validation log loss
at t +5.00 and 13.78 costs +0.00111 at t +5.38, with 0 of 8 seasons dissenting
(`Back-End/nba/config.py:48-65`). The constant was kept and the comment that misdescribed it was
fixed. A project that measures a reviewer's recommendation and then refuses it, in writing, is
doing the thing I most want to see.

Calibration is now genuinely good. Every one of the ten holdout reliability bins sits inside
|bias_z| 1.73, the worst being 0.5 to 0.6 at +1.73, and ECE fell from 0.0148 to 0.0120
(`track_record.json`, holdout segment).

### What would raise this by 1 point

1. Make `pm36` team-relative: subtract the team's own point differential per 36 team-minutes over
   the same games before shrinking (`player_index.py:87`). Acceptance test: corr(`pm_weighted`,
   pre-game Elo) under 0.4, re-measured on the training window where it is 0.8442 today.
2. A mark-out ordering that ranks a team's best player first. Acceptance test: for every team in
   the shipped state, sorting the 12 roster slots by the log-odds cost of marking each one out
   reproduces the ordering a basketball reader would give, and in particular the highest-`gs36`
   player with a top-three minute share is first.
3. Send a tipoff date from the product. `Front-End/src/hooks/usePrediction.js:89-93` posts only
   `homeTeam`, `awayTeam` and `overrides`, and `App.js:91` calls the hook with no date, so every
   prediction a user of the actual app sees still runs `D_rest = D_b2b = 0`. The backend half is
   finished and tested; the front end never asks.
4. Stop reporting a clipped model input as a measured day count (`Back-End/api/app.py:1104` and
   `Back-End/nba/explain/narrative.py:148`). See Regressions.
5. Drop `D_n_rot` and `D_rest`, or rewrite their sentences so they assert no mechanism. Both are
   now measurably inert and both are narrated as if they were not.
6. Ship the realized accuracy by confidence tier. `track_record.json` reports
   `by_tier.available = false` in the build that is live, so the one number that makes the word
   "Strong" mean something is missing from the product that prints it.

### What would raise this by 3 points

1. A defensive channel in the player rating. Game Score is 8.2 percent defence by term magnitude
   (my round 1 decomposition over 225,392 player-games), and nothing has changed that. The crude
   version is computable here: a player's minute-share-weighted exposure to his team's defensive
   rating, which exists per team-game at `spine.py:147`.
2. A recency and age aware player rating. The career expanding mean at `player_index.py:86` cannot
   represent decline, and my round 1 measurement had a 20-game rolling GS/36 beating it on
   correlation, MAE, RMSE and bias, with a 50/50 blend beating both.
3. Home and away split form, the one missing signal I could support (standardised coefficient
   +0.1225 on a dev fit, comparable to `D_std_net`'s own +0.167). `EXPANDING_COLS` at
   `Back-End/nba/features/team_form.py:23` is unchanged.
4. A neutral-site control that works. `arenaId` is still null for 100 percent of 2025 spine rows
   (re-measured), and `validate_spine` (`spine.py:159-225`) still has no assertion on it, so the
   only neutral-site mechanism in the model depends on a field the current feed does not supply and
   nothing fails. A 30-row arena geography file (latitude, longitude, time zone, elevation) also
   unlocks travel and altitude, the only genuinely new signal class this dataset can reach.
5. A data source. The snapshot still ends 2025-12-07. Every number in the product is a year old,
   which no amount of feature work fixes.
6. A live logged record rather than a backtest. The backtest is honest and says so
   (`track_record.json`, `is_live_record: false`), but 4,913 replayed games is evidence about the
   recipe, not a track record.

## Round 1 findings, re-checked

Every finding from every section of my round 1 report. Where the independent verifier narrowed a
claim, I re-checked the narrowed version.

### Strengths (re-checked, because a strength can decay or turn out to have been wrong)

| Round 1 claim | Verdict | Evidence |
|---|---|---|
| Elo is the right backbone and correctly implemented | Still true | `Back-End/nba/features/elo.py:56-85` is unchanged: K=20, the 538 MOV multiplier at `:81`, pre-game rating stored at `:76` before the update at `:84`, lazy carryover at `:63-66`. |
| The 2020 bubble home term is actually zeroed | Still true | `elo.py:69-71`, unchanged; `config.BUBBLE_ARENA_IDS` at `config.py:39`. |
| Rest is clipped for the right reason, and the data agrees | **Refuted by my own re-measurement** | On training-window regular-season games with neither team on a back-to-back (n=19,014, from `data/interim/rest.pkl` joined to the spine), home win rate by rest differential is 0.5948 at -1, 0.5745 at 0, 0.5766 at +1, 0.5883 at +2, 0.6106 at +3 (n=113). Flat, non-monotone, and backwards at -1. My round 1 numbers did not condition on back-to-back, so what I measured as a rest curve was the b2b effect in disguise. The clip is not load-bearing; `D_b2b` is the whole signal. See New finding 3. |
| The availability weight rolls on the team calendar | Still true | `Back-End/nba/features/rotation.py:5-9`, `:70-71`, unchanged. This remains the best single decision in the feature set. |
| Plus-minus is shrunk toward zero, the correct population mean | Still true, still raw | `player_index.py:87`, unchanged. Correct target, wrong quantity: see "D_pm" below. |
| The model refuses to ship features it measured as inert | Still true, and strengthened | `Back-End/nba/features/spec.py:61-81` still withholds `is_playoff`, and now also declares `REGULAR_SEASON_ONLY_LIMITATION`, which the API surfaces at `app.py:1308`. Still not applied to `D_n_rot` or `D_hhi`. |
| Possessions use Oliver's formula with the opponent's rebound side | **I was wrong in round 1** | The formula was defective and is now correct (`spine.py:23-35`, `:132-137`), verified against the league: 2023 mean pace 99.91, mean ortg 114.35. |

### Urgent

| Round 1 finding | Verdict | Evidence |
|---|---|---|
| Rest and back-to-back never reach the model in production | **Partly** | Fixed on the API path and fixed in the copy. `state_store.derive_rest()` (`state_store.py:131-176`) derives real values from a tipoff, `state_from_dict(..., game_date=...)` honours it (`state_store.py:747-748`), `app.py:1163-1165` passes a caller-supplied date only, and `narrative.py:130-133` now says "No game schedule is loaded, so rest and back-to-backs are assumed neutral" instead of printing the placeholder as fact. I measured it: OKC against IND moves 0.9051 to 0.8713 across a real home back-to-back. NOT fixed in the product: `Front-End/src/hooks/usePrediction.js:89-93` posts no `gameDate`, `App.js:91` passes none, and there is no date input anywhere in `Front-End/src`, so every prediction an actual user sees still has two of nine features at exactly zero. The product is now honest about it rather than wrong about it, which is a real improvement, but the features are still dead on the path that matters. |
| Elo season carryover is never applied to the served ratings (narrowed by the verifier to nice-to-fix) | **Fixed** | `state_store.next_game_elo()` at `state_store.py:334-352` applies `init + carryover * (r - init)` when the team's `last_season` differs from the season being served, it is called at `state_store.py:443`, and the result is recorded per team as `vintage.elo_carryover_applied` (`state_store.py:522`). The verifier was right that it was a no-op for the shipped snapshot, and this is the cheap insurance they recommended. |

### Should fix

| Round 1 finding | Verdict | Evidence |
|---|---|---|
| Player rating is biased by career length, because the shrinkage prior is wrong by a third | **Partly, and the prior half is Refuted** | The prior was swept on the validation block and my recommended values measured WORSE: 11.91 at +0.00069 (t +5.00), 13.78 at +0.00111 (t +5.38), 0 of 8 seasons dissenting (`config.py:55-60`). `LEAGUE_GS36 = 8.0` stands, recharacterised as a shrinkage target near replacement level, and `MEASURED_LEAGUE_MEAN_GS36 = 11.91` is recorded beside it as the thing it is not (`config.py:64-65`). My note 5 warned that moving the one constant would break the rookie fill, and they split the job instead: `REPLACEMENT_GS36 = 7.5` (`config.py:118`) now backs the serving fill. Two halves remain open: `rotation.py:62` still fills a no-history player with `config.LEAGUE_GS36` in the TRAINING path (numerically next door to 7.5, so this is now cosmetic), and the aging half of my bias table (25k-minute veterans over-rated by 1.50 GS/36) is untouched, because no recency or age term exists at `player_index.py:86` or `:97`. |
| Game Score is 79 percent scoring and 8 percent defence, and the product does not say so | **Partly** | Disclosed in exactly one place: `Front-End/src/components/PlayerImpactPanel.js:204` now reads "career offensive production per 36 minutes". Not disclosed in the API unit string (`app.py:1082`, still "minutes-weighted Game Score per 36"), not in the narrative (`narrative.py:101-103`, "minutes-weighted career production (Game Score per 36)"), and not in the `limitations` array (`app.py:1300-1310`). No defensive channel was added. |
| D_pm is 84 percent a restatement of Elo and is shown to the user as player quality | **Open** | `player_index.py:87` unchanged. Re-measured: corr(`pm_weighted`, pre-game Elo) 0.8363 on dev team-games (n=30,784), 0.8442 on the full training window (n=59,288), against corr(`talent`, Elo) 0.6269. `contributions.py:27` still labels the group "Minutes-weighted player quality". Standardised coefficient is now 0.11699, fourth largest. New consequence below. |
| The rotation-shape group is measurably inert but the UI narrates a mechanism for it | **Open, and slightly worse in explanatory terms** | `spec.py:49-52` still ships both. Re-priced from the new refit: `D_n_rot` is -0.00372 standardised over a scale of 1.4225, which is -0.00262 log-odds per rotation player (the sign has flipped since round 1, so depth is now a liability), and `D_hhi` is -0.04141 over 0.013501, which is -3.07 log-odds per unit of Herfindahl, still signed against basketball intuition. `narrative.py:167-170` still says "A more concentrated rotation is thinner if foul trouble or an early exit hits". The new wrinkle: `state.py:90-93` deliberately freezes `n_rot`, `hhi` and `top5_share` on a mark-out, so in the one situation that sentence describes, the numbers it quotes are now provably unchanged. |
| Marking a below-average player out raises his team's talent number | **Fixed** | `PlayerSlot.nominal_weight` and `effective_gs36` (`state.py:31-60`) keep the minutes in the denominator and assign them to a replacement body capped at the player's own rating; `RosterState.aggregates` (`state.py:67-122`) documents the measurement that drove it (250 of 410 single mark-outs raised the rating). I verified monotonicity across all 12 OKC slots: talent falls for every one, from 13.79 base to 13.76 for the lowest-rated slot and 12.29 for the highest. |

### Nice to fix

| Round 1 finding | Verdict | Evidence |
|---|---|---|
| A static home-court advantage of 65 Elo points is a 1990s number | **Partly** | Swept and recorded: 65 to 95 moves validation log loss by 0.00002 "because the home term is absorbed by the model's intercept once D_elo is present" (`config.py:29-30`). That is the caveat I stated myself in round 1, so the predictive half of my finding is correctly closed. The half I actually rested the finding on is open: `ELO_HFA = 65.0` (`config.py:35`) still implies a 0.5925 home win rate, I re-measured 0.5439, 0.5805, 0.5431 and 0.5446 for 2021 to 2024 (mean 0.553), and the user is still shown those ratings directly ("carries a 339-point Elo edge", `narrative.py:89-90`). |
| Rest is linear where the data is a step | **Superseded, and better than I asked for** | The calendar-day b2b fix moved the signal where it belongs. The per-unit `D_rest` coefficient fell from 0.0720 to 0.02203 log-odds per day (0.02373 over a scale of 1.07734), which now matches the realised +3-day effect (3 x 0.0220 = 0.066 log-odds, about 1.6 points, against roughly 1.9 measured). My proposed step parameterisation is no longer the right fix; the right fix is to drop the term, see New finding 3. |
| arenaId is 100 percent null in the newest season, so the only neutral-site control is silently dead | **Open** | Re-measured: `arenaId` null rate by season is 0.0 for 2020 to 2024 and 1.0 for 2025. `validate_spine` (`spine.py:159-225`) checks four-factor nulls, pace antisymmetry and league pace and ortg bands, and still has no `arenaId` assertion. The bubble guard at `elo.py:71` still tests `arena == arena` and falls through to full HFA. |
| Season-to-date net rating is schedule-contaminated and is shown to the user unadjusted | **Open** | `team_form.py:23` unchanged, no opponent adjustment and no venue split. `narrative.py:175-182` still says "Season to date, X has outscored opponents by N per 100 possessions" with no games-played qualifier, although `games_played` is computed at `team_form.py:37` and carried into the state at `state_store.py:498`. In the live snapshot this prints "16.18 per 100" for OKC with nothing saying how many games stand behind it. |

### Improvements to existing systems

| Round 1 finding | Verdict | Evidence |
|---|---|---|
| Blend career rating with recent form | **Open** | No `gs36_recent` column, no exponential mean, no half-life anywhere in `player_index.py`. |
| Add home/away split form | **Open** | `EXPANDING_COLS` at `team_form.py:23` is still `["net_rtg", "ortg", "drtg", "eFG", "TOVpct", "ORBpct", "FTr"]`. No masked home or away columns. |
| Let the feature spec distinguish anti-symmetric team features from symmetric game context | **Open** | `Feature` at `spec.py:23-32` has no `symmetry` field; `test_assemble.py:56` still asserts anti-symmetry over every feature. |
| Make the explanation honest about collinearity | **Open** | `contributions.py` is unchanged and still presents six independent group bars. A repository-wide grep for "overlap", "correlat" and "double count" across `Front-End/src`, `api/app.py` and `nba/explain/` finds one hit, about overlapping dots in `ReliabilityCurve.js:37`. The display inconsistency also stands: the fitted Elo slope is 0.4281/148.4713 = 0.002883 log-odds per Elo point, exactly half of Elo's own `ln(10)/400 = 0.005756`, so the "339-point Elo edge" sentence still means half what a reader who knows Elo will assume. |

### New things to add

| Round 1 finding | Verdict | Evidence |
|---|---|---|
| A playoff mode, or an explicit statement that every number is a regular-season number | **Fixed at the minimum-viable level** | `spec.py:71-81` declares `REGULAR_SEASON_ONLY_LIMITATION` next to the spec that makes it true, and `app.py:1308` puts it in the `limitations` array on every response. I saw it in all three live responses I pulled. One note: their playoff home-win figures (0.6447 against 0.6164, `spec.py:65`) differ from my 0.6386 against 0.5999, presumably a different season window; the direction and rough size agree. |
| Minutes priors so the player layer works in October | **Open** | No seeding of `exp_min` from the prior season anywhere in `rotation.py` or `state_store.py`. Partially mitigated by the season-rollover case 2 at `state_store.py:406-413`, which carries a whole prior-season state rather than dropping the team, but that is a different mechanism with its own problem (see Regressions). |
| Signals I tested and would NOT add | **Open as record-keeping** | None of the four rejected signals is recorded in `docs/`, so a later round may re-litigate pace, the pace-amplifies-the-favourite interaction, road-trip length and strength of schedule. `docs/FUTURE_IMPROVEMENTS.md:16-18` still lists "strength-of-schedule adjustment" as "Still untested". |
| What I could not build because the data does not support it (arena geography) | **Open** | No arena latitude, longitude, time zone or elevation file under `Back-End/data/raw` or anywhere in `nba/`. |

## Regressions

### R1. The API reports a clipped model input in a field named `rest_days`, and the narrative prints it as a measured fact

- Where: `Back-End/api/app.py:1104`, `Back-End/nba/explain/narrative.py:148`, against
  `Back-End/nba/features/state_store.py:170-176` and `:779`.
- What: `derive_rest()` returns both the raw day gap (`rest_days`) and the clipped model input
  (`rest_c`), and `state_from_dict` puts the raw gap into `TeamState.display["rest_days"]`
  (`state_store.py:779`). `app.py:1104` then throws the raw value away and populates the response
  field named `rest_days` from `st.rest_c`, the clipped one. Because `schedule_assumed` is False
  whenever a caller supplies a date, `narrative.py:148` prints the clipped number as a factual
  statement about two named teams.
- Measured, through the Flask test client against the shipped bundle: with `gameDate` 2025-12-14 and
  OKC's `last_game_date` of 2025-12-07, a true gap of 7 days, the response says
  `matchup.home.rest_days = 6.0`. With `gameDate` 2026-11-19, a true gap of 347 days, it also says
  `6.0`, `schedule.assumed` is False, `schedule.source` is "measured", and the sentence reads
  "Neither team is on a back-to-back. Days of rest: Oklahoma City Thunder 6, Indiana Pacers 6."
- Why it matters: this is the same defect class the batch was built to kill. Round 1 the number was
  a hardcoded placeholder printed as fact; today it is a clipped feature value printed as fact, with
  a label asserting it was measured. Real NBA gaps above 6 days are not rare: the All-Star break,
  the end-to-start of a season, and any schedule quirk. A reader who sees "6" for a 9-day break and
  "6" for an 11-month gap has been told something false by a system that just added a
  `schedule_known` flag specifically to stop that.
- Fix: in `app.py:1104`, report `st.display["rest_days"]` as `rest_days` and `st.rest_c` as a
  separate `rest_clipped_for_model` field. In `narrative.py:134-148`, print the raw gap, and when
  the raw gap exceeds `config.REST_CLIP_HI` say so ("12 days since its last game; the model treats
  anything past 6 the same"). Add a test asserting that a 9-day gap reports 9 and not 6.

### R2. The `vintage` provenance block is computed for every team and never read on the serving path

- Where: `Back-End/nba/features/state_store.py:518-531` and `:780`, against `Back-End/api/app.py`.
- What: the rollover work added a per-team `vintage` block carrying `basis_season`,
  `carried_forward`, `form_available`, `elo_carryover_applied`, `rotation_source` and a `reason`
  string. A grep of `Back-End/api/app.py` for "vintage", "carried_forward", "basis_season" and
  "form_available" returns nothing. The only consumers in the repository are
  `nba/replay/harness.py:360-361` and the tests. So the block is computed, serialised into
  `team_state.json`, and dropped at the boundary.
- Why it matters as basketball: case 2 at `state_store.py:406-413` builds a team's whole state from
  its own PREVIOUS season when it has not played yet in the league's latest season. That is the
  right call for keeping the team in the picker, but it means `D_std_net` can compare one team's
  completed 82-game net rating against an opponent whose `std_net` is NaN after two games and is
  therefore imputed to the declared prior of 0.0 (`spec.py:57`). With the shipped per-unit
  coefficient of 0.15627/7.39018 = 0.02115 log-odds per point of net rating, a 6-point prior-season
  net rating against an imputed 0.0 is 0.127 log-odds, about 3 percentage points, assigned purely on
  the basis of which team has already tipped off. Nothing in the response says a side's form number
  is a season old. The condition is latent in the shipped snapshot (all 30 teams have
  `basis_season` 2025, so no team is carried), which is why it is a regression waiting rather than a
  live wrong answer, and it will become live on the first opening night after a refresh.
- Fix: read the block in `_side_block` (`app.py:1098-1110`) and expose `vintage.basis_season`,
  `carried_forward` and `form_available`. When either side is carried forward, append the `reason`
  string to `limitations` and suppress or qualify the `team_form` sentence at `narrative.py:175-182`
  the way the `rest_schedule` sentence is already suppressed at `narrative.py:130-133`. That pattern
  is already in the codebase and already tested; it just was not applied to the second
  not-really-known quantity.

### R3. `docs/REBUILD_NOTES.md` now names a build that is not the current one, and lists as open three things that were done

- Where: `docs/REBUILD_NOTES.md:7-8`, `:203`, `:260`, `:269-274`, against `Back-End/artifacts/CURRENT`.
- What: `CURRENT` reads `20261118T162425Z_c08071d`. `REBUILD_NOTES.md:7-8` says the final holdout
  table "is from build `20260908T202607Z_c08071d`, the bundle named by `Back-End/artifacts/CURRENT`",
  and `:203` repeats it. The holdout table at `:210` still reads log loss 0.6176, Brier 0.2145, AUC
  0.7081, ECE 0.0148; the current `metrics.json` says 0.6173, 0.2144, 0.7086, 0.0120. Line 260 says
  "31 tests pass"; the suite is 537. Lines 269-274 list under "Still open": sweep the Elo
  hyperparameters, sweep the player-rating shrinkage, and "No 80% probability interval yet". All
  three were done, and `config.py:26-33` and `:41-45` record the sweeps as SWEPT on 2026-11-18.
- Why it matters: this file is where the model's measured decisions are recorded, and it is the file
  a reader consults to answer "was the shrinkage prior ever measured?" It now answers no while
  `config.py` answers yes. `Back-End/tests/test_docs_truth.py` enforces agreement between
  `README.md` and the current bundle, and `README.md` is correct (log loss 0.6173 at `README.md:31`,
  ECE 0.0120 at `:34`), so the guard exists and simply does not cover this file.
- Fix: either date-stamp the holdout section as historical and remove the claim that it is CURRENT,
  or extend `test_docs_truth.py` to assert that any `.md` file naming a build id names one that
  exists and, when it claims to be CURRENT, that it is. Move the three closed items out of "Still
  open" and record the sweep outcomes with their paired deltas, which is what the rest of the file
  does well.

## What I looked at

Read in full: `Back-End/nba/features/elo.py`, `rest.py`, `rotation.py`, `player_index.py`,
`state.py`, `spec.py`, `team_form.py`, `state_store.py` (docstring, `derive_rest`, `assumed_rest`,
`carry_forward`, `next_game_elo`, `next_game_form`, `next_game_rotation`,
`serving_state_from_frames`, `state_from_dict`); `Back-End/nba/config.py`;
`Back-End/nba/explain/narrative.py` and `contributions.py`; `Back-End/nba/features/spine.py`
(possessions, rebound rate, `validate_spine`); `Back-End/nba/replay/__init__.py`.
Read in part: `Back-End/api/app.py` (bundle loading, `_game_date`, `_schedule_assumed`,
`PICK_STRENGTH_BANDS`, `_pick_strength`, `_side_block`, the group evidence table, the predict path
and the `limitations` array); `Back-End/nba/bundle_format.py`; `Front-End/src/hooks/usePrediction.js`;
`Front-End/src/components/PlayerImpactPanel.js` and `TrackRecordPanel.js`;
`Front-End/src/lib/trackRecord.js`; `docs/REBUILD_NOTES.md`, `README.md`,
`docs/FUTURE_IMPROVEMENTS.md`; `Back-End/tests/test_train_serve_parity.py`, `test_replay.py`,
`test_docs_truth.py` (signatures and tolerances only).

Artifacts read: `Back-End/artifacts/20261118T162425Z_c08071d/metadata.json`, `track_record.json`
and `probability_intervals.json`.

Ran, all read-only: the backend suite with the project's own interpreter, 532 passed and 5 skipped
of 537 attempted, the skips all "no complete pickled bundle under artifacts/CURRENT", which is
expected now that the pickles are gone. The front-end suite, 224 passed in 18 suites. The Flask test
client in process against the shipped bundle, for rest derivation across five tipoff dates, the
mark-out decomposition over all 12 OKC roster slots, and a full 870-matchup sweep of the shipped
state. Measurement scripts in my scratchpad against `Back-End/data/interim/*.pkl` (aggregates only).
I started no server, ran no training, wrote nothing outside this report, and printed no secret.

Protocol discipline: every realised-rate measurement I quote is a descriptive property of the sport
(home win rates, rest curves, pace and ortg means), not a model selection, so quoting them over the
training window including holdout seasons does not open the holdout. I fitted nothing. The fitted
coefficients I quote are read from the shipped `metadata.json`.

Deliberately not covered: API design and security, code structure, front-end accessibility and
visual design, the CI configuration, the bundle checksum and fingerprint machinery, and the sweep
harness internals. Other reviewers hold those.

## Strengths

### The possession estimate is now correct, and it can be checked against the league

- Where: `Back-End/nba/features/spine.py:23-35`, `:132-137`, `:176-213`.
- What and why: `offensive_rebound_rate(ORB, oDRB)` pairs a team's offensive rebounds with the
  opponent's defensive rebounds, which is the pair that partitions that team's misses, and each
  side's possession estimate takes its own rate. The resulting league means land on the real NBA:
  measured from the spine for regular-season games, mean pace is 95.57 in 2014 rising to 100.94 in
  2025 and mean ortg 104.71 rising to 115.56, which is the actual shape of the last decade. Two
  guards keep it there: `net_rtg` must be antisymmetric within a game to 1e-6 (`:181-187`), which
  catches exactly the wrong-rebound-rate defect, and league pace and ortg must sit inside bands
  taken from NBA history rather than from this dataset (`:19-20`, `:202-213`).
- Fix: none. This is the single most valuable change between the rounds in my lens, because every
  rate feature in the model was built on the wrong number.

### Back-to-back is measured the way basketball means it

- Where: `Back-End/nba/features/rest.py:23-35`, `Back-End/nba/features/state_store.py:170-176`,
  `Back-End/nba/config.py:81-84`.
- What and why: the gap is diffed on the normalised game DATE, so a 7pm game followed by a 10pm game
  the next night is one day apart and is a back-to-back, and two games on one calendar day are zero
  apart. The comment records that raw elapsed hours miscoded 29.4 percent of real back-to-backs as
  rested. The training rule and the serving rule now read the same band from `config`, and
  `tests/test_serving_state.py` pins them together. The fitted effect grew as a result, to -0.2775
  log-odds per unit, which makes `D_b2b` the second largest per-unit effect in the model after Elo,
  as it should be.
- Fix: none, except the inline-constants follow-up `config.py:74-76` already names.

### The mark-out override is now monotone, through the arithmetic a real bench uses

- Where: `Back-End/nba/features/state.py:31-60`, `:67-122`, `Back-End/nba/config.py:108-124`.
- What and why: minutes are conserved and the freed minutes are played by a replacement body at
  `REPLACEMENT_GS36 = 7.5`, capped at the player's own rating so sitting someone can never be an
  upgrade. That is structurally right, and it is the fix I asked for. I verified it rather than
  trusting the docstring: marking out each of OKC's 12 roster slots in turn lowers team talent every
  time, by `share * (gs36 - 7.5)`, from 13.79 to 13.76 for the weakest slot and to 12.29 for the
  strongest. `avail_share` is untouched, so the availability channel still carries "this team is
  missing people" separately.
- Fix: none to the arithmetic. The ordering it produces is a separate problem, below.

### The probability interval was built, measured, and refused

- Where: `Back-End/artifacts/20261118T162425Z_c08071d/probability_intervals.json`.
- What and why: I asked for an interval in round 1. The measured leave-one-season-out coverage is
  0.8571 against a 0.95 nominal level over 28 (bucket, season) pairs, below a pre-set 0.90 floor, so
  nothing ships. The verdict block also records that a looser per-bucket rule (covers 3 of 4
  held-out seasons) passes in all 7 buckets, and explicitly says that rule is not the gate because a
  construction can pass it and still cover well under nominal. And it declines to put a band around
  the probability itself on the correct ground that a band on an estimate of a Bernoulli parameter
  is not something a reader can check against a result. That is better statistics than my request
  was, and it is the right answer.
- Fix: none.

### Calibration is good, and the backtest says what kind of record it is

- Where: `track_record.json`, holdout segment.
- What and why: all ten reliability bins sit inside |bias_z| 1.73 (the worst being 0.5 to 0.6 at
  +1.73), ECE is 0.0120, and accuracy carries a Wilson interval (0.6475 to 0.6740). The per-season
  breakdown is honest about 2022 being the worst year (log loss 0.6421, AUC 0.6638). The
  `disclosure` field says in plain words that this is a backtest and that no probability in it was
  logged before a tipoff. Unavailable sub-blocks say `available: false` with a reason rather than
  rendering empty, which is the right pattern even where it leaves a gap (see New finding 4).
- Fix: none to the method.

## Urgent (fix now)

### The mark-out ordering ranks the reigning MVP third among his own team's top three

- Where: `Back-End/nba/features/player_index.py:87`, `Back-End/nba/features/spec.py:45-48`,
  `Back-End/nba/features/state.py:116-118`.
- What: I marked out each of OKC's 12 roster slots in turn against IND, reconstructed the feature
  vector through the same `build_matchup_vector` the API uses, and decomposed the change in the
  logit per feature using the shipped coefficients and scaler. The totals, in log-odds, worst first:

  | marked out | gs36 | pm36 | exp min | D_talent | D_pm | D_avail | total |
  |---|---|---|---|---|---|---|---|
  | Chet Holmgren | 16.90 | 8.07 | 27.6 | -0.2016 | -0.0636 | -0.1467 | **-0.4119** |
  | Jalen Williams | 16.61 | 4.21 | 29.1 | -0.2063 | -0.0414 | -0.1548 | **-0.4025** |
  | Shai Gilgeous-Alexander | 21.52 | 3.40 | 27.1 | -0.2369 | -0.0269 | -0.1155 | **-0.3793** |
  | Ajay Mitchell | 11.94 | 7.55 | 23.4 | -0.0810 | -0.0513 | -0.1246 | -0.2569 |
  | Cason Wallace | 10.20 | 6.13 | 26.0 | -0.0547 | -0.0485 | -0.1384 | -0.2416 |

  The talent channel is correct and ranks SGA first by a clear margin. He loses the ordering in the
  other two channels. `D_pm` prices him at career plus-minus per 36 of 3.40, which is below five of
  his own teammates, because raw career plus-minus is dominated by the quality of the teams a player
  happened to be on and his OKC career began on a tanking roster. `D_avail` prices the absence by
  projected MINUTES alone and is identity-blind, so Jalen Williams at 29.1 projected minutes draws a
  larger availability penalty than SGA at 27.1. For 9 of the 12 slots the availability channel is
  the LARGEST single contributor to the mark-out effect, which is to say the product's answer to
  "what if he sits?" is driven more by how many minutes he plays than by how good he is.
- Why it matters: this is the headline interactive feature of the product and the only lever the
  user has. `Front-End/src/components/PlayerImpactPanel.js` invites them to "Tick Out to see the
  prediction without a player", and the panel shows the `pm36` column that produces the inversion.
  A user who sits the MVP, sees a 2.5-point drop, then sits a third option and sees a 3.4-point
  drop, has been shown an answer no basketball reader accepts. It is also the user-visible
  consequence of my round 1 `D_pm` finding, which is why I am moving that finding from "should fix"
  to urgent: it is no longer only a wrong story, it is a wrong number on the path the product leads
  people down.
- Fix: two parts, and the first is the one that matters.
  (1) Make plus-minus team-relative before shrinking. For each player-game subtract the team's own
  point differential per 36 team-minutes over the same games, `pm_rel = pm36_player - pm36_team`,
  from `point_diff` and `numMinutes` already in the spine (`spine.py:113`, `:76`), and shrink
  `pm_rel` toward zero with the existing K. Acceptance test: corr(`pm_weighted`, pre-game Elo) under
  0.4 on the training window, against 0.8442 today.
  (2) Make the availability penalty aware of who is missing, or stop charging it twice. With the
  replacement-body arithmetic now in place, `D_talent` already prices the absence correctly; the
  minutes-only `D_avail` charge is a second, identity-blind charge for the same event and it is
  large enough to reorder the result. The cheap version is to weight the availability shortfall by
  the slot's rating above replacement rather than by raw minute share. Acceptance test: for every
  team in the shipped state, the slot with the highest `gs36` among the top three minute shares is
  first in the mark-out ordering.

## Should fix

### The mark-out control produces a feature combination that cannot occur in training

- Where: `Back-End/nba/features/state.py:105-122`, `Back-End/nba/features/rotation.py:70-75`,
  `Back-End/nba/features/spec.py:47-48`.
- What: in training, `avail_share` is `sum(exp_min * part) / sum(exp_min)` over players whose
  5-game rolling minute mean clears `MIN_EXP_MINUTES`, where both `exp_min` and `part` are rolling
  means over the same five team games. A player who has played 0 of the last 5 therefore has
  `exp_min` near 0 and drops out of both numerator and denominator. A mark-out instead sets his
  availability weight to 0 while keeping his `exp_min` at the full 5-game mean, which is
  arithmetically impossible in training: you cannot have played none of the last five games and
  still carry a 27-minute 5-game average.
- Measured, from `data/interim/rotation.pkl` joined to the spine, regular-season games: on dev
  seasons `avail_share` has a hard floor of 0.6725, a 1st percentile of 0.8371, and only 0.32
  percent of rows below 0.80. On the differential, over the full 2000-2024 training window
  (n=29,594), `D_avail` ranges from -0.2997 to +0.3167. OKC's base `D_avail` against IND is -0.071,
  which has 2,446 supporting games (8.3 percent). One mark-out takes it to -0.178, which has 72
  supporting games (0.24 percent). Two takes it past -0.28, which has ONE.
- Why it matters: the product moves `D_avail` by roughly one and a half training standard
  deviations per click, into a region with a few dozen supporting games, on a configuration the
  training data cannot contain. The 4-sigma input guard (`spec.py:93-115`) catches the two-player
  case and labels it, which is good and deliberate, but the one-player case on a team that is
  already short-handed sits at the 0.24th percentile and is returned with
  `probability.extrapolated: false` and `confidence_tier: "strong"`. I verified that for the SGA
  mark-out above.
- Fix: when a slot is forced out, decay its `exp_min` the way an absence decays it in training
  rather than only zeroing its availability weight, so the served `(D_talent, D_avail)` pair sits
  where a real absence sits. Short of that, add a per-feature support check alongside the sigma
  check: carry each feature's observed training percentiles into `feature_spec.json` (which
  `spec.py:112-114` already names as the intended replacement for the sigma stand-in) and label an
  answer whose input sits below the 1st or above the 99th training percentile, not only one past 4
  sigma.

### D_rest carries no measurable basketball content once D_b2b is present, and the UI narrates it anyway

- Where: `Back-End/nba/features/spec.py:53-54`, `Back-End/nba/explain/narrative.py:134-148`,
  `Back-End/nba/explain/contributions.py:29`.
- What and why: measured on `data/interim/rest.pkl` joined to the spine, regular-season games
  2000-2024, restricted to the 19,014 games where NEITHER team is on a back-to-back, the home win
  rate by rest differential is 0.5333 at -4 (n=30), 0.5294 at -3 (n=68), 0.5872 at -2 (n=407),
  0.5948 at -1 (n=2,369), 0.5745 at 0 (n=12,822), 0.5766 at +1 (n=2,558), 0.5883 at +2 (n=600),
  0.6106 at +3 (n=113), 0.4468 at +4 (n=47). There is no monotone effect, the sign at -1 runs
  backwards, and the full-sample curve I measured in round 1 was the back-to-back effect in
  disguise. The b2b split on the same data is clean: 0.5192 when only the home team is on one
  (n=2,398), 0.6333 when only the away team is (n=6,431), 0.5915 when both are (n=2,174), 0.5777
  when neither is (n=19,014). So `D_b2b` is the whole schedule signal, and `D_rest` is fitting
  curvature at 0.0220 log-odds per day over a clipped range of 12, which is up to 0.13 log-odds on
  the rare large differentials with no measured support for any of it. Meanwhile the group sentence
  at `narrative.py:148` leads with days of rest and the group is labelled "Rest and schedule"
  (`contributions.py:29`), so the inert half is the half the reader sees first.
- Fix: price `D_rest` on the validation block with the existing harness, as a paired per-season
  delta against dropping it, and drop it if it comes back inside the noise, which my measurement
  says it will. If it stays, reorder the sentence to lead with back-to-back status and say that days
  of rest beyond a back-to-back carry almost no weight. This is the same standard `is_playoff` and
  rotation continuity were held to.

### The realized accuracy by confidence tier is missing from the build that prints the tiers

- Where: `Back-End/artifacts/20261118T162425Z_c08071d/track_record.json`,
  `Back-End/api/app.py:515-518`, `Front-End/src/components/TrackRecordPanel.js:134`.
- What: the product labels every prediction with an adjective from `PICK_STRENGTH_BANDS` at 0.55,
  0.60 and 0.68 on the favoured side's probability. In the shipped track record, both the holdout
  and validation segments report `by_tier.available: false`, with the reason that the segment "was
  rebuilt from the aggregates in metrics.json, which hold no per-game probability, outcome, team or
  date; run `python -m nba.train.run_training` to emit the per-game record". `biggest_misses` and
  the per-game `games` block are empty for the same reason, and `trailing_windows` is `[]`. The
  front-end panel gates the tier table on `record.tiers.length > 0`, so it renders overall accuracy
  and silently omits the table, with no sign that a reason string exists.
- Why it matters: `TrackRecordPanel.js:44-47` states the point itself, that the tier table "is the
  part people came for" because it answers "when it says Strong, how often is it right" with a
  count rather than an adjective. In the live build it answers nothing. The band edges are
  themselves judgement numbers with no recorded measurement behind them.
- Fix: run the training path that emits the per-game record and rebuild the track record from it, so
  `by_tier` is populated. Until then, render the `reason` string rather than nothing. In the
  meantime, here is the number computed from the reliability bins that ARE shipped, on the holdout:
  the favoured side is right 2,215 of 3,089 (0.7171) when its probability is at least 0.6, 1,222 of
  1,573 (0.7769) at 0.7 or more, 363 of 429 (0.8462) at 0.8 or more, and 41 of 45 (0.9111) at 0.9 or
  more. That is enough to show the tiers are directionally honest, and it belongs in the product.

## Nice to fix

### There is no guard on the output being in a probability band the model has barely seen

- Where: `Back-End/nba/features/spec.py:93-115`, `Back-End/api/app.py:515-518`.
- What and why: the extrapolation guard is a statement about the inputs, 4 training standard
  deviations per feature. I swept all 870 selectable matchups in the shipped state, scored each
  through the model card and the Platt pair, and it fires on 2 of them. Meanwhile the calibrated
  probabilities span 0.0483 to 0.9716, 3.3 percent of matchups sit at or above 0.90 and 0.9 percent
  at or below 0.10, and 50.0 percent of all matchups land in the "Strong" band. On the holdout, by
  contrast, only 45 of 4,913 real games (0.9 percent) reached the 0.9 to 1.0 bin, and the highest
  observed rate in any bin is 0.9111. So the picker's reachable probability space is roughly three
  to four times denser in the extreme tail than a real schedule is, and its top end (0.972) sits
  above anything the calibrator has evidence about, while the adjective "Strong" covers half the
  cells and discriminates nothing.
- Fix: add an output-side note, not a clamp. When the calibrated probability lands in a holdout
  reliability bin holding fewer than some pre-set number of games, say so in one sentence: "only 45
  of 4,913 held-out games were predicted this confidently, and the model was right in 41 of them."
  That is a true statement, it uses data already in `track_record.json`, and it is exactly the kind
  of honesty the rest of this project already practises.

### The replay harness has no committed reading

- Where: `Back-End/nba/replay/__init__.py:21-32`, `Back-End/tests/test_replay.py`.
- What and why: the harness is the right instrument, built for the right reason, and its docstring
  names the four serving defects that were invisible to training-side tests. But
  `tests/test_replay.py` runs 51 tests in 3.5 seconds against a synthetic league written in the
  fixtures (`test_replay.py:63-137`), and I can find no committed report of the serve-versus-train
  gap for build `20261118T162425Z_c08071d` anywhere under `Back-End/` or `docs/`. The instrument
  exists; the reading does not.
- Fix: run it once against the real interim tables for a sample of 2024 and 2025 games and commit
  the report beside the build, with the log-loss gap, the probability-difference distribution and
  the per-feature attribution the module already produces. A number is worth more than a harness.

### Season-to-date net rating is still printed without the games behind it

- Where: `Back-End/nba/explain/narrative.py:175-182`, `Back-End/nba/features/team_form.py:37`,
  `Back-End/nba/features/state_store.py:498`.
- What and why: the live sentence reads "Season to date, Oklahoma City Thunder has outscored
  opponents by 16.18 per 100 possessions and Indiana Pacers by -8.21, an edge of 24.39". A 24-point
  net-rating gap is 3.3 training standard deviations of `D_std_net` and the number is unadjusted for
  schedule (round 1 measurement: corr between a team's season-to-date net rating and the mean
  pre-game Elo of its opponents faced is -0.2575). `games_played` is computed and carried into the
  state and is not used in the sentence.
- Fix: add the game count to the sentence, and when `games_played` is below a threshold say the
  figure is early. This costs one interpolation and is the difference between a statistic and a
  statistic a reader can weigh.

### An `arenaId` assertion, so the neutral-site mechanism cannot die quietly

- Where: `Back-End/nba/features/spine.py:159-225`, `:71`.
- What and why: re-measured, `arenaId` is null for 0.0 percent of spine rows in 2020 through 2024
  and 100 percent in 2025. `validate_spine` has gained three good checks since round 1 (pace
  antisymmetry, pace band, ortg band) and still has none on this column, so the bubble guard at
  `elo.py:71` silently falls through to full home-court for the newest season. The scale is small,
  as I said in round 1, but the build is now the place where this project catches feed changes.
- Fix: add `arenaId` to the null-rate assertions. One line, and it turns a silent degradation into a
  failed build.

## New things to add

### A defensive signal, even a crude one

Unchanged from round 1 and still the largest gap in the player layer. Game Score is 8.2 percent
defence by term magnitude, so a rim protector who deters shots and a point-of-attack defender who
forces a reset are invisible. `drtg` exists per team-game at `spine.py:147` and a
minute-share-weighted exposure to it, shrunk the same way, is a real if confounded channel. Say it
is confounded by teammates; 8.2 percent is effectively zero and a confounded number beats a missing
one.

### A recency and age aware rating

Unchanged from round 1. `player_index.py:86` is a career expanding mean, so a 35-year-old is still
credited with his prime. This is also the cheapest fix for the veteran half of my round 1 bias table,
which the shrinkage sweep did not address because the sweep was about the prior, not about aging.

### Arena geography

Thirty rows of latitude, longitude, time zone and elevation. It is the only genuinely new signal
class this dataset can reach, altitude is a well-documented home-court modifier for Denver and Utah,
and a team-specific home term becomes testable the moment the geography exists.

### Record the signals that were tested and rejected

My round 1 report lists four candidate signals that measured near zero here (pace as a main effect,
pace as an amplifier of the favourite, road-trip length, strength of schedule as a feature) plus one
that is algebraically identical to `D_std_net` in a linear model. None of them is recorded in
`docs/`, and `docs/FUTURE_IMPROVEMENTS.md:16-18` still lists strength of schedule as untested. Three
lines in `REBUILD_NOTES.md` saves the next round from re-running them.

## Notes for the next review

1. The highest-value single check in my lens takes two minutes: mark out each slot on one team's
   roster in turn and sort by the change in the probability. If the team's best player is not first,
   the player layer has not been fixed. Today he is third.
2. Re-measure corr(`pm_weighted`, pre-game Elo) on the training window. It was 0.8405 in round 1 and
   0.8442 today. It is a five-line script against `data/interim/rotation.pkl` and `elo.pkl`, and it
   is the single number that tells you whether `D_pm` is a player feature or a second copy of Elo.
3. My round 1 "rest is clipped for the right reason" strength was wrong, and the reason is worth
   remembering: I measured the rest curve without conditioning on back-to-back, so the b2b effect
   showed up as a rest effect. Any future rest work must condition on b2b first.
4. My round 1 recommendation to move `LEAGUE_GS36` to the measured league mean was measured and
   refuted (`config.py:48-65`). Do not re-propose it. The aging half of that finding is still open
   and is a different mechanism.
5. The clipped-value-printed-as-fact defect in Regressions R1 is the third instance of the same
   family in this project's history. The pattern to look for is any place where a model input and a
   human-readable quantity share a name. `rest_days` is one. Check `n_rot` and `avail_share` next:
   both are printed to the user as counts and shares while being fitted as differentials.
6. Nothing in `docs/` records the player-layer findings from round 1 as deliberated and deferred, so
   there is no way to tell from the repository whether they were considered and declined or simply
   not reached. A decision log entry either way would be worth more to the next round than another
   doc.

## Independent verification

An independent skeptic re-ran the four claims above against commit `e7412c2`, trying to break each
one. Method: the shipped bundle `20261118T162425Z_c08071d` through the Flask test client, the
`build_matchup_vector` the API uses, `git show 4be4a16` for anything called a regression, and the
full backend suite (532 passed, 5 skipped, 537 collected, 365 s). Verdicts below.

### Claim 1. The mark-out ordering ranks the reigning MVP third among his own team's top three

**Verdict: Partly confirmed. Corrected severity: should fix, not urgent.**

The measurement reproduces to the digit. Marking out each OKC slot in turn against IND and
decomposing the standardised logit with the shipped `coefficients`, `scaler_mean` and `scaler_scale`
from `Back-End/artifacts/20261118T162425Z_c08071d/metadata.json`:

| Slot | Total | D_talent | D_pm | D_avail | gs36 | pm36 | min |
|---|---|---|---|---|---|---|---|
| Chet Holmgren | -0.4119 | -0.2016 | -0.0636 | -0.1467 | 16.90 | 8.07 | 27.6 |
| Jalen Williams | -0.4025 | -0.2063 | -0.0414 | -0.1548 | 16.61 | 4.21 | 29.1 |
| Shai Gilgeous-Alexander | -0.3793 | -0.2369 | -0.0269 | -0.1155 | 21.52 | 3.40 | 27.1 |
| Ajay Mitchell | -0.2569 | -0.0810 | -0.0513 | -0.1246 | 11.94 | 7.55 | 23.4 |
| Cason Wallace | -0.2416 | -0.0547 | -0.0485 | -0.1384 | 10.20 | 6.13 | 26.0 |

Every figure in the claim matches, including the talent channel ranking SGA first at -0.2369 against
-0.2016 and -0.2063, and the count that the availability channel is the largest single contributor
for 9 of the 12 slots, which I checked slot by slot across all twelve rows.
`Back-End/nba/features/player_index.py:87` is `m["pm36"] = 36.0 * m.cum_pm / (m.cum_min + K)`, raw
career plus-minus over minutes shrunk toward zero, and a grep of `Back-End/nba/features/*.py` for
`cum_pm`, `pm36` and `pm_weighted` finds no team or opponent adjustment anywhere, so the mechanism
named is the mechanism in the code. `D_avail` is identity blind: `avail_share` at
`Back-End/nba/features/state.py:118` is `sw_avail / exp_total`, a pure minutes ratio. The ordering
is also opponent independent, which the claim does not say but which makes it stronger: the three
channels are home minus away differences, so a home mark-out's logit delta does not depend on the
visitor. Measured against IND, BOS and DEN the ordering of the top three is identical.

Two parts of the claim do not survive.

One: "the panel shows the pm36 column that produces the inversion" is false.
`Front-End/src/components/PlayerImpactPanel.js:113-123` declares exactly five columns: Player,
Proj min, GS/36, Rating points, Out. `pm36` is in the payload and is never rendered; a grep of
`Front-End/src/` for `pm36` returns only `App.test.js:125` and `lib/samplePrediction.js`. The
inversion a user can actually see in that table is a different one: the Rating points column
(`contribution`, minute share times gs36) reads Jalen Williams 2.39, SGA 2.31, Holmgren 2.31, so
SGA sits below a teammate there because of minutes, not because of plus-minus.

Two: "that is the kind of answer a basketball reader rejects on sight, and it is now one click away"
overstates what the product displays. The headline is whole percentages
(`Front-End/src/components/ProbabilitySplitBar.js:83,122,142`, via `wholePercentPair`). Against IND,
base 0.9051, the three mark-outs return 0.8642 (SGA), 0.8613 (Jalen Williams) and 0.8600 (Holmgren),
which all render as 86%. The inversion is 0.42 of a percentage point and is invisible in the number
the reader looks at. It becomes visible as one whole point in a closer matchup: against BOS, base
0.7779, SGA out shows 70% and Holmgren out shows 69%. It is always visible in the secondary chip at
`ProbabilitySplitBar.js:214-217`, which prints the gap from the home baseline to one decimal: 31.1
against 30.7 and 30.8.

One numeric nit in the claim's favour: SGA's pm36 of 3.40 is below six teammates, not five (8.07,
7.55, 7.29, 6.13, 4.66, 4.21), so the claim understates its own case.

Why should fix rather than urgent. The ordering really is wrong and really is reproducible, and the
round 1 `D_pm` critique it rests on is sound. But the escalation to urgent was argued from user
visibility, and the user sees a sub point to one point difference inside three answers that are all
directionally correct and all large. The remedy is not a line of code: it is a team adjusted,
recency aware and defence aware player rating plus a refit, which is the same work this review
already lists under "New things to add". Filing it as fix now sets an expectation that a day of work
closes it. A reasonable intermediate that is a day of work, and that the claim does not propose:
stop shipping `pm36` in the payload while nothing renders it, and state in the panel that a mark-out
cost is dominated by projected minutes.

### Claim 2. The API reports a clipped model input in a field named `rest_days`

**Verdict: Partly confirmed. Not a regression. Corrected severity: nice to fix.**

Every factual element reproduces. `Back-End/nba/features/state_store.py:170-176` returns both
`rest_days` (the raw calendar gap) and `rest_c` (clipped to `[REST_CLIP_LO, REST_CLIP_HI]`, which is
`[0, 6]` at `Back-End/nba/config.py:81-82`); `:779` puts the raw gap into `display["rest_days"]`;
`Back-End/api/app.py:1104` populates the response field `rest_days` from `st.rest_c`. Through the
test client against the shipped bundle, with OKC's `last_game_date` of 2025-12-07:

| gameDate | true gap | `matchup.home.rest_days` | `schedule.assumed` | `schedule.source` |
|---|---|---|---|---|
| 2025-12-08 | 1 | 1.0 | false | measured |
| 2025-12-14 | 7 | 6.0 | false | measured |
| 2026-11-19 | 347 | 6.0 | false | measured |

and the group sentence at the 347 day gap is exactly "Neither team is on a back-to-back. Days of
rest: Oklahoma City Thunder 6, Indiana Pacers 6.", from
`Back-End/nba/explain/narrative.py:148`. So the claim's measurements are right.

What breaks is the framing, in two ways.

It is not a regression. `git show 4be4a16:Back-End/api/app.py` line 260 already read
`"rest_days": home.rest_c`. The field has been populated from the clipped value since before round
1; the only thing that changed is that `rest_c` is now derived from a real date instead of a
hardcoded 2.0, which is strictly less wrong. Round 1 this field printed 2.0 for a 1 day gap and 2.0
for a 347 day gap. Today it prints 1.0 and 6.0. Calling that a regression, and the third instance of
a defect family, inverts the direction of travel.

It is unreachable through the shipped product. `Front-End/src/hooks/usePrediction.js:89-93` sends
only `homeTeam`, `awayTeam` and `overrides`; a grep of `Front-End/src/` for `gameDate` returns
nothing. Without `gameDate` the state keeps its assumed block (`app.py:1163`), so every request the
UI makes returns `rest_days: null`, `rest_assumed: true`, `schedule.source` "assumed_neutral" and
the honest sentence "No game schedule is loaded, so rest and back-to-backs are assumed neutral and
equal for both teams." I confirmed that against the running app object. The clipped number reaches a
human only through a direct API caller that supplies `gameDate`, which is a documented optional
parameter (`docs/ARCHITECTURE_PLAN.md:345`) with no consumer in this repository.

Two further mitigations the claim omits: the same `_side_block` ships `last_game_date` beside
`rest_days`, so the true gap is derivable by any caller from the payload itself; and the clipping is
declared in the feature spec at `Back-End/nba/features/spec.py:53-54`, "Days rest, clipped to [0,6]
because the effect reverses past +2 (rust)".

The fix is still worth doing and the claim's version of it is the right one: report the raw gap
under `rest_days`, keep `rest_c` under a name that says it is a model input, and say so in the
sentence when the gap exceeds the clip. It is a labelling fix on a path the product does not use, so
it is nice to fix today and becomes should fix the moment the front end starts sending a date.

### Claim 3. The vintage provenance block is computed for every team and never read on the serving path

**Verdict: Confirmed as stated, including its own hedge. Not a regression. Corrected severity: nice
to fix now, should fix after the first refresh that crosses a season boundary.**

I could not break any part of this one. A grep of `Back-End/api/app.py` for `vintage`,
`carried_forward`, `basis_season` and `form_available` returns nothing, and the only non test
consumer is `Back-End/nba/replay/harness.py:360-361`, which reads only `rotation_source` and ignores
`basis_season`, `carried_forward` and `form_available` entirely. So the block is used more narrowly
than the claim says, not more widely.

The basketball mechanism is real and the arithmetic checks out. Case 2 at
`Back-End/nba/features/state_store.py:406-411` builds a team's whole state from its own previous
season, and `next_game_form` (`:276-300`) is computed on the basis season, so a carried forward team
serves a completed prior season `std_net` while a team three games into the new season serves NaN,
which `Back-End/nba/features/spec.py:57` imputes to the declared prior 0.0. The shipped coefficient
ratio is 0.15626980364176857 / 7.390177171273218 = 0.021146 log odds per point of net rating, so a
6 point prior season net rating against an imputed 0.0 is 0.1269 log odds, about 3.2 percentage
points at an even matchup. Both figures in the claim are right.

The claim's own hedge is also right, and I verified it rather than taking it: in the shipped
`team_state.json` all 30 teams carry `basis_season` 2025, `carried_forward` false and
`form_available` true, with `unavailable` empty. Nothing is live today.

It is not a regression. `git show 4be4a16:Back-End/nba/features/state_store.py` line 62 reads
`recent = spine[spine.season_start == latest_season]`, so before this work a team with no games in
the latest season was not served at all. The new behaviour replaces a missing team with a flagged
prior season team. That is an improvement with an undisclosed edge, not a decay. What is new is the
flag that nobody reads.

One addition that strengthens the claim and that it does not mention: for a carried forward team the
record at `state_store.py:487-488` is counted from the basis season rows, and
`ProbabilitySplitBar.js:128-131` renders it as "{record} this season". So on the first opening night
after a refresh the UI would print last season's won lost record under the words "this season",
alongside last season's form. If this is fixed, fix the record label in the same pass.

Severity. Latent and unreachable with the shipped snapshot, so not urgent and not should fix today.
The fix the claim proposes is small and sits exactly on the pattern already in the codebase at
`narrative.py:130-133`, so it is cheap insurance rather than a repair.

### Claim 4. `docs/REBUILD_NOTES.md` names a build that is not the current one and lists as open three things that were done

**Verdict: Confirmed on four of five sub claims, partly on the fifth. Corrected severity: should
fix.**

Verified line by line.

- `Back-End/artifacts/CURRENT` reads `20261118T162425Z_c08071d`. `docs/REBUILD_NOTES.md:7-8` says
  the final holdout table "is from build `20260908T202607Z_c08071d`, the bundle named by
  `Back-End/artifacts/CURRENT`, re-read on 2026-11-18", and `:203-204` repeats it with the same
  date. Both are wrong about which bundle is current. Confirmed.
- The table at `:210` reads 0.6176 / 0.6609 / 0.2145 / 0.7081 / 0.0148. The current
  `metrics.json["holdout"]` reads log loss 0.6173, accuracy 0.6609, Brier 0.2144, AUC 0.7086, ECE
  0.0120. Confirmed. Worth adding in the project's defence: `20260908T202607Z_c08071d` still exists
  under `Back-End/artifacts/` and its own `metrics.json` holdout block is exactly 0.6176 / 0.6609 /
  0.2145 / 0.7081 / 0.0148, so the row is a correct record of a real build that is mislabelled as
  current, not an invented number. `:9-10` also tells the reader that where this file and the bundle
  disagree, the bundle wins.
- `:260` says "31 tests pass". `pytest --collect-only` on `Back-End/tests/` collects 537 and the
  suite runs 532 passed, 5 skipped. Confirmed, with the mitigation that this line sits inside a
  phase dated section of a file whose header at `:3` calls itself a running log with the newest
  phase at the bottom. The lines at `:7-8` and `:203-204` do not get that defence, because they
  claim a 2026-11-18 re-read of CURRENT.
- `:269-271` lists sweeping the Elo hyperparameters and the player rating shrinkage as still open.
  `Back-End/nba/config.py:26-33` records the Elo sweep as SWEPT 2026-11-18 over 20 configurations
  and `:41-45` records the shrinkage sweep as SWEPT 2026-11-18. Confirmed, and this is the sharpest
  part of the claim: two files in the same repository answer "was the shrinkage prior ever measured?"
  with no and yes.
- `:274-275` says "No 80% probability interval yet. ... it must be built and validated before the UI
  draws one." This one is only partly stale.
  `Back-End/artifacts/20261118T162425Z_c08071d/probability_intervals.json` has `verdict.decision`
  "neither", `render_interval_in_ui` false, measured coverage 0.8571 against nominal 0.95 over 28
  pairs. So no interval ships, which means the first sentence is still literally true and the
  instruction in the second sentence was followed to the letter. What the file is missing is the
  record of the measurement and the refusal, not a correction. "All three were done" is right for
  two and imprecise for the third.
- `Back-End/tests/test_docs_truth.py` reads only `README.md` (`README = REPO / "README.md"`, and
  every assertion parses that one file), and `README.md:31` and `:34` carry 0.6173 and 0.0120
  correctly. A grep for `REBUILD_NOTES` across the tracked `.py` files finds no test that touches
  it. Confirmed: the guard exists and does not cover this file.

Should fix rather than nice to fix, because the two sweeps are the project's own measured negative
results and a reader who trusts this file will redo them. The extension the claim proposes to
`test_docs_truth.py`, asserting that any `.md` naming a build id names one that exists and, when it
claims to be CURRENT, that it is, is the cheapest durable version of the fix.

### Summary

| Claim | Reviewer severity | Verdict | Corrected |
|---|---|---|---|
| 1. Mark-out ordering puts the MVP third | Urgent | Partly | Should fix |
| 2. Clipped `rest_days` printed as fact | Regression | Partly, not a regression | Nice to fix |
| 3. `vintage` computed and never read | Regression | Confirmed, not a regression | Nice to fix |
| 4. `REBUILD_NOTES.md` stale and self contradicting | Regression | Confirmed, 4 of 5 | Should fix |

Nothing in the four claims is fabricated and every number I could check reproduced exactly, which is
unusual. What does not hold up is the word regression on claims 2 and 3: in both cases
`git show 4be4a16` shows the earlier code was worse, an always 2.0 rest value and 28 teams missing
from the picker on opening night, so both are incomplete fixes rather than decay. Claim 4 is a real
documentation regression in the sense that matters, because the file now contradicts `config.py`
about a measurement. Claim 1's defect is real but its user visibility, and therefore its urgency, is
smaller than the write up argues.
