# Responsible Use and Gambling-Harm Audit, round 2

Reviewer: 19-responsible-use. Commit e7412c2, branch main. Date 2026-11-19.
Round 1 reviewed 4be4a16 on 2026-11-17 and graded 6/10.

## Grade: 8/10 (round 1: 6)

Round 1 said the intent was better than almost any consumer probability product I had read and
that the implementation undercut it. The implementation no longer undercuts it. Four of the five
urgent items are fixed, and the fixes are in the places that matter rather than in a footer: the
strength word is now derived from the favoured side's own probability and cannot contradict the
number above it (`Back-End/api/app.py:515-541`), the toss-up sentence is gated on distance from 0.5
so an even split always says so (`app.py:520`, `app.py:1362`), rest and back-to-backs are labelled
assumed from the state store through the narrative to the share text
(`Back-End/nba/features/state_store.py:86-88`, `app.py:700-744`,
`Back-End/nba/explain/narrative.py:125-133`, `Front-End/src/components/KeyFactorsPanel.js:200-203`),
the staleness of the snapshot is printed under the headline with escalating copy
(`Front-End/src/components/ProbabilitySplitBar.js:160-171`), the headline is whole percentages
(`Front-End/src/lib/predictionFields.js:78-86`), the caveat and a gambling-harm resource render on
first paint and survive every error state (`Front-End/src/components/WhatThisIs.js:31-54`,
`Front-End/src/App.js:218`), the market-comparison sentence has been replaced by close to the exact
copy round 1 asked for (`Front-End/src/components/ModelHonestyPanel.js:109-118`), and the
reliability curve is drawn with the caption round 1 specified
(`Front-End/src/components/ReliabilityCurve.js:193-200`). Two negative results are the strongest
single signal in this lens: the probability interval was built, measured at 0.857 coverage against
a nominal 0.95, and refused
(`Back-End/artifacts/20261118T162425Z_c08071d/probability_intervals.json`, `verdict.decision` is
`neither`), with a descriptive bucket statement shipped in its place
(`Front-End/src/components/BucketCheck.js:47-61`). Refusing to draw a band is the most protective
decision in this build.

It is not 9 or 10 for four checkable reasons, none of which is about effort.

1. The helpline is the highest-stakes string in the product and nothing verifies it.
   `WhatThisIs.js:44-45` publishes "1-800-MY-RESET (1-800-697-3738)". The only evidence that this
   is right is a code comment at `WhatThisIs.js:22-25`. No test pins the digits
   (`Front-End/src/App.test.js:320-321` pins only the href), no dated record of the check exists in
   `docs/`, and the digits match neither of the two National Council on Problem Gambling numbers I
   can corroborate independently (1-800-522-4700, and 1-800-GAMBLER / 1-800-426-2537 after the
   transition NCPG made in 2023 and 2024). I cannot refute it from inside the repository and I am
   not asserting it is wrong. I am saying a person in crisis dials it on this app's word, and this
   app's word is a comment.
2. The one number that answers "when it says Strong, how often is it right" ships empty. The code
   exists and is tested (`Back-End/nba/evaluate/tiers.py:54-135`,
   `Back-End/tests/test_track_record.py`), the panel exists
   (`Front-End/src/components/TrackRecordPanel.js:134-176`), and the shipped bundle's
   `segments[].by_tier` is `{"available": false}` with the reason "this segment was rebuilt from
   the aggregates in metrics.json". `biggest_misses` is unavailable for the same reason. So the
   reader still gets 66.1 percent accuracy with no per-label realized rate beside it, and nothing
   on screen says the table is missing.
3. The frequency phrase is unchanged and now sits under a coarser headline. `narrative.py:206-215`
   still computes `round(p * 10)`. I ran it: 0.55, 0.58, 0.60, 0.62, 0.6499 and 0.65 all return
   "about 6". A 55 percent prediction prints "55%" in the largest type on the page
   (`predictionFields.js:83`) and "the model expects Home to win about 6" immediately beneath it
   (`ProbabilitySplitBar.js:255-257`). Those are two round numbers of similar authority, five
   points apart, on the same card.
4. A new sentence about calibration is contradicted by the shipped bins. See Regressions.

### What would raise this by 1 point

1. Verify the helpline against the source, record the check in a dated file under `docs/`, and pin
   both the vanity string and the digits in a test so a silent edit fails.
2. Populate `by_tier` in the shipped bundle, or render the artifact's own `reason` string in
   `TrackRecordPanel` so the absence is stated rather than silent.
3. Change `uncertainty_phrase` (`narrative.py:206-215`) to report out of 100 with the loss count
   stated, and pin it at 0.55, 0.62 and 0.75.
4. Delete or condition the final sentence of `ReliabilityCurve.js:203-204`.
5. Render `explanation.counter_case` under the split bar, not only at the foot of the Why tab.

### What would raise this by 3 points

Everything above, plus:

1. The realized rate for the label beside the label: "Strong has been right k of n backtest games"
   on the verdict card itself, from `by_tier` once it is populated.
2. `/api/predict/batch` items that carry their own caveats, and a batch envelope that states the
   snapshot date and the responsible-use line once per response.
3. `game_class` derived from the supplied `gameDate` instead of hardcoded "2" (`app.py:1183`), with
   an explicit warning in the response when the date falls in the postseason.
4. A log of predictions recorded before tipoff, so the record becomes live rather than replayed,
   with the count stated as noise until it is large.
5. A scheduled re-check of the external resource, because a help resource is the one string in this
   product that can go wrong without anybody touching the code.

## Round 1 findings, re-checked

Where the round 1 skeptic narrowed a claim, the narrowed version is what I re-checked.

| Finding (round 1 section) | Verdict | Evidence |
|---|---|---|
| U1 "Strong edge" on a 59.7 percent pick, tier asymmetric (narrowed: fix the words and the toss-up trigger, keep base-rate distance as a reported number) | Fixed | `app.py:515-541`: `PICK_STRENGTH_BANDS` cut `p_fav = max(p, 1-p)` at 0.55, 0.60, 0.68, monotone by construction. `app.py:545-556`: `_baseline_distance` returns a number and the docstring says "deliberately no adjective". `app.py:520`, `app.py:1362`: `is_toss_up` is `abs(p - 0.5) < 0.03`, so 0.500 fires. `ProbabilitySplitBar.js:209-217`: chip reads "Strong: Boston Celtics", with the baseline distance as a separate numeric chip. `Back-End/tests/test_api_contract.py:144-183` pins monotonicity, naming on both sides of 0.5, the 0.5 case and the toss-up gate. "Edge" is gone from every UI label. |
| U2 Every prediction states a schedule fact the code does not have | Fixed | `state_store.py:86-88` declares `SCHEDULE_KNOWN_KEY`, False meaning assumed. `app.py:700-744` defaults to assumed when nothing asserts a measurement. `narrative.py:125-133` returns "This factor is not telling you anything about this game." `app.py:1104-1106`: `rest_days` and `is_back_to_back` are null while assumed. `app.py:1311-1315` appends the limitation. `KeyFactorsPanel.js:64`, `:200-203`, `:246` grey the bar, chip it "assumed, not measured" and replace the sentence. `Front-End/src/lib/shareText.js:88-91` carries it into the pasted text. |
| U3 No staleness marker on the headline, and the notes claim otherwise (narrowed: should fix the docs line, nice to fix the UI) | Fixed | `ProbabilitySplitBar.js:160-171` renders "Team and roster data is from {day}, {n} days ago. Trades, injuries and current form since then are not included." in the caution colour past `STALE_AFTER_DAYS = 14` (`predictionFields.js:55`). With `state_as_of` 2025-12-07 that is 347 days today. `docs/REBUILD_NOTES.md:276-279` carries a dated correction of the false "every panel" sentence. |
| U4 Frequency phrase collapses 55 and 65 percent (narrowed: nice to fix) | Open | `narrative.py:213` is still `n = round(p * 10)`. Evaluated through the shipped module: 0.55 to 0.65 inclusive all return 6; 0.651 returns 7. No test anywhere references `uncertainty_phrase`. Rendered at `ProbabilitySplitBar.js:255-257` and carried into the share text at `shareText.js:68-69`. |
| U5 README names a deleted model and an unmeasured accuracy (narrowed: wrong algorithm name is the real defect) | Fixed | `README.md:6-9` names the L2 logistic regression with Platt calibration on 9 differential features. `README.md:27-34` is a table of measured figures matching `metrics.json`, with the validation block separately labelled at `README.md:39-40`. `README.md:112` records that the old 62 percent figure was leakage plus selection. `Back-End/tests/test_docs_truth.py` parses the table and fails if it drifts. |
| S1 Market comparison invites the wrong inference | Fixed | `ModelHonestyPanel.js:109-118` is close to verbatim the proposed replacement, including "never been scored against a betting line", the book's margin, and "treat any similar project claiming much more as broken rather than brilliant". `App.test.js:318` pins it. The comment at `:101-108` records why the old sentence went. |
| S2 Disclaimer is caption text at the bottom, inside the `ready` block | Fixed | `WhatThisIs.js:31-54` is a `severity="info"` Alert with `role="note"`, rendered unconditionally at `App.js:218` before the pickers. `App.test.js:315-331` asserts it on the landing screen and through a failed fetch. The footer repeat survives at `App.js:333-336`, now `body2` in `text.primary` rather than caption grey. |
| S3 Limitations two clicks from the number | Fixed | `ProbabilitySplitBar.js:24-25` and `:220-222` print "No injury or lineup news is in this. A late scratch can outweigh everything below it." in bold on the verdict card. The tab is renamed from "Model" to "How reliable?" (`App.js:35`). |
| S4 Playoff matchups silently get a regular-season model | Partly | `Back-End/nba/features/spec.py:76-81` declares `REGULAR_SEASON_ONLY_LIMITATION` and `app.py:1308` ships it in every response, with `meta.regular_season_only` at `app.py:1332`. But `app.py:1183` still hardcodes `game_class="2"`, and `gameDate` is now accepted and used (`app.py:1163-1166`), so a caller supplying a June date gets rest derived from a playoff tipoff and the model told it is a regular-season game, with no warning. The disclosure landed; the derivation did not. |
| S5 Reliability curve computed, served, never shown | Fixed | `ReliabilityCurve.js` is rendered at `ModelHonestyPanel.js:120-130`. The ECE stat is relabelled "Calibration gap" and its note says "In its worst range it was off by 2.7 points", computed over bins with at least 200 games (`ModelHonestyPanel.js:51-54`, `Front-End/src/lib/reliability.js:109-127`). I checked that against the shipped `metrics.json`: the worst solid bin is 0.5 to 0.6, predicted 0.5514 against observed 0.5786 on 999 games, 2.72 points. The caption at `ReliabilityCurve.js:193-200` is the sentence round 1 asked for. |
| S6 No interval, and the headline shows a tenth of a percent | Fixed | `predictionFields.js:78-86` computes the pair as whole percentages that sum to 100, with the reasoning in the docstring. The interval was built, measured and refused: `probability_intervals.json` carries `verdict.decision: "neither"`, `measured_coverage: 0.8571` against `nominal: 0.95`, and a paragraph explaining that a band on an estimate is not checkable against a result. `BucketCheck.js:47-61` ships the descriptive bucket statement instead and renders nothing when the prediction is an extrapolation. |
| S7 Nothing acknowledges gambling harm or points anywhere | Fixed in structure, see Urgent | `WhatThisIs.js:41-52` names the resource, says out loud that it is a United States service, gives chat and help-by-state, and the comment at `:22-25` says when it was checked. The number itself is unverifiable from the repo and pinned by no test. |
| S8 The entire honesty surface has no test coverage | Mostly fixed | 532 backend tests executed, 5 skipped, 0 failed; 224 front-end tests passed across 18 suites. `test_api_contract.py:144-183` and `:322-331` pin the tier contract; `App.test.js:313-331` pins the caveat and the helpline link. Two gaps remain: nothing references `uncertainty_phrase`, and nothing pins the helpline digits. |
| N1 Tier chip looks identical for a slight lean and a strong edge | Partly | `ProbabilitySplitBar.js:209` is still `color={v.tossUp \|\| off ? 'default' : 'primary'}`, all variants outlined, so three bands still share one appearance. Mitigated rather than fixed: the chip now names the favoured team and a separate chip carries the baseline distance as a number. |
| N2 `edge_over_baseline` borrows betting vocabulary | Partly | `app.py:1365` adds the `baseline_distance` block and the UI reads it (`predictionFields.js:157-159`) and labels it "points from the home-court baseline" (`ProbabilitySplitBar.js:216`). But `app.py:1366` still ships a bare `edge_over_baseline`, and `predictionFields.js:161` still accepts it as a fallback, so the word is still in the public contract. |
| N3 Baseline label may clip, stroke is a hardcoded dark hex | Partly | The colour half is fixed: the tick is two theme tokens (`HALO_UNDER`, `HALO_OVER`) and the label fill is `ink.mutedInk` (`ProbabilitySplitBar.js:183-189`). The geometry is unchanged: the text baseline is still `y="43"` inside `height="44"` (`:174`, `:187`). At `fontSize="0.7em"` the glyph bodies fit and the string has no descenders, so I do not expect visible clipping, but I did not open a browser and neither does any test. |
| N4 The "Out" toggle produces an extrapolation with no marker | Fixed | `App.js:289-291` renders a standing info Alert whenever an override is active, with copy from `Front-End/src/lib/overrides.js:35-38`. `overrides.js:16-21` caps absences at four per side with a reason the user can read. Past the fitted range the whole card changes register: the percentages go to the uncalibrated colour, are labelled "estimate, not calibrated", the baseline chip and the frequency phrase are withheld, and a warning Alert names the out-of-range features in standard deviations (`ProbabilitySplitBar.js:101-103`, `:214-217`, `:224-253`). |
| N5 A shared link carries no product identity | Fixed, with a gap | `Front-End/public/index.html:15` is now `<title>NBA Game Predictor</title>`. The description at `:10-13` reads "Calibrated NBA win probabilities with the reasoning shown" and carries no caveat, so the link preview is the one framing in the product that is purely promotional. |
| I1 Make the tier a two-part statement | Fixed | Chip with the word and the team, a second chip with the signed distance as a plain number, and the frequency sentence on the line below (`ProbabilitySplitBar.js:208-257`). |
| I2 Give the honesty panel a "what this means if you are betting" section | Partly | The honest paragraph exists (`ModelHonestyPanel.js:109-118`) and the backtest block is framed correctly (`TrackRecordPanel.js:83-106`). The three derived bullets round 1 proposed were not built, and the per-tier realized loss rate they depended on is unavailable in the shipped bundle. |
| I3 Expand the limitations array | Partly | The playoff item landed (`app.py:1308`). There is still no "this probability has no uncertainty interval" item, which is now easy to state honestly because the refusal is measured. `app.py:1309` is still a bare "Team state is as of 2025-12-07 15:00:00" with no elapsed days, although `meta.state_age_days` exists on the health route (`app.py:999`) and the front end computes the figure itself. |
| I4 Put the counter-case where the pick is | Open | `counter_case` is still built in `narrative.py:186-203` and returned inside `explanation` only. `ProbabilitySplitBar.js` never renders it; it is at the foot of the Why tab. The `NO_NEWS` line now carries part of its content, which is why this is Open rather than untouched. |
| NT1 A realized track record | Partly | Built and correctly labelled: `Back-End/nba/evaluate/track_record.py`, served, and `TrackRecordPanel.js:83-106` states in plain words that this is a replay, that nothing was published before tipoff, and that the record does not grow. It is still not a log of pre-tipoff predictions, and two of its three tables are empty in the shipped bundle. |
| NT2 A tier-by-tier realized loss table | Built but empty | `tiers.py:54-135` computes n, correct, wrong, accuracy with a Wilson interval, `wrong_per_10` and a sentence per tier, and the bands are a declared mirror of the API's with a drift test (`tiers.py:21-28`). The shipped `track_record.json` has `by_tier.available: false` for both segments. |
| NT3 A documented stance on betting use | Fixed | `README.md:167-181`: personal project, educational use, what the MIT licence does and does not cover, and "Nothing here is betting advice. The interface says so where the number is, not only in a footer, and points at the National Council on Problem Gambling's helpline." `WhatThisIs.js:35-40` is the same stance in the interface. |
| Note: whether `gameDate` gets wired through | Now live at the API | `app.py:1163-1166` derives rest only from a caller-supplied date and keeps the assumed block otherwise, which is the right order and is the thing round 1 asked to land first. The front end still sends no `gameDate` (`Front-End/src/hooks/usePrediction.js:88-93`). See S4 for the half that did not land. |
| Note: `/api/teams` returns an `elo_rank` no UI shows | Unchanged | `app.py:1065` still stamps `elo_rank`; no front-end file references it, and `TeamPicker.js:66-71` lists teams from a static table in name order. Still a note, not a finding. |

## Regressions

### A new sentence tells the reader the model is most reliable exactly where it is least reliable
- Where: `Front-End/src/components/ReliabilityCurve.js:203-204`, against
  `Back-End/artifacts/20261118T162425Z_c08071d/metrics.json` (`holdout.reliability`)
- What and why: the caption closes with a hardcoded claim, that the reader should read the picture
  as the model being "close but not exact, and closer in the middle of the scale where most games
  sit than at the ends where few do". I computed the gap for every shipped bin. Among bins with at
  least 200 games, which is the threshold this same component uses to mark a bin as thin
  (`Front-End/src/lib/reliability.js:109`), the single worst bin is 0.5 to 0.6: predicted 0.5514,
  observed 0.5786, 2.72 points off, on 999 games, the most populated bin in the table. The tightest
  bins are at the upper end: 0.6 to 0.7 is 0.13 points off on 969 games and 0.8 to 0.9 is 0.35
  points off on 379. The sentence is only true if you count the 0.0 to 0.1 bin, which holds five
  games and which this component itself tells the reader to discount. The direction of the error is
  what matters: it reassures a reader about the band where most predictions land, and that band is
  where the model is most off. The panel's own derived note two blocks up gets this right ("In its
  worst range it was off by 2.7 points", `ModelHonestyPanel.js:51-54`), so the page contradicts
  itself.
- Fix: delete the clause, or derive it. The component already has `biggest` and `worst` from
  `reliabilityHighlights`; say which bin is furthest off and how many games are in it, and let the
  reader draw the conclusion. Add a test that fails if a static claim about the shape of the curve
  is reintroduced.

### The batch route is a slate-screening surface, and its summary carries none of the caveats
- Where: `Back-End/api/app.py:1547-1573` (`_batch_summary`), `app.py:1605-1667`
  (`/api/predict/batch`)
- What and why: round 1's independent verification rested partly on the absence of any way to
  enumerate and screen predictions: there was "no list, sort, screen or multi matchup view anywhere
  in Front-End/src". There is now a route that answers 32 matchups in one call, and
  `_batch_summary` lifts exactly the fields a ranking view wants to the top of each item:
  `favored_team`, `favored_probability`, `confidence_tier`, `is_toss_up`, `top_factor`. What it does
  not lift is anything that qualifies them. There is no `limitations`, no `state_as_of`, no
  `frequency_phrase`, no `schedule.assumed`, and the envelope at `app.py:1663-1674` carries `order`
  and `status_policy` but no statement of what the numbers are or are not. The full payload is
  still under `prediction`, so nothing is hidden, and `calibrated` and `extrapolated` are both in
  the summary, which is the most important pair. But the shape of the response invites a caller to
  read 32 summaries and ignore 32 payloads, and the summary is the one view in this product with no
  caveat attached to it.
- Fix: add `state_as_of`, `schedule_assumed` and `frequency_phrase` to `_batch_summary`, and add a
  single `disclosure` string to the envelope beside `status_policy`, reusing the words from
  `WhatThisIs.js:35-40` rather than writing a second version of them.

### The helpline number is new, load-bearing, and verified by nothing
- Where: `Front-End/src/components/WhatThisIs.js:44-45`, comment at `:22-25`,
  `Front-End/src/App.test.js:320-321`
- What and why: this is a regression in the sense that matters most here. Round 1 had no resource at
  all, which was a gap. There is now a specific phone number presented to a person who may be in
  crisis, and the product's whole claim to it is a code comment saying it was checked. A grep for
  the digits across the repository returns one hit, in the component. Nothing in `docs/` records the
  check. The test asserts the href and the surrounding prose, not the number, so the digits can be
  edited and the suite stays green. A gap sends nobody anywhere; a wrong number sends somebody to
  the wrong place and looks authoritative doing it. I could not corroborate "1-800-MY-RESET
  (1-800-697-3738)" against the two NCPG numbers I know independently, and I am not in a position to
  resolve that from here, which is the point.
- Fix: a human opens the source, confirms the number and the link, and records the date and what was
  seen in a dated file under `docs/`. Add a test pinning both the vanity string and the digits. Put
  the same number in the README's disclaimer section so two places have to be edited together.

### The strength bands cut the unrounded probability while the reader sees whole percentages
- Where: `Back-End/api/app.py:515-517` against `Front-End/src/lib/predictionFields.js:78-86`
- What and why: the whole-percent headline is the right change and I endorse it, but the bands were
  not moved with it. The bands cut at 0.55, 0.60 and 0.68 on the unrounded favoured probability, and
  the reader sees a rounded number. So 0.5995 and 0.6004 both print "60%", one reads "Slight lean"
  and the other "Clear". The same happens at 55 and at 68. With the frequency phrase on the same
  card it goes further: 0.549 prints "55%" with "about 5", and 0.551 prints "55%" with "about 6".
  Two cards showing the identical number, with different words and different frequencies under them,
  and no way for the reader to see why. Round 1 could not produce this, because the headline then
  carried the tenth of a point that distinguished the two.
- Fix: band the displayed quantity. Round once, in one place, and derive the word, the frequency
  phrase and the baseline distance from the rounded value, or state the band edges in the UI so a
  boundary case is legible rather than mysterious.

### The baseline-distance chip keeps a tenth of a point the headline just gave up
- Where: `Front-End/src/components/ProbabilitySplitBar.js:216`, fed by `app.py:545-556`
- What and why: `predictionFields.js:60-77` argues, correctly, that the first decimal place of this
  model's probability is noise rendered in the most confident typeface in the product, and removes
  it. The chip immediately below the bar then prints "4.7 points from the home-court baseline",
  computed as `round(abs(p - base) * 100, 1)` from that same probability. The docstring's own
  carve-out is for "measured aggregates over thousands of games", and this is not one: it is a
  per-prediction quantity. A reader sees 55 percent and then a figure resolved ten times finer,
  derived from it.
- Fix: print the distance as a whole number of points, or to the same precision as the probability
  it comes from. The 55.3 percent baseline itself can keep its decimal; it is an aggregate.

### The pasted summary drops the one limitation the page puts in bold
- Where: `Front-End/src/lib/shareText.js:59-112` against `ProbabilitySplitBar.js:220-222`
- What and why: the share text is careful and mostly excellent. It carries the staleness in days,
  the assumed schedule, the what-if count, the extrapolation warning, and a closing "nothing here is
  betting advice". It also carries the accuracy figure (`shareText.js:102-108`). It does not carry
  "No injury or lineup news is in this. A late scratch can outweigh everything below it.", which is
  the sentence the page prints in bold directly under the chip and which the module docstring
  promises travels with the number ("Everything the interface attaches to the number travels with
  it"). The counter-case is also absent, since `topFactors` selects by magnitude. So the text that
  leaves the product and lands in a group chat is more confident than the page it came from, in
  exactly the way its own docstring says it must not be.
- Fix: push the no-news line into `lines` unconditionally, next to the accuracy sentence rather than
  at the end, and source it from one shared constant so the page and the text cannot drift.

### A shared what-if link tells the recipient they marked the players out
- Where: `Front-End/src/lib/overrides.js:35-38`, `Front-End/src/App.js:289-291`,
  `Front-End/src/lib/urlState.js:66-77`
- What and why: `out_home` and `out_away` are now in the URL, so a link can carry up to four
  absences per side and the recipient's app reconstructs them on mount. The banner then reads
  "What-if scenario: 3 players marked out by you." The recipient did not mark anybody out. The
  attribution is wrong in the direction that makes the scenario sound like the reader's own
  deliberate test rather than someone else's hypothetical, and because the player names are not in
  the payload once a player is zeroed (`urlState.js:27-29`), the recipient cannot even see who is
  missing. The share text gets this right with "marked out by hand" (`shareText.js:95-96`).
- Fix: say "marked out in this link" when the overrides came from the URL on mount and nothing has
  been toggled since, and keep "by you" after the reader's first toggle.

### The corrected REBUILD_NOTES line is already stale in the other direction
- Where: `docs/REBUILD_NOTES.md:276-279`, and `:274-275`
- What and why: the dated correction fixes round 1's finding honestly, then says "It is not on the
  headline probability. Three disclosures, not every panel." The date is now on the headline
  probability, with a staleness warning, at `ProbabilitySplitBar.js:160-171`. A correction that
  understates the product is harmless to a user and corrosive to the document, which is the one
  place a future reviewer goes to find out what is known. The bullet just above it still says no
  interval exists "yet" and must be "built and validated before the UI draws one"; it was built,
  validated at 0.857 coverage and refused.
- Fix: two sentences. Four disclosures, naming the headline as one of them, and record the interval
  refusal as a result rather than leaving it as an open task.

## What I looked at

Opened and read in full: `Front-End/src/App.js`, `Front-End/src/components/WhatThisIs.js`,
`ProbabilitySplitBar.js`, `ModelHonestyPanel.js`, `TrackRecordPanel.js`, `BucketCheck.js`,
`TeamPicker.js`, `Front-End/src/lib/predictionFields.js`, `Front-End/src/lib/shareText.js`,
`Front-End/src/lib/overrides.js`, `Back-End/nba/explain/narrative.py`,
`Back-End/nba/evaluate/tiers.py`, `Front-End/public/index.html`.

Read selectively: `Back-End/api/app.py` (lines 495 to 560, 696 to 760, 1040 to 1070, 1097 to 1110,
1111 to 1420, 1500 to 1680), `Front-End/src/components/KeyFactorsPanel.js` (the assumed-rest path
and the bar rendering), `ReliabilityCurve.js` (captions and the thin-bin rule),
`Front-End/src/lib/reliability.js`, `Front-End/src/lib/trackRecord.js`,
`Front-End/src/lib/coverage.js`, `Front-End/src/lib/glossary.js`, `Front-End/src/lib/urlState.js`,
`Front-End/src/hooks/usePrediction.js`, `Front-End/src/App.test.js` (the caveat and helpline tests),
`Back-End/nba/features/state_store.py` (the schedule keys and `derive_rest`),
`Back-End/nba/features/spec.py` (the regular-season declaration), `README.md`,
`docs/REBUILD_NOTES.md`.

Computed rather than read, from the shipped bundle `20261118T162425Z_c08071d`: the per-bin
calibration gap for all ten holdout reliability bins, which is where the middle-versus-ends claim
fails; the worst solid-bin gap of 2.72 points on 999 games, which is what the ECE note quotes; the
availability of `by_tier` and `biggest_misses` in `track_record.json`, both false with a stated
reason; the interval verdict in `probability_intervals.json`; and `uncertainty_phrase` evaluated
through the shipped module at 0.55, 0.58, 0.60, 0.62, 0.6499, 0.65, 0.651, 0.70, 0.44 and 0.403.

Ran: the backend suite, 532 executed and passed, 5 skipped on a missing pickled bundle, 0 failed.
The front end, 18 suites and 224 tests passed. Nothing was written to `data/` or `artifacts/`; no
training, no commits, no branch changes.

Deliberately not covered: model correctness, calibration methodology, leakage, the data pipeline,
API security beyond the batch route's response shape, accessibility and visual design. Other
reviewers hold those. I touched the reliability bins and the backtest artifact only where the
interface makes a claim from them.

## Strengths

### The caveat and a help resource are the first thing on the page and cannot be removed silently
- Where: `WhatThisIs.js:31-54`, `App.js:218`, `App.test.js:313-331`
- What and why: it renders before any team is picked, during the first request, and on every error
  path, which is the specific failure round 1 described. It is `role="note"` rather than MUI's
  default `role="alert"`, with the reasoning written down at `:27-30`, so it does not interrupt a
  screen reader on every load. Two tests pin it, including one that pins it through a rejected
  fetch, which is where the old footer version vanished.
- Fix: none needed.

### The interval was built, measured and refused
- Where: `probability_intervals.json` (`verdict.decision: "neither"`, `measured_coverage: 0.8571`,
  `nominal: 0.95`), `BucketCheck.js:9-31`
- What and why: this is the best thing in the build for this lens. A 95 percent band that covers 86
  percent of the time is a lie with a number on it, and shipping nothing was the right call. What
  ships instead is a statement about a group of past games, worded so it cannot be read as a
  corrected probability ("It is not a range for tonight: this game is one result, and one result is
  either a win or a loss"), and it withholds itself entirely when the prediction is an
  extrapolation.
- Fix: none needed. Record the refusal in `REBUILD_NOTES.md` and in `limitations`.

### The strength word can no longer contradict the number above it, and a test says so
- Where: `app.py:515-541`, `test_api_contract.py:144-183`
- What and why: the quantity that carries the adjective and the quantity that carries the comparison
  were separated, the adjective was made monotone in the thing the reader can see, and the toss-up
  sentence was re-pointed at 0.5. Round 1's worst finding is gone, and the specific cases from round
  1 (0.500, 0.583, an away favourite at 0.597) are in the test file.
- Fix: none needed beyond banding the displayed number, under Regressions.

### The extrapolation path changes register instead of adding a footnote
- Where: `ProbabilitySplitBar.js:101-103`, `:214-217`, `:224-253`, `app.py:1265-1283`
- What and why: when the inputs leave the fitted range the percentages go grey and are labelled
  "estimate, not calibrated", the baseline chip and the frequency sentence are withheld because both
  are claims about frequency, the warning names the offending features in standard deviations, and
  the honesty panel says in words that none of its own figures describe the number on screen
  (`ModelHonestyPanel.js:79-85`). Withholding a sentence rather than hedging it is the harder and
  better choice.
- Fix: none needed.

### The backtest is labelled a backtest, in the heading and in an alert
- Where: `TrackRecordPanel.js:32-52`, `:83-106`
- What and why: a tier table reads as a tipster's record, and the component's own docstring says so.
  The alert states that nothing was published before tipoff, that nobody waited, that the data stops
  on a fixed date and that the record does not grow. The closing line, "A label that was right 7
  times in 10 was also wrong 3 times in 10, and those three are not spread out politely", is the
  best sentence in the product.
- Fix: none needed. Populate the table it introduces.

### The what-if has a cap, and the cap explains itself
- Where: `overrides.js:1-21`, `App.js:122-128`
- What and why: four per side, with a comment recording the measured reason (the inputs land tens of
  standard deviations out and the app answers 99.3 percent in the same confident type), and a
  message to the user that says why rather than just refusing.
- Fix: none needed in the UI. Note that `/api/predict` itself has no four-per-side cap, so the cap
  is a product decision in one client rather than a property of the service; the extrapolation
  labelling is what covers the API path.

## Urgent (fix now)

### Verify the gambling helpline, record the check, and pin the digits
- Where: `WhatThisIs.js:44-45`, comment at `:22-25`, `App.test.js:320-321`
- What and why: see the Regressions entry. A crisis resource that only a code comment vouches for is
  the one defect in this audit with a direct path to real harm, and it is cheap to close.
- Fix: a human confirms the number and the link against the source, writes what was seen and the
  date into a file under `docs/`, and a test pins both "1-800-MY-RESET" and "697-3738" so an edit
  cannot pass silently. Put the number in the README disclaimer too, so the two have to move
  together. Consider stating the date of the check in the interface, as the component already does
  in its comment.

## Should fix

### The tier table that answers "how often is Strong right" ships empty and says nothing
- Where: `Back-End/artifacts/20261118T162425Z_c08071d/track_record.json`
  (`segments[].by_tier.available: false`, `segments[].biggest_misses.available: false`),
  `TrackRecordPanel.js:134-176`, `:178-219`, `Front-End/src/lib/trackRecord.js:210`
- What and why: this was round 1's single most effective available harm-reduction change, the code
  to compute it is good and tested, and the artifact carries a clear reason for its absence ("this
  segment was rebuilt from the aggregates in metrics.json, which hold no per-game probability,
  outcome, team or date; run `python -m nba.train.run_training` to emit the per-game record"). The
  front end reads `note`, `caveat` and `description` and not `reason`, so that explanation never
  reaches the screen. The reader sees a panel showing pooled accuracy and no per-label record, with
  nothing saying the per-label record exists and is missing. Meanwhile the labels "Strong" and
  "Clear" are on every prediction.
- Fix: regenerate the bundle with the per-game record so `by_tier` and `biggest_misses` populate.
  Until then, read the artifact's `reason` in `readTrackRecord` and render it where the table would
  have been, so the absence is a stated fact rather than a blank space.

### The frequency phrase is still out of ten and still collapses a ten-point span
- Where: `narrative.py:206-215`, rendered at `ProbabilitySplitBar.js:255-257` and
  `shareText.js:68-69`
- What and why: 0.55 through 0.65 all produce "about 6". With the headline now rounded, a 55 percent
  card prints "55%" and "about 6", five points apart, both looking like round numbers from the same
  source. The loss count is still not stated, and the frequency framing is the single most effective
  way to communicate uncertainty to a non-technical reader, so getting it wrong here costs more than
  it would anywhere else on the page. No test pins the function.
- Fix: `n = int(round(p * 100))` and return "If these two played 100 times under these conditions,
  the model expects {side} to win about {n} and lose about {100 - n}." Pin it at 0.55, 0.62 and
  0.75. Derive it from the same rounded probability the headline prints, so the two cannot disagree.

### Delete or derive the middle-versus-ends claim on the calibration curve
- Where: `ReliabilityCurve.js:203-204`
- What and why: see Regressions. It is a static claim about measured data, it is contradicted by the
  measured data once the component's own thin-bin rule is applied, and it errs toward reassurance
  about the band where most predictions sit.
- Fix: cut the clause. The two derived sentences above it already do the work, and they update when
  the model is refitted.

### The batch summary has no caveats attached to it
- Where: `app.py:1547-1573`, `app.py:1663-1674`
- What and why: see Regressions. The one response shape in this product designed for ranking is the
  one with nothing qualifying the numbers.
- Fix: add `state_as_of`, `schedule_assumed` and `frequency_phrase` per item and one `disclosure`
  string to the envelope, taken from the same constant the interface uses.

### `game_class` is hardcoded while `gameDate` is now honoured
- Where: `app.py:1183`, against `app.py:1163-1166` and `spec.py:76-81`
- What and why: the limitation text is excellent and ships on every response, but a caller who
  supplies a postseason date now gets rest derived from that date and a context that says regular
  season, and nothing in the response marks the mismatch. The measured size of what is omitted is in
  the repo: a home win rate of 0.6447 in the playoffs against 0.6164 in the regular season
  (`docs/REBUILD_NOTES.md:273`). A reader who supplied a June date has told the product something it
  quietly ignored.
- Fix: derive the class from the supplied date, and when it is not regular season either refuse with
  a typed error or return an explicit warning field and hoist `REGULAR_SEASON_ONLY_LIMITATION` to
  the front of `limitations`, as the extrapolation note already does at `app.py:1316-1319`.

### The pasted summary and the shared link are both less careful than the page
- Where: `shareText.js:59-112`, `Front-End/public/index.html:10-13`, `overrides.js:35-38`
- What and why: three small leaks in the same direction. The text drops the no-news line while
  keeping the accuracy figure; the link preview says "Calibrated NBA win probabilities" with no
  caveat; the what-if banner tells a link recipient that they marked the players out. Each is the
  product's own framing travelling without its qualifiers.
- Fix: push the no-news constant into the share text; add "Not betting advice." to the meta
  description; say "marked out in this link" until the reader toggles something.

## Nice to fix

### `edge_over_baseline` is still in the public response
- Where: `app.py:1366`, `predictionFields.js:161`
- What and why: the UI no longer says "edge" anywhere, which was the main harm channel, but the
  field name is still in the contract and any other consumer of this API will read it as expected
  value against a price. The replacement block already exists beside it.
- Fix: drop the field, or rename it `distance_from_base_rate` and keep the old spelling as a
  deprecated alias with a note in the response, since the front end already prefers
  `baseline_distance`.

### The tier chip still looks the same across three of the four bands
- Where: `ProbabilitySplitBar.js:209`
- What and why: the colour is still binary and every variant is outlined, so "Slight lean" and
  "Strong" are the same object and the distinction survives only in a word people skim. Less serious
  than in round 1, because the chip now names the team and a number sits beside it.
- Fix: escalating weight at a constant hue, so it reads as intensity and not as good news.

### The assumed rest factor still prints a number
- Where: `KeyFactorsPanel.js:191-195`, `:246`
- What and why: the bar is greyed, chipped "assumed, not measured" and its sentence says the factor
  is telling you nothing about this game, which is the fix round 1 asked for. It also still prints
  the log-odds value to the right of the label, so a constant that is identical for every matchup in
  the product appears as a per-matchup measurement in the one column a reader would compare across
  factors.
- Fix: print "no measured value" in the number slot while `assumed` is set, and keep the greyed bar
  for position.

### The baseline label geometry has never been looked at
- Where: `ProbabilitySplitBar.js:174`, `:187`
- What and why: text baseline at `y="43"` inside `height="44"`. I expect it is fine because the
  string has no descenders, but round 1 flagged it, nothing has changed, no test renders it, and if
  it ever does clip, the best honesty device on the page disappears while the probability stays.
- Fix: raise the SVG to 56 and the label to `y="50"`, or confirm it in a browser at 375px and 1440px
  and write the date of the check in the comment.

### The limitations list still has no entry for the absent interval
- Where: `app.py:1300-1310`
- What and why: the product refused to draw a band, measured why, and the reader never learns that
  the refusal happened. "This probability has no uncertainty interval, and the one that was measured
  covered 86 percent of cases against a nominal 95, so none is drawn" is a stronger trust signal
  than any disclaimer in the product.
- Fix: add the item, sourced from `probability_intervals.json` so it cannot go stale, and include
  the elapsed days in the "Team state is as of" item at `app.py:1309`.

### The counter-case is still only at the foot of the Why tab
- Where: `narrative.py:186-203`, rendered in `KeyFactorsPanel.js`
- What and why: round 1's improvement item, unchanged. It is the strongest protective copy in the
  product and it ends every time with the right warning about late scratches. A reader who takes in
  the headline and stops never sees it. The `NO_NEWS` line now carries the injury half of it, which
  is why this is no longer a should-fix.
- Fix: render a one-line version under the split bar; the data is already in the same response
  object the bar receives.

## New things to add

### The realized rate for the label, beside the label
- Where: new, `ProbabilitySplitBar.js` near `:209-217`, from `by_tier` once populated
- What and why: the chip says "Strong: Boston Celtics". The question that word provokes is answered
  on another tab, in a table that currently does not render. Putting the count next to the word
  ("this label has been right k of n times on games the model never saw") turns an adjective into a
  checkable claim at the point of decision, and `tiers.py` already computes the count, the Wilson
  interval and the `wrong_per_10` figure.
- Fix: thread the tier row for this prediction's tier into the bar, render the count, and fall back
  to nothing when the record is unavailable.

### A log of predictions made before the game
- Where: new, beside `Back-End/nba/evaluate/track_record.py`
- What and why: round 1 asked for this and the honest answer the project gave is that the snapshot
  has no future games in it, recorded in the artifact's own `protocol.not_a_live_log`. That is the
  right answer today and it is also the ceiling on every reliability claim the product can make.
  The moment a data source lands, an append-only log of what was served, when, and at what
  probability is what turns a replay into a record.
- Fix: write the served probability, tier, matchup, `state_as_of` and `build_id` for every
  `/api/predict` call to an append-only file now, before results exist, so the file starts
  accumulating the day the data does. Serve it only once n is large, and say it is noise until then.

### A scheduled check of the external resource
- Where: new, as a CI job or a dated checklist in `docs/`
- What and why: every other claim in this product is pinned by a test against an artifact in the
  repository. The one claim that depends on the outside world, and the one with the most direct
  consequence if it goes wrong, is pinned by a comment. The component's own docstring already says
  "if this block is ever more than a year old, check it again", which is the right instinct with no
  mechanism behind it.
- Fix: a test that fails once the recorded check date is more than six months old, so the project
  finds out before a reader does.

### A short "if you are thinking of betting on this" block
- Where: `ModelHonestyPanel.js`, after the stat row
- What and why: round 1 proposed this, the paragraph that replaced the market comparison does part
  of it, and the three specific facts are now all derivable from artifacts in the bundle: the
  realized loss count in the top tier, the largest per-bin calibration gap with its range and n, and
  the measured interval refusal. Three sentences of arithmetic are more protective than any amount
  of disclaimer, because they are checkable.
- Fix: generate the bullets from `track_record.json`, `metrics.json` and
  `probability_intervals.json` rather than writing them, so they cannot drift from the build.

## Notes for the next review

- Recomputable claims in this report: the per-bin calibration gaps come from `metrics.json`
  `holdout.reliability` as `(observed_rate - predicted_mean) * 100`; the worst solid bin is the 0.5
  to 0.6 bin at 2.72 points on 999 games with `THIN_BIN = 200`; the frequency-phrase collapse was
  evaluated by importing `nba.explain.narrative.uncertainty_phrase` and calling it; the empty tier
  table is `segments[].by_tier.available` in `track_record.json`; the staleness of 347 days is
  2025-12-07 to 2026-11-19.
- The two items most likely to regress silently are now the helpline digits and the frequency
  phrase, because neither is pinned by a test. The disclaimer and the tier thresholds, which were
  the exposed pair in round 1, are both covered now.
- If `by_tier` is populated before the next round, check that the bands in
  `nba/evaluate/tiers.py:23-28` still match `api/app.py:515-517`. The drift test exists
  (`Back-End/tests/test_track_record.py`), but the UI reads the labels from the artifact and the chip
  from the API, so a mismatch would show as a table describing a word the product no longer uses.
- Worth checking next round: whether the front end starts sending `gameDate`. The rest derivation is
  correctly gated on a caller-supplied date, so that wiring is now safe, but `game_class` is still
  hardcoded "2" and the postseason gap is measured and unflagged. That is the next thing to become
  live by accident.
- `/api/teams` still returns an `elo_rank` that no interface shows (`app.py:1065`). Unchanged from
  round 1, and still the thing to watch if a power-ranking view is ever added: a bare ordering would
  need the same treatment the tier labels got.
- I did not open a browser in this round either. The baseline-label geometry finding and anything
  about rendered contrast remain inferences from source.

## Independent verification

An independent skeptic re-opened each cited file and line, ran the backend functions where they
could be called, checked the claimed regressions against commit 4be4a16 with `git show`, and in one
case checked the external source the product cites. Verdicts below. Nothing else in this file was
altered.

### 1. "Verify the gambling helpline, record the check, and pin the digits"

Verdict: Partly. Corrected severity: nice to fix.

The repository half of the claim holds exactly as written. A repository-wide grep for `697-3738`,
`MY-RESET`, `522-4700`, `GAMBLER` and `426-2537` returns the digits in one non-review file,
`Front-End/src/components/WhatThisIs.js:44-45`. Nothing under `docs/` records the check; the only
other mentions of a helpline in prose are `README.md:181` and `START_HERE.md:179`, neither of which
carries a number. `Front-End/src/App.test.js:315-322` asserts two prose fragments and
`toHaveAttribute('href', 'https://ncpgambling.org/help-treatment/')`, so the digits are editable
with the suite green. All verified.

What breaks the claim is the part the reviewer declined to check. The digits are correct. Fetching
the exact URL the component links to, `https://ncpgambling.org/help-treatment/`, returns the
National Problem Gambling Helpline as "Call. 1-800-MY-RESET" with 1-800-697-3738 in digits, and
`https://ncpgambling.org/help-treatment/national-helpline-1-800-522-4700/` gives the same number at
a URL still named after the old one. 1-800-522-4700 now appears on NCPG's own pages only inside the
SMS terms. NCPG runs a published helpline modernization project, which is what the comment at
`WhatThisIs.js:24-25` refers to when it says the number changed during 2025. So the comment is
accurate, the number dialled by a person in crisis reaches the service the component names, and the
reviewer's two remembered numbers are the stale ones.

That demotes this from "the one defect in this audit with a direct path to real-world harm" to a
process gap: a correct string with no test and no dated record, in a file whose own comment already
says to re-check it. The fix the reviewer proposes is still the right fix and still cheap. It is
hygiene against a future silent edit or a future NCPG change, not remediation of a live hazard.

### 2. "A new calibration caption tells the reader the model is most reliable where it is least reliable"

Verdict: Refuted. Corrected severity: nice to fix.

The per-bin arithmetic is right and I reproduce it from `holdout.reliability` in
`Back-End/artifacts/20261118T162425Z_c08071d/metrics.json`. Gaps in percentage points, bin then n
then gap: 0.0-0.1, 5, 8.42; 0.1-0.2, 111, 2.77; 0.2-0.3, 368, 1.26; 0.3-0.4, 547, 2.55; 0.4-0.5,
825, 0.35; 0.5-0.6, 999, 2.72; 0.6-0.7, 969, 0.13; 0.7-0.8, 665, 0.61; 0.8-0.9, 379, 0.35; 0.9-1.0,
45, 0.61. The worst bin with at least `THIN_BIN = 200` games is indeed 0.5-0.6 at 2.72 points on
999 games.

The conclusion does not follow from it. The caption's claim is comparative, middle against ends, and
it survives every aggregation I tried. Taking the middle as 0.4-0.7, which holds 2793 of 4913 games
or 56.9 percent, the games-weighted mean absolute gap is 1.121 points against 1.308 for everything
else, and 1.223 for everything else restricted to bins of at least 200 games. The simple mean per
bin is 1.067 against 2.367. The claim that the sentence "is only true if you count the 0.0 to 0.1
bin" is false on two counts: the 0.1-0.2 bin is 2.77 points off, worse than the worst middle bin,
and dropping both thin tails still leaves the middle closer. The second half of the sentence, "at
the ends where few do", is literally true of the shipped bins, where the four end bins hold 5, 111,
379 and 45 games against 825, 999 and 969 in the middle.

The reviewer also read too narrow a window. The clause at `ReliabilityCurve.js:202-204` is the tail
of one paragraph that begins at `:193`, and `:197-201` already names the worst bin dynamically from
`reliabilityHighlights`: "The furthest it has been off, among groups with at least 200 games, is the
group it gave about 55%, where the home team won 58% of the time." So the component states the
2.7-point middle bin immediately before the clause accused of concealing it, which also removes the
claimed contradiction with `ModelHonestyPanel.js:50-52`. Both statements are true at once: the
single worst solid bin sits in the middle, and the middle is on average closer than the ends.

What survives is small and is not a regression. `ReliabilityCurve.js` does not exist at 4be4a16
(`git cat-file -e 4be4a16:Front-End/src/components/ReliabilityCurve.js` fails), so this is a new
component with one hardcoded comparative clause among derived ones. Deriving it would be tidier.
Nothing on screen misleads.

### 3. "The batch route is a slate-screening surface whose summary carries none of the caveats"

Verdict: Partly. Corrected severity: nice to fix.

The mechanical claim is accurate. `_batch_summary` at `Back-End/api/app.py:1547-1573` returns
exactly thirteen keys and none of them is a caveat: no `limitations`, no `state_as_of`, no
`frequency_phrase`, no schedule-assumed flag. The envelope built at `app.py:1666-1675` carries
`count`, `ok_count`, `error_count`, `max_matchups`, `max_content_bytes`, `order`, `status_policy`
and `results`, and no disclosure string. `MAX_BATCH_MATCHUPS = 32` at `app.py:179`. The route is new
in this round: `git show 4be4a16:Back-End/api/app.py` has no `predict/batch` and no `_batch_summary`.

The framing is overstated. "Slate-screening surface" implies something a reader can reach, and
nobody can. A grep for `predict/batch` across `Front-End/src` returns nothing, so there is still no
list, sort, screen or multi-matchup view in the front end, which is the premise round 1's
verification actually rested on; reaching this route means writing your own client against a
CORS-allowlisted local API. Each item sets `entry["prediction"] = payload` at `app.py:1659`
immediately after `entry["summary"]`, in the same object, so the qualifiers are one key away rather
than in a separate call, and the docstring at `:1547-1552` states that the summary exists so a
caller does not have to walk the full payload to read a probability, which is an index, not a
replacement. `calibrated`, `extrapolated` and `is_toss_up` are all in the summary, which is the
subset that actually changes how a number should be read. The reviewer concedes both of these points
in the body and then grades on the shape anyway.

Adding `state_as_of` and a one-line disclosure to the envelope is a cheap improvement. It is not a
responsible-use defect in a route with no client.

### 4. "The gambling helpline number is new, load-bearing, and verified by nothing in the repository"

Verdict: Refuted. Corrected severity: nice to fix, and not a regression.

This is claim 1 restated as a regression, and the regression does not exist in either direction.
Round 1's S7 was that nothing acknowledged gambling harm or pointed anywhere. What landed is a
correct number: `https://ncpgambling.org/help-treatment/`, the exact page `WhatThisIs.js:46` links
to, publishes 1-800-MY-RESET and 1-800-697-3738 today, and NCPG's own page at the
`national-helpline-1-800-522-4700` URL gives the same digits. The reviewer's inability to corroborate
from memory is a fact about the reviewer's memory, not about the string. Adding a working helpline to
a product that previously had none is an improvement, and filing it under Regressions inverts it.

The repository-hygiene residue is real and is already claim 1: one occurrence of the digits, no
dated record under `docs/`, and `App.test.js:320-321` pinning the href rather than the number.
Carrying the same item twice, once as a finding and once as a regression, double-counts it against
the grade.

### 5. "The strength bands cut the unrounded probability while the reader sees whole percentages"

Verdict: Partly. Corrected severity: nice to fix.

The mechanism is real and I reproduced it by importing the shipped function. With
`PICK_STRENGTH_BANDS` at `Back-End/api/app.py:508-512` and `_pick_strength` at `:518-541`, calling it
directly gives 0.5995 as "Slight lean" and 0.6004 as "Clear", both rounding to 60 percent under
`wholePercentPair` at `Front-End/src/lib/predictionFields.js:78-86`; 0.6795 and 0.6804 both print 68
with "Clear" then "Strong"; 0.5495 and 0.5504 both print 55 with "Toss-up" then "Slight lean". The
frequency arm checks out too: `round(0.549 * 10)` is 5 and `round(0.551 * 10)` is 6, both under a
printed 55 percent.

The claim that round 1 could not produce this is false, and that is the part doing the work in the
severity. At 4be4a16 the headline was `(v * 100).toFixed(1)` (`git show
4be4a16:Front-End/src/components/ProbabilitySplitBar.js`, line 25) and the tier came from
`_confidence(p, base)` with cuts at 0.03, 0.08 and 0.15 from a 0.5530 base rate, that is at p =
0.5830, 0.6330 and 0.7030. So 0.58295 and 0.58305 both printed "58.3%" and read "coin flip" then
"lean". Identical number, different word, in round 1. Rounding to whole percentages widened the
ambiguous window from about 0.1 of a point to about 1 point; it did not create it, and any binning
of a continuous quantity has this property at every edge. What is genuinely new is only the
frequency-phrase arm, because round 1 printed 54.9 against 55.1 and distinguished the two cards.

Banding the displayed quantity is a reasonable change. Calling the general case a round 2 regression
is not supportable.

### 6. "The baseline-distance chip keeps a tenth of a point the headline just gave up"

Verdict: Partly. Corrected severity: nice to fix.

The arithmetic inconsistency is exactly as described. `_baseline_distance` at
`Back-End/api/app.py:544-556` returns `abs_points` as `round(abs(d) * 100.0, 1)`;
`predictionFields.js:157-163` converts it back to a fraction and `ProbabilitySplitBar.js:215-217`
renders the label `(v.baselineGap * 100).toFixed(1)` followed by "points from the home-court
baseline". One decimal place, from the same probability the headline just rounded, on a
per-prediction quantity rather than an aggregate. The docstring carve-out at
`predictionFields.js:68-71` is indeed about measured aggregates over thousands of games.

Two things take the force out of it. The rendering is a `size="small"` outlined MUI Chip below the
bar, not "the most confident typeface in the product", which is the specific objection the
whole-percent docstring makes about the headline; the chip is secondary text by construction. And it
is withheld entirely when the prediction is out of distribution, since the guard at `:215` is
`!off && v.baselineGap != null`, so the case where a spurious decimal would matter most never
renders it. A precision mismatch in a secondary chip is a tidiness defect, not a confidence defect.

### 7. "The pasted summary drops the one limitation the page prints in bold"

Verdict: Confirmed. Corrected severity: nice to fix, and not a regression.

Verified by reading `Front-End/src/lib/shareText.js:36-112` line by line. The `lines` array picks up
the whole-percent pair, the extrapolation paragraph or the strength word plus `frequency_phrase` plus
the toss-up sentence, the game day, the state day with the age in days past `STALE_AFTER_DAYS`, the
assumed-schedule sentence, the what-if count, the top two factors by `Math.abs(logodds)`, the
holdout accuracy with the always-home baseline, the url, and the closing "Probabilities, not
forecasts. Even a strong lean loses often, and nothing here is betting advice." The string `NO_NEWS`
rendered in bold at `ProbabilitySplitBar.js:220-222` is nowhere in the module, and `counter_case` is
not reachable through `topFactors`, which sorts by magnitude. The docstring at `:8-10` does promise
that everything the interface attaches to the number travels with it. So the gap is real and the
docstring is the right place to hold it to.

Two corrections to the weight. The share text is new in this round, so no behaviour regressed; the
alternative to it was a screenshot, which carried none of these qualifiers. And "more confident than
the page it came from" overstates what is missing: the text still ships five distinct caveats plus an
explicit betting-advice line, and the product-level statement at `WhatThisIs.js:38` already tells
every reader that no injury or lineup news is in the model. One sentence out of a careful set is a
nice-to-fix, and the proposed shared-constant fix is correct.

### 8. "A shared what-if link tells the recipient that they marked the players out"

Verdict: Partly. Corrected severity: nice to fix.

The copy defect is real. `whatIfSentence` at `Front-End/src/lib/overrides.js:34-38` interpolates
"marked out by you", `App.js:289-291` renders it whenever `outCount > 0` regardless of where the
overrides came from, and `readUrlState` at `urlState.js:58-80` reconstructs up to
`MAX_OUT_PER_SIDE = 4` ids per side from `out_home` and `out_away` on mount. A recipient therefore
sees an attribution that is wrong about who performed the action, and the share text does say
"marked out by hand" at `shareText.js:95-96`.

The second half of the claim is wrong. The recipient is not blind to the absences: `nameOf` at
`Front-End/src/components/PlayerImpactPanel.js:60` falls back from `outNames[id]` to the literal
string "player" followed by the id, so a link-restored override renders a chip reading "player 101"
and the limitation is a missing name, not a hidden scenario. The `urlState.js` docstring at `:27-32`
already states this as a known limitation and explains why the id rather than the name is the right
thing to carry. The substantive caveat in the banner, "This is not a measured matchup, and it gets
less reliable the more players you take out", is present and correct for the recipient. One wrong
pronoun beside an accurate warning is a copy fix.

### 9. "The corrected REBUILD_NOTES line is already stale in the other direction"

Verdict: Confirmed. Corrected severity: nice to fix.

Both halves check out. `docs/REBUILD_NOTES.md:276-279` reads "It is not on the headline probability.
Three disclosures, not every panel.", and `ProbabilitySplitBar.js:160-170` renders "Team and roster
data is from {day}, {n} days ago." directly under the matchup header in `ink.caution` at 600 weight
once `stale` is true, which is the headline card. So the correction now understates the product by
one disclosure. `:274-275` still reads "No 80% probability interval yet. The honest construction is
the empirical spread of holdout outcomes per predicted-probability bin; it must be built and
validated before the UI draws one", and
`Back-End/artifacts/20261118T162425Z_c08071d/probability_intervals.json` shows that construction was
built from exactly that source (`source: reliability_tables`, `provenance.rebuilt_from: metrics.json
holdout_per_season reliability tables`), validated at `verdict.measured_coverage: 0.8571` against
`nominal: 0.95`, and refused with `verdict.decision: neither` and `render_interval_in_ui: false`.

One nuance the reviewer did not state: the open bullet asks for an 80 percent interval and the built
artifact is nominally 95 percent, and `method.no_band_on_estimate` records that no band is placed
around the predicted probability at all. So the bullet is not strictly contradicted so much as
overtaken, and the right edit records the refusal and the reason a per-prediction band is not
checkable, rather than simply ticking the item off. Documentation only, no user-visible effect, and
the reviewer's own description of it as harmless to a user is the correct weight.
