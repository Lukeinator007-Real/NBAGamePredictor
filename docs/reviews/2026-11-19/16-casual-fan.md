# Review: 16-casual-fan (new casual NBA fan), round 2

## Grade: 6.5/10 (round 1: 5)

The product is now legible and honest in a way it was not two days ago. I can read the date the
answer applies to without leaving the main card (`Front-End/src/components/ProbabilitySplitBar.js:160-171`),
the strength word no longer fights the percentage above it
(`Back-End/api/app.py:515-541`, `Front-End/src/lib/predictionFields.js:145-150`), every piece of
jargon I complained about has a plain-language definition one click or one Tab stop away
(`Front-End/src/lib/glossary.js:18-102`, `Front-End/src/components/Explain.js:19-93`), and the
single best new thing on the page answers the exact question I ended round 1 asking: "of the 969
past games this model put between 60% and 70%, the home team won 65% of them"
(`Front-End/src/components/BucketCheck.js:47-60`, numbers verified against
`Back-End/artifacts/20261118T162425Z_c08071d/probability_intervals.json`). The browser tab says
"NBA Game Predictor" (`Front-End/public/index.html:16`). I can copy the pick as text and send it
to a friend with the caveats attached (`Front-End/src/lib/shareText.js:44-114`). The README now
describes the app that ships (`README.md:6-34`).

It does not go higher than 6.5 for three reasons, and only one of them is "work not done yet".

First, the fix for the finding I ranked top of my "raise this by 1" list is dead code. The verdict
card reads the win-loss record as a string (`ProbabilitySplitBar.js:108-111`); the server sends it
as an object, `{"w": 15, "l": 9}` (`Back-End/nba/features/state_store.py:499`, passed straight
through at `Back-End/api/app.py:1100`). I confirmed it against the running service: the record
block never renders for any matchup. The test fixture that is supposed to be "a frozen, trimmed
copy of a real /api/predict response" has `record: '15-6'` (`Front-End/src/lib/samplePrediction.js:24`),
so 224 front-end tests pass over a payload shape the server does not produce, and no test asserts
the record renders at all.

Second, the chip that was fixed has grown a new version of the same defect. For New York at home
against Denver the model says 50.0 percent, both numbers print as 50%, the server deliberately
ships the label with no team attached (`Back-End/api/app.py:541`), and the front end appends the
team anyway (`ProbabilitySplitBar.js:210-213`), so the card reads "Toss-up: New York Knicks". A
dead heat with a named favourite is the same thing I marked urgent in round 1, pointed the other
way.

Third, the job the product is named for is still out of reach and the landing screen still does not
say so. There is no schedule route (`Back-End/api/app.py:973-1926` lists eight routes and none is a
schedule), the first screen is still two dropdowns and a grey box (`Front-End/src/App.js:259-265`),
and the "What this is" block that now greets every visitor carries no date at all
(`Front-End/src/components/WhatThisIs.js:33-53`), even though the app has already fetched
`state_as_of` from `/api/model` by the time it paints (`Front-End/src/hooks/useModelInfo.js:89`).
So I still have to pick two teams before anything tells me the answer is for 7 December 2025.

### What would raise this by 1 (to 7.5)

- Fix `recordOf` in `ProbabilitySplitBar.js:108-111` to accept `{w, l}`, and add one test that
  asserts the record appears, using a fixture taken from the live payload rather than the current
  hand-written string.
- Stop naming a favourite in a toss-up: render `probability.pick_strength.text`
  (`Back-End/api/app.py:541`) instead of rebuilding the chip label in the component.
- Put the snapshot date and one sentence about it in `WhatThisIs.js`, from
  `payloads[0].state_as_of`, so the landing screen says "team and roster data stops on 7 December
  2025, so this cannot tell you about tonight" before I pick anything.
- Cut the verdict card's caveat prose from five blocks to two. It currently carries about 130 words
  of hedging under the percentages, on top of about 95 words above the picker.

### What would raise this by 3 (to 9.5)

- A schedule source and a "tonight's games" landing screen, with current data. This is still the
  whole gap between a tool a fan opens daily and a demo.
- Make plain strength words the default unit in the Why tab and move the signed log-odds behind the
  existing "Show as table" switch (`Front-End/src/components/KeyFactorsPanel.js:111-146`). The
  definitions are excellent now; the unit on screen is still log-odds.
- Populate the by-tier segment of the backtest record. The panel that would answer "when it says
  Strong, how often is it right" is written and tested (`Front-End/src/components/TrackRecordPanel.js:134-176`)
  and renders nothing, because the shipped artifact has `by_tier.available: false`.

## Round 1 findings, re-checked

### Urgent

| Finding | Verdict | Evidence |
|---|---|---|
| Answer is eleven months old and the main screen never says so (narrowed by the skeptic to a prominence problem, should-fix) | **Fixed** | `ProbabilitySplitBar.js:160-171` renders "Prediction for Dec 7, 2025. Team and roster data is from Dec 7, 2025, 347 days ago. Trades, injuries and current form since then are not included." in the caution colour at weight 600, on the verdict card, above the bar. `predictionFields.js:41-55` computes the day count and sets the 14-day threshold. `PlayerImpactPanel.js:202-203` dates the roster blurb. Verified `state_as_of` is still `2025-12-07 15:00:00` from the live `/api/predict` response. The copy is almost word for word what I asked for. |
| Chip calls a 58-42 split a coin flip (narrowed to should-fix) | **Fixed, with one new defect, see Regressions** | `Back-End/api/app.py:515-541` now bands on the favoured side's own probability (0.55 / 0.60 / 0.68) and reports distance from the base rate as a bare number with no adjective. `app.py:552-561` is the number-only block. `ProbabilitySplitBar.js:214-217` prints "12.1 points from the home-court baseline" as a separate chip. The toss-up sentence is gated on `probability.is_toss_up`, which is `abs(p - 0.5) < 0.03` (`app.py:522`, `app.py:1362`), so 58-42 can no longer be called a toss-up. I probed 132 real matchups and found no case where the word fought the number. |
| README describes a different app (narrowed to should-fix) | **Fixed** | `README.md:6-9` names the L2 logistic with Platt on 9 features. `README.md:20-34` reads the shipped bundle's own metrics table, 0.6609 accuracy, 0.6173 log loss, 0.0120 ECE, against always-home 0.5530, and I confirmed each against the live `/api/predict` meta block. `grep -ni xgboost README.md` returns nothing. One small new drift, see Nice to fix. |

### Should fix

| Finding | Verdict | Evidence |
|---|---|---|
| "Log-odds" is the only vocabulary the Why tab offers | **Partly** | The definition gap is closed: `KeyFactorsPanel.js:95-102` puts log-odds, Elo and Game Score as keyboard-reachable popovers, and `glossary.js:27-35` explains log-odds with a worked example and says why the app cannot use percentages. But the fix I asked for, demoting the number to a strength word by default, did not happen: `KeyFactorsPanel.js:77` and `:85` still say "log-odds" in the first screen of body copy, the axis is still ticked at -1 to +1 log-odds (`:155-163`), and `:208` still prints `+0.257` beside every factor name. The visible count of the phrase is unchanged from round 1. |
| "Elo" and "GS/36" used as if I know them | **Partly** | Both are defined now (`glossary.js:19-26`, `:36-43`, with calibration clauses: "about 75 Elo points is worth roughly 2.5 points a game", "a steady starter is around 12 to 16"). `PlayerImpactPanel.js:117-119` wraps the GS/36 column header. But the user-facing group labels were not renamed: the live payload still returns "Team strength (Elo)", "Minutes-weighted player quality", "Season-to-date efficiency" and "Rotation depth and shape" (`Back-End/nba/explain/contributions.py`, confirmed from the running service). |
| Front end throws away record and Elo | **Open, and now worse than Open** | The code exists and cannot work: `ProbabilitySplitBar.js:108-111` requires `typeof r === 'string'`, the server sends `{"w": 15, "l": 9}`. See Regressions. Elo is still rendered nowhere in `Front-End/src` outside the glossary entry. `/api/teams` and its Elo rank are still never fetched (`useModelInfo.js:8` lists it as a known route and never calls it), and the picker menu items still show the full name only (`TeamPicker.js:66-70`). |
| Trust content hidden behind the tab I would never tap | **Partly** | The tab is renamed: `App.js:35` is now `['Why', 'Players', 'How reliable?']`, with the reason written down at `:27-34`. The panel heading is "How good is this model?" (`ModelHonestyPanel.js:72`) and every stat carries a plain-language popover and a useful note, including a worst-range ECE note built from the live bins (`:48-54`). But the structural half of the fix is not done: all five statistics are still at equal visual weight in one `variant="h6"` row (`:87-99`), accuracy is not larger than AUC, and nothing is collapsed. |
| Switching one team silently deletes my work on the other | **Fixed** | `App.js:143-150` clears only the side that changed, and announces it: `OVERRIDES_CLEARED` at `:37-38` is shown on screen at `:233-237` and in a polite live region at `:216`. |
| The away team gets no label inside the bar it owns | **Fixed** | `ProbabilitySplitBar.js:36-51` renders a `TeamCode` plate per side, with `onFillLabel` guaranteeing 4.5:1 on either theme, placed at `:133-135` and `:153-155`. The reason the codes moved out of the bar is written down at `:29-34` and is better than my suggestion. Note the logos I asked for are gone on purpose (`TeamPicker.js:27-34`); the code on the brand colour identifies the team adequately. |

### Nice to fix

| Finding | Verdict | Evidence |
|---|---|---|
| Browser tab says "React App" | **Fixed** | `Front-End/public/index.html:16` title is "NBA Game Predictor", `:10-13` is a real description, `manifest.json` is "Game Predictor" / "NBA Game Predictor" with a real icon, and `Front-End/public/assets/app-mark.svg` is the app's own mark carrying no league artwork. |
| Baseline label is 9px grey and explains nothing | **Partly** | `ProbabilitySplitBar.js:187-189` is now `fontSize="0.7em"` (about 11px) in `ink.mutedInk` (7.4:1 on the light theme per `theme.js:95`), and the wording is backed up by a full-size sentence that everyone can read at `:262-267`: "Always picking the home team wins 55.3% of the time, marked by the dashed line on the bar." The in-chart caption still says "home-court baseline", and the collision I inferred is unchanged: the baseline tick at `:183-186` and the split separator at `:197-200` are both 5px haloed strokes drawn at nearly the same x whenever the probability is near 55.3 percent. |
| "rating 12.34" with no units and no scale | **Fixed** | `PlayerImpactPanel.js:72-82` renders "rating 12.10 against 12.92" with a matching aria-label, and the reason is written at `:69-71`. |
| "played 3/5" reconstructed from a rate | **Fixed** | `PlayerImpactPanel.js:143-150` prints "played 86% of recent games", and the window text comes from the server when it sends one (`predictionFields.js:215-221`), falling back to "recent games" rather than inventing a 5. The live payload sends no window, so "recent games" is what shows, which is the honest branch. |
| Failure message talks to a developer | **Partly** | The retry button I asked for exists and is wired to the hook's `refetch` (`App.js:249-253`, `usePrediction.js:145`), and an unreadable reply is now distinguished from no reply (`usePrediction.js:112-115`). But the copy still talks to a developer, and now prints a URL at me: "Could not reach the prediction service at http://localhost:5000. Check that the backend is running and that it allows requests from this page." (`usePrediction.js:123-124`). |
| The first screen is a dead grey box | **Open** | `App.js:259-265` is still one line of grey text in an outlined `Paper` with two empty dropdowns above it. No preloaded example matchup, no suggested matchups. The URL can now carry a matchup (`lib/urlState.js:59-79`), which helps a shared link but not a first visit. |
| Bar ends double-round on lopsided games | **Open, cosmetic** | `ProbabilitySplitBar.js:175-176` still draws the away rect full width with `rx="4"` and the home rect over it from the same origin with `rx="4"`. The outline rect at `:203-204` now sits on top and masks most of it. Still unobserved; still needs a screenshot before anyone spends time on it. |

### Improvements to existing systems

| Finding | Verdict | Evidence |
|---|---|---|
| Lead the verdict with a sentence, not two percentages | **Open** | `ProbabilitySplitBar.js:115-157` still reads Home, name, percentage, then Away, name, percentage. The frequency phrase is at `:255-257`, below the bar and below both chips. |
| Say out loud how often the model is right, next to the pick | **Partly** | The sentence exists in the copied text ("The model called 66.1% of games it had never seen correctly. Always picking the home team gets 55.3%.", `shareText.js:102-108`) but not on screen. The card shows the always-home rate (`ProbabilitySplitBar.js:262-267`) and never the model's own accuracy, so the one comparison a fan can act on is still only on the third tab. |
| Make the tier chip say who, and compared to what | **Fixed** | `ProbabilitySplitBar.js:209-217` renders "Clear: Boston Celtics" plus "12.1 points from the home-court baseline". Exactly what I asked for, and it is the change that fixes my worst round-1 complaint. |
| Rework the Players tab for someone who just wants the names | **Open** | `PlayerImpactPanel.js:112-174` is still two side-by-side tables, up to twelve rows each, with Player, Proj min, GS/36, Rating points and Out. No top-five default, no share bar, no "show all" toggle. The header is plainer and the GS/36 column is now explained, but the shape is unchanged. |
| Make the "what if he sits" result visible without scrolling back up | **Partly** | A standing notice now appears whenever an override is active (`App.js:289-291`, text at `lib/overrides.js:35-38`) and a per-side reset exists (`PlayerImpactPanel.js:100-102`), both of which I asked for. But the notice carries no delta, and it renders above the verdict card, which is above the tab strip, so from the Players tab the thing that changed is still off screen. |
| Add a one-tap swap for home and away | **Fixed** | `App.js:155-160` swaps the codes and carries each side's out-list with its team; the button is in the "vs" slot at `:226-229` and the change is announced at `:159`. |

### New things to add

| Finding | Verdict | Evidence |
|---|---|---|
| Tonight's games on the landing screen | **Open** | No schedule route exists; `grep -n "@app.route" Back-End/api/app.py` returns health, model, teams, predict, predict/batch, track-record, coverage and root. The serving state's own `schedule_known` is `false` for every team (`Back-End/artifacts/20261118T162425Z_c08071d/team_state.json`), which the UI now says out loud (`KeyFactorsPanel.js:9-11`). Honest, and still the biggest gap. |
| Tap-to-explain on every piece of jargon | **Fixed** | `Front-End/src/components/Explain.js` is a real button with a popover, keyboard reachable, Escape to close, and it renders its own text with no control when the term is unknown (`:22`). `glossary.js` covers Elo, log-odds, Game Score, accuracy, log loss, Brier, calibration gap, AUC, backtest and holdout, with the no-circular-definitions and worked-example rules written down at `:10-16`. This is better than the thing I asked for. |
| A visible, honest track record | **Partly** | `TrackRecordPanel.js` exists, is reached through `ModelHonestyPanel.js:132-137`, and the live `/api/track-record` route answers 200 with 4,913 games at 66.09 percent against always-home 55.30, plus a very clear "this is a backtest, not a live record" block (`TrackRecordPanel.js:83-106`). But the two parts I actually asked for are not populated in the shipped bundle: `by_tier.available` is `false` and `biggest_misses.available` is `false`, both with the reason "this segment was rebuilt from the aggregates in metrics.json, which hold no per-game probability, outcome, team or date". So the "when it said this, how often was it right" table (`:134-176`) and the misses table (`:178-219`) render nothing. The reliability curve and `BucketCheck` cover the calibration half well. |
| A shareable verdict card | **Fixed** | `CopySummaryButton.js` with a clipboard-refusal fallback that selects the text for me (`:79-100`), and `shareText.js:44-114` builds a summary that cannot be more confident than the page: the date, the staleness, the assumed rest, the what-if, the top two factors, the accuracy and the baseline all travel with the numbers. |
| "Closest game tonight" and "biggest mismatch tonight" | **Open** | Depends on the schedule that does not exist. |

## Regressions

### The win-loss record block cannot render, for any matchup

- Where: `Front-End/src/components/ProbabilitySplitBar.js:108-111`, against
  `Back-End/nba/features/state_store.py:499` and `Back-End/api/app.py:1100`
- What and why: `recordOf` returns `null` unless the field is a string. The server builds it as
  `{"w": wins, "l": losses}` and passes it through untouched, so a live response carries
  `"record": {"l": 9, "w": 15}`. I confirmed this against the running service for Boston against
  Miami. The two numbers a fan looks at before anything else, which I put at the top of my
  "raise this by 1" list in round 1, were implemented, reviewed, merged and never appear on screen.
  The reason it survived four batches is that the test fixture lies: `Front-End/src/lib/samplePrediction.js:24`
  and `:29` carry `record: '15-6'` and `record: '13-8'` under a comment at `:1-7` that says
  "Keep the field names identical to the server's: that is the whole point of having it". The same
  fixture also sends `rest_days: 2.0` and `is_back_to_back: false` where the live server sends
  `null`, `null` and `rest_assumed: true`, and quotes the pre-refit holdout numbers (log loss
  0.6176, ECE 0.0148) rather than the shipped ones (0.6173, 0.0120). No test anywhere asserts the
  record renders.
- Fix: accept the object form in `recordOf`, formatting `w-l`; correct the three stale blocks in
  `samplePrediction.js` from one live `/api/predict` response; add one assertion that the record
  text appears on the card. Then reword "15-6 this season": the record is as of 7 December 2025,
  and "this season" reads as the current one.

### The chip now names a favourite in a dead heat

- Where: `Front-End/src/components/ProbabilitySplitBar.js:209-213`, ignoring
  `Back-End/api/app.py:541`; the same mistake in `Front-End/src/lib/shareText.js:67`
- What and why: the server computes the chip text itself and deliberately drops the team name for a
  toss-up: `"text": label if tier == "toss_up" else label + ": " + team`. Nothing in
  `Front-End/src` reads `pick_strength.text`; the component rebuilds the label as
  `${v.word}: ${v.favouredName}` unconditionally. I probed the live service across 132 matchups:
  New York at home against Denver returns `p_home = 0.5004` with `pick_strength.text` of
  "Toss-up". The card therefore reads 50% against 50%, with a chip saying "Toss-up: New York
  Knicks", a line saying "the model expects New York Knicks to win about 5", and another saying
  "This is close to an even split". Five of the six nearest matchups I found are in the same state.
  This is the round-1 urgent finding reborn: a label asserting something the number above it does
  not support. It also propagates into the text people paste into a chat.
- Fix: render `probability.pick_strength.text` when it is present, and keep the locally built
  string only as the fallback for a server that does not send it. The data is already in the
  payload and already correct.

### The verdict card is now a wall of hedges

- Where: `Front-End/src/components/WhatThisIs.js:33-53` plus
  `Front-End/src/components/ProbabilitySplitBar.js:160-171`, `:220-222`, `:255-267`, and
  `Front-End/src/components/BucketCheck.js:47-60`
- What and why: in round 1 the card was two percentages, a bar, a chip and one sentence I
  understood. Today, before I reach the tabs, I read about 95 words in the "What this is" alert
  (including a gambling helpline) and then about 130 more under the percentages, in five separate
  blocks: the date and staleness line, a bold no-injury-news line, the frequency sentence, the
  always-home sentence, and two paragraphs of bucket history. Every one of them is true and I
  argued for several of them. Stacked, they read as a product apologising for itself, and the
  effect on me is the opposite of the intent: I start skimming, which means I skim the staleness
  line too. The no-injury-news claim alone is made four times in the app: `WhatThisIs.js:38`,
  `ProbabilitySplitBar.js:24-25`, the counter case at `Back-End/nba/explain/narrative.py:201-203`,
  and two of the six limitation bullets at `Back-End/api/app.py:1300-1310`.
- Fix: say it once, where it matters most, and group the rest. Keep the date line and the no-news
  line on the card; move the always-home sentence next to the baseline chip it describes; put the
  bucket paragraphs behind a one-line summary with a disclosure control. Drop the duplicate from
  `WhatThisIs.js`, which already has the harder job of saying what the product is.

### "A late scratch can outweigh everything below it" points at nothing

- Where: `Front-End/src/components/ProbabilitySplitBar.js:24-25`, rendered at `:220-222`
- What and why: the sentence was lifted from the counter case, where it sits under a list of
  factors and "everything above" made sense (`Back-End/nba/explain/narrative.py:201-203`). On the
  verdict card the only things below it are the frequency sentence, the baseline sentence and the
  bucket history. There is no factor list on this card at all; it is on another tab. So the
  sentence tells me a scratch can outweigh three caveats.
- Fix: "A late scratch can outweigh every factor on the Why tab", or drop the second clause.

## What I looked at

I read the whole front end as it stands: `Front-End/src/App.js`, `Front-End/src/theme.js`,
`Front-End/src/App.css`, every component in `Front-End/src/components/` (`ProbabilitySplitBar`,
`KeyFactorsPanel`, `PlayerImpactPanel`, `ModelHonestyPanel`, `TrackRecordPanel`, `BucketCheck`,
`CopySummaryButton`, `WhatThisIs`, `Explain`, `TeamPicker`, `ErrorBoundary`, `ReliabilityCurve`),
and the libraries that decide what words reach the screen: `lib/predictionFields.js`,
`lib/glossary.js`, `lib/overrides.js`, `lib/shareText.js`, `lib/urlState.js`, `lib/coverage.js`,
`lib/trackRecord.js`, `lib/teamColors.js`, `lib/samplePrediction.js`, `hooks/usePrediction.js` and
`hooks/useModelInfo.js`. I read `Front-End/public/index.html`, `manifest.json` and
`public/assets/app-mark.svg`, and the first 115 lines of `README.md`.

On the server side I read the response builder and the two blocks that produce the chip
(`Back-End/api/app.py:500-561`, `:1097-1110`, `:1130-1200`, `:1290-1410`), the record source
(`Back-End/nba/features/state_store.py:470-510`, `:750-780`) and the counter-case template
(`Back-End/nba/explain/narrative.py:194-203`).

I did not read this one off the page. I ran the Flask app's own test client against the live bundle
and read real payloads: `/api/predict` for Boston against Miami, `/api/teams`, `/api/model`,
`/api/coverage` and `/api/track-record`, plus a sweep of 132 matchups to find the nearest thing to
a 50-50 game. That is how the record defect and the toss-up chip were confirmed rather than
inferred. I also read the shipped bundle's `team_state.json`, `track_record.json` and
`probability_intervals.json` directly.

I ran both suites as permitted. Backend: 532 passed, 5 skipped in 360 seconds, every skip gated on
a pickled bundle that is not in git. Front end: 18 suites, 224 tests, all passing, with one
`act()` warning from `hooks/useModelInfo.js:84`.

I did not open the app in a browser, so the two things I marked inferred in round 1 are still
inferred, and I have not seen the card at 375px. I did not judge the model maths, the training
code, security or performance. Everything here is what a person who has never heard of a Brier
score sees.

## Strengths

### The bucket sentence is the best thing anyone added between the rounds

- Where: `Front-End/src/components/BucketCheck.js:47-60`, data from
  `Back-End/artifacts/20261118T162425Z_c08071d/probability_intervals.json`
- What and why: "Of the 969 past games this model put between 60% and 70%, the home team won 65% of
  them. Season by season, the 4 seasons in that set ran from 62% to 68%." That is the single
  sentence I asked for at the end of round 1, it sits directly under the number it qualifies, and
  the follow-up paragraph at `:56-60` refuses to let me read it as a range for tonight. I checked
  the arithmetic against the artifact's own buckets and it holds.
- Fix: none. Shorten the second paragraph if anything is cut from this card.

### The strength word can no longer fight the number

- Where: `Back-End/api/app.py:515-541` and `:552-561`, rendered at `ProbabilitySplitBar.js:209-217`
- What and why: the two ideas I said were tangled are now separate quantities with separate
  renderings, the adjective is monotone in the favoured side's probability by construction, the
  distance from the base rate is a number with no adjective, and the reason is written into the
  code at `app.py:506-513`. The chip names the team. I could not break it across 132 matchups
  except at an exact dead heat, which is the regression above.
- Fix: none beyond reading the server's own `text` field.

### The glossary does what I asked for and more

- Where: `Front-End/src/components/Explain.js:19-93`, `Front-End/src/lib/glossary.js:18-102`
- What and why: a real button rather than a tooltip, so a phone and a keyboard both reach it; two
  sentences and a concrete example per term; a rule written down that no term is explained using
  another term from the table; and no build-specific numbers baked in so nothing goes stale. The
  AUC entry ("0.70 means it puts the right side higher about 7 times in 10. It says nothing about
  whether the percentages themselves are honest") taught me something.
- Fix: none. Extend it, see New things to add.

### The what-if feature is now safe to play with

- Where: `Front-End/src/lib/overrides.js:16-38`, `Front-End/src/App.js:115-150`,
  `Front-End/src/components/PlayerImpactPanel.js:85-108`
- What and why: the overrides survive a change to the other team, each side can be reset, a
  marked-out player stays removable as a chip even after his row disappears from the top twelve,
  and the four-per-side cap explains itself on screen instead of a checkbox quietly stopping.
  "What if their best guy sits" was the reason I wanted to come back, and it no longer loses my
  work.
- Fix: none. Add the delta, see Should fix.

### The copy-as-text summary cannot be more confident than the page

- Where: `Front-End/src/lib/shareText.js:44-114`
- What and why: it carries the staleness, the assumed rest, the what-if, the top two factors, the
  accuracy and the baseline, plus the link. A screenshot crops exactly those. The rule is stated at
  `:8-14` and the code honours it.
- Fix: none, once the toss-up label is fixed at `:67`.

### The backtest panel refuses to pretend it is a live record

- Where: `Front-End/src/components/TrackRecordPanel.js:83-106`
- What and why: "Nothing here was published before tipoff and nobody waited to find out, so this
  shows what the model would have said, not what it did say." I have never seen a prediction
  product say that about its own track record. It is the sentence that made me trust the rest of
  the numbers on the page.
- Fix: none to the words. Populate the tables it is written for.

## Urgent (fix now)

### The win-loss record never renders

- Where: `Front-End/src/components/ProbabilitySplitBar.js:108-111`
- Why it matters: it is the first context a fan asks for after a percentage, it was my top
  round-1 ask, it is in the payload, the UI code to show it exists, and a type mismatch means no
  user has ever seen it. A fix that silently does nothing is worse than an open finding, because
  it is marked done.
- Fix: as in Regressions. Read `{w, l}` as well as a string, correct the fixture from a live
  payload, and add the one assertion.

### The chip crowns a favourite at 50.0 against 50.0

- Where: `Front-End/src/components/ProbabilitySplitBar.js:209-213` and
  `Front-End/src/lib/shareText.js:67`
- Why it matters: this is the defect class the whole first batch existed to remove, and it is back
  on the same chip. A reader who sees "Toss-up: New York Knicks" above two identical percentages
  concludes the app is broken, which is exactly what I wrote in round 1.
- Fix: render `probability.pick_strength.text`.

## Should fix

### The landing screen never says the data stops a year ago

- Where: `Front-End/src/components/WhatThisIs.js:33-53`, `Front-End/src/App.js:218`,
  `Front-End/src/hooks/useModelInfo.js:89`
- Why it matters: the staleness disclosure is now excellent, and it is all downstream of picking
  two teams. A visitor who opens the app to find out about tonight reads "A statistical estimate of
  who wins a basketball game" and two dropdowns. The date is already in hand: `/api/model` is
  fetched on mount and returns `state_as_of`, and `App.js:100` already holds that payload.
- Fix: add one line to `WhatThisIs` from `payloads[0].state_as_of`, in the same words the card
  uses: "Team and roster data stops on 7 December 2025, 347 days ago, so this cannot tell you about
  tonight's games." Render it in the caution colour when the age is past `STALE_AFTER_DAYS`.

### The Why tab's unit is still log-odds

- Where: `Front-End/src/components/KeyFactorsPanel.js:77`, `:85`, `:155-163`, `:205-209`
- Why it matters: the definitions closed the comprehension gap, but the default presentation still
  asks me to read a signed three-decimal number on a scale from minus one to plus one. The
  mechanism to fix it is already in the component: there is a "Show as table" switch at `:111-114`
  and the bar width is already a fraction of a fixed domain at `:189`.
- Fix: default the figure beside each factor name to a strength word driven by that fraction
  ("small push to Boston", "big push to Boston"), move the signed numbers and the log-odds axis
  into the existing table view, and keep the reconciliation guarantee stated there.

### The factor labels are still the model's names, not a fan's

- Where: the live `/api/predict` explanation groups, built in
  `Back-End/nba/explain/contributions.py`
- Why it matters: "Minutes-weighted player quality", "Season-to-date efficiency" and "Rotation
  depth and shape" are the first words on each bar. The glossary rescues Elo and Game Score; it
  does not rescue the labels, and two more undefined phrases now reach the screen inside the
  sentences: "per 100 possessions" and "concentration 0.102"
  (`Back-End/nba/explain/narrative.py:168`).
- Fix: rename the user-facing labels to "Team strength", "Player quality", "Recent form", "Rest and
  schedule", "Who is available" and "Rotation depth", keep the technical name in the `Explain`
  popover, and add glossary entries for net rating per 100 possessions and for rotation
  concentration.

### A bar can favour one team while the number in its own sentence favours the other

- Where: the `player_talent` group in the live payload, template at
  `Back-End/nba/explain/narrative.py` (minutes-weighted quality sentence)
- Why it matters: for Boston against Miami the bar is +0.041, drawn in Boston's colour and
  labelled "Minutes-weighted player quality", and the sentence under it opens "Boston Celtics'
  projected rotation grades 12.1 against Miami Heat's 12.9 ... a 0.82-point edge to Miami Heat"
  before reversing on career plus-minus. The sentence does explain the combination, but I read the
  bar, the label and the first clause, and those three disagree. This is the same confusion the
  tier chip used to cause.
- Fix: either split the group into two bars, or lead the sentence with the direction the bar shows
  and put the component figures second.

### No delta when a player is marked out

- Where: `Front-End/src/App.js:289-291`, `Front-End/src/components/PlayerImpactPanel.js:85-108`
- Why it matters: the reason to tick the box is to see the number move, and the number is above the
  tab strip. The standing notice tells me a what-if is active but not what it did.
- Fix: keep the previous payload's probability in `App.js` and show "Boston 67% to 62% with these
  players out" in the notice at `:290` and at the top of the Players tab.

### The gambling helpline is the first thing on the page

- Where: `Front-End/src/components/WhatThisIs.js:33-53`, placed at `Front-End/src/App.js:218`
- Why it matters: I understand why it is there and I am not asking for it to be removed. But as the
  opening content, above the pickers, before I have seen a single number, it tells a casual reader
  that this is a betting product, which the rest of the app works hard to deny. It also pushes the
  actual product below the fold on a phone.
- Fix: keep the "What this is" paragraph at the top and move the helpline block to the persistent
  footer beside the existing disclaimer at `App.js:333-336`, where it is still on every screen and
  is not the first impression.

## Nice to fix

### README advertises two track-record segments the bundle does not serve

- Where: `README.md:96`, against `Back-End/artifacts/20261118T162425Z_c08071d/track_record.json`
- Why it matters: the line reads "the backtest record: accuracy by strength label, and the biggest
  misses". In the shipped bundle both are `available: false`, so a reader following the README finds
  neither. This is a smaller version of the round-1 README finding, so it is worth catching before
  it grows back.
- Fix: say the record ships overall and per-season figures, and that the per-game segments require
  a training run that emits the per-game ledger, which is what the artifact's own `reason` field
  already explains.

### "team strength (elo)" in the case against

- Where: `Back-End/nba/explain/narrative.py:194`
- Why it matters: the labels are lower-cased wholesale for the sentence, so the counter case reads
  "minutes-weighted player quality, team strength (elo) and projected availability all point the
  other way". A lower-case "elo" in a sentence directly under a bar titled "Team strength (Elo)"
  looks like a typo and makes the panel feel unproofed.
- Fix: lower-case only the first character of each label, or keep a short display form per group.

### The error message prints a localhost URL at me

- Where: `Front-End/src/hooks/usePrediction.js:123-124`
- Why it matters: "Could not reach the prediction service at http://localhost:5000. Check that the
  backend is running and that it allows requests from this page." I do not know what a backend is
  and I cannot act on a CORS hint. The retry button next to it is the only part I can use.
- Fix: show "Predictions are unavailable right now. Try again in a moment." and log the URL and the
  CORS hint to the console, where the person who needs them will look.

### The Players tab is still a spreadsheet

- Where: `Front-End/src/components/PlayerImpactPanel.js:112-174`
- Why it matters: two tables, up to twelve rows each, four numeric columns. I want the three or
  four names that matter and the Out checkbox.
- Fix: default to the top five per side as a labelled share bar with one figure each, and put the
  full table behind the "show all" toggle this panel does not yet have.

### The baseline tick and the split separator collide near the base rate

- Where: `Front-End/src/components/ProbabilitySplitBar.js:183-186` and `:197-200`
- Why it matters: both are 5px haloed strokes. When the probability is near 55.3 percent they are
  drawn within a pixel or two of each other, and the one thing the dashed line exists to show
  becomes indistinguishable from the fill boundary. Still inferred from the geometry, not observed.
- Fix: offset the baseline tick vertically so it extends above and below the bar while the
  separator stays inside it, and confirm with a screenshot at 375px.

### The verdict still leads with two percentages

- Where: `Front-End/src/components/ProbabilitySplitBar.js:115-157` and `:255-257`
- Why it matters: the sentence I understand is the last thing I reach. I raised this in round 1 and
  it is unchanged.
- Fix: promote `probability.frequency_phrase` above the two columns, in `h6`, with the percentages
  and the bar as supporting detail under it.

## New things to add

### Suggested matchups on the landing screen

- Where: new block in `Front-End/src/App.js:259-265`
- Why it matters: with no schedule, the cheapest way to stop the first screen being dead is four
  tappable matchups that load a real prediction immediately. The URL scheme at `lib/urlState.js`
  already makes each one a one-line link, and `/api/teams` already returns an Elo rank that could
  pick the four.
- Fix: render four buttons that set `homeCode` and `awayCode`, labelled as examples rather than as
  tonight's games, and name the snapshot date beside them.

### A schedule source, and then the games list

- Where: new route beside `Back-End/api/app.py:1046`, and a new landing component
- Why it matters: unchanged from round 1. Everything else in this product is now good enough that
  the staleness is the whole remaining story. The app is a very well built answer to a question
  about last December.
- Fix: a schedule endpoint, even a static seeded one, and a day view with each matchup's pick and
  both records.

### Glossary entries for the words that reached the screen since round 1

- Where: `Front-End/src/lib/glossary.js:18-102`
- Why it matters: four new phrases now appear with no definition: "net rating per 100
  possessions" and "concentration 0.102" in the factor sentences
  (`Back-End/nba/explain/narrative.py:168`), "baseline" in the chip at
  `ProbabilitySplitBar.js:216`, and "extrapolation" in the out-of-range warning at
  `ProbabilitySplitBar.js:226-235`. The last one is the most important: it only appears on the
  predictions a reader should trust least.
- Fix: four more entries, and wrap the words where they appear.

### Show the raw count behind the accuracy figure

- Where: `Front-End/src/components/TrackRecordPanel.js:114-132`
- Why it matters: the artifact already carries `correct: 3247` beside `n: 4913`, and the panel
  prints only the percentage. "It got 3,247 of 4,913 right" is the form I asked for in round 1 and
  it is one field away.
- Fix: render the count under the accuracy stat.

## Notes for the next review

- The two defects in Regressions were both found by running the service, not by reading the
  components. Every front-end claim about a payload field in this repo should be checked against a
  real response, because `Front-End/src/lib/samplePrediction.js` is wrong in at least four places
  and 224 tests are built on it. That fixture is the highest-leverage thing in the front end to
  correct, and it is not a test-only concern.
- Three checks for round 3, each a few seconds: does the win-loss record appear on the verdict
  card, does New York at home against Denver still say "Toss-up: New York Knicks", and does the
  landing screen name the snapshot date before I pick two teams.
- My round-1 closing note said the gap in this product was between the plain-English layer and the
  numeric layer, and that applying the narrative voice to the labels and chips would be worth two
  points. The chips, the dates, the stat notes and the glossary got that treatment and the grade
  moved. The factor labels and the Why tab's unit did not, which is most of what is still holding
  it under 7.
- I still have not opened the app in a browser. The caveat pile-up I describe in Regressions is
  counted from the strings in the components, not measured on a rendered page, and the 375px
  layout is unverified. A reviewer with a screenshot should confirm how much of the verdict card is
  above the fold on a phone before anyone acts on my ordering suggestions.

## Independent verification

A second reviewer re-opened every cited line, ran the shipped bundle
(`Back-End/artifacts/CURRENT` = `20261118T162425Z_c08071d`) through the Flask test client for all
870 ordered team pairs, and used `git show 4be4a16` to check whether each claimed regression is a
real change in behaviour rather than a change in reviewer attention. Verdicts below.

### 1. "The win-loss record never renders": Confirmed, severity lowered to should fix

- Verdict: Confirmed on the mechanism, overstated on urgency.
- Evidence: `Back-End/nba/features/state_store.py:499` stores `"record": {"w": wins, "l": losses}`;
  `Back-End/api/app.py:1100` passes `raw.get("record")` through untouched; a live
  `POST /api/predict` for `{"homeTeam":"BOS","awayTeam":"MIA"}` returns status 200 with
  `"record": {"l": 9, "w": 15}` for home and `{"l": 10, "w": 14}` for away, matching the figures in
  the report exactly. `Front-End/src/components/ProbabilitySplitBar.js:108-111` gates on
  `typeof r === 'string'`, so both calls return `null` and the blocks at `:128-132` and `:148-152`
  never mount. Nothing between the server and the component rewrites the field:
  `Front-End/src/hooks/usePrediction.js:102` and `:117` hand `res.json()` straight to state, and a
  grep for `record` across `Front-End/src` outside the test fixture finds only
  `ProbabilitySplitBar.js` and the unrelated `TrackRecordPanel`. Confirmed.
- Correction to the framing: the claim "it is marked done" is fair. The commit body of `937ed0f`
  lists "Both teams' records" among the comprehension fixes. But urgency is wrong. Nothing on the
  card is false or misleading as a result; a block of context is simply absent, exactly as it was
  absent at `4be4a16` (`git show 4be4a16:Front-End/src/components/ProbabilitySplitBar.js` has no
  record code at all). Urgent on this reviewer's own scale belongs to statements that mislead. This
  is a missing nicety whose implementation is dead.
- Corrected severity: should fix.

### 2. "The chip crowns a favourite at 50.0 against 50.0": Partly

- Verdict: the behaviour reproduces exactly, the defect class does not.
- Evidence for the behaviour: `nyk` at home against `den` returns `p_home = 0.5004`,
  `pick_strength.tier = "toss_up"`, `pick_strength.text = "Toss-up"`, `is_toss_up = true`.
  `wholePercentPair` (`Front-End/src/lib/predictionFields.js:77-84`) prints 50 and 50, and
  `ProbabilitySplitBar.js:209-213` composes the label from `v.word` and `v.favouredName`, where
  `favouredName` falls back to the home full name at `predictionFields.js:135-137`. So the chip does
  read "Toss-up: New York Knicks". `Front-End/src/lib/shareText.js:67` does the same for the pasted
  text. All of that is as described.
- Evidence against the framing: the round 1 urgent finding was a label that contradicted the
  number, and that is fixed, not reborn. `git show 4be4a16:Back-End/api/app.py` lines 70 to 83
  shows the old `_confidence(p, base)` measuring distance from the 0.553 base rate. At
  `p_home = 0.5004` that distance is 0.0526, which lands in `lean`, so at `4be4a16` this same
  matchup printed "Slight lean" over 50.0% against 50.0% and suppressed the toss up warning
  entirely (the old component gated it on `tier === 'coin_flip'`). Today the word "Toss-up" agrees
  with the number, the chip renders with the default colour rather than primary
  (`ProbabilitySplitBar.js:209`), and `:269-273` prints "This is close to an even split. The model
  is barely separating these two." in the caution colour directly underneath. Behaviour at this
  matchup improved between the rounds.
- Also against: naming the team in the chip was this reviewer's own round 1 request. The round 1
  report says the chip "never names which team has the 'Clear edge' or 'Strong edge' ... so for
  away-favoured games the label is ambiguous on its own"
  (`docs/reviews/2026-11-17/16-casual-fan.md:71`). The team name is the fix for that. The dead heat
  is its edge case, not its purpose.
- Corrected severity: nice to fix. A one line change, worth making, but it is a wording overreach
  sitting above an accurate word and an explicit even split warning, not a contradiction.

### 3. "The win-loss record block cannot render, for any matchup": Confirmed, but not a regression

- Verdict: Confirmed on every sub-claim; misfiled as a regression.
- Evidence: the type mismatch is as verified in item 1 above, including the Boston against Miami
  payload. The fixture claims check out line for line.
  `Front-End/src/lib/samplePrediction.js:24` and `:29` carry `record: '15-6'` and `record: '13-8'`
  as strings, under the comment at `:1-7` that says to keep the field names identical to the
  server's; the same block sends `rest_days: 2.0` and `is_back_to_back: false` where the live
  `_side_block` (`Back-End/api/app.py:1096-1108`) sends `null`, `null` and `rest_assumed: true`;
  and `samplePrediction.js:14-17` quotes `log_loss: 0.6176`, `ece: 0.0148` and `auc: 0.7081`
  against the shipped 0.6173, 0.0120 and 0.7086, plus `confidence_tier: 'coin_flip'`, a tier name
  the server no longer emits (`PICK_STRENGTH_BANDS`, `Back-End/api/app.py:514-517`). A grep of the
  whole front end for the rendered string "this season" returns only the two component lines and no
  test, so the claim that nothing asserts the record renders is correct.
- Correction: "it survived four batches" is wrong. `git log -S recordOf` returns a single commit,
  `937ed0f`, the last non-merge commit on `main`. The render code is one commit old; what survived
  four batches is the absence of the record, which is a round 1 carryover rather than a regression.
  Nothing regressed here: `4be4a16` rendered no record either. Filing it under Regressions
  overstates it, and the fixture is the reason the new code was never exercised, not the reason an
  old behaviour broke.
- Corrected severity: should fix. The fixture drift is the more valuable half of this finding and
  is independently real.

### 4. "The chip now names a favourite in a dead heat": Partly

- Verdict: mechanics Confirmed and if anything understated; the "round 1 urgent finding reborn"
  conclusion Refuted.
- Evidence for: `Back-End/api/app.py:541` is quoted correctly: the `text` field is the label alone
  when the tier is `toss_up` and the label plus the team otherwise. A grep for `pick_strength`
  across `Front-End/src` returns only `predictionFields.js:141` and `:145`, both reading `.label`,
  so nothing reads `.text`. Understated in one direction: sweeping all 870 ordered pairs, the ten
  nearest to even are all `tier = "toss_up"` with `text = "Toss-up"`, so it is ten of ten, not five
  of six, and the `toss_up` band runs to a favoured probability below 0.55, which means the chip
  appends a team name across the whole band, not only at 50.0.
- Evidence against: the conclusion that this is "a label asserting something the number above it
  does not support" does not hold. "Toss-up" is exactly what 50 against 50 supports; the surplus is
  the trailing name, which the card immediately qualifies at `:269-273`. The quoted line "the model
  expects New York Knicks to win about 5" is a truncation of `uncertainty_phrase`
  (`Back-End/nba/explain/narrative.py:205-213`), whose full sentence is "If these two played 10
  times under these conditions, the model expects New York Knicks to win about 5." Read whole, that
  sentence is honest and reads as a near even split, not as a crowning.
- Corrected severity: nice to fix. The proposed fix (prefer `pick_strength.text`, keep the local
  build as fallback) is correct and cheap, and would also fix the share text.

### 5. "The verdict card has become a wall of hedges": Confirmed as a description

- Verdict: Confirmed, and the word counts are conservative rather than inflated.
- Evidence: the "What this is" alert (`Front-End/src/components/WhatThisIs.js:33-54`) renders 94
  words including the title and the helpline, against the claimed "about 95". Counting the five
  blocks under the percentages from a real payload gives 27 words for the date and staleness line
  (`ProbabilitySplitBar.js:160-171`), 16 for the no-news line (`:24-25`, rendered at `:220-222`), 18
  for the frequency sentence (`:255-257`), 18 for the always-home sentence (`:262-267`) and 86 for
  the two bucket paragraphs (`Front-End/src/components/BucketCheck.js:47-60`), which is 165, or 149
  without the optional season spread clause. "About 130" understates it. The five block structure is
  exactly as described, and `GET /api/coverage` returns 200 with a populated `buckets` array, so
  `BucketCheck` does render rather than bailing at `:35`.
- The four repeats of the no-news claim are all where the report says: `WhatThisIs.js:38`,
  `ProbabilitySplitBar.js:24-25`, `Back-End/nba/explain/narrative.py:201-203`, and two of the
  limitation bullets at `Back-End/api/app.py:1301-1302` and `:1306-1307`. The list is six bullets
  only because `schedule_assumed` is true for this snapshot (`app.py:1311-1316`), which it always
  is, so "six" is right for what ships.
- Partial mitigation the report does not credit: two of the five blocks are visually ranked above
  the others. The staleness line is given the caution colour and weight 600 at `:163-164`, and the
  no-news line is weight 600 at `:220`. So the specific fear, that the staleness line gets skimmed
  along with the rest, is the one the code already tries to answer.
- Corrected severity: nice to fix. This is an ordering and disclosure judgment on copy that is
  true, which the reviewer says themselves, and they also note they have not seen it rendered. It
  should not outrank a wrong number anywhere.

### 6. "'A late scratch can outweigh everything below it' points at nothing": Refuted

- Verdict: Refuted. There is a factor list below it, on the tab that is open by default.
- Evidence: `Front-End/src/App.js:34` sets `TAB_LABELS = ['Why', 'Players', 'How reliable?']` and
  `:68` initialises the tab state to 0, so tab 0 is selected on first render. `:293-296` places
  `ProbabilitySplitBar` and `BucketCheck` in the verdict `Paper`, and `:299-320` places the tab
  strip and panel directly beneath it, with `KeyFactorsPanel` rendered at `:311-318` when the tab
  index is 0. So on first paint the factor list is below the sentence on the page, not behind an
  unselected tab. The claim "There is no factor list on this card at all; it is on another tab" is
  wrong about the default tab.
- Evidence on the "lifted" charge: in the Why panel the counter case renders after the groups
  (`Front-End/src/components/KeyFactorsPanel.js:126` and `:175` map the groups, `:257` renders
  `explanation.counter_case`), and `Back-End/nba/explain/narrative.py:201-203` says "everything
  above" there. The front end string says "below". That is a deliberate re-aim for a different
  position on the page, not a careless copy that forgot to flip the direction.
- What survives: the three caveat sentences sit between the sentence and the tab strip, so the
  nearest things below it are caveats and the referent is loose. Rewording to name the Why tab is a
  small improvement.
- Corrected severity: nice to fix, and it is not a regression. The sentence did not exist in the
  front end at `4be4a16` (a grep of that commit's `Front-End/src` for "late scratch" is empty), so
  new copy being made clearer, not something that broke.

### Summary of corrections

- Two claims Confirmed outright (items 1 and 3, the same underlying type mismatch), with urgency
  lowered from urgent to should fix and the regression label removed: `4be4a16` showed no record
  either.
- Two claims Partly upheld (items 2 and 4): the behaviour reproduces exactly, but at this matchup
  `4be4a16` printed "Slight lean" over 50.0% against 50.0% with no even split warning, so this is
  an improvement with a wording overreach, not the round 1 urgent finding returning. Naming the
  team in the chip was this reviewer's own round 1 request.
- One claim Confirmed as a description with its severity lowered (item 5), with the note that two of
  the five blocks are already visually ranked.
- One claim Refuted (item 6): the factor list is on the default tab, directly below.
- Nothing in this set is a regression from `4be4a16`. The honest shape of the round 2 front end
  finding is one dead code path (the record), one wording overreach on a chip that is otherwise
  fixed, a test fixture that has drifted from the server in four respects, and a disclosure density
  judgment.
