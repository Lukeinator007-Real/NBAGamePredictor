"""Roster aggregate arithmetic: conservation of minutes (audit item F3).

The defect these tests pin: `talent` used to be a weighted mean over the
AVAILABLE players only, so a mark-out removed the player from the numerator and
the denominator together and the team's rating went UP whenever the player sat
below his team's average (measured: 250 of 410 single mark-outs). The fix keeps
the minutes in the denominator and plays them at replacement level.

Two guarantees are load bearing and both are asserted exactly, not approximately:

1. With nobody forced out the six returned values are BIT-IDENTICAL to the old
   implementation, which is the arithmetic rotation.py wrote into the training
   table. Anything less silently invalidates the trained model.
2. A mark-out can never raise its own team's talent, and a better player's
   mark-out costs at least as much as a worse one's.
"""
import numpy as np
import pytest

from nba import config
from nba.features.state import PlayerSlot, RosterState

KEYS = ("talent", "pm_weighted", "avail_share", "n_rot", "hhi", "top5_share")

#: The keys the frozen pre-F3 reference below is still a reference FOR.
#:
#: `avail_share` left this list in holdout ledger opening 6, when the channel
#: was redefined from a share of projected MINUTES to a share of projected
#: RATING-minutes so that missing a star costs more than missing a bench player
#: on the same minutes. Opening 5 measured that pricing an absence by minutes
#: alone was what kept the mark-out ordering wrong after the plus-minus channel
#: had been fixed. Every other key is untouched by that change and must still
#: be bit-identical, which is what keeps the rest of this file meaningful:
#: dropping the whole comparison because one key moved is how a guarantee is
#: lost. `avail_share` has its own pins below.
LEGACY_IDENTICAL_KEYS = tuple(k for k in KEYS if k != "avail_share")


def legacy_aggregates(players, rot_min_weight=10.0) -> dict:
    """The pre-fix implementation, verbatim, as the bit-identity reference.

    Copied from git 4be4a16 Back-End/nba/features/state.py:34-55. Do not
    "clean this up" -- it is a frozen reference, and the float operations have
    to stay in this exact order for `==` to be a meaningful assertion.
    """
    ws = [p.weight for p in players]
    sw = sum(ws)
    exp_total = sum(p.exp_min for p in players)
    if sw <= 0:
        return {"talent": float("nan"), "pm_weighted": float("nan"),
                "avail_share": float("nan"), "n_rot": 0,
                "hhi": float("nan"), "top5_share": float("nan")}
    shares = sorted((w / sw for w in ws), reverse=True)
    return {
        "talent": sum(w * p.gs36 for w, p in zip(ws, players)) / sw,
        "pm_weighted": sum(w * p.pm36 for w, p in zip(ws, players)) / sw,
        "avail_share": sw / exp_total if exp_total > 0 else float("nan"),
        "n_rot": sum(1 for w in ws if w >= rot_min_weight),
        "hhi": sum(s * s for s in shares),
        "top5_share": sum(shares[:5]),
    }


def roster(*, forced=()):
    """A 12-slot roster shaped like the shipped serving states.

    Minutes run 34.4 down to 3.1, ratings 17.9 down to 4.87 (the shipped
    minimum), and three slots sit BELOW config.REPLACEMENT_GS36 so the
    sub-replacement branch is exercised rather than hypothetical.
    """
    spec = [
        #  pid  name  exp_min  part   gs36   pm36
        (1, "A", 34.4, 0.98, 17.90, 5.1),
        (2, "B", 31.2, 0.95, 14.30, 3.4),
        (3, "C", 29.6, 1.00, 12.80, 1.9),
        (4, "D", 26.3, 0.90, 11.05, 0.4),
        (5, "E", 24.1, 0.85, 10.41, -0.6),
        (6, "F", 19.7, 1.00, 9.58, 1.2),
        (7, "G", 16.4, 0.80, 8.72, -1.5),
        (8, "H", 12.5, 0.95, 8.02, -2.4),
        (9, "I", 9.8, 0.60, 7.44, 0.0),
        (10, "J", 7.1, 1.00, 6.90, -3.1),
        (11, "K", 5.2, 0.40, 5.60, -4.8),
        (12, "L", 3.1, 0.75, 4.87, -2.0),
    ]
    out = set(forced)
    return RosterState(tuple(
        PlayerSlot(pid, name, em, part, gs, pm, is_forced_out=pid in out)
        for pid, name, em, part, gs, pm in spec))


def test_replacement_constants_are_sane():
    assert config.REPLACEMENT_GS36 < config.LEAGUE_GS36, (
        "replacement level must sit below the league prior, or sitting a "
        "rotation player would flatter his team")
    assert 0.0 < config.REPLACEMENT_GS36 < 11.0
    assert config.REPLACEMENT_PM36 <= 0.0


# --------------------------------------------------------------------------
# 1. Train/serve consistency: nothing moves when nobody is marked out.
# --------------------------------------------------------------------------

def test_no_forced_out_is_bit_identical_to_legacy():
    """THE train/serve guarantee. Exact equality, no tolerance.

    Every key except `avail_share`, which was redefined in opening 6; see
    LEGACY_IDENTICAL_KEYS and the quality-weighting tests below.
    """
    r = roster()
    got, want = r.aggregates(), legacy_aggregates(r.players)
    assert set(got) == set(want) == set(KEYS), "return keys must not change"
    for k in LEGACY_IDENTICAL_KEYS:
        assert got[k] == want[k], f"{k}: {got[k]!r} != legacy {want[k]!r}"


def test_no_forced_out_is_bit_identical_on_random_rosters():
    rng = np.random.default_rng(20261117)
    for trial in range(200):
        n = int(rng.integers(1, 16))
        slots = tuple(
            PlayerSlot(i, f"P{i}",
                       exp_min=float(rng.uniform(0.6, 38.0)),
                       part=float(rng.uniform(0.0, 1.0)),
                       gs36=float(rng.uniform(3.0, 22.0)),
                       pm36=float(rng.uniform(-9.0, 9.0)))
            for i in range(n))
        got = RosterState(slots).aggregates(config.ROTATION_MIN_WEIGHT)
        want = legacy_aggregates(slots, config.ROTATION_MIN_WEIGHT)
        for k in LEGACY_IDENTICAL_KEYS:
            a, b = got[k], want[k]
            if isinstance(a, float) and a != a:
                assert b != b, f"trial {trial} {k}: NaN only on one side"
            else:
                assert a == b, f"trial {trial} {k}: {a!r} != legacy {b!r}"


def test_matches_the_training_rollup_formula():
    """Serving arithmetic equals rotation.py's per-game arithmetic.

    rotation.py is the training path and is not touched by this fix; this
    reimplements its inner block (rotation.py:89-111) in numpy and compares.
    Tolerance is 1e-12, for numpy pairwise summation versus builtin `sum`.
    """
    r = roster()
    wi = np.array([p.exp_min * p.part for p in r.players])
    gs = np.array([p.gs36 for p in r.players])
    pm = np.array([p.pm36 for p in r.players])
    em = np.array([p.exp_min for p in r.players])
    sw = wi.sum()
    shares = wi / sw

    got = r.aggregates(config.ROTATION_MIN_WEIGHT)
    qual = np.maximum(gs, 0.0)
    assert got["talent"] == pytest.approx(float((wi * gs).sum() / sw), abs=1e-12)
    assert got["pm_weighted"] == pytest.approx(float((wi * pm).sum() / sw), abs=1e-12)
    assert got["avail_share"] == pytest.approx(
        float((wi * qual).sum() / (em * qual).sum()), abs=1e-12)
    assert got["hhi"] == pytest.approx(float((shares ** 2).sum()), abs=1e-12)
    assert got["top5_share"] == pytest.approx(
        float(np.sort(shares)[::-1][:5].sum()), abs=1e-12)
    assert got["n_rot"] == int((wi >= config.ROTATION_MIN_WEIGHT).sum())


# --------------------------------------------------------------------------
# 1b. Quality-weighted availability (holdout ledger opening 6).
# --------------------------------------------------------------------------

def _minutes_only_avail(players, forced=()):
    """What `avail_share` was before opening 6, as the contrast reference."""
    out = set(forced)
    num = sum(0.0 if p.person_id in out else p.exp_min * p.part for p in players)
    den = sum(p.exp_min for p in players)
    return num / den if den > 0 else float("nan")


def test_sitting_a_star_costs_more_than_sitting_a_scrub_on_the_same_minutes():
    """THE BEHAVIOUR CHANGE. Fails on the minutes-only definition, by design.

    Two slots, identical projected minutes and identical participation, four
    rating points apart. Under the old definition sitting either one moved
    `avail_share` by exactly the same amount, which is what made availability
    price an absence by the clock alone. Opening 5 measured that as the
    residual blocker in the mark-out ordering, worth 0.0290 log-odds against
    0.0144 for the plus-minus channel it had just fixed.
    """
    slots = (
        PlayerSlot(1, "star", 30.0, 1.0, 20.0, 2.0),
        PlayerSlot(2, "scrub", 30.0, 1.0, 8.0, -1.0),
        PlayerSlot(3, "rest", 20.0, 1.0, 12.0, 0.0),
    )
    base = RosterState(slots).aggregates()["avail_share"]
    out_star = RosterState(tuple(
        PlayerSlot(*(s.person_id, s.name, s.exp_min, s.part, s.gs36, s.pm36),
                   is_forced_out=s.person_id == 1) for s in slots)
    ).aggregates()["avail_share"]
    out_scrub = RosterState(tuple(
        PlayerSlot(*(s.person_id, s.name, s.exp_min, s.part, s.gs36, s.pm36),
                   is_forced_out=s.person_id == 2) for s in slots)
    ).aggregates()["avail_share"]

    cost_star = base - out_star
    cost_scrub = base - out_scrub
    assert cost_star > cost_scrub, (
        f"sitting the 20.0 player cost {cost_star:.6f} and sitting the 8.0 "
        f"player cost {cost_scrub:.6f} on identical minutes")
    # The ratio is the ratio of the ratings, which is the whole definition.
    assert cost_star / cost_scrub == pytest.approx(20.0 / 8.0, abs=1e-12)
    # And the old definition could not tell them apart at all.
    assert (_minutes_only_avail(slots, forced=(1,))
            == pytest.approx(_minutes_only_avail(slots, forced=(2,)), abs=1e-15))


def test_equal_ratings_reduce_exactly_to_the_old_minutes_only_share():
    """The sanity property: quality weighting generalises, it does not replace.

    With every slot on the same rating the weights cancel and the channel is
    the minutes-only share it was before, to the bit. A redefinition that could
    not reproduce its predecessor on the degenerate case would be a different
    feature wearing the same name.
    """
    for rating in (4.87, 8.0, 11.0, 24.53):
        slots = tuple(
            PlayerSlot(i, f"P{i}", exp_min=30.0 - 2.0 * i,
                       part=1.0 - 0.05 * i, gs36=rating, pm36=0.0)
            for i in range(1, 11))
        got = RosterState(slots).aggregates()["avail_share"]
        assert got == pytest.approx(_minutes_only_avail(slots), abs=1e-15), rating


def test_availability_stays_a_share_between_zero_and_one():
    """The feature's range must not move: the model was fitted on [0, 1]."""
    rng = np.random.default_rng(20261119)
    for _ in range(300):
        n = int(rng.integers(1, 16))
        slots = tuple(
            PlayerSlot(i, f"P{i}", exp_min=float(rng.uniform(0.6, 38.0)),
                       part=float(rng.uniform(0.0, 1.0)),
                       gs36=float(rng.uniform(3.0, 25.0)),
                       pm36=float(rng.uniform(-9.0, 9.0)))
            for i in range(n))
        v = RosterState(slots).aggregates()["avail_share"]
        assert 0.0 <= v <= 1.0, v


def test_a_negative_rating_cannot_make_sitting_a_player_help():
    """The floor at zero, which is a guard rather than a behaviour.

    No shipped rating is negative (the measured range is 4.23 to 24.53), but an
    unfloored weight would make sitting a negatively-rated player RAISE his
    team's availability, which is the non-monotonicity the F3 fix removed from
    `talent`. It is not being reintroduced on a neighbouring channel.
    """
    slots = (
        PlayerSlot(1, "negative", 25.0, 1.0, -5.0, 0.0),
        PlayerSlot(2, "normal", 25.0, 1.0, 12.0, 0.0),
    )
    assert slots[0].availability_quality == 0.0
    base = RosterState(slots).aggregates()["avail_share"]
    sat = RosterState((
        PlayerSlot(1, "negative", 25.0, 1.0, -5.0, 0.0, is_forced_out=True),
        slots[1],
    )).aggregates()["avail_share"]
    assert sat <= base + TOL, f"sitting a negatively-rated player raised {base} to {sat}"


# --------------------------------------------------------------------------
# 2. Monotonicity: a mark-out never helps the team it happens to.
# --------------------------------------------------------------------------

TOL = 1e-12


def test_single_markout_never_raises_talent():
    base = roster().aggregates()
    for p in roster().players:
        after = roster(forced=(p.person_id,)).aggregates()
        assert after["talent"] <= base["talent"] + TOL, (
            f"marking out {p.name} (gs36 {p.gs36}) raised talent "
            f"{base['talent']:.6f} -> {after['talent']:.6f}")
        assert after["pm_weighted"] <= base["pm_weighted"] + TOL
        assert after["avail_share"] <= base["avail_share"] + TOL


def test_sub_replacement_markout_leaves_talent_flat_not_higher():
    """The three slots below replacement are the old defect's worst cases."""
    base = roster().aggregates()["talent"]
    for p in roster().players:
        if p.gs36 >= config.REPLACEMENT_GS36:
            continue
        after = roster(forced=(p.person_id,)).aggregates()["talent"]
        assert after == pytest.approx(base, abs=1e-12), (
            f"{p.name} is below replacement, so his backfill is himself and "
            "talent must not move")


def test_cumulative_markouts_are_monotone():
    """Marking players out one at a time must never step back up."""
    ids = [p.person_id for p in roster().players]
    prev = roster().aggregates()["talent"]
    for i in range(1, len(ids) + 1):
        cur = roster(forced=tuple(ids[:i])).aggregates()["talent"]
        assert cur <= prev + TOL, f"talent rose at {i} players out"
        prev = cur


def test_talent_drop_is_share_times_rating_gap():
    """The drop has a closed form, which is what makes the panel explainable."""
    r = roster()
    sw = sum(p.exp_min * p.part for p in r.players)
    base = r.aggregates()["talent"]
    for p in r.players:
        share = (p.exp_min * p.part) / sw
        expected = base - share * max(p.gs36 - config.REPLACEMENT_GS36, 0.0)
        got = roster(forced=(p.person_id,)).aggregates()["talent"]
        assert got == pytest.approx(expected, abs=1e-12), p.name


# --------------------------------------------------------------------------
# 3. Ordering: a better player's absence costs at least as much.
# --------------------------------------------------------------------------

def equal_weight_roster(ratings, forced=()):
    out = set(forced)
    return RosterState(tuple(
        PlayerSlot(i, f"P{i}", 24.0, 1.0, g, 0.0, is_forced_out=i in out)
        for i, g in enumerate(ratings)))


def test_higher_rated_markout_costs_at_least_as_much_equal_minutes():
    ratings = [18.4, 15.0, 12.6, 11.1, 9.9, 8.3, 7.5, 6.4, 5.0]
    base = equal_weight_roster(ratings).aggregates()["talent"]
    drops = []
    for i, g in enumerate(ratings):
        after = equal_weight_roster(ratings, forced=(i,)).aggregates()["talent"]
        drops.append(base - after)
    for (gi, di), (gj, dj) in zip(zip(ratings, drops), list(zip(ratings, drops))[1:]):
        assert gi > gj
        assert di >= dj - TOL, (
            f"gs36 {gi} costs {di:.6f} but the worse {gj} costs {dj:.6f}")
    # And the specific inversion the reviewers reproduced must be gone:
    # on equal minutes a 12-minute backup cannot outweigh a starter.
    assert drops[0] > drops[-1]


def test_ordering_is_weight_times_gap_when_minutes_differ():
    """With unequal minutes the cost ranks on weight * rating gap, and the
    reviewers' Denver inversion (26.3-minute starter cheaper than a
    12.5-minute backup) must not reproduce."""
    r = roster()
    base = r.aggregates()["talent"]
    cost = {}
    for p in r.players:
        cost[p.name] = base - roster(forced=(p.person_id,)).aggregates()["talent"]
    ranked = sorted(r.players,
                    key=lambda p: (p.exp_min * p.part)
                    * max(p.gs36 - config.REPLACEMENT_GS36, 0.0), reverse=True)
    for hi, lo in zip(ranked, ranked[1:]):
        assert cost[hi.name] >= cost[lo.name] - TOL
    assert cost["E"] > cost["H"], (
        "a 24-minute rotation player must cost more than a 12-minute backup")


# --------------------------------------------------------------------------
# 4. The all-out limit.
# --------------------------------------------------------------------------

def test_all_out_returns_finite_replacement_level_values():
    """Every slot marked out is now an all-replacement team, not bare NaN.

    Chosen over raising: the state is reachable from the UI, it has a correct
    answer (a roster of replacement bodies), and the serving vector stays
    inside a range the model has seen.
    """
    base = roster().aggregates()
    agg = roster(forced=tuple(p.person_id for p in roster().players)).aggregates()

    for k in KEYS:
        v = agg[k]
        assert v == v, f"{k} is NaN at the all-out limit"
        assert np.isfinite(float(v)), f"{k} is not finite at the all-out limit"

    # Talent collapses onto replacement level, weighted by the same minutes.
    assert agg["talent"] <= config.REPLACEMENT_GS36 + TOL
    assert agg["talent"] < base["talent"]
    assert agg["talent"] >= min(p.gs36 for p in roster().players) - TOL
    assert agg["pm_weighted"] <= config.REPLACEMENT_PM36 + TOL

    # Availability is the channel that goes to zero.
    assert agg["avail_share"] == 0.0

    # Minutes are conserved, so the shape features do not move at all.
    assert agg["n_rot"] == base["n_rot"]
    assert agg["hhi"] == base["hhi"]
    assert agg["top5_share"] == base["top5_share"]


def test_all_out_is_the_floor_of_the_markout_sweep():
    ids = [p.person_id for p in roster().players]
    allout = roster(forced=tuple(ids)).aggregates()["talent"]
    for pid in ids:
        assert roster(forced=(pid,)).aggregates()["talent"] >= allout - TOL


def test_empty_and_zero_weight_rosters_still_report_absence():
    """No projected minutes at all is missing data, not a mark-out.

    This is the one surviving NaN path and it is deliberate: there is nothing
    to average. The API boundary turns it into a 422 / null.
    """
    for r in (RosterState(()),
              RosterState((PlayerSlot(1, "A", 0.0, 0.0, 12.0, 1.0),))):
        agg = r.aggregates()
        assert set(agg) == set(KEYS)
        assert agg["talent"] != agg["talent"]
        assert agg["n_rot"] == 0


# --------------------------------------------------------------------------
# 5. Purity: the same inputs must always give the same numbers.
# --------------------------------------------------------------------------

def test_aggregates_is_pure_and_does_not_mutate_the_state():
    r = roster(forced=(1, 5))
    first = r.aggregates(config.ROTATION_MIN_WEIGHT)
    second = r.aggregates(config.ROTATION_MIN_WEIGHT)
    assert first == second
    assert [p.is_forced_out for p in r.players] == [
        True, False, False, False, True, False, False, False, False, False,
        False, False]
