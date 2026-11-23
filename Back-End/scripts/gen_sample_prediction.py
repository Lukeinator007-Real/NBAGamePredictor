"""Capture one real POST /api/predict body, and regenerate the front end's fixture from it.

WHY THIS EXISTS

``Front-End/src/lib/samplePrediction.js`` is the payload the entire front-end
suite renders against. Its own header says that keeping the field names
identical to the server's is the whole point of having it, and by the time this
script was written it had drifted from the server in at least six fields: a
team ``record`` as a string where the server sends ``{"w": .., "l": ..}``,
measured rest where the server now withholds it, pre-refit holdout figures, a
feature count of 14 against 9, a training window of 2015-2023 against
2000-2024, and a ``confidence_tier`` string the backend can no longer emit.

The cost of that drift is not cosmetic. Every defensive reader in
``Front-End/src/lib/predictionFields.js`` falls back when a field is missing or
the wrong type, so a drifted fixture renders the app in its FALLBACK
configuration on every test while production takes the untested primary
branches. The team record was the visible symptom: the reader accepted a string
only, so the line rendered for nobody on any of the 870 ordered pairs.

So the fixture is no longer written by hand. This script captures a body
through the Flask test client, which is the same ``_predict_payload`` the HTTP
route runs, writes it to ``Back-End/tests/fixtures/predict_bos_den.json``, and
renders the JavaScript module from that JSON. ``test_frontend_contract.py``
then asserts both halves: that a freshly served body still has the captured
shape, and that the checked-in JavaScript is exactly what this script renders
from the checked-in JSON. Drift fails a build instead of quietly moving the
whole front-end suite onto its fallback branches.

Run it with the repository's interpreter from anywhere:

    python Back-End/scripts/gen_sample_prediction.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

BACK_END = Path(__file__).resolve().parent.parent
REPO = BACK_END.parent
FIXTURE = BACK_END / "tests" / "fixtures" / "predict_bos_den.json"
TARGET = REPO / "Front-End" / "src" / "lib" / "samplePrediction.js"

#: The matchup the fixture is captured for. Boston at home to Denver is the
#: pair every review and every front-end test already talks about, and both
#: teams carry a full twelve-player rotation, so nothing in the players block
#: is short.
HOME, AWAY = "BOS", "DEN"

HEADER = """/**
 * A real POST /api/predict body, captured from the serving path.
 *
 * GENERATED FILE. Do not edit by hand.
 *
 * Source:    Back-End/tests/fixtures/predict_bos_den.json
 * Generator: Back-End/scripts/gen_sample_prediction.py
 *
 * Keeping the field names and the field TYPES identical to the server's is the
 * whole point of having this. It used to be maintained by hand and drifted
 * from the API in at least six fields, which meant 224 front-end tests
 * rendered the app in its fallback configuration on every run while production
 * took the untested primary branches. Back-End/tests/test_frontend_contract.py
 * now asserts that a freshly served body still has this shape, and that this
 * file is exactly what the generator renders from the captured JSON, so the
 * two cannot drift apart again without a build failing.
 *
 * It is deliberately not imported by any component, so it never reaches the
 * bundle.
 */
"""

FOOTER = "\nexport default samplePrediction;\n"


def capture() -> dict:
    """One real body, through the same code the HTTP route runs."""
    # The capture goes through the ROUTE, so the served-prediction ledger would
    # record it. Measured: regenerating the fixture left one row in
    # Back-End/logs/ claiming Boston at home to Denver had been served. The
    # ledger is a record of what this machine answered for somebody, and a
    # maintenance script regenerating a fixture is not that, so it is switched
    # off here for the same reason tests/conftest.py switches it off for the
    # suite. Set before the app is imported, since the flag is read per call.
    os.environ["NBA_PREDICTION_LEDGER"] = "0"
    sys.path.insert(0, str(BACK_END))
    from api import app as app_module  # noqa: E402  (path set above)

    client = app_module.app.test_client()
    resp = client.post("/api/predict", json={"homeTeam": HOME, "awayTeam": AWAY})
    if resp.status_code != 200:
        raise SystemExit(
            "the API refused the capture matchup: "
            + str(resp.status_code) + " " + resp.get_data(as_text=True)[:400])
    return json.loads(resp.get_data(as_text=True))


def render(payload: dict) -> str:
    """The JavaScript module, as text, for a captured payload.

    Plain JSON rather than hand-rolled JavaScript object literals: JSON is a
    subset of JavaScript expression syntax, so the module is valid as it
    stands, and a generator that cannot invent a quoting style is a generator
    that cannot invent a field name either.
    """
    body = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=True)
    return HEADER + "const samplePrediction = " + body + ";\n" + FOOTER


def main() -> None:
    payload = capture()
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=True) + "\n",
        encoding="utf-8")
    TARGET.write_text(render(payload), encoding="utf-8")
    print("wrote " + str(FIXTURE))
    print("wrote " + str(TARGET))


if __name__ == "__main__":
    main()
