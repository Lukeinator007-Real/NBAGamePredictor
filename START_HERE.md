# NBA Game Predictor — Start Here

Predicts NBA game outcomes from player-level data, and **shows its reasoning**.

Measured on 4,913 games from seasons it never saw during training or tuning:
**66.1% accuracy, 0.6176 log loss, 0.0148 calibration error**, against an
always-pick-the-home-team baseline of 55.3%.

---

## Quick start

Both servers must run at once. **PowerShell 5.1 has no `&&` — chain with `;`.**

**1. Backend** (port 5000):

```powershell
cd "C:\Users\luke\CodingProjects\NBAGamePredictor\Back-End"; .\.venv\Scripts\python.exe api\app.py
```

**2. Frontend** (port 3000), in a second terminal:

```powershell
cd "C:\Users\luke\CodingProjects\NBAGamePredictor\Front-End"; npm start
```

Then pick a home and away team. That is it — the model is already trained and the
artifact bundle is committed under `Back-End/artifacts/`.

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

The player layer is the single largest legitimate gain in the model — worth about
a full accuracy point over Elo-plus-rest, significant at roughly 5 sigma.

The UI has three tabs:

- **Why** — every factor's exact contribution in log-odds, with a plain-English
  sentence, plus a mandatory *case against* the pick.
- **Players** — who drives each team's rating, and a checkbox to mark a player
  **out** and watch the prediction move.
- **Model** — the real accuracy, calibration error, and an explicit list of what
  the model cannot see.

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
    config.py         every tunable constant, with why it has that value
    ingest/readers.py the ONLY module that reads data/raw or data/processed
    features/
      spine.py        team-game rows + four factors
      elo.py          Elo ratings (the backbone)
      rest.py         rest days, back-to-backs, schedule density
      player_index.py per-player leak-free career ratings
      rotation.py     minutes-weighted team strength  <- the core of the model
      team_form.py    season-to-date efficiency
      spec.py         the feature specification
      assemble.py     build_matchup_vector -- the ONE builder
      state_store.py  precomputed serving state
    train/            walk-forward training, Platt calibration, leakage checks
    explain/          exact additive contributions + sentence templates
    api/              artifact bundle loading
  api/app.py          Flask API
  tests/              31 tests, including leakage and train/serve parity
  scripts/refresh_state.py   incremental-update seam
```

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
- **The snapshot ends 2025-12-07.** Every panel states its as-of date.
- Professional betting markets sit in the high 60s. This model is in a realistic
  band. Treat anything claiming much more as broken rather than brilliant.
- Nothing here is betting advice.
