# NBA Game Predictor

A local web app that predicts the win probability for an NBA matchup and shows the exact
contribution of every factor behind the number.

The model is an L2 logistic regression (C = 0.05) with Platt calibration on 9 differential
features. It is not a deep model and does not try to be: the features are Elo, player-derived
team talent, availability, rotation depth, minutes concentration, season-to-date efficiency,
rest and back-to-backs, each entered as a home-minus-away difference.

Single entry point for setup and usage: **[START_HERE.md](START_HERE.md)**.

## Measured performance

All figures below are read from `Back-End/artifacts/20260908T202607Z_c08071d/metrics.json`
and `metadata.json`, the bundle named by `Back-End/artifacts/CURRENT`.

**Build id `20260908T202607Z_c08071d`, figures as of 2026-11-18.**

Holdout: seasons 2021, 2022, 2023 and 2024, opened once, 4,913 regular-season games.

| Metric | Shipped model | Raw Elo formula | Always pick home |
|---|---|---|---|
| Accuracy | 0.6609 | 0.6483 | 0.5530 |
| Log loss | 0.6176 | 0.6273 | 0.6875 |
| Brier | 0.2145 | 0.2188 | n/a |
| AUC | 0.7081 | 0.6971 | n/a |
| ECE | 0.0148 | 0.0278 | n/a |

Brier skill against the base rate: 0.1321. The always-home log loss is the base-rate entropy
at a home win rate of 0.5530, which is the floor any probabilistic model has to beat.

Validation (seasons 2013 to 2020, 9,519 games, where all tuning happened): log loss 0.6078,
accuracy 0.6680, Brier 0.2103, AUC 0.7165, ECE 0.0100.

The shipped weights are fitted on seasons 2000 to 2024 (30,017 games) after the holdout was
scored, with Platt calibration on season 2025. Holdout games are therefore in-sample for the
final weights: the holdout numbers estimate the recipe, measured walk-forward, not that
particular fit. Every matchup a user can query is dated after the training window.

Two caveats on the numbers above, both recorded rather than hidden:

- Log loss 0.6176 misses the pre-registered gate of 0.615 by 0.0026. It was not retuned to
  fit, because tuning against the holdout is the defect the rebuild exists to remove.
- Professional betting markets are generally cited in the high 60s straight up. This model is
  in a realistic band for a box-score-only model with no injury feed. Treat any similar project
  claiming much more as broken rather than brilliant.

## Data snapshot

The data snapshot ends **2025-12-07**. There is no live fetch, so the app cannot answer "who
wins tonight"; it answers "who would win if these two rosters played, as of the snapshot".
`Back-End/scripts/refresh_state.py` is the seam where an update would land. The network
fetcher does not exist.

## Layout

```
NBAGamePredictor/
  Back-End/
    nba/                  the maintained package: ids, paths, config, ingest,
                          features, train, explain, api (bundle loading)
    api/app.py            Flask API (binds 127.0.0.1:5000)
    tests/                pytest suite, including leakage and train/serve parity
    scripts/              refresh_state.py, the incremental-update seam
    artifacts/            one directory per build, plus the CURRENT pointer
    data/                 raw/ and processed/ are read-only originals
    data_pipeline/        LEGACY, superseded, see the warning below
    models/               LEGACY, superseded, see the warning below
    config/               requirements.txt and schema JSON
  Front-End/              React app (create-react-app dev server, port 3000)
  scripts/                Windows .bat launchers
  docs/                   design record and guides, see docs/README.MD
```

`docs/PROJECT_STRUCTURE.md` has the file-by-file version.

## Legacy code still in the tree

`Back-End/data_pipeline/` and `Back-End/models/` are the pre-rebuild pipeline. They are kept
only because `Back-End/tests/test_no_leakage.py` uses their output,
`Back-End/data/engineered_features.csv`, as a known-bad fixture that proves the leak detector
actually detects a leak.

Do not run them. They read `data/raw` directly instead of through `nba/ingest/readers.py`,
they write `data/processed` and overwrite `data/engineered_features.csv` without calling
`nba.paths.assert_writable`, and the model they train carried season-aggregate leakage plus
test-set selection. The ~62 percent accuracy figure that earlier versions of this README
advertised came from that pipeline and is not a valid out-of-sample result.

## Running it

See [START_HERE.md](START_HERE.md). In short, from `Back-End`:

```powershell
.\.venv\Scripts\python.exe api\app.py
```

and from `Front-End`:

```powershell
npm start
```

There is no "train the model first" step for normal use, and no `scripts\train_model.bat`
(that script ran the legacy pipeline and was deleted). Retraining is
`python -m nba.train.run_training` from `Back-End`.

The artifact bundle is **not** fully committed: `.gitignore` excludes `*.pkl`, so `model.pkl`,
`calibrator.pkl` and `team_state.pkl` are absent from a fresh clone and only the JSON sidecars
and the `CURRENT` pointer are tracked. A fresh clone must either copy a bundle directory in or
retrain. Without one, `api/app.py` fails at startup before it binds a port.

## Documentation

- [START_HERE.md](START_HERE.md): setup, usage, honest limits. The single entry point.
- [docs/REBUILD_NOTES.md](docs/REBUILD_NOTES.md): the measured record, defect by defect.
- [docs/ARCHITECTURE_PLAN.md](docs/ARCHITECTURE_PLAN.md): the plan the rebuild was built to.
- [docs/PROJECT_STRUCTURE.md](docs/PROJECT_STRUCTURE.md): current directory layout.
- [docs/README.MD](docs/README.MD): index of `docs/`, marking which files are historical.
- [Back-End/README.md](Back-End/README.md): backend commands and API endpoints.
- [Front-End/README.md](Front-End/README.md): frontend notes.

## Keeping these numbers honest

`Back-End/tests/test_docs_truth.py` parses the table in this file and asserts every figure
matches the `CURRENT` bundle's `metrics.json`. If a retrain moves a metric and this README is
not updated, that test fails. It skips when `artifacts/CURRENT` is absent.

## Scope and disclaimer

Personal project, educational use. No licence has been chosen yet. NBA team names and logos
are the property of their owners and ship here with no rights record. Nothing here is betting
advice.
