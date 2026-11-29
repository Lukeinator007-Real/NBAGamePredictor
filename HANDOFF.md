# HANDOFF

## Start here

NBA game-outcome predictor: a calibrated win probability with the reasoning shown. Python
pipeline plus Flask API in `Back-End/`, React 19 and MUI front end in `Front-End/`.

**Run it.** Two terminals, backend first: `scripts\start_backend.bat` binds 127.0.0.1:5000,
`scripts\start_frontend.bat` opens localhost:3000. Or ONE terminal: `npm run build` in
`Front-End`, then the backend alone, and the whole app is at 127.0.0.1:5000. The dev server
proxies `/api` to 5000, so the front end works on any port and there is no CORS to configure
either way. Tests: `.venv\Scripts\python.exe -m pytest -q` from `Back-End`,
`npx react-scripts test --watchAll=false` from `Front-End`.

**Where things live.** `Back-End/nba/` is the package (features, train, evaluate, replay,
experiments, api); `api/app.py` and `nba/api/routes/` are the API; `Back-End/artifacts/<build>/`
are trained bundles as tracked JSON with `CURRENT` naming the live one; `Back-End/data/raw`
and `data/processed` are the owner's input data, 366 MB, gitignored, NOT reproducible from
this repo. `Back-End/logs/` is the one place the running API writes: the served-prediction
ledger, one JSON row per answer, gitignored. `Back-End/data/schedule/` is where the
league schedule CSV is placed BY HAND, read only, gitignored, and empty today. Detail is in `docs/`, above all
`HOLDOUT-LEDGER.md` and `DATA-PROVENANCE.md`.

**Current state.** The GitHub repository is PUBLIC as of 2026-11-28, with the decision and its
reasoning in section 6 of `docs/DATA-PROVENANCE.md`. Nothing is deployed and there is no URL:
the application still runs on this laptop only. It is now DEPLOYABLE, which is a different claim
and the one `docs/DEPLOYMENT.md` makes: Flask serves `Front-End/build` at `/` when a build
exists, so one process on one origin is the shape, and an optional password and rate limit
(`NBA_API_PASSWORD`, `NBA_API_RATE_LIMIT`, both OFF unless set) are there for when it is.
The page opens on a worked example, Boston at home to Denver, fetched live rather than
canned. Build `20261119T003555Z_specc08071dc`, holdout accuracy 0.6574 over 4,913
games, log loss 0.6176, AUC 0.7082, pooled ECE 0.0129 (0.0159 to 0.0474 per season). The data
snapshot ends 2025-12-07, about a year stale, and the app says so on the first screen now
rather than only after two choices. 1,035 backend and 371 front-end tests pass; 1,010 execute
CI-shaped. Every prediction served is recorded. A league schedule can be read and joined, but
the serving path does not consult it: `NBA_SCHEDULE_SERVING` is off, so no answer has
changed.

**Standing rules.** No em dashes or double hyphens as punctuation. Never write to `data/raw`
or `data/processed` (`nba/paths.py` enforces it); read freely. Never move, rename or delete
files without Luke's sign-off; deletes go to the Recycle Bin. Opening the holdout requires a
pre-registered entry in `docs/HOLDOUT-LEDGER.md` written before the code: change, hypotheses,
decision rule. It has already vetoed one change, and targets are never widened to fit a
result. Git history is deliberately not rewritten. Credits: save by default, one topic per
chat, route multi-file reading to one read-only Sonnet subagent, spend properly on live bugs,
real data, launches and security, naming the rough cost first if it is over a couple of
dollars, and no review panels unless asked.

**Traps.** PowerShell 5.1 has no `&&`, use `;`. Use `Back-End\.venv\Scripts\python.exe` by
absolute path; the global interpreter has no pytest. A stale API process keeps port 5000 and
silently serves the OLD build, so check `/api/health` `build_id` first. Flask is built with
`static_folder=None`: its default `/static` rule serves `api/static`, which does not exist,
and it beats the blueprint, so putting it back 404s every file in the built bundle while the
page still loads. `Front-End/build` is gitignored, so the suite pins `NBA_STATIC_DIR` at an
empty directory in `conftest.py` and the same assertions hold with or without a local build. After any retrain run
`Back-End/scripts/gen_sample_prediction.py`. Test counts differ local vs CI; measure with
`git archive HEAD` into a clean dir. `paired.py` needs `lower_is_better=False` for accuracy
and AUC.

**Next steps.** Groups A, B and C of `docs/reviews/2026-11-23/STRESS-TEST.md` are done, so
what is left of that report is group D, the page recording what the project refused to ship
(its Q2, and item 12 of the round 2 review), which is a piece of writing rather than code and
is the strongest argument in the repository. Before any public URL, answer the licensing
question in `docs/DEPLOYMENT.md`. Section 9 of `docs/reviews/2026-11-19/SUMMARY.md`,
items 1, 2, 4, 5 and 7 now closed. Item 3 is half done: the schedule store, its join keys and the honest rest taxonomy
landed, gated off. What is left, in order: a reader for a fetched source; then the data
refresh, which is its OWN chunk and needs a pre-registered `docs/HOLDOUT-LEDGER.md` entry
written before the code, because it changes a training input and a retrain moves figures
published outside this repo; then the slate screen over the finished batch route. The refresh
now costs more than it did: section 6.2 of `docs/DATA-PROVENANCE.md` rests the publication
argument partly on this being a frozen snapshot that nothing updates, and 6.4 names a refresh
as a change that makes that argument no longer the argument that was made. Refreshing is
therefore a publication decision as well as a modelling one, and 6.4 asks for it to be settled
before the code rather than after. Q6 of the review, whether the player layer carries forward
in training as well as in serving, is still latent and the refresh is what wakes it. Read it
before starting that chunk.

---

## Log

### 2026-11-28 (the repository is public, after a verification pass that trusted no document)
Verified rather than assumed: clean at `7c3b0ae` with `origin/main` identical after a fetch,
1,035 backend and 371 front-end tests green with NOTHING skipped, `/api/health` serving the
expected `20261119T003555Z_specc08071dc` from a freshly started process, and the landing page
opening on a live Boston against Denver prediction. Then the visibility flip, after a
pre-flight found no tracked secrets, no workflow secrets, and no raw, processed or ledger data
among the 360 tracked files. An anonymous `ls-remote` with the credential helper disabled now
resolves HEAD, so the repository is genuinely reachable without credentials. Two corrections
to what the documents claimed: `waitress` 3.0.2 IS installed and pinned at line 20 of
`Back-End/config/requirements.txt`, so the stated blocker on deploying behind a password is
gone and only a host and the licensing question remain; and
`Back-End/data/interim/elo_state.json` IS tracked, 2 KB of 30 derived Elo ratings, which 6.1
of `docs/DATA-PROVENANCE.md` does not mention when it calls `data/interim` gitignored. Four
commits had also reached `main` with no entry here, now covered by this one: the Create React
App cleanup, the favicon, the README screenshot with its "what is unusual" section, and
`7c3b0ae` recording the publication decision. Nothing was deployed and no model changed.

### 2026-11-24 (groups A, B and C of the stress test: it opens on a result, at one origin)
Three commits. A: the landing page could not notice the API was down, because the pickers
fill themselves from a static import, so it now asks `/api/teams` for the same 30 teams,
shows the prediction path's own banner and Try again when that fails, and puts the record and
the rating rank in the picker. The report's F1 says the dropdown opens empty; it does not,
and a test now pins 30 options with the service down, so the measurement was taken before the
menu opened and the real fault is worse: a page that looks healthy. B: the page opens on
Boston at home to Denver, fetched live down the ordinary serving path with no canned number
anywhere, so the first paint is a probability, the factor bars, the staleness note and the
calibration sentence; the disclaimer collapses with every word kept while "nothing here is
betting advice" and the whole NCPG helpline stay unconditional and are now asserted VISIBLE
rather than merely present; the calibration result and the worst misses are summarised on the
result card, every figure read from the payload. C: the API base is relative, the dev server
proxies `/api`, Flask serves the build at `/` with the route list moved to `/api/routes`, and
an optional password and rate limit exist and are off. Verified in a browser at 5000 and at
3001: F4's exact broken setup now works with no CORS at all. Backend 995 to 1,035, front end
334 to 371. Nothing deployed, nothing pushed.

### 2026-11-23 (stress test and playtest: the app does not break, and does not show its work)
One adversarial pass over the running app, reporting rather than fixing. 168 malformed API requests
produced NO HTML error page, no 5xx and no untyped refusal; 12 concurrent threads wrote 336
ledger rows with none interleaved or truncated; the rebuilt override surface does exactly what
its response claims. Four findings ranked broken: with the backend down the landing page looks
normal and the team picker opens EMPTY; a tz-aware ISO date returned 422 `StateUnavailable`
leaking a raw pandas message; the share link says `localhost`; a port 3000 clash breaks the app
with only a console error. The real finding is Q2: the interval this project refused to ship,
the holdout ledger, the parity sweep and `test_docs_truth.py` reach a visitor nowhere at all.
Then ONE fix on instruction: a zoned `gameDate` is now refused as `BadRequest` at the parse
boundary in `_game_date`, with three tests, instead of raising past the parse guard and being
served as that 422. Request validation only; no accepted input changed meaning. Full report:
`docs/reviews/2026-11-23/STRESS-TEST.md`. 995 backend and 334 front-end, 970 CI-shaped;
the ratchet, `NBA_MIN_EXECUTED` in ci.yml and the declared line count in
`docs/PROJECT_STRUCTURE.md` all moved with the three new tests, and `test_docs_truth.py` is
what caught the last of them. That pass added 1,587 rows to
`Back-End/logs/predictions-2026-11-23.jsonl`, which is gitignored and safe to truncate.

### 2026-11-23 (a schedule source: the licence gate, the store, the honest taxonomy)
Read the terms before writing any ingest. NBA.com's Section 9(vii) prohibits a database of
comprehensive, regularly updated statistics without consent, so NBA.com is out as a feed; that
reading is in `docs/DATA-PROVENANCE.md` and closes the hope behind Q8 option 1. The source is
the Kaggle dataset the repo already identified, whose `LeagueSchedule26_27.csv` carries real
gameIds and NBA 1610612xxx team ids, so the ledger join gains an id and needs no mapping table.
`schedule.source` now has four values: `derived_from_scheduled_game` is NEW and deliberately
NOT `measured_from_schedule`, because a scheduled game is not a played one. Measured is
unreachable until a refresh lands and a test says so. Serving is GATED OFF
(`NBA_SCHEDULE_SERVING`), so no answer moved. 992 backend and 334 front-end, 967 CI-shaped. The front-end fixture carries the new
field, and an added-key guard in `test_frontend_contract.py` now fails a build when the wire
gains a field the fixture lacks, which is drift that passed twice in one day by construction.

### 2026-11-23 (request logging, the served-prediction ledger)
Every prediction that leaves `/api/predict` or `/api/predict/batch` now appends one JSON row
to `Back-End/logs/predictions-<UTC date>.jsonl`: build id, both teams, the date asked for and
the date used, the overrides AS APPLIED, `state_as_of`, the raw and the served probability,
and join keys. NDJSON so a crash costs at most the last line; the batch route logs per item,
not per request; a failed write is counted on `/api/health` under `request_ledger` and never
fails a prediction. No reader and no outcome join, which needs a data refresh. Verified on
the restarted server over HTTP: 5 rows for 5 served predictions, none for the refused batch
item, a marked-out Wiggins recorded as `what_if` at 0.4412 to 0.36. 959 backend and 334
front-end tests, 934 CI-shaped.

### 2026-11-23 (the override defect, closed)
An unrecognised overrides key and a player id on no roster both returned 200 with the baseline
probability and no field to check. Now still 200, plus `overrides.fully_applied` with `applied`
and `ignored` per side and a warning per dropped thing, which the front end already renders
generically; player rows carry `markable`. Verified in the browser after a restart: an
unmatched id shows the warning and no what-if notice, a real id still moves 0.81 to 0.729.
The notice now counts `overrides.applied`, not the link's ids, which had it claiming a what-if
that was never run. 936 backend and 334 front-end tests, 911 CI-shaped.

### 2026-11-23 (mark-out error diagnosed, not a defect)
The 13 home rows for OKC at home to LAL are 12 players plus the synthetic `minutes_not_listed`
aggregate, whose `person_id` is null; the sweep sent that row as a player and the API refused it
with a typed 400. The UI never offers it, both renderers gate the checkbox on `!c.unlisted`, and
both sides are covered already (`PlayerImpactPanel.test.js:377`, `test_api_contract.py:235`).
No code changed. GitHub already had `51fdced`, so there was nothing to push.

### 2026-11-23
Restarted the app on the new build and verified the retrain in the running product: sitting
Gilgeous-Alexander now costs 8.10 points against Holmgren 7.56 and Jalen Williams 7.37, so he
ranks first where he was third. Wrote this handoff and `CLAUDE.md`.
Not done: two live defects found while poking at it. Unknown override keys return HTTP 200
with the baseline probability and nothing marking them ignored, so a hand-edited or shared
URL silently lies; and 1 of 13 mark-out requests returned an error I did not chase.

### 2026-11-19 (holdout opening 6, the retrain)
Made player plus-minus team-relative, made availability quality-weighted, re-derived
`REPLACEMENT_PM36` to -0.5 from measurement. Accuracy fell 0.6609 to 0.6574, which is NOT
noise (all four seasons, paired t -5.50, about 17 games); every probability-quality measure
is inside the noise. Shipped anyway on the pre-registered correctness argument: contamination
between the plus-minus channel and Elo fell 0.8442 to 0.3151 and the mark-out ordering came
right. Per-game holdout predictions are now persisted, which closed the backtest finding and
removes any future need to reopen the holdout.
Not done: `REPLACEMENT_GS36` is still 7.5 against a measured band mean of 9.946, so the two
replacement constants are now derived on different principles. Serving-side only, so it needs
no holdout opening.

### 2026-11-19 (opening 5, rejected)
First attempt at the same change. Validation was neutral and contamination fell, but the
acceptance test failed, so the decision rule vetoed it and the holdout was never opened. It
also exposed two errors in my own pre-registration: a zero-sum property that was false by a
measured 2 percent, and an acceptance test confounded by one missed game. Both are recorded
in the ledger rather than quietly fixed.

### 2026-11-18 to 19 (fix batches)
Twelve agents across two waves closed round 2's seven fix-now items and most of the
should-fix list. Suite went 537 to 927 backend tests and got 13x faster. Highlights: the
honesty panel stopped claiming the holdout was unseen, rest now reports the real calendar gap,
the front-end fixture is generated from a live capture so it cannot drift, promotion is gated
on verification with a rollback ledger, and the ingress `rmtree` that could delete a staged
build is gone.
Not done: the 16 ranked reviewer ideas in `docs/reviews/2026-11-19/SUMMARY.md` section 9, and
a round 3 panel.

### 2026-11-17 to 19 (review rounds 1 and 2)
Two 21-reviewer panels, graded in `docs/reviews/SCORECARD.md`. Mean 5.57 then 6.71. Round 2's
read: the engineering improved and the product did not, with 20 cases of something built and
nothing wired to consume it.
Not done: the product is still two terminals on localhost with a year-old snapshot and no
schedule source. That is the single largest thing holding the grade down.
