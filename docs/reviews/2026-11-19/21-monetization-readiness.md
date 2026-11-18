# Monetization and Store Readiness Review, Round 2

Reviewer: 21-monetization-readiness. Commit e7412c2 on main. Date 2026-11-19.
Lens: if this went in front of other people, or money changed hands, what stands in the way.

## Grade: 5/10 (round 1: 3.5)

The grade moved up 1.5 because the two commercial blockers that no amount of engineering could
have fixed are now actually resolved, and I verified both. The thirty team logo SVGs and the
league wordmark are gone from the tree (`ls Front-End/public/assets` returns exactly one file,
`app-mark.svg`, which is the project's own split-bar mark and carries no league iconography).
A `LICENSE` exists at the root, MIT, with a scope note that separates the code from the data.
On top of that: the serving bundle is now tracked as checksummed JSON so a clone deploys
(`Back-End/artifacts/20261118T162425Z_c08071d/model.json`, `team_state.json`), the storefront
surface is named rather than CRA scaffolding (`Front-End/public/index.html:16`,
`Front-End/public/manifest.json:2` to `:3`), the API has an error contract I confirmed by driving
it (both round-1 HTML 500 inputs now return a typed 400 JSON envelope), CORS is an allowlist
(`Back-End/api/app.py:152`), CI exists with a minimum-executed-tests floor
(`.github/workflows/ci.yml:71`), and the consumer-protection copy has been promoted from a
caption under a result to a persistent block above the fold with a problem-gambling helpline
(`Front-End/src/components/WhatThisIs.js:31` to `:54`, rendered unconditionally at
`Front-End/src/App.js:218`). That last one is better than I asked for.

The grade did not move further because the two things that decide whether money can change hands
are exactly where they were. The product still cannot answer tonight's game: `/api/health`
reports `state_age_days` of 346.0, measured just now, and there is still no refresh and no
refusal gate, only disclosure. And there is still no way to meter, price, revoke or count usage:
no auth on any route, no rate limiter in `Back-End/config/requirements.txt`, no request logging
anywhere in `Back-End/api/app.py`. There is still no deploy descriptor of any kind, the only
automated build the project produces compiles `http://localhost:5000` into the bundle, the input
data's commercial-use terms are recorded as unknown, and there is no terms page, privacy
statement or stated position on age or jurisdiction. `SECURITY.md:13` now declares the project
"A single user application that runs on one laptop", which is an honest answer to several of my
round-1 findings but is not a sellable one.

It is a 5 and not higher because of three verified regressions, one of which is that the
repository's entire legal record (`LICENSE`, `SECURITY.md`, `docs/DATA-PROVENANCE.md`) still
states that the thirty team logos and the league wordmark are shipped. They were deleted one
commit later and nobody closed the loop. In my lens a false legal record is worse than a missing
one, because a diligence reader concludes the product cannot be distributed without replacing
assets that are already gone.

### What would raise this by 1 point
Each item is checkable in a later round:
1. `LICENSE`, `SECURITY.md:235` and `docs/DATA-PROVENANCE.md:209` to `:213` no longer claim the
   team logos and wordmark are in the tree, and `docs/DATA-PROVENANCE.md` section 5 records the
   decision taken on 2026-11-18 with its date and reasoning, as its own closing line instructs.
2. `SECURITY.md` risk 2 is marked closed the way risk 1 was, since `requirements.txt` is now
   fully `==` pinned and the unconstrained fallback is gone from
   `scripts/install_dependencies.bat`.
3. `Front-End/src/components/ProbabilitySplitBar.js:108` handles the `{"w": 17, "l": 6}` object
   the API actually returns, and `Front-End/src/lib/samplePrediction.js:24` carries that same
   shape so a test can catch it.
4. A `Front-End/.env.production` or a documented build command sets `REACT_APP_API_URL`, the
   fallback at `Front-End/src/hooks/usePrediction.js:3` becomes a relative `/api` path, and
   `grep -o "http://localhost:5000" Front-End/build/static/js/*.js` returns nothing.
5. `Front-End/public/favicon.ico`, `logo192.png` and `logo512.png` are no longer the 3,870 /
   5,347 / 9,664 byte CRA defaults, `manifest.json` carries a raster icon at 192 and 512, and
   `index.html` has `og:` and `twitter:` tags so a shared link has a title and an image.
6. A per-request server-side log line (method, path, status, latency) exists in
   `Back-End/api/app.py`, so there is something to price against.

### What would raise this by 3 points
1. A refresh path that runs, so `state_age_days` on `/api/health` is under 48 rather than 346,
   plus a refusal in `_predict_payload` when the state is more than one season behind the
   requested `gameDate`. I confirmed `gameDate: "2030-01-01"` still returns 200 and a `strong`
   tier with `is_extrapolated: false`.
2. An API key or session check before any work on `/api/predict` and `/api/predict/batch`, a
   per-key budget, and a limiter in `requirements.txt`.
3. A deploy descriptor in the tree: a Dockerfile or Procfile running `waitress` (which is now
   pinned at `Back-End/config/requirements.txt:20` but invoked by nothing), plus a release script
   that prints the `build_id` being shipped.
4. A terms and limitations page linked from the header, a privacy statement (easy, since
   `SECURITY.md:22` to `:25` establishes the app collects nothing), and a stated position on
   jurisdiction and minimum age.
5. `docs/DATA-PROVENANCE.md` unknowns U2 and U6 closed: a human has read the dataset pages and
   the document states whether commercial use is permitted, instead of recording that it is
   unknown.
6. Today's and tomorrow's scheduled games presented as a list to pick from, rather than two team
   dropdowns. Nothing in the product tells a user which games are being played.

## Round 1 findings, re-checked

Where the round-1 skeptic narrowed or refuted a claim, I re-checked the narrowed version and say
so.

### Urgent

| Finding | Verdict | Evidence |
|---|---|---|
| Deployable bundle is gitignored, so a clone cannot start the API (skeptic: confirmed, mechanism corrected to an uncaught `FileNotFoundError`, severity should-fix) | **Fixed** | `git ls-files Back-End/artifacts/` now returns `model.json` and `team_state.json` per build alongside the three JSON files and `CURRENT`. No `.pkl` is tracked anywhere. `Back-End/nba/bundle_format.py` carries a format marker, version and payload checksum. The suite ran 532 passed, 5 skipped, and the 5 skips are all "no complete pickled bundle under artifacts/CURRENT", which is now by design. Better than the fix I proposed. |
| Production front-end bundle has localhost compiled into it (skeptic: partly, no shipped bundle, severity pre-deploy blocker) | **Open, and slightly worse** | `Front-End/src/hooks/usePrediction.js:3` and `Front-End/src/hooks/useModelInfo.js:5` are both still `process.env.REACT_APP_API_URL \|\| 'http://localhost:5000'`. `ls -la Front-End/` shows no `.env`, `.env.production` or `.env.example`. `grep -o "http://localhost:5000" Front-End/build/static/js/main.6a7b381d.js` matches twice. The only tracked mention is `Front-End/README.md:23`, which documents it as a local override, not as a release requirement. See Regressions: `.github/workflows/ci.yml` now runs `npm run build` with no `REACT_APP_API_URL` and no guard. |
| NBA and team marks shipped with no recorded licence basis (skeptic: confirmed, becomes urgent at a paid release) | **Fixed in the tree, Regressed in the record** | The files are gone: `ls Front-End/public/assets` returns only `app-mark.svg`, `git grep "team_logos\|logo-nba"` over `Front-End/src` and `Front-End/public` returns nothing, and `grep -c logo Front-End/src/data/team_info.json` returns 0. Commit 0754e3d removed them. But `LICENSE` (scope note, final bullet), `SECURITY.md:235` and `docs/DATA-PROVENANCE.md:209` to `:213` all still say they are shipped. Full write-up in Regressions. |
| The product cannot answer the question a paying user would ask (skeptic: partly, staleness is disclosed; plus the new finding that the probability is invariant to `gameDate`) | **Partly** | Disclosure is now excellent: `Front-End/src/components/ProbabilitySplitBar.js:160` to `:171` prints "Team and roster data is from 7 December 2025, 346 days ago. Trades, injuries and current form since then are not included." in a caution colour directly under the probability, not in a tab. `/api/health` exposes `state_age_days` as a number (`Back-End/api/app.py:999`), which I measured at 346.0. The gate does not exist: I posted `gameDate: "2030-01-01"` and got 200, `confidence_tier: "strong"`, `is_extrapolated: false`. `state_age_days` is not in the `/api/predict` payload at all, only in `/api/health`. The skeptic's sharper finding IS fixed: `sas` at home against `uta` returns 0.856900 for `2025-12-08` (rest 3.0 against 1.0, away on a back-to-back) and 0.809400 for `2026-11-19`, so `gameDate` now changes the number. |
| The complete model is given away on an unauthenticated endpoint (skeptic: **refuted as stated**, corrected to nice-to-fix strategy decision) | **Open as the narrowed version, by deliberate choice** | I re-called `GET /api/model`: keys are `baseline_raw_elo_logloss`, `build_id`, `coefficients`, `data_quality`, `features`, `holdout`, `model`, `notes`, `reliability`, `state_as_of`, `train_window`. Programmatic check: `intercept`, `scaler_mean`, `scaler_scale` all ABSENT, exactly as the skeptic found. What changed is that the choice is now explicit rather than accidental: the `LICENSE` scope note says the artifact parameters are published on purpose, "they are the project's honesty asset". That is the deliberate decision I asked for, so I am closing this as answered rather than open-and-ignored. Note the new `model.json` does carry the intercept and scaler and is tracked, which makes the giveaway complete, and that is fine given the stated choice. |
| Two unauthenticated inputs return an HTML 500 (skeptic: confirmed, should-fix) | **Fixed** | Driven against the real app. `{"gameDate": "not-a-date"}` returns `400 application/json` with `{"error": {"code": "BadRequest", "message": "gameDate is not a date: 'not-a-date'", "request_id": "..."}}`. `{"overrides": {"homeUnavailable": ["abc"]}}` returns `400` with "player ids must be integers; got 'abc'". A global `@app.errorhandler(Exception)` sits at `Back-End/api/app.py:474`, with typed handlers for 404, 405, 413 and every `HTTPException` at `:441`, `:448`, `:457`, `:465`. The body cap is `MAX_CONTENT_BYTES = 64 * 1024` at `:124` with an explicit content-length check at `:789`, which closes the unbounded-array concern the skeptic tested at 15,000 elements. |

### Should fix

| Finding | Verdict | Evidence |
|---|---|---|
| No LICENSE, and the README grants the opposite of commercial rights | **Partly** | `LICENSE` exists, MIT, with a scope note separating code from data and marks. But `README.md:169` still opens the disclaimer with "Personal project, educational use." MIT does grant commercial use, so the conflict is softened, not removed: the positioning sentence a buyer reads first still says non-commercial. No privacy statement exists as a user-facing document, though `SECURITY.md:22` to `:25` has the facts needed to write one in five lines. |
| The README markets the old broken model's numbers | **Fixed** | `README.md:6` to `:9` describes the L2 logistic with Platt calibration on nine differential features. The measured table at `:28` to `:34` carries 0.6609 / 0.6173 / 0.2144 / 0.7086 / 0.0120 against raw Elo and always-home, which matches what `/api/model` returned to me. `README.md:112` actively disowns the old figure: "The ~62 percent accuracy figure that earlier versions of this README advertised came from that pipeline and is not a valid out-of-sample result." `Back-End/tests/test_docs_truth.py` parses the table and asserts it against `CURRENT`. |
| The storefront surface is untouched Create React App | **Partly** | Text and manifest Fixed: `Front-End/public/index.html:16` is `<title>NBA Game Predictor</title>`, `:10` to `:13` is a real description, `:8` to `:9` are per-theme `theme-color` tags, and `manifest.json:2` to `:3` are "Game Predictor" / "NBA Game Predictor" with a description. Icons Open: `Front-End/public/favicon.ico`, `logo192.png` and `logo512.png` are still the exact CRA defaults at 3,870 / 5,347 / 9,664 bytes, dated Sep 8, still tracked by `git ls-files`, and still copied into `Front-End/build/`. `index.html` now points `rel="icon"` at `app-mark.svg` and the manifest lists only that SVG, so the three PNG/ICO files are dead weight that a browser will still fall back to at `/favicon.ico`. No `apple-touch-icon` link, so an iOS home-screen install has no icon. No `og:` or `twitter:` tags anywhere (`grep -rn "og:\|twitter:\|apple-touch" Front-End/public Front-End/src` returns nothing), so a shared link still has no title, description or image. `Front-End/package.json:2` is still `"name": "main"`. `Front-End/src/logo.svg` is still tracked and referenced by nothing. |
| No auth, no rate limit, and CORS open to every origin | **Partly** | CORS Fixed: `Back-End/api/app.py:141` to `:152` is an explicit four-origin loopback allowlist with an `NBA_API_CORS_ORIGINS` env override. Auth and rate limit Open: `grep` for `limiter`, `api_key`, `API_KEY` and `X-API` over `Back-End/api/app.py` returns nothing, and nothing in any requirements file provides a limiter. New surface since round 1: `/api/predict/batch` at `:1608` takes up to `MAX_BATCH_MATCHUPS = 32` matchups per request (`:179`), so the full 435-pair serving state is now enumerable in 14 requests rather than 435. Capped and benign on loopback, but it moves the wrong way for metering. |
| The documented production server is not an installable dependency | **Fixed as a dependency, Open as a path** | `Back-End/config/requirements.txt:20` is `waitress==3.0.2`, and the whole serving list is `==` pinned with a comment recording that the pins were installed into a clean environment and the suite run against them. `requirements-train.txt` adds xgboost, matplotlib and seaborn on top via `-r requirements.txt`, which is the serving/training split I asked for. What is still missing is anything that actually runs it: `find` for Dockerfile, Procfile, compose and toml at the repo root returns nothing, and `Back-End/api/app.py:1976` is still `app.run(host="127.0.0.1", port=5000, debug=False)`. |
| The leakage and parity suites skip silently when data is absent | **Fixed** | `.github/workflows/ci.yml` runs on push and pull_request, installs from the pinned requirements, prints what the checkout does and does not contain, and sets `NBA_MIN_EXECUTED: "415"` as a floor that fails the job if executed tests collapse (`:71`). The suite prints a grouped end-of-run report naming every skip and its reason. My local run: 537 collected, 532 executed, 5 skipped, all five for one stated reason. That is a build that proves something. Minor note: the floor comment was measured against a 444-test suite and the suite is now 537 collected, so 415 has drifted from a tight ratchet to a loose one. |

### Nice to fix

| Finding | Verdict | Evidence |
|---|---|---|
| Serving image carries 92.5 MB of dependencies it never imports | **Fixed** | `Back-End/config/requirements.txt` is Flask, flask-cors, pandas, numpy, scikit-learn, waitress. xgboost, matplotlib and seaborn moved to `requirements-train.txt:9` to `:11`, whose header states the serving path never imports them and that a deployment skips roughly 200 MB. |
| robots.txt invites indexing of a page carrying league trademarks | **Partly, and the reason evaporated** | `Front-End/public/robots.txt:3` is still the CRA default `Disallow:` with an empty value, so everything is crawlable. The trademark rationale for blocking it is gone now that the logos are, so allowing indexing is arguably the right call. What is missing is the other half: no sitemap, and no `og:` tags, so an indexed and shared page still presents as untitled. |
| `get_bundle` has no lock, so a cold start under concurrency can load twice | **Fixed** | `Back-End/api/app.py:260` is `with _BUNDLE_LOCK:` with a double-checked `if BUNDLE is not None` inside, plus failure caching in `BUNDLE_ERROR` so a broken bundle is not retried per request. Eager validation at import is documented at `:279` to `:290`, so the `waitress-serve` entry point now fails at boot rather than serving a 503 on a user's first click. |
| No telemetry, so there is nothing to price or optimise against | **Open** | `grep` for `after_request`, `logging`, `logger` and `app.logger` over `Back-End/api/app.py` returns one hit, a `@app.before_request` at `:779` which is the content-length guard, not a log. There is no access log. `request_id` is still minted per error only. No client-side analytics (`git grep -i "analytics\|gtag\|plausible\|posthog\|telemetry"` over `Front-End/src` returns only comments and the word "plausible" used in prose). `Front-End/src/index.js` calls `reportWebVitals()` with no callback, so it measures and sends nothing. |

### Improvements to existing systems

| Finding | Verdict | Evidence |
|---|---|---|
| Serving could drop to a few megabytes by replacing the pickles with JSON | **Fixed, partly** | The JSON bundle landed: `Back-End/nba/bundle_format.py`, `model.json` carrying coefficients, intercept, scaler and the Platt pair, `team_state.json` carrying thirty rows, both checksummed and failing closed, with parity measured on all 435 real team pairs at a worst case of 1.665e-16 per `SECURITY.md`. What did NOT land is the dependency consequence I actually cared about: `requirements.txt:19` still installs scikit-learn, and `Back-End/api/app.py` still uses pandas Timestamps in the request path (`_state_age_days` at `:963`). So the format risk is closed and the hosting-cost prize is still on the table. |
| Make the honesty copy into terms the buyer sees before paying | **Partly, and the best single improvement in this round** | `Front-End/src/components/WhatThisIs.js` is rendered unconditionally at `Front-End/src/App.js:218`, above the pickers, on the landing screen, during the first request and on every error. It says "Nothing here is betting advice", states the model has never been scored against a betting line, and gives the National Council on Problem Gambling helpline with a date-checked link (`:43` to `:49`). Its own docstring explains why it is not in a footer. `Front-End/src/lib/shareText.js` carries the caveat into the copy-as-text summary, asserted at `Front-End/src/lib/__tests__/shareText.test.js:45`. Still Open: no terms page, no privacy statement, no stated jurisdiction or minimum age, and no first-run acknowledgement. |
| Pin the front-end toolchain before it becomes a release blocker | **Partly** | CI installs with `npm ci` from the tracked lockfile (`.github/workflows/ci.yml`, "Install from the lockfile"), which is the discipline half. `Front-End/package.json:13` is still `react-scripts: 5.0.1` with React 19 and MUI 7 on caret ranges, and `axios: ^1.9.0` is still declared and imported by nothing under `Front-End/src`. |

### New things to add

| Finding | Verdict | Evidence |
|---|---|---|
| A deploy descriptor and a one-command release | **Partly** | CI exists and is good. The deploy descriptor does not: no Dockerfile, Procfile, compose file or any toml at the root. There is no release script and nothing prints the `build_id` being shipped. |
| A written data provenance and licence record | **Partly, and honestly so** | `docs/DATA-PROVENANCE.md` exists and is the best document in the repository: it names the three files the model actually reads with sizes, row counts, date ranges and SHA-256 hashes (`:26` to `:38`), separates what is known from what is not, and narrows the surface exactly as I suggested by noting nothing in the modelling path reads `data/processed`. But it cannot answer the question my lens needs: U2 ("The licence or terms of use, for either group. Unknown") and U6 ("Whether any term restricts commercial use. Unknown") are both still open at `:124` and `:149`. So the record now exists and says the commercial question is unresolved, which is the right answer but not a green light. |
| A minimum sellable version, concretely | **Partly** | Scoring my own seven-item list: (1) current data refresh, Open at 346 days. (2) today's games as a pickable list, Open, still two dropdowns in `Front-End/src/components/TeamPicker.js`. (3) branding, licence and provenance, Partly (logos Fixed, licence Fixed, provenance written but inconclusive). (4) API key plus rate limit plus CORS allowlist, Partly (allowlist only). (5) terms page, Open. (6) server-side request logging, Open. (7) deploy descriptor plus green CI, Partly (CI Fixed, descriptor Open). Two of seven done, four partial, one untouched. |
| A free tier that is honest about what the paid tier adds | **Open** | The three-tab structure the gating would map onto still exists at `Front-End/src/App.js:299` onward, and the explanation layer and the mark-players-out counterfactual are both still there and still the defensible thing to sell. Nothing has been built towards gating, which is correct sequencing given items 1 and 4 are unresolved. |

## Regressions

### The repository's entire legal record still says the team logos are shipped. They are not.

- Where: `LICENSE`, scope note, final bullet of "WHAT THIS DOES NOT COVER": "The NBA team logos
  and the league wordmark shipped under `Front-End/public/assets`." `SECURITY.md:235`: "the fact
  that the front end ships thirty NBA team logos and the league wordmark".
  `docs/DATA-PROVENANCE.md:209` to `:213`: "What the repository ships today, verified by listing
  the files: Thirty NBA team logos as SVG, at `Front-End/public/assets/team_logos/` (`atl.svg`
  through `was.svg`)" and "The NBA league wordmark, at `Front-End/public/assets/logo-nba.svg`".
- What I found: `ls Front-End/public/assets` returns one file, `app-mark.svg`.
  `git ls-files Front-End/public` returns no `team_logos` path and no `logo-nba.svg`.
  `git grep "team_logos\|logo-nba"` over `Front-End/src` and `Front-End/public` returns nothing.
  `grep -c logo Front-End/src/data/team_info.json` returns 0.
- Introduced by: commit 983c432 added all three documents, then commit 0754e3d removed the logos
  one commit later and did not update any of them. Commit 84cb35c later edited `SECURITY.md`,
  `LICENSE` and `docs/DATA-PROVENANCE.md` again for the pickle work and still did not fix the
  logo text.
- Why it matters: this is the single most expensive error available in my lens. `SECURITY.md:7`
  to `:9` states "Everything below was checked against the tree at the commit that added this
  file. Nothing in it is aspirational", and `docs/DATA-PROVENANCE.md:209` says "verified by
  listing the files". Both claims are now false, which costs those documents the credibility
  that was their whole point. Worse, the direction of the error is against the project: anyone
  doing diligence, reviewing an app store submission, or deciding whether they can redistribute
  a build reads `LICENSE` first, finds a declared third-party trademark and copyright
  encumbrance, and reads the closing instruction to "expect to replace those assets." They will
  conclude the product is blocked on an IP problem that was actually solved. `SECURITY.md:230`
  also still lists "Re-read the data and trademark position" as a pre-release gate on that
  basis. And `docs/DATA-PROVENANCE.md` section 5 lists "Ship without the marks" as one of three
  future options and closes with "Whatever is chosen, record it here with the date and the
  reasoning, so the next person to look does not have to start from nothing." The choice was
  made, on 2026-11-18, and it was not recorded there. `README.md:174` to `:178` is the only
  document in the repository that is correct.
- Fix: edit the three documents in one commit. In `LICENSE`, replace the logo bullet with a note
  that the marks were deliberately removed and that team names appear as nominative use only. In
  `SECURITY.md`, mark item 6 of the pre-release gate as partly closed the way item 1 was marked
  DONE, keeping the data question open and striking the trademark half. In
  `docs/DATA-PROVENANCE.md` section 5, rewrite "What the repository ships today" against the
  actual tree, and add the dated decision record its own final line asks for, citing commit
  0754e3d.

### `SECURITY.md` risk 2 presents a closed risk as open, and names a pre-release gate that is already done

- Where: `SECURITY.md`, risk 2, "A fresh install does not reproduce a tested set of dependencies":
  "`Back-End/config/requirements.txt` is a list of open `>=` floors with no ceilings, no lockfile
  and no hashes" and "`scripts/install_dependencies.bat` falls back to `pip install flask
  flask-cors pandas numpy scikit-learn pytest` with no constraints at all when the requirements
  install fails". Carried forward as gate item 2 at `SECURITY.md:218`: "**Pin the dependencies**
  with exact versions and hashes, and remove the unconstrained fallback".
- What I found: `Back-End/config/requirements.txt:15` to `:20` is six `==` pins, with a header
  recording that they were installed into a clean environment and the suite run against them.
  `scripts/install_dependencies.bat:5` to `:10` is an explicit comment saying "There is
  deliberately NO fallback that installs unpinned package names", and lines `:32` to `:40` stop
  with an error when the requirements file is missing. Both halves of the risk are closed. The
  only part of the original finding that survives is the absence of hashes.
- Introduced by: commit 27584fc ("Pin every dependency, and split serving from training") landed
  after 983c432 added `SECURITY.md`, and did not update it.
- Why it matters: smaller than the logo error but the same failure mode, in the same document,
  and it cuts the other way. A reader using `SECURITY.md` as the pre-launch checklist, which is
  exactly what section "Before putting this in front of anyone else" invites, will redo work
  that is finished and will trust the document less when they discover that. Risk 1 shows the
  project knows how to do this properly: it was rewritten in place with a FIXED marker and a
  record of what was done and what residue remains. Risk 2 deserves the same treatment.
- Fix: rewrite risk 2 the way risk 1 was rewritten. Mark the pinning and the fallback removal
  closed with the date and the commit, keep the missing hashes and the missing `pip-audit` /
  `npm audit` CI step as the live residue, and strike the done half of gate item 2.

### The win-loss record never renders for a real user, and the test fixture hides it

- Where: `Front-End/src/components/ProbabilitySplitBar.js:108` to `:111`:
  `const r = matchup[side] && matchup[side].record; return typeof r === 'string' && r.trim() !==
  '' ? r.trim() : null;`, consumed at `:128` and `:148` to render "17-6 this season".
- What I found: the real API returns `record` as an object. Driving `POST /api/predict` with
  `{"homeTeam": "lal", "awayTeam": "bos"}` gives
  `matchup.home.record == {'l': 6, 'w': 17}`, a `dict`, confirmed by printing its type. So
  `typeof r === 'string'` is false on every real response and both record lines are `null`. The
  reason no test catches it is that the fixture is wrong in the same direction:
  `Front-End/src/lib/samplePrediction.js:24` and `:29` are `record: '15-6'` and `record: '13-8'`,
  strings. `grep` for "this season" in `Front-End/src/components/__tests__/ProbabilitySplitBar.test.js`
  returns nothing, so nothing asserts the line appears at all.
- Introduced by: the front-end batch that added it. Its own comment at `:105` says "The record is
  in the payload and was never shown. It is the first thing a fan asks for after the percentage,
  and without it the number arrives with no context at all." The author was right about the
  value and the feature does not work.
- Why it matters: in my lens this is the shape of defect that costs the most and is noticed the
  least. A conversion-relevant piece of the storefront was built, tested, reviewed, merged and
  renders nothing, and the green suite is the reason nobody looked. It is also a warning about
  the wider pattern: `Front-End/src/lib/predictionFields.js` and `trackRecord.js` deliberately
  accept many spellings of server fields because, as their own comments say, the names are not
  settled. That tolerance plus a hand-written fixture means the front end can agree with itself
  and disagree with the server indefinitely.
- Fix: accept both shapes at `ProbabilitySplitBar.js:108`, formatting `{w, l}` as `w-l`, and
  correct `samplePrediction.js:24` and `:29` to the object the API returns so a test can assert
  the rendered string. Then add one golden fixture generated from a real `/api/predict` response
  and a test that the front end's readers accept it, so the fixture cannot drift from the server
  again.

### CI builds the only front-end artifact the project produces with localhost compiled into it

- Where: `.github/workflows/ci.yml`, the frontend job's final step, `run: npm run build`, with no
  `env:` block and no `REACT_APP_API_URL`, against
  `Front-End/src/hooks/usePrediction.js:3` and `Front-End/src/hooks/useModelInfo.js:5`.
- What I found: the step runs `react-scripts build` with the variable unset, so CRA inlines the
  `'http://localhost:5000'` fallback. I confirmed the mechanism on the local build:
  `grep -o "http://localhost:5000" Front-End/build/static/js/main.6a7b381d.js` matches twice. No
  `.env.production` exists, and nothing fails the build when the variable is missing.
- Introduced by: commit f4a5c42 ("Stand up CI"). The defect is from round 1; what is new is that
  the project now produces this artifact automatically on every push, which makes it look like a
  release output.
- Why it matters: round 1's skeptic correctly narrowed my claim on the grounds that "there is no
  shipped bundle" and the `build/` directory was produced during the review. That mitigation is
  now weaker: CI builds it on every push, so there is a standing, automated, plausible-looking
  artifact that is dead on any real origin, and over https the browser also blocks the http call
  as mixed content. The user-facing symptom is the generic "Could not reach the prediction
  service" error. CI is also the natural place to catch this: it already fails the job when jest
  discovers zero test files, which is the same class of check.
- Fix: make the fallback at both hook sites a relative `/api` path so a same-origin reverse proxy
  works by default, add a `REACT_APP_API_URL` to the CI build step or a
  `Front-End/.env.production`, and add a step after `npm run build` that greps the output for
  `localhost:5000` and fails the job on a match. Three lines of YAML and it can never regress.

## What I looked at

Read in full or in the relevant part: `LICENSE`, `SECURITY.md`, `README.md`,
`docs/DATA-PROVENANCE.md`, `.github/workflows/ci.yml`, `Back-End/config/requirements.txt`,
`requirements-dev.txt` and `requirements-train.txt`, `scripts/install_dependencies.bat`,
`Front-End/public/index.html`, `manifest.json`, `robots.txt`, `assets/app-mark.svg`,
`Front-End/package.json`, `Front-End/src/App.js`, `Front-End/src/components/WhatThisIs.js`,
`Front-End/src/components/ProbabilitySplitBar.js`, `Front-End/src/lib/samplePrediction.js`,
`Front-End/src/hooks/usePrediction.js`, and the routing, CORS, error-handler, bundle-loading,
health, batch and staleness sections of `Back-End/api/app.py`.

Measured or executed, not inferred:
- Ran the backend suite with the project's own venv: 537 collected, 532 executed, 532 passed,
  5 skipped, one stated reason, 269 seconds.
- Drove the Flask app through its own test client, read only, nothing written to `data/` or
  `artifacts/`: `GET /api/model` (dumped and key-checked for `intercept`, `scaler_mean`,
  `scaler_scale`), `GET /api/health` (`state_age_days` 346.0), `GET /api/teams`, and
  `POST /api/predict` for 34 requests including the two round-1 crash inputs and a date sweep.
- Confirmed `gameDate` now moves the probability by finding two teams with different
  `last_game_date` values (`sas` 2025-12-05, `uta` 2025-12-07) and comparing: 0.856900 for
  2025-12-08 against 0.809400 for 2026-11-19 and for 2030-01-01.
- Printed the Python type of `matchup.home.record` from a live response to confirm the
  front-end regression.
- `git ls-files`, `git log --format` per file, and `git show --stat 0754e3d` for the tracking and
  ordering questions. `ls -la` byte by byte on the public and build icon files.

Deliberately not covered: model statistics and calibration, feature correctness, leakage, the
negative results on probability intervals and the constants sweep, visual design, accessibility
and code organisation. Other reviewers hold those lenses. I did not re-measure the round-1
serving footprint numbers (72 KB bundle, 170 MB resident, 1.2 ms per prediction), because the
pickle-to-JSON change moved the format rather than the dependency set, and `requirements.txt`
still installs scikit-learn and pandas, so I have no reason to believe the resident set moved
materially. Someone should re-measure it before the next round.

## Strengths

### The hard IP blocker was removed rather than argued about
- Where: commit 0754e3d; `ls Front-End/public/assets` returns only `app-mark.svg`;
  `Front-End/public/assets/app-mark.svg` is the project's own split-bar mark with a comment saying
  it deliberately carries no league or team iconography.
- Why it matters commercially: this was the one item on my round-1 list that no engineering could
  have cleared and that would have ended a store listing or a paid launch by takedown. It is
  gone, and the replacement is cheaper to maintain than what it replaced, since
  `Front-End/src/lib/teamColors.js` already had the colours. Keeping the team names as nominative
  use is the right line to have drawn.
- Fix: nothing in the code. Fix the three documents that still describe the old state.

### The disclaimer is now a product surface, not small print
- Where: `Front-End/src/components/WhatThisIs.js:31` to `:54`, rendered unconditionally at
  `Front-End/src/App.js:218`; the caveat also carried into the copy-as-text summary via
  `Front-End/src/lib/shareText.js`.
- Why it matters: this is the main regulatory shield for anything adjacent to sports wagering, and
  it is now on screen from the first paint, before any number exists, with a named problem-gambling
  helpline, a date on when the number was checked, and an explicit note that the service is US
  only. Its docstring reasons about why it is not in a footer and why it is `role="note"` rather
  than an assertive live region. That is a better answer than the one I asked for in round 1.
- Fix: none to the copy. It still is not terms, and there is still no privacy statement or stated
  age and jurisdiction position. Covered below.

### Staleness is now disclosed where the number is
- Where: `Front-End/src/components/ProbabilitySplitBar.js:160` to `:171`, with the threshold in
  `Front-End/src/lib/predictionFields.js` as `STALE_AFTER_DAYS`; `Back-End/api/app.py:999` exposes
  `state_age_days` as a machine-readable number on `/api/health`.
- Why it matters: in round 1 the staleness lived in a tab a user might never open. It now appears
  in caution colour directly under the probability with a day count and a plain sentence about
  what is missing. For a product whose honesty is its differentiator, moving the worst fact to
  the most visible place is the right instinct, and `state_age_days` as a number means a monitor
  can alert on it rather than parsing a sentence.
- Fix: none to the disclosure. The refusal gate is still missing.

### A clone now deploys, and the thing it deploys cannot execute code
- Where: `Back-End/nba/bundle_format.py`; `model.json` and `team_state.json` tracked under each
  build in `Back-End/artifacts/`; `python -m nba.bundle_format check`.
- Why it matters: the round-1 blocker was that a server could not start from a clone. That is
  closed, and closed in the better of the two ways I offered: as checksummed JSON rather than as
  committed pickles. The commercial value is that a deploy is now a `git clone` plus a pinned
  `pip install`, with no out-of-band file copying, which is the step where a stale or mismatched
  model gets shipped by accident.
- Fix: none. `SECURITY.md` records the right next step, deleting the pickle read fallback.

### CI that can fail for the right reason
- Where: `.github/workflows/ci.yml`, `NBA_MIN_EXECUTED: "415"` at `:71`, the "Record what this
  checkout does and does not contain" step, and the jest zero-discovery guard in the frontend job.
- Why it matters: a green build that proves nothing is worse than no build. This one states its
  own coverage, fails when executed tests collapse, and fails when jest finds no tests. For a
  product you charge for, that is the difference between a release gate and a badge.
- Fix: raise the floor, which has drifted from 415 against a measured 426 to 415 against 532.

### The error contract is now specified
- Where: `Back-End/api/app.py:424` (`_err`), `:441`, `:448`, `:457`, `:465`, `:474`, plus the
  64 KB body cap at `:124` and `:789` and the 32-matchup batch cap at `:179`.
- Why it matters: an API customer can now parse every failure, and nothing returns HTML. Both
  round-1 crash inputs return a typed 400 with a `request_id`. That is the minimum any paid API
  has to offer and it did not exist in round 1.
- Fix: none.

## Urgent (fix now)

### The LICENSE claims an IP encumbrance the project no longer has
- What and where: `LICENSE`, scope note, final bullet, naming "The NBA team logos and the league
  wordmark shipped under `Front-End/public/assets`", mirrored at `SECURITY.md:235` and
  `docs/DATA-PROVENANCE.md:209` to `:213`. The files are gone; `ls Front-End/public/assets`
  returns only `app-mark.svg`.
- Why it matters: `LICENSE` is the first document anyone reads before redistributing, listing,
  packaging or buying. It currently tells them the build contains third-party trademarks and
  copyrighted artwork and that they should "expect to replace those assets". That is false, it is
  the one error that argues against the project's own interest, and it makes the batch-3 logo
  removal invisible to exactly the reader it was done for. Urgent because it is five minutes of
  editing and it is wrong in a legal document.
- Fix: as in the Regressions section. One commit touching `LICENSE`, `SECURITY.md:230` to `:235`
  and `docs/DATA-PROVENANCE.md` section 5, and add the dated decision record that
  `docs/DATA-PROVENANCE.md` asks for at the end of section 5.

## Should fix

### Every automated build points at localhost, and nothing fails when it does
- What and where: `.github/workflows/ci.yml` frontend job, `run: npm run build` with no
  `REACT_APP_API_URL`; `Front-End/src/hooks/usePrediction.js:3` and
  `Front-End/src/hooks/useModelInfo.js:5`; verified twice in
  `Front-End/build/static/js/main.6a7b381d.js`.
- Why it matters: the artifact that CI produces on every push is dead on any real origin, and
  blocked as mixed content from an https page. It is also the artifact anyone would upload.
- Fix: relative `/api` fallback at both hooks, a `REACT_APP_API_URL` in the CI build step or a
  `Front-End/.env.production`, and a post-build grep step that fails on `localhost:5000`.

### There is still no way to meter, price, revoke or count usage
- What and where: no auth on `Back-End/api/app.py:973`, `:1022`, `:1046`, `:1453`, `:1608`,
  `:1904`, `:1915`; no limiter in any requirements file; no request log (`@app.before_request` at
  `:779` is the content-length guard). `/api/predict/batch` at `:1608` serves up to 32 matchups
  per call, so the full serving state is enumerable in 14 requests.
- Why it matters: without a per-caller identity there is nothing to charge for and no way to tell
  a paying user from a scraper. Without a request log there is nothing to price against: every
  pricing and roadmap decision is a guess. These are prerequisites, and `SECURITY.md:222` already
  says so.
- Fix: a per-request log line (method, path, status, latency, hashed caller id, no personal data)
  first, because it is the cheapest and has the best return. Then an API key checked before any
  work on `/api/predict` and `/api/predict/batch`, and a limiter.

### Nothing in the tree records how this is meant to be hosted
- What and where: no Dockerfile, Procfile, compose file or toml at the root (checked with `find`).
  `waitress==3.0.2` is pinned at `Back-End/config/requirements.txt:20` and invoked by nothing.
  `Back-End/api/app.py:1976` is `app.run(host="127.0.0.1", port=5000, debug=False)`.
- Why it matters: this is still the gating item between "works on Luke's laptop" and "other
  people can use it", and hand-assembled deploys are how a stale bundle ships.
- Fix: a Dockerfile installing only `requirements.txt` and running
  `waitress-serve --port=5000 api.app:app`, plus a release script that builds both halves, runs
  the data-free tests and prints the `build_id` being shipped.

### The data's commercial terms are unknown, and that is the standing blocker on revenue
- What and where: `docs/DATA-PROVENANCE.md:124` (U2, licence unknown) and `:149` (U6, commercial
  restriction unknown), against the three files the model actually reads at `:26` to `:38`.
- Why it matters: this is the one item on my list that cannot be closed by writing code, and it
  gates any paid or publicly listed release. The document is admirably honest about it and lays
  out exactly how to settle it at `:175` to `:195`, including that the SHA-256 hashes it records
  are what lets a candidate source be confirmed later.
- Fix: follow the document's own four steps. The narrowed surface is three files, which makes it
  a short job.

### There is no terms page, privacy statement, or position on age and jurisdiction
- What and where: `git grep` for terms, privacy, jurisdiction and age over `Front-End/src` returns
  nothing relevant. `README.md:169` is "Personal project, educational use."
- Why it matters: an app store or marketplace listing asks for a licence and a privacy policy, and
  neither exists as a user-facing document. The privacy one is nearly free to write, because
  `SECURITY.md:22` to `:25` establishes the app stores nothing about anyone.
- Fix: a terms and limitations page linked from the header carrying the `WhatThisIs.js` copy plus
  jurisdiction and minimum age, a short privacy statement saying nothing is collected, and replace
  "educational use" in `README.md:169` with a positioning sentence that matches the MIT grant.

## Nice to fix

### The CRA default icons are still shipped, and there are no raster or share icons
- What and where: `Front-End/public/favicon.ico` (3,870 bytes), `logo192.png` (5,347),
  `logo512.png` (9,664), all dated Sep 8, all tracked by `git ls-files`, all copied into
  `Front-End/build/`. None is referenced by `index.html` or `manifest.json`, which both point at
  `app-mark.svg` only. No `apple-touch-icon` link and no `og:` or `twitter:` tags anywhere.
- Why it matters: a browser still falls back to `/favicon.ico`, so the React logo can still appear
  in a tab or a bookmark; an iOS home-screen install has no icon; and a shared link has no title,
  description or image, which is the cheapest conversion surface there is.
- Fix: render `app-mark.svg` to 192 and 512 PNG plus a real `favicon.ico`, list them in the
  manifest alongside the SVG, add an `apple-touch-icon` link, add `og:title`, `og:description`,
  `og:image` and the Twitter card pair, and delete the three CRA files.

### Dead release surface in the front end
- What and where: `Front-End/package.json:2` is `"name": "main"`; `axios: ^1.9.0` at `:10` is
  imported by nothing under `Front-End/src`; `Front-End/src/logo.svg` is still tracked and
  referenced by nothing; `Front-End/public/robots.txt:3` is still the CRA default `Disallow:`.
- Why it matters: small individually, but they are the things a reviewer or a buyer reads as
  evidence of whether the project has been finished. The package name is also what appears in a
  published artifact.
- Fix: rename the package, drop `axios`, delete `src/logo.svg`, and either keep robots.txt open
  deliberately (which is now the right call, since the trademark reason is gone) and add a
  sitemap, or say in a comment why it is open.

### The source maps go into the build
- What and where: `Front-End/build/static/js/main.6a7b381d.js.map` is 2,558,724 bytes of the
  3.1 MB build; the script itself is 541,171 bytes.
- Why it matters: 82 percent of what you would upload is a source map that publishes your
  commented source to every visitor. Not a security problem for this code, which is MIT and open
  anyway, but it is bandwidth and it is a choice worth making on purpose.
- Fix: set `GENERATE_SOURCEMAP=false` for the release build, or keep them deliberately and say so.

### The CI floor has drifted from a ratchet to a formality
- What and where: `.github/workflows/ci.yml:71`, `NBA_MIN_EXECUTED: "415"`, with a comment
  measuring 426 of 444 on a runner-shaped checkout. My local run collected 537 and executed 532.
- Why it matters: the comment explicitly calls it "a ratchet, not a constant", and at 415 against
  a suite that now executes 532 locally, roughly a hundred tests could fall behind a data gate and
  the job would still pass green.
- Fix: re-measure on the runner and raise the floor, and note in the comment that this is expected
  on every batch that adds tests.

## New things to add

### A golden fixture generated from a real response, shared by both halves
- What and why: the record regression happened because `Front-End/src/lib/samplePrediction.js` is
  hand written and disagrees with the server about a field's type, while
  `Front-End/src/lib/predictionFields.js:7` and `trackRecord.js:7` deliberately accept many
  spellings precisely because the field names are not settled. That tolerance is sensible and it
  guarantees this class of bug recurs silently. The backend already proved the pattern works:
  commit 026e52c added a golden fixture to keep the bundle parity guarantee enforced once the
  pickles went.
- Fix: a committed JSON file captured from a real `POST /api/predict`, plus one backend test
  asserting the live response still matches its shape and one front-end test rendering the main
  result view against it. Then a hand-written fixture cannot drift from the server unnoticed.

### A staleness refusal, not only a staleness label
- What and why: I posted `gameDate: "2030-01-01"` and got 200, a `strong` tier, and
  `is_extrapolated: false`, built from 7 December 2025 state and a rest value capped at 6.0 days.
  The label at `ProbabilitySplitBar.js:167` is good and it is not a gate. For anything sold, the
  product should refuse rather than answer confidently about a game four years away.
- Fix: in `_predict_payload`, when `gameDate` minus `state_as_of` crosses a season boundary,
  either return 422 through `_err` or force the tier to a refusal and suppress the probability.
  Put `state_age_days` in the `/api/predict` payload while you are there, since today it exists
  only on `/api/health`.

### A one-page commercial status sheet, kept current by a test
- What and why: this round's three documentation regressions all have the same cause: a fact about
  the tree was written into prose and the tree moved. The project already solved this problem once
  for the metrics table: `Back-End/tests/test_docs_truth.py` parses `README.md` and asserts every
  figure against the `CURRENT` bundle, so a retrain that does not update the README fails the
  suite.
- Fix: apply the same trick to the checkable commercial facts. A short `docs/COMMERCIAL-STATUS.md`
  listing the launch blockers with a machine-checkable assertion each (logo asset count under
  `Front-End/public/assets`, presence of a `LICENSE`, whether any requirements file contains a
  `>=`, whether `grep localhost:5000` over a fresh build matches, whether an auth check exists on
  `/api/predict`), plus one test that asserts each one. Then a batch cannot close a blocker
  without the record moving, and cannot leave a closed blocker described as open.

## Notes for the next review

- The three documentation regressions are the first thing to re-check, and they are cheap:
  `grep -rn "team_logos\|logo-nba\|wordmark" LICENSE SECURITY.md docs/DATA-PROVENANCE.md` should
  return nothing but a dated decision record, and `SECURITY.md` risk 2 should read like risk 1.
- The six commercial blockers, restated for round 3: current data plus a staleness gate; auth,
  rate limit and request logging; a deploy descriptor; a build that does not contain
  `localhost:5000`; the data's commercial terms settled in `docs/DATA-PROVENANCE.md`; and a terms
  plus privacy page. Two of my original six (tracked bundle, trademarks and licence) are now
  closed in the code, and one of those is still described wrongly in the docs.
- Numbers to re-measure: I did not re-measure the serving footprint this round. Round 1 had
  72 KB of bundle, 170 MB steady working set and 1.2 ms per prediction. The pickle-to-JSON change
  moved the format but `requirements.txt:19` still installs scikit-learn and the request path
  still uses pandas Timestamps, so I expect the resident set is roughly unchanged. If anyone
  takes the serverless improvement, the check is whether it drops below 60 MB.
- `state_age_days` on `/api/health` was 346.0 when I measured it. That number should be the first
  thing read in round 3, and if it is still in the hundreds, nothing else in my lens has moved
  that matters.
- The `/api/model` giveaway is now a stated choice in `LICENSE` rather than an oversight. Do not
  reopen it as a defect; if the strategy changes, the choice is the thing to revisit.
- I did not assess whether any specific jurisdiction treats paid sports win probabilities as a
  regulated activity. That legal question stays open and should not be closed by a code review.
  The `WhatThisIs.js` helpline block is the right mitigation either way, and its own comment
  correctly flags that the NCPG number should be rechecked if the block is more than a year old.

## Independent verification

An independent skeptic re-ran each claim against the tree at `e7412c2`, with the
stated aim of breaking it. Four of the five survive on their central fact. The
fifth survives only as a mechanism and loses its consequence. Several line
citations in the sections above are wrong and are corrected here.

### Claim 1: the LICENSE claims an IP encumbrance the project no longer has

**Verdict: Confirmed. Corrected severity: should-fix.**

Evidence. `LICENSE:42` to `:45` names "The NBA team logos and the league wordmark
shipped under `Front-End/public/assets`" as third party trademarks and artwork,
and `LICENSE:47` to `:49` closes with the instruction that a redistributor
"should expect to replace those assets". The files are gone: listing
`Front-End/public/assets` returns `app-mark.svg` alone, and `git ls-files
Front-End/public` returns seven paths, none of them a logo. Listing the old tree
with `git ls-tree -r 4be4a16` over `Front-End/public/assets` returns
`logo-nba.svg` plus thirty files under `team_logos/`, so the behaviour genuinely
changed between the rounds. The removal is commit `0754e3d` ("Drop the NBA logos
and wordmark, identify teams by colour and code"), dated 2026-11-18 12:12:48, and
`LICENSE` was added twelve minutes earlier in `983c432`, which is why the bullet
was accurate when written and is not now. `git grep` for `team_logos` or
`logo-nba` over `Front-End/src` and `Front-End/public` exits 1.

What I could not break, and what I corrected. I looked for a reading under which
the bullet is still true and found none. The one real mitigation is that
`LICENSE:25` to `:26` says in terms that everything below that line "is a scope
note from the repository owner and is not part of the licence", so the MIT grant
itself is untouched and no operative licence term is wrong. The error is also in
the conservative direction: it over-disclaims rights the owner does have, which
cannot create exposure for the owner and can only cost a reader time. With no
distribution in progress and a fix of a few minutes, "urgent" overstates it. The
finding is real; should-fix is the honest level.

### Claim 2: the repository's entire legal record still says the logos are shipped

**Verdict: Partly. Corrected severity: should-fix, same finding as claim 1.**

Evidence for the part that holds. All three documents still assert it, and the
provenance wording is the worst of the three because it is present tense and
claims verification: `docs/DATA-PROVENANCE.md:208` reads "What the repository
ships today, verified by listing the files", followed by the thirty logos at
`:210` to `:213` and the wordmark at `:214`. `SECURITY.md:215` to `:219` carries
the same statement as gate item 6. `docs/DATA-PROVENANCE.md:153` still records
U7, the origin of the logos, as an open question. Section 5 still lists "Ship
without the marks" at `:239` as a future option and closes at `:248` with
"Whatever is chosen, record it here with the date and the reasoning"; no dated
decision appears anywhere in that file, and searching it for `2026-11-18` returns
only the write date and a hash measurement date. So the dated record the document
asks of itself is genuinely absent.

Evidence for the parts that break. Two supporting assertions fail. First, the
claim that `SECURITY.md:7` to `:9` is "now false" does not hold: the sentence is
"Everything below was checked against the tree at the commit that added this
file", which is time scoped to `983c432` and is still literally true. The
document loses currency, not accuracy, on its own terms. Second, "README.md:174
to :178 is the only correct document" is wrong.
`docs/PROJECT_STRUCTURE.md:143` reads "assets/app-mark.svg the app icon. No
league or club artwork ships here", which is both correct and explicit, and the
main tree's `Back-End/README.md` no longer carries the `/assets/team_logos/`
example response that the stale worktree copies still show. Two documents were
updated, not one.

Citations corrected. `SECURITY.md:235` does not exist; the file is 232 lines, and
the trademark text is at `:215` to `:219`. The fix note's "SECURITY.md:230 to
:235" points at the breach notification paragraph instead. The provenance range
is `:208` to `:214`, not `:209` to `:213`, which as written omits the wordmark
bullet.

### Claim 3: SECURITY.md risk 2 presents a closed risk as open and names a finished gate

**Verdict: Partly. Corrected severity: nice-to-fix.**

Evidence for the part that holds. Both quoted statements are now false.
`Back-End/config/requirements.txt:15` to `:20` is six `==` pins (Flask 3.1.3,
flask-cors 6.0.5, pandas 3.0.5, numpy 2.5.3, scikit-learn 1.9.0, waitress
3.0.2), with a header at `:9` to `:10` recording a clean environment install and
a suite run. `scripts/install_dependencies.bat:5` to `:10` is an explicit comment
that "There is deliberately NO fallback that installs unpinned package names",
and `:31` to `:40` stops with an error when the requirements file is absent. I
confirmed the staleness is real rather than a misreading by checking the file as
it stood when `SECURITY.md` was written: `git show` of
`983c432:Back-End/config/requirements.txt` is open floors with a closing note
saying pinning was "deliberately NOT changed in this batch", and `git show` of
`983c432:scripts/install_dependencies.bat` does contain the unconstrained
`pip install flask flask-cors pandas numpy scikit-learn pytest` at its line 35.
The pin commit is `27584fc`, which lands after `983c432`, so risk 2 was accurate
when written and was simply not revisited.

Evidence for the part that breaks. "Only the absence of hashes survives" is an
overstatement, and it overstates in the direction of declaring the risk closed.
`git ls-files` finds no Python lockfile or constraints file anywhere, so only the
six direct dependencies are pinned and every transitive dependency of Flask and
pandas still floats. Risk 2's own headline consequence, that "two installs a
month apart resolve to different trees", therefore remains partly true. Gate item
2, which is at `SECURITY.md:200` to `:203` and not at `:218` as cited, asks for
three things: exact versions, hashes, and a `pip-audit` plus `npm audit` step in
CI. The first is done; the second is not; the third is not, and searching
`.github/` finds no audit step in the one workflow file. So the gate is partly
done, not "already done". Risk 1 in the same file is the right model for the
rewrite, as the claim says. Severity drops to nice-to-fix: this is a stale
paragraph in a document, it misdescribes two files and costs a reader some wasted
effort, and it blocks no distribution that is actually in flight.

### Claim 4: the win-loss record never renders for a real user

**Verdict: Confirmed. Corrected severity: should-fix.**

Evidence. `Front-End/src/components/ProbabilitySplitBar.js:108` to `:111` is
`const recordOf = (side) => { const r = matchup[side] && matchup[side].record;
return typeof r === 'string' && r.trim() !== '' ? r.trim() : null; }`, gated at
`:128` and `:148` to render the "N-N this season" line. I drove the real endpoint
through the Flask test client rather than trusting the claim: `POST /api/predict`
with `{"homeTeam": "lal", "awayTeam": "bos"}` returns 200 with
`matchup.home.record == {'l': 6, 'w': 17}` of type `dict` and
`matchup.away.record == {'l': 9, 'w': 15}`. The source of the shape is
`Back-End/nba/features/state_store.py:499`, `"record": {"w": wins, "l": losses}`,
carried into the display block at `:774` and read straight through by
`Back-End/api/app.py:1100`, `"record": raw.get("record")`.

I tried three ways to break it. First, a normalizer between the fetch and the
component: there is none. `Front-End/src/App.js:294` passes the raw response as
`prediction={data}`, and no reader in `Front-End/src/lib/` touches `record` on a
matchup side. Second, test coverage that would have caught it: searching
`Front-End/src/components/__tests__/ProbabilitySplitBar.test.js` for `record`
returns nothing at all, and the only occurrences of "this season" anywhere under
`Front-End/src` are the two component lines themselves. The fixture is wrong in
the same direction, `Front-End/src/lib/samplePrediction.js:24` and `:29` being
`record: '15-6'` and `record: '13-8'`, under a header at `:5` to `:6` that says
"Keep the field names identical to the server's: that is the whole point of
having it". The backend's own tests encode the dict shape at
`Back-End/tests/test_bundle_format.py:150` and
`Back-End/tests/test_serving_state.py:29`, so the two halves of the suite
disagree about the contract and both pass. Third, whether this is genuinely new:
`git grep "this season" 4be4a16` over `Front-End/src` exits 1, and `git log -S`
on `recordOf` in the component returns only `937ed0f`, which is between the
rounds. So it is a real regression in the sense that matters, newly added code
that has never worked.

Severity. Should-fix rather than urgent: it fails silently and the surrounding
layout degrades cleanly, so nothing breaks for a user who never knew the line was
meant to be there. The secondary point about `Front-End/src/lib/predictionFields.js:7`
and `Front-End/src/lib/trackRecord.js:7` is fairly made. Both files do say in
their headers that the server spellings are unsettled and that every reader
should accept plausible spellings, which is a design that lets the front end stay
self consistent and wrong, and this defect is an instance of exactly that.

### Claim 5: CI builds the only front-end artifact with localhost compiled into it

**Verdict: Partly. Corrected severity: nice-to-fix.**

Evidence for the mechanism, which holds. `.github/workflows/ci.yml:167` to `:169`
is the frontend job's final step, `run: npm run build`, with no `env:` block
anywhere in the job. `Front-End/src/hooks/usePrediction.js:3` and
`Front-End/src/hooks/useModelInfo.js:5` are both
`process.env.REACT_APP_API_URL || 'http://localhost:5000'`. No `.env`,
`.env.production` or `.env.example` exists under `Front-End/`. Searching
`Front-End/build/static/js/main.6a7b381d.js` for the literal matches twice, so
the inlining is real and the reviewer's evidence reproduces.

Evidence that breaks the consequence. The claim's title and its stated escalation
over round 1 both fail. Nothing is produced. Searching `.github/` for
`upload-artifact`, `upload-pages`, `deploy`, `gh-pages`, `netlify` and `vercel`
exits 1; `ci.yml` is the only workflow file; `git check-ignore -v` on
`Front-End/build` resolves to `.gitignore:52`, and `git ls-files Front-End/build`
is empty. The build output is written into the runner workspace and discarded
with the runner, and it is retrievable by nobody. The step's own comment at
`:168` states its purpose, "With CI true, react-scripts build treats warnings as
errors", so it is a compile and lint gate, not a release step. Round 1's
mitigation was that there is no shipped bundle. That is exactly as true today as
it was then, so "that mitigation is now weaker" and "a standing, automated,
release-looking artifact" are both wrong, and the local `build/` the reviewer
searched is itself a review-time artifact of the same kind.

What survives, and at what level. The underlying gap is real and is already
stated correctly elsewhere in this report as a should-fix item: there is no
release configuration, no `.env.production`, and nothing that fails a build when
`REACT_APP_API_URL` is unset, so a first real deployment would ship a dead
origin. The proposed fix is sound and cheap, in particular the post-build search
that fails the job on a match. But framed as a CI defect, and as a change for the
worse since round 1, it is nice-to-fix. The mixed content point is also
conditional on a deployment that does not exist yet.
