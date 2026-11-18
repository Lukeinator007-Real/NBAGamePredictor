# After a training run

What `nba.train.run_training` produces and what to do with it. Current as of 2026-11-18.

Earlier versions of this document described the pre-rebuild pipeline: `saved_models/model.pkl`,
`scaler.pkl`, `feature_columns.pkl` and a `reports/` folder of correlation and importance CSVs.
None of that is produced any more. `saved_models/` does not exist.

## Step 1: what the run wrote

```powershell
cd Back-End
.\.venv\Scripts\python.exe -m nba.train.run_training
```

The run prints a walk-forward evaluation, then writes one directory,
`Back-End/artifacts/<build_id>/`:

| File | Contents |
|---|---|
| `metrics.json` | validation and holdout blocks: `n`, `log_loss`, `brier`, `brier_skill`, `ece`, `auc`, `accuracy`, `always_home`, plus reliability bins and per-season rows, and the matching raw Elo baseline blocks |
| `metadata.json` | `build_id`, model name, `created_utc`, ordered `feature_names`, `spec_hash`, fitted `coefficients`, `intercept`, `scaler_mean`, `scaler_scale`, `train_window`, `calibration_season`, `state_as_of`, `latest_season`, honesty `notes` |
| `feature_spec.json` | the feature specification the bundle was built from |
| `model.json` | the model card: coefficients, intercept, scaler and Platt pair, checksummed over the payload |
| `team_state.json` | precomputed serving state, one entry per team, same envelope |

All of these are tracked, so a fresh clone can serve. The build writes no `.pkl` file and
`nba/api/bundle.py` cannot read one: the fallback that used to unpickle `model.pkl`,
`calibrator.pkl` and `team_state.pkl`, and the `convert` command that rewrote them as text, are
both gone. Fourteen pickled artifacts are still reachable in git history and the owner decided
against rewriting history, so the loading capability went instead, which makes a historical
checkout plus a pickle inert. A build that predates the text format therefore cannot be served
by a pointer flip; retrain it. `python -m nba.bundle_format check` verifies a bundle's
checksums, compares `model.json` against `metadata.json` and scores one fixed vector, all
without starting the API.

Finally the run atomically replaces `Back-End/artifacts/CURRENT` with the new build id.
Rollback is a pointer flip and deletes nothing: write the previous build id back into
`CURRENT`.

## Step 2: read the numbers

```powershell
cd Back-End
.\.venv\Scripts\python.exe -c "import json; from pathlib import Path; a=Path('artifacts'); b=a/(a/'CURRENT').read_text().strip(); m=json.loads((b/'metrics.json').read_text()); print(b.name); print(json.dumps({k:{i:j for i,j in v.items() if i!='reliability'} for k,v in m.items() if isinstance(v,dict)}, indent=2))"
```

Check, in this order:

1. **Does it beat the raw Elo formula?** Compare `holdout` against `holdout_elo`. This is the
   "has it learned anything" gate, and `run_training` raises if it fails.
2. **Does it beat always-home?** `holdout.always_home` is the home win rate. The log loss floor
   is the base-rate entropy at that rate, 0.6875 at 0.5530, not 0.693.
3. **The pre-registered gates**, in `nba/config.py`: `MAX_HOLDOUT_LOGLOSS = 0.615` and
   `MIN_HOLDOUT_ACCURACY = 0.655`. These are printed but not enforced, so read them yourself.
   The shipped build misses the log loss gate by 0.0026 and that is recorded rather than tuned
   away.
4. **Calibration.** `ece` plus the `reliability` bins. A bin whose `observed_rate` is far from
   its `predicted_mean` on a decent `n` is the thing to chase.
5. **Per-season spread.** `holdout_per_season` shows which season is carrying the loss. For the
   shipped build it is 2022, at log loss 0.6420.

A result above roughly 0.72 accuracy on a full season is a leakage bug, not a result. Run the
leak checks before reporting it to anyone.

## Step 3: update the documented numbers

Any document that quotes a metric has to name the build id and the date it was read. If the
headline numbers moved, update `README.md` and `START_HERE.md` in the same commit as the
retrain.

`Back-End/tests/test_docs_truth.py` parses the headline table in `README.md` and asserts it
matches the `CURRENT` bundle, so a drift here fails the suite rather than sitting unnoticed.

```powershell
cd Back-End
.\.venv\Scripts\python.exe -m pytest tests\ -q
```

## Step 4: start the app

```powershell
cd Back-End
.\.venv\Scripts\python.exe api\app.py
```

Then in a second terminal:

```powershell
cd Front-End
npm start
```

Confirm the server picked up the new build:

```
GET http://127.0.0.1:5000/api/health   ->  {"status":"healthy","model_loaded":true,"build_id":...}
GET http://127.0.0.1:5000/api/model    ->  coefficients, train window, holdout block, notes
```

The `build_id` in those responses should be the one the run just promoted.

## Troubleshooting

**Server exits at startup.** It loads the bundle before binding a port. Either
`artifacts/CURRENT` is missing, or the build directory it names has neither the text bundle
(`model.json` and `team_state.json`) nor the three pickles, or a checksum in the text bundle
does not match its payload, which fails closed on purpose. `python -m nba.bundle_format check`
says which.

**Training cannot find its inputs.** It reads `data/interim/`. Build those with
`scripts\refresh_state.py --rebuild`, which needs `data/raw` and `data/processed`.

**Frontend cannot connect.** The API is loopback only on port 5000. Check `/api/health` in a
browser first.

**Every matchup looks similar.** Two of the nine features, `D_rest` and `D_b2b`, are constant
at serve time in the current build, so they contribute the same amount to every prediction.
Known open defect, not a training problem.

## See also

- [../README.md](../README.md): the headline numbers and what they mean
- [REBUILD_NOTES.md](REBUILD_NOTES.md): the measured record and the decisions behind it
- [ARCHITECTURE_PLAN.md](ARCHITECTURE_PLAN.md): the protocol the training obeys
