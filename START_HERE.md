# NBA Game Predictor: Start Here

Predicts NBA game outcomes from player-level data, and **shows its reasoning**.

<!-- docs-truth: metrics-begin holdout log_loss ece -->
Measured walk-forward on 4,913 games from the holdout seasons 2021 to 2024, which
were opened once: **65.7% accuracy** (95 percent interval 64.4% to 67.1%),
**0.6176 log loss** (standard error 0.0104), and a pooled calibration error of
**0.0129**, against an always-pick-the-home-team baseline of 55.3% and the raw Elo
formula at 64.8%. Recomputed one season at a time, that calibration error runs from
0.0159 to 0.0474 with a mean of 0.0301, and the per-season figure is the one a reader
of a single season faces.
<!-- docs-truth: metrics-end -->

Those figures come from build `20261119T003555Z_specc08071dc`
(`Back-End/artifacts/20261119T003555Z_specc08071dc/metrics.json`), as of 2026-11-19. The
shipped weights are then refitted on seasons 2000 to 2024 before deployment, so the
numbers describe the recipe measured out of sample, not that final fit. This build is
slightly less accurate than the one it replaced and the drop is real rather than noise:
by the project's own paired-by-season test accuracy fell 0.00345 (SE 0.00063, t = -5.50)
in all four holdout seasons, about 17 calls out of 4,913, which moves the headline from
66.1% to 65.7%. Every probability-quality measure is inside the noise, including the log
loss delta of +0.00030 (SE 0.00032) and the ECE delta of -0.00150 (SE 0.00136). It
shipped on a correctness argument rather than an accuracy one: the player plus-minus
channel had been substantially re-measuring team strength that Elo already carried. Full
table and the whole argument in [README.md](README.md) and `docs/HOLDOUT-LEDGER.md`,
checked against the bundle by `Back-End/tests/test_docs_truth.py`.

---

## Quick start

Both servers must run at once. **PowerShell 5.1 has no `&&`, so chain with `;`.**

**1. Backend** (port 5000):

```powershell
cd "C:\Users\luke\CodingProjects\NBAGamePredictor\Back-End"; .\.venv\Scripts\python.exe api\app.py
```

**2. Frontend** (port 3000), in a second terminal:

```powershell
cd "C:\Users\luke\CodingProjects\NBAGamePredictor\Front-End"; npm start
```

Then pick a home and away team. That is it, provided a trained bundle is present under
`Back-End/artifacts/`.

**A fresh clone does have one.** Each build directory carries a pickle-free text bundle,
`model.json` and `team_state.json`, both checksummed and both tracked in git alongside
`feature_spec.json`, `metrics.json`, `metadata.json` and the `CURRENT` pointer. The
loader prefers that format and executes no pickle to read it;
`python -m nba.bundle_format check` verifies a bundle without starting the API.

Retraining is the part that needs what git does not carry: the large files under
`Back-End/data/`, which arrive outside it.

---

## What it actually does

Team strength comes from the **players**, not just the team record:

- Every player carries a shrunk career **Game Score per 36 minutes**, computed
  strictly from games before tipoff.
- Each player is weighted by **projected minutes × recent participation**, rolled
  over his team's last 5 games. A player who has been missing games is
  automatically down-weighted.
- Those weights produce team **talent**, **availability**, **rotation depth** and
  **minutes concentration**, which feed the model alongside Elo, rest and
  season-to-date efficiency.

The player layer is the single largest legitimate gain in the model: worth about a
full accuracy point and 0.0081 log loss over Elo-plus-rest on the validation seasons
2013 to 2020, paired SE 0.0012, so roughly 7 sigma
([docs/REBUILD_NOTES.md](docs/REBUILD_NOTES.md), measured during the rebuild and not
re-measured since).

The verdict card carries the two probabilities, both teams' records, the date the
prediction is for, how old the team data is, the distance from the always-home baseline,
and what happened in the past games the model put in the same range. Marking players out
is capped at four a side, because past that the line-up stops resembling anything the
model was fitted on. The matchup and the what-if line-up are in the URL, so a prediction
can be linked, and *Copy summary as text* produces a paste-able block with the caveats
attached.

Below it are three tabs:

- **Why**: every factor's exact contribution in log-odds on a fixed scale, with a
  plain-English sentence, a table view, and a mandatory *case against* the pick.
- **Players**: who drives each team's rating, and a checkbox to mark a player
  **out** and watch the prediction move.
- **How reliable?**: the measured accuracy and calibration, a calibration curve over the
  holdout games, the backtest record as the shipped bundle carries it, and an explicit
  list of what the model cannot see. That includes the breakdown by strength label, so
  "Strong" can be checked against how often Strong was right, and the list of the games it
  got most wrong. Both come from the 4,913 per-game holdout predictions the promoted bundle
  persists. A bundle without that record still ships both tables marked unavailable with a
  reason, and the tab prints the reason where the table would be.

It follows the system light or dark setting, and every colour in it is checked against the
surface it is drawn on by a test rather than by eye.

---

## Retraining and rebuilding

```powershell
cd "C:\Users\luke\CodingProjects\NBAGamePredictor\Back-End"
.\.venv\Scripts\python.exe scripts\refresh_state.py --rebuild --train
```

Or one stage at a time:

```powershell
.\.venv\Scripts\python.exe -m nba.features.spine
.\.venv\Scripts\python.exe -m nba.features.elo
.\.venv\Scripts\python.exe -m nba.features.rest
.\.venv\Scripts\python.exe -m nba.features.player_index
.\.venv\Scripts\python.exe -m nba.features.rotation
.\.venv\Scripts\python.exe -m nba.features.team_form
.\.venv\Scripts\python.exe -m nba.train.run_training
```

Tests:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\ -q
```

---

## Your data is read-only

`Back-End/data/raw/` and `Back-End/data/processed/` are **never written to**.
`nba/paths.py::assert_writable` raises on any attempt, and a test enforces it.
Derived artifacts go to `data/interim/` and `artifacts/`. New games would arrive
as an overlay in `data/updates/delta/`, leaving the originals as the base layer.

---

## Layout

```
Back-End/
  nba/
    ids.py            gameId decoding (season + game class), safe date parsing
    paths.py          canonical paths + the read-only guard
    config.py         the training-layer constants, with why each has its value
                      (the serving layer still keeps some literals of its own)
    ingest/readers.py the ONLY module that reads data/raw or data/processed
    features/
      spine.py        team-game rows + four factors
      elo.py          Elo ratings (the backbone)
      rest.py         rest days, back-to-backs, schedule density
      player_index.py per-player leak-free career ratings
      rotation.py     minutes-weighted team strength  <- the core of the model
      team_form.py    season-to-date efficiency
      spec.py         the feature specification
      assemble.py     build_matchup_vector, the ONE builder
      state_store.py  precomputed serving state
    train/            walk-forward training, Platt calibration, leakage checks
    explain/          exact additive contributions + sentence templates
    evaluate/         the backtest record and the probability-interval report
                      (track_record.py, intervals.py, tiers.py, binning.py,
                      backtest.py, wilson.py, artifacts.py), 2,036 lines
    replay/           replays the old pipeline against the new one, with a guard
                      that refuses to touch the holdout, 2,149 lines
    experiments/      the four pre-registered sweeps and their paired statistics,
                      validation block only, 1,631 lines
    bundle_format.py  the checksummed, pickle-free text bundle
    api/              artifact bundle loading
  api/app.py          Flask API
  tests/              pytest suite, 43 modules: leakage, train/serve parity, the
                      API contract, the record artifacts, the sweep harness, and
                      docs truth
  scripts/refresh_state.py   incremental-update seam
  scripts/data_manifest.py   hashes every input file, read only
```

Those three subpackages are 5,781 of the package's 17,161 lines, about a third, and
they are where the backtest record, the probability-interval report and the hyperparameter
sweeps live.
`docs/PROJECT_STRUCTURE.md` lists them file by file, and
`Back-End/tests/test_docs_truth.py` checks that listing against the tree.

Design notes and the full measured record: [docs/REBUILD_NOTES.md](docs/REBUILD_NOTES.md)
and [docs/ARCHITECTURE_PLAN.md](docs/ARCHITECTURE_PLAN.md).

---

## Honest limits

- **No injury feed exists in this dataset.** Availability is *projected* from
  each player's participation in his team's last 5 games. Mark players out
  manually to model a known absence.
- **True chemistry is not computable here.** There is no stint, lineup or on/off
  data in any file, so five-man lineup ratings and on/off differentials are
  impossible at any cost. Rotation continuity was built, measured, found to add
  nothing beyond availability, and dropped rather than shipped as filler.
- **The snapshot ends 2025-12-07.** There is no live data fetch, so the app cannot
  answer "who wins tonight". The date now sits on the verdict card, next to the
  probability, with the age of the data in days and a warning once it is over two weeks
  old, as well as in the limitations list the API returns.
- **The model has never been scored against a betting line.** There is no odds data in
  this repository and nothing in the build can check that claim either way. Betting
  markets are often cited in the high 60s straight up; that is an expectation, not a
  measurement taken here, and straight-up accuracy is not what decides whether a wager
  wins. Treat anything claiming much more as broken rather than brilliant.
- Nothing here is betting advice. If gambling is causing harm, the National Council on
  Problem Gambling runs a free helpline in the United States, and the app says so on
  every screen.
