# Visual and GUI design review, NBA Game Predictor (commit 4be4a16)

Reviewer: 10-visual-design. Date: 2026-11-17. Lens: visual craft, typography, layout, chart
design, colour system, finish.

Method note, because it matters for how you read the numbers below: this is a static review.
I read every file in `Front-End/src`, every asset in `Front-End/public`, and the front-end
section of the build spec. I did not start a dev server or open a browser (out of scope for a
read-only pass), so every geometric or contrast claim here is computed from the literal values
in the code using the WCAG 2.x relative-luminance formula against the actual team data in
`Front-End/src/data/team_info.json`, not observed on screen. Where I am inferring rather than
measuring, I say so in the finding.

## Grade: 5.5/10

The information design is genuinely thoughtful and the execution craft is not finished. Those
two facts pull hard in opposite directions. On the good side, somebody clearly thought about
what a probability UI owes its reader: both probabilities sit at equal visual weight with no
trophy and no green/red winner (`ProbabilitySplitBar.js:31-41`), the confidence tier is measured
from the home-court base rate rather than from 50% (`api/app.py:71-84`), the contribution bars
are in log-odds because that is the only space where they add up (`KeyFactorsPanel.js:4-12`), and
the refetch keeps the old answer visible instead of blanking the page (`App.js:84`). Both charts
are hand-rolled inline SVG with real `aria-label` descriptions. That is better product thinking
than most dashboards get. On the other side, there is no design system at all: no
`ThemeProvider`, no `createTheme`, no `CssBaseline`, no breakpoint anywhere in `src`, and no web
font, so MUI's Roboto-tuned type scale renders in Helvetica or Arial on most machines
(`index.js:7-12`, `index.css:2-6`, `package.json` has no `@fontsource/*`). The browser tab, the
PWA manifest and the install icon are still Create React App boilerplate: the tab says "React
App" with the React atom favicon (`public/index.html:5,27`, `public/manifest.json:2-3`), which is
the single most visible surface the product has. The colour system, the piece the brief asked me
to look hardest at, is measurably wrong in two directions at once: a lower luminance cut-off
throws away 8 of 30 teams' real primary colours even though those navies sit at 13.5:1 to 16.1:1
against the white card, and the collision guard only catches byte-identical hexes, so 128 of the
870 ordered matchups render two fills that are perceptually the same colour. The signature
device of the whole verdict, the dashed home-court baseline tick, drops below 3:1 against its own
bar fill for 10 of 30 teams. So: the thinking is 8-grade, the finish is 4-grade, and the charts
have real legibility failures rather than cosmetic ones. It is not a 6.5 because the two charts
that carry the entire product argument both fail measurable contrast thresholds for a large
minority of inputs, and because a product whose tab still says "React App" has not been
finished. It is not a 4.5 because nothing here is arbitrary, the layout is clean and uncluttered,
the honesty copy is well written, and most matchups do read correctly.

### What would raise this by 1 point
- `ThemeProvider` + `createTheme` + `CssBaseline` wired in `index.js`, with a real type scale
  and the page/surface colours as theme tokens instead of `#F3F4F6` hardcoded in `App.css:6`.
- A web font actually loaded (`@fontsource/roboto` or `@fontsource/inter`) so the type scale is
  the one MUI was designed around.
- Product identity replacing the CRA defaults: `<title>`, `<meta name="description">`,
  `theme-color`, `favicon.ico`, `logo192/512.png`, `manifest.json` `name`/`short_name`.
- `isNearInk`'s lower bound removed or lowered to roughly L < 0.004, so Charlotte, Denver,
  Indiana, Minnesota, New Orleans, Phoenix, Utah and Washington render in their own navy or
  purple instead of their accent colour.
- The baseline tick drawn with a white halo (two stacked strokes) so it survives dark fills.
- `fontVariantNumeric: 'tabular-nums'` on the headline percentages and the three numeric table
  columns.

### What would raise this by 3 points
- Everything above, plus a perceptual collision guard (CIEDE2000 or at minimum a 3:1 fill vs
  fill contrast check) so no matchup ever ships two indistinguishable bar segments, verified by
  a unit test that walks all 870 ordered pairs.
- A near-surface rejection rule as the spec actually called for, so `#C4CED4` (San Antonio,
  1.60:1 against the white card) and `#FEC524` / `#FDBB30` (Denver, Indiana) never become a bar
  fill on white.
- A dark mode that works, driven by `prefers-color-scheme` through theme tokens, with the chart
  ink colours (`#111827`, `#D1D5DB`, `#6B7280`) moved into tokens so they invert.
- A responsive pass with actual breakpoints: the verdict header, the team pickers and the two
  player tables all laid out for 375px, and `minWidth: 300` at `PlayerImpactPanel.js:23`
  replaced so nothing forces horizontal page scroll.
- A fixed-height skeleton for the first fetch so the page does not collapse to a 4px progress
  bar between picking teams and the answer arriving.
- The three charts the spec promised and the code never shipped: the 80% band inside the split
  bar, and the rotation and form views (the API already returns the data).
- Team logo chips on every chart, as the spec required, so colour is never the only identity
  channel.

## What I looked at

Opened and read in full: `Front-End/src/App.js`, `App.css`, `index.js`, `index.css`,
`App.test.js`, `components/TeamPicker.js`, `components/ProbabilitySplitBar.js`,
`components/KeyFactorsPanel.js`, `components/PlayerImpactPanel.js`,
`components/ModelHonestyPanel.js`, `hooks/usePrediction.js`, `lib/teamColors.js`,
`src/data/team_info.json` (all 30 teams), `public/index.html`, `public/manifest.json`,
`public/robots.txt`, `package.json`, and the headers plus `viewBox` of all 31 SVG assets in
`public/assets`. Also read `Back-End/api/app.py` around the response shape (lines 60 to 300) to
see which fields the UI is given and ignores, and `docs/ARCHITECTURE_PLAN.md:296-308`, the
front-end build spec, to compare shipped against specified. Ran luminance and contrast maths
over the real team palette and over all 870 ordered matchups.

Deliberately not covered: model quality, API correctness, Python code, tests, performance and
bundle size, and the trademark question around shipping 30 NBA club logos and the NBA logoman
mark (`public/assets/logo-nba.svg`), which belongs to a legal or product lens, not mine. I also
did not render the app, so I have flagged the two findings that depend on real layout
measurement as computed rather than observed.

## Strengths

### The verdict refuses to crown a winner
- Where: `ProbabilitySplitBar.js:12-20,31-41`
- What and why: both team names and both percentages are rendered at identical type weight and
  size (`variant="h6"` name, `variant="h4"` at weight 700 for the number), one left and one
  right. There is no winner badge, no green and red, no arrow. For a 58% call that is the
  correct and honest visual treatment, and it is rare. The comment explains the reasoning rather
  than just asserting it.
- Fix: none needed. Keep this.

### The baseline tick is the right idea
- Where: `ProbabilitySplitBar.js:49-54`
- What and why: drawing "where always picking the home team would land" on the same axis as the
  prediction is the single best design decision in the app. It converts an abstract 58% into a
  visible, tiny distance from the trivial strategy. Most sports prediction UIs would never show
  this because it makes their product look weaker.
- Fix: none to the concept, but see the Urgent finding about it disappearing on dark fills.

### Charts carry text equivalents and the panels explain their own units
- Where: `ProbabilitySplitBar.js:45-46`, `KeyFactorsPanel.js:46-47`, `KeyFactorsPanel.js:21-24`,
  `PlayerImpactPanel.js:77-82`
- What and why: both SVGs have `role="img"` with an `aria-label` that states the actual numbers,
  and each panel opens with a short plain-language sentence defining its own axis ("Right favours
  X; left favours Y", "these add up exactly to the team rating"). The checkbox has a per-row
  `aria-label` (`PlayerImpactPanel.js:58`). This is more accessibility care than the rest of the
  finish level would predict.

### The loading behaviour avoids the usual flash
- Where: `App.js:81-84`, `usePrediction.js:14-22`
- What and why: an existing result is dimmed to 0.55 and kept on screen during a refetch rather
  than unmounted, with a 120ms opacity transition, so toggling a player out does not flash the
  page. The `Fade` on mount is restrained (no slide, no scale).

### Restrained, uncluttered layout
- Where: `App.js:46-68`, `ModelHonestyPanel.js:31-38`
- What and why: one column, `maxWidth="lg"`, consistent `Paper variant="outlined"` cards with
  `p: 3` and `mb: 3`, a single accent-free palette for chrome, and a five-stat row that uses
  `variant="overline"` labels over `h6` values. The spacing rhythm (3 / 2 / 1 on the MUI 8px
  scale) is applied consistently enough that it reads as intentional.

### Every team has a real vector logo at a consistent canvas
- Where: `public/assets/team_logos/*.svg` (30 files, 29 at `viewBox="0 0 400 400"`),
  `TeamPicker.js:20-26`
- What and why: all 30 logos exist locally as SVG (no CDN dependency, no raster blur), rendered
  at 100x100 with `objectFit: 'contain'` inside a fixed 110px row, so swapping teams does not
  shift the layout. The empty state is a neutral circle at the same size rather than a gap
  (`TeamPicker.js:24`).

## Urgent (fix now)

### The colour system throws away 8 of 30 teams' real primary colour
- Where: `lib/teamColors.js:37-41` (`isNearInk`), applied at `teamColors.js:60-65`
- What and why: `isNearInk` rejects a colour when relative luminance is above 0.85 or below
  0.03. The upper bound is correct (near-white vanishes on a white card). The lower bound is
  not: on a light page a very dark colour does not disappear, it has maximum contrast. Measured
  against the actual data, the L < 0.03 branch rejects eight legitimate brand primaries and
  silently substitutes the secondary accent:
  Charlotte `#1D1160` (L 0.0151, 16.14:1 vs the white card) renders teal `#00788C`;
  Denver `#0E2240` (15.89:1) renders yellow `#FEC524`;
  Indiana `#002D62` (13.53:1) renders gold `#FDBB30`;
  Minnesota `#0C2340` (15.79:1) renders light blue `#236192`;
  New Orleans `#0C2340` (15.79:1) renders red `#C8102E`;
  Phoenix `#1D1160` (16.14:1) renders orange `#E56020`;
  Utah `#002B5C` (14.00:1) renders green `#00471B`;
  Washington `#002B5C` (14.00:1) renders red `#E31837`.
  Note that not one primary in the file is near-white (zero teams above L 0.85) and only Brooklyn
  is literally `#000000`, so the lower bound is doing no useful work and a great deal of damage.
  The cost is twofold: a Nuggets fan sees a yellow team bar instead of a navy one, which reads as
  a bug rather than a choice; and the substitution manufactures the collisions in the next
  finding (Denver and Indiana both become near-identical yellows, New Orleans and Washington
  both join the already crowded red cluster).
- Fix: in `isNearInk`, drop the `l < 0.03` test entirely while the UI is light-only, or lower it
  to `l < 0.004` so it still catches pure black for Brooklyn. Replace it with a surface-relative
  test instead: reject a candidate when `contrast(candidate, surface) < 3`, where `surface` comes
  from the theme rather than being assumed white, and keep a dedicated dark-mode variant of the
  same test for when a dark surface exists. Add a unit test asserting that each of the eight
  teams above resolves to its own primary.

### The matchup collision guard only catches byte-identical hexes, so 128 of 870 matchups render two indistinguishable fills
- Where: `lib/teamColors.js:66-72`, and the claim it rests on at `teamColors.js:48-56`
- What and why: the dedupe is `home.toUpperCase() === away.toUpperCase()`. That catches the seven
  byte-identical primary groups the spec mentions and nothing else. Computing every ordered
  (home, away) pair with the shipped resolver, 128 of 870 pairs (69 distinct matchups) produce
  fills below 1.3:1 contrast and under 120 RGB units apart, including:
  Oklahoma City `#007AC1` vs Orlando `#0077C0` (3 RGB units apart, 1.03:1);
  Lakers `#552583` vs Sacramento `#5A2D81` (10 units, 1.08:1);
  Denver `#FEC524` vs Indiana `#FDBB30` (16 units, 1.07:1);
  Chicago, Houston and Toronto `#CE1141` against Detroit, Clippers and New Orleans `#C8102E`
  (20 units, 1.06:1, nine distinct matchups);
  Cleveland `#860038` vs Miami `#98002E` (21 units, 1.15:1);
  Phoenix `#E56020` vs Brooklyn, which falls back to the neutral away orange `#EA580C`
  (22 units, 1.02:1, so the fallback itself collides).
  In the split bar the fill boundary is the only thing that shows the proportion, so in those
  matchups the bar renders as one continuous block of colour with no visible divide: a chart that
  looks like it is working and is communicating nothing. The code comment at `teamColors.js:48-56`
  asserts this case is handled ("several teams share a byte-identical primary, so two teams in one
  chart can come out the same. We walk a candidate chain and fall back to a validated neutral
  pair"), and for perceptual near-matches it is not.
- Fix: replace the equality test with a perceptual distance test. Minimum viable version: reject
  the away candidate when `contrast(home, away) < 1.6` or RGB distance < 60, walk the away team's
  secondary next, then the neutral away, then a second neutral (add a third neutral such as
  `#15803D`) so the Phoenix vs neutral-orange case has somewhere to go. Better version: convert
  to Lab and require CIEDE2000 >= 25 between the two fills and >= 3:1 contrast for each fill
  against the surface. Add a test that iterates all 870 ordered pairs and asserts both
  thresholds, so this can never regress. Independently, add the stroke separator in the next
  finding so the bar is readable even when two colours are close.

### The home-court baseline tick, the product's key honesty device, drops below 3:1 against its own bar for 10 of 30 teams
- Where: `ProbabilitySplitBar.js:50-51`
- What and why: the tick is stroked in hardcoded `#111827` and spans y=2 to y=38, while the bar
  itself occupies y=8 to y=32. Against the resolved home fill, the 24px segment that crosses the
  bar measures below 3:1 for ten teams and below 2:1 for six:
  Milwaukee and Utah `#00471B` 1.62:1, Lakers `#552583` 1.67:1, Cleveland `#860038` 1.75:1,
  Sacramento `#5A2D81` 1.80:1, Golden State `#1D428A` 1.86:1, Miami `#98002E` 2.01:1,
  Dallas `#00538C` 2.21:1, Minnesota `#236192` 2.70:1, Detroit, Clippers and New Orleans
  `#C8102E` 3.02:1. Only the two 6px stubs above and below the bar stay visible against the white
  card, so a `3 2` dashed line becomes two tiny tick marks with a gap where the bar is. The
  reader loses exactly the comparison the panel exists to provide, and because the tick sits near
  55% it is usually inside the home fill, which is the dark one. The same applies when the
  prediction is below the baseline and the tick lands on the away fill.
- Fix: draw the tick twice, a 4px-wide `#FFFFFF` stroke at 0.9 opacity underneath and the
  `#111827` 2px dashed stroke on top, which is the standard halo trick and survives any fill.
  Move `#111827` and `#6B7280` out of the component into theme tokens at the same time so dark
  mode can invert them. Same treatment for the 9px baseline caption at
  `ProbabilitySplitBar.js:52-54`, which is both below a sensible 11px floor and unprotected if it
  ever overlaps a fill.

### The log-odds bars are normalised to a per-render local maximum with a 0.01 floor and no visible scale
- Where: `KeyFactorsPanel.js:16,34,46-57`
- What and why: `max = Math.max(...abs(logodds), 0.01)` and `w = (abs / max) * 48`, so the
  longest bar is always 48% of the width regardless of its actual size, and there is no axis,
  no tick, no scale label. Two consequences. First, bar length is not comparable between
  matchups: a 0.9 log-odds rotation edge in a lopsided game and a 0.05 edge in a bland one both
  render as a full-length bar, so the chart's most salient visual property (length) encodes
  nothing stable. Second, the 0.01 floor means that in a genuinely flat matchup where every
  contribution is near zero, the largest trivial factor is amplified to full width. The numeric
  value is printed beside each label (`KeyFactorsPanel.js:41-43`), which is the only thing saving
  this, and it is set in 12px grey monospace, so the honest channel is the quiet one and the
  misleading channel is the loud one. This sits badly next to the panel's own copy, "that
  factor's exact contribution".
- Fix: use a fixed domain instead of a local max, for example +/- 1.0 log-odds (clamped, with an
  overflow caret for anything beyond), and draw a labelled scale once at the top of the panel:
  ticks at -1, -0.5, 0, +0.5, +1 with the two end labels naming the teams. Keep the 0.01 floor
  only as a divide-by-zero guard, not as a scale, by flooring the denominator at the fixed domain
  instead. Add a minimum rendered bar length of 2px so a genuinely tiny factor is visible as tiny
  rather than absent.

## Should fix

### The app still ships as "React App" in every place a user sees a product name
- Where: `public/index.html:5,7,9-11,12,27`; `public/manifest.json:2-3,6,11,23`
- What and why: the browser tab title is `React App`, the favicon is the default CRA React atom
  (`public/favicon.ico`, 3,870 bytes, unchanged since the CRA scaffold), the meta description
  says "Web site created using create-react-app", `theme-color` is `#000000` while the app's page
  colour is `#F3F4F6`, the apple-touch-icon and both PWA icons are the React logo, and the
  manifest names the product "Create React App Sample". The tab is the most frequently seen
  surface of any web app and the one users see when the window is not focused. `src/logo.svg` is
  also still the unused React atom. `README.md:9` advertises a "Modern UI", which this undercuts
  on sight. Supporting evidence that the front-end finish pass never happened:
  `App.test.js:4-8` still asserts `/learn react/i`, text that does not exist anywhere in
  `App.js`, so the only front-end test in the repo cannot be passing.
- Fix: set `<title>NBA Game Predictor</title>`, write a real description, set `theme-color` to
  the surface colour (`#F3F4F6` light, and add a `media="(prefers-color-scheme: dark)"` variant
  when dark mode lands), export a favicon and 192/512 PNGs from `public/assets/logo-nba.svg` or a
  neutral mark, update `manifest.json` `name`/`short_name`/`theme_color`, delete `src/logo.svg`,
  and rewrite `App.test.js` to assert the real empty-state copy.

### No theme, so there is no type scale, no token layer, and no loaded font
- Where: `index.js:7-12`, `index.css:2-6`, `App.css:3-7`, `package.json:6-18`
- What and why: `root.render` wraps `<App />` in nothing. There is no `ThemeProvider`, no
  `createTheme`, no `CssBaseline` anywhere in `src` (verified by grep: zero hits). Three
  consequences. First, MUI `Typography` applies its own default family,
  `"Roboto","Helvetica","Arial",sans-serif`, which overrides the system stack set on `body` at
  `index.css:2-6`, and Roboto is not installed (no `@fontsource/*` dependency, no Google Fonts
  link in `public/index.html`), so every heading and number renders in Helvetica or Arial. MUI's
  default scale, line heights and letter spacing are tuned for Roboto's metrics, so the type is
  off-metric everywhere. Second, without `CssBaseline` there is no `color-scheme` declaration and
  no MUI baseline normalisation, and the page background has to be hardcoded in CSS
  (`App.css:6`), which puts one of the two surface colours outside the token system. Third, the
  chart ink colours are hardcoded hexes in three components (`#111827`, `#6B7280` in
  `ProbabilitySplitBar.js:51-52`, `#D1D5DB` in `KeyFactorsPanel.js:48`, `#111827`/`#FFFFFF` in
  `teamColors.js:45`), so there is no single place to change them.
- Fix: add `@fontsource/roboto` (or Inter, with `typography.fontFamily` set to match), create a
  theme in a new `src/theme.js` with `palette.background.default` set to the page colour, the
  three chart inks as `palette.chart.*` custom tokens, an explicit type scale for the five
  variants actually used (h5, h6, body1, body2, overline, caption), and wrap `<App />` in
  `ThemeProvider` + `CssBaseline` at `index.js:8-12`. Then replace the hardcoded hexes with
  `theme.palette.chart.*`.

### There is no dark mode at all
- Where: whole of `Front-End/src` (grep for `prefers-color-scheme`, `palette`, `createTheme`,
  `useMediaQuery` returns zero hits); `App.css:6`
- What and why: the app is light-only and hardcoded to be so. For a tool someone opens in the
  evening to look at tonight's games, on a page dominated by two large white cards at
  `#FFFFFF` on `#F3F4F6`, that is a real comfort cost. It is also the harder gap to close later
  than it looks, because the chart inks, the `textOn` threshold and the colour fallback chain all
  silently assume a white surface: `isNearInk`'s upper bound is a white-surface test,
  `textOn` returns `#111827` or `#FFFFFF` with no notion of surface, and `#111827` as the tick
  colour would be invisible on a dark page.
- Fix: do the theme work in the previous finding first, then add a `mode` token driven by
  `prefers-color-scheme` with a manual override, re-derive the two surfaces and the three chart
  inks per mode, and pass the active surface into `matchupColors(home, away, surface)` and
  `textOn(fill, surface)` so the contrast tests mean the right thing in both modes. Expect the
  eight-team near-ink question from the first Urgent finding to flip in dark mode, which is
  exactly why the test should be surface-relative rather than a fixed luminance band.

### No responsive work has been done, and one fixed minimum forces horizontal scroll on a phone
- Where: `PlayerImpactPanel.js:23`; `ProbabilitySplitBar.js:31-41`; `TeamPicker.js:27`;
  `App.js:48`
- What and why: there is not a single breakpoint object (`{ xs: ..., md: ... }`) anywhere in
  `src`. The only responsive behaviour is `flexWrap: 'wrap'` and `allowScrollButtonsMobile`.
  Specific consequences, computed rather than observed, so treat the arithmetic as the claim:
  (a) `Side` sets `minWidth: 300` while the tab content sits inside `Paper` with `p: 3` inside a
  `Container` with its own 16px gutters, leaving roughly 295px of content width at a 375px
  viewport and roughly 240px at 320px; the `overflowX: 'auto'` wrapper at
  `PlayerImpactPanel.js:29` is inside that box, so it cannot contain it and the overflow escapes
  to the page. (b) The verdict header puts two `h6` team full names and two `h4` percentages in a
  single `space-between` row with no `flexWrap` and no responsive variant, so at phone width
  "Minnesota Timberwolves" and "Oklahoma City Thunder" each wrap to two or three lines against
  `alignItems: 'flex-end'`, giving ragged baselines. (c) The two 240px pickers plus a 32px gap
  need 576px, so they stack on a phone with the "vs" marooned on its own line between two 110px
  logo blocks.
- Fix: change `minWidth: 300` to `minWidth: 0` with `flexBasis: { xs: '100%', md: 340 }`; give
  the verdict header `flexDirection: { xs: 'column', sm: 'row' }` with the away block
  left-aligned when stacked, and responsive variants (`h6` to `subtitle1`, `h4` to `h5`) at
  `xs`; set the picker `FormControl` to `width: { xs: '100%', sm: 240 }`. Then check all three at
  375px and 320px in a browser, which this review could not do.

### The first fetch has no skeleton, so the page collapses to a 4px bar
- Where: `App.js:70-84`
- What and why: the empty-state card only renders while a team is missing (`App.js:73-79`), and
  the result block requires `data` (`App.js:81`). Between picking the second team and the first
  response arriving, which is at least the 350ms debounce at `usePrediction.js:11` plus server
  time, the entire page below the picker is empty except a `LinearProgress`. The content then
  appears at full height, so the first thing the user sees is a large layout jump. Dimming at
  0.55 (`App.js:84`) covers the refetch case well; the cold case is unhandled.
- Fix: keep the placeholder card mounted whenever `!data`, swapping its copy for a fixed-height
  skeleton (an MUI `Skeleton` block at the split bar's height of 44px plus the header, and three
  `Skeleton` text rows for the tab body) so the first answer fades into space already reserved.

### `textOn` picks the losing text colour for one team and lands under 4.5:1 for three
- Where: `lib/teamColors.js:44-46`, consumed at `ProbabilitySplitBar.js:55-57`
- What and why: `textOn` switches from white to `#111827` at luminance 0.45. The crossover where
  the two candidates give equal contrast is near L 0.18, so every fill between 0.18 and 0.45 gets
  white text when dark text would be better. Measured on the shipped palette, Phoenix `#E56020`
  (L 0.251) gets white at 3.49:1 where `#111827` would give 5.09:1, an avoidable AA failure.
  Atlanta and Portland `#E03A3E` (L 0.192) get white at 4.34:1 and dark would be 4.09:1, so both
  options fail 4.5:1 for the 12px bold code label and white is merely the lesser failure. The
  neutral away orange `#EA580C` is at 3.56:1 for white text, which does not bite today only
  because the away side of the bar carries no label at all.
- Fix: replace the luminance threshold with an explicit comparison, return whichever of the two
  candidates has the higher computed contrast ratio against the fill, and when the winner is
  still below 4.5:1 (Atlanta, Portland) render the label outside the fill on the white card
  instead of inside it, or add a 1px `#111827` text outline. Then label the away side too, see
  the next finding.

### The split bar labels the home team inside the bar and the away team not at all
- Where: `ProbabilitySplitBar.js:47-57`
- What and why: `text x="8"` draws the home three-letter code at the left edge of the bar and
  nothing is drawn on the away side, so the two segments are not symmetrically identified. Given
  the collision finding above, the bar's only per-segment identity cue exists on one side.
  Additionally the label is pinned at x=8 regardless of the home probability, so at a very low
  home probability the code would sit on top of the away fill in a colour chosen for the home
  fill. I could not determine a hard lower bound on the served probability (I found no clipping
  in `api/app.py`), so treat the overflow case as inferred, not demonstrated: 12px bold three
  characters needs roughly 26px, which the home segment stops providing below roughly 3% of the
  bar width.
- Fix: draw both codes, home left-anchored and away right-anchored (`textAnchor="end"`,
  `x="calc(100% - 8px)"` or `x={`${100}%`}` with `dx="-8"`), each coloured by the corrected
  `textOn` against its own fill, and hide a code when its own segment is narrower than its
  measured text width plus 16px, falling back to the label already shown in the header.

### The diverging chart's zero axis is effectively invisible
- Where: `KeyFactorsPanel.js:48`
- What and why: the centre line is `#D1D5DB` at 1px on the white card, which measures 1.47:1.
  WCAG 1.4.11 asks 3:1 for graphical objects needed to understand the content, and in a diverging
  bar chart the zero line is the whole frame of reference: without it the reader cannot tell a
  short left bar from a short right one at a glance. The bars themselves are `rx="2"` 10px rounded
  rectangles starting exactly at the line, so there is no gap to help either.
- Fix: take the axis to `#9CA3AF` or the theme divider at 1px (3.0:1 or better), draw it as a
  full-height rule behind all the bars in one SVG rather than once per row, and inset each bar by
  1px from the axis so the line reads continuously down the group.

## Nice to fix

### Numbers are set in proportional figures and jitter when the user ticks a player out
- Where: `ProbabilitySplitBar.js:35,40`; `PlayerImpactPanel.js:52-54`;
  `ModelHonestyPanel.js:18`
- What and why: no `fontVariantNumeric` or `tabular-nums` anywhere in `src` (grep: zero hits).
  The headline percentage is a 34px number that changes every time a checkbox is toggled, so the
  digits visibly reflow; the three right-aligned numeric table columns do not align on the
  decimal point; and the five holdout statistics sit in a row with different glyph widths.
- Fix: add `fontVariantNumeric: 'tabular-nums'` to the theme's `h4`, `h6` and `body2` variants,
  or at minimum to the two headline percentages and the three numeric `TableCell`s.

### "Share of rating" is the column header for a number that is not a share
- Where: `PlayerImpactPanel.js:36` (header), `:54` (`p.contribution.toFixed(2)`),
  `:27` (`rating ${total.toFixed(2)}`), `:79-80` (the explanatory copy)
- What and why: the cell renders `contribution`, an absolute quantity in Game Score per 36 units
  that sums to the team rating chip, not a share or a percentage. A column headed "Share of" next
  to values like 3.42 invites the reader to look for percentages and find none, and the
  explanatory sentence has to do the work the header should be doing.
- Fix: rename the column "Rating points" or "Contribution", and add a sixth column or an inline
  micro-bar showing `contribution / total` as an actual percentage, which is the thing a reader
  wants when scanning for who matters.

### Rows marked out drop to 2.78:1 text contrast
- Where: `PlayerImpactPanel.js:44`
- What and why: `opacity: out ? 0.45 : 1` on the `TableRow`. MUI's default `text.primary` is
  `rgba(0,0,0,0.87)`, so at 0.45 the effective composite over white is about `#9B9B9B`, which
  measures 2.78:1, well under the 4.5:1 that body text needs. The row is still meant to be read
  (the user needs to know who they benched). The same mechanism applies to the whole result block
  at `App.js:84`, where `opacity: 0.55` puts all body text at roughly 3.69:1 during a refetch.
- Fix: for the out state use `opacity: 0.7` plus `textDecoration: 'line-through'` on the name
  cell and a muted row background (`action.hover`), which signals "excluded" more clearly than
  fading and keeps the text legible. For the refetch state raise 0.55 to 0.7 and lean on the
  `LinearProgress` to carry the busy signal.

### The honesty disclaimer is the smallest, faintest text on the page
- Where: `App.js:113-117`
- What and why: "Predictions are probabilistic, not forecasts of certainty ... Nothing here is
  betting advice" is set as `variant="caption"` (12px) in `text.secondary` (about 4.6:1), below a
  divider, at the very bottom. The product's central claim about its own limits is given the
  visual weight of a footnote, which is the one place a reader will not look.
- Fix: promote it to `body2` in `text.primary`, or better, move the one-sentence version into the
  verdict card directly under the tier chip (`ProbabilitySplitBar.js:61-67`) where the
  probability is, and leave only the betting-advice line in the footer.

### Team logo white keylines disappear on the white card
- Where: `TeamPicker.js:22` rendering onto `Paper` at `App.js:61`; 21 of 30 logo SVGs contain a
  `fill:#FFFFFF` rule (for example `public/assets/team_logos/nyk.svg:7`,
  `bos.svg:11`, `atl.svg:7`)
- What and why: NBA club marks are drawn with white keylines and white interior shapes that are
  meant to separate elements against a coloured background. Rendered at 100x100 on a `#FFFFFF`
  card, those strokes vanish and adjacent shapes merge, which is most visible on the busier marks
  (Knicks, Celtics, Pelicans, Raptors). This is an inference from the SVG fill rules rather than
  something I saw rendered.
- Fix: put each logo on a subtle neutral plate (an 8px-radius `grey.50` or `action.hover` square
  with 8px padding) or draw a 1px `divider` ring around the 100x100 box, so white logo elements
  have something to sit against.

### Logos have no normalised optical box
- Where: `public/assets/team_logos/nyk.svg:5` (`viewBox="0 0 512 512"`) against 29 files at
  `viewBox="0 0 400 400"`; `TeamPicker.js:22`
- What and why: the assets are unmodified source files, so each mark fills its own canvas
  differently and `objectFit: 'contain'` scales to whichever dimension is longer. Wide marks
  (Clippers, Nets) will read optically smaller than circular ones (Celtics, Pacers) at the same
  100px box. Inferred from the canvases and the geometry, not measured on screen.
- Fix: normalise all 30 to one canvas with a consistent inner margin (export each at 400x400 with
  the artwork fit to a 340x340 safe area), or set per-logo scale factors in `team_info.json`.

### The product header logo reserves no height
- Where: `App.js:50`
- What and why: `<img src="/assets/logo-nba.svg" alt="" width={54} />` sets width but no height.
  The asset's intrinsic ratio is 51x30 (`public/assets/logo-nba.svg:1`), so the browser can only
  compute the 31.8px height after the SVG loads, which shifts the header on first paint.
- Fix: add `height={32}`, and give the surrounding `Box` a fixed height.

### The team dropdown is text-only
- Where: `TeamPicker.js:36-40`
- What and why: 30 `MenuItem`s of plain full names in a 320px-tall scroll list. The app owns 30
  logos and a colour per team and uses neither in the one place the user actually spends time
  choosing. Scanning an alphabetical text list for "Los Angeles Clippers" versus "Los Angeles
  Lakers" is slower than scanning marks.
- Fix: render each `MenuItem` as a 20px logo plus the name, with the team's resolved colour as a
  3px left bar, and group by conference or division with `ListSubheader`.

## Improvements to existing systems

### Give the split bar the 80% band the spec asked for
- Where: `ProbabilitySplitBar.js:44-59`; specified at `docs/ARCHITECTURE_PLAN.md:308`
- What and why: the build spec describes the verdict as a "split bar with the 80% band and the
  FOLD'S OWN always-home baseline tick drawn on the same axis". The tick shipped; the band did
  not. The notes list "no probability interval" as a known model gap, which is a different
  statement from the UI having dropped a specified visual element: the chart as drawn presents a
  single hard number with no visual uncertainty whatsoever, which is at odds with everything else
  the panel is trying to say.
- Fix: once the backend can supply an interval, render it as a translucent white or ink band
  across the bar from the lower to upper bound with 1px end caps, behind the baseline tick and
  above the fills. Until then, the honest interim is a tick-and-caption pair stating the measured
  calibration error (ECE 0.0148 is already in `meta.holdout`), rendered in the bar's footer
  rather than hidden in the third tab.

### Surface the matchup context the API already returns
- Where: `Back-End/api/app.py:258-266` (record, elo, rest_days, is_back_to_back, last_game_date)
  and `:288-295` (n_rotation, minutes_hhi, talent, availability_share) against `App.js:85-111`,
  which renders none of it
- What and why: the response already carries each team's record, Elo, rest days and
  back-to-back flag, plus rotation shape, and the UI shows none of them. The verdict card is
  therefore two names, two percentages, one bar and one chip, which is thin for the product's
  main screen, and the reader has to take "rest" and "rotation" on faith when the factor bars
  mention them.
- Fix: add a compact context strip under the team names in the verdict card: record, Elo and a
  rest pill per side ("2 days rest" or a `warning` "back-to-back"), set in `body2` with
  `tabular-nums`, team colour only as a 3px left border. This is roughly 25 lines and uses data
  already on the wire.

### Build the depth views the spec listed, and use the colour plus position plus logo rule everywhere
- Where: `docs/ARCHITECTURE_PLAN.md:308` against the shipped `App.js:92-109`
- What and why: the spec called for three folds with the depth fold covering "players, rotation,
  form, head-to-head as lazy tabs" and "inline SVG for all five charts", with "every chart pairs
  it with position and a logo chip". Shipped: three tabs (Why, Players, Model), two SVG charts,
  and no logo chip in any chart (the player panel uses a 12x12 colour square at
  `PlayerImpactPanel.js:25`, the factor bars carry no team mark at all). Three of the five charts
  and the specified mitigation for colour collisions were both dropped silently, which is the
  main reason the colour findings above bite as hard as they do.
- Fix: add the logo chip now, it is cheap: replace the 12x12 swatch with a 20px logo plus a 12x12
  swatch, and put a 16px logo at each end of the factor-bar scale under "favours X / favours Y".
  Then add a rotation view (minutes distribution as a horizontal stacked bar per team, which the
  `minutes_hhi` and `n_rotation` fields already support) and a form view before claiming the
  depth fold is built.

### Ship the "view as table" accessibility relief
- Where: specified at `docs/ARCHITECTURE_PLAN.md:308`; absent from `src` (grep for `Dialog`
  returns zero hits)
- What and why: the spec ends with "Ship the 'view as table' dialog as the accessibility relief".
  It was not built. The `aria-label`s on the two SVGs are good but they give a single summary
  sentence, not the per-factor numbers, so a screen reader user gets the headline and not the
  breakdown, and a colour-vision-deficient user has no fallback when two fills collide.
- Fix: add one `IconButton` per chart that opens a `Dialog` containing the same data as a plain
  MUI `Table` (factor, log-odds, favours), reusing the arrays already in `data.explanation.groups`.
  Roughly 40 lines, no new dependency.

## New things to add

### A calibration curve in the Model tab
- Where: `ModelHonestyPanel.js:31-45`
- What and why: the panel's argument is "this model is honestly calibrated", and it makes that
  argument with five numbers in a row and a paragraph of prose. ECE 0.0148 means nothing to a
  reader. A 10-bin reliability plot (predicted versus observed, with the diagonal) is the single
  most persuasive image this product could show, and it is the obvious third hand-rolled SVG.
- Fix: emit per-bin predicted and observed rates from the evaluation step into the bundle meta,
  expose them in the `/api/model` response, and draw a 240x240 SVG: diagonal reference line,
  10 points sized by bin count, axis labels at 0/50/100%.

### A print or share view
- What and why: someone who uses this to argue with a friend wants to show the verdict, not the
  whole page. There is no print stylesheet and no share affordance.
- Fix: a `@media print` block that hides the tabs and the picker and prints the verdict card plus
  the Why panel, or a small "copy summary" button that puts the two probabilities, the tier and
  the top two factor sentences on the clipboard as plain text.

### A visible "state as of" banner rather than a chip in the third tab
- Where: `ModelHonestyPanel.js:64`
- What and why: the data snapshot date is shown only as a small outlined chip inside the Model
  tab, three clicks from where the user forms a belief. For a prediction product whose snapshot
  ends well before today, the staleness of the underlying state is a first-class fact about the
  answer, not metadata.
- Fix: put a single low-key line under the verdict ("team state as of 2025-12-07"), using the
  `meta.state_as_of` field already returned, and keep the chip where it is.

## Notes for the next review

Things that are cheap to verify next round, in order of how much they tell you:
1. Does `index.js` wrap the app in `ThemeProvider` and `CssBaseline`, is a font package in
   `package.json` dependencies, and are the four hardcoded chart hexes (`#111827`, `#6B7280`,
   `#D1D5DB`, and the pair in `textOn`) gone from the components?
2. Does `public/index.html:27` still say "React App", and is `public/favicon.ico` still 3,870
   bytes?
3. Is there a test that walks all 870 ordered team pairs and asserts both a fill versus fill
   separation threshold and a fill versus surface contrast threshold? If yes, the two headline
   colour findings are closed; if no, assume they are open regardless of what the code looks
   like, because the failure modes are data-dependent and invisible in review.
4. Do Denver, Indiana, Charlotte, Minnesota, New Orleans, Phoenix, Utah and Washington render in
   their own primary navy or purple?
5. Does the baseline tick have a halo stroke, and does the factor chart have a labelled fixed
   scale rather than a per-render local maximum?
6. Count `<svg` occurrences in `Front-End/src`: the spec called for five charts, two exist today.
7. Grep for `prefers-color-scheme` and for any breakpoint object (`xs:`): both return zero hits
   today.

Two caveats for whoever reads this next. First, every contrast and geometry number here is
computed from source values, not observed in a browser; a rendering pass at 375px, 768px and
1440px with a real backend would likely find more layout issues than it would retire, especially
around the verdict header and the two side-by-side player tables. Second, I did not look at the
legal question of shipping 30 club logos plus the NBA logoman mark, which someone should, because
it affects whether the logo-chip recommendations above are even available.

## Independent verification

An independent reviewer re-ran each urgent claim against the code, re-implemented
`matchupColors` verbatim in Node over the shipped `team_info.json`, and probed the live API
through the Flask test client for 40 random matchups. Verdicts below. Nothing else in this
file was altered.

### Claim 1: the colour system throws away 8 of 30 teams' real primary colour

Verdict: Partly (real and exactly as measured, but not urgent).

Evidence. `Front-End/src/lib/teamColors.js:38-41` is `l > 0.85 || l < 0.03`. Re-running the
shipped `pick` chain over all 30 teams in `Front-End/src/data/team_info.json`:

- 9 primaries are rejected by the `l < 0.03` arm, not 8: the 8 the claim names plus Brooklyn
  `#000000`. Contrast against a white card measures 16.14 (CHA, PHX), 15.89 (DEN), 15.79 (MIN,
  NOP), 14.00 (UTA, WAS), 13.53 (IND). The claim's "13.5:1 to 16.1:1" is right.
- 0 primaries are rejected by the `l > 0.85` arm, and no primary is `#FFFFFF`. The claim's
  premise that the lower bound does no contrast work on a light page holds: the UI is light
  only (`Front-End/src/App.css:6` sets `#F3F4F6`, and there is no `createTheme`, no
  `ThemeProvider` and no `prefers-color-scheme` anywhere under `Front-End/src`).
- Every substitution reproduced exactly: CHA to `#00788C`, DEN to `#FEC524`, IND to `#FDBB30`,
  MIN to `#236192`, NOP to `#C8102E`, PHX to `#E56020`, UTA to `#00471B`, WAS to `#E31837`,
  BKN to the neutral `#2563EB` (its secondary `#FFFFFF` is also rejected).

Two things reduce this below urgent. The substituted hex is the team's own official secondary,
not an arbitrary colour, so nothing factually wrong reaches the reader. And colour is never the
only identity channel at any call site: full team names at `ProbabilitySplitBar.js:34` and `:39`,
the home code painted inside the fill at `:55-57`, and a labelled swatch beside the team name at
`PlayerImpactPanel.js:25-26`.

One finding the claim did not make, which supports its direction: the threshold over-rejects
relative to the documented intent. `docs/ARCHITECTURE_PLAN.md:308` scopes the exclusion to
"near-ink and near-surface" and explains it as 11 of 30 teams carrying `#FFFFFF` or `#000000`, and
the comment at `teamColors.js:51` repeats that 11. The actual count of teams carrying `#FFFFFF` or
`#000000` as either brand colour is 8 (atl, bkn, bos, chi, hou, por, sas, tor). So the spec meant
to drop literal black and white, and the implementation drops eight navies as well. Note also the
band is arbitrary at the edge: UTA's substitute `#00471B` passes at luminance 0.046 while IND's
`#002D62` fails at 0.028, and both are very dark.

Corrected severity: should-fix.

### Claim 2: collision guard is byte-equality only, 128 of 870 matchups render two indistinguishable fills

Verdict: Partly (the arithmetic is exact, the consequence is overstated).

Evidence. The guard at `teamColors.js:66-72` is byte equality, confirmed. Running the resolver
over all 870 ordered pairs reproduces the claim's numbers to the unit: 128 pairs, 69 distinct
matchups, below 1.3:1 and under 120 RGB units. Every named pair checks out: OKC `#007AC1` vs ORL
`#0077C0` at 3 units and 1.03:1; LAL `#552583` vs SAC `#5A2D81` at 10 units; DEN `#FEC524` vs IND
`#FDBB30` at 16 units; `#C8102E` vs `#CE1141` at 20 units across 18 ordered pairs, which is the
nine matchups claimed; CLE `#860038` vs MIA `#98002E` at 21 units; and PHX `#E56020` against the
away neutral `#EA580C` at 22 units and 1.02:1, so the fallback itself does collide. No stroke or
separator exists at the fill boundary (`ProbabilitySplitBar.js:47-48`, both rects, no `stroke`).

Two of the claim's supporting premises are wrong, and they are what made it urgent. First, "the
fill boundary is the only encoding of the proportion" is false: both probabilities are printed
directly above the bar at `variant="h4"` with `fontWeight: 700` (`ProbabilitySplitBar.js:35` and
`:40`), and the svg carries an `aria-label` with both at `:46`. A reader of a one-block bar still
has the numbers in the largest type on the card. Second, "the comment at teamColors.js:48-56
asserts this case is handled" does not survive reading it: the comment scopes itself to teams that
share a byte-identical primary, which is exactly what the guard catches, and it then says plainly
that colour is therefore never the only channel. I verified the guard does what it claims: 0 of
870 pairs end with identical fills. In the other two colour consumers the collision costs nothing,
because direction is encoded by side of the centre line at `KeyFactorsPanel.js:48-56` and the
swatch is adjacent to its label at `PlayerImpactPanel.js:25-26`.

Corrected severity: should-fix. The split-bar separator is the cheap half of the proposed fix and
is worth doing on its own.

### Claim 3: the baseline tick drops below 3:1 against its own bar for 10 of 30 teams

Verdict: Partly (geometry and the serious cases confirmed, the count is off by one and "usually"
is close to a coin flip).

Evidence. `ProbabilitySplitBar.js:50-51` hardcodes `stroke="#111827"` from `y1="2"` to `y2="38"`;
the bar at `:47-48` is `y="8" height="24"`, so the crossing segment is 24px with 6px stubs that
sit on the white card at 17.74:1. Contrast of `#111827` against each team's resolved home fill:
MIL and UTA `#00471B` 1.62, LAL 1.67, CLE 1.75, SAC 1.80, GSW 1.86, MIA 2.01, DAL 2.21, MIN 2.70.
That is 9 teams under 3:1 and 6 under 2:1, not 10 and 6. The claim's own tenth entry, DET, LAC and
NOP at `#C8102E`, measures 3.02:1, which is above the threshold it was filed under. The 6 under
2:1 matches exactly, and those cases are genuinely close to invisible.

The "it is usually inside the dark home fill" step is weaker than stated. The tick sits at
`meta.baseline_always_home`, which the API returns as 0.553, so the tick falls in the home fill
only when the prediction exceeds the base rate: 23 of 40 randomly sampled matchups through the
test client, or 57.5 percent. When it falls on the away side the same colour set applies, so the
defect is roughly symmetric rather than avoided. Information is not lost either way: the baseline
value is printed as text immediately below at `:52-54`. What is lost is the visual comparison,
which the component's own doc comment at `:12-20` calls out as the tick's purpose, and WCAG 1.4.11
asks 3:1 of a graphical object that is essential to understanding. The 9px caption and the
hardcoded `#6B7280` are real and worth fixing with it.

Corrected severity: should-fix.

### Claim 4: log-odds bars use a per-render local maximum with a 0.01 floor and no visible scale

Verdict: Partly (the central defect is confirmed and is worse than the claim shows; the 0.01
floor sub-claim is refuted).

Evidence. `KeyFactorsPanel.js:16` is `Math.max(...groups.map(g => Math.abs(g.logodds)), 0.01)` and
`:34` is `(Math.abs(g.logodds) / max) * 48`. The only marks in the svg at `:46-57` are a centre
line and the rect: no axis, no tick, no scale label, confirmed. Groups arrive pre-sorted by
descending absolute value (`Back-End/nba/explain/contributions.py:81-83`), so the first bar is
always exactly 48 percent wide.

I probed 40 random matchups through the Flask test client. The top group's absolute log-odds ranges
from 0.0573 (DET vs BOS) to 1.2910, a 22x spread, and all of them render an identical longest bar.
So the incomparability is not hypothetical: a 1.4 percentage point factor and a factor nine times
larger paint the same pixel length. Changing the away team is the app's primary interaction and
`App.js:26` recomputes on the code change with a single prediction on screen, so a user flips
between matchups and the scale silently moves under them.

The floor sub-claim does not hold. In 0 of 40 renders was the top group below 0.01, and the
smallest top group observed was 0.0573, so `0.01` never binds and is a dead divide-by-zero guard.
The claimed mechanism, amplifying a trivial factor to full width in a genuinely flat matchup, does
happen, but through the per-render maximum, not the floor. The "quiet channel" framing is also
softer than stated: the exact value sits in the same flex row as the label at `:38-45`, right
aligned, and is repeated in the `aria-label` at `:47`, so no false number reaches the reader.

This is the closest of the four to urgent, because the copy at `:22` says each bar is that
factor's exact contribution and the bar encodes only a within-render ratio. A fixed domain with
one labelled scale is the right fix and it is cheap.

Corrected severity: should-fix.

### Summary

None of the four survives as urgent. All four are real, and claims 1, 2 and 3 are numerically
accurate to within one team count. The urgency in each rested on a premise that reading the call
sites breaks: the proportion and the exact contribution are printed in large type next to every
chart, and the resolver's own comment does not overclaim what the guard does. Claim 4 is the one
to fix first, then the split-bar separator from claim 2, then the tick halo from claim 3, then the
luminance threshold from claim 1.
