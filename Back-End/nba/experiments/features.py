"""Candidate interaction terms, each with the basketball claim it is testing.

The rule for this file is that a term gets in only if it can be stated as a
sentence about basketball BEFORE it is measured. Products of whatever columns
happen to be lying around would find something at this sample size, and finding
something that way is the failure mode this whole programme exists to prevent.
`docs/ARCHITECTURE_PLAN.md` names three candidates; two of them are here, and
the third is explained below as not computable from this dataset.

Every term is IMPUTE_PRIOR with prior 0.0 and a clip wide enough never to bind
on observed data, matching how the shipped differentials declare themselves.
Each is a product of quantities the differential main effects already carry, so
a term that measures as inert is genuinely inert rather than starved of data.

NOT TESTED, and why: home ORB% against away DRB%. `spine.py` computes `ORBpct`
but there is no defensive rebound rate anywhere in the pipeline, `team_form.py`
expands ORBpct but `assemble.py` never carries it into the training frame, and
the review's own algebra (`docs/reviews/2026-11-17/03-sports-analytics.md`)
shows that an offence-against-defence split is identically `D_std_net` in a
linear model. Testing it means adding a feature family, not an interaction, so
it is out of scope for this sweep and is recorded as still open.
"""
from __future__ import annotations

import contextlib
import dataclasses

from ..features.spec import CORE_FEATURES, IMPUTE_PRIOR, Feature, FeatureSpec
from ..features.state import TeamState


# --------------------------------------------------------------------------
# Carrying pace through the pure feature builder
# --------------------------------------------------------------------------

@dataclasses.dataclass(frozen=True)
class PaceTeamState(TeamState):
    """`TeamState` plus the two pace quantities, for the pace interactions only.

    A subclass rather than two more fields on the real `TeamState`: the pace
    terms are candidates, and a candidate must not widen the serving contract
    before it has earned its place. Feature functions reach these by attribute
    like any other, so `build_matchup_vector` is reused untouched.
    """
    std_pace: float = float("nan")
    league_pace_prev: float = float("nan")


@contextlib.contextmanager
def pace_context():
    """Make `assemble.context_from_row` attach pace, for the duration of a run.

    The real context builder is called first and its output is widened, so the
    nine shipped features are built from exactly the same objects as always.
    `test_experiments.py` asserts that the core nine come out byte-identical
    with the patch active.
    """
    from ..features import assemble

    original = assemble.context_from_row
    base_fields = [f.name for f in dataclasses.fields(TeamState)]

    def widened(row):
        ctx = original(row)
        parts = {}
        for tag, side in (("h", ctx.home), ("a", ctx.away)):
            kw = {name: getattr(side, name) for name in base_fields}
            parts[tag] = PaceTeamState(
                std_pace=_f(row.get(f"{tag}_std_pace")),
                league_pace_prev=_f(row.get("league_pace_prev")),
                **kw)
        return dataclasses.replace(ctx, home=parts["h"], away=parts["a"])

    assemble.context_from_row = widened
    try:
        yield
    finally:
        assemble.context_from_row = original


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


# --------------------------------------------------------------------------
# The candidates
# --------------------------------------------------------------------------

def _talent_x_avail(h, a, c):
    """D_talent * D_avail.

    CLAIM: a talent edge is worth more when it is actually on the floor. A team
    that is both the more talented side and the healthier side should gain more
    than the two main effects added together, because the opponent's missing
    minutes are played by a bench body against that same talent edge.
    """
    return (float(h.talent) - float(a.talent)) * (float(h.avail_share) - float(a.avail_share))


def _effective_talent(h, a, c):
    """(h.talent * h.avail) - (a.talent * a.avail).

    CLAIM: the quantity that decides a game is talent expected to play, not
    talent on the roster. Same idea as the term above, written as a difference
    of products rather than a product of differences, because the two are not
    the same function and only one of them can be right.
    """
    return (float(h.talent) * float(h.avail_share)
            - float(a.talent) * float(a.avail_share))


def _pace_x_rest(h, a, c):
    """(expected game pace minus last season's league mean) * D_rest.

    CLAIM: a fast game taxes legs, so a rest edge is worth more in a game that
    will be played fast. Expected pace is the mean of the two teams'
    season-to-date pace; the centre is the previous season's league mean, which
    is known before the season starts and keeps the term near zero in a
    league-average game instead of carrying the era's absolute pace level.
    """
    pace = 0.5 * (float(h.std_pace) + float(a.std_pace))
    return (pace - float(h.league_pace_prev)) * (float(h.rest_c) - float(a.rest_c))


def _pacegap_x_rest(h, a, c):
    """|pace mismatch| * D_rest.

    CLAIM: when two teams want to play at different speeds, one of them spends
    the night at an unfamiliar tempo, and the fresher team is the one better
    placed to impose its speed or absorb the other's. This is the term
    `docs/ARCHITECTURE_PLAN.md` names as "pace mismatch x rest"; the one above
    is the level version of the same family.
    """
    gap = abs(float(h.std_pace) - float(a.std_pace))
    return gap * (float(h.rest_c) - float(a.rest_c))


def _depth_x_b2b(h, a, c):
    """D_n_rot * D_b2b.

    CLAIM: a deep rotation absorbs the second night of a back-to-back better
    than a top-heavy one, because the minutes that have to come off the stars
    go to a real NBA player rather than to a twelfth man. This is the standard
    load-management mechanism and it is a product by construction: depth only
    pays on the nights when it is needed.
    """
    return (float(h.n_rot) - float(a.n_rot)) * (float(h.b2b) - float(a.b2b))


def _elo_x_b2b(h, a, c):
    """D_elo * D_b2b.

    CLAIM: a favourite's edge shrinks on the second night, because the better
    team is usually the one with stars to rest and the more to lose from
    resting them. If true, the Elo term should be discounted on a back-to-back
    rather than applied flat.
    """
    return (float(h.elo) - float(a.elo)) * (float(h.b2b) - float(a.b2b))


#: name -> (Feature, needs_pace, expected_sign)
#:
#: The expected sign is the direction the basketball claim predicts for the
#: fitted standardised coefficient, and it is recorded HERE, before any fit,
#: because a term that lowers log loss with the wrong sign has found something
#: other than the mechanism it was proposed for. Without the sign written down
#: in advance, that distinction is unrecoverable after the fact.
CANDIDATES = {
    "X_talent_avail": (Feature(
        "X_talent_avail", "interaction", _talent_x_avail, IMPUTE_PRIOR, 0.0,
        -20, 20, "Talent differential times availability differential"), False, +1),
    "X_eff_talent": (Feature(
        "X_eff_talent", "interaction", _effective_talent, IMPUTE_PRIOR, 0.0,
        -20, 20, "Availability-weighted talent differential"), False, +1),
    "X_pace_rest": (Feature(
        "X_pace_rest", "interaction", _pace_x_rest, IMPUTE_PRIOR, 0.0,
        -200, 200, "Expected game pace above last season's league mean, times rest differential"), True, +1),
    "X_pacegap_rest": (Feature(
        "X_pacegap_rest", "interaction", _pacegap_x_rest, IMPUTE_PRIOR, 0.0,
        -200, 200, "Absolute pace mismatch times rest differential"), True, +1),
    "X_depth_b2b": (Feature(
        "X_depth_b2b", "interaction", _depth_x_b2b, IMPUTE_PRIOR, 0.0,
        -24, 24, "Rotation depth differential times back-to-back differential"), False, +1),
    "X_elo_b2b": (Feature(
        "X_elo_b2b", "interaction", _elo_x_b2b, IMPUTE_PRIOR, 0.0,
        -1200, 1200, "Elo differential times back-to-back differential"), False, -1),
}


def needs_pace(names) -> bool:
    """True if any of `names` reads a pace attribute."""
    return any(CANDIDATES[n][1] for n in names)


def expected_sign(name) -> int:
    """The sign the candidate's stated basketball claim predicts, +1 or -1."""
    return int(CANDIDATES[name][2])


def spec_with(names) -> FeatureSpec:
    """The shipped core spec plus the named candidates, in the order given."""
    unknown = [n for n in names if n not in CANDIDATES]
    if unknown:
        raise KeyError(f"unknown interaction candidate(s) {unknown}; "
                       f"known: {sorted(CANDIDATES)}")
    return FeatureSpec(CORE_FEATURES + tuple(CANDIDATES[n][0] for n in names))
