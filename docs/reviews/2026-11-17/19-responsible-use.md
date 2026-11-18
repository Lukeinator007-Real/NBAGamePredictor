# Responsible Use and Gambling-Harm Audit

Reviewer: 19-responsible-use. Commit 4be4a16, branch main. Date 2026-11-17.

## Grade: 6/10

The intent here is better than almost any consumer-facing probability product I have read. Confidence
is measured from the base rate rather than from 50% (Back-End/api/app.py:71-84), both probabilities
render at equal visual weight with no trophy and no winner color (Front-End/src/components/ProbabilitySplitBar.js:31-41),
the always-home baseline is drawn on the same axis as the probability itself
(ProbabilitySplitBar.js:49-54), a counter-case is mandatory and generated from the real negative
contributions (Back-End/nba/explain/narrative.py:74-91), and the accuracy figure is shown with its
baseline directly beneath it (ModelHonestyPanel.js:32-33). That is the architecture of honesty, and
it is why this is not a 4.

It is not a 7 because the implementation undercuts it in ways a person with money on the line would
feel. A pick at 59.7% is labelled "Strong edge" while a pick at 70.2% is labelled only "Clear edge"
(verified against app.py:71-84 with the shipped baseline of 0.553), so the single most
decision-relevant word in the product is wrong in the direction that encourages betting. A literal
50/50 game is labelled "Slight lean" and never triggers the toss-up warning at
ProbabilitySplitBar.js:68-72, while a 58.3% home pick does. The one-sentence frequency phrase
returns "about 6" for every probability from 55.3% to 65% (narrative.py:94-99), collapsing the whole
useful range into one number and overstating a toss-up by up to 4.7 points. Every prediction the
front-end can produce asserts, as a sentence of fact, that neither team is on a back-to-back and
both have two days of rest, because those are hardcoded serving defaults
(Back-End/nba/features/state_store.py:88-91) that the front-end never overrides
(Front-End/src/hooks/usePrediction.js:46-50). The team state is 345 days old and the headline number
says nothing about it. And the "Nothing here is betting advice" line is caption-sized text at the
very bottom of the page, inside a block that only renders once a prediction exists (App.js:81,
App.js:113-117). Someone who bet on every "strong" pick would have been misled, not by the model's
arithmetic, which is sound, but by the words wrapped around it.

### What would raise this by 1 point

A checkable list:

1. `_confidence` (app.py:71-84) is symmetric in the favoured side's probability, not in `p_home`, so
   a 60% away pick and a 60% home pick get the same tier.
2. The tier chip label states its reference, for example "Clear edge over home court" rather than
   "Clear edge" (ProbabilitySplitBar.js:5-10).
3. `uncertainty_phrase` (narrative.py:94-99) reports out of 100, not out of 10, so 55% and 65% no
   longer render the same sentence.
4. The toss-up warning (ProbabilitySplitBar.js:68-72) fires whenever the favoured side is under 55%,
   so an actual 50/50 game is described as one.
5. `rest_c` and `b2b` carry an `assumed` flag from state_store.py:88-91 through to the API, and the
   rest sentence in narrative.py:41-50 says "assumed" instead of asserting a schedule fact.
6. The as-of date appears in or immediately under the headline bar, not only as a chip on the third
   tab (ModelHonestyPanel.js:64).
7. README.md:3 and README.md:10 name the model that actually ships and the accuracy that was
   actually measured.

### What would raise this by 3 points

Everything above, plus:

1. A persistent, non-caption responsible-use line that renders on first paint, before any team is
   picked, not inside the `ready &&` block (App.js:81).
2. The reliability table from `metrics.json` (already served at app.py:116) rendered in the honesty
   panel, so a user can see that the 0.50 to 0.60 bin runs 3.1 points hot on 1,003 games.
3. An interval or band on the headline probability, which docs/ARCHITECTURE_PLAN.md:308 specified
   and docs/ARCHITECTURE_PLAN.md:452 flagged as unsourced, and which is still absent.
4. The market-comparison sentence (ModelHonestyPanel.js:40-45) rewritten to say plainly that this
   model has never been scored against a closing line and that straight-up accuracy is not the
   metric that determines whether a bet is profitable.
5. A responsible-gambling resource block. A grep for `gambl`, `wager`, or `sportsbook` across
   Back-End/nba, Back-End/api, Front-End/src, and docs returns nothing outside `.venv`.
6. Regression tests that assert the disclaimer renders, the tier boundaries are symmetric, and the
   limitations list is non-empty. Right now nothing in Back-End/tests touches `confidence`, `tier`,
   `limitations`, `counter_case`, or `frequency_phrase`, and the only front-end test
   (Front-End/src/App.test.js:4-8) is stale Create React App boilerplate asserting a "learn react"
   link that App.js does not contain.

## What I looked at

Opened and read in full: Front-End/src/App.js, Front-End/src/components/ProbabilitySplitBar.js,
Front-End/src/components/ModelHonestyPanel.js, Front-End/src/components/KeyFactorsPanel.js,
Front-End/src/components/PlayerImpactPanel.js, Front-End/src/hooks/usePrediction.js,
Front-End/src/App.css, Front-End/src/index.css, Front-End/src/App.test.js,
Front-End/public/index.html, Back-End/api/app.py, Back-End/nba/explain/narrative.py,
Back-End/nba/config.py, Back-End/nba/features/spec.py, Back-End/nba/features/state_store.py,
README.md (head).

Read selectively: docs/ARCHITECTURE_PLAN.md (lines 16, 33, 62, 294, 308, 318, 452),
docs/REBUILD_NOTES.md (grep for disclaimer, tier, and as-of claims),
Back-End/artifacts/20260908T202607Z_c08071d/metadata.json and metrics.json (coefficients, scaler,
state_as_of, holdout, reliability bins), Back-End/tests (grep only).

Computed from the shipped artifact rather than inferred: the tier boundaries under the real baseline
of 0.553, the frequency-phrase rounding at a range of probabilities, and the constant log-odds the
rest group contributes when the serving defaults are used.

Ran: `.venv\Scripts\python.exe -m pytest tests/ -q`. 31 passed in 5.62s.

Deliberately not covered: model correctness, calibration methodology, feature leakage, data pipeline,
API security, accessibility, and visual design. Other reviewers hold those lenses. I touched the
reliability bins and the holdout numbers only where the UI presents them to a user.

## Strengths

### Confidence is anchored to the base rate, not to 50%
- Where: Back-End/api/app.py:71-84
- What and why: The docstring states the principle correctly: "A 58% home pick is barely different
  from always picking the home team, and must not read as a strong call." Measuring distance from
  the always-home rate is the right idea and is rare in this product category. The execution has a
  flaw (see Urgent) but the choice is the correct one.
- Fix: None needed. Keep the principle.

### The baseline is drawn on the same axis as the probability
- Where: Front-End/src/components/ProbabilitySplitBar.js:49-54
- What and why: A dashed tick labelled "home-court baseline 55.3%" sits on the same bar as the
  prediction, and it comes from the fold's own measured rate via
  `meta.baseline_always_home` (Back-End/api/app.py:229, app.py:254) rather than a hardcoded
  constant. A reader can see how much of a 61% number is just home court. This is the single best
  honesty device in the product.
- Fix: None needed.

### The counter-case is mandatory and real
- Where: Back-End/nba/explain/narrative.py:74-91
- What and why: It is built from groups whose sign opposes the favoured side, and when no group
  opposes the pick, the no-opposition branch (narrative.py:77-81) explicitly warns that this is
  itself a reason for caution rather than a reason for confidence. It also closes every time with
  "a single late scratch can outweigh everything above" (narrative.py:89-91). That is exactly the
  right sentence to put in front of someone about to act on a number.
- Fix: None needed.

### Accuracy is never shown without its baseline
- Where: Front-End/src/components/ModelHonestyPanel.js:32-33
- What and why: The 66.1% accuracy stat carries "always-home: 55.3%" directly beneath it as its
  note, and the sample is described as games "the model never saw during training or tuning, scored
  once" (ModelHonestyPanel.js:26-29). Most products in this space quote the raw accuracy alone.
- Fix: None needed. The problem is the sentence after it, not this.

### No winner is crowned
- Where: Front-End/src/components/ProbabilitySplitBar.js:31-41
- What and why: Home and away render in the same `h4` weight, in team colors rather than
  green/red, with no badge or trophy. The component docstring says this is deliberate
  (ProbabilitySplitBar.js:12-20). Equal visual weight on a 70/30 split is a real restraint.
- Fix: None needed.

### The player panel is arithmetically honest
- Where: Front-End/src/components/PlayerImpactPanel.js:7-16, PlayerImpactPanel.js:77-82
- What and why: `minute_share * gs36` sums exactly to the team rating shown on the chip
  (PlayerImpactPanel.js:20, PlayerImpactPanel.js:27), and the copy says so. The low-participation
  chip "played 3/5" (PlayerImpactPanel.js:47-50) surfaces the weakest input in the model at the row
  level rather than hiding it.
- Fix: None needed.

### Explanation bars refuse the friendlier, wrong unit
- Where: Front-End/src/components/KeyFactorsPanel.js:4-12, KeyFactorsPanel.js:21-24
- What and why: Bars stay in log-odds because that is the only space in which they reconcile with
  the headline, and the panel renders a warning if the server reports `reconciles: false`
  (KeyFactorsPanel.js:26-31). Choosing the harder unit to preserve the identity is the right call.
- Fix: None needed.

## Urgent (fix now)

### "Strong edge" is applied to a 59.7% pick, and the tier is asymmetric between home and away
- Where: Back-End/api/app.py:71-84, Front-End/src/components/ProbabilitySplitBar.js:5-10,
  ProbabilitySplitBar.js:62-63
- What and why: `_confidence` takes `abs(p - base)` where `p` is always the HOME probability and
  `base` is 0.553. I evaluated the shipped function at the real baseline. The results:
  an away pick at 59.7% (`p_home` 0.403) returns `strong`, while a home pick at 70.2% returns
  `clear`. Two predictions, one 10.5 points less likely than the other, and the weaker one gets the
  stronger word. Worse, a game the model calls dead even (`p_home` 0.500) returns `lean`, so the
  toss-up warning at ProbabilitySplitBar.js:68-72 never fires on an actual coin flip, while a 58.3%
  home pick does fire it. The chip text is just "Strong edge" (ProbabilitySplitBar.js:9) with no
  statement of what the edge is measured against, so the user has no way to decode it. Someone
  filtering for "Strong edge" and betting those games would be systematically pushed toward away
  favourites in the high 50s, which lose four games in ten.
- Fix: Two changes. First, tier on the favoured side's probability so the function is symmetric:
  `pf = max(p, 1 - p)` and `d = pf - max(base, 1 - base)`, then band on `d`. Second, make the label
  self-describing and demote the top band's language. Replace TIER_TEXT at
  ProbabilitySplitBar.js:5-10 with `{ coin_flip: 'Too close to call', lean: 'Slight edge over home
  court', clear: 'Clear edge over home court', strong: 'Large edge over home court' }` and add a
  secondary line under the chip reading "Even the largest edges in this model lose about 3 games in
  10." Change the `coin_flip` trigger at ProbabilitySplitBar.js:68 to fire whenever the favoured
  side is below 0.55 regardless of tier, so a 50/50 game always says so.

### Every prediction states a schedule fact the code does not have
- Where: Back-End/nba/features/state_store.py:88-91, Back-End/api/app.py:196-197,
  Back-End/nba/explain/narrative.py:41-50, Back-End/api/app.py:260-265,
  Front-End/src/hooks/usePrediction.js:46-50
- What and why: The serving state is built with `"rest_c": 2.0` and `"b2b": 0` for every team,
  explicitly as a default because "Next game is unscheduled in this snapshot"
  (state_store.py:88-89). `state_from_dict` is called at app.py:196-197 with no `rest_c` or `b2b`
  argument, so those defaults pass straight through. The front-end request body
  (usePrediction.js:46-50) sends only `homeTeam`, `awayTeam`, and `overrides`, never `gameDate`, so
  nothing in the shipped UI can ever override them. The consequence is that the "Rest and
  back-to-backs" group renders, for every matchup the product can produce, the sentence "Neither
  team is on a back-to-back. Days of rest: X 2, Y 2." (narrative.py:46-50) as flat fact, and the API
  reports `"rest_days": 2, "is_back_to_back": false` in the matchup block (app.py:260-265). Using
  the shipped coefficients and scaler, that group also contributes a constant -0.0333 log-odds on
  every single prediction, so the UI presents a fixed number as a per-matchup factor. A user reading
  "Neither team is on a back-to-back" reasonably concludes the model checked. It did not. This is a
  fabricated statement of fact in the explanation layer, which is precisely the layer the rebuild
  exists to make trustworthy.
- Fix: Add an `assumed_schedule: true` flag to the serving state dict at state_store.py:79-104 and
  carry it into `TeamState`. In `narrative.py:38-50`, when the flag is set, return "No schedule is
  loaded for this matchup, so rest and back-to-backs are assumed neutral for both teams. This factor
  is not telling you anything about tonight." In `app.py:260-265`, replace the literal
  `"rest_days": 2` with `"rest_days": null, "rest_assumed": true`. Either drop the rest group from
  `groups` entirely while the flag is set, or render it visibly greyed with the assumption stated.
  Do not leave a constant masquerading as evidence.

### The headline probability carries no staleness marker, and the notes claim otherwise
- Where: Front-End/src/components/ProbabilitySplitBar.js:29-67,
  Front-End/src/components/ModelHonestyPanel.js:64, docs/REBUILD_NOTES.md:261
- What and why: `state_as_of` in the shipped artifact metadata is `2025-12-07 15:00:00`. Today is
  2026-11-17, so the Elo ratings, rosters, projected minutes, and season-to-date net ratings behind
  every probability are 345 days old, spanning a full offseason of trades, drafts, and free agency.
  The headline bar shows nothing about this. The only surface that states the date is a small
  outlined chip reading "state as of 2025-12-07" (ModelHonestyPanel.js:64), which lives on the third
  tab, behind a default tab index of 0 (App.js:17). Meanwhile docs/REBUILD_NOTES.md:261 asserts
  "Every panel states its as-of date." That is false in code: ProbabilitySplitBar, KeyFactorsPanel,
  and PlayerImpactPanel never render `meta.state_as_of`. A user who picks two teams today gets a
  current-looking number built from last December's rosters with nothing in view to tell them.
- Fix: Compute staleness in days on the server and return it in `meta`. In ProbabilitySplitBar,
  render it immediately under the percentages, not in caption grey, with escalating copy: under 7
  days, "Team state as of {date}."; over 30 days, a MUI `Alert severity="warning"` reading "This
  prediction uses team and roster data from {date}, {n} days ago. Rosters have changed since. Treat
  this as a historical estimate, not a forecast of a game being played now." Correct
  docs/REBUILD_NOTES.md:261 or make it true.

### The frequency phrase returns the same answer for 55% and 65%, and overstates toss-ups
- Where: Back-End/nba/explain/narrative.py:94-99, rendered at
  Front-End/src/components/ProbabilitySplitBar.js:61-67
- What and why: `n = round(p * 10)` on a probability out of 10. I evaluated it: `p_home` of 0.553,
  0.580, 0.620, and 0.650 all produce "the model expects X to win about 6", as does an away
  favourite at 59.7%. One sentence covers a 10-point span. At the low end it overstates by 4.7
  points, and because this phrase renders in the same flex row as the tier chip
  (ProbabilitySplitBar.js:61-67), a 55.3% prediction shows "Coin flip" beside "expects the Lakers to
  win about 6", which reads as 60% and directly contradicts the chip two inches to its left. Python's
  `round` also breaks ties to even, so 0.65 renders 6 and 0.75 renders 8, an inconsistency in the
  same component. The phrase exists to translate a probability into frequency, which is the single
  most effective way to communicate uncertainty, and the rounding destroys it.
- Fix: Change narrative.py:94-99 to report out of 100 and keep one decimal of the underlying number
  out of the sentence: `n = int(round(p * 100))`, returning "If these two played 100 times under
  these conditions, the model expects {side} to win about {n} and lose about {100 - n}." Stating the
  loss count explicitly is the point. Add a unit test pinning the output at 0.553, 0.620, and 0.750.

### README.md names a model that was deleted and an accuracy that was never measured
- Where: README.md:3, README.md:10, against
  Back-End/artifacts/20260908T202607Z_c08071d/metadata.json and Back-End/api/app.py:106
- What and why: README.md:3 describes "a machine learning application that predicts NBA game
  outcomes using XGBoost classification" and README.md:10 advertises "XGBoost classifier with 62%+
  accuracy". The shipped artifact's `model` field is `logistic_l2_C0.05+platt` with 9 features, and
  the measured holdout accuracy is 0.6609. The README also documents directories
  (`models/`, `data_pipeline/`, `saved_models/`) that no longer exist. Within my lens this matters
  for one reason: the README is where a reader goes to judge whether to trust the number, and it
  names the wrong algorithm and a figure 4 points below the real one. Any claim about reliability
  made from this document is unsupported by the code, in both directions.
- Fix: Rewrite README.md:1-12 to describe the shipped model (regularized logistic regression with
  Platt calibration, 9 differential features), quote the holdout numbers that exist in
  `metrics.json` (log loss 0.6176, accuracy 0.6609, Brier 0.2145, ECE 0.0148, AUC 0.7081 on 4,913
  games) alongside the always-home baseline of 0.5530, and state the snapshot date. Delete the stale
  directory tree.

## Should fix

### The market comparison invites the exact wrong inference, and states an unverified band as fact
- Where: Front-End/src/components/ModelHonestyPanel.js:40-45, against
  docs/ARCHITECTURE_PLAN.md:33
- What and why: The panel tells the user "professional betting markets land in the high 60s. This
  model is in a realistic band". Set beside the 66.1% accuracy stat directly above it, the inference
  a reader draws is "this is nearly as good as the book", and therefore "I can bet with it". That
  inference is wrong twice over. First, straight-up accuracy is not the quantity that determines
  whether a wager is profitable, and the gap between 66.1% and the high 60s is the difference
  between losing and winning, not a rounding error. Second, the build spec at
  docs/ARCHITECTURE_PLAN.md:33 is explicit that the market figure is unverified: "I have no odds data
  in this repo to verify that, and I flag it as an expectation band rather than a measurement", and
  the same line instructs "Say that in the UI." The UI dropped the caveat and kept the number. The
  honesty panel is the one place a cautious user goes, and it is where the most encouraging
  unverifiable sentence in the product sits.
- Fix: Replace ModelHonestyPanel.js:40-45 with: "For scale, always picking the home team gets
  {always_home}%. This model has never been scored against a betting line, because this project has
  no odds data. Straight-up accuracy is not what decides whether a bet wins: a book's price already
  includes its margin, and beating that margin requires same-day injury and rest news that exists
  nowhere in this dataset. Do not read this number as an edge over a market." Keep the "treat
  anything claiming much more as broken rather than brilliant" clause, which is good.

### The disclaimer is caption text at the bottom and does not exist until a prediction does
- Where: Front-End/src/App.js:81, App.js:113-117
- What and why: "Predictions are probabilistic, not forecasts of certainty. Even a strong pick loses
  often. Nothing here is betting advice." is good copy in the worst possible position. It is
  `variant="caption"` in `text.secondary`, below a `Divider`, placed after a tab panel that contains
  a 12-row table per team, so on any normal viewport it is well below the fold. It also sits inside
  the `{ready && (` block opened at App.js:81, which means it is absent on the landing screen, absent
  while the first request is in flight, and absent on every error state. The person most in need of
  the sentence is the person who has not yet seen a number, and they never see it.
- Fix: Move it out of the `ready` block to immediately under the header at App.js:59, before the
  team pickers, as `variant="body2"` inside a bordered `Paper` or a MUI `Alert severity="info"` with
  `icon={false}`. Suggested copy at that position: "This is a statistical estimate, not a prediction
  of what will happen. The model is right about 2 times in 3, and its strongest calls still lose
  about 3 times in 10. It is not betting advice and it has never been tested against a betting
  line." Keep a short repeat at the bottom if you like, but the top instance is the one that counts.

### The limitations list is two clicks from the number it qualifies
- Where: Front-End/src/App.js:17, App.js:92-95, App.js:109, Back-End/api/app.py:296-305
- What and why: The API returns four substantive limitations, including the one that matters most to
  anyone acting on the number: "The model sees nothing from today: no trades, no rest decisions, no
  late scratches." (app.py:302-303). They render only inside ModelHonestyPanel (App.js:109), on tab
  index 2, and the default tab is 0 (App.js:17). A user can read a 71% probability, read the full
  factor breakdown, read the player table, and never learn that the model has no injury feed. The
  tab is labelled "Model", which reads as a technical detail panel rather than "here is what this
  number cannot tell you".
- Fix: Surface the single most load-bearing limitation inline with the headline. Add one line under
  the tier chip in ProbabilitySplitBar reading "No injury or lineup news is included. A late scratch
  can outweigh everything below." Rename the tab from "Model" to "Limits" or "How reliable?" at
  App.js:94. Keep the full list on the tab.

### Playoff matchups silently get a regular-season model, and nothing says so
- Where: Back-End/api/app.py:198, Back-End/nba/features/spec.py:61-69,
  Back-End/api/app.py:296-305
- What and why: The API hardcodes `game_class="2"` on every `MatchupContext` (app.py:198), and
  `is_playoff` is not in `CORE_FEATURES` at all (spec.py:40-59), so the flag is unshippable rather
  than merely unused. The spec comment at spec.py:64-66 records the measured size of what is being
  omitted: home win rate is 0.6447 in the playoffs versus 0.6164 in the regular season, a gap of 2.8
  points. The known-gaps list in docs/REBUILD_NOTES.md records that training excludes playoffs. What
  is new here is that the user is never told: the four-item `limitations` array (app.py:296-305)
  does not mention it, nothing in the UI mentions it, and the team picker places no restriction on
  which matchups can be requested. In April through June, a user can pick any two playoff teams and
  receive a number that understates home advantage by a measured 2.8 points with no notice.
- Fix: Add to the `limitations` array at app.py:296-305: "Trained on regular-season games only.
  Home advantage is measurably larger in the playoffs (0.6447 versus 0.6164 in this dataset), so
  playoff and play-in matchups understate the home team by roughly 3 points." If `gameDate` is ever
  wired up from the front-end, derive the game class from it rather than hardcoding "2", and return
  an explicit warning in the response when the class is not regular season.

### The reliability curve is computed, served, and never shown
- Where: Back-End/api/app.py:116, Front-End/src/components/ModelHonestyPanel.js:31-38,
  Back-End/artifacts/20260908T202607Z_c08071d/metrics.json
- What and why: `/api/model` already returns the 10-bin holdout reliability table (app.py:116), and
  the data is good: it shows that in the most populated bin, predicted mean 0.5501 against observed
  0.5813 on 1,003 games, a 3.1-point miss, and in the 0.30 to 0.40 bin predicted 0.3528 against
  observed 0.3198 on 541 games, a 3.3-point miss the other way. The UI reduces all of this to a
  single ECE number of 0.0148 labelled "Calibration err" (ModelHonestyPanel.js:36), which is both
  meaningless to a lay reader and, by being an average, hides that per-bin error reaches three
  points. A user betting the 55 to 60 range is being told the model is well calibrated when in that
  specific range it is reliably conservative.
- Fix: Render the reliability table in ModelHonestyPanel as a small inline SVG (predicted on x,
  observed on y, the diagonal drawn, dot area proportional to `n`), matching the hand-rolled SVG
  approach used elsewhere in the project. Caption it "Where the model has been off: in games it
  called 55%, the home team actually won 58% of the time." Keep the ECE number but relabel it
  "Average calibration gap" and add "per-bin gap reaches 3 points" as its note.

### There is no interval on the headline number, and the headline shows a tenth of a percent
- Where: Front-End/src/components/ProbabilitySplitBar.js:25, ProbabilitySplitBar.js:35,
  ProbabilitySplitBar.js:40, against docs/ARCHITECTURE_PLAN.md:308 and
  docs/ARCHITECTURE_PLAN.md:452
- What and why: `pct` formats to one decimal (ProbabilitySplitBar.js:25) and the result renders in
  `h4` bold at 60px-equivalent weight. "63.4%" claims resolution to a tenth of a point from a model
  whose average calibration gap is 1.5 points and whose worst populated bin is off by 3.1. The build
  spec required a band on this exact bar ("split bar with the 80% band and the FOLD'S OWN
  always-home baseline tick", docs/ARCHITECTURE_PLAN.md:308) and flagged honestly that no source for
  one existed yet (docs/ARCHITECTURE_PLAN.md:452: "a fabricated band would be worse than none given
  that the interval is the honesty backstop"). The baseline tick shipped; the band did not. The known
  gaps list says there is no interval. What is new is that the precision displayed actively works
  against that admission: the one-decimal number is the most confident-looking element on the page.
- Fix: Two steps, in order. Immediately, drop to whole percentages at ProbabilitySplitBar.js:25
  (`(v * 100).toFixed(0)`), which costs nothing and stops implying a tenth-point of resolution.
  Then build the band the spec describes from the empirical spread of holdout outcomes within each
  predicted-probability bin, which `metrics.json` already has the inputs for, and draw it as a
  bracket on the bar. Do not fabricate a parametric interval.

### Nothing in the product acknowledges gambling harm or points anywhere
- Where: absent. Verified by grep for `gambl`, `betting`, `wager`, `sportsbook`, `odds` across
  Back-End/nba, Back-End/api, Back-End/tests, Front-End/src, Front-End/public, and docs. The only
  project hit is Front-End/src/App.js:116 ("Nothing here is betting advice") and
  Front-End/src/components/ModelHonestyPanel.js:43 (the market comparison).
- What and why: The product's single output is a probability on a real sporting event, delivered
  with a confidence tier and a per-player what-if toggle. That is a betting tool in effect whatever
  the stated intent, and the only acknowledgement is five words of caption text. There is no
  responsible-gambling resource, no helpline, and no statement of what the product is for. This is
  cheap to fix and its absence is the clearest harm-avoidance gap in the audit.
- Fix: Add a short block at the foot of ModelHonestyPanel and in the persistent header line
  proposed above: "This tool is built to show how a statistical model reasons about a basketball
  game. It is not built to help you bet, and it has no edge over a betting market. If gambling is
  causing you harm, the National Problem Gambling Helpline is 1-800-522-4700
  (ncpgambling.org/chat)." Confirm the current number and link before shipping rather than copying
  it from this report.

### The entire honesty surface has no test coverage
- Where: Back-End/tests (grep for `confidence`, `tier`, `limitations`, `frequency_phrase`,
  `counter_case` returns zero hits), Front-End/src/App.test.js:4-8
- What and why: 31 backend tests pass and they cover the arithmetic that matters: train/serve
  parity, the log-odds reconciliation identity (test_train_serve_parity.py:125-127), swap symmetry.
  None of them assert anything about the words. Nothing fails if `_confidence` returns `strong` for
  a 52% pick, if the `limitations` array is emptied, or if the counter-case goes missing. On the
  front end, the only test is Create React App boilerplate asserting a "learn react" link
  (App.test.js:4-8) that App.js does not render, so the one guard that could catch a deleted
  disclaimer is itself broken. A future refactor can silently remove every safety element in this
  report and ship green.
- Fix: Add `Back-End/tests/test_responsible_copy.py` asserting: `_confidence` is symmetric under
  `p -> 1 - p` once fixed; `_confidence(0.50, 0.553)` is the toss-up tier; the `limitations` array
  in a `/api/predict` response has at least four entries and mentions injuries; `counter_case` is
  non-empty for every tier; `uncertainty_phrase` returns distinct strings for 0.553 and 0.650. On
  the front end, replace App.test.js with a render test asserting the disclaimer text and the
  baseline label are both in the document.

## Nice to fix

### The tier chip looks identical for "Slight lean" and "Strong edge"
- Where: Front-End/src/components/ProbabilitySplitBar.js:62-63
- What and why: `color={tier === 'coin_flip' ? 'default' : 'primary'}` collapses three of the four
  tiers into one outlined primary chip. Visually, a slight lean and a large edge are the same
  object, so the tier distinction survives only in the word, which users skim. The one tier that
  does get distinct treatment is the only one with a prose warning beneath it already
  (ProbabilitySplitBar.js:68-72), so the differentiation is spent where it is least needed.
- Fix: Map tiers to escalating visual weight: `coin_flip` default outlined, `lean` default filled,
  `clear` primary outlined, `strong` primary filled. Keep the hue constant so this reads as
  intensity, not as good news.

### `edge_over_baseline` borrows betting vocabulary for a quantity that is not an edge
- Where: Back-End/api/app.py:272
- What and why: In betting, "edge" means expected value over a price. Here it means the absolute
  distance from the home-win base rate, which carries no information about whether a wager is
  profitable. The field is in the public API response, the word is in the UI chips
  (ProbabilitySplitBar.js:8-9), and any consumer of this API will reasonably mis-read it. This is a
  naming problem, but naming is the whole mechanism of the harm in this lens.
- Fix: Rename the response field to `distance_from_base_rate` at app.py:272 and keep "edge over home
  court" in the UI label only if the reference is always stated, as proposed under Urgent. Never ship
  a bare "edge".

### The baseline label risks being clipped, and its stroke is a hardcoded dark hex
- Where: Front-End/src/components/ProbabilitySplitBar.js:44-54
- What and why: Inferring from the geometry rather than from a rendered browser, which I did not
  run: the `<text>` baseline label sits at `y="43"` with `fontSize="9"` inside an `svg` of
  `height="44"` within a `Box` of `height: 44`, so the descender and most of the glyph box fall at or
  past the lower edge. The tick line is also `stroke="#111827"`, a hardcoded near-black. If this
  label is clipped or invisible, the best honesty device in the product silently disappears while the
  probability stays. The `<text>` fill is `#6B7280` on a `#F3F4F6` page background (App.css:7), which
  is also thin for 9px type.
- Fix: Raise the `svg`/`Box` height to 56, move the label to `y="50"`, and bump `fontSize` to 10
  with fill `#374151`. Replace the hardcoded stroke with a theme token. Verify in a browser at 375px
  and 1440px width.

### The player "Out" toggle produces an extrapolation with no marker
- Where: Front-End/src/components/PlayerImpactPanel.js:81,
  Back-End/nba/features/state_store.py:108-125, Back-End/api/app.py:185-197
- What and why: Ticking Out flows through the same `RosterState.aggregates` arithmetic as training,
  which is the right design and the docstring says so (state_store.py:110-113). But a user can tick
  out a team's five highest-minute players, pushing `D_talent` and `D_avail` far into the tail of
  the training distribution, and the UI returns a probability in the same bold `h4` with the same
  tier chip and no indication that this scenario resembles nothing the model was fitted on. The copy
  at PlayerImpactPanel.js:81 is just "Tick Out to see the prediction without a player." The response
  does mark the players as `user_marked_out` (app.py:243) but the front end does not use that field
  beyond row opacity.
- Fix: When any override is active, render a persistent chip or `Alert severity="info"` above the
  split bar: "What-if scenario: {n} player(s) marked out by you. This is an extrapolation, not a
  measured matchup, and it gets less reliable the more players you remove." Consider degrading the
  tier to the toss-up presentation once removed minute share exceeds a threshold such as 25%.

### A shared link carries no product identity and no caution
- Where: Front-End/public/index.html:8-11, index.html:27
- What and why: The page title is still "React App" and the meta description is still "Web site
  created using create-react-app". Any link to this app, pasted into a chat where people are
  discussing a game, previews as untitled boilerplate. In a product whose output is bettable, the
  link preview is the first and sometimes only framing a reader gets.
- Fix: Set `<title>NBA Game Predictor</title>` and a description such as "A calibrated statistical
  estimate of NBA game outcomes, with the model's reasoning and its limits shown. Not betting
  advice."

## Improvements to existing systems

### Make the tier a two-part statement rather than a single adjective
- Where: Back-End/api/app.py:71-84, Front-End/src/components/ProbabilitySplitBar.js:5-10,
  ProbabilitySplitBar.js:61-67
- What and why: The current design asks one word to carry a comparison the user has no way to see
  ("edge" over what?). The existing baseline tick already shows the reference graphically, so the
  text can point at it. This costs nothing and removes the main vector by which the tier misleads.
- Fix: Return both parts from `_confidence`: the tier and the signed distance in points. Render as
  "Clear edge, 9 points above home court" beside the chip, replacing the current bare chip. Keep the
  frequency phrase on the line below so a user gets the probability, the comparison, and the
  frequency in three distinct registers.

### Give the honesty panel a "what this means if you are betting" section
- Where: Front-End/src/components/ModelHonestyPanel.js:40-45
- What and why: The panel currently answers "how good is this model" with five metrics and a market
  comparison. The question the user actually has is whether they should act on the number, and the
  honest answer is specific and checkable: a 70% pick in this model loses three times in ten; the
  0.50 to 0.60 band runs 3 points hot; nothing same-day is included; it has never been priced
  against a line. Saying this plainly is more protective than any disclaimer and it is all derivable
  from `metrics.json`, which is already loaded.
- Fix: Add a subsection after the stat row with three bullets generated from the holdout data: the
  realized loss rate in the top predicted bin, the largest per-bin calibration gap with its bin
  range and `n`, and a flat statement that no odds comparison exists. Title it "If you are thinking
  of betting on this".

### Expand the limitations array to cover what the UI implies but does not have
- Where: Back-End/api/app.py:296-305
- What and why: Four good items, but three of the gaps a user would most want are missing: the
  regular-season-only training (see Should fix), the absence of any probability interval, and the
  age of the snapshot in days rather than as a bare timestamp. "Team state is as of 2025-12-07
  15:00:00" (app.py:304) does not read as "345 days ago" to anyone.
- Fix: Add the playoff item, add "This probability has no uncertainty interval. The model reports a
  single number and the true uncertainty around it is not quantified.", and change app.py:304 to
  include the elapsed days computed at request time.

### Put the counter-case where the pick is, not only on the Why tab
- Where: Back-End/nba/explain/narrative.py:74-91, Front-End/src/components/KeyFactorsPanel.js:65-69
- What and why: `counter_case` is the strongest piece of protective copy in the product and it ends
  every time with the right warning about late scratches. It renders at the bottom of the Why tab,
  below six factor blocks, under a heading "The case against" in `text.secondary`. A user who reads
  the headline and stops never sees it.
- Fix: Render `explanation.counter_case` as a one-line summary directly beneath the split bar, with
  the full version staying on the Why tab. The data is already in the same response object the bar
  receives (`prediction.explanation`), so this is a props change.

## New things to add

### A realized track record
- Where: new, alongside Back-End/scripts/refresh_state.py
- What and why: Every claim about reliability in this product is retrospective, measured once on a
  2021 to 2024 holdout. A user has no way to see how the model has done on games since. The most
  honest thing a prediction product can do is log its own predictions before the games are played
  and show the realized Brier and accuracy afterwards. It also closes the gap between "66.1% on a
  2024 holdout" and "what has this thing done lately", which is the question a bettor actually asks.
- Fix: Log every served prediction with its matchup, probability, tier, and `state_as_of` to an
  append-only file. Once results are available, compute realized accuracy and Brier by tier and
  surface them in the honesty panel: "Of the {n} 'large edge' picks this model has made since
  {date}, {k} were correct." Be explicit that until `n` is reasonably large, the number is noise.

### A tier-by-tier realized loss table
- Where: new section in Front-End/src/components/ModelHonestyPanel.js, built from
  `metrics.json` reliability bins
- What and why: The question "if I bet every strong pick, what happens" is answerable today from
  the holdout data, and answering it in the product is the single most effective harm-reduction
  change available. Mapping the four tiers onto the holdout reliability bins gives a concrete
  realized win rate and loss count per tier.
- Fix: Compute, per tier, the holdout win rate of the favoured side and render it as a small table:
  tier, number of holdout games, realized win rate, "lost {k} of every 10". Label it "What each
  label has actually meant".

### A documented stance on betting use
- Where: new, in README.md and surfaced in the UI header
- What and why: The product currently neither embraces nor refuses betting use. It outputs a tiered
  probability with what-if toggles and then says "Nothing here is betting advice" in caption text.
  That ambiguity is where harm lives, because it lets the interface encourage an interpretation the
  copy disclaims. A stated stance makes every subsequent copy decision easy.
- Fix: Write a short "Intended use and non-use" section in README.md and reflect its first sentence
  in the UI header. If the stance is that this is a demonstration of transparent modelling, say so
  and keep the tier language deliberately flat. If the stance is that bettors are a real audience,
  then the line comparison, the interval, and the track record above stop being nice-to-haves.

## Notes for the next review

- The numbers I computed rather than read, so they can be rechecked: tier boundaries were evaluated
  by running the shipped `_confidence` logic at `base = 0.553` (from `metrics.json`
  `holdout.always_home`); the rest-group constant of -0.0333 log-odds comes from
  `coef * (0 - mean) / scale` for `D_rest` and `D_b2b` using
  `Back-End/artifacts/20260908T202607Z_c08071d/metadata.json`; the frequency-phrase collapse was
  evaluated directly from narrative.py:94-99. All three are reproducible in a one-line script.
- I did not open a browser. The baseline-label clipping finding is geometric inference from
  ProbabilitySplitBar.js:44-54 and should be confirmed visually before anyone acts on it. Everything
  else in this report is read from source.
- The two items most likely to regress silently are the top-of-page disclaimer and the tier
  thresholds, because nothing tests either. If the next round finds the disclaimer back in caption
  text at the bottom, that is the missing test, not a relapse of judgement.
- Worth checking next round: whether `gameDate` ever gets wired through from the front end. The
  moment it does, the hardcoded `rest_c = 2.0` / `b2b = 0` defaults at state_store.py:88-91 become
  live again for any request that omits it, so the assumed-schedule flag proposed above should land
  before that wiring, not after.
- I did not audit the `/api/model` or `/api/teams` responses for honesty framing, only `/api/predict`
  and the front end that consumes it. `/api/teams` returns an `elo_rank` (app.py:139-140) that no UI
  currently shows; if it ever surfaces, a bare power ranking will want the same treatment as the
  tier labels.

## Independent verification

An independent skeptic re-opened every cited line and tried to break each urgent claim. Method:
read the cited files, then ran the shipped bundle (`20260908T202607Z_c08071d`) in process through
`load_current`, `state_from_dict`, `build_matchup_vector`, `contributions` and `grouped` over all
870 ordered team pairs, plus direct arithmetic on `_confidence` and `uncertainty_phrase`. Nothing
was written to `data/` or `artifacts/`. The suite was run once as a sanity check: 31 passed.

### Claim 1: "Strong edge" on a 59.7% pick, and the tier is asymmetric

Verdict: Confirmed. Corrected severity: should fix (borderline urgent).

The mechanics are exactly as described and the arithmetic reproduces. `_confidence`
(Back-End/api/app.py:71-84) takes `abs(p - base)` with `p` always the home probability and
`base = holdout.always_home` (app.py:229-230), which is 0.553 in the shipped `metrics.json`
(`holdout.always_home: 0.553`). Computed directly: `p_home = 0.403` gives
`d = 0.15000000000000002`, which clears the `< 0.15` test and returns `strong`, while
`p_home = 0.702` gives `d = 0.14899999999999991` and returns `clear`. `p_home = 0.500` gives
`d = 0.053` and returns `lean`; `p_home = 0.583` gives `d = 0.029999999999999916`, which is below
0.03 in floating point and does return `coin_flip`. Every example in the claim holds, including the
0.583 one that only works because of float representation.

Running all 870 ordered pairs through the shipped bundle makes it worse than the claim states, not
better. 233 away side picks are labelled `strong`, the weakest at a favoured probability of 0.5975.
102 home side picks are labelled `clear`, the strongest at 0.7030. 111 of the away `strong` rows sit
at a lower favoured probability than at least one home `clear` row, so the inversion is not a
boundary curiosity, it is most of the away `strong` population. Two further facts the claim did not
find: no away favoured matchup can ever be labelled `coin_flip`, because `p_home < 0.5` forces
`d >= 0.053`, so the toss-up warning at ProbabilitySplitBar.js:68-72 is structurally unreachable for
away favourites (0 of 870). And 64 matchups labelled `lean` have a favoured probability below 0.52,
which is nearer a true coin flip than the 14 `coin_flip` rows that sit at 0.57 or above.

What I could break: two sub-claims are overstated. First, "no statement of what the edge is measured
against" is only true of the chip itself. The same component draws a labelled baseline tick on the
same axis reading "home-court baseline 55.3%" (ProbabilitySplitBar.js:50-54), and the API returns
`edge_over_baseline` (app.py:272). Second, "a user filtering for strong picks" describes an
affordance that does not ship. App.js:63-65 offers two single select pickers and there is no list,
sort, screen or multi matchup view anywhere in Front-End/src, so no user can enumerate `strong`
picks without manually stepping through 870 dropdown combinations. The harm channel is a mislabelled
adjective next to a correctly stated number, not a recommender pushing anyone anywhere. Both
probabilities render at equal weight in `h4` (ProbabilitySplitBar.js:35, :40), and App.js:112-115
carries a permanently visible caption that already says "Even a strong pick loses often. Nothing
here is betting advice."

One correction to the proposed fix: tiering on `pf = max(p, 1-p)` would discard the deliberate
design documented at app.py:72-76 and ProbabilitySplitBar.js:14-20, which exists so a 58% home pick
does not read as a lock. The defensible repair is to keep the base rate distance as the quantity and
fix the words plus the toss-up trigger, which is the second half of the proposed fix. Kept at should
fix rather than urgent because no wrong probability reaches the user and the number sits directly
above the label, but it is the strongest of the five claims and I could not refute any of its
arithmetic.

### Claim 2: every prediction states a schedule fact the code does not have

Verdict: Confirmed. Corrected severity: should fix.

Verified end to end. Back-End/nba/features/state_store.py:86-90 hardcodes `"rest_c": 2.0` and
`"b2b": 0` with a comment saying the next game is unscheduled. `state_from_dict`
(state_store.py:105-106, :133-134) only departs from those values when passed explicit `rest_c` or
`b2b` arguments, and the four call sites in the API (app.py:190-191, app.py:196-197) pass neither. I
searched for any other caller: there is none under `api/`. So the comment at state_store.py:86
saying "The API overrides this if given one" is itself wrong, and the claim is understated: even a
`gameDate` in the request body would not change rest, because app.py:193-198 feeds `gd` only to
`as_of` and `MatchupContext.game_date`, never to rest. The front end sends no `gameDate` at all
(usePrediction.js:44-51 sends exactly `homeTeam`, `awayTeam`, `overrides`).

Measured across all 870 pairs from the shipped bundle: `home.rest_c` and `away.rest_c` are 2.0 in
every single case, `b2b` is 0 in every case, the `rest_schedule` group renders in all 870
explanations with an identical displayed value of `-0.0361` log odds, and the sentence lead is
"Neither team is on a back-to-back" in 870 of 870. The group is not buried either: it ranks second
of six in 3 matchups, third in 45, fourth in 258, fifth in 402 and sixth in 162, and
KeyFactorsPanel.js:33-61 renders every group's bar and sentence in the default tab. So an invented
input does produce a visible, numerically labelled bar plus a factual sounding sentence on first
load.

Two narrowings. The claim's `-0.0333` is the pre-calibration figure; the value actually shown is
`-0.0361`, because `contributions` scales every term by the Platt slope `a = 1.08359`
(contributions.py:60-67). More substantively, the `rest_days: 2` and `is_back_to_back: false` fields
at app.py:260-265 reach no user surface: a grep for `rest_days`, `is_back_to_back` and `game_date`
across Front-End/src returns nothing. The entire user visible harm runs through the one narrative
sentence (narrative.py:38-50). There is also a partial existing disclosure the claim did not credit:
app.py:302-303 ships the limitation "The model sees nothing from today: no trades, no rest
decisions, no late scratches", rendered at ModelHonestyPanel.js:49-56. It is on the third tab and it
does not say the rest numbers are assumed rather than observed, so it mitigates without curing.
Should fix rather than urgent: the assumption is neutral by construction (a zero differential on
both rest features), it moves the probability by a constant that is identical for every matchup, and
it cannot change which team is favoured.

### Claim 3: no staleness marker on the headline, and the notes claim otherwise

Verdict: Partly. Corrected severity: should fix for the docs line, nice to fix for the UI.

The factual core checks out. The shipped `metadata.json` has `state_as_of: "2025-12-07 15:00:00"`,
and 2025-12-07 to 2026-11-17 is 345 days, so the arithmetic in the claim is right.
ProbabilitySplitBar.js:29-67 renders no date, and a case insensitive grep for "as of", "as_of",
"snapshot" and "stale" across Front-End/src returns exactly one component hit: the chip at
ModelHonestyPanel.js:64. The default tab is 0 (App.js:17) and the honesty panel is tab index 2
(App.js:93, :107). The documentation claim is false as written: docs/REBUILD_NOTES.md:261 says
"Every panel states its as-of date", and three of the four panels do not.

What takes this to Partly. The date is disclosed twice in product, not once: the chip at
ModelHonestyPanel.js:64 and the limitation bullet "Team state is as of 2025-12-07 15:00:00" built at
app.py:304 and rendered at ModelHonestyPanel.js:49-56. The app also never claims to be forecasting a
game being played now: there is no date picker, no schedule and no "tonight" copy anywhere in
Front-End/src, and App.js:112-115 permanently states that predictions are probabilistic and are not
betting advice. So the user is not told a false date, they are not told the date early enough. The
proposed MUI warning Alert with escalating copy is a genuine improvement, but it is an enhancement to
a disclosure that exists, which is not the same thing as a missing disclosure. The one unambiguous
defect here is the sentence at docs/REBUILD_NOTES.md:261, which should be corrected to name the one
panel that carries the date.

### Claim 4: the frequency phrase collapses 55% and 65%, and overstates toss-ups

Verdict: Partly. Corrected severity: nice to fix.

The arithmetic is right. `uncertainty_phrase` (Back-End/nba/explain/narrative.py:94-99) computes
`n = round(p * 10)` on the favoured side's probability, and I evaluated it directly: 0.553, 0.580,
0.600, 0.620, 0.649 and 0.650 all return 6, as does an away favourite at 0.597, while 0.651 returns
7. One sentence does cover roughly a 10 point span. The juxtaposition the claim describes is also
real: at `p_home = 0.553` the tier is `coin_flip`, so "Coin flip" and "win about 6" render in the
same flex row (ProbabilitySplitBar.js:61-67). And no test pins either function: a grep for
`confidence` and `uncertainty_phrase` across Back-End/tests returns nothing, so the proposed unit
test is a real gap.

Why this is overstated rather than confirmed. "The rounding destroys it" is rhetoric: any out of 10
phrasing carries plus or minus 5 points of granularity by construction, so 0.553 rendering as 6 is a
0.47 error in a single digit figure, and the hedge "about" is present. The exact percentage is
displayed immediately above in `h4` to one decimal place (ProbabilitySplitBar.js:35, :40), so the
phrase cannot mislead anyone about the model's actual number, only about its precision. The banker's
rounding sub-claim is correct in isolation (I confirmed `round(0.65*10) == 6` and
`round(0.75*10) == 8`) but is not reachable in practice: the probability is a float out of a logistic
plus Platt calibration, and none of the 870 shipped matchups lands on an exact tenth boundary, so the
tie breaking rule never fires on real output. The move to out of 100 with an explicit loss count is a
good change and I endorse it, but on severity this is a precision and copy defect sitting directly
beneath an exact number, not a wrong answer.

### Claim 5: README names a deleted model and an unmeasured accuracy

Verdict: Partly. Corrected severity: should fix.

Half of this is right and half is factually wrong.

Right: README.md:3 does say "XGBoost classification" and the shipped `metadata.json` has
`model: "logistic_l2_C0.05+platt"` with 9 features, so the README names the wrong algorithm for what
the API actually serves. That is a real defect and worth fixing.

Wrong, in three places. First, the citation: the accuracy line is README.md:11, not README.md:10
(line 10 is the Data Pipeline bullet). There is also a second, uncited and more clearly false
accuracy statement at README.md:115, "Accuracy: ~62% on test set". Second, "a model that was
deleted" is not true. Back-End/models/ComprehensiveGameWinnerModel.py still exists, is git tracked,
and still imports and trains XGBoost (lines 6, 146, 172), and Back-End/saved_models/ still holds
`model.pkl`, `scaler.pkl` and `feature_columns.pkl`. The old model is present in the repo, it is
simply not what `api/app.py` loads. Third, "directories that no longer exist" is false for all three
named: `Back-End/models/`, `Back-End/data_pipeline/` and `Back-End/saved_models/` are all on disk,
and `git ls-files` lists five tracked files under the first two.

The reliability framing also does not hold up in this lens. "62%+ accuracy" at README.md:11 is
satisfied by the measured 0.6609, so that line understates the model rather than overstating it, and
an understated accuracy is the safe direction for a gambling harm reviewer. The claim's phrase
"unsupported in both directions" collapses two different problems: a wrong algorithm name (real) and
a conservative accuracy figure (not a hazard). Kept at should fix because a reader who goes to the
README to judge the model is told the wrong thing about what it is, but downgraded from urgent
because nothing in the README overstates the model's reliability and no deleted artifact is being
advertised.
