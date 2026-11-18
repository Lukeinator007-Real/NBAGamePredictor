# NBA Game Predictor, backend

Python backend: feature pipeline, walk-forward training, artifact bundles and the Flask API
that serves predictions.

Metric figures in this file come from build `20260908T202607Z_c08071d`
(`artifacts/20260908T202607Z_c08071d/metrics.json` and `metadata.json`), as of 2026-11-18.

## Directory structure

```
Back-End/
  nba/                      the maintained package
    ids.py                  gameId decoding (season + game class), safe date parsing
    paths.py                canonical paths and the read-only guard (assert_writable)
    config.py               every tunable constant, with why it has that value
    ingest/readers.py       the ONLY module that reads data/raw or data/processed
    features/
      spine.py              team-game rows plus four factors
      elo.py                Elo ratings
      rest.py               rest days, back-to-backs, schedule density
      player_index.py       per-player leak-free career ratings
      rotation.py           minutes-weighted team strength
      team_form.py          season-to-date efficiency
      spec.py               the feature specification
      assemble.py           build_matchup_vector, the one builder
      state_store.py        precomputed serving state
      state.py, gameframe.py
    train/                  walk-forward training, Platt calibration, leakage checks
    explain/                exact additive contributions and sentence templates
    api/                    artifact bundle loading and team lookup
  api/app.py                Flask API
  tests/                    pytest suite
  scripts/refresh_state.py  incremental-update seam
  artifacts/                one directory per build, plus the CURRENT pointer
  data/
    raw/                    read-only originals
    processed/              read-only originals
    interim/                derived intermediates (writable)
    updates/delta/          overlay for future incremental updates
  config/                   requirements.txt, schema_config.json, data_schema.json
  data_pipeline/            LEGACY, superseded, do not run (see below)
  models/                   LEGACY, superseded, do not run (see below)
```

`data/raw` and `data/processed` are never written to. `nba/paths.py::assert_writable` raises
on any attempt and a test enforces it.

## Setup

```powershell
cd Back-End
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r config\requirements.txt
```

`config/requirements.txt` is still the pre-rebuild list and includes packages the maintained
code does not import (xgboost, matplotlib, seaborn). The maintained code needs flask,
flask-cors, pandas, numpy and scikit-learn, plus pytest to run the tests and waitress if you
serve with the production server mentioned in `api/app.py`. Replacing that file with an
accurate manifest is an open item.

## Running the API server

```powershell
cd Back-End
.\.venv\Scripts\python.exe api\app.py
```

Serves on `http://127.0.0.1:5000`. Loopback only, no remote surface.

The server loads the bundle named by `artifacts/CURRENT` at import time. The bundle is plain
JSON (`model.json` and `team_state.json`), it is tracked, and a fresh clone has it, so the
server starts with no extra step.

The bundle used to be three pickles. They were removed because a pickle executes code when it
is read, they were tracked in git, and CI runs on pull requests, so a pull request that swapped
one would have had its code run on the runner. The JSON format carries a SHA-256 over its own
payload, is verified on every read, and fails closed. Loading it unpickles nothing.

There is no pickle fallback any more, and no converter. Fourteen pickled model artifacts are
still reachable in this repository's git history, because `git rm` clears the tree and the index
and not the object store, and the owner decided against rewriting history. So the loading
capability was removed instead: a historical checkout plus a pickle on disk is inert, because
nothing here can read one. A bundle built before the text format therefore cannot be served by a
pointer flip. Nothing tracked is in that format, and the route forward from one is
`python -m nba.train.run_training`. `Back-End/tests/test_no_pickle_on_the_serving_path.py` asserts
the absence against the source.

## Training

```powershell
cd Back-End
.\.venv\Scripts\python.exe -m nba.train.run_training
```

This runs the walk-forward evaluation, fits the shipped model, writes
`artifacts/<build_id>/` containing `model.json`, `team_state.json`, `feature_spec.json`,
`metrics.json`, `metadata.json` and the backtest artifacts, then atomically flips
`artifacts/CURRENT`. Rollback is a pointer flip and deletes nothing.

Training reads `data/interim/`, which the feature stages build. To rebuild those first:

```powershell
.\.venv\Scripts\python.exe scripts\refresh_state.py --rebuild --train
```

Training needs the large files under `data/raw` and `data/processed`, which are gitignored and
arrive outside git.

## Tests

```powershell
cd Back-End
.\.venv\Scripts\python.exe -m pytest tests\ -q
```

Tests that need the large data files skip when those files are absent, which is the normal
state of a fresh clone. `tests/test_docs_truth.py` checks that the headline metrics in the
top-level `README.md` still match the `CURRENT` bundle, and skips if `artifacts/CURRENT` is
missing.

## Model

`logistic_l2_C0.05+platt`: L2 logistic regression at C = 0.05 with Platt calibration, on 9
home-minus-away differential features (`metadata.json` `feature_names`):

`D_elo`, `D_talent`, `D_pm`, `D_avail`, `D_n_rot`, `D_hhi`, `D_rest`, `D_b2b`, `D_std_net`.

Fitted on seasons 2000 to 2024, 30,017 games, calibrated on season 2025. Serving state is as of
2025-12-07.

Holdout (seasons 2021 to 2024, 4,913 games, opened once): log loss 0.6176, accuracy 0.6609,
Brier 0.2145, AUC 0.7081, ECE 0.0148, against always-home accuracy 0.5530 and the raw Elo
formula at accuracy 0.6483 and log loss 0.6273.

Two of the nine features, `D_rest` and `D_b2b`, are currently constant at serve time because
`features/state_store.py` stores a fixed rest value and `api/app.py` passes no game date, so
they contribute identically to every served prediction. That is a known open defect, tracked
separately from this document.

## API endpoints

All responses are JSON. When the bundle cannot be loaded, every endpoint returns 503 with an
`error` envelope.

### GET `/`

Service name and the endpoint list.

### GET `/api/health`

`{"status": "healthy", "model_loaded": true, "build_id": ..., "teams": <count>}`, or 503.

### GET `/api/model`

Build id, model name, feature names, fitted coefficients, training window, `state_as_of`, the
holdout metric block, the raw Elo baseline log loss, the reliability bins and the honesty
notes. It does not return the intercept or the scaler.

### GET `/api/teams`

Every team with code, team id, full name, record, Elo, Elo rank and talent, plus the state
`as_of` date.

### POST `/api/predict`

Request:

```json
{
  "homeTeam": "lal",
  "awayTeam": "bos",
  "overrides": {
    "homeUnavailable": [2544],
    "awayUnavailable": []
  }
}
```

`homeTeam` and `awayTeam` accept either a team code string or an object carrying a `team` or
`code` key.
`overrides.homeUnavailable` and `overrides.awayUnavailable` are arrays of integer `person_id`
values, used to mark players out. An optional `gameDate` is clamped forward to the state's
as-of date if it is earlier.

The response carries `matchup`, `probability` (home, away, calibration flag, confidence tier,
frequency phrase), `explanation` (exact per-feature log-odds contributions grouped by theme,
with a reconciliation flag and a counter case), `players`, `rotation` and `limitations`.
Read `api/app.py` for the exact field list rather than trusting a copy of it here.

Errors: 400 on a missing or self-matchup team, 404 on an unknown team code, 422 when a feature
cannot be built, 503 when the bundle is not loaded. Malformed bodies outside those cases
currently return an unhandled HTML 500; no error handler is registered. That is a known open
defect.

## Legacy code in this directory

`data_pipeline/` and `models/` are the pre-rebuild pipeline:
`comprehensive_feature_engineering.py`, `ComprehensiveGameWinnerModel.py`,
`build_datasets.py`, `validate_csvs.py`, `analyze_generated_datasets.py`.

**Do not run them.** They read `data/raw` directly rather than through `nba/ingest/readers.py`,
and they write `data/processed` and overwrite `data/engineered_features.csv` without calling
`nba.paths.assert_writable`, which `paths.py` declares protected. The model they train carried
season-aggregate leakage and best-of-5 test-set selection, which is why the rebuild exists.

They are still in the tree because `tests/test_no_leakage.py` uses
`data/engineered_features.csv` as a known-bad fixture: the leak detector is validated against
it before it is trusted. Removing them is a pending decision, not an oversight.

There is no `saved_models/` directory. The old pipeline's `model.pkl`, `scaler.pkl` and
`feature_columns.pkl` are gone. Shipped artifacts live under `artifacts/<build_id>/` and no
pickle is tracked anywhere in the repository.
