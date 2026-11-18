# UX and Interaction Review, round 2: NBA Game Predictor

Reviewer: 09-ux-onboarding. Commit e7412c2, branch main. 2026-11-19.

Method note, because it changes what the claims below are worth. In round 1 I did not run the
app and said so. This time I did: the dev server on port 3000 was already running, I browsed
the rendered app in a read-only browser at 1280, 1024, 800 and 375 CSS pixels, and I exercised
the API through `app.test_client()` in a scratch script outside the repo. Nothing in the
project was written to. Every geometry claim below is observed, not inferred.

## Grade: 6.5/10 (round 1: 5.5)

The grade moved a point because the single worst comprehension failure in round 1 is properly
gone, not papered over. A 58 percent pick is no longer labelled "Coin flip": the strength word
is derived from the favoured side's own probability and the distance from the home baseline is
a separate chip carrying a number and no adjective
(`Front-End/src/components/ProbabilitySplitBar.js:209`, `:214`). The headline is a whole
percentage now, with the reason written down
(`Front-End/src/lib/predictionFields.js:60`). The effective date and its age in days sit next
to the number in caution colour (`ProbabilitySplitBar.js:160`). The repository's front door
describes the shipped model (`README.md:6`). The rating chip is the model's own talent figure
with the remainder stated (`Front-End/src/components/PlayerImpactPanel.js:72`, `:176`).
Headings, live regions, focus rings and reduced motion are all handled
(`Front-End/src/App.js:202`, `:215`, `Front-End/src/App.css:50`). That is real.

It did not move further for three reasons, and none of them is about effort.

First, my round 1 headline finding is untouched. The Players tab still cannot be reconciled
from the columns on screen, and is still ordered by a quantity that appears in no column. The
Lakers table renders Rating points 2.60, 1.81, 2.31, 0.90, 1.07, 1.06, 1.39, 1.22, so Luka
Doncic is seventh behind Gabe Vincent and Jake LaRavia. Observed on screen at 1280px.

Second, the product's one interactive idea is clipped out of view at ordinary widths. At a
1024 by 900 viewport the Out column is outside the scroll area on both tables, and at 375px it
is gone entirely. Observed, with the horizontal scrollbars visible under each table.

Third, a new failure class appeared that was not here in round 1: interface built against the
sample fixture rather than the server. The team record renders in no browser, because the API
sends `{"w": 17, "l": 6}` and the component requires a string. No test covers it.

### What would raise this by 1 point

1. The Players panel reconciles and is sorted by what it tells you to read. Add the minute
   share as a visible column (it is already in the payload at `Back-End/api/app.py:1293` and
   `minute_share * gs36` equals the displayed Rating points exactly, checked on all twelve
   Lakers rows), and sort by `contribution` descending. Checkable: open any matchup, multiply
   the two columns the copy names, land on the third.
2. The Out control visible without a horizontal scroll from 360px up. Checkable: at 1024 by
   900, the checkbox column is on screen for both teams.
3. The record actually rendering. Checkable: "17-6 this season" under Los Angeles Lakers in a
   real browser against a real server, plus a test that uses the server's object shape.
4. The "How reliable?" tab stops printing the same four holdout numbers twice.

### What would raise this by 3 points

Everything above, plus:

1. A before and after number when a player is marked out. Marking out the top Lakers player
   moves 60 percent to 48 percent, and the user has to have memorised the first figure.
2. The what-if state read from the payload rather than believed from local state, so the
   banner, the chips and the ticked boxes cannot claim an override the number does not contain.
3. The reconciliation footer: `base_value_logodds` and `total_logodds` are both in the payload
   (`Back-End/api/app.py:1374`) and the Why panel invites the reader to check a sum it does not
   show.
4. The tier table and the biggest misses actually populated, or the artifact's own reason for
   their absence shown instead of silence.
5. The empty state teaching the three facts a first-time reader needs before the number, not
   after it.
6. Each Why bar labelled in probability points beside the log-odds, with the non-additivity
   caveat that is already in the payload at `Back-End/api/app.py:1392`.
7. Team context in the dropdown, which `/api/teams` already returns and nothing uses
   (`Back-End/api/app.py:1061`).

## Round 1 findings, re-checked

Where a skeptic narrowed my original claim, I re-checked the narrowed version.

| # | Finding (round 1 section) | Verdict | Evidence |
|---|---|---|---|
| 1 | Players tab arithmetic does not reproduce its own numbers (urgent, narrowed to should-fix) | **Open** | `PlayerImpactPanel.js:203` still says Rating points is "projected-minute share multiplied by career offensive production per 36 minutes". Live payload: Doncic exp_min 21.1, gs36 23.2, sum of the twelve Proj min 235.5, so the stated rule gives 2.08 against a displayed 1.39. Reaves gives 2.34 against a displayed 2.61. No row reproduces. `minute_share` is in the payload (`app.py:1293`) and is not rendered. |
| 2 | The "rating" chip is not the rating the model used (urgent, narrowed) | **Fixed** | `PlayerImpactPanel.js:58` uses `rotation.<side>.talent`, and `:176` prints "the 12 players listed account for 13.50 of the 13.55 rating, and 0.05 comes from players outside this list". Seen on screen. |
| 3 | The prediction has no date on it (urgent, narrowed) | **Fixed** | `ProbabilitySplitBar.js:160` renders "Prediction for Dec 7, 2025. Team and roster data is from Dec 7, 2025, 345 days ago." in `ink.caution`, above the bar. Threshold at `predictionFields.js:55`. |
| 4 | README documents the dead predecessor (urgent, narrowed) | **Fixed** | `README.md:6` names the logistic plus Platt model, `:17` makes START_HERE the single entry point, `:21` cites the shipped bundle. `scripts/train_model.bat` is gone. The four stale docs now open with dated "superseded" or "HISTORICAL RECORD" headers (`docs/COMPREHENSIVE_MODEL_APPROACH.md:1`, `docs/PROJECT_STRUCTURE.md:5`). |
| 5 | Confidence tier contradicts the percentage (should fix) | **Fixed** | `ProbabilitySplitBar.js:209` and `:214` are two separate chips; `predictionFields.js:118` derives the word from the favoured side. Observed: "Toss-up: Denver Nuggets" with "7.0 points from the home-court baseline" at 48/52, and "Slight lean: Los Angeles Lakers" with "4.4 points" at 60/40. No contradiction left. |
| 6 | An error leaves the previous prediction at full brightness (should fix) | **Partly** | `usePrediction.js:61` clears `data` only when the matchup changed. A failure on the same matchup, which is exactly the override case, keeps the old card at full opacity. See Regressions, item 3. |
| 7 | Marking out discards the information the feature exists to provide (should fix) | **Partly** | The 350ms debounce is gone (`usePrediction.js:11`) so the move is immediate, and a standing what-if banner appears (`App.js:289`). There is still no delta: 60 percent becomes 48 percent with nothing saying it was 60. |
| 8 | Players table sorted by a number in no column (should fix) | **Open** | `app.py:1289` still sorts by `-q.weight`. Rendered Lakers order, read off the screen: 2.60, 1.81, 2.31, 0.90, 1.07, 1.06, 1.39, 1.22, 0.30, 0.42, 0.22, 0.20. |
| 9 | Three teams' factor bars effectively invisible (should fix) | **Fixed** | Taken by the alternative route I offered: every filled shape carries a 1px outline proved against the surface (`KeyFactorsPanel.js:226`, `ProbabilitySplitBar.js:203`, token at `theme.js:88`, proof in `src/__tests__/theme.test.js`). |
| 10 | Baseline tick vanishes inside 9 of 30 fills (should fix) | **Fixed** | `ProbabilitySplitBar.js:183` draws a white under-stroke plus an ink over-stroke, with the sufficiency argument at `teamColors.js:174`. A plain sentence was added too (`:262`). |
| 11 | Create React App identity (nice to fix) | **Partly** | `public/index.html:15` is "NBA Game Predictor", the manifest and description are real, `App.test.js` tests the app. Leftovers: `Front-End/src/logo.svg`, `public/logo192.png`, `public/logo512.png` are unreferenced, and `public/favicon.ico` is still React's, which is what a browser without SVG icon support fetches. |
| 12 | Heading levels used as font sizes (nice to fix) | **Fixed** | `App.js:202` is `component="h1"`; panels are `component="h2"` (`KeyFactorsPanel.js:54`, `PlayerImpactPanel.js:200`, `ModelHonestyPanel.js:72`); team names and percentages are `component="p"` (`ProbabilitySplitBar.js:119`, `:122`). |
| 13 | No announcement to assistive technology (nice to fix) | **Fixed** | Two always-present polite live regions at `App.js:215`, text built at `:171`; the progress bar has a label at `:243`. |
| 14 | Changing one team discards the other team's overrides (nice to fix) | **Fixed** | `App.js:143` resets only the side that changed and announces it (`:37`). |
| 15 | An out player still shows full projected minutes (nice to fix) | **Partly** | On the 24 teams with more than twelve projected players the row now disappears and a removable chip takes its place (`PlayerImpactPanel.js:90`). On a twelve-slot roster it still shows: Denver with Cameron Johnson out returns `exp_minutes 35.7, gs36 13.24, contribution 0.0`, so the row reads struck-through name, 35.7 minutes. |
| 16 | Gambling disclaimer below the tables (nice to fix) | **Fixed** | `components/WhatThisIs.js` renders above the picker (`App.js:218`) and goes further than I asked, naming a helpline. The old line survives at `App.js:332`, which is fine as a repeat. |
| 17 | Team dropdown is 30 lines with no context (nice to fix) | **Open** | `TeamPicker.js:66` still renders `full_name` only. `/api/teams` returns record, elo and elo_rank (`app.py:1061`) and nothing consumes it. |
| 18 | Nothing between picking the second team and the first result (nice to fix) | **Fixed** | Skeleton card at `App.js:273`, gated on a cold load only. |
| 19 | Onboarding script uses the global interpreter (nice to fix) | **Fixed** | `scripts/start_backend.bat:10` uses `.venv\Scripts\python.exe` and fails with instructions when it or `artifacts\CURRENT` is missing. |
| 20 | Translate the Why bars into probability points (improvement) | **Open** | `KeyFactorsPanel.js:67` prints log-odds only. `prob_delta_note` is in the payload at `app.py:1392` and is rendered nowhere. |
| 21 | Give the Why bars a stable scale (improvement) | **Fixed** | Fixed domain of plus or minus 1 log-odds with five labelled ticks and an overflow caret (`KeyFactorsPanel.js:26`, `:152`, `:232`). |
| 22 | Show the record and Elo the API already sends (improvement) | **Open, and now worse** | The record is coded (`ProbabilitySplitBar.js:128`) and renders in no browser; see Regressions item 1. Elo, elo rank, rest days and the back-to-back badge are still absent from the verdict card. |
| 23 | Surface the reconciliation check (improvement) | **Open** | `KeyFactorsPanel.js:77` still invites the reader to check a sum, and `base_value_logodds` / `total_logodds` are still not on screen. A grep of `Front-End/src` finds them only in `lib/samplePrediction.js`. |
| 24 | Make the Players panel work on a phone (improvement) | **Open** | Observed at 375px: the Out column is off screen entirely. See Regressions item 2. The verdict card itself is fine at 375px: long names wrap cleanly, checked with Minnesota against Portland. |
| 25 | Reduce the cost of a single tick (improvement) | **Partly** | Debounce is 0 (`usePrediction.js:11`) and the progress bar waits 400ms (`:18`), which fixes the perceived cost. The whole result block still dims on every tick (`App.js:287`) rather than just the panel being recomputed. |
| 26 | Put the matchup in the URL (new thing) | **Fixed** | `lib/urlState.js`, read on mount at `App.js:63`, written at `:80`. Overrides travel too. The back button is still a no-op by design (`urlState.js:23`); `pushState` on a team change and `replaceState` on a tick would give both. |
| 27 | A swap-sides button (new thing) | **Fixed** | `App.js:155` and the control at `:226`, and the out-lists travel with their teams. |
| 28 | A first-run explanation of what the number means (new thing) | **Partly** | `WhatThisIs.js` says what it is and what it is not, which is the better half. It does not carry the measured accuracy, the always-home base rate or the data end date, and the empty state is still one sentence (`App.js:261`). |
| 29 | A probability interval or a confidence signal (new thing) | **Fixed, by refusing it** | The headline is whole percentages (`predictionFields.js:78`) and `components/BucketCheck.js` ships the measured frequency statement instead of a band, because the coverage artifact measured 0.857 against a nominal 0.95 and said no. That is the right answer and the copy at `BucketCheck.js:56` does not oversell it. |
| 30 | A worked example of a wrong prediction (new thing) | **Partly** | The unsourced betting-market claim is gone and replaced with an honest paragraph (`ModelHonestyPanel.js:109`). The "games it got most wrong" table exists (`TrackRecordPanel.js:178`) and renders nothing, because the shipped artifact has `biggest_misses.available = false` and `items: []`. |

Round 1 note 4 said the mark-out sign is correct in all 360 cases and not to go looking for a
bug there. Still true, and the parity test now covers more than the top contributor.

## Regressions

### 1. The team record renders in no browser, because the UI and the API disagree about its type

- Where: `Front-End/src/components/ProbabilitySplitBar.js:108` against `Back-End/api/app.py:1100`,
  with `Front-End/src/lib/samplePrediction.js:24`.
- What and why: `recordOf` returns a value only when `typeof r === 'string'`. The server sends
  `"record": raw.get("record")`, which in the shipped bundle is the object `{"w": 17, "l": 6}`
  (verified live for Los Angeles Lakers and Golden State Warriors). So the guard rejects it and
  the line is never rendered. I confirmed this on screen at 1280px: no record appears under
  either team name. The sample fixture used by the tests sets `record: '15-6'`, a string, so
  everything passes, and a grep for "this season" across `Front-End/src` finds the two render
  sites and no test at all. This is the first thing a fan looks for after the percentage, it
  was the improvement I asked for in round 1, it was built, and it does not work. The pattern
  matters more than the line: the defensive readers in `lib/` were written against guessed
  shapes, and this is the one place where the guess is wrong and nothing catches it.
- Fix: accept the object as well as the string, for example `w` and `l` joined with a hyphen,
  and add a test that feeds the component the real server shape. Then audit the other guessed
  spellings against a live payload the same way: `meta.participation_window` and the backtest
  `from`/`to` are two more that never match (see Should fix).

### 2. The Out checkbox is clipped out of view at 1024px, not just on a phone

- Where: `Front-End/src/components/PlayerImpactPanel.js:65` and `:110`, with the column at `:121`.
- What and why: each side is `flex: 1 1 340px` inside a flex row, and the table sits in an
  `overflowX: auto` box. The table now has five columns because "Rating points" was added, so
  its natural width grew. At a 1024 by 900 viewport the available width per side is about
  336px and the Out column falls outside the scroll area on both tables at once, with a
  horizontal scrollbar under each. At 800px it is worse: the header renders as a clipped
  glyph and every row shows a one-pixel sliver. At 375px the column is gone completely. I
  observed all three. In round 1 this was a 375px inference; it is now a defect at a window
  width a lot of people actually use, for example a browser docked to half of a 1920 screen or
  a tablet in landscape. The product's entire interactive premise, "tick Out to see the
  prediction without a player", is invisible there, and the copy at `:208` tells the reader to
  do it.
- Fix: below the `md` breakpoint stack the two sides instead of placing them side by side, and
  below `sm` drop to a card per player with the Out control as a labelled switch. If the
  side-by-side layout is kept, pin the Out column or move it to the left of the name so it is
  the column that survives a narrow container. Verify at 1024, 800 and 375.

### 3. The what-if banner, the chips and the ticked boxes can all assert an override the number does not contain

- Where: `Front-End/src/App.js:289` and `:84`, `Front-End/src/components/PlayerImpactPanel.js:85`
  and `:126`, with `Front-End/src/hooks/usePrediction.js:61` and `Front-End/src/lib/urlState.js:44`.
- What and why: the override state is entirely client side and the payload never echoes it, so
  the interface can say a what-if is active while the probability on screen is the one with
  nobody marked out. Two reachable ways in. A person id that is not on the team is accepted by
  the API with HTTP 200 and no effect (verified: `homeUnavailable: [999999]` returns the
  ordinary prediction), and `cleanIds` lets any integer through from the URL, so a hand-edited
  or stale shared link produces exactly this. I reproduced it in the browser: the page shows
  60 percent, the banner "What-if scenario: 1 player marked out by you. This is not a measured
  matchup", a chip reading "player 999999", and twelve unticked rows with the rating unchanged
  at 13.55. The second way is a failed refetch on the same matchup, where `dropStale` keeps the
  old payload by design and `loading` goes false, so the pre-override card returns to full
  brightness under the banner. In round 1 there was no banner, so a stale card was merely
  stale; now the page makes a positive claim about a line-up that is not in the number.
- Fix: have the API echo which overrides it applied and which it ignored, and drive the banner,
  the chips and the checked state from that rather than from local state. Until then, clear
  `data` on any error while an override is active, and drop ids from the URL that do not match
  a person in the response.

### 4. The "How reliable?" tab prints the same four holdout numbers twice

- Where: `Front-End/src/components/ModelHonestyPanel.js:87` and
  `Front-End/src/components/TrackRecordPanel.js:114`.
- What and why: the top block renders "Measured on 4,913 games ... Accuracy 66.1%, Log loss
  0.6173, Brier 0.2144, Calibration gap 0.0120, AUC 0.7086" from `meta.holdout`. The Backtest
  record block below renders "GAMES 4,913, Accuracy 66.1%, Log loss 0.6173, Brier 0.2144" from
  `segments[0].overall` of the track-record artifact, which is the same holdout block. Nothing
  says they are the same games. Read top to bottom, as I did in the rendered page text, it
  looks like two independent evaluations agreeing, which is a stronger claim than the evidence
  supports and precisely the kind of thing this tab exists to avoid. This block did not exist
  in round 1.
- Fix: keep one set of numbers. The backtest panel's value is its framing paragraph, the tier
  table and the misses, not a second copy of the statistics. Drop the stat row from
  `TrackRecordPanel` when the numbers match `meta.holdout`, or label it explicitly as the same
  games seen a different way.

## What I looked at

Every front-end source file, which is now 15 components and 11 library modules rather than the
five components of round 1: `Front-End/src/App.js`, `theme.js`, `App.css`, `index.css`, both
hooks, all of `src/components/` and all of `src/lib/`, `public/index.html`,
`public/manifest.json`, and the test files where a test bears on a UI claim.

For the words and numbers that reach the screen I read `Back-End/api/app.py` (the payload
builder at `:1286` to `:1410`, the teams route at `:1046`, the artifact routes at `:1904`) and
`Back-End/nba/config.py:66`.

For onboarding: `README.md`, `START_HERE.md`, `Front-End/README.md`, `docs/QUICK_START.md`,
`docs/PROJECT_STRUCTURE.md`, `docs/NEXT_STEPS_AFTER_TRAINING.md`,
`docs/COMPREHENSIVE_MODEL_APPROACH.md`, `scripts/start_backend.bat`.

Ran: the backend suite, 532 passed and 5 skipped in 350s; the front-end suite,
224 passed in 18 files. Both clean, with `act()` warnings from `useModelInfo` as the only
noise.

Probed the live service through `app.test_client()`: the full predict payload for three
matchups, the override path at one to four players out per side, unknown person ids, the four
error paths the UI can reach, and `/api/model`, `/api/teams`, `/api/track-record`,
`/api/coverage`, `/api/health`.

Browsed the running app read-only at 1280, 1024, 800 and 375 CSS pixels, in the dark theme, on
four matchups, including the override and shared-link paths.

Not covered, because other reviewers own them: model quality, calibration, feature choice,
leakage, the training protocol, API security and performance, and Python structure.

## Strengths

### The verdict card now says one thing, and says it in the right order

- Where: `Front-End/src/components/ProbabilitySplitBar.js:113` to `:273`.
- What and why: name, whole percentage, team code, date and staleness, bar with a haloed
  baseline tick, strength word tied to the favoured probability, distance from baseline as a
  bare number, then in bold the sentence that outranks everything else on the page: "No injury
  or lineup news is in this. A late scratch can outweigh everything below it." Then the
  frequency phrase, then the plain-English version of the dashed line, then the toss-up warning
  when it applies. Every one of those is a separate claim and none of them fights another. In
  round 1 this card was the product's biggest comprehension failure. It is now the best thing
  on the page.
- Fix: none. Protect the separation of the strength word from the baseline distance.

### The extrapolation path is honest, loud and legible

- Where: `ProbabilitySplitBar.js:224`, driven by `Front-End/src/lib/predictionFields.js:326`.
- What and why: when the inputs leave the training range the two percentages go grey and are
  labelled "estimate, not calibrated", the baseline chip and the frequency sentence are
  withheld because both are frequency claims, `BucketCheck` renders nothing, the model tab says
  none of its numbers describe the prediction on screen, and the reasons are listed in plain
  words with their distance in standard deviations. Verified live: four Lakers out gives
  `D_avail` at 9.09 sigma and the UI takes every one of those steps.
- Fix: none to the mechanism. The cap copy that leads people into it needs changing, see
  Should fix.

### The marked-out player can always be put back

- Where: `PlayerImpactPanel.js:85`, with the reasoning at `:22`.
- What and why: a player whose weight is zeroed sorts last and falls outside the top twelve, so
  his row and his checkbox vanish. That was an unreachable override, found by the round 1
  skeptic. The chips above the table are driven by the local list rather than the payload, each
  removable, with a reset per side. I marked four Lakers out and could untick every one.
- Fix: none.

### Glossary definitions reachable by touch and by keyboard

- Where: `Front-End/src/components/Explain.js:19`.
- What and why: a real button with `aria-expanded`, `aria-haspopup`, Escape to close and focus
  returned, rather than a `title` or a hover card. An unrecognised term renders its own text and
  no control, so a typo cannot leave a dead button. Used on GS/36, log-odds, Elo, holdout and
  every statistic in the model tab.
- Fix: none.

### The chart is never the only route to the data

- Where: `KeyFactorsPanel.js:111`, `Front-End/src/components/ReliabilityCurve.js:80`,
  `ProbabilitySplitBar.js:262`.
- What and why: the factor bars have a "Show as table" toggle, the reliability curve has one
  too, the split bar has a sentence that states what the dashed line means, and every SVG
  carries a composed `aria-label`. The signed value is printed beside every bar regardless of
  the bar's length.
- Fix: none.

### The bar scale means the same thing every time

- Where: `KeyFactorsPanel.js:26` and `:152`.
- What and why: a fixed domain of plus or minus 1 log-odds with five labelled ticks, a minimum
  bar width so a tiny factor reads as tiny rather than absent, and a caret for anything past
  the end. In round 1 the longest bar was always 48 percent of the width whatever it measured,
  so length encoded nothing.
- Fix: none.

### What this is, at the top, including a helpline

- Where: `Front-End/src/components/WhatThisIs.js:31`.
- What and why: present before any number, on the landing screen and on every error, with
  `role="note"` rather than MUI's default assertive alert so it does not interrupt a screen
  reader on every load. It says the model has never been scored against a betting line and
  names a helpline with the date it was checked. For a product whose output is a win
  probability, putting this first is the right call.
- Fix: none. Add the measured accuracy and the data end date to it, see Should fix.

## Urgent (fix now)

### The Out control is unreachable at common window widths

- What: the Players table's fifth column is outside the horizontal scroll area at viewport
  widths from about 1024px down.
- Where: `Front-End/src/components/PlayerImpactPanel.js:65`, `:110`, `:121`.
- Why it matters: this is the only control in the product that does anything other than pick a
  team, the copy at `:208` tells the reader to use it, and at 1024 by 900 it is not on screen
  for either team. At 375px it is not on screen at all. A reader who follows the instruction
  finds nothing to click.
- Fix: stack the two sides below `md`, and below `sm` render a card per player with the Out
  control as a labelled switch. Verify at 1024, 800 and 375. Details in Regressions item 2.

### The Players panel still cannot be reconciled from its own columns

- What: "Rating points" is `minute_share * gs36` where `minute_share` is availability weighted;
  the copy says it is projected-minute share times GS/36, and the panel shows the unweighted
  minutes.
- Where: `Front-End/src/components/PlayerImpactPanel.js:203` against `Back-End/api/app.py:1293`
  and `:1296`.
- Why it matters: this panel exists to let a reader audit the model, and it is the one place
  the product offers to be checked. Doncic reads 21.1 minutes, 23.2 GS/36 and 1.39 Rating
  points, where the stated arithmetic gives 2.08. Reaves, who misses no games, reads 2.61
  against a stated 2.34, so the mismatch is not confined to absentees and the reader cannot
  explain it away with the participation chip. A reader who checks the panel the way the panel
  instructs concludes the app is wrong.
- Fix: add a "Share of minutes" column showing `minute_share` as a percentage and restate the
  copy as "share of available minutes, multiplied by GS/36". Then the three visible columns
  multiply out exactly. Keep "Proj min" but rename it so it stops reading as a forecast of
  tonight: it is a last-five-games average with absences counted as zeros.

### The rows are ordered by a quantity that appears in no column

- What: `sorted(..., key=lambda q: -q.weight)[:12]`, where weight is expected minutes times
  participation.
- Where: `Back-End/api/app.py:1289`, rendered in payload order at
  `Front-End/src/components/PlayerImpactPanel.js:125`.
- Why it matters: observed on screen, the Lakers Rating points column runs 2.60, 1.81, 2.31,
  0.90, 1.07, 1.06, 1.39, 1.22, so the second and third best contributors sit seventh and
  eighth, below two rotation guards. Any basketball fan closes the tab here, and credibility is
  the only thing this panel was built to establish. This was a should-fix in round 1 and the
  sort line is unchanged.
- Fix: sort by `contribution` descending, which is the column the copy tells the reader to
  read. Sortable headers would be better still. If the weight order must be kept for the
  truncation to be defensible, say so in the copy and show the weight.

## Should fix

### The override cap tells the reader that four is safe, and two is already outside the model

- What: the cap is four per side and the copy presents it as the edge of meaningfulness. I
  measured the extrapolation flag at one to four players out on three teams: at one player out,
  max sigma 1.63 to 2.64 and the answer is calibrated; at two, 4.19 to 4.92 against a labelling
  threshold of 4.0, and every one is flagged as an extrapolation.
- Where: `Front-End/src/lib/overrides.js:9` and `:16`,
  `Front-End/src/components/PlayerImpactPanel.js:208`.
- Why it matters: "Up to 4 players per team: beyond that the line-up is too far from anything
  the model was trained on for the answer to mean much" reads as a guarantee about one, two and
  three. Two is already past it. The extrapolation banner then fires and contradicts the
  instruction the reader just followed, which teaches them to ignore the banner.
- Fix: say what is measured. "One absence usually stays inside what the model has seen. Two or
  more usually does not, and the answer will be labelled an estimate." Keep the cap at four, or
  lower it, but stop implying four is the support boundary.

### The backtest panel's two best sections render nothing, and say nothing about why

- What: `by_tier.tiers` and `biggest_misses.items` are both empty in the shipped artifact, with
  `available: false` and a `reason` string explaining that the segment was rebuilt from
  aggregates that hold no per-game data.
- Where: `Front-End/src/components/TrackRecordPanel.js:134` and `:178`, against the artifact
  served at `Back-End/api/app.py:1904`; the reason is dropped by
  `Front-End/src/lib/trackRecord.js:210`, which reads only `note`, `caveat` and `description`.
- Why it matters: "When it said this, how often was it right?" and "The games it got most
  wrong" are the two things a reader would actually use to calibrate their trust, and they are
  the round 1 asks this panel was built for. Today the panel renders a framing paragraph and a
  duplicate stat row. A section that is silently absent is indistinguishable from a section
  that does not exist.
- Fix: read `reason` and render it where the table would be, so the reader learns the data is
  not in this build rather than inferring there is nothing to say. Separately, regenerate the
  artifact with the per-game record so the tables populate.

### The backtest panel also loses the end date and the baseline it was given

- What: `readTrackRecord` matches the response root first, whose `overall` resolves to
  `payload.summary`. The artifact's `data_snapshot_end` and `baseline_accuracy` are not among
  the accepted spellings, so `to` and `alwaysHome` come back null.
- Where: `Front-End/src/lib/trackRecord.js:199` and `:195`, rendered at
  `Front-End/src/components/TrackRecordPanel.js:98` and `:118`.
- Why it matters: observed in the rendered page, the alert degrades to "The data stops on a
  fixed date" when the artifact knows the date is 2025-12-07, the "Games covered" line does not
  render at all, and the Accuracy tile loses its always-home comparison. The panel has better
  sentences available and prints the vaguer ones.
- Fix: add `data_snapshot_end`, `date_range`, `baseline_accuracy` and `always_home_accuracy` to
  the accepted names, and prefer a segment block over the response root so `date_range` is in
  scope.

### The participation window is described two different ways in one product

- What: `participationWindow` looks for `meta.participation_window`, `meta.roll_window` or
  `meta.rolling_window_games`. The meta block carries none of them (`Back-End/api/app.py:1322`),
  so the Players tab says "recent games" everywhere, while the limitations list on the next tab
  hardcodes "last 5 games" (`Back-End/api/app.py:1301`).
- Where: `Front-End/src/lib/predictionFields.js:215`, `Back-End/api/app.py:1322`,
  `Back-End/api/app.py:1301`, constant at `Back-End/nba/config.py:66`.
- Why it matters: the chip under Luka Doncic reads "played 60% of recent games", which is the
  single most important explanation on that table for why a star is ranked low, and it is vague
  because a field that was designed for was never shipped. The fallback was written
  deliberately and correctly; the server simply never filled it.
- Fix: add `"participation_window": ROLL_WINDOW` to the meta block, and build the limitation
  sentence from the same constant instead of a literal 5.

### An error on the current matchup still leaves the old number on screen at full brightness

- What: `dropStale` clears `data` only when the matchup key changed.
- Where: `Front-End/src/hooks/usePrediction.js:61`, with `Front-End/src/App.js:287`.
- Why it matters: the common failure is the backend dying while the reader ticks a box. The
  error alert appears, the dim lifts because `loading` is false, and the pre-tick card renders
  at full opacity under a banner claiming a what-if. See Regressions item 3.
- Fix: clear `data`, or keep it dimmed with an explicit overlay naming what is being shown and
  from when.

### The empty state teaches nothing

- What: "Pick a home and an away team to see a prediction and the reasoning behind it."
- Where: `Front-End/src/App.js:261`.
- Why it matters: `WhatThisIs` above it now carries the honest framing, which is the harder
  half, but a first-time reader still learns the measured accuracy, the always-home base rate
  and the data end date only after they have seen a probability and found the third tab. Those
  three facts are what make the first number readable.
- Fix: three short lines in the empty state, one each, with a link into the How reliable tab.
  The accuracy and the base rate are already fetched on mount by `useModelInfo`, and the state
  date is in the bundle.

## Nice to fix

### The headline can print a number that sits outside the bucket sentence beneath it

- What: the Lakers prediction is 0.5972, rendered as "60%", and the bucket sentence under it
  reads "of the 999 past games this model put between 50% and 60%". Observed on screen.
- Where: `Front-End/src/lib/predictionFields.js:78` and
  `Front-End/src/components/BucketCheck.js:53`.
- Why it matters: the reader's number is the upper edge of the stated range, so the sentence
  looks like it is about a different group. It happens for any probability within half a point
  below a bucket edge, which is six edges across the range.
- Fix: print the bucket as a closed range on whole percentages, "between 50% and 59%", or mark
  where the current prediction sits inside it.

### The rest and schedule bar prints a number for a factor it says is telling you nothing

- What: the Why tab labels the rest factor "assumed, not measured" and replaces its sentence
  with a disclaimer, while still printing a signed value, for example -0.045 for Lakers against
  Golden State, and drawing a bar for it.
- Where: `Front-End/src/components/KeyFactorsPanel.js:200` and `:208`, driven by
  `Front-End/src/lib/predictionFields.js:191`.
- Why it matters: a reader cannot reconcile "rest is assumed equal for both teams" with a
  non-zero contribution that favours the away side. The value is honest (it is the standardised
  distance from the training mean, not a claim about this game) but nothing on screen says so.
- Fix: either print the value as "0.000 from this game, the rest is the model's baseline", or
  explain in the disclaimer sentence why an assumed-equal factor is not zero.

### Two names for the same team

- What: the dropdown says "Portland Trailblazers" and the verdict card says "Portland Trail
  Blazers", in the same viewport.
- Where: `Front-End/src/data/team_info.json` consumed at
  `Front-End/src/components/TeamPicker.js:68`, against the API's `full_name` at
  `Back-End/api/app.py:1098`.
- Why it matters: small, but it is the kind of thing that tells a reader two systems are
  stapled together.
- Fix: have the picker take its names from `/api/teams`, which is already fetched for nothing
  else, or reconcile `team_info.json` against the bundle.

### Leftover Create React App files

- What: `Front-End/src/logo.svg`, `Front-End/public/logo192.png` and `logo512.png` are
  referenced nowhere, and `Front-End/public/favicon.ico` is still React's, dated 8 September,
  which is what a browser without SVG favicon support fetches.
- Where: the four files above; the live icon is declared at `Front-End/public/index.html:5`.
- Why it matters: the tab icon is a credibility signal and the fallback is someone else's logo.
- Fix: export the app mark to a real `.ico` and delete the three unused files, subject to the
  project's sign-off rule on deletions.

### The out player on a twelve-slot roster still shows full minutes

- What: Denver with Cameron Johnson marked out returns his row with `exp_minutes 35.7`,
  `gs36 13.24`, `contribution 0.0`, so the row reads as struck-through name, 35.7 minutes,
  0.00 points.
- Where: `Front-End/src/components/PlayerImpactPanel.js:152` with the status field at
  `Back-End/api/app.py:1297`.
- Why it matters: the row says at once that the player is out and that he plays 36 minutes.
- Fix: dash the minutes and GS/36 cells when `status === 'user_marked_out'`, as the name is
  already struck through.

### The back button still does nothing

- What: `writeUrlState` always uses `replaceState`.
- Where: `Front-End/src/lib/urlState.js:111`, with the reasoning at `:23`.
- Why it matters: the reasoning given, that a history entry per checkbox tick is unusable, is
  right. The conclusion does not follow: a team change is a navigation and a tick is not.
- Fix: `pushState` when the matchup changes, `replaceState` when only the override list does.

### The backend start script describes a bundle format that no longer ships

- What: "The artifact .pkl files are gitignored, so a fresh clone has none."
- Where: `scripts/start_backend.bat:29`.
- Why it matters: the shipped bundle is seven JSON files and the pickles were removed in batch
  4. A new user following the error message looks for files that are not part of the design any
  more.
- Fix: say that the artifact directory is gitignored, without naming a format.

## New things to add

### Show the move when a player is marked out

- What and why: marking out the top Lakers player takes 60 percent to 48. The product computes
  a genuinely interesting counterfactual and then shows only its result, so the reader must
  have memorised the previous number. The banner at `Front-End/src/App.js:289` already knows an
  override is active and is the natural place for it.
- Fix: keep the last override-free probability in state and render "48% (was 60%, minus 12 with
  Doncic out)" beside the headline, plus a one-click reset for both sides.

### A reconciliation footer under the Why bars

- What and why: `KeyFactorsPanel.js:77` tells the reader the bars "sum, with the baseline, to
  the final number above", and neither the baseline nor the total is on screen. The payload
  carries `base_value_logodds`, `total_logodds`, `reconciliation_residual` and
  `reconciliation_tolerance` (`Back-End/api/app.py:1374` onward), and the route now fails closed
  rather than serving a breakdown that does not sum. That is a strong guarantee presented as an
  invisible one.
- Fix: a collapsible footer listing the baseline, the six group values, the total and the
  resulting probability, with a tick when they reconcile. That turns a claim into a
  demonstration, which is the whole point of the panel.

### Context in the team dropdown

- What and why: `/api/teams` returns record, Elo and Elo rank for all 30 teams
  (`Back-End/api/app.py:1061`) and nothing in the front end calls it. The reader picks blind,
  and with the logos removed the menu is 30 lines of plain text.
- Fix: record and Elo rank in each menu item, and the team's colour chip beside the name.

### Probability points beside the log-odds

- What and why: still the right ask from round 1, and the caveat that makes it safe is sitting
  unused in the payload at `Back-End/api/app.py:1392`. "+0.123" tells a normal reader nothing
  about whether that factor mattered.
- Fix: show both, with a footnote that probability deltas do not add up because the link is not
  linear. Read `Back-End/nba/explain/contributions.py` first: the argument for log-odds is
  correct and must not be lost.

## Notes for the next review

1. Run the app. I did this round and it changed three findings: the record defect is invisible
   from the source alone because the fixture hides it, the Out column clipping is a desktop
   problem rather than the phone problem I called it in round 1, and the verdict card at 375px
   is fine, which I had flagged as a worry. The dev server was already running on port 3000;
   the backend starts with `Back-End\.venv\Scripts\python.exe api\app.py`.
2. The highest-value check next time is the one that found the record defect: take a live
   payload and diff its field names against every spelling the `Front-End/src/lib` readers
   accept. Those modules were written defensively against a backend that was moving, the
   backend has now stopped moving, and the defensive branches are where a silent no-op hides.
   `record`, `meta.participation_window`, the track record's `from`/`to` and `baseline_accuracy`
   are four that do not match today.
3. Two numbers to re-derive as regression checks. The Lakers Rating points column renders in the
   order 2.60, 1.81, 2.31, 0.90, 1.07, 1.06, 1.39, 1.22 and should be monotone after the sort
   fix. `minute_share * gs36` equals `contribution` to three decimals on every row, so a
   reconcilable panel is one column away.
4. Do not re-raise the mark-out sign question or the missing probability interval. The sign is
   correct, and the interval was built, measured at 0.857 coverage against a nominal 0.95, and
   refused on purpose, with the descriptive bucket statement shipped in its place. Both are
   findings, not gaps.
5. The override cap numbers I measured are reproducible in a few seconds through
   `app.test_client()`: one player out stays in support, two does not, on all three teams I
   tried. If the cap copy changes, re-measure rather than trusting the new wording.
6. The browser pane I used is shared. Twice during this review the tab navigated to a matchup I
   had not chosen, presumably another reviewer driving the same app. If screenshots disagree
   with the URL you set, open a fresh tab rather than concluding the app did it.

## Independent verification

Verifier: independent skeptic, same commit e7412c2, 2026-11-19. Method: read the cited lines and
their surroundings; compared against `4be4a16` with `git show`; queried the live serving path
through `app.test_client()`; and measured the rendered app in a browser at 375, 818, 830, 1024,
1070 and 1280 CSS pixels, reading geometry off `getBoundingClientRect`, `clientWidth` and
`scrollWidth` rather than off a screenshot. The dev server on 3000 and the API on 5000 were
already running. Nothing in the repository was written except this section.

### Claim 1: the Out control is unreachable at common window widths

**Verdict: Partly.** Corrected severity: should fix, not urgent.

The geometry is real but milder than stated, and the word "unreachable" does not survive.
Measured on the Lakers against the Warriors, twelve rows a side, four participation chips a side:

| viewport | side box | table | overflow | Out column |
|---|---|---|---|---|
| 1280 | 535 | 535 | 0 | fully visible |
| 1070 | 463 | 474 | 11 | 11px clipped |
| 1024 | 440 | 474 | 34 | 35px clipped, 13 of the checkbox's 38px still on screen |
| 830 | 343 | 474 | 131 | off screen |
| 818 | 706 | 706 | 0 | fully visible, sides stacked |
| 375 | 294 | 474 | 180 | off screen |

So there is a real band, about 824px to about 1091px, where the column is clipped, plus below
about 585px where it is off screen again. Outside those bands it is fully visible.

Three corrections. First, the column is not "outside the horizontal scroll area": it is inside
the `overflowX: 'auto'` box at `Front-End/src/components/PlayerImpactPanel.js:110`, which is also
`tabIndex={0}` and `role="group"` with the aria-label "rotation table, scrollable". At 1024 the
required scroll is 34px; at 375 I set `scrollLeft` to the maximum and re-measured, and the
checkbox came fully into view at its natural 38px. A reader who follows the copy at `:208` has
to scroll, which is a defect, but there is something to tick.

Second, "gone entirely at 375px" is wrong. It is off screen until scrolled, which is a different
and smaller claim.

Third, "the only control in the product that does anything other than pick a team" is not
accurate. Swap sides (`Front-End/src/App.js:226`), the per-side reset and the removable chips
(`PlayerImpactPanel.js:100`, `:90`), the Show as table toggles, the Explain buttons and the copy
summary button are all controls. The defensible version is that Out is the only control that
changes a model input.

The claim is also the same defect as Regressions item 2, counted once as urgent and once as a
regression.

### Claim 2: the Players panel cannot be reconciled from its own columns

**Verdict: Confirmed.** Corrected severity: should fix.

Every number checks out against the live payload. `Back-End/api/app.py:1288` divides by
`sum(s.weight ...)` over the whole roster and `:1290` sets `share = s.weight / sw`, where
`Back-End/nba/features/rotation.py:75` defines `w = exp_min * part`. So `minute_share` is
availability weighted, `contribution` at `:1296` is `share * gs36`, and the copy at
`PlayerImpactPanel.js:203` says the figure is projected-minute share times production per 36
while `:153` renders the unweighted `exp_minutes`.

Read off the rendered Lakers table: Doncic 21.1, 23.2, 1.39, where the sum of the Proj min
column is 235.5 and the stated rule gives 21.1/235.5 times 23.2 equals 2.08. Reaves 37.2, 14.8,
2.60, against a stated 2.34, with `participation_rate` 1.0 and therefore no chip to explain it.
One correction: the screen shows 2.60 for Reaves, not the 2.61 in the claim.

I also checked how wide the problem is rather than taking one matchup for it. In the shipped
bundle 28 of 30 teams have at least one player below full participation inside the top twelve,
and roster sizes run from 10 to 16, so on the teams with more than twelve the sum of the visible
Proj min column is not even the denominator the server used. The panel's own docstring at
`PlayerImpactPanel.js:17` already admits that second part.

Nothing numerically wrong reaches the screen, which is why this is should fix rather than
urgent: the rating chip is the model's own talent figure and the footer at `:176` states the
listed share. What fails is the one invitation to audit.

### Claim 3: the rows are ordered by a quantity that appears in no column

**Verdict: Confirmed, with one figure corrected.** Corrected severity: should fix.

`Back-End/api/app.py:1289` sorts by `-q.weight`, and line 235 of
`git show 4be4a16:Back-End/api/app.py` is the identical line, so "unchanged since round 1"
holds. The rendered Lakers Rating points column is exactly as quoted: 2.60, 1.81, 2.31, 0.90,
1.07, 1.06, 1.39, 1.22, 0.30, 0.42, 0.22, 0.20, in payload order at `PlayerImpactPanel.js:125`.

The correction: sorted by contribution the order would be Reaves 2.60, Ayton 2.31, Hachimura
1.81, Doncic 1.39, James 1.22. Doncic is the fourth largest listed contributor shown seventh and
James the fifth shown eighth, not "the second and third best contributors". The sting the claim
is reaching for survives anyway, because Vincent at 0.90 is shown fourth, above both of them.

### Claim 4: the team record renders in no browser

**Verdict: Confirmed.** Corrected severity: should fix. Not a regression.

`Back-End/nba/features/state_store.py:499` writes `"record": {"w": wins, "l": losses}`, the
shipped bundle carries that object (Atlanta reads `{'w': 14, 'l': 11}` in
`Back-End/artifacts/20261118T162425Z_c08071d/team_state.json`), and a live
`POST /api/predict` for lal against gsw returns `"record": {"w": 17, "l": 6}` and
`{"w": 13, "l": 12}` through `Back-End/api/app.py:1100`. The guard at
`Front-End/src/components/ProbabilitySplitBar.js:108` requires `typeof r === 'string'`, so both
render sites, `:130` and `:150`, are dead. In the browser the page text contains no occurrence of
"this season" at all. The test story is also exactly as described:
`Front-End/src/lib/samplePrediction.js:24` sets the string `'15-6'`, ten test files import that
fixture, and a grep finds no assertion on the record in any of them, including
`Front-End/src/components/__tests__/ProbabilitySplitBar.test.js`.

One label correction that matters for triage.
`git show 4be4a16:Front-End/src/components/ProbabilitySplitBar.js` contains no mention of the
record, so nothing got worse between the rounds. This is a new feature that has never worked,
not a regression. It belongs under Should fix rather than under Regressions, and the reviewer's
own sentence ("it was built and it does not work") says so.

### Claim 5: the Out checkbox is clipped out of view at 1024px, not just on a phone

**Verdict: Partly.** Corrected severity: should fix. The symptom at 1024 is real and genuinely
new; the stated cause is wrong and the 800px observation is wrong.

What survives. At a confirmed 1024px viewport both tables overflow their boxes by 34px
simultaneously, each with its own horizontal scrollbar, and the overflow is new since round 1.
I proved the newness rather than inferring it: with the chips hidden the Lakers table measures
exactly 440px against a 440px box, and when I replaced the four chip labels with round 1's
`played 3/5` text the table measured 440px and the overflow went to zero. So the extra 34px is
the 178px-wide "played 60% of recent games" chip introduced at `PlayerImpactPanel.js:148`.

What does not survive. "The table gained a fifth column, so its natural width grew" is false:
lines 33 to 37 of `git show 4be4a16:Front-End/src/components/PlayerImpactPanel.js` already had
Player, Proj min, GS/36, Share of rating and Out. The fourth column was renamed, not added.

"At 800px it is worse: the header renders as a clipped glyph and every row shows a one-pixel
sliver" is refuted. At a confirmed 800px viewport the two sides wrap onto separate lines, each
687px wide, overflow zero, with the Out header and all twelve checkboxes fully on screen. I
located the boundary: at 818px the sides are stacked at 706px each with zero overflow, and at
830px they are side by side at 343px each with 131px of overflow. The clipped-glyph state the
reviewer describes exists at roughly 824 to 840, not at 800, and 800 is the one width named in
the claim where the layout is clean.

"The available width per side is about 336px" at 1024 is also wrong: it is 440px, because
`maxWidth="lg"` with the default gutters plus the tab panel's `p: 3`
(`Front-End/src/App.js:198`, `:303`) leaves about 912px for a 32px gap and two sides.

So: a real 34px clip at half-screen desktop widths, caused by a chip label, reachable with a
small scroll, and clean at the phone-adjacent width the claim calls the worst.

### Claim 6: the banner, the chips and the ticked boxes can assert an override the number does not contain

**Verdict: Confirmed.** Corrected severity: should fix.

Route one reproduces exactly. `POST /api/predict` with `homeUnavailable: [999999]` returns 200
with `probability.home` 0.5972, identical to the request without it, and the string `999999`
appears nowhere in the response: there is no echo key of any kind.
`Front-End/src/lib/urlState.js:47` accepts any one to twelve digit positive integer with no
roster check. In the browser at `?home=lal&away=gsw&out_home=999999` I read, in one pass: the
banner "What-if scenario: 1 player marked out by you. This is not a measured matchup, and it
gets less reliable the more players you take out." from `App.js:290`, a chip reading
"player 999999" from `PlayerImpactPanel.js:94`, the rating chip unchanged at "rating 13.55
against 12.38", and twelve checkboxes of which zero are checked. No error, no warning, nothing
that distinguishes this from a real what-if.

Route two is confirmed from the code and needs one qualification the claim omits.
`Front-End/src/hooks/usePrediction.js:62` clears `data` only when `dataKey.current !== key`, so a
failure on the same matchup keeps the old payload, `:127` sets `loading` false, and
`App.js:162` holds `ready = Boolean(data)`, so the pre-override card returns to full opacity
under a banner driven by local state. The qualification: `App.js:247` renders an error Alert with
a Try again button at the same time, so unlike route one the page is not silently confident.
Route one is the one that needs fixing.

### Claim 7: the How reliable tab prints the same four holdout numbers twice

**Verdict: Confirmed.** Corrected severity: nice to fix, and it is not a regression.

The rendered tab text contains, in order: "Measured on 4,913 games ... Accuracy 66.1%, Log loss
0.6173, Brier 0.2144, Calibration gap 0.0120, AUC 0.7086" from `meta.holdout` at
`Front-End/src/components/ModelHonestyPanel.js:87`, then "GAMES 4,913, Accuracy 66.1%, Log loss
0.6173, Brier 0.2144" from `Front-End/src/components/TrackRecordPanel.js:114`. They are the same
games: `segments[0]` of the shipped `track_record.json` is literally
`{"name": "holdout", "source": "reliability_tables", "seasons": [2021, 2022, 2023, 2024],
"n": 4913, "overall": {"accuracy": 0.6609, "log_loss": 0.6173, "brier": 0.2144, ...}}`. The
artifact knows its own segment name and the panel renders neither it nor the seasons, and the
"Games covered" line at `TrackRecordPanel.js:109` does not render because `date_range` is null.

Two reasons to soften the severity rather than keep this in Regressions. The second block does
not claim independence: its alert says the model was "run over games that had already finished
and that were kept out of its training", which is a description of a holdout, and the
reliability curve caption immediately above it already says "These are the same holdout games as
the numbers above". And this block did not exist at 4be4a16, so nothing regressed. A one-line
label, or dropping the stat row when the figures match `meta.holdout`, closes it.

### Summary

Confirmed: claims 2, 3, 4, 6, 7. Partly: claims 1 and 5, which are one defect stated twice, real
at roughly 824 to 1091 and below 585 CSS pixels, caused by a chip label rather than a new
column, clean at the 800px width the claim calls the worst, and reachable with a 34px scroll
rather than unreachable. No claim was fully refuted. Two of the four items filed as regressions,
the record and the duplicate stat row, are new code that never worked rather than behaviour that
got worse, and the one genuine new-since-round-1 geometry defect is the 34px overflow at 1024,
which I was able to attribute to a specific line.
