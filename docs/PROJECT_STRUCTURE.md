# Project Structure

Current directory layout of the NBA Game Predictor, as of 2026-11-18.

The prediction pipeline was rebuilt in September 2026 as the `Back-End/nba` package. Earlier
versions of this document described `models/`, `data_pipeline/`, `saved_models/` and
`config/` as the backend. Two of those directories still exist but are superseded, and
`saved_models/` is gone. See "Legacy tree" at the end.

The `Back-End/nba` package is 17,643 lines of Python. Three subpackages added after the
rebuild account for 5,781 of them, and they were missing from this document until
2026-11-18: `nba/evaluate/` (2,036), `nba/replay/` (2,149) and `nba/experiments/` (1,631).
They were slightly over half the package when that sentence was written; the measurement and
decomposition work of 2026-11-19 added about six thousand lines elsewhere, so they are now
about a third of it. The test suite is 44 modules. Those counts and the three
listings below are asserted by `Back-End/tests/test_docs_truth.py`, so this document cannot
quietly fall behind the tree again.

<!-- docs-truth: dir Back-End/nba/evaluate = __init__.py, __main__.py, artifacts.py, backtest.py, binning.py, intervals.py, tiers.py, track_record.py, wilson.py -->
<!-- docs-truth: dir Back-End/nba/replay = __init__.py, __main__.py, compare.py, defects.py, harness.py, leakguard.py, reconstruct.py, sampling.py -->
<!-- docs-truth: dir Back-End/nba/experiments = __init__.py, features.py, guard.py, harness.py, inputs.py, paired.py, sweeps.py -->
<!-- docs-truth: dir Back-End/config = data_schema.json, requirements-dev.txt, requirements-train.txt, requirements.txt, schema_config.json -->
<!-- docs-truth: dir Front-End/public/assets = app-mark.svg, og-card.png -->
<!-- docs-truth: dir Front-End/src/hooks = useModelInfo.js, usePrediction.js, useTeams.js -->
<!-- docs-truth: dir scripts = fix_npm_errors.bat, install_dependencies.bat, install_frontend_dependencies.bat, install_nodejs.bat, install_nodejs.ps1, refresh_path.bat, start_backend.bat, start_frontend.bat -->
<!-- docs-truth: lines Back-End/nba/evaluate = 2036 -->
<!-- docs-truth: lines Back-End/nba/replay = 2149 -->
<!-- docs-truth: lines Back-End/nba/experiments = 1631 -->
<!-- docs-truth: lines Back-End/nba = 18431 -->
<!-- docs-truth: testmodules 47 -->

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
│   ├── bundle_format.py           the pickle-free text bundle: writer, checksummed
│   │                              reader, and the scoring arithmetic itself
│   │
│   ├── ingest/
│   │   ├── readers.py             the ONLY module that reads data/raw or data/processed
│   │   └── schedule.py            reads a league schedule CSV placed by hand in
│   │                              data/schedule. No network, no writes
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
│   │   ├── schedule_store.py      the schedule's join keys, and the four names
│   │                              rest may go by. Serving use is gated off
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
│   ├── evaluate/                  the backtest record and the interval report
│   │   ├── track_record.py        the record itself: segments, per-season rows, tiers
│   │   ├── intervals.py           the bucket-coverage construction, measured and judged
│   │   ├── tiers.py               the strength-label bands and their cut points
│   │   ├── binning.py             equal-count and fixed-edge binning with merged tails
│   │   ├── backtest.py            replays the walk-forward protocol over a frame
│   │   ├── wilson.py              Wilson intervals, the one place they are computed
│   │   ├── artifacts.py           read and write the two artifacts, read-only-tree safe
│   │   └── __main__.py            `python -m nba.evaluate`, rebuilds both artifacts
│   │
│   ├── replay/                    replay the old pipeline's defects against the new one
│   │   ├── harness.py             run both paths over the same games
│   │   ├── reconstruct.py         rebuild the legacy feature rows from the originals
│   │   ├── compare.py             the agreement report, including train/serve agreement
│   │   ├── leakguard.py           refuses a replay that would read the holdout
│   │   ├── defects.py             the named defects D1 to D4, as checks
│   │   ├── sampling.py            season-stratified game sampling
│   │   └── __main__.py            `python -m nba.replay`
│   │
│   ├── experiments/               the pre-registered sweep harness
│   │   ├── sweeps.py              the four sweeps and their declared grids
│   │   ├── harness.py             one configuration, scored on the validation block
│   │   ├── inputs.py              rebuild Elo, rotation and pace at swept constants
│   │   ├── features.py            the interaction candidates and their expected signs
│   │   ├── paired.py              paired per-season deltas and their standard errors
│   │   └── guard.py               refuses any test season outside validation
│   │
│   └── api/
│       ├── bundle.py              artifact bundle loading
│       ├── teams.py               team code to name lookup
│       ├── uncertainty.py         holdout standard errors and the per-season spread
│       ├── ledger.py              the served-prediction ledger: one NDJSON row per
│       │                          answer, written at the route boundary, fail soft
│       └── routes/                the serving layer: matchup.py is the whole
│                                  single-matchup path, plus errors, shaping,
│                                  staleness, roster, model_meta and support
│
├── api/
│   └── app.py                     Flask API, binds 127.0.0.1:5000
│
├── logs/                          written by the RUNNING API, gitignored, never read
│   └── predictions-<date>.jsonl   one served-prediction row per line, one file per
│                                  UTC day, appended and never rewritten
│
├── tests/                         44 modules, the load-bearing ones below
│   ├── conftest.py
│   ├── fixtures/
│   ├── test_api_batch.py          the batch route, and the two artifact routes
│   ├── test_api_contract.py       the response envelope every route returns
│   ├── test_api_hardening.py      body size, error envelopes, CORS allowlist
│   ├── test_assemble.py           build_matchup_vector, the one builder
│   ├── test_bundle_format.py      the checksummed text bundle, including failure modes
│   ├── test_data_fingerprint.py   the input fingerprint recorded in metadata.json
│   ├── test_data_manifest.py      the manifest script, and that it writes nothing
│   ├── test_docs_truth.py         the documents against the CURRENT bundle and the tree
│   ├── test_experiments.py        the sweep harness, its guards and its grids
│   ├── test_health_contract.py    /api/health, including the probe prediction
│   ├── test_ids.py                gameId decoding and date parsing
│   ├── test_intervals.py          the interval construction and its refusal
│   ├── test_no_leakage.py         the leak detectors, against a known-bad fixture
│   ├── test_prediction_ledger.py  the ledger row, both routes, and the fail-soft path
│   ├── test_replay.py             the replay harness and its holdout guard
│   ├── test_roster_math.py        the rotation and talent arithmetic
│   ├── test_schedule_store.py     the schedule reader, its join keys, and the
│   │                              line between a measurement and a derivation
│   ├── test_serving_parity_golden.py  served probabilities against a golden file
│   ├── test_serving_state.py      the precomputed serving state
│   ├── test_spine_math.py         four factors and possessions
│   ├── test_state_vintage.py      the age of the serving state, and what it discloses
│   ├── test_suite_honesty.py      what the suite skipped, and that no pickle can return
│   ├── test_track_record.py       the record artifact and its degraded shapes
│   └── test_train_serve_parity.py train and serve must build the same vector
│
├── scripts/
│   ├── refresh_state.py           incremental-update seam
│   └── data_manifest.py           hashes every input file, read only, for provenance
│
├── artifacts/
│   ├── CURRENT                    one line: the live build id
│   └── <build_id>/                model.json and team_state.json (the tracked,
│                                  checksummed, pickle-free bundle the loader prefers),
│                                  feature_spec.json, metrics.json, metadata.json, and
│                                  where the build produced them, track_record.json and
│                                  probability_intervals.json. No .pkl file is tracked.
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
│   ├── requirements.txt           the serving set, six exact pins
│   ├── requirements-train.txt     includes the above, adds xgboost, matplotlib, seaborn
│   ├── requirements-dev.txt       pytest, for the suite
│   ├── schema_config.json
│   └── data_schema.json
│
├── data_pipeline/                 LEGACY, superseded, do not run
└── models/                        LEGACY, superseded, do not run
```

`data/raw` and `data/processed` are never written to by the maintained code.
`nba/paths.py::assert_writable` raises on any attempt and a test enforces it. `paths.py` also
protects `data/engineered_features.csv`, the legacy pipeline's output.

`Back-End/logs/` is the one place the running API writes. It holds the served-prediction
ledger: `nba/api/ledger.py` appends one newline-delimited JSON row for every prediction that
left `/api/predict` or `/api/predict/batch`, in one file per UTC day, so that the project can
later say how it did on the games somebody actually looked at. The directory is declared as
`paths.LOGS` and goes through the same `assert_writable` guard as everything else, it is
gitignored because the rows are a record of this machine and are not reproducible from the
repo, and nothing in the repo reads it yet: the outcome join needs a data refresh that does
not exist. A row carries no personal data by construction, a write that fails is counted on
`GET /api/health` under `request_ledger` and never fails the prediction, and nothing ever
renames or deletes a file there. `NBA_PREDICTION_LEDGER=0` switches the writing off.

## Front-End

```
Front-End/
├── src/
│   ├── App.js, App.css, index.js, index.css
│   ├── theme.js                   both themes, and every colour that is not a team's
│   ├── components/
│   │   ├── TeamPicker.js          home and away selection, team colour plates
│   │   ├── ProbabilitySplitBar.js the verdict: both probabilities, the bar, the caveats
│   │   ├── BucketCheck.js         what happened in past games in the same range
│   │   ├── KeyFactorsPanel.js     the Why tab: per-group contributions, bars or table
│   │   ├── PlayerImpactPanel.js   the Players tab: who drives the rating, mark-out
│   │   ├── ModelHonestyPanel.js   the How reliable tab: accuracy, calibration, limits
│   │   ├── ReliabilityCurve.js    predicted against observed, over the holdout
│   │   ├── TrackRecordPanel.js    the backtest record, by strength label
│   │   ├── EvidenceSummary.js     the calibration result and the worst misses, in two lines
│   │   ├── CopySummaryButton.js   the prediction as text, caveats attached
│   │   ├── ServiceErrorAlert.js   one banner and one Try again, for every failed request
│   │   ├── WhatThisIs.js          what this is, what it is not, where to get help
│   │   ├── Explain.js             a word with its meaning one click away
│   │   └── ErrorBoundary.js       one bad field must not blank the page
│   ├── hooks/
│   │   ├── usePrediction.js       fetch, abort, ordering, retry
│   │   ├── useModelInfo.js        the model card, the record and the coverage artifact
│   │   └── useTeams.js            the 30 teams with record and rating rank, from the API
│   ├── lib/                       defensive payload readers, colour and contrast maths
│   └── data/team_info.json        team codes, names and colours
├── public/
│   ├── index.html
│   ├── assets/app-mark.svg        the app icon. No league or club artwork ships here
│   ├── assets/og-card.png         the link preview card, drawn by make_og_card.py
│   └── manifest.json
├── package.json
└── README.md                      the app's structure and the rules it is held to
```

Started with `npm start` (create-react-app dev server, port 3000). `npm run build` produces a
static bundle, and `Back-End/api/app.py` serves it at `/` when `Front-End/build/index.html`
exists, so one process on one origin is the deployable shape and the dev server is the
development one. `"proxy"` in `package.json` points the dev server's unmatched requests at
the API, so the browser talks to one origin in both. `CI=true npx react-scripts build` is the
gate the front end is held to, because `CI` turns ESLint warnings into failures.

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
   final fit + Platt calibration + serving state -> model.json, team_state.json
     (checksummed text; no pickle is written)
   nba/evaluate -> track_record.json, probability_intervals.json
   atomic flip of artifacts/CURRENT
        |
        v
api/app.py   loads the CURRENT bundle, preferring the text format, and serves
             /api/predict, /api/predict/batch, /api/model, /api/teams,
             /api/track-record, /api/coverage and /api/health
        |
        v
Front-End/src/
```

## Entry points

- `Back-End/api/app.py`: Flask API.
- `Back-End/nba/train/run_training.py`: training and promotion.
- `Back-End/scripts/refresh_state.py`: rebuild feature stages, optionally retrain.
- `Back-End/scripts/make_og_card.py`: redraw the link preview card. Needs Pillow,
  which is in `config/requirements-dev.txt` and in nothing the API imports.
- `Back-End/scripts/make_favicon.py`: redraw `Front-End/public/favicon.ico` from the
  same mark as `Front-End/public/assets/app-mark.svg`, at six sizes. Needs Pillow too.
- `python -m nba.evaluate`: rebuild `track_record.json` and `probability_intervals.json` for
  the `CURRENT` build. It writes unconditionally, so running it over a build that already
  carries a per-game record replaces that record with an aggregate reconstruction.
- `python -m nba.replay`: replay the legacy pipeline against the maintained one.
- `python -m nba.experiments.sweeps`: the four pre-registered sweeps. Refuses the holdout.
- `python -m nba.bundle_format check`: verify a bundle without starting the API.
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
