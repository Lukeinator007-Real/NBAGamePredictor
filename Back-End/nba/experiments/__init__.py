"""Validation-block experiments. Reads everything, changes nothing.

This package answers the "UNSWEPT" notes in `nba/config.py` and the open
questions in `docs/ARCHITECTURE_PLAN.md`. It measures; it does not apply. No
module in here writes to `nba/config.py`, retrains the shipped model or touches
`Back-End/artifacts`. The only thing it writes is a report under
`Back-End/reports/`.

THE HOLDOUT IS CLOSED. Seasons 2021 to 2024 are not read by anything in this
package, in any role. See `guard.py`, which enforces that three separate ways,
and `Back-End/tests/test_experiments.py`, which asserts it.

Layout:

  guard.py          the holdout exclusion, and the reason for it
  paired.py         paired per-season deltas, standard errors, multiplicity
  harness.py        one walk-forward over the validation block, reusing
                    nba.train.train.walk_forward
  features.py       candidate interaction terms, each with its basketball claim
  inputs.py         rebuilding Elo and the rotation rollup at other constants
  sweeps.py         the four sweeps and the report writer (python -m
                    nba.experiments.sweeps)
"""
