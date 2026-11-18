# Security and Privacy Review, NBA Game Predictor (commit e7412c2)

## Grade: 8/10 (round 1: 6.5)

The three gaps that held round 1 to 6.5 are closed, and I closed them by measurement rather
than by reading a commit message. `CORS(app)` is now a four origin loopback allowlist
(Back-End/api/app.py:152-159); a foreign origin preflight returns 200 with no
`Access-Control-Allow-Origin` header at all, and the follow up cross origin POST comes back
with no ACAO, so a page in another tab can no longer read the response. Round 1 named "five of
ten probe bodies return a Werkzeug HTML 500" as the cheapest regression metric for this round
and said it should be zero. I drove fifteen malformed bodies plus a wrong content type, a
malformed JSON body, a 200KB body, a 404, a 405 and a DELETE through `app.test_client()`:
zero HTML responses, zero uncaught exceptions, and typed codes throughout
(`BadRequest`, `UnknownTeam`, `PayloadTooLarge`, `NotFound`, `MethodNotAllowed`), from the
handlers at app.py:441-492. The documented command that overwrote a protected file is gone:
`scripts/train_model.bat` no longer exists and README.md:129 says so.

Two things went past what my round 1 "+3" list asked for, and both are real rather than
claimed. The serving bundle is pickle free for every build in the tree: the four
`REQUIRED_FILES` (Back-End/nba/api/bundle.py:26-27) are all JSON, all four are tracked for the
`CURRENT` build, and the two that carry model parameters carry a `payload_sha256` that the
reader verifies. I tested it: I copied the live bundle to my scratchpad, multiplied the `D_elo`
coefficient inside `model.json` by two without touching the checksum, and `StateBundle` refused
with `BundleError: ... model.json failed its checksum`. It fails closed, not open. And the
reconciliation path that round 1 flagged as "warned about, not refused" now refuses: tripling a
coefficient in `metadata.json` produced HTTP 503 `ModelIntegrity` with no probability in the
body (app.py:1211-1225), measured.

It is not higher than 8 for four reasons, one of which is a regression I am reporting below.
First, the project's own legal and posture documents now describe a tree that does not exist:
`LICENSE:42`, `docs/DATA-PROVENANCE.md:210` and `:214`, and `SECURITY.md:217` all assert that
the front end ships thirty NBA team logos and the league wordmark, and
`Front-End/public/assets/` contains exactly one file, `app-mark.svg`. Second, only two of the
seven files in a bundle carry an integrity block, and I measured two consequences: editing
`metrics.json` makes `/api/model` report accuracy 0.95 with no detection, and editing
`track_record.json` makes `/api/track-record` serve a fabricated realized record. Third,
`scripts/install_nodejs.ps1` is byte for byte unchanged: it still downloads an MSI with no
checksum and runs `msiexec` silently, still launched through `-ExecutionPolicy Bypass`, and
still pinned to Node v20.18.0, which is now further outside its security window than it was in
round 1. Fourth, the Python pins are exact but carry no hashes, nothing audits either tree, and
`Front-End/package-lock.json:17015` still pins `webpack-dev-server` 4.15.2.

It is not lower than 8 because the request path is now genuinely strong and the strong parts are
held by tests rather than by habit. There is still not one secret in the tree or in the whole
history. There is still no egress: a grep for `requests`, `urllib`, `httpx`, `socket`,
`subprocess`, `os.system`, `eval`, `exec` and `shell=True` over every tracked Python file,
tests included, returns nothing. There is still no personal data, no storage of any kind
(`localStorage`, `sessionStorage` and `document.cookie` appear nowhere under `Front-End/src`),
and no telemetry. `app.run(host="127.0.0.1", port=5000, debug=False)` at app.py:1976 is the only
bind in the tree and `0.0.0.0` appears in no script. And twenty two tests in
`Back-End/tests/test_api_hardening.py`, including `test_cors_is_an_allowlist_not_a_mirror` at
line 396, now fail if the posture slips.

### What would raise this by 1 point
- `LICENSE:42-44`, `docs/DATA-PROVENANCE.md:208-215` and `SECURITY.md:216-218` corrected so none
  of them claims the repository ships artwork that commit 0754e3d removed, with the current
  position (thirty team names and thirty brand colours, no logo artwork) stated once, dated, in
  the place `docs/DATA-PROVENANCE.md:250` already instructs.
- `SECURITY.md:151-177` rewritten against the tree it documents: `requirements.txt` holds exact
  `==` pins, `requirements-train.txt` exists, and `install_dependencies.bat` has no
  unconstrained fallback. The claim that still holds (no hashes, `pytest>=8.0` in
  `requirements-dev.txt:14`) stated on its own so it is readable.
- A `sha256` per bundle file recorded in `metadata.json` at write time and verified at load, so
  `metrics.json`, `track_record.json` and `probability_intervals.json` cannot be edited into a
  false product claim without the bundle refusing to start. Verifiable by rerunning my probe:
  set `metrics.json` holdout accuracy to 0.95 and `StateBundle` should raise, not serve.
- `_err("ModelNotLoaded", str(e), 503)` at app.py:978, 1027, 1051, 1458, 1613, 1909 and 1920
  replaced with a fixed user facing string, the path bearing text going to stderr under the
  `request_id` the handler already generates.
- A test asserting `git ls-files` contains no `.pkl` or `.pickle`, since `.gitignore:20` does not
  prevent one being restored from history (verified: in a throwaway repository,
  `git checkout HEAD~1 -- a.pkl` re staged an ignored, previously removed pickle).

### What would raise this by 3 points
- `scripts/install_nodejs.ps1` and `scripts/install_nodejs.bat` deleted, with
  `docs/INSTALL_NODEJS.md` pointing at nodejs.org, which `install_nodejs.bat:27` already offers
  as option 2. If an automated path is wanted, verify `SHASUMS256.txt.asc` against the Node
  release signing keys before `msiexec` and drop `-ExecutionPolicy Bypass`.
- Hashes on the Python pins (`pip-compile --generate-hashes`), `requirements-dev.txt:14` pinned
  rather than floored, and a CI job running `pip-audit` and `npm audit` so a new advisory is a
  red build. SECURITY.md:200-203 already lists this; it does not exist yet.
- `react-scripts` 5.0.1 replaced or `webpack-dev-server` upgraded past 5.2.1, and `axios`
  removed from `Front-End/package.json:13`, which no file under `Front-End/src` imports.
- The pickle read fallback at Back-End/nba/api/bundle.py:364-374 deleted, and the fourteen
  pickles purged from history, since `git show 881b498:Back-End/artifacts/20261118T162425Z_c08071d/model.pkl`
  still returns a live `sklearn.pipeline` opcode stream from any clone.
- Response hardening that a future exposure would need anyway: `X-Content-Type-Options: nosniff`
  on every response, a request rate limit, and a bounded reflection of `request.path` in the 404
  message, which is currently unbounded (a 5000 character path produced a 5054 character error
  message, measured).

## Round 1 findings, re-checked

| # | Finding (round 1 section) | Verdict | Evidence |
|---|---|---|---|
| 1 | Documented command overwrites a protected file (Urgent; the verifier narrowed this to Should fix) | **Partly** | `scripts/train_model.bat` is deleted (`ls scripts/` shows eight files, not nine). README.md:129 states there is no such script, and README.md:103-110 marks `data_pipeline/` and `models/` legacy with "Do not run them". The unguarded writes themselves remain: `comprehensive_feature_engineering.py:548` still calls `features.to_csv(output_file)` on `data/engineered_features.csv`, `build_datasets.py:293,323,345,439` still write `data/processed`, and `grep assert_writable Back-End/data_pipeline/*.py Back-End/models/*.py` returns nothing. `docs/COMPREHENSIVE_MODEL_APPROACH.md:160-178` still prints the commands verbatim, though lines 14-19 now carry a warning block naming the missing guard. The narrowed version (a stale documented entry point) is closed; the bypass is not. |
| 2 | `CORS(app)` reflects any origin (Should fix) | **Fixed** | app.py:141-159. Measured: `OPTIONS /api/predict` with `Origin: https://evil.example.com` returns 200 with no `Access-Control-*` header; with `Origin: http://localhost:3000` it returns `Access-Control-Allow-Origin: http://localhost:3000` and `Access-Control-Allow-Methods: GET, OPTIONS, POST`. A cross origin POST from the foreign origin returns no ACAO. `supports_credentials=False` is explicit at app.py:159 and `test_api_hardening.py:410` asserts no `Access-Control-Allow-Credentials`. |
| 3 | Malformed bodies return HTML 500; front end blames the wrong thing (Should fix) | **Fixed** | app.py:441-492 adds handlers for 404, 405, 413, `HTTPException` and `Exception`. Measured across 15 malformed bodies plus 6 protocol probes: zero HTML, zero raised. app.py:474-492 writes the traceback to stderr under a `request_id` and returns no exception text. Front end: `usePrediction.js:101-115` parses inside a try, checks `!res.ok` at line 108, and distinguishes three cases, so "Could not reach the prediction service" (line 123) now fires only on a genuine transport failure. |
| 4 | A fresh clone cannot start, and fails with the wrong error (Should fix) | **Fixed** | `git ls-files Back-End/artifacts/` shows `model.json`, `team_state.json`, `metadata.json` and `metrics.json` tracked for `20261118T162425Z_c08071d`, which is what `artifacts/CURRENT` names, and those four are exactly `REQUIRED_FILES` (bundle.py:26-27). `_LOAD_FAILURES` (bundle.py:48-49) now catches `OSError` and seven more and re raises as `BundleError` (bundle.py:330-335). Measured: `StateBundle("20260908T201337Z_53ec040")`, the partial bundle, raises `BundleError`, not `FileNotFoundError`. |
| 5 | Error bodies disclose the absolute path and the OS username (Should fix) | **Open** | app.py:978, 1027, 1051, 1458, 1613, 1909, 1920 all still pass `str(e)` into `_err`. Measured through the test client with a seeded `BUNDLE_ERROR`: every one of `/api/health`, `/api/model`, `/api/teams`, `/api/track-record`, `/api/coverage` and `POST /api/predict` returned a 503 body containing `C:\\Users\\luke\\CodingProjects`. Severity is lower than round 1 only because finding 2 closed the route by which a foreign page could read it. The uncaught 500 path is fixed (app.py:487-492 returns a fixed string). |
| 6 | Three pickle loads the design does not need (Should fix) | **Fixed for every shipped bundle** | `git ls-files \| grep pkl` returns nothing; commit 84cb35c removed fourteen. `REQUIRED_FILES` is JSON only. `bundle_format.py:229-231` and `:314-333` take and verify a `payload_sha256`. Measured: tampering `model.json` without updating its checksum raises `BundleFormatError`, which subclasses `ValueError` (bundle_format.py:154) and so is normalised to `BundleError` and surfaced as 503 rather than a 500. The read fallback at bundle.py:364-374 is retained deliberately, prints three warnings naming the risk (bundle.py:305-318), and no bundle in the tree takes it. The traversal half is also fixed: `BUILD_ID_RE` at bundle.py:41 rejects `../..`, measured. |
| 7 | Dependency floors with no lock, and a script that deletes the lock (Should fix) | **Partly** | Fixed: `requirements.txt:15-21` is exact `==` pins; `requirements-train.txt` splits the training stack; `fix_npm_errors.bat:22-24` explicitly leaves `package-lock.json` alone and removes only `node_modules`; `install_dependencies.bat:5-10` documents that the unconstrained fallback was deliberately removed. Open: no hashes anywhere, `requirements-dev.txt:14` is still `pytest>=8.0`, and `axios` is still at `Front-End/package.json:13` with no importer under `Front-End/src`. |
| 8 | No request size limit (Nice to fix) | **Fixed** | app.py:124-125 sets `MAX_CONTENT_LENGTH = 64 * 1024`. Measured: `app.config["MAX_CONTENT_LENGTH"]` is 65536, a 200KB body returns 413 `PayloadTooLarge` as JSON, and the inner array cap at app.py:681-683 rejects a 500 entry `homeUnavailable` list with a 400 inside a legal body. |
| 9 | `webpack-dev-server` 4.15.2 in the pinned front-end tree (Nice to fix) | **Open** | `Front-End/package-lock.json:17014-17016` still reads `"version": "4.15.2"`, reached through `react-scripts` 5.0.1 at `Front-End/package.json:12`. `scripts/start_frontend.bat` still runs `npm start`. |
| 10 | Node installer runs an unverified MSI with `ExecutionPolicy Bypass` (Nice to fix) | **Open** | `git diff 4be4a16..e7412c2 -- scripts/install_nodejs.ps1` is empty. ps1:19 still pins `v20.18.0`, ps1:28 is `Invoke-WebRequest` with no hash check, ps1:41 is `Start-Process msiexec.exe ... /quiet /norestart`, and `install_nodejs.bat:23` still invokes it with `-ExecutionPolicy Bypass`. |
| 11 | An inconsistent prediction is warned about, not refused (Nice to fix) | **Fixed** | app.py:1211-1225 raises `ApiError("ModelIntegrity", ..., 503)`. Measured: a tripled `metadata.json` coefficient produced HTTP 503 with the message "the model and its own metadata disagree ... Refusing" and no probability in the body, plus a stderr line carrying the residual 0.133214 and the build id. `KeyFactorsPanel.js:104` keeps a defensive banner that is now unreachable. |
| 12 | Make the read-only guard enforceable rather than conventional (Improvement) | **Open** | There is no `Back-End/tests/test_write_guard.py`; the 25 test modules are listed in `Back-End/tests/`. `git grep "to_csv\|to_pickle"` still finds nine unguarded write sites in `data_pipeline/` and `models/`. The guard itself is intact and unchanged (`git diff 4be4a16..e7412c2 -- Back-End/nba/paths.py` is empty, `assert_writable` at paths.py:48), and new code uses it: `replay/harness.py:428`, `scripts/data_manifest.py:530,541`. |
| 13 | Give the API one place where its error contract lives (Improvement) | **Partly** | The handler block at app.py:441-492 is the single place for the unexpected and protocol cases, and `ApiError` (app.py:219-221) carries the typed refusals through one path shared by `/api/predict` and `/api/predict/batch`. But the seven `except BundleError: return _err("ModelNotLoaded", str(e), 503)` blocks round 1 asked to delete are still seven copies, now at app.py:977, 1026, 1050, 1457, 1612, 1908 and 1919. |
| 14 | Separate the serving environment from the training environment (Improvement) | **Fixed** | `requirements.txt:15-21` is Flask, flask-cors, pandas, numpy, scikit-learn and waitress. `requirements-train.txt:8-11` carries `xgboost`, `matplotlib` and `seaborn` behind an `-r requirements.txt` include. `install_dependencies.bat:46` offers serving only as a choice. |
| 15 | A SECURITY.md that states the threat model (New thing to add) | **Fixed, with a correctness problem of its own** | `SECURITY.md` exists, 13341 bytes, and is better than I asked for: it names weaknesses with the file they live in, records a closed risk rather than deleting it, and gives an ordered gate list at :190-219. Three of its claims are now false. See Regressions. |
| 16 | A check mode for the artifact bundle (New thing to add) | **Fixed** | `bundle_format.py:96` documents a `check` mode that "loads the text files, verifies their checksums". `Back-End/tests/test_bundle_format.py` exercises it, and `python -m nba.bundle_format convert <id>` is quoted in the fallback warning at bundle.py:313-316. |
| 17 | A dependency audit step that someone will actually run (New thing to add) | **Open** | `git grep "pip-audit\|npm audit"` finds exactly one hit outside the review folder: SECURITY.md:202, which lists it as a thing to do. `.github/workflows/ci.yml` has no audit step. No audit output is recorded in `docs/REBUILD_NOTES.md`. |
| 18 | Note: brief wrongly said pickles are committed in git | **Was correct in round 1, and has since become correct by accident** | They were not tracked at 4be4a16. Commit 881b498 then added three, and 84cb35c removed all fourteen. So between the two rounds the brief's claim was briefly true, and the history now permanently holds them. See Regressions and finding 6. |
| 19 | Note: re-check immediately if `flask run`, `FLASK_DEBUG` or `0.0.0.0` ever appears | **Clean** | `git grep "0\.0\.0\.0\|FLASK_DEBUG\|flask run\|debug=True"` over `*.py`, `*.bat`, `*.md` and `*.yml` finds only SECURITY.md:181 warning against it and `docs/ARCHITECTURE_PLAN.md:301` saying "never Flask debug with host 0.0.0.0". Measured: `app.debug` is `False` after import. |

## Regressions

### The logo removal left LICENSE, DATA-PROVENANCE.md and SECURITY.md asserting artwork that is gone
- Where: `LICENSE:42-44`, `docs/DATA-PROVENANCE.md:210` and `:214` (and `:153`, `:220`),
  `SECURITY.md:216-218`. Against `Front-End/public/assets/`, which contains one file.
- What and why: commit 0754e3d, on 2026-11-18, deleted the thirty team logo SVGs and
  `logo-nba.svg` at the owner's instruction, precisely because the repository had no licence or
  attribution for them. Three documents still say they ship.
  `docs/DATA-PROVENANCE.md:208` introduces the list with "What the repository ships today,
  verified by listing the files", then names "Thirty NBA team logos as SVG, at
  `Front-End/public/assets/team_logos/` (`atl.svg` through `was.svg`)" and "The NBA league
  wordmark, at `Front-End/public/assets/logo-nba.svg`". Neither path exists; `ls -R
  Front-End/public/assets/` returns `app-mark.svg` alone. `LICENSE:42` carries the same claim
  into the licence file's own scope note, and closes at `LICENSE:49-51` by telling a
  redistributor to "expect to replace those assets". `SECURITY.md:217` repeats it inside the gate
  list that is supposed to be read before showing the project to anyone else. This matters more
  than an ordinary stale sentence for three reasons. These are the documents a redistributor, or
  Luke in six months, consults precisely when they are about to act. `LICENSE` is the one file in
  the repository whose job is to be exactly right about what is and is not covered, and it is now
  wrong about a whole category. And the trademark question that genuinely remains, the thirty team
  names at `Back-End/nba/api/teams.py` and the thirty brand colours now rendered as fills, is
  stated nowhere as the current position, so the open item is buried under a closed one.
  `docs/DATA-PROVENANCE.md:250` instructs "record it here with the date and the reasoning", and
  that was not done. `README.md:175` is the only document that is correct.
  The mechanism is visible: `Back-End/tests/test_docs_truth.py:26` sets `README = REPO /
  "README.md"` and nothing else, so no test reads `LICENSE`, `SECURITY.md` or
  `docs/DATA-PROVENANCE.md`. SECURITY.md was itself committed at 84cb35c, which is *after*
  0754e3d, so the file was edited after the logos went and item 6 was not revisited.
- Fix: delete the two bullets at `docs/DATA-PROVENANCE.md:210-214` and replace them with what
  ships now, dated, keeping U7 at `:153` as history rather than as an open question. Rewrite
  `LICENSE:42-44` to cover the live position: the repository ships no team or league artwork, team
  names are used nominatively, and `team_info.json` carries codes, names and colours. Change
  `SECURITY.md:216-218` to point at the remaining question rather than the resolved one. Then
  extend `test_docs_truth.py` with a check that asserts no tracked document names a path under
  `Front-End/public/assets/` that does not exist, which is cheap and would have caught all three.

### SECURITY.md's dependency risk describes a tree that no longer exists
- Where: `SECURITY.md:151-177`, against `Back-End/config/requirements.txt:15-21`,
  `Back-End/config/requirements-train.txt`, and `scripts/install_dependencies.bat:5-10`.
- What and why: the section is titled "A fresh install does not reproduce a tested set of
  dependencies" and makes four claims. `SECURITY.md:153` says `requirements.txt` "is a list of
  open `>=` floors with no ceilings, no lockfile and no hashes": the file holds
  `Flask==3.1.3`, `flask-cors==6.0.5`, `pandas==3.0.5`, `numpy==2.5.3`,
  `scikit-learn==1.9.0`, `waitress==3.0.2`, all exact. `SECURITY.md:157` cites the open floor
  `flask-cors>=4.0.2` as evidence; the pin is `==6.0.5`. `SECURITY.md:162-166` says
  `install_dependencies.bat` "falls back to `pip install flask flask-cors pandas numpy
  scikit-learn pytest` with no constraints at all": `install_dependencies.bat:5-10` is a comment
  block stating that there is "deliberately NO fallback" and explaining why, and no such `pip
  install` line exists in the file. `SECURITY.md:173-177` presents pinning with `==` and splitting
  a serving requirements file as the fix "which is why it has not been folded into a documentation
  commit"; both landed in commit 27584fc. The part of the section that still holds, no hashes and
  `requirements-dev.txt:14` still being `pytest>=8.0`, is one clause inside four paragraphs of
  claims a reader can disprove in thirty seconds. That is how a posture document stops being read,
  and the real open item goes with it.
- Fix: rewrite `SECURITY.md:151-177` against the tree. State the two things that are true (no
  hashes on the pins, one open floor in the dev file, no audit step in CI), mark the pinning and
  the serving split as done with their commit, and move the `flask-cors` story into the record of
  what the open floors cost rather than presenting it as live.

### Fourteen pickles entered git history between the rounds, and nothing stops one coming back
- Where: commits 881b498 (added three) and 84cb35c (removed fourteen), with
  `Back-End/nba/api/bundle.py:364-374` and `.gitignore:12-21`.
- What and why: at 4be4a16 no pickle was tracked, which was the first Strength in my round 1
  report. Commit 881b498 then committed `model.pkl`, `calibrator.pkl` and `team_state.pkl` for
  build `20261118T162425Z_c08071d`, and 84cb35c removed all fourteen with `git rm`. `git rm`
  clears the tree and the index, not the object store: `git show
  881b498:Back-End/artifacts/20261118T162425Z_c08071d/model.pkl` still returns a live pickle
  stream beginning `\x80\x05\x95...sklearn.pipeline.Pipeline`, from any clone, forever. Two
  things follow. `SECURITY.md:110-113` says "the fourteen tracked `.pkl` files were removed from
  the repository with `git rm`", which a reader will take as "they are gone"; they are one command
  away in every clone, and `bundle.py:364-374` still contains the code that loads one. The concrete
  path is narrow but it exists: `Back-End/artifacts/20260908T201337Z_53ec040/` holds only
  `feature_spec.json`, so it has no `model.json`, so a pickle restored into it plus a `CURRENT`
  flip takes the unverified branch, and I confirmed the loader reaches that branch by observing its
  three warning lines before the `FileNotFoundError` for the absent `model.pkl`. Second, nothing
  enforces the state going forward. `.gitignore:12` opens with "No exceptions", but a gitignore
  rule governs adding untracked files only: in a throwaway repository I committed `a.pkl`, added
  `*.pkl` to `.gitignore`, removed it with `git rm --cached`, and then `git checkout HEAD~1 --
  a.pkl` re staged it with no warning and no force flag. `Back-End/tests/test_suite_honesty.py`
  checks the *required* set (`:115-129`) and the trainer source (`:158-171`), neither of which
  notices an optional tracked pickle, and `git grep "ls-files"` over the tests returns nothing.
  Since CI runs on `pull_request` and loads the bundle, a pull request that restores one pickle
  into the one directory that lacks `model.json` and flips `CURRENT` is the exact scenario
  `SECURITY.md:97-100` describes as closed.
- Fix: add a test that shells out to `git ls-files` and asserts no path ends in `.pkl` or
  `.pickle`, which is three lines and catches the whole class including the gitignore bypass.
  Correct `SECURITY.md:110-113` to say the pickles are out of the tree and permanently in the
  history. Then delete the fallback at `bundle.py:364-374` and `LEGACY_PICKLE_FILES` at
  `bundle.py:34`, since `20260908T201337Z_53ec040` is the only build that could use it and it is a
  one file stub. Purging the blobs is a separate, heavier decision for the owner.

## What I looked at

Read in full: `SECURITY.md`, `LICENSE`, `docs/DATA-PROVENANCE.md` sections 5 and 6,
`.github/workflows/ci.yml`, `Back-End/nba/bundle_format.py` (checksum paths),
`Front-End/src/lib/urlState.js`, `Front-End/src/hooks/usePrediction.js:95-130`,
`Front-End/src/index.js`, `Front-End/public/index.html`, `Front-End/package.json`,
`Back-End/config/requirements.txt`, `requirements-dev.txt`, `requirements-train.txt`,
`scripts/fix_npm_errors.bat`, `scripts/install_dependencies.bat`, `scripts/install_nodejs.ps1`,
`scripts/install_nodejs.bat`, `.gitignore`, `README.md:55-180`,
`docs/COMPREHENSIVE_MODEL_APPROACH.md:10-24` and `:158-180`. Read in part:
`Back-End/api/app.py` (config 100-200, handlers 420-500, predict 1100-1230, routes 1900-1976,
startup 296-340), `Back-End/nba/api/bundle.py` (1-120, 280-440, 480-496),
`Back-End/tests/test_api_hardening.py`, `test_suite_honesty.py`, `test_docs_truth.py:1-60`.

Measured, not inferred, with fourteen probe scripts in the session scratchpad driving
`app.test_client()` against the live bundle:
- `app.debug` is `False`, `MAX_CONTENT_LENGTH` is 65536, `app.json.allow_nan` is `False`.
- CORS: foreign origin preflight, allowlisted origin preflight, foreign origin POST.
- Fifteen malformed bodies, a `text/plain` body, a malformed JSON body, a 200KB body, 404, 405,
  DELETE, plus `/api/predict/batch` with an empty list, 100 items, a non list and junk items.
  Zero HTML, zero raised.
- Nine `overrides.homeUnavailable` shapes (string, list of dicts, 500 ids, string ids, floats,
  nested, `None`, `True`, a 10^40 integer).
- Bundle identity: `StateBundle` against `does_not_exist`, `../../etc`, `''`, `None`, `a/../b`
  and the partial `20260908T201337Z_53ec040`.
- Tamper tests, on scratchpad copies with `nba.paths.ARTIFACTS` redirected, never on the
  repository: `model.json` coefficient changed (refused by checksum), `metadata.json` coefficient
  tripled (503 `ModelIntegrity`), `metrics.json` accuracy set to 0.95 (served, HTTP 200),
  `track_record.json` accuracies set to 0.90 (served), `feature_spec.json` replaced with garbage
  (served, unused), `probability_intervals.json` made invalid (degraded to `available: false`).
- Integrity block presence across all seven files in the `CURRENT` bundle.
- Host information scan over the six happy path response bodies: no match for `Users`, `luke`,
  `AppData` or `CodingProjects`. The same scan over six 503 bodies with a seeded bundle error:
  `C:\\Users\\luke\\CodingProjects` in every one.
- Reflected path: `/api/<script>...`, a 5000 character path, a percent encoded traversal.
- Suites: `Back-End/.venv/Scripts/python.exe -m pytest Back-End/tests/ -q` gave 532 passed, 5
  skipped of 537 collected in 364s, all five skips "no complete pickled bundle under
  artifacts/CURRENT". `CI=true npx react-scripts test --watchAll=false` gave 224 passed across
  18 suites.
- Git: `git ls-files` for pickles and for the artifacts tree, `git show` of a history pickle,
  author emails over the 46 new commits, a secret grep over every tracked file, and a throwaway
  repository to confirm the gitignore restore semantics.

Nothing in the repository was written, moved, renamed or deleted. I ran no training, no script
that writes under `data/` or `artifacts/`, and made no network request, so I still cannot say
whether the GitHub remote is public. Deliberately not covered: model quality, calibration,
feature correctness, leakage, front-end design and accessibility.

## Strengths

### Still no secrets, anywhere, after 46 more commits
- Where: `.gitignore`, and the whole object store
- What and why: a case insensitive grep for `api_key`, `apikey`, `secret`, `password`, `passwd`,
  `bearer`, `credential`, `aws_access`, `aws_secret`, `private_key`, `BEGIN RSA`,
  `BEGIN OPENSSH`, `xox[baprs]-`, `ghp_`, `github_pat_` and `sk-` over every tracked file returns
  seven hits, all of them prose about there being no credentials (app.py:128, 139, 159,
  `test_api_hardening.py:408-410`, SECURITY.md:26, `docs/DATA-PROVENANCE.md:113`). The CI
  workflow uses no secret at all, so there is nothing for a fork pull request to reach.

### Still no egress and no telemetry, and now it is stated as a property
- Where: `SECURITY.md:28-34`, `Front-End/src/index.js:17`, `Back-End/api/app.py:1976`
- What and why: no tracked Python file, tests included, imports `requests`, `urllib`, `httpx`,
  `socket` or `subprocess`, and none uses `eval`, `exec`, `os.system`, `os.popen` or
  `shell=True`. The front end stores nothing: `localStorage`, `sessionStorage` and
  `document.cookie` appear nowhere under `Front-End/src`, and the new dark theme reads
  `prefers-color-scheme` only (`theme.js:21`, `App.js:102`) rather than persisting a choice.
  `reportWebVitals()` is still called with no callback. The only external URL in the shipped
  interface is the help line at `WhatThisIs.js:46`, and it carries
  `rel="noopener noreferrer"` (line 47), which is the correct pairing with `target="_blank"` and
  the only such link in the tree.

### The bundle fails closed on a tampered model, and I watched it happen
- Where: `Back-End/nba/bundle_format.py:229-231` and `:314-333`, `Back-End/nba/api/bundle.py:48-49`
- What and why: `payload_sha256` is taken over a canonical encoding and verified on read. A file
  with no integrity block, an unsupported algorithm, or a mismatch each raise
  `BundleFormatError`, which subclasses `ValueError` (bundle_format.py:154) and so lands inside
  `_LOAD_FAILURES` and becomes a `BundleError`, which is the one type the 503 `ModelNotLoaded`
  path catches. The chain is deliberate and it holds: my tampered copy produced
  `BundleError: ... model.json failed its checksum: recorded 4b66cdfb...`. Very little software
  of this size verifies its own model artifact before using it.

### Two independent copies of the model parameters, now cross-checked fail closed
- Where: `Back-End/api/app.py:1202-1225`
- What and why: the probability comes from `model.json` and the explanation from
  `metadata.json`, and every request asserts `sigmoid(total) == p` to 1e-6. Round 1 found this
  warned and served anyway. It now refuses: measured 503 `ModelIntegrity`, no probability, with
  the residual and both values logged to stderr. The practical effect is that the one bundle file
  with no checksum that actually feeds a number cannot produce a wrong number, only a refusal.

### CI is least privilege and has no injectable surface
- Where: `.github/workflows/ci.yml:36-43`
- What and why: `permissions: contents: read` at the top level, `on: push` and `pull_request`
  rather than `pull_request_target`, so a fork runs with a read only token and no access to
  secrets. No `${{ github.event.* }}` value is interpolated into any `run:` block, which is the
  usual script injection hole in workflows of this shape. The front end installs with `npm ci`
  (line 143) rather than `npm install`, so the lockfile is honoured. The bundle it loads is JSON
  rather than a pickle, which is the difference between a pull request editing data and a pull
  request executing code on the runner, and the file's own header comment makes that reasoning
  explicit.

### The deep link parser is an allowlist, not a parser
- Where: `Front-End/src/lib/urlState.js:38-57`
- What and why: this is the one genuinely new untrusted input added between the rounds, and it is
  handled correctly. `cleanCode` requires `/^[a-z]{3}$/` and then checks `getTeam(code)`, so an
  unknown code is dropped rather than forwarded; `cleanIds` requires `/^\d{1,12}$/` per element,
  rejects non positive values, de duplicates, and truncates to `MAX_OUT_PER_SIDE`. Nothing from
  the query string reaches an `href`, and there is no `dangerouslySetInnerHTML`, `innerHTML` or
  `eval` anywhere under `Front-End/src`. I could not construct a URL that produced an API request
  the UI itself cannot produce.

### The posture is now written down, and written honestly
- Where: `SECURITY.md`
- What and why: this was my round 1 "new things to add" item and what landed is better than the
  half page I asked for. It names weaknesses with the file they live in, keeps a closed risk as a
  record instead of deleting it, states plainly that there is no security team and no response
  commitment, and gives an ordered gate list for exposure. `SECURITY.md:6` says "Where something
  is weak, it is named here", and that is largely true. Three of its claims have since gone stale,
  which is a regression against a strong document rather than an argument against having one.

## Urgent (fix now)

Nothing. No finding in this review can leak a credential (there are none), exfiltrate anything
about the user (nothing about him is collected or stored), or be reached from off the machine
(the service never leaves loopback, and the one remaining browser reachable surface is now behind
an origin allowlist). The regressions are documentation defects in documents that matter, not
holes.

## Should fix

### Five of seven bundle files carry no integrity record, and two of them are product claims
- Where: `Back-End/nba/api/bundle.py:375-376` and `:420-435`, with
  `Back-End/api/app.py:1904-1912` and `:1915-1923`
- What and why: `model.json` and `team_state.json` each carry an `integrity` block.
  `metadata.json`, `metrics.json`, `feature_spec.json`, `track_record.json` and
  `probability_intervals.json` do not, which I confirmed by inspecting all seven files in the
  `CURRENT` bundle. `metadata.json` is covered in practice, because the reconciliation gate turns
  a tamper into a 503. The other four are not, and two of them are the app's honesty surface.
  Measured: setting `metrics.json` `holdout.accuracy` to 0.95 and `holdout.log_loss` to 0.10 made
  `GET /api/model` report 0.95, HTTP 200, no warning anywhere in the body. Setting every accuracy
  field in `track_record.json` to 0.90 made `GET /api/track-record` serve the fabricated record
  verbatim, under the disclosure text that says every probability in it came from a model fitted
  only on prior seasons. These are the numbers the whole project is built to be trustworthy about.
  The likelihood is low, since it needs local write access, which is also true of the pickle risk
  the project just spent a batch removing. Two smaller observations from the same probes:
  `feature_spec.json` can be replaced with `{"garbage": true}` and the API serves normally, because
  `bundle.py:386` sets `self.spec = default_spec()` from code and never reads the file, so a
  tracked artifact that a reader would reasonably take as authoritative is decorative; and the
  optional artifacts are not checked against the bundle they sit in, so my `tr_tampered` directory
  served a `track_record.json` whose own recorded `build_id` was `20261118T162425Z_c08071d` beside
  a top level `build_id` of `tr_tampered`, with no mismatch flagged.
- Fix: in `nba/train/run_training.py`, after writing a build, record a `sha256` per file in a
  `files` map inside `metadata.json`, and verify every one in `StateBundle._load` before use,
  raising `BundleError` on a mismatch. `metadata.json` itself cannot hash itself, so wrap it in
  the same `bundle_format` envelope the other two use, which also removes the one unchecksummed
  file that feeds a number. For the optional artifacts, compare the artifact's recorded `build_id`
  to the directory it was loaded from and add a problem string to `extras_problems` when they
  differ, which the routes already surface. Either verify `feature_spec.json` or stop shipping it.

### The absolute path and the OS username still travel in every 503 body
- Where: `Back-End/api/app.py:978, 1027, 1051, 1458, 1613, 1909, 1920`, with
  `Back-End/nba/api/bundle.py:327` and `:330-335`
- What and why: `_err("ModelNotLoaded", str(e), 503)` passes the exception text straight through,
  and `BundleError`'s text is built from a resolved `Path`. Measured message:
  `artifact bundle not found: C:\Users\luke\CodingProjects\NBAGamePredictor\Back-End\artifacts\does_not_exist`.
  With a seeded bundle error, all six routes returned it. Round 1 ranked this on the strength of
  open CORS; that is gone, so a foreign page can no longer read the body, and the realistic
  readers are now the UI (which displays `body.error.message` directly at
  `usePrediction.js:109-110`, so the path appears on screen), a screenshot, and a pasted bug
  report. Note the contrast with the uncaught 500 handler at app.py:481-492, which gets this
  exactly right: a fixed string out, the detail to stderr under the `request_id`. The 503 path
  should do the same. There is a second instance of the pattern at `bundle.py:97-99`, where
  `_read_optional_json` builds a problem string from `str(exc)` on an `OSError`, and an `OSError`
  on Windows carries the full path; the routes surface `extras_problems`. I could not trigger that
  branch read only, so unlike the rest of this finding it is read from the code, not observed.
- Fix: in `_err`, or in a small helper beside it, return a fixed operational string for
  `ModelNotLoaded` ("the model bundle could not be loaded; run
  `python -m nba.train.run_training`") and write the path bearing text to stderr keyed by the same
  `request_id`, which is the shape app.py:481-492 already uses. In `_read_optional_json`, report
  `type(exc).__name__` and `path.name` and leave `str(exc)` to the log.

### Nothing has ever audited either dependency tree
- Where: `.github/workflows/ci.yml` (no audit step), `SECURITY.md:200-203`,
  `Front-End/package-lock.json:17014-17016`
- What and why: `git grep "pip-audit\|npm audit"` finds one hit outside the review folder, and it
  is SECURITY.md listing the step as a thing to do. For a project that measures its log loss to
  four decimal places and refused to ship a probability interval because its coverage was 0.857,
  the dependency tree is the one input that has never been measured at all. The one known
  vulnerable pin is still there: `webpack-dev-server` 4.15.2, reached through `react-scripts`
  5.0.1, with the 2025 origin check advisories fixed in 5.2.1. What leaks through that is this
  project's own non secret source, which is already pushed, so the cost is close to zero and I say
  so; the reason it stays on the list is that it is a known vulnerable pinned version rather than a
  judgement call, and it has now survived two rounds. `axios` is still declared at
  `Front-End/package.json:13` and imported by nothing, which is install surface for no benefit.
- Fix: add a third CI job running `pip-audit -r Back-End/config/requirements.txt` and
  `npm audit --omit=dev` in `Front-End`, non blocking at first so the first run is a measurement
  rather than a wall. Paste that first output into `docs/REBUILD_NOTES.md` so the next review can
  diff it. Remove `axios`. Serve the built bundle rather than the dev server outside active
  development, which `SECURITY.md:212-214` already recommends.

### The Node installer is unchanged: unverified MSI, bypassed execution policy, end of life pin
- Where: `scripts/install_nodejs.ps1:19, 28, 41`, `scripts/install_nodejs.bat:23`
- What and why: `git diff 4be4a16..e7412c2 -- scripts/install_nodejs.ps1` is empty. The script
  downloads `https://nodejs.org/dist/v20.18.0/node-v20.18.0-x64.msi` with `Invoke-WebRequest` and
  runs `Start-Process msiexec.exe -ArgumentList "/i ... /quiet /norestart" -Wait` with no checksum
  and no signature check, and the batch wrapper launches it with `-ExecutionPolicy Bypass`. The
  host is official and the transport is HTTPS, so the real world risk is low, and I did not attempt
  anything against it. It stays on the list because it is a silent privileged install of an
  unverified binary, because `-ExecutionPolicy Bypass` normalises defeating a Windows control in a
  repository that is pushed to GitHub where anyone who clones runs it too, and because the pinned
  version has aged another year into a pin that is well past its security window. Of all my round 1
  findings this is the cheapest to close and the only one nobody touched.
- Fix: delete both scripts and have `docs/INSTALL_NODEJS.md` point at nodejs.org, which
  `install_nodejs.bat:27` already offers as option 2. If an automated path is genuinely wanted,
  download `SHASUMS256.txt.asc`, verify it against the Node release signing keys, check the MSI
  against it, drop `-ExecutionPolicy Bypass`, and move the pin to a supported release.

## Nice to fix

### Pins without hashes, and one open floor left behind
- Where: `Back-End/config/requirements.txt:15-21`, `Back-End/config/requirements-dev.txt:14`
- What and why: the exact `==` pins are a real improvement and the serve/train split is the right
  shape. Without hashes, though, the pins constrain the version and not the artifact, so a
  compromised or re uploaded distribution for a pinned version still installs. And
  `requirements-dev.txt:14` is `pytest>=8.0`, with the file's own comment at lines 11-13 saying
  open floors are the style there and that pinning is separate work. It is the one package CI
  installs under no constraint, on a runner that then executes the suite.
- Fix: `pip-compile --generate-hashes` over both files, committed with the clean reinstall and the
  green suite that `requirements.txt:12-13` already demands for any pin move. Pin `pytest`.

### The write guard is still a convention, with nine unguarded call sites in the tree
- Where: `Back-End/data_pipeline/build_datasets.py:293, 323, 345, 439`,
  `comprehensive_feature_engineering.py:548`, `models/ComprehensiveGameWinnerModel.py:81, 300, 306`
- What and why: the documented route to these is closed, which is the part that mattered, and
  `README.md:103-110` now says "Do not run them" with the reason. The guard itself is untouched
  and new code uses it consistently (`replay/harness.py:428`, `data_manifest.py:530` and `:541`).
  But `grep assert_writable` over `data_pipeline/` and `models/` still returns nothing, so the
  files that can overwrite the preserved tree are still runnable and still bypass the one control
  that exists to stop them, and `docs/COMPREHENSIVE_MODEL_APPROACH.md:160-178` still prints the
  commands in a copyable block (behind a warning at lines 14-19, which helps).
- Fix: the test I proposed in round 1, now cheaper because the allowlist is small: walk every
  tracked `.py` under `Back-End/`, find `to_csv`, `to_pickle`, `write_text`, `write_bytes` and
  `open(..., "w")`, and assert `assert_writable` appears within a few lines above, with
  `data_pipeline/` and `models/` on an explicit allowlist so the test documents the exception
  rather than hiding it. Better still, move those three files to `Back-End/legacy/` so no runnable
  tracked script can write into the preserved tree, and set the four `data/processed` CSVs read
  only at the filesystem level so an unguarded write fails with a `PermissionError` even from code
  that never heard of `paths.py`.

### The 404 handler reflects the request path without a bound
- Where: `Back-End/api/app.py:441-446`
- What and why: the message is built as `"no such endpoint: " + request.method + " " +
  request.path`. Measured: a 5000 character path produced a 5054 character error message. It is
  JSON with `Content-Type: application/json`, so a `<script>` in the path is not executable in a
  browser and React renders it as text, and I confirmed the body stays typed JSON for a script
  tag, a percent encoded traversal and a right to left override character. What it is, is an
  unbounded amplification of attacker controlled bytes into a response body and into anything that
  logs it.
- Fix: truncate `request.path` to, say, 120 characters in the message, with an ellipsis.

### Seven copies of the same three line BundleError block
- Where: `Back-End/api/app.py:977, 1026, 1050, 1457, 1612, 1908, 1919`
- What and why: round 1 found four copies and asked for one. There are now seven, because each new
  route (`/api/predict/batch`, `/api/track-record`, `/api/coverage`) brought its own. Each is
  `except BundleError as e: return _err("ModelNotLoaded", str(e), 503)`. That is also why the path
  disclosure above has seven sites to fix instead of one, which is the practical cost of the
  duplication rather than a style complaint.
- Fix: register `@app.errorhandler(BundleError)` returning the 503 envelope once, and delete the
  seven blocks. The handler stack at app.py:441-492 is already the place for this.

### No response hardening headers
- Where: `Back-End/api/app.py` (no `after_request`), measured headers on `/api/health`:
  `Content-Type`, `Content-Length`, `Access-Control-Allow-Origin`, `Vary`
- What and why: no `X-Content-Type-Options: nosniff`, no `Cache-Control`, no CSP. For a JSON API
  on loopback with no credentials this changes nothing today. It is on the list because
  `SECURITY.md:204-210` sets out the gate for a second user, and these are the cheapest items on
  that gate to add while there is nothing to break.
- Fix: one `@app.after_request` setting `X-Content-Type-Options: nosniff` and
  `Cache-Control: no-store` on every response. Add a CSP to `Front-End/public/index.html` when the
  built bundle becomes the way the app is served.

## New things to add

### A test that reads the documents nobody tests
- Where: new checks in `Back-End/tests/test_docs_truth.py`, which at line 26 reads `README.md` and
  nothing else
- What and why: all three of this round's regressions are the same defect: a document asserting a
  file or a configuration that no longer exists, in a file no test opens. `test_docs_truth.py`
  exists precisely because README drifted once before, and it works; it is simply scoped to one
  file. `SECURITY.md`, `LICENSE` and `docs/DATA-PROVENANCE.md` are the documents most likely to be
  acted on and the least likely to be re read.
- Fix: two assertions over `SECURITY.md`, `LICENSE`, `docs/DATA-PROVENANCE.md` and `README.md`.
  First, every backticked repository relative path in those files exists on disk, with a short
  allowlist for paths deliberately described as absent. Second, no retired string appears, seeded
  with `team_logos`, `logo-nba`, `>=` inside a quoted requirements line, and the removed
  `install_dependencies.bat` fallback text. That is roughly thirty lines and it would have caught
  every regression in this report.

### A posture check that runs, rather than a posture document that is read
- Where: new `Back-End/tests/test_security_posture.py`
- What and why: the properties this project's security rests on are all mechanically checkable, and
  most of them are currently asserted in prose in `SECURITY.md:11-34` rather than tested. The
  CORS allowlist is tested (`test_api_hardening.py:396`) and that is exactly the pattern to extend,
  because it is the one property that visibly did not drift.
- Fix: assert, over the tracked tree, that no Python file imports `requests`, `urllib`, `httpx`,
  `socket` or `subprocess` or uses `eval`, `exec` or `shell=True`; that no file contains `0.0.0.0`
  or `debug=True`; that `git ls-files` holds no `.pkl` or `.pickle`; that nothing under
  `Front-End/src` references `localStorage`, `sessionStorage` or `document.cookie`; and that every
  `target="_blank"` in the front end is accompanied by `rel="noopener`. Each of those is a one line
  grep and each corresponds to a sentence in SECURITY.md that is currently unenforced.

### A tamper drill, recorded
- Where: new `docs/REBUILD_NOTES.md` section, from the probes in this review
- What and why: the fail closed behaviour of this bundle is now one of the project's best
  properties and it is worth being able to re demonstrate in a minute rather than re deriving. Two
  of my six tamper cases pass and two fail, and that ratio is the single clearest statement of
  where the artifact integrity work stands.
- Fix: a short script that copies the current bundle to a temporary directory, applies each of the
  six edits I made (`model.json` coefficient, `metadata.json` coefficient, `metrics.json`
  accuracy, `track_record.json` accuracy, `feature_spec.json` replaced,
  `probability_intervals.json` invalidated), records whether the loader refuses, the API refuses,
  or the value is served, and prints the table. Run it after any change to `bundle_format.py` or
  `run_training.py`. It never touches `Back-End/artifacts`.

## Notes for the next review

- The round 1 regression metric worked, so here is this round's. Rerun the fifteen malformed
  bodies plus the six protocol probes through `app.test_client()`; the HTML count must stay zero.
  Then rerun the six tamper cases listed above. Today two refuse (`model.json` by checksum,
  `metadata.json` by reconciliation), one degrades honestly (`probability_intervals.json`), and
  three are served without comment (`metrics.json`, `track_record.json`, `feature_spec.json`). If
  that split has not moved to five refusing, the Should fix above was not done.
- `Front-End/public/assets/` holds exactly one file. Any document that names `team_logos/` or
  `logo-nba.svg` is stale; today that is `LICENSE:42`, `docs/DATA-PROVENANCE.md:210` and `:214`,
  and `SECURITY.md:217`. Check this first, because it is the fastest way to tell whether the
  documentation regression was taken seriously or just noted.
- `SECURITY.md` is now load bearing and untested. Read `SECURITY.md:151-177` against
  `Back-End/config/requirements.txt` before trusting any other section of that file, because that
  is where it currently contradicts the tree by the widest margin.
- The history permanently contains fourteen pickles, three of them added between the rounds by
  commit 881b498. `git show 881b498:Back-End/artifacts/20261118T162425Z_c08071d/model.pkl` proves
  it in one command. If `Back-End/artifacts/20260908T201337Z_53ec040/` still holds only
  `feature_spec.json` and `bundle.py:364-374` still contains `pickle.load`, the narrow path to
  code execution described above is still open. Both are cheap to close and neither was.
- I still made no network request, so whether the GitHub remote is public is still undetermined,
  and it still matters: `git log --format=%ae` over the 46 new commits returns one personal gmail
  address, the history still holds the large CSV blobs noted in round 1, and
  `docs/ARCHITECTURE_PLAN.md:170-253` publishes about twenty absolute paths under
  `C:/Users/luke/`. None of that is a vulnerability and all of it is the owner's call; it is worth
  one deliberate decision rather than drifting into publication.
- `waitress==3.0.2` is now a pinned dependency and `app.py:14` documents
  `waitress-serve --port=5000 api.app:app`. `waitress-serve` defaults to listening on all
  interfaces when no host is given. Nothing in the tree currently passes a host, and nothing runs
  it, so this is not a finding today. If any script, workflow or document starts invoking
  `waitress-serve`, check the bind immediately: that is now the single likeliest way this project's
  loopback property gets lost in one line, and it replaces the `flask run` watch item from round 1.

## Independent verification

An independent reviewer re-opened each cited file and line, re-ran the loader, and tried to
break the three regression claims. Verdicts below. Nothing else in this file was altered.

### 1. The logo removal left LICENSE, DATA-PROVENANCE.md and SECURITY.md asserting artwork that is gone

**Verdict: Confirmed.** I could not break any part of the substance.

Evidence. `git ls-files Front-End/public/` returns seven paths and the only one under `assets/`
is `Front-End/public/assets/app-mark.svg`; a `git ls-files` grep for `team_logos` and
`logo-nba` returns nothing, so neither cited path exists in the tree.
`docs/DATA-PROVENANCE.md:208` is exactly "What the repository ships today, verified by listing
the files:", and `:210` and `:214` are the two bullets naming
`Front-End/public/assets/team_logos/` and `Front-End/public/assets/logo-nba.svg`. `LICENSE:42`
is the bullet and `LICENSE:45` closes it. `SECURITY.md:217` is the item 6 sentence. `git log`
over the three files shows all of them were created in 983c432 and that only `SECURITY.md` was
touched again, in 84cb35c; the `SECURITY.md` diff in 84cb35c rewrites risk 1 and the trust list
and touches neither section 2 nor item 6, so "edited after the logos went and item 6 was not
revisited" is exact, and 0754e3d is an ancestor of 84cb35c. No test reads the three files: a
grep for `SECURITY.md`, `LICENSE` and `DATA-PROVENANCE` across `Back-End/tests/` returns zero
lines, and `Back-End/tests/test_docs_truth.py:25` is `README = REPO / "README.md"`. The
remaining trademark exposure is real and stated nowhere as the current position:
`Back-End/nba/api/teams.py:2-10` is a thirty entry `CODE_TO_NAME` dict, and
`Front-End/src/data/team_info.json` carries a `primary_color` per team.

Two corrections, neither of which rescues the documents.

- `LICENSE` is 49 lines long, so the cited `LICENSE:49-51` runs past the end of the file. The
  sentence meant is at `LICENSE:47-49`.
- Calling this a regression is a mislabel. All three documents were born in 983c432 on
  2026-11-18, and `git merge-base` shows 983c432 does not have 0754e3d as an ancestor: the logo
  removal and the posture documents were written on parallel worktree branches and then merged.
  No previously correct sentence became wrong. This is a merge hygiene defect that shipped three
  new documents already inconsistent with a sibling commit. That is damage which arrived between
  the rounds, but it is not a regression against anything round 1 saw.

**Corrected severity: Should fix.** The substance stands, and `LICENSE` is the worst file in the
repository to be wrong in. It is documentation only, with no exploitable consequence, so it is
not urgent.

### 2. SECURITY.md's dependency risk describes a tree that no longer exists

**Verdict: Confirmed.** Every line number and every quotation checks out.

Evidence. `SECURITY.md:153-154` reads "is a list of open `>=` floors with no ceilings, no
lockfile and no hashes"; `Back-End/config/requirements.txt:15-20` is `Flask==3.1.3`,
`flask-cors==6.0.5`, `pandas==3.0.5`, `numpy==2.5.3`, `scikit-learn==1.9.0` and
`waitress==3.0.2`, all exact, under a header block at `:3-13` explaining the pinning.
`SECURITY.md:156-157` cites `flask-cors>=4.0.2` as live evidence; the pin is `==6.0.5`.
`SECURITY.md:161-164` says the installer "falls back to `pip install flask flask-cors pandas
numpy scikit-learn pytest` with no constraints at all"; `scripts/install_dependencies.bat:5-10`
is a comment block beginning "There is deliberately NO fallback that installs unpinned package
names", and a grep for `pip install` over that file returns only the pinned invocations at
`:42`, `:57`, `:61` and `:65` plus the two advice lines at `:73-74`.
`Back-End/config/requirements-train.txt:8-12` is the serving split, pulling in
`requirements.txt` and adding `xgboost==3.4.1`, `matplotlib==3.11.1` and `seaborn==0.13.2`.
27584fc is dated 2026-11-18 11:56:08 with the message "Pin every dependency, and split serving
from training". `Back-End/config/requirements-dev.txt:14` is still `pytest>=8.0`, so the one
clause that survives is correctly identified.

Two corrections, both minor and both against the review rather than the document.

- "Both landed in commit 27584fc" is slightly generous to 27584fc. `SECURITY.md:172-174` asks
  for pins with `==` "with hashes" and for a serving split; the pinning and the split landed, the
  hashes did not. The quoted fix is two thirds done, not done.
- Same ancestry story as claim 1: 27584fc is not an ancestor of 983c432, so the author of
  `SECURITY.md` was not describing a tree they could see. That explains the defect without
  excusing it, because the merged result on `main` is what a reader gets.

One item in the review's favour that it did not claim:
`Back-End/config/requirements.txt:4` still says "the 202-test suite", against a suite of 444
collected tests, so the staleness in this area is slightly wider than reported.

**Corrected severity: Should fix.** A posture section whose four claims are three quarters
disprovable in half a minute stops being read, and the live items it buries are already filed
elsewhere in this review. Prose only, so not urgent.

### 3. Fourteen pickles entered git history between the rounds, and nothing stops one coming back

**Verdict: Partly.** Every mechanical fact reproduced. The risk framing is overstated, the two
load bearing `SECURITY.md` citations point at the wrong lines, and the regression label does not
survive, because the round 1 strength still holds at HEAD.

What reproduced.

- Count and window. `git ls-tree -r 4be4a16` returns zero `.pkl` paths and `git ls-files` at
  HEAD returns zero, so the round 1 observation was correct and the current tree is clean.
  Fourteen did enter in between, across three commits rather than one: f4a5c42 added three,
  1e2d9cc added eight, 881b498 added three, and 84cb35c removed all fourteen. The finding's own
  Where line says "881b498 (added three)", so the attribution inside the finding is accurate
  even though the headline reads as though one commit did it.
- Permanence. `git cat-file -s 881b498:Back-End/artifacts/20261118T162425Z_c08071d/model.pkl`
  returns 1353, and the first bytes are `\x80\x05\x95` followed by `sklearn.pipeline` and
  `Pipeline`, so the object is live in the store exactly as described.
- The fallback and the stub directory. `Back-End/nba/api/bundle.py:367-372` holds the three
  `pickle.load` calls, `:34` is `LEGACY_PICKLE_FILES`, and the branch is taken whenever
  `model.json` and `team_state.json` are both absent (`:353-354`).
  `Back-End/artifacts/20260908T201337Z_53ec040/` holds `feature_spec.json` alone and is the only
  build directory without `model.json`. I constructed
  `StateBundle("20260908T201337Z_53ec040")` and got the three warning lines followed by
  `BundleError ... FileNotFoundError`, which is the review's observation verbatim. The
  `pickle.load` calls run before `metadata.json` is opened at `:375`, so a restored pickle would
  indeed execute before any metadata validation.
- No forward guard. `Back-End/tests/test_suite_honesty.py:115-137` tests only that the required
  set and the loader's `REQUIRED_FILES` tuple do not name a pickle; `:158-175` inspects
  `run_training.py` source for `pickle.dump` and the three names. Neither notices an optional
  tracked pickle, and a grep for `ls-files` across `Back-End/tests/` returns nothing.

Where it breaks.

- The history residue carries nothing confidential and costs nothing. The fourteen blobs total
  about 162 KB, and their contents are the model coefficients, the Platt pair and the serving
  state, every one of which the repository publishes in the clear as checksummed JSON in the
  same build directories. So "from any clone, forever" has no disclosure consequence and no size
  consequence. Its only effect is to save an attacker the trouble of crafting a payload they
  would have to craft anyway, since a benign sklearn Pipeline is not an exploit.
- The pull request path grants no capability that CI does not already grant.
  `.github/workflows/ci.yml:122` runs `python -m pytest Back-End/tests` against the pull
  request's own checkout, so a hostile pull request already executes arbitrary attacker Python
  from `conftest.py` or any test module, pickle or no pickle. The workflow declares
  `permissions: contents: read` at `:37-38` and holds no secrets, so there is nothing on the
  runner to take. The marginal risk of the fallback over that unavoidable baseline is
  approximately nil, which the finding does not say.
- Both `SECURITY.md` anchors are wrong. The quoted sentence about `git rm` is at
  `SECURITY.md:108-109`, not `:110-113`. More importantly, `SECURITY.md:97-100` is the checksum
  and parity passage and describes no scenario at all; the sentence this finding actually
  contradicts is `SECURITY.md:124-125`, "The residual exposure is therefore a local file a
  person put there themselves, not a file that arrives over a pull request". That sentence is
  false as written and the finding earned it, but it cited neither of the lines that carry it.
- The regression label does not hold. Tracked pickles at 4be4a16: zero. Tracked pickles at HEAD:
  zero. The state of the code today is identical to the state round 1 praised, so nothing
  regressed; only the history differs, and the history is not the code. Worse for the premise,
  `git show 4be4a16:.gitignore` has `*.pkl` at `:11` with no negations and zero tracked pickles,
  while `.github/workflows/ci.yml:5-8` records that "a clean clone could not start the API at
  all, and that had been true since 2026-09-08". Round 1's strength was therefore a symptom of a
  clone that could not serve, not a security property that has since been given up.
- The named path is narrower than the real one, in a way that undercuts the review's own first
  fix. An attacker does not need `20260908T201337Z_53ec040`; a new `artifacts/` subdirectory
  containing three pickles plus a `CURRENT` flip reaches the same branch. Deleting the stub
  directory would close nothing. Only deleting the fallback would, which is the review's second
  suggestion and the one worth keeping.
- `.gitignore` was never a control against intent. Checking an old revision's copy of a path
  back out stages it, and so does adding it with the force flag; the throwaway repository
  demonstration is correct but proves something `.gitignore` never claimed. The honest statement
  is that no automated check asserts the tracked set is pickle free, which the review also says
  and which is the part worth acting on.

**Corrected severity: Nice to fix.** Two cheap and worthwhile items survive: correct
`SECURITY.md:108-109` to say the pickles are out of the tree and permanently in the history, and
correct `SECURITY.md:124-125`, which is false as written. The three line `git ls-files` test is
good hygiene. Deleting the fallback at `bundle.py:367-372` and `:34` is the only change that
closes the execution path, and it is worth doing on tidiness grounds. None of it is a live hole,
because the capability it would remove is strictly contained by the code execution a pull
request already has on the runner, with read only permissions and no secrets.
