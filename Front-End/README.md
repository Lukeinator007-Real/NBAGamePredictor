# Front End

The React app. It renders one win probability, the reasoning behind it, the rotation it
assumed, and how well the model has actually done. Setup and the backend half are in
[../START_HERE.md](../START_HERE.md); Node itself is in
[../docs/INSTALL_NODEJS.md](../docs/INSTALL_NODEJS.md).

```powershell
cd Front-End; npm install
npm start            # dev server on http://localhost:3000
npm test             # watch mode
npm run build        # production build into build/
```

The checks that have to pass before anything ships, both from this folder:

```powershell
$env:CI = "true"; npx react-scripts build      # zero ESLint warnings, not just zero errors
$env:CI = "true"; npx react-scripts test --watchAll=false
```

The API has to be running on port 5000 or every prediction fails with a message saying so.
`REACT_APP_API_URL` overrides the address; the backend's CORS allowlist names ports 3000 and
5000, so a front end served from anywhere else needs `NBA_API_CORS_ORIGINS` set on the API.

## What lives where

```
src/
  App.js                 state, layout, the theme provider, the live regions
  theme.js               both themes and every colour that is not a team's own
  components/
    TeamPicker           the two selects, each with its team's colour plate
    ProbabilitySplitBar  the verdict: two percentages, the bar, the caveats
    BucketCheck          what happened last time the model said something like this
    KeyFactorsPanel      the Why tab, log-odds bars on a fixed scale, or a table
    PlayerImpactPanel    the Players tab, the rotation and the out toggles
    ModelHonestyPanel    the How reliable tab, holdout numbers, curve, backtest
    ReliabilityCurve     predicted against observed, with interval bars
    TrackRecordPanel     the backtest record, framed as a backtest
    CopySummaryButton    the prediction as text, qualifiers included
    WhatThisIs           what this is, what it is not, and where to get help
    Explain              a word with its plain-language meaning one click away
    ErrorBoundary        one bad field must not blank the page
  hooks/
    usePrediction        POST /api/predict, aborts, orders, releases its own loading state
    useModelInfo         the service's own payloads: model card, record, coverage
  lib/                   every defensive read of a payload, plus the colour arithmetic
```

## Rules this app is held to

**No new npm dependency.** Everything here is hand-rolled on React and MUI, charts included.
The dependency list is a liability on a `react-scripts` toolchain that stopped shipping in
2021, and an SVG is cheaper than a charting library.

**Zero ESLint warnings.** `CI=true` turns warnings into build failures, which is the point: a
warning nobody has to fix is a warning nobody fixes.

**Every colour comes from a token.** `src/theme.js` holds both themes. Anything inside an SVG
reads `useChartInk()`, because an SVG attribute cannot take an `sx` token, and a team's own
brand colour comes from `lib/teamColors`, which resolves it against the surface it is drawn on.
There are no colour literals in components. `src/__tests__/theme.test.js` recomputes the
contrast of every token against both surfaces and fails if one drops below the threshold for
what it is used for, so the second theme cannot quietly break the first theme's work.

**The theme follows the reader.** `prefers-color-scheme` and nothing else: no toggle, no stored
preference. The CSS in `App.css` uses the same media query, so the stylesheet and the palette
cannot disagree.

**The payload is never trusted.** Every field is read through `lib/predictionFields.js`,
`lib/trackRecord.js`, `lib/reliability.js` or `lib/coverage.js`, which accept the plausible
spellings, never require a field, and return null rather than a half-built object. A panel with
no data renders an explanation, not a blank.

**The interface may not be more confident than the model.** The headline is whole percentages
because the model's calibration gap is bigger than a tenth of a point. Every holdout figure is
printed at the precision its own standard error supports, with that interval beside it, and the
calibration gap is shown as the range the four holdout seasons actually spanned rather than as
the pooled point. An extrapolated prediction loses its percentage framing entirely. No band is
drawn around the probability. The bundle's own coverage artifact measures a construction and
publishes a verdict on it, and on the promoted bundle that verdict reads `bucket_coverage`
over 40 (bucket, season) pairs where the build before it could not resolve the question at 28.
Nothing here reads that flag: the app prints the descriptive bucket statement, which claims no
confidence level, and drawing a band is a decision nobody has taken. If you are about to add a
number, check what the model actually knows first.

## Testing

`npm test` runs 21 suites. The ones worth knowing about: `App.test.js` drives the whole app
against a mocked service, `src/__tests__/theme.test.js` is the contrast proof, and
`lib/__tests__/teamColors.test.js` walks all 870 matchups to prove no pair of teams renders as
one undifferentiated bar.

**The fixture is generated, not written.** `lib/samplePrediction.js` is a real captured
`POST /api/predict` body, rendered from `Back-End/tests/fixtures/predict_bos_den.json` by
`Back-End/scripts/gen_sample_prediction.py`, and imported by tests only, never by a component.
It used to be maintained by hand and drifted from the server in at least six fields, and
because every reader in `lib/` is deliberately defensive the drift was silent: a field of the
wrong type takes the fallback branch, so the whole suite rendered the app in its fallback
configuration while production took the untested primary branches. The team record was the
visible cost, a shipped feature that rendered for nobody on any of the 870 ordered pairs.
`Back-End/tests/test_frontend_contract.py` now asserts that a freshly served body still has
the captured shape, that every path the UI reads resolves in it, and that the checked-in
JavaScript is exactly what the generator renders. To refresh it, run the generator and commit
both files; do not edit either by hand.

A test that needs a different split uses `src/testUtils/prediction.js`, which derives
everything the server derives from a probability (the verdict string, the tier, the toss-up
flag, the baseline distance). Setting `probability.home` on its own produces a body no server
could send, which is how the drift started.
