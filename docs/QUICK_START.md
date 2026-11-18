# Quick Start

Short command reference, as of 2026-11-18. Full setup and usage notes:
[../START_HERE.md](../START_HERE.md).

PowerShell 5.1 has no `&&`. Chain with `;`.

## Backend layout you need to know

```
Back-End/
├── nba/              the maintained package (features, training, explain, bundle loading)
├── api/app.py        Flask API
├── tests/            pytest suite
├── scripts/          refresh_state.py
├── artifacts/        one directory per build, plus the CURRENT pointer
├── data/             raw/ and processed/ are read-only; interim/ is derived
└── config/           requirements.txt and schema JSON
```

## Install Python dependencies

```powershell
cd Back-End
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r config\requirements.txt
```

`config/requirements.txt` is the serving set, six exact pins and nothing the API does not
import. `config/requirements-train.txt` includes it and adds `xgboost`, `matplotlib` and
`seaborn` for rebuilding features and retraining; `config/requirements-dev.txt` adds `pytest`
for the suite. Install the serving file alone if you only want to run the API.

Or use `scripts\install_dependencies.bat` from the repo root.

## Run the API server

```powershell
cd Back-End
.\.venv\Scripts\python.exe api\app.py
```

Serves on `http://127.0.0.1:5000`. Needs a bundle under `artifacts/`, and a fresh clone has
one: `model.json` and `team_state.json` are the pickle-free text bundle and are tracked, as are
the JSON sidecars and the `CURRENT` pointer. `python -m nba.bundle_format check` verifies a
bundle without starting the API.

## Run the frontend

```powershell
cd Front-End
npm start
```

Opens `http://localhost:3000`.

## Retrain

```powershell
cd Back-End
.\.venv\Scripts\python.exe -m nba.train.run_training
```

Writes `artifacts/<build_id>/` and atomically flips `artifacts/CURRENT`. To rebuild the
feature stages first:

```powershell
.\.venv\Scripts\python.exe scripts\refresh_state.py --rebuild --train
```

Both need the large files under `Back-End/data/`, which are gitignored.

## Run the tests

```powershell
cd Back-End
.\.venv\Scripts\python.exe -m pytest tests\ -q
```

Tests that need the large data files skip when those files are absent.

## Batch files

From the repo root:

- `scripts\start_backend.bat`: starts the API from `Back-End\.venv`
- `scripts\start_frontend.bat`: starts the React dev server
- `scripts\install_dependencies.bat`: installs Python dependencies
- `scripts\install_frontend_dependencies.bat`: runs `npm install`

There is no `train_model.bat`. It ran the superseded pipeline over the read-only data tree and
was deleted. `py XGBoostModel.py` and `py feature_engineering.py`, which earlier versions of
this file listed, refer to files that do not exist.
