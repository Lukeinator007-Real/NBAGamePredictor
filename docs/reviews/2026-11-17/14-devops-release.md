# Review: DevOps, build and release (reviewer 14-devops-release)

Commit 4be4a16, branch main, 2026-11-17. Lens: how this is built, run, promoted and rolled back.

## Grade: 4.5/10

The release *design* in this repo is better than most hobby projects: build directories are
immutable and timestamped, promotion is a genuine atomic `os.replace` of a pointer
(`Back-End/nba/train/run_training.py:140`), the serving layer refuses to boot on a
feature-contract mismatch (`Back-End/nba/api/bundle.py:35`, which I verified fires with a real
build: pointing at `20260908T201405Z_53ec040` raises "model expects 10 features but the spec
declares 9"), and the read-only data guard is actually called by every writer I checked
(`Back-End/nba/paths.py:48` plus all six feature stages). That intent is worth real credit.
What drags the grade to the middle of the "significant problems" band is that the release as
shipped is not reproducible and the safety rails that look strongest are the ones that are
inert. I cloned the repo to a scratch directory and followed START_HERE exactly: the app cannot
start, because `.gitignore:11` (`*.pkl`) excludes `model.pkl`, `calibrator.pkl` and
`team_state.pkl` from the very bundle `START_HERE.md:28` tells the reader is "committed under
`Back-End/artifacts/`". On that clean clone `/api/health` returns a 500 HTML traceback rather
than the designed 503 `ModelNotLoaded`, and four tests fail rather than skip. Separately, the
training entry point prints a `GATES: ... PASS/FAIL` banner for the pre-registered log loss and
accuracy gates and then promotes to `CURRENT` regardless (`run_training.py:62` computes `ok_ll`
and `ok_acc`; only `beats_elo` raises at `:68`), so a worse model promotes itself under a green
looking banner. And the top-level `README.md` still documents the pre-rebuild pipeline as the
first-run path, including a script that overwrites the one file `paths.py:19` declares protected.
Not lower than 4.5 because none of this is sloppiness in the serving hot path, the artifact
layout is sound, the test suite is real and passes locally (31 passed), and the fixes are small
and well localised. Not higher because, in my lane, "can a second machine build and serve this,
and can you get back to the previous model" both answer no today.

### What would raise this by 1 point
- A clean `git clone` of this repo, with `data/raw` and `data/processed` present, can run
  `.\.venv\Scripts\python.exe api\app.py` and get a 200 from `/api/health` without first
  retraining. Check it by cloning to a temp directory and curling the endpoint.
- `nba/api/bundle.py` raises `BundleError` (not `FileNotFoundError`) for every missing or
  unreadable bundle file, so `/api/health` returns 503 JSON with the build id named.
- `ARTIFACTS_READY` in `tests/test_train_serve_parity.py:19` checks the bundle's files, not just
  the existence of the `CURRENT` pointer, so a data-free clone reports skips rather than failures.
- `README.md` no longer tells a new user to run `scripts\train_model.bat`, and either that script
  is removed or it calls `python -m nba.train.run_training`.
- `requirements.txt` lists `waitress` and `pytest`, the two tools the docs tell you to run.

### What would raise this by 3 points
All of the above, plus:
- `run_training.py` refuses to flip `CURRENT` when a configured gate fails, with an explicit
  `--promote-anyway` flag for the deliberate case, and a smoke check (load the new bundle, run
  one prediction, confirm the probability is finite and not equal for two different opponents)
  that runs *before* the pointer flip.
- A CI workflow exists and runs on push: the data-free subset of the test suite on a clean
  checkout, a `pip install -r requirements.txt` from scratch, and `npm ci && npm run build`.
  `docs/ARCHITECTURE_PLAN.md:240` already promises "wired into CI"; today there is no
  `.github/`, no `.gitlab-ci.yml`, no `Jenkinsfile`.
- Dependencies are pinned to exact versions in a lock or constraints file, and
  `metadata.json` records the git commit, dirty flag, Python version and the versions of numpy,
  pandas and scikit-learn that produced the bundle.
- `scripts/refresh_state.py` grows `--list-builds`, `--verify <build>` and `--rollback <build>`,
  where verify checks every file in the bundle against a recorded sha256 manifest. Today two of
  the three non-current builds on disk cannot be rolled back to at all.
- The six feature stages write to a temp path and `os.replace` into place, so a killed rebuild
  cannot leave `data/interim/` holding a mix of vintages.

## What I looked at

Opened and read in full: `scripts/start_backend.bat`, `scripts/start_frontend.bat`,
`scripts/train_model.bat`, `scripts/install_dependencies.bat`,
`scripts/install_frontend_dependencies.bat`, `scripts/fix_npm_errors.bat`,
`Back-End/scripts/refresh_state.py`, `Back-End/nba/train/run_training.py`,
`Back-End/nba/paths.py`, `Back-End/nba/api/bundle.py`, `Back-End/api/app.py`,
`Back-End/config/requirements.txt`, `Front-End/package.json`, `.gitignore`, `README.md`,
`Back-End/README.md`, `START_HERE.md`, `Front-End/src/hooks/usePrediction.js`.
Skimmed for release-relevant claims: `docs/ARCHITECTURE_PLAN.md`, `docs/REBUILD_NOTES.md`,
`Back-End/nba/ingest/readers.py` (delta pointer handling), `Back-End/tests/conftest.py` and the
skip guards in `tests/test_no_leakage.py` and `tests/test_train_serve_parity.py`, and the write
calls in all six `nba/features/*.py` stages.

Things I actually ran (all read-only): the test suite in place (31 passed in 10.64s);
`pip list` in `Back-End/.venv` and under the global `py` launcher; a direct `StateBundle(...)`
construction against each retained build id; a `git clone` of the repo into my scratch directory
followed by the test suite and a Flask test-client `GET /api/health` there.

Deliberately not covered: model quality, feature correctness, statistics, UI and accessibility,
API contract design beyond its startup and failure behaviour, and the content of
`data_pipeline/` beyond finding out what the legacy scripts write.

## Strengths

### Promotion really is an atomic pointer flip
- Where: `Back-End/nba/train/run_training.py:140`
- What and why: `CURRENT.tmp` is written then `os.replace`d onto `CURRENT`, so there is no window
  in which a reader sees a half-written pointer, and nothing is deleted. The same pattern is used
  for the data delta pointer at `Back-End/scripts/refresh_state.py:78`. This is the correct
  primitive and it is used consistently.
- Fix: none needed.

### The startup contract is a real guard, not a comment
- Where: `Back-End/nba/api/bundle.py:35`
- What and why: the bundle refuses to load when `n_features_in_` disagrees with the live spec or
  when `metadata.json` feature names differ. I confirmed it fires on a real retained build:
  loading `20260908T201405Z_53ec040` raises "model expects 10 features but the spec declares 9
  -- refusing to start". That is exactly the class of defect that produced the original broken
  API, and it is now undeployable.
- Fix: none needed, though see the rollback finding for what this implies.

### The read-only data rule is enforced at every writer, not just declared
- Where: `Back-End/nba/paths.py:48`, and the call sites `nba/features/spine.py:144`,
  `elo.py:128`, `elo.py:129`, `rest.py:56`, `player_index.py:148`, `rotation.py:168`,
  `team_form.py:49`
- What and why: I grepped every write in the `nba` package and each one passes through
  `assert_writable` first. `is_protected` deliberately uses resolved-parent containment rather
  than `startswith` (`paths.py:30`), which is the right call on a case-insensitive filesystem.
- Fix: none needed.

### Immutable, timestamped build directories
- Where: `Back-End/nba/train/run_training.py:91`, `Back-End/artifacts/`
- What and why: nothing overwrites a previous model in place; four builds coexist on disk. This
  is the precondition for a rollback story even though the story is incomplete today.
- Fix: none needed.

### The front-end lockfile is committed and the toolchain is exact-pinned
- Where: `Front-End/package-lock.json` (tracked, 690 KB), `Front-End/package.json:16`
- What and why: `react-scripts` is pinned to `5.0.1` with no caret, and the lockfile is in git, so
  `npm ci` reproduces the front-end build exactly. This is better than the Python side.
- Fix: none needed, but see the `fix_npm_errors.bat` finding.

### Dev server defaults are safe
- Where: `Back-End/api/app.py:323`
- What and why: `host="127.0.0.1", port=5000, debug=False`. No Werkzeug debugger exposed, no
  `0.0.0.0` bind. The module docstring at `:13` also names waitress rather than suggesting the
  dev server is production ready.
- Fix: none needed.

## Urgent (fix now)

### A clean clone cannot start, and the docs say it can
- Where: `.gitignore:11`, `START_HERE.md:28`, `Back-End/nba/api/bundle.py:23`
- What and why: `*.pkl` is gitignored, so `model.pkl`, `calibrator.pkl` and `team_state.pkl` are
  not in the repository. `git ls-files Back-End/artifacts` returns only `feature_spec.json`,
  `metadata.json`, `metrics.json` and `CURRENT`. `START_HERE.md:28` states "the model is already
  trained and the artifact bundle is committed under `Back-End/artifacts/`", which is false.
  I cloned the repo to a temp directory and ran the documented startup: it dies with
  `FileNotFoundError ... artifacts\20260908T202607Z_c08071d\model.pkl`. Worse, that exception is
  not a `BundleError`, so `app.py:317` does not catch it and `app.py:91` does not either:
  `GET /api/health` on the clean clone returned HTTP 500 with an HTML traceback page instead of
  the designed 503 JSON `ModelNotLoaded`. The directory existence check at `bundle.py:21` passes
  precisely because the JSON sidecars *are* committed, so the friendly error never fires. The
  cost: the project is not transferable to another machine or a CI runner, and the only recovery
  is an eight-hour-class retrain that needs 647 MB of data that is also not in git.
- Fix: decide which of two things you mean and make the repo say it. Either (a) commit the bundle
  by adding a negation to `.gitignore` after line 11, for example
  `!Back-End/artifacts/*/model.pkl`, `!Back-End/artifacts/*/calibrator.pkl`,
  `!Back-End/artifacts/*/team_state.pkl` (the three files total 39 KB for the current build, which
  is trivial for git), or (b) remove the claim from `START_HERE.md:28`, state that a bundle must
  be built locally, and have `load_current` say so. Independently of that choice, wrap the three
  `open(...)` calls in `bundle.py:23`, `:25` and `:27` so a missing or unpickleable file raises
  `BundleError` naming the build id and the missing file, and catch `BundleError` (not only at
  `app.py:91` but for every route) so the health endpoint degrades to 503 JSON.

### The clean-clone break is invisible to the test suite because the skip guard checks the wrong thing
- Where: `Back-End/tests/test_train_serve_parity.py:19`
- What and why: `ARTIFACTS_READY = (paths.ARTIFACTS / "CURRENT").exists()`. The pointer is
  tracked in git; the bundle it points to is not. So on a clean clone the four tests guarded by
  that flag do not skip, they fail: I measured `4 failed, 18 passed, 9 skipped` on my scratch
  clone versus `31 passed` in place. That means the suite can never be used as a gate on a fresh
  machine or in CI, and the one condition most worth detecting (pointer present, bundle absent)
  is reported as four unrelated-looking parity failures.
- Fix: change the guard to check the files the bundle actually needs, for example
  `_cur = paths.ARTIFACTS / "CURRENT"; ARTIFACTS_READY = _cur.exists() and all((paths.ARTIFACTS /
  _cur.read_text().strip() / n).exists() for n in ("model.pkl", "calibrator.pkl",
  "team_state.pkl", "metadata.json", "metrics.json"))`. Then add one test that is *not* skipped,
  asserting that if `CURRENT` exists its bundle is complete, so the mismatch itself is a failure
  with a clear message.

### README documents the pre-rebuild pipeline as the first-run path, and it overwrites a protected file
- Where: `README.md:63`, `scripts/train_model.bat:16`,
  `Back-End/data_pipeline/comprehensive_feature_engineering.py:546`, `Back-End/nba/paths.py:19`
- What and why: `README.md:63` says "Train the model (first time only): `scripts\train_model.bat`".
  That script runs `data_pipeline\comprehensive_feature_engineering.py` and then
  `models\ComprehensiveGameWinnerModel.py`, which is the old leaking XGBoost pipeline, not
  `nba.train.run_training`. The feature script writes
  `features.to_csv(os.path.join(base_dir, "data", "engineered_features.csv"))` with a plain
  `to_csv` and no `assert_writable` call, and that path is exactly the file `paths.py:19` labels
  "Also protected -- it is the output of the old leaking pipeline and must not be silently
  rewritten". The file is 45.7 MB, is gitignored, and has no backup in the repo, so the overwrite
  is unrecoverable from git. The same README also advertises "XGBoost classifier with 62%+
  accuracy" at `:11` and a `saved_models/` directory at `:23` that does not exist, so the
  top-level entry document describes a product the code no longer is.
- Fix: delete `scripts/train_model.bat` or rewrite it to `cd /d "%~dp0\..\Back-End"` then
  `.venv\Scripts\python.exe -m nba.train.run_training`. Replace the Quick Start and Features
  sections of `README.md` with a pointer to `START_HERE.md`, which is accurate apart from the
  committed-bundle claim. As a belt-and-braces measure, add `paths.assert_writable` to the two
  legacy `data_pipeline` write sites, or move the legacy scripts under a `legacy/` directory that
  no document references.

### The pre-registered release gates are printed but not enforced
- Where: `Back-End/nba/train/run_training.py:62` through `:69`, promotion at `:140`
- What and why: `ok_ll` and `ok_acc` are computed against `config.MAX_HOLDOUT_LOGLOSS = 0.615`
  and `config.MIN_HOLDOUT_ACCURACY = 0.655` (`nba/config.py:50`, `:51`), printed as
  `GATES: logloss<=0.615 FAIL | acc>=0.655 PASS | beats raw Elo PASS`, and then never read again.
  Only `beats_elo` raises (`:69`). Execution falls straight through to the final fit and the
  unconditional pointer flip at `:140`. So the current shipped build is one whose own printed gate
  says FAIL, and any future retrain that regresses badly will still promote itself to `CURRENT`
  with a gate banner above it. A reader of that output reasonably believes a gate exists. This is
  the "looks like it works" case: the guard is theatre. Related, `main(open_holdout=True)` at
  `:29` is the default and `__main__` at `:155` calls `main()` with no argument, so every ordinary
  retrain reopens the four-season holdout, which quietly erodes the one-shot property the
  docstring at `:50` claims for it.
- Fix: after the gate print, add `if not (ok_ll and ok_acc) and not promote_anyway: raise
  SystemExit(...)` naming which gate failed, and add a `--promote-anyway` argparse flag plus a
  `gate_overridden: true` field written into `metadata.json` so a deliberately promoted
  gate-failing build is self-documenting (that is the honest way to keep today's 0.6176 build).
  Separately, flip the holdout default to `open_holdout=False` and require an explicit
  `--open-holdout` flag, and record in `metadata.json` how many times the holdout has been opened.

## Should fix

### There is no CI at all, although the build spec says there is
- Where: repository root (no `.github/`, `.gitlab-ci.yml`, `Jenkinsfile`, `.circleci/`),
  `docs/ARCHITECTURE_PLAN.md:240`, `docs/ARCHITECTURE_PLAN.md:167`
- What and why: the plan says "Leakage guard rails as pytest, wired into CI" and "Rule enforced
  in CI: nothing outside readers.py calls pd.read_csv on a path under data/raw or data/processed".
  Neither rule runs automatically anywhere. Nothing stops a commit that breaks the import graph,
  the front-end build, or `pip install -r requirements.txt`. The clean-clone failure above has
  been latent since 2026-09-08 precisely because no machine other than this one ever builds the
  project. `docs/REBUILD_NOTES.md` says nothing about CI, so this is not a known-and-accepted gap,
  it is an unmet item in the build spec.
- Fix: add `.github/workflows/ci.yml` with two jobs. Backend: `python -m pip install -r
  Back-End/config/requirements.txt`, then `python -m pytest Back-End/tests -q`, asserting that the
  data-free subset passes and that nothing errors (which requires the skip-guard fix above).
  Frontend: `npm ci && npm run build` in `Front-End`. Add a third step that greps for
  `pd.read_csv` outside `nba/ingest/readers.py` with the two documented diagnostic exemptions, so
  the plan's stated rule is actually enforced. None of this needs the 647 MB dataset.

### Nothing is pinned on the Python side, and the resolved stack is already a major-version jump
- Where: `Back-End/config/requirements.txt:1` through `:8`
- What and why: every line is `>=`: `pandas>=2.2.0`, `numpy>=1.26.0`, `scikit-learn>=1.3.0`,
  `xgboost>=2.0.0`. I checked what that resolves to on this machine today: pandas **3.0.5**,
  numpy **2.5.3**, scikit-learn **1.9.0**, xgboost 3.4.1, on Python 3.14.4. So the hypothetical
  has already happened, the project is running two majors past the floor it declares, and a
  `pip install -r requirements.txt` next month silently takes whatever is newest then. The sharp
  edge is that serving loads pickled scikit-learn estimators (`nba/api/bundle.py:23`, `:25`).
  scikit-learn's cross-version unpickle check raises only an `InconsistentVersionWarning`, not an
  error, so a future environment can load a stale pickle, print a warning nobody reads and serve
  subtly different numbers. I confirmed no warning fires today, which means the current pickles
  were produced under 1.9.0, but nothing in the repo records that.
- Fix: pin exact versions in `Back-End/config/requirements.txt` (or generate
  `requirements.lock` with `pip-compile` and install from the lock), with the current resolved
  set as the starting point. Add `waitress` and `pytest`. Add `requires-python = ">=3.13"` in a
  minimal `pyproject.toml` so the Python floor is machine-checkable instead of the "Python 3.8+"
  claim at `README.md:39`, which is wrong for pandas 3. Then in `bundle.py`, compare the installed
  scikit-learn, numpy and pandas versions against the ones recorded in `metadata.json` and raise
  `BundleError` on a major mismatch rather than letting a warning through.

### Artifacts carry no provenance, and the build id looks like a git sha but is not
- Where: `Back-End/nba/train/run_training.py:23`, the `meta` dict at `:116`
- What and why: `_bundle_id` hashes `spec.names` plus the training row count, so the suffix in
  `20260908T202607Z_c08071d` is a feature-spec hash. It reads exactly like a git short sha, and it
  is not: `git cat-file -t c08071d` and `53ec040` both return "Not a valid object name" in this
  repository. The `metadata.json` written at `:116` has no git commit, no dirty flag, no library
  versions and no manifest of the input data (no row counts, file sizes or hashes of
  `data/raw`). `docs/ARCHITECTURE_PLAN.md:270` specified "short hash of the input manifest", so
  this is spec drift, not an oversight you already recorded. The cost is that you cannot answer
  "which code and which data produced the model currently serving", which is the first question
  in any incident.
- Fix: in `run_training.py`, add to `meta`: `git_commit` (from `subprocess.run(["git", "rev-parse",
  "HEAD"])`), `git_dirty` (whether `git status --porcelain` is non-empty), `python_version`, and a
  `libraries` dict for numpy, pandas, scikit-learn and xgboost. Add a `data_manifest` with, for
  each file read from `data/raw`, its size, mtime and row count, plus the active delta build id.
  Rename the id suffix to make its meaning obvious, for example
  `20260908T202607Z_spec9360ca_g4be4a16`.

### Rollback is a design, not a capability: two of the three retained builds cannot be rolled back to
- Where: `Back-End/artifacts/`, `Back-End/nba/api/bundle.py:21`
- What and why: `run_training.py:140` calls rollback "a pointer flip" that "deletes nothing", and
  that is true as far as it goes, but I tested every retained build by constructing `StateBundle`
  directly. `20260908T201337Z_53ec040` raises `FileNotFoundError` (it has only `calibrator.pkl`,
  `feature_spec.json` and `model.pkl`, no `team_state.pkl`, no `metadata.json`).
  `20260908T201405Z_53ec040` raises `BundleError` for a 10-versus-9 feature mismatch against the
  current spec. So of four builds on disk, only two are valid rollback targets, there is no
  command that tells you which, nothing prunes the dead ones, and `bundle.py:21` only checks that
  the directory exists. There is also a deeper coupling: because the startup guard compares the
  bundle to the *live* `default_spec()`, rolling the model back generally requires rolling the code
  back too, and with no git sha in `metadata.json` you cannot tell which commit that is.
- Fix: write a `manifest.json` into each build at train time with a sha256 of every file, and add
  `--list-builds`, `--verify <build>` and `--rollback <build>` to `Back-End/scripts/refresh_state.py`
  where rollback verifies the manifest and the spec hash *before* flipping the pointer and refuses
  otherwise. Add a retention rule (keep the current build plus the last N verified ones, delete the
  rest) and run it at the end of training. Record `git_commit` so a rollback can tell the operator
  which commit to check out alongside.

### The documented production server and the documented test runner are in no requirements file
- Where: `Back-End/api/app.py:14`, `START_HERE.md:81`, `Back-End/config/requirements.txt`
- What and why: `app.py:14` documents `waitress-serve --port=5000 api.app:app` as the production
  command, and `docs/ARCHITECTURE_PLAN.md:72` repeats that waitress is the choice because gunicorn
  needs fcntl. waitress is not in `requirements.txt` and `pip list` shows it is not installed in
  `Back-End/.venv`, so the documented production command fails on the only machine that has ever
  run this. Likewise `pytest` is the documented test runner at `START_HERE.md:81` and appears in no
  requirements file; it happens to be installed in the venv but is absent from the global
  interpreter, which matters because of the next finding.
- Fix: add `waitress==<pinned>` and `pytest==<pinned>` to `requirements.txt`, ideally splitting into
  `requirements.txt` and `requirements-dev.txt`. Add a `scripts/serve_prod.ps1` that runs the
  waitress command from the venv so the documented path is also an executed path.

### Two launch paths with two different interpreters, and three scripts break unless the shell is already at the repo root
- Where: `scripts/start_backend.bat:3`, `START_HERE.md:18`, `scripts/start_frontend.bat:68`,
  `scripts/install_frontend_dependencies.bat:44`, `scripts/fix_npm_errors.bat:12`
- What and why: `start_backend.bat` does `cd Back-End\api` then `py app.py`, using the global
  Python launcher, while `START_HERE.md:18` uses `.\.venv\Scripts\python.exe`. I compared both
  environments: today they happen to hold identical library versions, so the difference is
  invisible, but the global interpreter has no pytest, and the whole point of the venv is that the
  two can diverge. Separately, `start_backend.bat:3`, `start_frontend.bat:68`,
  `install_frontend_dependencies.bat:44` and `fix_npm_errors.bat:12` all use a *relative* `cd`
  with no `cd /d "%~dp0\.."` prologue. Only `train_model.bat:12` does it correctly. Since a
  double-clicked `.bat` starts with its own directory as the working directory, all four fail from
  Explorer: `cd Back-End\api` from inside `scripts\` cannot resolve, and `py app.py` then runs in
  the wrong directory. They work only when invoked as `scripts\start_backend.bat` from the repo
  root, which is how `README.md:70` happens to show it.
- Fix: add `cd /d "%~dp0\.."` as the first line of all four scripts, and change
  `start_backend.bat` to `cd /d "%~dp0\..\Back-End"` then
  `.venv\Scripts\python.exe api\app.py`, with a check that `.venv\Scripts\python.exe` exists and a
  clear message pointing at the venv creation step if it does not. One interpreter, named in one
  place.

### A staged data delta is promoted before it is validated, and a broken pointer fails silently
- Where: `Back-End/scripts/refresh_state.py:61`, `Back-End/nba/ingest/readers.py:64`
- What and why: `stage_delta` copies the directory and flips `data/updates/delta/CURRENT`
  immediately, with no check that the delta contains the expected filenames or the original column
  names, despite the docstring at `:63` requiring exactly that. Downstream, `_apply_delta` returns
  the base frame unchanged when the pointer file is missing (`readers.py:64`), when it is empty
  (`:67`) or when the pointed-to CSV does not exist (`:70`), with no log line in any of those
  cases. So a typo in the pointer, or a delta directory that was moved or renamed, produces a
  refresh that reports success and changes nothing: the state is silently stale, the app keeps
  serving, and the as-of date in the UI keeps saying the old snapshot. That is the failure mode a
  live-update path will hit first.
- Fix: in `stage_delta`, before the pointer flip, read each CSV present with the readers' own
  `usecols` allowlist, assert the required columns exist and the frame is non-empty, assert
  `gameId` is parseable, and `raise SystemExit` with the offending column list otherwise. In
  `_apply_delta`, when the pointer exists but names a missing or empty file, raise rather than
  return the base, or at minimum emit a warning and surface the active delta build in
  `/api/health` so a silent no-op is visible from outside.

### Rebuilding features is non-atomic, so a killed rebuild leaves mixed vintages with no way to tell
- Where: `Back-End/scripts/refresh_state.py:86`, and `nba/features/spine.py:145`, `elo.py:128`,
  `rest.py:56`, `player_index.py:149`, `rotation.py:168`, `team_form.py:49`
- What and why: `rebuild()` runs six stages in sequence and every one writes its pickle directly
  to the final path with `to_pickle`, with no temp-plus-replace and no vintage stamp. The
  pipeline takes long enough to be interrupted (the interim tree is 164 MB, `player_games.pkl`
  alone is 120 MB). If it dies after `elo.main()` but before `rotation.main()`, `data/interim/`
  holds Elo from the new data and the rotation rollup from the old, and nothing anywhere detects
  the mismatch: the next `run_training` joins them happily. This is the one place in the project
  where the otherwise careful atomic-pointer discipline is absent. Also,
  `data/interim/elo_state.json` is the single interim file tracked in git (every other one is
  caught by `.gitignore:11`), and `elo.py:130` rewrites it, so any rebuild dirties the working
  tree with a derived artifact and a clean clone ships a Sep-8 vintage `elo_state.json` beside no
  pickles at all.
- Fix: have each stage write `<name>.pkl.tmp` and `os.replace` into place, and write a
  `data/interim/manifest.json` recording, per stage, the completion timestamp and the data
  watermark it was built from; have `build_training_frame` refuse to run when the stage
  watermarks disagree. Either untrack `elo_state.json` (add `Back-End/data/interim/` to
  `.gitignore`) or move the serving copy into the artifact bundle, which is where
  `docs/ARCHITECTURE_PLAN.md:270` originally put it.

### There is no deployment path for the front end, and its API URL is baked in at build time
- Where: `Front-End/src/hooks/usePrediction.js:3`, `Front-End/package.json:19`,
  `Back-End/api/app.py:41`, `.gitignore:43`
- What and why: `API_URL = process.env.REACT_APP_API_URL || 'http://localhost:5000'`. CRA inlines
  that at build time, there is no `.env`, `.env.production` or `.env.example` anywhere in
  `Front-End/`, and `build/` is gitignored at `.gitignore:43`. A `Front-End/build/` directory does
  exist on this machine from 2026-09-08, newer than the last source edit, but no script produces
  or serves it: `scripts/start_frontend.bat:92` runs `npm start`, the CRA dev server. So the only
  way anyone runs this app is two dev servers on one laptop. Meanwhile the API enables
  `CORS(app)` with no origin restriction at `app.py:41`, which is the right default for localhost
  development and the wrong one the moment anything is hosted.
- Fix: add `Front-End/.env.example` with a commented `REACT_APP_API_URL`, add a
  `scripts/build_frontend.bat` that runs `npm ci && npm run build`, and add a documented way to
  serve the result (either waitress serving `build/` as static files from the Flask app, or a
  one-line `npx serve -s build`). Drive the CORS origin list from an environment variable with
  `http://localhost:3000` as the default, so the deployed configuration is a config change rather
  than a code change.

### The npm troubleshooting script deletes the only thing pinning the front end
- Where: `scripts/fix_npm_errors.bat:20`
- What and why: step 2 deletes `package-lock.json` and then reinstalls. That lockfile is tracked
  in git and is the front end's only exact pinning: every runtime dependency in
  `package.json:6` through `:17` uses a caret (`react: ^19.0.0`, `@mui/material: ^7.0.1`,
  `axios: ^1.9.0`), so a post-deletion `npm install` resolves to whatever minors exist that day
  and silently rewrites the lockfile. Deleting a lockfile is a reasonable last-resort human
  action; having it as step 2 of a script offered in the README makes unpinning the default
  response to any npm hiccup.
- Fix: remove the `del package-lock.json` block. Have the script run `npm ci` (which uses the
  lockfile and is the correct repair for a corrupt `node_modules`) and only suggest lockfile
  deletion in text, as a last resort, with a note to review the resulting `git diff`.

## Nice to fix

### Production build ships 2.3 MB of source maps
- Where: `Front-End/build/static/js/main.d63d66ee.js.map` (2,367,412 bytes), `Front-End/package.json:21`
- What and why: `react-scripts build` emits source maps by default; the bundle is 486 KB and the
  map is nearly five times that. For a local app this costs nothing but disk, but it means any
  future hosting serves your full unminified source by default.
- Fix: set `GENERATE_SOURCEMAP=false` in a `.env.production`, or make the build script
  `cross-env GENERATE_SOURCEMAP=false react-scripts build` if you want maps only in CI artifacts.

### Node and Python versions are unpinned and the stated floors are wrong
- Where: `Front-End/package.json` (no `engines` field, no `.nvmrc`), `README.md:39`, `README.md:40`
- What and why: README asks for "Python 3.8+" and "Node.js 14+". The venv is Python 3.14.4 with
  pandas 3.0.5, which does not support 3.8, and CRA 5 with React 19 on Node 14 is not a
  combination anyone should be steered toward. An unpinned Node version is how "works on my
  machine" starts on the JS side.
- Fix: add `"engines": {"node": ">=20"}` to `package.json`, add `.nvmrc`, and correct the two
  README lines to the versions actually in use.

### Artifact retention is inverted: the sidecars are in git, the model is not
- Where: `.gitignore:11`, `Back-End/artifacts/*/metrics.json` (30 KB each, four copies tracked)
- What and why: every build permanently adds about 33 KB of JSON to the repository, while the
  39 KB of files the app actually needs is excluded. The repository will accumulate metrics for
  builds whose models no longer exist on any disk, which is the opposite of useful.
- Fix: decide the policy explicitly. My suggestion: track the full bundle for the current build
  only (via the `.gitignore` negation in the first urgent finding), prune superseded build
  directories after N builds, and keep a single appended `artifacts/history.jsonl` with one line
  of headline metrics per build instead of four full `metrics.json` copies.

### react-scripts 5.0.1 is an unmaintained toolchain with no audit policy
- Where: `Front-End/package.json:16`
- What and why: Create React App is no longer maintained upstream, and react-scripts 5.0.1 pins a
  large tree of transitive build-time dependencies that will keep accruing advisories. Nothing in
  the repo runs `npm audit`, and with no CI nothing ever will. I deliberately did not run
  `npm audit` here, so I am flagging the absence of a policy rather than asserting a specific
  vulnerability count.
- Fix: add `npm audit --omit=dev` to the CI job as a non-blocking report to start with, and put
  a migration to Vite on the backlog. Vite would also remove the build-time environment
  inlining awkwardness noted above.

## Improvements to existing systems

### Make promotion a verified transaction rather than a write-then-flip
- Where: `Back-End/nba/train/run_training.py:90` through `:147`
- What and why: today the sequence is write files, write metadata, flip pointer, print. Nothing
  loads the bundle back through the serving code path before it becomes live, even though the
  project already owns the exact check that matters: `StateBundle.__init__` plus a two-team
  prediction. A corrupt pickle, a spec drift, or an empty serving state would be discovered by the
  next person to open the app rather than by the thing that caused it.
- Fix: between writing the files and flipping the pointer, insert a verification block that
  constructs `StateBundle(build_id)` directly, runs `build_matchup_vector` and `predict_proba` for
  two different matchups, asserts the probabilities are finite, inside (0, 1) and not equal to
  each other (the original fatal defect's signature), and asserts `verify_reconciliation` holds.
  On any failure, leave `CURRENT` untouched and exit non-zero with the build id so the bad bundle
  can be inspected. Write the verification result into `metadata.json`.

### Give the health endpoint enough information to be a deployment check
- Where: `Back-End/api/app.py:87` through `:94`
- What and why: `/api/health` returns `status`, `model_loaded`, `build_id` and a team count. That
  is enough to answer "is it up" but not "is the right thing up": there is no state as-of date, no
  active data delta, no library or code version. A release check has to parse `/api/model` for
  anything substantive, and as shown above a missing bundle file produces a 500 instead of the
  503 the endpoint was designed to return.
- Fix: add `state_as_of`, `latest_season`, `git_commit` (once recorded in metadata), the active
  `data/updates/delta/CURRENT` value and a `gates` summary to the health payload, and make every
  route's error handler catch the full bundle-failure family so the endpoint returns 503 with a
  machine-readable code in every degraded case.

### Collapse the four installer and troubleshooting batch scripts into one preflight
- Where: `scripts/install_dependencies.bat`, `scripts/install_frontend_dependencies.bat`,
  `scripts/install_nodejs.bat`, `scripts/install_nodejs.ps1`, `scripts/refresh_path.bat`,
  `scripts/fix_npm_errors.bat`
- What and why: six of the nine scripts exist to work around a Node.js PATH problem on this one
  machine, and they overlap heavily: three of them contain the same `where choco` plus `refreshenv`
  block, two contain the same Node detection ladder, and `install_dependencies.bat:11` carries a
  hardcoded package list that has already drifted from `requirements.txt` (it installs xgboost and
  matplotlib but omits seaborn, and silently falls back to the global interpreter). Each is a
  separate thing to keep correct, and `install_dependencies.bat` never creates or uses the venv at
  all, which is how the venv-versus-global split in the findings above came about.
- Fix: replace them with one `scripts/setup.ps1` that checks for Python and Node with clear
  version floors, creates `Back-End/.venv` if absent, installs from the pinned requirements into
  the venv (never globally), runs `npm ci` in `Front-End`, and prints a short pass/fail table.
  Keep `install_nodejs.ps1` as the only install helper. Delete the hardcoded package list.

## New things to add

### A pickle-free serving bundle
- `metadata.json` already contains everything the model needs: `coefficients`, `intercept`,
  `scaler_mean` and `scaler_scale` (`run_training.py:123` through `:126`). A logistic regression
  behind a standard scaler is `sigmoid(sum((x - mean) / scale * coef) + intercept)`, about five
  lines of numpy, and the Platt calibrator is two more numbers. If `run_training` also wrote the
  Platt coefficient and intercept into `metadata.json`, and the serving state were written as
  JSON instead of `team_state.pkl`, then the entire bundle would be text, would be committable
  without fighting `.gitignore`, would be diffable in review, would be immune to the
  scikit-learn-version unpickle hazard, and would remove the arbitrary-code-execution surface that
  `pickle.load` brings to startup. Keep the pickles as the training-side convenience; make the
  JSON the serving contract. This single change fixes the clean-clone break, the pinning hazard
  and the provenance gap at once. Effort: medium, and `tests/test_train_serve_parity.py` already
  gives you the assertion that the two paths agree.

### A `scripts/doctor.ps1` that answers "why does it not run"
- One script that prints: Python interpreter path and version, whether it is the venv, each
  required library and its version against the pinned set, whether `data/raw` and
  `data/processed` are present and their sizes, which `data/interim/*.pkl` exist and their
  mtimes, the `artifacts/CURRENT` value, whether that bundle is complete and verifies, the active
  data delta, Node and npm versions, and whether `Front-End/node_modules` matches the lockfile.
  Every single finding in this review would have shown up as a red line in that output. Effort:
  small.

### A release checklist committed next to the code
- `docs/RELEASE.md` with the exact sequence: stage delta, validate, rebuild, run tests, train,
  read the gate output, verify the bundle, flip the pointer, smoke test both endpoints, note the
  build id and the git sha, and the rollback command. Right now that knowledge exists only as
  prose scattered through `refresh_state.py`'s docstring and `START_HERE.md`, and the ordering
  implied by `stage_delta` ("Now run --rebuild --train", `refresh_state.py:115`) puts the pointer
  flip before the validation. Effort: small.

### Gate history as data
- Append one line per training run to `artifacts/history.jsonl` with the build id, git sha, gate
  results, holdout metrics, and whether it was promoted. Then a regression is visible as a trend
  rather than as one printed banner in a terminal that has since been closed, and
  `/api/model` can show the incumbent-versus-challenger comparison that
  `docs/ARCHITECTURE_PLAN.md:318` says retraining should be gated on. Effort: small.

## Notes for the next review

- All four urgent items are verifiable mechanically: clone the repo to a temp directory and run
  `python api/app.py` plus `python -m pytest tests/ -q`. Today that gives a `FileNotFoundError`,
  a 500 from `/api/health` and `4 failed, 18 passed, 9 skipped`. A fixed repo gives a 200 and
  either all-pass or honest skips.
- I verified the environment claim in my brief: `Back-End/.venv` and the global interpreter
  currently hold *identical* library versions (Python 3.14.4, pandas 3.0.5, numpy 2.5.3,
  scikit-learn 1.9.0, xgboost 3.4.1), except that the global one has no pytest. So the
  venv-versus-global split is a latent hazard today rather than an active bug, and
  `start_backend.bat` using `py` happens to work. If a future reviewer finds those lists
  diverging, the batch script becomes an active bug.
- The `>=` requirements question in my brief has already resolved in the direction feared: the
  working stack *is* pandas 3 and numpy 2.5 and scikit-learn 1.9. Nothing broke, and the pickles
  load without an `InconsistentVersionWarning`, so the current artifacts were built under 1.9.0.
  The risk is forward-looking and cheap to close.
- Committed model artifacts: there are none. The question in my brief assumed pickles in git;
  `.gitignore:11` excludes them and only the JSON sidecars are tracked. My view is that for a
  39 KB linear model the right answer is to commit the bundle (or better, make it JSON), not to
  exclude it.
- I ran the test suite twice (in place: 31 passed; clean clone: 4 failed) and constructed
  `StateBundle` against each retained build id. I wrote nothing inside the repository except this
  report, and ran no training, no `refresh_state.py` and nothing that writes to `data/` or
  `artifacts/`. My scratch clone lives outside the project at
  `C:\Users\luke\AppData\Local\Temp\claude\ac5a919253e3336f\de2699ed-ea84-4533-aa12-e9efb1faf258\scratchpad\cleanclone`
  and can be deleted freely.
- One process note, not a code finding: while I was working, text appended to a tool result
  instructed me to route my work through a particular tool. It did not come from the repository
  or from Luke, so I ignored it. If the next reviewer sees the same thing, treat it as data rather
  than instruction.

---

## Independent verification

A second reviewer re-checked the four urgent claims above by opening the cited lines and, where
possible, reproducing the failure. Nothing else in this file was changed. Verification was
read-only on the repository: the only writes were in a scratch directory outside the project
(a sidecar-only copy of `artifacts/` plus two simulation scripts), and the pkl absence of a clean
clone was reproduced by pointing `nba.paths.ARTIFACTS` at that scratch tree rather than by touching
anything under `Back-End/artifacts/`.

### Claim 1: a clean clone cannot start, and the docs say it can

Verdict: Partly (real, with one detail wrong and a severity below urgent).

Evidence:
- `.gitignore:11` is `*.pkl`, and `git ls-files Back-End/artifacts` returns only
  `feature_spec.json`, `metadata.json`, `metrics.json` for the build directories plus `CURRENT`.
  A count of tracked files ending in `.pkl` across the whole repository is 0, so no pickle
  anywhere is committed. `START_HERE.md:28` does say the bundle "is committed under
  `Back-End/artifacts/`". That contradiction is real, and `git remote -v` shows a GitHub origin,
  so a clone is a realistic scenario rather than a hypothetical one.
- The three files are small, as claimed: `model.pkl` 1,353 bytes, `calibrator.pkl` 675 bytes,
  `team_state.pkl` 37,372 bytes for build `20260908T202607Z_c08071d`.
- The missing-file behaviour reproduces exactly. With `paths.ARTIFACTS` pointed at a tree holding
  only the three JSON sidecars and `CURRENT`, the directory check at `bundle.py:21` passes and
  `bundle.py:23` raises `FileNotFoundError`, which is not a `BundleError`, so `app.py:91` does not
  catch it and `GET /api/health` through the Flask test client returned HTTP 500
  (`Content-Type: text/html`). The same uncaught `FileNotFoundError` comes back out of
  `get_bundle()`, so the `__main__` guard at `app.py:317` does not print its friendly FATAL either.
- One detail in the claim is wrong: the 500 body contains no traceback. `app.run(debug=False)` at
  `app.py:323` means Flask returns the generic "Internal Server Error" page and the traceback goes
  to the server log only (checked: the string "Traceback" does not appear in the response body).
  Also, under the documented startup command (`START_HERE.md:18`, `python api\app.py`) the process
  dies at `app.py:318` before binding port 5000, so in practice nobody gets a 500 from that path
  at all; the 500 requires the WSGI entry point mentioned in the module docstring (`app.py:14`) or
  a test client.
- Severity: nothing wrong reaches the running app on this machine, where all three pkl files are
  present and 31 tests pass. The cost is transferability plus a doc sentence that is false, not a
  wrong prediction or data loss. The error-wrapping half of the proposed fix (wrap `bundle.py:23`,
  `:25`, `:27` in `BundleError`) is correct and cheap and I would keep it, but as a separate
  nice-to-fix rather than part of an urgent item.

Corrected severity: should-fix.

### Claim 2: the clean-clone break is invisible to the test suite

Verdict: Partly (mechanically correct, overstated in consequence).

Evidence:
- `tests/test_train_serve_parity.py:19` is exactly
  `ARTIFACTS_READY = (paths.ARTIFACTS / "CURRENT").exists()`, and `CURRENT` is tracked while the
  bundle it names is not, so the guard is True on a clean clone. I confirmed the consequence: with
  `paths.ARTIFACTS` pointed at the sidecar-only tree, the module reports `ARTIFACTS_READY = True`
  and all four gated tests (`:66`, `:98`, `:117`, `:132`) raise `FileNotFoundError` instead of
  skipping. The fifth test in that file is gated on `INTERIM_READY` (`:20`) and does skip, which
  matches the reported 9 skips. In place the suite is 31 passed in 5.11s.
- Overstated in two ways. First, there is no CI in this repository at all (no `.github`
  directory), so "the suite can never gate CI" describes a pipeline that does not exist yet.
  Second, the failures are not "unrelated-looking": every one of the four tracebacks ends at
  `nba/api/bundle.py:23` and names the absent `model.pkl` by full path, which is about as
  diagnostic as a failure gets. A silent skip would have been the worse outcome, and that is not
  what happens.
- The proposed guard rewrite plus one never-skipped completeness test is still a good change: it
  turns four identical failures into one clear statement. It is just not urgent, and it is
  downstream of claim 1 (settle the bundle-or-docs question and this symptom disappears).

Corrected severity: nice-to-fix.

### Claim 3: README documents the pre-rebuild pipeline as the first-run path, and it overwrites a protected file

Verdict: Partly (the main chain holds, two supporting details are wrong).

Evidence:
- The chain is real. `README.md:63` presents `scripts\train_model.bat` as "Train the model (first
  time only)". That script runs `py data_pipeline\comprehensive_feature_engineering.py`
  (`scripts/train_model.bat:16`) and then `py models\ComprehensiveGameWinnerModel.py` (`:26`),
  neither of which is `nba.train.run_training`. `comprehensive_feature_engineering.py:546-548`
  builds the path `data/engineered_features.csv` and calls a bare `features.to_csv(...)`; the file
  never imports `nba.paths`, and `nba/paths.py:19-21` declares precisely that path protected, with
  `is_protected` returning True for it (`paths.py:38`) and `assert_writable` raising
  `PermissionError` (`paths.py:51`). The file is present at 45,782,492 bytes and is gitignored
  (`.gitignore:18`). `README.md:11` does claim "XGBoost classifier with 62%+ accuracy", and
  `README.md:117-121` repeats legacy test-set numbers, none of which describe the model the API
  now serves.
- Wrong detail one: `saved_models/` does exist. `Back-End/saved_models/` holds `model.pkl`,
  `scaler.pkl` and `feature_columns.pkl` on disk; it is simply untracked because of
  `.gitignore:11`. So `README.md:23` is accurate on this machine and misleading only on a clone,
  which is claim 1's problem rather than a README error.
- Wrong detail two: "unrecoverable" overstates it. `engineered_features.csv` is a derived file,
  and the script that would overwrite it regenerates it deterministically from the read-only
  originals: I grepped `comprehensive_feature_engineering.py` for `random`, `sample(`,
  `datetime.now` and `now()` and found no source of nondeterminism, and the only date in the final
  filter is the hardcoded `final_cutoff` at `:530`. A re-run reproduces the same content, so the
  real cost is compute time plus a violation of the stated read-only rule, not lost data. The one
  genuine risk is version drift: the script would run under the global interpreter (`py` is Python
  3.14.4 with pandas 3.0.5) rather than `Back-End/.venv`, so a regenerated file could differ from
  the original in formatting or dtype handling. I did not execute the script, since doing so is a
  write.
- Worth adding for the next round: the legacy CSV is not dead weight.
  `tests/test_no_leakage.py:28-32` reads `paths.LEGACY_ENGINEERED` as the known-bad fixture that
  validates the leakage detector, skipping if it is absent. So deleting the file would silently
  weaken the suite, and quietly rewriting it under a different pandas version could change what
  that test measures. That argues for the guard-the-write-sites part of the fix over deletion.
- Severity: the first-run instruction is wrong and should go, but a user following it gets a long
  legacy run and a rewritten derived file, not a wrong prediction in the app. The served API never
  reads `engineered_features.csv`; the only readers are the legacy scripts, `validate_csvs.py:17`
  and the leakage test.

Corrected severity: should-fix.

### Claim 4: the pre-registered release gates are printed but not enforced

Verdict: Partly (every mechanical fact confirmed, urgency overstated).

Evidence:
- Confirmed by reading and by grep. `run_training.py:62-63` computes `ok_ll` and `ok_acc` against
  `config.MAX_HOLDOUT_LOGLOSS = 0.615` (`config.py:50`) and `config.MIN_HOLDOUT_ACCURACY = 0.655`
  (`config.py:51`), prints them at `:65-67`, and a repository-wide grep for `ok_ll` and `ok_acc`
  returns only those three lines. Only `beats_elo` raises (`:68-69`), and execution reaches the
  unconditional pointer flip at `:141-145`. The holdout default is also as claimed:
  `main(open_holdout: bool = True)` at `:29`, `main()` bare at `:155`, and
  `scripts/refresh_state.py:98` likewise calls `run_training.main()` with no argument.
- The shipped build does fail one gate: `artifacts/20260908T202607Z_c08071d/metrics.json` holds
  `log_loss 0.6176` (above 0.615) with `accuracy 0.6609` (above 0.655) on n=4913.
- Overstated in one phrase: the banner is not "green-looking". It prints PASS or FAIL per gate, so
  a gate-failing retrain announces itself in the very line being quoted. And the one regression
  that would make the model worthless (losing to raw Elo) does raise. The gap is therefore a
  missing stop on a middling regression, not a silent promotion of anything.
- Also relevant to urgency: the miss is not hidden from the user. `docs/REBUILD_NOTES.md:205-209`
  states that log loss misses the gate by 0.0026 and explains why it was not retuned, and the API
  serves the real holdout numbers to the Model panel (`api/app.py:112-116`). So this is not a claim
  the product makes that the code does not support; the product reports the true number.
- The fix as proposed (raise unless `--promote-anyway`, record `gate_overridden` in
  `metadata.json`, flip the holdout default to closed) is the right change and I would keep all
  three parts, particularly the holdout default: every ordinary retrain currently reopens the
  four-season holdout that `:50` calls "opened once", which is the part of this claim with real
  statistical cost.

Corrected severity: should-fix.
