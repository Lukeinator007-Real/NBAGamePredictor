# Data Pipeline Integrity Review

Reviewer: 05-data-pipeline-integrity (data integrity engineer)
Commit: 4be4a16 on main. Date: 2026-11-17.
Scope: the data layer only (ingest, ids, paths, spine, refresh seam, reproducibility).

## Grade: 5.5/10

The ingest design is genuinely well thought out, and in places it is the best code in the
repo: one ingress module, an explicit column allowlist, season and game class decoded from
`gameId` rather than from the date, timestamp parsing that survives the 46 offset-bearing
rows, and a path guard that uses resolved-parent containment instead of `startswith`. Those
are not cosmetic choices and each one is pinned by a test against the real files. The grade
is not higher because the layer's two headline guarantees are both false as written. First,
`START_HERE.md:88` says `data/raw` and `data/processed` are "never written to" and that
`assert_writable` "raises on any attempt": four tracked scripts under
`Back-End/data_pipeline/` and `Back-End/models/` write directly into `data/processed` and
`data/engineered_features.csv` without ever importing `nba.paths`, and `Back-End/README.md:40`
tells the user to run one of them. The guard is a convention inside the `nba` package, not an
enforced invariant. Second, the possession formula at `nba/features/spine.py:92` uses the
team's own offensive rebound rate where it needs the opponent's, which drags league mean pace
down to 86.4 against a correct 99.9 and pushes offensive rating up to 127.4 against a correct
110.2; the resulting net rating is inflated by a factor of 1.157 and is shown to the user, in
words, as a figure "per 100 possessions". The grade is not lower because none of this corrupts
the stored originals today unless a legacy script is actually run, the model itself is almost
untouched by the pace error (standardisation absorbs a uniform scale factor; r = 0.99938), and
the current snapshot reads correctly end to end. What pushes it to the bottom of the "solid
with clear gaps" band is that the entire ingest and spine layer has zero test coverage, the
delta overlay silently discards prior deltas, and the one validation that claims to protect
the player-to-team join cannot fire.

### What would raise this by 1 point
- `data_pipeline/build_datasets.py`, `data_pipeline/comprehensive_feature_engineering.py`,
  `data_pipeline/analyze_generated_datasets.py` and `models/ComprehensiveGameWinnerModel.py`
  either deleted from the tree or made to call `nba.paths.assert_writable` before every write,
  and `Back-End/README.md:38-58` no longer instructing anyone to run them.
- `nba/features/spine.py:91-93` computing the opponent's possessions from the opponent's own
  offensive rebound rate (`opp_ORB / (opp_ORB + DRB)`), with a test asserting league mean pace
  lands in [95, 103] and league mean `ortg` in [105, 118] for seasons 2015 and later.
- `nba/features/player_index.py:108-109` replaced by a real threshold on the join rate
  computed at line 61 (raise if it drops below, say, 0.999), because an inner merge can never
  produce a null `teamId` and the current check is dead code.
- `START_HERE.md:30-31` either corrected to say the model bundle is NOT in git, or
  `.gitignore` amended with `!Back-End/artifacts/**/*.pkl` so that the claim becomes true.

### What would raise this by 3 points
- Everything above, plus a `tests/test_readers.py` that exercises `_apply_delta` on synthetic
  frames and asserts: a delta missing a column is rejected rather than NaN-filled; two
  sequentially staged deltas both remain visible; a malformed `gameId` is rejected.
- `scripts/refresh_state.py:61-83` reworked so that staged deltas compose (an ordered list of
  builds, or a single accumulating overlay) instead of a single `CURRENT` pointer, and so that
  `stage_delta` refuses an empty or non-descriptive build name and never calls
  `shutil.rmtree` on `data/updates/delta` itself.
- A `validate_delta()` gate run by `--stage-delta` that checks the column set against
  `readers.GAMES_COLS` / `TEAM_COLS` / `PLAYER_COLS`, the `gameId` pattern (8 digits, first
  digit in a known class set), and the date column's parseability, and refuses to promote on
  failure.
- A data fingerprint (per-file size, row count and SHA-256 of `data/raw/Games.csv`,
  `TeamStatistics.csv`, `PlayerStatistics.csv`, plus the active delta build) written into
  `artifacts/<build>/metadata.json`, and checked by `nba/api/bundle.py` at startup.
- `nba/features/spine.py:110` asserting `dt` has no nulls and that every `game_class` present
  in the raw file is either in `config.COMPETITIVE_CLASSES` or in an explicit known-excluded
  set, so an unrecognised class digit is a loud failure rather than a silent drop.
- `config.MMSS_FIRST_SEASON` corrected to the measured boundary and actually used, or deleted.

## What I looked at

Opened and read in full: `Back-End/nba/paths.py`, `Back-End/nba/ids.py`,
`Back-End/nba/config.py`, `Back-End/nba/ingest/readers.py`, `Back-End/nba/features/spine.py`,
`Back-End/nba/features/gameframe.py`, `Back-End/nba/features/rest.py`,
`Back-End/nba/features/team_form.py`, `Back-End/nba/features/player_index.py`,
`Back-End/nba/features/state_store.py` (lines 1 to 140), `Back-End/scripts/refresh_state.py`,
`Back-End/nba/api/bundle.py`, `Back-End/tests/test_ids.py`, `Back-End/tests/conftest.py`.
Read in part: `Back-End/nba/features/rotation.py` (lines 1 to 75),
`Back-End/nba/features/elo.py` (head and `main`), `Back-End/nba/features/spec.py`,
`Back-End/nba/train/run_training.py` (lines 80 to 150), `Back-End/api/app.py` (teams and
evidence routes), `Back-End/nba/explain/narrative.py`, `Back-End/data_pipeline/*.py` and
`Back-End/models/ComprehensiveGameWinnerModel.py` (write sites only), `.gitignore`,
`START_HERE.md`, `README.md`, `Back-End/README.md`, `docs/REBUILD_NOTES.md` (data sections).

Ran: the test suite (`31 passed in 5.97s`), and five read-only probe scripts against
`data/raw/Games.csv`, `data/raw/TeamStatistics.csv`, `data/raw/PlayerStatistics.csv` and
`data/interim/team_games.pkl` to measure the `gameId` layout, the minutes encoding by season,
team key stability across relocations, and the possession and pace figures quoted below. I
also exercised `readers._apply_delta` against synthetic frames in a temp directory with the
module's delta pointer monkeypatched, so nothing under `Back-End/data` was written.

Deliberately not covered: Elo arithmetic, the rotation rollup internals, the training
protocol, calibration, the API surface, the front end, and performance. Other reviewers have
those lenses. I also did not run `scripts/refresh_state.py` in any mode, did not stage a delta,
and did not retrain, so every claim about the refresh seam is read from the code or reproduced
on synthetic data in a temp directory, and is labelled as such.

## Strengths

### gameId is the authority, and it is pinned to the real file
- Where: `Back-End/nba/ids.py:17-32`, `Back-End/tests/test_ids.py:82-110`
- What and why: `decode_gameid` reads season and game class out of the id rather than the
  date, and `test_games_file_ground_truth` pins the exact class histogram
  (`{"2": 65957, "4": 4441, "1": 1873, "5": 31, "6": 2}`) and the 2015-16 season boundaries
  against the raw file. I reproduced the histogram exactly, and confirmed every one of the
  72,304 ids is 8 characters with no duplicates. `test_date_year_is_wrong_for_most_games`
  encodes the reason the naive approach is wrong instead of just asserting the right one. This
  is the right shape for data ground truth: a test that fails loudly if the file changes.

### The base read fails loudly on schema drift
- Where: `Back-End/nba/ingest/readers.py:55-59`
- What and why: the base layer passes an explicit `usecols` list, so a renamed or dropped
  column in `data/raw` raises from pandas immediately rather than producing a silently null
  feature. The allowlist comment at lines 5-7 names the exact failure it is preventing (the
  2024-only "rich detail" columns becoming 98 percent null features). Contrast this with the
  delta path, which does not do it (see Urgent below).

### The path guard is correct about the two things guards usually get wrong
- Where: `Back-End/nba/paths.py:30-45`, `Back-End/tests/test_ids.py:69-71`
- What and why: it resolves both sides and tests parent containment, so it is case-insensitive
  on Windows and does not treat `data/raw_backup` as inside `data/raw`. There is a test for
  exactly that sibling-prefix case. The predicate itself is sound; the problem is that nothing
  forces it to be called (see Urgent).

### The watermark reasoning is right, and written down
- Where: `Back-End/scripts/refresh_state.py:14-17, 46-58`
- What and why: `max(dt)` over rows that have a result, minus a lookback, and explicitly never
  `max(gameId)` and never a max over all rows. Both rejected alternatives are the ones that
  would actually bite: `gameId` is not monotone in date, and scheduled-but-unplayed rows would
  push the watermark past the last completed game. The fix for the delta problems below should
  keep this function as is.

### The player-to-team join key is empirically exact, including across relocations
- Where: `Back-End/nba/ingest/readers.py:106-115`
- What and why: I measured this on the full files. `UPPER(city)|UPPER(name)` produces zero key
  collisions across the 34 distinct `teamId` values in `TeamStatistics.csv`, and the set of
  keys appearing in `PlayerStatistics.csv` is exactly equal to the set appearing in
  `TeamStatistics.csv` (no key on either side without a counterpart). Relocations and renames
  are handled correctly because `teamId` is stable across them and the join is per game: for
  example `1610612764` carries six distinct keys over its history (Chicago Packers, Chicago
  Zephyrs, Baltimore Bullets, Capital Bullets, Washington Bullets, Washington Wizards) and
  `1610612746` carries four, and both resolve correctly game by game.

### Structural assertions on the spine, not just a row count
- Where: `Back-End/nba/features/spine.py:110-134`
- What and why: exactly two team rows per game, exactly one home team per game, and a cap on
  the four-factor null rate. The self-merge at line 58 with `validate="one_to_one"` plus the
  `inner` join means a team-game dropped by gate 4 also removes its partner, so the "exactly
  two rows" invariant is self-healing rather than fragile.

## Urgent (fix now)

### Four tracked scripts write into data/processed and data/engineered_features.csv, bypassing the guard entirely
- Where: `Back-End/data_pipeline/build_datasets.py:9` and its writes at lines 293, 323, 345
  and 439; `Back-End/data_pipeline/comprehensive_feature_engineering.py:546-548`;
  `Back-End/README.md:40-58`; the claim at `START_HERE.md:88-89`
- What and why: `build_datasets.py` sets `OUT_PATH = <Back-End>/data/processed` and calls
  `to_csv` on `team_level_features.csv`, `player_season_features.csv`,
  `player_game_features.csv` and `game_level_features.csv`. Those are precisely the four files
  that exist in `data/processed` today (29.3 MB, 13.2 MB, 220.4 MB and 0.9 MB). The script
  does not import `nba.paths` and never calls `assert_writable`; it also calls
  `os.makedirs(RAW_PATH, exist_ok=True)` at line 12 against the protected raw directory.
  `comprehensive_feature_engineering.py:548` overwrites `data/engineered_features.csv`, the
  exact file `nba/paths.py:19-21` declares protected and says "must not be silently rewritten".
  All four files are tracked in git, and `Back-End/README.md:40` says "If you have raw data
  files in `data/raw/`, you can rebuild the processed datasets" and then gives the command.
  The cost: the project's single loudest data guarantee is false, 264 MB of the user's
  originals can be destroyed by following the project's own README, and because `*.csv` is
  gitignored there is no recovery from git. This also conflicts with the user's standing rule
  that deletes and overwrites of their files require explicit sign-off.
- Fix: delete the four legacy scripts, or if they must stay for reference, change every write
  target to `paths.INTERIM` and insert `from nba.paths import assert_writable` with a call
  before each `to_csv`. Strip the "Building Datasets" section from `Back-End/README.md:38-58`.
  Then add a test that walks the repo source and fails if any `to_csv`, `to_pickle`,
  `to_parquet`, `open(..., "w")` or `os.makedirs` call site outside `nba/paths.py` is not
  textually preceded by `assert_writable` or `ensure_dir` in the same function, so the
  guarantee is enforced by CI rather than by memory.

### The possession formula uses the wrong rebound rate, so pace, ortg, drtg and the net rating shown to the user are all wrong
- Where: `Back-End/nba/features/spine.py:88-100`, specifically line 92; surfaced at
  `Back-End/api/app.py:157-158` and `Back-End/nba/explain/narrative.py:66-70`
- What and why: `orb_pct` at line 89 is the team's own offensive rebound rate,
  `ORB / (ORB + opp_DRB)`. Line 92 then uses `1.0 - orb_pct` as the opponent's offensive
  rebound rate when estimating the opponent's possessions. Those are different quantities:
  `1 - ORB/(ORB + oDRB)` is the opponent's defensive rebound rate on this team's misses, while
  the formula needs `oORB / (oORB + DRB)`. `opp_ORB` is never even pulled into the opponent
  frame (`opp_cols` at lines 48-49 takes `reboundsDefensive` only). Measured on
  `TeamStatistics.csv` for seasons 2015 to 2025 (28,012 team-games after the same minutes
  gate): the shipped opponent possession estimate averages 74.5 against a correct 96.5, so
  shipped pace averages 86.4 where the correct value is 99.9 and the true NBA figure for that
  window is about 99 to 101. Shipped `ortg` averages 127.4 where the correct value is 110.2
  and the true NBA figure is about 110 to 115. `net_rtg` comes out as 1.157 times the correct
  value (Pearson r 0.99938, median per-game absolute error 1.47 and p95 4.86 points per 100).
  The model is almost unharmed, because `D_std_net` is standardised and a near-uniform scale
  factor is absorbed. The user is harmed: `api/app.py:158` labels the value
  `"net rating, season to date"` and `narrative.py:68-70` says in plain English that a team
  "has outscored opponents by X per 100 possessions". A team whose true net rating is +5.00 is
  told +5.78, and the number will disagree with every public source the user checks. This is
  not mentioned anywhere in `docs/REBUILD_NOTES.md`, so it is new.
- Fix: add `reboundsOffensive` to `opp_cols` as `opp_ORB` at `spine.py:48-49`, compute
  `oorb_pct = opp_ORB / (opp_ORB + DRB)` guarded against 0/0 the same way line 88 is, and use
  it in place of `(1.0 - orb_pct)` at line 92. Extend `validate_spine` with a band check on
  league mean `pace` and `ortg` for recent seasons so this cannot regress silently. Note in
  `docs/REBUILD_NOTES.md` that `D_std_net` changes scale, and retrain so the stored
  `scaler_scale["D_std_net"]` (currently 8.454) matches the corrected feature.

### Staging a second delta silently discards the first
- Where: `Back-End/nba/ingest/readers.py:62-77`, `Back-End/scripts/refresh_state.py:61-83`
  and the workflow described at `refresh_state.py:123-127`
- What and why: `_apply_delta` reads one and only one build, the one named in
  `data/updates/delta/CURRENT`. `stage_delta` points `CURRENT` at the new build. So the
  overlay is a single snapshot, not an accumulating log, while the documented workflow at
  `refresh_state.py:123-127` tells a future fetcher to pull from `refetch_from`, which is only
  7 days back (`LOOKBACK_DAYS = 7`), and then `--stage-delta` the result. I reproduced this on
  synthetic frames: with base rows for games 1 and 2, delta `b1` correcting game 2's away
  score to 120, and then delta `b2` adding game 3, the frame after staging `b2` contains game
  2 with its original base value of 98. Build `b1`'s correction is gone, with no warning, no
  error and no log line. The cost: the moment live refresh is wired up, every weekly update
  silently reverts the previous week's corrections and loses any game that fell out of the
  7-day window, while the pipeline reports success.
- Fix: make the overlay compose. Either change `CURRENT` to hold an ordered list of build ids
  and have `_apply_delta` fold them in order (each build's `gameId` set deleting from the
  accumulated frame before insert), or have `stage_delta` merge the incoming rows into a
  single accumulating overlay directory under the same delete-then-insert rule and keep the
  per-build copies only as history. Add the two-delta case to the test suggested above.

### stage_delta can permanently delete the entire delta directory from a one-character typo
- Where: `Back-End/scripts/refresh_state.py:71-76`
- What and why: `build = src.name`, and `Path(".").name` is the empty string (I verified this,
  along with `Path("C:/").name`). `paths.DELTA / ""` is equal to `paths.DELTA` (verified). So
  `--stage-delta .`, or any argument whose `Path.name` is empty, makes `dest` the
  `data/updates/delta` directory itself, `dest.exists()` is true, and line 75 runs
  `shutil.rmtree(data/updates/delta)`: every staged delta and the `CURRENT` pointer are
  permanently deleted, not sent to the Recycle Bin. Line 76 then copies the entire source tree
  into that path. Even in the ordinary case, restaging a build name that already exists
  destroys the previously staged delta with no prompt and no backup. `assert_writable(dest)` at
  line 74 does not help, because `data/updates/delta` is not a protected path.
- Fix: validate `build` before using it (reject empty, `.`, `..`, anything that is not a safe
  directory name matching something like `^[A-Za-z0-9._-]{3,64}$`) and assert
  `dest.resolve() != paths.DELTA.resolve()` and `paths.DELTA in dest.resolve().parents`.
  Replace the unconditional `rmtree` with a refusal when `dest` already exists, requiring an
  explicit `--force`, and when forced, move the old directory aside rather than deleting it.

### START_HERE says the trained bundle is committed, but .gitignore excludes it
- Where: `START_HERE.md:30-31`, `.gitignore` (`*.pkl` under the Python section),
  `Back-End/nba/api/bundle.py:18-28`
- What and why: `START_HERE.md:30-31` says "That is it, the model is already trained and the
  artifact bundle is committed under `Back-End/artifacts/`". `git ls-files Back-End/artifacts`
  returns only `feature_spec.json`, `metadata.json`, `metrics.json` and `CURRENT`. The three
  files the API actually needs, `model.pkl`, `calibrator.pkl` and `team_state.pkl`, are
  excluded by `*.pkl`. On a clean clone, `artifacts/CURRENT` resolves to
  `20260908T202607Z_c08071d`, that directory exists (so the `BundleError` at `bundle.py:21-22`
  does not fire), and line 23 raises a bare `FileNotFoundError` on `model.pkl`. The cost: the
  documented quick start cannot work on any machine but this one, the user gets a raw
  traceback rather than the deliberate fail-fast message, and because `data/raw` is also
  gitignored there is no path from a clean clone to a working app at all. This is the direct
  answer to the reproducibility question in my brief: the project is not reproducible from a
  clean clone, and the docs claim it is.
- Fix: decide which it is. Either add `!Back-End/artifacts/**/*.pkl` to `.gitignore` and commit
  the three bundle files (they are small: the legacy `saved_models/model.pkl` is 852 KB, and a
  9-feature logistic bundle plus 30 team states will be far smaller), or correct
  `START_HERE.md:30-31` to say the bundle must be rebuilt or copied in, and add a "Getting the
  data" section stating where `data/raw` comes from. Separately, make `bundle.py` check for all
  three `.pkl` files up front and raise `BundleError` naming the missing one, so the failure is
  the intended one.

## Should fix

### A delta that is missing a column silently fills it with NaN
- Where: `Back-End/nba/ingest/readers.py:72`
- What and why: the base read uses an explicit `usecols` list and raises on drift, but the
  delta read uses `usecols=lambda c: c in usecols`, a filter rather than a requirement. A
  delta file missing a column simply does not have it, and the `pd.concat` at line 77 fills
  NaN for the delta rows. I reproduced this: a `Games.csv` delta containing only
  `gameId, awayScore, hometeamId, awayteamId` replaced the base row for that game and left
  `gameDateTimeEst`, `homeScore`, `winner`, `attendance` and `arenaId` as NaN, with no error.
  Downstream, `attach_ids` then produces `NaT` for `dt`, `validate_spine` does not check `dt`
  for nulls, `rest.py:25-27` turns the resulting `NaN` rest gap into `rest_c = 6.0` (fully
  rested) and `b2b = 0`, and the pipeline reports success. A game would reach the model with a
  fabricated rest profile.
- Fix: read the delta with the same explicit `usecols=usecols` as `_read_base`, so a missing
  column raises. If partial deltas are genuinely wanted, require the key columns
  (`gameId`, the date column, and the scores) explicitly and reject anything missing them,
  naming the columns in the error.

### The validation that claims to protect the player-to-team join cannot fire
- Where: `Back-End/nba/features/player_index.py:59-64` and `107-109`
- What and why: line 59 performs an `inner` merge, so `teamId` is non-null by construction.
  The check at lines 108-109, `if df.teamId.isna().any(): raise ValueError("teamId null after
  join -- the 100% join guarantee broke")`, is therefore unreachable. The real signal, the join
  rate computed at line 61, is only printed at lines 62-64 and never asserted. If a future
  delta spells a team's city differently in `PlayerStatistics` than in `TeamStatistics` for the
  same game (a plausible upstream inconsistency, and exactly the class of bug that made all 108
  `player_*` columns constant zero in the old pipeline, per the comment at
  `readers.py:109-112`), those player rows are dropped by the inner merge, the build prints a
  lower percentage and carries on, and the affected teams' talent and availability features are
  computed from a partial roster. This is a check that looks like protection and is not.
- Fix: delete the vacuous null check and replace it with a threshold on the measured rate, for
  example `if rate < 0.999: raise ValueError(...)` with the unmatched `(gameId, k)` pairs
  sampled into the message. Pass `rate` out of `build_player_index` so `validate_player_index`
  can assert on it rather than re-deriving it.

### The ingest and spine layer has no test coverage at all
- Where: `Back-End/tests/` (31 tests across `test_ids.py`, `test_assemble.py`,
  `test_no_leakage.py`, `test_train_serve_parity.py`)
- What and why: grepping the test directory for `delta`, `_apply_delta`, `load_games`,
  `load_team_stats`, `load_player_stats`, `build_spine`, `validate_spine`, `team_key`,
  `refresh_state` and `stage_delta` returns nothing. `test_ids.py` tests the pure decode
  functions and the `is_protected` predicate, and reads `data/raw/Games.csv` directly rather
  than through `readers`, so the delta path is never exercised even indirectly. Every defect in
  the Urgent section above except the possession formula lives in untested code. The suite
  passes in under six seconds, which means there is plenty of budget for this.
- Fix: add `tests/test_readers.py` with synthetic CSVs in `tmp_path` and the delta pointer
  monkeypatched (the pattern works; I used it for this review). Cover: delta replaces base rows
  at `gameId` granularity; a removed player row within a replaced game disappears; two staged
  deltas both survive; a missing column raises; a non-conforming `gameId` raises; no delta is a
  clean no-op. Add `tests/test_spine.py` covering the gate counts and each `validate_spine`
  assertion on small hand-built frames.

### No fingerprint ties a model bundle to the data it was trained on
- Where: `Back-End/nba/train/run_training.py:115-138`,
  `Back-End/artifacts/20260908T202607Z_c08071d/metadata.json`
- What and why: `metadata.json` records `spec_hash` (a hash of the feature names only),
  `train_window`, `calibration_season`, `state_as_of` and the coefficients. It records nothing
  about the input data: no file sizes, no row counts, no checksums, and no note of which delta
  build was active. Since `data/raw` is outside git and the refresh seam is designed to mutate
  the effective inputs through an overlay, there is no way to tell whether a bundle was built
  from the base snapshot or from a snapshot plus a delta, or to detect that
  `data/raw/Games.csv` was replaced between two builds. `docs/REBUILD_NOTES.md:248` asserts the
  originals are "byte-identical to the OneDrive" copies, and nothing in the repo can verify
  that. The 0.6176 holdout figure quoted in `START_HERE.md:5-7` is only meaningful relative to
  a known input, and that input is currently unidentified.
- Fix: add a `nba/ingest/fingerprint.py` that returns, for each of the three source files,
  `{size, mtime, rows, sha256}`, plus the active delta build id and the `sha256` of each delta
  file, and write that dict into `metadata.json` under a `data_fingerprint` key. Have
  `bundle.py` compare the fingerprint to the live files at startup and log a warning (not a
  refusal) when they differ, so a stale bundle is visible rather than silent.

### MMSS_FIRST_SEASON is wrong by three seasons, and the documented measurement behind it is a misread aggregate
- Where: `Back-End/nba/config.py:20`, `Back-End/nba/ids.py:62-75`,
  `docs/REBUILD_NOTES.md:141`
- What and why: `config.py:20` says `MMSS_FIRST_SEASON = 2021` with the comment "MM.SS minute
  encoding appears only from this season", and `REBUILD_NOTES.md:141` says `numMinutes` uses
  "MM.SS encoding only from season 2021 (30.04% fractional)". I measured the fractional share
  of non-null `PlayerStatistics.numMinutes` per season: 0.0000 in 2021 (n=29,855), 0.0000 in
  2022 (n=29,580), 0.0000 in 2023 (n=30,034), 0.9726 in 2024 (n=30,092) and 0.9786 in 2025
  (n=9,808). There are zero non-integer values in all 1,346,319 non-null rows before season
  2021. The real boundary is season 2024. The 30.04 percent figure is explained exactly:
  38,865 fractional rows over the 129,369 non-null rows in seasons 2021 and later is 0.30042,
  so the note took an aggregate over the whole 2021-plus window and read it as a per-season
  property. Nothing breaks today, because `MMSS_FIRST_SEASON` is referenced nowhere in the
  codebase (it appears only at its own definition) and `decode_minutes` is the identity on
  integers. The costs are real anyway: a documented measurement is wrong, the constant is dead
  weight that invites a future gate at the wrong boundary, and the holdout window (2021 to
  2024) straddles an encoding change, so player minutes are whole-minute-rounded for three of
  the four holdout seasons and second-accurate for the fourth. That inhomogeneity is not noted
  anywhere.
- Fix: set `MMSS_FIRST_SEASON = 2024`, correct `REBUILD_NOTES.md:141` with the per-season
  shares above and the explanation of where 30.04 percent came from, correct the docstring at
  `ids.py:63`, and either use the constant in an assertion (no fractional minutes before it,
  mostly fractional from it) or delete it. Add a line to `REBUILD_NOTES.md` noting the
  encoding change inside the holdout window.

### Measured minutes pathologies are silently clipped with no count surfaced
- Where: `Back-End/nba/ids.py:75`
- What and why: `decode_minutes` ends with `.clip(lower=0.0, upper=70.0)`. I confirmed the
  pathologies the docstring claims: exactly 3 negative values (-5.0, -3.0, -2.0) and exactly 9
  values above 70 (72, 78, 79, 84, 86, 89, 92, 93, 96) across all 1.64 M player rows. After
  decoding, 10 rows sit exactly at the 70.0 ceiling. Ten rows out of 1.64 M is immaterial
  today, and clipping is the right treatment. The problem is that the clip is silent: if a
  future snapshot or delta made 5 percent of minutes bogus, every one of them would be
  flattened to 0.0 or 70.0 and no log line, counter or test would notice. A clamp that hides
  its own workload stops being a guard.
- Fix: have `decode_minutes` optionally return, or log, the counts of values clipped at each
  bound, and assert in `player_index.main` that the clipped share stays under a small threshold
  (the measured value is 10 of 1,475,688 non-null rows). Print the counts in the build output
  next to the existing join-rate line.

### An unrecognised game class digit is silently excluded
- Where: `Back-End/nba/config.py:5-12`, `Back-End/nba/features/spine.py:25`,
  `Back-End/nba/features/player_index.py:45`
- What and why: `COMPETITIVE_CLASSES` is a fixed tuple of `"2"`, `"4"`, `"5"`, `"6"`, and the
  gates are `isin` filters. The current file contains exactly those plus `"1"` (preseason), and
  `test_ids.py:91` pins that histogram, so drift in the base file is caught by the test. But
  the gate itself has no notion of "unknown": if a future season introduces a new class digit,
  for example a new tournament format, every one of those games is dropped from the spine with
  no message, and the only symptom is a smaller game count in a print statement nobody is
  diffing. The `test_ids.py` histogram test would fail, but only because it pins absolute
  counts, which means it will fail on the first legitimate data refresh for unrelated reasons
  and will likely be relaxed rather than investigated.
- Fix: define `KNOWN_CLASSES = COMPETITIVE_CLASSES + (CLASS_PRESEASON,)` in `config.py` and
  raise in `build_spine` and `build_player_index` if any `game_class` present in the data is
  outside it, naming the digit and a sample `gameId`. Then relax the absolute counts in
  `test_ids.py:84` and `:91` to monotonic lower bounds (at least 72,304 games, class shares
  within a band) so a legitimate refresh does not force a rewrite of the ground-truth test.

## Nice to fix

### The "only module permitted to read data/raw and data/processed" claim is false in both directions
- Where: `Back-End/nba/ingest/readers.py:1`, `Back-End/nba/features/spine.py:36` (no reference
  to PROCESSED), `Back-End/data_pipeline/comprehensive_feature_engineering.py:31-71`,
  `Back-End/tests/test_ids.py:83, 106, 116`
- What and why: `readers.py` never touches `paths.PROCESSED` at all, so the "only module
  permitted to read data/processed" half is vacuous, while
  `comprehensive_feature_engineering.py:31-71` reads all four processed CSVs directly, and
  `test_ids.py` reads `data/raw/Games.csv` directly in three places. The claim as written is
  neither true nor enforced, which makes it harder to trust the rest of the module docstring,
  which is otherwise excellent.
- Fix: narrow the docstring to what is true and enforced ("the only module in the `nba` package
  that reads `data/raw`; nothing reads `data/processed` any more"), and add a test that asserts
  no module under `nba/` other than `ingest/readers.py` references `paths.RAW` or
  `paths.PROCESSED`, mirroring the purity check already used at `tests/test_assemble.py:97`.

### The allowlist pulls two columns the pipeline forbids or ignores
- Where: `Back-End/nba/ingest/readers.py:26` (`"winner"`, `"gameType"`),
  `Back-End/nba/config.py:5`
- What and why: `config.py:5` says game class comes "from digit 0 of gameId (authoritative;
  never use gameType)", yet `GAMES_COLS` loads `gameType`, and `winner` is loaded but used
  nowhere (`spine.py` derives the outcome from `win` and the scores). Loading them is harmless
  now, but an allowlist whose stated purpose is to keep trap columns out of the frame should not
  itself admit the one column the config forbids. `test_ids.py:114-119` also documents that two
  games carry a fabricated `winner` with zero scores, which makes `winner` an actively
  dangerous column to have sitting in the frame.
- Fix: drop `gameType` and `winner` from `GAMES_COLS`, and add a one-line comment saying why
  each is excluded, so the next contributor does not add them back.

### check_plusminus_validity is written, documented and never called
- Where: `Back-End/nba/features/player_index.py:126-137`
- What and why: this function is the stated guard for the 1996 player era boundary (before
  1996, `plusMinusPoints` is the team differential copied onto every row, so any per-player
  impact metric built there is fabricated). It is not called from anywhere in the repo. The
  boundary is instead enforced only by the default argument
  `min_season=config.MIN_SEASON_PLAYER` at line 40, which a caller can override without any
  check that the data supports it.
- Fix: call it from `player_index.main` on the pre-filter frame and assert that `varies_share`
  is above a threshold for every season at or after `MIN_SEASON_PLAYER`, printing the per-season
  table. That turns the documented reasoning into an enforced invariant and makes the constant
  defensible rather than asserted.

### A derived artifact is tracked in git while its siblings are not
- Where: `Back-End/data/interim/elo_state.json` (tracked), `.gitignore` (`*.pkl`)
- What and why: `git ls-files Back-End/data` returns exactly one file,
  `data/interim/elo_state.json`. Every other `data/interim` artifact is a `.pkl` and excluded.
  So a clean clone receives one stale derived file, dated to the September 2026 build, with
  nothing it is consistent with. `state_store.py:58` reads it to get the Elo ratings for the
  serving state, so a half-rebuilt tree can mix a fresh spine with a stale Elo state and
  produce a bundle quietly built on mismatched inputs.
- Fix: either gitignore `Back-End/data/interim/` entirely, or, if `elo_state.json` is kept
  deliberately as a committed reference, move it to `artifacts/` alongside the rest of the
  bundle and have `state_store.py` read it from the bundle directory so it versions with the
  model.

## Improvements to existing systems

### Normalise gameId to one canonical form at ingest
- Where: `Back-End/nba/ingest/readers.py:75-77`, and every `gameId.astype(str)` downstream
  (`spine.py:61`, `player_index.py:56`, `state_store.py:24`)
- What and why: `gameId` is read from CSV as whatever pandas infers, and the delete key is
  built with `astype(str)` on both sides. That couples correctness to dtype inference. I
  reproduced the failure: a delta whose `Games.csv` contains one row with a blank `gameId` (a
  plausible fetcher artefact for a scheduled game) makes the column `float64`, so
  `astype(str)` yields `"22500002.0"`, which never matches the base's `"22500002"`. The delete
  half of delete-then-insert silently does nothing and both rows survive. In this case the
  duplicate checks at `readers.py:83`, `:91` and `:100` do catch it and raise, so it is loud
  rather than silent, which is why this is an improvement rather than an urgent item. But it is
  loud in the wrong place (a `ValueError` deep in a reader) and the fix is cheap.
- Fix: add `canonical_gameid(series)` to `nba/ids.py` returning
  `astype(str).str.strip().str.zfill(8)`, validate it against `^[0-9]{8}$` and raise naming the
  offending values, and apply it in `_read_base` and `_apply_delta` before anything else. Then
  every downstream `astype(str)` becomes redundant and the frames carry one id representation.

### Assert that dt is non-null in validate_spine
- Where: `Back-End/nba/features/spine.py:110-134`, `Back-End/nba/ids.py:43`
- What and why: `parse_dt` uses `errors="coerce"`, so an unparseable date becomes `NaT`
  silently. `validate_spine` checks row counts per game, home flags and four-factor nulls, but
  not `dt`. On the current snapshot there are zero `dt` nulls in `data/interim/team_games.pkl`
  (I checked), and `test_ids.py:94` asserts zero `NaT` on the base `Games.csv`, so this is
  sound today. But `dt` is the sort key for the entire chronological discipline: `elo.py:40`
  sorts on it, `rest.py:21-25` diffs it, `team_form.py:27` orders on it, and
  `state_store.py:66` takes the last row by it. `NaT` sorts last, so bad dates would quietly
  become "the most recent games" and inherit a 6.0 rest default. It is the single cheapest
  assertion with the widest blast radius.
- Fix: add `if df.dt.isna().any(): raise ValueError(...)` to `validate_spine`, with the count
  and a sample of offending `gameId` values, and add the same check to
  `validate_player_index`.

### Make the serving state survive a season rollover
- Where: `Back-End/nba/features/state_store.py:61-65`, `Back-End/api/app.py:128-132`
- What and why: this is inferred from the code rather than observed, because I did not stage a
  delta. `build_serving_state` takes `latest_season = spine.season_start.max()` and then
  restricts to `recent = spine[spine.season_start == latest_season]`, building a state only for
  teams that appear in it. On the current snapshot (latest season 2025, through 2025-12-07) all
  30 teams have played, so this is fine. But the first competitive game of a new season raises
  `latest_season` and reduces `recent` to the two teams in that game. Every other team then has
  no entry in `serving["teams"]`, `b.resolve(name)` returns `None` at `app.py:129`, and
  `app.py:130-131` does `continue`, so those teams silently vanish from the picker with no
  error. The two teams that did play get form and rotation features computed from a single game.
  This is the "new season" case in my brief, and the refresh seam is explicitly designed to
  cross it.
- Fix: build each team's state from its own most recent `window` games regardless of season
  boundary (carrying the season label from its last game), and fall back to the prior season
  when a team has fewer than some minimum games in the current one. Separately, make
  `/api/teams` report a count and a list of unresolved codes rather than silently dropping
  them, and have `build_serving_state` raise if it produces fewer than 30 team states.

## New things to add

### A validate_delta gate that runs before promotion
- Where: new function in `Back-End/nba/ingest/readers.py` or a new
  `Back-End/nba/ingest/validate.py`, called from `scripts/refresh_state.py:113-115`
- What and why: `stage_delta` currently copies a directory and flips a pointer with zero
  inspection of what is in it. Everything that can go wrong with a delta (missing columns, bad
  `gameId` format, a date column that will not parse, an unknown game class, rows for games
  already present with contradictory scores, a file with zero rows) is discovered either much
  later as NaN features or as a `ValueError` from a reader during the next rebuild. Promotion is
  the natural checkpoint.
- Fix: `validate_delta(dir) -> dict` that, for each of the three stems present, checks the
  column set against the corresponding allowlist, applies `canonical_gameid`, checks the class
  digit is known, parses the date column and requires zero `NaT`, requires the key to be unique
  within the file, and reports how many base rows each file would delete and insert.
  `--stage-delta` prints that report and refuses to flip `CURRENT` on any failure, with a
  `--force` escape hatch that prints the failures it is overriding.

### A data manifest and a drift report
- Where: new `Back-End/scripts/data_manifest.py`, read by `scripts/refresh_state.py --status`
- What and why: `docs/REBUILD_NOTES.md:248` claims the originals are byte-identical to the
  OneDrive copies, and nothing can check it. There is also no record of what the snapshot
  contains, so "the data snapshot ends 2025-12-07" (a known gap in the notes) is only knowable
  by running the pipeline. A manifest makes both auditable and gives the fingerprint feature
  described above something to compare against.
- Fix: write `data/manifest.json` (under `data/`, not under `raw` or `processed`, so the guard
  is respected) holding per-file size, mtime, row count, SHA-256, min and max `dt`, season
  range and per-class counts, generated on demand and never automatically. Have
  `--status` print a diff against it, so "the originals changed" is a one-command answer. Add a
  test that the manifest matches the files when both are present, skipped when the data is
  absent, mirroring the `pytestmark_files` pattern at `tests/test_ids.py:76-78`.

### A read-only enforcement test over the whole repo
- Where: new `Back-End/tests/test_write_sites.py`
- What and why: the Urgent finding about the legacy scripts exists because the guard is a
  convention. A guard that depends on every contributor remembering to call it will be bypassed
  again. The repo already has the right idea at `tests/test_assemble.py:97`, which greps a
  module's source for forbidden calls; it just needs to be pointed at the whole tree.
- Fix: walk every `.py` file under `Back-End` excluding `.venv`, parse it with `ast`, and for
  every call to `to_csv`, `to_pickle`, `to_parquet`, `open` with a write mode, `os.makedirs`,
  `Path.mkdir`, `Path.write_text`, `Path.write_bytes`, `shutil.copytree`, `shutil.rmtree` or
  `os.replace`, assert the enclosing function also contains a call to `assert_writable` or
  `ensure_dir`. Fail with the file, line and call name. Allow an explicit opt-out list so the
  exceptions are visible in one place instead of invisible everywhere.

## Notes for the next review

Checkable claims I measured, so the next round can verify they were acted on rather than
re-deriving them:

1. Possessions. Seasons 2015 to 2025, 28,012 team-games past the `MIN_TEAM_MINUTES` gate:
   shipped opponent possessions mean 74.45 against a correct 96.48; shipped pace mean 86.42
   against a correct 99.87; shipped `ortg` mean 127.4 against a correct 110.2; shipped
   `net_rtg` equals 1.1568 times the correct value at r = 0.99938. After the fix, league mean
   pace should land near 99.9 and league mean `ortg` near 110.2 for that window, and
   `metadata.json`'s `scaler_scale["D_std_net"]` should move off 8.4543.
2. Minutes encoding. Fractional share of non-null `PlayerStatistics.numMinutes`: 0.0000 in
   seasons 1996, 2000, 2010, 2015, 2018, 2019, 2020, 2021, 2022 and 2023; 0.9726 in 2024;
   0.9786 in 2025. Zero non-integer values in the 1,346,319 non-null rows before season 2021.
   The 30.04 percent in `REBUILD_NOTES.md:141` is 38,865 / 129,369, an aggregate over 2021 and
   later. Exactly 3 negative and 9 above-70 raw values exist in the whole file.
3. gameId. All 72,304 ids are 8 characters, no duplicates, first-digit histogram
   `{"2": 65957, "4": 4441, "1": 1873, "5": 31, "6": 2}`.
4. Team keys. 34 distinct `teamId` values in `TeamStatistics.csv`, 15 of which carry more than
   one `UPPER(city)|UPPER(name)` key across history; zero keys map to more than one `teamId`;
   the player-side key set and the team-side key set are exactly equal. Relocations are handled
   correctly. The exposure is a future delta, not the current snapshot.
5. Delta overlay, reproduced on synthetic frames with the delta pointer monkeypatched: a delta
   missing columns fills NaN rather than raising; staging a second build reverts the first
   build's corrections; `Path(".").name` is `""` and `paths.DELTA / ""` equals `paths.DELTA`.
6. Test coverage. Zero tests reference `readers`, `_apply_delta`, `build_spine`,
   `validate_spine`, `team_key`, `stage_delta` or `refresh_state`. 31 tests pass in 5.97 s.
7. Clean clone. `git ls-files Back-End/artifacts` lists only the three JSON files per build plus
   `CURRENT`; no `.pkl`. `git ls-files Back-End/data` lists only
   `data/interim/elo_state.json`.

Things I did not do and that a later round may want to: I never ran `refresh_state.py` in any
mode, never staged a delta against the real `data/updates/delta`, and never retrained, so the
new-season collapse in `state_store.py:61-65` and the end-to-end behaviour of a real delta
rebuild are reasoned from the code rather than observed. I also did not audit the `nba/train`
or `nba/explain` internals, the API, or the front end beyond tracing where the net rating
number surfaces. If the possession fix lands, someone should re-measure the holdout numbers in
`docs/REBUILD_NOTES.md:194`, since `D_std_net` changes scale even though the model should be
nearly invariant to it.

---

## Independent verification

An independent skeptic re-opened every cited file, re-ran the numbers against
`Back-End/data/raw/TeamStatistics.csv`, and reproduced the delta behaviour on synthetic frames.
The test suite was run as a baseline: `31 passed in 5.42s`. Nothing in the repo was modified
except this section.

### 1. Four tracked scripts write into data/processed and data/engineered_features.csv

**Verdict: Partly.** Real guard bypass, real false documentation claim, overstated blast radius.

What I verified:

- `Back-End/data_pipeline/build_datasets.py:9` sets `OUT_PATH` to `<Back-End>/data/processed`, and
  `grep -n "to_csv"` over `Back-End/data_pipeline/` returns exactly the four call sites cited
  (`build_datasets.py:293`, `:323`, `:345`, `:439`) plus
  `comprehensive_feature_engineering.py:548`.
- `grep -rn "assert_writable\|nba.paths\|from nba" Back-End/data_pipeline/` returns **nothing**.
  The guard bypass is total, exactly as claimed.
- The four output filenames match the four files on disk in `Back-End/data/processed/`, and
  `.gitignore:14` (`*.csv`) plus `.gitignore:18-19` confirm no git recovery.
- `Back-End/README.md:46` and `:49` do tell the user to run `py build_datasets.py --discover` and
  `--merge`, so the write is reachable by following the project's own instructions.
- `START_HERE.md:88-89` does assert `data/raw` and `data/processed` are "never written to" and that
  "a test enforces it". The only test is `Back-End/tests/test_ids.py:58-66`, which exercises
  `assert_writable` in isolation; it does not scan the repo for unguarded writers. So the
  guarantee is scoped narrower than the sentence implies.

Where the claim overreaches:

- `build_datasets.py:13` is `os.makedirs(RAW_PATH, exist_ok=True)`. With `exist_ok=True` on an
  existing directory this is a no-op that touches no file inside `data/raw`. Calling it "makedirs
  the protected raw directory" is literally true but carries no risk, and the phrasing invites the
  reader to think `data/raw` is writable by this script. It is not: nothing in
  `build_datasets.py` opens a path under `RAW_PATH` for writing.
- "264 MB of the user's originals can be destroyed" conflates two different things. The four files
  under `data/processed` are precisely the declared outputs of `build_datasets.py` itself, built
  from `data/raw` plus `config/schema_config.json`, both of which the script only reads. An
  accidental `--merge` therefore regenerates them rather than losing them. I did not run the script
  to confirm byte equality (that would violate the read-only rule), so this is an inference from
  the code, but it is a much better inference than total loss.
- Nothing in the serving or training path reads `data/processed` at all.
  `Back-End/nba/ingest/readers.py:55-57` reads only `paths.RAW`, and
  `grep -rn "PROCESSED" Back-End/nba/` returns only the path definition at `paths.py:12`, the
  protection tuple at `paths.py:23`, and comments at `spine.py:3` and `team_form.py:9` saying the
  processed CSVs are "never read again". Overwriting `data/processed` cannot change a single
  prediction, so this is a preservation risk, not a correctness one.
- `data/engineered_features.csv` is described by the project's own code as the output of the old
  leaking pipeline (`nba/paths.py:19-21`). Its only live consumer is
  `Back-End/tests/test_no_leakage.py:30-31`, which `pytest.skip`s if the file is absent. Losing it
  degrades one detector-validation test to a skip; it does not affect the product.
- One mitigation the finding does not mention: `docs/REBUILD_NOTES.md:248` records that `data/raw`
  and `data/processed` are "byte-identical to the OneDrive source", i.e. an off-git copy is
  documented to exist. I could not locate that copy from here, so I am not treating it as a
  verified backup, but the project does not rely on git for these files by design.

Corrected severity: **should-fix**. The unguarded writers and the overstated sentence at
`START_HERE.md:88-89` both deserve the proposed repo-wide AST test, and the Building Datasets
section at `Back-End/README.md:38-58` should go. But no user-visible wrong answer, no
irreplaceable loss, and no write to `data/raw` is on the table.

### 2. The possession formula uses the wrong rebound rate

**Verdict: Confirmed.** This one survived every attempt to break it, and the numbers reproduce
almost exactly.

What I verified:

- `Back-End/nba/features/spine.py:88-89` computes `orb_pct = ORB / (ORB + oDRB)`, the team's own
  offensive rebound rate. `spine.py:92` then multiplies the opponent's missed field goals by
  `(1.0 - orb_pct)`, which is the opponent's **defensive** rebound rate (about 0.73), not its
  offensive rebound rate (about 0.27). The correct quantity is `opp_ORB / (opp_ORB + DRB)`, and
  `reboundsOffensive` is genuinely absent from `opp_cols` at `spine.py:48-49`, so `opp_ORB` is not
  even available in the frame.
- I recomputed both formulas directly from `Back-End/data/raw/TeamStatistics.csv` using the same
  gates (`season_start` 2015 to 2025, `numMinutes >= 200` per `nba/config.py:39`, both scores
  positive, same self-merge on the flipped key). 28,010 team-games:

  | quantity | shipped | corrected |
  | --- | --- | --- |
  | opponent possessions, mean | 72.98 | 99.87 |
  | pace, mean | 86.42 | 99.87 |
  | ortg, mean | 127.41 | 110.23 |
  | net_rtg, mean | 0.1458 | 0.0000 |

  `corr(net_shipped, net_correct) = 0.999376`, and the ratio `net_shipped / net_correct` has mean
  1.1567 and median 1.1546. The reviewer's 86.42, 127.4 and 1.1568 all land. My opponent-possession
  mean is 72.98 rather than the reported 74.45, a gate difference of no consequence.
- Two independent sanity checks confirm which side is wrong, not merely that the two differ: the
  corrected pace mean of 99.87 sits inside the real league band of roughly 99 to 101, and the
  corrected `net_rtg` mean is 0.0000, which it must be, since every team-game's net rating is the
  exact negative of its opponent's when both are divided by the same pace. The shipped version
  produces a league mean of 0.1458, impossible for a correctly paired quantity, because the
  shipped `pace` is not symmetric between the two rows of a game.
- The number is user-facing, not internal. `Back-End/api/app.py:157-158` labels it
  `"unit": "net rating, season to date"`, `app.py:220-223` feeds `std_net` into the sentence
  builder, and `Back-End/nba/explain/narrative.py:65-70` renders "has outscored opponents by
  {X} per 100 possessions ... an edge of {abs(d)} to {lead}". `std_net` traces back to
  `std_net_rtg`, an expanding mean of `net_rtg` (`nba/features/team_form.py:24,31-33`), via
  `state_store.py:93` and `assemble.py:110`. The inflation passes straight through: a true
  +5.00 displays as about +5.78, and the stated edge inflates by the same 15.6%.
- `grep -in "pace\|possession\|ortg\|net_rtg\|net rating" docs/REBUILD_NOTES.md` returns one
  unrelated hit at line 257. The finding is genuinely new.

The only defence available to the code is that the error is nearly a uniform scale factor, so the
model is close to invariant to it (`spec.py:57` feeds `D_std_net` through standardisation) and the
sign and ordering of the displayed comparison are preserved. That protects the prediction. It does
not protect the sentence, which states a specific figure in a specific named unit that the code
does not compute.

Corrected severity: **urgent**. This is a quantitative claim the product makes on every
prediction that the code does not support, which is the definition in use. The proposed fix at
`spine.py:48-49` and `:92` is correct as written; I would add the symmetry identity (`net_rtg`
must average 0.0 across all team-games) to `validate_spine` as the cheapest regression guard,
since it is a pure identity and needs no external reference band.

### 3. Staging a second delta silently discards the first

**Verdict: Partly.** The mechanism is real and I reproduced it. The consequence is latent and,
under the project's own documented workflow, bounded.

What I verified:

- `Back-End/nba/ingest/readers.py:62-77` reads exactly one build, the one named in
  `data/updates/delta/CURRENT`, and `scripts/refresh_state.py:78-82` only repoints that pointer.
  There is no accumulation anywhere.
- I reproduced it. Base rows `gameId` 1 and 2 with `awayScore` 100 and 98; delta `b1` correcting
  game 2 to 120; delta `b2` adding game 3. With `CURRENT` at `b1` the frame reads 100 / 120. With
  `CURRENT` at `b2` it reads 100 / **98** / 111. Game 2's correction is gone, with no warning,
  error or log line, exactly as described.

Where the claim overreaches:

- `data/updates/delta/` is **empty** on disk right now: no `CURRENT`, no build directories. So
  `_apply_delta` is a no-op today (`readers.py:63-64`) and nothing wrong is currently reaching
  anyone.
- There is no fetcher. `refresh_state.py:123-127` says so in the program's own `--status` output,
  and `docs/REBUILD_NOTES.md` lists the absent live refresh as a known gap. The finding's own
  conditional, "once live refresh is wired up", concedes this.
- The documented workflow partly self-heals. `watermark()` at `refresh_state.py:46-58` computes
  `refetch_from = last_completed_game_dt - 7 days` over `readers.load_games()`, which already
  includes the active overlay. A week-two fetch therefore re-pulls the trailing seven days from
  upstream and re-supplies any upstream correction inside that window. The silent revert bites
  only rows older than the new lookback, or corrections made locally rather than fetched. "Every
  weekly update silently reverts the previous week's corrections" is therefore too strong: it
  reverts the subset outside the seven-day window.
- Minor: the proposed fix says to add the case to `tests/test_readers.py`. That file does not
  exist. `Back-End/tests/` holds `conftest.py`, `test_assemble.py`, `test_ids.py`,
  `test_no_leakage.py` and `test_train_serve_parity.py`, which matches the separate finding that
  ingest has no test coverage. The test needs creating, not extending.

Corrected severity: **should-fix**. A composing overlay is the right design and the two-delta
test should exist before any fetcher is written, but this is a latent gap in an unimplemented
feature path, not a live defect.

### 4. stage_delta can permanently delete the entire delta directory from a one-character typo

**Verdict: Partly.** Every mechanical fact checks out, including one the finding understates. The
stakes are much smaller than the wording implies.

What I verified, by running it against the real `nba.paths`:

- `Path(".").name` is `''` and `Path("C:/").name` is `''`. `paths.DELTA / ''` compares equal to
  `paths.DELTA`. Both directories report `is_dir()` true, so they pass the `src.is_dir()` gate at
  `refresh_state.py:68-69`.
- `paths.is_protected(paths.DELTA)` is `False` and `paths.assert_writable(paths.DELTA)` returns
  without raising, so the guard at `refresh_state.py:73` genuinely does not help, as claimed.
- Therefore `--stage-delta .` reaches `shutil.rmtree(paths.DELTA)` at `refresh_state.py:74-75`,
  then `copytree` at `:76` writes the whole source tree into that path. `shutil.rmtree` does not
  use the Recycle Bin, which also breaks the user's standing rule that deletes go to the
  Recycle Bin.
- Understated, not overstated: `Path("..").name` is `'..'`, so `--stage-delta ..` makes `dest`
  equal to `paths.DELTA / ".."`, which exists and resolves one level higher to `data/updates`.
  That rmtree is broader than the one described.

Where the claim overreaches:

- Blast radius today is zero. `data/updates/delta/` is empty, so there is nothing to delete.
- Nothing can escape past `data/updates`. `build` is always `src.name`, a single path component,
  so the worst reachable `dest` is one level above `DELTA`. It is not possible to steer this at
  `data/raw`, `data/processed` or `data/engineered_features.csv` through this code path, which is
  what would have made it genuinely urgent.
- What is at risk, when anything is, is staged overlay copies of a `src` directory that still
  exists on disk, not originals. The restaging case the finding also raises
  (`dest.exists()` then `rmtree`) destroys a copy whose source the operator just named on the
  command line.
- Reaching it requires an operator to hand a malformed argument to a maintenance script that the
  docs describe as a seam for a fetcher that does not exist yet. It is not on any user-facing path.

Corrected severity: **should-fix**. The validation in the proposed fix is cheap, correct and
worth doing, and an unconditional `rmtree` on a computed path is a footgun regardless of current
blast radius. It is not urgent.

### 5. START_HERE says the trained bundle is committed, but .gitignore excludes it

**Verdict: Partly.** The two concrete facts are correct. The conclusion drawn from them, that the
project claims to be reproducible and is not, is more than the docs actually claim.

What I verified:

- `START_HERE.md:30-31` does read "the model is already trained and the artifact bundle is
  committed under `Back-End/artifacts/`".
- `git ls-files Back-End/artifacts` returns 11 paths, all `feature_spec.json`, `metadata.json`,
  `metrics.json`, plus `CURRENT`. No `.pkl` is tracked, excluded by `.gitignore:12` (`*.pkl`),
  while `model.pkl`, `calibrator.pkl` and `team_state.pkl` are all present on disk in
  `20260908T202607Z_c08071d`, the build `artifacts/CURRENT` names. So the sentence is false as
  written.
- The error path is as described. On a clean clone `paths.ARTIFACTS / build_id` exists, because the
  three JSON files are tracked, so the deliberate `BundleError` at `bundle.py:21-22` does not fire
  and `bundle.py:23` raises a bare `FileNotFoundError`. `app.py:263-268` catches only
  `BundleError`, so `python api/app.py` would exit on an uncaught traceback rather than the
  intended `FATAL:` line.

Where the claim overreaches:

- The failure is loud, immediate and names the missing file. `get_bundle()` is called at
  `app.py:264` before `app.run`, so the server never starts and never serves a prediction. This is
  not "something broken that looks like it works"; it is a startup crash with the offending path in
  the message. The 503 path at `app.py:168-171` is tidier, but the user is not misled either way.
- "The docs claim it is reproducible" is not supported. The only claim is that one sentence about
  the bundle. `START_HERE.md:19` and `:24` hardcode `C:\Users\luke\CodingProjects\...`, and
  `docs/REBUILD_NOTES.md:248` records the data as coming from an OneDrive source rather than from
  git. This is documented as a single-machine local app, so judging it against clean-clone
  reproducibility measures it against scope it never claimed.
- Nothing is wrong on the machine this app actually runs on: the bundle is complete on disk and
  the suite passes 31 of 31.

Corrected severity: **should-fix** for the false sentence at `START_HERE.md:30-31`, which should
either be corrected or made true by un-ignoring the three `.pkl` files, and **nice-to-fix** for
the `bundle.py:23` up-front existence check that would turn the traceback into a named
`BundleError`. Not urgent.

### Summary of corrected severities

| # | Claim | Verdict | Corrected severity |
| --- | --- | --- | --- |
| 1 | Legacy scripts bypass the write guard | Partly | should-fix |
| 2 | Wrong rebound rate in the possession formula | Confirmed | urgent |
| 3 | A second delta discards the first | Partly | should-fix |
| 4 | stage_delta rmtree on a typo | Partly | should-fix |
| 5 | Bundle claimed committed, actually gitignored | Partly | should-fix |

One urgent finding of five survives. Claim 2 is the one to act on, and the net rating identity
(`net_rtg` must average exactly 0.0 over all team-games) gives a one-line regression test that
would have caught it.
