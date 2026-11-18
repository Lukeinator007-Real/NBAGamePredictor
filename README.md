# NBA Game Predictor

A local web app that predicts the win probability for an NBA matchup and shows the exact
contribution of every factor behind the number.

The model is an L2 logistic regression (C = 0.05) with Platt calibration on 9 differential
features. It is not a deep model and does not try to be: the features are Elo, player-derived
team talent, availability, rotation depth, minutes concentration, season-to-date efficiency,
rest and back-to-backs, each entered as a home-minus-away difference.

The app answers one matchup at a time, and also shows how the model has actually done: a
calibration curve over the holdout, the holdout's measured accuracy and calibration, and,
beside each prediction, what happened in the past games the model put in the same range.
A breakdown by strength label, and the list of biggest misses, need a per-game backtest
record. The promoted bundle does not carry one, so the app prints the bundle's own reason
where those two tables would be rather than rendering nothing. The matchup and
any what-if line-up live in the URL, so a prediction can be linked or bookmarked, and there is
a one-click plain-text summary that carries the caveats with it.

Single entry point for setup and usage: **[START_HERE.md](START_HERE.md)**.

## Measured performance

<!-- docs-truth: metrics-begin holdout,validation log_loss accuracy brier auc ece -->
All figures below are read from `Back-End/artifacts/20261118T162425Z_c08071d/metrics.json`
and `metadata.json`, the bundle named by `Back-End/artifacts/CURRENT`.

**Build id `20261118T162425Z_c08071d`, figures as of 2026-11-18.**

Holdout: seasons 2021, 2022, 2023 and 2024, opened once, 4,913 regular-season games.

| Metric | Shipped model | Raw Elo formula | Always pick home |
|---|---|---|---|
| Accuracy | 0.6609 | 0.6483 | 0.5530 |
| Log loss | 0.6173 | 0.6273 | 0.6875 |
| Brier | 0.2144 | 0.2188 | n/a |
| AUC | 0.7086 | 0.6971 | n/a |
| ECE | 0.0120 | 0.0278 | n/a |

Brier skill against the base rate: 0.1327. The always-home log loss is the base-rate entropy
at a home win rate of 0.5530, which is the floor any probabilistic model has to beat.

Validation (seasons 2013 to 2020, 9,519 games, where all tuning happened): log loss 0.6074,
accuracy 0.6668, Brier 0.2102, AUC 0.7167, ECE 0.0095.

The shipped weights are fitted on seasons 2000 to 2024 (30,017 games) after the holdout was
scored, with Platt calibration on season 2025. Holdout games are therefore in-sample for the
final weights: the holdout numbers estimate the recipe, measured walk-forward, not that
particular fit. Every matchup a user can query is dated after the training window.

<!-- docs-truth: metrics-end -->

Two caveats on the numbers above, both recorded rather than hidden:

- Log loss 0.6173 misses the pre-registered gate of 0.615 by 0.0023. It was not retuned to
  fit, because tuning against the holdout is the defect the rebuild exists to remove.
- This model has never been scored against a betting line, because there is no odds data in
  this repository. Betting markets are often cited in the high 60s straight up, but that figure
  is not measured here and nothing in the build can check it, so it is an expectation rather
  than a result. Straight-up accuracy is in any case not what decides whether a wager wins.
  Treat any similar project claiming much more as broken rather than brilliant.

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
                          features, train, explain, api (bundle loading), and
                          evaluate (the backtest record and the interval
                          report), replay (the old pipeline against the new
                          one) and experiments (the pre-registered sweeps),
                          which are together over half of its 10,886 lines
    api/app.py            Flask API (binds 127.0.0.1:5000)
    tests/                pytest suite, 22 modules, including leakage,
                          train/serve parity and docs truth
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

## What the API serves

| Route | Method | What it answers |
|---|---|---|
| `/` | GET | the route list, with methods: the cheapest API documentation there is |
| `/api/health` | GET | whether the bundle loaded, plus a probe prediction through the real serving path |
| `/api/model` | GET | the model card, the holdout metrics and the 10-bin reliability table |
| `/api/teams` | GET | all thirty teams with record, Elo and rank, as of the snapshot |
| `/api/predict` | POST | one matchup, with the factor breakdown, the rotation and the limitations |
| `/api/predict/batch` | POST | several matchups in one request, through the same path as the single one |
| `/api/track-record` | GET | the backtest record artifact as the bundle holds it, with its own reason for any part it cannot serve |
| `/api/coverage` | GET | the bucket-coverage artifact, and its own verdict on whether an interval may be drawn |

The last two return `available: false` rather than an error when a bundle predates the
artifact, so the front end hides a panel instead of showing a failure.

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

The serving bundle **is** committed, and a fresh clone runs. Each build directory carries a
pickle-free text format, `model.json` (coefficients, intercept, scaler, Platt pair) and
`team_state.json` (thirty rows of serving state), both checksummed over their payload, both
tracked in git alongside `feature_spec.json`, `metrics.json`, `metadata.json` and the `CURRENT`
pointer. `nba/api/bundle.py` prefers the text format and only falls back to the pickles, which
are also tracked for older builds. Loading the text bundle executes nothing, which is the point:
the files are in git, CI opens them, and a swapped pickle would have run its own code on the
runner. `python -m nba.bundle_format check` verifies a bundle without starting the API.

Retraining is a different matter: it needs the large files under `Back-End/data/`, which are
not in git and arrive outside it.

## Documentation

- [START_HERE.md](START_HERE.md): setup, usage, honest limits. The single entry point.
- [docs/REBUILD_NOTES.md](docs/REBUILD_NOTES.md): the measured record, defect by defect.
- [docs/ARCHITECTURE_PLAN.md](docs/ARCHITECTURE_PLAN.md): the plan the rebuild was built to.
- [docs/PROJECT_STRUCTURE.md](docs/PROJECT_STRUCTURE.md): current directory layout.
- [docs/README.MD](docs/README.MD): index of `docs/`, marking which files are historical.
- [docs/DATA-PROVENANCE.md](docs/DATA-PROVENANCE.md): where the data came from, what is not
  known about it, and the manifest that detects a changed input file.
- [SECURITY.md](SECURITY.md): the posture of a local, loopback, single-user app, written as
  choices rather than left as oversights.
- [LICENSE](LICENSE): MIT, for the code.
- [Back-End/README.md](Back-End/README.md): backend commands and API endpoints.
- [Front-End/README.md](Front-End/README.md): the app's structure and the rules it is held to.
- [docs/INSTALL_NODEJS.md](docs/INSTALL_NODEJS.md): Node and npm, for the front end only.

## Keeping these numbers honest

`Back-End/tests/test_docs_truth.py` parses the table in this file and asserts every figure
matches the `CURRENT` bundle's `metrics.json`. If a retrain moves a metric and this README is
not updated, that test fails. It skips when `artifacts/CURRENT` is absent.

## Scope and disclaimer

Personal project, educational use. The code is MIT licensed; see [LICENSE](LICENSE). That
covers the code and nothing else: the input data's own terms are a separate question, recorded
in [docs/DATA-PROVENANCE.md](docs/DATA-PROVENANCE.md), which states plainly what is known about
where the files came from and what is not.

NBA team names and three-letter codes appear in the interface because a prediction has to say
who it is about. The team logos and the league wordmark were removed: they are trademarks and
copyrighted artwork that this repository has no licence to redistribute, and the MIT licence on
the code grants nothing over them. Teams are identified by their code on their own colour
instead.

Nothing here is betting advice. The interface says so where the number is, not only in a
footer, and points at the National Council on Problem Gambling's helpline.
