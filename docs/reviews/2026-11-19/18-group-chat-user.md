# Review: the weekly group-chat user (18-group-chat-user), round 2

Same person as round 1. I open this on a Tuesday, look at the night's games, send the best one
into a group chat, and fill in a pick-em sheet. Next week my friends ask whether it was right.
Everything below is judged against that loop and nothing else.

## Grade: 5.5/10 (round 1: 4)

Three of the five things I asked for to earn one point landed, and one of them is the biggest
single change in my lens: I can now copy the prediction as text that carries the game date, the
staleness, the caveats and the holdout accuracy with it
(`Front-End/src/lib/shareText.js:410`, `Front-End/src/components/CopySummaryButton.js:44`).
The matchup and the what-if line-up live in the URL, so a reload keeps my matchup and a bookmark
works (`Front-End/src/lib/urlState.js:217`, `Front-End/src/App.js:63`). The headline block I
screenshot now says what night it is for and that the team data is 346 days old
(`Front-End/src/components/ProbabilitySplitBar.js:160`). The back-to-back sentence no longer
fabricates: with no date supplied the factor is labelled "assumed, not measured" and the sentence
says it is telling you nothing about this game (verified live, see Round 1 findings below). And
`BucketCheck` is the best trust line anyone has put in this app: "of the N past games this model
put between 60% and 70%, the home team won X% of them"
(`Front-End/src/components/BucketCheck.js:47`).

It is not higher for four reasons, all of which are about my weekly loop rather than about
quality of work. First, I still cannot do a Tuesday: there is no slate view, so an eight-game
night is eight separate page states and eight screenshots, even though the backend now answers
32 matchups in one request (`Back-End/api/app.py:1608`). Second, nothing records what the app
told me, so "was it right last week" is still unanswerable by this product; the only record in
it is a backtest that explicitly says it is not a record of calls made in public
(`Back-End/api/app.py:1904`, `Front-End/src/components/TrackRecordPanel.js:93`). Third, the link
I can now share only resolves on my own machine: `API_URL` still defaults to
`http://localhost:5000` (`Front-End/src/hooks/usePrediction.js:3`), no tracked file documents
`REACT_APP_API_URL`, and there are no Open Graph tags, so a pasted link previews as nothing
(`Front-End/public/index.html:1-21`). Fourth, the team records that were added to the headline
for exactly my complaint never render, because the API sends an object and the UI only accepts a
string (see Regressions).

It is not lower because the honesty work genuinely changed what I am willing to send to friends.
Round 1 I would have been embarrassed by the fabricated back-to-back sentence and the undated
screenshot. Today neither is on screen.

### What would raise this by 1 point
- Fix the record type bug at `Front-End/src/components/ProbabilitySplitBar.js:109`. One line,
  and it restores a field the UI already has a place for.
- Gate the "Prediction for {date}" line on `matchup.game_date_supplied`
  (`Back-End/api/app.py:1337`), which the API already ships and the UI ignores. Today a user who
  picked no date is told the prediction is for 7 December 2025.
- A date control beside the two pickers, sent as `gameDate`, so the schedule factor becomes real
  for me rather than only for curl. Blocked behind the next item being true.
- A test asserting the SUPPLIED-date branch. `Back-End/tests/test_api_contract.py:341` only
  tests the assumed branch; nothing asserts that two different `gameDate` values give different
  `rest_days`, and nothing stops a 347-day gap being labelled "measured".
- A slate screen over the batch route that already exists, even if I have to paste the matchups
  in by hand. `Back-End/api/app.py:1547` already lifts exactly the fields a list row needs.

### What would raise this by 3 points
- A ledger: every served prediction written down with its build id and inputs, a results
  backfill, and a page showing my own record. Still the single change that makes this a habit,
  and still entirely absent.
- A deployment path, so the URL I copy is one a friend can open. Right now sharing is still a
  screenshot in practice.
- A slate view fed by a schedule source, plus a pick-em export of one line per game.
- A team compare view on `/api/teams`, which has shipped the whole table since round 1 and which
  the front end still never calls.

## Round 1 findings, re-checked

| Finding (round 1 section) | Verdict | Evidence |
|---|---|---|
| Rest and schedule is a hardcoded constant narrated as fact (Urgent, skeptic: Confirmed, urgent) | **Fixed** on the shipped path | Posted `{"homeTeam":"bos","awayTeam":"lal"}` in-process: `matchup.home.rest_days` is `null`, `is_back_to_back` `null`, `rest_assumed` `true`, `schedule.source` `"assumed_neutral"`, and the group sentence is "No game schedule is loaded, so rest and back-to-backs are assumed neutral and equal for both teams. This factor is not telling you anything about this game." Rendered as an inert bar with an "assumed, not measured" chip at `Front-End/src/components/KeyFactorsPanel.js:177,200,246`. Serving default still 2.0/0 at `Back-End/nba/features/state_store.py:194`, which is now correct behaviour because it is flagged (`SCHEDULE_KNOWN_KEY`, `:89`). |
| Nothing I would screenshot carries a date, data is stale (Urgent, skeptic: Partly, should-fix) | **Fixed** | `Front-End/src/components/ProbabilitySplitBar.js:160-171` renders "Prediction for {gameDay}" plus, when the state is older than `STALE_AFTER_DAYS` = 14 (`Front-End/src/lib/predictionFields.js:55`), "Team and roster data is from {day}, {n} days ago. Trades, injuries and current form since then are not included." in caution colour and semibold. Against `state_as_of` `2025-12-07 15:00:00` (live `/api/predict` meta) that is 346 days. |
| A past game date is silently answered as if it were today (Urgent, skeptic: Partly, should-fix) | **Open, and now worse** | `Back-End/api/app.py:687-697` still clamps: `return floor_ts if gd < floor_ts else gd`. Posted `gameDate` `2025-11-01`: HTTP 200, `matchup.game_date` `2025-12-07 14:30:00`, `game_date_supplied` `true`, no `warnings` key anywhere in the body (`grep -n warnings Back-End/api/app.py` finds only two prose comments). New since round 1: because the clamped date is now fed to `derive_rest`, the response asserts `rest_days` 0.0 and `is_back_to_back` true for both teams, and the sentence reads "Both teams are on the second night of a back-to-back." See Regressions. |
| Adjacent: a malformed `gameDate` returns HTTP 500 (skeptic, not counted) | **Fixed** | `{"gameDate":"not-a-date"}` returns 400 `BadRequest` "gameDate is not a date", from `Back-End/api/app.py:694`. Covered at `Back-End/tests/test_api_contract.py:449`. |
| One matchup at a time, no slate, no batch (Should fix) | **Partly** | `POST /api/predict/batch` exists, cap 32, per-item errors, and a `summary` block with both probabilities, tier, favoured team and top factor (`Back-End/api/app.py:1547-1572`, probed live: both rows correct). No slate UI: no component renders a list of games, and `Front-End/src/hooks/useModelInfo.js:8` never names the batch route. Still no schedule source. |
| Nothing is shareable: POST-only plus no URL state (Should fix) | **Partly** | URL state shipped (`Front-End/src/lib/urlState.js:217,240,262`), read on mount at `Front-End/src/App.js:63` and written with `replaceState` at `:80`. Copy-as-text shipped (`Front-End/src/components/CopySummaryButton.js`). `GET /api/predict` was NOT added: `GET /` advertises only `/api/health`, `/api/model`, `/api/teams`, `POST /api/predict`, `POST /api/predict/batch`, `/api/track-record`, `/api/coverage`. And the link still points at localhost, so the share path is still a screenshot for anyone but me. |
| No prediction is ever recorded, "was it right last week" unanswerable (Should fix) | **Open** | No persistence of a served prediction anywhere: `grep -rn "jsonl\|prediction_log\|ledger" Back-End/api Back-End/nba` returns nothing relevant, and `grep -n history Back-End/api/app.py` returns nothing. `/api/track-record` serves a walk-forward backtest whose own disclosure says "no probability here was recorded before a tipoff" (probed live), and the UI repeats that honestly at `Front-End/src/components/TrackRecordPanel.js:93`. The gap in my lens is unchanged. |
| I cannot compare two teams, and `/api/teams` is already live (Should fix) | **Open** | `/api/teams` still returns 30 rows with `elo_rank`, `record` and `talent` (probed: OKC first, Elo 1792.0, record `{"w":23,"l":1}`). No front-end file fetches it: the only occurrence of the string in `Front-End/src` is a route-name constant used to EXCLUDE it from probing, `Front-End/src/hooks/useModelInfo.js:8`. `TeamPicker` still builds options from the local JSON with no record or rank, `Front-End/src/components/TeamPicker.js:66-70`. |
| The front end cannot ask about a specific night (Should fix) | **Open** | `Front-End/src/hooks/usePrediction.js:89-93` still posts only `homeTeam`, `awayTeam`, `overrides`. `grep -rn gameDate Front-End/src` returns nothing outside comments. No date control exists. |
| Changing either team wipes both teams' out-lists (Nice to fix) | **Fixed** | `Front-End/src/App.js:143-150`: `pick(side)` clears only `[side]`, and announces it via `OVERRIDES_CLEARED` (`:37`). |
| No way to flip home and away (Nice to fix) | **Fixed** | "Swap sides" button at `Front-End/src/App.js:226`, handler at `:155-160`, and the out-lists travel with their teams. |
| Browser tab and installed app are CRA defaults (Nice to fix) | **Partly** | `Front-End/public/index.html:15` is now `<title>NBA Game Predictor</title>` with a real description at `:10-13`; `Front-End/public/manifest.json:2-11` is "Game Predictor" / "NBA Game Predictor" with `assets/app-mark.svg`. Open Graph and Twitter card tags were part of the ask and are absent: `index.html` has no `og:` or `twitter:` meta at all, so a pasted link still previews poorly, which was the sharing half of the point. |
| `edge_over_baseline` is computed and never shown (Nice to fix) | **Fixed** | Shown as a chip, "7.1 points from the home-court baseline" at `Front-End/src/components/ProbabilitySplitBar.js:214-217`, read through `baseline_distance.abs_points` (`Front-End/src/lib/predictionFields.js:157-163`), which the API now ships (`probability.baseline_distance`, probed live). |
| Surface the reliability curve the API already returns (Improvement) | **Fixed** | `Front-End/src/components/ReliabilityCurve.js` exists and is rendered at `Front-End/src/components/ModelHonestyPanel.js:123`, fed by a real `GET /api/model` fetch at `Front-End/src/hooks/useModelInfo.js:89`. |
| Move the staleness warning out of the third tab (Improvement) | **Fixed** | It is on the headline block now (`ProbabilitySplitBar.js:160-171`) with the age in days computed client-side (`predictionFields.js:41`), and the full `limitations` list stays on the third tab (`ModelHonestyPanel.js:147`). The "no injury or lineup news" line was promoted too (`ProbabilitySplitBar.js:24,220`). |
| Make a structurally dead factor look dead (Improvement) | **Fixed** | The API tags the group: `g["assumed"]` at `Back-End/api/app.py:1254`, with an evidence block that nulls the values and states why at `:1073-1077`. The UI draws it in a muted fill with a chip and replaces the sentence, `Front-End/src/components/KeyFactorsPanel.js:191,200-202,246`. One caveat: the UI decides this from `isScheduleAssumed(data)` (`predictionFields.js:191`) rather than from the per-group `assumed` flag the API now sends, so there are two sources of truth for the same fact. |
| Keep the player list stable across opponents (Improvement) | **Partly** | The per-side reset half landed (`App.js:143-150`, plus a per-side "put everyone back" button at `PlayerImpactPanel.js:100`). The other half did not: `forcedOut` is still `{home: [...], away: [...]}` keyed by SIDE, not by team code, so cycling an opponent and coming back still loses what I had ticked. |
| A tonight view (New) | **Open** | No schedule source, no slate screen. The batch route is the half that exists. |
| A track record page fed by the ledger (New) | **Partly, different thing** | A backtest page shipped and is honest about being a backtest (`TrackRecordPanel.js:79-105`). It is not my own record, which is what the finding asked for. |
| A share card (New) | **Partly** | The copy-as-text half shipped and is better than I asked for: it carries the staleness, the assumed schedule, the what-if count and the extrapolation warning (`Front-End/src/lib/shareText.js:428-466`). No fixed-aspect card, no PNG. |
| Retrospective mode (New) | **Open** | `Back-End/api/app.py:687-697` still clamps instead of refusing, which is exactly what the round 1 finding said should happen "until one exists". |
| Pick-em export (New) | **Open** | No CSV, no copy-picks, nothing per-game. |
| Note: test asymmetry on rest (Notes) | **Partly** | `Back-End/tests/test_api_contract.py:341-358` now asserts the assumed branch is never presented as fact, which is the better half. Nothing tests that a supplied date changes the answer: `grep -rln gameDate Back-End/tests/` hits only a malformed-date case (`test_api_contract.py:449`) and a null case (`test_api_batch.py:298`). |
| Note: `REBUILD_NOTES.md` "every panel states its as-of date" (Notes) | **Regressed in the other direction** | `docs/REBUILD_NOTES.md:275-278` now says the date "is not on the headline probability". It is, at `ProbabilitySplitBar.js:160`. See Regressions. |
| Note: watch the snapshot date (Notes) | **Open, as expected** | `state_as_of` is still `2025-12-07 15:00:00` (live meta, and `Back-End/artifacts/20261118T162425Z_c08071d/metadata.json:58`). 346 days. The UI now says so loudly, which is the right response to a thing nobody can fix without a data source. |

## Regressions

### The team records added for my complaint never render, because the API sends an object
- Where: `Front-End/src/components/ProbabilitySplitBar.js:108-111`, against
  `Back-End/api/app.py:1100`
- What: `recordOf` is `typeof r === 'string' && r.trim() !== '' ? r.trim() : null`. The API sends
  `"record": raw.get("record")`, and that value is a dict. Probed live:
  `matchup.home.record` is `{"w": 15, "l": 9}`. `/api/teams` is the same shape,
  `{"w": 23, "l": 1}`. So `recordOf` returns null for every real response and the two
  `{recordOf('home') && ...}` branches at `:128` and `:148` never render.
- Why it matters: this was one of my five one-point items. The code to show it was written, the
  comment above it says "The record is in the payload and was never shown", and it is still
  never shown. It is worse than not having been attempted, because the next reader will see the
  code and assume it works.
- How it got past the suite: the only record fixture in the front end is a string,
  `Front-End/src/lib/samplePrediction.js:24` (`record: '15-6'`), and no test asserts a record
  appears on screen (`grep -n record Front-End/src/components/__tests__/ProbabilitySplitBar.test.js`
  returns nothing). 224 front-end tests pass and none of them touches this.
- Fix: accept both shapes. Read `w`/`l` (and `wins`/`losses`) off an object and format
  `${w}-${l}`, keep the string path, and add a test that asserts "15-9" is on screen given the
  object shape the server actually sends. Then pick one shape in the API and say so in the
  contract test.

### A supplied game date is labelled "measured" when the gap is nonsense
- Where: `Back-End/api/app.py:1158-1165` and `:1341-1344`,
  `Back-End/nba/features/state_store.py:170-177`, `Back-End/api/app.py:1104`
- What: `derive_rest` takes the calendar-day gap between `last_game_date` and the tipoff and
  clips it into [0, 6] (`Back-End/nba/config.py:81-82`). The snapshot's `last_game_date` is
  2025-12-07. I posted `gameDate` 2026-11-19, which is 347 days later, and got
  `matchup.home.rest_days` 6.0, `is_back_to_back` false, `rest_assumed` false, the sentence
  "Neither team is on a back-to-back. Days of rest: Boston Celtics 6, Los Angeles Lakers 6",
  and `schedule` = `{"assumed": false, "source": "measured", "note": "Rest and back-to-backs
  are derived from a real game date."}`. None of that is measured. Note also that
  `_side_block` reports `st.rest_c`, the clipped model input, under the name `rest_days`, while
  `derive_rest` returns the raw gap under that same name and the API throws it away.
- Why it matters: a date control in the UI is the next thing anyone will build, and it is my own
  round 1 request. The honest "assumed" branch that batch 1 built is only reached while nobody
  supplies a date. The moment somebody does, the app goes back to narrating a schedule claim as
  fact, with a stronger word on it than before ("measured"). Round 1's constant was at least the
  same wrong number for every matchup; this one varies, which is how it gets believed.
- Fix: refuse or flag a tipoff that is implausibly far from `last_game_date`. Concretely: if the
  raw gap exceeds `REST_CLIP_HI`, keep `schedule_known` false, null `rest_days` and
  `is_back_to_back`, and say "this team's last recorded game was {date}, {n} days before the
  date you asked about, so rest cannot be measured from this snapshot". Also report the raw gap
  somewhere, since the clipped 6 is a model input and not a day count.

### A clamped past date now manufactures a back-to-back for both teams
- Where: `Back-End/api/app.py:687-697`, then `:1158-1165`
- What: round 1 the clamp was silent but harmless, because rest was a constant. Now the clamped
  date is fed to `derive_rest`. I posted `gameDate` 2025-11-01 and got HTTP 200,
  `matchup.game_date` `2025-12-07 14:30:00`, `game_date_supplied` true, `rest_days` 0.0 for both
  sides, `is_back_to_back` true for both sides, `rest_assumed` false, and the sentence "Both
  teams are on the second night of a back-to-back. Days of rest: Boston Celtics 0, Los Angeles
  Lakers 0." The gap is zero because the clamp lands on the same calendar day as
  `last_game_date`. There is still no `warnings` array in the body.
- Why it matters: the first thing a sceptic in my group chat does is ask the model about a game
  that already happened. The answer is a different game, with a fabricated schedule claim, at
  200, with the substituted date buried in a field nothing renders.
- Fix: 422 for a date before `as_of`, with the message the round 1 finding proposed. If the
  clamp is kept for compatibility, it must set `schedule_known` false and populate a `warnings`
  array that the contract test requires and the UI is required to render.

### The documentation correction about my own finding is now false
- Where: `docs/REBUILD_NOTES.md:275-278`
- What: the line reads "Correction, 2026-11-18: this line previously claimed 'every panel states
  its as-of date', which is false. The date appears on the Model tab, in the `limitations` list
  the API returns, and in the closing sentence of the Why tab. It is not on the headline
  probability." It is on the headline probability, `ProbabilitySplitBar.js:160-171`. The date
  line was added in 8a7f091 and the correction was written in 603b012; an ancestry check with
  `git merge-base` says neither is an ancestor of the other, so two parallel worktrees
  disagreed and both merged.
- Why it matters: small on its own, but this is the second round in a row that this exact
  sentence has been wrong, and it is the sentence a future reviewer will use to decide whether
  my urgent finding was fixed. It now understates the product.
- Fix: rewrite the bullet to describe the four places the date appears, and add the headline
  date line to `Back-End/tests/test_docs_truth.py` so a claim about the UI surface has a check
  behind it.

### Nothing else in my lens regressed
I re-checked the three things I called strengths in round 1. The out-toggle still re-runs the
real roster arithmetic and is better than it was, with a per-side reset
(`Front-End/src/components/PlayerImpactPanel.js:100,162`) and a four-per-side cap with the
reason on screen (`Front-End/src/lib/overrides.js:16-22`). The previous result still stays on
screen dimmed during a refetch, and a stale response still cannot overwrite a newer one
(`Front-End/src/App.js:287`, `Front-End/src/hooks/usePrediction.js:107`), and the payload is now
tagged with its matchup so a failed request for a different game drops the old number instead of
mislabelling it (`usePrediction.js:61-66`). The baseline tick and the measured-against-home-court
framing survive (`ProbabilitySplitBar.js:181-191,262`).

## What I looked at

Read in full: `Front-End/src/App.js`, `Front-End/src/hooks/usePrediction.js`,
`Front-End/src/hooks/useModelInfo.js`, `Front-End/src/lib/urlState.js`,
`Front-End/src/lib/shareText.js`, `Front-End/src/lib/predictionFields.js`,
`Front-End/src/lib/overrides.js`, `Front-End/src/lib/coverage.js`,
`Front-End/src/components/ProbabilitySplitBar.js`,
`Front-End/src/components/CopySummaryButton.js`, `Front-End/src/components/BucketCheck.js`,
`Front-End/src/components/WhatThisIs.js`, `Front-End/src/components/TeamPicker.js`,
`Front-End/src/components/TrackRecordPanel.js`, `Front-End/public/index.html`,
`Front-End/public/manifest.json`, `Front-End/src/lib/samplePrediction.js`.

Read in part: `Back-End/api/app.py` (the date and schedule helpers at 687 to 745, `_evidence_for`
and `_side_block` at 1069 to 1110, the payload assembly at 1130 to 1350, the batch route and its
summary at 1483 to 1660, the route list at 1926 to 1960),
`Back-End/nba/features/state_store.py` (the rest contract at 51 to 200, `state_from_dict` at 691),
`Back-End/nba/config.py:80-91`, `Back-End/tests/test_api_contract.py:335-360,449`,
`Front-End/src/components/KeyFactorsPanel.js`, `Front-End/src/components/ModelHonestyPanel.js`,
`Front-End/src/components/PlayerImpactPanel.js`, `README.md:1-40`,
`docs/REBUILD_NOTES.md:265-280`.

Ran: the backend suite, 532 passed and 5 skipped in 262s, the five skips all "no complete pickled
bundle under artifacts/CURRENT". The front-end suite, 18 suites and 224 tests, all passed. Plus
five read-only in-process probes through `app.test_client()` against build
`20261118T162425Z_c08071d`: `POST /api/predict` with no date, with `gameDate` 2026-11-19,
2025-12-08, 2025-11-01 and "not-a-date"; `POST /api/predict/batch` with three matchups;
`GET /api/teams`, `GET /`, `GET /api/coverage`, `GET /api/track-record`. Nothing was trained,
refreshed, written or committed.

Deliberately not covered, same as round 1: model quality, calibration method, leakage, feature
engineering, code organisation, security, accessibility and visual design.

## Strengths

### The copy-as-text summary is the best thing in the app for my loop
- Where: `Front-End/src/lib/shareText.js:410-481`, `Front-End/src/components/CopySummaryButton.js:44-63`
- Why: it is text, so it survives chat compression and reads in a notification, and the rule it
  follows is the right one: it cannot be more confident than the page it came from. The
  staleness line, the assumed-schedule line, the what-if line and the extrapolation paragraph all
  travel with the number (`shareText.js:428-466`). The clipboard refusal path drops a selected
  textarea with the keystroke spelled out (`CopySummaryButton.js:79-99`), which is the kind of
  detail that decides whether a feature works for a real person or only in a demo.

### `BucketCheck` answers the question my friends actually ask
- Where: `Front-End/src/components/BucketCheck.js:47-62`, fed by `GET /api/coverage`
- Why: "of the N past games this model put between X% and Y%, the home team won Z% of them", plus
  the season-by-season spread, plus a sentence saying it is not a range for tonight. That is the
  only line in the product that lets me defend a specific number rather than the model in
  general, and it sits on the headline surface rather than two tabs away. It also correctly
  refuses to draw an interval, because the artifact's own verdict says not to
  (`Front-End/src/lib/coverage.js:113`).

### The assumed-schedule disclosure is honest all the way through the stack
- Where: `Back-End/nba/features/state_store.py:89,180-199`, `Back-End/api/app.py:1073-1077,1254,1341`,
  `Front-End/src/components/KeyFactorsPanel.js:191-246`
- Why: round 1's worst failure in my lens was a default value rendered as an English fact. Today
  the state carries a `schedule_known` flag, the API nulls the values rather than printing them,
  the group is tagged and the bar is drawn inert, the sentence says it is telling you nothing,
  and the share text repeats it. Four layers, one claim, no contradiction. That is how this
  should have been done the first time.

### The URL is now the unit, and it is defensive about it
- Where: `Front-End/src/lib/urlState.js:196-252`
- Why: unknown team codes are dropped rather than passed to the API, override lists are truncated
  to the same cap the UI enforces so a crafted link cannot ask for a line-up the app refuses to
  draw, ids are integers only, and it is `replaceState` so flipping opponents does not bury the
  page under back-button presses. A reload keeps my matchup. That was the cheapest of my
  round 1 asks and it was done properly.

### The backtest page refuses to be mistaken for a record
- Where: `Front-End/src/components/TrackRecordPanel.js:79-105`
- Why: the heading says "Backtest record", the alert says "This is a backtest, not a live
  record", and the body says nothing in it was published before tipoff and nobody waited to find
  out. A thin tier is labelled thin (`:9`). It is not the thing I asked for, but it does not
  pretend to be, and in this category that restraint is rare.

## Urgent (fix now)

### Team records are dead on screen
- Where: `Front-End/src/components/ProbabilitySplitBar.js:108-111`
- What and why: see Regressions. The API sends `{"w":15,"l":9}`, the reader accepts strings only,
  so the record never appears. This is my own one-point item, written and non-functional, and
  nothing in 224 front-end tests catches it because the only fixture is a string
  (`Front-End/src/lib/samplePrediction.js:24`).
- Fix: accept the object shape, format `w-l`, and add a test using the server's real shape.

### A supplied game date produces a schedule claim labelled "measured" that is not
- Where: `Back-End/api/app.py:1158-1165,1341-1344`, `Back-End/nba/features/state_store.py:170-177`
- What and why: see Regressions. 347 days of gap is reported as "Days of rest: 6" with
  `source: "measured"`. This is the trap laid for the date control the product still needs.
- Fix: keep `schedule_known` false when the raw gap exceeds `REST_CLIP_HI`, null the values, say
  which date the snapshot actually has, and add the supplied-date test the round 1 notes asked
  for.

### A past game date is still silently answered as a different game, now with a fake back-to-back
- Where: `Back-End/api/app.py:687-697`
- What and why: see Regressions. 200, substituted date, `rest_days` 0 and `is_back_to_back` true
  for both sides, no `warnings` key.
- Fix: 422, or a required `warnings` array that covers both the clamped-past and the
  accepted-far-future cases, with `schedule_known` forced false in both.

## Should fix

### The headline claims "Prediction for 7 December 2025" when I never asked for a date
- Where: `Front-End/src/components/ProbabilitySplitBar.js:88,166`, against
  `Back-End/api/app.py:1336-1337`
- What and why: with no `gameDate` in the request the API falls back to the snapshot timestamp
  (`_game_date` returns `floor_ts`, `Back-End/api/app.py:689-690`) and reports it as
  `matchup.game_date` with `game_date_supplied: false`. The UI renders the first field and
  ignores the second, so the line I screenshot reads "Prediction for Dec 7, 2025. Team and roster
  data is from Dec 7, 2025, 346 days ago." A reader is being told the prediction is for a night
  eleven months in the past, which it is not: it is a neutral-schedule matchup with no date at
  all.
- Fix: read `matchup.game_date_supplied`. When false, drop the "Prediction for" clause and say
  "No game date given, so the schedule is treated as neutral", which is also what
  `schedule.note` already says. Keep the staleness clause either way.

### There is still no slate, and the backend half is finished
- Where: `Back-End/api/app.py:1608` and `:1547-1572` (exists), no consumer in `Front-End/src`
- What and why: `POST /api/predict/batch` takes up to 32 matchups, returns per-item errors, and
  lifts exactly the row fields a list needs: both probabilities, tier, favoured team, toss-up
  flag, extrapolation flag and top factor with its label and direction. I probed it with three
  matchups and every field came back populated. The front end never calls it, so my Tuesday is
  still one game at a time. This is the single largest remaining gap in my lens and it is now
  mostly a client-side job.
- Fix: a list screen that takes a set of matchups, posts one batch request, renders one row per
  game sorted by distance from the home-court baseline, and links each row into the existing
  detail view through the URL state that already exists. No schedule source needed for the
  interim version: let me paste or multi-select a set and keep it in the URL like everything else.

### Nothing records what the app told me
- Where: no persistence anywhere in `Back-End/api` or `Back-End/nba`; `/api/track-record`
  serves a backtest artifact (`Back-End/api/app.py:1904-1912`)
- What and why: unchanged from round 1 and unchanged in importance. The product can tell me how
  it did on 4,913 games from 2021 to 2024. It cannot tell me how it did on the eight games I
  looked at last Tuesday. Every week starts from zero trust, I have no running line to post in
  the chat, and when the data snapshot finally moves there will be nothing to compare against.
- Fix: as round 1. Append-only JSONL or SQLite under a writable directory through the
  `assert_writable` guard, never into `data/`; `GET /api/history?since=`; a panel that renders it
  and says plainly when there are too few resolved games to mean anything. The backtest panel
  already has the "live" wording branch for this (`TrackRecordPanel.js:81,91`), so the UI half is
  partly built.

### The link I can now copy does not resolve for anyone but me
- Where: `Front-End/src/hooks/usePrediction.js:3`, `Front-End/src/hooks/useModelInfo.js:5`,
  `Front-End/public/index.html` (no `og:` or `twitter:` meta)
- What and why: `shareSummary` puts `window.location.href` in the clipboard
  (`CopySummaryButton.js:45-47`), and the page it names talks to `http://localhost:5000`. No
  tracked file or doc mentions `REACT_APP_API_URL`. So the one genuinely new sharing capability
  terminates in a URL my friends cannot open, and the preview card is blank besides. Sharing is
  the entire premise of this lens.
- Fix: make the API base a relative `/api` when the variable is unset, document the variable,
  and add Open Graph plus Twitter card tags with a static title, description and the existing
  `assets/app-mark.svg`. Then the copied text is worth the line it occupies.

### The front end still cannot ask about a specific night
- Where: `Front-End/src/hooks/usePrediction.js:89-93`
- What and why: the API has accepted `gameDate` since round 1 and now does something real with
  it, and the client still never sends one. So the rest factor is permanently inert for every
  actual user of the product, and the back-to-back is the single most actionable thing a weekly
  pick-em player looks for.
- Fix: a date control beside the pickers, defaulted to today, carried in the URL and the request
  body and shown in the headline. Do this only after the "measured" labelling bug above is
  fixed, or it ships a lie.

## Nice to fix

### Out-lists are keyed by side, not by team
- Where: `Front-End/src/App.js:69,143-150`
- What and why: holding Boston fixed and cycling five opponents still loses the Boston ticks the
  moment I change the Boston picker, and coming back to a team does not restore what I had. The
  per-side fix removed the worst of this; the remembering half is still missing.
- Fix: key `forcedOut` by team code, write the map into the URL as it already writes the lists,
  and restore on selection.

### Two sources of truth for "is the schedule assumed"
- Where: `Front-End/src/components/KeyFactorsPanel.js:64` versus `Back-End/api/app.py:1254`
- What and why: the API now tags the group itself with `assumed`, and the UI ignores it and
  re-derives the same fact from `meta`/`matchup` flags through
  `isScheduleAssumed` (`Front-End/src/lib/predictionFields.js:191-206`). They agree today. They
  will stop agreeing the first time a second factor becomes assumable, and the UI will then draw
  a confident bar over an assumed input, which is exactly the round 1 defect.
- Fix: prefer `g.assumed` when the group carries it, and keep `isScheduleAssumed` only as the
  fallback for an older server.

### `rest_days` in the payload is the clipped model input, not a day count
- Where: `Back-End/api/app.py:1104` (`_num(st.rest_c)`) versus
  `Back-End/nba/features/state_store.py:152,175`
- What and why: `derive_rest` computes a raw gap and a clipped `rest_c` and the API publishes the
  clipped one under the name `rest_days`. A reader, or a share text, that says "6 days of rest"
  when the gap was 9 is wrong in a small way and wrong in a large way when the gap was 347.
- Fix: publish both, `rest_days` as the raw gap and `rest_c` as the model input, and have the
  narrative use the raw figure.

### No Open Graph or Twitter card tags
- Where: `Front-End/public/index.html:1-21`
- What and why: this was half of the round 1 CRA-defaults item and it is the half that matters
  for sharing. The title and manifest were fixed; the preview was not.
- Fix: four meta tags and the existing mark.

### The headline card has grown long
- Where: `Front-End/src/App.js:293-297`, `Front-End/src/components/ProbabilitySplitBar.js:113-274`
- What and why: the one card I screenshot now holds two team blocks, the date and staleness line,
  the bar, two chips, the bold no-news line, the frequency phrase, the baseline sentence, the
  toss-up line when it applies, the two-paragraph bucket check and the copy button. Everything in
  it earned its place individually, and I have not measured the rendered height, so this is an
  observation about composition rather than a measurement. But the thing I actually crop to is
  the top four lines, and on a phone the honest qualifiers are now the part most likely to be
  cropped off.
- Fix: once the copy-as-text path is the recommended way to share, say so next to the button, and
  consider a dedicated fixed-aspect share view that guarantees the date and the staleness line
  travel inside the image.

## New things to add

### A slate screen over the batch route
As in Should fix. This is now the highest-value addition in my lens by a distance, because the
backend is done and the remaining work is a list and a sort.

### A pick-em export
One line per game, away at home, pick, probability, strength label, plus a CSV. Trivial once a
slate exists, and it removes the last manual step in my week.

### A team compare view on `/api/teams`
Thirty rows with rank, record, Elo and talent, sortable, plus record and rank inline in the
picker menu items. The route has shipped unchanged for two rounds and has never been called.
"Is Denver better than Boston" is the argument my chat actually has, and I still have to invent a
matchup to answer it, which mixes in home court.

### A date control, after the labelling fix
See Should fix. The input that makes both the schedule factor and a slate meaningful.

### A hostable build
A documented `REACT_APP_API_URL`, a relative API default, and preview meta tags. Without this the
URL state and the copy-summary button are features I use alone.

## Notes for the next review

- Re-run my probes, they are cheap and read-only. Through `app.test_client()` on
  `Back-End/.venv\Scripts\python.exe`: post `{"homeTeam":"bos","awayTeam":"lal"}` and check
  `matchup.home.rest_days` is still `null` and `schedule.source` is still `"assumed_neutral"`.
  Then post the same body with `"gameDate":"2027-01-15"` and check whether
  `schedule.source` still says `"measured"` and the sentence still says "Days of rest: 6". If it
  does, the urgent labelling finding has not been fixed. Then post `"gameDate":"2025-11-01"` and
  check for a `warnings` key and for `is_back_to_back` true on both sides.
- Check `matchup.home.record`. If it is still a dict, grep
  `Front-End/src/components/ProbabilitySplitBar.js` for `typeof r === 'string'`. If both are
  still true, the record is still dead and the fix is one line.
- Grep `Front-End/src` for `gameDate`, `api/teams` used as a fetch rather than an exclusion list,
  `predict/batch`, and `game_date_supplied`. All four are absent today. Each new hit is a
  concrete gain in this lens.
- Grep `Back-End` for a history or ledger route and for any write of a served prediction. Empty
  today, two rounds running.
- Watch `docs/REBUILD_NOTES.md:275-278`. It has now been wrong about the as-of date in both
  directions in consecutive rounds. If `test_docs_truth.py` has not grown a check for the
  headline date line, that sentence will be wrong again.
- Watch the snapshot. `state_as_of` is still 2025-12-07 and the UI now reports the age in days,
  which was the right fix. If the number in that line has gone up and nothing else changed, the
  honest reading is that the product is a year further from the season it describes, not that the
  disclosure got better.

## Independent verification

An independent skeptic re-ran every claim above against commit `e7412c2`, read the cited lines,
probed the serving path in process through the Flask test client, and used `git show 4be4a16` to
check each claimed regression against the round 1 code rather than against the claim. Both suites
were run: backend 532 passed, 5 skipped (all 5 gated on "no complete pickled bundle under
artifacts/CURRENT"); front end 18 suites, 224 passed, 224 total.

One finding applies to four of the seven claims and is stated once here. `gameDate` appears
nowhere in `Front-End/src` (verified by grep over the whole tree). The shipped UI never sends a
tipoff date, so every defect reachable only by supplying `gameDate` is an API only defect today,
not something a user of the product can trigger. The report itself says this at
`docs/reviews/2026-11-19/18-group-chat-user.md:339` ("The front end still cannot ask about a
specific night"), so the two statements are consistent, but it changes the severity: an urgent
label belongs to something the reviewer's own weekly loop walks into, and this is not that.

### 1. "Team records are dead on screen"

**Verdict: Confirmed. Corrected severity: should-fix (down from urgent).**

Every element reproduces. `Back-End/nba/features/state_store.py:499` writes
`"record": {"w": wins, "l": losses}` into the serving state; `Back-End/api/app.py:1100` passes it
through unchanged as `"record": raw.get("record")`; `Front-End/src/components/ProbabilitySplitBar.js:108-111`
accepts a string only. Probed in process, `matchup.home.record` is `{'l': 9, 'w': 15}` and
`/api/teams` returns `{"l": 1, "w": 23}` for OKC, so both routes are the dict shape. The render
branches at `:128` and `:148` cannot fire. Grepping all of `Front-End/src` for `this season`
returns only the two unreachable lines themselves, so no test asserts the record on screen, and
the only fixture is the string at `Front-End/src/lib/samplePrediction.js:24`. The 224 figure is
exact: 18 suites passed, 224 tests passed.

I could not break this claim and did not try to soften the facts. The severity is what I would
move. Nothing false reaches the screen; a line is absent. Against a payload that elsewhere states
a schedule claim as measured when it is not, a missing optional subtitle is not the same class of
problem, and the report's own grading treats it as a one point item at
`docs/reviews/2026-11-19/18-group-chat-user.md:41`.

### 2. "A supplied game date produces a schedule claim labelled measured that is not"

**Verdict: Confirmed. Corrected severity: should-fix (down from urgent).**

Posting `{"homeTeam":"bos","awayTeam":"lal","gameDate":"2026-11-19"}` in process returns 200 with
`rest_days` 6.0 and `is_back_to_back` false on both sides, `rest_assumed` false,
`schedule` `{"assumed": false, "source": "measured", "note": "Rest and back-to-backs are derived
from a real game date."}`, and the sentence "Neither team is on a back-to-back. Days of rest:
Boston Celtics 6, Los Angeles Lakers 6." The mechanism is as cited:
`Back-End/nba/features/state_store.py:171-177` takes the calendar day gap and clips it with
`np.clip(gap, config.REST_CLIP_LO, config.REST_CLIP_HI)`, bounds 0.0 and 6.0 at
`Back-End/nba/config.py:81-82`, so a 347 day gap becomes 6. `Back-End/api/app.py:1341-1344` emits
the `measured` label off `schedule_assumed` alone, with no check that the supplied tipoff is
anywhere near the snapshot. Nothing else in the body flags it: `limitations` carries only the
standing "Team state is as of 2025-12-07 15:00:00", `extrapolation.is_extrapolated` is false, and
there is no `warnings` key.

I did find one piece of coverage that argues the gap is untested rather than deliberate, which
supports the claim. Grepping `Back-End/tests` for `gameDate` finds only the three garbage input
cases (`test_api_contract.py:446-449`, `test_api_batch.py:132`, `test_api_batch.py:298`). No test
anywhere posts a valid tipoff date, so neither the clip nor the `measured` label has an assertion
against it.

Two parts of the framing I would not let stand. First, "none of that is measured" is stronger than
the code: the gap genuinely is computed from two real timestamps, so the defect is that a clipped
model input is printed as a day count and that an absurd gap is not refused, not that a constant is
being laundered. The report already makes exactly that distinction as a separate nice-to-fix at
`:369`. Second, "it undoes the one honesty fix that mattered most to me in round 1" is overstated.
The assumed branch is intact on the default path, verified live (`rest_days` null,
`is_back_to_back` null, `rest_assumed` true, `source` `assumed_neutral`, and the sentence "This
factor is not telling you anything about this game"), and the default path is the only one the
shipped UI uses.

### 3. "A past game date is still silently answered as a different game, now with a fake back-to-back"

**Verdict: Confirmed. Corrected severity: should-fix (down from urgent).**

Posting `gameDate` `2025-11-01` returns 200 with `matchup.game_date` `2025-12-07 14:30:00`,
`game_date_supplied` true, `rest_days` 0.0 and `is_back_to_back` true on both sides,
`rest_assumed` false, and "Both teams are on the second night of a back-to-back. Days of rest:
Boston Celtics 0, Los Angeles Lakers 0." The clamp is at `Back-End/api/app.py:687-697`
(`return floor_ts if gd < floor_ts else gd`), and the mechanism the claim gives for the zero is
right: the clamp lands on the same calendar day as `last_game_date`, so the normalised day
difference is 0 and `gap <= B2B_MAX_GAP_DAYS` is true. There is no `warnings` key in the body;
the top level keys are `data_quality`, `explanation`, `extrapolation`, `limitations`, `matchup`,
`meta`, `players`, `probability`, `rotation`, `schedule`.

The one correction is reachability, as above: a sceptic in a group chat cannot do this from the
app, because the app has no date field. It takes a hand written request to the API.

### 4. "Team records added for my round 1 complaint never render, because the API sends an object"

**Verdict: Partly. Corrected severity: should-fix, and not a regression.**

The defect is confirmed in full, by the same evidence as claim 1, and the duplication between the
two entries is the report's own structure rather than two separate problems.

What does not survive is the regression framing. `git show 4be4a16:Front-End/src/components/ProbabilitySplitBar.js`
grepped for `record` returns nothing: round 1 did not render the record either, and round 1's
payload already sent the same dict (`git show 4be4a16:Back-End/api/app.py:259-265` passes
`ht["record"]`). `recordOf` arrived in `937ed0f`, so this is new code that has never worked, not
behaviour that worked and stopped. Nothing regressed. "Worse than not having been attempted" is a
judgement about the comment at `:105-107` claiming the record "was never shown", and that reading
is fair, but it is an opinion and it does not make the item a regression. Filed under Regressions
it overstates; filed under Should fix it is accurate.

### 5. "A supplied game date is labelled measured when the gap is nonsense"

**Verdict: Confirmed. Corrected severity: should-fix (down from urgent), regression framing sound.**

Same reproduction as claim 2, and every line cited checks out, including
`Back-End/api/app.py:1104` as the field that withholds rest while the schedule is assumed and
prints `st.rest_c` when it is not.

The regression half I tried hardest to break and could not. `git show 4be4a16:Back-End/nba/features/state_store.py`
shows `"rest_c": 2.0` and `"b2b": 0` written flat at `:90-91`, no `derive_rest`, no
`SCHEDULE_KNOWN_KEY`, and `git show 4be4a16:Back-End/api/app.py` has no `schedule` block at all.
So the `measured` label and the varying number are both genuinely new, and "round 1's constant was
at least the same wrong number everywhere" is accurate.

The counterweight is the one the severity turns on. In round 1 the wrong rest claim was on 100
percent of responses with no label; today it is on responses that supply a date, which the UI
never does, and the default path is honest. The reach of the defect went down sharply even though
one narrow flavour of it got a worse label. That is a net improvement with a new sharp edge, not a
step backwards, and the sharp edge is a trap for the date control rather than damage to the
shipped product, which is how the claim itself describes it.

### 6. "A clamped past date now manufactures a back-to-back for both teams"

**Verdict: Partly. Corrected severity: should-fix (down from urgent).**

The behaviour change is real and I verified it from the round 1 code rather than from the claim:
round 1 had `rest_c` hardcoded 2.0 and `b2b` 0 (`git show 4be4a16:Back-End/nba/features/state_store.py:90-91`),
so a clamped past date returned `rest_days` 2.0 and `is_back_to_back` false. Today the same request
returns 0.0 and true. New, confirmed, and reproduced live.

Two parts fail. "In round 1 the clamp was silent but harmless, because rest was a constant" is
wrong on its own terms: round 1 printed that constant as a fact on every response with no assumed
flag anywhere, which is the reviewer's own round 1 urgent finding at
`docs/reviews/2026-11-19/18-group-chat-user.md:69`. The clamp was not harmless in round 1; it
produced a confident false rest claim too, just a different one. And the payload is now strictly
more informative about the substitution than it was: round 1's matchup block carried only
`"game_date": str(gd)` with no `game_date_supplied`
(`git show 4be4a16:Back-End/api/app.py:258-267`), so a client could not tell a supplied date from a
default. Today `game_date_supplied` is true while `matchup.game_date` shows the substituted value,
which is a detectable signal, however ungracious. The missing `warnings` array is a real gap, but
"no way to know" is not the situation.

### 7. "The documentation correction about my own finding is now false"

**Verdict: Confirmed. Corrected severity: nice-to-fix.**

The bullet at `docs/REBUILD_NOTES.md:276-279` reads "this line previously claimed 'every panel
states its as-of date', which is false. The date appears on the Model tab, in the `limitations`
list the API returns, and in the closing sentence of the Why tab. It is not on the headline
probability." It is on the headline probability:
`Front-End/src/components/ProbabilitySplitBar.js:159-173` renders "Prediction for {gameDay}" plus
"Team and roster data is from {stateDay}, {age} days ago." directly under the two percentages,
inside the same component as the numbers. The commit history is exactly as described:
`603b012` ("Fix F7: rewrite the front-door docs from the live artifact bundle", 2026-11-18
08:42:10) wrote the correction, `8a7f091` ("Fix verified front-end defects from the 2026-11-17
review", 08:42:30) added the headline date line, and the `git merge-base` ancestry check says
neither is an ancestor of the other in either direction. Two parallel worktrees, both merged, and the doc now
understates the product.

One correction to the citation: the bullet is at `:276-279`, not `:275-278`. The note to the next
review at `:437` carries the same off by one and should be updated with it.

On severity: the report calls this "small on its own" and I agree with that more than with its
placement under Regressions. A stale doc bullet that understates a shipped fix costs a future
reviewer one grep. It is worth fixing, and the suggestion elsewhere in the report that
`test_docs_truth.py` grow a check for the headline date line is the right durable fix, but it is
nice-to-fix, not a regression in the product.
