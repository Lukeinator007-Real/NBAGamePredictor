"""Structural tests on the single feature builder.

test_swap_symmetry and test_away_team_actually_matters are the regression tests
for D1. Both fail instantly against the old api/app.py, which is the point.
"""
import numpy as np
import pandas as pd
import pytest

from nba.features.assemble import FeatureUnavailable, build_matchup_vector
from nba.features.spec import CORE_FEATURES, FeatureSpec, default_spec
from nba.features.state import MatchupContext, PlayerSlot, RosterState, TeamState


def mk(team_id=1, elo=1500.0, talent=11.0, pm=0.0, avail=0.95, n_rot=8,
       hhi=0.12, rest=2.0, b2b=0, std_net=0.0, cont=0.7, as_of="2024-01-01"):
    return TeamState(team_id=team_id, as_of=pd.Timestamp(as_of), season_start=2023,
                     games_played=40, elo=elo, rest_c=rest, b2b=b2b, std_net=std_net,
                     talent=talent, pm_weighted=pm, avail_share=avail, n_rot=n_rot,
                     hhi=hhi, continuity_norm=cont)


def ctx(h, a, date="2024-01-02", klass="2"):
    return MatchupContext(game_date=pd.Timestamp(date), home=h, away=a, game_class=klass)


def test_vector_length_and_order_match_spec():
    spec = default_spec()
    v = build_matchup_vector(ctx(mk(1), mk(2)), spec)
    assert v.shape == (len(spec.features),)
    assert spec.names[0] == "D_elo"


def test_identical_teams_give_zero_differentials():
    spec = default_spec()
    v = build_matchup_vector(ctx(mk(1), mk(2)), spec)
    for name, val in zip(spec.names, v):
        if name.startswith("D_"):
            assert val == 0.0, f"{name} should be 0 for identical states"


def test_away_team_actually_matters():
    """THE D1 REGRESSION TEST. The old API returned a constant per home team."""
    spec = default_spec()
    home = mk(1, elo=1600, talent=12.0)
    base = build_matchup_vector(ctx(home, mk(2, elo=1500, talent=11.0)), spec)
    for field, val in [("elo", 1400.0), ("talent", 9.0), ("avail_share", 0.7),
                       ("n_rot", 11), ("hhi", 0.20), ("rest_c", 0.0), ("b2b", 1),
                       ("std_net", -8.0), ("pm_weighted", -3.0)]:
        other = mk(2, elo=1500, talent=11.0)
        other = TeamState(**{**other.__dict__, field: val})
        v = build_matchup_vector(ctx(home, other), spec)
        assert not np.array_equal(base, v), f"changing away {field} did not move the vector"


def test_swap_symmetry_negates_every_differential():
    """Swapping the two teams must negate every differential exactly."""
    spec = default_spec()
    A = mk(1, elo=1590, talent=12.4, pm=1.2, avail=0.93, n_rot=9, hhi=0.11, rest=3, b2b=0, std_net=4.1)
    B = mk(2, elo=1502, talent=10.7, pm=-0.4, avail=0.97, n_rot=8, hhi=0.13, rest=1, b2b=1, std_net=-2.2)
    v1 = build_matchup_vector(ctx(A, B), spec)
    v2 = build_matchup_vector(ctx(B, A), spec)
    for i, f in enumerate(spec.features):
        if f.name.startswith("D_"):
            assert v1[i] == pytest.approx(-v2[i], abs=1e-12), f"{f.name} not anti-symmetric"
        else:
            assert v1[i] == v2[i]


def test_as_of_after_tipoff_is_rejected():
    """A state dated after the game must never be usable -- that is lookahead."""
    spec = default_spec()
    stale = mk(1, as_of="2024-02-01")
    with pytest.raises(FeatureUnavailable):
        build_matchup_vector(ctx(stale, mk(2), date="2024-01-02"), spec)


def test_required_feature_missing_raises_rather_than_inventing():
    """The old code silently substituted 0.45 for any missing shooting pct."""
    spec = default_spec()
    broken = TeamState(**{**mk(1).__dict__, "elo": float("nan")})
    with pytest.raises(FeatureUnavailable):
        build_matchup_vector(ctx(broken, mk(2)), spec)


def test_impute_prior_uses_the_declared_prior_not_a_literal():
    spec = FeatureSpec(tuple(f for f in CORE_FEATURES if f.name == "D_talent"))
    s = TeamState(**{**mk(1).__dict__, "talent": float("nan")})
    v = build_matchup_vector(ctx(s, mk(2)), spec)
    assert v[0] == spec.features[0].prior


def test_builder_is_pure_no_file_io():
    import inspect
    import nba.features.assemble as m
    src = inspect.getsource(m.build_matchup_vector)
    for bad in ("read_csv", "read_pickle", "open(", "global "):
        assert bad not in src, f"build_matchup_vector must be pure; found {bad!r}"


def test_forced_out_player_changes_roster_aggregates():
    """The user 'mark out' override must flow through the same arithmetic."""
    ps = [PlayerSlot(1, "A", 36.0, 1.0, 20.0, 5.0),
          PlayerSlot(2, "B", 30.0, 1.0, 12.0, 2.0),
          PlayerSlot(3, "C", 20.0, 1.0, 8.0, 0.0)]
    full = RosterState(tuple(ps)).aggregates()
    out = RosterState((PlayerSlot(1, "A", 36.0, 1.0, 20.0, 5.0, is_forced_out=True),) + tuple(ps[1:])).aggregates()
    assert out["talent"] < full["talent"], "removing the best player must lower talent"
    assert out["avail_share"] < full["avail_share"]
