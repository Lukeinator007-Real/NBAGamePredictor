# Front End Code Review (reviewer 08-frontend-code)

Commit e7412c2, branch main. Reviewed 2026-11-19. Round 1 reviewed 4be4a16 and graded 6.

## Grade: 7.5/10 (round 1: 6)

The three items I filed as urgent in round 1 are genuinely fixed, and fixed at the right
level rather than patched at the symptom. The "Out" control is reversible by two independent
routes (a removable chip driven by local state, `PlayerImpactPanel.js:85-104`, and the
checkbox itself kept enabled when ticked, `:129`), the rating chip now shows the model's own
`rotation.<side>.talent` with the row sum labelled as partial (`:58`, `:176-182`), and
colours are derived from the payload rather than the pickers (`App.js:109-112`), which was
the whole stale-recolour mechanism. On top of that the front end now has things it did not
have at all: an error boundary, a two-mode theme whose contrast ratios are recomputed by a
test, URL state, live regions, a defensive payload-reading layer, 224 passing tests in 18
suites, and a CI job that fails if jest discovers nothing. The production build still
compiles with zero ESLint warnings under `CI=true`.

It is not an 8, and the reasons are specific rather than general. Two defects ship wrong
output today. On 80 of the 870 ordered matchups the verdict chip reads "Toss-up:
<team name>" and then tells the reader three lines below that the model is barely separating
the two teams, because the UI reassembles a string the API already assembled correctly and
deliberately differently (`ProbabilitySplitBar.js:209-213` against `Back-End/api/app.py:541`).
And now that the logos are gone and a team is identified by its colour, that colour disagrees
with itself: the picker plate is painted from the raw `primary_color` (`TeamPicker.js:23`)
while every chart uses the resolved pair (`teamColors.js:216-231`), so Brooklyn is a black
circle above a blue or orange bar. Behind both sits the thing that should have caught them:
`src/lib/samplePrediction.js`, which calls itself a frozen copy of a real response, has
drifted so far from the server that the entire suite renders the app in its fallback
configuration and never once exercises the branches production actually takes. Add no prop
contracts anywhere, no unit test for either hook, and a dependency surface whose lockfile has
not been touched since September, and 7.5 is where it lands. The grade moved because four of
the six things holding it at 6 are gone, not because a lot of work happened.

### What would raise this by 1 point
- Regenerate `samplePrediction.js` from a live `POST /api/predict` and add a test that fails
  when a field any component reads is absent from the fixture. It is the only contract the
  front end has with the API and nothing currently enforces it.
- Stop the chip naming a favourite on a coin flip: render `probability.pick_strength.text`,
  which the server already composes for exactly this case, or suppress the team name when
  `is_toss_up` is true. Same fix in `App.js:189` and `shareText.js:67`.
- Paint the picker plate from `matchupColors`, not from `team.primary_color`, so one team is
  one colour everywhere on the page.
- `key={tab}` on the per-panel `ErrorBoundary` (`App.js:310`), so a caught error cannot
  follow the reader to a healthy tab under the wrong label.
- Move focus to the new chip when a ticked row disappears from the table
  (`PlayerImpactPanel.js:125-171`), because today the keyboard user's focus lands on
  `document.body`.
- Unit tests for `usePrediction` and `useModelInfo`: an out-of-order response, an unmount
  mid-flight, and the same-team guard releasing `loading`. None of the three is covered.

### What would raise this by 3 points
- Everything above, plus prop contracts: `prop-types` on all twelve components and the two
  hooks' return shapes, or a TypeScript migration with the response type generated from the
  payload. There is still not one `propTypes` declaration in `src/`.
- Dependency surface cleaned: `axios` deleted (`package.json:13`, imported nowhere),
  `react-scripts` and the four `@testing-library` packages moved to `devDependencies` (there
  are none at all today), `@testing-library/user-event` off 13.5.0, and an
  `npm audit --omit=dev` step in the front end CI job even if it only warns.
- The payload the server pays to produce either rendered or dropped: `groups[].evidence`,
  `segments[].per_season`, `matchup.*.elo`, `players[].minute_share`, `players[].pm36` and
  `probability.calibration_method` are all computed and all discarded.
- `aria-busy` on the results container, and all three tab panels present in the DOM so the
  `aria-controls` on the two inactive tabs does not point at an id that does not exist.
- A demo mode. With no backend the app is still a picker and an error message, and the
  fixture that would drive one already exists.

## Round 1 findings, re-checked

Where the round 1 "Independent verification" section narrowed a claim, I re-checked the
narrowed version.

### Urgent

| Finding | Verdict | Evidence |
| --- | --- | --- |
| Ticking "Out" is irreversible: the checkbox deletes itself | **Fixed** | `PlayerImpactPanel.js:85-104` renders a removable chip per marked-out id from `forcedOut`, not from the payload, plus a per-side reset at `:100`; `:126` also reads `p.status === 'user_marked_out'`; `:129` keeps a ticked box enabled when the cap is reached; names are cached in `App.js:73`, `:129`. I re-verified the backend still hides the row: GSW vs BOS returns 12 home rows, and with id 1641764 marked out it returns 12 rows with that id absent, p_home 0.482 to 0.4118. The UI now survives that. |
| The Players panel prints a "rating" that is not the rating the model used | **Fixed** | `PlayerImpactPanel.js:58` takes `talent` from `rotationTalent(prediction, side)` (`predictionFields.js:224-228`, reads `rotation[side].talent`) and falls back to the row sum only when absent; `:176-182` labels the row sum as partial and names the difference. The verification note's extra point is also fixed in the backend: marking GSW's top contributor out now moves talent 12.38 to 11.78, down rather than up. |
| A failed refetch leaves the previous matchup on screen, recoloured (narrowed to should-fix) | **Fixed** | `usePrediction.js:61-66` tags `data` with the matchup that produced it and `dropStale()` clears it when a request for a different matchup fails (`:111`, `:115`, `:125`); `App.js:109-112` derives `colors` from `codeOf(data, ...)`. Covered by `App.test.js:164` and `:180`. The NaN edge the verifier found while probing this is also handled: `usePrediction.js:99-114` separates an unreadable body from an unreachable server, and the API now emits nulls rather than bare NaN. |

### Should fix

| Finding | Verdict | Evidence |
| --- | --- | --- |
| `loading` can latch on forever: the early return path never releases it | **Fixed** | `usePrediction.js:71` calls `setLoading(false)` inside the guard, with the reason in a comment. The guard is now reachable, because `readUrlState` can seed codes, and it is handled. |
| The test suite is red and tests nothing | **Fixed** (with a gap) | `CI=true npx react-scripts test --watchAll=false`: 18 suites, 224 tests, 0 failures, 0 skips. The CRA boilerplate assertion is gone; `App.test.js` is 385 lines of real behaviour. The gap is that neither hook has a test file, so of the four cases I asked for, only "loading is false after a terminal state" is covered indirectly, and the stale-ordering and unmount-abort cases are not covered at all. |
| No error boundary: one bad field white screens the whole app | **Fixed** (with a new defect) | `ErrorBoundary.js` exists with `getDerivedStateFromError`, `componentDidCatch` and a Retry; wrapped at page level (`App.js:282`) and per panel (`:310`). `formatNumber` (`predictionFields.js:231-234`) is the shared safe formatter I asked for. The new defect is that the per-panel boundary is not keyed, see Regressions. |
| No prop validation anywhere | **Open** | `grep -rn "propTypes\|PropTypes" Front-End/src` returns nothing. No TypeScript. Twelve components now instead of five, and `Side` in `PlayerImpactPanel.js:41-44` takes twelve props with no contract. |
| Shipping CRA boilerplate in the page metadata | **Partly** | `public/index.html:16` is `<title>NBA Game Predictor</title>`, `:10-13` is a real description, `public/manifest.json:2-3` names the product. Still missing: any `og:` or `twitter:` tag (grep over `public/index.html` returns none), so a shared link still renders blank. The manifest declares only an SVG icon at `sizes: "any"`, and `public/logo192.png`, `public/logo512.png` and `src/logo.svg` are orphaned CRA files nothing references. |
| 61 npm advisories on a toolchain that stopped shipping in 2021 | **Open** | `package.json:5-18` is structurally identical to round 1: `axios` at `:13` (still imported nowhere in `src/`), `react-scripts` 5.0.1 at `:16`, all four `@testing-library` packages in `dependencies`, `user-event` still 13.5.0, and no `devDependencies` key at all. `package-lock.json` is dated 2026-09-08, before every batch. I could not re-measure the advisory count: `npm audit` failed with ECONNRESET against the registry in this environment, so the 61 figure is unverified rather than disproved. |
| Tab panels are not wired, and the loading state is silent to assistive tech | **Fixed** (mostly) | `App.js:303` gives each `Tab` an `id` and `aria-controls`; `:306-307` gives the content `role="tabpanel"`, `tabIndex={0}`, `id` and `aria-labelledby`. Two live regions exist unconditionally and start empty (`:215-216`), and `spokenStatus` (`:171-192`) announces both percentages and the verdict. `aria-busy` is still absent (`grep -rn aria-busy src/` returns nothing), and `aria-controls` on the two inactive tabs points at ids that are not in the DOM. |
| Three teams' bar labels fail AA contrast | **Fixed** | `teamColors.js:84-86` now picks the text colour by computed ratio, and `:147-171` handles the band where neither colour passes by walking the fill to a plate that provably does, in the correct direction per surface. `ProbabilitySplitBar.js:36-50` moved the codes off the fill entirely. `src/lib/__tests__/teamColors.test.js:27` asserts the pair for all 30 teams as home and as away. This is the best-argued fix in the batch. |
| Fetch error copy misattributes server failures and hardcodes the port | **Fixed** | `usePrediction.js:108-110` checks `res.ok` first and prefers the API's own `error.message`; `:112-114` has separate copy for a reply that is not JSON; `:123` interpolates `API_URL` instead of naming port 5000. `error.code` and `request_id` are still not surfaced, which was the optional half of my fix. |

### Nice to fix

| Finding | Verdict | Evidence |
| --- | --- | --- |
| `refetch` is exported but unusable as written | **Fixed** | `usePrediction.js:145` is `useCallback(() => setAttempt((n) => n + 1), [])`, the effect depends on `attempt` through `run` (`:141`), and `App.js:250` wires it to a Try again button. Covered by `App.test.js:366`. |
| The "played N/5" chip hardcodes the backend's rolling window | **Fixed** | `PlayerImpactPanel.js:148` renders a percentage, and the window text comes from `participationWindow` (`predictionFields.js:215-221`). Note the backend still ships no window field: I checked the live `meta` keys and there is no `participation_window`, `roll_window` or `rolling_window_games`, so the copy always degrades to "recent games". That is honest, which is the point, but the server half is still missing. |
| `pickHome`/`pickAway` wipe both sides, and the comment says otherwise | **Fixed** (partly on the detail) | `App.js:143-148` clears only the changed side, announces it (`OVERRIDES_CLEARED`, `:37-38`), and the comment matches. Covered by `App.test.js:245`. The handlers are still rebuilt every render, since `pick` returns a fresh closure, which was the smaller half of my note. |
| Empty states are silent `return null`s | **Fixed** | `KeyFactorsPanel.js:51-62` and `PlayerImpactPanel.js:46-55` both render an explanatory `Alert` instead of nothing. The remaining `return null`s (`PlayerImpactPanel.js:190`, `ModelHonestyPanel.js:34`, `ProbabilitySplitBar.js:74`) are unreachable with data present. |
| `allTeams()` re-sorts on every render | **Fixed** | `teamColors.js:29-35` sorts once at module scope; `allTeams()` returns the shared array. |
| MUI is used without a theme, and the font it asks for is never loaded | **Fixed** | `src/theme.js` exists with both modes; `App.js:195-196` provides `ThemeProvider` and `CssBaseline`; `theme.js:40-43` sets `typography.fontFamily` to the same stack `index.css:7-9` puts on `body`, with a comment saying why; `palette.primary` is a chosen value, not MUI blue. |
| `ListItem` keyed on the limitation sentence | **Fixed** | `ModelHonestyPanel.js:147-148` uses a positional key with the reasoning in a comment. |
| A hardcoded market claim in the honesty panel | **Fixed** | `ModelHonestyPanel.js:101-118` deletes the betting-market number and replaces it with the measured always-home figure plus an explicit statement that the model has never been scored against a line. |

### Improvements to existing systems

| Finding | Verdict | Evidence |
| --- | --- | --- |
| The UI discards about a third of the payload it already pays for | **Partly** | Now rendered: `matchup.*.record` (`ProbabilitySplitBar.js:108-111`, `:128`, `:148`), `rotation.*.talent`, `probability.frequency_phrase` (`:256`), `baseline_distance` and `pick_strength` through `predictionFields.js:145-163`, and the whole new `extrapolation` block. Still discarded, verified against the live payload: `groups[].evidence` (grep for `.evidence` over `src/` outside the fixture returns nothing, and the server builds one per group), `matchup.*.elo`, `players[].minute_share`, `players[].pm36`, `matchup.*.last_game_date`, `probability.calibration_method` and `calibration_note`, `explanation.reconciliation_residual`, and the four seasons of real per-season numbers in `segments[].per_season`. The header still says "Calibrated win probability" as static text (`App.js:206`), though `calibrated === false` now greys the card, so the claim is at least contradicted visibly. |
| Make the dimmed-while-refetching state honest about which matchup it belongs to | **Fixed** | `App.js:109-112` colours from the payload; `:273-280` renders a Skeleton on a cold load only; `:287` dims to 0.7 rather than 0.55 with the contrast reason in the comment. |
| Give the explanation bars a scale, not just a relative length | **Fixed** | `KeyFactorsPanel.js:26-27` fixes the domain at plus or minus 1 log-odds, `:70-71` and `:152-164` draw labelled ticks, `:188` and `:232-243` draw an overflow caret, and `:84-88` says so in words. The comment at `:13-25` cites the measurement that justified the change. |
| Lift the `forcedOut` reset rule out of the click handlers | **Partly** | The symptom is gone (only the changed side is cleared, `App.js:146`) but the structure is unchanged: state is still keyed by side, not by team code (`App.js:69`), so switching away from a team and back still loses that team's out-list, and `swapSides` has to move the lists by hand (`:155-160`). |

### New things to add

| Finding | Verdict | Evidence |
| --- | --- | --- |
| A frozen sample payload plus a visual smoke test | **Partly** | `src/lib/samplePrediction.js` exists and eleven component test files use it, including the "a player already marked out can always be put back" test I said would have caught the urgent finding (`App.test.js:221`). But the fixture has drifted badly from the server, which turns the suite's size into a false signal. See Regressions. |
| An offline or demo mode | **Open** | `grep -rn "REACT_APP_DEMO\|DEMO" Front-End/src` returns nothing. `usePrediction.js:3` still goes straight to `fetch`. |
| Deep linking the matchup | **Fixed** | `src/lib/urlState.js` reads and writes `?home=&away=&out_home=&out_away=` with `replaceState`, validates codes against the shipped team list (`:38-42`), caps the id lists at the UI's own limit (`:53`), and drops a self-matchup (`:70`). `App.js:63-65`, `:80-82`. Six tests at `App.test.js:264-313`. The stuck-loading prerequisite I flagged was fixed first, correctly. |
| A CI job for the front end | **Fixed** (mostly) | `.github/workflows/ci.yml:124-168`: `npm ci`, a test-discovery step that fails the job when jest finds no files, `npm test -- --watchAll=false`, then `npm run build` with `CI` true so warnings are errors. No `npm audit` step, which was the last item on my list. |

## Regressions

### The test fixture no longer resembles the server, so 224 green tests hide a live bug

- Where: `Front-End/src/lib/samplePrediction.js:1-93`, against the live payload from
  `POST /api/predict` on this bundle (`20261118T162425Z_c08071d`)
- What and why: the file's own docstring says it is "a frozen, trimmed copy of a real
  `/api/predict` response" and that keeping the field names identical to the server's is the
  whole point of having it. It is not one any more. Measured differences, all verified by
  calling the Flask test client in process:
  - `meta.holdout` holds the pre-refit numbers: log loss 0.6176 against 0.6173, ECE 0.0148
    against 0.0120, Brier 0.2145 against 0.2144, AUC 0.7081 against 0.7086
    (`samplePrediction.js:14-17`).
  - `meta.feature_count` is 14; the server says 9. `meta.train_window` is 2015 to 2023; the
    server says 2000 to 2024 (`:13`, `:19`).
  - `probability.confidence_tier` is `coin_flip` (`:38`), a string that appears nowhere in
    `Back-End/` at all. The server's tier for that case is `toss_up`.
  - Absent from the fixture but present on every live response and read by the UI:
    `probability.pick_strength`, `probability.baseline_distance`, `probability.is_toss_up`,
    `probability.favored_side` and `favored_team`, `probability.calibration_note`, the whole
    top-level `extrapolation`, `schedule` and `data_quality` blocks, `matchup.*.rest_assumed`,
    `groups[].assumed` and `groups[].favors`, and the `explanation.reconciliation_*` fields.
  - `matchup.*.rest_days` is `2.0` with no `rest_assumed`; the server sends `rest_days: null`
    and `rest_assumed: true`, so `isScheduleAssumed` (`predictionFields.js:191-206`) returns
    false throughout the suite and true in production. The "assumed, not measured" path in
    `KeyFactorsPanel.js:64` is the one every real user sees and no App test renders it.

  The consequence is not cosmetic. Grepping `pick_strength`, `baseline_distance` and
  `abs_points` over `Front-End/src` matches only `predictionFields.js`. So the primary
  readers at `predictionFields.js:145-150` and `:157-163`, including the unit conversion that
  exists specifically to stop the app printing "270.0 points" for 2.7, are exercised by no
  test of any kind, while every test exercises the fallback branches below them. That is how
  the toss-up defect below got in and stayed in: in the fixture `is_toss_up` is absent and
  `isTossUp(0.583)` is false, so the contradiction cannot appear.
- Fix: capture a real response and commit it unmodified, trimming the player list only. Then
  add a test that walks the fields the components read and fails when the fixture lacks one,
  and if the backend suite is willing, a generated fixture step so drift is a failing build
  rather than a quiet one. Until the fixture matches, the test count overstates the coverage.

### The verdict chip names a favourite on a game the same card calls an even split

- Where: `Front-End/src/components/ProbabilitySplitBar.js:209-213` and `:269-273`;
  `Front-End/src/App.js:189`; `Front-End/src/lib/shareText.js:67` and `:70-72`; the API's own
  composition at `Back-End/api/app.py:541`
- What and why: the server computes the adjective and the display string together, and
  suppresses the team name when the tier is a toss-up: the `text` field is the bare label
  when `tier == "toss_up"` and `label + ": " + team` otherwise. The front end ignores `text`,
  takes `pick_strength.label` (`predictionFields.js:145-150`) and `favored_team` (`:131-134`)
  separately, and reassembles them unconditionally as `${v.word}: ${v.favouredName}`. For BOS
  at home against DEN the live payload is `home: 0.483`, `is_toss_up: true`, with
  `pick_strength` carrying label "Toss-up", text "Toss-up" and team "Denver Nuggets", so the
  card reads "Toss-up: Denver Nuggets" and then, below the bar, "This is close to an even
  split. The model is barely separating these two." I exercised all 870 ordered matchups
  through the shipped bundle: 80 of them are toss-ups with a named favoured team, so this is
  roughly one matchup in eleven, not an edge case. The same string goes into the screen
  reader announcement (`App.js:189`) and into the copied share text, where `shareText.js:67`
  writes "Toss-up: Denver Nuggets" and `:71` writes the even-split sentence two lines later.
  This is precisely the class of defect the round 1 fix-now list called out, the confidence
  tier contradicting the probability above it, now reintroduced one layer up, in the client.
- Fix: use `probability.pick_strength.text` when it is present, falling back to the current
  composition. Minimally, do not append `favouredName` when `v.tossUp` is true. Fix it in
  `predictionFields.readVerdict` so the chip, the live region and the share text cannot drift
  apart again, and add a test using a real toss-up payload.

### A team is now identified by its colour, and the colour disagrees with itself

- Where: `Front-End/src/components/TeamPicker.js:23` against
  `Front-End/src/lib/teamColors.js:216-231` and the neutrals at `:3-4`
- What and why: batch 3 removed the 30 logos and the wordmark, which was the right call on
  licence grounds, and the comment at `TeamPicker.js:27-34` says the code plus the brand
  colour now identifies the team. But the picker plate is built from the raw
  `team.primary_color`, while every chart colour comes from `matchupColors`, which rejects a
  near-white or near-black fill (`:222`) and substitutes the secondary, or a neutral when
  there is no usable candidate. I computed this over the shipped `team_info.json`: 9 of the
  30 teams have a near-ink primary, so for those 9 the picker circle and the bar are always
  different colours. Brooklyn is the worst: the picker shows a pure black plate and the bar
  segment, the Players swatch and the factor bars show `#2563EB` when Brooklyn is home and
  `#EA580C` when it is away, so the same team is black, blue or orange depending on where you
  look. Phoenix is a dark navy circle above an orange bar, Denver a navy circle above a
  yellow bar. On top of that, 160 of the 870 ordered pairs trip the collision fallback, which
  repaints the away team neutral orange while its picker circle keeps its own colour. In
  round 1 there was nothing to contradict, because the picker drew a logo. The regression is a
  side effect of removing them without routing the picker through the same resolver.
- Fix: in `TeamPicker`, resolve the fill through the same code path the charts use. The
  simplest version is to export a single-team resolver from `teamColors` (the body of `pick`
  at `:219-224`) and call it from both places, so the plate is the team's chart colour. The
  collision substitution is per matchup and belongs in `App`, which already computes
  `colors`: pass `colors.home` and `colors.away` down to the two pickers so even the neutral
  case agrees.

### A caught error follows the reader to a healthy tab, under the wrong label

- Where: `Front-End/src/App.js:310` and `Front-End/src/components/ErrorBoundary.js:29-47`
- What and why: the per-panel boundary has no `key`, so it is the same element across tab
  changes and keeps `state.error` once it is set; `render` returns the fallback regardless of
  what `children` now is (`:47`). Its `label` is interpolated from the current tab
  (`App.js:310`), so after a throw in the Why panel, tapping Players shows a healthy panel
  replaced by "The Players panel could not be displayed", naming a panel that never failed,
  and the only way out is the Retry button. `ErrorBoundary.test.js` covers the fallback, the
  healthy pass-through and the retry, but not a prop change, so nothing catches this.
- Fix: add `key={tab}` to the per-panel boundary. One attribute, and it makes the boundary
  per panel in fact as well as in intent.

### Keyboard focus is dropped when a ticked row vanishes

- Where: `Front-End/src/components/PlayerImpactPanel.js:125-171`, with the chip added at
  `:85-104`
- What and why: `rows` comes only from `prediction.players` (`:45`). A player marked out has
  his weight zeroed and falls outside the server's top 12 slice, which I re-verified on this
  bundle: GSW vs BOS returns 12 home rows, and with the top contributor out it returns 12
  rows again with that id absent. So the checkbox the user just activated is unmounted, and
  nothing in the component moves focus (grepping for `focus()` over `src/components/` matches
  only `CopySummaryButton.js:31`). A keyboard or screen reader user is returned to
  `document.body` and has to tab from the top of the document to reach the chip that now
  holds the only control for that player. The fix for my round 1 urgent finding created this:
  before it, the row vanished and there was no chip either, so the control was simply gone.
- Fix: keep a ref to the chip row and focus the newly added chip in a `useEffect` keyed on
  the length of `forcedOut[side]`, or render the marked-out player as a disabled row in place
  so the checkbox never leaves the DOM. The first is less work and already matches the chip
  pattern the panel uses.

## What I looked at

Read in full: `Front-End/src/App.js`, `src/index.js`, `src/theme.js`, `src/App.css`,
`src/index.css`, `src/setupTests.js`, `src/hooks/usePrediction.js`,
`src/hooks/useModelInfo.js`, all twelve files in `src/components/`, and
`src/lib/teamColors.js`, `predictionFields.js`, `overrides.js`, `urlState.js`, `shareText.js`,
`coverage.js`, `reliability.js`, `trackRecord.js`, `samplePrediction.js`. Read
`src/App.test.js` and `src/components/__tests__/ErrorBoundary.test.js` in full and skimmed the
other sixteen test files for what they assert. Read `Front-End/package.json`,
`public/index.html`, `public/manifest.json`, `src/data/team_info.json` and
`.github/workflows/ci.yml:124-168`.

Read for contract verification only, not reviewed as backend code: `Back-End/api/app.py`
(the payload builders at `:515-660` and `:1230-1380`, and the route list), and
`Back-End/nba/features/spec.py:35-60`.

Ran: `CI=true npx react-scripts test --watchAll=false` (18 suites, 224 tests, all passing,
no skips, 46 s), `CI=true npx react-scripts build` (compiled successfully, no warnings,
162.8 kB gzip main bundle, up from 147.44 kB in round 1), `npm audit` and
`npm audit --omit=dev` (both failed with ECONNRESET against the npm registry, so the
advisory count is unverified this round), several read-only in-process probes of the Flask
test client to capture the real payload shape, the extrapolation block, the coverage and
track-record artifacts, and a sweep of all 870 ordered matchups to count toss-ups, plus two
`node -e` computations over `team_info.json` for the colour arithmetic. I wrote no tracked
file except this report; `Front-End/build/` was regenerated and is gitignored and untracked.

Deliberately not covered: model quality, feature engineering, Python code quality, API
security posture, visual design taste, and anything in `Back-End/tests/`. I did not drive the
UI in a browser, so every layout and colour claim above is computed from the code and the
data rather than seen, and I have said so where it matters.

## Strengths

### The payload-reading layer is the right abstraction, and it is honest about why
- Where: `Front-End/src/lib/predictionFields.js:1-9`, `:78-86`, `:118-181`
- What and why: pulling every defensive read into one module with a documented reason per
  field is what makes twelve components safe to write without types. `wholePercentPair`
  (`:78-86`) computing the pair together so the two numbers cannot sum to 101, and the
  comment at `:60-76` explaining why the tenth of a percentage point was removed from the
  headline but kept on aggregates over thousands of games, is the kind of reasoning that
  usually only exists in someone's head.
- Fix: none. The one change I would make is to narrow the accepted spellings once the server
  settles, because a reader that accepts eight names for one field also silently accepts the
  wrong one, and today the fixture proves that the unused branches are the tested ones.

### The contrast work is a proof, not a vibe
- Where: `Front-End/src/lib/teamColors.js:121-171`, `src/theme.js:85-113`,
  `src/lib/__tests__/teamColors.test.js:27`, `src/__tests__/theme.test.js`
- What and why: `onFillLabel` identifies the exact luminance band where no text colour can
  pass on `#E03A3E`, states the two boundary numbers, and solves it by changing the surface
  rather than stroking the glyphs and declaring victory. The two-stroke halo at `:173-184`
  carries its own sufficiency argument. Every token in `theme.js` has its measured ratio in
  a trailing comment, and a test recomputes all of them in both modes. That is the highest
  standard of evidence anywhere in this front end.
- Fix: none.

### The fetch hook got faster and stayed correct
- Where: `Front-End/src/hooks/usePrediction.js:5-11`, `:76-80`, `:107`, `:126-128`
- What and why: deleting the 350 ms debounce was the right call and the comment says exactly
  why, since a MUI Select fires one discrete event and there was no keystroke stream to
  absorb, while the monotonic id check at `:107` and the owner check in the `finally` at
  `:127` keep the ordering guarantees intact. Replacing the always-on `LinearProgress` with a
  400 ms delayed `showProgress` is a real perceived-latency improvement that costs nothing.
- Fix: none, other than the test gap noted above.

### Two negative results are rendered as negative results
- Where: `Front-End/src/components/BucketCheck.js:9-31`, `src/lib/coverage.js:1-30`, `:108-122`
- What and why: the coverage artifact refused to publish an interval, and the UI does not
  quietly draw one anyway. `readCoverage` defaults `renderInterval` to false unless the
  artifact positively says otherwise (`:117`), the panel renders the descriptive statement
  the artifact nominates instead, and the second paragraph says in plain words that it is a
  count over past games and not a range for tonight. `BucketCheck.js:36` also withholds the
  whole block when the prediction is an extrapolation, which is the correct reading. A front
  end that declines to draw the chart its spec asked for, for a stated reason, is rare.
- Fix: none.

### The accessibility work is systematic rather than sprinkled
- Where: `Front-End/src/App.js:211-216`, `src/components/Explain.js:5-18`,
  `src/App.css:30-55`, `src/components/PlayerImpactPanel.js:110-112`
- What and why: both live regions are mounted empty before they ever speak, with the reason
  written down; the glossary control is a real `<button>` with a popover rather than a
  `title` attribute, specifically because hover is unreachable on touch and from a keyboard;
  the focus ring MUI removes is put back for the three control types that sit in dense rows;
  the horizontally scrollable table is a focusable labelled `role="group"`. These are the
  things that get skipped first and they are all here.
- Fix: `aria-busy`, and the dangling `aria-controls`, are the two that remain.

## Urgent (fix now)

### The chip names a favourite on a toss-up
- Where: `Front-End/src/components/ProbabilitySplitBar.js:209-213`,
  `Front-End/src/App.js:189`, `Front-End/src/lib/shareText.js:67`
- Why it matters: 80 of 870 ordered matchups print a pick and then say the model is barely
  separating the two teams, on the one card the whole product exists to render, in a project
  whose stated argument is that it does not overclaim. The API already solved it and the
  client undid the solution.
- Fix: as in Regressions. Prefer `probability.pick_strength.text`; at minimum suppress the
  team name when `v.tossUp`. Put it in `readVerdict` so all three surfaces inherit it.

## Should fix

### The fixture is the only API contract and it does not match the API
- Where: `Front-End/src/lib/samplePrediction.js:1-93`
- Why it matters: it converts a 224-test suite into a weaker signal than its size suggests,
  and it demonstrably let a user-visible defect through.
- Fix: as in Regressions. Regenerate, then enforce.

### The per-panel error boundary is sticky and mislabelled
- Where: `Front-End/src/App.js:310`
- Why it matters: a transient failure in one panel presents as a permanent failure of
  whichever panel the reader opens next.
- Fix: `key={tab}`.

### The picker and the charts paint the same team two different colours
- Where: `Front-End/src/components/TeamPicker.js:23`
- Why it matters: colour is the only team identity left after the logos were removed.
- Fix: resolve through `matchupColors`, or pass `colors` down from `App`.

### Focus is lost when a ticked player's row disappears
- Where: `Front-End/src/components/PlayerImpactPanel.js:125-171`
- Why it matters: the only interactive modelling control in the product throws keyboard
  users back to the top of the document on every use, on 24 of 30 teams.
- Fix: focus the newly added chip, or render the marked-out player as a disabled row.

### Neither hook has a test, and they are the two most delicate files
- Where: `Front-End/src/hooks/usePrediction.js`, `Front-End/src/hooks/useModelInfo.js`; no
  `src/hooks/__tests__` directory exists
- Why it matters: the ordering guarantee at `usePrediction.js:107` is the reason the app
  cannot show one matchup's number under another's name, and nothing asserts it. The route
  probe in `useModelInfo` makes up to five requests with a hint regex (`:18`) and a
  three-probe budget (`:28`), and none of that is covered either. It also produces the only
  noise in the suite: every App test logs an "update was not wrapped in act(...)" warning
  from `useModelInfo.js:84`, which is the kind of accepted noise that hides a real warning
  later.
- Fix: a `usePrediction` test with `jest.useFakeTimers()` and a stubbed `fetch` covering a
  slow first response resolving after a fast second one, an unmount mid-flight, and the
  same-team guard releasing `loading`. A `useModelInfo` test that asserts it stops at three
  probes and never probes a `KNOWN` route. Then wrap the mount in `act` in the App tests so
  the suite output is clean.

### The dependency surface is unchanged from round 1
- Where: `Front-End/package.json:5-18`, `Front-End/package-lock.json` (dated 2026-09-08)
- Why it matters: `axios` is declared and imported nowhere, so it is pure attack surface; no
  `devDependencies` key exists, so `npm audit --omit=dev` cannot distinguish the production
  surface from the build surface; `@testing-library/user-event` 13.5.0 is a major version
  behind what RTL 16 expects. This was the one review item that four batches did not touch
  at all.
- Fix: delete `axios`, move `react-scripts` and the four `@testing-library` packages to
  `devDependencies`, bump `user-event` to 14.x, and add a warn-only
  `npm audit --omit=dev --audit-level=high` step to the front end CI job. The Vite move is
  still the right long-term answer on a twelve-component app.

### No prop contracts, now across twelve components instead of five
- Where: all of `Front-End/src/components/`, plus both hooks' return shapes
- Why it matters: `Side` (`PlayerImpactPanel.js:41-44`) takes twelve props including two
  callbacks, an array and two nullable numbers, with nothing describing the contract, and
  `ReliabilityCurve`, `TrackRecordPanel` and `BucketCheck` each take a loosely shaped
  payload and reach three levels into it. Every field rename is a runtime crash in a
  component rather than a build error.
- Fix: `prop-types` with one exported `PredictionShape`, or TypeScript with the response
  type generated from a captured payload, which also removes the whole class of crash the
  error boundary now catches.

## Nice to fix

### `readReason` prefers the backend's developer text over the plain-language map it ships with
- Where: `Front-End/src/lib/predictionFields.js:305-306`, against `:243-253` and
  `Back-End/nba/features/spec.py:40-58`
- Why it matters: the label precedence is `item.label` then `item.description`, and only then
  `featureWords(...)`. Every row the server puts in `extrapolation.features` carries a
  `description` straight from the feature spec, so `FEATURE_WORDS` is unreachable dead code
  for any real payload. Today the only reason reachable through the UI is `D_avail`, whose
  description reads tolerably ("Share of projected minutes expected to be available"), so
  this is latent rather than live. It stops being latent the moment another feature trips:
  `D_hhi`'s description is "Minutes concentration (Herfindahl) of the projected rotation" and
  `D_elo`'s is "Elo rating difference, home minus away (home court lives in the intercept)",
  and that would appear in the orange warning box the product uses to explain itself to a
  reader who is not an engineer.
- Fix: put `featureWords` first and fall back to `description`, or drop `FEATURE_WORDS` and
  ask the backend for a plain-language label per feature. Do not keep both with the wrong one
  winning.

### `groups[].assumed` is on the wire and the UI recomputes it
- Where: `Front-End/src/components/KeyFactorsPanel.js:64`
- Why it matters: `isAssumed` is `restAssumed && g.id === 'rest_schedule'`, so the server's
  own per-group `assumed` flag, verified present on all six groups in the live payload, is
  ignored and the UI hardcodes which group can be assumed. If a second factor ever becomes
  an assumption, it renders as a measurement with no build error and no test failure. The
  same duplication exists for the top-level `schedule.assumed` block, which
  `isScheduleAssumed` (`predictionFields.js:197-201`) does not read.
- Fix: read `g.assumed` and keep the current derivation only as a fallback. Add
  `schedule.assumed` to the flag list.

### The track record drops the baseline the server sends
- Where: `Front-End/src/lib/trackRecord.js:195-198`
- Why it matters: `alwaysHome` accepts `always_home`, `baseline`, `baseline_always_home` and
  `home_base_rate`. The live `/api/track-record` summary spells it `baseline_accuracy`, which
  is not in the list, so the "always-home: 55.3%" note under the backtest accuracy stat
  (`TrackRecordPanel.js:118-120`) never renders even though the number is on the wire. For a
  panel whose job is to stop a 66 percent figure being read as impressive, losing the
  comparison is the wrong field to lose. Separately, `blocksIn` returns the response wrapper
  before the segments (`:62-91`) and `readTrackRecord` returns on the first block with
  anything, so the richer per-segment blocks are never reached; today they add nothing,
  because `by_tier.available` is false, but `segments[].per_season` holds four seasons of real
  accuracy, log loss and Brier that nothing renders.
- Fix: add `baseline_accuracy` to the accepted spellings, prefer the holdout segment over the
  flattened summary, and render the per-season rows as a small table under the overall
  numbers.

### `aria-controls` points at ids that are not in the document
- Where: `Front-End/src/App.js:303` and `:306-307`
- Why it matters: only the active panel is rendered, so two of the three `aria-controls`
  values reference a missing id on every paint. Browsers tolerate it; it is still a broken
  IDREF in the one relationship the pattern exists to express.
- Fix: render all three panels and hide the inactive two with the `hidden` attribute, which
  also preserves the `asTable` toggle state in `KeyFactorsPanel` across tab switches.

### The app mark is referenced by an absolute path
- Where: `Front-End/src/App.js:200`
- Why it matters: the `src` is `/assets/app-mark.svg`, which bypasses `PUBLIC_URL`, while
  `index.html:5` and `:14` both use it. The build output says the project "was built assuming
  it is hosted at /", so any subpath deployment, GitHub Pages included, shows a broken header
  image.
- Fix: interpolate `process.env.PUBLIC_URL`.

### CRA leftovers and two stale references
- Where: `Front-End/public/logo192.png`, `public/logo512.png`, `src/logo.svg`,
  `src/reportWebVitals.js` with `web-vitals` at `package.json:17`; `package.json:2`;
  `src/theme.js:31`
- Why it matters: three unreferenced image files, a `reportWebVitals()` call at
  `index.js:17` that is passed no callback and therefore does nothing while carrying a
  dependency, a package still named `main`, and a docstring pointing at
  `src/lib/__tests__/theme.test.js` when the file is at `src/__tests__/theme.test.js`. Each
  is trivial; together they are the signal that says nobody has swept this directory.
- Fix: delete the three images and `reportWebVitals`, drop `web-vitals`, name the package,
  correct the path in the comment.

### `ListItemText primaryTypographyProps` is a deprecated MUI v6 API
- Where: `Front-End/src/components/ModelHonestyPanel.js:149`
- Why it matters: MUI 7 moved slot props to `slotProps`. It works today and will stop
  working or start warning on an upgrade, in the one list that carries the model's stated
  limitations.
- Fix: move it to `slotProps={{ primary: { ... } }}`.

## New things to add

### A contract test between the fixture and the server
- Where: new `Front-End/src/lib/__tests__/contract.test.js`, plus a capture script
- What and why: this is the single highest-value thing missing. Enumerate the paths the UI
  reads, which are already enumerable because `src/lib/` is where every read lives, then
  assert each one resolves in a freshly captured payload. Run the capture in the backend CI
  job, which already loads the bundle, and commit the result. Drift then fails a build
  instead of quietly moving the suite onto the fallback branches.

### A demo mode, still
- Where: `Front-End/src/hooks/usePrediction.js:3`
- What and why: the fixture now exists, the data snapshot is static anyway, and the app is
  otherwise unreviewable and undemoable without Python. A `REACT_APP_DEMO=1` path resolving
  the fixture through the same loading and sequencing code would also let a static deployment
  exist. Once the fixture is regenerated from the server this becomes nearly free.

### Render `groups[].evidence` behind an expander
- Where: `Front-End/src/components/KeyFactorsPanel.js:245-247`
- What and why: the server builds a per-group evidence object, verified on the live payload as
  Elo 1577.5 against 1621.8 with its unit, plus net rating, availability share, HHI and
  rotation depth, and nothing renders it. For a panel whose argument is that the reader can
  check the claim, the numbers behind each sentence are the check. One `Collapse` per row,
  keyed off the same `asTable` pattern already in the file.

### A small visual-regression gate
- Where: new CI step on `Front-End/`
- What and why: both colour defects in this round are things a human eye catches instantly
  and no assertion in 224 tests can. A handful of committed screenshots of the verdict card
  for a near-ink team, a toss-up and an extrapolated answer, in both themes, compared on
  pull request, would have caught the picker-versus-bar mismatch the day it landed.

## Notes for the next review

- Everything I claim above is reproducible without a browser. The toss-up contradiction:
  `POST /api/predict` with home `bos` and away `den`, then read
  `probability.pick_strength.text` ("Toss-up") against what
  `ProbabilitySplitBar.js:209-213` composes from `label` and `favored_team`. 80 of the 870
  ordered pairs have `is_toss_up` true with a `favored_team` set.
- The colour mismatch is pure arithmetic over `src/data/team_info.json`: a team whose
  `primary_color` has relative luminance above 0.85 or below 0.03 gets a different colour
  from `matchupColors` than from `TeamPicker`. Nine teams: bkn, cha, den, ind, min, nop, phx,
  uta, was. Brooklyn falls all the way through to the neutrals, so it is side-dependent too.
- The fixture drift is checkable in one command: compare the keys of
  `samplePrediction.probability` against a live payload's. `coin_flip` appears nowhere in
  `Back-End/`, and `pick_strength` appears nowhere in `Front-End/src` outside
  `predictionFields.js`.
- `Front-End/build/` was regenerated by my build run. It is gitignored and untracked, and no
  tracked file outside this report was touched.
- Numbers to re-check next round: front end tests (18 suites, 224 tests, 0 failures, 0 skips),
  gzip main bundle (162.8 kB, up from 147.44 kB in round 1), ESLint warnings in a `CI=true`
  build (zero, still worth protecting), `propTypes` declarations in `src/` (zero),
  `devDependencies` entries (zero), and the npm advisory count, which I could not measure
  because the registry was unreachable from this environment.
- Two things I could not check and would check next: the app in a real browser at 375px, where
  the two 100px picker plates plus the Swap control and the `flex: '1 1 340px'` rotation
  columns are the places a phone layout breaks; and whether the `act()` warnings from
  `useModelInfo.js:84` are hiding any other React warning in the test output.

## Independent verification

An independent reviewer re-opened every cited file and line, re-ran the front-end suite, and
re-measured the numeric claims by driving the shipped bundle (`20261118T162425Z_c08071d`)
through the Flask test client in process. Nothing in the repository was modified. Where the
original claim and the measurement disagree, the measurement is stated.

### 1. The verdict chip names a favourite on a toss-up

- Verdict: Confirmed on the facts, overstated in framing and in severity.
- Evidence: the chip label at `Front-End/src/components/ProbabilitySplitBar.js:210-213` is
  composed as "${v.word}: ${v.favouredName}" with no toss-up branch; `v.word` is
  `probability.pick_strength.label` (`predictionFields.js:145-150`) and `v.favouredName` is
  `probability.favored_team` (`:131-134`). The server does compose and suppress separately at
  `Back-End/api/app.py:541`, where `text` is the bare label when the tier is `toss_up` and
  `label + ": " + team` otherwise, and `text` is read nowhere in `Front-End/src`: a grep for
  `pick_strength` matches only `predictionFields.js:141` and `:145`. Sweeping all 870 ordered
  matchups through the live bundle reproduces the count exactly: 80 have `is_toss_up: true`,
  and all 80 also carry `pick_strength.tier == "toss_up"`, so all 80 print both the named chip
  and the even-split sentence at `:271`. BOS at home against DEN returns `home: 0.483`,
  `is_toss_up: true`, `pick_strength.label: "Toss-up"`, `text: "Toss-up"`,
  `team: "Denver Nuggets"`, which is what the review states. The same string reaches
  `App.js:189` and `shareText.js:67`, with the even-split sentence at `shareText.js:71`.
  Two corrections. First, the chip prints "Toss-up: <team>" on 130 of the 870 matchups, not 80,
  because `pick_strength` uses a 0.05 half-width while `is_toss_up` uses 0.03
  (`app.py:515-521`); 80 is the subset that also gets the even-split sentence, which is the
  pairing the claim describes, so the figure is right for the claim as written. Second, the
  client did not undo a server solution: `pick_strength` was introduced after round 1
  (`git log -S pick_strength` gives `690dfc0` and `14088f2`) and no client version ever
  consumed `text`, so this is an unread field rather than a reverted fix.
  On severity, nothing printed is numerically false. The chip qualifies itself with the word
  "Toss-up", the bar and the two percentages already show which side is marginally ahead, and
  the even-split sentence sits three lines below. The existing test at
  `ProbabilitySplitBar.test.js:39-43` asserts this exact pairing in its fallback wording,
  expecting "Too close to call: Boston Celtics" together with "close to an even split", so the
  composition was a deliberate choice rather than an accident. It still contradicts the
  server's stated intent and should be routed through `readVerdict`.
- Corrected severity: should-fix.

### 2. The test fixture no longer resembles the server

- Verdict: Partly. Every measured difference holds, and there are more than the review found,
  but it is not a regression and the stated causal link to the toss-up defect is wrong.
- Evidence: the live BOS/DEN payload confirms each item. `meta.holdout` is
  log loss 0.6173, Brier 0.2144, ECE 0.012, AUC 0.7086, against the fixture's
  0.6176, 0.2145, 0.0148, 0.7081 (`samplePrediction.js:14-17`). `meta.feature_count` is 9
  against 14 (`:19`). `meta.train_window` is from_season 2000 to_season 2024 with n_games
  30017, against 2015 and 2023 (`:13`). `probability.confidence_tier: 'coin_flip'` (`:38`)
  exists nowhere in `Back-End` today; it was the round 1 spelling, at line 79 of
  `git show 4be4a16:Back-End/api/app.py`. The live `probability` block carries
  `pick_strength`, `baseline_distance`, `is_toss_up`, `favored_side`, `favored_team`,
  `calibration_note`, `favored_probability`, `toss_up_half_width` and `extrapolated`, none of
  which the fixture has, and the live response carries top-level `extrapolation`, `schedule`
  and `data_quality` blocks, `matchup.*.rest_assumed`, `groups[].assumed` and `favors`, and
  `explanation.reconciliation_policy`, `reconciliation_residual` and
  `reconciliation_tolerance`. Two further drifts the review did not list: `matchup.*.record` is
  the string '15-6' in the fixture and the object {w: 15, l: 9} on the wire, and the fixture
  has 4 players against 24 live. `isScheduleAssumed` does return false on the fixture
  (`rest_days: 2.0`, no flag) and true in production (`rest_days: null, rest_assumed: true`),
  per `predictionFields.js:191-206`. The grep claim is exact: `pick_strength`,
  `baseline_distance` and `abs_points` match only `predictionFields.js`, and `readVerdict` has
  no unit test at all, since `predictionFields.test.js` has five describes and none of them
  covers it. The suite is 224 tests in 18 suites, re-run and green.
  Two refutations. The file is new: `git cat-file -e 4be4a16:Front-End/src/lib/samplePrediction.js`
  fails, and `git log` shows it added in `8a7f091`, after round 1. There was no fixture to
  regress from, and front-end coverage went from zero tests to 224, so "no longer resembles"
  is false; it never matched the post-batch-2 server. More importantly, the claim that the
  fixture gap is exactly how the toss-up defect got in and stayed in does not survive:
  `ProbabilitySplitBar.test.js:39-43` sets `probability.home = 0.504`, which makes the local
  `isTossUp` gate true, and then asserts both "close to an even split" and the chip reading
  "Too close to call: Boston Celtics". The contradiction is present in the suite and asserted
  as correct. The fixture changes only the adjective, not the structure.
- Corrected severity: should-fix.

### 3. The verdict chip names a favourite on a game the same card calls an even split

- Verdict: Confirmed as a behaviour change since round 1, with the round 1 analogy overstated.
- Evidence: all six cited locations check out at the stated lines, and the 870-matchup sweep
  and the BOS/DEN figures reproduce exactly, as recorded under claim 1. The regression framing
  does hold: at 4be4a16 the chip was `label={TIER_TEXT[tier] || tier}`, at line 62 of
  `git show 4be4a16:Front-End/src/components/ProbabilitySplitBar.js`, a bare word with no team
  name, and `git log -S` on the reassembled template attributes it to `8a7f091`, a
  post-round-1 commit. So a named favourite on a toss-up is genuinely new output.
  What does not hold is the equivalence with round 1's fix-now item. There the adjective fought
  the number: a 58-42 split was labelled a coin flip because the tier was measured from the
  base rate. That is fixed, and `pick_strength` is now monotone in the favoured side's own
  probability, so the word cannot contradict the percentage above it. What remains is a
  redundant team name next to a word that already says the margin is negligible, in a card that
  then says so again in a sentence. That is an inconsistency with the server's deliberate
  suppression, not a false claim about a game.
- Corrected severity: should-fix.

### 4. A team is identified by its colour and the colour disagrees with itself

- Verdict: Partly. The disagreement is real and the regression framing is fair, but the
  mechanism is misdescribed, one count is wrong, and the identification premise does not hold.
- Evidence: recomputing over the shipped `Front-End/src/data/team_info.json` reproduces the
  near-ink set exactly: 9 of 30 teams (bkn, cha, den, ind, min, nop, phx, uta, was) have a
  primary whose luminance trips `isNearInk` (`teamColors.js:58-61`), so `matchupColors`
  substitutes the secondary or a neutral (`:219-224`). Brooklyn resolves to `#2563EB` at home
  and `#EA580C` away, with a plate of `#000000`; Phoenix is a `#1D1160` plate against a
  `#E56020` bar; Denver `#0E2240` against `#FEC524`. All as described.
  Three corrections. The plate is not the raw `primary_color`: `TeamPicker.js:23` passes it
  through `onFillLabel`, which darkens a fill that cannot carry legible text until the pair
  clears 4.5:1 (`teamColors.js:147-171`). That makes the disagreement slightly wider than
  claimed, 11 teams rather than 9, because Atlanta and Portland (`#E03A3E`) are darkened to
  `#D5373B` for the plate while the bar keeps `#E03A3E`. The collision count is 152 of the 870
  ordered pairs by my measurement, not 160. And the premise that the team is now identified by
  its colour overstates what the picker does: the plate is `aria-hidden="true"`, it carries the
  three-letter code in text, and it sits directly above a `Select` showing the full team name,
  while the bar labels each side with the same code through `TeamCode`
  (`ProbabilitySplitBar.js:36-50`). Nobody has to identify a team by hue in either place. The
  regression framing is correct on the facts: at 4be4a16 the picker rendered an `img` with
  `src={team.logo}` and an empty `alt`, so there was no plate colour to contradict.
- Corrected severity: nice-to-fix.

### 5. A caught error follows the reader to a healthy tab under the wrong label

- Verdict: Partly. The mechanism is confirmed by code, but it is not a regression and the
  trigger is unproven.
- Evidence: `App.js:310` opens the boundary with a label interpolated from `TAB_LABELS[tab]`
  and no `key`, inside a `Box` whose changing `id` does not affect reconciliation, so the
  instance survives a tab change; `ErrorBoundary.js:47` is `if (!error) return children;`, and
  nothing clears `state.error` except `handleRetry` (`:40-42`). `TAB_LABELS` is
  `['Why', 'Players', 'How reliable?']` (`App.js:35`), so the interpolated label does follow
  the current tab. `ErrorBoundary.test.js` has no prop-change case. So the described behaviour
  would occur.
  Two refutations of its weight. It is not a regression:
  `git cat-file -e 4be4a16:Front-End/src/components/ErrorBoundary.js` fails, so there was no
  boundary at all in round 1 and a throw in any panel white-screened the page. Sticky and
  mislabelled is strictly better than blank. And the whole finding is conditional on a panel
  throwing during render; the review supplies no payload that does, and I could not construct
  one from the live API either, so the user-visible cost is unquantified. The fix is one
  attribute and worth taking anyway.
- Corrected severity: nice-to-fix.

### 6. Keyboard focus is dropped when a ticked player's row vanishes

- Verdict: Partly. The unmount is confirmed empirically, the focus gap is real, and the claim
  that the round 1 fix created it is refuted.
- Evidence: driving the live bundle, GSW at home against BOS returns 12 home rows; resending
  with `overrides.homeUnavailable` set to the top contributor's `person_id` returns 12 home
  rows again with that id absent and every remaining `status` equal to
  `projected_in_rotation`. The server slices the roster by descending weight and takes the
  first twelve (`Back-End/api/app.py:1289`), and a forced-out player's zeroed weight drops him
  out of the slice, so the `p.status === 'user_marked_out'` branch at
  `PlayerImpactPanel.js:130` is dead for any roster larger than twelve and the ticked
  `Checkbox` at `:162` unmounts. `focus()` appears once in the whole of `Front-End/src`, at
  `CopySummaryButton.js:31`, so no focus is restored, and the chip at `:85-104` precedes the
  table in DOM order.
  The regression framing does not survive. At 4be4a16 the panel already rendered the same
  per-row `Checkbox` with the same `onToggleOut`, at lines 56 and 57 of
  `git show 4be4a16:Front-End/src/components/PlayerImpactPanel.js`, and the round 1 server
  already sliced the roster to twelve, at line 235 of
  `git show 4be4a16:Back-End/api/app.py`. So the row vanished and focus went to
  `document.body` in round 1 too. The batch 1 fix did not create the focus loss; it added a
  reachable destination where previously there was none, which is an improvement on the same
  axis. Two polite live regions (`App.js:215-216`) announce the refreshed verdict, so the
  change is not silent either. What is left is an unfixed pre-existing focus-management gap,
  correctly diagnosed, with the correct fix.
- Corrected severity: nice-to-fix.
