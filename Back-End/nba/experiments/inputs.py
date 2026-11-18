"""Rebuilding the model's inputs at other constants, without touching config.py.

Three of the four sweeps need an input layer rebuilt rather than a feature
added:

  * The Elo sweep needs a fresh sequential Elo pass per candidate. `compute_elo`
    already takes every constant as an argument, so this module calls it and
    swaps the three Elo columns into the frame. Nothing is reimplemented.

  * The shrinkage sweep needs the player ratings recomputed at a different
    K and league prior, and the rotation rollup re-run on top. The stored
    player frame does not keep the career sums, but it keeps enough to recover
    them exactly, which `reshrink_player_frame` does and asserts.

  * The pace interactions need a season-to-date pace column, which
    `team_form.py` computes for seven other box-score rates and not for pace.
    `pace_form` gets it by calling the real `compute_form` with pace added to
    its column list, so the shift-then-expand discipline is the same code, not
    a copy of it.

Everything here is read-only with respect to the repository. The only writes
are to a caller-supplied temporary directory, so that the real
`build_training_frame` can be reused by pointing its input path at the rebuilt
table instead of hand-merging a parallel frame.

The holdout never enters. Every builder is handed a spine already cut at
`guard.MAX_EXPERIMENT_SEASON`, and the Elo pass is sequential, so a rating
computed over seasons up to 2020 is identical to the same rating read out of a
pass that also covered 2021 to 2024.
"""
from __future__ import annotations

import contextlib

import numpy as np
import pandas as pd

from .. import config
from . import guard

#: The columns the rotation rollup contributes to the training frame.
ROTATION_COLS = ("talent", "pm_weighted", "avail_share", "n_rot", "hhi",
                 "top5_share", "continuity_norm")


# --------------------------------------------------------------------------
# Spine
# --------------------------------------------------------------------------

def load_experiment_spine():
    """The team-game spine, cut at the last validation season."""
    from ..features.gameframe import load_spine

    spine = load_spine()
    spine = guard.filter_to_experiment_window(spine)
    guard.assert_frame_excludes_holdout(spine)
    return spine


# --------------------------------------------------------------------------
# Elo
# --------------------------------------------------------------------------

def elo_at(spine, k, hfa, carryover, mov_exponent, init=config.ELO_INIT):
    """A full Elo table at the given constants. Reuses `elo.compute_elo`."""
    from ..features.elo import compute_elo
    from ..features.gameframe import to_game_frame

    games = to_game_frame(spine)
    elo, _state = compute_elo(games, k=k, hfa=hfa, carryover=carryover,
                              init=init, mov_exponent=mov_exponent,
                              neutralize_bubble=True)
    return elo[["gameId", "elo_home", "elo_away", "elo_p"]]


def frame_with_elo(df, elo):
    """Swap the three Elo columns of `df` for those in `elo`. Returns a copy.

    The join is validated one-to-one and every row must find a partner: an Elo
    table that does not cover the frame would otherwise leave NaN in a REQUIRED
    feature and silently shrink the scored set.
    """
    out = df.drop(columns=["elo_home", "elo_away", "elo_p"]).merge(
        elo, on="gameId", how="left", validate="one_to_one")
    missing = int(out.elo_home.isna().sum())
    if missing:
        raise AssertionError(
            f"{missing} of {len(out)} games got no Elo rating from the rebuilt "
            "table; the sweep would be comparing different populations")
    return out


# --------------------------------------------------------------------------
# Player shrinkage
# --------------------------------------------------------------------------

def reshrink_player_frame(pg, shrink_minutes, league_gs36,
                          stored_k=config.SHRINK_MINUTES,
                          stored_lg=config.LEAGUE_GS36):
    """Recompute gs36/pm36 (pre and post) at a different K and league prior.

    `player_index.build_player_index` drops the career sums it shrank, keeping
    only the shrunk ratings, the career minutes and the current game's own
    Game Score. That is enough: the shrinkage is an invertible affine map in
    the sums, so

        cum_gs = gs36 * (cum_min + K0) / 36 - K0 * LG0 / 36
        cum_pm = pm36 * (cum_min + K0) / 36

    recovers them exactly, and the post-game sums follow from the same
    identity applied to `gs36_post`. Rebuilding from the raw CSVs would be the
    alternative, and it needs `data/raw`, which an experiment worktree does not
    have.

    The reconstruction is not trusted: round-tripping at the stored constants
    must reproduce the stored ratings to 1e-9, and that is asserted here rather
    than left to a test, because every downstream number depends on it.
    """
    k0, lg0, k, lg = float(stored_k), float(stored_lg), float(shrink_minutes), float(league_gs36)
    if k <= 0:
        raise ValueError("shrink_minutes must be positive, got " + repr(shrink_minutes))

    cum_min = pg["cum_min"].to_numpy(float)
    minutes = pg["minutes"].to_numpy(float)
    gs = pg["gs"].to_numpy(float)

    cum_gs = pg["gs36"].to_numpy(float) * (cum_min + k0) / 36.0 - k0 * lg0 / 36.0
    cum_pm = pg["pm36"].to_numpy(float) * (cum_min + k0) / 36.0

    post_min = cum_min + minutes
    post_gs = cum_gs + gs
    post_pm = pg["pm36_post"].to_numpy(float) * (post_min + k0) / 36.0

    # Round-trip check at the stored constants.
    chk_gs = 36.0 * (cum_gs + k0 * lg0 / 36.0) / (cum_min + k0)
    chk_post = 36.0 * (post_gs + k0 * lg0 / 36.0) / (post_min + k0)
    for name, got, want in (("gs36", chk_gs, pg["gs36"].to_numpy(float)),
                            ("gs36_post", chk_post, pg["gs36_post"].to_numpy(float))):
        err = float(np.nanmax(np.abs(got - want)))
        if not err < 1e-9:
            raise AssertionError(
                f"career sums did not round-trip: max |{name} - recomputed| = "
                f"{err:.3e}. The stored frame was not built at K={k0}, LG={lg0}, "
                "so the shrinkage sweep would be measuring the wrong thing.")

    out = pg.copy()
    out["gs36"] = 36.0 * (cum_gs + k * lg / 36.0) / (cum_min + k)
    out["pm36"] = 36.0 * cum_pm / (cum_min + k)
    out["gs36_post"] = 36.0 * (post_gs + k * lg / 36.0) / (post_min + k)
    out["pm36_post"] = 36.0 * post_pm / (post_min + k)
    return out


@contextlib.contextmanager
def league_prior(league_gs36):
    """Temporarily set `config.LEAGUE_GS36` for the duration of a rollup.

    `rotation._team_season_rollup` fills a player with no prior appearance from
    `config.LEAGUE_GS36` directly. A shrinkage sweep that changed the prior in
    the ratings but not in that fill would be measuring a mixture of two
    priors. This sets the module attribute in memory for the length of one
    rollup and restores it, and `nba/config.py` on disk is never touched.
    """
    before = config.LEAGUE_GS36
    config.LEAGUE_GS36 = float(league_gs36)
    try:
        yield
    finally:
        config.LEAGUE_GS36 = before


def rotation_at(pg, spine, window=config.ROLL_WINDOW,
                min_exp=config.MIN_EXP_MINUTES,
                rot_w=config.ROTATION_MIN_WEIGHT,
                league_gs36=config.LEAGUE_GS36):
    """The rotation rollup for a given player frame and window.

    `rotation.build_rotation` reads the player frame from a fixed path, so the
    group loop is repeated here with the frame as an argument. The per
    team-season arithmetic itself is `rotation._team_season_rollup`, called
    unchanged, which is where all the leakage discipline lives.
    """
    from ..features import rotation as rot_mod

    cal = (spine[["gameId", "teamId", "season_start", "dt"]]
           .sort_values(["teamId", "season_start", "dt", "gameId"]))
    groups = dict(list(pg.groupby(["teamId", "season_start"], sort=False)))

    out_rows = []
    with league_prior(league_gs36):
        for (tid, ssn), cg in cal.groupby(["teamId", "season_start"], sort=False):
            sub = groups.get((tid, ssn))
            if sub is None or sub.empty:
                continue
            cal_games = list(cg.gameId)
            sub = sub[sub.gameId.isin(set(cal_games))]
            if sub.empty:
                continue
            for r in rot_mod._team_season_rollup(cal_games, sub, window, min_exp, rot_w):
                out_rows.append((r[0], tid, ssn) + r[1:])

    return pd.DataFrame(out_rows, columns=[
        "gameId", "teamId", "season_start", "talent", "pm_weighted", "avail_share",
        "n_rot", "hhi", "top5_share", "continuity_norm", "talent_oracle"])


def frame_with_rotation(df, rot, spine):
    """Swap the rotation columns of `df` for those in `rot`. Returns a copy.

    The frame carries them as `h_<col>` and `a_<col>`, so the side of each
    team-game is recovered from the spine rather than guessed.
    """
    side = spine[["gameId", "teamId", "home"]]
    r = rot.merge(side, on=["gameId", "teamId"], how="inner", validate="one_to_one")
    cols = list(ROTATION_COLS)

    out = df
    for tag, flag in (("h", 1), ("a", 0)):
        piece = r[r.home == flag][["gameId"] + cols].rename(
            columns={c: f"{tag}_{c}" for c in cols})
        drop = [f"{tag}_{c}" for c in cols if f"{tag}_{c}" in out.columns]
        out = out.drop(columns=drop).merge(
            piece, on="gameId", how="left", validate="one_to_one")
    return out


# --------------------------------------------------------------------------
# Pace, for the pace interactions
# --------------------------------------------------------------------------

def pace_form(spine):
    """Season-to-date pace per team-game, plus last season's league mean pace.

    Two columns:

      `std_pace`          the team's own season-to-date pace, strictly before
                          this game. Produced by `team_form.compute_form` with
                          pace added to its column list, so the shift-then-
                          expand discipline is literally the shipped code.
      `league_pace_prev`  the league mean pace over the PREVIOUS season's
                          regular-season games. A fixed centre such as 98.0
                          would be era biased (league pace has moved by more
                          than ten possessions since 1985), and a within-season
                          league mean needs an expanding pass to stay leak free.
                          The prior season's mean is known before a ball is
                          tipped, which also makes it servable.
    """
    from ..features import team_form as tf

    before = tf.EXPANDING_COLS
    try:
        tf.EXPANDING_COLS = list(before) + (["pace"] if "pace" not in before else [])
        form = tf.compute_form(spine)
    finally:
        tf.EXPANDING_COLS = before

    out = form[["gameId", "teamId", "std_pace"]].copy()

    reg = spine[spine.game_class == config.CLASS_REGULAR]
    league = reg.groupby("season_start")["pace"].mean()
    prev = {int(s): float(league.get(s - 1, np.nan)) for s in league.index}
    return out, prev


def frame_with_pace(df, pace, prev_league, spine):
    """Add `h_std_pace`, `a_std_pace` and `league_pace_prev` to a copy of `df`."""
    side = spine[["gameId", "teamId", "home"]]
    p = pace.merge(side, on=["gameId", "teamId"], how="inner", validate="one_to_one")
    out = df
    for tag, flag in (("h", 1), ("a", 0)):
        piece = p[p.home == flag][["gameId", "std_pace"]].rename(
            columns={"std_pace": f"{tag}_std_pace"})
        out = out.merge(piece, on="gameId", how="left", validate="one_to_one")
    out["league_pace_prev"] = out.season_start.astype(int).map(prev_league)
    return out
