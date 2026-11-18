# Project Structure

Current directory layout of the NBA Game Predictor, as of 2026-11-18.

The prediction pipeline was rebuilt in September 2026 as the `Back-End/nba` package. Earlier
versions of this document described `models/`, `data_pipeline/`, `saved_models/` and
`config/` as the backend. Two of those directories still exist but are superseded, and
`saved_models/` is gone. See "Legacy tree" at the end.

## Root

```
NBAGamePredictor/
├── Back-End/          Python backend, feature pipeline, training, API
├── Front-End/         React frontend
├── scripts/           Windows .bat launchers
├── docs/              design record and guides (see docs/README.MD)
├── README.md          project overview and the measured headline numbers
├── START_HERE.md      the single entry point for setup and usage
└── .gitignore
```

## Back-End

```
Back-End/
├── nba/                           the maintained package
│   ├── __init__.py
│   ├── ids.py                     gameId decoding (season + game class), date parsing
│   ├── paths.py                   canonical paths + assert_writable, the read-only guard
│   ├── config.py                  training-layer constants, with why each has its value
│   │
│   ├── ingest/
│   │   └── readers.py             the ONLY module that reads data/raw or data/processed
│   │
│   ├── features/
│   │   ├── spine.py               team-game rows and four factors
│   │   ├── elo.py                 Elo ratings
│   │   ├── rest.py                rest days, back-to-backs, schedule density
│   │   ├── player_index.py        per-player leak-free career ratings
│   │   ├── rotation.py            minutes-weighted team strength
│   │   ├── team_form.py           season-to-date efficiency
│   │   ├── spec.py                the feature specification
│   │   ├── assemble.py            build_matchup_vector, the one builder
│   │   ├── state_store.py         precomputed serving state
│   │   ├── state.py               serving-side team state object
│   │   └── gameframe.py
│   │
│   ├── train/
│   │   ├── train.py               walk-forward split and fit
│   │   ├── evaluate.py            metrics (log loss, Brier, ECE, AUC, reliability)
│   │   ├── leakcheck.py           leakage detectors
│   │   └── run_training.py        training entry point, writes a bundle, flips CURRENT
│   │
│   ├── explain/
│   │   ├── contributions.py       exact additive per-feature log-odds contributions
│   │   └── narrative.py           sentence templates and the counter case
│   │
│   └── api/
│       ├── bundle.py              artifact bundle loading
│       └── teams.py               team code to name lookup
│
├── api/
│   └── app.py                     Flask API, binds 127.0.0.1:5000
│
├── tests/
│   ├── conftest.py
│   ├── test_ids.py
│   ├── test_assemble.py
│   ├── test_no_leakage.py
│   ├── test_train_serve_parity.py
│   └── test_docs_truth.py         README metrics vs the CURRENT bundle
│
├── scripts/
│   └── refresh_state.py           incremental-update seam
│
├── artifacts/
│   ├── CURRENT                    one line: the live build id
│   └── <build_id>/                model.pkl, calibrator.pkl, team_state.pkl,
│                                  feature_spec.json, metrics.json, metadata.json
│                                  (the .pkl files are gitignored)
│
├── data/
│   ├── raw/                       READ-ONLY originals (gitignored, arrive outside git)
│   │   ├── Games.csv
│   │   ├── TeamStatistics.csv
│   │   ├── PlayerStatistics.csv
│   │   └── ...
│   ├── processed/                 READ-ONLY originals (gitignored)
│   │   ├── game_level_features.csv
│   │   ├── team_level_features.csv
│   │   ├── player_game_features.csv
│   │   └── player_season_features.csv
│   ├── interim/                   derived intermediates, writable
│   ├── updates/delta/             overlay for future incremental updates
│   └── engineered_features.csv    LEGACY output, protected, used as a test fixture
│
├── config/
│   ├── requirements.txt           pre-rebuild dependency list, still stale
│   ├── schema_config.json
│   └── data_schema.json
│
├── data_pipeline/                 LEGACY, superseded, do not run
└── models/                        LEGACY, superseded, do not run
```

`data/raw` and `data/processed` are never written to by the maintained code.
`nba/paths.py::assert_writable` raises on any attempt and a test enforces it. `paths.py` also
protects `data/engineered_features.csv`, the legacy pipeline's output.

## Front-End

```
Front-End/
├── src/
│   ├── App.js, App.css, index.js, index.css
│   ├── components/
│   │   ├── TeamPicker.js          home and away selection
│   │   ├── ProbabilitySplitBar.js the headline probability
│   │   ├── KeyFactorsPanel.js     the Why tab: per-group contributions
│   │   ├── PlayerImpactPanel.js   the Players tab: who drives the rating, mark-out
│   │   └── ModelHonestyPanel.js   the Model tab: accuracy, calibration, limits
│   ├── hooks/usePrediction.js     fetch and race handling
│   ├── lib/teamColors.js
│   └── data/team_info.json        team codes, names, colours, logo paths
├── public/
│   ├── index.html
│   ├── assets/team_logos/         team logo SVGs
│   └── manifest.json
├── package.json
└── README.md
```

Started with `npm start` (create-react-app dev server, port 3000). `npm run build` exists in
`package.json`, but no script or document uses it and nothing serves the build output, so the
dev server is the only path that is actually exercised.

## scripts/

```
scripts/
├── start_backend.bat                  start the Flask API from Back-End/.venv
├── start_frontend.bat                 start the React dev server
├── install_dependencies.bat           install Python dependencies
├── install_frontend_dependencies.bat  npm install
├── install_nodejs.bat                 Node.js installation helper
├── install_nodejs.ps1                 Node.js installation helper (PowerShell)
├── fix_npm_errors.bat                 clean npm cache and reinstall
└── refresh_path.bat                   reload PATH from the registry
```

There is no `train_model.bat`. It ran the legacy pipeline over the read-only data tree and was
deleted. Retraining is `python -m nba.train.run_training` from `Back-End`.

## Data flow

```
data/raw/, data/processed/   (read-only originals)
        |
        |  nba/ingest/readers.py   (the only reader)
        v
nba/features/*   spine, elo, rest, player_index, rotation, team_form
        |
        v
data/interim/*   derived intermediates
        |
        |  nba/features/spec.py + assemble.py   (the one feature builder)
        v
nba/train/run_training.py
   walk-forward evaluation -> metrics.json
   final fit + Platt calibration -> model.pkl, calibrator.pkl
   serving state -> team_state.pkl
   atomic flip of artifacts/CURRENT
        |
        v
api/app.py   loads the CURRENT bundle, serves /api/predict
        |
        v
Front-End/src/
```

## Entry points

- `Back-End/api/app.py`: Flask API.
- `Back-End/nba/train/run_training.py`: training and promotion.
- `Back-End/scripts/refresh_state.py`: rebuild feature stages, optionally retrain.
- `Front-End/src/index.js`: React entry.
- `scripts/start_backend.bat`, `scripts/start_frontend.bat`: launchers.

## Legacy tree

`Back-End/data_pipeline/` holds `comprehensive_feature_engineering.py`, `build_datasets.py`,
`validate_csvs.py` and `analyze_generated_datasets.py`. `Back-End/models/` holds
`ComprehensiveGameWinnerModel.py`, which trained an XGBoost classifier.

Both are superseded and must not be run. They read `data/raw` directly rather than through
`readers.py`, and they write `data/processed` and overwrite `data/engineered_features.csv`
without calling `assert_writable`. The model they produced carried season-aggregate leakage
and best-of-5 test-set selection, which is the reason the rebuild happened. The roughly 62
percent accuracy that older documents quoted came from that pipeline and is not a valid
out-of-sample figure.

They remain in the tree because `Back-End/tests/test_no_leakage.py` uses
`data/engineered_features.csv` as a known-bad fixture: the leak detector is validated against
it before it is trusted. Whether to move them under a `legacy/` directory or untrack them is
an open decision.

`Back-End/saved_models/` no longer exists. Shipped artifacts live under
`Back-End/artifacts/<build_id>/`.
