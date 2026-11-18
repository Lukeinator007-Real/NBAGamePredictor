# Front End Code Review (reviewer 08-frontend-code)

Commit 4be4a16, branch main. Reviewed 2026-11-17.

## Grade: 6/10

The React code is clean, deliberate and unusually well documented for a project this size:
the comments in `usePrediction.js` and `ProbabilitySplitBar.js` explain *why* the code is
shaped the way it is, the production build compiles with zero ESLint warnings under
`CI=true`, and the data race protection in the fetch hook (debounce plus AbortController
plus a monotonic sequence id) is both real and correctly ordered, which is more than most
front ends of this size get right. That is the 6. It is not a 7 because of three things I
could reproduce rather than infer. First, the "Out" checkbox, the only interactive modelling
control in the product, is a one way door: ticking a player removes his own row from the
table, so there is no control left to untick, and the override keeps silently shifting the
probability (0.4733 to 0.4279 in my GSW vs BOS test) with nothing on screen naming who is
excluded. Second, the Players panel prints a number labelled `rating` that is the sum of the
twelve rows it drew, while the model used the whole roster, so for 23 of 30 teams the UI
quietly understates the team talent the prediction was actually built from (Warriors: 12.01
shown, 12.38 used), in the exact panel whose comment calls itself the most literally honest
view in the product. Third, when a fetch fails the hook keeps the previous `data` while
`App` recomputes `colors` from the new team codes, so the page renders the old matchup's
probabilities in the new teams' colours underneath pickers showing the new teams. It is not
a 5 because none of these are architectural: each is a handful of lines, the payload the UI
needs is already in the API response, and the surrounding code quality is high. Hygiene is
the other drag: the only test file is the untouched Create React App boilerplate and
`npm test` fails 1 of 1, there is no prop validation and no error boundary anywhere, the tab
still says "React App", and the toolchain is react-scripts 5.0.1 with 61 npm advisories
(3 critical, 35 high).

### What would raise this by 1 point
- `npm test` exits 0, and `src/App.test.js` no longer searches for "learn react".
- At least one test for `usePrediction` with mocked `fetch` and fake timers that asserts: a
  stale response is discarded, `loading` returns to `false` on every exit path, and the
  in flight request is aborted on unmount.
- An `ErrorBoundary` wraps the result area in `src/App.js` so one malformed field cannot
  white screen the app.
- `public/index.html` title, meta description, `public/manifest.json` names and the
  logo192/logo512 icons are the product's, not CRA's.
- `usePrediction` clears `data` (or `App` stops rendering it) when a request for a new
  matchup fails, so a stale prediction can never sit under a fresh error.

### What would raise this by 3 points
- Everything above, plus the "Out" control is reversible: the panel shows a persistent list
  of who is marked out with a way to clear it, driven by the API's `players[].status`
  (`user_marked_out`), and a marked out player can be un-marked without changing teams.
- The Players panel shows the model's own `rotation.<side>.talent` as the team rating, with
  the rows' partial sum labelled as partial (or an "others" row closing the gap), so the
  number on screen is the number the model used.
- Prop contracts exist: either `prop-types` on all five components and the hook's return
  shape, or a TypeScript migration.
- Dependency surface is cleaned up: `axios` removed (it is declared but never imported),
  `react-scripts` and `@testing-library/*` moved to `devDependencies`, and either
  `npm audit --omit=dev` is clean or the toolchain has moved off react-scripts 5.0.1 (Vite)
  with the remaining advisories written down and justified.
- Accessibility pass lands: tab panels wired with `role="tabpanel"` and `aria-labelledby`,
  the loading state announced (`aria-live` or `aria-busy`), and the bar's team code label
  reaching 4.5:1 contrast for ATL, PHX and POR.

## What I looked at

Opened and read in full: `Front-End/src/App.js`, `Front-End/src/hooks/usePrediction.js`,
`Front-End/src/lib/teamColors.js`, `Front-End/src/components/TeamPicker.js`,
`ProbabilitySplitBar.js`, `KeyFactorsPanel.js`, `PlayerImpactPanel.js`,
`ModelHonestyPanel.js`, `Front-End/src/index.js`, `App.test.js`, `App.css`, `index.css`,
`Front-End/package.json`, `public/index.html`, `public/manifest.json`, and
`src/data/team_info.json`.

Read for contract verification only (not reviewed as backend code):
`Back-End/api/app.py`, `Back-End/nba/features/state.py`,
`Back-End/nba/features/state_store.py`, `Back-End/nba/config.py`.

Ran: `react-scripts build` with `CI=true` (compiled successfully, no warnings, 147.44 kB
gzip main bundle), `react-scripts test --watchAll=false` (1 failed, 1 total), `npm audit`,
and one read only in process call to the Flask test client to confirm the payload shape and
the forced out behaviour. I wrote no tracked file: `git status` is clean and
`Front-End/build/` is gitignored and untracked.

Deliberately not covered: model quality, feature engineering, Python code quality, API
security and CORS posture, visual design and typography taste, and anything in
`Back-End/tests/`. I did not drive the UI in a browser, so the layout claims below are read
off the code and are marked as inferred where that matters.

## Strengths

### The fetch race logic is genuinely correct, not cargo cult
- Where: `Front-End/src/hooks/usePrediction.js:33-35`, `:54`, `:61`, `:65`
- What and why: the sequence id is captured before the request and re-checked after
  `await res.json()` (`:54`), so a response that arrives after a newer one has been issued
  cannot overwrite state even though `AbortController` is best effort. `AbortError` is
  swallowed rather than surfaced as a user facing error (`:61`), and `loading` is only
  released by the request that still owns it (`:65`). I tried to construct a stale write and
  could not.
- Fix: none needed. Worth keeping as is.

### Keeping the previous result visible while refetching
- Where: `Front-End/src/App.js:81-84`, `Front-End/src/hooks/usePrediction.js:12-15`
- What and why: dimming the old result to 0.55 opacity instead of blanking the page avoids a
  layout jump on every roster toggle. This is a real UX decision, written down, and it
  matches the hook's behaviour.
- Fix: none, but see the stale-on-error finding below, which is the same mechanism failing.

### The Select value bug was fixed properly and the reason recorded
- Where: `Front-End/src/components/TeamPicker.js:5-14`, `:31-37`
- What and why: keying on the three letter code with `''` as the null sentinel removes the
  MUI out of range warning and makes `exclude` an actual value comparison. Disabling the
  opponent's option rather than hiding it keeps the list stable at 30 rows.
- Fix: none needed.

### SVG charts carry text alternatives
- Where: `Front-End/src/components/ProbabilitySplitBar.js:45-46`,
  `Front-End/src/components/KeyFactorsPanel.js:46-47`
- What and why: both inline SVGs set `role="img"` with an `aria-label` that contains the
  actual numbers, so the charts are not invisible to a screen reader. The player checkboxes
  also carry per row `aria-label`s (`PlayerImpactPanel.js:58`).
- Fix: none needed.

### Colour is never the only channel, and the fallback chain is real
- Where: `Front-End/src/lib/teamColors.js:38-41`, `:57-72`
- What and why: 11 of the 30 teams carry `#FFFFFF` or `#000000` as a brand colour (verified
  in `src/data/team_info.json`), and the near-ink test plus the collision fallback stops
  those from rendering as an invisible bar. Every chart also carries a label, so a colour
  collision degrades gracefully.
- Fix: none, other than the contrast issue listed under Should fix.

### Zero-warning production build
- Where: `Front-End/package.json:19-24`
- What and why: `CI=true npx react-scripts build` compiled successfully with no ESLint
  warnings at all, which is rare and means the lint signal is still usable.
- Fix: none.

## Urgent (fix now)

### Ticking "Out" is irreversible: the checkbox deletes itself
- Where: `Front-End/src/components/PlayerImpactPanel.js:18`, `:42`, `:56-58`;
  `Front-End/src/App.js:28-38`; contract at `Back-End/api/app.py:235` and
  `Back-End/nba/features/state.py:25-27`
- What and why: the checked state of each row comes only from the local `forcedOut` array,
  and a row only exists if the API returned that player. A forced out player's `weight`
  becomes `0.0` (`state.py:27`), and the API sorts by descending weight and slices to the top
  12 (`app.py:235`), so on the 24 of 30 teams whose projected roster is larger than 12 the
  player you just marked out drops out of the response and his row disappears. I confirmed
  this against the live payload: GSW vs BOS returns 12 home rows, marking the top contributor
  out returns 12 rows again with that `person_id` absent, and the home win probability moves
  from 0.4733 to 0.4279. The user is now looking at a prediction that has a player removed,
  with no row, no chip and no checkbox anywhere on the page that says so, and no way to undo
  it short of re-picking a team (which wipes both sides, `App.js:41-42`). A control that
  silently changes the answer and cannot be reversed is worse than no control.
- Fix: stop deriving the checkbox from the returned rows alone. Two parts. (1) In
  `PlayerImpactPanel`, render a header row above each table listing every id in
  `forcedOut[side]`, resolving names from the last payload that contained them (keep a
  `useRef` name cache, or have `App` store `{id, name}` pairs instead of bare ids), each with
  a delete chip that calls `onToggleOut`, plus a "Reset availability" button that clears that
  side. (2) Consume the API's `players[].status === 'user_marked_out'` so the panel stops
  guessing. The cheapest backend fix, if you want it, is to slice to 12 before zeroing
  weights, or to always append forced out players to the response, but the front end must not
  depend on that: it should be correct even when the row is missing.

### The Players panel prints a "rating" that is not the rating the model used
- Where: `Front-End/src/components/PlayerImpactPanel.js:20`, `:27`, `:77-81`; data at
  `Back-End/api/app.py:234-235`, `:242`, unused correct value at `Back-End/api/app.py:290`
- What and why: `total` is the sum of `contribution` over the rows that were drawn, and the
  chip labels it `rating N.NN`. The API computes each player's share against the sum over the
  *whole* roster and then truncates the list to 12, so the displayed sum is systematically
  low. Measured across the shipped serving state: 23 of 30 teams show a gap, worst cases
  Warriors 12.007 shown vs 12.379 used and Bulls 11.824 vs 12.194. The panel's own
  explanatory copy tells the reader these numbers add up exactly to the team rating, and the
  panel comment calls itself the most literally honest view in the product. A number that is
  wrong by 3 percent is not the problem; a stated exactness that does not hold is, because
  this is the panel the product's credibility rests on. The API already returns the true
  value as `rotation.home.talent` and `rotation.away.talent`, and the front end ignores it.
- Fix: in `PlayerImpactPanel`, take the chip value from `prediction.rotation[side].talent`
  and label it `rating` (that is the model's number). Keep the row sum, but either add a
  final "others (N players)" row holding `talent - sum(rows)` so the column still adds up, or
  change the copy to say the listed players account for most of the rating and name how much
  is not shown. Do not leave copy claiming exactness next to a truncated sum.

### A failed refetch leaves the previous matchup on screen, recoloured for the new one
- Where: `Front-End/src/hooks/usePrediction.js:55-58`; `Front-End/src/App.js:26`, `:44`,
  `:81-86`, `:98-103`
- What and why: on a non-ok response or a thrown fetch the hook sets `error` and leaves
  `data` untouched (`:56`, `:63`), while `App` derives `ready` from `Boolean(data)` and
  derives `colors` from the current `homeCode`/`awayCode`. So after picking a new opponent
  and getting a 500, a 422 `FeatureUnavailable`, or a dropped backend, the page shows: the
  new teams in the pickers and their logos, an error alert, and below it the *old* matchup's
  probability split bar and key factors, painted in the *new* teams' colours, at full opacity
  because `loading` is false. The names inside the panels are the old ones, so a careful
  reader can catch it, but the top of the page and the colour coding both say otherwise. The
  same hybrid exists for the 350 ms debounce window plus request time in the happy path,
  where it is at least dimmed to 0.55.
- Fix: two small changes. (1) In `usePrediction`, when a request for a *different* matchup
  fails, clear `data` (keep the keep-previous behaviour only when `homeCode`/`awayCode` are
  unchanged and only the overrides moved: track the last successful `home|away` key in a
  ref). (2) In `App`, derive `colors` from the data being rendered, not from the pickers:
  `matchupColors(data.matchup.home.code, data.matchup.away.code)`. That alone makes whatever
  is on screen internally consistent.

## Should fix

### `loading` can latch on forever: the early return path never releases it
- Where: `Front-End/src/hooks/usePrediction.js:26-31` against `:38` and `:64-66`
- What and why: `setLoading(true)` happens at `:38`, but the guard clause at `:27-31` returns
  before any of that and, critically, never calls `setLoading(false)`. If a run that set
  `loading` true is superseded by a run that takes the guard clause, the effect cleanup
  clears the timer so the `finally` at `:64-66` never executes and the `LinearProgress` at
  `App.js:70` spins forever. Today the only thing preventing this is `TeamPicker` disabling
  the opponent's option (`TeamPicker.js:37`) and offering no empty option, which makes
  `homeCode === awayCode` and the cleared-selection case unreachable through the UI, so I am
  reporting this as latent rather than live: I could not trigger it by clicking. It becomes
  live the moment anyone adds a "clear selection" item, a URL or deep link that seeds the
  codes, or a second entry point that does not disable the duplicate. The hook should not
  depend on a sibling component's `disabled` prop for its own invariant.
- Fix: call `setLoading(false)` inside the guard clause at `:28`, before returning. While
  there, drop the redundant `abortRef.current.abort()` at `:35` (the effect cleanup at
  `:69-72` already aborts the controller it created) or keep `abortRef` and also clear the
  previous timer through it, because right now `refetch` aborts the old fetch without
  clearing the old timer.

### The test suite is red and tests nothing
- Where: `Front-End/src/App.test.js:4-8`
- What and why: this is the untouched CRA boilerplate asserting the text "learn react" is on
  the page. `CI=true npx react-scripts test --watchAll=false` reports
  `Tests: 1 failed, 1 total`. So the front end has zero real coverage, the one existing test
  blocks any CI that runs `npm test`, and the most delicate code in the front end (the
  debounce, abort and sequence logic that the hook's own comment says is not decorative) has
  never been exercised. The test also renders `<App />` with no fetch mock, which means it
  would attempt a real network call if it got that far.
- Fix: delete the boilerplate assertion. Add `src/hooks/usePrediction.test.js` using
  `jest.useFakeTimers()` and a stubbed `global.fetch` covering: (a) only one request fires
  for three rapid team changes inside 350 ms, (b) a slow first response resolving after a
  fast second one does not overwrite `data`, (c) `loading` is false after every terminal
  state including the same-team guard, (d) unmount aborts the in flight request. Add one
  render test per panel using a frozen sample payload (a trimmed copy of a real
  `/api/predict` response) and one for the empty state.

### No error boundary: one bad field white screens the whole app
- Where: `Front-End/src/index.js:7-12`; crash sites include `KeyFactorsPanel.js:42`
  (`g.logodds.toFixed(3)`), `PlayerImpactPanel.js:52-54` (`p.exp_minutes.toFixed(1)`),
  `ModelHonestyPanel.js:63` (`meta.train_window.from_season`)
- What and why: there is no `componentDidCatch` or error boundary anywhere in the tree, so
  any null, missing or string-typed numeric field in the payload throws during render and
  React unmounts the whole app to a blank page. `ModelHonestyPanel` carefully null-guards
  every holdout metric (`:32-37`) and then dereferences `meta.train_window.from_season`
  unguarded two dozen lines later, which shows the defensiveness is ad hoc rather than
  systematic. For a single-page app with one API, a blank page is indistinguishable from "the
  site is down".
- Fix: add `src/components/ErrorBoundary.js` (class component, `componentDidCatch` logging to
  console, fallback with a Retry button that resets state), wrap the result area in
  `App.js:81-120`, and additionally wrap each tab panel so a bad `explanation` does not take
  the probability bar with it. Then make the numeric formatting safe with one shared helper
  (for example `fmt(v, d)` returning a placeholder when `v == null`).

### No prop validation anywhere
- Where: all five files in `Front-End/src/components/`, plus
  `Front-End/src/hooks/usePrediction.js:17`
- What and why: `grep -rn "propTypes\|PropTypes\|defaultProps"` over `src/` returns nothing,
  and the project is plain JS with no TypeScript. Every component takes a loosely shaped
  object (`prediction`, `explanation`, `colors`, `forcedOut`) and reaches several levels into
  it. `Side` in `PlayerImpactPanel.js:17` takes seven props including two callbacks and an
  array, with nothing describing the contract. Any API field rename lands as a runtime crash
  in a component instead of a build error, which is exactly how the original version of this
  app shipped a constant probability for months.
- Fix: add `prop-types` and declare shapes for all five components (`prediction` can share
  one exported `PredictionShape`). If you are willing to spend a day, convert `src/` to
  TypeScript and generate the response type from the API payload instead; that also kills the
  whole class of `.toFixed` crashes above.

### Shipping CRA boilerplate in the page metadata
- Where: `Front-End/public/index.html:10`, `:27`; `Front-End/public/manifest.json` lines 2-3
- What and why: the browser tab says "React App", the meta description says "Web site created
  using create-react-app", the PWA manifest is named "Create React App Sample", and the
  install icons are still `logo192.png`/`logo512.png` from the template even though the app
  ships a real mark at `public/assets/logo-nba.svg`. There is also no Open Graph or Twitter
  card data, so any shared link renders blank. This is the cheapest credibility fix in the
  repo and it is still open.
- Fix: set `<title>NBA Game Predictor</title>`, write a real description, rename the manifest
  entries, replace the two logo PNGs with rasterised versions of `logo-nba.svg`, and add
  `og:title`, `og:description` and `og:image`.

### 61 npm advisories on a toolchain that stopped shipping in 2021
- Where: `Front-End/package.json:5-18`
- What and why: `npm audit` reports 61 vulnerabilities (3 critical, 35 high, 13 moderate, 10
  low). The 3 critical are `proxy-addr`, `shell-quote` and `websocket-driver`, all transitive
  through `react-scripts@5.0.1`, whose last release predates React 19 by three years;
  `@svgr/plugin-svgo`, `css-select` (nth-check), `browserslist` and `launch-editor` are the
  familiar CRA high severity set. Most of these are build and dev-server only, which is the
  mitigating fact, but `npm audit --omit=dev` reports the same 61 because `react-scripts` and
  all three `@testing-library` packages are declared as runtime `dependencies` rather than
  `devDependencies` (`package.json:9-12`, `:16`), so nobody can tell the real production
  surface from the build surface. One advisory *is* runtime: `axios@1.13.2` (high,
  NO_PROXY/SSRF bypass). The build itself works fine on React 19.2.3, so this is risk and
  signal hygiene, not a live break.
- Fix: (1) move `react-scripts` and `@testing-library/*` to `devDependencies` so
  `--omit=dev` means something. (2) Delete `axios`: `grep -rn axios src/` returns nothing,
  the hook uses `fetch` (`usePrediction.js:43`), and the dependency only exists to carry an
  advisory. (3) Bump `@testing-library/user-event` from 13.5.0 to 14.x, which is what RTL 16
  expects. (4) Plan the move off react-scripts to Vite plus Vitest: on a five component app
  it is a half day, it removes most of the 61, and it un-sticks the dev server and Jest
  config. Record whatever is left in a short SECURITY note rather than leaving a 61 figure
  with no context.

### Tab panels are not wired, and the loading state is silent to assistive tech
- Where: `Front-End/src/App.js:90-96`, `:70`
- What and why: MUI's `Tabs`/`Tab` give you `role="tablist"` and `role="tab"`, but the
  content container at `:96` is a plain `Box`, so there is no `role="tabpanel"`, no `id`, no
  `aria-labelledby` and no `aria-controls` on the tabs. A screen reader user hears three tabs
  and then unassociated content, and the arrow-key tab pattern does not announce what
  changed. Separately, `LinearProgress` at `:70` has no `aria-live` or `aria-busy`, and the
  probability itself is not in a live region, so after toggling a player out nothing is
  announced: the number changes silently. `Tabs` also has no `aria-label`.
- Fix: give each tab an `id` and `aria-controls` pointing at its panel, wrap the content
  `Box` with `role="tabpanel"`, `id`, `aria-labelledby` and `tabIndex={0}`, and add
  `aria-label="Prediction detail"` to `Tabs`. Put `aria-busy={loading}` on the results
  container and add a visually hidden `aria-live="polite"` region that announces the new
  home/away percentages when `data` changes.

### Three teams' bar labels fail AA contrast
- Where: `Front-End/src/lib/teamColors.js:44-46`; consumed at
  `Front-End/src/components/ProbabilitySplitBar.js:55-57`
- What and why: `textOn` switches to dark text only above 0.45 relative luminance, which is
  too permissive at the top of the white-text range. Computing the actual ratio for the
  colour `matchupColors` picks for each of the 30 teams, the 12px bold team code on the bar
  comes out at 4.34:1 for ATL and POR (`#E03A3E`) and 3.49:1 for PHX (`#E56020`), against the
  4.5:1 AA requirement for text that is not large (12px bold does not qualify as large). The
  other 27 pass. Small defect, but it is in the one chart every user sees.
- Fix: choose the text colour by maximising the computed contrast ratio instead of
  thresholding luminance: compute the ratio against both `#111827` and `#FFFFFF` and take the
  winner. That fixes all three cases without touching the palette. Optionally add a 1px dark
  outline (`paintOrder: 'stroke'`) on the label for the marginal cases.

### Fetch error copy misattributes server failures and hardcodes the port
- Where: `Front-End/src/hooks/usePrediction.js:53`, `:60-63`, `:3`
- What and why: `await res.json()` at `:53` runs before the `res.ok` check, so any non-JSON
  error response (a Flask debug HTML 500, an nginx 502, a proxy error page) throws inside the
  `try` and is caught at `:60`, where every non-abort error produces "Could not reach the
  prediction service. Is the backend running on port 5000?". So a crashed model bundle reads
  to the user as a server that is not running. The message also names port 5000
  unconditionally even though `API_URL` is overridable via `REACT_APP_API_URL` (`:3`), so a
  deployed build would tell users to check a port that was never involved.
- Fix: check `res.ok` first; parse JSON inside its own try and fall back to `res.statusText`.
  Split the copy: a `TypeError` from `fetch` keeps the connectivity message (and interpolates
  `API_URL` rather than a literal port), while an HTTP status gets "The prediction service
  returned an error (status N)". Surface the API's `error.code` and `request_id` (both already
  in the payload, `Back-End/api/app.py:54-55`) in small print so a bug report can be matched
  to a server log line.

## Nice to fix

### `refetch` is exported but unusable as written
- Where: `Front-End/src/hooks/usePrediction.js:26`, `:69-72`, `:77`
- What and why: `run` returns its own cleanup function, which works because
  `useEffect(() => run(), [run])` happens to use the return value as the effect cleanup
  (`:75`). But it is also handed out as `refetch` (`:77`), and a caller invoking `refetch()`
  gets a cleanup function back that nobody will call, schedules a timer nobody will clear,
  and aborts the in flight controller without clearing its pending timer. No caller exists
  today (`App.js:25` destructures only `data`, `loading`, `error`), so this is a trap for the
  next person rather than a live bug.
- Fix: split the concerns. Keep an internal `start()` that returns a disposer for the effect,
  and expose `refetch` as a stable callback that bumps a `nonce` state the effect depends on.
  Or drop `refetch` from the return value until something needs it.

### The "played N/5" chip hardcodes the backend's rolling window
- Where: `Front-End/src/components/PlayerImpactPanel.js:47-50`, and the copy at `:78`
- What and why: the chip renders `played ${Math.round(p.participation_rate * 5)}/5`. The 5 is
  `config.ROLL_WINDOW` on the server (`Back-End/nba/config.py:34`), which the front end
  cannot see. If that constant ever changes, this chip and the sentence about the team's last
  5 games both start lying with no build error and no test failure. The `Math.round` also
  papers over any non-multiple-of-0.2 rate instead of showing a percentage.
- Fix: have `/api/predict` return the window in `meta` (for example
  `meta.participation_window: 5`) and interpolate it in both places. Until then, show the
  rate as a percentage so no games count is implied.

### `pickHome`/`pickAway` wipe both sides, and the comment says otherwise
- Where: `Front-End/src/App.js:40-42`
- What and why: the comment says changing a team invalidates the *other* team's roster
  overrides, but both handlers reset `{ home: [], away: [] }`, so changing the away team
  discards the availability work the user did on the home side. Resetting the changed side is
  necessary (ids belong to the old team); resetting the untouched side is lost work. The two
  handlers are also recreated every render while the neighbouring `toggleOut` is wrapped in
  `useCallback` (`:28`), which is inconsistent without being harmful.
- Fix: `setForcedOut((prev) => ({ ...prev, home: [] }))` in `pickHome` and the away
  equivalent in `pickAway`, then correct the comment. Wrap both in `useCallback` for
  consistency.

### Empty states are silent `return null`s
- Where: `Front-End/src/components/KeyFactorsPanel.js:14`,
  `Front-End/src/components/PlayerImpactPanel.js:19`, `:71`,
  `Front-End/src/components/ModelHonestyPanel.js:12`
- What and why: if `explanation.groups` is empty, or one side's roster comes back empty, the
  component renders nothing, so the user gets a tab that opens onto blank padding with no
  explanation. The top level empty state (`App.js:73-79`) is good; the per panel ones are
  missing.
- Fix: replace each `return null` that can be reached with data present by a one line MUI
  `Alert severity="info"` saying what is missing and why (for example no projected rotation
  for this team in the current state snapshot).

### `allTeams()` re-sorts on every render
- Where: `Front-End/src/lib/teamColors.js:13-15`; called at
  `Front-End/src/components/TeamPicker.js:36`
- What and why: `allTeams()` copies and sorts the 30 team array on every render of each of
  the two pickers, and the data is a static JSON import that cannot change. Thirty items is
  nothing, but it also means 30 new `MenuItem` elements per render for no reason.
- Fix: compute the sorted array once at module scope and have `allTeams()` return it (or
  export `ALL_TEAMS` directly).

### MUI is used without a theme, and the font it asks for is never loaded
- Where: `Front-End/src/index.js:7-12`; `Front-End/package.json:5-18`;
  `Front-End/public/index.html:3-28`
- What and why: there is no `ThemeProvider` and no `CssBaseline`, so the app runs on MUI's
  default theme, whose `fontFamily` is Roboto first. Roboto is not installed
  (`grep -i "font\|roboto" package.json` returns nothing) and `index.html` loads no webfont,
  so every MUI `Typography` falls back to Helvetica or Arial while `body` separately sets a
  system font stack (`index.css:1-8`). The result is two different type systems in one page,
  and `color="primary"` on the confidence chip (`ProbabilitySplitBar.js:63`) renders MUI
  default blue next to the team palette.
- Fix: add a `ThemeProvider` with `CssBaseline` in `index.js`, set `typography.fontFamily` to
  the same system stack already in `index.css`, and set `palette.primary` to something that
  sits with the team colours. Either that or install `@fontsource/roboto` and import it so
  the default theme gets the font it is designed for.

### `ListItem` keyed on the limitation sentence
- Where: `Front-End/src/components/ModelHonestyPanel.js:51`
- What and why: `key={l}` uses a full sentence as the React key. It works because the four
  strings from `Back-End/api/app.py:296-305` are unique, but two limitations with identical
  text would collide and warn, and the keys are long strings being diffed.
- Fix: `key={i}` is fine for a static, non-reordered list, or have the API return
  `{id, text}` objects.

### A hardcoded market claim in the honesty panel
- Where: `Front-End/src/components/ModelHonestyPanel.js:40-45`
- What and why: the panel asserts that professional betting markets land in the high 60s.
  That number is baked into a JSX string with no source and no date, inside the one panel
  whose job is to be careful about what is actually measured. It is also the only unsourced
  figure on the page.
- Fix: either cite it (a one line footnote with source and season) or soften it to a
  comparison the repo can back, for example the raw Elo baseline log loss of 0.6483 that is
  already measured in `docs/REBUILD_NOTES.md` and present in the API as
  `baseline_raw_elo_logloss` (`Back-End/api/app.py:115`).

## Improvements to existing systems

### The UI discards about a third of the payload it already pays for
- Where: `Back-End/api/app.py:226`, `:239-243`, `:258-266`, `:272-273`, `:279-283`,
  `:288-295` against the whole of `Front-End/src/components/`
- What and why: I grepped every response field against `src/`. Unused by the UI: `rotation`
  (the entire block, including the correct team talent discussed above),
  `matchup.*.record`, `.elo`, `.rest_days`, `.is_back_to_back`, `.last_game_date`,
  `matchup.game_date`, `probability.edge_over_baseline`, `.calibrated`,
  `.calibration_method`, `explanation.base_value_logodds`, `.total_logodds`,
  `.prob_delta_note`, `groups[].evidence` (which `_evidence_for` builds per group at
  `app.py:144-160`), `players[].minute_share`, `.pm36`, `.status`. The server does real work
  to produce `evidence` and nothing renders it. Meanwhile the header claims "Calibrated win
  probability" (`App.js:56`) while the UI never reads `probability.calibrated`, so the claim
  is static text rather than a reflection of the payload.
- Fix: three cheap wins. (1) Under each team name in `ProbabilitySplitBar`, show `record`,
  `elo` and a rest or back-to-back chip from `matchup.*`: that is the context a reader wants
  before trusting a number, and it is already in hand. (2) Put `groups[].evidence` behind an
  expander on each `KeyFactorsPanel` row so the sentence can be checked against the raw Elo,
  talent and rest numbers that produced it. (3) Drive the "calibrated" wording and the
  `calibration_method` chip off the payload in `ModelHonestyPanel`, so if a build ships
  without a Platt calibrator the UI stops claiming calibration.

### Make the dimmed-while-refetching state honest about which matchup it belongs to
- Where: `Front-End/src/App.js:26`, `:84`
- What and why: this is the non-error half of the stale data finding above. During the 350 ms
  debounce plus request time after changing a team, the old prediction is shown at 0.55
  opacity with the *new* teams' colours, so the bar's filled segment and the new logos agree
  while the names and numbers do not.
- Fix: derive `colors` from `data.matchup`, as described in the Urgent section, and consider
  rendering an MUI `Skeleton` for the probability bar when the home/away pair has changed (as
  opposed to only the overrides), keeping the dim-the-old behaviour for override refetches
  where the matchup is the same.

### Give the explanation bars a scale, not just a relative length
- Where: `Front-End/src/components/KeyFactorsPanel.js:16`, `:34`, `:46-57`
- What and why: `max` is the largest absolute contribution in the current response, so every
  bar is normalised to the biggest factor in *this* matchup. A trivial 0.02 log-odds edge
  draws the same full-width bar as a decisive 0.9 one, and nothing on the chart says which it
  is. The numeric label beside each row is the only clue, and it is 12px secondary text. For
  a panel built to prevent over-reading, the bars currently exaggerate weak matchups.
- Fix: normalise against a fixed domain (for example plus or minus 1.0 log-odds, clamped,
  with an overflow marker) and draw labelled gridlines at 0.5 and 1.0, or add a caption
  saying the bars are relative to the largest factor in this matchup. The first option is
  better.

### Lift the `forcedOut` reset rule out of the click handlers
- Where: `Front-End/src/App.js:18`, `:28-42`
- What and why: `forcedOut` holds `person_id`s that are only meaningful for one specific
  team, but nothing in the type ties them together, so correctness depends on two handlers
  remembering to reset. That is the bug class behind the Urgent forced out finding.
- Fix: key the state by team code, for example `{ [teamCode]: Set<personId> }`, and have
  `overrides` read `forcedOut[homeCode]` and `forcedOut[awayCode]`. Stale ids for teams that
  are no longer selected become harmless, no reset is needed, and switching back to a team
  you had configured restores your work.

## New things to add

### A frozen sample payload plus a visual smoke test
- Where: new `Front-End/src/__fixtures__/prediction.sample.json` and
  `Front-End/src/components/*.test.js`
- What and why: every panel reaches several levels into the response, there are no types, and
  the API contract is only documented by the code that reads it. A checked in real response
  from `/api/predict` gives you a contract, test fixtures, and a Storybook-free way to see
  every panel without the backend running.
- Fix: save one real response (GSW vs BOS), add a render test per panel asserting the
  headline numbers appear, and add one test that marks a player out and asserts a control
  still exists to un-mark him (that test would have caught the Urgent finding).

### An offline or demo mode
- Where: `Front-End/src/hooks/usePrediction.js:3`
- What and why: with no backend the app is a picker and an error message, and the data
  snapshot is static anyway (`meta.state_as_of`). A `REACT_APP_DEMO=1` path that serves the
  committed fixture would make the front end reviewable, demoable and testable without
  Python, and would let a Pages deployment exist at all.
- Fix: in the hook, branch on the flag before the fetch and resolve the fixture after a short
  delay, keeping the same loading and sequencing path so the demo exercises real code.

### Deep linking the matchup
- Where: `Front-End/src/App.js:15-17`
- What and why: state lives only in `useState`, so a prediction cannot be shared,
  bookmarked, or reloaded, and the back button does nothing. For a tool whose output people
  will want to argue about, that is the single most requested missing feature in this shape
  of app.
- Fix: read and write `?home=gsw&away=bos&out=1630214,201939` via `URLSearchParams` and
  `history.replaceState` (no router needed). Note that this makes the latent stuck-loading
  bug reachable, because seeded codes bypass the picker's `disabled` guard, so fix that
  first.

### A CI job for the front end
- Where: new `.github/workflows/frontend.yml` (no workflows exist in the repo today)
- What and why: the build is clean and the tests are red, and nothing enforces either. A
  single job keeps the zero-warning build honest and stops the next CRA boilerplate from
  sitting there for two months.
- Fix: run `npm ci`, `CI=true npm run build`, `CI=true npm test -- --watchAll=false` and
  `npm audit --omit=dev --audit-level=high` on pushes touching `Front-End/`. Let the audit
  step warn rather than fail until the toolchain move lands.

## Notes for the next review

- My three Urgent items are each reproducible without a browser. The forced out one:
  `POST /api/predict` for any team whose projected roster is larger than 12 (24 of 30 in the
  shipped state), once plain and once with `overrides.homeUnavailable = [top contributor]`,
  then check whether that `person_id` is still in `players`. It was not, on GSW.
- The rating gap is measurable from `Back-End/artifacts/CURRENT`'s `team_state.pkl` alone:
  compare `teams[tid]['talent']` against the top-12 partial sum. 23 of 30 teams differ, worst
  0.371 (Warriors).
- `Front-End/build/` was regenerated by my build run. It is gitignored and untracked, and
  `git status` was clean afterwards. No tracked file was touched.
- I did not drive the UI in a browser, so I made no claims about mobile layout. The two
  things I would check there next: the baseline tick label in `ProbabilitySplitBar.js:50-54`
  is 9px SVG text positioned at the baseline percentage and will collide with the team code
  label at `:55` when the home probability is near the baseline, and the `height="44"` SVG
  gives the `y="43"` label no room for descenders. Both inferred from the code, not seen.
- Numbers to re-check next round: `npm audit` total (61: 3 critical, 35 high, 13 moderate, 10
  low), front end tests (1 failed of 1), gzip main bundle (147.44 kB), ESLint warnings in a
  `CI=true` build (zero, which is worth protecting).

## Independent verification

An independent reviewer re-checked the three Urgent claims above, trying to break each one.
Everything below was reproduced in-process against the shipped bundle
(`Back-End/artifacts/CURRENT` -> `20260908T202607Z_c08071d`) using the Flask test client, so no
server and no browser were involved. No file outside this report was modified.

### Claim 1: ticking "Out" is irreversible, the checkbox deletes itself

Verdict: **Confirmed**. Corrected severity: **urgent**.

Reproduced exactly as described. `POST /api/predict` for `gsw` vs `bos` returns 12 home rows
and `probability.home = 0.4733`. Repeating the call with
`overrides.homeUnavailable = [1641764]` (Brandin Podziemski, the top contributor at 1.553)
returns 12 home rows again, that `person_id` absent, and `probability.home = 0.4279`. The
mechanism is confirmed at `Back-End/nba/features/state.py:27` (weight is 0.0 when forced out)
and `Back-End/api/app.py:235` (`sorted(..., key=lambda q: -q.weight)[:12]`): `-0.0` is the
largest key, so a forced out player sorts last and falls outside the slice. The front end has
no other source for the row, since `Front-End/src/components/PlayerImpactPanel.js:18` filters
only `prediction.players` and `:42` derives `checked` from `forcedOut`.

Three attempts to break the claim, all of which failed:

- The `status` field at `Back-End/api/app.py:243` does not rescue the UI. In the GSW run with
  one player out, no row in `players` carried `status: "user_marked_out"`, because the only row
  that would have carried it is the one that was sliced off.
- Re-selecting the same team in the picker is not an undo. MUI 7.3.6 guards the item click with
  `if (value !== newValue)` (`Front-End/node_modules/@mui/material/Select/SelectInput.js:284`),
  so clicking the already selected team fires no `onChange` and never reaches the reset at
  `Front-End/src/App.js:41-42`. Recovery really does require selecting a different team, which
  clears both sides.
- Nothing outside the Players tab marks an active override. `ProbabilitySplitBar.js`,
  `KeyFactorsPanel.js` and `ModelHonestyPanel.js` were read end to end and none of them reads
  `forcedOut`, `overrides` or `players[].status`. So after switching tabs the headline number is
  a counterfactual with no marker anywhere on screen. That is what keeps this at urgent.

Two refinements the finding should carry. First, the hiding is bounded: on a roster of size R,
marks are hidden only while `R - marked >= 12`, so GSW hides the first 3 and then zero weight
rows start reappearing (verified: 14 of 15 GSW players out returns 12 rows with 11 of them
flagged `user_marked_out`). Second, the 6 teams whose projected roster is exactly 12 or fewer
(Hawks, Rockets, Grizzlies, Nuggets at 12, Timberwolves and Kings at 10) are not affected at
all; ATL vs BOS with the top contributor out keeps 12 rows, the player present, and
`status: "user_marked_out"`. The claim's own "24 of 30" framing is correct.

### Claim 2: the Players panel prints a "rating" that is not the rating the model used

Verdict: **Partly**. Corrected severity: **should-fix**.

The arithmetic is exactly as claimed and the numbers reproduce to the digit. Loading
`team_state.pkl` and computing the top-12 partial sum against the full roster weighted mean
gives Warriors 12.007 shown versus 12.379 used and Bulls 11.823 versus 12.194, the two worst
cases, with 24 of 30 rosters larger than 12. The live endpoint agrees: the GSW payload carries
`rotation.home.talent = 12.38` while the rows sum to 12.007, and
`Front-End/src/components/PlayerImpactPanel.js:20,27` renders that 12.007 as `rating 12.01`.
No player has a non-positive `gs36`, so the shown value is always the low side.

Why this is Partly rather than Confirmed, and not urgent:

- The copy at `PlayerImpactPanel.js:77-81` says the shares "add up exactly to the team rating
  shown beside each name". The rating shown beside the name *is* the chip, and the rows do sum
  to the chip exactly. So the copy is internally true and is not the falsified claim; the
  mislabeled chip is. The finding is stronger if stated as "the chip is labeled rating but is a
  truncated sum" rather than as a false promise in the body text.
- The error is at most 0.372 on roughly 12.4, under 3 percent, it is displayed at two decimals,
  and it never reaches the prediction. `rotation.*.talent` is what feeds the model and is
  computed independently at `Back-End/nba/features/state.py:48`.

One point in the claim's favour that it did not make, and which is the better argument for
fixing it: the model's talent value *is* already on screen, in the Why tab. The narrative
template at `Back-End/nba/explain/narrative.py:34-35` prints it at one decimal, so for GSW the
Why tab reads "grades 12.4" while the Players tab chip reads "rating 12.01". Two tabs, same
quantity, visibly different numbers. Separately, and worse for comprehension: marking GSW's top
contributor out *raises* the chip from 12.01 to 12.18 (verified live), because talent is a
weighted mean and removing a below-mean contributor lifts it. Any fix should address that, not
just the truncation.

### Claim 3: a failed refetch leaves the previous matchup on screen, recoloured

Verdict: **Partly**. Corrected severity: **should-fix**.

The code behaves exactly as described. `Front-End/src/hooks/usePrediction.js:55-58` sets
`error` and leaves `data` untouched on a non-ok response, `:60-63` does the same on a throw,
`Front-End/src/App.js:44` derives `ready` from `Boolean(data)`, and `App.js:26` derives colors
from `homeCode`/`awayCode` rather than from `data.matchup`. `loading` is cleared in the
`finally` at `usePrediction.js:64-66`, so the stale panel renders at full opacity. The proposed
fix is correct and cheap.

What is overstated is the trigger set. I exercised all 870 ordered team pairs through
`/api/predict` with the shipped bundle: every one returned 200. So neither the 422
`FeatureUnavailable` path (`Back-End/api/app.py:200-201`) nor a 500 is reachable by changing
teams, and the 503 `ModelNotLoaded` path cannot fire after a first success because the bundle is
cached in a module global (`Back-End/api/app.py:44-48`). Bogus override ids also return 200.
Reaching the stale state therefore requires the backend to go away between a successful
prediction and the next team change, which is a real development scenario but not a per matchup
server error.

It is also less silent than the claim reads. The error alert at `App.js:71` is above the fold,
and `ProbabilitySplitBar.js:34,38` prints both old team names in `h6` directly above the bar. So
the defect is an internally inconsistent stale view, the colours contradicting the names, rather
than a wrong answer presented as current. Real, worth fixing, below urgent.

One reachable failing-response path did turn up while probing this, which belongs with claim 1
rather than here: marking an entire roster out returns 200 with
`rotation.home.talent`, `minutes_hhi` and `availability_share` all `NaN`
(`Back-End/nba/features/state.py:42-45` returns NaN when the weight sum is zero), and Flask
serialises those as bare `NaN`, which `JSON.parse` rejects. That means `res.json()` at
`usePrediction.js:53` throws and the user gets the "Could not reach the prediction service"
message while the backend is healthy. It needs 15 ticks on GSW to reach, so it is an edge case,
but it is a wrong error message rather than a stale panel.
