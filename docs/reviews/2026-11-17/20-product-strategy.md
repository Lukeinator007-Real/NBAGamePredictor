# Product Strategy Review: NBA Game Predictor

Reviewer: 20-product-strategy (product manager and strategist)
Commit: 4be4a16, branch main. Review date: 2026-11-17.

## Grade: 4.5/10

This is an excellent instrument wrapped in a product that is not finished, and the gap has
widened on its own since September. The engineering underneath is better than most hobby
analytics apps will ever be: one feature builder shared by training and serving, exact additive
explanations, a holdout opened once, and a Model tab that volunteers its own calibration error
(Front-End/src/components/ModelHonestyPanel.js:197-210). That earns real credit. But judged as a
thing a person uses, three structural facts hold it below the midpoint. First, the serving state
is dated 2025-12-07 15:00 (Back-End/artifacts/20260908T202607Z_c08071d/metadata.json,
state_as_of), which is 345 days before today, so every roster, Elo and record in the product is
from a season that has since ended, and the only disclosure a user sees is one small chip at the
bottom of the third tab (ModelHonestyPanel.js:64). Second, there is no notion of a real game:
the app can only answer hypothetical pairs, the API exposes no schedule endpoint
(Back-End/api/app.py:312-313), and the one date knob it does accept is never sent by the client
(Front-End/src/hooks/usePrediction.js:46-50). Third, the product asserts things its data does not
contain: every served prediction hard-codes 2.0 days of rest and no back-to-back
(Back-End/nba/features/state_store.py:88-91) and then prints that as fact in the Why panel
(Back-End/nba/explain/narrative.py:38-50), which I verified makes the "Rest and schedule" bar
exactly -0.0361 log-odds in all 870 possible matchups. I did not grade it lower because nothing
is wrong with the core prediction path, the honesty posture is genuine and unusual, the Players
tab is a real differentiator nobody else ships, and 31 tests pass in 5 seconds. I did not grade
it higher because a prediction product whose data is almost a year old, which cannot tell you who
plays tonight, and which no second person can open without two terminals (app.py:323 binds
127.0.0.1) does not yet have a user, a core loop, or a reason to come back tomorrow.

### What would raise this by 1 point
- A freshness banner on the headline, not on tab 3: show state_as_of, the computed days stale,
  and a visible warning above some threshold (14 days would do).
- Rest and back-to-back either taken out of the served explanation or fed real values. If the
  value stays hard-coded, the sentence must say "assumed" instead of stating days of rest as fact.
- README.md rewritten or deleted. Today its front door describes XGBoost at "~62% on test set"
  (README.md:3, README.md:115) and instructs a new reader to run scripts\train_model.bat
  (README.md:63-66), which still trains the discredited pre-rebuild pipeline
  (scripts/train_model.bat:16, scripts/train_model.bat:26).
- The frequency sentence capped so no matchup can read "about 10" out of 10
  (Back-End/nba/explain/narrative.py:94-99). I reproduced four pairs today that do.
- First screen shows something before two dropdown selections (App.js:73-79 is currently an
  empty paragraph).

### What would raise this by 3 points
- A real slate: schedule ingest plus GET /api/games?date=, and a "Tonight" tab that lists the
  day's games with probabilities, so the first interaction requires zero team picking.
- state_as_of within 48 hours of the current date, produced by a refresh that actually runs on
  a schedule rather than by a seam that exists but never fires
  (Back-End/scripts/refresh_state.py:1-26).
- A track record page: at least 100 resolved predictions with actual results, accuracy and log
  loss against the always-home baseline over that window, and individual rows a user can scan.
  The snapshot already contains games after the training window, so this needs no new data.
- D_rest and D_b2b derived from a real schedule, so two of the nine shipped features stop
  being constant at serve time.
- One command and one URL, reachable by a second person, with a shareable per-matchup link.

## What I looked at

- START_HERE.md in full, README.md in full, docs/REBUILD_NOTES.md in full,
  docs/ARCHITECTURE_PLAN.md (executive summary, ground truth, step 15 and the API contract),
  docs/FUTURE_IMPROVEMENTS.md (opening sections), Back-End/README.md (opening sections).
- The entire front end: Front-End/src/App.js, hooks/usePrediction.js, lib/teamColors.js,
  and all five components. Front-End/package.json.
- Back-End/api/app.py in full, Back-End/nba/explain/narrative.py in full,
  Back-End/nba/features/state_store.py, Back-End/scripts/refresh_state.py (header and
  watermark), Back-End/nba/features/spec.py (rest features only).
- Back-End/artifacts/20260908T202607Z_c08071d/metadata.json and metrics.json, including the
  holdout reliability table.
- scripts/*.bat, the legacy Back-End/models, data_pipeline, saved_models and reports
  directories, and git show --stat 4be4a16.
- Ran the test suite read-only: 31 passed in 5.29s.
- Ran three read-only probes against the shipped bundle in my scratchpad (no writes to data/
  or artifacts/): the probability and confidence-tier distribution over all 870 ordered team
  pairs, the most lopsided matchups with their frequency sentences, and the distinct values of
  the rest_schedule explanation group across those 870 pairs.
- Deliberately not covered: model correctness and leakage (other reviewers), visual design and
  accessibility, security, API implementation detail, devops and release, and the specific
  statistical gaps already listed in REBUILD_NOTES.md:251-263 except where they change the
  product story.

## Strengths

### The honesty posture is a real product position, not a disclaimer
- Where: Front-End/src/components/ModelHonestyPanel.js:190-221, Back-End/api/app.py:296-305,
  Front-End/src/components/ProbabilitySplitBar.js:191-195
- What and why: The Model tab leads with log loss, Brier and ECE, prints the always-home
  baseline beside the accuracy figure, and lists what the model cannot see. The split bar refuses
  to crown a winner and draws the home-court baseline on the same axis, and a coin-flip result
  says so in plain words. Almost nothing in consumer sports prediction does this. It is the one
  thing here that a competitor cannot copy quickly, because it requires having measured yourself
  honestly first.

### The Players tab is the differentiator and it is arithmetically honest
- Where: Front-End/src/components/PlayerImpactPanel.js:79-88, Back-End/api/app.py:231-244
- What and why: Minute share multiplied by Game Score per 36 sums exactly to the team rating
  shown next to the name, so the panel shows the arithmetic the model actually used, and the
  "Out" checkbox turns a static number into something a user can poke. This is the only
  interaction in the product with any pull, and it is the natural hero of the whole experience.

### The counter-case is mandatory and handles the awkward case
- Where: Back-End/nba/explain/narrative.py:74-91
- What and why: Every prediction ships an argument against itself, and when nothing argues
  against the pick the text says that one-sidedness is itself a reason for caution. That is a
  product decision most teams would cut in the first design review, and it is the right one.

### Explanation integrity is surfaced to the user, not just asserted
- Where: Back-End/api/app.py:283, Front-End/src/components/KeyFactorsPanel.js:26-31
- What and why: The API reports reconciles and the UI renders a visible warning if the
  contributions ever stop summing to the headline number. A product that can tell the user its own
  explanation is broken is more trustworthy than one that cannot.

### START_HERE.md is a genuinely good product document
- Where: START_HERE.md:1-8, START_HERE.md:127-139
- What and why: It states the measured numbers next to the baseline, describes the three tabs in
  user terms, and closes with honest limits including "Nothing here is betting advice". If this
  were the only doc in the repo the project would read as more finished than it does.

## Urgent (fix now)

### The product presents 345-day-old state as a current prediction
- Where: Back-End/artifacts/20260908T202607Z_c08071d/metadata.json (state_as_of =
  2025-12-07 15:00), Front-End/src/components/ModelHonestyPanel.js:64, Back-End/api/app.py:304
- What and why: A user opening the app today picks two teams and gets a probability with no
  indication on the headline, the Why panel, or the Players panel that the rosters, Elo ratings
  and records behind it are from the middle of the 2025-26 season. Records are 21 to 25 games
  played (verified in the bundle's team state), so they are early-December standings. Since then
  a full offseason of trades, drafts, free agency and retirements has happened, so the Players tab
  will confidently list players on teams they no longer play for and compute a team rating from
  them. The entire value proposition here is trustworthiness, and the single most misleading thing
  in the product is invisible unless the user opens the third tab and reads a grey chip. The
  architecture plan itself specified a staleness_days field in the response
  (docs/ARCHITECTURE_PLAN.md, API contract meta block) and it was never implemented: grep finds no
  staleness_days anywhere in the code.
- Fix: Add staleness_days to meta in the predict response, computed as now minus
  state_as_of. Render it next to the probability in ProbabilitySplitBar, and above about 14 days
  render an MUI Alert reading something like "Team state is from 2025-12-07, 345 days ago. Rosters
  and records are from a previous season and this prediction should be treated as a historical
  what-if, not a forecast." Keep the chip on the Model tab as the detail view.

### Hard-coded rest is printed to the user as a fact about the game
- Where: Back-End/nba/features/state_store.py:88-91, Back-End/nba/explain/narrative.py:38-50,
  Back-End/api/app.py:260-265
- What and why: The serving state sets rest_c to 2.0 and b2b to 0 for all 30 teams, with a
  code comment explaining it is an assumption because the next game is unscheduled. Nothing
  downstream marks it as an assumption. The Why panel prints "Neither team is on a back-to-back.
  Days of rest: X 2, Y 2." as a statement of fact, and the API advertises rest_days 2 and
  is_back_to_back false in the matchup object as if they were observations. I verified the
  consequence: the "Rest and schedule" group contributes exactly -0.0361 log-odds in every one of
  the 870 possible matchups. That is the permanently fixed bar the plan explicitly forbade
  ("Do not ship an empty bar for a group the model has no input for",
  docs/ARCHITECTURE_PLAN.md:294) and that the team already honoured once by dropping is_playoff
  for exactly this reason (docs/REBUILD_NOTES.md:216-218). Two of the nine shipped features are
  dead weight at serve time while the UI implies they are doing work.
- Fix: Pick one of two paths and commit to it. Short path: suppress the rest_schedule group
  from the served explanation whenever rest came from the default, and change the matchup fields
  to rest_days_assumed. Real path: expose rest and back-to-back as request inputs (the API
  already supports rest_c and b2b overrides through state_from_dict,
  Back-End/nba/features/state_store.py:108), add two small controls in the UI, and have the
  sentence describe the user's input. The real path is also the first half of the schedule work
  below.

### The app will tell a user a team wins "about 10" out of 10
- Where: Back-End/nba/explain/narrative.py:94-99, Back-End/api/app.py:71-83,
  Back-End/artifacts/20260908T202607Z_c08071d/metrics.json (holdout reliability)
- What and why: I enumerated all 870 ordered pairs against the shipped bundle. Probabilities
  range from 0.0472 to 0.9725, 30 pairs exceed 0.90, and four pairs produce the sentence "the
  model expects X to win about 10" out of 10. The most extreme is Oklahoma City at home against
  Washington at 0.9725, tagged "Strong edge". The holdout has only 41 games in the 0.9 to 1.0 bin,
  with a predicted mean of 0.9177 and an observed rate of 0.9268, so a 97.3% claim sits above
  anything the model has ever been validated at, with a standard error of roughly 4.5 points even
  at the bin level. A product whose whole identity is calibrated honesty should never render a
  certainty claim, and "10 out of 10" reads as certainty. Separately, 56.1% of all pairs land in
  the top "Strong edge" tier, which devalues the label: if most matchups are a strong edge, the
  tier carries no information.
- Fix: Three changes. Cap the frequency phrase so the rounded count never reaches 10 or 0, for
  example render "about 9 or more in 10" above 0.93. Clamp or flag displayed probabilities beyond
  the highest validated reliability bin, with a short note that the model has very little holdout
  evidence up there. Recompute the tier cutoffs from the distribution of probabilities on real
  scheduled matchups rather than leaving them as fixed constants (Back-End/api/app.py:71-83), so
  "Strong edge" means roughly the top decile rather than the majority.

### The repo's front door documents the broken predecessor
- Where: README.md:3, README.md:63-66, README.md:113-118, scripts/train_model.bat:16,
  scripts/train_model.bat:26
- What and why: README.md was last touched by commit 5aefd20, before the rebuild (START_HERE.md
  was updated in 4be4a16). It still describes XGBoost classification, claims "Accuracy: ~62% on
  test set", points at Back-End/models, data_pipeline and saved_models, and tells a new
  reader their first step is scripts\train_model.bat, which runs
  data_pipeline\comprehensive_feature_engineering.py and models\ComprehensiveGameWinnerModel.py:
  the exact pipeline documented as defects D2 and D3 in docs/REBUILD_NOTES.md:43-52. Anyone
  landing on this repo, including the author in six months, is handed the discredited product and
  a wrong accuracy number first. Two front doors that disagree about what the product is also
  means nobody can tell which numbers to quote.
- Fix: Replace README.md with a short version of START_HERE.md plus a link, delete or clearly
  quarantine scripts/train_model.bat, and move Back-End/models, data_pipeline,
  saved_models and reports under something named legacy/ with a one-line note saying why
  they are kept. Output in Back-End/reports/validation_results.csv came from the broken
  model and should not sit in a path that reads as current validation.

## Should fix

### There is no core loop, because there is no real game
- Where: Back-End/api/app.py:312-313, Front-End/src/App.js:14-18
- What and why: The product can only answer "what if these two played", and the user has to
  already know who plays tonight, open the app, and type it in. The endpoint list is health,
  model, teams and predict: no schedule, no slate, no date listing. That makes the loop
  "curiosity, two dropdowns, read, leave", with nothing that would bring anyone back on a
  Tuesday. Every consumer prediction product that holds users is organised around today's games.
  This is the single biggest capability standing between this and weekly use, and it is a larger
  blocker than any remaining model gap.
- Fix: Ingest the schedule into the interim layer, add GET /api/games?date=YYYY-MM-DD returning
  the day's matchups with cached probabilities, and make a "Tonight" tab the default landing view
  with the team-picker demoted to a secondary "Custom matchup" mode.

### Nothing persists, so nothing can be returned to or shared
- Where: Front-End/src/App.js:15-18, Front-End/src/hooks/usePrediction.js:17-25
- What and why: Home team, away team, tab and the out-player set all live in component state.
  There is no URL state, no router, no localStorage, nothing server side (grep across
  Front-End/src finds no localStorage and no router). A refresh wipes the session, the back
  button does nothing useful, and there is no way to send anyone "look what the model says about
  this game", which is the single most natural distribution mechanic a prediction product has.
  Retention mechanics are currently zero: no saved teams, no history, no follow.
- Fix: Put the matchup and the out-player overrides in the query string and read them on mount, so
  every prediction is a shareable, bookmarkable link. Remember the user's last-viewed team in
  localStorage and default the picker to it. Both are small and compound with the slate work.

### Two finished API surfaces are not in the product at all
- Where: Back-End/api/app.py:121-141, Back-End/api/app.py:97-116,
  Front-End/src/hooks/usePrediction.js:43
- What and why: /api/teams returns all 30 teams with record, Elo, computed elo_rank and
  talent, sorted; /api/model returns coefficients and the full reliability table. The front end
  calls exactly one endpoint, /api/predict, and nothing else. A league power-ranking view and a
  calibration curve are therefore already built, tested and paid for, and no user can see either.
  That is the cheapest available increase in perceived depth in the whole product.
- Fix: Add a "League" view backed by /api/teams (Elo rank, record, talent, sortable), and render
  the reliability table from /api/model as a calibration plot on the Model tab under a heading
  like "Are these percentages real?". No new backend work.

### The one date control in the system is dead on arrival
- Where: Back-End/api/app.py:193-196, Front-End/src/hooks/usePrediction.js:46-50
- What and why: The API accepts an optional gameDate, and the plan's contract treats it as a
  first-class input. The client never sends it, and the server clamps any date earlier than
  state_as_of back up to state_as_of. Because rest and back-to-back are hard-coded in the
  serving state, a later date changes nothing about the prediction either. So the product cannot
  express "this game, on this night" in any form, which is also why it cannot ever grow a slate
  without the schedule work above.
- Fix: Treat gameDate as real once the schedule exists: derive rest and back-to-back from the
  schedule for that date, and reject or clearly label dates the state cannot support instead of
  silently clamping them.

### The first session shows nothing until the user does work
- Where: Front-End/src/App.js:73-79
- What and why: The landing state is an outlined box containing one sentence of instructions. A
  new user has to make two correct dropdown choices, then wait out a 350ms debounce
  (Front-End/src/hooks/usePrediction.js:4), before the product demonstrates anything. For a
  product whose strongest asset is the surprise of the Players tab and the Why panel, that is the
  wrong first impression and wastes the only moment of guaranteed attention.
- Fix: Land on a prefilled marquee matchup (or today's best game once a slate exists), with a
  visible "or pick your own" affordance. Measured in product terms, time-to-first-insight should
  be zero clicks, not two.

### There is no feedback loop proving the model was right
- Where: Front-End/src/components/ModelHonestyPanel.js:190-203, Back-End/api/app.py:97-116
- What and why: The product reports aggregate holdout metrics from a file. It never shows a single
  concrete game, what the model said, and what happened. Aggregate metrics persuade analysts;
  resolved examples persuade everyone else, and they are also what gives a user a reason to come
  back ("how did last night go?"). The data to do this already exists, since the snapshot runs to
  2025-12-07 while the training window ends at season 2024
  (Back-End/artifacts/20260908T202607Z_c08071d/metadata.json, train_window).
- Fix: Add a "Track record" view: replay predictions for the most recent few hundred completed
  games in the snapshot, store them as an artifact, and show rolling accuracy against the
  always-home baseline plus a scannable table of individual games with predicted probability and
  actual result. Make this the tab a returning user lands on.

## Nice to fix

### Team records are computed, returned, and never displayed
- Where: Back-End/api/app.py:258-266, Front-End/src (no reference to record anywhere)
- What and why: The API sends each team's win-loss record and last game date; the UI shows
  neither. Record is the one context number every fan wants beside a probability, and its absence
  makes the headline feel ungrounded. Grep across Front-End/src finds no use of record,
  last_game_date or elo.
- Fix: Show "14-11, Elo 1565, last played 2025-12-05" under each team name in the split bar
  header, with the as-of date attached so it cannot be mistaken for current standings.

### Toggling a player out costs a full round trip and a debounce
- Where: Front-End/src/App.js:28-38, Front-End/src/hooks/usePrediction.js:41-67
- What and why: Every checkbox tick re-requests the whole prediction behind a 350ms debounce,
  dimming the page. The plan specified a per-player swing_if_out value in the response
  (docs/ARCHITECTURE_PLAN.md, API contract players block) precisely so the UI could show the swing
  without a round trip; grep finds no swing_if_out in the code. The most engaging interaction in
  the product is therefore also the laggiest, and the user has to remember the old number to see
  what changed.
- Fix: Either add swing_if_out per player and show it as a column, or at minimum keep and
  display the pre-toggle probability as a delta ("63.1%, was 48.3% before marking Jokic out").
  The delta is the whole point of the interaction and it is currently left for the user to compute
  from memory.

### The confidence tier labels are not anchored to anything a user can check
- Where: Back-End/api/app.py:71-83, Front-End/src/components/ProbabilitySplitBar.js:128-133
- What and why: "Clear edge" and "Strong edge" are fixed distance bands from the baseline. The
  plan said the cutoffs should be recomputed from the holdout distribution rather than hardcoded.
  As shipped, 21.1% of pairs read "Clear edge" and 56.1% "Strong edge", so the label stops
  discriminating.
- Fix: Derive the cutoffs from quantiles of the predicted distribution on real scheduled games and
  state the rule in a tooltip, for example "top 10% of this season's slates".

### No head-to-head context anywhere
- Where: Front-End/src/App.js:92-94 (three tabs: Why, Players, Model)
- What and why: The plan's step 15 described a depth fold including head-to-head. It is not
  shipped. Users ask "but how do they do against each other" immediately, and the data exists in
  the spine.
- Fix: Add a small head-to-head strip (last N meetings, scores, home and away split) to the Why
  tab, clearly labelled as context the model does not use.

## Improvements to existing systems

### Turn the Model tab from a report card into a trust-builder
- Where: Front-End/src/components/ModelHonestyPanel.js:176-231
- What and why: The tab currently answers "how good is this model" with five numbers and a
  bullet list, which is the right content for an analyst and the wrong shape for anyone else. The
  reliability table that would make calibration legible already exists in the bundle and is
  exposed on /api/model (Back-End/api/app.py:114) but is never rendered.
- Fix: Lead with one sentence in plain language ("when this model says 70%, those teams won 73% of
  the time"), draw the reliability curve from the data already available, and keep the raw metrics
  below as detail. Add the staleness banner content here as well.

### Make the Players tab the hero of the experience
- Where: Front-End/src/App.js:92-94, Front-End/src/components/PlayerImpactPanel.js:142-164
- What and why: The player layer is the project's measured differentiator (START_HERE.md:45-46)
  and its most interactive surface, yet it is the second tab behind a log-odds bar chart. The tab
  order currently optimises for the analyst reader rather than for the engagement the product
  needs.
- Fix: Promote a compact version of the player table into the main verdict card (top three
  contributors per side with their share of the rating), keep the full table and the Out
  checkboxes on the tab, and move the log-odds bars behind a "show the math" toggle.

### Give the Why panel a probability-space translation alongside log-odds
- Where: Front-End/src/components/KeyFactorsPanel.js:4-12, Back-End/api/app.py:284-286
- What and why: The decision to show log-odds is correct and well argued, because only log-odds
  are additive. But "+0.214" means nothing to the target user, and the panel's own note admits
  probability deltas do not sum. The result is that the most prominent explanation surface is
  readable only by people who do not need it.
- Fix: Keep the bars and the exact log-odds figure, and add a plain-language magnitude per bar
  ("the largest factor here", "about a third as important") derived from the share of total
  absolute contribution. That is honest, sums to 100% by construction, and needs no new model work.

### Use the refresh seam you already built
- Where: Back-End/scripts/refresh_state.py:1-26, Back-End/scripts/refresh_state.py:46-58
- What and why: The watermark logic, the delta overlay and the read-only guarantees are all
  designed and in place, and the only missing piece is a fetch. Meanwhile the product's single
  largest defect is staleness. The gap between "the seam exists" and "the data is current" is the
  gap between a demo and a product, and it has been open for a year of calendar time.
- Fix: Implement one fetch for completed games plus schedule, wire it to a nightly scheduled task,
  and surface last-refresh success and state_as_of on the Model tab so a silent failure cannot
  hide. Keep the read-only overlay design exactly as it is.

## New things to add

Ranked by value per unit of effort, from a product standpoint.

### 1. Tonight's slate
- Where: new endpoint beside Back-End/api/app.py:163, new default view beside
  Front-End/src/App.js:81-111
- What and why: Converts the product from a toy into something with a reason to be opened daily.
  It is also the precondition for real rest and back-to-back values, for a track record that
  updates, and for any notification. Nothing else on this list matters as much.

### 2. Automated freshness, with the staleness visible until it is solved
- Where: Back-End/scripts/refresh_state.py, Front-End/src/components/ProbabilitySplitBar.js
- What and why: Two halves of one job. Until the data is current, say so loudly; once it is
  current, the badge becomes a trust signal instead of a warning.

### 3. Track record of resolved predictions
- Where: new artifact plus a new tab beside Front-End/src/App.js:92-94
- What and why: The cheapest possible proof of value, buildable from the existing snapshot, and
  the only thing that will persuade a sceptical friend in ten seconds. Also the natural home for
  "how did the model do last night".

### 4. One-command, one-URL deployment
- Where: Back-End/api/app.py:323 (binds 127.0.0.1, Flask dev server), START_HERE.md:11-25
  (two terminals)
- What and why: Right now the product has exactly one possible user, on one laptop, who must
  start two processes. No second person can try it, so no feedback loop of any kind can exist.
  Even a single-container deploy behind one URL changes what this project is.

### 5. Shareable matchup links
- Where: Front-End/src/App.js:15-18
- What and why: Smallest change on this list with any distribution value. A URL that reproduces a
  prediction is the only viral surface a product like this gets.

### 6. The 80% probability interval
- Where: docs/REBUILD_NOTES.md:259-260 records this as still open
- What and why: Already identified by the team, and genuinely important, but I rank it below the
  items above from a product view: an interval makes an honest product more honest, while the
  slate and freshness decide whether there is a product. What is new in my analysis is the
  interaction: without an interval, the UI is free to print 97.3% and "about 10 out of 10" with no
  visible uncertainty, so the interval would also fix the overclaim in the Urgent section.

### 7. Named-absence presets
- Where: Front-End/src/components/PlayerImpactPanel.js:113-134
- What and why: The manual "Out" checkbox is the right mechanism given there is no injury feed.
  What is missing is speed: a user who heard a star is out has to find him in a 12-row table per
  side. A search box and a one-tap "this player is out" chip row would make the product usable in
  the thirty seconds before tipoff, which is the actual usage moment.

## Notes for the next review

- Verify the four Urgent items by observation, not by diff: open the app, confirm a staleness
  figure appears beside the probability; confirm the Why panel no longer states days of rest as
  fact or that rest has become a real input; enumerate matchups and confirm no frequency sentence
  rounds to 10 out of 10; open README.md and confirm it describes the shipped model.
- Reproducible probes used here, all read-only: enumerate all 870 ordered team pairs through
  load_current plus build_matchup_vector, then (a) bucket by the API's _confidence function and
  (b) collect the distinct rest_schedule group value. Current values to compare against: tier
  split 7.1% coin flip, 15.6% lean, 21.1% clear, 56.1% strong; probability range 0.0472 to
  0.9725; 30 pairs above 0.90; four pairs printing "about 10"; rest group constant at -0.0361.
- Today's staleness figure is 345 days. If this review runs again without a refresh, recompute it
  and treat any further growth as the headline product fact.
- Two items from the plan's own API contract are still unimplemented and worth tracking because
  both are product-visible: staleness_days in meta and swing_if_out per player. Grep finds
  neither in the code.
- I did not evaluate whether the model should be retuned. From a product lens the 0.0026 log loss
  miss recorded in docs/REBUILD_NOTES.md:205-209 is invisible to users and should stay at the
  bottom of the queue until the product has a user.
- Target user, stated plainly for the next reviewer to argue with: as built, the only real user is
  the author, plus whoever he shows it to. The design serves two audiences at once, a curious NBA
  fan who wants an explainable second opinion and an analytics-literate reader auditing the
  method, and it currently serves the second one better. Until there is a slate and fresh data,
  this is a portfolio-grade demonstration of honest modelling, not a product.

## Independent verification

An independent reviewer re-checked each urgent claim above against the code, with the stated goal
of refuting it. Every number quoted below was reproduced by reading the cited lines or by running
the shipped bundle through the same functions the API uses (nba.api.bundle.load_current,
nba.features.state_store.state_from_dict, nba.features.assemble.build_matchup_vector,
nba.explain.contributions, nba.explain.narrative), with Back-End/.venv/Scripts/python.exe. The
test suite was also run: 31 passed.

### Claim 1: "The product presents 345-day-old state as a current prediction"

Verdict: Partly. Corrected severity: should fix.

The arithmetic and the mechanism hold. Back-End/artifacts/CURRENT points at
20260908T202607Z_c08071d, and that bundle's metadata.json:58 reads
"state_as_of": "2025-12-07 15:00:00", which is 345 days before 2026-11-17. Loading the bundle
confirms the per-team state: 30 teams, games_played between 21 and 25, per-team as_of dates only
2025-12-05, 2025-12-06 and 2025-12-07. grep for "staleness" across .py and .js files returns zero
hits in code; the only occurrence is the plan's own contract at docs/ARCHITECTURE_PLAN.md:335. So
the field the plan specified genuinely does not exist.

Three parts of the claim are overstated. First, Front-End/src/components/ModelHonestyPanel.js:64
is not the only disclosure: the same panel renders the API's limitations list at
ModelHonestyPanel.js:49-56, and that list (built in Back-End/api/app.py:296-305) includes
"Team state is as of 2025-12-07 15:00:00." at app.py:304 and "The model sees nothing from today:
no trades, no rest decisions, no late scratches." at app.py:302-303. The location criticism
survives, since all three sit on the Model tab, but "the only disclosure is a grey chip" is not
accurate. Second, team records never reach the user at all: grep for "record" across
Front-End/src returns nothing, and Front-End/src/components/TeamPicker.js:36-40 renders only
full_name, so the 21 to 25 games played figure is an API field, not something a user reads. Only
the roster (PlayerImpactPanel.js:41-62) and Elo (via the team_strength sentence,
Back-End/nba/explain/narrative.py:28-29) are actually rendered from the stale snapshot. Third,
"presents as a current prediction" is an inference from absence rather than an affirmative false
claim: grep for "today", "tonight" and "upcoming" across Front-End/src finds nothing user-facing,
Front-End/src/App.js:55-57 says only "Calibrated win probability with the reasoning shown", and
matchup.game_date (app.py:266) is returned but never rendered. The app does not date the
prediction either way. The "players on teams they no longer play for" line is an inference that
cannot be checked inside this repo, because there is no post-2025-12-07 data to compare against.

What survives is still worth fixing: the two tabs a casual user reads are undated, and no
machine-readable staleness field exists, so no client can enforce a threshold. It is not urgent
under the "wrong answers reaching the user" bar, because the probabilities are correct conditional
on the snapshot and the snapshot date is disclosed, just buried.

### Claim 2: "Hard-coded rest is printed to the user as a fact about the game"

Verdict: Partly. Corrected severity: should fix.

The mechanism is exactly as described. Back-End/nba/features/state_store.py:88-91 sets
"rest_c": 2.0 and "b2b": 0 for every team, with a comment stating that the next game is
unscheduled in this snapshot. Loading the bundle confirms the distinct values across all 30 teams
are rest_c {2.0} and b2b {0}. Enumerating all 870 ordered pairs, the rest_schedule group is
present in every one and its value is exactly -0.0361 log-odds in every one, so the bar is
constant. Back-End/nba/explain/narrative.py:41-50 does state it as observation ("Neither team is
on a back-to-back. Days of rest: ... 2, ... 2."), rendered at
Front-End/src/components/KeyFactorsPanel.js:58-60. Back-End/api/app.py:260 and app.py:264 do name
the fields rest_days and is_back_to_back, and app.py:155-156 repeats them in the evidence block.
Back-End/nba/features/state_store.py:133-134 does accept rest_c and b2b overrides, and
Back-End/api/app.py:190-197 never passes them, so the escape hatch exists but is unwired. All of
that is confirmed.

Two supporting arguments do not hold. docs/ARCHITECTURE_PLAN.md:294 forbids shipping "an empty bar
for a group the model has no input for"; the model does have rest inputs with nonzero fitted
coefficients (metadata.json gives D_rest 0.0775 and D_b2b -0.0950), so this is a different case
from the one the plan rules out. The is_playoff analogy at docs/REBUILD_NOTES.md:216-218 is also
different in kind: that coefficient was exactly +0.0000 because the feature was constant in
training, whereas rest varies across training rows and is constant only at serving time. The cost
is also smaller than the framing suggests: a constant -0.0361 log-odds, roughly 0.9 probability
points, identical in every matchup, so it can never reorder a pick or change which team is
favoured. Partial disclosure already exists at api/app.py:302-303.

The residue is a real honesty defect: one sentence and two field names present an assumption as an
observation. Worth fixing in wording, not urgent.

### Claim 3: "The app will tell a user a team wins about 10 out of 10"

Verdict: Partly. Corrected severity: should fix.

Every number reproduced exactly. Enumerating all 870 ordered pairs through the shipped bundle:
probability range 0.0472 to 0.9725, 30 pairs above 0.90, three at or above 0.95, and exactly four
pairs where round(max(p, 1-p) * 10) is 10, so Back-End/nba/explain/narrative.py:94-99 prints
"the model expects ... to win about 10." Those four are Oklahoma City at home versus Washington
(0.9725), versus New Orleans (0.9656) and versus Brooklyn (0.9539), plus Washington at home
versus Oklahoma City (0.0472). Bucketing by the API's own _confidence function
(Back-End/api/app.py:71-84) against the holdout always_home base of 0.553 gives 7.1% coin_flip,
15.6% lean, 21.1% clear, 56.1% strong, matching the claim.

Three qualifications lower the severity. The strongest one: "beyond any validated bin" is wrong.
Back-End/artifacts/20260908T202607Z_c08071d/metrics.json carries a holdout reliability bin
bin_low 0.9, bin_high 1.0, predicted_mean 0.9177, observed_rate 0.9268, n 41. So 0.9725 lies
inside a bin that was measured and came out slightly better calibrated than predicted. The true
and narrower statement is that it sits above that bin's mean and rests on only 41 games. Next, the
phrase is never shown alone: Front-End/src/components/ProbabilitySplitBar.js:35 and :40 print the
exact percentages directly above, and line 65 prints the phrase underneath, so a reader seeing
"about 10" also sees 97.3%. Front-End/src/App.js:114-117 adds that even a strong pick loses often,
and narrative.py:74-91 always prints a counter-case. Finally, "the label carries no information"
overstates: 44% of pairs fall in the three lower tiers and coin_flip gets its own explicit warning
at ProbabilitySplitBar.js:68-72.

The rounding defect is real and cheap to fix (the phrase should never round to 10 or 0). The tier
recalibration is a separate, lower-priority design question.

### Claim 4: "The repo's front door documents the broken predecessor"

Verdict: Partly. Corrected severity: should fix.

Factually accurate throughout. git log confirms README.md was last touched in 5aefd20 while
START_HERE.md was updated in 4be4a16. README.md:3 describes the system as XGBoost classification,
README.md:11 claims "62%+ accuracy", README.md:115 claims "~62% on test set", and README.md:65
gives scripts\train_model.bat as step one. scripts/train_model.bat runs
data_pipeline\comprehensive_feature_engineering.py then models\ComprehensiveGameWinnerModel.py,
and both files still exist under Back-End/. docs/REBUILD_NOTES.md:43-52 names
ComprehensiveGameWinnerModel.py as the source of D2 and D3. The two front doors do disagree:
START_HERE.md:5-7 quotes 66.1% accuracy and 0.6176 log loss for the shipped logistic model.

What lowers this below urgent is blast radius. README.md:70 step two runs
scripts/start_backend.bat, which runs Back-End/api/app.py, the current rebuilt API, so a reader
following the README still ends up with the correct app. train_model.bat writes to
Back-End/saved_models and reports, not to Back-End/artifacts, and api/app.py loads
artifacts/CURRENT through nba.api.bundle.load_current, so running the stale step wastes time and
produces misleading numbers but cannot corrupt the shipped bundle. START_HERE.md:28 already states
that the model is trained and the bundle is committed. No wrong answer reaches an app user from
this; the cost is a future reader's confusion and the risk of quoting 62% and XGBoost in a
portfolio context.

One caution on the proposed fix: moving Back-End/models, data_pipeline, saved_models and reports
under legacy/ is a file reorganisation, and this project's standing rule is that nothing is moved,
renamed or deleted without explicit sign-off first. The README rewrite and the train_model.bat
quarantine should be proposed as a diff, not applied as part of a cleanup.

### Summary of corrections

No claim in this file's Urgent section survived as urgent. All four are real, and all four are
should-fix. The two factual errors worth correcting in place if this file is ever revised: 0.9725
is inside the validated 0.9 to 1.0 reliability bin rather than beyond every bin, and
docs/ARCHITECTURE_PLAN.md:294 forbids an empty bar rather than a constant one. The cheapest real
wins remain a staleness field plus an above-the-fold date, a rounding guard on the frequency
phrase, and a README that describes the model that actually ships.
