# docs/ index

Index of this folder, as of 2026-11-19. The project was rebuilt in September 2026 and some
documents here describe the design that rebuild replaced. Each entry says which.

The single entry point for setup and usage is [../START_HERE.md](../START_HERE.md). The
authoritative source for any metric is the artifact bundle named by
`Back-End/artifacts/CURRENT`, currently `20261119T003555Z_specc08071dc`. Do not quote a figure from
any document here without checking it against that bundle: these pages record what was
measured when they were written, and the bundle is what is being served now.

## Current

| File | What it is |
|---|---|
| [ARCHITECTURE_PLAN.md](ARCHITECTURE_PLAN.md) | The plan the rebuild was built to. Design intent, measured ablations, pre-registered gates. Numbers in it are the plan's own measurements, not the shipped bundle's. |
| [REBUILD_NOTES.md](REBUILD_NOTES.md) | The running measured record: the defects found in the old pipeline, what was tried, what was dropped and why, and the final holdout table. |
| [PROJECT_STRUCTURE.md](PROJECT_STRUCTURE.md) | Current directory layout, file by file. |
| [QUICK_START.md](QUICK_START.md) | The short command list for the current pipeline. |
| [NEXT_STEPS_AFTER_TRAINING.md](NEXT_STEPS_AFTER_TRAINING.md) | What a training run produces and what to do with it. |
| [PYCHARM_SETUP.md](PYCHARM_SETUP.md) | PyCharm interpreter configuration. |
| [INSTALL_NODEJS.md](INSTALL_NODEJS.md) | Node.js and npm for the front end, including what to do when it will not start. The only Node page here. |
| [DATA-PROVENANCE.md](DATA-PROVENANCE.md) | Where the data came from, what may be redistributed, and the manifest that detects a changed file. |

## Historical

These describe the pre-rebuild design. They are kept as a record of what was replaced and why.
Do not follow their instructions: the scripts they name read and write the read-only data tree
and train a model with known leakage.

| File | What it is |
|---|---|
| [COMPREHENSIVE_MODEL_APPROACH.md](COMPREHENSIVE_MODEL_APPROACH.md) | The pre-rebuild XGBoost approach, in its own words. |
| [QUICK_INSTALL_NODEJS.md](QUICK_INSTALL_NODEJS.md) | A second, drifted copy of the Node install steps. Superseded by INSTALL_NODEJS.md. |
| [QUICK_FIX_NODEJS.md](QUICK_FIX_NODEJS.md) | Node troubleshooting from before the rebuild, naming batch files at paths they no longer sit at. Superseded by INSTALL_NODEJS.md. |
| [FUTURE_IMPROVEMENTS.md](FUTURE_IMPROVEMENTS.md) | Feature ideas written against the pre-rebuild pipeline. Several were later built, measured or ruled out. |

## Elsewhere in the repository

| File | What it is |
|---|---|
| [../README.md](../README.md) | The front door: what the model is, the measured holdout table, and the layout. |
| [../START_HERE.md](../START_HERE.md) | Setup, usage and honest limits. The single entry point. |
| [../SECURITY.md](../SECURITY.md) | The security posture of a local, single-user, loopback app, stated as choices rather than left as oversights. |
| [../LICENSE](../LICENSE) | MIT, for the code in this repository. |

## Not edited

`reviews/` holds the audit record, one file per reviewer plus a chair's summary. It is a
point-in-time record and is never edited after the fact.
