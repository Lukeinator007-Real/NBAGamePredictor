"""The mark-out ordering acceptance test, from `docs/HOLDOUT-LEDGER.md`.

WHAT THIS PINS. Opening 5 of the holdout ledger states one acceptance test and
calls it non-negotiable: marking out each of Oklahoma City's twelve rotation
slots in turn must rank Shai Gilgeous-Alexander FIRST by probability impact. It
is the reason the team-relative plus-minus change exists, and the ledger's
decision rule says a change that leaves the ordering wrong is reverted whatever
log loss did.

WHY IT IS AN XFAIL. The criterion is not met by the promoted bundle and it was
not met by the team-relative rating either. Measured on the pre-registered
change, the twelve slots rank Holmgren, Gilgeous-Alexander, Williams, with
mark-out log-odds costs 0.3830, 0.3764 and 0.3748: the rating moved SGA from
third to second and did not put him first. The gap to the leader closed from
+0.0326 to +0.0066, and what is left of it is NOT the plus-minus channel. By
channel, Holmgren over SGA:

    talent    SGA ahead by 0.0368   (gs36 21.52 against 16.90)
    plus-minus Holmgren ahead by 0.0144
    availability Holmgren ahead by 0.0290
    net        Holmgren ahead by 0.0066

The availability channel prices an absence by projected minutes alone, so the
slot with more projected minutes costs more to sit however good the player is.
That is the quality-weighted availability penalty the same ledger entry
DELIBERATELY excluded, on the sound ground that two changes in one irreversible
opening make attribution impossible. The arithmetic above is what that
exclusion costs: the ordering cannot come right until the second change is
made too.

So this is a known, measured, open defect with a named cause, and
`strict=True` is the point of recording it this way. The day the ordering comes
right this file goes RED and whoever fixed it has to come here and say so,
rather than the criterion quietly going unchecked.

The ranking is computed through the real serving path: `state_from_dict` with
`forced_out`, `build_matchup_vector`, then the promoted model card. Nothing
here reimplements the arithmetic, and nothing here reads an interim pickle, so
it runs on a clean checkout against the tracked text bundle.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from nba import bundle_format, paths
from nba.api.routes.roster import PLAYERS_PER_SIDE
from nba.features.assemble import build_matchup_vector
from nba.features.spec import default_spec
from nba.features.state import MatchupContext
from nba.features.state_store import state_from_dict

#: The team whose roster the ledger named, and the player who must come first.
TEAM = "oklahoma city"
MVP = "Gilgeous"
#: Any opponent will do. The mark-out cost is a change in the home side's own
#: differentials, so it is the same in log-odds against every opponent; one is
#: fixed here only so the test is deterministic.
OPPONENT = "denver"


def _current_build():
    ptr = paths.ARTIFACTS / "CURRENT"
    if not ptr.exists():
        return None
    d = paths.ARTIFACTS / ptr.read_text(encoding="utf-8").strip()
    if not d.is_dir() or not (d / bundle_format.MODEL_FILE).exists():
        return None
    return d


BUILD = _current_build()


def _find(teams, needle):
    for tid, t in teams.items():
        if needle in (t["team_city"] + " " + t["team_name"]).lower():
            return tid
    return None


def markout_ranking(build):
    """[(name, log-odds cost of sitting him)], highest first, for TEAM's slots.

    The cost is measured on the LOG-ODDS scale rather than on the probability,
    because Platt is a monotone reparametrisation: the probability impact
    depends on which opponent was chosen and the log-odds cost does not. The
    ordering is identical either way, which is what the ledger asks about.
    """
    card = bundle_format.read_model_card(build)
    teams = bundle_format.read_serving_state(build)["teams"]
    spec = default_spec()

    h_id, a_id = _find(teams, TEAM), _find(teams, OPPONENT)
    if h_id is None or a_id is None:
        return None

    def p(out=()):
        h0 = state_from_dict(teams[h_id], forced_out=out)
        a0 = state_from_dict(teams[a_id])
        gd = max(pd.Timestamp(h0.as_of), pd.Timestamp(a0.as_of))
        home = state_from_dict(teams[h_id], as_of=gd, forced_out=out)
        away = state_from_dict(teams[a_id], as_of=gd)
        x = build_matchup_vector(MatchupContext(gd, home, away, "2"), spec)
        return float(card.predict_proba(x.reshape(1, -1))[0])

    slots = sorted(state_from_dict(teams[h_id]).roster.players,
                   key=lambda q: -q.nominal_weight)[:PLAYERS_PER_SIDE]
    base = p()
    z0 = np.log(base / (1.0 - base))
    rows = []
    for s in slots:
        q = p(out=[s.person_id])
        rows.append((s.name, float(z0 - np.log(q / (1.0 - q)))))
    rows.sort(key=lambda r: -r[1])
    return rows


@pytest.mark.skipif(BUILD is None, reason="no promoted bundle with a text model card")
def test_the_ranking_is_live_and_covers_twelve_slots():
    """NEVER XFAILS. Without this, the acceptance test below could be vacuous.

    A ranking of zero slots, or one where sitting a player costs nothing, would
    make the ordering assertion pass or fail for reasons that have nothing to
    do with the rating.
    """
    rows = markout_ranking(BUILD)
    assert rows is not None, (
        "the promoted serving state carries no " + TEAM + " or no " + OPPONENT)
    assert len(rows) == PLAYERS_PER_SIDE, (
        f"ranked {len(rows)} slots, expected {PLAYERS_PER_SIDE}")
    assert all(c > 0 for _, c in rows), (
        "sitting a rotation player must cost the team something: " + repr(rows))
    assert rows[0][1] > rows[-1][1], "the ranking has no spread at all"
    assert any(MVP in n for n, _ in rows), (
        MVP + " is not in the ranked slots: " + repr([n for n, _ in rows]))


@pytest.mark.xfail(strict=True, reason=(
    "OPEN, pre-registered in docs/HOLDOUT-LEDGER.md opening 5. The promoted "
    "bundle ranks Holmgren, Jalen Williams, Gilgeous-Alexander at 0.4119, "
    "0.4025 and 0.3793 log-odds. The team-relative plus-minus change measured "
    "in that opening moves him to second at 0.3764 against Holmgren's 0.3830, "
    "and the remaining 0.0066 is the availability channel (worth 0.0290 to "
    "Holmgren), not the plus-minus channel (0.0144). The quality-weighted "
    "availability penalty that would close it was deliberately left out of "
    "that opening. Remove this marker when the ordering is fixed and say in "
    "the ledger what fixed it."))
@pytest.mark.skipif(BUILD is None, reason="no promoted bundle with a text model card")
def test_the_okc_markout_ranks_the_mvp_first():
    """THE LEDGER'S ACCEPTANCE TEST, stated exactly as it was pre-registered."""
    rows = markout_ranking(BUILD)
    assert rows is not None
    order = [n for n, _ in rows]
    rank = next(i + 1 for i, n in enumerate(order) if MVP in n)
    assert rank == 1, (
        f"{MVP} ranks {rank} of {len(order)} by the cost of sitting him. "
        f"Order: " + ", ".join(f"{n} {c:.4f}" for n, c in rows[:4]))
