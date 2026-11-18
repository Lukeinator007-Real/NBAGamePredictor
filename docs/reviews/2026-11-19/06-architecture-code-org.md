# Architecture and Code Organisation Review, round 2

Reviewer: 06-architecture-code-org (senior software architect lens)
Commit: e7412c2, branch main. Date: 2026-11-19. Round 1 reviewed 4be4a16 and graded 6.5.

## Grade: 7/10 (round 1: 6.5)

Half a point, and I want to be precise about what bought it and what very nearly
cancelled it, because a great deal of work landed here that my lens does not pay for.

What bought it. In round 1 I said almost all the structural risk sat at two edges: the
legacy tree that was never removed, and the serving boundary where request-time inputs
meet precomputed state. Both edges are now genuinely closed, not papered over. The
repository boots from a clone: `Back-End/artifacts/20261118T162425Z_c08071d/` ships
`model.json` and `team_state.json` as checksummed text inside a versioned envelope
(`Back-End/nba/bundle_format.py:124`, `:239`, `:271`), no `.pkl` is tracked anywhere
(`git ls-files | grep pkl` is empty), and the loader's error contract no longer leaks: every
failure class a half-copied bundle can produce is re-raised as `BundleError`
(`Back-End/nba/api/bundle.py:46`, `:383`), and a `CURRENT` containing `../..` is refused
by name rather than resolved (`bundle.py:40`, `:375`). The rest and back-to-back seam is
wired through a real derivation with an explicit `schedule_known` flag plumbed from
`state_store.derive_rest` (`Back-End/nba/features/state_store.py:129`) to the API
(`Back-End/api/app.py:1164`) to the sentence layer
(`Back-End/nba/explain/narrative.py:130`) to the response
(`app.py:1336-1346`). And the single property I most wanted, that someone other than one
laptop can verify the invariants, exists: `.github/workflows/ci.yml` runs both halves on
push and pull request, with pinned dependency manifests
(`Back-End/config/requirements.txt`, `-dev`, `-train`), an executed-test floor, and a
grouped skip report. `Back-End/tests/test_docs_truth.py:98-227` pins the README's numbers
to `metrics.json`, which is better documentation discipline than most production
repositories have.

What nearly cancelled it. The serving module went from 323 lines to 1,976
(`Back-End/api/app.py`, verified against `git show 4be4a16:Back-End/api/app.py | wc -l`).
It now holds eight routes, CORS policy, five error handlers, startup validation, a health
probe with its own cache and lock, a batch route, two artifact routes, and a 298-line
`_predict_payload` (`app.py:1111-1407`), in a module that is still not part of any
package and still patches `sys.path` to import its own code (`app.py:92`). Beside it sits
`Back-End/nba/api/routes/__init__.py`, zero bytes, tracked in git, imported by nothing:
the fossil of a split somebody intended and nobody did. The package is still not
installable, and the `sys.path.insert` sites I counted at three in round 1 are now seven.
The structural documentation now describes under half the code it maps:
`docs/PROJECT_STRUCTURE.md:25-72` and `START_HERE.md:129-152` both omit `nba/evaluate/`,
`nba/replay/` and `nba/experiments/`, which are 5,720 of the package's 10,886 lines, and
`PROJECT_STRUCTURE.md:68-74` lists 6 of the 23 test modules. And the test suite went from
7.9 seconds to 231, with no fast and slow split and no registered markers, 187 of those
seconds in one test whose own docstring says it runs in "seconds"
(`Back-End/tests/test_train_serve_parity.py:189`).

Not higher, because two thirds of my round 1 should-fix and improvement list is untouched
and three new layering violations were added on top of it. Feature-group knowledge is now
spread across five sites instead of four, with the same two silent-failure paths intact
(`explain/contributions.py:79-81`, `explain/narrative.py:183`). `assemble.py` still mixes
the pure builder with pickle-reading training assembly behind function-local imports that
dodge a circular dependency (`features/assemble.py:84-88`). `config.py:104` still declares
acceptance gates the model "must clear to ship" while `run_training.py:235-242` prints
PASS or FAIL and promotes anyway. The training layer now imports the serving loader
(`nba/train/run_training.py:18`) and reaches outside the package through `sys.path` to
import a loose script (`run_training.py:72-75`). Production code branches on whether
pytest is loaded (`app.py:305`).

Not lower, because none of this is architectural confusion. The dependency direction
inside `nba/` is still correct and still enforced: nothing outside
`nba/ingest/readers.py` parses a raw CSV (I grepped every `read_csv` under `nba/`; the only
other references to `paths.RAW` are a `stat()` in `bundle.py:160` and a hash in
`run_training.py:91`), `build_matchup_vector` is still a pure function of two frozen state
objects (`features/assemble.py:33`), and the three new packages are each better documented
at their boundary than most of the old ones, with real `__init__` contracts and explicit
`__all__` (`nba/evaluate/__init__.py:1-56`, `nba/replay/__init__.py:1-99`). The front end
is the quiet success story for my lens: 4,611 lines across components, lib and hooks with
nothing over 366 lines and no duplicated API call. The problems above are concentration and
drift, not a bad design.

### What would raise this by 1 point

- Split `Back-End/api/app.py` into a package. The seams are already drawn by the comment
  banners at `:430`, `:794`, `:1472`, `:1680`: routes, health, predict, batch, artifacts.
  Either fill `Back-End/nba/api/routes/` or delete it, but do not leave a zero-byte
  tracked package standing in for the work.
- Add `Back-End/pyproject.toml` declaring `nba` and the Flask app as packages, with
  `[tool.pytest.ini_options]` carrying `testpaths` and a registered `slow` marker, and
  install with `pip install -e .`. Then delete all seven `sys.path.insert` sites
  (`api/app.py:92`, `scripts/data_manifest.py:65`, `scripts/refresh_state.py:36`,
  `tests/conftest.py:40`, `tests/test_data_fingerprint.py:37`,
  `tests/test_data_manifest.py:22,23`).
- Bring `docs/PROJECT_STRUCTURE.md` and `START_HERE.md:129-152` up to the code: three
  missing packages and seventeen missing test modules.
- Mark `test_serving_rollup_reproduces_training_rollup_exhaustively`
  (`tests/test_train_serve_parity.py:186`) slow, fix its docstring, and document
  `pytest -m "not slow"` as the inner loop.
- Run ruff over `Back-End/nba`, `api`, `scripts`, `tests`, delete the dead imports in the
  16 modules listed below, and add ruff to `requirements-dev.txt` and to a CI step. The
  front end already fails CI on a lint warning; the back end has no linter at all.

### What would raise this by 3 points

All of the above, plus:

- One `GROUPS` registry in `features/spec.py` owning display label, sentence builder and
  evidence builder, with `contributions.grouped`, `narrative.sentence_for` and
  `app._evidence_for` reading from it, both silent paths raising, and the hand-built
  projection dicts at `app.py:1241-1249` deleted.
- `features/assemble.py` split into the pure builder and `features/training_frame.py`, so
  the module docstring's purity claim is true of the module and the local imports at
  `:84-88` disappear.
- A `# --- Serving ---` block in `config.py` holding `PICK_STRENGTH_BANDS`,
  `SERVE_PLAYER_LIMIT` and `RECONCILIATION_TOLERANCE`; `state.py:67` defaulting to
  `config.ROTATION_MIN_WEIGHT` instead of a literal `10.0`; and `app.py:1257`'s
  `always_home` fallback of 0.55 replaced by a `BundleError` at load time.
- The train-to-api dependency reversed: move `FINGERPRINT_SCHEMA`,
  `CHEAP_FINGERPRINT_FIELDS`, `BUILD_ONLY_FINGERPRINT_FIELDS`, `FINGERPRINT_KEY`,
  `DELTA_POINTER_KEY` and `read_delta_build` out of `nba/api/bundle.py` into a
  `nba/data_fingerprint.py` both layers import downward, and make `data_manifest` an
  importable module inside the package rather than a script reached through `sys.path`.
- One public roster-aggregate entry point shared by `rotation._team_season_rollup`,
  `state_store` and `RosterState.aggregates`, and `_latest_roster` renamed to a public
  name now that production code depends on it across a module boundary
  (`state_store.py:80`).
- The speculative shims collapsed now that the work they hedged against has landed: the
  22 candidate filenames and metrics keys at `nba/api/bundle.py:72-90`, the three-deep
  name fallback and stale comment at `app.py:700-745`, and the route sniffing at
  `Front-End/src/hooks/useModelInfo.js:17-26`.
- An `artifacts/BUILDS.jsonl` ledger, promotion via a temp directory renamed into place,
  a retention rule, and the removal of `artifacts/20260908T201337Z_53ec040`, which still
  contains one file.

## Round 1 findings, re-checked

Every finding from every section, in round 1 order. Where the independent verifier
narrowed a claim, the narrowed version is what I re-checked.

### Strengths (re-confirmed)

| Finding | Verdict | Evidence |
|---|---|---|
| Single ingress point is real | Holds, and survived three new packages | Grepped every `read_csv` under `Back-End/nba`: only `ingest/readers.py`. `paths.RAW` appears elsewhere only at `api/bundle.py:160` (a `stat()`) and `train/run_training.py:91` (a hash). `nba/replay` reaches interim tables through `redirect_interim` (`replay/reconstruct.py`), not through new readers. |
| Write guard implemented correctly | Holds, and is now enforced by a source test | `nba/paths.py:48`; `tests/test_ids.py:58-66`; `tests/test_data_manifest.py:572-583` now asserts every writer calls `assert_writable` before `ensure_dir`. |
| Fail-fast on model and spec disagreement | Holds and extended | `api/bundle.py:439-474` now also checks the nine required `metadata.json` keys and that `scaler_mean`, `scaler_scale` and `coefficients` each cover exactly the live spec. |
| Parity tested at two levels | Holds and materially extended | `tests/test_train_serve_parity.py:186` sweeps every team-game from the sweep season across all six aggregates; `:320` raises the through-the-artifact floor from 4 to 20 teams; `nba/replay/` adds a whole serve-path replay with an empirical leak proof. |
| Explanation module is a clean abstraction | Holds | `explain/contributions.py:44-90` unchanged in shape; reconciliation still asserted per request (`app.py:1409`). |
| Atomic artifact promotion | Holds for the pointer, not for the build | `train/run_training.py:367-370` still `os.replace` on CURRENT. But `:266` still writes the build directory in place, which is how the one-file build still on disk came to exist. |

### Urgent

| Finding | Verdict | Evidence |
|---|---|---|
| U1. Documented training command runs the superseded pipeline (narrowed to: stale docs point at legacy scripts that write outside the guard) | **Partly** | The documentation half is fixed well. `scripts/train_model.bat` is deleted (`git diff --stat 4be4a16 e7412c2` records 43 removed lines for it and no replacement), `README.md:102-113` now carries an explicit "do not run them" warning naming the guard bypass, and `docs/QUICK_START.md:90` and `docs/PROJECT_STRUCTURE.md:168` say the same. The code half is unchanged: `git ls-files Back-End/data_pipeline Back-End/models Back-End/config` still returns seven legacy files, and `data_pipeline/build_datasets.py:293,323,345,439` and `comprehensive_feature_engineering.py:548` still write inside the preserved tree with no `assert_writable` call (grepped every `assert_writable` caller; none is in `data_pipeline/` or `models/`). |
| U2. Runnable bundle gitignored, and the failure escapes the error contract (narrowed to should fix) | **Fixed** | `git ls-files Back-End/artifacts` returns `model.json` and `team_state.json` for four builds plus `CURRENT`; `git ls-files \| grep pkl` is empty. `.gitignore:12-20` records why the negation approach was abandoned in favour of text. `api/bundle.py:46` lists eleven failure classes and `:383-388` re-raises all of them as `BundleError` naming the build. `:40` and `:375-377` added a build-id pattern check so a traversal pointer is a `BundleError` rather than a load from outside the tree. |
| U3. `D_rest` and `D_b2b` structurally dead at serve time, behind a live UI panel | **Fixed** | `state_store.derive_rest` (`:129-177`) computes the real clipped gap and the back-to-back flag from `last_game_date` and the tipoff, using `config.REST_CLIP_LO/HI` and `config.B2B_MAX_GAP_DAYS`. `state_from_dict` (`:691`, precedence documented at `:698-707`) derives when `game_date` is supplied. `app.py:1162-1165` passes `game_date=supplied_date`. When no date is supplied the group is labelled assumed rather than printed as fact: `app.py:1104-1106` withholds `rest_days`, `narrative.py:130-133` returns the assumption sentence, `app.py:1336-1346` adds the `schedule` block and `:1311-1315` the limitation, and `tests/test_api_contract.py:342-358` asserts all of it. The placeholders are now named constants (`config.ASSUMED_REST_C`, `ASSUMED_B2B`) rather than inline literals. |
| U4. README describes a system that no longer exists | **Fixed, and now defended** | `README.md:1-74` describes the logistic model, the measured holdout table, the snapshot date and the current layout. No occurrence of "XGBoost" or "62%" except in the explicit legacy warning at `:104-113`. `tests/test_docs_truth.py:98-227` parses the README table and asserts the build id, the as-of date, every holdout figure, the game count, the Brier skill, the validation block, the feature count and the model name against the bundle, and `:218` asserts the deleted product is not re-advertised. |

### Should fix

| Finding | Verdict | Evidence |
|---|---|---|
| SF1. Roster aggregate arithmetic implemented twice | **Partly** | Real progress: `state_store.py:324` now calls `rotation._team_season_rollup` for the snapshot path, so the stored aggregates come from the training rollup rather than a second implementation. But `RosterState.aggregates` (`features/state.py:67-125`) is still a separate formula, still used at override time (`state_store.py:771`), and the HHI expression still exists twice: `rotation.py:93` as `(shares ** 2).sum()` and `state.py:120` as `sum(s * s for s in shares)`. The compensating tests are now strong: `tests/test_roster_math.py:121-141` compares against the training formula directly and `test_train_serve_parity.py:68,316-320` covers all six aggregates over at least 20 teams. Structure unchanged, test coverage much better. |
| SF2. Feature-group knowledge duplicated across four files with silent failure modes | **Open, slightly worse** | `features/spec.py` still has no group registry (the `group` field at `:40-58` is all it owns). `contributions.py:25-32` still holds `GROUP_LABELS` and `:79-81` still skips a group absent from that list while its contribution stays in `total_logodds`. `narrative.py:183` still returns `""` for an unknown group. `app.py:1069-1095` `_evidence_for` still returns `{}` at `:1095`. Nothing anywhere references `GROUP_LABELS` except `contributions.py` itself, so no test covers the spec-to-labels agreement. A fifth site was added: `app.py:1241-1249` hand-projects ten state fields into two dicts purely so the narrative layer can see `schedule_assumed`. |
| SF3. `assemble.py` mixes the pure builder with pickle-reading training assembly | **Open** | `features/assemble.py:1-7` still claims the module "imports no reader, touches no module global and reads no file"; `:83-110` still reads four pickles and still uses five function-local imports at `:84-88` to dodge the circular dependency. `tests/test_assemble.py:96` still inspects only `build_matchup_vector`. The six unused names at `:15-17` are still imported. |
| SF4. `config.py` covers the training layer only; serving keeps its own literals | **Partly** | Fixed for rest: `config.py:91-99` now owns `REST_CLIP_LO/HI`, `B2B_MAX_GAP_DAYS`, `ASSUMED_REST_C`, `ASSUMED_B2B`, and `config.py:93-95` even records the follow-up that `rest.py` still spells the numbers inline. Open for everything else: `app.py:515-521` still holds the confidence bands as a literal, `app.py:1257` still falls back to `0.55` for the holdout base rate, `app.py:1289` still caps the player list at `[:12]`, `app.py:183` holds the reconciliation tolerance, and `features/state.py:67` still defaults `rot_min_weight` to a literal `10.0` duplicating `config.ROTATION_MIN_WEIGHT`. |
| SF5. Acceptance gates declared as ship blockers and not enforced | **Open** | `config.py:104` still reads "Acceptance gates (the model must clear these to ship)". `train/run_training.py:235-240` still computes `ok_ll` and `ok_acc`, prints PASS or FAIL, and only `:241` raises, for `beats_elo`. No `--allow-gate-miss` flag exists. The README is now honest about the 0.0023 miss (`README.md:52-54`), so the user-facing half is fixed and the config comment is the part still lying. |
| SF6. Team code list in two places, nothing asserting they agree | **Open, no drift** | `nba/api/teams.py:2-10` and `Front-End/src/data/team_info.json` still both hold 30 codes. I compared them: identical sets, no difference either way. Nothing asserts it; grepping `team_info` across `Back-End/tests` returns nothing. `/api/teams` is still unconsumed: `Front-End/src/hooks/useModelInfo.js:8` lists it only as a route not to probe, and `lib/teamColors.js:7` still builds the picker from the JSON file. |
| SF7. `resolve()` reaches a team through two string hops and carries an unused parameter | **Open** | `api/bundle.py:478` still has the `alias_map` parameter and no caller passes it (grepped `resolve(`: `app.py:501-512` and three tests, none with a second argument). `:485` still has the insertion-order-dependent `key.endswith(" " + s)` fallback. No startup check that all 30 codes resolve. |

### Nice to fix

| Finding | Verdict | Evidence |
|---|---|---|
| NF1. Dead imports in 14 modules | **Open, and three new ones** | Re-ran the AST scan over `Back-End/nba`, `api`, `scripts`, `tests` (ignoring `__future__`). Still dead: `api/bundle.py:10,12` (`pd`, `config`), `features/assemble.py:15-17` (six names), `explain/contributions.py:22` (`np`), `features/player_index.py:14` (`np`), `features/rest.py:9` (`np`), `features/state.py:11` (`Optional`), `ingest/readers.py:18,19` (`config`, `parse_dt`), `train/leakcheck.py:4` (`np`), `train/run_training.py:15,25` (`pd`, `apply_model`), `train/train.py:19,22,27,28,29` (five names), `scripts/refresh_state.py:38` (`pd`), `tests/test_ids.py:10` (`config`), `api/app.py:101` (`StateBundle`). Fixed: `state_store.py` and `app.py`'s `config`. New: `nba/experiments/harness.py:32` (`np`), `nba/replay/harness.py:36` (`LeakGuardError`), `tests/test_bundle_format.py:80` (`sklearn`). Still no linter configuration anywhere in the repository for Python. |
| NF2. Serving fields and endpoints computed and consumed by nobody | **Partly** | Now consumed: `/api/model` by `hooks/useModelInfo.js:89`, the `rotation` block by `lib/predictionFields.js:224-226` and `components/PlayerImpactPanel.js:79`, and `/api/track-record` and `/api/coverage` by `useModelInfo.js`. Still unconsumed: `explanation.groups[].evidence` has no front-end reader (grepped `.evidence` across `Front-End/src`, nothing outside tests), though `tests/test_api_contract.py:358` now asserts on it, so it is at least a tested contract rather than dead weight. `/api/teams` still has no caller. `TeamState.display` is still populated (`state_store.py:774`) and read only for the schedule flag (`app.py:723-725`), while `_side_block` at `app.py:1100` and `:1107` still reaches past the dataclass into the raw dict for `record` and `last_game_date`: two parallel accessors, as in round 1. |
| NF3. No package metadata, so modules patch `sys.path` | **Partly, and the symptom spread** | The dependency half is fixed and fixed well: `Back-End/config/requirements.txt` pins Flask, flask-cors, pandas, numpy, scikit-learn and waitress exactly, with `requirements-dev.txt` and `requirements-train.txt` splitting pytest and the training-only stack, and `ci.yml:88-92` is an automated check that they install. The packaging half is untouched: no `pyproject.toml` or `setup.py` under `Back-End`, no pytest configuration file, no registered markers, `Back-End/api/` still has no `__init__.py`, and the `sys.path.insert` count went from 3 to 7 (`api/app.py:92`, `scripts/data_manifest.py:65`, `scripts/refresh_state.py:36`, `tests/conftest.py:40`, `tests/test_data_fingerprint.py:37`, `tests/test_data_manifest.py:22,23`) plus a different-in-kind one at `train/run_training.py:73`. |
| NF4. Artifact builds retained with no retention rule, one incomplete | **Open** | `Back-End/artifacts/` now holds five builds. `20260908T201337Z_53ec040/` still contains exactly one file, `feature_spec.json`, so the aborted build is still indistinguishable from a good one by anything but inspection. No `BUILDS.jsonl` or equivalent exists (grepped `BUILDS` across `nba/`: nothing). `run_training.py:266` still creates the destination directory directly rather than building in a temp directory and renaming. |
| NF5. Tests import a private serving function; unused `games_in_last_4` | **Regressed on the first half** | `state_store._latest_roster` is still private (`state_store.py:355`) and still imported by `tests/test_train_serve_parity.py:34` and `tests/test_state_vintage.py:33`. Worse, production code now crosses a module boundary on an underscore name too: `state_store.py:80` imports `rotation._team_season_rollup`, and `experiments/inputs.py:199` calls it as well. The round 1 point stands and is now load-bearing: this is a public seam that has not been named as one. `rest.py` still computes both windows and `assemble.py:73` still merges only `games_in_last_7`. |

### Improvements to existing systems

| Finding | Verdict | Evidence |
|---|---|---|
| I1. Give `state_store` a schema, not an ad-hoc dict | **Partly** | Real progress. The serving state now travels in a versioned, checksummed envelope: `bundle_format.py:124` (`FORMAT_VERSION`), `:239-248` (envelope with `payload_sha256`), `:271-335` (a reader that refuses an unknown version and a failed checksum by name). `serving_state_from_payload` (`:953-1002`) validates the top-level shape, `teams`, `latest_season`, duplicate team ids and non-integer ids. What is still missing is the per-team key set: `:991` accepts any dict as a team row, so a rename inside `build_serving_state` still surfaces as a `KeyError` at request time (now caught as a typed 422 at `app.py:1193-1199` rather than a 500, which is better but is still not load-time detection). No `state_schema_version` for the row shape. |
| I2. Make the training frame assembly declarative | **Open** | `features/assemble.py:69-80` still hardcodes the four column lists and `:83-110` the four `read_pickle` calls and the merge order. The `validate="one_to_one"` guards are still there and still good. Adding a feature still means the same seven edit sites. |
| I3. Separate the two things called "api" | **Open, and the ambiguity grew** | `Back-End/nba/api/` and `Back-End/api/` both still exist with the second importing the first (`app.py:101-104`). A third member joined the confusion: `Back-End/nba/api/routes/__init__.py`, zero bytes, tracked, imported by nothing (grepped `api.routes`, `from .routes`, `import routes`: no hits). |
| I4. Extend the leak and parity guards to the paths they miss | **Partly** | The parity half is fixed emphatically: the floor of 4 became an exhaustive sweep over every team-game (`tests/test_train_serve_parity.py:186`), the through-the-artifact test now requires 20 teams (`:320`), and `nba/replay/` adds a serve-path replay with a static leak assertion and an empirical scramble-and-delete proof (`replay/leakguard.py`). The leak half is not: `train/leakcheck.py:38` `as_of_violations` is still defined and still called by nothing (grepped the whole backend; one hit, the definition). |

### New things to add

| Finding | Verdict | Evidence |
|---|---|---|
| N1. A serving-contract test that no shipped feature is constant across matchups | **Partly** | The underlying defect is fixed and tested at the unit level (`tests/test_serving_state.py:95-96` asserts two different game dates give different rest) and the replay harness measures per-feature divergence between the serve path and training. But no HTTP-level test sends two different `gameDate` values and asserts the `rest_schedule` log-odds differ: grepping `gameDate` across `Back-End/tests` returns only malformed-input cases (`test_api_batch.py:132`, `test_api_contract.py:449`). The generic guard I asked for, that no shipped group takes an identical value across three matchups, does not exist. |
| N2. A smoke test that runs against a clean checkout | **Fixed in substance** | `ci.yml:74-131` checks out fresh, installs from the manifests, records what the checkout does and does not contain, and runs the suite with the bundle present. `ci.yml:132-184` does the same for the front end including a discovery count that fails on zero. This is the clean-stranger exercise I asked for, and it is why U2 could be found and fixed. It does not start the API and curl `/api/health`, but `tests/test_health_contract.py` covers that in-process. |
| N3. An architecture decision record for the serving boundary | **Open** | No ADR in `docs/`. The serving contract is now documented, but scattered: `app.py:1-78` (the module header), `features/spec.py:84-132` (the out-of-distribution policy), `state_store.py:40-60` (the schedule precedence), `README.md:89-100` (the route table). No one page states what the API guarantees, which features need request-supplied inputs, what happens when they are absent, and which response fields are stable. |
| N4. A pre-commit or CI hook running the tests plus a linter | **Partly** | The tests half is fixed (`ci.yml`). The linter half is not for Python: no ruff, flake8 or pylint anywhere (grepped `ci.yml`, all three requirements files). The front end is linted, because `ci.yml:181-184` runs `npm run build` with `CI` true, which makes react-scripts treat eslint warnings as errors. |

## Regressions

### R1. The serving module became a 2,000-line monolith, with a zero-byte package standing where the split should be

- Where: `Back-End/api/app.py` (1,976 lines; 323 at 4be4a16);
  `_predict_payload` at `app.py:1111-1407`; `Back-End/nba/api/routes/__init__.py` (0 bytes,
  tracked, imported by nothing)
- Why it matters: this is the module that answers every request, and it is the one place
  in the project where no boundary was drawn as it grew six-fold. It now owns eight
  routes, the CORS allowlist, five error handlers, the bundle cache with its lock, eager
  startup validation, a health probe with a second cache and a second lock, batch
  validation and echo, two artifact-serving routes with their own field tables, and a
  298-line prediction function. Four of the author's own comment banners (`:430`, `:794`,
  `:1472`, `:1680`) mark the natural module seams, and the empty `nba/api/routes/` package
  says somebody meant to act on them. Nothing in the repository explains why they did
  not. The cost is concrete: every agent touching the serving path edits the same file, a
  reader cannot find the prediction path without scrolling past the batch route, and the
  module is still outside any package so it cannot be imported without a `sys.path`
  patch.
- Fix: create `nba/serving/` with `app.py` (the factory), `errors.py`, `health.py`,
  `predict.py`, `batch.py` and `artifacts.py`, moving code without rewriting it; make the
  entry point `nba.serving.app:app` so waitress and the tests agree; delete
  `nba/api/routes/` or make it that package. Do this before the next feature lands in
  `app.py`, not after.

### R2. The dependency direction now points upward in two places

- Where: `Back-End/nba/train/run_training.py:18`
  (`from ..api import bundle as api_bundle`, used at `:110`, `:127`, `:131`, `:132`,
  `:137`, `:339`); `Back-End/nba/train/run_training.py:64-75` (`_data_manifest_module`,
  which inserts `Back-End/scripts` into `sys.path` and imports `data_manifest`)
- Why it matters: in round 1 the direction was clean, serving depended on features and
  nothing depended on serving. Now the training layer imports the serving loader for six
  symbols, five of which are constants (`FINGERPRINT_SCHEMA`, `FINGERPRINT_KEY`,
  `CHEAP_FINGERPRINT_FIELDS`, `BUILD_ONLY_FINGERPRINT_FIELDS`, `DELTA_POINTER_KEY`) and
  one of which is a small reader (`read_delta_build`). Those are a shared vocabulary
  between the two layers, so they belong below both, not inside one of them. The second
  case is worse: a module inside the package reaches outside it through `sys.path` to
  import a loose script, and its own docstring concedes the problem
  (`run_training.py:66`: a script rather than a package). That import cannot be resolved
  by any static tool, breaks if the script is ever moved, and is the reason two test
  modules carry their own `sys.path` patches (`tests/test_data_manifest.py:22,23`).
- Fix: move the fingerprint vocabulary into a new `nba/data_fingerprint.py` that both
  `nba/api/bundle.py` and `nba/train/run_training.py` import downward, and move
  `scripts/data_manifest.py`'s importable half into `nba/manifest.py`, leaving
  `scripts/data_manifest.py` as a thin `python -m` wrapper.

### R3. The inner test loop went from 8 seconds to 4 minutes, with no way to opt out

- Where: measured `532 passed, 5 skipped in 231.11s` with
  `--durations=20`; `187.65s` of that in
  `Back-End/tests/test_train_serve_parity.py:186`
  (`test_serving_rollup_reproduces_training_rollup_exhaustively`), whose docstring at
  `:189` says "About 8,494 comparisons, seconds to run"; no `pytest.ini`,
  `pyproject.toml` or `[tool.pytest.ini_options]` anywhere under `Back-End`; no
  registered markers
- Why it matters: round 1's suite ran in 7.9 seconds, which is why it got run. 231
  seconds is past the threshold where a developer stops running the whole suite before a
  commit and starts running the one file they touched, which is exactly how the parity
  gap this project exists to close reappears. The specific waste is that 81 percent of
  the wall time is one test which CI skips (it is gated on `INTERIM_READY`, and the
  runner has no interim pickles), so the cost is paid only by the person who can least
  afford it and never by the machine that has time to spare. There is no `slow` marker to
  select against, because there is no pytest configuration file to register one in.
- Fix: add `[tool.pytest.ini_options]` with `markers = ["slow: ...", "needs_data: ...",
  "needs_bundle: ..."]`, mark `:186` slow, document `pytest -m "not slow"` in
  `START_HERE.md` as the inner loop and the full run as the pre-commit check, and correct
  the docstring at `:189`. If the sweep can be vectorised to a few seconds, better still.

### R4. Speculative compatibility shims for work that has since landed, three layers deep

- Where: `Back-End/nba/api/bundle.py:72-90` (22 candidate filenames and metrics keys for
  two artifacts); `Back-End/api/app.py:700-745` (`_schedule_assumed`, whose docstring at
  `:703-710` still says the serving state hardcodes rest at 2.0, and whose `:731-740`
  fallback reads `assumed_schedule` and `schedule_assumed` keys that nothing in the
  project produces); `Front-End/src/hooks/useModelInfo.js:17-26` (a regex for route names
  that look like a record, plus `FALLBACK_PATHS = ['/api/backtest', '/api/track_record']`)
- Why it matters: this is the structural signature of the four batches, and it is the one
  thing my lens would not have been held by anyone else. Each agent wrote defensive code
  against a sibling's work that was still in flight, and nobody removed the defence once
  the work landed. The costs are specific. `bundle.py` opens and parses up to eleven
  speculative filenames per build directory to find two that are now committed under
  settled names (`track_record.json`, `probability_intervals.json`), and offers eleven
  alternative `metrics.json` keys for payloads that are not in `metrics.json`.
  `_schedule_assumed` carries a comment that is now actively false, which in round 1 I
  called the most expensive kind of stale comment, plus a fallback chain for two key
  names that appear nowhere outside that function and the front end's mirror of it
  (`predictionFields.js:198-199`). And the front end does not know the route its own
  backend serves: `/api/track-record` exists at `app.py:1904`, is advertised at
  `app.py:1940`, and is absent from the client's fallback list, which guesses
  `/api/track_record` with an underscore. Today the regex at `useModelInfo.js:17` matches
  the advertised path so the panel works; if `/` ever stops listing routes, both
  fallbacks 404 and the track record silently disappears with no error anywhere.
- Fix: delete the candidate lists and keep one filename each, with a one-line migration
  note; rewrite `_schedule_assumed` to read `SCHEDULE_KNOWN_KEY` only and delete the two
  dead spellings and the stale comment; have `useModelInfo.js` call `/api/track-record`
  and `/api/coverage` directly and keep discovery only as a fallback, not as the primary
  path.

### R5. The code map now describes under half the code

- Where: `docs/PROJECT_STRUCTURE.md:25-72` and `START_HERE.md:129-152`, neither of which
  mentions `nba/evaluate/` (1,942 lines), `nba/replay/` (2,149) or `nba/experiments/`
  (1,629), which together are 5,720 of the package's 10,886;
  `docs/PROJECT_STRUCTURE.md:68-74` lists 6 of the 23 test modules; `README.md:69-70`
  summarises the package as "ids, paths, config, ingest, features, train, explain, api"
- Why it matters: `README.md:84` sends the reader to `PROJECT_STRUCTURE.md` for "the
  file-by-file version". A new contributor following that path will not learn that a
  serve-path replay harness, a backtest evaluation package and an experiments package
  exist, which means they will not know that `nba.replay` is where a serving change gets
  measured, and will not know that `nba.experiments` is the holdout-safe place to try a
  constant. These three packages are the most valuable additions of the four batches and
  they are invisible in every structural document. It is also the exact defect U4 was:
  the front door describing a system that is not there, just with the error running the
  other way.
- Fix: add the three packages and the full test list to `PROJECT_STRUCTURE.md` and the
  three packages to `START_HERE.md:129-152` and `README.md:69-70`. Then extend
  `tests/test_docs_truth.py` with a check that every directory under `Back-End/nba` and
  every file matching `Back-End/tests/test_*.py` appears in `PROJECT_STRUCTURE.md`, so
  this cannot drift again.

### R6. The CI executed-test floor is no longer a floor

- Where: `.github/workflows/ci.yml:59-72`, which states "426 of 444 collected tests
  executed" and that the floor of 415 "is eleven below measured"; measured locally today,
  537 collected and 532 executed
- Why it matters: the floor is the one mechanism stopping a change from quietly moving
  tests behind a data gate and still showing green. On the runner's shape (no raw data, no
  interim pickles, bundle present) the 18 documented skips give about 519 executed against
  a floor of 415, so roughly 104 tests could vanish behind a gate and CI would still pass.
  The comment calls it a ratchet and says to raise it with the suite; the suite grew by 93
  collected tests and the ratchet did not move. The gap is also larger than the biggest
  bundle-gated module, which the comment cites as the design constraint, so the stated
  property no longer holds.
- Fix: raise `NBA_MIN_EXECUTED` to about 505, correct the two measurement sentences, and
  better, compute the number instead of pinning it: have `conftest.py` write the executed
  count to a committed file and fail when it drops by more than a small margin, so the
  ratchet turns itself.

### R7. Production startup behaviour branches on whether pytest is imported

- Where: `Back-End/api/app.py:301-306` (`_eager_startup_is_strict` returns
  `"pytest" not in sys.modules`), called from `:308-317` and at import time from `:1964`
- Why it matters: the module's most important startup property, that a broken bundle makes
  the process refuse to start, is disabled by the presence of the test runner, so the
  branch that production takes is the one the suite never exercises by default. It is also
  unnecessary: `tests/test_api_batch.py:30`, `tests/test_api_hardening.py:37` and
  `tests/test_health_contract.py:37` already set `NBA_API_EAGER_BUNDLE=0` explicitly, and
  `test_api_hardening.py:34` even notes that the sniff makes their line redundant. Code
  that inspects `sys.modules` to decide how to behave is untestable in both directions and
  will surprise anyone who imports the app from a script that happens to have pytest
  loaded.
- Fix: delete `:305`, default `strict` to True, and set `NBA_API_EAGER_BUNDLE=0` in
  `tests/conftest.py` for the modules that need it, with one test that sets it to 1 and
  asserts the import raises on a broken bundle.

### R8. Twenty-one git worktrees are still registered inside the repository

- Where: `git worktree list` returns 21 entries, 20 of them under
  `C:/Users/luke/CodingProjects/NBAGamePredictor/.claude/worktrees/`, each on its own
  `worktree-agent-*` branch; `.gitignore:62-63` hides the directory from git status
- Why it matters: twenty full working copies of the project live inside the project
  directory, invisible to `git status` and so easy to forget. They are not a correctness
  problem but they are a real navigation and tooling problem: every recursive grep,
  every IDE index and every file search over the repository root returns twenty stale
  copies of each hit, which is exactly what happened to me on my first documentation
  grep in this round. They also hold twenty branches alive, so `git branch` and any
  future history work is noisier than it needs to be.
- Fix: `git worktree list`, confirm each branch is merged into main, then
  `git worktree remove` each one and `git worktree prune`. This deletes files, so it
  needs Luke's sign-off first under the project's own rule; propose the list before
  running anything.

## What I looked at

Read in full: `Back-End/nba/api/bundle.py`, `nba/api/teams.py`, `nba/config.py`,
`nba/features/{spec,assemble,state,state_store (selectively),rotation (the rollup)}.py`,
`nba/explain/{contributions,narrative}.py`, `nba/evaluate/{__init__,tiers}.py`,
`nba/replay/{__init__,reconstruct (the serving half)}.py`, `nba/experiments/__init__.py`,
`nba/train/run_training.py` (imports, fingerprint helper, gate block, artifact block),
`nba/bundle_format.py` (header, envelope, serving-state reader/writer),
`Back-End/api/app.py` (structure map plus every block I cite),
`.github/workflows/ci.yml`, `.gitignore`, `README.md`, `START_HERE.md` layout and limits,
`docs/PROJECT_STRUCTURE.md` tree, `Back-End/config/requirements*.txt`,
`Front-End/src/hooks/useModelInfo.js`, and my own round 1 report including the
independent-verification section.

Partially read: `Back-End/tests/{test_train_serve_parity,test_roster_math,test_api_contract,
test_docs_truth,test_track_record,test_data_manifest,test_serving_state}.py`,
`Front-End/src/lib/{predictionFields,teamColors}.js`,
`Back-End/data_pipeline/{build_datasets,comprehensive_feature_engineering}.py` (path setup
and write sites only).

Ran: the backend suite twice (`532 passed, 5 skipped in 323s`, then with
`--durations=20` in 231s); `CI=true npx react-scripts build` in `Front-End` (exit 0, no
warnings, 162.8 kB gzipped main chunk); an AST unused-import scan over `nba`, `api`,
`scripts` and `tests`; `git ls-files`, `git check-ignore`, `git worktree list` and
`git diff --stat 4be4a16 e7412c2`; a line-count comparison of `api/app.py`,
`nba/api/bundle.py` and `nba/features/state_store.py` against 4be4a16; an orphan-module
scan over every file in `nba/`; and a direct comparison of the 30 team codes in
`nba/api/teams.py` against `Front-End/src/data/team_info.json`.

Deliberately not covered: model quality, metric values, calibration, feature choice, the
two negative results, UI design, accessibility, and the internals of the evaluation and
interval arithmetic. Other reviewers own those. I did not read
`docs/ARCHITECTURE_PLAN.md` in full, did not open the data files, and did not run the
training, replay or experiment entry points (read-only brief).

## Strengths

### The clone-and-run problem is solved properly, not patched

- Where: `Back-End/nba/bundle_format.py:124`, `:239-248`, `:271-335`, `:1011-1016`;
  `.gitignore:12-20`; `git ls-files Back-End/artifacts`
- What and why: the obvious fix to round 1's U2 was a `.gitignore` negation for three
  pickles, which is what I proposed. The chosen fix is better than my proposal: a
  versioned, checksummed text format, so the committed bundle is data rather than code,
  a tampered artifact is a checksum failure instead of code execution on whoever loads
  it, and the format can be refused by a reader that predates it. The decision and the
  rejected alternative are both recorded at `.gitignore:12-20`, in the file where
  somebody would otherwise re-add the negation. That is the right place for that comment.
- Fix: none needed.

### The three new packages each state their own contract and their own limits

- Where: `nba/evaluate/__init__.py:1-30`, `nba/replay/__init__.py:1-60`,
  `nba/experiments/__init__.py:1-27`
- What and why: each package docstring says what it produces, what it refuses to claim,
  and what it does not read. `evaluate` states that both artifacts are optional for every
  consumer and that they are backtest records rather than a live one, with
  `record_kind` and `is_live_record` carried in the payload so nothing downstream has to
  infer it. `replay` opens with the four serving defects that were invisible to
  training-side tests, which is the clearest statement of why that package exists that
  anyone could write. `experiments` states that the holdout is closed and names the
  module that enforces it three ways. A reader who opens only these three files learns
  the shape of half the package.
- Fix: none needed, except that the three files are not referenced from any structural
  document (see R5).

### Documentation truth is now a test, not a hope

- Where: `Back-End/tests/test_docs_truth.py:98-241`
- What and why: the round 1 urgent finding that the README described a system that no
  longer existed is not merely fixed, it is now impossible to reintroduce silently. The
  test parses the README's own metrics table and asserts the build id, the as-of date,
  every holdout figure, the game count and seasons, the Brier skill, the validation
  block, the model name and the feature count against `metrics.json` and
  `metadata.json`, and `:218` asserts the deleted product is not re-advertised. Pinning
  prose to artifacts is unusual and it is the right call for a project whose main risk is
  claiming more than it measured.
- Fix: none needed. Extend it to cover the structure documents, per R5.

### The schedule-known flag is plumbed end to end as one concept

- Where: `nba/features/state_store.py:89` (`SCHEDULE_KNOWN_KEY`), `:129-177`
  (`derive_rest`), `:180-198` (`assumed_rest`), `:691-707` (the documented precedence);
  `api/app.py:1104-1106`, `:1236`, `:1336-1346`; `nba/explain/narrative.py:130-133`;
  `tests/test_api_contract.py:342-358`
- What and why: this is the fix I most wanted and it was done in the right shape. One key
  name, declared once, carried by the state dict, derived by one function with a stated
  three-way precedence, honoured by the API by withholding the number rather than
  printing it, honoured by the narrative layer with a different sentence, surfaced in the
  response as its own block and as a limitation, and asserted by a contract test.
  Round 1's defect was a train/serve asymmetry; the replacement is a single concept with
  one owner.
- Fix: none needed. The compatibility shim wrapped around it is R4, not this.

### The front end is organised the way the backend is not

- Where: `Front-End/src/` (4,611 lines across `components/`, `lib/`, `hooks/`), largest
  file `lib/predictionFields.js` at 366 lines; `lib/predictionFields.js:1-3` (every
  defensive read of the payload in one place); one API module per concern
  (`hooks/usePrediction.js`, `hooks/useModelInfo.js`)
- What and why: twelve components, ten library modules and two hooks, nothing over 366
  lines, every tolerant read of the response funnelled through one module so the
  payload contract has exactly one reader, and a clean separation between fetching
  (`hooks/`), interpreting (`lib/`) and rendering (`components/`). It also builds clean
  under `CI=true`, which means eslint warnings are errors on every pull request. Set
  beside `api/app.py` at 1,976 lines, this is the standard the backend's serving layer
  should be held to.
- Fix: none needed.

### Both duplicated constants that remain are duplicated knowingly, with a named owner

- Where: `nba/evaluate/tiers.py:21-28` (a mirror of `api/app.py:515-521`, said so in the
  docstring at `:5-8`); `nba/api/bundle.py:24-29` (`REQUIRED_FILES`, with a note that
  `tests/test_suite_honesty.py` reads the tuple out of the source so the completeness
  check cannot drift)
- What and why: I would still rather there were one definition, but a duplicate that
  names its mirror, says which test enforces the agreement, and explains why it exists is
  a different class of liability from one that does not. `config.py:93-95` does the same
  thing for the rest constants, recording that `rest.py` still spells them inline and
  what to do about it next time that file is opened. That habit, writing the follow-up
  into the file rather than into a review, is worth keeping.
- Fix: none needed, though see "Should fix" on the regex-skip in the tier drift test.

## Urgent (fix now)

Nothing in my lens is urgent at this commit. In round 1 I had four urgent findings, three
of which the verifier narrowed and one of which was confirmed; all four are now fixed or
reduced to documentation and tracked-file hygiene. The regressions above are serious
maintainability problems that will cost real time in the next round of work, but none of
them serves a wrong answer, loses data or breaks a clone. R1 is the one I would start on,
because every further change to the serving path makes it more expensive.

## Should fix

### S1. Split `api/app.py`, or stop pretending the split is coming

See R1. The fix and the evidence are there; it is restated here because this is the single
highest-value structural change available and it does not need anyone's agreement on
anything else.

### S2. Make the package installable and delete the seven `sys.path` patches

- What: there is still no `Back-End/pyproject.toml`, no pytest configuration, no
  `__init__.py` under `Back-End/api/`, and seven `sys.path.insert` calls
  (`api/app.py:92`, `scripts/data_manifest.py:65`, `scripts/refresh_state.py:36`,
  `tests/conftest.py:40`, `tests/test_data_fingerprint.py:37`,
  `tests/test_data_manifest.py:22,23`), up from three in round 1, plus the different-in-kind
  one at `nba/train/run_training.py:73`
- Where: the files above; `Back-End/config/requirements*.txt` (the dependency half, which
  is done well)
- Why it matters: the import path still depends on which file was the entry point, which
  is why each new test module that needs a different root adds its own patch rather than
  relying on one. It is also what forces `run_training` to reach outside the package for
  `data_manifest` (R2), and it is why there is nowhere to register a pytest marker (R3).
  The dependency manifests landing this round removed the hardest part of the objection:
  the packages and their versions are already decided and pinned, so a `pyproject.toml`
  is now mostly transcription.
- Fix: `Back-End/pyproject.toml` declaring `nba` and the serving package, with
  `[project.dependencies]` generated from `requirements.txt`, `[project.optional-dependencies]`
  for the dev and train sets, `[tool.pytest.ini_options]` with `testpaths` and registered
  markers, and `[tool.ruff]`. Install with `pip install -e .` in `ci.yml` and in
  `START_HERE.md`, then delete every patch.

### S3. One registry for feature groups, and no silent drops

See SF2 above for the evidence. Restated as a should-fix because it is the only
round 1 finding in this section that got slightly worse rather than staying still, and
because the fifth site (`app.py:1241-1249`) was added by a batch that was not thinking
about it. The fix is unchanged: a `GROUPS` registry in `features/spec.py` owning label,
sentence builder and evidence builder; `grouped()` and `sentence_for()` raising on an
unregistered group instead of skipping and returning an empty string; and the hand-built
projection dicts deleted in favour of passing the `TeamState` objects plus the one extra
flag.

### S4. Collapse the speculative shims now that the work has landed

See R4.

### S5. Reverse the two upward dependencies

See R2.

### S6. Bring the structure documents back to the structure, and test that they stay

See R5.

### S7. Register pytest markers and split the inner loop from the full run

See R3.

### S8. The tier drift test can stop testing without failing

- What: `Back-End/tests/test_track_record.py:144-151` regex-searches `api/app.py` for a
  `PICK_STRENGTH_BANDS = (...)` literal and calls `pytest.skip` at `:146` if it does not
  find one, with the message that app.py no longer spells it as a literal
- Where: `tests/test_track_record.py:144-151`; the two definitions at `api/app.py:515-521`
  and `nba/evaluate/tiers.py:21-28`
- Why it matters: this is the only thing keeping two copies of the confidence bands in
  step, and it disarms itself the moment somebody reformats the literal across more lines,
  moves it into `config.py` (which S9 recommends), or wraps it in a helper. A guard that
  turns into a skip on refactor is a guard that will be absent exactly when the refactor
  that needs it happens. The same pattern appears at `tests/test_data_manifest.py:575-583`,
  which asserts on source text, and `tests/test_bundle_format.py:990`.
- Fix: move the bands into `config.py` (per S9), import them in both places, and delete
  the source-parsing test. If the duplication must stay, make the test fail rather than
  skip when it cannot find the literal.

### S9. Finish `config.py`: the serving layer still holds four literals that matter

- What: `api/app.py:515-521` (the confidence bands), `app.py:1257`
  (`hold.get("always_home", 0.55)`), `app.py:1289` (`[:12]` player cap), `app.py:183`
  (reconciliation tolerance), `features/state.py:67` (`rot_min_weight: float = 10.0`,
  duplicating `config.ROTATION_MIN_WEIGHT`)
- Where: as listed; `nba/config.py:104-107` for the block they belong beside
- Why it matters: `app.py:1257`'s fallback is the one with teeth. On a bundle built with
  `open_holdout=False`, `metrics["holdout"]` is absent and every confidence tier and
  `edge_over_baseline` figure is silently computed against an invented base rate of 0.55,
  which is the pattern `features/spec.py:9-11` says must never appear in the serving path.
  `state.py:67`'s literal means changing `config.ROTATION_MIN_WEIGHT` leaves every caller
  that omits the argument on the old number, and `tests/test_assemble.py` exercises exactly
  that default.
- Fix: a `# --- Serving ---` block in `config.py` holding `PICK_STRENGTH_BANDS`,
  `SERVE_PLAYER_LIMIT`, `RECONCILIATION_TOLERANCE` and `TOSS_UP_HALF_WIDTH`, imported by
  `app.py` and `evaluate/tiers.py`; `state.py:67` defaulting to
  `config.ROTATION_MIN_WEIGHT`; and `app.py:1257` replaced by a `BundleError` raised in
  `StateBundle._load` when `metrics["holdout"]["always_home"]` is missing, beside the
  checks already at `bundle.py:456-474`.

### S10. Either make the acceptance gates binding or stop calling them gates

See SF5 above. Unchanged from round 1 and still the most expensive stale comment in the
repository, because `config.py:104` is the file a future contributor will trust.

### S11. Delete the legacy tree from git tracking

- What: `git ls-files Back-End/data_pipeline Back-End/models Back-End/config` returns
  seven files; `data_pipeline/build_datasets.py:293,323,345,439` and
  `comprehensive_feature_engineering.py:548` still write inside the preserved data tree
  with no `assert_writable` call
- Where: as listed; the honest warnings at `README.md:102-113`,
  `docs/QUICK_START.md:90` and `docs/COMPREHENSIVE_MODEL_APPROACH.md:14-18`
- Why it matters: the documentation now tells the reader not to run these, which removes
  most of the risk, and the only reason given for keeping them is that
  `tests/test_no_leakage.py` uses their output as a known-bad fixture. But the fixture is
  the CSV, not the scripts, and the scripts are the only tracked code in the repository
  that can write inside the read-only tree. `Back-End/config/` is a separate case: it now
  holds the three requirements files the project actually uses, so it should stay and the
  two schema JSONs should be assessed on their own.
- Fix: `git rm --cached` the four `data_pipeline/*.py` files and
  `models/ComprehensiveGameWinnerModel.py`, keeping them on disk, and record in
  `docs/DATA-PROVENANCE.md` how `data/engineered_features.csv` was produced so the fixture
  stays explainable without the code. Propose the change to Luke first, per the project's
  no-delete-without-sign-off rule, and add the `Notes\CHANGELOG.md` line afterwards.

## Nice to fix

### N1. Delete the dead imports and add a Python linter

See NF1. Sixteen modules, three of them new since round 1, and no ruff, flake8 or pylint
configuration anywhere. One `ruff check --fix` plus a `ruff` line in
`requirements-dev.txt` and a CI step closes it permanently. The front end already enforces
this through `CI=true npm run build`.

### N2. Name the roster seam and the private cross-module imports

- What: `nba/features/state_store.py:80` imports `rotation._team_season_rollup`;
  `nba/experiments/inputs.py:199` calls the same private name;
  `state_store._latest_roster` (`:355`) is imported by `tests/test_train_serve_parity.py:34`
  and `tests/test_state_vintage.py:33`
- Where: as listed
- Why it matters: two underscore-prefixed functions are now load-bearing public seams used
  across module and package boundaries, including by production code. That is the signal
  that the shared arithmetic SF1 is about needs a named home, and it means a refactor of
  either function silently breaks a caller the name said had none.
- Fix: rename `_team_season_rollup` to `team_season_rollup` and `_latest_roster` to
  `project_roster`, document both as the serving seam in their module docstrings, and have
  `RosterState.aggregates` call the same underlying formula so the HHI and talent
  expressions exist once.

### N3. Give the artifacts directory a ledger, a retention rule and atomic build creation

See NF4. Five builds, one holding a single file, no record of which previous build is safe
to flip back to, and the build directory still created in place at
`train/run_training.py:266`. An append-only `artifacts/BUILDS.jsonl` (build id, timestamp,
holdout log loss, gate pass or fail, git commit), a build written to
`artifacts/.tmp-<id>/` and renamed, and a prune to the last N complete builds.

### N4. Call `as_of_violations`, or delete it

`nba/train/leakcheck.py:38` is still a leakage detector nothing invokes, two rounds
running. Either call it from `run_training` on the assembled frame and fail the build on a
violation, or remove it and say in the module docstring that as-of discipline is enforced
per request at `features/assemble.py:35-40` and empirically by `nba/replay/leakguard.py`.

### N5. Clean up the two parallel accessors for team display fields

`TeamState.display` is populated at `state_store.py:774` and read only at `app.py:723-725`,
while `_side_block` at `app.py:1100` and `:1107` reaches past the dataclass into the raw
dict for the same `record` and `last_game_date`. Pick one: read `st.display` in
`_side_block`, or delete the field.

### N6. Tidy `resolve()`

`nba/api/bundle.py:478-487` still carries an `alias_map` parameter no caller passes and an
insertion-order-dependent `endswith` fallback. Build an explicit code-to-team-id map once in
`_load`, raise `BundleError` at startup if any of the 30 codes fails to resolve, and make
`app._resolve` a single dict lookup. This also gives SF6 its answer: if the back end
asserts all 30 codes resolve at load, a front-end list that has drifted produces a loud
failure rather than a 404 on one team.

### N7. Delete the twenty stale worktrees

See R8. Needs Luke's sign-off because it removes files.

### N8. Remove the zero-byte `nba/api/routes/` package

Either fill it as part of R1 or `git rm` it. A tracked empty package is a claim about the
architecture that the architecture does not support.

## New things to add

### A1. An architecture decision record for the serving boundary

Still the thing I would most like to read and still absent. The serving contract is now
genuinely well documented but scattered across four files (`api/app.py:1-78`,
`features/spec.py:84-132`, `features/state_store.py:40-60`, `README.md:89-100`). One page
in `docs/`, linked from `START_HERE.md`, stating what the API guarantees, which features
require request-supplied inputs, what happens when they are absent, which response fields
are stable and which are advisory, and where the serve path is measured
(`nba/replay/`). The reason it matters more now than in round 1 is that there are three
implementations of parts of that path to keep aligned: `api/app.py:_predict_payload`,
`nba/replay/reconstruct.py:serve_matchup` and the golden fixture in
`tests/fixtures/serving_parity_golden.json`.

### A2. A structure test, so the code map cannot drift again

Per R5: assert that every directory under `Back-End/nba` and every `Back-End/tests/test_*.py`
appears in `docs/PROJECT_STRUCTURE.md`. Cheap, and it converts the one documentation class
that regressed this round into a CI failure. `tests/test_docs_truth.py` is the natural home.

### A3. A self-raising executed-test ratchet

Per R6: have `conftest.py` write the executed count to a committed file and fail when it
drops by more than a small margin, instead of a hand-maintained `NBA_MIN_EXECUTED` whose
comment is already out of date one day after it was written.

### A4. An HTTP-level invariance test over the explanation groups

Per N1 in the round 1 re-check: send ten matchup pairs and two different `gameDate`
values through `/api/predict`, collect `explanation.groups`, and assert each group id
takes at least two distinct `logodds` values. The defect that motivated it is fixed, but
the generic guard that would catch the next instance of it still does not exist, and it is
about fifteen lines.

### A5. A dependency-direction test

Given R2, it is worth encoding the layering as an assertion: no module under
`nba/features/` or `nba/train/` may import from `nba/api/` or from outside the package, and
nothing outside `nba/ingest/` may call `read_csv` on a path under `paths.RAW` or
`paths.PROCESSED`. Both are a few lines of AST walking over the package, and both are
properties this project already believes it has.

## Notes for the next review

Verifiable checks for round 3, in priority order:

1. `wc -l Back-End/api/app.py` is well under 1,000 and `Back-End/nba/api/routes/` either
   contains route modules or no longer exists.
2. `Back-End/pyproject.toml` exists, and
   `grep -rn "sys.path.insert" Back-End --include=*.py` (excluding `.venv`) returns
   nothing.
3. `grep -n "from ..api" Back-End/nba/train/*.py` returns nothing, and
   `grep -n "import data_manifest" Back-End/nba` returns nothing.
4. `python -m pytest Back-End/tests -m "not slow" -q` finishes in under 30 seconds, and
   `pytest --markers` lists `slow`.
5. `grep -c "" Back-End/nba/api/bundle.py` has fallen, and
   `grep -n "assumed_schedule" Back-End/api/app.py` returns nothing.
6. `docs/PROJECT_STRUCTURE.md` names `nba/evaluate`, `nba/replay` and `nba/experiments`,
   and a test asserts it.
7. `grep -n "GROUP_LABELS" Back-End/nba` hits `features/spec.py`, and
   `grep -n 'return ""' Back-End/nba/explain/narrative.py` returns nothing.
8. The AST unused-import scan is clean and `ruff` appears in `requirements-dev.txt` and
   in `ci.yml`.
9. `NBA_MIN_EXECUTED` in `ci.yml` is within about 20 of the measured executed count, or
   has been replaced by a computed ratchet.
10. `git worktree list` returns one line.

Context worth carrying forward. The two edges I named in round 1 are genuinely closed and
should not be reopened: the bundle format, the loader's error contract and the schedule
seam are all in good shape and the right people thought hard about them. The structural
risk has moved inward, to `Back-End/api/app.py` and to the packaging gap, and it moved
there because nineteen agents each needed somewhere to put serving-side code and the only
place available was one 2,000-line module outside any package. Fixing the packaging is
therefore upstream of fixing the module: an installable `nba.serving` package gives the
next batch somewhere to land. The second thing to watch is the shim pattern in R4: this
codebase now contains several pieces of defensive code written against work that was in
flight and never cleaned up afterwards, and a fifth batch will add more unless removing
the previous batch's hedges becomes part of the brief.

I did not assess model quality, metrics, the two negative results, UI design or
accessibility, and I did not read `docs/ARCHITECTURE_PLAN.md` in full. The test counts I
quote are measured on this machine with the data present (537 collected, 532 executed, 5
skipped); CI's shape differs and skips more. The team code lists in `nba/api/teams.py` and
`Front-End/src/data/team_info.json` still agree exactly, so a future drift remains a new
regression rather than an existing one.

## Independent verification

An independent skeptic re-opened every cited file and line, re-ran both suites, and tried
to break each regression claim rather than confirm it. Verdicts, evidence and corrected
severity follow. Where a claim asserts a change since round 1, that change was checked
against `4be4a16` with `git show` and `git ls-tree` rather than taken on trust.

### R1. The serving module became a 2,000-line monolith, with a zero-byte package standing where the split should be

**Verdict: Partly confirmed. Corrected severity: should fix.**

The measurements hold. `Back-End/api/app.py` is 1,976 lines and
`git show 4be4a16:Back-End/api/app.py | wc -l` returns 323, so the six-fold growth is
real. Eight routes are registered: `/api/health` (`app.py:973`), `/api/model` (`:1022`),
`/api/teams` (`:1046`), `/api/predict` (`:1453`), `/api/predict/batch` (`:1608`),
`/api/track-record` (`:1904`), `/api/coverage` (`:1915`) and `/` (`:1926`); importing the
module and counting `app.url_map` returns 9 rules, the eight plus Flask's static rule.
Five error handlers sit at `:441`, `:448`, `:457`, `:465` and `:474`. An AST pass puts
`_predict_payload` at `app.py:1111-1406`, 296 lines. The four banners are where the claim
says they are (`:430` error handlers, `:794` health, `:1472` batch predict, `:1680`
read-only artifact routes).

Three parts of the claim do not survive.

The zero-byte `routes` package is not a fossil of a split abandoned during the four
batches. `git ls-tree -r 4be4a16 --name-only` already lists
`Back-End/nba/api/routes/__init__.py`, so it predates round 1 by the same commit that
created the package. Its sibling `Back-End/nba/api/__init__.py` is also zero bytes, which
is what an ordinary package marker looks like, so zero-byte-ness carries no evidence of
intent either way. The file is still dead weight and N8 is the right disposal, but it is
not a signal that somebody meant to act on the banners during this round.

"Still outside any package so it cannot be imported without a `sys.path` patch" is wrong
as stated. The patch at `app.py:92` is inside the module and runs on import, and it exists
to make `from nba import config` resolve, not to make `app.py` importable. Run from
`Back-End`, `python -c "import api.app"` succeeds with no external patching and builds all
nine rules, because `api/` resolves as a namespace package. The true cost is that the
project is not pip-installable, which S2 states correctly and separately.

The line count overstates the reading burden. Of the 1,976 lines, 232 are blank, 292 are
comment and 268 are docstring, leaving 1,184 lines of code; `_predict_payload` is 217 code
lines of its 296. The module is still too big and still has no boundary, so the finding
stands as a should-fix, but it is a well annotated 1,200-line module rather than a
2,000-line wall.

### R2. The dependency direction now points upward in two places

**Verdict: Partly confirmed. Corrected severity: nice to fix.**

Both edges are genuinely new. `git show 4be4a16:Back-End/nba/train/run_training.py`
imports only `config`, `paths`, three `features` modules and two siblings, with no
`..api` and no `sys.path` line, so neither edge existed in round 1. Today
`run_training.py:18` reads `from ..api import bundle as api_bundle` and uses it at `:110`,
`:127`, `:131`, `:132`, `:137` and `:339`, five of those six being constants
(`FINGERPRINT_SCHEMA` at `bundle.py:144`, `FINGERPRINT_KEY` at `:148`,
`CHEAP_FINGERPRINT_FIELDS` at `:151`, `BUILD_ONLY_FINGERPRINT_FIELDS` at `:154`,
`DELTA_POINTER_KEY` at `:169`). `run_training.py:64-75` does insert
`Back-End/scripts` into `sys.path` and import `data_manifest`, and the docstring at `:66`
does concede the target is a script rather than a package.

The word "upward" overstates it. `Back-End/nba/api/bundle.py` imports nothing from Flask
and nothing from `Back-End/api/app.py`; a grep for flask in that file is empty and its own
first line calls it artifact bundle loading. It depends only on `bundle_format`, `config`,
`paths` and `features.spec`. So training does not import the serving layer; it imports a
pure-Python artifact I/O module that happens to live under `nba/api/`, and the five
constants it takes are exactly the loader-side contract keys that `check_data_fingerprint`
(`bundle.py:213-228`) will read back. The alternative to this edge is duplicating four
literal key names across the writer and the reader, which is worse. There is no cycle and
no static layering rule in this repository that the edge breaks. S5's proposal to move the
constants below both layers is a reasonable tidy, not the repair of a violation.

The causal claim at the end is refuted. `tests/test_data_manifest.py:22,23` patches
`sys.path` to import `data_manifest` as the module under test, which it would need whether
or not `run_training` imported it, and `tests/test_data_fingerprint.py:37` patches only
`BACKEND`, never the `scripts` directory, so it is not an instance of this at all. The
`sys.path` sprawl is real (eight sites today against three at `4be4a16`) and S2 covers it,
but `run_training`'s import is not its cause.

### R3. The inner test loop went from 8 seconds to 4 minutes, with no way to opt out

**Verdict: Confirmed on the measurement, partly refuted on the mechanism. Corrected severity: should fix.**

Independently measured on this machine: `532 passed, 5 skipped in 265.84s (0:04:25)`, with
`224.15s` of it in
`Back-End/tests/test_train_serve_parity.py::test_serving_rollup_reproduces_training_rollup_exhaustively`,
that is 84 percent in one test. The reviewer's 231s and 187.65s are the same shape measured
under lighter load. The docstring at `test_train_serve_parity.py:189` does say "seconds to
run" while the test takes nearly four minutes, and the skip gate at `:185` is
`pytest.mark.skipif(not INTERIM_READY, ...)` with `INTERIM_READY` computed at `:96` from
files under `data/interim`, so CI, which holds no interim pickles, never pays this cost.
Round 1's 7.9 seconds is quoted accurately from
`docs/reviews/2026-11-17/06-architecture-code-org.md:112`. There is no `pytest.ini`, no
`pyproject.toml` and no `setup.cfg` anywhere outside `node_modules` and `.venv`, and a grep
for `pytest.mark` across `Back-End/tests/` finds no marker other than `parametrize` and
`skipif`.

Two qualifications. First, "no way to opt out" is too strong: a plain
`-k "not test_serving_rollup_reproduces_training_rollup_exhaustively"` works today with no
configuration at all and returns `531 passed, 5 skipped, 1 deselected in 89.97s`. What is
missing is a discoverable and documented opt-out, not the ability to opt out. Second, the
stated blocker is wrong. A marker does not need an ini file; `pytest_configure` in
`Back-End/tests/conftest.py` would register one, and that file already defines four pytest
hooks at `:90`, `:94`, `:179` and `:202`. S7 is therefore cheaper than the finding implies.
Worth recording for proportion: round 1's 7.9 seconds covered 31 tests against today's 537
(`git ls-tree -r 4be4a16` lists four test modules; there are 22 now), and with the one
outlier removed the remaining 536 tests cost well under a minute, so this is one test's
regression rather than a broad slowdown.

### R4. Speculative compatibility shims for work that has since landed, three layers deep

**Verdict: Partly confirmed. Corrected severity: nice to fix.**

The inventory is accurate. `bundle.py:72-74` and `:81-83` list 5 plus 6 candidate
filenames, `:77-78` and `:86-87` list 5 plus 6 candidate `metrics.json` keys, and loading
`metrics.json` from the current build shows its only top-level keys are `holdout`,
`holdout_elo`, `holdout_per_season`, `validation`, `validation_elo` and
`validation_per_season`, so all eleven key fallbacks are dead. `app.py:703-710` does still
say the serving state hardcodes rest at 2.0, which is false now that
`state_store.SCHEDULE_KNOWN_KEY` (`state_store.py:89`) is emitted on every path
(`:173`, `:192`, `:503`, `:741`, `:754`, `:778`), which also makes the
`assumed_schedule` / `schedule_assumed` branch at `app.py:731-740` unreachable for any
state this codebase builds. `useModelInfo.js:25` really does hold
`FALLBACK_PATHS = ['/api/backtest', '/api/track_record']` while the route is
`/api/track-record` at `app.py:1904`. A banner the claim did not cite supports the thesis
further: `app.py:1681` still calls them "two artifacts that do not exist yet" when both
`track_record.json` and `probability_intervals.json` are committed in
`Back-End/artifacts/20261118T162425Z_c08071d/`.

Three corrections lower the severity.

The filename candidates are not purely dead. The shipped coverage artifact is
`probability_intervals.json`, which is the fifth of the six `COVERAGE_FILES`, not the
first. Trimming the list to the settled first name would break `/api/coverage`. Whoever
acts on S4 has to read the build directory first, not just delete the tail.

The cost is eleven existence checks, not eleven opens. `bundle.py:426-434` skips any
candidate that does not exist, and `bundle.py:1` states the loader runs once at startup
and never per request, so the runtime price is unmeasurable.

The stale docstring at `app.py:703-710` is corrected by the comment immediately under it:
`:711-716` names `SCHEDULE_KNOWN_KEY` as authoritative and explains that the negative
spellings are kept only for a state built before the key existed. A reader is misled for
seven lines, not indefinitely.

The front-end consequence is guarded. `test_api_batch.py:318-326` asserts that `/` lists
`/api/track-record` with `["GET"]` in both `routes` and `endpoints`, so the scenario the
claim depends on, `/` ceasing to advertise routes, fails a backend test before it can
reach the panel. The hook also puts advertised paths ahead of the fallbacks
(`useModelInfo.js:105-108`), so the wrong names are a dead second tier rather than the
primary path. Worth noting that `Front-End/src/lib/trackRecord.js:55-63` guesses ten key
names across six payload roots, which is a genuine third layer of the same pattern and the
strongest single piece of evidence for the claim's general thesis.

### R5. The code map now describes under half the code

**Verdict: Confirmed. Corrected severity: should fix.**

Measured independently: `nba/evaluate/` 1,942 lines, `nba/replay/` 2,149,
`nba/experiments/` 1,629, against 10,886 for the whole package, so 5,720 of 10,886, over
half. A grep for those package names over `docs/` and the top-level Markdown returns only
files under `docs/reviews/`, that is this round's own reports and nothing else.
`docs/PROJECT_STRUCTURE.md:27-66` lists `ingest`, `features`, `train`, `explain` and `api`
and stops; its single `evaluate` hit at `:53` is `train/evaluate.py`, a different module.
`START_HERE.md:127-152` has the same gap. `README.md:69-70` summarises the package as
"ids, paths, config, ingest, features, train, explain, api (bundle loading)" and
`README.md:84` sends the reader on to `docs/PROJECT_STRUCTURE.md` for the file-by-file
version, exactly as the claim says. The test listing at `PROJECT_STRUCTURE.md:68-74` shows
`conftest.py` plus five test modules against 22 `test_*.py` files on disk. No test pins any
of this: `test_docs_truth.py` pins README numbers against `metrics.json` and nothing pins
structure. I could not find any weakness in this finding, and A2 is the right follow-up.

### R6. The CI executed-test floor is no longer a floor

**Verdict: Confirmed, and if anything understated. Corrected severity: should fix.**

`.github/workflows/ci.yml:58-72` states the measurement, "426 of 444 collected tests
executed", and sets `NBA_MIN_EXECUTED: "415"`. `git show 84cb35c -- .github/workflows/ci.yml`
shows that commit raising the floor from 100 to 415 and recording the 444 figure, and
`git log --follow` on the file lists only `f4a5c42` and `84cb35c`, so nothing has touched
the floor since. A `--collect-only` run today returns 537, so the suite grew by 93
collected tests after the floor was fixed, which the claim states exactly. On the runner's
shape, 537 collected less the 18 documented skips is about 519 executed against a floor of
415, a gap of roughly 104.

The claim misquotes the workflow's own design constraint. The comment at `ci.yml:65-67`
says the gap "is smaller than every module in the suite that is gated on the bundle (the
smallest is 14 tests)", so the binding figure the author chose is the smallest module, not
the biggest. The conclusion survives the correction and gets stronger: per-module collected
counts today top out at 54 (`test_api_batch.py`), with `test_replay.py` at 51 and
`test_bundle_format.py` at 47, so a 104 gap now exceeds not just the smallest bundle-gated
module but the largest module in the suite. Any single module could fall entirely behind a
data gate and the job would still pass green, which is precisely the failure the floor was
installed to prevent. A3's self-raising ratchet is the right fix.

### R7. Production startup behaviour branches on whether pytest is imported

**Verdict: Partly confirmed. Corrected severity: nice to fix.**

The branch exists as described. `app.py:301-306` returns `"pytest" not in sys.modules`
when `NBA_API_EAGER_BUNDLE` is unset, `validate_bundle_at_startup` consults it at
`:315-316` and the module calls it at import at `:1966`. The three cited test modules do
set the variable explicitly (`test_api_batch.py:30`, `test_api_hardening.py:37`,
`test_health_contract.py:37`), and `test_api_hardening.py:33-36` does say the sniff makes
their line redundant. Inspecting `sys.modules` to pick behaviour is poor taste and the
proposed fix is a clear improvement.

"Untestable in both directions" is false, and so is the claim that the suite never
exercises production's branch.
`test_api_hardening.py:318-328`, `test_startup_validation_is_strict_when_asked_and_warns_when_not`,
asserts `pytest.raises(BundleError)` around `validate_bundle_at_startup(strict=True)` and
then that `strict=False` returns the error and records it in `STARTUP_BUNDLE_ERROR`. The
strict path is covered because `strict` is an explicit parameter defaulting to `None`
(`app.py:308`), not a hidden decision. What is untested is the sniff itself, which is a
narrower and much less alarming gap than the finding describes. The surprise scenario, a
script importing the app with pytest loaded, is also not silent: `NBA_API_EAGER_BUNDLE`
overrides the sniff and the behaviour is documented at `app.py:20` and `:288`.

### R8. Twenty-one git worktrees are still registered inside the repository

**Verdict: Partly confirmed. Corrected severity: nice to fix.**

`git worktree list` does return 21 lines, with 20 under `.claude/worktrees/`, and
`git branch` returns 21. Two details are off: one of the twenty is on
`claude/intelligent-keller-450c8a`, not a `worktree-agent-*` branch, so "each on its own
`worktree-agent-*` branch" is 19 of 20; and the ignore rule is `.claude/` at
`.gitignore:65` with its comment at `:64`, where `:62-63` are blank lines. The rule also
hides the whole `.claude` directory rather than the worktrees specifically.

The tooling consequence is overstated. Any gitignore-aware search skips them entirely: a
ripgrep for `PROJECT_STRUCTURE` across the repository root returns 8 files, all under
`docs/` and `README.md`, and zero from `.claude/worktrees/`. That covers ripgrep,
`git grep` and VS Code search with its default `search.useIgnoreFiles`. The twenty copies
surface only for a naive recursive `grep -r` or `find`, which is presumably what produced
the reviewer's own first grep. None of this is tracked content, none of it reaches a fresh
clone, and none of it affects any other machine, so this is a local housekeeping item on
one laptop. N7 is the right place for it and the finding's own instruction to get sign-off
before removing anything is correct under the project's file-organisation rule.
