# Architecture and Code Organisation Review

Reviewer: 06-architecture-code-org (senior software architect lens)
Commit: 4be4a16, branch main. Date: 2026-11-17.

## Grade: 6.5/10

Inside `Back-End/nba/` this is genuinely well layered work, and I want to say that
plainly before the criticism. The dependency direction is correct and enforced:
`ingest/readers.py` is the only module in the package that touches `data/raw`,
`features/assemble.py:24` is a pure function of two frozen state objects, and
`features/spec.py:40` owns column order and null policy so that no serving branch
can invent a value. The frozen dataclasses are not decoration: because
`MatchupContext` (`features/state.py:78`) requires two separate `TeamState`
records, the original defect where every feature came from the home team's row is
not expressible against this interface. The bundle loader actively refuses to
start on a spec mismatch and I verified that guard fires in practice
(`nba/api/bundle.py:38`, which rejected the older 10-feature build with a clear
message). That is better than most production code I review.

The grade is held down by the boundary between that rebuilt core and everything
around it, which is where the architecture stops being honest. Three things in
particular. First, the repository is not bootable from a clone: `.gitignore:11`
excludes `*.pkl`, so `model.pkl`, `calibrator.pkl` and `team_state.pkl` are
untracked while `artifacts/CURRENT` and the JSON metadata are committed, and
`START_HERE.md:27` tells the reader the bundle is committed. Worse, that partial
state escapes the module's own error contract: `StateBundle.__init__` opens those
three files unguarded, so a clone gets `FileNotFoundError`, which
`except BundleError` at `api/app.py:91` does not catch, turning a designed 503
into a 500 (verified by instantiating a partial bundle directly). Second, the old
leaking pipeline is still tracked, still writes into the user's read-only data
tree without ever calling `paths.assert_writable`, and is still what `README.md:63`
and `scripts/train_model.bat:16` document as the way to train. Third, two of the
nine shipped features are identically zero on every served prediction because
`features/state_store.py:90` hardcodes `rest_c = 2.0` and `b2b = 0` and
`api/app.py:196` never passes the override parameters that `state_from_dict`
already accepts, yet the UI still renders a "Rest and schedule" bar and sentence
as though they were matchup specific.

Not lower, because none of this is architectural confusion: the layers exist, the
seams are in the right places, and a competent contributor can read
`spec.py` then `assemble.py` then `app.py` and understand the whole prediction
path in twenty minutes. The problems are unfinished demolition and two unwired
seams, not a bad design. Not higher, because a reviewer cannot call a structure
sound when the documented entry point runs the superseded pipeline over the
originals, and when the deployed feature vector silently carries two dead columns
behind a live explanation panel.

### What would raise this by 1 point

- `Back-End/data_pipeline/`, `Back-End/models/`, `Back-End/saved_models/` and
  `Back-End/config/` removed from git, or moved under a clearly marked
  `legacy/` tree with the `to_csv` calls at `build_datasets.py:293` and
  `:438` neutralised.
- `README.md` rewritten to describe the `nba` package (no XGBoost, no
  `data_pipeline`, no 62% accuracy figure), or deleted in favour of
  `START_HERE.md`.
- `scripts/train_model.bat` and `scripts/install_dependencies.bat` either updated
  to the `nba.train.run_training` and `.venv` paths or removed.
- A dependency manifest for the current stack at `Back-End/requirements.txt` or
  `Back-End/pyproject.toml` listing flask, flask-cors, pandas, numpy,
  scikit-learn, pytest and waitress (waitress is documented at `api/app.py:14`
  and is not installed in `.venv`).
- The unused imports in the 14 modules listed under "Nice to fix" removed.

### What would raise this by 3 points

All of the above, plus:

- `D_rest` and `D_b2b` either wired to real serving inputs (a `gameDate` driven
  rest computation that calls the same `features/rest.py` logic, passed through
  the existing `state_from_dict(rest_c=..., b2b=...)` parameters) or removed from
  the shipped spec, with `contributions.GROUP_LABELS` updated so no constant bar
  renders. A test that asserts two different `gameDate` values produce different
  `D_rest` contributions, or that no shipped group has identical `logodds` across
  three different matchups.
- The runnable bundle tracked: a `.gitignore` negation such as
  `!Back-End/artifacts/**/*.pkl`, plus every `open()` in
  `nba/api/bundle.py:23-30` wrapped so a partial bundle raises `BundleError` and
  returns 503. A test that points at an incomplete bundle directory and asserts
  `BundleError`.
- Roster aggregate arithmetic computed in exactly one place:
  `features/rotation.py:89-112` calling `RosterState.aggregates`
  (`features/state.py:34`) rather than reimplementing it, so divergence is
  impossible instead of merely tested for.
- `features/assemble.py` split into the pure builder and a separate
  `training_frame.py` that owns the four `read_pickle` calls, so the module
  docstring's purity claim is true of the whole module.
- A single source of truth for feature groups: `spec.py` owning label, sentence
  template key and evidence shape, with `explain/contributions.py:25`,
  `explain/narrative.py:18` and `api/app.py:144` deriving from it, and
  `grouped()` raising rather than silently dropping an unknown group.

## What I looked at

Read in full: `Back-End/nba/config.py`, `paths.py`, `ids.py`,
`ingest/readers.py`, `features/{state,spec,assemble,spine,gameframe,rest,
team_form,elo,player_index,rotation,state_store}.py`,
`train/{train,run_training,evaluate,leakcheck}.py`,
`explain/{contributions,narrative}.py`, `api/{bundle,teams}.py`,
`Back-End/api/app.py`, `Back-End/scripts/refresh_state.py`, all four test files
plus `conftest.py`, `Front-End/src/App.js`, `hooks/usePrediction.js`,
`lib/teamColors.js`, `components/{TeamPicker,KeyFactorsPanel,ModelHonestyPanel}.js`,
`README.md`, `START_HERE.md`, `docs/README.MD`, head of
`docs/PROJECT_STRUCTURE.md`, head and tail of `docs/REBUILD_NOTES.md`,
`Back-End/README.md`, `.gitignore`, and all nine files under `scripts/`.

Partially read: `Back-End/data_pipeline/build_datasets.py` (path setup and the
two `to_csv` call sites), `data_pipeline/comprehensive_feature_engineering.py`
(load and save paths), `models/ComprehensiveGameWinnerModel.py` (load path).

Ran: the test suite (31 passed in 7.9s), a read-only inspection of
`artifacts/CURRENT` metadata and `team_state.pkl`, a direct
`StateBundle(...)` instantiation against two older artifact directories to
observe the error types, an AST unused-import scan, and a comparison of the
front-end and back-end team code lists.

Deliberately not covered: model quality, metric values, calibration, feature
choice, UI design, accessibility, and the front-end components' internal
rendering logic beyond which response fields they consume. Other reviewers own
those. I did not read `docs/ARCHITECTURE_PLAN.md` in full (64 KB) and did not
open the data files.

## Strengths

### The single ingress point is real, not aspirational
- Where: `Back-End/nba/ingest/readers.py:55`, `:80`, `:88`, `:97`
- What and why: within the `nba` package, nothing else opens `data/raw`. I grepped
  every `read_csv` and `open(` across `Back-End` and the only ones inside `nba/`
  are in `readers.py` (raw CSVs), `gameframe.py:14` and `state_store.py:54-57`
  (derived interim pickles), and `bundle.py` (artifacts). The explicit column
  allowlists at `readers.py:23`, `:29`, `:41` mean a new upstream column cannot
  silently become a 98% null feature. This is the single most valuable structural
  property in the codebase.
- Fix: none needed.

### The write guard is implemented correctly, not naively
- Where: `Back-End/nba/paths.py:30-45`
- What and why: `is_protected` resolves paths and tests parent containment rather
  than string prefix matching, so it is case correct on Windows and does not
  false-positive on `data/raw_backup`. `tests/test_ids.py:69` pins exactly that.
  Most implementations of this guard I see are a `startswith` and are wrong on
  both counts.
- Fix: none needed.

### Fail-fast on model and spec disagreement, verified working
- Where: `Back-End/nba/api/bundle.py:38-45`
- What and why: I instantiated `StateBundle("20260908T201405Z_53ec040")` and it
  refused with "model expects 10 features but the spec declares 9". The deployed
  model and the deployed feature builder cannot drift apart unnoticed, which is
  precisely the failure class the rebuild was undoing.
- Fix: none needed, though see the Urgent item about the sibling code paths that
  bypass this contract.

### Parity is tested at two levels, including over HTTP
- Where: `Back-End/tests/test_train_serve_parity.py:24`, `:66`, `:98`
- What and why: the rotation rollup test recomputes serving aggregates and
  compares them to what training wrote into `rotation.pkl`, and the HTTP tests
  assert that five different opponents give five different probabilities and that
  the explanation reconciles through the logistic link. Testing the seam rather
  than the units is the right instinct.
- Fix: none needed. Coverage breadth is addressed below.

### The explanation module is a clean, dependency-free abstraction
- Where: `Back-End/nba/explain/contributions.py:44-68`, `:88`
- What and why: the Platt scaling is folded into the attribution algebra rather
  than approximated, and `verify_reconciliation` is asserted on every request
  (`api/app.py:281`) and surfaced to the UI, which renders a warning banner if it
  ever fails (`KeyFactorsPanel.js:26`). The invariant is enforced end to end
  rather than assumed.
- Fix: none needed.

### Atomic artifact promotion with a cheap rollback
- Where: `Back-End/nba/train/run_training.py:141-145`,
  `Back-End/scripts/refresh_state.py:78-82`
- What and why: both the artifact pointer and the data delta pointer are promoted
  with `os.replace` over a temp file and nothing is deleted, so rollback is a
  pointer flip. The same pattern in both places is good consistency.
- Fix: none needed.

## Urgent (fix now)

### The documented training command runs the superseded pipeline over the user's read-only originals
- Where: `README.md:63-66` and `scripts/train_model.bat:16,26`, which invoke
  `Back-End/data_pipeline/comprehensive_feature_engineering.py` and
  `Back-End/models/ComprehensiveGameWinnerModel.py`;
  `Back-End/data_pipeline/build_datasets.py:8` (`OUT_PATH = data/processed`),
  `:293` and `:438-439` (`to_csv` into `OUT_PATH`);
  `data_pipeline/comprehensive_feature_engineering.py:546-548` (`to_csv` over
  `data/engineered_features.csv`)
- What and why: these files are still tracked in git (confirmed with
  `git ls-files`) and they bypass both guarantees the rebuild established. They
  read `data/raw` directly with `pd.read_csv` rather than through
  `readers.py`, and they write into `data/processed` and over
  `data/engineered_features.csv` without ever calling `paths.assert_writable`.
  `paths.py:21` explicitly declares `engineered_features.csv` protected and says
  it "must not be silently rewritten", but the guard is only a function call and
  the legacy code never makes it, so the guard cannot stop this. The cost is
  concrete and severe: anyone following `README.md` overwrites the user's
  irreplaceable originals (383 MB of `data/raw` derived output plus the processed
  tree) and destroys `data/engineered_features.csv`, which
  `tests/test_no_leakage.py:30-47` depends on as the fixture that validates the
  leakage detector. It also reintroduces the leaking D3 artifact into a tree the
  new pipeline reads. From a layering standpoint this is the answer to "does
  anything bypass readers.py": yes, and it is the path the docs recommend.
- Fix: delete `Back-End/data_pipeline/`, `Back-End/models/`,
  `Back-End/saved_models/` and `Back-End/config/` from git tracking (`git rm
  --cached`, keeping the files on disk if Luke wants them, per the project's
  no-delete-without-signoff rule), and delete `scripts/train_model.bat`. If any
  of it must stay runnable, move it to `legacy/` and make every write site call
  `nba.paths.assert_writable` first so the guard actually applies. Then point
  `README.md` at `python -m nba.train.run_training`. Propose the moves to Luke
  before touching files.

### The runnable artifact bundle is gitignored, and the resulting failure escapes the error contract
- Where: `.gitignore:11` (`*.pkl`); `Back-End/nba/api/bundle.py:23-30`;
  `Back-End/api/app.py:91`, `:101`, `:125`, `:167`; `START_HERE.md:27-28`
- What and why: `git ls-files Back-End/artifacts` returns only
  `feature_spec.json`, `metadata.json`, `metrics.json` and `CURRENT`.
  `git check-ignore -v` confirms `model.pkl` and `team_state.pkl` are excluded by
  `.gitignore:11`. So the committed state is `artifacts/CURRENT` pointing at a
  build whose weights are absent, while `START_HERE.md:27` states "the model is
  already trained and the artifact bundle is committed under
  `Back-End/artifacts/`". That is a product claim the repository does not support.
  The failure mode is worse than a clear error: the five load calls at
  `bundle.py:23-30` are unguarded, so a partial bundle raises `FileNotFoundError`,
  which is an `OSError` and not a `BundleError`, so the four
  `except BundleError` handlers in `app.py` miss it and every endpoint returns a
  500 with a stack trace instead of the designed
  `{"error": {"code": "ModelNotLoaded"}}` 503. I verified this by instantiating
  `StateBundle("20260908T201337Z_53ec040")` (a directory on disk that is missing
  `team_state.pkl`): it raised `FileNotFoundError`, not `BundleError`. The same
  inconsistency exists in `data/`, where `data/interim/elo_state.json` is tracked
  but the sibling interim pickles are not, so a clone gets a partially populated
  interim tree.
- Fix: two changes. (1) In `.gitignore`, add a negation after line 11:
  `!Back-End/artifacts/**/*.pkl`, and `git add -f` the three pkl files of the
  current build (they total about 40 KB). (2) In `nba/api/bundle.py`, wrap the
  body of `__init__` lines 23 to 33 so that `OSError`, `KeyError`,
  `pickle.UnpicklingError` and `json.JSONDecodeError` are re-raised as
  `BundleError` with the offending filename, for example a small
  `_load(path, how)` helper. Add a test that constructs `StateBundle` against a
  directory containing only `feature_spec.json` and asserts `BundleError`.

### Two of the nine shipped features are structurally dead at serve time, behind a live UI panel
- Where: `Back-End/nba/features/state_store.py:88-91` (`"rest_c": 2.0`,
  `"b2b": 0`); `Back-End/api/app.py:196-197` (calls `state_from_dict` without the
  `rest_c` or `b2b` arguments that `state_store.py:108` accepts);
  `Back-End/nba/features/spec.py:53-56` (`D_rest`, `D_b2b` are `REQUIRED`
  features); `Back-End/nba/explain/contributions.py:79-81`;
  `Front-End/src/components/KeyFactorsPanel.js:33-60`
- What and why: I read the serving state out of
  `artifacts/20260908T202607Z_c08071d/team_state.pkl` and the set of distinct
  `(rest_c, b2b)` pairs across all 30 teams is exactly `{(2.0, 0)}`. Nothing in
  the request path changes that: `app.py` recomputes `gd` from `gameDate` and
  passes it as `as_of`, but never derives rest from it and never uses the
  `rest_c` and `b2b` parameters that `state_from_dict` already exposes. So
  `D_rest` and `D_b2b` are exactly 0.0 on every single prediction the product has
  ever served. Because the scaler means are non-zero
  (`D_rest` mean 0.2314, `D_b2b` mean -0.0756 in `metadata.json`), the
  `rest_schedule` group still contributes a constant roughly -0.033 log-odds, and
  `grouped()` only skips a group that is absent from the sums, never one that is
  constant, so the UI draws a "Rest and schedule" bar with the same number on
  every prediction. `narrative.py:38-50` then prints "Neither team is on a
  back-to-back. Days of rest: BOS 2, DEN 2." as a statement of fact about a game
  that has no schedule attached. The panel's stated promise, "every factor's
  exact contribution" (`START_HERE.md:50`), is not met for two of the nine
  factors, and the whole `features/rest.py` module is computed in training and
  then discarded at the boundary. This is a train/serve asymmetry of exactly the
  kind the architecture was rebuilt to prevent, and the parity tests do not catch
  it because they compare the rotation rollup, not the rest columns.
- Fix: pick one and be explicit about it. Preferred: when the request supplies
  `gameDate`, compute each side's rest from `state_store`'s `last_game_date`
  (already stored at `state_store.py:92`) using the same clip and back-to-back
  rules as `features/rest.py:27-28`, factored into a shared helper that both
  `rest.py` and the API call, and pass the results through the existing
  `state_from_dict(rest_c=..., b2b=...)` parameters at `app.py:196-197`. When no
  `gameDate` is given, drop the `rest_schedule` group from the explanation
  response instead of rendering a constant bar, and have `narrative.py` return a
  sentence that says rest is unknown. Alternative: remove `D_rest` and `D_b2b`
  from `CORE_FEATURES`, retrain, and delete the group. Either way, add a test
  asserting that two different `gameDate` values produce different `D_rest`
  contributions, or that no shipped group has an identical `logodds` across three
  distinct matchups.

### README.md describes a system that no longer exists
- Where: `README.md:3`, `:11`, `:17-23`, `:63-66`, `:91-110`, `:113-118`
- What and why: the top-level README says the app uses "XGBoost classification"
  with "62%+ accuracy" on "5,882 games", documents `models/`, `data_pipeline/`,
  `config/` and `saved_models/` as the backend structure, and instructs the
  reader to run `comprehensive_feature_engineering.py` and
  `ComprehensiveGameWinnerModel.py`. Every one of those statements describes the
  pipeline the rebuild replaced. `START_HERE.md:5-7` reports 66.1% on 4,913 games
  from a logistic model, so the two front-door documents contradict each other on
  the model family, the accuracy and the dataset size. The cost is that the
  README is the first thing any new contributor or future reader opens, and it
  will send them straight into the destructive legacy path described above.
  `Back-End/README.md:9-14` and `docs/PROJECT_STRUCTURE.md:22-34` have the same
  problem.
- Fix: replace `README.md` with a short pointer to `START_HERE.md` plus the
  measured holdout numbers from `docs/REBUILD_NOTES.md`, and the current layout
  (`nba/`, `api/app.py`, `tests/`, `scripts/refresh_state.py`, `artifacts/`).
  Delete or rewrite `Back-End/README.md` and `docs/PROJECT_STRUCTURE.md`. Per the
  project rule, add a line to `Notes\CHANGELOG.md` after the change.

## Should fix

### Roster aggregate arithmetic is implemented twice
- Where: `Back-End/nba/features/rotation.py:89-112` and
  `Back-End/nba/features/state.py:34-55`
- What and why: `talent`, `pm_weighted`, `avail_share`, `n_rot`, `hhi` and
  `top5_share` are each computed by two independent pieces of code, one
  vectorised in numpy for training and one in a loop over `PlayerSlot` objects
  for serving. They agree today, and `tests/test_train_serve_parity.py:54-59`
  checks four of the six over a sample of 8 teams at 2 game indices each with a
  floor of only 4 comparisons, but `top5_share` and `pm_weighted` are never
  compared and the sample is thin. The project's own history records a parity bug
  of exactly this shape being found late (`docs/REBUILD_NOTES.md`, the
  12.977 versus 13.003 talent discrepancy). Duplicated arithmetic that is kept
  in sync by a sampling test is a standing liability: the correct structure makes
  divergence impossible.
- Fix: have `rotation._team_season_rollup` build `PlayerSlot` tuples per game and
  call `RosterState.aggregates(rot_w)`, keeping the numpy matrices only for the
  minutes and participation rolling windows. If the loop cost is unacceptable
  across 30k team-games, invert it instead: move the aggregate formulas into one
  module-level function taking plain arrays, and have both `aggregates` and the
  rollup call it. Extend the parity test to all six quantities.

### Feature-group knowledge is duplicated across four files, with silent failure modes
- Where: `Back-End/nba/features/spec.py:40-58` (the `group` field),
  `Back-End/nba/explain/contributions.py:25-32` (`GROUP_LABELS`),
  `Back-End/nba/explain/narrative.py:18-71` (`sentence_for`),
  `Back-End/api/app.py:144-160` (`_evidence_for`)
- What and why: adding or renaming a feature group requires coordinated edits in
  four places, and three of the four fail silently. `grouped()` iterates
  `GROUP_LABELS` and skips anything not in it (`contributions.py:79-81`), so a
  group present in the spec but absent from the label list contributes to
  `total_logodds` and never appears as a bar. `sentence_for` returns `""` at
  `narrative.py:71` for an unknown group, and `KeyFactorsPanel.js:58-60` renders
  that empty string under the bar. `_evidence_for` returns `{}` at `app.py:160`.
  Only the reconciliation test would notice, and only indirectly.
- Fix: give `spec.py` a `GROUPS` registry mapping group id to display label,
  sentence builder and evidence builder, and have `contributions.grouped`,
  `narrative.sentence_for` and `app._evidence_for` read from it. Make `grouped`
  raise on an unregistered group rather than skipping it, and make
  `sentence_for` raise rather than returning `""`.

### `assemble.py` mixes the pure builder with pickle-reading training assembly
- Where: `Back-End/nba/features/assemble.py:3-6` (the docstring),
  `:69-97` (`build_training_frame`, which reads four pickles and imports six
  modules inside the function body)
- What and why: the module docstring says the builder "imports no reader, touches
  no module global and reads no file", which is true of
  `build_matchup_vector` and false of the module. `test_builder_is_pure_no_file_io`
  (`tests/test_assemble.py:93-98`) inspects only that one function's source, so
  the test does not protect the claim a reader will take from the docstring. The
  function-local imports at `:71-75` exist to dodge a circular dependency, which
  is the usual signal that two responsibilities are sharing a module. A new
  contributor cannot tell from the filename which half of this file is safe to
  call from the serving path.
- Fix: move `_side_frame`, `build_training_frame`, `_state_from_row`,
  `context_from_row` and `matrix_from_frame` to a new
  `nba/features/training_frame.py`, leaving `assemble.py` with
  `FeatureUnavailable` and `build_matchup_vector` only. Update the two importers
  (`train/train.py:28`, `train/run_training.py:16`) and
  `tests/test_no_leakage.py:19,69`. The circular import should disappear.

### `config.py` covers the training layer only, and the serving layer keeps its own literals
- Where: `Back-End/nba/config.py:1-2` (docstring claims tunables live here),
  `START_HERE.md:102` ("every tunable constant"); counterexamples at
  `Back-End/api/app.py:78-84` (confidence tier cut-offs 0.03, 0.08, 0.15),
  `app.py:231` (`hold.get("always_home", 0.55)`), `app.py:235` (`[:12]` player
  cap), `Back-End/nba/features/state_store.py:90-91` (`rest_c` 2.0, `b2b` 0),
  `Back-End/nba/features/state.py:34` (`rot_min_weight: float = 10.0`),
  `Back-End/nba/features/rotation.py:30-31` (`CONTINUITY_MIN_MINUTES`,
  `CONTINUITY_TOP_N`)
- What and why: `config.py` is not a dumping ground, which is the usual failure.
  The opposite is true: it is a clean, well annotated file that stops at the
  feature and training layer, so every serving-side knob lives as a literal in
  the module that uses it. Two of these cost something real. `state.py:34`
  hardcodes `10.0`, duplicating `config.ROTATION_MIN_WEIGHT`, so changing the
  config value silently leaves the default path on the old number wherever a
  caller omits the argument (`tests/test_assemble.py:106-107` exercises exactly
  that default). `app.py:231`'s `0.55` fallback is the kind of buried literal that
  `spec.py:9-11` explicitly says must never appear in the serving path: on a build
  produced with `open_holdout=False`, every confidence tier and
  `edge_over_baseline` figure would silently be computed against an invented base
  rate.
- Fix: add a `# --- Serving ---` block to `config.py` holding
  `CONFIDENCE_TIERS`, `SERVE_PLAYER_LIMIT`, `DEFAULT_REST_C` and
  `DEFAULT_B2B`, and import it in `app.py` and `state_store.py`. Change
  `state.py:34` to `rot_min_weight: float = config.ROTATION_MIN_WEIGHT` (or make
  the argument required). Replace `app.py:231`'s fallback with an explicit
  `BundleError` at load time if `metrics["holdout"]["always_home"]` is absent.

### The acceptance gates are declared as ship blockers and are not enforced
- Where: `Back-End/nba/config.py:49-51` ("Acceptance gates (the model must clear
  these to ship)"), `Back-End/nba/train/run_training.py:62-69`
- What and why: `run_training` computes `ok_ll` and `ok_acc`, prints PASS or FAIL,
  and then proceeds to fit and promote the bundle regardless; only
  `beats_elo` raises `SystemExit`. So `MAX_HOLDOUT_LOGLOSS` and
  `MIN_HOLDOUT_ACCURACY` are advisory in code while `config.py` states they are
  mandatory. I am raising this as a structural point rather than a metrics one:
  the project's own notes record the deliberate decision not to retune for the
  0.0026 miss, and that decision is defensible, but the result is a config file
  that lies about the system's behaviour, which is the most expensive kind of
  stale comment. A future contributor will trust the comment.
- Fix: either make the gates binding and add an explicit
  `--allow-gate-miss <reason>` flag to `run_training.main` that records the
  override in `metadata.json["notes"]`, or retitle the config block
  "Advisory targets (reported, not enforced)" and say in one line where the
  enforcement actually is.

### The team code list exists in two places with nothing asserting they agree
- Where: `Back-End/nba/api/teams.py:2-10` (30 codes to franchise names),
  `Front-End/src/data/team_info.json` (30 codes, consumed via
  `lib/teamColors.js:7` and `components/TeamPicker.js:36`)
- What and why: I compared the two sets and they match today. Nothing keeps them
  matching. If they drift, the picker offers a code the API rejects with a 404
  `UnknownTeam` at `app.py:181`, which the UI surfaces as a bare error message.
  Meanwhile `/api/teams` (`app.py:121-141`) already serves the authoritative list
  with Elo, record and rank, and the front-end never calls it: I grepped
  `Front-End/src` and the only API call is `/api/predict`
  (`hooks/usePrediction.js:43`).
- Fix: have the front-end fetch `/api/teams` on mount and merge the logo and
  colour fields from `team_info.json` by code, so the back-end owns which teams
  exist. Failing that, add a test that loads both files and asserts the code sets
  are equal.

### `resolve()` reaches a team through two string hops and carries an unused parameter
- Where: `Back-End/nba/api/bundle.py:52-61`, called from
  `Back-End/api/app.py:64-68`
- What and why: a request goes code to franchise nickname (`teams.py`) to an
  uppercased string match against names derived from the latest season's
  `team_city`/`team_name` (`bundle.py:47-50`, fed by
  `state_store.py:88-89`), to `team_id`. The fallback loop at `:58-60` returns the
  first dict entry whose key ends with the query, which is insertion-order
  dependent and would silently pick a team if two franchises ever shared a
  nickname suffix. The `alias_map` parameter at `:52` is never passed by any
  caller. A franchise rename upstream breaks resolution with a 404 rather than a
  startup error.
- Fix: build an explicit `code -> team_id` map once in `StateBundle.__init__`
  from `teams.CODE_TO_NAME`, raise `BundleError` at startup if any of the 30 codes
  fails to resolve, and have `app._resolve` do a single dict lookup. Drop the
  unused `alias_map` parameter and the suffix fallback.

## Nice to fix

### Dead imports in 14 of the package's modules
- Where: `api/app.py:31-32` (`config`, `StateBundle`); `nba/api/bundle.py:7,9`
  (`pd`, `config`); `nba/explain/contributions.py:22` (`np`);
  `nba/features/assemble.py:15-17` (`config`, `paths`, `ALLOW_NAN`,
  `default_spec`, `PlayerSlot`, `RosterState`); `nba/features/player_index.py:14`
  (`np`); `nba/features/rest.py:9` (`np`); `nba/features/state.py:11`
  (`Optional`); `nba/features/state_store.py:9,15` (`np`, `CONTINUITY_TOP_N`);
  `nba/ingest/readers.py:18-19` (`config`, `parse_dt`); `nba/train/leakcheck.py:4`
  (`np`); `nba/train/run_training.py:13,19,20` (`pd`, `log_loss`, `apply_model`);
  `nba/train/train.py:19,22,27,28,29,30` (`json`, `pd`, `paths`,
  `build_training_frame`, `default_spec`, `log_loss`);
  `scripts/refresh_state.py:38` (`pd`); `tests/test_ids.py:10` (`config`)
- What and why: found with an AST scan. Individually trivial, collectively a
  signal: `assemble.py` importing `PlayerSlot` and `RosterState` it never uses,
  and `readers.py` importing `config` it never uses, both suggest a module
  boundary moved during the rebuild and the import list did not follow. It also
  makes the dependency graph look denser than it is, which is the one thing a new
  contributor reads imports for.
- Fix: run a linter over `Back-End/nba`, `Back-End/api`, `Back-End/scripts` and
  `Back-End/tests` and delete the unused names. Add a `ruff` or `pyflakes` entry
  to the dependency manifest so this does not recur.

### Serving fields and endpoints computed on every request and consumed by nobody
- Where: `Back-End/api/app.py:144-160` (`_evidence_for`), `:226` (attaches
  `evidence` to every group), `:288-295` (the `rotation` block), `:97-118`
  (`/api/model`), `:121-141` (`/api/teams`); also
  `Back-End/nba/features/state_store.py:94,98` (`r10_pd`, `top5_share`),
  `state.py:75` (`TeamState.display`), `state.py:65` (`games_played`)
- What and why: I grepped every field the front-end reads from the prediction
  response. It consumes `meta`, `matchup`, `probability`, `explanation`,
  `players` and `limitations`. It never reads `rotation`, never reads
  `explanation.groups[].evidence`, and never calls `/api/model` or `/api/teams`.
  On the state side, `TeamState.display` is populated at
  `state_store.py:141-144` and read nowhere; `app.py:259` and `:261` instead
  reach past the dataclass into the raw dict (`ht["record"]`,
  `ht.get("last_game_date")`) for the same data, so there are two parallel
  accessors for team display fields and the typed one is the dead one.
  `games_played`, `r10_pd` and `top5_share` are carried through three layers and
  never surface. `rest.py:39` computes `games_in_last_4` and `games_in_last_7`,
  described at `rest.py:30-31` as "strong explanation material", and
  `assemble.py:59` merges `games_in_last_7` into the training frame; neither ever
  reaches a user.
- What and why (cost): none of this is wrong, but it is about 60 lines of code and
  a per-request serialisation cost maintained for no consumer, and it makes the
  response contract larger than the one that is actually tested.
- Fix: decide per item. Either wire `evidence` and `rotation` into the UI (the
  evidence table looks genuinely useful under each bar) or remove them from the
  response and delete `_evidence_for`. Either read `home.display` in `app.py`
  instead of the raw dict, or delete the `display` field. Keep `/api/health`;
  wire `/api/teams` into the picker per the Should-fix item above.

### No package metadata, so three modules patch `sys.path` to import their own code
- Where: `Back-End/api/app.py:24`, `Back-End/scripts/refresh_state.py:36`,
  `Back-End/tests/conftest.py:5`; no `Back-End/pyproject.toml` or
  `Back-End/setup.py` exists; `Back-End/config/requirements.txt` lists the legacy
  stack (xgboost, seaborn, matplotlib) and omits `waitress`, which
  `api/app.py:14` documents as the production server and which is not installed
  in `.venv`
- What and why: three separate `sys.path.insert` calls are the symptom of a
  package that is never installed. It works, but it means the import path depends
  on which file was the entry point, `Back-End/api/` has no `__init__.py` while
  `tests/test_train_serve_parity.py:89` does `from api.app import app` (relying on
  implicit namespace packages), and there is no single command that reproduces the
  environment. Combined with the absence of any CI config, nothing outside Luke's
  machine can verify the 31 tests.
- Fix: add `Back-End/pyproject.toml` declaring the `nba` package and a
  `[project.dependencies]` list (flask, flask-cors, pandas, numpy,
  scikit-learn, waitress, plus pytest and ruff as dev extras), install with
  `pip install -e .`, and delete the three `sys.path.insert` lines. Add a
  `[tool.pytest.ini_options]` section with `testpaths = ["tests"]`.

### Four artifact builds retained with no retention rule, one of them incomplete
- Where: `Back-End/artifacts/` contains `20260908T201337Z_53ec040` (holds only
  `calibrator.pkl`, `feature_spec.json`, `model.pkl`, so it is an aborted build),
  `20260908T201405Z_53ec040`, `20260908T201448Z_c08071d`,
  `20260908T202607Z_c08071d`; promotion logic at
  `Back-End/nba/train/run_training.py:140-145`
- What and why: `run_training` never prunes and never records a build ledger, so
  the directory accumulates, and an aborted build sits indistinguishable from a
  good one. Rollback is a pointer flip, which is the right design, but there is
  nothing telling an operator which previous build is safe to flip back to. The
  incomplete build is also what let me demonstrate the `FileNotFoundError`
  escape above, so it is a live hazard if anyone edits `CURRENT` by hand.
- Fix: write an append-only `artifacts/BUILDS.jsonl` line per promotion
  (build id, timestamp, holdout log loss, gate pass or fail, git commit), prune
  to the last N complete builds, and have `run_training` write the bundle to a
  temp directory and rename it into place so a partial build never appears under
  `artifacts/`.

### Tests import a private serving function, and an unused `games_in_last_4`
- Where: `Back-End/tests/test_train_serve_parity.py:17`
  (`from nba.features.state_store import _latest_roster`);
  `Back-End/nba/features/rest.py:32` computes both the 4 and 7 day windows but
  `assemble.py:63` merges only `games_in_last_7`
- What and why: the parity test reaches for an underscore-prefixed function,
  which says the roster projection is really a public seam that has not been
  named as one. That matters for the Should-fix item above: if `rotation.py` is
  going to share this arithmetic, it needs a public entry point anyway.
- Fix: rename `_latest_roster` to `project_roster` and document it as the serving
  seam. Drop the 4-day window from `rest.py` or surface it.

## Improvements to existing systems

### Give `state_store` a schema, not an ad-hoc dict
- Where: `Back-End/nba/features/state_store.py:79-104` (builds the dict),
  `:108-145` (`state_from_dict` rehydrates it),
  `Back-End/nba/api/bundle.py:32` (`self.teams = serving["teams"]`),
  `Back-End/api/app.py:132-137`, `:213-215`, `:259-265` (reads raw dict keys)
- What and why: the serving state is a hand-rolled dict with 21 keys, produced in
  one place, consumed by key in three, and pickled in between. There is no schema
  and no version field, so a key rename in `build_serving_state` fails at request
  time with a `KeyError` inside `app.py` rather than at bundle load. The spec and
  model are both version-checked at `bundle.py:38-45`; the state is not.
- Fix: add a `state_schema_version` integer to the dict and to `metadata.json`,
  and validate it plus the required key set in `StateBundle.__init__` alongside
  the existing feature checks. Longer term, make the serving state a frozen
  dataclass with `to_dict`/`from_dict` so the producer and consumer share one
  definition.

### Make the training frame assembly declarative instead of hand-merged
- Where: `Back-End/nba/features/assemble.py:55-66` (`_side_frame`), `:69-97`
- What and why: `_side_frame` hardcodes the column list of each of the four
  interim tables, and `build_training_frame` hardcodes the four `read_pickle`
  calls and the merge order. Adding a feature module today means editing
  `_side_frame`'s three column lists, `build_training_frame`'s imports,
  `_state_from_row`, `TeamState`, `spec.py`, `state_store.build_serving_state`
  and `state_from_dict`: seven edit sites for one feature. The `validate="one_to_one"`
  guards on every merge are good and should be kept.
- Fix: give each feature module a small descriptor (output path, key columns,
  value columns, and the `TeamState` fields it populates) and have
  `build_training_frame` and `build_serving_state` both iterate the descriptor
  list. That collapses seven edit sites to two (the module plus `spec.py`).

### Separate the two things currently called "api"
- Where: `Back-End/nba/api/` (bundle loading, team codes) and `Back-End/api/`
  (the Flask app), with `api/app.py:32` importing from `nba.api.bundle`
- What and why: two packages named `api` in one backend, one importing the other,
  is a navigation cost paid by every new reader. `nba/api/` is not an API; it is
  the serving-side loader and lookup layer.
- Fix: rename `nba/api/` to `nba/serving/` and consider moving `api/app.py` to
  `nba/serving/app.py` so the whole backend is one installable package with a
  single `nba.serving.app:app` entry point for waitress. Update
  `START_HERE.md:116-117` accordingly.

### Extend the leak and parity guards to the paths they currently miss
- Where: `Back-End/nba/train/leakcheck.py:38` (`as_of_violations`, defined and
  never called anywhere), `Back-End/tests/test_no_leakage.py`,
  `Back-End/tests/test_train_serve_parity.py:62` (`assert checked >= 4`)
- What and why: `as_of_violations` is a leakage detector that no test and no
  training step invokes, so the as-of discipline is enforced only per-request
  inside `build_matchup_vector:27-31`. The parity test's floor of 4 compared
  team-games out of a possible 60 is low for the system's most complex
  arithmetic. Neither covers the rest columns, which is why the serving-side
  `rest_c = 2.0` defect went unnoticed.
- Fix: call `as_of_violations` from `run_training` on the assembled frame and fail
  the build on any violation. Raise the parity floor to all 30 teams at three
  game indices each, and add rest and back-to-back to the compared quantities so
  a serving-side constant is caught by the same test that catches a rollup drift.

## New things to add

### A serving-contract test that asserts no shipped feature is constant across matchups
- What and why: the suite proves the opponent changes the answer
  (`test_train_serve_parity.py:98`) and that training features are not constant
  within a team-season (`test_no_leakage.py:50`), but nothing asserts that every
  column of the *served* vector actually varies. That gap is exactly how
  `D_rest` and `D_b2b` reached production as permanent zeros behind a rendered UI
  panel. A single test over, say, ten matchup pairs that collects
  `explanation.groups` and asserts each group id takes at least two distinct
  `logodds` values would have caught it on day one, and would catch the next
  instance of it for free.

### A smoke test that runs against a clean checkout
- What and why: three of the five Urgent findings (gitignored bundle, legacy
  pipeline in the documented path, stale README) are all the same class of defect:
  nothing ever exercises the repository as a stranger would receive it. A script
  that clones to a temp directory, installs from the manifest, starts the API and
  asserts `/api/health` returns 200 would convert all three from silent to loud.
  This is the single highest-leverage addition for the project's structural
  health, more than any refactor listed above.

### An architecture decision record for the serving boundary
- What and why: `docs/ARCHITECTURE_PLAN.md` (64 KB) and
  `docs/REBUILD_NOTES.md` are both excellent, and between them they record why
  the feature layer looks the way it does. Neither states the serving contract:
  what the API guarantees, which features require request-supplied inputs, what
  happens when those inputs are absent, and which response fields are stable. A
  one-page ADR covering that boundary would have forced the `rest_c` question
  into the open. Keep it short, in `docs/`, and link it from `START_HERE.md`.

### A pre-commit or CI hook running the 31 tests plus a linter
- What and why: there is no `.github/`, no `Makefile` and no lint configuration
  anywhere in the repo. The test suite is good and fast (7.9 seconds) and
  currently depends on someone remembering to run it. A GitHub Actions workflow,
  or even a `scripts/check.ps1`, running `pytest -q` and `ruff check` would pin
  the structural invariants the suite already encodes and would have caught the
  dead imports.

## Notes for the next review

Verifiable checks for the next round, in priority order:

1. `git ls-files Back-End/artifacts | grep pkl` returns the three pkl files of
   the current build, and `StateBundle` against an incomplete directory raises
   `BundleError` rather than `FileNotFoundError`.
2. `git ls-files Back-End/data_pipeline Back-End/models` returns nothing, and
   `grep -rn to_csv` over anything still tracked shows no write into
   `data/processed` or `data/engineered_features.csv` that skips
   `paths.assert_writable`.
3. `python -c "import pickle; s=pickle.load(open('artifacts/<cur>/team_state.pkl','rb')); print({(v['rest_c'],v['b2b']) for v in s['teams'].values()})"`
   returns more than one distinct pair, or `D_rest` and `D_b2b` are gone from
   `metadata.json["feature_names"]`.
4. `README.md` contains no occurrence of "XGBoost", "data_pipeline" or "62%".
5. `Back-End/pyproject.toml` or `requirements.txt` exists at the Back-End root,
   and `grep -rn "sys.path.insert" Back-End --include=*.py` (excluding `.venv`)
   returns nothing.
6. `rotation.py` contains no second implementation of the `hhi` or `talent`
   formula: `grep -n "shares \*\* 2\|s \* s" Back-End/nba` hits one file only.
7. The AST unused-import scan comes back clean for `Back-End/nba`,
   `Back-End/api` and `Back-End/scripts`.

Context worth carrying forward. The core package is the strongest part of this
project and should not be churned: `spec.py`, `assemble.py`,
`state.py`, `readers.py` and `paths.py` are doing their jobs and the main
suggestion for them (splitting the training half out of `assemble.py`, unifying
the roster aggregates) is consolidation rather than redesign. Almost all of the
structural risk sits at the two edges: the legacy tree that was never actually
removed, and the serving boundary where request-time inputs are supposed to meet
the precomputed state. Those two edges are where I would spend the next round.

I did not assess model quality, metrics or UI design, and I did not read
`docs/ARCHITECTURE_PLAN.md` in full. The 31-test figure in `START_HERE.md:118`
is accurate; I ran the suite and all 31 pass. The team code lists in
`nba/api/teams.py` and `Front-End/src/data/team_info.json` agree today, so a
future drift is a new regression rather than an existing one.

## Independent verification

A second reviewer re-opened every cited file and ran the code where it could be run,
with the explicit goal of breaking each urgent claim. Verdicts below. Nothing above
this heading was altered.

### 1. The documented training command runs the superseded pipeline over the user's read-only originals

Verdict: Partly. Corrected severity: should fix, not urgent.

What survives. The legacy tree is tracked (`git ls-files` returns
`Back-End/data_pipeline/build_datasets.py`,
`Back-End/data_pipeline/comprehensive_feature_engineering.py`,
`Back-End/models/ComprehensiveGameWinnerModel.py`). Neither legacy module imports
`nba.paths`: `grep -rn "engineered_features|LEGACY_ENGINEERED" --include=*.py` over
`Back-End` returns hits only in `nba/paths.py:21,38`, `nba/ingest/readers.py:111` (a
comment) and the two tests, so `assert_writable` is genuinely never called from the
legacy path. `comprehensive_feature_engineering.py:546-548` does overwrite
`data/engineered_features.csv`, which `nba/paths.py:19-21` declares protected. And
`Back-End/data_pipeline/build_datasets.py:9` does set `OUT_PATH` to `data/processed`
with `to_csv` calls at `:293`, `:323`, `:345` and `:439`. So "a tracked, runnable
script can write inside the preserved tree with the guard inert" is true.

What breaks. Three material elements of the claim are wrong.

First, `scripts/train_model.bat` does not invoke `build_datasets.py`. I read the whole
file: line 16 runs `py data_pipeline\comprehensive_feature_engineering.py` and line 26
runs `py models\ComprehensiveGameWinnerModel.py`. There is no third step. The
destructive `--merge` path is documented, but in different files
(`Back-End/README.md:46-49` and `docs/QUICK_START.md:44`), and
`build_datasets.py:449-463` requires an explicit `--discover` or `--merge` flag,
printing "No mode selected" otherwise. The citation chain in the finding joins two
separate risks into one.

Second, the claim that "anyone following README.md overwrites the user's irreplaceable
originals (383 MB of data/raw ...)" does not hold. I grepped every write in both
scripts invoked by `train_model.bat`:
`comprehensive_feature_engineering.py` writes exactly one file,
`data/engineered_features.csv` (lines 546-548);
`models/ComprehensiveGameWinnerModel.py` writes only `reports/` and `saved_models/`
(lines 79-81, 275-306, 366-368). Nothing in the README path writes inside `data/raw` or
`data/processed`. The single touch of `data/raw` anywhere is `build_datasets.py:13`,
`os.makedirs(RAW_PATH, exist_ok=True)`, which creates no file and overwrites nothing.
`data/raw` is not at risk from the documented command at all.

Third, `data/engineered_features.csv` is not irreplaceable and the fixture is not
destroyed. It is the derived output of `comprehensive_feature_engineering.py`, whose
inputs (`data/processed/game_level_features.csv` and three siblings, 264 MB, still
present and dated Sep 8 12:05) are untouched by that script. Re-running the legacy
script regenerates the same column families, which is all
`tests/test_no_leakage.py:33-47` reads: it inspects `home_season_*`, `home_roster_*`
and `home_rolling_*` prefixes, not specific values. `tests/test_no_leakage.py:31-32`
also skips cleanly when the file is absent, so the suite degrades rather than fails.

Fourth, "it reintroduces the leaking D3 artifact into a tree the new pipeline reads" is
false. No module under `nba/` reads `engineered_features.csv`. The only two
non-comment references are `nba/paths.py:38` (the protection check) and the two tests.
The grep above is the whole evidence set.

Calibrated statement of the real problem: stale documentation points readers at legacy
scripts that write outside the guard, and one of those documented commands
(`build_datasets.py --merge`, `Back-End/README.md:49`) can overwrite `data/processed`.
That is worth fixing and the proposed fix is right. It is not a path that destroys
`data/raw`, and it is not reachable from the command the finding cites.

### 2. The runnable artifact bundle is gitignored, and the resulting failure escapes the error contract

Verdict: Partly. Corrected severity: should fix. Every mechanical element verified, but
the blast radius is narrower than "urgent" implies.

What survives, all reproduced. `git check-ignore -v` on
`Back-End/artifacts/20260908T202607Z_c08071d/model.pkl` and `team_state.pkl` returns
`.gitignore:11:*.pkl` for both, and `git ls-files` for that directory lists only
`feature_spec.json`, `metadata.json` and `metrics.json`. `Back-End/artifacts/CURRENT`
reads `20260908T202607Z_c08071d`. So a clone gets a pointer to a build directory whose
weights are absent, while `START_HERE.md:28-29` states "the model is already trained
and the artifact bundle is committed under `Back-End/artifacts/`". That sentence is
false as written.

The error-contract escape is real and I reproduced the HTTP behaviour, not just the
exception. `issubclass(BundleError, OSError)` is `False` (`nba/api/bundle.py:13-14`),
and `StateBundle('20260908T201337Z_53ec040')`, a directory that on disk holds
`model.pkl` and `calibrator.pkl` but no `team_state.pkl`, raises `FileNotFoundError` at
`nba/api/bundle.py:27`. Loading `api/app.py` under a Flask test client with
`load_current` pointed at that build, all four endpoints return 500: `/api/health` 500,
`/api/teams` 500, `/api/model` 500, `/api/predict` 500, each with the
`FileNotFoundError` traceback, so the `except BundleError` handlers at `api/app.py:91`,
`:101`, `:125` and `:167` never fire and the designed 503 `ModelNotLoaded` is
unreachable for a partial bundle. `api/app.py:319` has the same gap, so
`python api/app.py` on a fresh clone prints a traceback rather than the intended
`FATAL:` line.

What tempers it. The failure is not reachable in the owner's working tree: `CURRENT`
points at a complete build and all five files are present. It requires a fresh clone or
a hand-edited `CURRENT`. Nothing wrong reaches a user: the server fails loudly and
serves no prediction. No data is lost. The claim's secondary point about `data/`
(`data/interim/elo_state.json` tracked, siblings not) is accurate but inert: those
pickles total about 168 MB and are regenerable, so excluding them is correct rather
than an inconsistency worth fixing.

One thing the finding undersells, which raises its value: the serving path needs no
`data/` tree at all. `nba/features/assemble.py` and `nba/features/state_store.py`
contain no reference to `readers`, `paths.RAW`, `paths.PROCESSED` or `read_csv`, so
committing the three pickles of the current build (about 40 KB) would make the API
clone-and-run on its own. The blanket `*.pkl` at `.gitignore:11` is the only thing
preventing that.

### 3. Two of the nine shipped features are structurally dead at serve time, behind a live UI panel

Verdict: Confirmed. Corrected severity: urgent, as stated.

I tried hardest to break this one and could not. Reproduced end to end.

The serving state is degenerate. Unpickling
`Back-End/artifacts/20260908T202607Z_c08071d/team_state.pkl`, the set of distinct
`(rest_c, b2b)` pairs across all 30 teams is exactly `{(2.0, 0)}`, matching the
literals at `nba/features/state_store.py:88-91`. The comment there, "Next game is
unscheduled in this snapshot ... The API overrides this if given one", documents an
override that does not exist: `nba/features/state_store.py:107-133` does expose
`rest_c=` and `b2b=` parameters, used at lines 133-134
(`d["rest_c"] if rest_c is None else rest_c`), and `api/app.py:196-197` passes only
`as_of=gd` and `forced_out`. Nothing else in the serving path derives rest from
`as_of`.

The user-visible consequence is exactly as described. Driving `/api/predict` through a
test client across four cases (BOS/DEN with no date, BOS/DEN with `gameDate`
2026-02-01, LAL/GSW with no date, MIA/OKC with `gameDate` 2026-03-15), the home
probability moved across matchups (0.4832, 0.4832, 0.6050, 0.2433) while the
`rest_schedule` group log-odds was `-0.0361` in all four, and `rest_days` was 2.0 for
both sides in all four. So the group is a non-zero constant, which means
`nba/explain/contributions.py:79-81` cannot drop it (`if gid not in sums: continue`
skips only an absent group), and `Front-End/src/components/KeyFactorsPanel.js:33-60`
renders it as a bar with a sentence like every other factor. The sentence returned for
the dated BOS/DEN case was "Neither team is on a back-to-back. Days of rest: Boston
Celtics 2, Denver Nuggets 2.", asserted as fact for a game that has no schedule in the
snapshot. The one numeric correction to the finding: the constant is `-0.0361`, not
"roughly -0.033".

The claim that the parity tests miss this also holds: `grep -n "rest|b2b"` over
`Back-End/tests/test_train_serve_parity.py` returns nothing. And `D_rest` and `D_b2b`
are both declared `REQUIRED` at `nba/features/spec.py:53-56` and both appear in
`metadata.json["feature_names"]`, so they are shipped, not optional.

This is the one finding of the four that meets the "broken but looks like it works"
bar. The proposed fix and the proposed test (assert no shipped group has identical
log-odds across three matchups) are both correct and both checkable.

### 4. README.md describes a system that no longer exists

Verdict: Confirmed. Corrected severity: urgent under this project's own rubric, though
it is a documentation fix carrying no code risk.

Every cited line checks out, read directly. `README.md:3` says the system "predicts NBA
game outcomes using XGBoost classification"; `README.md:11` says "XGBoost classifier
with 62%+ accuracy"; `README.md:17-23` documents `models/`, `data_pipeline/`, `config/`
and `saved_models/` as the backend layout; `README.md:63-66` makes
`scripts\train_model.bat` step 1 of "Running the Application"; `README.md:91-110`
instructs the reader to run `comprehensive_feature_engineering.py` and
`ComprehensiveGameWinnerModel.py`; `README.md:113-118` states "~62% on test set" on
"5,882 games".

Against that, the shipped model's own metadata
(`Back-End/artifacts/20260908T202607Z_c08071d/metadata.json`) reports
`"model": "logistic_l2_C0.05+platt"` with nine features named `D_elo` through
`D_std_net`, and `START_HERE.md:5-7` reports 66.1% accuracy on 4,913 games. Different
model family, different accuracy, different dataset size, in the two files a reader
opens first. `Back-End/README.md:9-14` and `docs/PROJECT_STRUCTURE.md:22-34` repeat the
stale layout, and `docs/PROJECT_STRUCTURE.md:26-27` labels
`ComprehensiveGameWinnerModel.py` as "XGBoost classifier training".

One correction to the finding's fix list: `Back-End/saved_models/` and
`Back-End/reports/` are not tracked (`git ls-files` returns nothing for either), so
`git rm --cached` does not apply to them. They exist only on disk.
