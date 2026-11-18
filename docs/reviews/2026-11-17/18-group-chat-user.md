# Review: the weekly group-chat user (18-group-chat-user)

I am the person who opens this every Tuesday, checks the night's games, screenshots the
best one into a group chat, and fills in a pick-em sheet. Then next week my friends ask
whether it was right. Everything below is judged against that loop, and only that loop.

## Grade: 4/10

This is a very good single-matchup explainer wearing the clothes of a weekly product.
The one thing I actually want to send to friends, "Boston 62.7%, and here is why, and
here is what happens if Jokic sits", works and is genuinely fun: the player out-toggle
(`Front-End/src/components/PlayerImpactPanel.js:56`, wired to the same roster arithmetic
the model uses at `Back-End/nba/features/state_store.py:108`) is the single best
group-chat feature in the app. But the repeat-use loop is absent at every joint. There is
no slate: the service advertises four routes and none takes more than one matchup
(`Back-End/api/app.py:309`), so an eight-game Tuesday is sixteen dropdown selections and
eight separate screenshots. There is nothing shareable: the prediction endpoint is
POST-only (`Back-End/api/app.py:163`), the front-end keeps the matchup in component state
with no URL or storage sync (`Front-End/src/App.js:15`), and a reload wipes it, so I
cannot send a link, bookmark a matchup, or reopen what I looked at last night. There is no
memory: nothing anywhere writes a prediction down and no endpoint reads one back, so the
question my friends actually ask, "was it right last week", cannot be answered by this
product at all, only by the frozen holdout table in the third tab. There is no comparison:
`/api/teams` already returns Elo rank, record and talent for all thirty teams
(`Back-End/api/app.py:121`) and the front-end never calls it (zero references to
`api/teams` anywhere in `Front-End/src`). And the surface I would screenshot carries no
date, while the model state is from 2025-12-07 and today is 2026-11-17. I am not grading
it lower because the core answer is honest, calibrated and well explained, and because two
of the blockers (slate, ledger) are additions rather than repairs. I am not grading it
higher because the Rest and schedule factor I most want on a Tuesday is a hardcoded
constant rendered as a sentence of fact (verified below), and because a dated-looking
screenshot with no date on it is the exact way this product embarrasses me in a chat.

### What would raise this by 1 point
- `matchup.game_date` and `meta.state_as_of` rendered inside `ProbabilitySplitBar`, so the
  screenshot itself says what night and what data vintage it refers to.
- Team records shown next to the two team names in the headline block (the API already
  returns `matchup.home.record` at `Back-End/api/app.py:260`, and nothing displays it).
- Matchup encoded in the URL (`?home=bos&away=lal`) and read back on load, so a reload
  keeps my matchup and a pasted link reproduces it.
- A "copy summary" button that puts the two probabilities, the tier, the frequency phrase
  and the as-of date on the clipboard as plain text.
- A test asserting that the served Rest and schedule contribution differs between two
  matchups with different schedule situations. Today no test does
  (`Back-End/tests/test_train_serve_parity.py:98` only proves the opponent matters).

### What would raise this by 3 points
- A slate view: one request returns every matchup for a given date, rendered as a list I
  can screenshot once. Requires a schedule source and a batch endpoint, neither of which
  exists today.
- A prediction ledger: every served prediction persisted with its inputs and build id, a
  results backfill, and a page showing my record, calibration, and biggest hits and misses
  over the last N weeks. This is the single change that turns the app into a habit.
- Rest and back-to-backs computed from a real game date instead of the hardcoded 2.0 at
  `Back-End/nba/features/state_store.py:90`, so the schedule factor varies per game.
- A team compare view built on the already-live `/api/teams` payload, so I can settle a
  "who is actually better" argument without running a fake matchup.
- A share card (text or PNG) stamped with game date, as-of date and build id.

## What I looked at

Opened and read in full: `Back-End/api/app.py`, `Back-End/nba/features/state_store.py`,
`Back-End/nba/features/spec.py`, `Back-End/nba/features/assemble.py`,
`Back-End/nba/explain/contributions.py`, `Back-End/nba/explain/narrative.py`,
`Back-End/scripts/refresh_state.py`, `Front-End/src/App.js`,
`Front-End/src/hooks/usePrediction.js`, all five components under
`Front-End/src/components/`, `Front-End/src/lib/teamColors.js`,
`Front-End/public/index.html`, `Front-End/public/manifest.json`, `Front-End/src/App.css`,
`Front-End/package.json`, the shipped bundle metadata at
`Back-End/artifacts/20260908T202607Z_c08071d/metadata.json`, and the relevant parts of
`docs/REBUILD_NOTES.md` and `docs/ARCHITECTURE_PLAN.md`.

Ran: the test suite (31 passed, 6.09s) and two read-only in-process probes of the Flask
app through `app.test_client()` (no server bound, no file written) to confirm what the API
actually returns for a default request, for a future `gameDate`, and for a past `gameDate`.

Deliberately not covered: model quality, calibration method, leakage, feature engineering,
code organisation, security, accessibility and visual design. Other reviewers have those.
I did not evaluate whether 0.6609 accuracy is good, only whether I can tell over time that
it is.

## Strengths

### The out-toggle is a real group-chat feature
- Where: `Front-End/src/components/PlayerImpactPanel.js:56`, `Back-End/api/app.py:185`,
  `Back-End/nba/features/state_store.py:115`
- What and why: ticking a player out re-runs the prediction through the same roster
  aggregation the training features used, not a parallel shortcut. "What if Jokic sits" is
  exactly the argument my group chat has every week, and this answers it with a number that
  moves. The per-player table is also the one panel where I can check the arithmetic
  myself, because `minute_share * gs36` sums to the team rating shown beside the name
  (`Back-End/api/app.py:242`).

### Confidence is measured against the home-court baseline, not 50%
- Where: `Back-End/api/app.py:71`, `Front-End/src/components/ProbabilitySplitBar.js:50`
- What and why: a 58% home pick is labelled a coin flip rather than a lean, and the
  always-home baseline is drawn as a tick on the same axis. That is the difference between
  a screenshot that informs my friends and one that misleads them, and it is the detail
  most products in this category get wrong.

### The previous result stays on screen while a new one loads
- Where: `Front-End/src/hooks/usePrediction.js:41`, `Front-End/src/App.js:84`
- What and why: when I flip through five opponents in a row the panel dims instead of
  blanking, and a stale response cannot overwrite a newer one
  (`Front-End/src/hooks/usePrediction.js:54`). That makes rapid comparison across opponents
  tolerable even without a slate view.

### The honesty panel gives me something to answer "is this any good" with
- Where: `Front-End/src/components/ModelHonestyPanel.js:31`, `:40`
- What and why: accuracy against the always-home floor, log loss, Brier, ECE, AUC, plus the
  line about betting markets landing in the high 60s. It is frozen holdout evidence rather
  than my own record, but it is honest, specific, and the only quantitative defence of the
  product in the UI.

## Urgent (fix now)

### The Rest and schedule factor is a hardcoded constant presented as a fact about tonight
- Where: `Back-End/nba/features/state_store.py:90`, `Back-End/api/app.py:196`,
  `Back-End/nba/explain/narrative.py:48`
- What and why: serving state stores `"rest_c": 2.0, "b2b": 0` for all thirty teams, with a
  comment saying "The API overrides this if given one". The API never overrides it: the two
  `state_from_dict` calls at `Back-End/api/app.py:196` pass only `as_of` and `forced_out`,
  never `rest_c` or `b2b`. So `D_rest` and `D_b2b` (both REQUIRED features,
  `Back-End/nba/features/spec.py:53` and `:55`) are exactly zero in every served
  prediction. I verified this in-process: BOS vs LAL with no date, and the same matchup with
  `gameDate` 2026-11-17, both return `rest_days` 2.0 for each side, `is_back_to_back` false
  for each side, an identical probability of 0.6268, and an identical Rest and schedule
  contribution of -0.0361 (nonzero only because of the scaler mean in
  `Back-End/artifacts/20260908T202607Z_c08071d/metadata.json`, so it is the same constant
  for every matchup in the app). The sentence rendered under that bar is always, verbatim,
  "Neither team is on a back-to-back. Days of rest: Boston Celtics 2, Los Angeles Lakers
  2." For my use this is the worst possible failure mode: the back-to-back is the single
  most actionable thing a weekly pick-em player looks for, the app states a specific claim
  about it in plain English, the claim is a default value, and nothing in the UI says so.
  `Back-End/api/app.py:260` likewise reports `rest_days` and `is_back_to_back` inside
  `matchup`, which reads as observed fact. This is also a quiet accuracy cost: the model was
  fitted with real rest values (`Back-End/nba/features/assemble.py:108`), so every live
  prediction is served with two of its nine inputs pinned at the neutral point.
- Fix: two parts, shipped together. First, make the schedule real at serve time: accept
  `gameDate` as the game date, compute `rest_c = clip((gameDate - last_game_date).days, 0,
  6)` and `b2b = 1` when that difference is 1, per side, from `last_game_date`, which is
  already in the state dict (`Back-End/nba/features/state_store.py:92`), and pass them as
  the `rest_c=` and `b2b=` arguments `state_from_dict` already accepts
  (`Back-End/nba/features/state_store.py:108`). Second, until a real date is supplied, mark
  the factor unavailable rather than narrating it: have the API tag the group with
  `"available": false` plus a reason, carry that through `grouped()`
  (`Back-End/nba/explain/contributions.py:79`), and have `KeyFactorsPanel` render it as
  "not available for this prediction" instead of a bar and a sentence. Add a test that two
  matchups with different `last_game_date` and `gameDate` produce different `D_rest`
  contributions at the HTTP layer.

### Nothing I would screenshot carries a date, and the data is eleven months old
- Where: `Front-End/src/components/ProbabilitySplitBar.js:29` through `:67`,
  `Front-End/src/components/ModelHonestyPanel.js:64`, `Front-End/src/App.js:85`
- What and why: the headline block I screenshot contains two team names, two percentages, a
  tier chip and a baseline tick. No game date, no as-of date, no records, no build id. The
  only as-of indicator in the entire UI is one chip on the third tab. Meanwhile the shipped
  bundle reports `state_as_of` 2025-12-07 and `latest_season` 2025
  (`Back-End/artifacts/20260908T202607Z_c08071d/metadata.json`) and today is 2026-11-17:
  every roster, record and Elo is roughly eleven months and a full offseason stale, so the
  probability describes last season's teams. When I paste that screenshot into a group chat
  on a November 2026 evening it reads as a prediction about tonight, and there is nothing on
  the image to contradict that. `docs/REBUILD_NOTES.md` states under "Still open" that
  "Every panel states its as-of date", which the shipped UI does not do: I checked every
  component, and `state_as_of` appears exactly once
  (`Front-End/src/components/ModelHonestyPanel.js:64`). The API does return
  `matchup.game_date` (`Back-End/api/app.py:266`) and records (`Back-End/api/app.py:260`); a
  grep of `Front-End/src` for `game_date`, `record`, `rest_days`, `is_back_to_back`,
  `last_game_date` and `edge_over_baseline` returns no hits at all, so the client discards
  all of it.
- Fix: put a single line directly under the two probabilities in `ProbabilitySplitBar.js`:
  the game date from `matchup.game_date`, each team's record from `matchup.home.record` and
  `matchup.away.record`, and "team data as of {meta.state_as_of}". When `state_as_of` is
  more than roughly fourteen days before today, render that line as a warning rather than
  caption text and say plainly that rosters and records come from an older snapshot. Then
  make the claim in `docs/REBUILD_NOTES.md` true, or correct it.

### A past game date is silently answered as if it were today
- Where: `Back-End/api/app.py:193` through `:195`
- What and why: `gd = pd.Timestamp(data["gameDate"])`, then `if gd < as_of: gd = as_of`. I
  probed it: posting `gameDate` 2025-11-01 returns HTTP 200 with `matchup.game_date` of
  2025-12-07 14:30:00, a full prediction, and no warning field anywhere in the response body
  (top-level keys are explanation, limitations, matchup, meta, players, probability,
  rotation). The natural first thing a sceptical weekly user does is test the model on games
  that already happened, and the app quietly answers a different question using state from
  after those games were played. It looks like it worked. Combined with the point above, the
  front-end would not even show me the swapped date, because it never renders
  `matchup.game_date`.
- Fix: do not silently clamp. Either return 422 with a clear message ("this build's team
  state is as of {as_of}; it cannot answer for an earlier date"), or keep the clamp and add
  an explicit `"warnings": [...]` array to the response that the UI is required to render. A
  real retrospective mode is a bigger feature and belongs under New things to add; the
  urgent part is that the API stops pretending.

## Should fix

### One matchup at a time: there is no slate, and no way to batch
- Where: `Back-End/api/app.py:163`, route list at `Back-End/api/app.py:309`,
  `Front-End/src/hooks/usePrediction.js:43`, `Front-End/src/App.js:64`
- What and why: `/api/predict` takes exactly one `homeTeam` and one `awayTeam`, the service
  advertises only four routes, and the client fires one POST per matchup. For a normal eight
  to twelve game night that is sixteen to twenty-four dropdown selections and one screenshot
  per game. That is the difference between a product I open every Tuesday and a toy I showed
  my friends once. There is also no schedule anywhere in the project: serving state
  explicitly notes "Next game is unscheduled in this snapshot"
  (`Back-End/nba/features/state_store.py:88`), so the app does not know which teams play
  each other tonight even in principle.
- Fix: add `POST /api/predict/batch` taking a list of matchups and returning the compact
  fields a list view needs (names, codes, probabilities, tier, top factor), reusing the
  existing single-matchup path internally so there is no second feature route. Then add a
  slate screen that takes a date, calls the batch endpoint, and renders one row per game
  with a click through to the existing detail tabs. The schedule source is the open
  question: until a real one exists, let me paste or multi-select a set of matchups and save
  that set, which gives most of the value with no new data dependency.

### Nothing is shareable: POST-only endpoint plus no URL state
- Where: `Back-End/api/app.py:163`, `Front-End/src/App.js:15`,
  `Front-End/src/hooks/usePrediction.js:3`
- What and why: the matchup lives in `useState('')` with no URL, no storage and no router (a
  grep of `Front-End/src` for `localStorage`, `sessionStorage`, `URLSearchParams`,
  `window.location`, `navigator.share`, `clipboard` and `react-router` returns nothing). So:
  a reload wipes my matchup; I cannot bookmark "LAL at BOS"; I cannot send a friend a link
  to the prediction, only an image; and because the endpoint is POST-only there is no URL
  that reproduces a prediction even by hand. On top of that `API_URL` defaults to
  `http://localhost:5000`, so a link would not resolve for anyone but me anyway. Sharing is
  the entire point of a group-chat habit and the app has no path to it other than a
  screenshot.
- Fix: three cheap steps. Sync `homeCode`, `awayCode` and the forced-out lists to the query
  string and read them on first render, so the URL is the shareable unit. Add
  `GET /api/predict?home=bos&away=lal` as a read-only alias of the POST body, so a URL maps
  to a prediction. Add a "copy summary" button that builds a short plain-text block from
  fields the API already returns (`probability.frequency_phrase` at
  `Back-End/api/app.py:274`, the per-group sentences at `Back-End/api/app.py:225`, plus the
  game date and as-of date), because text pastes better into a chat than an image and
  survives compression.

### No prediction is ever recorded, so "was it right last week" is unanswerable
- Where: `Back-End/api/app.py:246` (the response is returned and nothing is persisted); no
  history, outcome or prediction-log code exists anywhere in `Back-End/api` or
  `Back-End/nba` (grep for `history`, `slate`, `outcome`, `prediction_log` returns only
  unrelated `rest_schedule` matches)
- What and why: this is the biggest single gap in my lens, and it is not in the
  self-reported gaps list in `docs/REBUILD_NOTES.md`. The app can tell me how it did on
  4,913 holdout games from 2021 to 2024. It cannot tell me how it did on the eight games I
  looked at last Tuesday, because it did not keep them. So every week starts from zero
  trust, I have no running record to post in the chat, and I cannot catch a regression after
  a data refresh. The infrastructure argument is just as strong: the moment a live refresh
  lands, a ledger is the only way to notice the model got worse.
- Fix: write every served prediction to an append-only local store (JSONL under a new
  writable directory, or SQLite) with timestamp, build id, both team ids, the probability,
  the feature vector, the overrides and `state_as_of`. Respect the read-only rule: this is
  new data, never a write into `data/raw` or `data/processed`, and it should go through the
  `assert_writable` guard in `Back-End/nba/paths.py`. Add `GET /api/history?since=...`
  returning those rows joined to actual results where known, plus an aggregate block (n,
  accuracy, log loss, Brier, calibration by bin). Add a "Track record" tab that renders it,
  and a one-line "last 7 days: X of Y, log loss Z" chip in the header once there are enough
  rows to mean anything.

### I cannot compare two teams without faking a matchup, and the data is already live
- Where: `Back-End/api/app.py:121` through `:141`; zero references to `api/teams` in
  `Front-End/src`
- What and why: `/api/teams` returns all thirty teams with code, full name, record, Elo,
  `elo_rank` and `talent`, sorted by Elo, with an `as_of`. I probed it: 30 teams, OKC first
  at Elo 1792.0 with a 23-1 record. The front-end never calls it. `TeamPicker` instead
  builds its options from a local JSON file (`Front-End/src/components/TeamPicker.js:3`,
  `Front-End/src/lib/teamColors.js:1`), so the dropdown shows thirty names with no records,
  no ranks and no indication of which teams are actually good. In a group chat the argument
  is usually "is Denver better than Boston", not "simulate Denver at Boston", and I
  currently have to invent a matchup to get an answer, which mixes in home court and muddies
  it.
- Fix: add a compare or standings view rendering the `/api/teams` payload as a sortable
  table (rank, team, record, Elo, talent), and surface record plus Elo rank inline in the
  `TeamPicker` menu items so picking a team is itself informative. Both are pure client work
  against a route that already ships.

### The front-end cannot ask about a specific night
- Where: `Front-End/src/hooks/usePrediction.js:46`, `Back-End/api/app.py:193`
- What and why: the request body only ever contains `homeTeam`, `awayTeam` and `overrides`.
  The API accepts an optional `gameDate` and the client never sends one, so the game date
  defaults to the snapshot's own as-of timestamp (verified returning 2025-12-07 14:30:00).
  Even after the rest fix above, I would still have no way from the UI to say "this game is
  tomorrow night, on the second night of a back-to-back".
- Fix: add a date control beside the two team pickers, default it to today, include it in
  the request body and in the URL state, and show it in the headline block. It is the input
  that makes both the schedule factor and the slate view meaningful.

## Nice to fix

### Changing either team wipes both teams' out-lists
- Where: `Front-End/src/App.js:41` and `:42`
- What and why: both `pickHome` and `pickAway` reset `forcedOut` to
  `{ home: [], away: [] }`. My weekly pattern is to hold one team fixed and cycle the
  opponent, or to mark two guys out and then try the same roster at a different venue. Each
  change makes me re-tick every box. The comment says changing a team invalidates the other
  team's overrides, which is only true for the side that changed.
- Fix: reset only the side whose team changed, so `pickHome` clears `home` and `pickAway`
  clears `away`.

### No way to flip home and away
- Where: `Front-End/src/App.js:64` through `:66`
- What and why: the two pickers are independent and there is no swap control, so testing the
  same pairing at the other venue means two dropdown operations and losing the out-lists
  (see above). Home court is a big part of the number, and "what if this were at their
  place" is a normal follow-up question in the chat.
- Fix: a small swap button between the pickers that exchanges `homeCode` and `awayCode` and
  the corresponding `forcedOut` lists in one state update.

### The browser tab and installed app are still Create React App defaults
- Where: `Front-End/public/index.html:28` (`<title>React App</title>`),
  `Front-End/public/index.html:9` (description "Web site created using create-react-app"),
  `Front-End/public/manifest.json:2` (`"short_name": "React App"`, `"name": "Create React
  App Sample"`)
- What and why: I keep this pinned during the season. The pinned tab says "React App", and
  if I install it to a phone home screen it is "React App" with the CRA logo. It also means
  a pasted link previews as a generic React page with no title or description, which
  undercuts the one sharing channel that is not a screenshot.
- Fix: set a real title, description, `short_name` and `name`, add Open Graph and Twitter
  card meta tags so a pasted link previews sensibly, and point the manifest icons at the
  existing `Front-End/public/assets` artwork rather than `logo192.png` and `logo512.png`.

### `edge_over_baseline` is computed and never shown
- Where: `Back-End/api/app.py:272`, and no reference to `edge_over_baseline` in
  `Front-End/src`
- What and why: the API computes how far the prediction sits from the always-home baseline,
  which is the clearest "is this pick worth posting" number in the payload, and the UI shows
  only the coarse four-level tier derived from it (`Back-End/api/app.py:71`). For ranking a
  slate by how much the model actually has to say, that number is exactly what I want.
- Fix: show it next to the tier chip in `ProbabilitySplitBar`, and use it as the default
  sort for the slate view once that exists.

## Improvements to existing systems

### Surface the reliability curve that the API already returns
- Where: `Back-End/api/app.py:116` (`"reliability": hold.get("reliability", [])`),
  `Front-End/src/components/ModelHonestyPanel.js:31`
- What and why: `/api/model` returns a ten-bin reliability curve (I probed it: 10 bins) and
  nothing in the front-end calls `/api/model` at all. The honesty panel shows five scalar
  metrics instead. When I tell my friends "it says 65% and it means 65%", the reliability
  curve is the picture that proves it, and it is sitting unused behind a live route.
- Fix: fetch `/api/model` once on app load and render the curve as a small calibration plot
  in the Model tab, with the bin containing the current matchup highlighted so the honesty
  claim attaches to the specific number on screen.

### Move the staleness warning out of the third tab
- Where: `Back-End/api/app.py:296` through `:305`,
  `Front-End/src/components/ModelHonestyPanel.js:49`
- What and why: the `limitations` array is well written and genuinely useful, including "The
  model sees nothing from today" and the explicit as-of line. All four items render only in
  the third tab, which nobody opens twice and which never appears in a screenshot. The
  limitation that matters most to a repeat user (how old the state is) is the one most easily
  missed.
- Fix: promote the as-of limitation to a persistent line in the header or directly under the
  probability split, with the full list staying where it is. Compute the staleness in days
  server-side and include it in `meta` so the UI does not have to guess what "old" means.

### Make a structurally dead factor look dead
- Where: `Back-End/nba/explain/contributions.py:79` through `:85`
- What and why: `grouped()` skips a group only when the group is absent from the spec (the
  comment at line 81 reads "never render an empty bar"). It has no concept of a group whose
  inputs are present but pinned at a default, which is exactly the Rest and schedule case
  above, and exactly what `docs/ARCHITECTURE_PLAN.md:294` was trying to prevent when it said
  not to ship an empty bar. The result is a bar and a confident sentence backed by a
  constant.
- Fix: let a feature declare, per request, that its input was defaulted rather than
  observed, carry that flag up through `grouped()` into the group dict, and have
  `KeyFactorsPanel` render such a group in a visibly inert state with the reason. This also
  future-proofs the explanation UI against the next feature served a placeholder.

### Keep the player list stable enough to compare across opponents
- Where: `Back-End/api/app.py:235` (top twelve by weight, re-sorted per request),
  `Front-End/src/components/PlayerImpactPanel.js:41`
- What and why: when I cycle one team against several opponents, the held team's player
  table is identical every time but gets rebuilt, and the checkbox state is thrown away by
  the reset described above. Nothing is wrong numerically; it just makes the one panel I use
  repeatedly feel like it resets under me.
- Fix: with the per-side reset fix, keep each side's forced-out list keyed by team code in
  state, so returning to a team restores what I had ticked, and persist that map in the URL
  or local storage along with the matchup.

## New things to add

### A tonight view
- Where: new route beside `Back-End/api/app.py:163`, new screen beside
  `Front-End/src/App.js:61`
- What and why: this is the top of my weekly loop and it does not exist. Today the app
  cannot tell me which games are on, and I cannot see more than one at a time. A list of
  tonight's games with each probability, each confidence tier and the single top factor,
  sorted by how much the model disagrees with home court, is one screenshot instead of eight
  and is the thing I would actually post.
- Fix: a schedule source (the delta seam at `Back-End/scripts/refresh_state.py:61` is the
  natural place, since a fetcher would bring scheduled games with it), a batch predict route,
  and a list screen. Interim version with no new data: a saved set of matchups I enter once.

### A track record page, fed by the ledger
- Where: new persistence layer plus a new tab beside `Front-End/src/App.js:92`
- What and why: once predictions are recorded (see Should fix), the payoff is a page that
  answers "is this actually any good" with my own games rather than a 2021-2024 holdout:
  record, log loss and Brier over the last week, month and season, a calibration plot of my
  own predictions, and the biggest hits and misses with a link back to each matchup. That is
  the artefact that makes this a weekly habit, and it is also the regression alarm for every
  future data refresh.
- Fix: build on the history endpoint described above. Gate the display until enough games
  have resolved to be meaningful, and say so rather than showing a 1-0 record as though it
  meant something.

### A share card
- Where: new component beside `Front-End/src/components/ProbabilitySplitBar.js`
- What and why: the only current sharing path is an OS screenshot of a browser window,
  which crops badly, includes browser chrome, and carries no date. A purpose-built card
  means my friends see the matchup, both probabilities, the tier, the top two factors, the
  game date, the as-of date and the build id, in a shape that survives chat compression.
- Fix: a fixed-aspect card component rendered from the existing prediction payload, with a
  copy-as-text button and a download-as-PNG button (canvas render of the same markup). No
  new backend work beyond including the date and as-of fields the API already returns.

### Retrospective mode
- Where: `Back-End/api/app.py:193`, `Back-End/nba/features/state_store.py:50`
- What and why: I want to point the model at last Tuesday's games and see how it would have
  called them, both to build trust and to settle arguments. Right now the API silently
  clamps the date forward (see Urgent) and serving state exists only as "latest per team"
  (the `build_serving_state` docstring at `Back-End/nba/features/state_store.py:50`), so a
  point-in-time answer is not constructible at serve time at all.
- Fix: this is a real feature, not a patch. Either persist periodic snapshots of serving
  state keyed by date, or add a route that rebuilds a team state as of an arbitrary past date
  from the interim tables. Until one exists, the API should refuse past dates rather than
  clamp them.

### Pick-em export
- Where: new client-side utility
- What and why: I retype the model's picks into a league sheet every week, and the app
  already holds everything needed to emit them.
- Fix: once the slate view exists, a "copy picks" button producing one line per game (away
  at home, pick, probability, tier) plus a CSV download. Trivial on top of the batch
  endpoint, and it removes the last manual step in my weekly loop.

## Notes for the next review

- Re-run the two checks I ran; they are cheap and read-only. In `Back-End` with
  `.venv\Scripts\python.exe`, build an `app.test_client()` and post
  `{"homeTeam":"bos","awayTeam":"lal"}` and the same body with `"gameDate":"2026-11-17"`.
  Today both return probability 0.6268, `rest_days` 2.0 on both sides, `is_back_to_back`
  false on both sides, and a Rest and schedule contribution of exactly -0.0361. If those two
  responses are still identical, the Urgent rest finding has not been fixed. Then post
  `"gameDate":"2025-11-01"` and check whether it still returns 200 with a silently clamped
  `game_date` and no warnings key.
- Grep `Front-End/src` for `game_date`, `record`, `state_as_of`, `rest_days`,
  `edge_over_baseline`, `api/teams` and `api/model`. Today only `state_as_of` appears, once,
  at `Front-End/src/components/ModelHonestyPanel.js:64`. Every new hit is a concrete
  improvement in my lens.
- Grep `Front-End/src` for `URLSearchParams`, `localStorage` and `clipboard`, and `Back-End`
  for a history or ledger route. All empty today; any hit means the repeat-use loop has
  started to exist.
- Note the test asymmetry: `Back-End/tests/test_train_serve_parity.py:98` proves the
  opponent changes the answer, and nothing proves the date or the schedule changes the
  answer. If the rest fix lands without such a test it can silently regress to a constant.
- `docs/REBUILD_NOTES.md` claims under "Still open" that "Every panel states its as-of
  date". That was not true of the shipped UI on 2026-11-17. Check whether the UI changed or
  the note did.
- Watch the snapshot date. It was 2025-12-07 at this review, with today at 2026-11-17. If it
  has not moved by the next round, the staleness warning in the Urgent section matters more,
  not less, because the gap keeps growing while the UI keeps not mentioning it on the surface
  people screenshot.

## Independent verification

Verified by an independent skeptic on 2026-11-17 whose brief was to refute these three
urgent claims, not to confirm them. Everything below was read in the files cited or
produced by running the shipped code in-process against the live bundle
(`20260908T202607Z_c08071d`) through Flask's test client. The read-only rules were
observed: nothing was trained, refreshed or written outside this section.

### Claim 1: Rest and schedule factor is a hardcoded constant narrated as a fact

- Verdict: **Confirmed**
- Corrected severity: **urgent**
- Evidence:
  - `Back-End/nba/features/state_store.py:88-91` writes `"rest_c": 2.0, "b2b": 0` for every
    team, under a comment that says "The API overrides this if given one".
  - `Back-End/api/app.py:190-197`: the four `state_from_dict` calls pass only `forced_out=`
    and (on the second pair) `as_of=`. A grep of `api/app.py` for `rest_c` and `b2b` returns
    lines 155, 156, 219, 220, 222, 223, 260 and 264 only, all of which READ
    `home.rest_c` / `home.b2b` for output. The `rest_c=` and `b2b=` keyword arguments that
    `state_from_dict` accepts (`state_store.py:108`, applied at `:133-134`) are never passed
    anywhere in the repo. The comment is wrong about its own caller.
  - Loaded the bundle directly: all 30 team dicts carry the identical pair
    `(rest_c=2.0, b2b=0)`, so `D_rest` and `D_b2b` are exactly 0 on every request.
  - Ran 40 randomly chosen matchups through `POST /api/predict`. The `rest_schedule` group
    returned `logodds = -0.0361` in all 40, `favors: "away"` in all 40, and the sentence lead
    was "Neither team is on a back-to-back" in all 40. The reviewer's figure is exact.
  - The constant is not zero because `contributions()` centres each feature
    (`Back-End/nba/explain/contributions.py:56-58`: `coef * (x - mean) / sd`), so a pinned
    zero differential becomes a fixed nonzero bar rather than an obviously empty one. That
    makes it harder to spot, not easier.
  - It does reach the default UI surface: `Front-End/src/App.js:92,97-103` renders
    `KeyFactorsPanel` on the first tab, and `KeyFactorsPanel.js:46-60` draws every group as a
    bar plus `g.sentence` with no availability gate. So the false sentence is on screen for
    every prediction without the user clicking anything.
  - Attempted refutations that failed. (a) Partial disclosure: `app.py:302-303` says "no
    trades, no rest decisions, no late scratches", but that is about coaches resting players,
    not about schedule rest days, and it sits on the third tab
    (`ModelHonestyPanel.js:49-56`), behind the sentence it would qualify. (b) Already tested:
    `pytest tests/ -q` gives 31 passed across four files (`test_assemble.py`, `test_ids.py`,
    `test_no_leakage.py`, `test_train_serve_parity.py`); there is no HTTP-layer test at all,
    and a grep of `tests/` for `rest_c` finds only synthetic fixtures
    (`test_assemble.py:16,18,48,59,60`), never the serving default. (c) Documented: grep of
    `docs/REBUILD_NOTES.md` for rest finds only the ablation table at lines 115-116 and an
    interaction idea at line 257. The serving constant is nowhere in the notes.
  - One correction to the framing, not to the finding. Calling 2.0 "a default" is right, but
    it is a defensible default, not nonsense: team `last_game_date` values in the bundle span
    2025-12-05 to 2025-12-07, so a next game two days out really would be two days rest for
    most teams. The defect is that a modelling assumption is rendered in English as an
    observation, and that `b2b` can never be 1 for anyone. The probability cost is small
    (0.0361 log-odds, under one percentage point, fifth of six bars), so the "accuracy cost"
    half of the claim is mild; the "states a specific false fact in English" half is what
    makes it urgent.
  - One gap in the proposed fix worth flagging for whoever implements it: computing rest from
    `gameDate - last_game_date` will not help the shipped UI, because
    `Front-End/src/hooks/usePrediction.js:46-50` sends only `homeTeam`, `awayTeam` and
    `overrides`. Without a date input in the UI the fix would land on the
    `available:false` branch for every real user, which is still a large improvement over a
    fabricated sentence but is not the same as "real rest values".

### Claim 2: The screenshot surface carries no date while the data is eleven months stale

- Verdict: **Partly**
- Corrected severity: **should-fix**
- Evidence:
  - The structural part holds. `Front-End/src/components/ProbabilitySplitBar.js:29-73` is the
    whole headline block: two names (`:34,39`), two percentages (`:35,40`), the split bar and
    baseline tick (`:44-59`), a tier chip and the frequency phrase (`:61-67`). No date, no
    records, no build id, no as-of.
  - The staleness holds. `Back-End/artifacts/20260908T202607Z_c08071d/metadata.json` reports
    `state_as_of` `2025-12-07 15:00:00` and `latest_season` 2025, which against 2026-11-17 is
    about eleven months and one offseason.
  - The discarded-fields grep holds exactly. `grep -rn` over `Front-End/src` for `game_date`,
    `record`, `rest_days`, `is_back_to_back`, `last_game_date`, `edge_over_baseline` and
    `state_as_of` returns exactly one hit, `ModelHonestyPanel.js:64`. The API does send all of
    them (`api/app.py:259-266, 272`).
  - The documentation claim holds. `docs/REBUILD_NOTES.md:261` reads "The snapshot ends
    2025-12-07. Every panel states its as-of date." `ProbabilitySplitBar.js`,
    `KeyFactorsPanel.js` and `PlayerImpactPanel.js` contain no date reference at all (grep of
    `PlayerImpactPanel.js` for `as_of` and `date` returns nothing). That sentence is false as
    written.
  - Where the claim is overstated. "The only as-of indicator in the whole UI is one chip on
    the third tab" undercounts by one: the `limitations` array ends with "Team state is as of
    2025-12-07 15:00:00" (`api/app.py:304`), and `ModelHonestyPanel.js:49-56` renders that
    list as prose under "What the model does not know", above the chip at `:64`. So the third
    tab states the as-of date twice, once in plain English. Both are still on the third tab,
    so the screenshot argument survives; the "only one indicator" count does not.
  - Why I lowered this from urgent. No wrong number reaches the user: the model answers
    correctly for the state it has, and the as-of date is present in the response body and
    visible in the UI, just two clicks away from the surface people screenshot. The staleness
    itself is already recorded as a known gap in `docs/REBUILD_NOTES.md`. What is genuinely
    new here is the placement (nothing on the headline block) and the false documentation
    sentence at `REBUILD_NOTES.md:261`. Both are real and worth fixing promptly, but this is a
    disclosure-placement defect, not a correctness or data-loss one.

### Claim 3: A past game date is silently answered as if it were today

- Verdict: **Partly**
- Corrected severity: **should-fix**
- Evidence:
  - The mechanism is exactly as described. `Back-End/api/app.py:192-194` computes
    `as_of = max(h0.as_of, a0.as_of)`, then `gd = pd.Timestamp(data["gameDate"]) ... if
    gd < as_of: gd = as_of`.
  - Reproduced in-process. `POST /api/predict` with `{"homeTeam":"bos","awayTeam":"lal",
    "gameDate":"2025-11-01"}` returns HTTP 200, `matchup.game_date` of
    `2025-12-07 14:30:00`, a full prediction (`probability.home` 0.6268), and top-level keys
    `['explanation','limitations','matchup','meta','players','probability','rotation']`, with
    no `warnings` key. `"2024-03-15"` behaves identically. The reviewer's probe replicates.
  - Why I lowered this from urgent, and it is a reachability point the finding does not
    address. The shipped client cannot reach this path.
    `Front-End/src/hooks/usePrediction.js:46-50` posts only `homeTeam`, `awayTeam` and
    `overrides`, and a grep of `Front-End/src` for `gameDate` or any date picker returns
    nothing: the three hits for "date" are a comment in `App.js:40` and two colour-helper
    lines in `teamColors.js`. There is no date input in the product. The claim's own
    motivation, "the first thing a sceptical weekly user does is test the model on games that
    already happened", is therefore not something a weekly UI user can do at all. The defect
    is real for a direct API consumer (curl, a future date picker, a second client) and is a
    trap laid for whoever adds that date input, which is worth fixing, but it is not currently
    reaching the persona's screen.
  - Also against "silently": the response does report the substituted date at
    `api/app.py:266` and the governing as-of at `:304` and `meta.state_as_of` at `:249`. The
    silence is at the client layer, which never renders any of them (see Claim 2). An API
    consumer who reads `matchup.game_date` can detect the swap; one who does not, cannot.
  - Adjacent defect found while probing line 193, not part of this claim and not counted in
    the verdict: `pd.Timestamp(data["gameDate"])` is outside the `except FeatureUnavailable`
    guard, so `{"gameDate":"not-a-date"}` raises `DateParseError` and returns HTTP 500 rather
    than a 400. Separately, a future date is accepted and echoed unchanged (`"2027-06-01"`
    returns 200 with `game_date` `2027-06-01 00:00:00`) against 2025-12-07 state, with no
    warning, which is the same unsignalled mismatch in the other direction. If the warnings
    array in the proposed fix is built, it should cover both ends.
