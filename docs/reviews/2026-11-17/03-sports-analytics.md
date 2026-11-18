# Basketball Analytics Review: NBA Game Predictor (commit 4be4a16)

Reviewer: 03-sports-analytics. Date: 2026-11-17. Lens: is this a good basketball model?

## Grade: 6.5/10

The basketball skeleton is right, and righter than most hobby NBA models. Elo is a faithful
implementation of the 538 NBA formula (K=20, the same MOV multiplier, 0.75 carryover) run as a
single leak-free sequential pass with the 2020 bubble home term zeroed (`Back-End/nba/features/elo.py:71`,
`:81`, `:65`). Possessions use Oliver's formula with the opponent's rebound side, not the textbook
shortcut (`Back-End/nba/features/spine.py:88-94`). The rest term is computed on each team's own
calendar with a season-boundary reset and is clipped because the effect is non-monotone, and I
confirmed that shape in the data (`Back-End/nba/features/rest.py:24-27`). Most importantly, the player
layer rolls minutes over the TEAM's calendar rather than the player's own appearances
(`Back-End/nba/features/rotation.py:6-11`, `:70-71`), which is the one thing almost every amateur
availability feature gets wrong. Holdout log loss 0.6176 at accuracy 0.6609 is where an honest public
NBA model should land.

It is not a 7.5 for three measured reasons. First, two of the nine features are dead in the shipped
product: I loaded the live bundle and the served feature vector has `D_rest=0.0000` and `D_b2b=0.0000`
for every game date, including one eleven months after the state snapshot, and the probability was
byte-identical across all three dates I tried. Back-to-back is the second largest per-unit effect in
the model (-0.2202 log-odds, about 5 percentage points) and touches 17 to 19 percent of modern games,
and the UI prints "Days of rest: 2, 2. Neither team is on a back-to-back" as if it were evidence.
Second, the player rating's shrinkage prior is wrong by a third: `LEAGUE_GS36 = 8.0` is documented as
the league mean Game Score per 36 (`Back-End/nba/config.py:33`, `docs/ARCHITECTURE_PLAN.md:207`), but
the minute-weighted league mean I measured from the project's own interim table is 11.91 across all
seasons and 13.78 for 2020-2025. That turns shrinkage into a career-length tax, and I measured the
resulting bias: players with under 600 career minutes are under-rated by about +0.50 GS/36 while
25k-minute veterans are over-rated by 1.50, a 2.0 point spread on a feature whose coefficient is
0.158 log-odds per point. Third, three of the nine features carry no measurable basketball content
(`D_n_rot` at 0.0013 log-odds per rotation player, and removing `D_hhi` costs 0.00001 dev log loss),
yet the UI narrates a causal mechanism for them (`Back-End/nba/explain/narrative.py:59-63`). This
project refused to ship `is_playoff` precisely because it was inert (`Back-End/nba/features/spec.py:61-69`),
and the same standard is not applied to its own rotation-shape group.

It is not a 5.5 because nothing here is fake. The player metric is a published, defensible box-score
summary applied with real leakage discipline; the availability weight was tested against an oracle and
the honest version shipped; and the measurement protocol is better than most professional work I see.
The gaps are in parameterisation and in the serving boundary, not in the premise.

### What would raise this by 1 point
1. `D_rest` and `D_b2b` reach the model at serve time: a request with a `gameDate` one day after a
   team's `last_game_date` must produce `D_b2b != 0`, and two requests with different `gameDate`
   values must not return identical probabilities.
2. `LEAGUE_GS36` set from a measured, era-aware league mean (11.9 all-time, 13.8 for 2020-2025)
   rather than 8.0, with the no-history fill value at `Back-End/nba/features/rotation.py:62` split
   into a separate replacement-level constant (I measure fringe players at 9.1 GS/36).
3. The bias table in "Player rating is biased by career length" re-run after the fix and showing
   under 0.25 GS/36 of bias in every career-minutes bucket.
4. `D_n_rot` and `D_hhi` either dropped or their narrative sentence rewritten so it no longer asserts
   a basketball mechanism for a coefficient indistinguishable from zero.
5. Elo season carryover applied in the serving state, so a rating served after a season boundary is
   regressed 25 percent toward 1505 exactly as the training pass does.

### What would raise this by 3 points
1. A player rating that is not 92 percent offence: either a defensive component (team defensive rating
   split by the player's minutes share is computable here) or an explicit statement in the UI that the
   player number is an offensive production estimate.
2. Plus-minus made team-relative (subtract the team's own point differential per 36 over the same
   games) so `D_pm` stops being an 84 percent restatement of Elo.
3. A recency-and-age-aware player rating. My measured check: a 20-game rolling GS/36 beats the
   career-shrunk rating on correlation, MAE, RMSE and bias, and a 50/50 blend beats both.
4. `ELO_HFA` tracking the era instead of a static 65 (which implies a 59.2 percent home win rate
   against a measured 55.3 percent for 2021-2024, roughly 37 Elo points).
5. Home/away split form shipped: the one missing signal I tested that carried real weight
   (standardised coefficient +0.1225, comparable to `D_std_net`'s +0.167).
6. A playoff mode, or at minimum a line in `limitations` saying every served number is a
   regular-season number (measured class-4 home win rate 0.6386 against class-2 0.5999).
7. A probability interval, so a user can see that a 0.63 built from a 2-game-old season state is not
   the same object as a 0.63 built from 60 games.

## What I looked at

Opened and read: `Back-End/nba/features/elo.py`, `spine.py`, `gameframe.py`, `rest.py`,
`team_form.py`, `player_index.py`, `rotation.py`, `spec.py`, `assemble.py`, `state.py`,
`state_store.py`; `Back-End/nba/config.py`; `Back-End/nba/explain/contributions.py` and
`narrative.py`; `Back-End/api/app.py`; `Back-End/scripts/refresh_state.py`;
`Back-End/nba/train/train.py` (protocol header only);
`Back-End/artifacts/20260908T202607Z_c08071d/metadata.json`; `Front-End/src/hooks/usePrediction.js`,
`components/PlayerImpactPanel.js`, `components/KeyFactorsPanel.js`, `components/ModelHonestyPanel.js`;
`docs/ARCHITECTURE_PLAN.md` and `docs/REBUILD_NOTES.md` (searched, not read end to end).

Ran read-only: the test suite (31 passed), and measurement scripts in my scratchpad against
`Back-End/data/interim/*.pkl`, `Back-End/data/raw/PlayerStatistics.csv` (column allowlist, aggregate
only) and the shipped artifact bundle. I loaded the bundle in-process to inspect served feature
vectors; I started no server, ran no training, and wrote nothing outside this report.

Protocol discipline: every model fit I ran for diagnostics used development seasons only (2000-2012).
I did not fit anything on validation (2013-2020) or holdout (2021-2024) seasons. The only holdout-era
numbers I quote are descriptive home-win rates, which are properties of the sport, not model
selections. All my fits are in-sample shape diagnostics, and log-loss deltas of 0.0003 on 14.7k games
are not significant individually. Treat them as a ranked experiment list, not as results.

Deliberately not covered: API design, code structure, security, front-end accessibility, test
quality, the training harness internals, calibration machinery, and the bundle/build system. Other
reviewers have those lenses.

## Strengths

### Elo is the right backbone and is implemented correctly
- Where: `Back-End/nba/features/elo.py:56-85`, `Back-End/nba/config.py:23-29`
- What and why: K=20, HFA in Elo points, 0.75 between-season carryover and the MOV multiplier
  `((|mov|+3)^0.8)/(7.5 + 0.006*winner_diff)` are the 538 NBA Elo constants, a configuration validated
  on more NBA games than this project has. The pass is sequential with the pre-game rating stored
  before the update (`:76` before `:84`), the carryover is applied lazily at a team's first game of a
  new season rather than on a calendar date (`:63-66`), which is correct for teams whose openers
  differ, and playoff and play-in games do update the ratings even though they are excluded from the
  model fit. Measured on its own this reaches 0.6483 holdout log loss, which is most of the achievable
  signal.
- Fix: none. Keep it.

### The 2020 bubble home term is actually zeroed, not just discussed
- Where: `Back-End/nba/features/elo.py:69-71`, `Back-End/nba/config.py:28-29`
- What and why: 172 games in the 2019-20 season get `elo_hfa_used = 0` (I counted them in
  `data/interim/elo.pkl`). Most Elo implementations silently credit home court to the bubble.
- Fix: none.

### Rest is clipped for the right reason, and the data agrees
- Where: `Back-End/nba/features/rest.py:3-6`, `:27`
- What and why: the docstring claims the rest effect reverses past +2 days. Measured on dev seasons
  (2000-2012, regular season), home win rate by rest differential is 0.606 at 0, 0.638 at +1, 0.637 at
  +2, 0.625 at +3, 0.612 at +4. The claim is right and the clip is load-bearing, not cosmetic.
- Fix: none, but see "Rest is linear where the data is a step" below for the next refinement.

### The availability weight rolls on the team calendar
- Where: `Back-End/nba/features/rotation.py:6-11`, `:62`, `:70-71`
- What and why: absences are zeros on the team's game grid, not gaps skipped in a player's own
  sequence, and the player's rating is his post-game rating carried forward from his last appearance.
  This is the difference between a real availability signal and a fictional one, and it is the single
  most common error in amateur injury features. The oracle comparison in the docstring (0.6103
  deployable against 0.6095 with post-tipoff knowledge) is exactly the right experiment to run.
- Fix: none.

### Plus-minus is shrunk toward zero, which is the correct population mean
- Where: `Back-End/nba/features/player_index.py:87`
- What and why: raw plus-minus sums to zero across the league, so zero is the right shrinkage target.
  Contrast with the Game Score prior, which is not (see Should fix). Also correct: plus-minus accrues
  only on games actually played (`:73-74`), so a DNP does not credit a player with the team's result.
- Fix: none (but see the team-adjustment improvement below).

### The model refuses to ship features it measured as inert
- Where: `Back-End/nba/features/spec.py:61-75`,
  `Back-End/artifacts/20260908T202607Z_c08071d/metadata.json` notes
- What and why: `is_playoff` is withheld because regular-season-only training makes it constant, and
  rotation continuity was dropped on a paired delta of -0.00013 with SE 0.00013. The stated reason
  ("shipping it would put a permanently empty bar in the explanation UI") is the right instinct about
  what an explanation panel owes a reader.
- Fix: none, except to apply the same standard to `D_n_rot` and `D_hhi`.

## Urgent (fix now)

### Rest and back-to-back never reach the model in production
- Where: `Back-End/nba/features/state_store.py:88-91`, `Back-End/api/app.py:196-198`,
  `Front-End/src/hooks/usePrediction.js:46-50`
- What and why: the serving state hard-codes `rest_c = 2.0` and `b2b = 0` for every team with the
  comment "The API overrides this if given one". The API never overrides it: `state_from_dict` is
  called with `as_of=gd` only, leaving `rest_c=None` and `b2b=None`, which fall back to the stored
  placeholders. The front end never sends `gameDate` at all. I loaded the shipped bundle and built the
  served vector for BOS vs LAL at three game dates (2025-12-08, 2025-12-20, 2026-11-18): `D_rest` and
  `D_b2b` were exactly 0.0000 in all three and the calibrated probability was identically 0.6268. The
  "Rest and schedule" bar is therefore a fixed -0.0361 log-odds on every request in the product's life,
  and `Back-End/nba/explain/narrative.py:38-50` tells the user "Neither team is on a back-to-back. Days
  of rest: BOS 2, LAL 2", which is a placeholder presented as a measured fact.
  `Back-End/api/app.py:260-265` reports the same placeholders as `rest_days` and `is_back_to_back` in
  the matchup block. Cost: the b2b coefficient is -0.2202 log-odds per unit, the second largest
  per-unit effect in the model after Elo and about 5 percentage points of win probability; 17 to 19
  percent of recent regular-season games have at least one team on a back-to-back. The model knows the
  most famous schedule effect in the sport and the product throws it away, while showing the user a
  sentence that says it was considered. This is structurally the same family of defect as the bug the
  rebuild was built to kill: an accepted input (`gameDate`, `Back-End/api/app.py:193`) that provably
  cannot change the output.
- Fix: in `Back-End/api/app.py`, compute the schedule terms from the request and pass them through.
  Each team dict already carries `last_game_date` (`Back-End/nba/features/state_store.py:92`), so:
  `rest_days = (gameDate - last_game_date).days`, `rest_c = clip(rest_days, 0, 6)`,
  `b2b = int(rest_days <= 1)`, then `state_from_dict(..., rest_c=rest_c, b2b=b2b)` using the parameters
  that already exist at `Back-End/nba/features/state_store.py:108`. Make `gameDate` required, or
  default it to today and say so in the response. Add `gameDate` to the request body in
  `Front-End/src/hooks/usePrediction.js:46-50` with a date picker defaulting to today. Add a test that
  two requests differing only in `gameDate` across a one-day gap produce different `D_b2b`.

### Elo season carryover is never applied to the served ratings
- Where: `Back-End/nba/features/elo.py:96-105`, `Back-End/nba/features/state_store.py:87`
- What and why: `elo_state.json` stores the post-last-game ratings plus a `last_season` map. The 25
  percent regression toward 1505 is applied lazily inside `compute_elo` when it meets a game in a new
  season (`:63-66`), so the stored ratings are un-regressed end-of-period values. The serving state
  reads them straight through with `ratings.get(int(tid), config.ELO_INIT)` and ignores `last_season`
  entirely. Consequence: every prediction served after a season boundary uses an Elo spread 1/0.75 =
  1.33 times too wide. Today is 2026-11-17 and the snapshot ends 2025-12-07, so the 2026-27 season
  boundary has passed and this is live: the BOS vs LAL `D_elo` of 40.85 in the served vector should be
  30.6, and for a 200-point gap between a contender and a tanking team the error is 50 Elo points,
  about 0.14 log-odds or 3.5 percentage points. The staleness of the snapshot is a known gap; the
  missing carryover is a separate structural one that will still be there after the first live refresh,
  and it will be silently wrong on every opening night.
- Fix: in `build_serving_state`, apply the same transform the training pass uses, keyed on the season
  being predicted: `elo = 1505 + 0.75 * (elo - 1505)` once per season boundary crossed between
  `elo_state["last_season"][team]` and the season of the game being served. Cleanest implementation is
  to expose a single `carry_forward(rating, from_season, to_season)` helper in
  `Back-End/nba/features/elo.py` and call it from both `compute_elo` and `build_serving_state`, so the
  two paths cannot diverge. Add a test that a state built at the end of season N and served for season
  N+1 returns a rating 25 percent closer to 1505.

## Should fix

### Player rating is biased by career length, because the shrinkage prior is wrong by a third
- Where: `Back-End/nba/config.py:32-33`, `Back-End/nba/features/player_index.py:86`,
  `Back-End/nba/features/rotation.py:62`
- What and why: `LEAGUE_GS36 = 8.0` is documented as "league-average Game Score per 36"
  (`config.py:33`, `docs/ARCHITECTURE_PLAN.md:207` and `:455`). Measured from
  `data/interim/player_games.pkl`: the minute-weighted league mean GS per 36 on games actually played
  is 11.91 across all seasons, 10.91 for 1996-2000, 11.46 for 2010-2014 and 13.78 for 2020-2025. Even
  the unweighted mean over all played player-games is 10.51. 8.0 is therefore 2.5 to 5.8 points below
  any reasonable estimate of the quantity it claims to be. Because shrinkage pulls each player
  `K/(min+K)` of the way toward that prior with K=400 minutes, a wrong prior becomes a systematic
  function of career length, not a constant offset. Measured on dev seasons (2000-2012, player-games
  of 10+ minutes), mean realised GS/36 minus mean rating by career-minutes bucket:

  | career minutes | n | mean rating | mean realised | bias (realised - rating) |
  |---|---|---|---|---|
  | 0-200 | 6,829 | 8.06 | 8.58 | +0.52 |
  | 200-600 | 11,894 | 8.33 | 8.82 | +0.50 |
  | 600-1.5k | 21,881 | 8.81 | 9.34 | +0.53 |
  | 1.5k-4k | 47,166 | 9.55 | 9.87 | +0.31 |
  | 4k-10k | 85,218 | 10.31 | 10.36 | +0.05 |
  | 10k-25k | 91,835 | 11.80 | 11.32 | -0.49 |
  | 25k+ | 19,147 | 13.98 | 12.48 | -1.50 |

  Young and low-minute players are under-rated by about half a point (the low prior); 25k-minute
  veterans are over-rated by 1.5 points (a career average with no aging decay keeps crediting a
  35-year-old with his prime). The spread between the extreme buckets is 2.0 GS/36. `D_talent` carries
  0.1583 log-odds per point, so a 1-point error in the differential is 3.9 percentage points of win
  probability; a veteran-heavy rotation against a youth-heavy one can accumulate 1 to 2 points of
  differential bias, 4 to 8 points of probability. The same constant also serves as the fill for a
  player with no prior appearance at all (`rotation.py:62`), so a two-way rookie is rated exactly at
  the notional league average, which is a different error in the opposite direction. REBUILD_NOTES
  records that these constants were never swept; it does not record that the value disagrees with the
  quantity it is named after.
- Fix: split the one constant into two with distinct jobs. (1) Shrinkage target: the minute-weighted
  league mean GS/36 for the season being rated, computed once per season from the spine and stored in
  the interim table rather than hard-coded; roughly 11.9 pooled, 13.8 for 2020-2025. (2) No-history
  fill at `rotation.py:62`: a replacement-level constant, which I measure at 9.1 GS/36 minute-weighted
  for players with 100 to 600 career minutes in 2015+. Then re-run the bias table above as an
  acceptance test and require every bucket under 0.25. Sweep K only after the prior is right; a wrong
  prior makes any K look bad.

### Game Score is 79 percent scoring and 8 percent defence, and the product does not say so
- Where: `Back-End/nba/features/player_index.py:25-37`, `Back-End/api/app.py:148-149`,
  `Front-End/src/components/PlayerImpactPanel.js:76-82`
- What and why: I decomposed the Game Score formula over every player-game from 2018 onward
  (225,392 rows, 4.98M player-minutes, read from `data/raw/PlayerStatistics.csv` with a column
  allowlist). Share of the total absolute magnitude of the eleven terms: points 43.1 percent, FGA
  23.8, assists 6.7, FGM 6.3, turnovers 5.2, defensive rebounds 3.9, fouls 3.1, steals 3.0, offensive
  rebounds 2.8, blocks 1.3, missed free throws 0.8. The three terms that touch defence at all (DRB,
  STL, BLK) total 8.2 percent; scoring-coded terms total 79.2 percent. A rim protector who deters
  shots without blocking them, or a point-of-attack defender who forces a reset, is literally
  invisible to this rating. On volume: a two-point attempt contributes `2f + 0.4f - 0.7 = 2.4f - 0.7`
  Game Score, which is positive for any shooter above 29.2 percent from the field; from three it is
  positive above 20.6 percent. The efficiency a shot actually has to clear to beat an average NBA
  possession is roughly 56 percent on twos and 38 percent on threes. So the metric rewards shot volume
  down to roughly half the real break-even, which means high-usage inefficient scorers are
  systematically over-rated relative to efficient low-usage players and to every defensive specialist.
  The UI calls the number "career production per 36 minutes" and the API calls its unit
  "minutes-weighted Game Score per 36", neither of which tells a reader it is an offence-only,
  volume-friendly measure. (Caveat on my own number: I used raw `numMinutes` for the minute totals in
  this decomposition rather than the MM.SS decoder, which overstates the per-36 figures by well under
  one percent and does not affect the shares; the 13.78 league mean quoted above comes from the
  properly decoded interim table.)
- Fix: two steps, independent. (1) Disclosure now: change the unit string at
  `Back-End/api/app.py:149` and the panel copy at `Front-End/src/components/PlayerImpactPanel.js:78-80`
  to say "offensive box-score production per 36 minutes (defence is barely represented)", and add it to
  the `limitations` list at `Back-End/api/app.py:296-305`. (2) Add a defensive channel: the data
  supports a crude but real one, a player's minute-share-weighted exposure to his team's defensive
  rating (`drtg` already exists per team-game at `Back-End/nba/features/spine.py:99`), shrunk the same
  way, giving a "defence-on-floor" rating per player. It is confounded by teammates, which should be
  said, but it is not zero, and 8.2 percent is effectively zero.

### D_pm is 84 percent a restatement of Elo and is shown to the user as player quality
- Where: `Back-End/nba/features/player_index.py:87`, `Back-End/nba/features/spec.py:45-46`,
  `Back-End/nba/explain/contributions.py:25-31`
- What and why: measured on dev-season team-games (n=32,146), the correlation between a team's
  minutes-weighted career plus-minus per 36 (`rotation.pm_weighted`) and that team's pre-game Elo is
  0.8405. Correlation with the Game Score talent number is only 0.6286, and with season-to-date net
  rating 0.7448. That is the expected result for raw plus-minus: a player's career plus-minus is
  dominated by the quality of the teams he happened to play on, so a bench player with ten years on
  good teams out-rates a starter on bad ones. `D_pm` has the third largest standardised coefficient in
  the shipped model (0.1183) and the explanation groups it under "Minutes-weighted player quality"
  (`contributions.py:26`), so a large part of the "player quality" bar the user reads is team strength
  they already saw in the Elo bar. The prediction is not much harmed, L2 handles the collinearity, but
  the basketball story told to the user is wrong.
- Fix: make plus-minus team-relative before aggregating. For each player-game, subtract the team's own
  point differential per 36 team-minutes over the same games: `pm_rel = pm36_player - pm36_team`, where
  the team quantity comes from `point_diff` and `numMinutes` already in the spine
  (`Back-End/nba/features/spine.py:76`, `:40`). Shrink `pm_rel` toward zero with the existing K. That
  turns `D_pm` from "played on good teams" into "outperformed his own teammates", which is a
  within-team measure and roughly orthogonal to Elo. Re-measure the correlation with Elo as the
  acceptance test (target under 0.4) and re-price the feature on validation seasons.

### The rotation-shape group is measurably inert but the UI narrates a mechanism for it
- Where: `Back-End/nba/features/spec.py:49-52`, `Back-End/nba/explain/narrative.py:59-63`,
  `Back-End/nba/explain/contributions.py:30`
- What and why: in the shipped bundle `D_n_rot` has a standardised coefficient of 0.0019, which is
  0.0013 log-odds per rotation player: a two-player depth advantage moves the prediction by 0.0027
  log-odds, under 0.07 percentage points. On dev seasons, dropping `D_hhi` entirely changes in-sample
  log loss from 0.59307 to 0.59308. I also tested `top5_share`, which is computed at
  `Back-End/nba/features/rotation.py:92` but not shipped: standardised coefficient -0.0038 and no
  change in log loss to five decimals. So the whole rotation-shape group is noise, and worse, `D_hhi`
  carries a negative sign (-2.79 log-odds per unit of Herfindahl), which says a star-concentrated
  rotation is a liability. That is backwards as basketball: value is convex in player quality and
  contenders concentrate minutes in their best players. The likely cause is confounding, since
  short-handed teams concentrate minutes, and `D_avail` does not fully absorb it. Meanwhile
  `narrative.py:59-63` tells the reader "A more concentrated rotation is thinner if foul trouble or an
  early exit hits", presenting a post-hoc mechanism for a coefficient that is statistically
  indistinguishable from zero and signed against basketball intuition. This project withheld
  `is_playoff` for exactly this reason (`spec.py:61-69`).
- Fix: drop `D_n_rot` and `D_hhi` from `CORE_FEATURES` and drop the `rotation_shape` group from
  `GROUP_LABELS`, or keep them and replace the sentence with a factual one that asserts no mechanism
  ("Projected rotation size: HOME 9, AWAY 8. The model gives this almost no weight."). If the intent
  is to capture top-heaviness, the right functional form is not another share feature but a convex
  aggregator: replace the minutes-weighted MEAN of gs36 with a minutes-weighted SUM above replacement,
  `sum_i w_i * max(gs36_i - replacement, 0) / 240`, which is naturally convex in star quality, is
  monotone (adding any player cannot lower it), and would also fix the inversion described in the next
  finding. I did not test that aggregator; the two linear concentration features I did test are inert.

### Marking a below-average player out raises his team's talent number
- Where: `Back-End/nba/features/state.py:25-27`, `:49`,
  `Front-End/src/components/PlayerImpactPanel.js:54`
- What and why: `talent` is a weighted MEAN over the players with non-zero weight, and a forced-out
  player's weight becomes 0, so the mean is renormalised over the rest. If the player removed is below
  his team's weighted average, the team's talent number goes UP. Worked with the shipped coefficients:
  take a team at talent 9.0 and mark out a 24-minute player rated 5.0 at a 10 percent minute share.
  `D_talent` rises by 0.444 (+0.070 log-odds), `D_avail` falls by 0.10 (-0.124), `D_hhi` rises
  (-0.046), `D_n_rot` falls (-0.001); net -0.101 log-odds. So the prediction does move the right way,
  rescued by availability and concentration, not by the talent channel. But the talent channel itself
  is inverted, it is the channel the UI exposes ("Share of rating", and the panel copy says these
  numbers "add up exactly to the team rating"), and the compensating term `D_avail` is identity-blind:
  marking out a star and marking out a scrub with the same minute share produce the same availability
  penalty. A user who ticks a bench player and watches the team rating rise will reasonably conclude
  the model is broken.
- Fix: the sum-above-replacement aggregator in the previous finding fixes this structurally, since
  every player's contribution is then non-negative and removing anyone can only lower the team number.
  Shorter-term fix: when a player is forced out, reassign his `exp_min` to a replacement slot at the
  replacement-level rating rather than renormalising over the survivors, so the minutes are played by
  someone rather than vanishing. Either way, label the panel column "share of the team's average
  rating" and add a line saying ticking a below-average player can raise that average.

## Nice to fix

### A static home-court advantage of 65 Elo points is a 1990s number
- Where: `Back-End/nba/config.py:25`, `Back-End/nba/features/elo.py:71-75`
- What and why: HFA=65 implies a home win rate of 0.5925 for evenly matched teams. Measured
  regular-season home win rate from the spine: 0.598 to 0.628 for 1996-2012, 0.575 to 0.593 for
  2013-2018, then 0.5515 (2019), 0.5435 (2020), 0.5439 (2021), 0.5805 (2022), 0.5431 (2023), 0.5446
  (2024), 0.5565 (2025). The 2021-2024 figure of 0.553 corresponds to about 37 Elo points, not 65. The
  fitted model is insulated from the level error because home court lives in the intercept
  (`spec.py:41-42`) and Platt recalibrates on the prior season, so this is not a headline-probability
  bug. It does bias the ratings themselves, because every modern update computes an expectation about
  4 percentage points too favourable to the home side, and the user is shown those ratings directly
  ("carries a 41-point Elo edge", `Back-End/nba/explain/narrative.py:28-29`) and ranked by them
  (`Back-End/api/app.py:138-140`). `docs/ARCHITECTURE_PLAN.md:454` already documents the drift from
  0.60 to 0.55 as a training-window concern; the same drift sits unhandled inside the Elo prior.
- Fix: make `ELO_HFA` a function of season rather than a constant: an exponentially weighted league
  home win rate over the trailing two seasons, converted with `400 * log10(p/(1-p))`, computed once in
  the Elo pass and stored per game (the frame already carries `elo_hfa_used`, `elo.py:94`). Re-measure
  the raw-Elo baseline log loss on validation seasons; it should improve from 0.6483 for free.

### Rest is linear where the data is a step
- Where: `Back-End/nba/features/spec.py:53-54`, `Back-End/nba/features/rest.py:27`
- What and why: the fitted `D_rest` coefficient is 0.0720 log-odds per day, so a +3-day rest
  differential is credited 0.216 log-odds, about 5.3 percentage points. Measured on dev seasons the
  realised home win rate at +3 is 0.6248 against 0.6061 at 0, about 1.9 points. Almost the entire
  effect is the first day (0.606 to 0.638 from 0 to +1) and then it is flat to declining. A linear term
  with a clip at 6 spreads one day's worth of signal across six and over-credits the rare large
  advantages, which is exactly when the product is most likely to be showing a confident number.
- Fix: replace `D_rest` with either `min(rest, 2)` clipped differentials, or two indicators
  (`rest_adv_1`, `rest_adv_2plus`). Both keep the anti-symmetry the spec requires. Price on validation
  seasons; I expect a small gain and a better-shaped explanation.

### arenaId is 100 percent null in the newest season, so the only neutral-site control is silently dead
- Where: `Back-End/nba/features/spine.py:73`, `Back-End/nba/features/elo.py:70-71`,
  `Back-End/nba/features/spine.py:110-134`
- What and why: `arenaId` is non-null for every season from 1985 through 2024 and null for 100 percent
  of the 2025 rows (the snapshot's latest season). The bubble guard at `elo.py:71` tests
  `arena == arena` for NaN and falls through to full HFA, so the degradation is invisible: the one
  neutral-site mechanism in the model now depends on a field the current feed no longer supplies, and
  nothing fails. `validate_spine` checks four-factor null rates but not this column. Separately, the
  NBA Cup final (`CLASS_CUP_FINAL`, `Back-End/nba/config.py:10`) is played at a neutral site in Las
  Vegas and is in `COMPETITIVE_CLASSES`, so it receives the full 65-point home term, as do the league's
  international games. Scale is small and I will not overstate it: since 2000 I count 727 nominal-home
  games played away from the home team's modal arena, 175 of which are the 2019-20 bubble, leaving
  roughly 130 regular-season games (home win rate 0.5625 against 0.5887 for normal games) and 2 cup
  finals. This is a data-health finding more than a predictive one.
- Fix: add `arenaId` to the null-rate assertions in `validate_spine` so a feed change fails the build
  rather than degrading a feature. Then, when the field is restored, derive a `neutral_site` flag as
  "arenaId is not this team's modal arena for the season" plus an explicit list for the cup final, and
  zero the home term for those games the way the bubble already is.

### Season-to-date net rating is schedule-contaminated and is shown to the user unadjusted
- Where: `Back-End/nba/features/team_form.py:23`, `:31-33`, `Back-End/nba/explain/narrative.py:65-70`
- What and why: `std_net_rtg` is a raw season-to-date net rating with no opponent adjustment. Measured
  on dev seasons, the correlation between a team's season-to-date net rating and the mean pre-game Elo
  of the opponents it has faced is -0.2575, so teams that look best have been playing the weakest
  schedules. Predictively this costs almost nothing, because Elo already carries opponent adjustment: I
  added a strength-of-schedule differential to the dev-season fit and it moved in-sample log loss by
  0.00003. The cost is explanatory: the panel tells the reader "Season to date, X has outscored
  opponents by 6.1 per 100 possessions", which in November is substantially a statement about who X has
  played.
- Fix: keep the model feature, but adjust the displayed number. Subtract the mean opponent
  season-to-date net rating faced, or report a schedule-adjusted figure alongside the raw one, and say
  in the sentence how many games it covers. `games_played` is already carried
  (`Back-End/nba/features/team_form.py:35`) and is not used in the sentence.

## Improvements to existing systems

### Blend career rating with recent form
- Where: `Back-End/nba/features/player_index.py:86`, `:97-98`
- What and why: the player rating is a career expanding average, so it cannot represent improvement or
  decline. Measured on dev seasons (254,992 player-games, players with 1,000+ career minutes, 10+
  minutes played), predicting a player's actual GS/36 in the game:

  | predictor | correlation | MAE | RMSE | bias |
  |---|---|---|---|---|
  | career shrunk `gs36` (shipped) | 0.3213 | 5.792 | 7.363 | -0.192 |
  | 20-game rolling GS/36 | 0.3417 | 5.766 | 7.346 | -0.037 |
  | 50/50 blend | 0.3544 | 5.710 | 7.269 | -0.114 |

  The shipped predictor is the worst of the three on every metric including bias. The single-game
  target is extremely noisy, so these differences look small, but the model consumes a minutes-weighted
  aggregate over 9 or 10 players where idiosyncratic noise largely cancels and the systematic component
  does not, so the team-level effect should be larger than the per-player numbers suggest.
- Fix: add a second rating column `gs36_recent` as a minutes-weighted exponential mean with a half-life
  of roughly 1,500 to 2,000 player-minutes, computed under the same shift discipline, and either (a)
  replace `gs36` with a 50/50 blend, or (b) ship `D_talent_recent` as a separate feature so the fit
  chooses the weighting. Price it on validation seasons with the existing walk-forward harness. This is
  also the cheapest partial fix for the veteran over-rating in the bias table above.

### Add home/away split form, the one missing signal I could support
- Where: `Back-End/nba/features/team_form.py:23`, `Back-End/nba/features/spec.py:57-58`
- What and why: `std_net_rtg` pools home and road games. Teams differ a lot in venue split, and the
  relevant comparison for a given game is the home team's home performance against the away team's road
  performance. I built strictly-prior home-only and road-only season-to-date net ratings with the same
  shift discipline and added `D_net_venue = h_std_net_home - a_std_net_away` to a dev-season fit: the
  standardised coefficient is +0.1225, comparable to `D_std_net`'s own +0.167, and in-sample log loss
  moved from 0.59330 to 0.59295. That is the largest of the five candidate signals I tested and it
  costs one extra pair of columns in a module that already computes everything needed.
- Fix: add `net_h`/`net_a` masked columns and two more expanding transforms in
  `Back-End/nba/features/team_form.py:31-33`, expose `std_net_home` and `std_net_away` on `TeamState`,
  and ship `D_net_venue` as a tenth feature if it clears on validation seasons. Note that this term is
  venue-specific and therefore not anti-symmetric under a team swap; see the next item.

### Let the feature spec distinguish anti-symmetric team features from symmetric game context
- Where: `Back-End/nba/features/spec.py:1-11`
- What and why: the spec requires every feature to be a home-minus-away differential so that swapping
  the teams negates every input. That constraint is the right default and it is what killed the old
  defect, but it also forbids any term that is a property of the game rather than of either team: total
  pace, "both teams tired", a neutral-site flag, a playoff flag, a venue-split form term. Home court
  itself is already exempt because it lives in the intercept, which proves the partition is possible.
  Note I tested whether the b2b penalty is venue-asymmetric, which would need this: unconditionally it
  looks strongly asymmetric (dev seasons, home win rate 0.6048 when neither team is on a back-to-back,
  0.5814 when only the home team is, 0.6658 when only the away team is), but conditional on Elo, rest
  and the rest of the feature set the symmetric parameterisation loses nothing (adding the sum term
  `h_b2b + a_b2b` gives it a coefficient of +0.0005 and leaves dev log loss unchanged to five
  decimals). So the constraint costs nothing on back-to-backs specifically. It is the general
  restriction that is worth lifting.
- Fix: add a `symmetry` field to `Feature` with values `ANTI` and `CONTEXT`, assert anti-symmetry in
  `test_assemble.py` only over the `ANTI` subset, and state in the spec docstring that context features
  are part of the same term as the intercept. Then the playoff flag, a neutral-site flag and a pace
  term all become expressible without weakening the test that matters.

### Make the explanation honest about collinearity
- Where: `Back-End/nba/explain/contributions.py:44-69`, `Back-End/nba/explain/narrative.py:18-71`
- What and why: measured on dev-season team-games, `corr(std_net_rtg, elo) = 0.889` and
  `corr(pm_weighted, elo) = 0.841`. The attribution is exact in the arithmetic sense, the contributions
  do sum to the logit, but when three of the six displayed groups are 84 to 89 percent correlated, the
  split of credit between them is an artefact of L2 shrinkage rather than a statement about basketball.
  The panel presents them as six independent reasons, each with its own causal sentence. A related
  display inconsistency: the fitted Elo slope is 0.002873 log-odds per Elo point, exactly half of Elo's
  own scale of `ln(10)/400 = 0.005756`, so the "41-point Elo edge" sentence means half what a reader
  who knows Elo will assume it means.
- Fix: either merge the collinear groups into one "team strength and form" bar, or report each group's
  contribution after orthogonalising against `D_elo`, which answers the question the reader actually
  has ("what does this add beyond team strength?"). Add one line to the panel saying the factors
  overlap and that the split between correlated factors is not unique.

## New things to add

### A playoff mode, or an explicit statement that every number is a regular-season number
- Where: `Back-End/api/app.py:198`, `Back-End/nba/features/spec.py:61-69`,
  `Back-End/api/app.py:296-305`
- What and why: `game_class` is hard-coded to "2" on every request, training excludes playoffs, and
  `is_playoff` is deliberately unshipped. Measured across the data, the home win rate is 0.5999 in
  regular-season games and 0.6386 in playoff games (3,143 playoff games since 1985; play-in is 0.6774
  on 31 games, too few to use). So a playoff prediction served from this model carries roughly 4
  percentage points too little home advantage before anything else. Playoff rotations also tighten,
  which a 5-game regular-season minutes window will understate for stars and overstate for bench
  players, and series state (who won game 3, adjustments) is not representable at all. The product
  never claims playoff support, which is fair: I grepped README.md, START_HERE.md and the entire
  front end and the word playoff does not appear. But it also never tells the user it is
  regular-season only: the `limitations` list covers injuries, lineups, trades and snapshot date, not
  this.
- Fix: minimum viable is one more string in the `limitations` array: "Trained on regular-season games
  only. Playoff home advantage is measurably larger (0.64 against 0.60) and playoff rotations tighten,
  so playoff and play-in matchups are outside what this model was fitted on." The fuller version is to
  accept `gameClass` in the request, train a variant that includes playoff games with a context flag
  (which needs the symmetry partition above), and report which variant served the prediction.

### Minutes priors so the player layer works in October
- Where: `Back-End/nba/features/rotation.py:70-71`, `Back-End/nba/features/state_store.py:21-24`
- What and why: `exp_min` is a 5-game rolling mean that is empty at a team's first game of a season and
  thin for the next few, and the serving roster is built from the last 5 games of the latest season in
  the snapshot, so on an opening night the app serves last season's final roster with whatever minute
  pattern it ended on. Measured, the feature really is compressed early: mean absolute `D_talent` is
  0.80 in games where both teams have played 0 to 4 games against roughly 0.99 thereafter. I will not
  overclaim the cost: the in-sample dev log loss by bucket is 0.6124 (0-4 games), 0.5988 (5-9), 0.5884
  (10-19), 0.6096 (20-39), 0.5851 (40+), which is noisy rather than a clean early-season penalty, and
  the model's edge over raw Elo is actually largest in the first ten games. 13 percent of
  regular-season games fall in a team's first ten.
- Fix: seed `exp_min` at the start of a season from each returning player's final minutes distribution
  in the prior season, shrunk toward zero by how many of that player's team's minutes returned, and
  blend it out over the first 10 team games. Low priority given the measurement above, but it is the
  honest way to serve an opening-week prediction.

### Signals I tested and would NOT add, so the next round does not re-litigate them
- Where: diagnostics against `Back-End/data/interim/*.pkl`, dev seasons 2000-2012, in-sample
- What and why: all four of these are the usual suggestions and all four came out near zero here.
  Baseline dev in-sample log loss with the shipped feature set was 0.59330.
  - Mean season-to-date pace as a main effect: coefficient +0.0496, log loss 0.59305. Note `pace` is
    already computed at `Back-End/nba/features/spine.py:94` and is simply not in `EXPANDING_COLS`
    (`Back-End/nba/features/team_form.py:23`), so this is cheap if ever wanted.
  - The "pace amplifies the favourite" interaction (`D_elo * pace_z`): coefficient +0.0053, log loss
    unchanged at 0.59330. Not supported.
  - Road-trip length (consecutive away games before this one): coefficient +0.0255, log loss 0.59324,
    and the raw home win rate by away-trip length is flat and non-monotone (0.603, 0.610, 0.594, 0.595,
    0.589, 0.598 for trips of 1 through 6). Not supported.
  - Strength of schedule faced to date as a model feature: coefficient +0.0188, log loss 0.59327. Not
    supported predictively, though see the explanation fix above.
  One more, algebraically: splitting team form into offence against the opponent's defence is NOT a new
  signal in a linear model. `(h_ortg - a_drtg) - (a_ortg - h_drtg)` is identically
  `(h_ortg - h_drtg) - (a_ortg - a_drtg)`, which is `D_std_net`. The offence/defence matchup can only
  contribute through an interaction or a non-linear term, which I did not test.
- Fix: nothing to do. Record these so the next reviewer spends their effort on the player layer, where
  the measured problems are.

### What I could not build because the data does not support it
- Where: `Back-End/nba/ingest/readers.py:21-30`, `Back-End/data/raw/`
- What and why: three things a basketball person would want next are genuinely not computable from this
  dataset, and I checked rather than assumed. (1) Travel and time zones: `arenaId` is an integer with
  no coordinate table anywhere in `data/raw`, so distance travelled, time zones crossed and altitude
  are not derivable without an external 30-row geography file. (2) Opponent-adjusted player defence
  (anything RAPM-like) needs stint data, which does not exist here, as REBUILD_NOTES already states.
  (3) Starter against bench splits need a starter flag; `PlayerStatistics.csv` has no position or
  starter column (I read the header).
- Fix: a 30-row CSV of arena latitude, longitude, time zone and elevation is a half-hour of work and a
  genuinely new signal class, and it is the only one of the three that is cheap. Altitude in particular
  is a real and well-documented home-court modifier for Denver and Utah, and a team-specific HFA term
  would be testable the moment the geography exists.

## Notes for the next review

1. The two Urgent items are both at the serving boundary, not in the model: the features exist, are
   fitted, and are then handed placeholder values. If you only check one thing, call `/api/predict`
   twice with `gameDate` one day apart across a team's `last_game_date` and confirm the probabilities
   differ. Today they do not.
2. My measurement protocol: every fit was dev seasons only (2000-2012) and in-sample. Log-loss deltas
   of 0.0001 to 0.0004 on 14,700 games are not individually significant. I have deliberately phrased
   the candidate features as a ranked experiment list. If you price any of them properly through
   `nba.train.run_training` on validation seasons, record the paired delta and SE the way REBUILD_NOTES
   does for continuity, and the next reviewer will be able to tell whether my ranking was right.
3. The one finding I would most want independently re-measured is the career-length bias table in
   "Should fix". It is the largest quantified error I found (2.0 GS/36 between extreme buckets against
   a feature scale of 1.33 and a coefficient of 0.158 log-odds per point), it is a 30-line script
   against `data/interim/player_games.pkl`, and it is independent of any modelling choice.
4. Hypotheses I tested and rejected, so nobody repeats them: venue-asymmetric back-to-back penalties
   (vanish conditional on Elo and rest), pace as an amplifier of the favourite, road-trip fatigue,
   schedule strength as a feature, and the offence-against-defence decomposition (algebraically
   identical to net rating in a linear model). Details and numbers are in "Signals I tested and would
   NOT add".
5. `LEAGUE_GS36 = 8.0` is used for two different jobs (shrinkage target and no-history fill) that want
   different values. If a later round "fixes" it by moving the single constant to 11.9, the rookie fill
   gets worse at the same time. Split it.
6. I did not open the training harness, the calibration code, the tests, or the bundle system beyond
   reading `metadata.json`. If another reviewer reports that the holdout was re-opened or that the
   walk-forward protocol drifted, none of my numbers above depend on the shipped fit except the
   coefficient arithmetic, which I took from
   `Back-End/artifacts/20260908T202607Z_c08071d/metadata.json` and from loading the bundle in-process.

## Independent verification

A second reviewer was asked to try to refute each urgent claim above. Method: open the cited lines,
read the surrounding code, load the shipped bundle in process, and reproduce the numbers. Verdicts are
Confirmed, Partly or Refuted, with a corrected severity that may be lower than urgent.

### Claim 1: Rest and back-to-back never reach the model in production

- Verdict: Confirmed
- Corrected severity: urgent
- Evidence:
  - `Back-End/nba/features/state_store.py:90-91` hard-codes `"rest_c": 2.0` and `"b2b": 0` for every
    team, with the comment at :88-89 saying the API overrides it. `state_from_dict`
    (`state_store.py:108,133-134`) does accept `rest_c` and `b2b` and does honour them, so the seam
    exists.
  - `Back-End/api/app.py:196-197` calls `state_from_dict(..., as_of=gd, forced_out=...)` only. Neither
    `rest_c` nor `b2b` is ever passed. A repo-wide grep for `rest_c=` and `b2b=` outside `rest.py`
    finds the parameters only in the signature at `state_store.py:108`, in the training path
    (`nba/features/assemble.py:108-109`) and in `tests/test_assemble.py`. No caller in the serving
    path supplies them, so the placeholders always survive.
  - `Back-End/nba/features/spec.py:53-56` defines `D_rest` and `D_b2b` as plain home-minus-away
    differences of those fields, so identical placeholders make both features exactly 0.
  - Reproduced by loading `artifacts/CURRENT` (build `20260908T202607Z_c08071d`) and running the exact
    serving path from `app.py:190-199` for Celtics vs Lakers at gameDate 2025-12-08, 2025-12-20,
    2026-11-18 and with no gameDate at all: `D_rest = 0.0000` and `D_b2b = 0.0000` in all four, and the
    calibrated probability was 0.626845 in all four. The claim's 0.6268 and the fixed rest group
    contribution of -0.0361 both reproduce exactly (the group is nonzero only because
    `nba/explain/contributions.py:58` centres each feature on `scaler_mean`, where `D_rest` is 0.2314
    and `D_b2b` is -0.0756).
  - `gameDate` is accepted at `app.py:193`, clamped at :194 and echoed at :266, and is passed to
    `state_from_dict` as `as_of` only, which feeds nothing but the as-of guard at
    `nba/features/assemble.py:28-31`. Because of the clamp that guard can never fire, so the input is
    provably inert, which is the framing the reviewer used and it holds.
  - The front end does not send the field: the request body at
    `Front-End/src/hooks/usePrediction.js:46-50` is exactly `homeTeam`, `awayTeam`, `overrides`.
  - The user-facing claim is real, not theoretical. `nba/explain/narrative.py:40-50` builds "Neither
    team is on a back-to-back. Days of rest: BOS 2, LAL 2." and
    `Front-End/src/components/KeyFactorsPanel.js:59` renders `g.sentence` for every group with no
    hedge, so that sentence appears on every prediction. `app.py:260-265` repeats the placeholders as
    `rest_days` and `is_back_to_back`, and the `limitations` array at :296-305 does not mention the
    rest assumption.
  - The intended contract is documented and unmet: `docs/ARCHITECTURE_PLAN.md:327` specifies
    `gameDate` as an optional request field, and :351 and :380-382 show a response with
    `rest_days: 1`, `is_back_to_back: true` and a varying `rest_schedule` log-odds value.
  - Magnitude checks, which came out larger than the claim rather than smaller. Platt-scaled per-unit
    effects computed from `metadata.json` are 0.0781 log-odds per rest day and -0.2386 per b2b unit
    (the claim's -0.2202 is the uncalibrated coefficient over its scale, so the real effect is slightly
    bigger). Re-serving the same matchup with the away team correctly marked at `rest_c=0, b2b=1`
    moved the probability from 0.6268 to 0.7137, a swing of 8.7 points. Measured on
    `data/interim/rest.pkl` joined to the spine, regular-season games 2021 to 2025 (n=5,267): 18.07
    percent have at least one team on a back-to-back, which matches the claim's 17 to 19 percent, and
    82.7 percent have a nonzero rest differential, so the `D_rest = 0` placeholder is wrong for about
    five games in six, not only for the back-to-back minority.
  - No test covers it: `tests/` contains no assertion that a served vector responds to `gameDate`
    (the only `rest`/`b2b` references are the hand-built `TeamState` fixtures in
    `tests/test_assemble.py:16,18,48,59-60`). The suite is green, 31 passed, so this is exactly the
    "broken but looks like it works" category.
- Attempted refutations that failed: that the rest terms are recomputed inside
  `build_matchup_vector` (they are not, `spec.py:53-56` reads the stored fields); that the override
  seam is wired somewhere else (grep shows no caller); that the placeholder is disclosed to the user
  (it is not, and the narrative asserts the opposite as fact); and that the effect is too small to
  matter (measured 8.7 points on a realistic back-to-back).

### Claim 2: Elo season carryover is never applied to the served ratings

- Verdict: Refuted
- Corrected severity: nice-to-fix
- Evidence:
  - The mechanical half of the claim is accurate. `nba/features/elo.py:60-66` applies the 25 percent
    regression toward 1505 lazily, when a team is first seen in a new season, so the ratings written
    to `elo_state.json` at `elo.py:95-104` are post-last-game and un-regressed, and
    `nba/features/state_store.py:87` reads them through `ratings.get(int(tid), config.ELO_INIT)`
    without consulting the stored `last_season` map.
  - The consequence does not follow, because of an invariant the claim does not account for.
    `state_store.py:61-65` sets `latest_season = int(spine.season_start.max())` and iterates only
    `recent = spine[spine.season_start == latest_season]`, so a team appears in the serving state only
    if it has already played at least one game in the serving season. Any such team was necessarily
    met by `compute_elo` inside that season, which means the regression at `elo.py:63-66` had already
    been applied to its stored rating. For every team the serving state can contain,
    `last_season == latest_season` and the stored rating is already post-carryover. Ignoring
    `last_season` is therefore a no-op by construction, not a 1.33x error.
  - Verified on the shipped artifacts rather than argued: `data/interim/elo_state.json` has
    `last_game` 22500363 at 2025-12-07 15:00:00 and `last_season` equal to 2025 for all 30 teams
    (Counter({2025: 30})), and `artifacts/20260908T202607Z_c08071d/team_state.pkl` has
    `latest_season` 2025 with 30 teams, `metadata.json` giving `state_as_of` 2025-12-07 15:00:00 and
    `latest_season` 2025. No season boundary is crossed anywhere in the shipped bundle.
  - The specific numbers in the claim are therefore wrong. The served `D_elo` of 40.85 for Celtics vs
    Lakers (which I reproduced) is the correct value for the next game of the 2025-26 season, which is
    precisely what the state declares itself to be. Rescaling it to 30.6 would make it wrong. The
    arithmetic (0.75 x 40.85 = 30.6) is right, but it answers a question the shipped state is not
    asking.
  - "This is live because today is 2026-11-17" conflates two different defects. If a user treats the
    answer as applying to a game today, the state is stale in every dimension at once: rosters, form,
    availability and Elo are all 11 months old. That is the snapshot-staleness gap already recorded in
    `docs/REBUILD_NOTES.md`, and it is disclosed on every response at `api/app.py:304`
    ("Team state is as of ...") plus `app.py:111` and `:249`. A 25 percent Elo regression is a small
    slice of that error, not a separate live one.
  - "Will be silently wrong on every opening night" is also weaker than stated. The documented refresh
    path is a full recompute (`Back-End/scripts/refresh_state.py:19-21,86-101`), and `elo.main()`
    replays the whole history, so the first ingested game of season N+1 regresses that team before
    anything is written. The only window where the missing helper could bite is a bundle built from
    season N data and still deployed into season N+1 with no rebuild, which is the staleness case
    above.
  - The suggested `carry_forward` helper is still worth doing, as cheap insurance and as executable
    documentation of the invariant above, which is currently implicit and unasserted (no test in
    `tests/` references `carryover` or `last_season`). That is a hardening item, not a wrong answer
    reaching a user, so it belongs under "Nice to fix" rather than "Urgent".
