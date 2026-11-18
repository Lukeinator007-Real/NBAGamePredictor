# Monetization and Store Readiness Review

Reviewer: 21-monetization-readiness. Commit 4be4a16 on main. Date 2026-11-17.
Lens: if this went in front of other people, or money changed hands, what stands in the way.

## Grade: 3.5/10

The serving architecture is the best commercial news in this repo and it is genuinely good: the
whole deployable payload is 72 KB of artifacts (measured below), a prediction costs 1.2 ms, and
steady-state memory is 170 MB, so hosting cost is close to the floor for an always-on web service.
That is worth real money saved and it is the part most hobby projects get wrong. Everything else
that separates a working local app from a sellable one is absent or actively broken. There is no
license file, and README.md:126 says "This project is for educational purposes", which is the
opposite of a commercial grant. The app ships the NBA wordmark and 30 team logos as static assets
(Front-End/public/assets/logo-nba.svg, Front-End/public/assets/team_logos/*.svg) with no recorded
license basis. The storefront surface is untouched Create React App: the browser tab says
"React App" (Front-End/public/index.html:28), the installable manifest is named "Create React App
Sample" (Front-End/public/manifest.json:3), and the icons are the default CRA React logo files.
The production bundle already on disk has http://localhost:5000 compiled into it, so deploying
what exists gives every visitor a dead app. The API has no auth, no rate limit, and
`CORS(app)` at Back-End/api/app.py:41 allows every origin, while GET /api/model hands out the
complete model (all nine coefficients, intercept and scaler, 1,879 bytes, verified by calling it)
to anyone, unauthenticated. Two trivially reachable unauthenticated inputs return HTTP 500 with a
Flask HTML error page. And the decisive one for a paid product: the data snapshot ends
2025-12-07, roughly eleven months before today, so the app cannot answer the question a paying
customer would actually ask, which is who wins tonight. It is not a 2 or 3 because nothing is
fraudulent or data-destroying, the honesty copy is a genuine commercial asset, and the deployment
path is short. It is not a 4 or 5 because none of the commercial scaffolding exists, the product
cannot serve a current game, and there is at least one hard third-party-IP blocker in the tree.

### What would raise this by 1 point
Each item is checkable in a later round:
1. A LICENSE file exists at the repo root, and README.md no longer says "educational purposes".
2. A docs/DATA_PROVENANCE.md names each file in Back-End/data/raw by its actual upstream source
   (dataset page URL, publisher, licence text as quoted from that page) and states explicitly
   whether commercial use is permitted.
3. Front-End/public/assets/logo-nba.svg and Front-End/public/assets/team_logos/*.svg are either
   removed and replaced with non-trademarked marks (for example the existing team colours from
   Front-End/src/lib/teamColors.js rendered as abbreviation chips), or accompanied by a written
   note recording the permission relied on.
4. Front-End/public/index.html `<title>` and `<meta name="description">`, and all three fields in
   Front-End/public/manifest.json, name this product; favicon.ico, logo192.png and logo512.png are
   no longer the 3,870 / 5,347 / 9,664 byte CRA defaults.
5. README.md:3, :11 and :115 to :117 describe the shipped logistic model and its measured holdout
   numbers, not "XGBoost classifier with 62%+ accuracy" on 5,882 games.
6. A documented build command sets REACT_APP_API_URL, and a grep for "localhost:5000" in
   Front-End/build/static/js returns nothing.

### What would raise this by 3 points
1. A refresh path that actually runs: Back-End/scripts/refresh_state.py gains the network fetch it
   describes as "later" at line 1, runs on a schedule, and /api/model reports a state_as_of within
   48 hours of the current date.
2. An API key or session check on /api/predict, a per-key request budget, and a CORS origin
   allowlist replacing the bare `CORS(app)` at Back-End/api/app.py:41.
3. /api/model no longer returns "coefficients", "scaler_mean" and "scaler_scale" to anonymous
   callers (Back-End/api/app.py:105), and Back-End/artifacts/*/metadata.json is either removed
   from git tracking or the repo is confirmed private.
4. A deploy artifact in the tree: a Dockerfile or Procfile, a serving-only requirements file that
   omits xgboost, matplotlib and seaborn, and a pinned production WSGI server (waitress is named
   in the Back-End/api/app.py:16 docstring but appears nowhere in
   Back-End/config/requirements.txt).
5. Every unhandled input returns the JSON error envelope `_err` produces, not Flask's HTML 500
   page. A test posts `{"gameDate": "not-a-date"}` and `{"overrides": {"homeUnavailable":
   ["abc"]}}` and asserts 400.
6. A terms page and a visible first-run notice carrying the no-betting-advice language that
   currently sits only at the bottom of a results screen (Front-End/src/App.js:115 to :116),
   plus a stated position on jurisdiction and age.
7. A CI workflow exists, and the leakage and parity suites do not silently skip in it (see the
   finding on conditional skips).

## What I looked at

Read in full: Back-End/api/app.py, Back-End/nba/api/bundle.py, Back-End/nba/paths.py,
Back-End/nba/features/state_store.py (serving rehydration), Back-End/nba/ingest/readers.py,
Back-End/scripts/refresh_state.py (header and watermark), Back-End/config/requirements.txt,
Back-End/artifacts/20260908T202607Z_c08071d/metadata.json, Front-End/package.json,
Front-End/src/hooks/usePrediction.js, Front-End/src/App.js,
Front-End/src/components/ModelHonestyPanel.js, Front-End/public/index.html,
Front-End/public/manifest.json, Front-End/public/robots.txt, README.md, START_HERE.md, and the
licensing and data-source passages of docs/ARCHITECTURE_PLAN.md and docs/REBUILD_NOTES.md.

Measured, not inferred:
- `du` on Back-End/data/raw (366 MB), data/processed (252 MB), data/interim (160 MB), and on each
  installed package in Back-End/.venv/Lib/site-packages (480 MB total).
- `ls -la` on all four Back-End/artifacts/<build_id>/ directories, byte by byte.
- `git check-ignore -v` on the three .pkl files of the current bundle.
- Ran the suite: `cd Back-End; .venv\Scripts\python.exe -m pytest tests/ -q` gives 31 passed.
- Loaded Back-End/data/interim/player_games.pkl read-only and measured 920,270 rows and 296.2 MB
  deep memory.
- Drove the Flask app through its own test client (no writes) to measure startup memory by stage,
  per-request latency, and the actual status codes for three inputs.

Deliberately not covered: model statistics and calibration, feature engineering correctness,
leakage, visual design, accessibility, and code organisation. Other reviewers hold those lenses.
I did not open Back-End/models/ComprehensiveGameWinnerModel.py or Back-End/data_pipeline/ beyond
confirming that nothing under Back-End/nba/ or Back-End/api/ imports xgboost, matplotlib or
seaborn.

### The deployment numbers, since the lens asks for them

Serving needs none of the 778 MB of data on disk. The entire payload is:

| File in Back-End/artifacts/20260908T202607Z_c08071d/ | Bytes |
| --- | --- |
| model.pkl | 1,353 |
| calibrator.pkl | 675 |
| team_state.pkl | 37,372 |
| feature_spec.json | 2,386 |
| metadata.json | 1,964 |
| metrics.json | 30,324 |
| total | 74,074 (72 KB) |

Plus 1,258 lines of Python across Back-End/api/app.py and the eleven modules it actually imports
(nba/api/*, nba/features/{assemble,spec,state,state_store}.py, nba/explain/*, nba/config.py,
nba/paths.py, nba/ids.py), measured with `wc -l`.

Measured runtime, driving the app in-process:

| Stage | Working set |
| --- | --- |
| bare interpreter | 15.0 MB |
| after importing api.app | 90.9 MB |
| after load_current() | 168.8 MB |
| after 50 predictions | 170.4 MB |

Mean latency over 50 posts to /api/predict: 1.2 ms. So one worker is capacity-adequate for any
plausible early traffic and the cost driver is idle memory, not compute. A 512 MB always-on
instance fits with headroom; 256 MB does not. On the usual small-instance platforms that is
roughly the five to ten dollars a month tier, and the static front-end is 3.1 MB and can sit on a
free CDN. Treat the dollar figure as an estimate from the measured 170 MB and 1.2 ms, not as a
quoted price.

Rebuilding, by contrast, needs the 366 MB of Back-End/data/raw plus room to write the 160 MB of
Back-End/data/interim, and loading player_games.pkl alone costs 296 MB of RAM. No measured wall
time or peak memory for a full rebuild is recorded anywhere in docs/REBUILD_NOTES.md or
docs/ARCHITECTURE_PLAN.md, so a rebuild host cannot be sized from the repo. The practical
conclusion is a clean split: rebuild on Luke's laptop, ship only the 72 KB bundle.

## Strengths

### Serving was designed so hosting is nearly free
- Where: Back-End/nba/api/bundle.py:16 to :35, Back-End/api/app.py:46 to :50,
  Back-End/nba/features/state_store.py:1 to :6
- What and why: the bundle loads once at process start and a request touches no file. The
  docstring at state_store.py:3 records that the old API re-read a 45.7 MB CSV per request. The
  measured result is 1.2 ms per prediction at 170 MB resident. This is the difference between a
  product that can run on a hobby instance and one that needs a paid box per concurrent user.
- Fix: nothing to fix. Protect it: do not add a per-request file read or a pandas read_csv to the
  request path.

### The deployable artifact is tiny and versioned, with an atomic pointer
- Where: Back-End/artifacts/CURRENT, Back-End/nba/api/bundle.py:63 to :68
- What and why: 72 KB total, four builds retained side by side, and promotion is one pointer file.
  Rollback is a pointer flip that deletes nothing. For a paid service that is a real operational
  asset: you can ship a new model and revert it in seconds.
- Fix: none. See the Urgent finding about those files not being in git.

### A fail-fast startup contract
- Where: Back-End/nba/api/bundle.py:36 to :46
- What and why: the process refuses to start if the model's feature count or the metadata feature
  names disagree with the live spec. For anything sold to other people, a service that will not
  boot wrong beats one that serves wrong quietly.
- Fix: none.

### The honesty posture is commercially valuable, not just ethical
- Where: Front-End/src/components/ModelHonestyPanel.js:5 to :10 and :41 to :47,
  Front-End/src/App.js:114 to :117, START_HERE.md:137 to :139
- What and why: the UI shows its own calibration, names the always-home baseline, says
  professional markets sit in the high 60s, and says "Nothing here is betting advice". In a
  category crowded with lock-of-the-day sellers, that is a differentiator and it reduces
  regulatory and chargeback exposure. It is also the only consumer-protection language in the
  product today.
- Fix: none to the copy. The gap is that it is a caption under a result rather than terms the user
  has seen before paying. Covered below.

### The read-only data guard protects the asset the model is built from
- Where: Back-End/nba/paths.py:26 to :60
- What and why: `assert_writable` refuses writes inside data/raw and data/processed, with
  resolved-parent containment rather than string prefixing. The 618 MB of source data is the only
  irreplaceable thing here, and the only thing a rebuild depends on.
- Fix: none.

## Urgent (fix now)

### The deployable bundle is gitignored, so there is nothing to deploy from a clone
- Where: .gitignore:11 (`*.pkl`), against Back-End/artifacts/20260908T202607Z_c08071d/model.pkl,
  calibrator.pkl and team_state.pkl. Confirmed with `git check-ignore -v`, which reports all three
  matched by that rule. `git ls-files` shows only feature_spec.json, metadata.json and
  metrics.json tracked under Back-End/artifacts/.
- What and why: a fresh clone on a server cannot start the API. Back-End/nba/api/bundle.py:22 to
  :30 opens model.pkl, calibrator.pkl and team_state.pkl unconditionally, and
  Back-End/nba/api/bundle.py:66 raises BundleError without artifacts/CURRENT. So the only two
  deploy paths are rebuilding from 366 MB of data the server does not have, or copying three
  pickles by hand out of band. Both are how a deploy silently ships a stale or mismatched model.
  The three files total 39,400 bytes, which is nothing.
- Fix: add a negated ignore rule so the bundle is tracked, for example `!Back-End/artifacts/**/*.pkl`
  after the `*.pkl` line, and commit the current build. If pickles in git are unwanted, replace the
  pickle format for these three with a committed JSON bundle: the model is nine coefficients, an
  intercept and a nine-element scaler, all of which already sit in metadata.json, and team_state is
  30 team records. Then a clone is a complete deployment.

### The production front-end bundle has localhost compiled into it
- Where: Front-End/src/hooks/usePrediction.js:3
  (`const API_URL = process.env.REACT_APP_API_URL || 'http://localhost:5000'`) and the built
  artifact Front-End/build/static/js/main.d63d66ee.js, where `grep -o "http://localhost:5000"`
  matches.
- What and why: Create React App inlines process.env at build time, so the fallback is frozen into
  the bundle. The 3.1 MB build currently sitting in Front-End/build is what anyone would upload. On
  a real domain every visitor gets a failed request, and from an https page the browser also blocks
  the http call as mixed content. The user sees the generic "Could not reach the prediction service.
  Is the backend running on port 5000?" from usePrediction.js:61, which is confusing advice for
  someone who paid for a hosted product.
- Fix: commit a Front-End/.env.production (or document the build command) that sets
  REACT_APP_API_URL to the deployed API origin, make the fallback a relative '/api' path so a
  same-origin reverse proxy works by default, and add a build-time check that fails if
  REACT_APP_API_URL is unset for a production build.

### NBA and team marks are shipped as assets with no recorded licence basis
- Where: Front-End/public/assets/logo-nba.svg (rendered at Front-End/src/App.js:50) and the 30
  files under Front-End/public/assets/team_logos/. The NBA file is the league wordmark; the team
  files are the official team logos (Front-End/public/assets/team_logos/lal.svg carries an Adobe
  Illustrator generator comment and the Lakers purple #542C81 and gold #FAB624).
- What and why: these are registered trademarks of the league and its clubs. Using them on a free
  personal page is one risk posture; using them on a paid product, or an app store listing, is a
  materially different one and is the single most likely cause of a takedown. There is no LICENSE
  file, no attribution, and no permission recorded anywhere in the repo. I cannot verify from the
  repo alone what rights exist, which is itself the problem: the record does not exist.
- Fix: for any paid or publicly listed release, remove both the wordmark and the team logos and
  render teams from Front-End/src/lib/teamColors.js plus the three-letter code, which the app
  already has. Keep a docs note saying why. If the marks are wanted, that is a question for a
  lawyer before launch, not after.

### The product cannot answer the question a paying user would ask
- Where: Back-End/artifacts/20260908T202607Z_c08071d/metadata.json, field `state_as_of`
  ("2025-12-07 15:00:00"), surfaced to the client at Back-End/api/app.py:184 and :228 and shown in
  the UI at Front-End/src/components/ModelHonestyPanel.js:68. Back-End/scripts/refresh_state.py:1
  describes itself as "the seam, built now; the network fetch, later".
- What and why: today is 2026-11-17, so every prediction is built from team state roughly eleven
  months stale, across a full offseason of trades, drafts and signings. The app will still return
  200 and a confident-looking probability for a game tonight. I verified it returns 200 for
  `gameDate: "2030-01-01"`. For a free demo that is a caveat. For anything sold it is the product
  not working, and it is a claim the UI's framing ("Calibrated win probability",
  Front-End/src/App.js:56) does not support at that staleness. REBUILD_NOTES already lists the
  missing refresh; what is new here is that it is the binding commercial blocker, ahead of every
  modelling gap, and that nothing in the serving path refuses to answer when the state is this old.
- Fix: two parts. Short term, add a staleness gate in Back-End/api/app.py: if
  `game_date - state_as_of` exceeds a threshold (a single season boundary is the natural one),
  return a 422 through `_err` or force confidence_tier to "coin_flip" and replace the probability
  with an explicit refusal, so the app cannot sell a stale number. Long term, implement the fetch
  in refresh_state.py and run it on a schedule, which the delta overlay in
  Back-End/nba/ingest/readers.py:60 to :76 is already built to accept.

### The complete model is given away on an unauthenticated endpoint
- Where: Back-End/api/app.py:97 to :119, specifically `"coefficients": b.meta["coefficients"]` at
  :105. I called it: 200, 1,879 bytes, coefficients present. The same values are also committed in
  Back-End/artifacts/20260908T202607Z_c08071d/metadata.json, which `git ls-files` shows is tracked,
  and the repo has a GitHub remote configured.
- What and why: the model is a nine-feature logistic regression. metadata.json holds every
  coefficient, the intercept and the full scaler mean and scale. Anyone who fetches /api/model and
  reads the public Back-End/nba/features/spec.py can reproduce the predictor exactly, in about
  twenty lines, with no data and no training. If the plan is to charge for predictions, the thing
  being charged for is currently a free download. Note this cuts both ways: it is also why serving
  could be made almost free (see Improvements).
- Fix: decide whether the model is open or the product. If the product: strip "coefficients",
  "scaler_mean" and "scaler_scale" from the /api/model response, keep the metrics and feature names
  (which are the honesty payload and should stay public), and stop tracking metadata.json in git or
  make the repo private. If open: say so deliberately in a LICENSE and sell the hosting,
  refresh and interface instead, which is a defensible model but needs to be a choice.

### Two unauthenticated inputs return an HTML 500
- Where: Back-End/api/app.py:189 opens the try block and :200 catches only `FeatureUnavailable`.
  Inside it, :190 calls `state_from_dict(..., forced_out=out_home)` which runs
  `set(int(x) for x in forced_out)` at Back-End/nba/features/state_store.py:115, and :193 calls
  `pd.Timestamp(data["gameDate"])`.
- What and why: verified against the app. Posting `{"homeTeam":"lal","awayTeam":"bos",
  "gameDate":"not-a-date"}` returns 500 with Flask's HTML error page; so does
  `{"overrides":{"homeUnavailable":["abc"]}}` (ValueError: invalid literal for int()). Two
  consequences for a multi-user deployment. First, the front-end's
  `const body = await res.json()` at Front-End/src/hooks/usePrediction.js:52 throws on HTML, so
  the user gets the misleading "Is the backend running on port 5000?" message instead of a real
  error. Second, the service has no error envelope guarantee, so any API customer integrating
  against it cannot parse failures, and unhandled tracebacks are where stack traces leak into logs
  and, if debug ever gets flipped on, into responses.
- Fix: broaden the except at Back-End/api/app.py:200 to also catch `(ValueError, TypeError, KeyError)`
  and return `_err("BadRequest", ...)` with 400, validate `gameDate` and the two override arrays
  before line 189 (ints only, bounded length), and register a Flask `errorhandler(Exception)` that
  returns the same JSON envelope as `_err` with the request_id, so nothing can ever return HTML.

## Should fix

### No LICENSE, and the README grants the opposite of commercial rights
- Where: README.md:124 to :126 ("## License" / "This project is for educational purposes") and
  README.md:130. No LICENSE file appears in `git ls-files`.
- What and why: with no licence, nobody else can legally use, host or contribute to the code, and
  the "educational purposes" line is a public statement at odds with charging for it. An app store
  or marketplace listing will ask for a licence and a privacy policy and neither exists.
- Fix: add a LICENSE at the root (a permissive one if openness is fine, a proprietary "all rights
  reserved" notice if not), delete the "educational purposes" line, and add a short privacy
  statement. The app collects nothing today, which makes that statement easy and worth saying.

### The README markets the old broken model's numbers
- Where: README.md:3 ("using XGBoost classification"), README.md:11 ("XGBoost classifier with
  62%+ accuracy"), README.md:106 to :111 (train via Back-End/models/ComprehensiveGameWinnerModel.py),
  README.md:115 to :117 ("Accuracy: ~62% on test set", "Training Data: 5,882 games"). The shipped
  model is `logistic_l2_C0.05+platt` over 30,017 games
  (Back-End/artifacts/20260908T202607Z_c08071d/metadata.json), and the holdout accuracy is 0.6609.
- What and why: the README is the first thing a prospective user, buyer or collaborator reads, and
  it describes a system this commit replaced, including its headline accuracy number, which came
  from the test-set-selected pipeline the rebuild removed. That is a product claim the code does
  not support. It also tells a reader to run a training script that is no longer the training
  path, which is how a deploy ends up serving the wrong artifact.
- Fix: rewrite README.md sections "Features", "Model Training" and "Model Performance" against
  metadata.json and metrics.json, pointing at `python -m nba.train.run_training`. Keep the
  always-home and raw-Elo baselines next to the accuracy figure, as the UI already does at
  Front-End/src/components/ModelHonestyPanel.js:41 to :47.

### The storefront surface is untouched Create React App
- Where: Front-End/public/index.html:28 (`<title>React App</title>`), :8 to :11
  (`content="Web site created using create-react-app"`), Front-End/public/manifest.json:2 to :3
  ("short_name": "React App", "name": "Create React App Sample"), and the default icon files
  Front-End/public/favicon.ico (3,870 bytes), logo192.png (5,347) and logo512.png (9,664).
  Front-End/src/logo.svg is tracked and referenced by nothing (`grep -rn "logo.svg" Front-End/src`
  returns no hit). Front-End/package.json:2 names the package "main".
- What and why: this is everything a user sees before the app loads and everything a store listing,
  a browser tab, a bookmark, a shared link preview and an installed PWA icon pull from. "Create
  React App Sample" with a React logo reads as abandoned scaffolding and will cost conversions and
  trust more than any modelling improvement will gain. Shared links have no title, description or
  image.
- Fix: set the title, description, theme colour, manifest name, short_name and start_url; produce
  real icons at 192 and 512; add Open Graph and Twitter card tags to index.html; rename the
  package in Front-End/package.json; delete Front-End/src/logo.svg.

### No auth, no rate limit, and CORS open to every origin
- Where: Back-End/api/app.py:41 (`CORS(app)` with no arguments) and the four route decorators at
  :87, :97, :121 and :163. Nothing in Back-End/config/requirements.txt provides a limiter.
- What and why: `CORS(app)` emits `Access-Control-Allow-Origin: *`, so any website can embed this
  API and resell it from the browser, with your hosting paying for it. There is no per-caller
  identity, so there is no way to meter, price, revoke or even count usage, and no way to tell a
  paying user from a scraper. With 30 teams the full serving state is enumerable in 870 requests
  against /api/predict, which at 1.2 ms each is about a second of your CPU. One global bundle with
  no per-user state is otherwise fine and should stay that way: nothing here needs per-user
  storage, which keeps the multi-user story cheap.
- Fix: replace `CORS(app)` with an explicit origin allowlist (`CORS(app, origins=[...])`) read
  from an env var, add an API key check on /api/predict with the key checked before any work, and
  put a limiter in front (flask-limiter in-process is adequate at this scale; a reverse proxy rule
  is adequate too). Add waitress or gunicorn to a serving requirements file.

### The documented production server is not an installable dependency
- Where: Back-End/api/app.py:16 to :18 documents
  `waitress-serve --port=5000 api.app:app` as the production command. `grep -ci "waitress\|gunicorn"
  Back-End/config/requirements.txt` returns 0. Back-End/api/app.py:323 runs `app.run(host="127.0.0.1",
  port=5000)`, the Flask development server bound to loopback, and scripts/start_backend.bat is
  what the README points at.
- What and why: the one documented way to run this for other people cannot be set up from the
  declared dependencies, and the path that does work is a dev server that binds to localhost only
  and is explicitly not for production use. There is no Dockerfile, Procfile, or any other deploy
  descriptor in the tree (`find` for yml and yaml returns nothing, and there is no .github
  directory), so nothing records how this is meant to be hosted.
- Fix: add Back-End/config/requirements-serve.txt pinning flask, flask-cors, numpy, pandas,
  scikit-learn and waitress (or gunicorn for a Linux host), and a Dockerfile or Procfile that runs
  it. Bind to 0.0.0.0 behind a proxy, not in app.run.

### The leakage and parity suites skip silently when data is absent
- Where: Back-End/tests/test_no_leakage.py:13 to :14 skips the whole module without
  data/interim/team_games.pkl; Back-End/tests/test_train_serve_parity.py:19 to :23 and :65, :97,
  :116, :131 skip on missing interim or artifacts; Back-End/tests/test_ids.py:76 to :78 skips the
  ground-truth tests without data/raw/Games.csv.
- What and why: 31 tests pass on Luke's machine because all three data trees are present. On a CI
  runner or a deploy box, which by design has none of the 778 MB, the five leakage tests, the five
  parity tests and the file ground-truth tests all skip, and the suite still reports success. The
  parity test is the specific regression guard against the bug class that broke the original app.
  A green build that proves nothing is worse for a product you charge for than no build at all.
- Fix: split the suite into a data-free tier that must run everywhere and a data-backed tier, make
  the data-backed tier fail rather than skip when a `REQUIRE_DATA` env var is set, and run that
  tier wherever the data lives (a scheduled job on Luke's machine, or a CI runner with a small
  committed fixture). Add a CI workflow that runs the data-free tier plus the front-end build.

## Nice to fix

### The serving image carries 92.5 MB of dependencies it never imports
- Where: Back-End/config/requirements.txt:6 to :8 lists xgboost, matplotlib and seaborn.
  `grep -rn "import xgboost\|import matplotlib\|import seaborn"` across Back-End/nba, Back-End/api
  and Back-End/scripts returns nothing; the only consumer is
  Back-End/models/ComprehensiveGameWinnerModel.py, the superseded trainer. Measured in
  Back-End/.venv/Lib/site-packages: xgboost 57 MB, matplotlib 33 MB, seaborn 2.5 MB, against 480 MB
  for the whole tree.
- What and why: about a fifth of the dependency weight is dead at serving time. It inflates image
  size, cold start and build minutes on every deploy, and xgboost in particular drags in native
  binaries. Not expensive at this scale, but it is free to remove.
- Fix: a serving-only requirements file as described above; keep the full list as
  requirements-dev.txt for the trainer.

### robots.txt invites indexing of a page carrying league trademarks
- Where: Front-End/public/robots.txt:3 (`Disallow:` with an empty value, which allows everything)
- What and why: the CRA default. Combined with the NBA wordmark and 30 team logos, the first
  deployed version is fully crawlable and will be indexed with those marks on it. That raises the
  visibility of the trademark exposure above while there is still no licence record.
- Fix: until the branding question is settled, `Disallow: /`. After it is settled, allow indexing
  and add a sitemap.

### get_bundle has no lock, so a cold start under concurrency can load twice
- Where: Back-End/api/app.py:46 to :50
- What and why: two simultaneous first requests can both see `BUNDLE is None` and both call
  `load_current()`. The bundle is 72 KB so the waste is trivial, but the unpickle pulled working
  set from 90.9 MB to 168.8 MB in my measurement, mostly lazy sklearn and scipy imports, so a
  doubled cold start is a visible memory and latency spike on a small instance. Inferred from
  reading the code; I did not reproduce the race.
- Fix: load the bundle at import time (the `__main__` block at :316 already does) or guard
  get_bundle with a `threading.Lock`.

### No telemetry, so there is nothing to price or optimise against
- Where: no analytics anywhere in Front-End/src; Back-End/api/app.py has no request logging, only
  the per-error `request_id` minted at Back-End/api/app.py:53.
- What and why: you cannot tell how many people used it, which matchups they picked, where they
  dropped off, or whether anyone opened the honesty tab. Every pricing and roadmap decision would
  be a guess. This is also the cheapest thing on the list to add and the one with the best return
  before a paid launch.
- Fix: log method, path, status, latency and a hashed caller id per request, server side, with no
  personal data. If any client-side analytics is added, do it privacy-first and say so in the
  privacy statement.

## Improvements to existing systems

### Serving could drop to a few megabytes and run as a static site plus a 20-line function
- Where: Back-End/artifacts/20260908T202607Z_c08071d/metadata.json already contains
  `coefficients` (nine), `intercept`, `scaler_mean` and `scaler_scale`;
  Back-End/nba/explain/contributions.py computes exact additive log-odds from those same numbers;
  Back-End/nba/features/assemble.py:25 onward is pure arithmetic over two TeamState objects.
- What and why: scikit-learn (45 MB) and scipy (116 MB) exist in the serving image only to
  unpickle a nine-coefficient logistic regression and a Platt calibrator. Pandas (69 MB) is used in
  the request path for Timestamp parsing and comparison (Back-End/api/app.py:192 to :193,
  Back-End/nba/features/state_store.py:129, Back-End/nba/features/assemble.py:30 to :31). Replacing
  the pickles with the JSON that already exists, and pandas Timestamps with datetime, would take
  the serving image from roughly 390 MB of dependencies to flask plus numpy, and the 170 MB
  resident set well under 60 MB. At that point the API fits comfortably in a serverless function
  and the hosting bill goes to roughly zero. The 1.2 ms compute cost means cold start, not CPU,
  becomes the only consideration.
- Fix: in Back-End/nba/api/bundle.py, add a JSON bundle loader that builds the scaler and the
  logistic from metadata.json and the Platt parameters (which need exporting to JSON too), keep the
  existing feature-count and feature-name startup checks, and keep the pickle loader for the
  training path. Replace pandas Timestamps in the serving path with datetime. Add a test asserting
  the JSON path and the pickle path return identical probabilities on a fixed set of matchups, in
  the same style as Back-End/tests/test_train_serve_parity.py.

### Make the honesty copy into terms the buyer sees before paying
- Where: Front-End/src/App.js:114 to :117 (a caption under a result),
  Front-End/src/components/ModelHonestyPanel.js (tab index 2, reached only after a prediction),
  START_HERE.md:137 to :139
- What and why: the "Nothing here is betting advice" line is the product's main regulatory shield
  and today it sits below the fold of a tab a user may never open. Selling sports win probabilities
  is adjacent to a heavily regulated category, and the exposure varies by jurisdiction and by how
  the product is described. I am not qualified to say where the line falls and the repo cannot tell
  me, but the mitigation is the same either way: make the disclaimer unmissable, pre-purchase and
  durable, and never present output as a betting recommendation, a pick, an edge against a line or
  a unit size. The current copy at Front-End/src/components/ModelHonestyPanel.js:41 to :47 already
  gets the tone right.
- Fix: a terms and limitations page linked from the header, a one-time acknowledgement on first
  visit, the disclaimer in the footer of every view rather than only the results view, and a stated
  position on jurisdictions and minimum age. Keep the word "probability" and avoid "pick",
  "lock", "edge" and "value" in all marketing copy. Have a lawyer read the terms before money
  changes hands; do not rely on this review for that.

### Pin the front-end toolchain before it becomes a release blocker
- Where: Front-End/package.json:13 (`react-scripts: 5.0.1`) with React 19 at :11 and MUI 7 at :8,
  all on caret ranges
- What and why: react-scripts 5.0.1 is the last CRA release and CRA is no longer maintained. Caret
  ranges on React, MUI and axios mean a future `npm install` can produce a build that differs from
  the one tested. For a product with paying users, a release you cannot reproduce is an outage
  waiting to happen. Front-End/package-lock.json is tracked, which is the thing that saves you
  today, so the fix is mostly discipline.
- Fix: use `npm ci` in every build so the lockfile is authoritative, and plan a migration to Vite
  before a paid launch (it also fixes the build-time env problem in the Urgent section, since Vite
  surfaces missing env vars more clearly).

## New things to add

### A deploy descriptor and a one-command release
- What and why: there is no Dockerfile, Procfile, compose file or CI workflow anywhere in the tree.
  Every deploy would be hand-assembled, which is the most reliable way to ship a stale bundle or a
  front-end pointing at localhost. This is the gating item between "works on Luke's laptop" and
  "other people can use it".
- Fix: a Dockerfile for the API using the serving-only requirements and waitress or gunicorn, a
  build step for the front-end that requires REACT_APP_API_URL, and a single script that builds
  both, runs the data-free tests, and prints the build_id being shipped so the deployed model is
  always identifiable.

### A written data provenance and licence record
- What and why: nothing in the repo names the upstream source of the fifteen CSVs in
  Back-End/data/raw. The filenames split into two families: Games.csv, TeamStatistics.csv and
  PlayerStatistics.csv with camelCase NBA-style columns (gameId, gameDateTimeEst, hometeamCity,
  personId), and Advanced.csv, "Per 100 Poss.csv", "Team Abbrev.csv", "Player Totals.csv",
  "Player Play By Play.csv" and similar, whose names match Basketball-Reference table names. I am
  inferring, not observing, that these came from third-party dataset redistributions rather than
  from a first-party licensed feed, because the repo contains no download script, no API client
  and no source note. The project itself flags the gap:
  docs/ARCHITECTURE_PLAN.md:459 states that the refresh feed's licence terms, update cadence and
  maintainer reliability "are all unverified from here and need a human to read the dataset pages
  in a browser", and docs/ARCHITECTURE_PLAN.md:71 records that Basketball-Reference's robots.txt
  sets a crawl delay and disallows the per-game pages. Note the model does not depend on the
  Basketball-Reference family at all (Back-End/nba/features/player_index.py:3 and
  docs/ARCHITECTURE_PLAN.md:46), which means the licensing surface can be narrowed a lot by
  deleting what is unused. Whether any of this permits commercial use is a question I cannot
  answer from the repo and neither should anyone else.
- Fix: before any paid or public release, a human opens each dataset page, records the publisher,
  URL, licence and commercial-use terms in docs/DATA_PROVENANCE.md, and quotes the licence text
  verbatim. Then narrow the dependency: Back-End/nba/ingest/readers.py reads only Games.csv,
  TeamStatistics.csv and PlayerStatistics.csv, so establish the terms on those three first and
  consider whether the other twelve files need to be in the project at all. If the terms do not
  permit commercial use, the options are a licensed commercial feed, a first-party collection
  method whose terms do permit it, or keeping the product free.

### A minimum sellable version, concretely
- What and why: the lens asks what a minimum sellable version would include. Based on what is and
  is not in this tree, it is this list and not more:
  1. A current data refresh running on a schedule, so state_as_of is within a couple of days
     (Back-End/scripts/refresh_state.py:1 fetch, plus the staleness gate in the Urgent section).
  2. Today's and tomorrow's scheduled games presented as a list the user picks from, rather than
     two team dropdowns (Front-End/src/components/TeamPicker.js). Nothing in the current product
     tells a user which games are actually being played, which is the first thing they want.
  3. The branding, licence and provenance items above resolved.
  4. API key plus rate limit plus CORS allowlist, so usage can be metered.
  5. A terms and limitations page the user sees before paying.
  6. Server-side request logging, so there is something to price against.
  7. A deploy descriptor and a green data-free CI run.
  Payments are the easy part and come last. Explicitly not required for a first sale: a probability
  interval, playoff coverage, or the Elo and shrinkage sweeps that REBUILD_NOTES lists. Those are
  quality, and the blockers above are existence.
- Fix: treat the seven items as the launch checklist. Items 1 and 2 are the product; 3 through 7
  are the wrapper.

### A free tier that is honest about what the paid tier adds
- What and why: the product's strongest asset is that it tells the truth about its own accuracy
  (0.6609 against an always-home 0.5530). That caps what can be claimed, and therefore what can be
  charged, which is fine if the pitch is right. The defensible paid offering is not accuracy, it is
  the explanation layer (Back-End/nba/explain/contributions.py, exact additive log-odds, surfaced
  at Back-End/api/app.py:276 to :291) and the mark-players-out counterfactual
  (Front-End/src/App.js:26 to :36, Back-End/api/app.py:185 to :187), neither of which is common in
  free predictors. Since the model itself is nine numbers that cannot be meaningfully hidden, the
  thing to sell is the current data, the interface and the reasoning, not the coefficients.
- Fix: free tier gives the probability and the headline factor; paid tier gives the full factor
  breakdown, the player impact table and the availability counterfactual. That maps exactly onto
  the three existing tabs in Front-End/src/App.js:105 to :109, so it is a gating change rather than
  a new feature.

## Notes for the next review

- The six commercial blockers to re-test, in order: tracked bundle, no localhost in the built
  bundle, trademarks and licence resolved, staleness gate or live refresh, auth plus rate limit
  plus CORS allowlist, and a deploy descriptor plus CI.
- My numbers to re-measure if the serving path changes: 72 KB bundle (six files), 1,258 serving
  lines, 170 MB steady working set, 1.2 ms per prediction, 480 MB site-packages of which 92.5 MB is
  never imported. If the JSON-bundle improvement lands, the working set should drop below 60 MB and
  that is the check.
- Two inferences I flagged as inferences rather than observations, for whoever picks this up: the
  upstream origin of the fifteen raw CSVs, and the get_bundle race. Both need confirming by someone
  with the relevant access (a browser for the first, a load test for the second).
- I did not assess whether any specific jurisdiction treats paid sports win probabilities as a
  regulated activity. I flagged the exposure and the mitigation; the legal question stays open and
  should not be closed by a code review.
- One thing I deliberately did not raise as urgent, because it belongs to the statistics lens: the
  API accepts any future gameDate and returns a full prediction (I confirmed 200 for 2030-01-01)
  using December 2025 rest days from the stored state. If the staleness gate above is built, build
  it to cover forward dates too.

## Independent verification

An independent skeptic re-checked each urgent claim above against the code and, where possible, by
running it. Method: `git ls-files` and `git check-ignore -v` for tracking questions, direct reads of
the cited lines, and the Flask test client against the real bundle (read only, nothing written to
`data/` or `artifacts/`). A fresh clone was simulated by extracting `git archive HEAD
Back-End/artifacts` into a scratch directory and pointing `nba.paths.ARTIFACTS` at it.

### Claim 1: the deployable bundle is gitignored, so a clone cannot start the API

Verdict: Confirmed (with one mechanism correction). Corrected severity: should-fix.

`git check-ignore -v` returns `.gitignore:11:*.pkl` for `model.pkl`, `calibrator.pkl` and
`team_state.pkl` in `Back-End/artifacts/20260908T202607Z_c08071d/`, and `git ls-files
Back-End/artifacts/` returns only `feature_spec.json`, `metadata.json`, `metrics.json` per build
plus `CURRENT`. I extracted exactly those tracked files into a scratch directory, set
`nba.paths.ARTIFACTS` to it and called `load_current()`: it raised
`FileNotFoundError ... model.pkl`, and `GET /api/health` and `POST /api/predict` both returned
`500 text/html`.

Correction to the claim: `Back-End/artifacts/CURRENT` IS tracked, so `bundle.py:66` does not fire.
The real failure is the unconditional `open(d / "model.pkl")` at `Back-End/nba/api/bundle.py:23`,
and because it is a `FileNotFoundError` rather than a `BundleError`, the `except BundleError` at
`Back-End/api/app.py:91` does not catch it, so a clone's `/api/health` serves an HTML 500 instead
of the `ModelNotLoaded` 503 envelope that was clearly intended. That is a stronger finding than the
one made, and it belongs in the fix: catch `OSError` alongside `BundleError`, or validate all five
files inside `StateBundle.__init__` and raise `BundleError`.

Why not urgent: nothing is deployed, no user is receiving a wrong answer, and the owner's own
machine has the pickles on disk. The part that is genuinely a false claim is documentation:
`START_HERE.md:28` says "the model is already trained and the artifact bundle is committed under
`Back-End/artifacts/`", which the tracking state contradicts. The proposed JSON export is feasible
for the model (`metadata.json` carries all nine `coefficients`, the `intercept`, `scaler_mean` and
`scaler_scale`) but note it does NOT cover `calibrator.pkl` (the Platt stage) or `team_state.pkl`,
so a JSON-only bundle needs two more exporters, not just the nine coefficients.

### Claim 2: the production front-end bundle has localhost compiled into it

Verdict: Partly. Corrected severity: should-fix (before any deploy), nice-to-fix today.

`Front-End/src/hooks/usePrediction.js:3` is exactly as quoted, no `.env`, `.env.production` or
`.env.example` exists in `Front-End/`, and no tracked file or doc mentions `REACT_APP_API_URL`
(only other reviews in `docs/reviews/` do). So the code defect is real: any production build made
today inlines `http://localhost:5000`.

Overstated in two ways. First, there is no shipped bundle: `.gitignore:43` is `build/`, and
`git ls-files Front-End/build` returns nothing, so the repo ships no artifact at all. The
`Front-End/build/` directory on this machine is dated today at 21:53, that is, it was produced
during this review round, not by a release. Second, `build/` is 3.09 MB only because 2.37 MB of it
is `main.d63d66ee.js.map`; the actual script is 486 KB. The mixed-content reasoning is correct, and
the misleading message is real but sits at `usePrediction.js:63`, not `:61` (`:61` is the
`AbortError` guard). Nobody is affected today because nothing is hosted, which is why this is a
pre-deploy blocker rather than a live defect.

### Claim 3: NBA and team marks shipped with no recorded licence basis

Verdict: Confirmed. Corrected severity: should-fix (it becomes urgent at the moment of a paid or
listed release, not before).

Verified: `ls LICENSE* COPYING*` finds nothing, `git ls-files | grep -i licen` finds nothing in the
project (only vendored licences inside `Back-End/.venv/`), and no project `.md` mentions trademark,
licence, logo provenance or attribution. `Front-End/src/App.js:50` renders `/assets/logo-nba.svg`,
and the 30 team files are not merely present but user-visible:
`Front-End/src/components/TeamPicker.js:22` renders `team.logo` at 100x100 from the paths in
`Front-End/src/data/team_info.json:6` onward. `lal.svg` does carry
`<!-- Generator: Adobe Illustrator 21.0.0 ... -->` with `#FAB624` and `#542C81`, consistent with an
official asset rather than a redraw; I am inferring provenance from the file contents, not from any
record, which is precisely the claim being made.

Two mitigating facts worth recording rather than treating as a defence: `Front-End/package.json:4`
is `"private": true`, and nothing is published or hosted, so today's exposure is a repository rather
than a distributed product. The fallback the claim proposes is real and cheap:
`Front-End/src/lib/teamColors.js` already resolves per-team colours from `team_info.json` with
neutral defaults at `:3` and `:4`.

### Claim 4: the product cannot answer the question a paying user would ask

Verdict: Partly. Corrected severity: should-fix.

Verified against the running app: `state_as_of` is `2025-12-07 15:00:00` in
`Back-End/artifacts/20260908T202607Z_c08071d/metadata.json`, `POST /api/predict` with `gameDate`
`2030-01-01` returns 200, and across 56 matchups built from the first eight team codes the
confidence tiers came out 35 `strong`, 12 `clear`, 8 `lean`, 1 `coin_flip`, with a maximum `p_home`
of 0.9163 (den vs bkn). So "returns a confident probability" is fair, not rhetorical, and
`Back-End/api/app.py:189` to `:201` contains no staleness check: the only guard is the
`FeatureUnavailable` path, and `Back-End/nba/features/assemble.py:28` to `:31` only refuses state
dated AFTER tipoff, never state that is too old.

Narrower than claimed in two ways. First, the staleness is disclosed, not hidden: `app.py:304`
emits "Team state is as of 2025-12-07 15:00:00" and `app.py:302` "The model sees nothing from
today", and the UI surfaces both at `Front-End/src/components/ModelHonestyPanel.js:50` and the
`state as of` chip at `:64`. Second, the claim is explicitly conditional ("for anything sold"), and
nothing is sold, so this is a blocker for a future transaction rather than a live defect.

One finding that is newer and sharper than the claim as written: the probability is completely
invariant to `gameDate`. LAL vs BOS returned `p_home` 0.51 for the default date, for 2026-11-17 and
for 2030-01-01, identical to four decimals, because `rest_c` is read from the stored state at
`Back-End/nba/features/state_store.py:90` (a hardcoded 2.0) and is never recomputed from `gd`. The
API accepts and echoes `game_date` at `app.py:266` while that field changes nothing in the
prediction. An input that looks like it matters and does not is the better framing of this problem
than staleness alone.

### Claim 5: the complete model is given away on an unauthenticated endpoint

Verdict: Refuted as stated. Corrected severity: nice-to-fix (a strategy decision, not a hole).

I called `GET /api/model` and dumped the parsed body. The keys are exactly `build_id`, `model`,
`features`, `coefficients`, `train_window`, `state_as_of`, `holdout`, `baseline_raw_elo_logloss`,
`reliability`, `notes`. Programmatic check: `"intercept" in d` is False, `"scaler_mean" in d` is
False, `"scaler_scale" in d` is False. The claim's central evidence, "every coefficient, the
intercept and the full scaler mean and scale", is wrong: `Back-End/api/app.py:105` to `:118`
returns the nine coefficients only. Without the intercept and the per-feature standardisation, nine
raw coefficients do not reproduce a single probability.

"With no data and no training" is also wrong. Reproducing a prediction needs the nine feature
values, which live in `team_state.pkl`, which is untracked (see claim 1). `/api/teams` exposes
`elo`, `talent` and `record` only (`app.py:134` to `:137`), two of the nine inputs, and the Platt
stage is a separate pickle exposed nowhere. Separately, `app.py:323` binds `host="127.0.0.1"`, so
the "unauthenticated endpoint" is loopback only and not reachable from the internet in the only run
mode the docs give.

What survives is the narrower repository point:
`Back-End/artifacts/20260908T202607Z_c08071d/metadata.json` IS tracked (`git ls-files` confirms)
and it does contain `coefficients`, `intercept`, `scaler_mean` and `scaler_scale`, and
`git remote -v` shows a GitHub origin. I did not verify whether that remote is public, and I did not
query GitHub to find out. Decide the licence question by all means, but it is a commercial choice
about a published repo, not a leaking endpoint.

### Claim 6: two unauthenticated inputs return an HTML 500

Verdict: Confirmed. Corrected severity: should-fix.

Reproduced both against the real app with the Flask test client.
`{"homeTeam":"LAL","awayTeam":"BOS","gameDate":"not-a-date"}` returns
`500 text/html; charset=utf-8` with Flask's HTML page, raised as a pandas `DateParseError` from
`Back-End/api/app.py:193`.
`{"homeTeam":"LAL","awayTeam":"BOS","overrides":{"homeUnavailable":["abc"]}}` returns the same,
raised as `ValueError: invalid literal for int() with base 10: 'abc'` from
`Back-End/nba/features/state_store.py:115`. The `except FeatureUnavailable` at `app.py:200` catches
neither. The fix as proposed is correct, and it should also cover the `FileNotFoundError` from
claim 1, which escapes the same way.

Two limits on severity. It is not reachable through the product: `usePrediction.js:46` to `:50`
sends only `homeTeam`, `awayTeam` and `overrides`, never `gameDate`, and the override ids come from
`players[].person_id`, integers minted by the API itself (`app.py:238`). The server also binds
loopback (`app.py:323`). So the cost today is an unspecified failure contract for a future API
customer, not a user seeing a wrong error. I also tested a 15,000-element override array (`[1,2,3]`
repeated 5,000 times): it returned 200, so the unbounded-length concern is real but currently
benign.

### Summary of corrections

- Claims 1, 3 and 6 survive. None is urgent today under the definition in use (no wrong answer
  reaching a user, no data loss, no live exposure), but all three are real and should be fixed
  before anything is sold or hosted.
- Claims 2 and 4 are real defects described more dramatically than the facts support: there is no
  shipped front-end bundle, and the staleness is disclosed in both the API payload and the UI.
- Claim 5 does not hold on its stated evidence. `/api/model` returns no intercept and no scaler, and
  the serving state it would need is untracked.
- Two things found while refuting that the original review did not say: the clone failure surfaces
  as an uncaught `FileNotFoundError` rather than the intended 503 envelope, and the prediction is
  entirely invariant to `gameDate`.
