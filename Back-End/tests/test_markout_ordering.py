"""The mark-out ordering acceptance test, from `docs/HOLDOUT-LEDGER.md`.

WHAT THIS PINS. The ledger's opening 6 restates one acceptance test and calls
it non-negotiable: marking out each of Oklahoma City's twelve rotation slots in
turn must rank Shai Gilgeous-Alexander FIRST by the cost of sitting him, and it
must do so in BOTH of two ways.

  * PARTICIPATION NORMALISED, every slot at part 1.000. This is the statement
    about the MODEL: it asks what the ratings say, with no weight given to who
    happened to miss a game in the last five.
  * AS SERVED. This is the statement about the PRODUCT: it asks what a person
    clicking the roster today is actually shown.

Both are required, and the reason is the defect opening 5 exposed. Measured on
the shipped model with the arithmetic that shipped it, the normalised roster
ALREADY ranked him first, at 0.4505 against Holmgren's 0.3950, while the served
roster ranked him THIRD at 0.4050 behind Holmgren's 0.4398 and Jalen Williams'
0.4297. He carried a participation rate of 0.800 because he had missed one of
Oklahoma City's previous five games, and a slot's weight is `exp_min * part`,
so a transient absence was moving a criterion that was supposed to be about the
rating. A one-part test would have been satisfied by whichever half happened to
be asked.

After opening 6 (the corrected plus-minus divisor, quality-weighted
availability, and REPLACEMENT_PM36 re-derived at -0.5) he is first on both:
0.5220 against 0.3942 normalised, and 0.4604 against 0.4327 as served.

WHICH BUNDLE THIS RUNS AGAINST, and why that question is load bearing. The
ranking is recomputed through the real serving path, so it combines a build's
COEFFICIENTS with THIS CHECKOUT'S serving arithmetic. Combining an old card
with a new `avail_share` produces a model that never existed and an ordering
that means nothing; a first draft of the opening 6 measurement did exactly that
and reported that the shipped model already passed, which the ledger's recorded
result of opening 5 contradicted. So `usable_builds` below keeps only builds
whose STORED aggregates reproduce under the current code, which is a direct
check that the card and the arithmetic belong together, and the tests refuse to
run rather than mixing two.

Nothing here reads an interim pickle, so it runs on a clean checkout against
the tracked text bundles.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from nba import bundle_format, config, paths
from nba.api.routes.roster import PLAYERS_PER_SIDE
from nba.features.assemble import build_matchup_vector
from nba.features.spec import default_spec
from nba.features.state import MatchupContext
from nba.features.state_store import state_from_dict

#: The team the ledger named, and the player who must come first.
TEAM = "oklahoma city"
MVP = "Gilgeous"
#: Any opponent will do. A mark-out moves the home side's own differentials, so
#: the cost is the same in log-odds against every opponent; one is fixed here
#: only so the test is deterministic.
OPPONENT = "denver"

#: How closely a build's stored aggregates must reproduce under the current
#: code for the two to be called the same model. The roster is stored at
#: ROSTER_ROUND_DP = 6, so a true round trip lands a few times 1e-8 out; a
#: redefined channel misses by 1e-2. There is no middle ground to tune.
SAME_MODEL_TOL = 1e-6


def _build_dirs():
    root = paths.ARTIFACTS
    if not root.is_dir():
        return []
    return sorted((p for p in root.iterdir()
                   if p.is_dir() and (p / bundle_format.MODEL_FILE).exists()),
                  key=lambda p: p.name, reverse=True)


def _agrees_with_this_checkout(d):
    """Does this build's stored serving state reproduce under the current code?

    A bundle records each team's aggregates as they were computed when it was
    built. Rehydrating the stored roster and recomputing must give them back.
    When it does not, the build was made by different feature code and its
    coefficients must not be combined with this checkout's arithmetic.
    """
    try:
        teams = bundle_format.read_serving_state(d)["teams"]
    except Exception:                       # a corrupt bundle is not usable
        return False
    checked = 0
    for t in teams.values():
        if not t.get("roster"):
            continue
        st = state_from_dict(t)
        for key in ("talent", "pm_weighted", "avail_share"):
            if abs(float(getattr(st, key)) - float(t[key])) > SAME_MODEL_TOL:
                return False
        checked += 1
    return checked >= 20


def usable_builds():
    """Builds whose card and serving arithmetic belong together, newest first.

    The promoted build comes first when it qualifies, so the acceptance test
    judges what is actually served whenever that is possible.
    """
    dirs = _build_dirs()
    ptr = paths.ARTIFACTS / "CURRENT"
    current = None
    if ptr.exists():
        current = paths.ARTIFACTS / ptr.read_text(encoding="utf-8").strip()
    ordered = ([current] if current in dirs else []) + \
              [d for d in dirs if d != current]
    return [d for d in ordered if _agrees_with_this_checkout(d)]


USABLE = usable_builds()
BUILD = USABLE[0] if USABLE else None


def _find(teams, needle):
    for tid, t in teams.items():
        if needle in (t["team_city"] + " " + t["team_name"]).lower():
            return tid
    return None


def markout_ranking(build, normalised):
    """[(name, log-odds cost of sitting him)], highest first, for TEAM's slots.

    The cost is on the LOG-ODDS scale rather than on the probability, because
    Platt is a monotone reparametrisation: the probability impact depends on
    which opponent was picked and the log-odds cost does not.
    """
    card = bundle_format.read_model_card(build)
    teams = bundle_format.read_serving_state(build)["teams"]
    spec = default_spec()

    h_id, a_id = _find(teams, TEAM), _find(teams, OPPONENT)
    if h_id is None or a_id is None:
        return None

    home_team = teams[h_id]
    if normalised:
        home_team = dict(home_team, roster=[dict(p, part=1.0)
                                            for p in home_team["roster"]])

    def p(out=()):
        h0 = state_from_dict(home_team, forced_out=out)
        a0 = state_from_dict(teams[a_id])
        gd = max(pd.Timestamp(h0.as_of), pd.Timestamp(a0.as_of))
        home = state_from_dict(home_team, as_of=gd, forced_out=out)
        away = state_from_dict(teams[a_id], as_of=gd)
        x = build_matchup_vector(MatchupContext(gd, home, away, "2"), spec)
        return float(card.predict_proba(x.reshape(1, -1))[0])

    slots = sorted(state_from_dict(home_team).roster.players,
                   key=lambda q: -q.nominal_weight)[:PLAYERS_PER_SIDE]
    base = p()
    z0 = np.log(base / (1.0 - base))
    rows = []
    for s in slots:
        q = p(out=[s.person_id])
        rows.append((s.name, float(z0 - np.log(q / (1.0 - q)))))
    rows.sort(key=lambda r: -r[1])
    return rows


def _rank_of_mvp(rows):
    return next(i + 1 for i, (n, _) in enumerate(rows) if MVP in n)


def test_at_least_one_build_belongs_to_this_checkout():
    """NEVER SKIPS. Without this, both tests below could vanish in silence.

    If no build in `artifacts/` was made by this checkout's feature code, the
    acceptance test cannot be evaluated at all, and that is a fact somebody has
    to see rather than a quiet skip. Retrain to fix it.
    """
    dirs = _build_dirs()
    assert dirs, "no build directory carries a text model card"
    assert USABLE, (
        "none of the " + str(len(dirs)) + " build(s) under artifacts/ "
        "reproduces its own stored aggregates under this checkout's code, so "
        "every one of them was built by different feature code and the "
        "mark-out ordering cannot be judged without mixing two models. "
        "Rebuild with `python -m nba.train.run_training`.")


@pytest.mark.skipif(BUILD is None, reason="no build belongs to this checkout")
def test_the_ranking_is_live_and_covers_twelve_slots():
    """Without this, the acceptance test could pass or fail vacuously."""
    for normalised in (True, False):
        rows = markout_ranking(BUILD, normalised)
        assert rows is not None, (
            "the build's serving state carries no " + TEAM + " or no " + OPPONENT)
        assert len(rows) == PLAYERS_PER_SIDE, (
            f"ranked {len(rows)} slots, expected {PLAYERS_PER_SIDE}")
        assert all(c > 0 for _, c in rows), (
            "sitting a rotation player must cost the team something: " + repr(rows))
        assert rows[0][1] > rows[-1][1], "the ranking has no spread at all"
        assert any(MVP in n for n, _ in rows), (
            MVP + " is not among the ranked slots")


@pytest.mark.skipif(BUILD is None, reason="no build belongs to this checkout")
def test_the_okc_markout_ranks_the_mvp_first_on_the_normalised_roster():
    """PART ONE of the ledger's acceptance test: the statement about the model.

    Note for anyone reading this as evidence that opening 6 worked: this part
    ALREADY PASSED before opening 6, at 0.4505 against Holmgren's 0.3950. It is
    here as a regression guard, not as a discriminating test. Part two is the
    one that changed state.
    """
    rows = markout_ranking(BUILD, normalised=True)
    rank = _rank_of_mvp(rows)
    assert rank == 1, (
        f"{MVP} ranks {rank} of {len(rows)} on the participation-normalised "
        "roster. Order: " + ", ".join(f"{n} {c:.4f}" for n, c in rows[:4]))


@pytest.mark.skipif(BUILD is None, reason="no build belongs to this checkout")
def test_the_okc_markout_ranks_the_mvp_first_as_served():
    """PART TWO: the statement about the product, and the one that moved.

    Third before opening 6 at 0.4050, behind 0.4398 and 0.4297. First after it
    at 0.4604 against 0.4327. This was a strict xfail while it failed; if it
    fails again, mark it xfail(strict=True) with the measured gap rather than
    deleting it, which is what the ledger asks for.
    """
    rows = markout_ranking(BUILD, normalised=False)
    rank = _rank_of_mvp(rows)
    assert rank == 1, (
        f"{MVP} ranks {rank} of {len(rows)} on the roster as served. "
        "Order: " + ", ".join(f"{n} {c:.4f}" for n, c in rows[:4]))


@pytest.mark.skipif(BUILD is None, reason="no build belongs to this checkout")
def test_the_two_parts_do_not_disagree():
    """The confound, watched rather than assumed gone.

    Opening 5's acceptance test gave different answers on the two rosters, and
    that is the whole reason there are two of them now. They agreeing is worth
    an assertion of its own: the day they diverge again, something has started
    pricing a transient absence as if it were a rating.
    """
    a = _rank_of_mvp(markout_ranking(BUILD, normalised=True))
    b = _rank_of_mvp(markout_ranking(BUILD, normalised=False))
    assert a == b, (
        f"{MVP} ranks {a} with participation normalised and {b} as served, so "
        "the ordering is being driven by who missed a game recently rather "
        "than by the ratings")
