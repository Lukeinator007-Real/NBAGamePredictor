# Visual and GUI design review, round 2, NBA Game Predictor (commit e7412c2)

Reviewer: 10-visual-design. Date: 2026-11-19. Round 1 was 2026-11-17 on commit 4be4a16.
Lens: visual craft, typography, layout, chart design, colour system, finish.

Method note, and it is different from last time. Round 1 was a pure static read and every
geometric claim in it was arithmetic over source values. This round I built the app
(`CI=true npx react-scripts build`, compiled clean), copied the output to a scratch directory,
injected a `window.fetch` shim serving ten real `/api/predict` payloads plus the real
`/api/model` and `/api/coverage` bodies captured through the Flask test client, served it on
localhost and looked at it. Nothing in the repository was modified. So the numbers below are a
mix of three kinds, and each finding says which: measured in the browser via `getBBox` and
`getBoundingClientRect`, computed from source values with the WCAG formula, or read off a
screenshot. I also ran the front-end suite: 18 files, 224 tests, all passing.

## Grade: 6.5/10 (round 1: 5.5)

Up one point, and the reason is narrow: the colour and token system that did not exist in round
1 now exists, is coherent, and is held in place by a test that recomputes every contrast ratio
in both themes on every run (`Front-End/src/__tests__/theme.test.js:55-162`,
`Front-End/src/lib/__tests__/teamColors.test.js:23-100`, which really does walk all 870 ordered
pairs). The two charts that carry the product's argument both got the specific fixes I asked
for: the baseline tick is a provably visible haloed pair (`ProbabilitySplitBar.js:181-191`) and
the factor bars have a fixed, labelled domain (`KeyFactorsPanel.js:26,70-71,151-173`). The app
has a name, a description, a theme-color per scheme and its own mark. A third chart, the
reliability curve, shipped and is the best-made drawing in the product. That is the "finish is
4-grade" half of my round 1 verdict substantially answered.

It is not a 7.5, and the reason is that nobody rendered this. Five of the findings below are
things that are invisible in a diff and obvious in ten minutes with a browser open:

- the Out checkbox column, the only interactive control the product has, is clipped out of view
  on both rotation tables at any window between roughly 824 and 1091 CSS px, measured
  (`PlayerImpactPanel.js:110-174`);
- a team is one colour in the picker and a different colour in the chart for 9 of the 30 teams,
  and for Utah against Milwaukee the two teams' colours swap places between the picker and the
  bar (`TeamPicker.js:23` against `App.js:109-112`);
- the phone layout of the picker row wraps into a shape nobody intended, with "vs" beside the
  home team and the away team alone on the next line (`App.js:221-232`);
- the baseline caption inside the verdict bar is clipped by 2.2 user units because its glyph box
  runs to y 46.2 inside a 44-tall SVG, measured (`ProbabilitySplitBar.js:174,187`);
- the new fixed domain is plus or minus 1.0 log-odds while the median group contribution over 60
  sampled matchups is 0.076, so the typical factor bar is 3.6 percent of the half-width and the
  chart is 90 percent empty space (`KeyFactorsPanel.js:26`).

It is not a 6.0 because none of those is a wrong number reaching the reader, the honesty writing
is better than it was, and the system underneath is genuinely sound now. It is not a 7.0 because
a product whose headline feature cannot be found on a 1024px laptop is not "solid with minor
issues".

Effort did not enter this. Four of the six items above were introduced or left by the same four
batches that fixed the rest.

### What would raise this by 1 point (to 7.5)
- Stop the rotation tables clipping their Out column. Give the `Side` wrapper
  `flexBasis: { xs: '100%', lg: 'calc(50% - 16px)' }` so the two sides stack until there is
  genuinely room for both, or drop the `GS/36` column to a sub-line and let the table fit.
- One colour per team. Resolve the picker plate through `matchupColors` (or at minimum through
  the same `isNearInk` chain) instead of `team.primary_color`, so the picker, the bar, the code
  chip and the factor bars never disagree.
- Fix the phone picker row: give each `TeamPicker` wrapper `flexBasis: { xs: '100%', sm: 'auto' }`
  so the two sides stack cleanly with "vs" between them.
- Take the verdict SVG to `height="48"` (or move the caption out of the SVG into a `Typography`
  under it) so the baseline caption is not clipped.
- Narrow the factor domain to plus or minus 0.5 log-odds. Measured: that clips 6.9 percent of
  group values, the overflow caret is already built (`KeyFactorsPanel.js:232-243`), and every
  typical bar doubles in length.

### What would raise this by 3 points (to 9.5)
- Everything above, plus: give the `TeamCode` chip the same 1px `chart.outline` stroke every
  other filled shape in the app gets, because 11 of 30 plates measure under 3:1 against the dark
  card and 3 of 30 under 3:1 against the light one, and the project's own rule at
  `teamColors.js:208-212` says every filled shape carries that outline.
- Distinguish the split separator from the baseline tick. They are currently the same haloed
  pair, same width, 3 units different in height, one dashed, and only one of the two is labelled
  (`ProbabilitySplitBar.js:181-200`).
- Edit the verdict card down. It is now five to seven consecutive `body2` paragraphs at one
  weight, and the baseline figure is stated three separate times in the same card.
- Drop `isNearInk`'s `l < 0.03` arm to `l < 0.004`. It still substitutes 9 of 30 teams' real
  primaries on a page where those navies measure 13.5:1 to 16.1:1.
- Fix the two label collisions in the reliability curve: the smallest bin's count renders inside
  the x-axis tick-label band, and the axis title's box runs 0.5 units past the viewBox.
- A print stylesheet, a rotation view, and a minimum 24x24 target on the `Explain` controls,
  which measure 20px tall.

## Round 1 findings, re-checked

Where the round 1 "Independent verification" section narrowed a claim, I re-checked the narrowed
version, as instructed.

### Urgent (all four were corrected to should-fix by the skeptic)

| Finding | Verdict | Evidence |
| --- | --- | --- |
| 1. `isNearInk`'s `l < 0.03` throws away real primaries (narrowed: 9 teams, not 8; severity should-fix) | **Open** | `teamColors.js:58-61` is still `l > 0.85 \|\| l < 0.03`. `team_info.json` colours are byte-identical to round 1 (the diff only removed the `logo` field). I re-ran the shipped `pick` chain: the same 9 teams are substituted, BKN to `#2563EB`, CHA to `#00788C`, DEN to `#FEC524`, IND to `#FDBB30`, MIN to `#236192`, NOP to `#C8102E`, PHX to `#E56020`, UTA to `#00471B`, WAS to `#E31837`. Zero primaries are rejected by the upper arm. Now worse in consequence, see Regression 2. |
| 2. Collision guard is byte-equality only (narrowed: real, consequence overstated) | **Partly** | `teamColors.js:214-231` now measures `contrastRatio(home, away) <= 1.1` and falls through to neutrals. Over all 870 ordered pairs: 0 identical, 0 at or under 1.1. But 87 pairs are still under 1.2:1 and 198 under 1.3:1; the code accepts this deliberately (`teamColors.js:196-200`) and pays for it with a haloed separator at `ProbabilitySplitBar.js:197-200` and both team codes at `:134,154`. I rendered `min` against `okc` (1.43:1): the bar is one continuous blue block and the separator is the only thing marking the split, which is exactly what the comment claims and it does work. Fixed in mechanism, open in outcome. The 870-pair test asked for in my round 1 note 3 exists (`lib/__tests__/teamColors.test.js:85-100`). |
| 3. Baseline tick drops below 3:1 on its own fill (narrowed: 9 teams, not 10) | **Fixed** | `ProbabilitySplitBar.js:181-191` draws a 5px `HALO_UNDER` white stroke then a 2px `HALO_OVER` ink dashed stroke. I recomputed the proof: for all 30 resolved fills, the better of the two clears 3:1, worst case Atlanta at 4.34:1. Asserted in `theme.test.js:115-124`. The 9px caption is now `0.7em` (11.2px measured) in `ink.mutedInk` (7.4:1 light). The caption has a new defect, see Regression 4. |
| 4. Log-odds bars normalised to a per-render local maximum, no scale (narrowed: the 0.01 floor sub-claim refuted) | **Fixed, then over-corrected** | `KeyFactorsPanel.js:26` sets `DOMAIN = 1.0`, `:189` clamps to it, `:151-173` draws a labelled scale once at ticks -1, -0.5, 0, +0.5, +1 with "favours X / favours Y" captions, and `:232-243` draws a caret past the end. The local maximum is gone. The new domain is too wide, see "Should fix". |

### Should fix

| Finding | Verdict | Evidence |
| --- | --- | --- |
| Ships as "React App" everywhere | **Mostly fixed** | `public/index.html:15` is `<title>NBA Game Predictor</title>`, `:10-13` a real description, `:8-9` a `theme-color` per scheme, `:5` an SVG icon at `/assets/app-mark.svg`. `manifest.json:2-4` names the product. `App.test.js` no longer asserts `/learn react/i` and 224 front-end tests pass. Residue: `public/favicon.ico` is still the 3,870-byte CRA React atom and still served at `/favicon.ico`, which is what Safari before 16.4 and anything without SVG-favicon support will use; `public/logo192.png`, `public/logo512.png` and `src/logo.svg` are unreferenced CRA leftovers (grep for all four across `src` and `public` returns zero references). |
| No theme, no type scale, no loaded font | **Fixed** | `src/theme.js` is a real token layer: `buildTheme(mode)` with surfaces, text, divider, primary, `MuiCssBaseline` carrying the page colour, and `CHART_INK` for the SVG inks that `sx` cannot reach. `App.js:195-196` wraps in `ThemeProvider` plus `CssBaseline` (not `index.js`, which is fine). The font question was resolved the other way and correctly: `theme.js:40-43` sets `typography.fontFamily` to the same system stack `index.css` puts on `body`, so MUI no longer asks for a Roboto nobody loaded. Zero hardcoded chart hexes remain in the components, confirmed by reading all three chart files. |
| No dark mode at all | **Fixed** | `App.js:102-103` drives `buildTheme` from `useMediaQuery('(prefers-color-scheme: dark)')`; `App.css:10-20` carries the same query for the pre-mount background and the focus ring. I rendered both. `theme.js:48-110` documents every token's measured ratio and `theme.test.js:55-94` recomputes them. One real gap remains, see "Should fix: the team code chip". |
| No responsive work; `minWidth: 300` forces horizontal scroll | **Partly** | (a) Fixed: `PlayerImpactPanel.js:48,65` is now `flex: '1 1 340px', minWidth: 0`. (b) Open in substance: `ProbabilitySplitBar.js:115-116` still has no `flexDirection` breakpoint and no responsive variants, though changing `alignItems` to `flex-start` removed the ragged-baseline problem; at 375px I rendered "Minnesota Timberwolves" against "Oklahoma City Thunder" and it holds up, so the predicted damage did not materialise. (c) Attempted and ineffective: `TeamPicker.js:55` sets `width: { xs: '100%', sm: 240 }` on the `FormControl`, but its parent is a shrink-to-fit flex item, so 100 percent resolves to the Select's natural width and the row wraps wrong. See Regression 3. Two breakpoint objects exist in all of `src`. |
| First fetch has no skeleton | **Fixed** | `App.js:273-280` renders a fixed-height `Paper` with a 40px text skeleton, a 44px rectangular skeleton at the bar's exact height and two text rows, gated on `!data && !error && loading`, so it shows on a cold load only. |
| `textOn` picks the losing colour for one team, under 4.5:1 for three | **Fixed, and better than I asked** | `teamColors.js:84-86` now compares the two computed ratios instead of thresholding luminance, and `:147-171` adds `onFillLabel`, which darkens the brand colour on a light page or lightens it on a dark one until the pair provably clears 4.5:1. I recomputed all 30 teams on both surfaces: minimum text contrast 4.54:1 (Memphis), with Atlanta and Portland correctly deriving a plate. |
| Split bar labels home inside the bar, away not at all | **Fixed** | The codes left the bar entirely. `ProbabilitySplitBar.js:36-51` renders a `TeamCode` chip per side, both at `:134` and `:154`, each coloured by `onFillLabel` against the card. The overflow case I could not demonstrate in round 1 is gone by construction. |
| Diverging chart's zero axis effectively invisible at 1.47:1 | **Partly** | `KeyFactorsPanel.js:48,212` now uses `ink.axis` (`#6B7280`, 4.8:1 light; `#A6ADBB`, 7.6:1 dark). But I asked for one full-height rule behind all bars and it is still drawn per row, from y 0 to 16, with the bar occupying y 3 to 13 and carrying a 1px `ink.outline` stroke that is painted over it. Measured in the browser: every row's zero line sits at x 504.4 and every bar's edge sits at 504.4, so the line survives only as a 3px stub above and below each bar, with a 20px gap between rows. There is no continuous zero reference under the scale header. |

### Nice to fix

| Finding | Verdict | Evidence |
| --- | --- | --- |
| Proportional figures jitter | **Fixed** | `theme.js:134-141` puts `fontVariantNumeric: 'tabular-nums'` on `h4` and `h6`, and 16 further explicit uses across the components, including every numeric `TableCell` in `PlayerImpactPanel.js:152-160`, `ReliabilityCurve.js:287-296` and `TrackRecordPanel.js:157-166`. |
| "Share of rating" heads a number that is not a share | **Fixed** | `PlayerImpactPanel.js:120` is now `Rating points`, and `:201-212` explains it. The sixth column showing `contribution / total` as a percentage was not added; the `:176-182` "Partial" caption now does that job in words instead, which is an acceptable substitute. |
| Rows marked out drop to 2.78:1 | **Fixed** | `PlayerImpactPanel.js:132-134` replaced `opacity: 0.45` with `bgcolor: 'action.hover'` plus `textDecoration: line-through`, exactly the fix proposed. `App.js:287` raised the refetch dim from 0.55 to 0.7 with the reason in the comment. |
| Honesty disclaimer is the smallest, faintest text | **Fixed** | `App.js:333-336` is `body2` in `text.primary`, and `WhatThisIs.js:31-54` puts a fuller version in an `Alert` above the picker, where it is on screen before any number exists. |
| Logo white keylines disappear on the white card | **Obsolete** | All 30 logos and the wordmark were deleted (`git show --stat 0754e3d`). `public/assets` now holds one file, `app-mark.svg`. |
| Logos have no normalised optical box | **Obsolete** | Same. |
| Product header logo reserves no height | **Fixed** | `App.js:200` is `width={54} height={54}` on a 64x64 viewBox asset, so the box is reserved before load. |
| Team dropdown is text-only | **Open** | `TeamPicker.js:66-70` is still 30 plain `MenuItem`s of full names. The logos are gone, but the resolved colour is still available and still unused in the one list the user actually reads. |

### Improvements to existing systems

| Finding | Verdict | Evidence |
| --- | --- | --- |
| Give the split bar the 80 percent band the spec asked for | **Answered with a measured refusal, which I accept** | `BucketCheck.js:236-291` ships the descriptive alternative instead, and the coverage artifact I pulled from `/api/coverage` records leave-one-season-out coverage of 0.857 against a nominal 0.95. Refusing to draw a band you cannot back is the right call and the copy at `:284-288` says so plainly. |
| Surface the matchup context the API already returns | **Partly** | `ProbabilitySplitBar.js:108-111,128-132,148-152` now shows each team's record, and `:160-171` shows the game date and the state date with a stale warning. Elo, rest days and the back-to-back flag are still not in the verdict card; rest reaches the reader only as a factor sentence in the Why tab. |
| Build the depth views, and use colour plus position plus logo everywhere | **Partly** | Three chart types exist (split bar, factor bars, reliability curve) against the spec's five; rotation and form views are still not built. The logo-chip half is obsolete. The player panel's identity cue is still a bare 12x12 swatch at `PlayerImpactPanel.js:67` with no code beside it, which is now the only place colour is unaccompanied by its three-letter code. |
| Ship the "view as table" accessibility relief | **Fixed** | `KeyFactorsPanel.js:111-146` and `ReliabilityCurve.js:263-300` each have a "Show as table" toggle rendering the same data as a real `Table` with `aria-label`. Implemented as an inline toggle rather than a `Dialog`, which is better. |

### New things to add

| Finding | Verdict | Evidence |
| --- | --- | --- |
| A calibration curve in the Model tab | **Fixed, and done well** | `ReliabilityCurve.js:221-379`: dashed reference diagonal, dots sized by bin count, Wilson intervals, counts printed beside each dot, a thin-bin rule, full `aria-label`, and a table toggle. Two small label collisions, see "Nice to fix". |
| A print or share view | **Half fixed** | `CopySummaryButton.js` ships the share half, including the clipboard-refused fallback. Grep for `@media print` across `src` returns zero hits. |
| A visible "state as of" banner rather than a chip in the third tab | **Fixed** | `ProbabilitySplitBar.js:160-171` renders it under the names, and escalates to `ink.caution` at 600 weight past `STALE_AFTER_DAYS`. I rendered it: "Team and roster data is from Dec 7, 2025, 345 days ago." The chip is still in the third tab too, as proposed. |

## Regressions

These are the most valuable part of this round. All five were introduced or left by the four
batches, and all five are visible only when the app is rendered.

### R1. The Out checkbox column is clipped off both rotation tables at common desktop widths

- Where: `Front-End/src/components/PlayerImpactPanel.js:110-174` (the `overflowX: 'auto'`
  wrapper and the five-column table), sized by `:48,65` (`flex: '1 1 340px'`) inside
  `:213` (`display: flex, gap: 4, flexWrap: 'wrap'`).
- What and why: measured in the browser at a 1024px window, each wrapper has
  `clientWidth 440` and `scrollWidth 474`, so each table overflows its box by 34px, which is
  exactly the Out column. The overlay scrollbar leaves no visible cue, and the header renders as
  a truncated glyph. Working the arithmetic out: the table's natural width is 473.6px per side,
  the two sides need `2 x 473.6 + 32 = 979.2` of content, and the content width is roughly
  `window - 112`, so the Out column is clipped on every window narrower than about 1091 CSS px.
  They wrap and become full width (and visible again) only below about 824px. So the whole band
  from roughly 824 to 1091 CSS px, which is a non-maximised laptop window, a tablet in
  landscape, or a browser beside an editor, hides the product's only interactive control. The
  panel's own documentation at `:12-40` is three paragraphs about not letting an override become
  unreachable; it is unreachable.
- I am being careful here: round 1 had the same flex basis and a wider `Share of rating` header,
  so this probably existed then too and my static pass missed it. I did not render round 1, so I
  file it as a regression against my own round 1 report rather than against the code.
- Fix: `flexBasis: { xs: '100%', lg: 'calc(50% - 16px)' }` on the `Side` wrapper so the two
  tables stack until there is genuinely room, and either drop `GS/36` into a secondary line
  under the player name or move Out to the first column where it is never the one that clips.

### R2. A team is one colour in the picker and another in every chart, and for one matchup the two teams' colours swap

- Where: `Front-End/src/components/TeamPicker.js:23` uses `team.primary_color` raw;
  `Front-End/src/App.js:109-112` resolves chart colours through `matchupColors`
  (`lib/teamColors.js:216-231`), which substitutes 9 of 30 primaries and applies a collision
  guard the picker knows nothing about.
- What and why: the logos were deliberately removed, so colour plus the three-letter code is now
  the entire identity system. It contradicts itself. Rendered and confirmed:
  Denver's picker disc is navy `#0E2240` while its bar, its code chip and its factor bars are
  yellow `#FEC524`. Denver against Indiana puts two near-identical navy discs in the picker
  (`#0E2240` and `#002D62`) above a bar of yellow against orange, so the one place the two teams
  look alike is the place they are chosen. Worst case, Utah at home to Milwaukee: Utah's disc is
  navy `#002B5C` and its bar is green `#00471B`; Milwaukee's disc is green `#00471B` and its bar
  is the neutral orange `#EA580C`, because the guard fired on the two identical greens. The green
  that identifies Milwaukee in the picker identifies Utah in the chart 150px below it.
- Fix: resolve the picker plate from the same source as the charts. Lift `matchupColors` to the
  app and pass the resolved fill down to `TeamPicker`, or at minimum run the picker's colour
  through the same `pick` chain so the substitutions agree. The guard's neutral fallback also
  needs to reach the picker, or the two discs will keep colliding where the bar does not.

### R3. The phone picker row wraps into a shape nobody designed

- Where: `Front-End/src/App.js:221-232` (`justifyContent: center`, `flexWrap: 'wrap'`,
  `gap: { xs: 2, sm: 4 }`) with `Front-End/src/components/TeamPicker.js:55`
  (`width: { xs: '100%', sm: 240 }` on the `FormControl`).
- What and why: the `xs: '100%'` was added to fix my round 1 finding (c), and it does not work,
  because the `FormControl`'s parent is the `TeamPicker`'s own `Box`, a shrink-to-fit flex item,
  not the row. So 100 percent resolves to the Select's natural width and nothing becomes full
  width. Rendered at 375x812: the home picker and the "vs" plus Swap column sit on line one, the
  away picker wraps alone onto line two offset to the right, the two 100px discs are not aligned
  with each other, and "vs" points at the home team rather than between the two. The first
  screenful on a phone is the "What this is" alert plus two discs; no prediction is above the
  fold.
- Fix: put the breakpoint on the flex item, not its child:
  `flexBasis: { xs: '100%', sm: 'auto' }` on the `TeamPicker` wrapper `Box` at `TeamPicker.js:26`,
  and the same on the vs/Swap column, so the three children stack in order on a phone. Shrink the
  disc to `{ xs: 72, sm: 100 }` while you are there.

### R4. The baseline caption is clipped inside the verdict SVG

- Where: `Front-End/src/components/ProbabilitySplitBar.js:174` (`height="44"`) and `:187`
  (`<text ... y="43" fontSize="0.7em">`).
- What and why: measured in the browser, the caption's glyph box is `y 31` to `y 46.2` at a
  computed 11.2px font size, inside an SVG 44 units tall whose computed `overflow` is `hidden`.
  The bottom 2.2 units are cut, which removes the descender of the "p" in "home-court" and
  shaves the baseline of every glyph; the top of the box also overlaps the bar rect (y 8 to 32)
  by one unit. Visible in both themes and at both widths I tested. This caption did not exist in
  round 1; it was added with the halo fix.
- Fix: `height="52"` on the SVG and `y="46"` on the text, or better, take the caption out of the
  SVG entirely and render it as a `Typography` positioned under the bar, which also lets it
  inherit the type scale instead of an `em` of an inherited 16px.

### R5. The split separator and the baseline tick are the same mark, and only one of them is labelled

- Where: `Front-End/src/components/ProbabilitySplitBar.js:181-191` (baseline) and `:197-200`
  (separator).
- What and why: both are a 5px `HALO_UNDER` under-stroke plus a 2px `HALO_OVER` over-stroke.
  They differ only in a `strokeDasharray="3 2"` and three units of height. Rendered at 375px on
  Boston against Denver the two marks are 17px apart and read as one double tick; the caption
  "home-court baseline 55.3%" is centred under the right-hand one, which invites the reader to
  take the left-hand mark, the actual prediction, as part of the same annotation. In round 1
  there was only one mark on the bar, so the ambiguity is new. The product's single most
  important comparison is "where the prediction sits against the baseline", and the two things
  being compared now look identical.
- Fix: make them different objects. The split is a hard edge, so draw it as a 2px `HALO_UNDER`
  gap plus the fills meeting (no over-stroke), and keep the dashed haloed line for the baseline
  alone. Or label both, with the prediction's percentage above its own mark.

## What I looked at

Read in full: `Front-End/src/App.js`, `App.css`, `index.js`, `index.css`, `theme.js`,
`components/TeamPicker.js`, `ProbabilitySplitBar.js`, `KeyFactorsPanel.js`,
`PlayerImpactPanel.js`, `ModelHonestyPanel.js`, `ReliabilityCurve.js`, `TrackRecordPanel.js`,
`BucketCheck.js`, `WhatThisIs.js`, `CopySummaryButton.js`, `Explain.js`, `ErrorBoundary.js`,
`lib/teamColors.js`, `hooks/usePrediction.js`, `hooks/useModelInfo.js`,
`src/data/team_info.json` (all 30 teams), `public/index.html`, `public/manifest.json`,
`public/assets/app-mark.svg`, `package.json`, `src/__tests__/theme.test.js`,
`src/lib/__tests__/teamColors.test.js`, and `src/lib/samplePrediction.js`. Diffed the whole
`Front-End` tree between 4be4a16 and e7412c2.

Computed: the resolver and both contrast tests over all 30 teams and all 870 ordered pairs, on
both the light card `#FFFFFF` and the dark card `#171C24`; `onFillLabel`'s output for all 30
teams on both surfaces; the halo proof.

Rendered and measured: ten real matchups (`bos/den`, `min/okc`, `den/ind`, `uta/mil`,
`okc/orl`, `chi/nyk`, `por/nop`, `sas/bos`, `was/bos`, `det/bos`) at 1024x800, 1280x800 and
375x812, in both colour schemes, across all three tabs plus the empty state, with `getBBox` and
`getBoundingClientRect` readings for every claim above that carries a number in pixels.

Measured through the Flask test client: `/api/model`, `/api/coverage`, and the absolute
log-odds distribution of every factor group over 60 random matchups (360 values).

Deliberately not covered: model quality, API correctness, Python, performance, bundle size.

## Strengths

### The colour system is now a system, and it is proved rather than asserted
- Where: `lib/teamColors.js:84-171`, `theme.js:1-162`, `__tests__/theme.test.js:55-162`,
  `lib/__tests__/teamColors.test.js:23-100`
- What and why: every label on a team fill provably clears 4.5:1 in both themes, by walking the
  brand colour towards black on a light page and towards white on a dark one rather than
  stroking the text and calling it done (`teamColors.js:121-146` explains exactly why the stroke
  was rejected, and it is right). The halo pair is proved sufficient against any fill. The
  870-pair test I asked for in round 1 note 3 exists and runs. This is the single biggest change
  in the product and it is the right kind of change.

### The baseline tick survived its fix
- Where: `ProbabilitySplitBar.js:181-191`
- What and why: the fix is the one I proposed and the arithmetic holds: for the under-stroke to
  miss 3:1 the fill's luminance must exceed 0.3, and for the over-stroke to miss it the luminance
  must be under 0.128, so at least one always clears. I rendered it on Milwaukee's `#00471B` and
  on Denver's `#FEC524`, the two ends of the range, and it reads in both.

### The reliability curve is the best drawing in the product
- Where: `ReliabilityCurve.js:303-355`
- What and why: dashed diagonal reference, dots area-coded by bin count with the count also
  printed, Wilson intervals so a 5-game bin visibly says "do not read this", every colour from
  the palette rather than a literal, a full spoken summary, and a table toggle. It makes the
  calibration claim checkable, which is what the panel exists for.

### The outline rule rescues the three near-white fills
- Where: `ProbabilitySplitBar.js:203-204`, `KeyFactorsPanel.js:219-228`, reasoned at
  `teamColors.js:202-212`
- What and why: Denver `#FEC524` at 1.59:1, Indiana `#FDBB30` at 1.70:1 and San Antonio
  `#C4CED4` at 1.60:1 cannot hold a silhouette on a white card. Rendering Denver at home, the
  bar reads as a bar because of the 1px `chart.outline` rect. Deciding that a team keeps its own
  colour in both themes and paying for it with a proved outline is a real design decision,
  argued in the code, and it works.

### The honesty copy got better and moved to where it is read
- Where: `WhatThisIs.js:31-54`, `ProbabilitySplitBar.js:24-25,220-222`,
  `TrackRecordPanel.js:83-106`, `BucketCheck.js:284-288`
- What and why: "No injury or lineup news is in this" now sits directly under the number it
  qualifies, in bold, rather than three clicks away. The backtest panel leads with a titled
  warning that it is not a live record. The bucket note explicitly says it is not a range for
  tonight. A product that refused to ship an interval it could not back, and then wrote the
  substitute carefully, has earned something.

## Urgent (fix now)

### Regression R1: the Out column is clipped
See Regressions. Highest priority in the report: a feature nobody can find is worse than a
feature that does not exist, because the explanatory paragraph at `PlayerImpactPanel.js:208-211`
tells the reader to use a control they cannot see.

### Regression R2: the picker colour contradicts the chart colour
See Regressions. Second priority, because colour is now the whole identity system and the
Utah-Milwaukee case does not merely confuse, it transfers one team's colour to the other.

## Should fix

### The factor chart's new fixed domain is roughly ten times too wide for the data
- Where: `KeyFactorsPanel.js:26` (`const DOMAIN = 1.0`), `:189`, `:27` (`HALF_WIDTH = 48`)
- What and why: I probed 60 random matchups through the Flask test client, 360 group values.
  Median absolute contribution 0.076, p90 0.453, p99 0.766, maximum 1.167; only 0.28 percent of
  values exceed 1.0. At `DOMAIN = 1.0` the median bar is 3.6 percent of the half-width, which on
  the 911px panel I rendered is 16px, and I measured the six bars in the Boston-Denver matchup at
  77, 43, 40, 29, 20 and 18px inside a chart 911px wide. Roughly 90 percent of the chart's ink
  area is permanently empty, and the differences between factors, which is the whole point of a
  diverging bar chart, are compressed into a 150px strip around the axis. Round 1's defect was
  that length encoded nothing stable; the fix made length stable and nearly invisible.
- Fix: `DOMAIN = 0.5`. Measured, that clips 6.9 percent of group values, the overflow caret at
  `:232-243` and the exact printed number at `:205-209` already handle a clipped bar honestly,
  and every typical bar doubles. Change the tick set to -0.5, -0.25, 0, +0.25, +0.5 to match.

### The team code chip is the one filled shape in the app with no outline
- Where: `ProbabilitySplitBar.js:36-51` (the `TeamCode` `Box`, `bgcolor: bg`, no border),
  against the rule the project states for itself at `teamColors.js:208-212`
- What and why: `onFillLabel` guarantees the text clears 4.5:1 against the plate, and
  `theme.test.js:126-139` asserts that. Nothing asserts the plate clears anything against the
  card, and `theme.test.js:140-153` checks it for exactly one derived case. I computed it for all
  30: on the dark card, 11 plates fall under 3:1, worst Milwaukee and Utah `#00471B` at 1.56:1,
  then LAL 1.61, CLE 1.69, SAC 1.73, GSW 1.79, MIA 1.93, DAL 2.13, MIN 2.60, and DET, LAC and NOP
  at 2.91. On the light card, Denver 1.59, San Antonio 1.60 and Indiana 1.70. The chip then
  reads as floating text with no visible plate, which removes the colour channel from the one
  element whose job is to carry it. Rendered Utah at home in dark mode and the "UTA" chip is a
  faint green smear.
- Fix: add `border: '1px solid'` with `borderColor: chartInk(mode).outline` to the `TeamCode`
  `Box`. Same argument as the bar rects, same token, three lines. Then extend
  `theme.test.js:126-139` to assert `contrastRatio(bg, paper) >= MIN_OBJECT_CONTRAST || the chip
  has an outline`, so the rule is held rather than remembered.

### The verdict card is now a wall of undifferentiated body text, and says the baseline three times
- Where: `ProbabilitySplitBar.js:208-273` plus `BucketCheck.js:275-289` plus
  `CopySummaryButton.js:214-251`, all inside the one `Paper` at `App.js:293-297`
- What and why: rendered at 800px, the card below the bar is a chip row then five to seven
  consecutive `body2` paragraphs: the no-news line, the frequency phrase, the baseline sentence,
  the toss-up warning, the bucket statement, the bucket caveat, and a button. All at 14px, all
  at the same measure, differing only by `text.secondary` against `text.primary` and the odd
  `fontWeight: 600`. There is no second level of hierarchy anywhere, so the eye has nothing to
  land on and the bar, the thing the card exists to show, is squeezed between a header block and
  the wall. Separately, the home-court baseline figure appears three times in the same card: in
  the chip at `:214-217`, in the SVG caption at `:187-189`, and in the sentence at `:262-267`.
- Fix: give the card two levels. Keep the no-news line and the toss-up warning as the only
  bolded callouts, collapse the frequency phrase and the baseline sentence into one line, and
  move the bucket's second paragraph behind the same kind of "what is this" disclosure that
  `Explain` already provides. Delete either the SVG caption or the sentence below the bar, not
  both.

### `isNearInk`'s lower bound still substitutes 9 of 30 teams
- Where: `lib/teamColors.js:58-61`, applied at `:219-224`
- What and why: unchanged from round 1 and now costlier, because it is the direct cause of
  Regression R2's worst case. The lower arm rejects Charlotte `#1D1160` at 16.14:1 against the
  white card, Denver `#0E2240` at 15.89, Minnesota and New Orleans `#0C2340` at 15.79, Utah and
  Washington `#002B5C` at 14.00, Indiana `#002D62` at 13.53 and Phoenix `#1D1160` at 16.14, plus
  Brooklyn's literal black. The upper arm rejects nothing: no primary is above L 0.85. The band
  is also arbitrary at its edge, as the round 1 skeptic noted: Utah's substitute `#00471B` passes
  at L 0.046 while Indiana's own `#002D62` fails at L 0.028, and both are very dark navy-greens.
  The new dark theme gives the lower bound a defensible purpose it did not have in round 1, and
  `teamColors.js:202-212` argues for keeping it symmetric so a team looks like itself in both
  themes. That argument is sound, but it is undercut by the fact that the near-ink fills it
  rejects are then replaced by secondaries that are themselves under 3:1 on the dark card for 11
  of 30 teams. The outline rule already handles a fill close to the surface; it should handle
  these too.
- Fix: lower to `l < 0.004` so it still catches Brooklyn's pure black, and lean on the outline
  that `teamColors.js:208-212` already promises. Add a test asserting each of the eight navies
  resolves to its own primary.

### The zero line is occluded in every factor row
- Where: `KeyFactorsPanel.js:212` (the per-row line) against `:219-228` (the bar's own outline)
- What and why: measured, both sit at x 504.4 on a 911px panel, the line is drawn first and the
  bar's 1px `ink.outline` stroke is painted over it, and the line only spans 3px above and 3px
  below the bar. With 20px between rows there is no continuous reference. The scale header at
  `:151-173` carries a tick at zero, but it is a separate SVG 20px above the first bar.
- Fix: draw one absolutely positioned 1px rule in the row container, behind all the bars, full
  height of the group, and inset each bar by 1px from it, exactly as proposed in round 1.

## Nice to fix

### Two label collisions in the reliability curve
- Where: `ReliabilityCurve.js:338-341` (the count label) and `:345-347` (the axis title)
- What and why: measured on the real payload inside the 280x280 viewBox. The smallest bin
  (n = 5, observed near 0) places its count at x 71.9 to 77.3, y 227.4 to 240.5, while the
  x-axis tick labels occupy y 232.4 to 245.5 with "0%" at x 41.2 to 54.8 and "25%" at x 93 to
  112. The "5" therefore sits inside the tick-label band, between two tick labels, and reads as
  a stray axis label rather than as a bin count. Separately, "what the model said" has a glyph
  box from y 267.4 to 280.5 inside a 280-tall viewBox, so its bottom 0.5 units are clipped. At
  the top right, "379" and "45" sit 3.2 units apart and both cross the dashed diagonal.
- Fix: flip the count label above the dot (`y(observed) - 6`) when `observed < 0.15`, and left of
  the dot when `predicted > 0.8`; take the viewBox to `0 0 280 284`.

### The `Explain` controls are 20px tall, under the 24px minimum
- Where: `components/Explain.js:85-128`
- What and why: measured in the browser, the three buttons on the Why tab are 20px tall
  ("log-odds?" 73.1 x 20, "Elo?" 35.7 x 20, "Game Score per 36?" 134.4 x 20), because the button
  inherits the `body2` line box. WCAG 2.2 AA 2.5.8 asks for 24 x 24 CSS px. The component is
  otherwise exactly right: a real `<button>`, reachable by Tab, with a visible dotted underline
  and a question mark so it looks like a control, and a `Popover` rather than a `title`.
- Fix: `display: 'inline-flex', alignItems: 'center', minHeight: 24` on the button `sx`, which
  does not change the text's position on the line.

### Four dead Create React App assets remain, one of them still served
- Where: `public/favicon.ico` (3,870 bytes, unchanged since the scaffold), `public/logo192.png`,
  `public/logo512.png`, `src/logo.svg`; grep for all four across `src`, `public` and the built
  output returns zero references
- What and why: `index.html:5` points the icon at the SVG mark, which Chrome and Firefox honour
  but Safari before 16.4 does not; those clients fall back to the conventional `/favicon.ico`,
  which is still the React atom. The two PNGs are no longer in `manifest.json:5-12`, which now
  declares a single SVG at `sizes: "any"`, so the installed app has no raster icon and no
  `maskable` purpose, meaning Android will letterbox the mark in its own plate.
- Fix: export 192 and 512 PNGs plus a 32px `.ico` from `app-mark.svg`, list them in the manifest
  with a `maskable` variant, and delete `src/logo.svg`.

### The manifest's theme colour matches nothing else in the product
- Where: `public/manifest.json:15` (`"theme_color": "#1D428A"`) against `index.html:8-9`
  (`#F3F4F6` and `#0F1319`) and `app-mark.svg` (`#1D3557`, `#E8A33D`, `#3D8361`, `#F7F5F2`)
- What and why: `#1D428A` is Golden State's brand blue and appears nowhere in the theme, the
  mark or the palette. The installed PWA therefore gets a navy title bar above a light grey or
  near-black page. The mark's own four colours also appear nowhere else in the app, so the
  product's identity mark shares no colour with the product.
- Fix: set `theme_color` to `#F3F4F6` and `background_color` to match, and redraw the mark in
  two of the theme's own colours.

### The dropdown still carries no colour
- Where: `TeamPicker.js:66-70`
- What and why: carried over from round 1. 30 plain names in a 320px scroll list, in an app
  whose entire identity system is a colour and a code, neither of which appears in the list.
  Scanning "Los Angeles Clippers" against "Los Angeles Lakers" as text is slower than scanning
  two swatches.
- Fix: render each `MenuItem` as a 3px left bar in the team's resolved colour plus a 20px code
  chip plus the name. Reuse `onFillLabel` so the chip is legible, and group with
  `ListSubheader` by conference.

### No print stylesheet
- Where: grep for `@media print` across `Front-End/src` returns zero hits
- What and why: the share half of my round 1 suggestion shipped as `CopySummaryButton`; the
  print half did not. Printing today puts the "What this is" alert, both pickers, the tab strip
  and the active panel on paper with the inactive panels missing.
- Fix: a `@media print` block hiding the picker card, the tab strip and the copy button, forcing
  the light palette, and expanding all three panels.

## New things to add

### A rendered-layout check in CI
The five regressions above share one cause: 224 passing tests, none of which can see a layout.
A single Playwright script that loads three matchups at 375, 1024 and 1440, asserts
`scrollWidth === clientWidth` on every `overflowX: 'auto'` wrapper, asserts no SVG text `getBBox`
bottom exceeds its SVG height, and writes screenshots, would have caught R1, R3 and R4 in one
run and costs maybe 80 lines.

### A single source for a team's colour
A `useTeamColor(code)` hook, or passing the resolved pair down from `App.js`, so there is one
answer to "what colour is Utah on this screen". R2 exists because there are currently two.

### A rotation view
Still the clearest gap against the spec, and the data has been on the wire since round 1:
`rotation.<side>.n_rotation` and `minutes_hhi` are in every payload, and `PlayerImpactPanel`
already has the per-player minute shares. A horizontal stacked bar of projected minutes per team
would say "this team is top-heavy and that one is deep" in one glance, which is a sentence the
Players tab currently needs twelve table rows to imply.

### A compact mode for the verdict card
The card is now tall enough that on a phone the bar is below the fold behind the stale-data
warning. A collapsed default that shows the two names, the two percentages, the bar and the
no-news line, with the rest behind one "show the full reasoning" control, would restore the
hierarchy the card had in round 1 without losing a word of what was added since.

## Notes for the next review

Cheap checks, in order of how much they tell you:

1. Open the Players tab in a browser window about 1000px wide. If you cannot see the Out
   checkboxes, R1 is open and nothing else in this report matters as much.
2. Pick Utah at home against Milwaukee. If the picker discs and the bar show the same two
   colours in the same order, R2 is closed.
3. Load the app at 375px wide. If the two team pickers stack one above the other with "vs"
   between them, R3 is closed.
4. `getBBox()` the `<text>` inside the 44-high SVG in `ProbabilitySplitBar`. If `y + height` is
   still over 44, R4 is open.
5. Grep `KeyFactorsPanel.js` for `DOMAIN`. If it is still `1.0`, re-measure the distribution
   before accepting it; it was median 0.076 and p99 0.766 over 360 group values on this build.
6. Grep `TeamCode` in `ProbabilitySplitBar.js` for `border`. If there is none, 11 of 30 plates
   are still under 3:1 on the dark card.
7. Count `@media print` and breakpoint objects (`xs:`) in `Front-End/src`: zero and two today.
8. Check whether anything in CI renders a page. Today nothing does, which is why this round's
   five most valuable findings were all invisible to 224 passing tests.

One caveat on my own numbers. The browser measurements were taken against a mocked fetch serving
real captured payloads, in one browser engine, at three viewport sizes. The arithmetic ones were
recomputed from source. Where a finding rests on a screenshot alone I have said so. I did not
check Safari, and the favicon finding above is the one claim here that depends on a browser I
could not test.

## Independent verification

Method. The backend was started from `Back-End/artifacts/CURRENT` and the existing CRA dev server
on port 3000 was driven in a Chromium browser pane at measured viewport widths (`innerWidth`
confirmed each time). Every number below is a live DOM measurement or a `git show` of commit
4be4a16, not a re-reading of the claim.

### Claim 1: the Out checkbox column is clipped off both rotation tables between roughly 824 and 1091 CSS px

Verdict: Confirmed, with two corrections.

Evidence. At `innerWidth` 1024 on the Players tab, both `overflowX: 'auto'` wrappers
(`Front-End/src/components/PlayerImpactPanel.js:110`) measure `clientWidth` 440 and `scrollWidth`
474. The header cells lay out at Player 216, Proj min 58, GS/36 71, Rating points 73, Out 56. The
left wrapper's right edge is at x 488; the Out header starts at 467 and ends at 522, and the
checkbox input spans 476 to 514, so 34 of its 38 px fall outside the clip. A screenshot shows the
header rendered as a single clipped glyph and each row's checkbox as a vertical sliver. The band
reproduces: at `innerWidth` 900 the wrappers are 378 wide against the same 474 natural width, at
800 the two sides wrap and go full width (687, no overflow), and at 1100 they are 478 wide and
nothing is clipped. That puts the break at 474 x 2 + 144, about 1092, and the wrap at about 824,
exactly as claimed. The paragraph at `PlayerImpactPanel.js:208-211` does tell the reader to tick
Out, and the checkbox is the only way to add an override in the UI, since the chips at
`PlayerImpactPanel.js:90-99` only remove one.

Correction 1, the cue. The claim says the overflow sits "behind an overlay scrollbar with no
visible cue". In this engine the scrollbar is not an overlay: `offsetHeight - clientHeight` is 16
on the left wrapper and 15 on the right, so the scrollbar reserves layout space and is drawn. It
is visible in the screenshot at the foot of the table. It is a weak cue, because it is roughly 570
px below the header, and the wrapper also carries `tabIndex={0}` and
`aria-label="... rotation table, scrollable"` at `PlayerImpactPanel.js:110-111`, which is a
keyboard and screen reader route the claim does not mention. The control is hard to find, not
unreachable.

Correction 2, and this one matters more. The claim's own filing in Claim 3, that this probably
existed in round 1, is wrong. In the live page I replaced the participation chip's label with the
round 1 text `played 3/5` (`git show 4be4a16:Front-End/src/components/PlayerImpactPanel.js` line
49) and `scrollWidth` fell from 474 to 440, that is, no overflow at all. Hiding the chips entirely
gives the same 440. The clipping is caused by the current label at `PlayerImpactPanel.js:148`,
`played 60% of recent games`, which is about 90px wider than the round 1 label and is nowrap
inside a MUI Chip. This is a new regression introduced between 4be4a16 and e7412c2, not a round 1
miss.

Corrected severity: should-fix.

### Claim 2: a team's picker colour contradicts its chart colour for 9 of 30 teams, and Utah against Milwaukee swaps

Verdict: Confirmed.

Evidence. `Front-End/src/lib/teamColors.js:219-224` rejects any primary whose luminance is above
0.85 or below 0.03 and falls through to the secondary, while `TeamPicker.js:23` passes
`team.primary_color` to `onFillLabel` with no such rejection. Over
`Front-End/src/data/team_info.json` exactly 9 primaries are rejected: bkn, cha, den, ind, min, nop,
phx, uta, was. Eight of those take the secondary in the chart; Brooklyn takes neither, because
`#FFFFFF` is rejected too, so it lands on the neutral and is a tenth case rather than a ninth.

Rendered at 1024, `?home=den&away=ind`: the two picker discs are `rgb(14,34,64)` and
`rgb(0,45,98)`, which is `#0E2240` against `#002D62`, a contrast ratio of 1.17:1, while the bar
rects are `#FEC524` and `#EA580C`. The away fill is the neutral because Denver's and Indiana's
secondaries, `#FEC524` and `#FDBB30`, are 1.07:1 and trip the guard at `teamColors.js:227`.

Rendered at 1024, `?home=uta&away=mil`: Utah's disc is `rgb(0,43,92)` (`#002B5C`, navy) and
Milwaukee's is `rgb(0,71,27)` (`#00471B`, green); the bar rects are `#00471B` for Utah and
`#EA580C` for Milwaukee. The green that names Milwaukee in the picker names Utah in the chart, as
claimed.

One measurement correction: the vertical distance is larger than the claim says. Disc bottom is at
y 399 and the SVG top at y 711, so the two live about 310px apart, not 150. Both are inside one
860px viewport, so the contradiction is still on one screen.

Corrected severity: should-fix.

### Claim 3: same clipping, filed by the reviewer against their own round 1 report

Verdict: Partly. The measurement is right and the attribution is wrong.

Evidence. Every figure in this claim reproduces: `clientWidth` 440, `scrollWidth` 474, 34px of
overflow, natural width 473.6 per side, content width of `window - 112` (912 at 1024), the 824 to
1091 band. See Claim 1 above for the readings. What does not survive is the sentence beginning
"round 1 had the same flex basis and a wider 'Share of rating' header, so this probably existed
then". The flex basis is indeed unchanged (`flex: '1 1 340px'` at 4be4a16 line 23 and at
`PlayerImpactPanel.js:48,65` now), and `Share of rating` was indeed wider than `Rating points`, but
neither is what drives the natural width. Column one does, and column one is driven by the nowrap
participation chip. With the round 1 chip label substituted into the live DOM the table measures
440 and fits. The reviewer let the code off for a defect the code introduced.

Corrected severity: should-fix, and it should be recorded as a regression rather than as a round 1
reporting miss.

### Claim 4: a team is one colour in the picker and another in every chart, and one matchup swaps

Verdict: Confirmed.

Evidence. The hexes in the claim are the hexes the browser reports; see Claim 2 for the readings
at `?home=den&away=ind` and `?home=uta&away=mil`. The claim that "every chart uses matchupColors"
holds: `App.js:109-112` is the single source and it feeds
`ProbabilitySplitBar.js:134,154,175,176`, `KeyFactorsPanel.js:191` and
`PlayerImpactPanel.js:214,219`. Denver's code chip under its name measures `rgb(254,197,36)`, so
the chip and the bar agree with each other and disagree with the disc, which is the shape of the
problem.

Two corrections, neither fatal. The claim attributes the Denver and Indiana neutral to "the guard
fired on the two identical greens", which is the Utah and Milwaukee case; for Denver and Indiana
the guard fires on the two near identical golds at 1.07:1. And "150px below" is about 310px in
practice.

Corrected severity: should-fix.

### Claim 5: the phone picker row wraps into a shape nobody designed

Verdict: Confirmed on everything observable, with one unverifiable premise.

Evidence. At 375 x 812, `?home=bos&away=den`: the two `FormControl` elements measure 145px and
161px wide, each exactly equal to its own parent's width, which is what a percentage resolving
against a shrink to fit flex item looks like. `getComputedStyle` returns `145.2px` and
`161.062px`, not 100 percent of the row. The BOS disc is at x 83 and the DEN disc at x 138, so
they are not aligned with each other. The `vs` paragraph is at x 259, y 491, on the same line as
the home disc, pointing at it rather than between the two. The away picker's `FormControl` top is
739 and the prediction card begins below the 812px fold, so the first screenful is the header, the
What this is alert and two discs. All of that is as claimed, and the mechanism named at
`TeamPicker.js:55` is the right mechanism.

The premise I cannot verify is the comment's own justification at `TeamPicker.js:53-54`, that a
fixed width "forced the page sideways". I set both `FormControl` widths back to 240px in the live
page at 375 and `document.documentElement.scrollWidth` stayed at 375, with no horizontal page
scroll; the discs simply moved to y 452 and y 712 on separate centred lines. Round 1's row already
had `flexWrap: 'wrap'` (`git show 4be4a16:Front-End/src/App.js` line 63). So the change did not
fail to fix a sideways scroll; there was no sideways scroll to fix, and what it actually did was
shrink two controls to unequal widths and make the wrap ragged.

Corrected severity: should-fix.

### Claim 6: the baseline caption is clipped inside the verdict SVG

Verdict: Refuted.

Evidence. The `getBBox` reading is accurate and the conclusion drawn from it is not. Live, the
`text` element at `ProbabilitySplitBar.js:187` reports `bbox.y` 31 and `bbox.height` 15.2 at a
computed `font-size` of 11.2px inside an SVG of height 44 whose computed `overflow` is `hidden`,
exactly as the claim says. But `getBBox` on SVG text returns the font's em box, ascent plus
descent, not the inked glyph extent. Measuring the same string in the same resolved font with
`CanvasRenderingContext2D.measureText` gives `actualBoundingBoxAscent` 8.0 and
`actualBoundingBoxDescent` 0.0, so the ink runs from y 35 to y 43 and sits entirely inside the 44
unit box. Nothing is cut, and the ink top at 35 does not reach the bar rect's lower edge at y 32
either. A 375px screenshot shows `home-court baseline 55.3%` rendered whole.

The descender the claim names does not exist. The string is `home-court baseline 55.3%`
(`ProbabilitySplitBar.js:188`); it contains no letter `p` and no descender of any kind, which is
why `actualBoundingBoxDescent` is 0.

The novelty claim is also false. `git show 4be4a16:Front-End/src/components/ProbabilitySplitBar.js`
lines 45 and 52 to 54 show the same caption, at the same `y="43"`, inside the same `height="44"`
SVG, in round 1. Only the font size changed, from a literal `9` to `0.7em`. The caption did not
arrive with the halo fix.

There is a smaller real issue underneath. Because the baseline is pinned at y 43 while `0.7em`
scales with the reader's font setting, a larger browser default pushes the ink upward rather than
downward. At a 24px root the computed size is 16.8px and the ink top reaches y 30, two units
inside the bar rect. That is worth a fix, and it is not the fix the claim asks for.

Corrected severity: nice-to-fix.

### Claim 7: the split separator and the baseline tick are the same mark, and only one is labelled

Verdict: Partly.

Evidence. The construction is as described. At 375px on `?home=bos&away=den` the SVG is 294 wide
and carries four `line` elements: the baseline pair at `x1="55.3%"`, y 2 to 38, `#FFFFFF` at width
5 under `#111827` at width 2 with `stroke-dasharray="3 2"` (`ProbabilitySplitBar.js:181-186`), and
the separator pair at `x1="48.3%"`, y 5 to 35, the same two strokes with no dash
(`ProbabilitySplitBar.js:197-200`). They land at x 203 and x 183, so 20px apart on this matchup,
close to the claimed 17. The caption's horizontal centre is x 203, directly under the baseline
tick, so the label does sit over the right hand mark of the pair. The novelty claim holds: at
4be4a16 the bar carried a single mark, one undoubled dashed ink line at `#111827` width 2, and no
separator at all.

What does not survive is "the same mark" and "differ only by a strokeDasharray and three units of
height". Dashed against solid is a categorical difference, not a detail, and it is the exact cue
the on screen prose relies on: `ProbabilitySplitBar.js:262-267` reads "Always picking the home team
wins 55.3% of the time, marked by the dashed line on the bar", which names which of the two is
which. The heights differ by three units at each end, six in total, so the baseline tick is
visibly the taller. And the separator is drawn on the colour boundary, which is visible in the
screenshot as green giving way to gold at that exact x. The ambiguity is real at this one spacing
and it is not a mark with no distinguishing feature.

Corrected severity: nice-to-fix.
