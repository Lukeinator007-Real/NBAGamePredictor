# Accessibility Review: WCAG 2.2 AA (reviewer 11-accessibility)

Commit 4be4a16, branch main. Audited 2026-11-17 by static reading of source plus
verification of the installed MUI v7.3.6 implementation in `node_modules`, and by
computing WCAG relative-luminance contrast ratios over the real values in
`Front-End/src/data/team_info.json`.

## Grade: 5.5/10

This is not an accessibility afterthought, and that matters to the grade. Somebody
deliberately wrote `aria-label` on both SVG charts (Front-End/src/components/ProbabilitySplitBar.js:45,
Front-End/src/components/KeyFactorsPanel.js:46), wired the select label with `useId`
(Front-End/src/components/TeamPicker.js:1,28,30), marked the logos decorative with
`alt=""` (Front-End/src/components/TeamPicker.js:22, Front-End/src/App.js:50), gave every
roster checkbox a unique name (Front-End/src/components/PlayerImpactPanel.js:58), and wrote
a code comment that explicitly reasons about colour not being the only channel
(Front-End/src/lib/teamColors.js:48-56). The core flow is keyboard operable end to end:
MUI's Select is a correct APG select-only combobox (role=combobox, aria-expanded,
aria-haspopup=listbox, options as role=option, verified at
Front-End/node_modules/@mui/material/Select/SelectInput.js:392,461-467,522-526) and MUI Tabs
implement full arrow/Home/End roving focus (Front-End/node_modules/@mui/material/Tabs/Tabs.js:702-736).
Every contribution bar carries both a descriptive `aria-label` and a redundant
plain-language sentence (Front-End/src/components/KeyFactorsPanel.js:46-47,58-60), so the
"Why" chart is genuinely available non-visually, which is better than most data UIs manage.

It is not higher than 5.5 because the gaps are not cosmetic, they are structural, and
several are Level A. The page title is still `React App`
(Front-End/public/index.html:27), a flat SC 2.4.2 failure. There is no `aria-live` or
`role="status"` anywhere in the front end (verified by grep over Front-End/src), so when a
screen reader user ticks a player Out at
Front-End/src/components/PlayerImpactPanel.js:56-58, the headline probability silently
changes and they are never told: the number they last heard is now stale, which is a
wrong answer reaching a user (SC 4.1.3). The tabs have no `aria-controls` and the panel is a
bare `Box` with no `role="tabpanel"` and no `aria-labelledby`
(Front-End/src/App.js:90-110), so the tab/panel relationship exists only visually
(SC 1.3.1, SC 4.1.2). The log-odds explanation lives in a `Tooltip` on a non-focusable
`Typography` (Front-End/src/components/KeyFactorsPanel.js:40-44), so it is mouse-only
(SC 2.1.1). The player tables have no row headers, so a value in the "GS/36" column is
announced with no player attached (Front-End/src/components/PlayerImpactPanel.js:45-51,
SC 1.3.1). And `textOn()`, a function whose docstring promises "adequate contrast"
(Front-End/src/lib/teamColors.js:43-46), uses a luminance threshold of 0.45 when the
mathematically correct crossover is 0.1993, so it returns a failing colour for three of the
thirty teams (SC 1.4.3). It is not lower than 5.5 because nothing here locks a keyboard user
out of the product, both charts have some text alternative, and the automatic wins MUI gives
(scope="col" on head cells, role="alert" on the error, 24px-plus targets) are all actually
landing.

### What would raise this by 1 point
A checkable list. All of these are small and local.

1. `Front-End/public/index.html:27` reads `<title>NBA Game Predictor</title>` or similar,
   not `React App`. Same for `short_name` and `name` in `Front-End/public/manifest.json:2-3`.
2. A `role="status"` live region in `Front-End/src/App.js` that announces, on every settled
   fetch, the home and away team names and both percentages, plus "loading" while
   `loading` is true.
3. `Front-End/src/App.js:70` `LinearProgress` carries an `aria-label` (it already renders
   `role="progressbar"` with no name: see
   Front-End/node_modules/@mui/material/LinearProgress/LinearProgress.js:402).
4. `Front-End/src/components/ProbabilitySplitBar.js:69` no longer uses `warning.main` for
   body text. Measured: MUI default `#ED6C02` on white is 3.11:1 against a 4.5:1 requirement.
5. `Front-End/src/lib/teamColors.js:45` threshold changes from `0.45` to `0.1993` or lower,
   and the Phoenix case (`#E56020`) measures at or above 4.5:1 afterwards.
6. `Front-End/src/components/KeyFactorsPanel.js:48` zero-line stroke measures at or above
   3:1 against the Paper background (currently `#D1D5DB` at 1.47:1).

### What would raise this by 3 points
This is the list that gets the app to a defensible AA claim.

1. Tabs wired per the ARIA pattern: each `Tab` has `id` and `aria-controls`, and the panel
   is an element with `role="tabpanel"`, a matching `id`, `aria-labelledby`, and
   `tabIndex={0}` (Front-End/src/App.js:90-110).
2. The split bar is no longer the only home of its own evidence: the home-court baseline
   value currently drawn at Front-End/src/components/ProbabilitySplitBar.js:50-54 appears as
   real HTML text, and the away segment carries a visible label the way the home segment
   does at line 55.
3. Adjacent fills in the split bar are separated by an explicit stroke or pattern, so the
   boundary survives when the two team colours are equiluminant. Measured today: 109 of the
   435 unordered matchups produce adjacent fills below 1.2:1, including Chicago `#CE1141`
   against New York `#006BB6` at exactly 1.00:1.
4. Player name cells are `component="th" scope="row"`, and each `Table` has an accessible
   name naming the team (Front-End/src/components/PlayerImpactPanel.js:30,45).
5. A single document outline exists: one `h1`, then `h2`/`h3`, and no numeric value or the
   word "vs" rendered as a heading. Verifiable by running an outline tool and seeing no
   heading whose text is a percentage.
6. The log-odds explanation at Front-End/src/components/KeyFactorsPanel.js:40-44 is reachable
   without a mouse.
7. A `main` landmark wraps the content, and axe-core or Lighthouse reports zero violations on
   a loaded prediction with the Players tab open.

## What I looked at

Opened and read in full:

- `Front-End/public/index.html`, `Front-End/public/manifest.json`
- `Front-End/src/index.js`, `Front-End/src/index.css`, `Front-End/src/App.js`, `Front-End/src/App.css`
- `Front-End/src/components/TeamPicker.js`
- `Front-End/src/components/ProbabilitySplitBar.js`
- `Front-End/src/components/KeyFactorsPanel.js`
- `Front-End/src/components/PlayerImpactPanel.js`
- `Front-End/src/components/ModelHonestyPanel.js`
- `Front-End/src/lib/teamColors.js`, `Front-End/src/hooks/usePrediction.js`
- `Front-End/src/data/team_info.json` (all 30 teams, both colour fields)
- `Front-End/package.json`, `Front-End/src/App.test.js`

Verified MUI v7.3.6 behaviour rather than trusting memory, in
`Front-End/node_modules/@mui/material/`: `Typography/Typography.js:121-133` (variant to
element mapping), `Tab/Tab.js:59,254-255`, `Tabs/Tabs.js:702-736`,
`Select/SelectInput.js:392,455-467,522-526`, `TableCell/TableCell.js:184-190`,
`Alert/Alert.js:167`, `LinearProgress/LinearProgress.js:402`,
`internal/SwitchBase.js:39,200-201`, `ButtonBase/ButtonBase.js:54,141-142`,
`ButtonBase/TouchRipple.js:25-39`, `styles/createPalette.js:197`. Grepped the whole package
for `prefers-reduced-motion` and found zero occurrences.

Read `Back-End/api/app.py:225-300` only to confirm which fields are available to the UI, so
that fixes I propose do not require new API work.

Deliberately not covered: the model, the pipeline, the Python tests, security, performance,
and front-end code quality outside the accessibility lens. I did not run the app or a browser
based audit (axe-core, Lighthouse, NVDA, VoiceOver), so every finding below is from source
plus the verified library implementation plus computed contrast arithmetic. Where a finding
depends on runtime rendering I say so in the finding. I also did not audit the 30 team logo
SVGs internally, because they are served through `<img alt="">` and their internal markup is
therefore not exposed.

## Strengths

### Both SVG charts have accessible names, and the "Why" chart has a real text alternative
- Where: Front-End/src/components/KeyFactorsPanel.js:46-47, 58-60, 41-43
- What and why: The contribution chart is not invisible non-text content. Each bar's `svg`
  carries `role="img"` with an `aria-label` that states the factor, the signed value, and
  which team it favours, and immediately below it the same information is repeated as a
  plain-language sentence from `g.sentence`, with the number also in a monospace caption.
  A screen reader user gets the full breakdown linearly without any chart interpretation.
  This is the strongest part of the audit.
- Fix: None needed. Protect it: if the sentence rendering is ever removed, the chart loses
  its text alternative.

### The selects are a correct APG combobox, fully keyboard operable, correctly labelled
- Where: Front-End/src/components/TeamPicker.js:27-41, and
  Front-End/node_modules/@mui/material/Select/SelectInput.js:392,461-467,522-526
- What and why: `useId` generates the `InputLabel` id, the `Select` receives it as
  `labelId`, and MUI composes `aria-labelledby` from it, so each picker is announced with
  "Home team" or "Away team". The trigger is `role="combobox"` with `aria-expanded` and
  `aria-haspopup="listbox"`, the popup is `role="listbox"`, and the items are `role="option"`.
  Satisfies SC 4.1.2, SC 1.3.1 and SC 3.3.2 for the primary input.
- Fix: None.

### Every roster checkbox has a unique accessible name
- Where: Front-End/src/components/PlayerImpactPanel.js:56-58
- What and why: `inputProps={{ 'aria-label': 'mark ' + p.name + ' out' }}` means the
  checkbox is not announced as a bare "checkbox" in a grid of identical controls. This is
  the single most commonly botched control in a table and it is right here (SC 4.1.2).
- Fix: None. Optionally add the team, since two tables sit side by side.

### Decorative images are correctly marked decorative
- Where: Front-End/src/App.js:50, Front-End/src/components/TeamPicker.js:22
- What and why: Both logos use `alt=""`. The adjacent text ("Game Predictor" heading, the
  select's own value) already names them, so an `alt` here would be redundant noise. Correct
  application of SC 1.1.1, not an omission.
- Fix: None.

### Error messages are announced automatically
- Where: Front-End/src/App.js:71, Front-End/node_modules/@mui/material/Alert/Alert.js:167
- What and why: MUI `Alert` defaults to `role="alert"`, so the fetch failure text from
  Front-End/src/hooks/usePrediction.js:56,63 reaches a screen reader without any extra work.
  Note the contrast with the success path, which announces nothing (see Urgent below).
- Fix: None.

### Column headers in the player tables are real headers
- Where: Front-End/src/components/PlayerImpactPanel.js:30-38, and
  Front-End/node_modules/@mui/material/TableCell/TableCell.js:189-190
- What and why: MUI renders head cells as `th` and defaults `scope="col"`, so "Proj min",
  "GS/36" and "Share of rating" are properly associated as column headers. Half of SC 1.3.1
  for these tables is already satisfied. Row headers are the missing half.
- Fix: None for the columns.

### Target sizes all clear the WCAG 2.2 minimum
- Where: Front-End/src/components/PlayerImpactPanel.js:56,
  Front-End/node_modules/@mui/material/internal/SwitchBase.js:39,
  Front-End/node_modules/@mui/material/Tab/Tab.js:59
- What and why: `SwitchBase` keeps `padding: 9` even at `size="small"` (small only shrinks
  the icon to 20px), giving a 38 by 38 hit area, and `Tab` has `minHeight: 48`. Both clear
  the 24 by 24 CSS pixel requirement of SC 2.5.8 with room to spare, including on the
  `padding="none"` cell at line 55. No dragging-only interaction exists anywhere, so
  SC 2.5.7 is satisfied, and nothing is sticky or fixed, so SC 2.4.11 is satisfied.
- Fix: None.

### The language of the page is declared
- Where: Front-End/public/index.html:2
- What and why: `<html lang="en">` satisfies SC 3.1.1, which matters here because the UI is
  dense with abbreviations ("GS/36", three-letter team codes) that a wrong-language speech
  engine would mangle badly.
- Fix: None.

## Urgent (fix now)

### The prediction changes without telling anyone, so a screen reader user can act on a stale number
- Where: Front-End/src/App.js:70-120 (no live region anywhere), with the trigger at
  Front-End/src/components/PlayerImpactPanel.js:56-58 and
  Front-End/src/App.js:41-42
- What and why: Verified by grep over `Front-End/src`: there is no `aria-live`, no
  `role="status"`, no `aria-busy` and no `aria-atomic` anywhere in the front end. The entire
  product output is one number that changes in response to user input. A screen reader user
  reads "61.2%", tabs to Players, ticks a star player Out, and the probability above silently
  becomes something else. Nothing is announced: not the loading state, not the new value, not
  the fact that changing a team at Front-End/src/App.js:41-42 silently discarded every Out
  override they had set. They are then holding a number the model no longer believes. That is
  not a politeness problem, it is incorrect information reaching the user through an
  accessibility defect. SC 4.1.3 Status Messages (AA), with the override reset also touching
  SC 3.2.2.
- Fix: Add a visually hidden `role="status"` region inside `Front-End/src/App.js`, rendered
  unconditionally so it exists before it is updated (a live region injected at the same time
  as its text is often missed by AT). Drive it from `usePrediction` state: while `loading` is
  true, set it to "Updating prediction"; on a settled `data`, set it to the full sentence,
  for example "Atlanta Hawks 61.2 percent, Boston Celtics 38.8 percent. Slight lean." Add a
  second, separate `role="status"` message when `pickHome`/`pickAway` clears `forcedOut` and
  the previous list was non-empty, for example "Team changed, player availability overrides
  cleared." Do not reuse the error `Alert` for this, since `role="alert"` is assertive and
  would interrupt.

### The split bar hides its own evidence from assistive technology, and the away side has no label at all
- Where: Front-End/src/components/ProbabilitySplitBar.js:45-57, with the claim at
  Front-End/src/lib/teamColors.js:48-56
- What and why: The `svg` is `role="img"` with an `aria-label` (lines 45-46). Because an
  `aria-label` on a `role="img"` element replaces the entire subtree in the accessibility
  tree, the two `<text>` children are unreachable: the home-court baseline label at lines
  52-54 and the team code at lines 55-57 are announced to nobody. The component's own comment
  at lines 17-19 says the baseline tick exists "so the reader can see how much of the number
  is home court", which is precisely the honesty argument the whole product is built on, and
  it is available to sighted users only. Separately, the away segment (line 47) has no text
  label while the home segment does (line 55), so inside the chart the away team is
  identified by fill colour alone. The comment at Front-End/src/lib/teamColors.js:55-56 states
  "Colour is therefore never the only channel, every chart also carries a label", and for the
  away segment of the headline chart that is not true. This is SC 1.1.1 (essential non-text
  content without a text alternative) and, within the chart, SC 1.4.1. It also qualifies as
  broken-that-looks-like-it-works: the author wrote the label, and `role="img"` silently
  deleted it.
- Fix: Two changes. First, render the baseline as real HTML next to the chip row, for example
  "Always picking the home team wins 55.3% of the time", driven from the
  `meta.baseline_always_home` value the API already returns
  (Back-End/api/app.py:254), and extend the `aria-label` at line 46 to name the quantity and
  the baseline: "Win probability: Atlanta Hawks 61.2 percent, Boston Celtics 38.8 percent.
  Home-court baseline 55.3 percent." Second, draw the away code symmetrically to line 55,
  anchored to the right edge with `textAnchor="end"`, using `textOn(colors.away)`.

### `textOn()` promises adequate contrast and does not deliver it for three teams
- Where: Front-End/src/lib/teamColors.js:43-46, consumed at
  Front-End/src/components/ProbabilitySplitBar.js:55
- What and why: The function's docstring is "Text colour with adequate contrast against a
  filled swatch", so callers reasonably assume the result is compliant. It is not. The
  threshold `luminance(hex) > 0.45` is wrong by a factor of more than two: computing the real
  crossover between `#FFFFFF` and `#111827` (relative luminance 0.00919) gives 0.1993. White
  text only reaches 4.5:1 when the fill luminance is at or below 0.1833. Running the actual
  `team_info.json` values through `matchupColors` then `textOn` gives three failures for the
  12px bold team code at line 55, which is small text and gets no large-text exemption:
  Phoenix fill `#E56020` at 3.49:1, Atlanta `#E03A3E` at 4.34:1, Portland `#E03A3E` at
  4.34:1. Memphis (4.54:1) and Oklahoma City (4.61:1) pass only by a margin smaller than a
  rounding error. SC 1.4.3 Contrast (Minimum), AA. Phoenix is the pure threshold bug: with
  `#111827` it would clear 4.5:1 comfortably. Atlanta and Portland sit in a genuine dead band
  (fill luminance 0.1922, between 0.1833 and 0.2164) where neither candidate text colour can
  reach 4.5:1, so a threshold change alone does not fix them.
- Fix: Replace the heuristic with the actual contrast computation. Add a
  `contrastRatio(a, b)` helper next to `luminance` and have `textOn` return whichever of
  `#111827` and `#FFFFFF` scores higher, which fixes Phoenix. For the dead band, stop relying
  on text sitting on the raw brand fill: either darken the fill under the label (draw a short
  darkened lead-in rect behind the code), or add `paintOrder="stroke"` with a 3px
  contrasting `stroke` on the `<text>` at line 55, or move the code out of the bar into the
  HTML label block above. Then add a unit test that iterates all 30 teams through
  `matchupColors` and `textOn` and asserts the computed ratio is at least 4.5, so this
  cannot regress.

## Should fix

### The tabs have no panel to control, so the relationship exists only visually
- Where: Front-End/src/App.js:90-110, and
  Front-End/node_modules/@mui/material/Tab/Tab.js:254-255
- What and why: MUI renders `role="tab"` and `aria-selected` but supplies no `aria-controls`
  unless you pass one, and the content at lines 96-110 is a plain `Box`: no `role="tabpanel"`,
  no `id`, no `aria-labelledby`, no `tabIndex`. Grep for `tabpanel` and `aria-controls` across
  `Front-End/src` returns nothing. The consequence is that a screen reader user hears "Why,
  tab, selected, 1 of 3" and has no programmatic route from the tab to the content, cannot
  move focus into the panel as a unit, and gets no announcement that the region changed when
  they arrow between tabs. SC 1.3.1 Info and Relationships (A) and SC 4.1.2 Name, Role, Value
  (A).
- Fix: Give each `Tab` an `id={'tab-' + i}` and `aria-controls={'panel-' + i}`, and replace the
  `Box` at line 96 with a single panel element carrying `role="tabpanel"`,
  `id={'panel-' + tab}`, `aria-labelledby={'tab-' + tab}` and `tabIndex={0}`. Keep the
  render-only-active-panel approach, which is valid as long as the ids follow the active tab.

### The log-odds explanation is mouse-only
- Where: Front-End/src/components/KeyFactorsPanel.js:40-44
- What and why: The `Tooltip` wraps a `Typography variant="caption"`, which renders a `span`
  with no `tabIndex`. MUI attaches focus and blur handlers to the child, but a non-focusable
  span never receives focus, so the tooltip opens on hover only. The text it contains
  ("Contribution in log-odds. Positive favours the home team.") is the one place in the panel
  that explains what the signed number means, and keyboard-only and screen reader users can
  never reach it. SC 2.1.1 Keyboard (A), with SC 1.4.13 Content on Hover or Focus (AA) also
  in play since the content is hover-triggered.
- Fix: Do not solve this with `tabIndex={0}` on a span, which adds a focus stop that
  announces nothing useful. Instead render the sentence once as visible static text in the
  panel intro (next to the existing explanation at lines 21-24), and give each numeric
  caption an `aria-label` such as "plus 0.213 log-odds". Then the tooltip becomes a
  convenience rather than the only route to the information.

### The player tables have no row headers and no accessible names
- Where: Front-End/src/components/PlayerImpactPanel.js:30, 45-51
- What and why: The player name is rendered in a `TableCell` with no `component`/`scope`, so
  MUI emits a `td` (verified at
  Front-End/node_modules/@mui/material/TableCell/TableCell.js:184-190: `scope` is only
  defaulted for head cells). In table navigation mode a screen reader reads "22.4" in the
  "Proj min" column with no row context, so the user cannot tell whose minutes those are.
  Two structurally identical tables sit side by side (lines 84-89) with the team name only in
  a heading above (line 26) and no `caption` or accessible name on either `Table`, so once
  inside a table there is no way to tell which team you are in. SC 1.3.1 Info and
  Relationships (A).
- Fix: On the player cell at line 45 pass `component="th" scope="row"`. On the `Table` at
  line 30 add `aria-label={teamName + ' rotation and rating contributions'}`, or better a real
  `<caption>` via MUI's `TableCaption` pattern so it is visible too. Also extend the checkbox
  label at line 58 to include the team, for example "mark Jalen Johnson, Atlanta Hawks, out".

### The page title is CRA boilerplate
- Where: Front-End/public/index.html:27, with Front-End/public/manifest.json:2-3 and
  Front-End/public/index.html:8-11
- What and why: `<title>React App</title>` does not describe the topic or purpose of the
  page, which is a direct SC 2.4.2 Page Titled (A) failure. The title is the first thing a
  screen reader announces on load and the only label in a browser tab list or window
  switcher, so a user with several tabs open cannot find this one. `manifest.json` carries
  `"short_name": "React App"` and `"name": "Create React App Sample"`, so an installed
  instance is also unnamed, and the meta description at lines 8-11 still says "Web site
  created using create-react-app".
- Fix: Set the title to "NBA Game Predictor", the manifest `short_name` to "Game Predictor"
  and `name` to "NBA Game Predictor", and write a real meta description. If a future version
  gains routes, update the title per view.

### Non-text contrast fails for the chart axis and for three teams' bars
- Where: Front-End/src/components/KeyFactorsPanel.js:48 and 49-56,
  Front-End/src/lib/teamColors.js:38-41
- What and why: Measured against the white `Paper` background
  (Front-End/src/App.js:85,89): the zero-line at line 48, `stroke="#D1D5DB"`, is 1.47:1. That
  line is the entire basis for reading whether a bar points left or right, so it is a
  graphical object required to understand the content and needs 3:1. Separately, `isNearInk`
  at lines 38-41 only rejects luminance above 0.85, which lets three fills through that are
  effectively invisible on white: Denver `#FEC524` at 1.59:1, San Antonio `#C4CED4` at
  1.60:1, Indiana `#FDBB30` at 1.70:1. A San Antonio bar on a white panel is a ghost. SC
  1.4.11 Non-text Contrast (AA).
- Fix: Change the zero-line to a token that measures at least 3:1 on white, for example
  `#6B7280` (4.83:1). For the fills, either tighten `isNearInk` to also reject anything whose
  contrast against the panel background is below 3:1 and fall through to the next candidate
  or the neutral, or keep the brand fill and add a 1px `stroke` at 3:1 around each `rect` at
  lines 49-56 and each segment at
  Front-End/src/components/ProbabilitySplitBar.js:47-48. The stroke approach is better,
  because it preserves team identity.

### Adjacent split-bar fills can be exactly equiluminant, which erases the boundary
- Where: Front-End/src/lib/teamColors.js:60-71, rendered at
  Front-End/src/components/ProbabilitySplitBar.js:47-48
- What and why: The de-duplication at lines 68-71 compares uppercased hex strings, so it only
  catches byte-identical colours. I ran all 435 unordered matchups through `matchupColors`
  and computed the ratio between the resulting home and away fills: 109 pairs come out below
  1.2:1 and 189 below 1.5:1. Chicago `#CE1141` against New York `#006BB6` measures exactly
  1.00:1, and Boston `#007A33` against Chicago `#CE1141` measures 1.01:1. The second case is
  the textbook problem: a saturated red and a saturated green at identical luminance, drawn
  as two touching rects with no separator. For a viewer with deuteranopia or protanopia this
  is one undifferentiated bar, and because there is no border and the away segment has no
  label, the split position cannot be recovered from the chart at all. I did not run a
  dichromacy simulator, so that last step is inference from the hue and the measured
  luminance equality, but the measurement itself is exact. SC 1.4.11 Non-text Contrast (AA)
  for the adjacent graphical objects, and SC 1.4.1 Use of Color within the chart.
- Fix: Draw an explicit separator at the split: a 2px `rect` or `line` at `x = pHome * 100%`
  in a colour that measures at least 3:1 against both fills, which in practice means the
  panel background or near-black. Additionally replace the exact-match test at lines 68-71
  with a contrast test, falling through to the neutral pair when the two candidate fills
  measure below roughly 1.5:1 against each other. Label both segments (see the Urgent item
  above), so the encoding is never purely positional plus chromatic.

### The toss-up warning is the least readable text on the page
- Where: Front-End/src/components/ProbabilitySplitBar.js:68-71
- What and why: `color: 'warning.main'` with no `ThemeProvider` anywhere in the app (verified
  by grep: no `ThemeProvider`, `createTheme` or `CssBaseline` in `Front-End/src`) resolves to
  the MUI default `#ed6c02`
  (Front-End/node_modules/@mui/material/styles/createPalette.js:197), which measures 3.11:1
  on the white `Paper`. `variant="body2"` is 0.875rem, well inside small text, so the
  requirement is 4.5:1. The sentence is "This is essentially a toss-up. The model is barely
  separating these two.", which is the single most important caveat the product emits, and it
  is rendered in the one colour on the page that fails contrast. SC 1.4.3 Contrast (Minimum),
  AA.
- Fix: Use `warning.dark` (`#e65100`, which still measures around 3.6:1 and is not enough on
  its own) or better, render this as a MUI `Alert severity="warning"`, which supplies its own
  compliant dark text on a tinted background plus `role="alert"` so the caveat is actually
  announced. That fixes contrast and SC 4.1.3 for this message in one change.

### There is no heading structure, and values are rendered as headings
- Where: Front-End/src/App.js:52,65;
  Front-End/src/components/ProbabilitySplitBar.js:34-40;
  Front-End/src/components/ModelHonestyPanel.js:18;
  Front-End/src/components/PlayerImpactPanel.js:26;
  Front-End/src/components/KeyFactorsPanel.js:39,66
- What and why: MUI's `defaultVariantMapping`
  (Front-End/node_modules/@mui/material/Typography/Typography.js:121-133) maps `h4` to `h4`,
  `h5` to `h5`, `h6` to `h6`, and both `subtitle1` and `subtitle2` to `h6`. Tracing the
  actual output: the page's first and only top-level heading is an `h5` ("Game Predictor",
  App.js:52); there is no `h1`, `h2` or `h3` anywhere (verified by grep over
  `Front-End/src`); the word "vs" is an `h6` (App.js:65); the two probability percentages are
  `h4` elements (ProbabilitySplitBar.js:35,40), so a heading list contains "61.2%" and
  "38.8%" as headings at a higher level than the page title; each holdout metric value is an
  `h6` (ModelHonestyPanel.js:18), so "0.6176" and "0.2153" are headings too. Heading
  navigation is the primary way screen reader users orient on a dense page, and here it
  produces a list of numbers and the word "vs" with no document structure. SC 1.3.1 Info and
  Relationships (A) and SC 2.4.6 Headings and Labels (AA).
- Fix: Use `variant` for size and `component` for semantics, which is what the prop is for.
  App.js:52 becomes `variant="h5" component="h1"`. App.js:65 becomes `component="span"`
  (or render the "vs" as an `aria-hidden` decorative element, since the Home and Away labels
  already carry the meaning). ProbabilitySplitBar.js:34,39 become `component="h2"`, and lines
  35,40 become `component="p"`. Panel headings (KeyFactorsPanel.js:20,
  PlayerImpactPanel.js:76, ModelHonestyPanel.js:25) become `component="h2"`, their
  subsections (`subtitle2` at KeyFactorsPanel.js:66, ModelHonestyPanel.js:48, `subtitle1` at
  PlayerImpactPanel.js:26) become `component="h3"`, and ModelHonestyPanel.js:18 becomes
  `component="p"`. The factor labels at KeyFactorsPanel.js:39 should be `component="h3"` only
  if you want them in the outline, otherwise `component="p"`.

### The scrollable table region cannot be scrolled from the keyboard
- Where: Front-End/src/components/PlayerImpactPanel.js:29
- What and why: `<Box sx={{ overflowX: 'auto' }}>` creates a horizontal scroll container with
  no `tabIndex`, so it never receives keyboard focus and a keyboard-only user has no way to
  scroll it. Content clipped on the right (the "Out" column is last, so at narrow widths that
  is the checkbox column) becomes unreachable without a pointer. A screen reader user who
  tabs to a checkbox will have it scrolled into view by the browser, so the specific case of
  the checkboxes is partly rescued, but the "Share of rating" numbers are not focusable and
  stay unreachable. SC 2.1.1 Keyboard (A). I am inferring the clipping from the fixed column
  set rather than from a measured render, but the missing `tabIndex` is observed.
- Fix: Add `tabIndex={0}` plus `role="region"` and an `aria-label` naming the team to the
  scroll container, which is the standard pattern for a scrollable data table and also gives
  the table a programmatic name. Consider dropping a column at narrow widths instead, since a
  five-column table is not the only way to present this.

## Nice to fix

### The progress bar is an unnamed progressbar
- Where: Front-End/src/App.js:70, and
  Front-End/node_modules/@mui/material/LinearProgress/LinearProgress.js:402
- What and why: MUI unconditionally sets `role="progressbar"` on the root and only adds
  `aria-valuenow` for determinate variants (line 376). With no `aria-label` or
  `aria-labelledby`, a screen reader encounters a progressbar with no name and no value, which
  is an unhelpful object in the reading order. SC 4.1.2 Name, Role, Value (A), though with
  low practical impact because a live region (see Urgent) is the real fix for conveying
  loading.
- Fix: `<LinearProgress aria-label="Loading prediction" />`. Keep the name rather than hiding
  the element, and let the new `role="status"` region carry the full sentence.

### Missing metrics are rendered as a bare dash character
- Where: Front-End/src/components/ModelHonestyPanel.js:27, 32-37, 42
- What and why: When a holdout metric is absent the UI shows a lone dash glyph. Screen
  readers either skip punctuation entirely at default verbosity or announce the character
  name, so the user hears an `h6` heading with no content, or a heading whose name is a
  punctuation mark. Either reads as a rendering bug rather than as "we do not have this
  number", which is at odds with the honesty the panel exists to deliver. SC 1.3.1, low
  severity.
- Fix: Render the string "Not available" (visually abbreviate with CSS if the layout needs
  it), or wrap the glyph in a `<span aria-label="not available">`.

### The disabled option does not say why it is disabled
- Where: Front-End/src/components/TeamPicker.js:37
- What and why: The team already chosen on the other side is rendered as a disabled
  `MenuItem`, which MUI exposes as `aria-disabled`. A screen reader user hears "Boston
  Celtics, unavailable" with no explanation, and has to infer the reason. SC 3.3.2 Labels or
  Instructions (A), low severity because the inference is easy once both pickers are known.
- Fix: Append context to the disabled item's text, for example "Boston Celtics (already the
  away team)", or add static instructional text under the pickers.

### No landmark structure
- Where: Front-End/src/App.js:47-48, 49-59, 121-122
- What and why: The whole app is `Box > Container > Box/Paper`, with no `main`, `header` or
  `nav`. Screen reader users commonly navigate by landmark first, and here the landmark list
  is empty, so there is no way to jump past the header block to the result. SC 2.4.1 Bypass
  Blocks is arguably not engaged because this is a single view with no repeated blocks, so I
  am filing this under SC 1.3.1 rather than claiming a 2.4.1 failure.
- Fix: `<Container component="main" ...>` at line 48 and `component="header"` on the header
  `Box` at line 49. If a nav or repeated block is ever added, add a skip link too.

### SVG label text does not respond to text-only zoom
- Where: Front-End/src/components/ProbabilitySplitBar.js:52 (`fontSize="9"`), 55
  (`fontSize="12"`), and the fixed `height: 44` at line 44 and `height="16"` at
  KeyFactorsPanel.js:46
- What and why: These are SVG user units, not `rem` or `em`, so a reader who raises only the
  text size (a common assistive setting, distinct from full page zoom) leaves the baseline
  caption at 9 physical pixels. Full browser zoom does scale it, and WCAG accepts browser
  zoom as satisfying SC 1.4.4 Resize Text, so I am not calling this a failure. A 9px caption
  is below any reasonable floor regardless.
- Fix: Express the SVG font sizes in `em` so they inherit, raise the baseline caption to at
  least 11px, and let the container height derive from content rather than a hard 44.

### Nothing in the stack respects prefers-reduced-motion
- Where: Front-End/src/App.js:82 (`Fade`), 70 (indeterminate `LinearProgress`), 84
  (`transition: 'opacity 120ms'`)
- What and why: I grepped the whole of `Front-End/node_modules/@mui/material` for
  `prefers-reduced-motion` and found zero occurrences, and `Front-End/src/App.css` and
  `index.css` contain no media queries at all, so none of the app's motion is gated on the
  user's setting. Being accurate about the standard: the `Fade` (roughly 225ms) and the 120ms
  opacity transition are short, non-looping, and not triggered by scroll, so they do not
  violate any AA criterion. The indeterminate `LinearProgress` does loop continuously for the
  whole fetch, which brushes SC 2.2.2 Pause, Stop, Hide, but a loading indicator is normally
  covered by the "essential" exception. SC 2.3.3 Animation from Interactions, which would
  cover the `Fade`, is AAA. So: not an AA failure, but a cheap and worthwhile win, and the
  pulsating focus ripple discussed below makes it more than cosmetic.
- Fix: Add a global `@media (prefers-reduced-motion: reduce)` block in
  `Front-End/src/App.css` that sets `animation-duration: 0.01ms !important` and
  `transition-duration: 0.01ms !important`, and pass `timeout={0}` to the `Fade` when
  `window.matchMedia('(prefers-reduced-motion: reduce)').matches`. Consider swapping the
  indeterminate bar for a determinate or static "Updating" label.

### The focus indicator on the roster checkboxes is a faint pulsating ripple and nothing else
- Where: Front-End/src/components/PlayerImpactPanel.js:56, with
  Front-End/node_modules/@mui/material/ButtonBase/ButtonBase.js:54,141-142,
  Front-End/node_modules/@mui/material/internal/SwitchBase.js:200-201, and
  Front-End/node_modules/@mui/material/ButtonBase/TouchRipple.js:30
- What and why: `ButtonBase` sets `outline: 0` on its root (line 54), removing the browser's
  native focus ring. `SwitchBase` enables `focusRipple` (line 201), so on focus-visible
  `ButtonBase` calls `ripple.pulsate()` (line 142) and the only indicator is a pulsating
  circle at opacity 0.3 of `currentColor`. There is no `.Mui-focusVisible` CSS in
  `Checkbox.js` or `SwitchBase.js` (grep returns nothing) and no focus CSS anywhere in the
  app (grep over `App.css` and `index.css` returns nothing). I am reading implementation
  rather than a rendered screenshot, so treat the visual characterisation as inference, but
  the code path is observed. SC 2.4.7 Focus Visible (AA) is arguably met, since a visible
  change does occur. SC 2.4.13 Focus Appearance, which would require a 3:1, 2px-perimeter
  indicator, is AAA and is clearly not met. The practical cost is real on a 12-row table of
  identical checkboxes, where losing your place is easy. The select and the tabs are in better
  shape: the outlined input's focus border is `primary.main` `#1976D2` at 4.6:1 against white,
  and the tab indicator is a solid 2px underline.
- Fix: Add one global rule in `Front-End/src/App.css`:
  `.MuiCheckbox-root.Mui-focusVisible { outline: 2px solid #1976D2; outline-offset: 2px; }`,
  or set it once in a `ThemeProvider` under `MuiButtonBase.styleOverrides.root`. Doing it in a
  theme also gives you somewhere to fix `warning.main`.

### The home team code can be drawn over the wrong background
- Where: Front-End/src/components/ProbabilitySplitBar.js:55
- What and why: The team code is positioned at a fixed `x="8"` while the home rect's width is
  `pHome * 100%` (line 48). The `fill` is computed from `colors.home`, so if the home segment
  is ever narrower than the text, the label sits partly on the away fill and the contrast
  calculation is against the wrong colour. I did not observe this at a rendered size: with a
  roughly 1000px bar and realistic probabilities above about 10%, the segment is wide enough,
  and even at 320px and 15% the 3-character code just fits. So this is a latent fragility
  rather than a confirmed failure, flagged because the same line is already an SC 1.4.3
  failure for three teams.
- Fix: When `pHome` falls below a threshold (roughly 12%), switch the label to sit outside
  the segment with `textOn` computed against the page background instead. Resolving this
  alongside the symmetric away-side label from the Urgent item is the cleanest route.

## Improvements to existing systems

### Turn `teamColors.js` into a contrast-aware colour resolver with tests
- Where: Front-End/src/lib/teamColors.js:17-73
- What and why: The module already has the right instincts and half the machinery: it
  computes real WCAG relative luminance (lines 27-35), it knows brand colours can be
  unusable (lines 38-41), and it de-duplicates collisions (lines 68-71). What it lacks is the
  one primitive that makes all three decisions correct, a contrast ratio function. Every
  colour finding in this report traces back to a luminance threshold standing in for a
  contrast computation. Because this is one small pure module with no dependencies, it is the
  highest-leverage accessibility fix in the front end.
- Fix: Add `export function contrastRatio(a, b)` implementing
  `(Lmax + 0.05) / (Lmin + 0.05)`. Rewrite `textOn` to pick the better of two candidates by
  measured ratio. Rewrite `isNearInk` as `isUnusableOn(fill, background)` returning true when
  `contrastRatio(fill, background) < 3`. Replace the exact-hex comparison in `matchupColors`
  with `contrastRatio(home, away) < 1.5`. Then add a Jest test that loops all 30 teams and all
  435 pairs and asserts: text on fill is at least 4.5:1, fill against `#FFFFFF` is at least
  3:1, and the two fills in a pair are at least 1.5:1 apart. That test is about 20 lines and
  it permanently closes this class of defect.

### Give every chart a visible, tabular text equivalent rather than relying on `aria-label`
- Where: Front-End/src/components/ProbabilitySplitBar.js:44-59,
  Front-End/src/components/KeyFactorsPanel.js:46-57
- What and why: `aria-label` on `role="img"` is a one-line summary that only AT users get,
  and it is write-only: nobody notices when it drifts out of sync with the chart, which is
  exactly how the baseline label at lines 50-54 ended up unreachable. The `KeyFactorsPanel`
  already proves the better pattern by accident, with the sentence at lines 58-60 carrying the
  same information as the bar. Extending that to every chart benefits sighted users with low
  vision and cognitive-load users too, not just screen reader users, and removes the sync
  risk.
- Fix: For the split bar, render the baseline and the edge over baseline (the API already
  returns `probability.edge_over_baseline` at Back-End/api/app.py:271) as visible text under
  the chart. For the contributions, add a "show as table" disclosure rendering the same groups
  as a proper `table` with `scope="row"` on the factor name. Keep the `aria-label` as a
  summary, but stop making it the only route.

### Put a `ThemeProvider` in place so accessibility decisions have one home
- Where: Front-End/src/index.js:7-12 (no provider), Front-End/src/App.css:3-7
- What and why: There is no `ThemeProvider`, `createTheme` or `CssBaseline` anywhere
  (verified by grep), so the app inherits MUI defaults including the `warning.main` that fails
  contrast, and every accessibility fix has to be applied per component or as a global CSS
  override. The background colour already lives in a separate stylesheet
  (App.css:3-7) rather than in a palette, so the Paper-versus-page relationship that all the
  contrast arithmetic depends on is not expressed anywhere a component can read.
- Fix: Add `createTheme` with: an accessible `warning` and `text.secondary`, a
  `MuiButtonBase.styleOverrides.root` focus-visible outline, a `MuiTypography.defaultProps`
  `variantMapping` that stops mapping `subtitle1`/`subtitle2` to `h6`, and the page and paper
  backgrounds so `teamColors.js` can be given the real background to measure against. Wrap
  `App` with `ThemeProvider` and `CssBaseline` in `Front-End/src/index.js`.

### Make the accessible name of the split bar say what the numbers are
- Where: Front-End/src/components/ProbabilitySplitBar.js:46
- What and why: The current label is "Atlanta Hawks 61.2%, Boston Celtics 38.8%". Standing
  alone in the accessibility tree it does not say these are win probabilities, nor which team
  is home. The adjacent HTML does say so (lines 33-40), but an image label should be
  self-sufficient, since users navigate to graphics directly.
- Fix: "Win probability bar. Home, Atlanta Hawks, 61.2 percent. Away, Boston Celtics, 38.8
  percent." Also spell "percent", because some speech engines read a bare `%` inconsistently
  inside a label string.

## New things to add

### An automated accessibility gate in CI
- Where: Front-End/package.json:19-24, Front-End/src/App.test.js:1-8
- What and why: There is no accessibility test of any kind, and the only front-end test is
  the untouched CRA placeholder looking for a "learn react" link, which cannot pass against
  the current `App.js`. Roughly half the findings in this report (page title, missing
  `tabpanel`, unnamed progressbar, missing row headers, contrast on the warning text) are
  detectable automatically, so they would never have shipped with a gate in place. This is
  the single change that keeps this report from needing to be written again.
- Fix: Add `jest-axe` and replace `App.test.js` with a test that renders `App` with a mocked
  `fetch` returning a captured prediction payload, then asserts `expect(await axe(container))
  .toHaveNoViolations()` in three states: empty, loaded with the Why tab, and loaded with the
  Players tab. Add the `teamColors` contrast test described above. CRA's eslint config already
  includes `eslint-plugin-jsx-a11y`, so also extend `eslintConfig` with
  `plugin:jsx-a11y/recommended` to catch the static cases at lint time.

### A manual screen reader pass recorded in the docs
- Where: docs/REBUILD_NOTES.md (the measured record), docs/reviews/2026-11-17/
- What and why: The project's strongest habit is writing down what was measured rather than
  what was hoped. Accessibility has had none of that treatment: there is no record of anyone
  driving this app with a screen reader. Automated tools catch perhaps 40% of real barriers,
  and three of the findings above (the hidden baseline text, the silent probability change,
  the equiluminant bar) are exactly the kind that axe reports as clean.
- Fix: Run the full flow (pick two teams, read the verdict, visit all three tabs, tick a
  player out, read the new verdict) under NVDA with Firefox and under VoiceOver with Safari.
  Record in `docs/REBUILD_NOTES.md`, in the same measured style as the holdout metrics, what
  was announced at each step and what was not. Repeat it after the live-refresh work, because
  a background data refresh that changes the number on screen is a new SC 4.1.3 surface.

### A text-first view of the prediction
- Where: new, alongside Front-End/src/components/ProbabilitySplitBar.js
- What and why: The API already returns everything needed for a complete prose rendering:
  `probability.frequency_phrase`, `probability.confidence_tier`,
  `explanation.groups[].sentence`, `explanation.counter_case`, and the `limitations` array
  (Back-End/api/app.py:271-290). A plain, chart-free view assembled from those fields would
  serve screen reader users, low-vision users at high magnification, users with reduced
  cognitive load, and anyone on a narrow phone, and it costs no new backend work. It also
  gives the project a reference answer for "what should the charts be communicating", which
  makes the `aria-label` drift problem self-correcting.
- Fix: Add a "Read as text" toggle that renders the same payload as a single structured
  article: verdict sentence, the baseline comparison, each factor sentence as a list item with
  its signed value, the counter case, then the limitations. Persist the choice in
  `localStorage`.

### Dark mode and a high-contrast mode
- Where: Front-End/src/App.css:3-7, Front-End/src/lib/teamColors.js
- What and why: The page background is hard-coded to `#F3F4F6` and all contrast reasoning in
  `teamColors.js` implicitly assumes a light background, so a user whose OS is set to dark
  gets a bright page with no way to change it. This is not a WCAG AA requirement, and I am
  not filing it as a failure. It is, however, a real accessibility need for photophobia and
  for some low-vision users, and it is cheap once a `ThemeProvider` exists.
- Fix: Add `colorSchemes` to the theme with `prefers-color-scheme` support, move the
  background out of `App.css` into the palette, and pass the resolved background into
  `teamColors` so the fill and text decisions are made against the live background rather
  than an assumed white. Add a high-contrast variant that drops team fills entirely in favour
  of a validated neutral pair plus labels.

## Notes for the next review

Reproducing my numbers. Every contrast figure in this report comes from the WCAG relative
luminance formula applied to the literal hex values in
`Front-End/src/data/team_info.json` after passing them through `matchupColors` from
`Front-End/src/lib/teamColors.js:57-73`. The key constants: `#111827` has relative luminance
0.00919; white text reaches 4.5:1 only when the fill luminance is at or below 0.1833;
`#111827` reaches 4.5:1 only when the fill luminance is at or above 0.2164; the optimal
crossover between the two is 0.1993 against the 0.45 in the code. The three failing team-code
cases are Phoenix (`#E56020`, 3.49:1), Atlanta and Portland (`#E03A3E`, 4.34:1), and the two
marginal passes to watch are Memphis (4.54:1) and Oklahoma City (4.61:1). The three fills that
fail SC 1.4.11 against white are Denver (1.59:1), San Antonio (1.60:1) and Indiana (1.70:1).
Across the 435 unordered matchups, 109 produce adjacent fills below 1.2:1.

Where I was careful not to overclaim. I did not run the app or any browser-based tool, so
three findings are marked as inference: the visual weakness of the checkbox focus ripple (the
code path is observed, the appearance is not), the clipping of the scrollable table (the
missing `tabIndex` is observed, the clipping is not), and the home-code overlap at low home
probability (latent, not reproduced). Reduced motion is honestly not an AA failure here, and I
said so rather than padding the list: the `Fade` is short and non-looping, and SC 2.3.3 is
AAA. Likewise I did not claim SC 2.4.1 Bypass Blocks for the missing `main`, because this is a
single view, and I did not claim SC 1.4.4 Resize Text for the 9px SVG caption, because browser
zoom is an accepted technique. WCAG 2.2's other new criteria were checked and pass or do not
apply: SC 2.5.7 Dragging Movements (no drag interactions), SC 2.4.11 Focus Not Obscured
(nothing sticky or fixed), SC 3.3.8 Accessible Authentication and SC 3.3.7 Redundant Entry (no
auth, no multi-step entry), SC 3.2.6 Consistent Help (no help mechanism exists to be
inconsistent).

What a reviewer should check first next time, in order: does a `role="status"` region exist and
does it fire on the player-override path; does the split bar expose its baseline as text; does
`teamColors.js` contain a `contrastRatio` function with a test over all 30 teams; is there an
`h1`; do the tabs have `aria-controls` pointing at a `role="tabpanel"`. Those five cover the
three Urgent items and the two highest-impact Should-fix items.

What the roadmap will make worse. Two of the documented gaps interact badly with
accessibility. The probability interval, when it arrives, becomes a second number inside the
same chart, so build its text equivalent before its visual one. Live refresh is a background
content change on a page whose numbers are already announced to nobody, so the `role="status"`
region is a prerequisite rather than a nice-to-have: a prediction that silently updates
underneath a screen reader user is strictly worse than one that never changes.

## Independent verification

A second reviewer re-opened the three urgent claims above with the brief of refuting them. The
code was read line by line and the contrast arithmetic was re-run from `team_info.json` through
`matchupColors` and `textOn`. Verdicts below. Nothing above this section was changed.

### Claim 1: prediction changes without announcement (Front-End/src/App.js:70-120)

**Verdict: Partly. Corrected severity: should-fix.**

The factual core holds. `grep -rn "aria-live\|role=\"status\"\|aria-busy\|aria-atomic"` over
`Front-End/src` returns nothing; the only ARIA in the whole tree is
`Front-End/src/components/ProbabilitySplitBar.js:45-46`,
`Front-End/src/components/KeyFactorsPanel.js:46-47` and
`Front-End/src/components/PlayerImpactPanel.js:58`. `Front-End/public/index.html` contains no
`aria` or `role` at all, so no live region is being supplied from the document shell either.
`Front-End/src/App.js:70` mounts a bare `LinearProgress` with no accessible name and no
surrounding live region, and `Front-End/src/App.js:84` signals refetch with `opacity: 0.55`
only, which is a purely visual channel. The data path confirms the number really does change
under the user: `Front-End/src/hooks/usePrediction.js:26` folds `overrides` into
`overridesKey`, which is a dependency of `run` (line 70) and therefore of the effect at line 72,
so ticking a box at `PlayerImpactPanel.js:56-58` refires the request 350 ms later and replaces
`data`. SC 4.1.3 is genuinely unmet.

Where the claim is overstated: it is framed as "incorrect information reaching the user", which
is the bar for urgent. Nothing incorrect is ever present in the DOM. The rendered text at
`ProbabilitySplitBar.js:33-41` is always the current model output, in plain accessible HTML, at
heading and h4 weight; the defect is a missing announcement, not a wrong value. The user's own
action (ticking a checkbox whose state change the AT does announce via the label at
`PlayerImpactPanel.js:58`) is the trigger, so the user has a reason to re-read. Errors are in
fact announced: MUI `Alert` at `App.js:71` carries `role="alert"` by default, so the one
genuinely urgent class of message does reach the user.

The SC 3.2.2 half of the claim does not survive. `App.js:41-42` does clear `forcedOut` on either
team change, and the comment at line 40 is inaccurate about its own behaviour (it says the other
team's overrides are invalidated, and the code clears both sides). But this is invisible to
sighted users on exactly the same terms: the checkboxes live inside `tab === 1`
(`App.js:105-108`), which is conditionally rendered, so when the user is on Why or Model the
controls are not in the DOM for anyone and no one sees them reset. That makes it a general UX
defect, not an accessibility defect, and WCAG's definition of change of context (user agent,
viewport, focus, or content that changes the meaning of the page) does not cover clearing a set
of checkboxes. Keep the finding, drop the 3.2.2 citation.

The proposed fix is sound and cheap, and the recommendation against reusing the error `Alert` is
correct for the reason given.

### Claim 2: split bar hides its evidence, away side unlabelled (ProbabilitySplitBar.js:45-57)

**Verdict: Partly. Corrected severity: nice-to-fix.**

The mechanism is right. `role="img"` has Children Presentational: True in WAI-ARIA, so with the
`aria-label` at line 46 the `text` nodes at lines 52-54 and 55-57 are pruned from the
accessibility tree. This is read from the spec and from the markup, not observed in a screen
reader, and is flagged as such.

The consequence is much smaller than claimed. The baseline quantity is not hidden from
assistive technology at all, it is published as text elsewhere. `Back-End/api/app.py:229` sets
`fold_base = hold.get("always_home", 0.55)` and line 254 emits it as
`meta.baseline_always_home`, which is the same `always_home` value echoed inside
`meta.holdout` at lines 252-254. `Front-End/src/components/ModelHonestyPanel.js:33` renders it
as the text "always-home: 55.3%" under Accuracy, and line 42 repeats it in prose. So a screen
reader user can reach the exact number; what they lose is the on-axis visual comparison, which
is a weaker loss than "the honesty argument is sighted-only".

The SC 1.1.1 part is close to satisfied already: the `aria-label` names both teams and both
percentages, and lines 33-41 duplicate all of it in real HTML immediately above the chart. The
SC 1.4.1 part for the away segment is the weakest piece. Colour is not the only channel
distinguishing the segments: `ProbabilitySplitBar.js:32-36` places home at the left and
`:37-41` places away at the right with `textAlign: 'right'`, and the bar beneath runs home from
the left (`line 48`, width `pHome`) against away filling the track (`line 47`), so position maps
to the labels directly above. Calling the away team "identified by fill colour alone" is not
accurate. The charge that `teamColors.js:55-56` overclaims is fair but narrow: the comment says
every chart carries a label, and the chart does, just not one per segment.

The fix is still worth doing, mostly for the symmetry and to make the baseline legible as text
next to the chart. Treat it as polish, not as an urgent repair.

### Claim 3: textOn() fails contrast for three teams (teamColors.js:43-46)

**Verdict: Partly. Corrected severity: should-fix.**

Every number in the claim reproduced exactly. A script was run over all 30 entries in
`Front-End/src/data/team_info.json` replicating `hexToRgb`, `luminance`, `isNearInk`, `pick` and
`textOn` from `Front-End/src/lib/teamColors.js:17-73`, then computing the real WCAG ratio
against the chosen foreground. Results: `#111827` relative luminance 0.00919 as stated; PHX
`#E56020` luminance 0.2513, white chosen, ratio 3.49, and `#111827` would score 5.09, so PHX is
a pure threshold bug; ATL and POR `#E03A3E` luminance 0.1922, ratio 4.34 with white and 4.09
with ink, so the dead band is real and neither candidate reaches 4.5; MEM `#5D76A9` 4.54 and
OKC `#007AC1` 4.61 pass by the stated hair. The remaining 25 teams pass, and every near-ink
primary falls through `isNearInk` to `NEUTRAL_HOME` `#2563EB` at 5.17, so the fallback path is
safe. The 12px bold text at `ProbabilitySplitBar.js:55` is correctly identified as small text
with no large-text exemption.

Two things pull this below urgent. First, blast radius: `textOn` has exactly one caller
(`ProbabilitySplitBar.js:55`, confirmed by grep across `Front-End/src`), it is applied only to
`colors.home`, and it therefore fails only when the user picks Atlanta, Portland or Phoenix as
the home team, three of thirty. Second, what fails is a three-letter code that is redundant:
`ProbabilitySplitBar.js:34` already shows the full team name and line 35 the percentage, both in
high-contrast body text directly above the bar, so no information is lost when the code is hard
to read. There is also a defensible reading under which this text is incidental content inside a
picture, which WCAG 1.4.3 exempts, though that reading should not be leaned on. The docstring at
line 43 does overclaim, but to callers inside the repo, not to users, so it is a code-comment
defect rather than a product claim the code does not support.

The proposed fix is the right one and the suggested test over all 30 teams asserting a ratio of
at least 4.5 is the cheapest way to keep this from regressing. Note for whoever implements it:
with the current palette that test cannot pass for ATL and POR by foreground choice alone, so
the test and the lead-in rect or stroke change have to land together.
