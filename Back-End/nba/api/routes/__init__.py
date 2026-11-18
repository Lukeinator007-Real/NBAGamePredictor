"""The serving layer, decomposed. Was zero bytes, tracked, and imported by nothing.

WHY THIS PACKAGE NOW HOLDS CODE (round 2, regression 29). `Back-End/api/app.py`
went from 323 lines to 1,976 between the review rounds with no decomposition,
while this package sat empty and tracked, an intention nobody had acted on for
two rounds. The reviewer's instruction was either to fill it or to delete it.

WHAT IS IN HERE, and the rule that decided it. A module belongs here when it is
a pure function of its arguments: no Flask, no request, no module-level mutable
state. That rule is what makes the move safe to do in one commit without
changing behaviour, and it is also what makes these modules testable without a
bundle or a client.

    shaping.py   payload dict -> HTTP body. `_num`, `_coerce_json`, `_emit`,
                 `_err`, and the non-finite contract they enforce.
    support.py   the out-of-support report: standardised distance from the
                 training mean, and what the response is allowed to claim.
    roster.py    the player table, and the gate that refuses a degenerate
                 rotation rather than serving a confident all-zero differential.
    matchup.py   team codes, the pick-strength bands, request validation, the
                 schedule and player-layer honesty helpers, and the whole
                 single-matchup serving path as a dict, shared by
                 /api/predict and /api/predict/batch.
    model_meta.py what the bundle says about its own measurement: the holdout
                 block with its standard errors, and the calibration block
                 derived from metadata rather than asserted.
    errors.py    the two typed exceptions the serving path raises.
    staleness.py how old the served state is, as a number both routes report.

WHAT IS NOT IN HERE, stated so the next reader does not have to measure it.
The route functions themselves, the bundle cache and the startup validation are
still in `api/app.py`. That is not because they are in the right place; it is
because the bundle cache's module-level names (`load_current`, `BUNDLE`,
`BUNDLE_LOAD_ATTEMPTS`, `STARTUP_BUNDLE_ERROR`) are read and replaced in place
by the API test modules, so moving them is a test change rather than a code
move, and the brief for this batch was to move code without changing
behaviour. `api/app.py` re-exports every name this package defines, so nothing
that reached for `api.app._num` had to change.

`create_app` lives in `api/app.py` beside the globals it has to install.
"""
from __future__ import annotations

from .roster import (PLAYERS_PER_SIDE, ROSTER_NUMERIC_FIELDS, UNLISTED_STATUS,
                     _player_rows, _rotation_problem)
from .shaping import (_coerce_json, _coerce_node, _emit, _err, _num,
                      _trail_path)
from .staleness import state_age_days
from .support import _extrapolation, _sigma_row, _sigma_scan

__all__ = [
    "PLAYERS_PER_SIDE", "ROSTER_NUMERIC_FIELDS", "UNLISTED_STATUS",
    "_coerce_json", "_coerce_node", "_emit", "_err", "_extrapolation",
    "_num", "_player_rows", "_rotation_problem", "_sigma_row", "_sigma_scan",
    "_trail_path", "state_age_days",
]
