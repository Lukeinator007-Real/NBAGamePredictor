# UX and Interaction Review: NBA Game Predictor

Reviewer: 09-ux-onboarding. Commit 4be4a16, branch main. 2026-11-17.

## Grade: 5.5/10

The verdict card is the work of someone who has thought hard about how probability
misleads people, and it shows: both sides are rendered at equal visual weight rather than
crowning a winner (`Front-End/src/components/ProbabilitySplitBar.js:31`), the confidence tier
is measured against the always-home base rate rather than 50% (`Back-End/api/app.py:71`), and
every factor bar carries a plain-English sentence built from a real measured quantity
(`Back-End/nba/explain/narrative.py:18`). The fetch layer is better than most production code
I review: debounce, abort, and a monotonic sequence id so a stale response cannot land over a
newer one (`Front-End/src/hooks/usePrediction.js:33`). That is why this is not a 4. It is not
a 7 because the three places the product stakes its credibility all fail when you actually
read the screen. The Players tab, which the source itself calls "the most literally honest
view in the product" (`Front-End/src/components/PlayerImpactPanel.js:11`), prints a stated
arithmetic that does not reproduce its own numbers: for the Lakers, the copy says Share of
rating is projected-minute share times GS/36, which gives Luka Doncic 2.08, while the column
shows 1.385, because a hidden participation factor is applied a second time in the weight.
The same table lists LeBron James eighth, behind Gabe Vincent and Jake LaRavia, sorted by a
quantity that appears in no visible column. The headline can read "Coin flip" directly beneath
a bold 58.0% with nothing on screen explaining why, because the only explanation is a 9px grey
label on a dashed tick that is itself invisible inside 9 of the 30 teams' bar colours. And the
prediction is for 2025-12-07 team state, 11 months before today, a fact that appears nowhere
on the verdict even though the effective date is sitting unused in the payload. A product
whose entire pitch is "the reasoning shown" cannot have its reasoning panel fail to reconcile.
Fix the reconciliation, the row order, the tier explanation and the date stamp and this is a
7.5 without touching the model.

### What would raise this by 1 point

1. Players rows sorted by the Share of rating column, or the participation factor shown as a
   visible column, so that nothing in the table is ordered by an invisible number. Checkable:
   open Lakers vs anyone, confirm Austin Reaves, Deandre Ayton and Luka Doncic appear in
   descending Share of rating order, or that a visible column explains why they do not.
2. The Players intro copy edited so a reader can reproduce the Share of rating column from the
   columns on screen. Checkable: pick any row, multiply the displayed numbers as the copy
   instructs, and land on the displayed Share value.
3. The "rating" chip replaced with `rotation.<side>.talent` from the payload
   (`Back-End/api/app.py:289`), or relabelled "rating of the 12 shown". Checkable: Chicago or
   Golden State, where the current chip is short by 0.370.
4. The prediction's effective date on the verdict card, from `matchup.game_date`
   (`Back-End/api/app.py:266`), with a visible staleness warning when it is more than a week
   old. Checkable: the string 2025-12-07 is visible without opening a tab.
5. One sentence beside the confidence chip saying the tier measures distance from the
   home-court baseline, plus `probability.edge_over_baseline` (`Back-End/api/app.py:272`)
   rendered as a number. Checkable: a 58% home prediction labelled "Coin flip" now carries an
   on-screen reason.
6. `README.md` either rewritten to the shipped logistic plus Platt model or reduced to a
   pointer at `START_HERE.md`. Checkable: grep the repo root for "XGBoost" and "62%" and get
   nothing.

### What would raise this by 3 points

Everything above, plus:

1. A before and after delta when a player is marked out. The median move for a team's top
   contributor is 8.2 percentage points (computed from the shipped coefficients against all 30
   teams' serving rosters), which is far too large to make the user hold in their head.
2. Each Why bar labelled in probability points as well as log-odds, carrying the
   non-additivity caveat already sitting unused in the payload as
   `explanation.prob_delta_note` (`Back-End/api/app.py:282`).
3. Each team's win-loss record on the verdict card, from `matchup.<side>.record`
   (`Back-End/api/app.py:260`), which the API already sends and the UI never shows.
4. The matchup in the URL, so a prediction can be shared and the browser back button works.
5. The three teams whose bar colour fails the 3:1 non-text contrast minimum against the white
   panel (den 1.59:1, sas 1.60:1, ind 1.70:1) and the 9 teams where the baseline tick vanishes
   into the fill, both fixed.
6. No stale prediction left on screen when a request fails
   (`Front-End/src/hooks/usePrediction.js:55`).
7. The Create React App boilerplate chrome replaced: `<title>React App</title>`, the
   "Create React App Sample" manifest, the React favicon, the bootstrap
   `Front-End/README.md`, and `Front-End/src/App.test.js` which still asserts a "learn react"
   link.
8. Heading semantics corrected (one h1, no h4 nested under h6) and an aria-live region that
   announces a new prediction.
9. The Players table usable at 375px with the Out checkbox reachable without horizontal
   scrolling.

## What I looked at

Every front-end source file: `Front-End/src/App.js`, `Front-End/src/hooks/usePrediction.js`,
`Front-End/src/lib/teamColors.js`, all five components under `Front-End/src/components/`,
`Front-End/src/App.css`, `Front-End/src/index.css`, `Front-End/src/index.js`,
`Front-End/src/App.test.js`, `Front-End/src/data/team_info.json`,
`Front-End/public/index.html`, `Front-End/public/manifest.json`, and the 30 logo files under
`Front-End/public/assets/team_logos/`.

For the words and numbers that actually reach the screen I read the serving side:
`Back-End/api/app.py`, `Back-End/nba/explain/narrative.py`,
`Back-End/nba/explain/contributions.py`, `Back-End/nba/features/spec.py`,
`Back-End/nba/features/state.py`, `Back-End/nba/features/state_store.py`, and the shipped
bundle metadata and serving state in
`Back-End/artifacts/20260908T202607Z_c08071d/`. For onboarding I read `README.md`,
`START_HERE.md`, `Front-End/README.md`, `docs/QUICK_START.md`,
`docs/PROJECT_STRUCTURE.md`, `docs/NEXT_STEPS_AFTER_TRAINING.md`,
`docs/COMPREHENSIVE_MODEL_APPROACH.md`, and `scripts/start_backend.bat`,
`scripts/start_frontend.bat`, `scripts/train_model.bat`.

To check claims rather than guess, I recomputed the serving arithmetic from the shipped
coefficients and `team_state.pkl` for all 30 teams in a read-only scratch script: the per-team
talent aggregate against the sum of the 12 displayed player rows, the direction and size of
every mark-out the UI permits, and WCAG contrast ratios for every team colour the picker can
produce. No project file was modified other than this report.

Deliberately not covered, because other reviewers own them: model quality, calibration,
feature choice, leakage, the training protocol, API security and performance, Python code
structure, and test coverage except where a missing test bears directly on a UI claim. I did
not run the app (read-only brief, no server started), so claims about rendered geometry and
small-screen layout are inferences from the CSS and SVG code and are labelled as such. I did
not read the other reviewer's report in this folder, to keep this assessment independent.

## Strengths

### The verdict refuses to crown a winner
- Where: `Front-End/src/components/ProbabilitySplitBar.js:31`
- What and why: Home and away are laid out as mirrored blocks with identical type scale, so a
  58/42 split reads as a split rather than a pick. Most prediction UIs put one team's name in
  a trophy. This one does not, and `ProbabilitySplitBar.js:12` says that is deliberate. It is
  the single best decision in the product.
- Fix: None. Protect this if someone later asks for a "winner" badge.

### The confidence tier is measured against the right zero
- Where: `Back-End/api/app.py:71`
- What and why: Distance from the always-home base rate, not from 50%. This is the correct
  statistical framing and almost nobody does it. It is also, as a side effect, the source of
  the product's biggest comprehension failure, which is a presentation problem rather than a
  modelling one.
- Fix: None to the logic. See the Urgent item on explaining it.

### Every bar carries a sentence built from a real measured quantity
- Where: `Back-End/nba/explain/narrative.py:18`
- What and why: The sentences name the teams in the order the numbers appear
  (`narrative.py:23`), handle the both-teams-on-a-back-to-back case (`narrative.py:46`), and
  get possessives right for team names ending in s (`narrative.py:13`). These sentences are
  doing the actual comprehension work in the Why tab, and they are well written.
- Fix: None.

### A mandatory case against the pick
- Where: `Back-End/nba/explain/narrative.py:74`, rendered at
  `Front-End/src/components/KeyFactorsPanel.js:66`
- What and why: The product will not show you a probability without also showing you what
  argues the other way, and when nothing does, it says that is itself a reason for caution
  (`narrative.py:77`). This is unusually honest design.
- Fix: None.

### The fetch layer cannot flicker or land out of order
- Where: `Front-End/src/hooks/usePrediction.js:33`
- What and why: Debounce at 350ms, an AbortController per request, and a monotonic sequence id
  checked before every state write (`usePrediction.js:54`, `usePrediction.js:65`). Flipping
  through the dropdown does not fire a request per keystroke and an abandoned response cannot
  overwrite a newer one. The previous result is kept visible and dimmed rather than blanking
  the page (`Front-End/src/App.js:84`). This is production-quality interaction plumbing.
- Fix: None, apart from the error-path gap noted under Should fix.

### Same-team selection is impossible at the control
- Where: `Front-End/src/components/TeamPicker.js:37`
- What and why: The opposing team's menu item is disabled rather than validated after the
  fact, so the "a team cannot play itself" error path (`Back-End/api/app.py:176`) is
  unreachable from the UI. Prevention over correction, done right.
- Fix: None.

### Colour is never the only channel, and near-ink brand colours are handled
- Where: `Front-End/src/lib/teamColors.js:57`
- What and why: 11 of 30 teams carry white or black as a brand colour. The code walks a
  candidate chain, falls back to a validated neutral pair, and separately guarantees the two
  sides never resolve to the same hex (`teamColors.js:68`). Both SVGs carry aria-labels naming
  the teams and values (`ProbabilitySplitBar.js:46`, `KeyFactorsPanel.js:47`), and all 30 logo
  files referenced by `team_info.json` exist on disk (verified).
- Fix: None here. The remaining contrast gap is a separate finding.

### The Out override moves the prediction the way a user would expect, every time
- Where: `Back-End/nba/features/state.py:25`, `Back-End/nba/features/state_store.py:108`
- What and why: I recomputed, for all 30 teams, the log-odds effect of marking out each of the
  12 players the UI displays. Not one of the 360 produces a perverse sign: removing a player
  never raises his own team's win probability, even for low-rated bench players where the
  talent term and the availability term pull against each other. The median move for a team's
  top contributor is 8.2 percentage points. The feature is sound; the problem is that the UI
  throws the information away.
- Fix: None to the arithmetic. See the Should fix item on showing the delta.

## Urgent (fix now)

### The Players tab's stated arithmetic does not reproduce its own numbers
- Where: `Front-End/src/components/PlayerImpactPanel.js:78`, against
  `Back-End/api/app.py:242` and `Back-End/nba/features/state.py:25`
- What and why: The copy says Share of rating is "projected-minute share multiplied by career
  production per 36 minutes". The column is actually `(exp_min * part) / sum(exp_min * part) *
  gs36`, where `part` is participation and is never shown as a number. Worse, `exp_min` is
  already availability-discounted: it is the mean of minutes over the team's last five games
  with absences counted as zeros (`Back-End/nba/features/state_store.py:34`), so the
  participation penalty lands twice in the weight. Concretely, for the Lakers in the shipped
  serving state: Luka Doncic shows Proj min 21.1 and GS/36 23.2, the copy's arithmetic gives
  2.08 (2.04 against the full roster), and the column displays 1.385. A reader who tries to
  check the panel the way the panel tells them to will be off by 50% and will conclude the app
  is wrong. In a panel whose source comment claims "the arithmetic shown is the arithmetic the
  model used" (`PlayerImpactPanel.js:10`), this is the product making a claim the code does not
  support, in the one place it offers to be checked.
- Fix: Add a visible participation column (the `participation_rate` field is already in the
  payload at `Back-End/api/app.py:240`) and restate the copy as "available minutes share,
  which is projected minutes times the share of recent games played, multiplied by GS/36".
  Separately decide whether applying the absence discount twice is intended; if it is, rename
  the column from "Proj min" to "Last-5 min avg" so it stops reading as a forecast of tonight's
  minutes, because Luka Doncic is not projected to play 21.1 minutes.

### The "rating" chip is not the rating the model used, for 23 of 30 teams
- Where: `Front-End/src/components/PlayerImpactPanel.js:20` and
  `Front-End/src/components/PlayerImpactPanel.js:27`, against `Back-End/api/app.py:235`
- What and why: The chip sums the contributions of the rows on screen, but the API truncates
  each roster to the top 12 by weight while the model's talent aggregate uses the whole roster
  (`Back-End/nba/features/state.py:48`). The copy asserts the rows "add up exactly to the team
  rating shown beside each name" (`PlayerImpactPanel.js:80`), which is true of the chip and
  false of the model. I recomputed all 30 teams: 23 differ by more than 0.01 GS/36, with
  Chicago and Golden State short by 0.370, Washington by 0.195, Indiana by 0.180, Charlotte by
  0.170 and Oklahoma City by 0.167. At the shipped sensitivity for `D_talent` (coefficient
  0.21061 over scale 1.3307, times the Platt slope 1.0836) a 0.370 gap is roughly 0.065
  log-odds, about 1.5 percentage points of win probability. A user auditing the model through
  this panel is auditing a different number.
- Fix: Render `rotation.<side>.talent`, which is already in the payload
  (`Back-End/api/app.py:289`), as the team rating, and label the row sum separately as
  "shown here" with a line saying how many further players are folded into the team figure.
  Alternatively raise the row cap to the full roster, since the payload is small.

### The prediction has no date on it, and the state is 11 months old
- Where: `Back-End/api/app.py:192` and `Back-End/api/app.py:266`, against
  `Front-End/src/App.js:85`
- What and why: With no `gameDate` in the request, and the front end never sends one
  (`Front-End/src/hooks/usePrediction.js:46`), the game date defaults to the serving state's
  as-of timestamp. The shipped bundle's `state_as_of` is 2025-12-07 15:00:00. Today is
  2026-11-17. So every prediction this app serves is a prediction about 2025-12-07 conditions,
  and the verdict card says nothing about that: the header promises "Calibrated win
  probability" in the present tense (`Front-End/src/App.js:56`), and the only mention of the
  date is a small chip and a list bullet behind the third tab
  (`Front-End/src/components/ModelHonestyPanel.js:64`,
  `Back-End/api/app.py:304`). `matchup.game_date` is in the payload and is rendered nowhere
  (verified by grep across `Front-End/src`). A user who opens this to ask about tonight's game
  gets a confident, well-presented number for a day eleven months gone, with no signal that
  anything is stale. That is a wrong answer reaching the user through a correct pipeline.
- Fix: Put the effective date on the verdict card next to the probability, and when it is more
  than seven days behind the browser's current date, show a prominent banner above the card
  saying the model's team state ends on that date and the prediction describes that day, not
  today. The date is in the payload already, so this is a front-end-only change.

### The repository's front door documents the broken predecessor as the live product
- Where: `README.md:3`, `README.md:11`, `README.md:107`, `README.md:118`
- What and why: `README.md` says the system "predicts NBA game outcomes using XGBoost
  classification" with "62%+ accuracy", documents `Back-End/models/`,
  `Back-End/data_pipeline/` and `Back-End/saved_models/` as the architecture, and gives as its
  first running instruction "Train the model (first time only): scripts\train_model.bat".
  The shipped model is `logistic_l2_C0.05+platt` with 66.1% measured accuracy, and
  `scripts/train_model.bat` runs
  `Back-End/data_pipeline/comprehensive_feature_engineering.py` followed by
  `Back-End/models/ComprehensiveGameWinnerModel.py`, which are the superseded pipeline, still
  present on disk. `docs/QUICK_START.md`, `docs/PROJECT_STRUCTURE.md`,
  `docs/NEXT_STEPS_AFTER_TRAINING.md` and `docs/COMPREHENSIVE_MODEL_APPROACH.md` all describe
  the same old system, so five entry points point at the dead product and one
  (`START_HERE.md`) points at the real one. Anyone arriving at this repo, including its author
  in six months, will follow the wrong path and then judge the rebuild by the old model's
  output. I did not run that script; the write target is
  `Back-End/data/engineered_features.csv` (`comprehensive_feature_engineering.py:546`), which
  is inside `data/` and outside the `assert_writable` guard, so it bypasses the project's own
  read-only protection even though it does not touch `raw/` or `processed/`.
- Fix: Reduce `README.md` to the project name, the measured holdout numbers, and a link to
  `START_HERE.md` as the single entry point. Move the four stale docs under a clearly marked
  `docs/legacy/` directory, or delete them after sign-off per the project's file rules. Delete
  or rename `scripts/train_model.bat` so the documented first action cannot run the old
  pipeline.

## Should fix

### The confidence tier contradicts the percentage with no on-screen explanation
- Where: `Front-End/src/components/ProbabilitySplitBar.js:62` and
  `Front-End/src/components/ProbabilitySplitBar.js:68`, driven by `Back-End/api/app.py:71`
- What and why: This is the single biggest comprehension failure in the product. The tier is
  distance from the 0.553 home base rate, so a 58.0% home probability falls 0.027 away and is
  labelled "Coin flip", with the follow-on line "This is essentially a toss-up. The model is
  barely separating these two." Directly above it sits a bold 58.0% in h4 type, and directly
  below it the frequency phrase says the home team wins "about 6" of 10
  (`Back-End/nba/explain/narrative.py:94`). Three signals, mutually contradictory to a normal
  reader, and the only reconciliation on screen is a 9px grey label under a dashed tick
  (`ProbabilitySplitBar.js:52`). Worse, the chip never names a side: for any probability
  between 0.50 and 0.553 the UI shows the home team ahead while the tier is derived from the
  home team being worse than a typical home team, and nothing says so. The developer comment
  at `ProbabilitySplitBar.js:12` explains all of this to engineers and none of it to users.
- Fix: Put a sentence under the chip in body text, not 9px: "A typical home team wins 55.3%.
  This pick is 2.7 points better than that, which is close to a coin flip." Render
  `probability.edge_over_baseline` (`Back-End/api/app.py:272`) as that number, and name the
  side the tier favours in the chip label. Raise the baseline label from 9px to at least 11px
  and move it outside the bar.

### An error leaves the previous matchup's prediction on screen at full brightness
- Where: `Front-End/src/hooks/usePrediction.js:55`, with
  `Front-End/src/App.js:44` and `Front-End/src/App.js:84`
- What and why: On a non-ok response or a network failure the hook sets `error` but leaves
  `data` untouched. `ready` stays true, `loading` goes false, so the opacity dim lifts and the
  full verdict card, tabs and tables render at normal brightness beneath the error alert,
  showing the previous pair of teams while the pickers show the new ones. A 422
  `FeatureUnavailable` (`Back-End/api/app.py:201`) or a backend restart produces a page that
  looks like a working prediction. The team names in the card do change, so an attentive reader
  can spot the mismatch, which is why this is not in Urgent, but a user who has just changed
  one dropdown will read the number, not re-read the names.
- Fix: On error, either clear `data` or keep the card rendered at reduced opacity with an
  explicit overlay reading "showing the last successful prediction for X vs Y". The second is
  better UX; the first is one line.

### Marking a player out discards the information the feature exists to provide
- Where: `Front-End/src/App.js:28`, `Front-End/src/components/PlayerImpactPanel.js:81`
- What and why: The copy promises "Tick Out to see the prediction without a player", and
  `START_HERE.md:52` promises you can "watch the prediction move". The implementation refetches
  and replaces the probability in place, so the user must have memorised the previous number to
  see any movement, and the whole result block dims for the 350ms debounce plus the round trip
  while they try. The move is worth seeing: I measured a median 8.2 percentage point swing for
  a team's top contributor across all 30 teams, ranging from 4.6 (Golden State) to 14.9
  (Denver, Nikola Jokic). The product computes a genuinely interesting counterfactual and then
  hides it.
- Fix: Keep the pre-override probability in component state when `forcedOut` goes from empty to
  non-empty, and render a delta beside the headline, for example "62.1% (was 71.2%, minus 9.1
  with Jokic out)", plus a one-click "reset overrides" control. Dim only the Players panel
  during the refetch, not the verdict card the user is watching.

### The Players table is sorted by a number that appears in no column
- Where: `Back-End/api/app.py:235`, rendered in payload order at
  `Front-End/src/components/PlayerImpactPanel.js:41`
- What and why: Rows are sorted by `exp_min * part` descending. `part` is not a column, and
  `exp_min` is, so the order looks arbitrary or wrong. The shipped Lakers state renders in this
  order: Austin Reaves 37.2 min, Rui Hachimura 31.4, Deandre Ayton 29.1, Gabe Vincent 23.7,
  Jake LaRavia 21.5, Jaxson Hayes 16.4, Luka Doncic 21.1, LeBron James 20.3. Doncic at 21.1
  minutes sits below Hayes at 16.4, and the two best players on the team are seventh and
  eighth behind two rotation guards. The Nuggets table leads with Cameron Johnson and puts
  Nikola Jokic second despite Jokic carrying by far the largest Share of rating (3.61 against
  2.00). Across all 30 teams, 11 have a first row that is not the largest Share of rating. Any
  basketball fan will close the tab at this point, and the panel's credibility is exactly what
  it was built to establish.
- Fix: Sort by `contribution` descending, which is the column the copy tells the user to read,
  and add the participation column recommended in the first Urgent item so the small
  "played 3/5" chip (`PlayerImpactPanel.js:47`) is no longer the sole and easily missed
  explanation for why a star is low. Making the table headers sortable would be better still.

### Three teams' factor bars are effectively invisible
- Where: `Front-End/src/lib/teamColors.js:38`, consumed at
  `Front-End/src/components/KeyFactorsPanel.js:55`
- What and why: `isNearInk` rejects a colour only if its luminance is above 0.85 or below 0.03,
  which tests whether the colour is nearly white or nearly black but never tests contrast
  against the surface it is drawn on. The Why bars are filled rects on the Paper background
  with no backing rect, so for Denver (#FEC524), San Antonio (#C4CED4) and Indiana (#FDBB30)
  the contrast ratios against white are 1.59:1, 1.60:1 and 1.70:1, all far below the WCAG
  1.4.11 minimum of 3:1 for non-text graphics. In the Why tab the bar is the only visual
  encoding of magnitude, so for any matchup involving those three teams one side's bars
  essentially do not render. Phoenix at 3.49:1 only just passes.
- Fix: Change the guard from a luminance band to a contrast test against the actual background,
  rejecting any candidate below 3:1 against `#FFFFFF` and `#F3F4F6`, and keep the existing
  neutral fallback. Alternatively give each bar a 1px darker stroke so the silhouette survives
  regardless of fill.

### The baseline tick vanishes inside 9 of 30 teams' colours
- Where: `Front-End/src/components/ProbabilitySplitBar.js:50`
- What and why: The tick is hardcoded `#111827` and spans y=2 to y=38 while the bar occupies
  y=8 to y=32, so 24 of its 36 pixels are drawn on top of a team fill. Against Cleveland,
  Dallas, Golden State, the Lakers, Miami, Milwaukee, Minnesota, Sacramento and Utah the
  contrast falls between 1.62:1 and 2.70:1, so the tick disappears into the bar and survives
  only as two 6px stubs above and below. This is the element that justifies the whole
  confidence tier, so it is exactly the wrong thing to lose.
- Fix: Draw the tick in white with a dark outline, or as a two-tone line (dark over light), so
  it reads on any fill. Or move it to a thin axis strip below the bar where the background is
  always the page colour.

## Nice to fix

### The app ships with Create React App's identity
- Where: `Front-End/public/index.html:27`, `Front-End/public/index.html:10`,
  `Front-End/public/manifest.json:2`, `Front-End/README.md:1`
- What and why: The browser tab reads "React App" with React's favicon, the meta description
  is "Web site created using create-react-app", the PWA name is "Create React App Sample", and
  `Front-End/README.md` is untouched CRA boilerplate. `Front-End/src/logo.svg` is still the
  React logo and `Front-End/src/App.test.js:4` still asserts a "learn react" link, so the
  front-end test suite fails against the real app. For a product arguing that you should trust
  its numbers, the tab title is the first credibility signal a user sees.
- Fix: Set the title to "NBA Game Predictor", write a real meta description and manifest, swap
  the favicon for the existing `Front-End/public/assets/logo-nba.svg`, replace
  `Front-End/README.md`, delete `Front-End/src/logo.svg`, and rewrite `App.test.js` to assert
  the empty-state copy.

### Heading levels are used as font sizes
- Where: `Front-End/src/App.js:52`, `Front-End/src/components/ProbabilitySplitBar.js:34`,
  `Front-End/src/components/ProbabilitySplitBar.js:35`
- What and why: MUI's Typography maps `variant="h5"` to a real `<h5>`, so the page's top-level
  title is an h5 with no h1 above it, the team names are h6 elements, the probability
  percentages are h4 elements nested beneath those h6s, and the word "vs"
  (`Front-End/src/App.js:65`) is also an h6. A screen reader's heading outline is therefore
  nonsense and there is no h1 at all.
- Fix: Give the page title `variant="h5" component="h1"`, make the panel titles h2, and set
  `component="p"` or `component="span"` on the team names, percentages and "vs".

### A new prediction is never announced to assistive technology
- Where: `Front-End/src/App.js:70`, `Front-End/src/App.js:81`
- What and why: After the second dropdown closes, focus stays on the select and the result
  appears below inside a `Fade` with no live region, so a screen reader user gets no indication
  that anything happened. The LinearProgress has no accessible label and nothing carries
  `aria-busy`. MUI's Alert does announce errors by default, so the failure path is better served
  than the success path.
- Fix: Wrap the result block in `<div role="status" aria-live="polite">` with a short text
  summary ("Prediction ready: Boston Celtics 58.0%, Denver Nuggets 42.0%"), and give the
  progress bar an `aria-label`.

### Changing one team silently discards the other team's overrides
- Where: `Front-End/src/App.js:41`
- What and why: `pickHome` and `pickAway` both reset `forcedOut` to `{home: [], away: []}`.
  Clearing the side whose roster changed is necessary; clearing the untouched side throws away
  user work with no notice. The comment above it says "Changing a team invalidates the other
  team's roster overrides", which is the opposite of what is needed. A user who marks three
  Denver players out and then swaps the opponent loses all three.
- Fix: Reset only the side that changed, and show a brief note when overrides are cleared.
  Correct the comment.

### An out player still shows full projected minutes
- Where: `Front-End/src/components/PlayerImpactPanel.js:52`, with
  `Back-End/nba/features/state.py:25`
- What and why: Marking a player out sets his weight to zero, so Share of rating becomes 0.00
  and the row fades to 45% opacity, but "Proj min" still reads 34.8 and GS/36 still reads 24.5.
  The row simultaneously says the player is out and that he plays 35 minutes.
- Fix: Strike through or dash the minutes and share cells for an out player, and use the
  `status: "user_marked_out"` field the API already sends (`Back-End/api/app.py:243`) rather
  than relying only on client state.

### The gambling disclaimer sits below the tables
- Where: `Front-End/src/App.js:113`
- What and why: "Nothing here is betting advice" is `variant="caption"` placed after a Divider
  below the tab panel, so on the Players tab with two 12-row tables it is well below the fold.
  For a product whose output is a win probability, the one line about not betting on it is the
  least visible text on the page.
- Fix: Move it directly beneath the verdict card, above the tabs, where the probability it
  qualifies actually appears.

### The team dropdown is 30 lines of text with no context
- Where: `Front-End/src/components/TeamPicker.js:36`
- What and why: The menu renders `full_name` only, even though a logo exists for all 30 teams
  and shows up after selection (`TeamPicker.js:22`). The API's `/api/teams` endpoint returns
  records, Elo and Elo rank (`Back-End/api/app.py:134`) and the picker uses none of it, so the
  user chooses blind and gets no sense of whether this is a good matchup.
- Fix: Put the logo and the win-loss record in each menu item. Consider a short "recently
  viewed" group at the top.

### Nothing appears between picking the second team and the first result
- Where: `Front-End/src/App.js:73`
- What and why: The empty-state panel is gated on `!homeCode || !awayCode`, so it disappears
  the instant the second team is chosen, while the result needs 350ms of debounce plus a round
  trip. In that window the page is a picker, a 4px progress bar, and nothing else. On a slow
  connection, or with a cold Flask process still loading the bundle
  (`Back-End/api/app.py:46`), the page looks broken.
- Fix: Render a skeleton of the verdict card and tab strip while `loading && !data`, so the
  layout the result will occupy is visible immediately.

### The onboarding script uses the global interpreter, not the project venv
- Where: `scripts/start_backend.bat:3`
- What and why: It runs `py app.py` from `Back-End\api`, while `START_HERE.md:19` tells the
  user to run `.\.venv\Scripts\python.exe api\app.py`. Two documented ways to start the same
  server, using different interpreters. This happens to work on this machine because
  dependencies were installed globally as well, which means the script will silently break on
  any other machine or after a global package change.
- Fix: Point the script at `Back-End\.venv\Scripts\python.exe` and have it fail with a clear
  message if the venv is missing.

## Improvements to existing systems

### Translate the Why bars into probability points
- Where: `Front-End/src/components/KeyFactorsPanel.js:21`,
  `Front-End/src/components/KeyFactorsPanel.js:40`
- What and why: The panel's first sentence is "Each bar is that factor's exact contribution in
  log-odds", and the per-bar value is a monospace figure like +0.214 whose only tooltip says
  "Contribution in log-odds. Positive favours the home team." A normal reader has no idea
  whether 0.214 is large. The choice to work in log-odds is correct and well argued
  (`KeyFactorsPanel.js:4`), but the decision to show only log-odds is a presentation choice,
  not a mathematical necessity: the payload already carries `prob_delta_note`
  (`Back-End/api/app.py:282`) explaining that probability deltas do not sum, which is precisely
  the caveat that would let you show both.
- Fix: Show the log-odds value and, beside it, the probability points that factor is worth when
  removed from this specific prediction, with a footnote that these do not add up because the
  link is non-linear. Lead the panel with "What moved this prediction" rather than with the
  words "log-odds".

### Give the Why bars a stable scale
- Where: `Front-End/src/components/KeyFactorsPanel.js:16`,
  `Front-End/src/components/KeyFactorsPanel.js:34`
- What and why: Bar width is `(|logodds| / max) * 48` where `max` is the largest contribution
  in this matchup. The same absolute contribution therefore draws at a different length in
  different matchups, and two predictions cannot be compared visually. There are no tick marks
  or axis, so the bars encode only within-matchup rank.
- Fix: Fix the axis to a constant domain (for example plus or minus 1.0 log-odds, clipped with
  an overflow indicator) and add two tick marks with labels, so bar length means the same thing
  every time.

### Show the record and Elo the API already sends
- Where: `Back-End/api/app.py:260`, against
  `Front-End/src/components/ProbabilitySplitBar.js:34`
- What and why: `matchup.<side>.record`, `elo`, `rest_days` and `is_back_to_back` are all in
  the payload and none of them reach the screen (verified by grep across `Front-End/src`). A
  user looking at "Boston Celtics 58.0%" has no idea whether Boston is 20-4 or 4-20, so the
  probability has nothing to anchor against. The rest and back-to-back facts do surface, but
  only inside one sentence on the second tab.
- Fix: Add a line of context under each team name on the verdict card: record, Elo rank, days
  of rest, and a back-to-back badge.

### Surface the reconciliation check the API performs
- Where: `Back-End/api/app.py:281`, `Front-End/src/components/KeyFactorsPanel.js:26`
- What and why: The front end renders a warning only when `reconciles` is false, so the
  verification is invisible in the normal case. The panel also claims the bars "sum, with the
  baseline, to the final number above", but `base_value_logodds` and `total_logodds` are both
  in the payload and neither is displayed, so the sum the copy invites the reader to check
  cannot be checked.
- Fix: Add a small collapsible footer showing the baseline log-odds, the group values, the
  total, and the resulting probability, with a tick when they reconcile. That turns a claim
  into a demonstration, which is the whole point of this panel.

### Make the Players panel work on a phone
- Where: `Front-End/src/components/PlayerImpactPanel.js:23`,
  `Front-End/src/components/PlayerImpactPanel.js:29`
- What and why: Each side is `flex: 1 1 340px; minWidth: 300` with `overflowX: auto`, holding a
  five-column table whose last column is the Out checkbox. Inferring from the CSS rather than a
  rendered device, at 375px viewport width the Out column is the most likely to fall outside
  the visible scroll area, which means the product's most distinctive interaction is hidden
  behind a horizontal scroll inside a tab. On the verdict card itself, two h6 team names and
  two h4 percentages in a `space-between` row (`ProbabilitySplitBar.js:31`) have no responsive
  type scale, so a matchup like Minnesota Timberwolves versus Portland Trail Blazers will wrap
  awkwardly.
- Fix: Below the `sm` breakpoint, drop to a card list per player with the Out control as a
  labelled switch, and scale the verdict typography down. Verify at 375px.

### Reduce the cost of a single tick
- Where: `Front-End/src/hooks/usePrediction.js:24`,
  `Front-End/src/hooks/usePrediction.js:41`
- What and why: `overridesKey` is a JSON string recomputed on every render and used as a
  dependency, so each checkbox tick schedules a fresh debounce and a full round trip, and the
  entire result block dims for the duration (`Front-End/src/App.js:84`). Ticking four players
  one at a time costs four requests and four full-page dims. The debounce does coalesce rapid
  toggles, which is good, but 350ms is tuned for typing in a dropdown, not for clicking a
  checkbox where the user expects immediate feedback.
- Fix: Use a shorter debounce for override changes than for team changes, and scope the dim to
  the panel being recomputed. Give the checkbox local optimistic feedback so the click
  registers instantly.

## New things to add

### Put the matchup in the URL
- Where: `Front-End/src/App.js:15`
- What and why: Team selection lives entirely in component state, so there is no way to
  bookmark, share or reload a prediction, and the browser back button does nothing. For a tool
  whose output is a single interesting page, this is the most-missed affordance.
- Fix: Mirror `homeCode`, `awayCode` and the override list into the query string and hydrate
  from it on mount. No router needed; `history.replaceState` is enough.

### A swap-sides button
- Where: `Front-End/src/App.js:62`
- What and why: The model is explicitly anti-symmetric by design
  (`Back-End/nba/features/spec.py:4`), so "what if this game were in Denver instead" is a
  natural and genuinely informative question. Today it takes two dropdown operations and
  destroys all overrides (`Front-End/src/App.js:41`).
- Fix: Add a swap control between the two pickers that exchanges the codes and the override
  lists, and show the two probabilities side by side so the home-court term becomes visible.

### A first-run explanation of what the number means
- Where: `Front-End/src/App.js:74`
- What and why: The empty state says only "Pick a home and an away team to see a prediction and
  the reasoning behind it." A first-time user learns nothing about what the model is, how
  accurate it is, that a typical home team already wins 55% of the time, or that the data stops
  on a fixed date, until after they have seen a probability and found the third tab. The best
  content in the product (`Front-End/src/components/ModelHonestyPanel.js`) is the hardest to
  reach.
- Fix: Use the empty state for three short lines: what the model does, its measured accuracy
  against the always-home baseline, and the date its data ends. One sentence each, with a link
  into the Model tab.

### A probability interval or a "how confident in this confidence" signal
- Where: `Front-End/src/components/ProbabilitySplitBar.js:35`
- What and why: The docs already note that no probability interval exists, so I will not
  restate that as news. The UX consequence is specific and worth stating: the UI renders a
  point estimate to one decimal place in h4 type, which communicates a precision the model does
  not have, and the confidence chip describes the size of the edge rather than the uncertainty
  around it. Those are different things and the UI conflates them.
- Fix: Until an interval exists, round the headline to whole percentage points and add a
  subdued "plus or minus a few points" qualifier. One decimal place on a model with 0.0148 ECE
  is overclaiming by presentation alone.

### A worked example of a wrong prediction
- Where: `Front-End/src/components/ModelHonestyPanel.js:40`
- What and why: The Model tab tells the user accuracy is 66.1% and that "professional betting
  markets land in the high 60s", which is an unsourced comparative claim shown as fact in
  product copy. What would actually calibrate a reader's trust is seeing the model be wrong:
  one historical game where it said 72% and lost.
- Fix: Either source the betting-market claim or soften it to "the best public models are only
  a few points better". Add a short "when it gets it wrong" panel with two or three real
  holdout examples, which the evaluation code already has the data to produce.

## Notes for the next review

1. The three Urgent items are all front-end-only except the README one, and none of them
   require touching the model. Check first whether the Players tab numbers now reconcile from
   the columns on screen: pick the Lakers, read Luka Doncic's row, and multiply as the copy
   instructs. If that still fails, nothing else in this report matters as much.
2. Verify the date fix against the real clock, not against the bundle. The bundle's
   `state_as_of` is 2025-12-07 15:00:00 and will not change until someone retrains, so the
   staleness banner must compare against the browser's current date. If the next review happens
   after a retrain, confirm the banner still fires correctly when the gap is small.
3. Two numbers I measured that the next reviewer can re-derive to check for regressions: the
   displayed team rating is short of the model's talent for 23 of 30 teams, worst case 0.370
   (Chicago, Golden State); 11 of 30 teams have a Players first row that is not the largest
   Share of rating. Both are pure functions of `Back-End/api/app.py:235` plus the serving state,
   so both should go to zero after the sort and chip fixes.
4. I checked and could not reproduce a plausible-sounding bug, so do not go looking for it:
   marking out a player never raises his own team's win probability. I tested all 12 displayed
   players on all 30 teams against the shipped coefficients, and the sign is correct in all 360
   cases, including low-rated bench players where the availability and talent terms oppose each
   other. The existing test only covers the top contributor
   (`Back-End/tests/test_train_serve_parity.py:132`), so this invariant is untested in the repo
   even though it holds; a parametrised version would be cheap insurance.
5. I did not run the app. Every claim about rendered geometry (contrast ratios, the baseline
   tick overlap, the 375px layout) is computed from the source and the colour data rather than
   observed on screen. The contrast numbers are arithmetic and should hold exactly; the
   small-screen claims are inferences and deserve a real device check.
6. If a reviewer later proposes showing probability-point contributions in the Why tab, read
   `Back-End/nba/explain/contributions.py:1` first. The argument for log-odds is correct and
   must not be lost. The recommendation here is to show both, not to replace one with the
   other.

## Independent verification

An independent skeptic re-checked the four urgent claims above by opening the cited lines and
running the shipped bundle and API through the project venv. Method: the bundle was loaded with
`nba.api.bundle.load_current()` and `/api/predict` was exercised through `app.test_client()`
(no files written, no training run). Numbers below are what those runs printed.

### Claim 1: the Players tab's stated arithmetic does not reproduce its own numbers

- Verdict: Partly
- Where: Front-End/src/components/PlayerImpactPanel.js:52, :54, :78-80;
  Back-End/api/app.py:236-242; Back-End/nba/features/state.py:27;
  Back-End/nba/features/state_store.py:34-36
- Evidence: the arithmetic mismatch is real and reproduces exactly. The "Share of rating" cell
  is `p.contribution` (PlayerImpactPanel.js:54), which the API computes as `share * s.gs36`
  with `share = s.weight / sum(weights)` and `weight = exp_min * part` (app.py:236-242,
  state.py:27). The "Proj min" cell is `p.exp_minutes` (:52), which is `exp_min` alone, with no
  `part` factor. Running the shipped Lakers state: Doncic `exp_min 21.1, part 0.60, gs36 23.2`,
  displayed contribution 1.385, while the copy's stated arithmetic (projected-minute share times
  GS/36, summing Proj min over the twelve displayed rows, 235.56) gives 2.076. That is the
  claimed 2.08 and a 50% gap. The mismatch is not confined to absentees: for Austin Reaves
  (part 1.00) the stated arithmetic gives 2.342 against a displayed 2.605, 10% off, because the
  denominator the code uses (211.78) is availability weighted and the one the copy describes is
  not. So no row on the panel reproduces under the stated rule. The double discount is also
  real: `exp_min` is the mean of minutes over the team's last five games with absences reindexed
  to zero (state_store.py:34-36), and `weight` multiplies by `part` again (state.py:27), so
  availability enters squared.
  What is overstated: (a) "part is never shown as a number" is not accurate. Lines 47-50 render
  a "played N/5" chip for every player with `participation_rate < 0.8`, which is exactly the set
  of players whose rows diverge most, so Doncic carries a visible "played 3/5" marker.
  (b) The double discount is a documented, deliberate design, not a slip:
  Back-End/nba/features/rotation.py:11 states "AVAILABILITY IS A SOFT WEIGHT, NOT A BINARY FLAG.
  w = exp_min * participation", and rotation.py:70-75 builds the training weight the same way,
  so there is no train/serve skew and no prediction is wrong. (c) The correct formula is already
  written down for the user in START_HERE.md:37-39 ("projected minutes x recent participation").
  (d) The genuinely unsupportable statements are the source comment at PlayerImpactPanel.js:10-12
  and the body copy at :80, which is unreproducible as written. The cost is a reader who cannot
  reconcile the column, not a wrong probability.
- Corrected severity: should-fix

### Claim 2: the "rating" chip is not the rating the model used, for 23 of 30 teams

- Verdict: Partly
- Where: Front-End/src/components/PlayerImpactPanel.js:20, :27, :80;
  Back-End/api/app.py:235; Back-End/nba/features/state.py:49;
  Back-End/nba/explain/narrative.py:34
- Evidence: the measurement reproduces almost to the decimal. Recomputing all 30 shipped teams
  (chip as the sum of rounded contributions over the top twelve by weight, talent as
  `RosterState.aggregates` over the full roster, state.py:49): 23 of 30 teams differ by more
  than 0.01, with Golden State 0.372, Chicago 0.371, Washington 0.198, Indiana 0.177,
  Charlotte 0.170, Oklahoma City 0.166. The seven that match are the teams whose rosters hold
  twelve or fewer slots, which is the right signature for a truncation at app.py:235. The
  sensitivity arithmetic also checks out exactly: `coefficients["D_talent"] = 0.2106109995`,
  the pipeline's `standardscaler.scale_` for that column is 1.3307133369, and the Platt slope is
  1.0835902600, so 0.372 GS/36 is 0.0638 log-odds, about 1.5 probability points at p near 0.6.
  What is overstated: the quoted copy is literally true, not false. The chip at :27 is
  `rows.reduce(...)` over precisely the rows rendered (:18-20), so the rows do "add up exactly to
  the team rating shown beside each name". The defect is the label, not the identity: "rating"
  reads as the model's talent input and is not it. The model's real figure is also already on
  screen one tab away: narrative.py:34 prints it to one decimal in the Why tab, verified live for
  LAL vs GSW ("grades 13.6 against ... 12.4") against Players-tab chips of 13.50 and 12.01. So
  the user can see the inconsistency but is not deprived of the authoritative number, and the
  prediction uses the full roster, so nothing is computed wrongly. The 1.5 points is the move
  that would occur if the model used the chip, not an error in the shipped probability.
  One consequence of the same cap at app.py:235 is worse than the claim and was not raised:
  because the list is sorted by weight and a forced-out player's weight is 0 (state.py:27), the
  player a user marks Out drops below the cut on any team with more than twelve slots and
  vanishes from the table, checkbox and all. Verified live: marking Doncic out of LAL returned
  twelve home rows with no Doncic and no row carrying `status: "user_marked_out"`, so the user
  cannot untick what they ticked. The existing test misses this because Denver's roster has
  exactly twelve slots (Back-End/tests/test_train_serve_parity.py:132-144).
- Corrected severity: should-fix

### Claim 3: the prediction has no date on it, and the state is eleven months old

- Verdict: Partly
- Where: Back-End/api/app.py:192-193, :266, :302-304; Front-End/src/hooks/usePrediction.js:46-50;
  Front-End/src/App.js:56; Front-End/src/components/ModelHonestyPanel.js:50-55, :64
- Evidence: every mechanical part of the claim is correct. The request body carries only
  `homeTeam`, `awayTeam` and `overrides` (usePrediction.js:46-50), so `data.get("gameDate")` is
  always absent and the game date falls back to the states' as-of (app.py:192-193). A live call
  for LAL vs GSW returned `matchup.game_date = 2025-12-07 14:30:00` with
  `meta.state_as_of = 2025-12-07 15:00:00`, that is 345 days before today. A grep of
  Front-End/src finds no reference to `game_date`, confirming it is rendered nowhere.
  What is overstated: "no signal anything is stale" is false. Three signals ship today, all in
  the Model tab: the `state as of 2025-12-07` chip (ModelHonestyPanel.js:64) and two of the four
  limitation bullets rendered at :50-55, namely "The model sees nothing from today: no trades, no
  rest decisions, no late scratches" and "Team state is as of 2025-12-07 15:00:00"
  (app.py:302-304). The cited header at App.js:56 reads "Calibrated win probability with the
  reasoning shown", which makes no claim about today, tonight, or any specific fixture, and the
  app has no schedule and never offers a real game to pick. I also checked whether the stale
  date distorts the arithmetic: `ctx.game_date` is consumed only by the as-of ordering guard
  (assemble.py:27-31) and by `is_playoff`, which is not in the shipped spec (spec.py:61-69), so
  the date value itself changes no feature. The defect is placement and emphasis, which is a
  legitimate UX finding, and the staleness itself is already on the record in
  docs/REBUILD_NOTES.md as a known gap. Putting the effective date on the verdict card is a good
  fix; describing the current state as a hole that produces wrong answers is a stretch.
- Corrected severity: should-fix

### Claim 4: the repository's front door documents the broken predecessor as the live product

- Verdict: Partly
- Where: README.md:3, :11, :17-23, :63-66, :82, :113-117; scripts/train_model.bat:16, :26;
  docs/QUICK_START.md:1-13; docs/PROJECT_STRUCTURE.md:1-15;
  docs/NEXT_STEPS_AFTER_TRAINING.md:1-12; docs/COMPREHENSIVE_MODEL_APPROACH.md:1-10;
  Back-End/nba/paths.py:19-21, :38-39
- Evidence: the documentation audit is accurate line for line. README.md:3 says "XGBoost
  classification", :11 says "XGBoost classifier with 62%+ accuracy", :17-23 documents `models/`,
  `data_pipeline/` and `saved_models/` as the architecture, :63-66 gives "Train the model (first
  time only): scripts\train_model.bat" as the first running step, and :113-117 restates "~62% on
  test set" with a 2024-11-27 test split. The shipped bundle reports
  `model: logistic_l2_C0.05+platt`. scripts/train_model.bat:16 and :26 do run
  `data_pipeline\comprehensive_feature_engineering.py` and
  `models\ComprehensiveGameWinnerModel.py`, both of which still exist on disk, as does
  Back-End/saved_models/{model,scaler,feature_columns}.pkl. The four stale docs all open on the
  old structure as described. README.md does link START_HERE.md at :82, but as one of four
  documentation links rather than as the entry point.
  What is wrong in the claim: the parenthetical about the write guard. Back-End/data/engineered_features.csv
  is NOT outside `assert_writable`. paths.py:19-21 declares it `LEGACY_ENGINEERED` with the
  comment that it "must not be silently rewritten", and `is_protected` returns True for exactly
  that path at :38-39, so any writer going through the guard is refused. The actual gap is
  narrower: comprehensive_feature_engineering.py imports only pandas, numpy, os, datetime and
  warnings and never touches `nba.paths`, so it writes the 45.7MB file at
  Back-End/data/engineered_features.csv (dated Sep 8) straight past a guard that names it
  explicitly. That is a real overwrite risk for a user file, and it is the strongest part of this
  claim stated least precisely. Against urgency: nothing in the running product is affected, the
  file is gitignored and regenerable, the .bat echoes what it is about to do, and the owner's own
  file rules require sign-off before any doc is moved or deleted, so the recommended cleanup is a
  proposal rather than a fix a reviewer can assume will happen.
- Corrected severity: should-fix
