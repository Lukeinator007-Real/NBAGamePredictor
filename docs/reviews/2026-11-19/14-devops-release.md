# Review: DevOps, build and release (reviewer 14-devops-release), round 2

Commit e7412c2, branch main, 2026-11-19. Lens: how this is built, run, promoted and rolled back.
Round 1 reviewed 4be4a16 and graded 4.5.

## Grade: 6.5/10 (round 1: 4.5)

Two things pinned me at 4.5 in round 1: the project could not be built and served on a second
machine, and nothing but one laptop had ever run its tests. Both are now genuinely fixed, and I
verified both by doing them rather than by reading about them.

I cloned the repository to a scratch directory and started the API against the clone with no
`data/` tree at all. `/api/health`, `/api/model` and `/api/teams` all returned 200 JSON, and
`POST /api/predict {"homeTeam":"BOS","awayTeam":"LAL"}` returned 200 with a real explanation
payload. `/api/health` reported `model_can_predict: true`, build `20261118T162425Z_c08071d`,
30 teams and `state_age_days: 345.9`. Then I repeated the same clone test with an import hook
that raises on any `sklearn` import, and it still served a 200 prediction, which proves the
serving path is now pure text plus numpy and pandas. That is the pickle-free serving bundle I
asked for as a new thing to add in round 1, delivered and measurable.

CI is real too. `.github/workflows/ci.yml:33` runs on push and pull request, installs from the
pinned requirements files at `:89`, and runs the backend suite at `:122` plus `npm ci`, the
jest suite and `npm run build` with warnings as errors at `:140`, `:165` and `:169`. I ran all
three locally: 532 passed and 5 skipped in 347s on the backend, 224 passed across 18 suites on
the front end, and the production build completed clean. `pip freeze` in `Back-End/.venv` now
matches `Back-End/config/requirements.txt:15` through `:20` exactly, version for version, and
`waitress==3.0.2` and `pytest==9.1.1` are both installed and both installable from the
repository, which was not true in round 1.

What holds the grade at 6.5 rather than higher is that the promote-and-roll-back half of
release engineering is still essentially unbuilt, and the one item I called theatre in round 1
is still theatre. `run_training.py:235` and `:236` compute `ok_ll` and `ok_acc`, print them at
`:238`, and never read them again; only `beats_elo` raises at `:241`; the pointer flip at
`:366` through `:370` is unconditional. The build serving right now has holdout log loss 0.6173
against the 0.615 gate at `config.py:105`, so the shipped artifact is one whose own printed
banner says FAIL, and `metadata.json` carries no `gate_overridden` field to say that was a
decision. Nothing loads a new bundle back through the serving code path before the pointer
flips, even though `app.py:308` now owns exactly that check and runs it at the wrong moment.
There is no `--list-builds`, no `--verify`, no `--rollback` and no retention rule, so of the
five builds now on disk two cannot be rolled back to and nothing tells an operator which (I
constructed `StateBundle` against each one to find out). No build on disk records a git commit,
a dirty flag or a library version. And the data fingerprint that batch 4 added is real code
with zero coverage: I parsed all four `metadata.json` files and not one carries a
`data_fingerprint` key, while `bundle.py:225` treats that absence as silence by design.

Not higher than 6.5 because a release engineer cannot answer "which code and which data made
the model that is serving" or "put yesterday's model back" from anything in this repository.
Not lower because the two hard blockers are gone, the failure modes are now typed and loud, and
every claim above that says a thing works is something I ran.

### What would raise this by 1 point
- `run_training.py` refuses the pointer flip when `ok_ll` or `ok_acc` is false, with an explicit
  `--promote-anyway` flag and a `gate_overridden: true` field in `metadata.json` for the
  deliberate case (which is how today's 0.6173 build should be documented).
- Between writing the bundle and `os.replace` at `run_training.py:370`, construct
  `StateBundle(build_id)` and run the probe that `app.py:_probe_record` already implements.
  Leave `CURRENT` untouched and exit non-zero on failure.
- `NBA_MIN_EXECUTED` at `.github/workflows/ci.yml:72` is raised to match the suite as it stands,
  and a test asserts the floor is within a stated margin of the collected count, so the ratchet
  cannot silently drift again (see the first regression below).
- `main(open_holdout: bool = True)` at `run_training.py:201` becomes `False` by default, with an
  explicit `--open-holdout` flag, and the count of openings is recorded in `metadata.json`.
- The three false sentences in the regression section below are corrected.

### What would raise this by 3 points
All of the above, plus:
- `Back-End/scripts/refresh_state.py` grows `--list-builds`, `--verify <build>` and
  `--rollback <build>`, where rollback runs `bundle_format.check_text_bundle` and the startup
  probe before flipping, and refuses otherwise. Plus a retention rule that prunes superseded
  builds and is run at the end of training.
- `metadata.json` records `git_commit`, `git_dirty`, `python_version` and a `libraries` dict,
  and the build id suffix stops looking like a git sha it is not (`git cat-file -t c08071d`
  still returns "Not a valid object name").
- The shipped bundle actually carries a `data_fingerprint`, and `bundle.py` says out loud when a
  loaded bundle carries none, rather than treating silence and agreement identically.
- The six feature stages write `<name>.pkl.tmp` and `os.replace` into place, and
  `data/interim/manifest.json` records a per-stage watermark that `build_training_frame` refuses
  to run across.
- `docs/RELEASE.md` exists and contains the rollback command, and a `scripts/doctor.ps1` prints
  the interpreter, the pins, the bundle state and the active delta in one pass.

## Round 1 findings, re-checked

Several round 1 claims were narrowed by the skeptic in my own "Independent verification"
section. I re-checked the narrowed version where that happened, as instructed.

### Urgent

| Finding | Verdict | Evidence |
| --- | --- | --- |
| A clean clone cannot start, and the docs say it can (narrowed to should-fix) | **Fixed** | `.gitignore:20` still excludes `*.pkl`, but the bundle is now tracked text: `git ls-files Back-End/artifacts` returns `model.json` and `team_state.json` for four of five builds, and a count of tracked files ending in `.pkl` is 0. I cloned to scratch (15 MB, complete bundle present) and served from it: `/api/health` 200, `/api/model` 200, `/api/teams` 200, `/api/predict` 200. `START_HERE.md:38` now states the true thing. The error-wrapping half is fixed separately: `bundle.py:48` lists every load failure class and `:334` re-raises all of them as `BundleError`, so `app.py:975` returns 503 JSON. |
| Skip guard checks the wrong thing (narrowed to nice-to-fix) | **Fixed** | `test_train_serve_parity.py:19` through `:28` is rewritten; the guard now reads the loader's own `REQUIRED_FILES` out of `nba.api.bundle` (declared at `bundle.py:26`) so it cannot drift, and `test_suite_honesty.py:179` adds a never-skipped `test_current_points_at_a_complete_bundle`. In my clone, bundle-gated tests ran rather than failed. |
| README documents the pre-rebuild pipeline as the first-run path (narrowed to should-fix) | **Partly** | The chain is broken at the top: `scripts/train_model.bat` is deleted, and `README.md:129` says so explicitly. But the belt-and-braces half was not done: `data_pipeline/comprehensive_feature_engineering.py:548` still calls a bare `features.to_csv(output_file, index=False)`, the file still never imports `nba.paths`, and a grep for `assert_writable` across `Back-End/data_pipeline/` and `Back-End/models/` returns nothing. Seven other unguarded `to_csv` calls sit in `data_pipeline/build_datasets.py` and `models/ComprehensiveGameWinnerModel.py`. |
| Pre-registered release gates printed but not enforced (narrowed to should-fix) | **Open** | Unchanged in substance. `run_training.py:235` and `:236` compute `ok_ll`/`ok_acc`, `:238` prints them, nothing reads them again; `:241` raises on `beats_elo` only; `:366` through `:370` flips `CURRENT` unconditionally. No argparse, no `--promote-anyway`. The current build's `metrics.json` holds log loss 0.6173 against `config.py:105`'s 0.615, so it fails its own gate and promoted. The live `metadata.json` key list contains no `gate_overridden`. The holdout default is still open: `main(open_holdout: bool = True)` at `:201`, bare `main()` at `:380`, and `refresh_state.py:98` also calls `run_training.main()` with no argument. |

### Should fix

| Finding | Verdict | Evidence |
| --- | --- | --- |
| There is no CI at all | **Fixed** | `.github/workflows/ci.yml` exists, 169 lines, `on: push` and `pull_request` at `:33`. Backend job installs from both requirements files (`:89`, `:90`) and runs pytest (`:122`); front end job runs `npm ci` (`:140`), asserts non-zero test discovery (`:157`), runs jest (`:165`) and builds (`:169`). I ran all three locally and all three pass. One sub-item is still unmet: the `pd.read_csv` rule from `docs/ARCHITECTURE_PLAN.md:167` is not enforced anywhere. It holds today (my grep of `Back-End/nba/` found `read_csv` only in `ingest/readers.py`) but no test or CI step guards it; `test_assemble.py:92` checks only the source of one function. |
| Nothing is pinned on the Python side | **Fixed** | `requirements.txt:15` through `:20` are exact pins, split three ways into serving, `requirements-train.txt` and `requirements-dev.txt`. `pip freeze` in the venv matches every pin exactly (Flask 3.1.3, flask-cors 6.0.5, pandas 3.0.5, numpy 2.5.3, scikit-learn 1.9.0, waitress 3.0.2, xgboost 3.4.1, matplotlib 3.11.1, seaborn 0.13.2). CI pins Python 3.13 at `ci.yml:78`. The unpickle hazard that motivated the finding is gone entirely, since the shipped format is checksummed JSON. Two loose ends are below in Nice to fix: `requirements-dev.txt:14` is still an open floor and its own header at `:11` claims the whole stack is unpinned, and there is still no `pyproject.toml` declaring `requires-python`. |
| Artifacts carry no provenance, and the build id looks like a git sha but is not | **Partly** | The data half landed and the code half did not. `run_training.py:83` builds a `data_fingerprint` payload with per-file size, mtime, row count and SHA-256, and `bundle.py:213` reads it back. But the `meta` dict at `run_training.py:316` through `:337` still records no `git_commit`, no `git_dirty`, no `python_version` and no library versions: the key list on the live build is exactly `build_id, calibration_season, coefficients, created_utc, feature_count, feature_names, intercept, latest_season, model, notes, scaler_mean, scaler_scale, spec_hash, state_as_of, train_window`. `_bundle_id` at `:28` still hashes the spec names plus the row count, and `git cat-file -t c08071d` still returns "Not a valid object name". And see the regression below: no build on disk carries the fingerprint at all. |
| Rollback is a design, not a capability | **Partly** | The failure modes are now clean, the tooling is not. I constructed `StateBundle` against all five builds: three load (`20260908T201448Z_c08071d`, `20260908T202607Z_c08071d`, `20261118T162425Z_c08071d`), `20260908T201337Z_53ec040` raises `BundleError` for an incomplete bundle after printing the pickle-fallback warning from `bundle.py:305`, and `20260908T201405Z_53ec040` raises `BundleError` for 10 features against a 9-feature spec (`bundle.py:393`). So the errors are typed and named now instead of raw `FileNotFoundError`, and `python -m nba.bundle_format check` (which I ran, output "checksums both files verified") is a real per-bundle verify. But `Back-End/scripts/refresh_state.py` is unchanged since round 1 (mtime 2026-09-08, `--status`/`--rebuild`/`--train`/`--stage-delta` only at `:107` through `:110`): no `--list-builds`, no `--verify`, no `--rollback`, no retention. Builds on disk went from four to five. |
| waitress and pytest in no requirements file | **Fixed** | `requirements.txt:20` is `waitress==3.0.2` and `requirements-dev.txt:14` is `pytest>=8.0`; both are installed in the venv (waitress 3.0.2, pytest 9.1.1). The `scripts/serve_prod.ps1` half of my proposed fix was not done: `waitress-serve` appears only as prose in `app.py:14`, in no script and in no document a reader would follow. |
| Two launch paths with two interpreters, and three scripts break from Explorer | **Fixed** | `start_backend.bat:5` is `cd /d "%~dp0\..\Back-End"`, `:10` sets `PY=.venv\Scripts\python.exe`, `:12` checks it exists with a message pointing at venv creation, and `:38` runs `"%PY%" api\app.py`. The global `py` launcher is gone from the serving path. `start_frontend.bat:3`, `fix_npm_errors.bat:3` and `install_frontend_dependencies.bat:3` all now open with `cd /d "%~dp0\.."`. |
| A staged data delta is promoted before it is validated, and a broken pointer fails silently | **Open** | `refresh_state.py:61` through `:83` is unchanged: `stage_delta` copies the tree and flips the pointer at `:82` with no column check, no non-empty check and no `gameId` parse check, despite the docstring at `:64` requiring the same column names. `readers.py:63`, `:66`, `:70` and `:72` still return the base frame with no log line when the pointer is absent, empty, names a missing file, or names an empty one. The one improvement is indirect: `bundle.py:287` through `:293` now reports a delta pointer that disagrees with the build's recorded one, so a mismatch is visible at load for any build that carries a fingerprint, which today is none of them. |
| Rebuilding features is non-atomic, so a killed rebuild leaves mixed vintages | **Open** | All six stages still write the final path directly: `spine.py:236`, `elo.py:128`, `rest.py:63`, `player_index.py:149`, `rotation.py:168`, `team_form.py:49`. No `.tmp` plus `os.replace` anywhere in `Back-End/nba/features/`, and `ls Back-End/data/interim/` shows the seven artifacts with no `manifest.json`. `elo_state.json` is still the one interim file tracked in git (`git ls-files Back-End/data/` returns exactly `Back-End/data/interim/elo_state.json`) and `elo.py:130` still rewrites it, so a rebuild still dirties the working tree with a derived artifact. |
| No deployment path for the front end, and its API URL is baked in at build time | **Partly** | The CORS half is fixed and well done: `app.py:141` declares a default allowlist of localhost and 127.0.0.1 on 3000, `:143` names `NBA_API_CORS_ORIGINS`, and `:152` through `:157` scope it to `/api/*`. The deployment half is untouched: `git ls-files Front-End` returns only `README.md`, `package.json` and `package-lock.json` outside `src/` and `public/`, so there is still no `.env.example`, no `.env.production`, no `engines` field, no `.nvmrc`, no build script in `scripts/`, and `build/` is still ignored at `.gitignore:52`. There is no Dockerfile, Procfile or service unit either. CI does pin Node 20 at `ci.yml:134`, which is the only Node version declared anywhere. |
| The npm troubleshooting script deletes the only thing pinning the front end | **Fixed** | `fix_npm_errors.bat:22` through `:24` now carries an explicit comment that the lockfile is left alone because deleting it unpins every transitive dependency, and the `del package-lock.json` block is gone. The script still ends in `npm install` at `:33` rather than `npm ci`, which is a smaller version of the same complaint and is listed below. |

### Nice to fix

| Finding | Verdict | Evidence |
| --- | --- | --- |
| Production build ships source maps | **Open, slightly worse** | I rebuilt with `CI=true npx react-scripts build`. `Front-End/build/static/js/main.6a7b381d.js` is 541,171 bytes and `main.6a7b381d.js.map` is 2,558,724 bytes, up from 2,367,412 in round 1. No `GENERATE_SOURCEMAP=false` anywhere, no `.env.production`. |
| Node and Python versions unpinned and the stated floors wrong | **Partly** | The wrong floors are gone: `README.md` no longer claims Python 3.8 or Node 14 (my greps for both return nothing). CI pins 3.13 and Node 20. But `Front-End/package.json` has no `engines` block, there is no `.nvmrc`, and there is no `pyproject.toml` with `requires-python`, so nothing a local developer runs checks a version. |
| Artifact retention is inverted: sidecars in git, model not | **Fixed** | Inverted the right way round. Each build now tracks `model.json`, `team_state.json`, `feature_spec.json`, `metadata.json` and `metrics.json`, and the newest also tracks `track_record.json` and `probability_intervals.json`. The retention half is still absent (no pruning, five builds on disk, no `history.jsonl`), which is the same gap as the rollback finding. |
| react-scripts 5.0.1 unmaintained, no audit policy | **Open** | `package.json:16` is still `react-scripts: 5.0.1`. No `npm audit` and no `pip-audit` step in `ci.yml`, and no `.github/dependabot.yml` (`ls .github/` returns `workflows` only). `SECURITY.md:202` names adding both as a recommendation, so this is now an acknowledged gap rather than an invisible one, which is an improvement in posture if not in coverage. |

### Improvements to existing systems

| Finding | Verdict | Evidence |
| --- | --- | --- |
| Make promotion a verified transaction rather than a write-then-flip | **Open** | `run_training.py:264` through `:370` is still write files, write metadata, write backtest artifacts, flip pointer. Nothing constructs `StateBundle` or runs a prediction before `os.replace` at `:370`. The project now owns the exact check I asked for (`app.py:328` builds a probe record and `app.py:308` runs it), but it runs at process start, so a bad bundle still becomes `CURRENT` and is discovered by the next startup rather than by the thing that caused it. |
| Give the health endpoint enough information to be a deployment check | **Mostly fixed** | `app.py:991` through `:1002` now returns `status`, `model_loaded`, `model_can_predict`, `build_id`, `teams`, `state_as_of`, `state_age_days`, `reason`, the full `probe` record with per-check results and latency, and a stated policy, with 503 and a typed `ModelProbeFailed` envelope at `:1013` when the probe fails. I confirmed the 200 case end to end on a clean clone. Still missing from the payload: a git commit (nothing records one), the active delta pointer (`bundle.read_delta_build` exists at `:183` and health does not call it), and a gate summary. |
| Collapse the four installer and troubleshooting batch scripts into one preflight | **Partly** | `install_dependencies.bat` is genuinely repaired: it creates `Back-End/.venv` at `:21`, refuses to guess package names (`:5` through `:10`, `:31` through `:39`), and offers the three pinned sets at `:54` through `:66`. `train_model.bat` is deleted, so nine scripts are seven. But there is no single `scripts/setup.ps1`, the only `.ps1` is still `install_nodejs.ps1`, and the duplicated `where choco` plus `refreshenv` block is still in three files (`fix_npm_errors.bat`, `install_frontend_dependencies.bat`, `start_frontend.bat`). |

### New things to add

| Finding | Verdict | Evidence |
| --- | --- | --- |
| A pickle-free serving bundle | **Fixed, and verified harder than I asked** | `nba/bundle_format.py` writes a checksummed envelope (`:239`, `:247`) with a payload SHA-256 verified on read at `:314` through `:334`, and `as_pipeline()` at `:658` presents the surface the serving code already called. `bundle.py:353` prefers it and `:364` warns loudly on the pickle path. I proved the consequence: with an import hook raising on every `sklearn` import, a clean clone still answered `/api/predict` with 200 and `sklearn` never entered `sys.modules`. |
| A `scripts/doctor.ps1` that answers "why does it not run" | **Open** | `scripts/doctor.ps1` does not exist. Parts of it now exist piecemeal (`python -m nba.bundle_format check`, `refresh_state.py --status`, and the inventory step at `ci.yml:92` which prints exactly the kind of table I wanted, but only on a runner). |
| A release checklist committed next to the code | **Open** | No `docs/RELEASE.md` and no `docs/DEPLOY.md`. A grep for "rollback" across every tracked `.md` returns only `docs/ARCHITECTURE_PLAN.md:288`, which is the original plan prose. `refresh_state.py:115` still prints "Now run --rebuild --train", which still puts the delta pointer flip before any validation. |
| Gate history as data | **Partly, by a different route** | No `artifacts/history.jsonl`. But `track_record.json` now exists in the current build and `run_training.py:154` writes a realized record per build, which covers part of the "trend rather than a closed terminal" intent for model quality. The gate results themselves are still printed once and never stored. |

## Regressions

### The CI minimum-executed floor went stale the same day it was set, and it is the one guard that cannot afford to
- Where: `.github/workflows/ci.yml:72`
- What and why: the floor is `NBA_MIN_EXECUTED: "415"`, and the comment above it at `:56`
  through `:71` states the method precisely: measured 426 of 444 collected on a runner-shaped
  checkout, floor set eleven below, and "Raise this with the suite; it is a ratchet, not a
  constant". `git log -S` on that literal shows it was set at 84cb35c. Two later commits then
  added two whole test modules without touching it: b836095 added
  `Back-End/tests/test_replay.py` (913 lines) and 1f5dba2 added
  `Back-End/tests/test_experiments.py` (496 lines). Those two files collect 89 tests on their
  own, and the suite now collects 537 against the 444 the floor was measured on. So the intended
  eleven-test slack is now roughly 104, and either of the two new modules could be deleted
  whole, or both together, and the job would still pass. The comment's own stated safety
  property ("smaller than every module in the suite that is gated on the bundle") no longer
  holds. This is the mechanism that exists to stop the evidence quietly shrinking, and it has
  already stopped working.
- Fix: raise the floor to the measured runner count for this commit, and add a test in
  `Back-End/tests/test_suite_honesty.py` that parses `NBA_MIN_EXECUTED` out of
  `.github/workflows/ci.yml` and asserts it is within a declared margin of
  `ACCOUNTING["attempted"]`, so the ratchet is enforced by the suite rather than by remembering.

### The data fingerprint is shipped code that covers no shipped artifact, and is silent about it
- Where: `Back-End/nba/train/run_training.py:83`, `Back-End/nba/api/bundle.py:223` through `:225`
- What and why: batch 4 added a per-input fingerprint and a load-time comparison. I parsed every
  `metadata.json` under `Back-End/artifacts/`: none of the four has a `data_fingerprint` key, the
  current build `20261118T162425Z_c08071d` included, because that build was trained in batch 2
  before the fingerprint existed and nothing has retrained since. `bundle.py:224` returns `[]`
  when the payload is absent, with the comment "a bundle from before this existed", so a bundle
  with no provenance and a bundle whose provenance verifies produce byte-identical silence. The
  effect in my lens is that the project's answer to "was this model built from the data on disk"
  is currently "no information", while `README.md` and the fingerprint docstrings read as though
  the question is answered. An operator reading either would believe a check is running.
- Fix: add one line to `StateBundle._load` that appends to `self.data_warnings` when
  `FINGERPRINT_KEY` is absent, naming the build and saying no input check was possible, and
  surface the same fact in `/api/health` beside `build_id`. Then retrain once so the shipped
  bundle actually carries one, or record the fingerprint for the inputs as they stand with an
  explicit `recorded_retroactively` flag.

### README now asserts the pickles are tracked, and they are not
- Where: `README.md:137` through `:138`, against `.gitignore:12` through `:21`
- What and why: the README says the loader "only falls back to the pickles, which are also
  tracked for older builds". Zero `.pkl` files are tracked: a count of tracked paths ending in
  `.pkl` returns 0, and the `.gitignore` comment block at `:12` opens with the words "No
  exceptions". The sentence is not harmlessly wrong either, because there is exactly one older
  build it could mean, `20260908T201337Z_53ec040`, whose only tracked file is
  `feature_spec.json`. I loaded it: it takes the pickle path, prints the three-line
  unverified-format warning from `bundle.py:305`, and then raises `BundleError` for a missing
  file. On a clean clone it cannot load at all. So the one build the sentence promises still
  works is the one that provably does not. This sentence did not exist in round 1; it was
  written during the batches. `test_docs_truth.py` checks the numeric table against
  `metrics.json` but has no test over this paragraph.
- Fix: replace the clause with the truth, that the pickle path exists for a locally trained
  bundle that was never converted and that no pickle is in git, and either convert
  `20260908T201337Z_53ec040` or delete it so the repository holds no build that cannot load.

### The error message an operator reads when the app will not start is now the wrong one
- Where: `scripts/start_backend.bat:29`, against `README.md:133`
- What and why: `start_backend.bat` gained a bundle check in batch 1, which is a good addition,
  and its failure text at `:26` through `:35` says "The artifact .pkl files are gitignored, so a
  fresh clone has none. Either copy an artifacts\<build_id>\ directory across from a machine
  that has one, or retrain". Every clause of that is now false, and `README.md:133` in the same
  repository says the opposite: "The serving bundle **is** committed, and a fresh clone runs".
  This is the single place in the project where wording is read under pressure, by someone whose
  app will not start, and it sends them toward an eight-hour-class retrain or a manual file copy
  when the real cause can only be a deleted or mis-pointed `CURRENT`. The check is also shallower
  than it needs to be: `:26` tests `artifacts\CURRENT` only, so a pointer naming an absent or
  incomplete build passes it and the process dies afterwards.
- Fix: rewrite the message to say the bundle is tracked text, so the likely cause is a damaged
  or mis-pointed `CURRENT`, and to suggest `git checkout -- Back-End/artifacts` and
  `python -m nba.bundle_format check`. Strengthen the check to read the pointer and test for
  `model.json`, `team_state.json`, `metadata.json` and `metrics.json` in the directory it names,
  which is the same list `bundle.py:26` declares.

### The backend README still says the dependency work was not done
- Where: `Back-End/README.md:57` through `:61`
- What and why: it reads "`config/requirements.txt` is still the pre-rebuild list and includes
  packages the maintained code does not import (xgboost, matplotlib, seaborn)" and closes with
  "Replacing that file with an accurate manifest is an open item". Every clause is false today:
  `requirements.txt` is six exact pins with no xgboost, matplotlib or seaborn, which moved to
  `requirements-train.txt:10` through `:12`. `git log` on that file shows the paragraph was
  written at 603b012, during the batches, and 27584fc then did the pinning work without coming
  back to it. The same paragraph also tells a reader the maintained code needs scikit-learn,
  which I disproved for the serving path. The cost is that the one document aimed at a backend
  operator tells them the installable manifest they are looking at is untrustworthy.
- Fix: delete the paragraph and replace it with the three-file split and the one-line install
  command for each.

### Nothing else I probed regressed
I re-checked the four round 1 strengths most likely to have been eroded by nineteen narrow
briefs. The read-only data guard still holds at every writer: `assert_writable` is called in all
six feature stages (`spine.py:235`, `elo.py:128`, `elo.py:129`, `rest.py:63`,
`player_index.py:148`, `rotation.py:168`, `team_form.py:49`) and in four new write sites added
during the batches (`bundle_format.py:346`, `evaluate/artifacts.py:97` and `:98`,
`replay/harness.py:428`). Promotion is still an atomic `os.replace` (`run_training.py:370`,
`refresh_state.py:82`). The startup feature-contract guard still fires, which I confirmed by
loading `20260908T201405Z_53ec040` and getting the 10-against-9 `BundleError` from
`bundle.py:393`. Dev server defaults are still `host="127.0.0.1", port=5000, debug=False`
(`app.py:1976`). The front-end lockfile is still tracked and `react-scripts` is still
exact-pinned.

## What I looked at

Opened and read in full: `.github/workflows/ci.yml`, `.gitignore`,
`Back-End/nba/train/run_training.py`, `Back-End/nba/api/bundle.py`,
`Back-End/scripts/refresh_state.py`, `Back-End/config/requirements.txt`,
`requirements-dev.txt`, `requirements-train.txt`, `scripts/start_backend.bat`,
`scripts/install_dependencies.bat`, `scripts/fix_npm_errors.bat`, `START_HERE.md`,
`Front-End/package.json`.
Read in the relevant part: `Back-End/api/app.py` (the CORS block, the eager startup validation
block, `health_probe`, `/api/health`, `/api/model`, the `__main__` guard),
`Back-End/nba/bundle_format.py` (envelope, checksum, `as_pipeline`, the CLI),
`Back-End/nba/ingest/readers.py` (`_apply_delta`), `README.md`, `Back-End/README.md`,
`Back-End/tests/test_train_serve_parity.py` (the guard docstring and the guard),
`Back-End/tests/conftest.py` (the accounting and the floor),
`Back-End/tests/test_suite_honesty.py`, `Back-End/tests/test_docs_truth.py` (test names),
`SECURITY.md:202`, and the write sites in all six `nba/features/*.py` stages.

Things I actually ran, all read-only with respect to the repository:
- The backend suite in place: `532 passed, 5 skipped in 347.27s`, 537 collected, the five skips
  all "no complete pickled bundle under artifacts/CURRENT".
- The front-end suite: 18 of 18 suites passed, 224 tests passed, 51s.
- `CI=true npx react-scripts build`: completed clean with warnings as errors.
- A local `git clone` of the repository into my scratch directory, then a Flask test client
  against the clone's `Back-End` with no `data/` tree: `/api/health` 200
  (`model_can_predict: true`, `state_age_days: 345.9`), `/api/model` 200, `/api/teams` 200,
  `/api/predict` 200.
- The same clone test again with a `sys.meta_path` hook raising on any `sklearn` import:
  `/api/predict` still 200, `sklearn` absent from `sys.modules`.
- `StateBundle(build_id)` against all five retained builds.
- `python -m nba.bundle_format check` against the current bundle.
- `pip freeze` in `Back-End/.venv` compared against all three requirements files.
- `pytest --collect-only -q` for the whole suite and for the two modules added after the CI
  floor was set.
- `git worktree list`, `git branch`, `git ls-files`, `git log -S`, `git cat-file -t c08071d`.

Deliberately not covered: model quality, feature correctness, statistics, the interval and sweep
negative results, UI, accessibility, and API contract design beyond startup, failure and health
behaviour.

I wrote nothing inside the repository except this report. I ran no training, no
`refresh_state.py`, and nothing that writes to `data/` or `artifacts/`. My scratch clone is at
`C:\Users\luke\AppData\Local\Temp\claude\ac5a919253e3336f\de2699ed-ea84-4533-aa12-e9efb1faf258\scratchpad\clone2`
and can be deleted freely. Rebuilding `Front-End/build/` did overwrite that directory, which is
gitignored at `.gitignore:52` and was already newer than the last commit; nothing tracked changed
and `git status` is clean.

## Strengths

### A clean clone builds and serves, and I proved it twice
- Where: `.gitignore:12` through `:21`, `Back-End/nba/bundle_format.py:239`, `START_HERE.md:38`
- What and why: the fix chosen was the better of the two options I offered in round 1, and it
  closed three findings at once. The serving bundle is checksummed text, so the clone works, the
  scikit-learn unpickle hazard is gone, and a swapped artifact in a pull request is a data
  problem rather than code execution on the runner. The second proof is the stronger one: with
  `sklearn` blocked at import, the clone still served a real prediction, so the claim that the
  serving path is pickle-free is now a measured property rather than a design intention.
- Fix: none needed.

### CI is a real gate, and the suite reports what it did not cover
- Where: `.github/workflows/ci.yml:33`, `:122`, `:157`, `:169`, `Back-End/tests/conftest.py:122`
- What and why: both jobs run on push and pull request, the backend job's install step doubles as
  the only automated proof that the requirements files are installable, the front-end job fails
  on zero test discovery rather than trusting an exit code, and the build runs with warnings as
  errors. The end-of-run report that prints executed against skipped counts with grouped reasons
  is the single best thing in this part of the project: it makes a skip visible as a check that
  was not made, which is exactly the failure my round 1 skip-guard finding was about. The
  inventory step at `:92` prints what the runner did and did not check out.
- Fix: none needed, beyond raising the floor (above).

### Failure is typed, loud and reachable
- Where: `Back-End/nba/api/bundle.py:48`, `:324`, `:334`, `Back-End/api/app.py:308`, `:1013`
- What and why: every load failure class is enumerated and re-raised as `BundleError`, a build id
  is validated against `BUILD_ID_RE` before being joined to a path (which also closes a
  `CURRENT` containing a parent-directory traversal), eager startup validation makes
  `waitress-serve api.app:app` fail at import rather than on a user's first click, and the
  deliberate reasoning at `:333` through `:338` for keeping the probe non-fatal (a dead process
  can only be diagnosed from a log, a running one can answer 503) is the correct call and is
  written down. In round 1 a missing bundle file was an HTML 500 on every route including health;
  it is now 503 JSON with a code.
- Fix: none needed.

### The pins are exact, split by purpose, and match what is installed
- Where: `Back-End/config/requirements.txt:15`, `requirements-train.txt:8`,
  `requirements-dev.txt:14`
- What and why: six exact serving pins, a training file that includes the serving file and adds
  the three heavy packages, and a dev file for pytest. I compared `pip freeze` against all three
  and every version matches. The serving install now skips roughly 200 MB that the API never
  imports. The header at `requirements.txt:12` states the procedure for moving a pin, which is
  the part most projects leave implicit.
- Fix: none needed, except the obsolete scikit-learn line below.

### The batch scripts are now correct from Explorer and use one interpreter
- Where: `scripts/start_backend.bat:5`, `:10`, `:12`, `scripts/install_dependencies.bat:5`
- What and why: all four scripts that used a relative `cd` now resolve from `%~dp0`,
  `start_backend.bat` uses the venv interpreter with an existence check and a message pointing at
  the creation step, and `install_dependencies.bat` creates the venv, refuses to guess package
  names, and says why in a comment. The hardcoded drifted package list is gone. The legacy
  `train_model.bat` was deleted rather than patched, which was the right choice.
- Fix: none needed.

### Documentation is now partly machine-checked
- Where: `Back-End/tests/test_docs_truth.py:98` through `:229`
- What and why: nine tests parse `README.md` and `START_HERE.md` and assert the build id, the
  as-of date, the holdout table, the game count and seasons, the Brier skill, the validation
  block and the model description all match the `CURRENT` bundle's `metrics.json` and
  `metadata.json`, plus one that the deleted product is not re-advertised. That turns a whole
  class of round 1 finding into a test failure. The gap is that it covers numbers and one
  negative claim, not prose claims about what is in git, which is where all three doc regressions
  above live.
- Fix: none needed, but see Should fix for extending it.

## Urgent (fix now)

Nothing in my lens is urgent at this commit. The app starts, serves, and transfers to another
machine, which is what urgent meant in round 1. The gate and rollback items below are the most
serious remaining problems but neither can produce a wrong answer to a user today.

## Should fix

### The release gate is still printed and still not enforced, and the shipped build fails it
- Where: `Back-End/nba/train/run_training.py:235` through `:243`, promotion at `:366` through
  `:370`, thresholds at `Back-End/nba/config.py:105` and `:106`
- What and why: `ok_ll` and `ok_acc` are computed, printed in a `GATES:` banner, and never read
  again. A repository-wide grep for either name returns only those three lines. Only `beats_elo`
  raises. Execution falls through to the final fit and an unconditional pointer flip. The
  currently serving build is the proof: `metrics.json` for `20261118T162425Z_c08071d` holds
  log loss 0.6173 against the 0.615 gate, so it promoted itself under a banner that says FAIL,
  and `metadata.json` records no decision to accept that. Four batches and nineteen agents went
  past this. A reader of the banner reasonably believes a gate exists; it is the clearest
  remaining case in the project of a guard that looks like a guard and is not one.
- Fix: after the banner, `if not (ok_ll and ok_acc) and not promote_anyway: raise SystemExit(...)`
  naming the failing gate and its measured value. Add `--promote-anyway` via argparse and write
  `gate_overridden: true` plus the failing gate names into `metadata.json`, which is also the
  honest way to keep today's build. The `beats_elo` raise at `:241` should move under the same
  flag so one mechanism covers all three.

### Nothing verifies a bundle before it becomes the one that serves
- Where: `Back-End/nba/train/run_training.py:264` through `:370`, against
  `Back-End/api/app.py:308`
- What and why: the sequence is still write, write, write, flip. A corrupt payload, a spec drift
  or an empty serving state is discovered at the next process start, by whoever starts it. The
  project now owns the exact two checks that matter and runs both in the wrong place:
  `StateBundle.__init__` validates the contract and `health_probe` proves a real prediction, and
  `validate_bundle_at_startup` calls both at import time. Moving them earlier costs nothing: the
  bundle is a few hundred kilobytes of JSON and the probe is already measured in milliseconds.
- Fix: between `bundle_format.write_serving_state(out, ...)` at `:293` and the `os.replace` at
  `:370`, construct `StateBundle(build_id)` and call the probe for two different matchups,
  asserting the probabilities are finite, inside (0, 1) and not equal to each other, which is
  the original fatal defect's signature. Leave `CURRENT` untouched and exit non-zero on failure,
  naming the build so it can be inspected. Record the result in `metadata.json`.

### Rollback is still a design: no command lists, verifies or restores a build
- Where: `Back-End/scripts/refresh_state.py:104` through `:130`, `Back-End/artifacts/`
- What and why: the file is unchanged since 2026-09-08. I constructed `StateBundle` against all
  five builds on disk: three load and two raise `BundleError`, one for an incomplete bundle and
  one for a 10-against-9 feature mismatch. Nothing in the repository tells an operator which is
  which, nothing prunes the two dead ones, and the count grew from four to five between rounds.
  Rolling back is still writing a build id into `CURRENT` by hand with no verification, which in
  the mismatch case means the API will refuse to start afterwards and the operator finds out
  then. `python -m nba.bundle_format check <build>` is most of the per-bundle verify and is not
  wired into any rollback path.
- Fix: add `--list-builds` (id, created_utc, format, loads yes or no, holdout log loss, whether
  it is `CURRENT`), `--verify <build>` (call `check_text_bundle` plus `StateBundle` plus the
  probe), and `--rollback <build>` (verify first, refuse on failure, then the same atomic
  `os.replace`). Add a retention rule that keeps `CURRENT` plus the last N verified builds and
  run it at the end of training. Put the rollback command in a new `docs/RELEASE.md`.

### A build records no code identity, so an incident cannot be traced to a commit
- Where: `Back-End/nba/train/run_training.py:316` through `:337`, `_bundle_id` at `:28`
- What and why: the `meta` dict has no `git_commit`, no `git_dirty`, no `python_version` and no
  library versions. I listed the live build's keys and confirmed it. The build id suffix is a
  hash of the feature names plus the row count, and it still reads exactly like a git short sha:
  `git cat-file -t c08071d` returns "Not a valid object name". Because the startup guard at
  `bundle.py:393` compares the bundle to the live `default_spec()`, rolling the model back
  generally requires rolling the code back too, and nothing in the bundle says which commit that
  is. That is the first question in any incident and the repository cannot answer it.
- Fix: add `git_commit` from `git rev-parse HEAD`, `git_dirty` from whether
  `git status --porcelain` is non-empty, `python_version`, and a `libraries` dict for numpy,
  pandas and scikit-learn. Surface `git_commit` in `/api/health`. Rename the id suffix so its
  meaning is visible, for example `20261118T162425Z_spec9360ca_ge7412c2`.

### The feature rebuild is the one step with no atomicity, and its state file is tracked in git
- Where: `Back-End/nba/features/spine.py:236`, `elo.py:128`, `elo.py:130`, `rest.py:63`,
  `player_index.py:149`, `rotation.py:168`, `team_form.py:49`,
  `Back-End/scripts/refresh_state.py:86`
- What and why: six stages run in sequence and each writes its pickle straight to the final path.
  `data/interim/` is 164 MB and `player_games.pkl` alone is 120 MB, so the run is long enough to
  be interrupted. A kill after `elo.main()` and before `rotation.main()` leaves Elo from the new
  data beside a rotation rollup from the old, there is no `manifest.json` and no vintage stamp,
  and `build_training_frame` joins them without complaint. This is the only place left where the
  project's otherwise careful atomic-pointer discipline is absent. Separately,
  `Back-End/data/interim/elo_state.json` is the single interim file tracked in git and
  `elo.py:130` rewrites it, so any rebuild dirties the working tree with a derived artifact.
- Fix: have each stage write `<name>.pkl.tmp` and `os.replace` into place, and write
  `data/interim/manifest.json` recording per stage the completion time and the data watermark it
  was built from, with `build_training_frame` refusing to run when the watermarks disagree.
  Either untrack `elo_state.json` or move the serving copy into the artifact bundle, which is
  where `docs/ARCHITECTURE_PLAN.md:288` originally put it.

### A staged delta is still promoted before it is validated, and a broken pointer is still silent
- Where: `Back-End/scripts/refresh_state.py:61` through `:83`,
  `Back-End/nba/ingest/readers.py:63` through `:74`
- What and why: `stage_delta` copies the tree and flips the pointer with no check that the delta
  holds the expected filenames or the original column names, despite its own docstring at `:64`
  requiring exactly that. Downstream, `_apply_delta` returns the base frame unchanged when the
  pointer is missing, empty, names a file that does not exist, or names an empty one, with no log
  line in any of the four cases. A typo in the pointer therefore produces a refresh that reports
  success, changes nothing, and keeps serving the old as-of date. This is the failure mode the
  live-update path will hit first, and it is the only round 1 finding in this area that no batch
  touched.
- Fix: in `stage_delta`, before the flip, read each CSV with the readers' own `usecols`
  allowlist, assert the required columns exist and the frame is non-empty, assert `gameId`
  parses, and `raise SystemExit` naming the offending columns otherwise. In `_apply_delta`, when
  the pointer exists but names a missing or empty file, raise rather than return the base. Report
  the active delta in `/api/health` by calling the `read_delta_build` that already exists at
  `bundle.py:183`, so a silent no-op is visible from outside.

### Extend the docs-truth tests to the claims about what is in git
- Where: `Back-End/tests/test_docs_truth.py`, against `README.md:137`,
  `scripts/start_backend.bat:29`, `Back-End/README.md:57`
- What and why: three of the five regressions I found are false prose claims about the
  repository's own contents, in the three documents an operator reads first. The numeric claims
  are machine-checked and were all correct; the structural ones are not checked and all three
  were wrong. The check is trivial because the ground truth is a git command.
- Fix: add tests asserting that no tracked path ends in `.pkl` while any document claims
  otherwise, that every document's description of the bundle file list matches
  `nba.api.bundle.REQUIRED_FILES`, that every build directory named by a document loads, and that
  no document names a requirements package absent from the file it names. Add `scripts/*.bat` to
  the set of files scanned, since the batch script is where the wrong message did the most damage.

## Nice to fix

### requirements.txt pins scikit-learn as a serving dependency, and its stated reason is obsolete
- Where: `Back-End/config/requirements.txt:19`, and the header at `:6`
- What and why: the header says "the model artifact is unpickled by scikit-learn, so a resolver
  picking a different minor version is a real failure mode", which was the justification for the
  pin. That is no longer true of anything shipped: I ran a clean clone with every `sklearn`
  import raising and it served a 200 prediction with `sklearn` absent from `sys.modules`. A grep
  of the serving closure (`api/app.py`, `nba/api/*.py`, `nba/bundle_format.py`,
  `nba/features/assemble.py`, `nba/features/state_store.py`, `nba/explain/*.py`) finds no
  scikit-learn import. scikit-learn is needed for training and for the legacy pickle fallback
  only, so a serving install carries roughly 100 MB it never loads, and the file's own stated
  reason for care about that pin no longer applies.
- Fix: move `scikit-learn==1.9.0` into `requirements-train.txt`, note in `requirements.txt` that
  the serving path is pure text plus numpy and pandas and that the pickle fallback therefore
  needs the training set, and correct the header paragraph. Add a test that imports the app with
  `sklearn` blocked, so the property stays true.

### requirements-dev.txt contradicts the pinning work and is itself unpinned
- Where: `Back-End/config/requirements-dev.txt:11` through `:14`
- What and why: the comment says "Versions here follow the same open floor style as
  requirements.txt. Pinning the whole stack is a separate piece of work, tracked in the review as
  'Nothing is pinned on the Python side'". `requirements.txt` is now fully pinned, so the comment
  describes a world that no longer exists and cites my round 1 finding as open when it is closed.
  The one requirement in the file is `pytest>=8.0` while the venv holds 9.1.1, so the tool CI
  runs the suite with is the one thing not pinned.
- Fix: pin `pytest==9.1.1` and rewrite the comment.

### The documented production server appears in no script and no runnable document
- Where: `Back-End/api/app.py:14`, `docs/ARCHITECTURE_PLAN.md:90`
- What and why: `waitress-serve --port=5000 api.app:app` is named as the production command in a
  module docstring and in the plan, and waitress is now installed and pinned, which is the fix
  from round 1. But `START_HERE.md:26` and `Back-End/README.md:67` both document
  `.\.venv\Scripts\python.exe api\app.py`, the Flask dev server, as the only way to run it. The
  documented production path is still a path nobody executes, which is how it rots.
- Fix: add `scripts/serve_prod.ps1` that runs the waitress command from the venv, and name it in
  `START_HERE.md` beside the dev command with one line on when to use each. The eager startup
  validation at `app.py:308` was built specifically so that this command fails loudly, so it is
  worth having a path that exercises it.

### No front-end deployment path, no version floors, and 2.5 MB of source maps
- Where: `Front-End/package.json` (no `engines`, no `.nvmrc`), `Front-End/build/static/js/`,
  `.gitignore:52`
- What and why: `git ls-files Front-End` outside `src/` and `public/` returns three files, so
  there is still no `.env.example`, no `.env.production` and no build script in `scripts/`. I
  rebuilt and the map is 2,558,724 bytes against a 541,171 byte bundle, up from round 1, so any
  future hosting serves the full unminified source by default. Node is pinned only inside
  `ci.yml:134`, and nothing a local developer runs checks a version.
- Fix: add `Front-End/.env.example` with a commented `REACT_APP_API_URL`, set
  `GENERATE_SOURCEMAP=false` in a `.env.production`, add `"engines": {"node": ">=20"}` and an
  `.nvmrc` matching CI, and add `scripts/build_frontend.bat` running `npm ci` then
  `npm run build` with one documented way to serve the result.

### No dependency audit runs anywhere
- Where: `.github/workflows/ci.yml` (no audit step), `.github/` (no `dependabot.yml`),
  `SECURITY.md:202`
- What and why: `package.json:16` is still `react-scripts: 5.0.1`, an unmaintained toolchain with
  a large transitive build-time tree. `SECURITY.md:202` names adding `pip-audit` and `npm audit`
  to CI as a recommendation, so the gap is at least recorded, which it was not in round 1. But
  now that CI exists the cost of closing it is one step. I deliberately did not run `npm audit`,
  so I am flagging the absent policy rather than asserting a count.
- Fix: add `npm audit --omit=dev` and `pip-audit` as non-blocking report steps to start with, and
  a `.github/dependabot.yml` for pip and npm. Keep a Vite migration on the backlog.

### fix_npm_errors.bat still ends in npm install rather than npm ci
- Where: `scripts/fix_npm_errors.bat:33`
- What and why: the destructive half of this script is fixed, and the comment at `:22` explaining
  why the lockfile is left alone is exactly right. But the repair step is still `npm install`,
  which may rewrite the lockfile for a corrupt `node_modules`, while `npm ci` is the operation
  that installs the lockfile exactly and is the correct repair for the problem the script exists
  to solve.
- Fix: change `:33` to `call npm ci`, and keep `npm install` only as text for the case where the
  lockfile itself is the problem.

### Twenty agent worktrees are still registered, and `.gitignore` hides them
- Where: `.gitignore:64` through `:65`, `git worktree list`
- What and why: `git worktree list` reports 20 live worktrees under `.claude/worktrees/`, each on
  its own already-merged `worktree-agent-*` branch, and at least one holds a full `node_modules`.
  `git branch` shows 21 local branches and my local clone of the repository inherited 23 refs.
  `git status` is clean only because `.gitignore:65` ignores `.claude/`, which also means a
  project-level Claude configuration could never be tracked. None of this is dangerous, but it is
  release debris: the branches keep objects reachable, and a reader of `git branch` cannot see
  which branch is the product.
- Fix: `git worktree remove` each one and delete the merged branches, then narrow the ignore to
  `.claude/worktrees/` so that project configuration under `.claude/` can be tracked
  deliberately. Confirm with Luke before deleting anything under `.claude/`.

### Add a Linux job to CI
- Where: `.github/workflows/ci.yml:51`, and the comment at `:47` through `:50`
- What and why: the backend job is Windows only, and the comment already says a Linux job would
  be a useful portability check and that the one thing which made it awkward (the platform
  dependence of a pickled bundle) is gone. The text bundle has no such dependence. A second
  matrix entry is close to free and is the only way the project will ever learn whether it runs
  anywhere else.
- Fix: make `runs-on` a matrix of `windows-latest` and `ubuntu-latest`. Expect to find a handful
  of path-separator assumptions in tests, which is the point.

## New things to add

### A release checklist with the rollback command in it
`docs/RELEASE.md` with the exact sequence: stage the delta, validate it, rebuild, run both
suites, train, read the gate output, verify the new bundle, flip the pointer, smoke test
`/api/health` and `/api/predict`, record the build id and the git sha, and the rollback command.
Right now that knowledge exists only as prose scattered through `refresh_state.py`'s docstring
and `START_HERE.md:91`, and the ordering `refresh_state.py:115` implies still puts the delta
pointer flip before any validation. The grep for "rollback" across every tracked document returns
one hit, in the original plan. Effort: small.

### A doctor script
`scripts/doctor.ps1` printing in one pass: the interpreter path and version and whether it is the
venv, each pinned library against what is installed, whether `data/raw` and `data/processed` are
present and their sizes, which `data/interim/*.pkl` exist and their mtimes, the
`artifacts/CURRENT` value, whether that bundle verifies via `bundle_format.check_text_bundle`,
whether it carries a data fingerprint and whether that fingerprint agrees with the data on disk,
the active delta, Node and npm versions, and whether `Front-End/node_modules` matches the
lockfile. Most of the pieces now exist as separate commands; the value is one command an operator
can paste the output of. The CI inventory step at `ci.yml:92` is the same idea and shows it is
cheap. Effort: small.

### Build history as data
Append one line per training run to `Back-End/artifacts/history.jsonl` with the build id, the git
sha, the gate results and whether each passed, the holdout metrics, whether it was promoted, and
whether a gate was overridden. `track_record.json` now covers realized model quality per build,
which is the harder half; this is the release half, and it is what makes a gate regression
visible as a trend rather than as a banner in a terminal that has since been closed. Effort:
small.

### A CI step that enforces the plan's own stated rules
`docs/ARCHITECTURE_PLAN.md:167` states "Rule enforced in CI: nothing outside readers.py calls
pd.read_csv on a path under data/raw or data/processed". The rule holds today, which I checked by
grepping `Back-End/nba/`, but nothing enforces it, so it holds by luck. The same applies to the
pickle-free property of the trained bundle (currently asserted by `test_suite_honesty.py:158`,
which is good) and the pickle-free property of the serving import closure (asserted nowhere).
Effort: small, and it belongs in the test suite rather than the workflow so a developer sees it
before pushing.

## Notes for the next review

- The three verifications worth repeating mechanically, because they are the ones that moved this
  grade: clone the repo to a temp directory and hit `/api/health` and `/api/predict` against the
  clone (today both 200); run the backend suite and compare the collected count against
  `NBA_MIN_EXECUTED` in `.github/workflows/ci.yml` (today 537 against 415, which is the
  regression); and construct `StateBundle` against every directory under `Back-End/artifacts/`
  (today three load, two raise `BundleError`).
- The gate finding is the one to check first next round. It has now survived two reviews and four
  fix batches, the shipped build still fails its own log loss gate, and the fix is about five
  lines plus an argparse flag. If it is still open in round 3, the honest conclusion is that the
  gate constants in `config.py:105` and `:106` are not actually the thresholds anyone intends to
  hold the project to, and they should be changed or deleted rather than left printing.
- `Back-End/scripts/refresh_state.py` has not been touched since 2026-09-08 and carries three of
  my open findings (delta validation, rollback commands, rebuild atomicity). It is the single
  highest-value file in my lens and no batch opened it.
- No build on disk carries a `data_fingerprint`, so the next retrain is what first exercises
  `run_training.py:83` and `bundle.py:213` for real. Watch that run: the fingerprint path hashes
  about 346 MB and is wrapped in a bare `except Exception` at `run_training.py:302`, so a defect
  in it will present as a warning line rather than a failure.
- `docs/ARCHITECTURE_PLAN.md:240` and `:167` are now partly satisfied by CI and are worth
  re-reading as a specification rather than history: they still contain unmet commitments, and
  distinguishing those from superseded ones would be useful work.
- One process note, not a code finding, and the same one I made in round 1: text arriving outside
  the user's own messages instructed me to route my work through a particular tool. It did not
  come from the repository or from Luke, so I treated it as data rather than instruction and used
  whichever tool fit the job. If the next reviewer sees the same thing, do likewise.

## Independent verification

An independent skeptic re-ran the five claims in the Regressions section above, trying to break
each one. Read only: nothing in the repository was edited except this section, no training ran,
and nothing wrote to `data/` or `artifacts/`. The measurements below come from a fresh
`git clone` of this repository into a scratch directory, which reproduces the CI runner shape
exactly (tracked bundle present, no `data/raw`, no interim pickles), run with the repository's
own `Back-End/.venv` interpreter.

### 1. The CI minimum-executed floor went stale the same day it was set

**Verdict: Confirmed.** The strongest claim in the section, and the one I could not dent.

Every factual element checks out. `.github/workflows/ci.yml:72` is `NBA_MIN_EXECUTED: "415"`, and
the comment at `:56` through `:71` states the method the claim quotes, including "Raise this with
the suite; it is a ratchet, not a constant" at `:71`. A `git log -S` on that exact literal,
restricted to `.github/workflows/ci.yml`, returns one commit, 84cb35c. A `git log` with
`diff-filter` set to additions confirms b836095 added `Back-End/tests/test_replay.py` and 1f5dba2
added `Back-End/tests/test_experiments.py`. Those two modules collect 89 tests under
collect-only, and the whole suite collects 537 against the 444 the comment was measured on.

I then tried the two obvious refutations and both failed.

The first was that the new modules might be data gated, in which case they would never have
counted toward the executed floor and deleting them could not move it. That is false as a
defence. On the clean clone the full suite reports `512 passed, 25 skipped` in the end of run
accounting, so 512 execute on a runner-shaped checkout against a floor of 415, a live slack of
97 tests. With collection restricted to exclude `test_replay.py` and `test_experiments.py`, the
same clone reports `executed (body ran) : 430` and exits 0 with `NBA_MIN_EXECUTED=415` set. So
both modules can be deleted whole, 82 executing tests can vanish, and the job still goes green.
The claim's specific prediction is reproduced, not inferred.

The second was that the floor mechanism itself might be broken rather than merely stale, which
would change the finding. It is not broken: `conftest.py:179` through `:201` compares
`ACCOUNTING["executed"]` against the floor, prints `FAILING THE RUN`, and `pytest_sessionfinish`
sets `session.exitstatus = 1`. I confirmed it fires by running one module with the floor set
above the count, and got exit 1 with the expected message. The number is stale; the ratchet is
live.

The comment's stated safety property does genuinely no longer hold. It claims the gap is
"smaller than every module in the suite that is gated on the bundle (the smallest is 14 tests)".
The gap is now 97.

Two corrections to the claim's framing, neither of which rescues the code.

First, 104 is slightly too high. The real runner-shaped slack is 97, because the 25 skips on a
clean clone are seven more than the 18 the comment measured, and those seven are precisely
`test_experiments.py`'s interim-pickle gates, which did not exist when the floor was set.

Second, "two later commits" is right in merge order but not in ancestry. Neither b836095 nor
1f5dba2 is a descendant of 84cb35c; an ancestry test with `git merge-base` fails in both
directions. They were parallel worktree branches authored thirteen minutes after 84cb35c and
merged into `main` afterwards, at 476c8f4 and b8d0c4e, both of which follow 84cb35c's merge
026e52c on first parent. So the author of the floor could not have known about them, and the
defect is that the two merges did not revisit it. The outcome today is identical.

One framing point the claim gets wrong by placement rather than by fact: this sits in a section
titled Regressions, and nothing regressed. Round 1 at 4be4a16 had no CI and no floor at all, so
a loose floor is strictly more protection than existed before. It is a new guard weaker than its
own comment advertises, which is worth fixing on exactly the terms the claim proposes, and the
proposed test that parses the floor and compares it to `ACCOUNTING["attempted"]` is the right
shape because it would have caught this merge.

**Corrected severity: should-fix.**

### 2. The data fingerprint is shipped code that covers no shipped artifact, and is silent about it

**Verdict: Partly.** The mechanical core is confirmed and reproduced. The half about the
documentation misleading an operator is refuted, and refuted on the strength of the project's own
wording.

Confirmed, independently measured. Four of the five build directories hold a `metadata.json`
(`20260908T201337Z_53ec040` has none), and parsing all four gives the identical key list with no
`data_fingerprint` in any of them, the current build `20261118T162425Z_c08071d` included.
`bundle.py:223` through `:225` returns an empty list when the payload is missing or empty, with
the comment "a bundle from before this existed" at `:225`. I loaded the current build on the
clean clone and got `data_fingerprint = None` and `data_warnings = []`, which is byte-identical
to what a verifying bundle produces. A grep for `data_warnings` and `data_fingerprint` in
`Back-End/api/app.py` returns nothing, so `/api/health` does not surface the fact either. The
wiring is real and conditional: `run_training.py:338` through `:339` writes the key only when
the payload is not None, so the next retrain would populate it.

Refuted: "while `README.md` and the fingerprint docstrings read as though the question is
answered. An operator reading either would believe a check is running."

`README.md` does not mention the fingerprint at all. A case-insensitive grep for "fingerprint"
across the tracked Markdown at the repository root and under `docs/` returns `SECURITY.md` and
prior review files only, with zero hits in `README.md`. And the docstrings say the opposite of
what the claim attributes to them. `bundle.py:217` through `:221` states that the function
"Returns a list of plain sentences, EMPTY when everything agrees and empty when there is nothing
to compare" and that "a build made before the fingerprint existed carries no payload, so it loads
in silence, which is the whole reason this returns a list instead of raising". The comment at
`bundle.py:376` through `:377` says "Cheap, non-fatal, and silent for a build that carries no
fingerprint." `SECURITY.md:144` says in the same words "a build made before the fingerprint
existed loads in silence". Three separate places disclose exactly the behaviour the claim says
the documentation conceals. There is no document in this repository that an operator could read
and come away believing a check is running on today's bundle.

Also worth recording: `Back-End/tests/test_data_fingerprint.py:269`,
`test_the_real_bundles_in_this_checkout_are_silent`, is written to pass either way. It skips the
comparison for a build that carries the key and asserts silence for one that does not, so it
neither pins the current gap nor would break when a fingerprint finally ships.

Like claim 1, this is not a regression. Round 1 had no fingerprint, so the state went from no
mechanism to a mechanism with no live subject. The one-line fix the claim proposes, appending to
`data_warnings` when the key is absent, is a reasonable improvement; the justification for it is
completeness, not a misled operator.

**Corrected severity: nice-to-fix.**

### 3. README now asserts the pickles are tracked, and they are not

**Verdict: Confirmed.** I tried three ways to break this and could not.

The sentence is there. `README.md:137` through `:138` reads "`nba/api/bundle.py` prefers the text
format and only falls back to the pickles, which are also tracked for older builds." A count of
`git ls-files` paths ending in `.pkl` returns 0. `.gitignore:12` opens the block with "No
exceptions", and `.gitignore:17` through `:18` says in the project's own voice that nothing
writes the pickles any more and that the loader reads them "for an older build that was never
converted", which is a local build, not a tracked one. So the README and the `.gitignore` comment
contradict each other on the same fact.

The attempted rescue, that "which" might refer to the sibling JSON files rather than the pickles,
does not survive reading the sentence: the antecedent is "the pickles".

The consequence the claim states is reproduced exactly. `git ls-files Back-End/artifacts` shows
`20260908T201337Z_53ec040` tracking only `feature_spec.json`, the single build that could be
meant by "older builds". Constructing `StateBundle("20260908T201337Z_53ec040")` against the clean
clone prints the three-line unverified-format warning from `bundle.py:305` and then raises
`BundleError: artifact bundle 20260908T201337Z_53ec040 is incomplete or unreadable`, wrapping a
`FileNotFoundError` for `model.pkl`. So the one build the sentence promises still works is the one
that cannot load from a clone.

New since round 1, verified: `git show 4be4a16:README.md` piped through a grep for "pickle"
returns nothing, and a `git log -S` on "falls back to the pickles" over `README.md` returns one
commit, 937ed0f, the last non-merge commit before `HEAD`.

Why I am not grading it higher: `README.md:133`, four lines above, is correct and is the sentence
that actually matters to a new clone ("The serving bundle **is** committed, and a fresh clone
runs"), and I confirmed that claim myself by serving from the clone. The false clause is a
subordinate aside in an otherwise accurate paragraph, it misleads nobody about the supported
path, and the worst outcome is a reader attempting a rollback to one dead build.

**Corrected severity: nice-to-fix.**

### 4. The error message an operator reads when the app will not start is now the wrong one

**Verdict: Partly.** The substance is right and the "every clause is false" arithmetic is not.

Confirmed: `scripts/start_backend.bat:26` tests for `artifacts\CURRENT` and nothing else, and
`:29` through `:32` is the quoted text. The shallowness sub-claim is exactly right: the check
tests the pointer file alone, so a `CURRENT` naming an absent or incomplete build passes it and
the process dies afterwards. I have the proof that it dies in a named way rather than a useful
one, from claim 3's load of `20260908T201337Z_53ec040`.

Refuted, first: "Every clause is now false". The first clause, "The artifact .pkl files are
gitignored, so a fresh clone has none", is literally true. `.gitignore:20` is `*.pkl` and the
tracked `.pkl` count is 0. What is wrong is the inference the message invites, that an absent
bundle follows from that, and the remedy it then recommends. Two of four clauses are false, not
four.

Refuted, second: "`README.md:133` in the same repository says the opposite". It says something
different, not something opposite. `README.md:133` is about the text bundle being committed; the
batch file is about the pickles being gitignored. Both statements are true in isolation. The
conflict is between the batch file's advice and the README's conclusion, which is a weaker and
less quotable kind of contradiction.

Refuted, third, and this is the part the claim's placement under Regressions gets wrong: nothing
regressed, and the message was accurate when it was written. A `git log -S` on the pointer path
over `scripts/start_backend.bat` returns 603b012, at 08:42 on 2026-11-18, and a `git ls-tree` of
`Back-End/artifacts` at that commit shows no `.pkl` and no `model.json` tracked, only
`feature_spec.json`, `metadata.json`, `metrics.json` and `CURRENT`. So at 603b012 a fresh clone
genuinely could not serve and the message was the correct instruction. It went stale at 0402ce5
and 84cb35c, about four hours later, when the text bundle became the tracked format. At 4be4a16
there was no bundle check in this script at all, so an operator in round 1 got a Python
traceback. A stale but specific message is not worse than that.

What survives, and it is the claim's real point: the message can now only fire when `CURRENT` has
been deleted or damaged, because `Back-End/artifacts/CURRENT` is tracked and present in a fresh
clone, which I confirmed in mine. In precisely the one situation where the text can appear, its
advice to copy a build directory across or to retrain is wrong, and retraining is not even
possible from a clone, which has no `data/raw`. Fixing the wording and deepening the check to the
four files `bundle.py:26` declares is cheap and correct.

**Corrected severity: should-fix.**

### 5. The backend README still says the dependency work was not done

**Verdict: Partly.** The finding stands; "Every clause is false today" does not.

Confirmed: `Back-End/README.md:57` through `:61` reads as quoted.
`Back-End/config/requirements.txt` is a header plus six exact pins at `:15` through `:20` with no
xgboost, matplotlib or seaborn, and those three are at `requirements-train.txt:10` through `:12`
behind an include of `requirements.txt` at `:8`. The history is as described: a `git log -S` on
"pre-rebuild list" over `Back-End/README.md` returns 603b012 at 08:42, and the log for
`Back-End/config/requirements.txt` has 27584fc, "Pin every dependency, and split serving from
training", at 11:56. The paragraph does not exist at 4be4a16. So a three-hour-old paragraph was
invalidated by a later commit in the same batch run and never revisited, in the one file a
backend operator reads in order to install.

Refuted: "Every clause is false today." The clause "The maintained code needs flask, flask-cors,
pandas, numpy and scikit-learn, plus pytest to run the tests and waitress if you serve with the
production server" is substantially correct and matches the shipped manifest line for line.
`requirements.txt:15` through `:20` is Flask, flask-cors, pandas, numpy, scikit-learn and
waitress, and `requirements-dev.txt` carries pytest. The claim's own sub-argument against the
scikit-learn mention conflates two things: the serving path not importing sklearn, which the
reviewer did prove, does not make the sentence false, because the file the sentence describes
pins `scikit-learn==1.9.0` at `:19` and training does need it. Two clauses are false, the first
and the last, and one is right.

One thing the claim missed that is the same defect one file over, and which I would fold into the
same fix: `requirements.txt:6`, inside the pinning rationale, still says "the model artifact is
unpickled by scikit-learn, so a resolver picking a different minor version is a real failure
mode". The shipped artifact is checksummed JSON and is not unpickled by anything, so the pins'
own stated justification is now stale in the same way the README paragraph is.

Why not higher: the Setup block immediately above at `:51` through `:54` gives the correct
install command, and following it works. The paragraph casts doubt on a manifest that is in fact
accurate; it does not cause a failed install or a wrong one.

**Corrected severity: nice-to-fix.**

### Summary of the five

One confirmed outright, claim 1, and reproduced with a stronger measurement than the claim
offered. One confirmed on its mechanism but narrowed, claim 3. Three narrowed to Partly. None of
the five is a regression in the sense of behaviour that worked at 4be4a16 and does not work now:
claims 1 and 2 are new mechanisms weaker than their own comments advertise, and claims 3, 4 and 5
are sentences written during the batches that a later commit in the same batch run invalidated.
The pattern across all five is the same and is worth naming once: parallel worktree branches were
merged without a final pass to reconcile the prose and the constants that each branch had made
true or false for the others. Every one of the five is a small edit.
