# Stress test and playtest, 2026-11-23

**This is not a review panel round.** No reviewer graded anything and `SCORECARD.md` gains no
column. This is one adversarial pass over the running application: the front end driven in a
browser as a first-time visitor, then the API attacked directly, then three presentation
questions answered. The 21 lens roster and the grading scale in [README.md](../README.md) do
not apply here.

| | |
|---|---|
| Commit reviewed | `b500afc`, tree clean at start and at finish |
| Build serving | `20261119T003555Z_specc08071dc` |
| State as of | 2025-12-07, 351 days stale (declared, and out of scope for this pass) |
| Backend suite | 992 passed before, **995** passed after (3 added by the F2 fix) |
| Front-end suite | 334 passed before, 334 passed after |
| API requests fired | 168 adversarial plus 1,429 under load |
| Ledger rows added by this pass | **1,587** (file went from 10 to 1,597 rows) |

## What I changed

Nothing in the model, no retrain, no data refresh, and the holdout was not opened.

The stress test itself edited no source file. **One fix was then made on Luke's instruction,
after the findings were ranked**: [F2](#f2-a-valid-iso-8601-timestamp-with-a-timezone-returns-the-wrong-error-code-and-leaks-an-internal-exception),
the zoned `gameDate`, now refused as `BadRequest` at the parse boundary, with three tests. That
is the only behaviour change in this commit, it is confined to request validation, and no
accepted input changed meaning. Every other finding below is a report, not a fix.

Two environment deviations were needed to run the app at all, and both are recorded here
because one of them is itself a finding:

1. Port 3000 was held by a different project on this laptop, so the front end was started on
   3001 with `PORT=3001`. See [F4](#f4-a-port-3000-clash-breaks-the-app-with-only-a-console-error).
2. Because the CORS allowlist is pinned to port 3000, the backend was restarted for the browser
   phase with `NBA_API_CORS_ORIGINS` extended to include 3001. This is the documented override
   at `Back-End/api/app.py:190`, not a code change. **The backend has since been restarted on
   its default configuration** and verified to refuse origin 3001 again.

The ledger rows are expected and harmless. `Back-End/logs/` is gitignored. To trim them,
truncate or delete `Back-End/logs/predictions-2026-11-23.jsonl`.

---

## The headline

The invariant that matters holds. Across 168 deliberately malformed requests, covering every
route, every method, bad JSON, lying `Content-Length`, chunked bodies, 8 KB of headers, nul
bytes in the path, bodies past the 65,536 byte cap, batches past the 32 item cap, and a team
playing itself, **not one response was Flask's HTML error page, not one was a 5xx, and every
refusal carried a typed code in JSON**. Under 12 concurrent threads the served-prediction
ledger took 336 rows with zero interleaved or truncated lines and `rows_written` agreed with
the file exactly. The override surface rebuilt earlier today behaves precisely as its own
response claims.

The application is not fragile. What holds it back as a portfolio piece is that almost none of
the work that makes it unusual is visible to someone looking at it, and the first thirty
seconds show an empty form rather than a result.

---

# Findings

Three tiers. **Broken** means it produces a wrong or absent answer, or will visibly fail in
front of someone. **Confusing** means it works but misleads. **Polish** means it is correct and
would read better. Ranked within each tier.

## Tier 1: broken

### F1. With the API down, the landing page looks completely normal and the picker is empty

**What.** Open the front end before the backend, which is the exact order a stranger will try,
and the page renders its full header, its disclaimer and both team pickers with no error of any
kind. Clicking the home team picker opens a dropdown with **zero options** and no explanation.

**Evidence.** Measured with the backend stopped: `optionCount: 0`, and a regex for
`could not reach|unavailable|error|offline` over the whole rendered body returned `false`. The
DOM of the landing page is byte-identical to the healthy one.

**Why it matters.** This is the single most likely way the app embarrasses him. The README and
`HANDOFF.md` both say to start the backend first, which is an instruction a visitor will not
read and a demo will forget. The failure is silent, so the visitor concludes the app is broken
rather than that a service is down.

**Note.** Once a prediction is actually attempted the handling is good: a clear red message,
"Could not reach the prediction service at http://localhost:5000. Check that the backend is
running and that it allows requests from this page", with a **Try again** button. The gap is
only the cold landing state, where no prediction is requested and the silent failure is the
`/api/teams` fetch.

**Fix.** Treat a failed `/api/teams` as a first-class error state with the same banner and
**Try again** control the prediction path already has.

### F2. A valid ISO-8601 timestamp with a timezone returns the wrong error code and leaks an internal exception

**What.** `gameDate` values that are valid ISO-8601 with an offset are refused with HTTP 422
`StateUnavailable`, and the message is a raw pandas exception string.

```
POST /api/predict {"homeTeam":"bos","awayTeam":"lal","gameDate":"2026-11-23T12:00:00Z"}
422 {"error":{"code":"StateUnavailable",
     "message":"the team state could not be assembled: Cannot compare tz-naive and tz-aware timestamps"}}
```

Same for `2026-11-23T12:00:00+00:00`. The naive forms `2026-11-23T12:00:00` and
`2026-11-23 12:00:00` both return 200.

**Why it matters.** Three separate problems in one response. `StateUnavailable` is wrong: the
state is fine and the input is the problem, so this should be `BadRequest`. An internal library
message reaches the caller, which is the one place in the whole API surface where that happens.
And `Z` is the single most common way a JavaScript client serialises a date, so any caller doing
`new Date().toISOString()` hits this immediately.

**FIXED**, on Luke's instruction, after this report was first written. The choice between
normalising a zoned tipoff and refusing it was his to make and he chose refusal. `_game_date` in
`Back-End/nba/api/routes/matchup.py` now rejects any tz-aware timestamp at the parse boundary,
before the comparison that used to raise:

```
400 {"error":{"code":"BadRequest",
     "message":"gameDate carries a time zone ('2026-11-23T12:00:00Z'), and this build's team
      state is recorded without one, so a zoned tipoff cannot be placed against it. Send the
      date with no zone and no trailing Z, for example '2026-11-23' or '2026-11-23T19:30:00'."}}
```

Three tests pin it in `tests/test_api_contract.py`: the three zoned spellings return 400
`BadRequest` and the message carries neither `tz-naive` nor `tz-aware`; the three naive
spellings of the same tipoff still return 200 with the right `matchup.game_date`; and the batch
route refuses the item rather than the request, with the same code and status. Verified live
over HTTP against a restarted process.

### F3. The shareable link points at a machine nobody else can reach

**What.** **Copy summary as text** produces a well-written 1,396 character summary that ends
with the deep link. Today that link reads `http://localhost:3001/?home=bos&away=lal`.

**Why it matters.** The deep links, the share text and the copy button all work correctly and
all point somewhere unreachable. This is section 9 item 5 of the round 2 review, confirmed live.
Covered in full in [Phase 3](#q3-what-would-it-take-to-make-this-reachable).

### F4. A port 3000 clash breaks the app with only a console error

**What.** `scripts/start_frontend.bat` assumes port 3000, and `DEFAULT_CORS_ORIGINS` at
`Back-End/api/app.py:193` hardcodes 3000 and 5000 only. When another process holds 3000,
react-scripts moves to the next free port and the app then fails every API call on CORS, showing
nothing in the interface except the empty landing state from [F1](#f1-with-the-api-down-the-landing-page-looks-completely-normal-and-the-picker-is-empty).

**Evidence.** Hit for real on this laptop today. Console showed five blocked fetches
(`/api/model`, `/api/coverage`, `/`, `/api/backtest`, `/api/track_record`) and the page looked
normal.

**Why it matters.** It makes the demo depend on a port being free on whatever machine it runs
on, and the failure is indistinguishable from F1.

**Fix.** Two options, both small: serve the built front end from Flask so there is one origin
and no CORS at all (see [Q3](#q3-what-would-it-take-to-make-this-reachable)), or have the dev
server fail loudly when it cannot get 3000.

## Tier 2: confusing

### F5. Ambiguous date formats are accepted silently, resolved month-first

The API accepts far more formats than it documents, and reads ambiguous ones with a US
convention, with no warning that it guessed:

| Sent | Resolved to | Gap from last played game |
|---|---|---|
| `2026-03-04` | 4 March 2026 | 87 days |
| `03-04-2026` | 4 March 2026 | 87 days |
| `04-03-2026` | 3 April 2026 | 117 days |
| `03/04/2026` | 4 March 2026 | 87 days |

A reader outside the United States who types `03-04-2026` meaning 3 April gets 4 March and is
told nothing. The resolved value **is** echoed at `matchup.game_date` and
`matchup.game_date_requested`, so it is discoverable, and the front end always sends ISO, so the
UI is unaffected. Also accepted without complaint: `20261123`, `2026-1-5`, `23-11-2026`,
`-001-01-01`.

**Fix.** Accept ISO-8601 dates only and refuse the rest as `BadRequest`, or keep the leniency
and add a warning naming the resolved date whenever the input was not unambiguous ISO.

### F6. The same date as an integer and as a string mean different things

`"20261123"` parses as 23 November 2026. `20261123` as a JSON number is read as an epoch value,
lands before the servable state, and comes back clamped with a `game_date_clamped` warning. So
does `2026.11`. The clamp is disclosed, which keeps this out of tier 1, but a caller who sends
an unquoted number gets a quietly different answer from one who quotes it.

### F7. Marking out a whole rotation refuses for 6 teams and serves for 24

Marking out every player the payload marks `markable` gives a typed 422 `RosterUnavailable` for
**den, hou, min, mem, atl, sac** and a served 200 for the other 24.

This is not a wrong answer: the 24 that serve return `probability.calibrated: false` with a
populated `extrapolation` block, for Boston reporting availability sitting 15.39 training
standard deviations below the mean. The machinery is working and it is not serving a confident
number. But a caller cannot predict which of the two it gets, the split is undocumented, and the
`warnings` array is empty in the served case even though `extrapolation` is heavily populated.
The UI caps mark-outs at 4 per side, so only an API caller reaches this.

**Fix.** Document the rule, and emit a warning code in the served case so `warnings` and
`extrapolation` do not disagree about whether anything is unusual.

### F8. `rows_written` on `/api/health` is a per-process counter and does not say so

After a restart `/api/health` reported `request_ledger.rows_written: 0` while
`predictions-2026-11-23.jsonl` held 10 rows. The counter is per-process and the file is per UTC
day, so the two agree only until the first restart. The `policy` string beside it explains the
append-only file and the write-failure count but never says the counter resets.

The counter itself is accurate: under concurrent load it moved by exactly 336 while the file
grew by exactly 336. The problem is only the label.

**Fix.** Rename to `rows_written_this_process`, or add the file's own line count beside it.

### F9. API field names leak into user-facing copy

A URL carrying an unmatched player id renders this in the interface, verbatim from the API:

> homeUnavailable asked to sit 999999999, which no player on the Boston Celtics roster in this
> snapshot matches, so nobody was sat for it and the probability shown is the one without that
> change.

The behaviour is right and the honesty is right. But `homeUnavailable` and a bare numeric id are
wire vocabulary, and this is the one place in the app where a stranger meets it.

### F10. A shared link with a bad team code is silently repaired

`?home=zzz&away=lal` rewrites to `?away=lal` and leaves the home picker empty with no note.
`?home=bos&away=bos` rewrites to `?home=bos`. Robust, and correct not to crash, but someone
who was sent a link now sees half a matchup and does not know why.

### F11. The records shown beside the probabilities invite "this is broken"

The headline shows Boston at 59 percent with "15-9 this season" directly beside the Lakers at 41
percent with "17-6 this season". The better record is given the lower probability. The reason is
sound and the Why tab explains it, but the two numbers sit side by side above the fold and the
explanation is a tab away. A casual visitor reads a contradiction before reading a reason.

### F12. An unparseable content type is reported as missing fields

`Content-Type: application/json; charset=utf-7` with a complete body returns
`400 BadRequest, "homeTeam and awayTeam are required"`. Both fields were present. The real cause
was that the body was never parsed.

### F13. The disabled "Clear date" control reads as a caption

At 2.71:1 against its surface, in small caps, with no border, it looks like a label rather than
a button until a date is set. Disabled controls are exempt from WCAG 1.4.3 so this is not an
accessibility failure, but it was genuinely unreadable as a control on first look.

## Tier 3: would polish well

### F14. On a phone the answer is below the fold even when the link pre-selects both teams

At 375x812 with `?home=bos&away=lal`, the first control sits at y=565 and the probability at
**y=1135**. The disclaimer block occupies roughly 230px to 790px, so the entire first screen is
caution text. A visitor who was sent a link still has to scroll past a screen and a half to see
the number they were sent. No horizontal overflow at any width, and tablet at 768x1024 is fine
with the probability at y=862.

### F15. The best thing in the app is three clicks deep

**How reliable?** carries the calibration plot with per-bucket counts and confidence bars, the
strength-label table (`Toss-up` 935 games 51.8 percent, `Strong` 1,813 games 76.7 percent), the
"games it got most wrong" table, and the paragraph refusing to claim an edge over a market. It
is the most convincing material in the project and it cannot be reached without first choosing
two teams and then opening a third tab.

### F16. Focus is lost to `<body>` after Reset availability

**Reset Boston Celtics availability** removes itself from the DOM when it succeeds, so keyboard
focus falls to the document body and a keyboard user is returned to the top. The rest of the
keyboard story is strong: see [what is already right](#what-is-already-right).

### F17. The team picker is 30 names in alphabetical order

No record, no Elo, no rank, so a visitor who does not follow the NBA has no basis for a first
pick and no way to answer "is Denver better than Boston" without inventing a matchup. `/api/teams`
already serves `elo`, `elo_rank`, `record` and `talent` for all 30 and nothing reads them. This
is item 7 of the round 2 review, still open.

### F18. Response sizes are large for anything that is not loopback

| Route | p50 | Payload |
|---|---|---|
| `POST /api/predict` | 15.4 ms | 19.8 KB |
| `POST /api/predict/batch` (32) | 115.9 ms | **625 KB** |
| `GET /api/track-record` | 30.8 ms | **295 KB** |
| `GET /api/coverage` | 12.0 ms | 34 KB |
| `GET /api/teams` | 1.8 ms | 4 KB |

A first prediction pulls roughly 360 KB of JSON across four requests. Instant on loopback.
Noticeable on a phone on mobile data, which is what [Q3](#q3-what-would-it-take-to-make-this-reachable)
turns into a real question.

### F19. The published latency figure measures a different thing from what a client sees

`docs/REBUILD_NOTES.md` publishes p50 0.9 ms and `/api/health` reports `probe.latency_ms` of
0.975. Measured at the socket over a keep-alive connection, 200 sequential predictions gave
**p50 15.36 ms, p90 25.90 ms, p99 31.62 ms**. The published number is the in-process model call
and the measured one is the route as served. The transport floor on this client is about 1.8 ms,
measured on `GET /api/teams` through the same code, so the difference is server side and real.

Both numbers are honest about different things, and the document does not say which it is. This
project holds itself to "say what was measured", and round 2 already docked a grade over this
exact figure. Item 10 of the round 2 review asked for a latency assertion and it still does not
exist.

### F20. Smaller things

- `OPTIONS /api/predict` answers with `Content-Type: text/html` and a zero byte body. Nothing
  HTML is served and no caller is harmed, but it is the one response in the API that is not
  typed as JSON.
- `og:image` and `og:url` are absent. `og:title`, `og:description` and `twitter:card` are present
  and well written, so a shared link gets a text card with no image.
- The `<h1>` reads "Game Predictor" while `<title>` and every meta tag read "NBA Game Predictor".
  A screenshot of the app does not say which sport it is.
- The Players tab opens with a nine-line paragraph before the first row.
- `padded codes` (`" bos "`) returns 404 `UnknownTeam` while `BOS` works, so the normaliser
  upper-cases but does not trim.
- The front-end suite emits React `act()` warnings from `useModelInfo.js:84`. All 334 tests
  pass, but the output is noisy.

---

# What is already right

Recorded because several of these were things I set out to find defects in and could not, and
because two of them are false alarms I nearly filed.

- **No HTML error page exists anywhere.** 168 malformed requests, every one typed JSON. 405 with
  an `Allowed:` list, 404 pointing at `/` for the route list, 413 `PayloadTooLarge` at exactly
  the documented cap, 400 `BatchTooLarge` at 33 items and 200 with per-item errors at 32.
- **Concurrency is clean.** 12 threads, 80 singles and 8 batches of 32, finished in 0.81 s with
  zero errors. The ledger took exactly 336 rows, every one parseable, none interleaved or
  truncated, `write_failures: 0`.
- **The override surface does exactly what it claims.** Unknown keys land in
  `ignored.unknown_keys` with `fully_applied: false` and a typed warning naming the known keys.
  Ids on no roster, ids for the wrong side, negative ids and a 10^60 id all land in
  `unmatched_player_ids` with `fully_applied: false` and the response states that the probability
  shown is the one without the change. The per-side cap refuses at 41 and serves at 40.
  Non-integer ids are a typed 400.
- **Request coalescing is correct.** Twenty-five swap clicks dispatched in a tight loop produced
  **one** network request, and the final URL, both pickers, the headline and the live region all
  agreed. No stale response overwrote a newer one.
- **Query strings cannot be weaponised.** `<script>`, `<img onerror>` and `<svg onload>` in
  `home`, `away` and `out_home` were stripped, the URL was rewritten to bare `/`, and nothing
  fired. Nonsense ids are dropped, over-cap lists are truncated to 4, and bad dates removed.
- **Keyboard and screen reader support is better than most shipped products.** Tab order is
  sensible, `Swap sides` and `Clear date` correctly leave the tab order while disabled, the
  pickers are labelled through `aria-labelledby` ("Home team", "Away team"), tabs use `role="tab"`
  with roving tabindex, checkboxes read "mark Payton Pritchard, Boston Celtics, out", and
  `role="status"` live regions announce both the new probability and the reason, including
  "Home and away swapped. The players you marked out moved with their teams."
- **Contrast passes.** With alpha properly composited against the real surface, zero failures in
  light mode and zero in dark across all three tabs, the Players table and the marked-out rows.
  The only item under 4.5:1 is the disabled control in [F13](#f13-the-disabled-clear-date-control-reads-as-a-caption).
- **Changing a team while overrides are active is handled explicitly**, clearing the stale ids
  from the URL and saying "Team changed, so the players you had marked out for that side are back
  in the rotation."
- **History round-trips.** Back restored `?home=bos&away=lal&out_home=...` with the correct
  probability. In-app changes replace rather than push, so 25 swaps do not cost 25 back presses.
- **The extrapolation honesty is the best feature in the app.** Four mark-outs flips the headline
  to "estimate, not calibrated", removes the calibration bucket sentence, adds an amber panel
  naming the standard deviations, and the live region announces "This figure is an extrapolation,
  not a calibrated probability."
- **The serving path needs no scikit-learn.** Verified here by blocking every `sklearn` import
  through `sys.meta_path` and serving a prediction anyway: `200`, `0.589`, `sklearn in
  sys.modules: False`. This matters for [Q3](#q3-what-would-it-take-to-make-this-reachable).

**Two false alarms, recorded so the next pass does not refile them.** The team pickers appeared
to have no accessible name in an accessibility tree dump; they are correctly labelled through
`aria-labelledby` and the dump was incomplete. The pickers appeared to have no focus indicator
under a programmatic `.focus()`; under real keyboard focus the fieldset border goes to
`rgb(144, 202, 249)` at 1.6px and `:focus-visible` matches.

---

# Phase 3: the presentation questions

## Q1. What a hiring manager thinks in the first thirty seconds

They see a dark, competent-looking page whose first screen is a heading, a subheading and a
block of caution text, then two empty dropdowns and two empty grey circles, then the sentence
"Pick a home and an away team to see a prediction and the reasoning behind it."

Nothing has happened yet, and nothing will until they make two choices. The reflex read is
**"this is a form"**, and a form is a weekend project. Everything that would change that read,
the calibration plot, the biggest misses, the extrapolation machinery, the refusal to claim an
edge, sits behind two dropdowns and a tab. On a phone they do not even reach the dropdowns
without scrolling past a full screen of disclaimer.

The five changes that would most improve it, in order:

1. **Land on a worked example.** Pre-select a real matchup so the first paint shows a
   probability, the factor bars, the staleness note and the calibration sentence. Keep the
   pickers exactly where they are. This single change converts "a form" into "a result, which I
   can also drive". It is the highest ratio of impression gained to work done in this list.
2. **Promote the evidence.** Move the calibration plot and the "games it got most wrong" table
   out of the third tab, or put a one-line summary of them on the result card linking down. The
   claim "when it said 60 percent it happened 60 percent of the time, here is the plot" is the
   difference between a model and a number generator, and right now a visitor has to go looking.
3. **Collapse the disclaimer on first paint.** Keep every word, because it is genuinely good and
   two persona lenses asked for it, but let it open from one line. On mobile it currently costs
   the entire first screen (see [F14](#f14-on-a-phone-the-answer-is-below-the-fold-even-when-the-link-pre-selects-both-teams)).
4. **Make it reachable, and fix the share link.** See [Q3](#q3-what-would-it-take-to-make-this-reachable).
   A portfolio piece a hiring manager cannot open is a repository, and they will read the README
   instead of the work.
5. **Say what is unusual, at the top, in one line, with a link.** Something close to "this model
   measured a probability interval and then refused to ship it; here is the record of what it
   refused". That sentence is true, is provable from the repository, and is the thing no other
   candidate project says. See [Q2](#q2-what-is-impressive-and-invisible).

Two cheaper fixes that also pay: put the sport in the `<h1>` ([F20](#f20-smaller-things)), and
put record and rank in the picker ([F17](#f17-the-team-picker-is-30-names-in-alphabetical-order)) so the first choice is informed.

## Q2. What is impressive and invisible

This is the real finding of the exercise. The project's distinguishing quality is that it
repeatedly measured something, found the honest answer was "less than I hoped", and shipped the
smaller claim. **None of that reaches a visitor.** In rough order of how much credit is being
left on the table:

1. **The refused probability interval.** `intervals.py` built three constructions, measured
   leave-one-season-out coverage at 0.8571 against a pre-set floor, recorded
   `decision: "neither"` and `render_interval_in_ui: false`, and marked its own in-sample
   multiplier `shippable: false`. A reviewer called it the best single piece of statistical work
   in the project. A visitor cannot tell it ever happened, because the evidence of it is the
   absence of a feature.
2. **The holdout ledger and pre-registration discipline.** `docs/HOLDOUT-LEDGER.md` requires the
   hypotheses and the decision rule to be written before the code exists, and it has already
   vetoed a change. This is the practice that separates someone who has read about leakage from
   someone who has defended against it.
3. **Documentation that fails the build.** `test_docs_truth.py` parses the README table and
   asserts the build id, the as-of date and every holdout figure against the shipped bundle. A
   stale number breaks CI. Almost nobody does this.
4. **The train/serve parity sweep and the leak guard.** 8,494 comparisons with a
   planted-divergence companion that proves the sweep can fail, plus a guard that scrambled and
   separately deleted 10,878 spine rows and 141,950 player rows and demanded byte-identical
   output. Four mechanisms in this project are validated against known-bad inputs before being
   trusted, which is a higher bar than most production systems clear.
5. **The checksummed, pickle-free bundle.** A repaired checksum on a tampered coefficient still
   gives a typed 503, because the probability and the contributions come from two independent
   copies of the model. That is defence in depth that actually works, and it is why the serving
   path needs no scikit-learn at all.
6. **The 45-configuration sweep that recommended changing nothing,** with a selection discount
   and Bonferroni, including the refutation of a reviewer's own proposal written into the
   constant it judged.
7. **The extrapolation machinery.** It is in the app, and it is excellent, but it only appears if
   you mark players out, which most visitors will never do.
8. **992 backend and 334 front-end tests,** 967 of them CI-shaped, with a self-raising ratchet
   and a report that names what was skipped.

The remedy is the page item 12 of the round 2 review already asked for: **a page recording what
the project refused to ship**. The interval, the sweep that changed nothing, the dropped
continuity feature, the four rejected signals, the schedule source deliberately not called
`measured_from_schedule`. Five measured decisions to be less impressive on purpose, each
currently filed as maintenance. Linked from one line on the landing screen, that page is the
strongest argument in the repository, and it is the only one of these eight items that needs
writing rather than merely surfacing.

## Q3. What would it take to make this reachable

The smallest honest path is **one process, one origin, one URL**, and the code is closer to it
than it looks.

### The shape

Serve the built front end from Flask itself. `Back-End/api/app.py:189` already anticipates this:
the CORS allowlist includes port 5000 because that "is where a built static bundle would be
served from". Deep links use query strings rather than paths, so no SPA path-rewriting is needed
and `index.html` at `/` is enough.

### What has to change

1. **The API base URL must become relative.** `Front-End/src/hooks/usePrediction.js:3` and
   `useModelInfo.js:5` both read `process.env.REACT_APP_API_URL || 'http://localhost:5000'`.
   The fallback has to become `''` so a built bundle calls `/api/predict` on its own origin.
   Keep `REACT_APP_API_URL` as the override for a split deployment. This is the one change that
   also fixes the share link in [F3](#f3-the-shareable-link-points-at-a-machine-nobody-else-can-reach), because the summary builds its URL from
   `window.location`.
2. **A static route in Flask** serving `Front-End/build` at `/`, with the existing route list
   moved or kept under `/api`. Note that `/` currently serves the JSON route list and the front
   end reads it for endpoint discovery, so that discovery path needs a new home.
3. **CORS becomes unnecessary** for the single-origin case. Leave the allowlist in place for
   local development and set `NBA_API_CORS_ORIGINS` only if the front end is ever split off.
   This also removes [F4](#f4-a-port-3000-clash-breaks-the-app-with-only-a-console-error) entirely.
4. **`og:url` and `og:image`** need a real origin before a shared link previews well.
5. **A build step that runs `npm run build` and copies it in.** The current build is 551 KB of
   JavaScript before compression, which is fine over a network with gzip but worth checking.

### What does not have to change

The 366 MB of `data/raw` and `data/processed` **is not needed to serve**. The tracked bundle in
`Back-End/artifacts/` is checksummed JSON and the serving path does not import scikit-learn at
all, which I verified here by blocking every `sklearn` import and still getting a 200 with
`0.589`. So the deployable image is a slim Python base, `flask`, `flask-cors`, `waitress`,
`numpy`, `pandas`, the artifacts directory and the static build. That is a small container and a
cheap host, and it is a genuinely good story to be able to tell.

### The risks, named honestly

1. **Data licensing is the real blocker, and it is not a technical one.**
   `docs/DATA-PROVENANCE.md` already records that NBA.com's Section 9(vii) prohibits a database
   of comprehensive, regularly updated statistics without consent, which is why NBA.com was ruled
   out as a feed. A public deployment serves derived team state, per-player career Game Score per
   36 and player names through `/api/teams`, `/api/model` and every prediction. **Whether the
   upstream licence permits publishing those derivations is an open question and it should be
   answered before the URL exists, not after.** A private link or a password is a legitimate
   middle path for a portfolio: a hiring manager can be given a URL and credentials without the
   content being published to the world.
2. **No rate limit and no authentication.** `/api/predict/batch` returns 625 KB for 32 matchups
   in 116 ms. Public and unthrottled, that is a cheap amplification target and an easy way to
   make the host bill interesting. A rate limit is a prerequisite, not a nicety.
3. **The 351 day stale snapshot reads differently in public.** Locally it is a declared
   limitation and the disclosure is excellent. On a public URL a visitor who does not read
   carefully sees an NBA site showing last season, and judges harder. This argues for making the
   staleness disclosure part of the landing state rather than only the result, since a visitor
   who never picks a team never sees it today.
4. **Gambling-adjacent exposure increases with reach.** The disclaimers and the helpline are
   already strong and placed above the fold unconditionally, which is most of the mitigation.
   But a publicly reachable win-probability service invites scrutiny that a laptop does not.
5. **The payload sizes in [F18](#f18-response-sizes-are-large-for-anything-that-is-not-loopback)** stop being free the moment the transport is not loopback.

### The recommendation

Do [F3](#f3-the-shareable-link-points-at-a-machine-nobody-else-can-reach) and item 1 above together, because they are the same change, then serve the static
build from Flask behind a password on any small host. That is a half day of work, it produces a
real URL, and it does not require answering the licensing question in public. Answer the
licensing question before removing the password.

---

# Verification

```
Back-End   .venv\Scripts\python.exe -m pytest -q
           992 passed before, 995 passed after
Front-End  npx react-scripts test --watchAll=false
           334 passed before and after   (21 suites)
```

The three added tests are the ones pinning [F2](#f2-a-valid-iso-8601-timestamp-with-a-timezone-returns-the-wrong-error-code-and-leaks-an-internal-exception).
Two documents moved with them and both were corrected rather than silenced:
`Back-End/tests/suite_ratchet.json` went from 992 to 995 collected, which moved the executed
floor it implies, so `NBA_MIN_EXECUTED` in `.github/workflows/ci.yml` went from 967 to 970 and
the "Start here" counts in `HANDOFF.md` with it; and `docs/PROJECT_STRUCTURE.md:29` went from
18,196 to 18,215 declared lines of Python under `Back-End/nba`, because the guard and its
comment are 19 lines.

Neither number was found by hand. `test_docs_truth.py` failed the run over the line count and
`test_suite_ratchet.py` failed it over the CI floor, each naming the right value, and the run
only went green once both documents were corrected. Three tests were added and four declared
numbers had to move with them, which is the honesty machinery in this repository doing exactly
what it was built to do.

The tree was clean at `b500afc` at the start of this pass. The stress test itself edited no
source file; the one behaviour change in this commit is the [F2](#f2-a-valid-iso-8601-timestamp-with-a-timezone-returns-the-wrong-error-code-and-leaks-an-internal-exception)
refusal, made afterwards on instruction and confined to request validation.
`Back-End/logs/` is gitignored and its 1,587 new rows are not part of the commit.
