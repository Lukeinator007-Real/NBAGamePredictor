# Data Pipeline Integrity Review, round 2

Reviewer: 05-data-pipeline-integrity (data integrity engineer)
Commit: e7412c2 on main. Date: 2026-11-19. Round 1 reviewed 4be4a16 on 2026-11-17.
Scope: the data layer only (ingest, ids, paths, spine, refresh seam, reproducibility,
and the derived data artifacts that are new since round 1).

## Grade: 6.5/10 (round 1: 5.5)

The grade moved up one point, and the reason is narrow enough to state in one sentence: the
data **mathematics** and the data **provenance** were both fixed properly, and the data
**ingress** was not touched at all.

What was fixed is fixed well. The possession formula, the only finding of my five that the
round 1 skeptic confirmed as urgent, is corrected at `Back-End/nba/features/spine.py:120-137`
with two named helpers, a docstring at `spine.py:38-45` that names the exact wrong
substitution it replaces, and two regression guards that are better than the ones I asked
for: an antisymmetry identity at `spine.py:176-187` that needs no external reference, and
league-average bands at `spine.py:189-213` sourced from NBA history rather than from this
dataset, so a formula error cannot define its own normal. I re-measured the built artifact:
over regular-season games from 2015 on, mean pace is 99.810 and mean ortg 110.682 against
the shipped 86.42 and 127.4 of round 1, `net_rtg` averages exactly 0.000000 across all
99,048 team-games, and the worst within-game `net_rtg` sum is 0.0. The refit picked it up:
`scaler_scale["D_std_net"]` moved from 8.454336 to 7.390177 between
`artifacts/20260908T202607Z_c08071d/metadata.json` and
`artifacts/20261118T162425Z_c08071d/metadata.json`. `docs/DATA-PROVENANCE.md:31-35` records
SHA-256 values for the three input files, and I hashed all three: every digit matches, and
`data/raw` still carries its 2026-09-08 modification times after four batches of changes and
a full feature rebuild. That is the read-only guarantee holding in practice, not just in a
docstring. The test suite went from 31 tests to 537, 532 of which executed.

The grade is not higher because the refresh seam, the subsystem this lens exists for, is
byte-identical to round 1. `git diff 4be4a16..e7412c2` reports **no change at all** to
`Back-End/nba/ingest/readers.py`, `Back-End/scripts/refresh_state.py`,
`Back-End/nba/features/player_index.py`, `Back-End/nba/ids.py` or
`Back-End/tests/test_ids.py`. Every delta finding from round 1 is open in its original form:
the delta read at `readers.py:72` still uses `usecols=lambda c: c in usecols`, so a delta
missing a column is NaN-filled rather than rejected; the overlay at `readers.py:62-77` still
reads one build, so a second staged delta still discards the first; `stage_delta` at
`refresh_state.py:71-76` still computes `shutil.rmtree` on a path derived from `src.name`,
and I re-verified that `Path(".").name` is `''` and `paths.DELTA / '' == paths.DELTA`. Not
one test in the 537 references `_apply_delta`, `stage_delta` or `refresh_state`. There is
still no `validate_delta` anywhere in the tree.

The grade is not lower because none of that is reaching anyone today:
`Back-End/data/updates/delta/` is empty, there is still no fetcher, and I measured the live
blast radius of the NaN-fill path at zero (see Should fix 1). And because two of the three
things I asked for in the "raise by 3" list did land: a data manifest
(`Back-End/scripts/data_manifest.py`, 848 lines, streaming and read-only by construction)
and a per-build input fingerprint (`run_training.build_data_fingerprint`,
`bundle.check_data_fingerprint`).

What pins it at the middle of the "solid with clear gaps" band rather than the top is that
four batches of work built four new derived data artifacts on top of an ingress layer whose
validation is unchanged, and two of those artifacts ship incomplete without a test noticing
(Urgent 1, Should fix 2).

### What would raise this by 1 point
- `readers.py:72` reads the delta with the same explicit `usecols=usecols` as `_read_base`,
  so a delta missing a column raises instead of NaN-filling.
- `nba/train/train.py:67` and `nba/train/run_training.py:247` report or assert
  `keep.all()`. I measured the current drop at exactly 0 of 49,524 rows, so the assertion is
  free today and it is what turns the delta NaN path from silent into loud.
- `validate_spine` asserts `df.dt` has no nulls. Measured 0 today, widest blast radius of
  any one-line check in the repo.
- `stage_delta` validates the build name against something like `^[A-Za-z0-9._-]{3,64}$`,
  asserts `dest.resolve() != paths.DELTA.resolve()`, and refuses an existing `dest` rather
  than unconditionally removing it.
- `player_index.py:108-109` replaced by a threshold on the join rate measured at line 61.

### What would raise this by 3 points
- Everything above, plus a composing delta overlay and a `validate_delta` gate that runs
  before `CURRENT` is flipped.
- `Back-End/tests/test_readers.py` covering the six delta cases from round 1 on synthetic
  frames in `tmp_path`.
- `canonical_gameid` applied in `_read_base` and `_apply_delta`, so the delete half of
  delete-then-insert does not depend on pandas dtype inference.
- The shipped bundle actually carrying a `data_fingerprint`, and
  `BundleHolder.data_warnings` surfaced on `/api/health` rather than only printed at
  startup.
- A repo-wide AST write-site test, replacing the module-scoped textual one at
  `tests/test_data_manifest.py:569-583`.
- `config.MMSS_FIRST_SEASON` corrected to 2024 and `docs/REBUILD_NOTES.md:141` corrected,
  plus a `KNOWN_CLASSES` gate that fails loudly on an unrecognised game class digit.

## Round 1 findings, re-checked

Where the round 1 skeptic narrowed a claim, I re-checked the narrowed version.

| # | Finding (round 1 section) | Verdict | Evidence |
|---|---|---|---|
| 1 | Four tracked scripts write `data/processed` and `data/engineered_features.csv`, bypassing the guard (Urgent, narrowed to should-fix) | **Partly** | The scripts are all still tracked and still unguarded: `grep -rn "assert_writable\|from nba" Back-End/data_pipeline/ Back-End/models/` returns nothing, and the five `to_csv` call sites are unchanged (`build_datasets.py:293,323,345,439`, `comprehensive_feature_engineering.py:548`). What changed is the documentation: `Back-End/README.md:192-198` now says "**Do not run them**" and explains why, `docs/PROJECT_STRUCTURE.md:209-220` says they must not be run, and `docs/COMPREHENSIVE_MODEL_APPROACH.md:1-25` carries a HISTORICAL RECORD banner. But `docs/COMPREHENSIVE_MODEL_APPROACH.md:160-167` still prints the literal command `py data_pipeline/comprehensive_feature_engineering.py` under a heading "Step 1", twelve screens below the banner, and no repo-wide test enforces the guard. |
| 2 | Possession formula uses the wrong rebound rate (Urgent, confirmed) | **Fixed** | `spine.py:84-87` adds `reboundsOffensive` to `opp_cols` as `opp_ORB`; `spine.py:123-133` computes `opp_orb_pct = offensive_rebound_rate(oORB, DRB)` and passes each side its own rate. Measured on `data/interim/team_games.pkl`: 2015+ regular-season mean pace 99.810, mean ortg 110.682, league mean `net_rtg` 0.000000, worst within-game `net_rtg` sum 0.0. `tests/test_spine_math.py:94` asserts the old substitution gives a materially different answer, and `:192` and `:197` assert the bands reject the old values. |
| 3 | Staging a second delta silently discards the first (Urgent, narrowed to should-fix) | **Open** | `readers.py:62-77` unchanged, byte for byte. `_DELTA_POINTER` still names exactly one build and `_apply_delta` still returns `base` or one overlay. `refresh_state.py:78-82` still only repoints `CURRENT`. Latent: `Back-End/data/updates/delta/` is empty, so nothing wrong reaches anyone today. |
| 4 | `stage_delta` can delete the whole delta directory from a typo (Urgent, narrowed to should-fix) | **Open** | `refresh_state.py:67-76` unchanged. Re-verified against the project's own `paths`: `Path(".").name` is `''`, `paths.DELTA / '' == paths.DELTA` is True, `paths.is_protected(paths.DELTA)` is False, `paths.assert_writable(paths.DELTA)` returns without raising, and `(paths.DELTA / '..').resolve()` is `Back-End/data/updates`. The unconditional `shutil.rmtree` at line 75 is still there. |
| 5 | START_HERE says the bundle is committed, `.gitignore` excludes it (Urgent, narrowed to should-fix) | **Fixed** | No pickle is tracked anywhere: `git ls-files` filtered for pkl is empty, and `.gitignore:12-21` explains why in five lines. Each build now tracks `model.json` and `team_state.json` (`git ls-files Back-End/artifacts` lists them for all four builds). `START_HERE.md:36-42` now says "A fresh clone does have one" and describes the text bundle and `python -m nba.bundle_format check` accurately. `tests/test_docs_truth.py:229` pins the build id in the doc against `artifacts/CURRENT`. |
| 6 | A delta missing a column is silently NaN-filled (Should fix) | **Open** | `readers.py:72` still reads `usecols=lambda c: c in usecols` while `_read_base` at `:59` passes the explicit list. The downstream consequences I traced are also unchanged: `validate_spine` still does not check `dt` for nulls, and `rest.py:30-35` still turns a NaN gap into `rest_c = 6.0` and `b2b = 0`. See Should fix 1 for the one cheap change that would make this loud. |
| 7 | The validation protecting the player-to-team join cannot fire (Should fix) | **Open** | `player_index.py:108-109` unchanged: still `if df.teamId.isna().any()` after the `inner` merge at `:59`, so still unreachable. The real signal, `rate` at `:61`, is still only printed at `:62-64` and is still not returned from `build_player_index`. |
| 8 | The ingest and spine layer has no test coverage (Should fix) | **Partly** | The spine half is now genuinely covered: `tests/test_spine_math.py` has 19 tests over `offensive_rebound_rate`, `possessions`, `build_spine` on a hand-built game, and all four `validate_spine` assertions. The ingest half is not: grepping all 537 tests for `_apply_delta`, `stage_delta` or `refresh_state` returns nothing, and `tests/test_ids.py` still reads `data/raw/Games.csv` directly at `:83`, `:106` and `:116` rather than through `readers`. |
| 9 | No fingerprint ties a bundle to the data it was trained on (Should fix) | **Partly** | The mechanism exists and is good: `run_training.py:83-146` records size, mtime, SHA-256 and row count per input file plus the staged delta build, `bundle.py:213-300` compares the two cheap fields at load and states in a comment at `:124-128` exactly what that misses. But **no bundle in the tree carries one**: `data_fingerprint` is null in all four of `artifacts/*/metadata.json`, including `20261118T162425Z_c08071d`, which `artifacts/CURRENT` points at. `check_data_fingerprint` returns an empty list for a payload-free bundle by design (`bundle.py:220-224`), so the served model today says nothing at all about its inputs. See Should fix 2. |
| 10 | `MMSS_FIRST_SEASON` is wrong by three seasons (Should fix) | **Open** | `config.py:21-22` still reads `MMSS_FIRST_SEASON = 2021` with the comment "MM.SS minute encoding appears only from this season", and `docs/REBUILD_NOTES.md:141` still says "only from season 2021 (30.04% fractional)". I re-measured the full file: fractional share of non-null `numMinutes` is 0.0000 in 2021 (n=29,855), 2022 (n=29,580) and 2023 (n=30,034), 0.9726 in 2024 and 0.9786 in 2025, with zero non-integer values in the 1,346,319 non-null rows before 2021. The 30.04 percent reproduces exactly as 38,865/129,369 over 2021 and later. The constant is still referenced nowhere outside its own definition. |
| 11 | Clipped minutes pathologies are silent (Should fix) | **Open** | `ids.py:75` unchanged: `.clip(lower=0.0, upper=70.0)` with no count returned or logged. Re-measured: exactly 3 negatives and 9 values above 70 across 1,475,688 non-null rows, unchanged from round 1. |
| 12 | An unrecognised game class digit is silently excluded (Should fix) | **Open** | Grepping for `KNOWN_CLASSES` returns nothing. `config.py:14` is still a fixed `COMPETITIVE_CLASSES` tuple and `spine.py:62` and `player_index.py:45` are still bare `isin` filters. `tests/test_ids.py:84` and `:91` still pin absolute counts (72,304 and the exact class histogram), so the first legitimate data refresh will fail them for unrelated reasons. |
| 13 | The "only module permitted to read data/raw and data/processed" claim is false in both directions (Nice to fix) | **Regressed** | `readers.py:1` is unchanged, and the claim is now weaker than it was. `START_HERE.md:137` repeats it as "the ONLY module that reads data/raw or data/processed". Since round 1, `nba/api/bundle.py:160-161` and `nba/train/run_training.py:91` both reference `paths.RAW`, and `scripts/data_manifest.py:113-114` and `:336` read `data/raw` content with `pd.read_csv` and **no column allowlist**. All of it is read-only and none of it feeds a model, so this is a widened surface rather than a defect, but three more call sites now contradict a sentence the project prints in its front-door doc. |
| 14 | The allowlist pulls two columns the pipeline forbids or ignores (Nice to fix) | **Open** | `readers.py:23-27` still loads `winner` and `gameType`. `config.py:7` still says game class comes "from digit 0 of gameId (authoritative; never use gameType)". `tests/test_ids.py:114-119` still documents the two games carrying a fabricated `winner` with zero scores. |
| 15 | `check_plusminus_validity` is written, documented and never called (Nice to fix) | **Open** | Grepping `Back-End/` for `check_plusminus_validity` returns exactly one hit, its own definition at `player_index.py:126`. The 1996 boundary is still enforced only by the default argument at `:40`. |
| 16 | A derived artifact is tracked in git while its siblings are not (Nice to fix) | **Open** | `git ls-files Back-End/data` still returns exactly `Back-End/data/interim/elo_state.json`, and `state_store.py:557` still reads it to build the serving state. One mitigation I can now confirm: the Nov 18 rebuild reproduced it byte for byte, since `git diff HEAD` on that path is empty while the file's mtime is 2026-11-18 11:24. Elo depends only on scores and dates, so the possession fix did not move it. The structural problem stands: a clean clone gets one derived file that nothing versions it against. |
| 17 | Normalise gameId to one canonical form at ingest (Improvement) | **Open** | No `canonical_gameid` exists. `readers.py:75-76` still builds the delete key with `astype(str)` on both sides, and `spine.py:101`, `player_index.py:56` and `state_store.py` still each call `astype(str)` of their own. |
| 18 | Assert that `dt` is non-null in `validate_spine` (Improvement) | **Open** | `validate_spine` grew two good checks (antisymmetry, bands) and still has no `dt` check. Measured 0 nulls in all 99,048 rows of the current `team_games.pkl`, so this remains free to add. |
| 19 | Make the serving state survive a season rollover (Improvement) | **Fixed, and better than I proposed** | `state_store.serving_state_from_frames:420-450` now takes each team's own `basis_season` from its own rows inside a `TEAM_LOOKBACK_SEASONS` window, rather than restricting to the league's latest season. The docstring at `:398-417` names the exact failure I predicted: "This is the case the previous version dropped from the picker: 28 teams vanished on the night of the league's first game." It also flags each case rather than resolving it silently (`vintage.carried_forward`, `vintage.form_available`, `vintage.rotation_source`) and reports a team it cannot serve in `unavailable` with a reason, which is the `/api/teams` half of my fix. It chose one vintage per state over my mixed-season window, which is the more defensible choice. |
| 20 | A `validate_delta` gate before promotion (New things to add) | **Open** | Absent. Grepping `Back-End/` for `validate_delta` returns nothing. `stage_delta` still copies a directory and flips a pointer with zero inspection. |
| 21 | A data manifest and a drift report (New things to add) | **Fixed** | `Back-End/scripts/data_manifest.py`, 848 lines. Two rules enforced in code rather than convention (`:12-24`): read-only over the scanned roots, and every write through `paths.assert_writable` to `Back-End/reports/`. Streams in 8 MB blocks and in 250,000-row CSV chunks, so a 318 MB file is never held whole (`:70-79`). Carries two row counts, parser-exact and newline-tallied, and records which it used (`:27-36`). `--save-baseline`, `--compare` and exit code 3 make it a gate. `tests/test_data_manifest.py` is 583 lines, including a test at `:541` that a refusal leaves no trace. `docs/DATA-PROVENANCE.md` then records the three SHA-256 values in the repository itself, and I verified all three byte for byte. |
| 22 | A read-only enforcement test over the whole repo (New things to add) | **Partly** | `tests/test_data_manifest.py:569-583` does exactly the right thing for exactly one file: it greps `data_manifest.py` for write-mode `open(` calls, asserts there are two, and asserts each one's enclosing function calls `assert_writable` before `ensure_dir`. That pattern is what I asked for; it just is not pointed at the tree. The five `to_csv` sites under `data_pipeline/` and `models/` are still invisible to it, and `START_HERE.md:121` still claims "a test enforces it". |

Score: 4 Fixed, 4 Partly, 13 Open, 1 Regressed.

## Regressions

I looked hard here and found no regression that breaks data correctness. The originals are
byte-identical to their September state, the spine invariants hold, and 532 of 537 tests
execute and pass. That negative result is worth stating plainly, because nineteen agents with
narrow briefs touched 208 files and 66,222 lines, and the one guarantee they could most
easily have broken by accident is the one that held. What follows are the three things that
did move in the wrong direction.

### R1. The single-ingress claim now has three more counterexamples than it had
- Where: `Back-End/nba/ingest/readers.py:1`, `START_HERE.md:137`, against
  `Back-End/scripts/data_manifest.py:113-114` and `:336`,
  `Back-End/nba/api/bundle.py:160-161`, `Back-End/nba/train/run_training.py:91`
- What and why: round 1 found the "only module permitted to read data/raw and
  data/processed" claim already false in both directions. It is now further from true.
  `data_manifest.py:336` calls `pd.read_csv` on files under `data/raw` with a column list
  chosen per file by header sniffing, not by an allowlist, which is precisely the discipline
  `readers.py:5-7` exists to enforce. `bundle.py` and `run_training.py` only call `stat()` and
  hash, which is harmless, but they still reference `paths.RAW` by name. The cost is not a
  wrong number; it is that the sentence a reader meets at `START_HERE.md:137` is now wrong
  in four places, and the module docstring it comes from is otherwise the best piece of
  documentation in the repository.
- Fix: narrow both to what is true and enforceable, for example "the only module that reads
  `data/raw` as model input; `scripts/data_manifest.py` reads it read-only for provenance and
  nothing reads `data/processed`". Then add the purity test I proposed in round 1, with
  `data_manifest.py` on an explicit, visible exception list.

### R2. Two new derived artifacts ship degraded, and the test that checks them accepts it
See Urgent 1. This is a regression against the project's own documentation rather than
against round 1 code, since neither artifact existed in round 1.

### R3. The "same games" guard was written once and not applied to its two siblings
- Where: `Back-End/nba/experiments/inputs.py:76-91` against `:207-224` and `:265-275`
- What and why: `frame_with_elo` raises `AssertionError` on any null after its left merge,
  with a comment at `:78-81` explaining the hazard in exactly the right terms ("an Elo table
  that does not cover the frame would otherwise leave NaN in a REQUIRED feature and silently
  shrink the scored set"). `frame_with_rotation:221-223` and `frame_with_pace:270-273` do the
  same left merge on `gameId` and do not check. The published conclusion of the
  45-configuration sweep, CHANGE NOTHING, rests on those frames. The mitigation is real and I
  verified it: `experiments/harness.py:200-217` has `assert_same_games`, which refuses to pair
  two runs whose per-season game counts differ, so a coverage gap in a candidate would be
  caught. But it would be caught one layer downstream, by an error that says "scored different
  numbers of games" rather than "rotation coverage gap", and only for a paired comparison.
- Fix: copy the four-line `frame_with_elo` check into both, naming the column and the count.

## What I looked at

Read in full: `Back-End/nba/ingest/readers.py`, `Back-End/nba/paths.py`,
`Back-End/nba/ids.py`, `Back-End/nba/config.py`, `Back-End/nba/features/spine.py`,
`Back-End/nba/features/rest.py`, `Back-End/nba/features/player_index.py`,
`Back-End/scripts/refresh_state.py`, `Back-End/tests/test_ids.py`, `.gitignore`.
Read in part: `Back-End/nba/features/state_store.py` (the rollover path, lines 389-470, and
the Elo state read at 550-565), `Back-End/nba/features/assemble.py` (lines 20-60 and 95-150),
`Back-End/nba/api/bundle.py` (lines 100-300 and 360-395), `Back-End/nba/train/run_training.py`
(lines 30-170 and 244-262), `Back-End/nba/train/train.py` (lines 60-85),
`Back-End/nba/bundle_format.py` (the non-finite encoding and the atomic writer),
`Back-End/scripts/data_manifest.py` (the module contract and the write path),
`Back-End/nba/evaluate/backtest.py` (`align_segment`, `team_identity`),
`Back-End/nba/experiments/inputs.py` and `harness.py` (the join guards),
`Back-End/nba/replay/reconstruct.py` (`redirect_interim`),
`Back-End/api/app.py` (the health and track-record routes),
`Back-End/tests/test_spine_math.py`, `test_data_manifest.py`, `test_track_record.py`,
`test_bundle_format.py` (the skip gates and the guard test),
`test_serving_parity_golden.py`, `test_docs_truth.py`,
`Front-End/src/components/TrackRecordPanel.js`,
`START_HERE.md`, `README.md`, `Back-End/README.md`, `docs/DATA-PROVENANCE.md`,
`docs/REBUILD_NOTES.md` (data sections), `docs/PROJECT_STRUCTURE.md`,
`docs/COMPREHENSIVE_MODEL_APPROACH.md`.

Ran, all read-only: the backend suite, `532 passed, 5 skipped in 361.14s`, 537 collected;
`git diff --stat 4be4a16..e7412c2` per file; a streaming SHA-256 and `stat` over the three
input CSVs; a chunked two-column pass over all 1,639,236 rows of `PlayerStatistics.csv` to
re-measure the minutes encoding by season; a read of `data/interim/team_games.pkl` to measure
pace, ortg, `dt` nulls, the `net_rtg` identity and the game-class histogram; a read of all
four `artifacts/*/metadata.json`, `track_record.json` and `probability_intervals.json`; and
`build_training_frame` plus `matrix_from_frame` to count the rows the design matrix drops.
I verified the `stage_delta` path facts against the project's own `nba.paths` without writing
anything.

Deliberately not covered: Elo arithmetic, the training protocol, calibration, the sweep's
statistics, the API surface beyond where data facts surface in it, and the front end beyond
one component. I did not run `refresh_state.py` in any mode, did not stage a delta, did not
retrain, and did not run the front-end suite. Every claim about the delta path is read from
code or reproduced on the real files, and is labelled as such.

## Strengths

### The possession fix is the best regression guard in the repository
- Where: `Back-End/nba/features/spine.py:176-213`, `Back-End/tests/test_spine_math.py:94-211`
- What and why: two guards, chosen for complementary reasons. The antisymmetry check is a
  pure identity: a team-game's net rating must be exactly the negation of its opponent's,
  because both are divided by the same pace, so it needs no external reference and cannot
  drift with the era. I measured the worst within-game absolute sum at 0.0 across 49,524
  games. The band check then imports its numbers from NBA history, and the comment at
  `:189-203` says why that matters: "Bands come from NBA history, not from this dataset, so a
  formula error cannot define its own normal." That sentence is the whole lesson of the round 1
  defect, written down where the next person will read it. `test_spine_math.py:94` then
  asserts the *old* substitution gives a materially different answer, which pins the fix
  rather than just the current behaviour.

### The provenance record is verifiable, and I verified it
- Where: `docs/DATA-PROVENANCE.md:23-45`, `:109-130`
- What and why: three SHA-256 values, three row counts, three date ranges, and the game-class
  histogram, with an explicit statement at `:37-41` of why they are in the repository at all
  ("`Back-End/reports/` is gitignored, so a manifest written there is not part of the
  repository"). I re-hashed all three files: `45941d4c...`, `ab888298...` and `a531c6b3...`
  match to the last digit, and the sizes match at 10,018,355, 34,210,103 and 318,546,157
  bytes. Section 3 then separates what is known from what is not, item by item, and says the
  origin is unestablished rather than guessing at it. For a data-integrity lens this is the
  single most useful document in the project.

### The read-only guarantee held through four batches and a full rebuild
- Where: `Back-End/data/raw/` modification times, `Back-End/data/interim/` modification times
- What and why: every file under `data/raw` still carries a 2026-09-08 12:05 mtime, while all
  seven interim artifacts carry 2026-11-18 11:24. Nineteen agents, a full feature rebuild and
  a refit happened between those two timestamps and not one byte of the originals moved. That
  is the claim at `START_HERE.md:120` being true in practice, which matters more than whether
  a test enforces it.

### The backtest attribution raises rather than guessing
- Where: `Back-End/nba/evaluate/backtest.py:48-62`
- What and why: `align_segment` re-derives the walk-forward row index and then refuses to
  return a record unless the recovered rows reproduce the scored outcome vector exactly, with
  two distinct `AlignmentError` messages naming which invariant broke. A per-game record that
  silently attributes a probability to the wrong game is the worst failure this artifact can
  have, and this is the right guard for it. `team_identity:135-150` then falls back to the
  team id rather than guessing a name for a franchise the current serving state does not know.

### The refused probability interval records why it was refused, including the test it passed
- Where: `Back-End/artifacts/20261118T162425Z_c08071d/probability_intervals.json`
- What and why: measured leave-one-season-out coverage 0.8571 against a 0.95 nominal over 28
  bucket-season pairs, `decision: "neither"`, `render_interval_in_ui: false`. The part that
  earns a mention in this section is that the artifact also records the weaker per-bucket rule
  the construction *did* pass, 7 of 7 buckets, together with a note that says "3 of 4 is a 0.75
  bar, not a 0.95 one. A construction can pass this rule in every bucket and still cover well
  under its nominal level overall, which is what happened here, so this is recorded and is not
  the gate." Recording the favourable measurement next to a statement of why it does not count
  is unusual and correct.

### The data manifest's two hard rules are enforced in code, not asserted in a comment
- Where: `Back-End/scripts/data_manifest.py:12-24`, `tests/test_data_manifest.py:541`,
  `:569-583`
- What and why: read-only over the scanned roots, and every output through `assert_writable`
  into a directory outside the preserved tree, with a test that greps the module's own source
  so a third writer cannot be added without the guard, and another that checks a refusal
  leaves no file behind. It also carries two row counts and records which one it used, because
  a quote-correct parser count and a raw newline tally answer different questions.

## Urgent (fix now)

### 1. The shipped track record carries no tier table and no biggest misses, which three documents promise
- Where: `Back-End/artifacts/20261118T162425Z_c08071d/track_record.json`, against
  `START_HERE.md:83`, `README.md:12`, `README.md:96`, `docs/PROJECT_STRUCTURE.md:131`; test
  gap at `Back-End/tests/test_track_record.py:454-472`
- What and why: both segments of the shipped artifact report `source: "reliability_tables"`,
  and inside each one `by_tier.available` is `false` with `bands: []` and `tiers: []`,
  `biggest_misses.available` is `false` with `items: []`, and `games.included` is `false` with
  no rows. The recorded reason is accurate and honest: "this segment was rebuilt from the
  aggregates in metrics.json, which hold no per-game probability, outcome, team or date; run
  `python -m nba.train.run_training` to emit the per-game record". So the artifact is a
  faithful reconstruction of what was available, which is to its credit. The problem is what
  the project says it contains. `START_HERE.md:83` promises "the backtest record by strength
  label including its biggest misses". `README.md:96` documents `/api/track-record` as serving
  "accuracy by strength label, and the biggest misses". `TrackRecordPanel.js` says in its own
  docstring that "The tier table is the part people came for", and guards on
  `record.tiers.length > 0` at `:134`, so on the shipped build that whole section renders as
  nothing. The reason this is urgent rather than a should-fix is the test: the only integration
  check on the shipped artifact, `test_track_record.py:454-472`, accepts
  `seg["source"] in ("per_game", "reliability_tables")` and asserts nothing about `by_tier` or
  `biggest_misses`, so CI is green on a build that cannot support three documented claims.
  `test_docs_truth.py` checks nine doc claims against `metrics.json` and none against the
  backtest artifacts.
- Fix: re-run `python -m nba.train.run_training` so `_write_backtest_artifacts` receives the
  per-game `scored` sequence it is written for, which produces `source: "per_game"` and fills
  all three sections. Then extend `test_track_record.py:454` to assert that the shipped
  holdout segment has `by_tier["available"] is True` with a non-empty `tiers`, or, if a
  reconstructed artifact is meant to be shippable, soften the three documents to say the tier
  table and the misses are present only when the build emitted a per-game record, and have
  `test_docs_truth.py` check whichever of the two is chosen.

## Should fix

### 1. Nothing counts the rows the design matrix silently drops, and that is what makes the delta NaN path silent
- Where: `Back-End/nba/features/assemble.py:141-150`,
  `Back-End/nba/train/train.py:67-69`, `Back-End/nba/train/run_training.py:247-248`
- What and why: `matrix_from_frame` catches `FeatureUnavailable` per row and clears a bit in
  a `keep` mask. Both callers then do `d = df.loc[keep]` and never report, log or assert the
  difference. I measured it: on the current frame, `len(df)` is 49,524, `keep.sum()` is
  49,524, dropped 0, and the holdout seasons contribute exactly 4,913 regular-season games,
  all kept, which matches the published n. So the gap is latent today, and that is precisely
  why it is cheap to close. It matters because it is the silent half of finding 6 above: a
  delta missing a column NaN-fills its rows at `readers.py:72`,
  `build_matchup_vector:50-52` raises `FeatureUnavailable` on the resulting NaN in a REQUIRED
  feature, and the affected games then vanish from training and from the holdout count with
  no message anywhere. The same path also swallows a genuine programming error, because
  `build_matchup_vector:44-45` converts any `TypeError`, `ValueError` or `AttributeError`
  raised inside a feature function into a NaN.
- Fix: in both callers, print `len(df) - int(keep.sum())` next to the existing `train n=`
  line, and add `assert keep.all()` with the dropped count in the message, behind a flag that
  defaults to on, since the measured value is 0. Cheaper and louder than any delta validation,
  and it makes the still-open ingress findings fail noisily instead of quietly.

### 2. The served model records nothing about its inputs, because the fingerprint shipped after the refit
- Where: `Back-End/artifacts/*/metadata.json` (all four),
  `Back-End/nba/api/bundle.py:220-224`, `Back-End/nba/train/run_training.py:83-146`
- What and why: `data_fingerprint` is null in every build in the tree, including
  `20261118T162425Z_c08071d`, which `artifacts/CURRENT` names and the API serves. The reason
  is ordering: the refit landed in `881b498` and the fingerprint in `84cb35c`, three commits
  later, and nothing re-ran training afterwards. `check_data_fingerprint` returns an empty
  list for a payload-free bundle, documented at `bundle.py:220-224` as deliberate
  back-compatibility. The effect is that the whole mechanism, 64 lines of writer, 90 of reader
  and 362 of test (`tests/test_data_fingerprint.py`), has no live subject: the model being
  served today cannot tell you whether `data/raw` is the data it was trained on. The only
  durable answer to that question in the repository is the hand-written table at
  `docs/DATA-PROVENANCE.md:31-35`.
- Fix: one training run. The same run fixes Urgent 1. Then add an assertion to
  `test_docs_truth.py` or `test_data_fingerprint.py` that the build named by
  `artifacts/CURRENT` carries a `data_fingerprint` whose schema the loader knows, so a future
  bundle cannot ship without one.

### 3. The data drift warning goes to a console line nobody is reading
- Where: `Back-End/nba/api/bundle.py:380-383`, against the `/api/health` body in
  `Back-End/api/app.py`
- What and why: `BundleHolder.__init__` computes `self.data_warnings` and prints each one as
  `"WARNING: " + line` at startup. Grepping `Back-End/api/app.py` for `data_warnings` returns
  nothing, so the sentences never reach `/api/health`, `/api/model` or any response. The
  health endpoint was deliberately rebuilt this round to prove a real prediction completed,
  and it reports `build_id`, `state_as_of` and `state_age_days`, so it is already the place an
  operator looks for exactly this class of fact. A warning that only exists in the scrollback
  of a terminal that was closed is not a monitoring signal.
- Fix: add `"data_inputs": {"fingerprinted": bool(b.data_fingerprint), "warnings":
  b.data_warnings}` to the `/api/health` body, keeping it out of `status` for the same reason
  `state_age_days` is kept out: input drift is a property of the data, not a claim about
  whether the model can answer. Extend `tests/test_health_contract.py` to pin the key.

### 4. The only reference copy of the input fingerprint lives in a gitignored directory
- Where: `Back-End/scripts/data_manifest.py:119-120`, `.gitignore:30`
- What and why: `DEFAULT_OUT` and `BASELINE_OUT` are both under `paths.REPORTS`, and
  `.gitignore:30` excludes `Back-End/reports/`. The module docstring at `:40-45` describes
  `--save-baseline` as storing "the current state as the reference copy, once, deliberately",
  and `--compare` as answering "did anything change since that reference copy". But no
  baseline exists on disk today (the directory holds only two replay reports, three legacy
  CSVs, a PNG and a quality report), and if one is written it is one `git clean` away from
  gone, with nothing tracked to notice. `docs/DATA-PROVENANCE.md:37-41` is clearly aware of
  this and works around it by pasting three hashes into prose, which is the right instinct and
  the wrong mechanism: a hand-maintained markdown table will drift the first time the snapshot
  is replaced.
- Fix: write the baseline to a tracked location, for example
  `Back-End/config/data_baseline.json`, or keep it in `reports/` and have `--save-baseline`
  also emit a small tracked file holding just the per-file size, row count and SHA-256. Then
  have a test compare the three hashes in `docs/DATA-PROVENANCE.md` against that file, so the
  document cannot go stale silently.

### 5. The delta findings from round 1, unchanged
- Where: `Back-End/nba/ingest/readers.py:62-77`, `Back-End/scripts/refresh_state.py:67-76`
- What and why: findings 3, 4, 6, 17 and 20 above, all open, all in two files that were not
  edited this round. They are grouped here rather than repeated because their severity is
  unchanged from the round 1 skeptic's assessment: should-fix, latent, no live blast radius
  while `data/updates/delta/` is empty and no fetcher exists. What has changed is the
  surrounding cost. In round 1 a bad delta would have corrupted a spine and a model. It would
  now also silently alter the track record, the reliability curve, the backtest tier table,
  the replay harness baseline and the sweep's input frames, because all five are built from
  the same unvalidated ingress, and only one of them (`align_segment`) would notice.
- Fix: as round 1, in this order, cheapest first: explicit `usecols` on the delta read; the
  `keep.all()` assertion from Should fix 1; build-name validation and a refusal instead of
  `shutil.rmtree` in `stage_delta`; `tests/test_readers.py`; then a composing overlay and
  `validate_delta`.

## Nice to fix

### A command the docs tell you not to run is still printed under a heading that says Step 1
- Where: `docs/COMPREHENSIVE_MODEL_APPROACH.md:160-167`, against the banner at `:1-25`
- What and why: the banner is excellent and says "Do not follow the instructions in it".
  Twelve screens down, under "## Usage" and "### Step 1: Run Feature Engineering", the
  document still prints `py data_pipeline/comprehensive_feature_engineering.py`, which
  overwrites `data/engineered_features.csv` without calling `assert_writable`. A reader who
  arrives from a search or a deep link sees the command and not the banner.
- Fix: replace the command blocks in "Usage" and below with a one-line pointer back to the
  banner, keeping the surrounding prose as the historical record it is meant to be.

### START_HERE still claims a test enforces the read-only guard
- Where: `START_HERE.md:120-121`, `START_HERE.md:137`
- What and why: "`nba/paths.py::assert_writable` raises on any attempt, and a test enforces
  it." The predicate is sound and the tests that exist are good, but they are
  `tests/test_ids.py:58-66` (the predicate in isolation),
  `tests/test_bundle_format.py:976-982` (two bundle writers) and
  `tests/test_data_manifest.py:569-583` (one script). None scans the tree, and five unguarded
  `to_csv` sites remain. Line 137's "the ONLY module that reads data/raw or data/processed" is
  the regression described in R1.
- Fix: either write the repo-wide AST test and keep both sentences, or narrow them to "a test
  enforces the predicate, and the maintained `nba` package calls it before every write; the
  legacy scripts under `data_pipeline/` do not, which is why the docs say not to run them".

### `winner` and `gameType` are still in the allowlist the config forbids
- Where: `Back-End/nba/ingest/readers.py:23-27`, `Back-End/nba/config.py:7`
- What and why: unchanged from round 1. `gameType` is the column `config.py:7` says to never
  use, and `winner` is fabricated on the two zero-score games that
  `tests/test_ids.py:114-119` pins by id. An allowlist whose stated job is keeping trap
  columns out should not admit the two named traps.
- Fix: drop both from `GAMES_COLS` with a one-line comment each saying why.

### rest.py still spells the rest constants inline, and config.py says so
- Where: `Back-End/nba/features/rest.py:32-35`, `Back-End/nba/config.py:70-84`
- What and why: `config.py:74-76` carries an explicit FOLLOW-UP note that `rest.py` still
  spells the same three numbers out inline and should be pointed at `REST_CLIP_LO`,
  `REST_CLIP_HI` and `B2B_MAX_GAP_DAYS`. It is right: `rest.py:32` is
  `clip(lower=0, upper=6)` and `:35` is a comparison against 1, while
  `state_store.derive_rest` derives the serving side. The honesty of the note is why this is
  only a nice-to-fix, and `tests/test_serving_state.py` pins the two sides together. Two
  copies of a number in two files is still the shape that drifts. Worth recording that the
  calendar-day b2b rule itself is safe with respect to the 46 offset-bearing rows, because
  `ids.parse_dt:42` truncates to 19 characters and keeps every game on its local wall clock,
  and `rest.py:27` normalises that before diffing.
- Fix: point `rest.py:32` and `:35` at the three constants, which costs three characters each.

### Two guards use global module mutation to redirect where data is read from
- Where: `Back-End/nba/replay/reconstruct.py:112-136`,
  `Back-End/nba/experiments/inputs.py:248-256`
- What and why: `redirect_interim` rebinds ten module attributes including
  `state_store.ELO_STATE` and restores them in a `finally`, and `pace_form` does the same to
  `team_form.EXPANDING_COLS`. Both are correct, both document why, and both are read-only.
  Neither is thread-safe, and `state_store` is imported by the serving path. Nothing in
  `api/app.py` imports `nba.replay`, so there is no live exposure, but a future in-process
  replay endpoint would silently change what the request thread next reads.
- Fix: a comment on each saying "single-process CLI only; not safe inside the Flask worker",
  or pass the root as an argument where the call graph allows it.

### frame_with_rotation and frame_with_pace lack the check their sibling has
See R3 above. The fix is four lines copied from `inputs.py:85-89`.

## New things to add

### A keep audit line in every pass that builds a design matrix
The one-line version is in Should fix 1. The fuller version is worth having: have
`matrix_from_frame` return, alongside `keep`, a `Counter` of the `FeatureUnavailable` reasons
it caught, keyed by feature name, and print the top few. That turns "4 rows dropped" into
"4 rows dropped, all on `D_std_net`", which is the difference between knowing something is
wrong and knowing where.

### A team-key and relocation section in the data manifest
`docs/DATA-PROVENANCE.md` records per-file counts and date ranges. The facts round 1 measured
that are not recorded anywhere are the ones a refresh is most likely to break: 34 distinct
`teamId` values in `TeamStatistics.csv`, 15 of which carry more than one
`UPPER(city)|UPPER(name)` key across history, zero keys mapping to more than one `teamId`, and
the player-side key set exactly equal to the team-side key set. Add those four numbers to the
manifest payload and to `--compare`, so a delta that introduces a new spelling of a team's
city is a diff line rather than a quiet drop of that team's player rows through the inner
merge at `player_index.py:59`.

### Historical team names in the backtest record, instead of today's
`backtest.team_identity` labels every game in both segments from the current serving state,
so a franchise that has since been renamed is shown under its modern name. In the validation
segment (seasons 2013 to 2020) that affects Charlotte's 2013 games, which were the Bobcats and
will render as Hornets. The spine already carries the correct historical `teamCity` and
`teamName` per game and `align_segment` discards them in favour of the id lookup. I cannot
demonstrate the effect on the shipped artifact because its per-game rows are empty (Urgent 1),
so this is read from the code. Fix: take the name from the segment's own spine rows and keep
`team_identity` only for the three-letter code.

### A floor under the artifacts, not just under the test count
`tests/test_suite_honesty.py` enforces a minimum number of executed tests and a loud skip
report, which is genuinely good and handled the five permanently skipped pickle tests
honestly: `tests/test_serving_parity_golden.py:1-26` explains the trade in full and replaces
the lost guarantee with a stored fixture of expected probabilities rather than with
executable code. The same idea applied to artifacts would have caught Urgent 1: a test that
walks `artifacts/CURRENT` and fails if any `available` flag in `track_record.json` is
`false`, with an explicit allowlist for the ones that are legitimately unavailable, so an
empty section is a decision rather than an accident.

## Notes for the next review

Checkable claims I measured this round, so the next one can verify rather than re-derive:

1. Possessions, fixed and confirmed. `data/interim/team_games.pkl`: 99,048 team-games across
   49,524 games, seasons 1985 to 2025, max `dt` 2025-12-07 15:00. Regular-season games from
   2015 on: mean pace 99.810, mean ortg 110.682, mean drtg 110.682. League mean `net_rtg` over
   all rows 0.000000. Worst within-game absolute sum of `net_rtg` 0.0. Zero nulls in `poss`,
   `pace`, `ORBpct` and `dt`. Game class histogram in the spine `{"2": 92696, "4": 6286,
   "5": 62, "6": 4}`, preseason correctly absent.
2. `scaler_scale["D_std_net"]` is 7.390177171273218 in `20261118T162425Z_c08071d` against
   8.454336128159193 in all three September builds. The possession fix reached the shipped
   weights.
3. Input identity. `Games.csv` 10,018,355 bytes, sha256 `45941d4c87303e9f...`;
   `TeamStatistics.csv` 34,210,103 bytes, `ab888298c417c517...`; `PlayerStatistics.csv`
   318,546,157 bytes, `a531c6b3a26df173...`. All three match `docs/DATA-PROVENANCE.md:31-35`
   exactly. All three still carry a 2026-09-08 12:05 mtime.
4. Minutes encoding, unchanged and still mis-documented. Fractional share of non-null
   `numMinutes`: 0.0000 in 2019, 2020, 2021, 2022 and 2023; 0.9726 in 2024 (n=30,092);
   0.9786 in 2025 (n=9,808). Zero non-integer values in the 1,346,319 non-null rows before
   2021. For 2021 and later: 38,865 of 129,369 fractional, which is 0.30042 and is the figure
   `REBUILD_NOTES.md:141` reports as a per-season property. Exactly 3 negative and 9
   above-seventy raw values in all 1,475,688 non-null rows.
5. Design matrix. `build_training_frame()` returns 49,524 rows; `matrix_from_frame` keeps
   49,524 and drops 0. Holdout-season regular-season games in the frame: 4,913, all kept,
   matching the published n exactly. So an assertion on `keep.all()` is free to add today.
6. `stage_delta` facts, re-verified against `nba.paths`: `Path(".").name` is `''`,
   `Path("..").name` is `'..'`, `paths.DELTA / '' == paths.DELTA` is True,
   `paths.is_protected(paths.DELTA)` is False, `paths.assert_writable(paths.DELTA)` returns,
   and `(paths.DELTA / '..').resolve()` is `Back-End/data/updates`.
7. Artifacts. `data_fingerprint` is null in all four `artifacts/*/metadata.json`.
   `track_record.json` holdout segment: `source: "reliability_tables"`, n 4,913,
   `by_tier.available` false, `biggest_misses.available` false, `games.included` false.
   Validation segment: n 9,519, same three flags false.
   `probability_intervals.json`: `decision "neither"`, measured coverage 0.8571 against 0.95
   nominal over 28 pairs, `ship_band_on_estimate` false.
8. Test coverage. 537 collected, 532 executed and passed, 5 skipped at 0.9 percent, 361 s.
   Zero tests reference `_apply_delta`, `stage_delta` or `refresh_state`. The five skips are
   the pickle-parity tests, documented and replaced by
   `tests/fixtures/serving_parity_golden.json`.
9. Tracked files. No pickle is tracked anywhere in the repository.
   `git ls-files Back-End/data` returns only `Back-End/data/interim/elo_state.json`, whose
   content is byte-identical to HEAD after the 2026-11-18 rebuild.
   `git ls-files Back-End/artifacts` lists `model.json` and `team_state.json` for every build
   from `20260908T201405Z_53ec040` on.

Files that did not change at all between 4be4a16 and e7412c2, and therefore hold every open
finding in this report: `Back-End/nba/ingest/readers.py`, `Back-End/scripts/refresh_state.py`,
`Back-End/nba/features/player_index.py`, `Back-End/nba/ids.py`, `Back-End/nba/paths.py`,
`Back-End/tests/test_ids.py`.

Things I did not do, for the round after this one: I never ran `refresh_state.py` in any mode,
never staged a delta, never retrained, and did not run the front-end suite. If someone re-runs
training to fix Urgent 1 and Should fix 2 at once, the next reviewer should check three things
on the resulting bundle: that `metadata.json` carries a `data_fingerprint` whose three
recorded SHA-256 values match `docs/DATA-PROVENANCE.md`, that `track_record.json` reports
`source: "per_game"` with a populated `by_tier` in both segments, and that the holdout n is
still exactly 4,913.

## Independent verification

An independent skeptic re-opened every cited file and line, re-ran the relevant tests, and
read `git show 4be4a16:` for anything called a regression. Four claims were examined with the
goal of breaking them.

### Claim 1: the shipped track record carries no tier table and no biggest misses
**Verdict: Confirmed. Corrected severity: should fix, not urgent.**

Every citation is exact and every fact reproduces. Loading
`Back-End/artifacts/20261118T162425Z_c08071d/track_record.json` gives two segments, both with
`source: "reliability_tables"`, both with `by_tier.available` false, `bands: []`, `tiers: []`,
`biggest_misses.available` false, `items: []`, `games.included` false, `rows: []`, and the
quoted reason string verbatim. The doc lines are where the claim says: `START_HERE.md:83`
("the backtest record by strength label including its biggest misses"), `README.md:12`,
`README.md:96` ("accuracy by strength label, and the biggest misses"),
`docs/PROJECT_STRUCTURE.md:131`. `TrackRecordPanel.js:44` carries the "part people came for"
sentence and `:134` is the `record.tiers.length > 0` guard, with a second at `:178` for the
misses. The test is at `test_track_record.py:454`, it accepts
`seg["source"] in ("per_game", "reliability_tables")`, and I ran it: 1 passed, 0 skipped, so
it executes in CI rather than skipping. `track_record.json` is tracked in git
(`git ls-files Back-End/artifacts`), so CI really does see this artifact.
`test_docs_truth.py` has nine test functions and every one reads `metrics.json` or
`metadata.json`; none reads a backtest artifact.

Two things I found that the claim understates, and one that argues the severity down.

Understated: `/api/track-record` answers `available: true, state: "present"` for this
artifact. `_artifact_response` at `Back-End/api/app.py:1867-1868` sets `available` on whether
the file parsed, not on whether its sections are populated, so the escape hatch
`README.md:98-100` describes ("return `available: false` rather than an error") does not cover
this case. The route reports the documented content as present. Also, the whole panel does not
hide: `TrackRecordPanel` renders the disclosure alert and the Games, Accuracy, Log loss, Brier
and Calibration gap tiles, then silently omits the two sections, with no trace of the
artifact's own `reason` string reaching the reader.

Argues the severity down: the degraded shape is the documented output of a deliberate
reconstruction path, not an accident. `Back-End/nba/evaluate/__main__.py:1-15` is the module
docstring for `python -m nba.evaluate`, which exists "for a build that was trained before this
package existed", and which "works from that build's own `metrics.json`, so it needs no data
files and refits nothing, and it labels what it produces `source: "reliability_tables"`
because that is all it had". That is exactly what shipped, and the batch ordering explains it:
the refit landed in batch 2, the artifact package in batch 3.

The recommended fix is also less available than the claim implies, which matters more than the
severity label. `run_training.py:356-358` builds `scored` with the holdout tuple only
`if hold`. A rerun that does not open the holdout emits a per-game **validation** segment and
no holdout segment at all, so the holdout record would be lost rather than filled, and a rerun
that does open it reopens the holdout the project opened once on purpose. The artifact's own
reason string, which names that command, is therefore slightly misleading on the holdout half.
That leaves the claim's second option, softening the four documents and pinning whichever
contract is chosen in `test_track_record.py` and `test_docs_truth.py`, as the resolution the
project can actually take without spending its holdout. No wrong number reaches a reader and
nothing in the data layer is incorrect, so this is a documented promise that is not kept, with
a test gap behind it: should fix.

### Claim 2: the single-ingress claim now has three more counterexamples
**Verdict: Partly. Corrected severity: nice to fix, and not a regression.**

The sentence is real and it is still false, but three of the four cited sites do not support
the claim as written.

`Back-End/nba/api/bundle.py:160-161` is the `FINGERPRINT_ROOTS` dict, a mapping of names onto
`paths.RAW` and `paths.PROCESSED`. It is not a read. `bundle.py:178` says so in its own
docstring, "The cheap fingerprint fields for one file. One `stat()`, no read", and `:179-180`
is a single `stat()` for `st_size` and `st_mtime`. `bundle.py:116-124` explains at length that
the hash is deliberately not recomputed at load. Naming a path constant is not reading a file,
so this is not a counterexample at all.

`Back-End/scripts/data_manifest.py:113-114` is likewise the `ROOTS` dict, two path constants.
The reads in that module are at `:225` (block-wise SHA-256), `:269` (the CSV header) and
`:336` (`pd.read_csv`).

`Back-End/nba/train/run_training.py:91` is `raw = Path(paths.RAW if raw_dir is None else
raw_dir)`, again a path expression. It does lead to a real content read, because
`run_training.py:106` calls `dm.file_record`, and `data_manifest.py:404-414` hashes the whole
file through `hash_and_scan`. So this is one genuine reader, by delegation to the module above.

The characterisation of `:336` is also wrong. `usecols=plan["read"]` comes from
`plan_columns` at `:285-310`, which intersects the file header with four module level
constants: `DATE_COLUMN_CANDIDATES`, `SEASON_COLUMN_CANDIDATES`, `CLASS_SOURCE_COLUMN` and
`VALUE_COUNT_COLUMNS` at `:83-106`. That is an allowlist. Header sniffing only decides which
allowlisted name a given file happens to spell, and the sole fallback is `wanted = [header[0]]`
at `:303-305`, one column, for a row count. Calling it "no column allowlist" and "precisely
the discipline `readers.py:5-7` exists to enforce" misreads that docstring, which says the
allowlist exists so that 2024 only detail columns do not "silently become 98%-null model
features". A provenance scan of at most five narrow columns cannot create a model feature.

The regression framing does not hold either. `git grep` at 4be4a16 shows
`Back-End/tests/test_ids.py:83`, `:106` and `:116` already calling
`pd.read_csv(paths.RAW / "Games.csv", ...)` outside `readers.py`, so the sentence was already
false in the same way, by three sites, at round 1. Net change: one new module that reads
`data/raw` read only for provenance, plus its one caller. Not four places, not three new
counterexamples, and not a widening that moved anything in the wrong direction.

Minor: the sentence is at `START_HERE.md:136`, not `:137`.

### Claim 3: two new derived artifacts ship degraded, and the only test accepts it
**Verdict: Refuted as stated. Corrected severity: not an issue as a separate finding; the
substance is Claim 1, at should fix.**

Three separate problems with this one.

It is not two artifacts. The second new artifact,
`Back-End/artifacts/20261118T162425Z_c08071d/probability_intervals.json`, ships complete: 7
populated buckets with `n`, `predicted_mean`, `observed_rate`, Wilson bounds, bias and per
season rates, plus `coverage` and a `verdict` with `measured_coverage: 0.8571`, `pairs: 28`
and `decision: "neither"`. This same report praises that artifact in its own Strengths
section, which contradicts counting it here.

It is not true that the test accepts both. `test_track_record.py:470-476` asserts
`report["buckets"]` is non-empty, `report["verdict"]["ship_band_on_estimate"] is False` and
`report["verdict"]["decision"] in ("bucket_coverage", "neither")`. A degraded intervals
artifact would fail that test. Only the track record half is unasserted.

It is not a regression, in any direction. At 4be4a16, `git show 4be4a16:START_HERE.md` and
`git show 4be4a16:README.md` contain no occurrence of "strength label", "biggest misses" or
"track-record", and `Front-End/src/components/TrackRecordPanel.js` does not exist in
`git ls-tree 4be4a16`. The artifact, the panel and all four doc promises arrived together in
the same batch. The project went from promising nothing and shipping nothing to promising
something and shipping most of it. That is a new feature that landed incomplete, which is a
gap, not a regression, and listing it under "## Regressions" as R2 overstates what changed
between the two commits.

The underlying defect is real and is already stated once, at Claim 1. It should be counted
once.

### Claim 4: the same games guard was written once and not applied to its two siblings
**Verdict: Partly. Corrected severity: nice to fix.**

The observation is accurate: `frame_with_elo` at `inputs.py:76-91` raises on any null after
its left merge, with the comment at `:78-81` as quoted, while `frame_with_rotation:207-224`
and `frame_with_pace:265-275` do the same left merge on `gameId` with no check. Confirmed by
reading all three.

The conclusion does not follow, for two independent reasons.

First, the proposed fix would break the sweep. "Copy the four-line `frame_with_elo` check into
both" asserts that no null survives the merge, and both of these frames legitimately carry
nulls in exactly those columns. `team_form.py:31-33` computes every `std_` column as
`s.shift(1).expanding(min_periods=3).mean()`, so the first three games of each team-season are
null by construction, and `std_pace` is produced by that same function under
`inputs.pace_form`. I measured `data/interim/team_form.pkl`: 3,531 nulls in every one of the
seven `std_` columns, out of 99,048 rows. `data/interim/rotation.pkl` has 892 nulls in
`talent`, `pm_weighted`, `avail_share`, `hhi` and `top5_share`. `elo.pkl` has none, because
every game gets a rating. So the asymmetry is principled rather than forgotten: `elo_home`
cannot be null unless the join failed, while a null in `h_std_pace` or `h_talent` is ordinary
correct data. The same four lines, pasted in, would raise `AssertionError` on the shipped
frame. A correct guard here has to separate a missing join partner from a legitimate null,
for example by checking `h_n_rot` and `a_n_rot`, which the source table carries with zero
nulls, or by comparing the merged key coverage. That is a different guard, not the same one.

Second, the hazard named ("silently shrink the scored set") is caught unconditionally, not
"only for a paired comparison". Every recorded sweep result passes through `_record` in
`Back-End/nba/experiments/sweeps.py:104`, whose first statement at `:105` is
`harness.assert_same_games(baseline, run)`. I checked all nineteen `out.append` sites in that
file: there is no path that records a run without `_record`, including the two controls at
`:134` and `:213`, which are documented as having to reproduce the baseline. So a rotation or
pace coverage gap in any of the 45 configurations is fatal at record time. For rotation it is
also caught directly by a test: `Back-End/tests/test_experiments.py:412-422` rebuilds the
frame through `frame_with_rotation` at the shipped constants and asserts, per column and per
side, `int(np.isnan(a).sum()) == int(np.isnan(b).sum())` with the message "null count changed
on rebuild". And for `frame_with_pace` the practical blast radius is narrower again, because
the pace columns enter only the interaction candidates, so a null in them is inert under
`default_spec`.

What survives is the diagnostic point: if a coverage gap ever happened, the error would say
"scored different numbers of games" rather than naming the column. That is worth a clearer
message, not a guard. Nice to fix.
