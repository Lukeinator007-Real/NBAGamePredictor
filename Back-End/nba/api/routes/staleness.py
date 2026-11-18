"""How stale the served state is, as a number.

Moved out of `api/app.py` so that `/api/health` and the prediction payload
share one implementation. They did not: `/api/health` reported
`state_age_days` and the prediction payload, which is the response a real
client actually fetches, carried only the raw `state_as_of` date (round 2,
section 8B).
"""
from __future__ import annotations

import pandas as pd


def state_age_days(b):
    """Age of the served state in days, or None if the date cannot be read.

    Reported because a monitor cannot act on a date embedded in a sentence,
    and because the snapshot can be a long way behind today. It is deliberately
    NOT part of the status: staleness is a property of the DATA, while healthy
    and unhealthy here are claims about whether the model can answer at all.
    Mixing them would make the endpoint read unhealthy on a machine whose model
    is working perfectly.
    """
    try:
        as_of = pd.Timestamp(b.meta.get("state_as_of"))
        if as_of is pd.NaT or pd.isna(as_of):
            return None
        now = (pd.Timestamp.now(tz=as_of.tz) if as_of.tz is not None
               else pd.Timestamp.now())
        return float((now - as_of).total_seconds()) / 86400.0
    except Exception:                         # noqa: BLE001 - never break health
        return None
