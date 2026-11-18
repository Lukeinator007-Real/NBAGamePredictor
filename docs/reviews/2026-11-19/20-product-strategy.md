# Product Strategy Review, round 2: NBA Game Predictor

Reviewer: 20-product-strategy (product manager and strategist).
Commit e7412c2, branch main. Review date: 2026-11-19. Round 1 reviewed 4be4a16 on 2026-11-17.

## Grade: 5/10 (round 1: 4.5)

Half a point, and I want to be precise about what bought it and what did not.

What bought it is honesty made visible where the user actually looks. The date of the data now
sits on the verdict card with its age in days and a warning past two weeks
(Front-End/src/components/ProbabilitySplitBar.js:160-171), not on the third tab. Rest and
back-to-back are labelled as assumptions in the sentence, on the bar, in the chip, in the API's
own `schedule` block and in the copied text (Back-End/nba/explain/narrative.py:124-133,
Back-End/api/app.py:1104-1106, Front-End/src/components/KeyFactorsPanel.js:8-10). The front door
describes the model that ships (README.md:1-40). A matchup is now a link
(Front-End/src/lib/urlState.js:1-33). The calibration curve, a backtest panel that calls itself a
backtest, and a "what happened when it said something like this" line under the headline
(Front-End/src/components/BucketCheck.js:47-60) turn the project's one differentiator, measured
self-knowledge, into something a reader can see rather than something a maintainer can assert.
The refusal to ship a 95 percent band at 0.857 measured coverage
(Back-End/artifacts/20261118T162425Z_c08071d/probability_intervals.json, verdict.reason) is the
single most product-mature decision in the repository.

What did not move is the product. There is still no notion of a real game: the route list is
health, model, teams, predict, predict/batch, track-record, coverage
(Back-End/api/app.py:1931-1934), and none of them answers "who plays tonight". The snapshot still
ends 2025-12-07 (Back-End/artifacts/20261118T162425Z_c08071d/metadata.json, state_as_of), 347 days
back, and Back-End/scripts/refresh_state.py still contains no fetch of any kind. It is still two
terminals and 127.0.0.1 (START_HERE.md:21-33, Back-End/api/app.py:1975), so the shareable link
that was just built is a localhost URL that nobody else can open. The first screen is still an
outlined box containing one sentence of instructions (Front-End/src/App.js:259-265). Two clicks to
first insight, zero reasons to come back tomorrow.

Against that, three things pull down. A feature added in direct response to my round 1 note, the
team record beside the probability, is dead on arrival against the real server payload, and 224
green front-end tests did not notice because the fixture they test against is a shape the server
stopped producing. The "wins about 10" phrase I flagged in round 1 still ships on two real
matchups. And the verdict card now carries three uncertainty statements that contradict each other.

5/10 is "significant problems" on this scale, and that is the right band: this is a markedly more
honest demonstration of the same demo, not yet a product with a user.

### What would raise this by 1 point
- Fix the record seam and the fixture behind it, so the feature works and the seam cannot kill the
  next one silently (ProbabilitySplitBar.js:108-111, Front-End/src/lib/samplePrediction.js:24).
- Cap the frequency phrase so nothing reads 10 out of 10, on screen and in the copied text
  (Back-End/nba/explain/narrative.py:213).
- Make the three uncertainty statements on the verdict card agree with each other.
- Land on a prefilled matchup instead of an instruction box (App.js:259-265).
- Surface the track record artifact's own `reason` strings when the tier table and the misses are
  unavailable, rather than silently rendering neither.

### What would raise this by 3 points
- A real slate: schedule ingest, GET /api/games?date=, and a default "Today" view, so the first
  interaction needs no team picking.
- `state_as_of` within a couple of days, produced by a fetch that runs on a schedule.
- One command, one URL, reachable by a second person, so the share link can actually travel.
- `gameDate` as a real control in the UI, so rest and back-to-back stop being assumed. The server
  half is already built (Back-End/api/app.py:1158-1166); the client never sends it.
- The track record emitted with per-game rows, so accuracy by strength label and the biggest misses
  actually ship rather than being withheld with a reason nobody reads.

## Round 1 findings, re-checked

Where the independent verifier narrowed a claim, I re-checked the narrowed version.

| Finding (round 1 section) | Verdict | Evidence |
|---|---|---|
| U1. Stale state presented as current; narrowed to "the two tabs a casual reader sees are undated, and no machine-readable staleness field exists" | Partly | Fixed for the reader: ProbabilitySplitBar.js:88-91 computes the age and :160-171 prints "Team and roster data is from 7 Dec 2025, 347 days ago" in caution colour past the 14-day threshold at Front-End/src/lib/predictionFields.js:55. Still open as a contract: I called /api/predict in process and the `meta` block carries `state_as_of` and no age field. `state_age_days` exists only on /api/health (Back-End/api/app.py:952-971, :1012). |
| U2. Hard-coded rest printed as a fact about the game | Fixed | narrative.py:128-133 now returns "No game schedule is loaded, so rest and back-to-backs are assumed neutral and equal for both teams. This factor is not telling you anything about this game." app.py:1104-1106 returns `rest_days: null` and `is_back_to_back: null` with `rest_assumed: true`; I confirmed those nulls in a live payload. KeyFactorsPanel.js:200-206 greys the bar and chips it "assumed, not measured"; shareText.js:88-92 carries the assumption into the copied text. |
| U3a. "wins about 10 out of 10"; narrowed to a real, cheap rounding defect | Open | narrative.py:213 is still `n = round(p * 10)`. I enumerated all 870 ordered pairs through the real serving path: four produce "the model expects Oklahoma City Thunder to win about 10." Two of those four are suppressed on screen because they are flagged extrapolated (ProbabilitySplitBar.js:254), but okc vs nop at 0.9647 and okc vs bkn at 0.9518 are not flagged, so the phrase reaches the screen and the clipboard for two real matchups. |
| U3b. Tier labels devalued, 56.1 percent "Strong edge"; flagged as a separate lower-priority question | Partly | The bands were rebased onto the favoured side's own probability and are monotone by construction (app.py:72-76), so the label can no longer contradict the number, which was the sharper half of the complaint. The dilution is only partly addressed: over the same 870 pairs I measure 433 "strong" (49.8 percent), 193 "clear", 112 "slight_lean", 130 "toss_up", 2 "extrapolated". Still not quantile-derived, and still no definition of "Strong" anywhere a reader can reach. |
| U4. README documents the broken predecessor | Fixed | README.md:1-40 describes the shipped logistic model with the current measured table, README.md:110-121 names the legacy pipeline as do-not-run and says the ~62 percent figure came from it, README.md:124-139 gives the real run commands and states that scripts\train_model.bat was deleted. `ls scripts` confirms it is gone. Back-End/tests/test_docs_truth.py parses the table against the bundle, so the numbers cannot drift silently. |
| S1. No core loop, because there is no real game | Open | Routes at Back-End/api/app.py:973, :1022, :1046, :1453, :1608, :1904, :1915 plus root. No schedule, no slate, no date listing. The word "slate" does not appear in docs/FUTURE_IMPROVEMENTS.md, so it is not even tracked. |
| S2. Nothing persists, so nothing can be shared | Fixed | Front-End/src/lib/urlState.js implements ?home=&away=&out_home=&out_away=, read once on mount at App.js:63-69 and mirrored with replaceState at App.js:80-82, with unknown codes dropped and override lists capped. CopySummaryButton.js:46-48 puts the current URL into the copied text. |
| S3. /api/teams and /api/model built and invisible | Partly | /api/model is now consumed (Front-End/src/hooks/useModelInfo.js:89) and drives ReliabilityCurve. /api/teams is still consumed by nothing: it appears in useModelInfo.js:8 only as a route never to probe, and no fetch anywhere targets it. The league power-ranking view remains free money on the table. |
| S4. The one date control is dead on arrival | Partly | Server half now real: app.py:1158-1166 passes a caller-supplied date into state_from_dict and only then derives measured rest, deliberately refusing to re-invent it from the snapshot date. Client half unchanged: usePrediction.js:89-93 posts only homeTeam, awayTeam and overrides, and there is no date control in the UI, so in the product `schedule.assumed` is true on every request I made. |
| S5. First session shows nothing until the user does work | Open | App.js:259-265 is still an outlined Paper containing "Pick a home and an away team to see a prediction and the reasoning behind it." No prefilled marquee matchup. The 350 ms debounce did go (usePrediction.js:11), so the second click is now instant. |
| S6. No feedback loop proving the model was right | Partly | Two real additions: TrackRecordPanel (ModelHonestyPanel.js:132-137) and BucketCheck beside the headline (App.js:295). But the shipped artifact withholds exactly the parts I asked for: in Back-End/artifacts/20261118T162425Z_c08071d/track_record.json the holdout segment has `by_tier.available = false`, `biggest_misses.available = false` and `games.included = false`, each with the reason "this segment was rebuilt from the aggregates in metrics.json". So there is still not one concrete resolved game a reader can scan. |
| N1. Team records computed, returned, never displayed | Regressed | The display was added and does not work. See Regressions below. |
| N2. Toggling a player out costs a round trip and a debounce | Partly | Debounce removed (usePrediction.js:11), previous result kept visible rather than blanked (App.js:287-288). No `swing_if_out` anywhere (grep across Back-End and Front-End returns nothing) and no before/after delta, so the reader still has to remember the old number. |
| N3. Confidence tier labels not anchored to anything a user can check | Partly | Rebased and monotone (app.py:72-76). Not quantile-derived, no tooltip stating the rule, and Front-End/src/lib/glossary.js defines elo, logodds, gamescore, accuracy, logloss, brier, ece, auc, backtest and holdout but not "Strong" or "Clear". The jargon is explained and the plain-English label that actually drives the reader's conclusion is not. |
| N4. No head-to-head context anywhere | Open | grep for "head.to.head" and "h2h" across Front-End/src, Back-End/api and Back-End/nba returns nothing. Tabs are still three (App.js:35). |
| I1. Turn the Model tab from a report card into a trust-builder | Fixed | Tab renamed "How reliable?" (App.js:35), the reliability curve is rendered (ModelHonestyPanel.js:120-130), the ECE number carries its worst-bin gap in words (ModelHonestyPanel.js:51-54), the unsourced betting-market comparison was removed and replaced with a measured baseline plus an explicit "never scored against a line" (ModelHonestyPanel.js:109-118), and technical words are click-to-define. |
| I2. Make the Players tab the hero | Open | Tab order unchanged: Why, Players, How reliable? (App.js:35). No compact player summary in the verdict card, and the log-odds bars are still the default first tab rather than behind a "show the math" toggle. |
| I3. Probability-space translation alongside log-odds | Partly | Real progress on legibility: a fixed minus 1 to plus 1 domain so bar length means the same thing every time (KeyFactorsPanel.js:26-27), a table view, and a definition of log-odds one click away. Still no plain-language magnitude or share of total absolute contribution, so the most prominent explanation surface is still readable mainly by people who do not need it. |
| I4. Use the refresh seam you already built | Open | Back-End/scripts/refresh_state.py:1-28 still describes the fetch as "later"; grep for requests, urlopen or http in that file returns nothing. README.md:62-64 states plainly that the network fetcher does not exist, which is honest and is not a fix. |
| NT1. Tonight's slate | Open | As S1. |
| NT2. Automated freshness, with staleness visible until solved | Half | The visibility half shipped well (ProbabilitySplitBar.js:160-171, shareText.js:79-86). The freshness half did not, so the badge is a warning and not yet a trust signal. |
| NT3. Track record of resolved predictions | Partly | As S6. |
| NT4. One-command, one-URL deployment | Open | START_HERE.md:21-33 is still two terminals; Back-End/api/app.py:1975 still binds 127.0.0.1 with the Flask dev server. |
| NT5. Shareable matchup links | Fixed | As S2, with the caveat that the URL only resolves on the machine running both servers. |
| NT6. The 80 percent probability interval | Fixed, as a refusal | probability_intervals.json verdict: decision "neither", render_interval_in_ui false, measured leave-one-season-out coverage 0.8571 against a 0.95 nominal over 28 pairs, below a pre-set 0.90 floor. What ships instead is the bucket statement at BucketCheck.js:47-60. This is the correct product answer and it is better than what I asked for. |
| NT7. Named-absence presets | Partly | Marked-out players now appear as removable chips above the table with a per-side reset (PlayerImpactPanel.js:85-107) and a four-per-side cap with the reason on screen (Front-End/src/lib/overrides.js:16-26). No search box, so finding a player in a 12-row table per side is still the only route. |

## Regressions

### The team record was added to the verdict card and never appears, because the client expects a string and the server sends an object
- Where: Front-End/src/components/ProbabilitySplitBar.js:108-111 (the reader),
  :128-132 and :148-152 (the render), against
  Back-End/nba/features/state_store.py:499 (the producer) and Back-End/api/app.py:1101 (the field).
- What and why: `recordOf` returns a value only when `typeof r === 'string'`. The serving state
  builds the record as `{"w": wins, "l": losses}` and `_side_block` passes it straight through. I
  called /api/predict in process for Atlanta against Brooklyn and the payload contains
  `"record": {"l": 17, "w": 6}`. So the guard is false for every team in every matchup and the
  record never renders. This is the exact nice-to-fix I raised in round 1, built in response, and
  shipped non-functional. It matters beyond the one line: the record is the one piece of context a
  fan wants beside a probability, and its absence is what made the headline feel ungrounded. The
  project now pays the maintenance cost of the feature and gets none of the value, and nothing in
  either test suite reports it.
- Fix: format the pair in the component, for example `${r.w}-${r.l}`, accepting both an object and
  a string so an older payload still renders. While there, drop the words "this season": the data
  is from a season that ended, and the card's own next line says so.

### The front-end fixture is now a payload the server does not produce, which is what let the record die unnoticed
- Where: Front-End/src/lib/samplePrediction.js:8-40, used by Front-End/src/App.test.js:4 and six
  component test files.
- What and why: its header says "Keep the field names identical to the server's: that is the whole
  point of having it." Measured against the live payload it is wrong in six ways: `record: '15-6'`
  (server sends an object), `rest_days: 2.0` and `is_back_to_back: false` (server now sends null
  with `rest_assumed: true`), `build_id` and holdout figures from the pre-refit bundle
  (0.6176 and 0.0148 against the shipped 0.6173 and 0.0120), `feature_count: 14` against the
  shipped 9, `train_window` 2015 to 2023 against the shipped 2000 to 2024,
  `confidence_tier: 'coin_flip'` which the server can no longer emit (bands at app.py:72-76 are
  toss_up, slight_lean, clear, strong), and a `frequency_phrase` in a format narrative.py:214 no
  longer writes. 224 front-end tests pass against this. In product terms the suite is now measuring
  agreement with a memory of the server, so a green run is not evidence that the page works, and
  any future field the backend renames will die the same quiet death.
- Fix: generate the fixture from one real response and add a check that fails when the live payload
  and the fixture disagree on the fields the UI reads. A contract test over the field names the
  front end consumes is cheap next to a 537-test backend suite.

### The verdict card now carries three uncertainty statements that contradict each other
- Where: Front-End/src/components/ProbabilitySplitBar.js:122 (the percentage), :255-257 (the
  frequency phrase), Front-End/src/components/BucketCheck.js:53-54 (the bucket statement), composed
  together at Front-End/src/App.js:293-297.
- What and why: for Oklahoma City at home against New Orleans, which the server does not flag as
  extrapolated, a reader sees 96 percent in the largest type on the page, then "the model expects
  Oklahoma City Thunder to win about 10" out of 10, then "of the 424 past games this model put
  between 80% and 100%, the home team won 84% of them." Three numbers, three different claims,
  no sentence reconciling them. Each component is individually defensible and nobody owned the
  card as a whole. The bucket line is the most honest of the three and it is placed last and
  smallest, so the loudest statement on the page is the least supported one. For a product whose
  entire position is calibrated honesty, an internally inconsistent hero card is a worse failure
  than any single overclaim.
- Fix: cap the frequency phrase (see Urgent), and have the bucket line explain the gap in one
  clause, for example "the model has rarely been this confident, and when it was this confident
  the home team won 84 percent of the time". One owner for the card's copy as a unit.

### The track record panel hides its own best section with no explanation, and duplicates the numbers directly above it
- Where: Front-End/src/components/TrackRecordPanel.js:139 and :176 (both tables gated on a
  non-empty array), Front-End/src/lib/trackRecord.js:210 (reads `note`, `caveat`, `description` and
  not the segment's `reason`), against
  Back-End/artifacts/20261118T162425Z_c08071d/track_record.json (`by_tier.available = false`,
  `biggest_misses.available = false`, both carrying a `reason` string).
- What and why: the panel's own header comment says "The tier table is the part people came for."
  In the shipped bundle it is absent, and the artifact's explanation of why is read by nothing, so
  the reader is given no hint that anything is missing. What does render is Games, Accuracy, Log
  loss and Brier from the same 4,913 holdout games, placed a few hundred pixels under the Accuracy,
  Log loss and Brier already shown by ModelHonestyPanel.js:88-99. The same three numbers appear
  twice on one tab under two headings, which invites a reader to count one piece of evidence as
  two. Not a new defect in the code so much as a new defect in the page.
- Fix: render the `reason` when a segment is unavailable, as one plain sentence saying the per-game
  record was not emitted by this build. Then either drop the duplicated stat row from the backtest
  panel or re-point it at the per-season table, which is the one thing it shows that the block
  above does not.

## What I looked at

- My own round 1 report in full, including the Independent verification section, and every finding
  in it re-checked against the file and line as it stands today.
- Front end in full: App.js, hooks/usePrediction.js and hooks/useModelInfo.js,
  lib/predictionFields.js, lib/urlState.js, lib/overrides.js, lib/shareText.js, lib/trackRecord.js,
  lib/coverage.js (the bucket reader), lib/glossary.js (term list), lib/samplePrediction.js, and the
  components WhatThisIs, TeamPicker, ProbabilitySplitBar, BucketCheck, CopySummaryButton,
  KeyFactorsPanel, PlayerImpactPanel, ModelHonestyPanel, TrackRecordPanel. Front-End/public and its
  manifest.
- Back-End/api/app.py: the route table, constants, _pick_strength, _baseline_distance,
  _schedule_assumed, _game_date, _side_block, _predict_payload in full, health, model, teams,
  track-record, coverage, root. Back-End/nba/explain/narrative.py in full.
  Back-End/scripts/refresh_state.py header and watermark. Back-End/nba/features/state_store.py
  around the record and display blocks.
- The CURRENT bundle 20261118T162425Z_c08071d: metadata.json, metrics.json keys, track_record.json
  (segment by segment, including the unavailable ones) and probability_intervals.json (all seven
  buckets and the verdict block).
- README.md and START_HERE.md in full, docs/FUTURE_IMPROVEMENTS.md and docs/REBUILD_NOTES.md
  searched for schedule and slate work, `ls scripts` and `ls docs`.
- Ran both suites read-only. Backend: 537 collected, 532 executed and passed, 5 skipped for a
  missing pickled bundle, 266 seconds. Front end: 18 suites, 224 tests, all passed.
- Ran read-only probes in my scratchpad against the shipped bundle through the API's own test
  client, writing nothing to data/ or artifacts/: all 870 ordered team pairs for the probability
  range, the tier distribution, the extrapolation count and every frequency phrase that rounds to
  10; one full payload dumped and inspected field by field; GET /api/track-record, /api/coverage
  and /api/health.
- Deliberately not covered, as in round 1: model correctness and leakage, statistical method,
  visual design and accessibility detail, security, API implementation detail, devops. I read those
  surfaces only where they change what a user is told.

## Strengths

### The honesty posture became a product surface instead of a claim
- Where: Front-End/src/components/WhatThisIs.js:31-53, ProbabilitySplitBar.js:160-171 and :220-222,
  BucketCheck.js:47-60, ModelHonestyPanel.js:109-130.
- What and why: the caveat moved from caption text under the tables to a block on screen from the
  first paint, before any number exists. "No injury or lineup news is in this. A late scratch can
  outweigh everything below it." sits in bold directly under the bar. The data's age is on the
  card. The unsourced "betting markets land in the high 60s" comparison was deleted and replaced
  with the one baseline that is measured on the same games. Each of those is a decision to be less
  impressive on purpose, taken four times in a row. That consistency is the asset here.

### Refusing to ship the probability interval, and shipping the measurement instead
- Where: Back-End/artifacts/20261118T162425Z_c08071d/probability_intervals.json, verdict block;
  rendered through Front-End/src/components/BucketCheck.js.
- What and why: a 95 percent band was built, measured at 0.857 leave-one-season-out coverage
  against a 0.90 pre-set floor, and refused, with the reason recorded and the per-bucket rule that
  did pass explicitly marked as not the gate. What ships in its place is a checkable frequency
  statement about past games in the same range, with wording that keeps it a statement about a
  group and not about tonight. Most teams would have shipped the band. This is the strongest
  single product decision in the repository and it should be written up somewhere a reader of the
  app can find, not only in an artifact.

### The what-if interaction is now coherent end to end
- Where: Front-End/src/lib/overrides.js:16-26, PlayerImpactPanel.js:85-107, App.js:115-160,
  urlState.js:45-58, Back-End/api/app.py:746 onward.
- What and why: the cap exists and says why, marked-out players stay reachable as chips even when
  they fall out of the top 12, the out-lists travel with their teams on a swap, changing one team
  clears only that team's overrides and announces it, the state is in the URL, and a line-up that
  leaves the model's support is refused with a typed error rather than answered confidently. The
  most engaging surface in the product is also now the best-reasoned one.

### The copy-as-text summary carries the qualifiers with it
- Where: Front-End/src/lib/shareText.js:45-115.
- What and why: the share text cannot be more confident than the page. It carries whole
  percentages rather than tenths, the data age, the rest assumption, the what-if count, the
  extrapolation warning and the link. A product that argues with its friends through screenshots
  has its caveats cropped off by definition; this is the right mechanic and it is well executed.
  The one defect is that it also carries the uncapped frequency phrase.

## Urgent (fix now)

### The team record renders on nobody's screen
- Where: Front-End/src/components/ProbabilitySplitBar.js:108-111 against
  Back-End/nba/features/state_store.py:499.
- Why it matters: a shipped, maintained, tested-around feature produces nothing. See Regressions
  for the detail. It is first here only because it is the cheapest fix of real user value in the
  repository.
- Fix: format the object in the component and accept a string too; remove "this season".

### "wins about 10" out of 10 still reaches the screen and the clipboard
- Where: Back-End/nba/explain/narrative.py:213, surfaced at
  Front-End/src/components/ProbabilitySplitBar.js:255-257 and copied at
  Front-End/src/lib/shareText.js:68.
- Why it matters: I measured it again on the current bundle. Four of 870 ordered pairs produce the
  phrase; two of those are not flagged extrapolated, so Oklahoma City against New Orleans and
  against Brooklyn print a certainty claim on a page whose whole identity is that it does not make
  certainty claims. The bundle's own bucket table says that when this model was between 80 and 100
  percent, the home team won 84 percent of the time. "About 10" out of 10 is not a thing this
  model has ever been right about, and it travels into group chats through the copy button.
- Fix: clamp the rounded count to the 1 to 9 range and render "about 9 or more in 10" above the
  cap. The sentence also reads truncated as written, "to win about 9.", so finish it: "to win
  about 9 of them."

## Should fix

### There is still no real game, so there is still no reason to open this tomorrow
- Where: Back-End/api/app.py:1931-1934 (the advertised route list), Front-End/src/App.js:220-238
  (two dropdowns as the only entry point).
- Why it matters: this was my largest round 1 item and it is untouched. Every consumer prediction
  product that holds users is organised around today's games. As built, the user must already know
  who plays tonight, come here, and type it in, to receive an answer about a season that ended.
  Four batches of work have made the answer more honest without making anyone want it. It is also
  the precondition for real rest, for a record that grows, and for any notification.
- Fix: ingest the schedule into the interim layer, add GET /api/games?date=YYYY-MM-DD returning the
  day's matchups with cached probabilities, and make a slate the default view with the picker
  demoted to "Custom matchup". Put it in docs/FUTURE_IMPROVEMENTS.md first, because right now it
  is not even recorded as a gap.

### The share link cannot be shared
- Where: Front-End/src/lib/urlState.js (the mechanic), Back-End/api/app.py:1975 and
  START_HERE.md:21-33 (the reach).
- Why it matters: the distribution mechanic I asked for was built well and then has nowhere to go,
  because the only URL that exists is http://localhost:3000/?home=... on one laptop running two
  terminals. A product with exactly one possible user has no feedback loop of any kind, so none of
  the honesty work can ever be validated against a real reader.
- Fix: one container, one port, one command, serving the built front end from the same origin as
  the API. The CORS allowlist already anticipates it (app.py:140-144). Nothing else on the
  roadmap changes what this project is as much as a second person opening it.

### The data is 347 days old and the only thing that changed is the apology
- Where: Back-End/artifacts/20261118T162425Z_c08071d/metadata.json (state_as_of 2025-12-07),
  Back-End/scripts/refresh_state.py:1-28.
- Why it matters: the disclosure is now genuinely good, which is the correct interim behaviour and
  not a fix. The seam, the watermark, the delta overlay and the read-only guarantees are all built
  and the only missing piece is still a fetch. Every day this stays open the headline product fact
  gets worse by one, and the gap is now wide enough that the Players tab is listing rotations that
  no longer exist while the app can only say so in general terms.
- Fix: one fetch for completed games, wired to a scheduled task, with last-refresh success and
  state_as_of surfaced so a silent failure cannot hide.

### The first screen still asks for work before it shows anything
- Where: Front-End/src/App.js:259-265.
- Why it matters: the product's strongest assets are the surprise of the Players tab, the bucket
  check and the counter-case. A new reader meets none of them until two correct dropdown choices
  are made. Time to first insight should be zero clicks, and the debounce removal means the
  machinery to make that instant is already in place.
- Fix: default to a prefilled matchup, with a visible "or pick your own". Pick it from the data
  rather than hardcoding a pair, for example the two highest-Elo teams, so it cannot go stale on
  its own.

### Accuracy by strength label is the thing the panel exists for and it is withheld without a word
- Where: Back-End/artifacts/20261118T162425Z_c08071d/track_record.json (`by_tier.available = false`,
  `biggest_misses.available = false`), Front-End/src/components/TrackRecordPanel.js:139 and :176.
- Why it matters: "when it says Strong, how often is it right" is the one question that converts a
  sceptic in ten seconds, and the label it would validate is on the verdict card of every
  prediction. The artifact says plainly that the per-game record was not emitted and how to emit
  it; the UI drops that sentence and renders nothing.
- Fix: emit the per-game record from the training run, and in the meantime render the artifact's
  `reason` so the absence is visible and attributable.

### /api/teams is still built, tested and invisible
- Where: Back-End/api/app.py:1046-1067; no consumer anywhere in Front-End/src.
- Why it matters: thirty teams with record, Elo, computed rank and talent, sorted, served and
  unused. A league table is the cheapest available increase in perceived depth, it needs no backend
  work, and it is also the natural place to put the record formatting that is currently broken on
  the verdict card.
- Fix: a "League" view, sortable, with the snapshot date attached so it cannot read as current
  standings.

## Nice to fix

### The plain-English label is the only word on the page with no definition
- Where: Front-End/src/lib/glossary.js (ten entries, none of them a strength label),
  Back-End/api/app.py:72-76, Front-End/src/components/ProbabilitySplitBar.js:209-213.
- Why it matters: AUC, Brier and log-odds are each one click from a definition. "Strong: Oklahoma
  City Thunder", the phrase a reader actually acts on, is not, and 49.8 percent of matchups carry
  it. The server's wording and the client's fallback also disagree: app.py:76 says "Strong" while
  predictionFields.js:101 says "Strong lean".
- Fix: add glossary entries for the four labels stating the probability band each one means, and
  make the two wordings agree. Bare "Clear: Boston Celtics" also reads as a missing noun.

### Toggling a player out still hides the only number the interaction is about
- Where: Front-End/src/components/PlayerImpactPanel.js, Front-End/src/App.js:289-291.
- Why it matters: the reader ticks a box to learn the swing and is shown only the new figure, so
  the swing has to be held in memory. The architecture plan's `swing_if_out` exists nowhere in the
  code.
- Fix: keep the pre-toggle probability and show the delta, for example "63 percent, was 48 percent
  before marking Jokic out". No backend change needed for that version.

### No head-to-head context anywhere
- Where: no occurrence of head-to-head or h2h in Front-End/src, Back-End/api or Back-End/nba.
- Why it matters: it is the first question a reader asks after the percentage, the data is in the
  spine, and its absence is conspicuous now that the surrounding panels are good.
- Fix: a small strip on the Why tab, last N meetings with scores and the home split, labelled as
  context the model does not use.

### The track record route is discovered by guessing its own name on every page load
- Where: Front-End/src/hooks/useModelInfo.js:18-28 and :104-118.
- Why it matters: the hook probes `/` for a route whose name matches a regex, then tries
  /api/backtest and /api/track_record, while the real route is /api/track-record
  (Back-End/api/app.py:1904). It works today only because root() happens to advertise the path.
  If that list is ever trimmed, the backtest panel disappears with no error anywhere, which is the
  same silent-feature-loss class as the record bug above.
- Fix: call the route by name, and treat a 404 as "this bundle predates the artifact", which is
  what the backend already returns a shaped answer for.

### The Players tab is still behind a log-odds bar chart
- Where: Front-End/src/App.js:35.
- Why it matters: the player layer is the measured differentiator and the only surface with any
  pull, and the tab order still optimises for the analyst reader.
- Fix: promote the top three contributors per side into the verdict card and move the bars behind
  a "show the math" toggle.

## New things to add

### 1. A slate, and the schedule that makes it possible
Converts this from a what-if box into something with a daily reason to exist, and unlocks real
rest, a growing record and any notification. Unchanged from round 1 and now the only item that
would move the grade by more than a point.

### 2. One URL, reachable by a second person
The share link, the copy summary and the deep links are all built and all currently point at a
machine nobody else can reach. This is the cheapest way to turn a portfolio piece into something
with users, and it is a day of work next to the slate.

### 3. A contract test over the payload fields the UI reads
The record bug and the fixture drift are one problem wearing two hats. A single test that asserts
the live /api/predict response carries every field name Front-End/src reads, in the shape it reads
it, would have caught both. With 537 backend tests and 224 front-end tests already in place, the
absence of anything testing the seam between them is now the largest structural risk to the
product, because it is the risk that features ship dead.

### 4. One page explaining what the project refused to ship
The interval refusal, the hyperparameter sweep that changed nothing, the dropped
rotation-continuity feature and the removed logos are four decisions to be less impressive on
purpose, each measured and each recorded in a different artifact or doc. Together they are the most
persuasive thing this project has, and no reader of the app can see any of them. A short "what we
decided not to do, and what we measured first" page, linked from the How reliable tab, would turn a
maintenance record into the differentiator.

### 5. A player search on the what-if control
Unchanged from round 1. The usage moment is the thirty seconds after hearing a star is out, and
finding him means scanning a 12-row table per side.

## Notes for the next review

- Verify by observation, not by diff: open the app, confirm a win-loss record actually appears
  under each team name, enumerate matchups and confirm no frequency phrase rounds to 10, and check
  whether the verdict card's percentage, frequency phrase and bucket statement tell one story.
- Reproducible probes, all read-only and all through the API's own test client so the serving path
  is the one measured: post every one of the 870 ordered team pairs to /api/predict and collect the
  probability range, the confidence_tier histogram, the extrapolated count and every
  frequency_phrase containing "about 10". Today's values, against build 20261118T162425Z_c08071d:
  probability range 0.0483 to 0.9716, 29 pairs above 0.90, 3 above 0.95, tiers strong 433, clear
  193, slight_lean 112, toss_up 130, extrapolated 2, and four pairs printing "about 10" of which
  two are not suppressed by the extrapolation branch.
- Staleness today is 347 days. If this runs again without a refresh, recompute it and treat any
  further growth as the headline product fact, exactly as in round 1.
- Three items from the plan's own API contract are still unimplemented and all three are
  product-visible: a staleness figure in the /api/predict meta block (it exists only on
  /api/health), `swing_if_out` per player, and a schedule or slate endpoint of any kind.
- The front-end fixture at Front-End/src/lib/samplePrediction.js should be checked first next time,
  before trusting anything the front-end suite says. If it still disagrees with a live payload,
  assume any UI field it covers may be dead.
- Target user, restated for the next reviewer to argue with: the honesty work has now made this
  genuinely good for the second of its two audiences, the analytics-literate reader auditing the
  method. For the first audience, a curious fan who wants an explainable second opinion on tonight,
  nothing changed between the rounds, because there is no tonight. Until there is a slate, fresh
  data and a URL, this remains a portfolio-grade demonstration of honest modelling rather than a
  product, and the grade should stay in the fives however good the demonstration gets.

## Independent verification

Method: read each cited file and line at commit e7412c2, ran the real Flask app in process through
its test client against the CURRENT bundle (Back-End/artifacts/CURRENT = 20261118T162425Z_c08071d),
swept all 870 ordered team pairs through POST /api/predict, ran the shipped front-end readers
(Front-End/src/lib/trackRecord.js and Front-End/src/lib/coverage.js) against the real
/api/track-record and /api/coverage payloads under node, ran the front-end suite, and used
git show against 4be4a16 to test every regression framing. Nothing was edited except this section.

### Claim 1: "The team record renders on nobody's screen"
- Verdict: Confirmed, with one qualifier refuted.
- Evidence: Front-End/src/components/ProbabilitySplitBar.js:108-111 gates on
  `typeof r === 'string' && r.trim() !== ''`. Back-End/nba/features/state_store.py:499 builds
  `"record": {"w": wins, "l": losses}` and Back-End/api/app.py:1100 (`"record": raw.get("record")`,
  inside `_side_block` at :1097) passes the dict through. A live in-process call returns
  `"record": {"l": 17, "w": 6}` for Brooklyn and `{"l": 11, "w": 14}` for Atlanta, and a sweep of
  all 870 ordered pairs reported the record field as type `dict` in every single payload. The guard
  is therefore false everywhere and the two render sites at :128-132 and :148-152 never fire. The
  component is the only consumer of `matchup[side].record` in the whole front end, so there is no
  second surface where a user sees it. The seam claim also survives: no backend test mentions
  `record` at all, and nothing ties the front-end fixture to a live payload.
- The qualifier "tested-around" does not survive, in the direction that makes the finding worse
  rather than better. No test asserts the record text anywhere. The fixture's string value makes
  the branch execute during tests, but nothing checks its output, so the feature is untested rather
  than tested around.
- Corrected severity: should-fix, not urgent. Nothing a user could see got worse: the record did
  not render at 4be4a16 either (`git show 4be4a16:Front-End/src/components/ProbabilitySplitBar.js`
  has no reference to `record`). What shipped is a new feature that does nothing, which is a cheap
  fix and a real maintenance cost, but no user lost anything they had.

### Claim 2: "wins about 10 out of 10 still reaches the screen and the clipboard"
- Verdict: Confirmed, including the exact counts.
- Evidence: Back-End/nba/explain/narrative.py:206-215 computes `n = round(p * 10)` on the favoured
  side's probability with no cap. Sweeping all 870 ordered pairs against the CURRENT bundle produced
  the phrase "to win about 10." exactly four times: okc/bkn at p_home 0.9518 (extrapolated false),
  okc/nop at 0.9647 (extrapolated false), okc/was at 0.9716 (extrapolated true) and was/okc at
  0.0483 (extrapolated true). Four of 870, and the two unflagged ones are precisely Oklahoma City
  against New Orleans and against Brooklyn, as claimed. It reaches the screen at
  Front-End/src/components/ProbabilitySplitBar.js:255-257 (the non-extrapolated branch) and the
  clipboard at Front-End/src/lib/shareText.js:68, which pushes `frequency_phrase` verbatim into the
  copied block. The bucket evidence also checks out: running the shipped `readCoverage` and
  `bucketFor` on the real /api/coverage payload at p_home 0.9647 returns the 80 to 100 percent
  bucket with n 424 and observed rate 0.8443, which the component prints as 84 percent.
- Not a regression, and the review does not claim it is: the identical formula exists at 4be4a16
  (`git show 4be4a16:Back-End/nba/explain/narrative.py`, same `round(p * 10)`), so this is a
  surviving round-1 defect, correctly filed under Urgent rather than Regressions.
- Corrected severity: should-fix, not urgent. The phrase is real and the copy button does propagate
  it, but it is reachable on 2 of 870 non-extrapolated paths, it carries the hedge "about", and the
  bucket sentence rendered immediately beneath it on the same card already says 84 percent. A
  one-line clamp fixes it; it blocks nothing.

### Claim 3: "The team record was added to the verdict card and never renders"
- Verdict: Confirmed as a defect, Refuted as a regression.
- Evidence: every mechanical element reproduces. The guard at
  Front-End/src/components/ProbabilitySplitBar.js:108-111, the producer at
  Back-End/nba/features/state_store.py:499, the pass-through at Back-End/api/app.py:1100 (the
  review says 1101, off by one), and the live Atlanta against Brooklyn payload containing
  `"record": {"l": 17, "w": 6}`. The 870-pair sweep makes "false for every team in every matchup"
  literal rather than inferred.
- The regression framing does not survive. `git show 4be4a16:Back-End/nba/features/state_store.py`
  already emitted `{"w": wins, "l": losses}` at its line 84, and
  `git show 4be4a16:Front-End/src/components/ProbabilitySplitBar.js` contains no `record` reference
  at all. The server shape did not change and the rendered output did not change. Nothing
  regressed; a new feature was added dead. The review's own sentence, "built in response, and
  shipped non-functional", is the accurate description, and it belongs outside the Regressions
  heading it currently sits under.
- Corrected severity: should-fix. Cheap, genuinely dead, and genuinely untested, but a user who
  read the card on 2026-11-17 and reads it today sees exactly the same thing.

### Claim 4: "The front-end fixture is a payload the server no longer produces"
- Verdict: Confirmed on the substance, Partly on the framing.
- Evidence: every discrepancy reproduces against a live payload.
  Front-End/src/lib/samplePrediction.js sends `record: '15-6'` (:24) and `'13-8'` (:29) where the
  server sends an object; `rest_days: 2.0, is_back_to_back: false` where the server sends
  `rest_days: null`, `is_back_to_back: null`, `rest_assumed: true`; holdout `log_loss 0.6176,
  ece 0.0148, brier 0.2145, auc 0.7081` against the shipped `0.6173, 0.012, 0.2144, 0.7086`;
  `feature_count: 14` against 9; `train_window` 2015 to 2023 against 2000 to 2024 (n_games 30017);
  and `confidence_tier: 'coin_flip'`, which cannot be emitted because the bands are
  `PICK_STRENGTH_BANDS` at Back-End/api/app.py:515-518 (toss_up, slight_lean, clear, strong) plus
  CONFIDENCE_TIER_EXTRAPOLATED at :1271. The test count is exact: `CI=true npx react-scripts test`
  reports 18 suites, 224 tests, 224 passed. The importer count is understated rather than inflated:
  App.test.js:4 plus six component test files, and also two lib test files
  (lib/__tests__/predictionFields.test.js and lib/__tests__/shareText.test.js), nine consumers in
  all.
- Two framing points fail. First, the cite "app.py:72-76" for the bands is wrong: those lines are
  module docstring prose about the extrapolated tier. The real authority is :515-518. Second, "no
  longer produces" implies drift from a once-correct fixture, and the file is new in this window:
  a git log restricted to file additions shows it added by 8a7f091 (2026-11-18 08:42) and never
  touched again,
  while the refit that moved the holdout numbers is 881b498 (2026-11-18 11:37), under three hours
  later. The metric and feature fields were therefore correct when written and stale three hours
  afterwards, which is a sharper version of the point; but `record: '15-6'` was never a shape the
  server produced, at any commit, so that field was invented rather than drifted.
- Corrected severity: should-fix. The missing contract test is the real finding and it is the
  reviewer's own suggested fix. The stale fixture is not itself user-visible.

### Claim 5: "The verdict card now carries three uncertainty statements that contradict each other"
- Verdict: Partly. The composition is confirmed; "contradict" and the regression framing are not.
- Evidence: the composition is exactly as cited. Front-End/src/App.js:293-297 puts
  ProbabilitySplitBar, BucketCheck and CopySummaryButton inside one `<Paper>`. For okc at home
  against nop the live payload gives p_home 0.9647 and `extrapolated: false`, so
  ProbabilitySplitBar.js:122 prints 96 percent in `variant="h4"`, the non-extrapolated branch at
  :255-257 prints "the model expects Oklahoma City Thunder to win about 10.", and
  BucketCheck.js:53-54 prints the 424-game, 84 percent bucket line (verified by running the shipped
  readers on the real coverage payload). I could find no sentence anywhere on that card reconciling
  96, 10 of 10 and 84. BucketCheck's second paragraph explains what the bucket number is not; it
  never addresses the gap.
- Two qualifications. "Contradict" is too strong for two of the three: 96 percent and an 84 percent
  historical hit rate in the 80 to 100 band are not contradictory statements, they are a point
  estimate and a group frequency, and the panel's own copy says so. The genuine inconsistency is
  between "about 10" out of 10 and both of the others, which is claim 2, so claim 5 is largely
  claim 2 plus layout. The regression framing is also weak: BucketCheck did not exist at 4be4a16
  (`git show` fails for the path), so what is new on the card is the single most honest of the three
  lines. The card got more honest and less tidy, not less honest.
- Corrected severity: should-fix, as a copy-ownership issue, and substantially the same fix as
  claim 2.

### Claim 6: "The track record panel hides its best section with no explanation and duplicates the numbers directly above it"
- Verdict: Confirmed on both halves, Refuted as a regression.
- Evidence: Back-End/artifacts/20261118T162425Z_c08071d/track_record.json is the CURRENT bundle,
  and both of its segments (holdout and validation) carry `by_tier.available = false` and
  `biggest_misses.available = false`, each with a long `reason` naming the missing per-game record.
  Front-End/src/lib/trackRecord.js:210 reads `str(block.note, block.caveat, block.description)` and
  nothing reads `reason`; the segment carries none of those three keys. Running the shipped
  `readTrackRecord` under node against the real /api/track-record response returns `n 4913,
  accuracy 0.6609, logLoss 0.6173, brier 0.2144, ece null, tiers.length 0, misses.length 0,
  note null`. Both tables are gated out (TrackRecordPanel.js:134 and :178; the review cites 139 and
  176, a few lines off) and `record.note` is null, so the reader is told nothing. The duplication is
  literal: TrackRecordPanel renders Games 4,913, Accuracy 66.1 percent, Log loss 0.6173 and Brier
  0.2144, while ModelHonestyPanel.js:88-99 renders Accuracy 66.1 percent, Log loss 0.6173, Brier
  0.2144, Calibration gap 0.0120 and AUC 0.7086 on the same tab, with TrackRecordPanel mounted
  below it at ModelHonestyPanel.js:132-135. Three identical numbers under two headings, one page.
- Regression framing refuted, and the review half concedes it: TrackRecordPanel.js does not exist
  at 4be4a16, so this is a new panel with a presentation flaw, not a behaviour that got worse. The
  reviewer's own closing line, "not a new defect in the code so much as a new defect in the page",
  is the accurate characterisation.
- One note on the suggested fix: re-pointing the stat row at the per-season table is not a small
  change, because `readTrackRecord` does not read `per_season` at all, although the artifact
  carries it for all four seasons.
- Corrected severity: should-fix. Rendering the `reason` string is a few lines and removes a silent
  hole in the one panel whose purpose is auditability.

### Summary of corrections
- Claims 1, 2, 3, 4 and 6 hold on their mechanics, verified against the running server and the
  shipped front-end readers rather than by reading alone. Claim 5 holds as a composition problem
  but overstates "contradict".
- None of the four claims filed under Regressions is a regression. Claims 3 and 4 concern code that
  did not exist at 4be4a16, claim 5 concerns a card whose new line is the honest one, and claim 6
  concerns a panel that did not exist. The behaviour a user could observe did not get worse in any
  of the four.
- No claim warrants urgent. Corrected severities: should-fix for all six.
