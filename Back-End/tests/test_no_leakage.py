"""Leakage guard rails.

The constancy detector is validated against the OLD leaking artifact: if it
cannot flag the known-bad columns, it cannot be trusted to clear the new ones.
"""
import numpy as np
import pandas as pd
import pytest

from nba import config, paths
from nba.train.leakcheck import constancy_by_group

INTERIM_READY = (paths.INTERIM / "team_games.pkl").exists()
pytestmark = pytest.mark.skipif(not INTERIM_READY, reason="interim artifacts not built")


@pytest.fixture(scope="module")
def frame():
    from nba.features.assemble import build_training_frame
    return build_training_frame()


def test_detector_flags_the_old_leaking_columns():
    """Validation of the DETECTOR against the known-bad artifact.

    engineered_features.csv is the output of the old pipeline. Its season_* and
    roster_* families are full-season aggregates and must be flagged; its
    rolling_* family is correctly shifted and must NOT be.
    """
    legacy = paths.LEGACY_ENGINEERED
    if not legacy.exists():
        pytest.skip("legacy artifact absent")
    head = pd.read_csv(legacy, nrows=0).columns.tolist()
    season = [c for c in head if c.startswith("home_season_")][:25]
    roster = [c for c in head if c.startswith("home_roster_")][:25]
    rolling = [c for c in head if c.startswith("home_rolling_")][:25]
    cols = ["gameId", "gameDate", "home_teamId"] + season + roster + rolling
    df = pd.read_csv(legacy, usecols=lambda c: c in cols, low_memory=False)
    df["season"] = pd.to_datetime(df.gameDate).dt.year

    share, flagged = constancy_by_group(df, ["home_teamId", "season"], season + roster + rolling)
    leaky = set(season) | set(roster)
    caught = leaky & set(flagged.index)
    assert len(caught) / max(len(leaky), 1) > 0.8, (
        f"detector only caught {len(caught)}/{len(leaky)} known-leaking columns")
    clean_flagged = set(rolling) & set(flagged.index)
    assert not clean_flagged, f"detector false-positived on shifted rolling cols: {clean_flagged}"


def test_new_features_are_not_season_constant(frame):
    """Two-pass: home columns by home team, away columns by away team.

    Scoped to the modelling window. Before 1996 there is no player data at all,
    so those team-seasons are entirely null -- a coverage gap, which
    constancy_by_group now reports separately rather than flagging as constant.
    """
    df = frame[(frame.game_class == config.CLASS_REGULAR)
               & (frame.season_start >= config.TRAIN_FROM_SEASON)]
    h_cols = ["h_talent", "h_avail_share", "h_n_rot", "h_hhi", "h_std_net_rtg", "h_rest_c"]
    a_cols = ["a_talent", "a_avail_share", "a_n_rot", "a_hhi", "a_std_net_rtg", "a_rest_c"]

    _, flagged_h = constancy_by_group(df, ["h_teamId", "season_start"], h_cols)
    _, flagged_a = constancy_by_group(df, ["a_teamId", "season_start"], a_cols)
    assert flagged_h.empty, f"home-side features constant within team-season: {dict(flagged_h)}"
    assert flagged_a.empty, f"away-side features constant within team-season: {dict(flagged_a)}"


def test_no_constant_or_mostly_null_shipped_features(frame):
    from nba.features.assemble import matrix_from_frame
    from nba.features.spec import default_spec
    spec = default_spec()
    # Include playoff classes: is_playoff is by construction constant within a
    # regular-season-only slice, which would be a meaningless failure.
    df = frame[frame.season_start >= 2010]
    X, keep = matrix_from_frame(df, spec)
    X = X[keep]
    for i, name in enumerate(spec.names):
        col = X[:, i]
        assert len(np.unique(col[~np.isnan(col)])) > 1, f"{name} is constant"
        assert np.isnan(col).mean() < 0.5, f"{name} is >50% NaN"


def test_elo_is_strictly_pre_game():
    """The rating attached to game i must be computable from games 1..i-1 only."""
    from nba.features.elo import compute_elo
    from nba.features.gameframe import load_spine, to_game_frame
    g = to_game_frame(load_spine())
    g = g[g.season_start.between(2015, 2016)].reset_index(drop=True)
    full, _ = compute_elo(g)
    # Recompute using only the first k games; the k-th row must be identical.
    for k in (50, 500, 1500):
        part, _ = compute_elo(g.iloc[:k].copy())
        assert part.elo_home.iloc[-1] == pytest.approx(full.elo_home.iloc[k - 1], abs=1e-9)
        assert part.elo_away.iloc[-1] == pytest.approx(full.elo_away.iloc[k - 1], abs=1e-9)


def test_shuffled_label_control(frame):
    """With permuted labels the model must do no better than the base rate.

    Scored against the base-rate ENTROPY, not a hardcoded constant -- the
    home-win rate is non-stationary, so a fixed threshold is meaningless.
    """
    from nba.features.spec import default_spec
    from nba.train.evaluate import log_loss
    from nba.train.train import walk_forward

    rng = np.random.default_rng(0)
    sh = frame.copy()
    m = sh.game_class == config.CLASS_REGULAR
    lab = sh.loc[m, "h_win"].to_numpy().copy()
    rng.shuffle(lab)
    sh.loc[m, "h_win"] = lab

    _, y, p, _ = walk_forward(sh, default_spec(), [2018, 2019, 2020], verbose=False)
    base = float(y.mean())
    floor = log_loss(y, np.full_like(p, base))
    assert log_loss(y, p) > floor - 0.005, "model extracted signal from shuffled labels"
    assert float(((p > 0.5).astype(int) == y).mean()) < base + 0.02
