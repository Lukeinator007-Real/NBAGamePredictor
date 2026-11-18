# docs/ index

Index of this folder, as of 2026-11-18. The project was rebuilt in September 2026 and some
documents here describe the design that rebuild replaced. Each entry says which.

The single entry point for setup and usage is [../START_HERE.md](../START_HERE.md). The
authoritative source for any metric is the artifact bundle named by
`Back-End/artifacts/CURRENT`, currently `20260908T202607Z_c08071d`.

## Current

| File | What it is |
|---|---|
| [ARCHITECTURE_PLAN.md](ARCHITECTURE_PLAN.md) | The plan the rebuild was built to. Design intent, measured ablations, pre-registered gates. Numbers in it are the plan's own measurements, not the shipped bundle's. |
| [REBUILD_NOTES.md](REBUILD_NOTES.md) | The running measured record: the defects found in the old pipeline, what was tried, what was dropped and why, and the final holdout table. |
| [PROJECT_STRUCTURE.md](PROJECT_STRUCTURE.md) | Current directory layout, file by file. |
| [QUICK_START.md](QUICK_START.md) | The short command list for the current pipeline. |
| [NEXT_STEPS_AFTER_TRAINING.md](NEXT_STEPS_AFTER_TRAINING.md) | What a training run produces and what to do with it. |
| [PYCHARM_SETUP.md](PYCHARM_SETUP.md) | PyCharm interpreter configuration. |
| [INSTALL_NODEJS.md](INSTALL_NODEJS.md) | Node.js installation, long form. |
| [QUICK_INSTALL_NODEJS.md](QUICK_INSTALL_NODEJS.md) | Node.js installation, short form. |
| [QUICK_FIX_NODEJS.md](QUICK_FIX_NODEJS.md) | Node.js and npm troubleshooting. |

## Historical

These describe the pre-rebuild design. They are kept as a record of what was replaced and why.
Do not follow their instructions: the scripts they name read and write the read-only data tree
and train a model with known leakage.

| File | What it is |
|---|---|
| [COMPREHENSIVE_MODEL_APPROACH.md](COMPREHENSIVE_MODEL_APPROACH.md) | The pre-rebuild XGBoost approach, in its own words. |
| [FUTURE_IMPROVEMENTS.md](FUTURE_IMPROVEMENTS.md) | Feature ideas written against the pre-rebuild pipeline. Several were later built, measured or ruled out. |

## Not edited

`reviews/` holds the audit record, one file per reviewer plus a chair's summary. It is a
point-in-time record and is never edited after the fact.
