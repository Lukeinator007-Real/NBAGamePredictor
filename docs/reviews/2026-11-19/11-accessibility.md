# Accessibility Review, round 2: WCAG 2.2 AA (reviewer 11-accessibility)

Commit e7412c2, branch main. Audited 2026-11-19 by reading every file in
`Front-End/src`, re-reading the MUI v7 implementation in `Front-End/node_modules`
rather than trusting memory, recomputing WCAG relative luminance and contrast
ratios over the real values in `Front-End/src/data/team_info.json` through the
app's own `matchupColors` and `onFillLabel`, and running the front-end suite
(18 suites, 224 tests, all passing). I did not run the app, a browser, axe-core,
Lighthouse, NVDA or VoiceOver. Every finding says where it is arithmetic or
implementation reading rather than observed rendering.

## Grade: 7/10 (round 1: 5.5)

The grade moved because the code moved, not because work happened. All three of
my round 1 urgent items and all nine of my should-fix items are closed in the
files, and I checked each one by opening the file rather than reading a commit
message. Specifically: there is a page title, there are three polite live
regions that carry the headline, the override-cleared notice and the clipboard
result, the tabs control a real `role="tabpanel"`, the only mouse-only content in
the app is gone and replaced by a keyboard-operable glossary over nine terms,
the player tables have row headers and names, the heading outline is a single
`h1` down to `h4` with no number and no "vs" rendered as a heading, there are
landmarks, reduced motion is honoured, and `lib/teamColors.js` now has a real
`contrastRatio` with a test that re-derives every colour claim over all 870
ordered matchups in both themes. I could not find a Level A failure anywhere in
the front end today. That is the difference between 5.5 and 7.

It is not 8 or higher for four reasons I found today, all AA, three of them new.
Eight of the nine `Button` elements in the app have no focus indicator at all:
`ButtonBase` sets `outline: 0` (Front-End/node_modules/@mui/material/ButtonBase/ButtonBase.js:54),
MUI supplies a focus-visible style only for `variant="contained"`
(Front-End/node_modules/@mui/material/Button/Button.js:129), and the ring the
project wrote covers `.MuiCheckbox-root`, `.MuiChip-root` and `.MuiTab-root` only
(Front-End/src/App.css:50-55). In dark mode twelve of the thirty team identity
plates sit between 1.56:1 and 2.91:1 against the card they are drawn on, with no
border, and the theme test only ever checks the plate's text against the plate.
The off-scale caret in the factor chart is drawn in the raw brand fill, which
measures 1.56:1 at worst. And the two "Show as table" buttons carry
`aria-expanded` while their own label flips, so they announce a state that
contradicts their name. On top of that, nothing in this project has ever been
verified in a browser or with a screen reader: there is no axe gate, no
Lighthouse run, and no recorded screen reader pass. A project whose own argument
is that it writes down what it measured has measured its colours and nothing
else about its accessibility.

### What would raise this by 1 point, to 8

1. `Front-End/src/App.css:50-55` also matches `.MuiButtonBase-root.Mui-focusVisible`,
   or the theme gains a `MuiButtonBase.styleOverrides.root` focus-visible outline
   in `Front-End/src/theme.js:151-158`, so all nine buttons get a ring.
2. `Front-End/src/components/ProbabilitySplitBar.js:40-49` gives the `TeamCode`
   plate a 1px border in `chart.outline`, and `Front-End/src/__tests__/theme.test.js`
   gains an assertion that the plate's own background, or its border, clears 3:1
   against `background.paper` in both modes.
3. `Front-End/src/components/KeyFactorsPanel.js:239` no longer uses `fill={fill}`
   for the caret. Any token that clears 3:1 on the surface will do, and
   `ink.outline` is already proved to.
4. The interactive marked-out chips at
   `Front-End/src/components/PlayerImpactPanel.js:90-99` carry a boundary that
   clears 3:1 against the card, for example `variant="outlined"` with a
   `chart.outline` border rather than MUI's default 1.19:1 filled background.
5. `Front-End/src/components/KeyFactorsPanel.js:112` and
   `Front-End/src/components/ReliabilityCurve.js:92` drop `aria-expanded` in
   favour of `aria-pressed` on a button whose label stays fixed, or drop the state
   attribute entirely.
6. `jest-axe` is a dev dependency and `Front-End/src/App.test.js` asserts no
   violations in at least three states: empty, loaded with Why open, loaded with
   Players open.

### What would raise this by 3 points, to 10

All six above, plus:

7. A recorded screen reader pass, in the project's own measured style, under NVDA
   with Firefox and VoiceOver with Safari, covering the full flow: pick two teams,
   read the verdict, visit all three tabs, tick a player out, hit the four-player
   cap, open a glossary popover, copy the summary. Write down what was announced
   at each step and what was not, the way the holdout metrics are written down.
8. A browser-verified pass on the three criteria that cannot be audited from
   source: SC 1.4.10 Reflow at 320 CSS pixels, SC 1.4.12 Text Spacing, and
   SC 1.4.4 Resize Text at 200 percent. The SVG clipping in the Regressions
   section below is the reason this matters now and did not before.
9. The contrast proof in `Front-End/src/__tests__/theme.test.js` is extended from
   text-on-surface to every control boundary and every chart mark, and the
   tautological assertion at lines 108-110 is replaced by one that can fail.
10. `plugin:jsx-a11y/recommended` is added to `Front-End/package.json`
    `eslintConfig`, and the two places it currently objects to are resolved rather
    than suppressed.
11. A high-contrast mode that drops team fills for a validated neutral pair, which
    is the one thing a `ThemeProvider` now makes cheap and which round 1 asked for.

## Round 1 findings, re-checked

Where a skeptic narrowed my round 1 claim in the "Independent verification"
section, I re-checked the narrowed version.

| # | Round 1 finding (section) | Verdict | Evidence |
|---|---|---|---|
| 1 | Prediction changes without announcement (urgent, narrowed to should-fix) | **Fixed** | `Front-End/src/App.js:215-216`: two `role="status" aria-live="polite"` regions, rendered unconditionally and starting empty, exactly as the fix asked. `App.js:171-192` builds the spoken sentence from both whole percentages, the verdict word and the extrapolation caveat; `App.js:143-148` sets the second region when a team change clears that side's overrides. `App.test.js:137,148,158,258` assert both regions exist and what they say. |
| 2 | Split bar hides its own evidence, away side unlabelled (urgent, narrowed to nice-to-fix) | **Fixed** | `ProbabilitySplitBar.js:93-99`: the `aria-label` now names the quantity, home and away by full name, both percentages and the baseline, and spells "percent". `ProbabilitySplitBar.js:262-267` publishes the baseline as visible HTML text, so it is no longer only inside the pruned SVG subtree. `ProbabilitySplitBar.js:134` and `:154` give both sides a `TeamCode` chip in HTML, so the away side is labelled symmetrically. |
| 3 | `textOn()` promises contrast and misses it for three teams (urgent, narrowed to should-fix) | **Fixed** | `teamColors.js:67-73` is the `contrastRatio` helper I asked for; `:84-86` `textOn` now picks the better of `#111827` and `#FFFFFF` by measured ratio, which fixes Phoenix; `:147-171` `onFillLabel` solves the Atlanta and Portland dead band by changing the surface rather than stroking the glyphs, and says so honestly at `:121-146`. `__tests__/theme.test.js:127-138` asserts 4.5:1 for every ordered pair in both modes, so the skeptic's warning that the test and the plate change had to land together was honoured. |
| 4 | Tabs have no panel to control (should fix) | **Fixed** | `App.js:303` each `Tab` has `id={'tab-'+i}` and `aria-controls={'panel-'+i}`; `App.js:306-307` the panel is `role="tabpanel"` with a matching `id`, `aria-labelledby` and `tabIndex={0}`. `App.test.js:77-82` asserts the wiring and that it follows the active tab. |
| 5 | Log-odds explanation is mouse-only (should fix) | **Fixed** | `grep -rn "Tooltip\|title="` over `Front-End/src` returns nothing outside tests. `Explain.js:30-51` is a real `<button type="button">` with `aria-expanded`, `aria-haspopup="dialog"` and its own `&:focus-visible` ring at `:49`; MUI's Modal focus trap behind `Popover` autofocuses, traps and restores (Front-End/node_modules/@mui/utils/FocusTrap/FocusTrap.js:122-143). `glossary.js` covers nine terms, and `KeyFactorsPanel.js:76-88` also states the sign convention as static prose, which is what I actually recommended. |
| 6 | Player tables have no row headers and no accessible names (should fix) | **Fixed** | `PlayerImpactPanel.js:133` the name cell is `component="th" scope="row"`; `:112` the `Table` carries `aria-label={teamName + ' rotation and rating contributions'}`; `:165` the checkbox label is now `mark <name>, <team>, out`, which is the team qualifier I asked for. |
| 7 | Page title is CRA boilerplate (should fix) | **Fixed** | `Front-End/public/index.html:15` `<title>NBA Game Predictor</title>`; `:10-13` a real meta description; `Front-End/public/manifest.json:23-25` `short_name` "Game Predictor", `name` "NBA Game Predictor", plus a description. |
| 8 | Non-text contrast fails for the chart axis and three teams' bars (should fix) | **Partly** | Axis fixed: `theme.js:91,93` `outline` and `axis` are tokens measured at 16.9:1 and 4.8:1 on paper, and `__tests__/theme.test.js:74,82-84` proves both clear 3:1 in both modes. Fills not fixed: `teamColors.js:58-61` `isNearInk` is still a luminance threshold (0.85 and 0.03), not the contrast-against-surface test I recommended, so three resolved fills are under 3:1 on the white card (`#FEC524` 1.59:1 Denver, `#C4CED4` 1.60:1 San Antonio, `#FDBB30` 1.70:1 Indiana) and twelve are under 3:1 on the dark card. The project chose the stroke mitigation instead, which I recommended as the better option, and applies it at `ProbabilitySplitBar.js:203-204` and `KeyFactorsPanel.js:226`. It missed one mark, see Regressions. |
| 9 | Adjacent split-bar fills can be equiluminant (should fix) | **Fixed** | `teamColors.js:214,227-230`: the collision test is now `contrastRatio(home, away) <= 1.1` with a fall-through to validated neutrals, replacing the uppercased string equality. `ProbabilitySplitBar.js:197-200` draws the haloed separator at the split, and the halo pair is proved sufficient against every fill at `__tests__/theme.test.js:116-123`. Both segments are now labelled in HTML. |
| 10 | Toss-up warning is the least readable text on the page (should fix) | **Fixed** | `ProbabilitySplitBar.js:270` uses `ink.caution`, which is `#92400E` at 7.1:1 on paper (`theme.js:99`) and `#FBBF24` at 10.2:1 in dark (`theme.js:109`), and `__tests__/theme.test.js:73,79-81` asserts it as a text token at 4.5:1 in both modes. `warning.main` is referenced nowhere in `Front-End/src`. The sentence is still not announced by a live region, but `readVerdict` supplies "Too close to call" (`predictionFields.js:100-104`) which does reach the live region through `App.js:189`. |
| 11 | No heading structure, and values rendered as headings (should fix) | **Fixed** | One `h1` at `App.js:202`; `h2` per panel at `KeyFactorsPanel.js:75`, `PlayerImpactPanel.js:200`, `ModelHonestyPanel.js:72`; `h3` subsections; `h4` only under an `h3` at `TrackRecordPanel.js:136,180`. The percentages are `component="p"` (`ProbabilitySplitBar.js:122,142`), the holdout stats are `component="p"` (`ModelHonestyPanel.js:62`), and "vs" is `component="p"` (`App.js:225`). No heading in the app has a number or a percentage as its text. |
| 12 | Scrollable table region cannot be scrolled from the keyboard (should fix) | **Fixed** | `PlayerImpactPanel.js:110-111`: the `overflowX: 'auto'` container now has `tabIndex={0}`, `role="group"` and `aria-label={teamName + ' rotation table, scrollable'}`. I asked for `role="region"`; `group` is an acceptable substitute and the name is there, which was the point. |
| 13 | Progress bar is an unnamed progressbar (nice to fix) | **Fixed** | `App.js:243` `<LinearProgress aria-label="Updating prediction" />`, and it now only mounts after the 400 ms delay in `usePrediction.js:18,148-155`, so it no longer flashes. |
| 14 | Missing metrics rendered as a bare dash (nice to fix) | **Fixed** | `ModelHonestyPanel.js:88-98` every absent metric renders the string `not reported`; `TrackRecordPanel.js:115-131` omits an absent stat entirely rather than printing a glyph. |
| 15 | Disabled option does not say why (nice to fix) | **Fixed** | `TeamPicker.js:68` the excluded team renders as `<full name> (picked on the other side)`. |
| 16 | No landmark structure (nice to fix) | **Fixed** | `App.js:198` `Container component="main"`, `App.js:199` `Box component="header"`. |
| 17 | SVG label text does not respond to text-only zoom (nice to fix) | **Partly, and it caused a new defect** | Two of the three SVGs converted to relative units (`ProbabilitySplitBar.js:187` `fontSize="0.7em"`, `KeyFactorsPanel.js:159` `0.65em`, `:235` `0.85em`), but the second half of the fix, letting the container height derive from content, was not done: `ProbabilitySplitBar.js:174` is still `height="44"`, `KeyFactorsPanel.js:152` `height="22"`, `:211` `height="16"`, and none of the three has a `viewBox`. The 9px floor I complained about is gone. See Regressions for the clipping this combination produces. `ReliabilityCurve.js:140,149,167,173,179` went the other way and uses absolute user units inside a `viewBox`. |
| 18 | Nothing respects prefers-reduced-motion (nice to fix) | **Fixed** | `App.css:57-68` global reduce block covering animation, iteration count, transition and scroll behaviour; `App.js:41-48` a guarded `matchMedia` helper, used at `:284` to zero the `Fade` timeout and at `:288` to drop the opacity transition. More than I asked for. |
| 19 | Checkbox focus indicator is a faint pulsating ripple (nice to fix) | **Fixed for checkboxes, not extended** | `App.css:50-55` puts a real 2px ring back on `.MuiCheckbox-root`, `.MuiChip-root` and `.MuiTab-root`, in a colour switched per theme at `App.css:11,17`. The eight `Button` elements added since round 1 are not in the selector list. See Regressions. |
| 20 | Home team code can be drawn over the wrong background (nice to fix) | **Fixed** | The code is no longer inside the bar at all. `ProbabilitySplitBar.js:36-51` draws it as an HTML chip above the bar on a plate whose colour is chosen by measurement, and `:27-35` records exactly this reason. |
| 21 | Turn `teamColors.js` into a contrast-aware colour resolver with tests (improvement) | **Fixed, except one function** | `contrastRatio` at `:67-73`, `textOn` rewritten at `:84-86`, `onFillLabel` added at `:147-171`, collision test by ratio at `:227-230`, and `__tests__/theme.test.js` is the all-pairs test in both modes. `isNearInk` was not rewritten as `isUnusableOn(fill, background)`; see item 8. |
| 22 | Give every chart a visible, tabular text equivalent (improvement) | **Fixed** | `KeyFactorsPanel.js:111-146` a "Show as table" switch rendering the same groups as a real `table` with `scope="row"` on the factor name; `ReliabilityCurve.js:91-128` the same for the calibration curve; `ProbabilitySplitBar.js:262-267` the baseline as visible text. The `aria-label` is now a summary rather than the only route, which is exactly what I asked for. |
| 23 | Put a `ThemeProvider` in place (improvement) | **Fixed** | `Front-End/src/theme.js` is the whole file I asked for, with surfaces, text, divider, primary and a documented SVG ink set; `App.js:195-196` wraps the app in `ThemeProvider` plus `CssBaseline`; the page background moved from a CSS literal into the palette (`theme.js:153-157`). |
| 24 | Make the split bar's accessible name say what the numbers are (improvement) | **Fixed** | `ProbabilitySplitBar.js:93-99`, including "Win probability bar", "Home"/"Away", "percent" spelled out, and the baseline. |
| 25 | An automated accessibility gate in CI (new thing) | **Partly** | No runtime gate: `jest-axe` is absent from `Front-End/package.json`, absent from `node_modules`, and `grep -rn "jest-axe\|axe("` over `Front-End/src` returns nothing. A static subset is genuinely enforced: `eslint-config-react-app` turns on 17 `jsx-a11y` rules at warn level (Front-End/node_modules/eslint-config-react-app/index.js:260-281) and `.github/workflows/ci.yml:166-168` builds with `CI` true, which makes warnings fail. `plugin:jsx-a11y/recommended`, which I asked for, is not in `Front-End/package.json` `eslintConfig`, so `no-noninteractive-tabindex`, `interactive-supports-focus`, `control-has-associated-label` and `label-has-associated-control` are not running. Hand-written ARIA assertions do exist (`App.test.js:77-82,137-158,258`) and the colour proof in `__tests__/theme.test.js` is the best accessibility test in the repo. |
| 26 | A manual screen reader pass recorded in the docs (new thing) | **Open** | `grep -rni "NVDA\|VoiceOver\|screen reader\|axe-core\|lighthouse"` over `docs/*.md` and `README.md` returns one hit, the reviewer roster line at `docs/reviews/README.md:36`. No record exists of anyone driving this app with assistive technology. |
| 27 | A text-first view of the prediction (new thing) | **Partly** | `CopySummaryButton.js` plus `lib/shareText.js` produce a complete prose summary carrying the dates and the caveats, with a working manual fallback and its own live region (`CopySummaryButton.js:70`), and the two chart table views cover the charts. There is still no single chart-free reading view and no stored preference, so the "Read as text" toggle I proposed does not exist. |
| 28 | Dark mode and a high-contrast mode (new thing) | **Partly** | Dark mode shipped and is driven by `prefers-color-scheme` only (`theme.js:52-71`, `App.js:102-103`, `App.css:9-20`, `index.html:8-9`), the background moved into the palette, and `teamColors` is passed the live surface (`ProbabilitySplitBar.js:73`, `TeamPicker.js:17`). No high-contrast mode. The dark half is also where three of my four new findings live. |

## Regressions

### Eight of the nine Buttons in the app have no focus indicator
- Where: `Front-End/src/App.css:50-55` (the selector list), with the controls at
  `Front-End/src/App.js:226` (Swap sides), `App.js:250` (Try again),
  `Front-End/src/components/CopySummaryButton.js:67`,
  `Front-End/src/components/ErrorBoundary.js:62`,
  `Front-End/src/components/KeyFactorsPanel.js:111`,
  `Front-End/src/components/PlayerImpactPanel.js:100`,
  `Front-End/src/components/ReliabilityCurve.js:91`,
  `Front-End/src/components/Explain.js:89`
- What and why: round 1 found one interactive control class with a weak focus
  indicator, the roster checkbox, and the project fixed it properly with a 2px
  ring in a per-theme colour. Since then eight `Button` elements have been added
  and none of them matches that selector. `ButtonBase` sets `outline: 0` on its
  root (Front-End/node_modules/@mui/material/ButtonBase/ButtonBase.js:54), so the
  browser's own ring is gone, and MUI's only focus-visible style is
  `boxShadow: shadows[6]` on `variant="contained"`
  (Front-End/node_modules/@mui/material/Button/Button.js:129); every button here
  is `outlined` or text. `grep -rn "focus"` over `Front-End/src/theme.js` shows no
  `MuiButtonBase` override either. The practical result is that the Reset
  availability button, which is one of the two ways to recover a player whose row
  has vanished from the top twelve, can hold focus with no visible change beyond a
  0.3-opacity pulsating ripple. The author knew this mattered: the one hand-rolled
  button in the app, `Explain.js:30-51`, has its own `&:focus-visible` outline at
  line 49. The MUI ones were simply never swept. SC 2.4.7 Focus Visible (AA) is
  arguably met because the ripple is a change, but SC 2.4.13 Focus Appearance
  (AAA) is clearly not, and the practical cost is real. This is implementation
  reading, not a rendered screenshot.
- Fix: add `.MuiButtonBase-root.Mui-focusVisible` to the existing rule at
  `App.css:50-52`, which covers Button, Checkbox, Chip, Tab, IconButton and
  MenuItem in one line, or move it into `theme.js:151-158` as
  `MuiButtonBase.styleOverrides.root`, which is where `theme.js:102,111` already
  keeps the matching colour token.

### Twelve of the thirty team plates are nearly invisible on the dark card
- Where: `Front-End/src/components/ProbabilitySplitBar.js:36-51` (`TeamCode`, no
  border), with `Front-End/src/lib/teamColors.js:147-171` and the test at
  `Front-End/src/__tests__/theme.test.js:126-138`
- What and why: `onFillLabel` returns `derived: false` and leaves the fill alone
  whenever the fill can carry legible text, which is correct for the text. It says
  nothing about whether the plate is visible against the surface it is drawn on,
  and the test asserts only `contrastRatio(bg, fg) >= 4.5`. I ran the app's own
  `matchupColors` and `onFillLabel` over all 870 ordered matchups against both
  papers. On the dark card `#171C24`, twelve teams get a plate under 3:1:
  Milwaukee and Utah `#00471B` at 1.56:1, the Lakers `#552583` at 1.61:1,
  Cleveland `#860038` at 1.69:1, Sacramento `#5A2D81` at 1.73:1, Golden State
  `#1D428A` at 1.79:1, Miami `#98002E` at 1.93:1, Dallas `#00538C` at 2.13:1,
  Minnesota `#236192` at 2.60:1, and Detroit, the Clippers and New Orleans
  `#C8102E` at 2.91:1. On the light card three teams do the same: Denver
  `#FEC524` at 1.59:1, San Antonio `#C4CED4` at 1.60:1, Indiana `#FDBB30` at
  1.70:1. The plate is the only thing on the page that maps a team's name to its
  colour in the bar below, so when it disappears into the card the chart's key is
  gone. The same reasoning that led to `ink.outline` on every `rect`
  (`ProbabilitySplitBar.js:203-204`, `KeyFactorsPanel.js:226`) applies here and
  was not applied. The light-mode third of this existed in round 1 and I missed
  it; the dark-mode two thirds are new with the second theme, which is the half
  nobody was auditing. SC 1.4.11 Non-text Contrast (AA). Numbers are computed, not
  observed. Severity is held below urgent because position is a redundant channel:
  `ProbabilitySplitBar.js:115-157` puts home on the left and away on the right and
  the bar runs home from the left, so the mapping survives even when the plate
  does not.
- Fix: give the `TeamCode` `Box` at `ProbabilitySplitBar.js:40-49` a
  `border: '1px solid'` in `chart.outline`, which is proved to clear 3:1 against
  paper in both modes (`theme.test.js:74,82-84`). Do the same for the picker disc
  at `TeamPicker.js:37-45`, whose current `borderColor: 'divider'` measures 1.68:1
  on the dark card. Then extend `theme.test.js:127-138` with a third assertion:
  the plate's background or its border clears 3:1 against the surface.

### The off-scale caret is drawn in an unvalidated brand colour
- Where: `Front-End/src/components/KeyFactorsPanel.js:232-243`, with the fill
  chosen at `:191`
- What and why: when a factor's contribution passes the fixed plus or minus 1
  log-odds domain, a bold `>` or `<` glyph is drawn at the end of the scale with
  `fill={fill}`, where `fill` is the raw team colour. Every other mark in that
  SVG was given a 1px `ink.outline` precisely because brand fills can sit close to
  the surface; this one got nothing. Measured through the app's own resolver, the
  worst cases are 1.59:1 (Denver), 1.60:1 (San Antonio) and 1.70:1 (Indiana) on
  the white card, and 1.56:1 (Milwaukee, Utah) on the dark one. The code's own
  comment at `:19-24` records that probed matchups ranged up to 1.291 log-odds, so
  the capped path is reachable, not theoretical. Read as text it is SC 1.4.3
  Contrast (Minimum) at 4.5:1 required; read as a graphical object needed to
  understand the chart it is SC 1.4.11 at 3:1 required. It fails either way. It
  does not rise above should-fix because the same fact is in the printed value at
  `:205-209` and in the `aria-label` at `:192-194`, so no information is lost.
- Fix: one word. Use `fill={ink.outline}` at `:239`, or keep the brand fill and add
  `stroke={ink.outline} strokeWidth="0.5" paintOrder="stroke"`.

### The SVG font sizes became relative while the SVG heights stayed absolute
- Where: `Front-End/src/components/ProbabilitySplitBar.js:174,187`;
  `Front-End/src/components/KeyFactorsPanel.js:152,159,211,233-235`
- What and why: round 1 asked for two changes together, `em` font sizes and a
  content-derived container height. Only the first landed. None of these three
  SVG elements has a `viewBox`, so user units are CSS pixels and anything outside
  the declared height is clipped by the outermost `svg`'s default overflow. At the
  inherited 16px body size, `ProbabilitySplitBar.js:187` draws its caption at
  `fontSize="0.7em"`, which is 11.2px, on a baseline at `y="43"` inside a
  `height="44"` box, so the descender of the "p" in "home-court" is already
  outside the box. `KeyFactorsPanel.js:159` draws its tick labels at `0.65em` on a
  baseline at `y="7"`, where the cap height alone is about 7.5px, so the tops of
  the digits are already at the edge. Both get strictly worse as the inherited
  font size rises, which is the exact scenario the `em` change was made to serve:
  at a 20px base the tick digits lose roughly 2px off the top and the caption
  loses roughly 3px off the bottom. Before the change the text was too small; now
  it grows into a box that does not. I did not render this, so the clipping is
  arithmetic from the declared heights, baselines and inherited font size, not an
  observation.
- Fix: add a `viewBox` so the drawing scales, or simpler, raise the heights to
  leave a descender and ascender margin (`height="52"` with the caption baseline
  at `y="46"`; `height="26"` with the ticks at `y="9"`) and express those heights
  in `em` too so they track the text they contain.

### The GS/36 column header's accessible name is replaced by a button label
- Where: `Front-End/src/components/PlayerImpactPanel.js:117-119`, with
  `Front-End/src/components/Explain.js:36`
- What and why: the header cell's content is a single `Explain` button that
  carries `aria-label={'What ' + entry.title + ' means'}`. A `th` takes its name
  from its contents, and the accessible name computation substitutes a
  descendant's `aria-label` for that descendant's text, so the column header's
  name becomes "What Game Score per 36 minutes (GS/36) means" rather than
  "GS/36". In table navigation mode every value in that column is then announced
  with that sentence in front of it, twelve times per team. Round 1 recorded this
  column header as one of MUI's automatic wins; adding the glossary button to it
  undid that. Visible-label-in-name is still satisfied, because the title string
  contains "GS/36", so SC 2.5.3 is fine; the defect is SC 1.3.1 in effect, the
  header no longer carries the header's own text. This is derived from the
  accessible name computation and the markup, not from a screen reader run.
- Fix: drop the `aria-label` from `Explain.js:36` when `children` are supplied, so
  the button is named by its own visible text, and leave the "what this means"
  framing in the popover title where it already is. Or wrap the header text
  outside the button, `GS/36 <Explain term="gamescore" />`, with the button
  carrying only the question mark.

### `aria-expanded` on two buttons whose own label flips
- Where: `Front-End/src/components/KeyFactorsPanel.js:111-114` and
  `Front-End/src/components/ReliabilityCurve.js:91-94`
- What and why: both buttons carry `aria-expanded={asTable}` and also change their
  own label from "Show as table" to "Show as chart". When the table is showing,
  the control announces as "Show as chart, button, expanded", which asserts that
  the thing named "Show as chart" is open when in fact it is the thing that is
  closed. Neither button has `aria-controls`, and neither is a disclosure: the
  content is replaced, not revealed, so `aria-expanded` is the wrong property for
  the interaction. SC 4.1.2 Name, Role, Value (A), on the value half. This is new
  since round 1; neither button existed then.
- Fix: pick one of two coherent patterns. Either a fixed label plus
  `aria-pressed`, for example `<Button aria-pressed={asTable}>Show as table</Button>`,
  which announces "Show as table, toggle button, pressed"; or keep the flipping
  label and drop the state attribute entirely, because a label that says what the
  next press does needs no state.

### The marked-out chips are the only recovery path and have no visible boundary
- Where: `Front-End/src/components/PlayerImpactPanel.js:90-99`, with
  `Front-End/src/App.css:50-55`
- What and why: `PlayerImpactPanel.js:21-28` documents why these chips exist: a
  player marked out drops out of the top twelve on 24 of 30 teams, so his row and
  his checkbox vanish and the chip is the only way back. The chip is a MUI filled
  `Chip` with no `variant`, so its background is `palette.action.selected`,
  `rgba(0,0,0,0.08)` in light and `rgba(255,255,255,0.16)` in dark
  (Front-End/node_modules/@mui/material/styles/createPalette.js:49,80), composited
  at 1.19:1 and 1.64:1 against the card respectively. The control therefore looks
  like plain text at rest; the only thing that gives it away is the delete cross.
  The alternative affordance beside it, the "Reset" `Button` at `:100`, is a text
  button with no border and, per the first regression above, no focus ring either.
  So the single documented recovery path from an unreachable override is carried
  by two controls that are both hard to identify as controls. SC 1.4.11 Non-text
  Contrast (AA), for information required to identify a user interface component.
  The focus-visible ring at `App.css:50-55` does cover these chips, so the defect
  is the resting state only. Keyboard operation is fine: MUI handles Backspace and
  Delete on the chip root for `onDelete`, and `onClick` at `:95` performs the same
  toggle, so Enter and Space also work.
- Fix: `variant="outlined"` on the chip at `:91-98` plus a border colour that
  clears 3:1, and `variant="outlined"` on the Reset button at `:100`.

## What I looked at

Read in full: `Front-End/public/index.html`, `Front-End/public/manifest.json`,
`Front-End/src/index.js`, `index.css`, `App.css`, `App.js`, `theme.js`,
`App.test.js`, and every component: `TeamPicker.js`, `ProbabilitySplitBar.js`,
`KeyFactorsPanel.js`, `PlayerImpactPanel.js`, `ModelHonestyPanel.js`,
`ReliabilityCurve.js`, `TrackRecordPanel.js`, `BucketCheck.js`,
`CopySummaryButton.js`, `WhatThisIs.js`, `Explain.js`, `ErrorBoundary.js`. Read
`lib/teamColors.js`, `lib/glossary.js`, `lib/predictionFields.js` (the verdict and
percentage readers), `hooks/usePrediction.js`, and `src/__tests__/theme.test.js`
in full.

Re-verified MUI v7 behaviour in `Front-End/node_modules/@mui/material/` rather
than from memory: `ButtonBase/ButtonBase.js:54` (outline removed),
`Button/Button.js:129,259` (focus-visible only for contained),
`Chip/Chip.js:94,104,120,205-260` (heights, outline removed, focus-visible
background), `AlertTitle/AlertTitle.js:53` (renders a `div`, not a heading),
`TabScrollButton/TabScrollButton.js:103-108` (`role: null`, `tabIndex: null`, so
the scroll arrows are pointer-only and the tablist's own arrow keys are the
keyboard route, which is why I did not file them),
`Tabs/Tabs.js:271-272,788-789` (`aria-label` is passed through but none is
supplied), `styles/createPalette.js:46-50,78-81` (action colours), and
`@mui/utils/FocusTrap/FocusTrap.js:122-143` (what the Popover focuses on open).
Read `eslint-config-react-app/index.js:259-281` to establish exactly which
`jsx-a11y` rules CI enforces, and `.github/workflows/ci.yml:124-168` to confirm
`CI` is true for the build.

Recomputed, with a script replicating `hexToRgb`, `luminance`, `isNearInk`,
`matchupColors`, `scaleHex`, `lightenHex` and `onFillLabel` exactly as the app
defines them, over all 30 entries in `Front-End/src/data/team_info.json` and all
870 ordered matchups, against both `#FFFFFF` and `#171C24`: the 24 distinct
resolved fills, which of them miss 3:1 against each paper, and which plates
`onFillLabel` returns undarkened. Every contrast figure in this report comes from
that script or from the same formula applied by hand to a composited alpha
colour.

Ran the front-end suite only, with
`cd Front-End && CI=true npx react-scripts test --watchAll=false`: 18 suites, 224
tests, 0 failures, 48 seconds. I did not run the backend suite, because nothing in
my lens depends on it beyond the payload field names, which
`lib/predictionFields.js` reads defensively.

Deliberately not covered: the model, the pipeline, the Python tests, security,
performance, and front-end code quality outside the accessibility lens. Not
verified, because it needs a browser: SC 1.4.10 Reflow at 320 CSS pixels,
SC 1.4.12 Text Spacing, SC 1.4.4 Resize Text at 200 percent, and anything that
depends on how a real screen reader resolves the structures above.

## Strengths

### The colour system is now proved rather than asserted, in both themes
- Where: `Front-End/src/lib/teamColors.js:67-73,84-86,147-171`,
  `Front-End/src/theme.js:85-118`, `Front-End/src/__tests__/theme.test.js`
- What and why: this is the single best piece of accessibility work in the repo
  and it is better than I asked for. `contrastRatio` exists, `textOn` picks by
  measurement, and the Atlanta and Portland dead band, which I said no choice of
  text colour could fix, is solved by changing the surface rather than haloing the
  glyphs, with the reasoning written down at `:121-146` including why a text
  stroke was refused as a halo around letters rather than a contrast ratio. The
  test re-derives the claim over all 870 ordered pairs in both modes, and
  `theme.js:85-113` carries the measured ratio in a comment beside every token
  with the test as the source. The honest negative result is in there too:
  `teamColors.js:196-200` explains why pairs between 1.1:1 and 1.5:1 keep their
  brand colours instead of being recoloured.
- Fix: none. Protect it by extending it to control boundaries and chart marks,
  which is where my new findings are, and by replacing the assertion at
  `theme.test.js:108-110`, which is an `||` over a mode-constant term and
  therefore cannot fail.

### Every chart has a visible table, not just an aria-label
- Where: `Front-End/src/components/KeyFactorsPanel.js:111-146`,
  `Front-End/src/components/ReliabilityCurve.js:91-128`,
  `Front-End/src/components/ProbabilitySplitBar.js:262-267`
- What and why: the pattern I recommended as an improvement is now the default. The
  factor table has `scope="row"` on the factor name and an `aria-label` on the
  table; the calibration table carries the gap in points and marks thin bins; the
  split bar's baseline is HTML text. The `aria-label` summaries survive as
  summaries. This serves low-vision and cognitive-load readers, not only screen
  reader users, and it removes the drift risk that made the round 1 baseline label
  unreachable in the first place.
- Fix: none.

### The live regions were built the way I asked, including the hard part
- Where: `Front-End/src/App.js:211-216,171-192,143-148`,
  `Front-End/src/components/CopySummaryButton.js:70`
- What and why: rendered unconditionally so they exist before they speak, `polite`
  rather than `alert` with the reason recorded at `:211-214`, and a second,
  separate region for the override-cleared notice, which is the detail most
  implementations drop. The clipboard refusal path has its own region plus a
  focused, pre-selected textarea with `aria-describedby` pointing at the keystroke
  instruction (`CopySummaryButton.js:88-93`). Three tests assert the content, not
  just the presence (`App.test.js:137,148,158`).
- Fix: none. One refinement is in Nice to fix.

### The glossary replaced a mouse-only tooltip with a genuinely keyboard-operable control
- Where: `Front-End/src/components/Explain.js:19-51,74-91`,
  `Front-End/src/lib/glossary.js`
- What and why: round 1's SC 2.1.1 failure was one tooltip on a non-focusable
  span. The answer was not a `tabIndex` on the span, which is what I warned
  against, but a real `<button type="button">` with a dotted underline and a
  question-mark affordance, its own focus-visible ring, MUI's focus trap and
  restore behind it, and nine definitions written under rules recorded at
  `glossary.js:10-16`, including a rule that no entry quotes a measured number
  that could go stale. An unrecognised term renders its own text and no control
  (`Explain.js:22`), so a typo cannot leave a dead button. I also checked
  SC 2.5.3 Label in Name across all nine call sites and every one passes, because
  each glossary `title` contains the visible label.
- Fix: none. Two small refinements appear above and below.

### The heading outline is correct and was fixed the right way
- Where: `Front-End/src/App.js:202,225`,
  `Front-End/src/components/ProbabilitySplitBar.js:119,122,139,142`,
  `Front-End/src/components/ModelHonestyPanel.js:62,72`,
  `Front-End/src/components/TrackRecordPanel.js:79,136,180`
- What and why: `variant` for size, `component` for semantics, applied at every
  call site rather than by overriding MUI's `variantMapping`, which is the more
  verbose option but the one that reads correctly where someone will later change
  it. One `h1`, no skipped level, and not a single number or percentage left as a
  heading. Heading navigation now produces a document outline instead of a list of
  figures.
- Fix: one gap, in Nice to fix.

### Reduced motion is respected in both layers
- Where: `Front-End/src/App.css:57-68`, `Front-End/src/App.js:41-48,113,284,288`
- What and why: MUI ships no `prefers-reduced-motion` handling of its own, which I
  verified again by grep over the package. The global CSS block zeroes animation,
  iteration count, transition and scroll behaviour, and the JS half zeroes the
  `Fade` timeout and drops the opacity transition, with the `matchMedia` call
  wrapped in a try and guarded for a missing `window`. This was a nice-to-fix that
  was not an AA failure, and it was done properly anyway.
- Fix: none, though `prefersReducedMotion()` reads the query once per render rather
  than subscribing, so a reader who changes the setting mid-session keeps the old
  behaviour until something else re-renders. `useMediaQuery` is already imported at
  `App.js:4`.

### The error and empty paths are all named and announced
- Where: `Front-End/src/components/ErrorBoundary.js:51-66`,
  `Front-End/src/App.js:245-257`,
  `Front-End/src/components/KeyFactorsPanel.js:51-62`,
  `Front-End/src/components/PlayerImpactPanel.js:46-56`,
  `Front-End/src/components/WhatThisIs.js:27-31`
- What and why: every failure state is an `Alert` with `role="alert"` and a retry
  control, every empty state explains itself in prose instead of rendering
  nothing, and the one block that is on screen from first paint and never changes
  was deliberately switched from MUI's default `role="alert"` to `role="note"`,
  with the reason written at `WhatThisIs.js:27-31`, so it does not interrupt a
  screen reader on every load. That is a correct and uncommon judgement.
- Fix: none.

## Urgent (fix now)

Nothing. I could not find a Level A failure in the front end today, and no finding
in this round puts incorrect information in front of a user or locks anyone out of
the product. The first four items below are the ones I would do first.

## Should fix

### Eight Buttons with no focus indicator
See Regressions, first item. `Front-End/src/App.css:50-55`. One line of CSS.

### Twelve team plates under 3:1 on the dark card
See Regressions, second item.
`Front-End/src/components/ProbabilitySplitBar.js:40-49` and
`Front-End/src/components/TeamPicker.js:37-45`.

### The off-scale caret in an unvalidated brand colour
See Regressions, third item. `Front-End/src/components/KeyFactorsPanel.js:239`.

### The marked-out chips have no resting boundary
See Regressions, seventh item.
`Front-End/src/components/PlayerImpactPanel.js:91-100`.

### `aria-expanded` contradicts two buttons' own labels
See Regressions, sixth item. `Front-End/src/components/KeyFactorsPanel.js:112` and
`Front-End/src/components/ReliabilityCurve.js:92`.

### The GS/36 column header is renamed by its own glossary button
See Regressions, fifth item.
`Front-End/src/components/PlayerImpactPanel.js:117-119` and
`Front-End/src/components/Explain.js:36`.

### The glossary popover does not announce itself as a dialog
- Where: `Front-End/src/components/Explain.js:35,74-91`, with
  `Front-End/node_modules/@mui/utils/FocusTrap/FocusTrap.js:122-131`
- What and why: the trigger promises `aria-haspopup="dialog"` at `:35`, and there
  is a `role="dialog"` with an `aria-label` at `:81`. But the focus trap focuses
  its own root, setting `tabIndex="-1"` on it if absent
  (`FocusTrap.js:124-131`), and that root is an ancestor of the `role="dialog"`
  element, not the element itself. Screen readers announce a dialog from the
  focused element and its ancestors, so on open the user hears the first content
  of a plain container rather than "dialog, Log-odds". The promise made by
  `aria-haspopup` is not kept. Keyboard operation itself is fine: focus moves in,
  is trapped, Escape closes, and focus returns. This is implementation reading,
  not a screen reader observation.
- Fix: move the role and the name onto the paper, which is the trap root:
  `slotProps={{ paper: { role: 'dialog', 'aria-label': entry.title, sx: { maxWidth: 360 } } }}`
  at `:79`, and drop the inner `role="dialog"` at `:81`.

### `isNearInk` is still a luminance threshold, not a contrast test
- Where: `Front-End/src/lib/teamColors.js:58-61`, consumed at `:222`
- What and why: this is the one piece of the round 1 colour improvement that was
  not done, and it is the reason three resolved fills miss 3:1 against the light
  card and twelve miss it against the dark one. The project's answer, documented
  at `:202-212`, is to keep a team looking like itself in both themes and to carry
  the silhouette in a 1px outline instead. I think that is the right call and I
  said so in round 1, so I am not filing it as a failure of the bars. I am filing
  it because the mitigation has to be applied everywhere or it is not a
  mitigation, and the two places it was not applied are the caret and the plates
  above. A function named `isNearInk` that takes no surface argument is also an
  invitation for the next caller to assume it means "visible", which is exactly
  the trap `textOn`'s old docstring set.
- Fix: keep the behaviour, change the shape. Rename it to something that does not
  promise visibility, for example `isDegenerateBrandColour`, and add a separate
  `isUnusableOn(fill, surface)` that returns `contrastRatio(fill, surface) < 3`
  for callers that need the real question answered. Then assert in
  `theme.test.js` that every filled shape in the app either passes
  `isUnusableOn` or is drawn with the outline.

## Nice to fix

### The headline prediction has no heading
- Where: `Front-End/src/App.js:293-297`
- What and why: the outline runs `h1` "Game Predictor" straight to `h2` "Why" or
  "Players" or "How good is this model?". The primary content, the matchup and the
  two percentages, sits in a `Paper` with no heading at all, because the team names
  are deliberately `component="p"` (`ProbabilitySplitBar.js:119,139`). A screen
  reader user navigating by heading jumps from the page title into the tab panel
  and never lands on the answer.
- Fix: add one `h2` above `ProbabilitySplitBar` naming the matchup, for example
  "Boston Celtics at Atlanta Hawks", visible or visually hidden. It also gives the
  live region's sentence a visible counterpart in the outline.

### The notice is in the reading order twice
- Where: `Front-End/src/App.js:216` and `App.js:233-237`
- What and why: the same `notice` string renders in a visually hidden
  `role="status"` and again as visible body text, so a screen reader user reading
  the page linearly encounters "Team changed, so the players you had marked out
  for that side are back in the rotation." twice. Not a failure, just noise, and
  the kind that makes a reader distrust the page.
- Fix: put `role="status" aria-live="polite"` on the visible `Typography` at
  `:233` and delete the hidden copy at `:216`. The visible element is conditionally
  rendered, which is the case the comment at `:211-214` correctly warns about, so
  either render it always with empty text or keep the hidden region and make the
  visible one `aria-hidden`.

### The tablist has no accessible name
- Where: `Front-End/src/App.js:300-305`
- What and why: `Tabs` passes `aria-label` through
  (Front-End/node_modules/@mui/material/Tabs/Tabs.js:271,788) and none is given, so
  the `tablist` is announced with no name. With one tablist on the page the cost is
  small, and ARIA does not require a name on `tablist`, so this is not an SC
  failure. It is still the difference between "tab list" and "prediction detail,
  tab list".
- Fix: `aria-label="Prediction detail"` on the `Tabs` at `:300`.

### The tab panel takes a tab stop it does not need
- Where: `Front-End/src/App.js:306-307`
- What and why: `tabIndex={0}` on a `role="tabpanel"` is the APG recommendation
  only when the panel holds no focusable content. All three panels hold buttons or
  checkboxes, so this adds a focus stop whose announcement is the entire panel
  before the user reaches the first real control. Round 1 asked for the
  `tabIndex`, so this is my own recommendation coming back slightly wrong rather
  than anyone's mistake. Not an SC failure either way.
- Fix: drop `tabIndex={0}`, or keep it and accept the extra stop. If it is kept,
  note that `PlayerImpactPanel.js:110` adds two more focusable containers inside
  the same panel, so the Players tab has three container stops before its first
  checkbox.

### A failed refetch leaves the previous number on screen with nothing said about it
- Where: `Front-End/src/hooks/usePrediction.js:61-66,108-125`, with
  `Front-End/src/App.js:171-192,287`
- What and why: when a refetch for the same matchup fails, `dropStale` keeps the
  old payload by design (the reasoning at `:36-43` is sound), `loading` goes false
  so the dim at `App.js:287` lifts, and `spokenStatus` is unchanged, so the live
  region says nothing. The error `Alert` does announce via `role="alert"`, so the
  user is told something failed; what nobody is told is that the figure still on
  screen is the one from before their change. A sighted user has the same problem,
  so this is as much UX as accessibility.
- Fix: when `error` is set and `data` is still held, have the live region say so,
  for example "Could not update. The figures shown are from before your last
  change.", and dim or mark the result visually on the same condition.

### The "Updating prediction." announcement fires even on a one millisecond response
- Where: `Front-End/src/App.js:172`, with
  `Front-End/src/hooks/usePrediction.js:11,18,148-155`
- What and why: the visual progress bar is correctly held back 400 ms so a fast
  answer never flashes a spinner, but the live region is driven from `loading`,
  which flips on every request including the ones that resolve in about a
  millisecond. The polite queue then reads "Updating prediction." followed
  immediately by the full result on every checkbox tick. Not wrong, just twice as
  long as it needs to be.
- Fix: drive the loading branch from `showProgress` instead of `loading` at
  `App.js:172`. `showProgress` is already returned by the hook and already
  destructured at `App.js:90`.

### A plate that passes still has no visible edge on the light card
- Where: `Front-End/src/lib/teamColors.js:150-152`
- What and why: this is the light-mode half of the plate finding, filed separately
  because it existed in round 1 and I missed it. Denver `#FEC524`, San Antonio
  `#C4CED4` and Indiana `#FDBB30` all return `derived: false` because dark text on
  them clears 4.5:1 comfortably, so the plate keeps the raw fill at 1.59:1, 1.60:1
  and 1.70:1 against the white card. The text is legible; the plate is not
  distinguishable from the page.
- Fix: the same border as the dark-mode fix, which closes both at once.

### The baseline caption is the smallest text in the app
- Where: `Front-End/src/components/ProbabilitySplitBar.js:187`
- What and why: `fontSize="0.7em"` resolves to about 11.2px at the inherited 16px
  body size. That is better than the 9px of round 1 and it now scales, but it is
  still below any reasonable floor for a caption, and the same sentence is already
  published at full size at `:262-267`, so the small copy earns very little.
- Fix: raise it to `0.8em`, or delete the in-chart caption and keep only the
  dashed line plus the sentence below, which is the cleaner answer and also
  removes the clipping in the fourth Regression.

## New things to add

### A runtime accessibility gate, not just a static one
- Where: `Front-End/package.json` (dependencies and `eslintConfig`),
  `.github/workflows/ci.yml:124-168`, `Front-End/src/App.test.js`
- What and why: this is the same item as round 1 and it is still the highest-value
  thing missing, with one correction: a static subset IS enforced now, because
  `eslint-config-react-app` turns on 17 `jsx-a11y` rules and `CI` is true for the
  build. What is absent is anything that evaluates the rendered tree. Of the
  defects I found this round, axe-core would have caught the `aria-expanded`
  conflict and probably flagged the dark-mode plates under a colour-contrast rule
  if both themes were exercised; it would not have caught the caret, the clipping
  or the focus rings, which is the honest limit of automation and the reason the
  next item exists too.
- Fix: add `jest-axe`, then three assertions in `App.test.js` over the mocked
  payload already built there: empty, Why open, Players open. Add
  `plugin:jsx-a11y/recommended` to `eslintConfig` and resolve rather than suppress
  the two places it will object (`role="group" tabIndex={0}` at
  `PlayerImpactPanel.js:110` and the tab panel's `tabIndex` at `App.js:306`).
  Both rules are telling you something true.

### A screen reader pass, recorded the way the holdout metrics are recorded
- Where: a new section in `docs/REBUILD_NOTES.md`, or a new
  `docs/ACCESSIBILITY.md`
- What and why: unchanged from round 1 and still Open. This project's defining
  habit is writing down what was measured, and `src/__tests__/theme.test.js` plus
  the comments in `theme.js` show what that habit looks like applied to colour.
  Nothing equivalent exists for assistive technology. Four of the things I checked
  this round can only be settled by a real screen reader: whether the `th` rename
  actually reaches the data cells, whether the popover announces itself, whether
  the two polite regions collide when a response lands in a millisecond, and
  whether the duplicated notice is heard twice. I reasoned from the specification
  and the implementation on all four and said so each time, which is the best a
  source read can do.
- Fix: run the flow under NVDA with Firefox and VoiceOver with Safari, in both
  colour schemes, and write down per step what was announced and what was not.
  Include the four questions above by name, so the document answers something
  rather than reporting that it went fine.

### A browser pass on the three criteria source cannot answer
- Where: new, alongside the screen reader record
- What and why: SC 1.4.10 Reflow at 320 CSS pixels, SC 1.4.12 Text Spacing and
  SC 1.4.4 Resize Text at 200 percent all depend on layout, and I have not been
  able to check any of them in two rounds. There are now concrete reasons to
  suspect them: three SVGs with absolute heights and relative font sizes (fourth
  Regression), a `Chip` pinned to `height: 18` holding 12px text
  (`KeyFactorsPanel.js:201`, `PlayerImpactPanel.js:147`), a 110px fixed box in the
  picker (`TeamPicker.js:35`), and two five-column tables inside horizontal
  scrollers. The scrollers are legitimate under the data-table allowance in
  1.4.10; the fixed heights holding text are not obviously legitimate under 1.4.12.
- Fix: at 320 by 256 with text spacing overrides applied and at 200 percent zoom,
  screenshot the landing state, a loaded prediction, and all three tabs, and record
  what clips or scrolls in two dimensions.

### A high-contrast mode
- Where: `Front-End/src/theme.js:52-71,85-113`,
  `Front-End/src/lib/teamColors.js:216-232`
- What and why: round 1 asked for this alongside dark mode and only dark mode
  arrived. It is cheaper now than it was then, because every colour decision is
  already behind `buildTheme(mode)` and `chartInk(mode)` and every fill already
  goes through `matchupColors`. The case for it is unchanged: team brand colours
  are the one part of this palette that cannot be made to behave, which is why
  twelve of them need an outline to be visible on the dark card. A mode that drops
  them entirely for the validated neutral pair plus the labels that already exist
  would be the first configuration in which no contrast finding in this report
  applies.
- Fix: a third mode key in `SURFACES` and `CHART_INK`, driven by
  `prefers-contrast: more`, in which `matchupColors` returns `NEUTRAL_HOME` and
  `NEUTRAL_AWAY` unconditionally. The existing `theme.test.js` loops over a `MODES`
  array, so it extends by adding one string.

## Notes for the next review

Reproducing my numbers. Every contrast figure here comes from the WCAG relative
luminance formula applied to the literal hex values in
`Front-End/src/data/team_info.json` after passing them through `matchupColors`
and, where relevant, `onFillLabel`, both reimplemented line for line from
`Front-End/src/lib/teamColors.js`. Key constants, unchanged from round 1 and
re-derived: `#111827` has relative luminance 0.00919; `#171C24`, the dark card,
has 0.01156; white text reaches 4.5:1 only when the fill luminance is at or below
0.1833 and `#111827` only at or above 0.2164, which is the Atlanta and Portland
dead band the code now handles. The 30 teams resolve to 24 distinct fills. Fills
under 3:1 against the white card: `#FEC524` 1.59:1, `#C4CED4` 1.60:1, `#FDBB30`
1.70:1. Fills under 3:1 against the dark card: `#00471B` 1.56:1, `#552583`
1.61:1, `#860038` 1.69:1, `#5A2D81` 1.73:1, `#1D428A` 1.79:1, `#98002E` 1.93:1,
`#00538C` 2.13:1, `#236192` 2.60:1, `#C8102E` 2.91:1. MUI's `action.selected`
composites to 1.19:1 on the white card and 1.64:1 on the dark one.

Where I was careful not to overclaim. Five findings are reasoned from the
specification or from library source rather than observed: the `th` rename (from
the accessible name computation), the popover's dialog announcement (from the
focus trap's own code), the SVG clipping (arithmetic from declared heights and
baselines), the button focus indicator (from `ButtonBase` and `Button` source),
and the chip boundary (from composited alpha). I checked SC 2.5.3 Label in Name
over all nine `Explain` call sites and it passes in every one, because each
glossary `title` contains the visible label, so I did not file it. I checked
SC 2.5.8 Target Size over the inline `Explain` buttons, which are about 20px tall
in a table header, and concluded the spacing exception applies because the nearest
other target is three columns away, so I did not file that either. The `Chip`
delete icon is under 24px as a pointer target, but the chip body performs the same
action at 24px, so the equivalent-control exception applies. SC 2.5.7 Dragging
Movements, SC 2.4.11 Focus Not Obscured (nothing is `fixed` or `sticky`, verified
by grep), SC 3.3.7 Redundant Entry, SC 3.3.8 Accessible Authentication and
SC 3.2.6 Consistent Help all pass or do not apply, as in round 1.

What a reviewer should check first next time, in order. Does
`.MuiButtonBase-root.Mui-focusVisible` get a ring, or does the theme carry one.
Does `TeamCode` have a border and does `theme.test.js` assert the plate against
the surface. Does `KeyFactorsPanel.js:239` still use `fill={fill}`. Do the two
"Show as table" buttons still carry `aria-expanded`. Is `jest-axe` in
`Front-End/package.json`. Those five cover every should-fix item in this report.
Then check whether `docs/` contains a screen reader record, because that is the
one thing two rounds of source reading cannot substitute for.

What the roadmap will make worse. Unchanged from round 1 on one point and improved
on another. Live refresh is still a background content change, but the
prerequisite is now in place: the `role="status"` region at `App.js:215` exists,
and the thing to get right is that a refresh the user did not initiate needs a
different, more explicit sentence than one they did. The probability interval
threat has resolved itself in the best possible way, because the project measured
it and refused to ship it (`lib/coverage.js`, `components/BucketCheck.js`), and
what shipped instead is prose with a chart-free reading, which is the text-first
pattern I asked for arriving by a different route. The new risk is the second
theme: every contrast claim in this repository now has to hold twice, the test
harness is set up to do exactly that, and three of my four new findings are places
where the second value was simply not considered. Any new colour, token or mark
should be assumed broken in dark mode until `theme.test.js` says otherwise.

## Independent verification

An independent skeptic re-opened every cited file and line, re-read the MUI v7
sources named, re-derived every contrast figure with a fresh script rather than
the reviewer's, and checked each claimed regression against commit 4be4a16 with
`git show` and `git grep` instead of taking the round 1 narrative on trust. Of
the seven claims, one survives intact and six survive in part. Nothing was
refuted outright, and no claim was found to be invented. The corrections are
about severity and about the word "regression", not about the facts.

### 1. Eight of the nine Buttons have no focus indicator

**Verdict: Partly.**

The mechanism is exactly as described and reproduces in full.
`Front-End/node_modules/@mui/material/ButtonBase/ButtonBase.js:54` does set
`outline: 0` on the root. `Button/Button.js:129` is the only `focusVisible`
style that paints anything, and it sits inside the `variant: 'contained'`
variant block; the only other `focusVisible` occurrence, `Button.js:259`, is
inside the `disableElevation` block and sets `boxShadow: 'none'`. All eight
cited call sites exist at the cited lines and all eight are outlined or text
(`App.js:226` outlined, `App.js:250` text, `CopySummaryButton.js:67` outlined,
`ErrorBoundary.js:62` outlined, `KeyFactorsPanel.js:111` outlined,
`PlayerImpactPanel.js:100` text, `ReliabilityCurve.js:91` outlined,
`Explain.js:89` text). A full grep for `focusVisible|focus-visible|outline`
over `Front-End/src` returns the three-selector rule at `App.css:50-52`, the
hand-rolled ring at `Explain.js:49`, and nothing else; `theme.js:151-158`
carries only `MuiCssBaseline`, so there is no `MuiButtonBase` override. The
"two routes to recovering a player" reading is also correct: the per-player
chips at `PlayerImpactPanel.js:90-99` and the whole-side Reset at `:100`.

Two things are overstated. First, "no focus indicator at all" is not true.
`Button.js:566` passes `focusRipple: !disableFocusRipple`, so it is on by
default, and `ButtonBase.js:141-143` calls `ripple.pulsate()` whenever
`focusVisible` is set. `TouchRipple.js:80` gives the visible ripple
`opacity: 0.3` and `:113-123` animates the child. So a keyboard user does get a
change of appearance, which is the reviewer's own prose admission ("arguably
met", "no visible change beyond a 0.3-opacity ripple") contradicting the section
heading. The only criterion the report says is clearly failed, SC 2.4.13 Focus
Appearance, is AAA, and this review declares its scope as WCAG 2.2 AA in its own
title.

Second, "regression" is the wrong word. A `git grep` for `<Button` over
`Front-End/src` at commit 4be4a16 returns nothing: there were no `Button`
elements in the front end
at all at commit 4be4a16, and the same commit's `App.css` contains no
`focusVisible` rule either, so the checkbox had no ring then. Focus visibility
strictly improved between the rounds for the three classes that were swept; the
eight new controls simply were not added to the sweep. Nothing that worked
before stopped working.

**Corrected severity: nice-to-fix.** One line of CSS, worth doing, but the only
clearly failed criterion is AAA and outside the stated scope.

### 2. Twelve of the thirty team plates are nearly invisible on the dark card

**Verdict: Partly.**

Every number reproduces to the digit. A script written from scratch against
`hexToRgb`, `luminance`, `isNearInk`, `matchupColors`, `scaleHex`, `lightenHex`
and `onFillLabel` as `Front-End/src/lib/teamColors.js:37-171,216-232` defines
them, run over all 870 ordered matchups against `#FFFFFF` and `#171C24`
(`theme.js:53-70`), returns exactly twelve teams under 3:1 on the dark card at
exactly the stated ratios (MIL and UTA `#00471B` 1.56, LAL `#552583` 1.61, CLE
`#860038` 1.69, SAC `#5A2D81` 1.73, GSW `#1D428A` 1.79, MIA `#98002E` 1.93, DAL
`#00538C` 2.13, MIN `#236192` 2.60, DET, LAC and NOP `#C8102E` 2.91) and exactly
three on the light card (DEN 1.59, SAS 1.60, IND 1.70). 24 distinct resolved
fills, as stated. `theme.test.js:126-138` does assert only
`contrastRatio(bg, fg) >= MIN_TEXT_CONTRAST`, and `TeamCode` at
`ProbabilitySplitBar.js:36-51` does carry no border.

What does not survive is the SC 1.4.11 hook and the "I missed it in round 1"
framing. The plate is not a user interface component and it is not demonstrably
required in order to understand the content. The three letters on it clear 4.5:1
against the plate by the test above, and since the failing plates are the ones
whose colour is close to the card, the letters remain legible against the card
as well. Each plate sits directly under the team's full name and whole
percentage as ordinary text (`ProbabilitySplitBar.js:118-122` and `:138-142`),
the bar itself has its own 3:1 outline at `:203-204` and a haloed separator at
`:197-200`, and position is redundant, which the reviewer concedes.

The round 1 comparison is also wrong. `git show
4be4a16:Front-End/src/components/ProbabilitySplitBar.js` has no `TeamCode` and
no `onFillLabel`: the code was drawn inside the bar at line 55 with
`fill={textOn(colors.home)}`. The plate is new code in its entirety, so there
was no light-mode third to miss.

**Corrected severity: nice-to-fix.** Real, and cheap to fix with the one-line
border the reviewer proposes, but no information is lost and no criterion is
clearly failed.

### 3. The off-scale caret is drawn in an unvalidated brand colour

**Verdict: Partly.**

The code reads as claimed. `KeyFactorsPanel.js:232-243` draws the glyph with
`fill={fill}` at `:239` and no stroke, while the `rect` three lines above it at
`:226` carries `stroke={ink.outline}` with the comment at `:213-218` explaining
exactly why. `fill` is set at `:191` to the raw `colors.home` or `colors.away`
unless the factor is assumed, in which case it is `ink.assumed`, a token proved
at `theme.test.js:74`. The worst ratios reproduce: 1.59, 1.60 and 1.70 on white
and 1.56 on the dark card. The capped branch is reachable and is covered by a
test, `KeyFactorsPanel.test.js:100-104`.

"It fails either way" is the overstatement. For SC 1.4.3 the glyph is text
inside a chart graphic that contains significant other visual content, which is
the incidental-text exception; for SC 1.4.11 the object has to be required in
order to understand the content, and it is not. The exact signed value is
printed beside the bar at `:205-209`, the `aria-label` at `:192-194` appends
", past the end of the scale", the bar is already at full length, and the axis
above it is labelled minus 1 to plus 1 at `:155-163`. A reader who cannot see
the caret can still see that the printed number exceeds the axis. Only measured
factors are affected, since assumed ones use a validated fill.

**Corrected severity: nice-to-fix.** The one-word fix is still worth taking, for
consistency with the sibling mark if nothing else.

### 4. The SVG font sizes became relative while the SVG heights stayed absolute

**Verdict: Partly.**

The geometry is correct. None of the three SVGs has a `viewBox`
(`ProbabilitySplitBar.js:174` height 44, `KeyFactorsPanel.js:152` height 22,
`:211` height 16), an inline `svg` in an HTML document is matched by the UA rule
`svg:not(:root) { overflow: hidden }` so it does clip, and the em sizes do grow
against a fixed pixel height.

The regression framing fails on both halves. `git show
4be4a16:Front-End/src/components/ProbabilitySplitBar.js` shows the same caption
already at `y="43"` inside `height="44"`, with `fontSize="9"`. A 9px font's
descender is about 1.9px, so roughly 0.9px of it already fell outside the box at
commit 4be4a16. At 0.7em on a 16px base the font is 11.2px, the descender about
2.4px, and the overflow about 1.4px. The change made an existing overflow about
half a pixel worse; it did not create one. The tick-label SVG at
`KeyFactorsPanel.js:152-164` has no counterpart at 4be4a16 at all, where the
only SVG in that file was the bar at height 16 with no text in it, so that half
is new code rather than a regression.

One figure is inflated. At a 20px base the caption is 14px, its descender about
2.9px, and the overflow about 1.9px, not "roughly 3px". The tick figure, about
2.1px, matches.

The claim also cites no success criterion, correctly, because none clearly
applies. SC 1.4.4 Resize Text is satisfiable by page zoom, which scales the
pixel height along with the text, and SC 1.4.12 Text Spacing does not change
font-size. The exposure is a reader who has raised the browser's default or
minimum font size, or who uses Firefox text-only zoom.

**Corrected severity: nice-to-fix.** Worth a `viewBox` or a taller box, and the
reviewer's own alternative at the end of Nice to fix, deleting the duplicated
in-chart caption, closes most of it for free.

### 5. The GS/36 column header's accessible name is replaced by a button label

**Verdict: Partly.**

The markup is exactly as described and the change is genuine.
`PlayerImpactPanel.js:117-119` makes the whole header cell content a single
`Explain`, whose root is `Box component="button"` carrying an `aria-label` built
as "What " plus `entry.title` plus " means" at `Explain.js:36`, and
`glossary.js:38` sets that title to "Game Score per 36 minutes (GS/36)". At
commit 4be4a16 the cell was a bare `<TableCell align="right">GS/36</TableCell>`
at line 35 of the old file, so the header's accessible name did change. The
accname reading, that a descendant's `aria-label` is substituted during the
host's name-from-content traversal, is the standard behaviour of Chrome and
Firefox.

Both halves of the impact are overstated. The resulting name contains the
literal string "GS/36", so no information is lost; the cost is verbosity, which
is why the reviewer has to write "SC 1.3.1 in effect" rather than name a
failure. The header-to-cell relationship is unchanged and programmatically
determinable, which is what 1.3.1 actually requires. And "every value in that
column is announced with that sentence in front of it, twelve times per team" is
not how NVDA or JAWS behave: a column header is announced when the column
changes, not on each cell of a vertical traversal, so the sentence is heard on
entering the column rather than twelve times.

**Corrected severity: nice-to-fix.** The fix the reviewer proposes, dropping the
`aria-label` when `children` are supplied, is correct and also improves
`ModelHonestyPanel.js:60` and `TrackRecordPanel.js:67`, which use the same
pattern.

### 6. aria-expanded on two buttons whose own label flips

**Verdict: Partly.**

Both attributes are there. `KeyFactorsPanel.js:111-113` has
`aria-expanded={asTable}` with the label flipping, and so does
`ReliabilityCurve.js:91-93`. Neither has `aria-controls`. Both are genuinely new
since round 1, since no `Button` existed in the front end at 4be4a16 at all.

One detail is misquoted. `KeyFactorsPanel.js:113` flips to "Show as bars", not
"Show as chart"; only `ReliabilityCurve.js:93` says "Show as chart". The
substance is unaffected, since both name the hidden representation while
reporting expanded, but the report attributes a string to a file that does not
contain it.

The SC 4.1.2 framing is the weak part. `aria-expanded` is a permitted property
on `role="button"`, no WCAG failure technique covers a state that is ambiguous
rather than absent or wrong, and the visible label is accurate at every moment.
With no `aria-controls`, nothing in the markup binds "expanded" to the label's
referent, so the asserted contradiction is the reviewer's reading of what a
listener will infer rather than something the markup states. This is honest
reasoning but it is a defect of clarity, not a Level A failure.

**Corrected severity: nice-to-fix.** The one-line fix is right; the Level A
label is not.

### 7. The marked-out chips are the only recovery path and have no visible boundary

**Verdict: Confirmed.**

Every figure reproduces and the finding is, if anything, understated. The chip
at `PlayerImpactPanel.js:91-98` has no `variant`, so `Chip.js:97` gives it
`palette.action.selected`, which `createPalette.js:49,80` sets to
`rgba(0, 0, 0, 0.08)` light and `rgba(255, 255, 255, 0.16)` dark. Composited
over the card those are `#EBEBEB` at 1.19:1 and `#3C4047` at 1.64:1, exactly as
reported. The mitigating affordance the reviewer credits does not hold up
either: `Chip.js:145` colours the delete icon at 0.26 alpha of `text.primary`,
which composites to `#B2B4B8` at 2.08:1 against the white card, under 3:1 as
well, and `#696C72` at 3.25:1 against the dark card. The inconsistency with the
project's own pattern is demonstrable: every other Chip in the app is
`variant="outlined"` (`PlayerImpactPanel.js:74,146`, `KeyFactorsPanel.js:201`,
`ProbabilitySplitBar.js:209,215`, `ModelHonestyPanel.js:156-166`), and this one
alone is not. The Reset `Button` at `:100` is confirmed as a text button with no
border, and the keyboard note is correct.

Two framing corrections. It is not a regression: `git show
4be4a16:Front-End/src/components/PlayerImpactPanel.js` has no marked-out chip
list and no Reset, so the whole affordance is new. And it is not the only
recovery path; the reviewer's own prose names the Reset button two sentences
later. Reset discards the whole side's overrides rather than one player, so the
per-player route is unique, but nobody is locked out.

**Corrected severity: should-fix.** This is the strongest of the seven: a real
control, a boundary and an icon both under 3:1, an inconsistency with the
project's own convention everywhere else, and a two-word fix.
