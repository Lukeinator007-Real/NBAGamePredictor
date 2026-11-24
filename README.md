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
It also shows a breakdown by strength label, so "Strong" can be checked against how often
Strong was right rather than taken on the word, and the list of the games it got most wrong.
Both need a per-game backtest record, and the promoted bundle carries one: all 4,913 holdout
predictions are persisted in `track_record.json`, which is also what makes every future tier
table, misses list and paired comparison rebuildable without rescoring anything. A bundle
that lacks the record still ships both tables, with `available: false` and a reason of its
own, and the app prints that reason where the table would be rather than rendering nothing.
The matchup and any what-if line-up live in the URL, so a prediction can be linked or
bookmarked, and there is a one-click plain-text summary that carries the caveats with it.

![The app as it opens: a worked prediction, the factors behind it, and how old the data is](docs/images/landing.jpg)

The page opens on a real prediction rather than an empty form, and the orange line is the app
saying how stale its own data is before anyone asks.

Single entry point for setup and usage: **[START_HERE.md](START_HERE.md)**.

## What is unusual about this project

Most of the work here went into not overclaiming, and the evidence of that is in the
repository rather than in the app.

- **A feature that had to earn its place, and failed once first.**
  `Back-End/nba/evaluate/intervals.py` builds three probability-interval constructions and
  measures leave-one-season-out coverage against a floor set before the measurement. The naive
  construction covered 0.55 against a nominal 0.95 and was rejected. An earlier build reached
  0.8571, missed the 0.90 floor, recorded `decision: "neither"` and shipped no interval at all.
  The current build measures 0.9250 over 40 pairs, clears the floor and ships. The artifact
  then argues against over-reading its own number, because that estimate rests on 2 degrees of
  freedom.
- **The holdout is opened against a pre-registration, not a hunch.** Every opening needs its
  change, its falsifiable hypotheses and its decision rule written in `docs/HOLDOUT-LEDGER.md`
  BEFORE the code exists. That rule has already vetoed one change whose result looked good.
- **The documentation fails the build when it drifts.** `Back-End/tests/test_docs_truth.py`
  reads the tables in these documents and asserts every figure, path and line count against the
  shipped artifact, so a stale number here breaks CI rather than quietly misleading a reader.
- **The app is adversarially tested, and the report is in the repository.**
  `docs/reviews/2026-11-23/STRESS-TEST.md` records 168 deliberately malformed requests with no
  HTML error page and no 5xx, the behaviour under concurrency, and a ranked list of what a
  first-time visitor actually hits.

## Measured performance

<!-- docs-truth: metrics-begin holdout,validation log_loss accuracy brier auc ece -->
All figures below are read from
`Back-End/artifacts/20261119T003555Z_specc08071dc/metrics.json` and `metadata.json`, the
bundle named by `Back-End/artifacts/CURRENT`.

**Build id `20261119T003555Z_specc08071dc`, figures as of 2026-11-19.**

Holdout: seasons 2021, 2022, 2023 and 2024, opened once, 4,913 regular-season games.

| Metric | Shipped model | Raw Elo formula | Always pick home |
|---|---|---|---|
| Accuracy | 0.6574 | 0.6483 | 0.5530 |
| Log loss | 0.6176 | 0.6273 | 0.6875 |
| Brier | 0.2145 | 0.2188 | n/a |
| AUC | 0.7082 | 0.6971 | n/a |
| ECE | 0.0129 | 0.0278 | n/a |

Brier skill against the base rate: 0.1322. The always-home log loss is the base-rate entropy
at a home win rate of 0.5530, which is the floor any probabilistic model has to beat.

**How many of those digits are real.** The four decimals above are the precision `metrics.json`
stores, not the precision the measurement resolves. Scored one season at a time, the four
holdout seasons give a standard error of the mean of 0.0104 on log loss, 0.0045 on Brier,
0.0174 on AUC and 0.0078 on accuracy, so the third decimal is the last one that means anything
and often the second is. Accuracy's own interval is already in the bundle:
`track_record.json` records Wilson bounds of 0.6441 to 0.6706 around 0.6574. The app prints
each figure at the precision its interval supports and shows the interval beside it. This
build also carries per-game standard errors in `metrics.json` (`log_loss_se`, `brier_se`,
`auc_se`, `accuracy_se`), which are the smaller of the two measures; the older bundles on disk
predate them and the API says which measure it is serving rather than blending the two.

**The calibration gap is pooled, and one season is worse than that.** The 0.0129 in the table
is measured over all 4,913 games at once. Recomputed one season at a time it is 0.0220, 0.0474,
0.0350 and 0.0159, a mean of 0.0301, which is 2.3 times the pooled figure. Someone reading one
season's predictions faces the per-season number, so the app shows the range and labels which
is which. The rows were already in `metrics.json` under `holdout_per_season`.

Validation (seasons 2013 to 2020, 9,519 games, where all tuning happened): log loss 0.6076,
accuracy 0.6675, Brier 0.2103, AUC 0.7166, ECE 0.0087.

The shipped weights are fitted on seasons 2000 to 2024 (30,017 games) after the holdout was
scored, with Platt calibration on season 2025. Holdout games are therefore in-sample for the
final weights: the holdout numbers estimate the recipe, measured walk-forward, not that
particular fit. Every matchup a user can query is dated after the training window.

<!-- docs-truth: metrics-end -->

Four caveats on the numbers above, all recorded rather than hidden:

- Log loss 0.6176 misses the pre-registered gate of 0.615 by 0.0026. It was not retuned to
  fit, because tuning against the holdout is the defect the rebuild exists to remove.
- **This build is slightly LESS accurate than the one it replaced, measurably so, and it
  shipped anyway.** The previous build (`20261118T162425Z_c08071d`) and this one were scored
  on the same four holdout seasons, so the comparison is a paired one. Fed to the project's
  own paired test (`Back-End/nba/experiments/paired.py`), accuracy fell by 0.00345, a
  standard error of 0.00063 and t = -5.50. It fell in all four of the four seasons, which is
  why a drop that small resolves at all: on 4,913 games it is about 17 calls changed, and the
  headline figure moves from 66.1 percent to 65.7 percent. That is not noise and this
  document does not present it as noise. Every measure of probability quality is a different
  story and all of it is inside the noise by the two-standard-error rule that module itself
  defines: the log loss delta is +0.00030 with a standard error of 0.00032, the ECE delta is
  -0.00150 with a standard error of 0.00136, Brier is +0.000125 against 0.000125 and AUC is
  -0.000475 against 0.000511. The per-season calibration spread narrowed at both ends. So the
  probabilities are as good as they were and the thresholded view of them is slightly worse.
  The change was never justified on accuracy. It was justified on correctness: the player
  plus-minus channel was substantially re-measuring team strength that Elo already carried,
  correlated 0.8442 with pre-game Elo, and making it team-relative dropped that to 0.3151
  while the only interactive feature in the product started ranking each team's best player
  first in its own mark-out ordering instead of third. `docs/HOLDOUT-LEDGER.md` is the
  pre-registration, the result and the reasoning, written before the holdout was opened.
  `Back-End/tests/test_docs_truth.py` recomputes the paired deltas from the two bundles and
  fails if this paragraph drifts from them.
- **Nothing in the table measures the calibrator that actually ships.** Every evaluated fold
  fits its Platt calibrator on a complete prior season of about 1,230 games. The shipped
  artifact fits it on season 2025, whose snapshot ends 2025-12-07, so on roughly seven weeks of
  play. This build is the first to record how many games that was: `metadata.json` carries
  `calibration_n` = 354 and a calibration window of 2025-10-21 to 2025-12-07, where the older
  bundles recorded only `calibration_season`, and the API reports the count as unknown for
  those rather than guessing. The 0.0129 therefore describes the method, not that particular
  calibrator, and 354 games is a thin fit by the standard the folds were measured to.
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
                          about a third of its 17,161 lines
    api/app.py            Flask API (binds 127.0.0.1:5000)
    tests/                pytest suite, 43 modules, including leakage,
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

On `/api/coverage`, and on an interval the interface still does not draw. The artifact
measures the construction it would ship, leave-one-season-out, and publishes its own verdict.
That verdict moved with this build, and the move is recorded here rather than quietly adopted.
The build this one replaced measured 0.8571 over 28 (bucket, season) pairs, under the 0.90
accept floor, and refused. This one measures **0.9250 over 40 pairs**, at or above the floor,
so the artifact's `decision` reads `bucket_coverage` and `render_interval_in_ui` is true. The
extra pairs come from the per-game holdout predictions this build persists, which give ten
buckets where there were seven.

Nothing in the interface changed, because nothing in the front end reads that flag. The app
prints the descriptive bucket statement, which attaches no confidence level at all, and it
prints that whatever the verdict says. **Drawing a band is a decision nobody has taken, and a
measurement crossing a floor is not that decision.** The caution the earlier refusal rested on
is also unanswered: the widening term is still a quantile times a between-season standard
deviation estimated from three seasons, which is two degrees of freedom, so the figure is
still sensitive to a quantile this module does not argue for. Recomputed from this artifact's
own `season_rates`, coverage is 0.9250 at the standard normal quantile, 0.9500 at t(3) and
0.9750 at t(2). All three now clear the floor and none of them reaches the 0.95 a band would
be labelled with. What would settle it is more seasons.
`Back-End/tests/test_intervals.py` recomputes all three from the artifact and asserts that the
published decision is what comparing them against the published floor implies.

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
