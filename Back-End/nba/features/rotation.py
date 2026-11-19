"""Minutes-weighted, availability-aware team strength -- the user's core ask.

Two design choices carry this module:

1. ROLL ON THE TEAM CALENDAR, NEVER THE PLAYER'S OWN GAME SEQUENCE. A player who
   misses three games has no rows for them. Rolling over his own appearances
   silently skips the gap and makes an injured player look like a full-time
   starter. Pivoting onto the team's calendar and filling absences with 0 is the
   whole difference between a real availability signal and a fictional one.

2. AVAILABILITY IS A SOFT WEIGHT, NOT A BINARY FLAG. w = exp_min * participation.
   This is what makes the model deployable: measured log loss 0.6103 with the
   projected weight versus 0.6095 substituting post-tipoff knowledge of who
   actually played. The oracle is worth 0.0008, so we can ship the honest number.
   The oracle variants below exist ONLY for backtest diagnostics and must never
   reach the serving vector -- training on information the model can never have
   at prediction time would be a second D1-class defect.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

from .. import config, paths
from . import vintage
from .gameframe import SPINE, load_spine

PLAYER_IDX = paths.INTERIM / "player_games.pkl"
OUT = paths.INTERIM / "rotation.pkl"

CONTINUITY_MIN_MINUTES = 5.0
CONTINUITY_TOP_N = 8


def _team_season_rollup(cal_games, sub, window, min_exp, rot_w):
    """Compute rollup rows for one (teamId, season_start) group.

    cal_games : ordered gameId list = the team's own calendar
    sub       : player-game rows for this team-season
    """
    n_games = len(cal_games)
    pos = {g: i for i, g in enumerate(cal_games)}
    players = sub.personId.unique()
    n_p = len(players)
    pidx = {p: j for j, p in enumerate(players)}

    mins = np.zeros((n_games, n_p))
    played = np.zeros((n_games, n_p))
    gs36 = np.full((n_games, n_p), np.nan)
    pm36 = np.full((n_games, n_p), np.nan)

    gi = sub.gameId.map(pos).to_numpy()
    pj = sub.personId.map(pidx).to_numpy()
    mins[gi, pj] = sub.minutes.to_numpy()
    played[gi, pj] = sub.played.to_numpy()
    gs36[gi, pj] = sub.gs36_post.to_numpy()
    pm36[gi, pj] = sub.pm36_post.to_numpy()

    # shift(1) then ffill: at game i this yields the player's POST-game rating
    # from his most recent appearance strictly before i -- i.e. everything he has
    # done up to tipoff and nothing after. This is exactly what the serving path
    # can reconstruct without knowing who plays tonight.
    gs_df = pd.DataFrame(gs36).shift(1).ffill().fillna(config.LEAGUE_GS36)
    pm_df = pd.DataFrame(pm36).shift(1).ffill().fillna(0.0)
    gs36f = gs_df.to_numpy()
    pm36f = pm_df.to_numpy()

    # Strictly-prior rolling means over the TEAM calendar.
    m_df = pd.DataFrame(mins)
    p_df = pd.DataFrame(played)
    exp_min = m_df.shift(1).rolling(window, min_periods=1).mean().fillna(0.0).to_numpy()
    part = p_df.shift(1).rolling(window, min_periods=1).mean().fillna(0.0).to_numpy()

    in_rot = exp_min > min_exp
    exp_min = exp_min * in_rot
    w = exp_min * part                       # deployable weight
    w_oracle = exp_min * played              # diagnostics only

    # Pairwise co-appearance, accumulated strictly before each game.
    co = np.zeros((n_p, n_p))
    cont_raw = np.zeros(n_games)
    heavy = mins >= CONTINUITY_MIN_MINUTES

    # Quality weights for the availability channel, floored at zero. This is
    # `nba/features/state.py::PlayerSlot.availability_quality` in array form,
    # and that docstring carries the argument for the rating, for using the
    # unmarked rating, and for the floor. The two must stay the same function
    # or train/serve parity on `avail_share` breaks, which
    # tests/test_train_serve_parity.py sweeps exhaustively.
    qual = np.maximum(gs36f, 0.0)

    rows = []
    for i in range(n_games):
        wi = w[i]
        sw = wi.sum()
        # Availability is now a share of projected RATING-minutes rather than
        # of projected minutes, so that an absence is priced by who is absent
        # and not only by how long he would have played. No player is marked
        # out on the training path, so the numerator differs from the
        # denominator here only through `part`, exactly as it did before.
        qi = qual[i]
        avail_num = (wi * qi).sum()
        avail_den = (exp_min[i] * qi).sum()

        if sw > 0:
            tal = float((wi * gs36f[i]).sum() / sw)
            pmw = float((wi * pm36f[i]).sum() / sw)
            shares = wi / sw
            hhi = float((shares ** 2).sum())
        else:
            tal, pmw, hhi = np.nan, np.nan, np.nan

        woi = w_oracle[i]
        swo = woi.sum()
        tal_o = float((woi * gs36f[i]).sum() / swo) if swo > 0 else np.nan

        top = np.argsort(-wi)[:CONTINUITY_TOP_N]
        top = top[wi[top] > 0]
        if len(top) >= 2:
            sub_co = co[np.ix_(top, top)]
            k = len(top)
            cont_raw[i] = (sub_co.sum() - np.trace(sub_co)) / (k * (k - 1))
        cont_norm = cont_raw[i] / max(i, 1)

        rows.append((cal_games[i], tal, pmw,
                     float(avail_num / avail_den) if avail_den > 0 else np.nan,
                     int((wi >= rot_w).sum()), hhi,
                     float(np.sort(shares)[::-1][:5].sum()) if sw > 0 else np.nan,
                     cont_norm, tal_o))

        h = heavy[i]
        if h.any():
            idx = np.where(h)[0]
            co[np.ix_(idx, idx)] += 1.0

    return rows


#: Columns of the rollup frame, in order. Named once because two callers build
#: the same frame and one of them used to carry its own copy of this list.
ROLLUP_COLUMNS = ["gameId", "teamId", "season_start", "talent", "pm_weighted",
                  "avail_share", "n_rot", "hhi", "top5_share",
                  "continuity_norm", "talent_oracle"]


def rollup_from_frames(pg, spine, window: int = config.ROLL_WINDOW,
                       min_exp: float = config.MIN_EXP_MINUTES,
                       rot_w: float = config.ROTATION_MIN_WEIGHT):
    """The rotation rollup for a player frame and a spine. Returns (frame, n).

    ONE COPY OF THIS LOOP (round 2, regression 31). It existed twice:
    `build_rotation` below read the player frame from a fixed path, so
    `nba/experiments/inputs.py` repeated the whole loop to pass a frame in, and
    the comment it wrote explaining the duplication did not notice that the
    line it copied was the memory anti-pattern round 1 had already filed.
    Passing the frame in is the only difference between the two callers, so it
    is an argument now.

    THE LINE THAT WAS COPIED. It was
    `dict(list(pg.groupby(["teamId", "season_start"], sort=False)))`, which
    materialises every group as its own DataFrame and so holds a second full
    copy of a 282 MB frame for the life of the loop. `.indices` gives the same
    lookup from one int64 array per group, about 7 MB over the whole frame
    instead of 282, and `take` then materialises one team-season at a time,
    which is what the body wanted in the first place. The arithmetic is
    untouched: `_team_season_rollup` gets the same rows in the same order.
    """
    cal = (spine[["gameId", "teamId", "season_start", "dt"]]
           .sort_values(["teamId", "season_start", "dt", "gameId"]))
    positions = pg.groupby(["teamId", "season_start"], sort=False).indices

    out_rows = []
    n_grp = 0
    for (tid, ssn), cg in cal.groupby(["teamId", "season_start"], sort=False):
        pos = positions.get((tid, ssn))
        if pos is None or len(pos) == 0:
            continue
        sub = pg.take(pos)
        cal_games = list(cg.gameId)
        sub = sub[sub.gameId.isin(set(cal_games))]
        if sub.empty:
            continue
        for r in _team_season_rollup(cal_games, sub, window, min_exp, rot_w):
            out_rows.append((r[0], tid, ssn) + r[1:])
        n_grp += 1

    return pd.DataFrame(out_rows, columns=ROLLUP_COLUMNS), n_grp


def build_rotation(window: int = config.ROLL_WINDOW,
                   min_exp: float = config.MIN_EXP_MINUTES,
                   rot_w: float = config.ROTATION_MIN_WEIGHT,
                   verbose: bool = True) -> pd.DataFrame:
    pg = pd.read_pickle(PLAYER_IDX)
    df, n_grp = rollup_from_frames(pg, load_spine(), window, min_exp, rot_w)
    if verbose:
        print(f"  team-seasons processed  {n_grp:,}")
    return df


def main():
    print("Building rotation rollup (minutes-weighted team strength)...")
    t0 = time.perf_counter()
    df = build_rotation()
    ok = df.dropna(subset=["talent"])
    print(f"  rows                    {len(df):,}")
    print(f"  with talent             {len(ok):,}")
    print(f"  talent mean/sd          {ok.talent.mean():.3f} / {ok.talent.std():.3f}")
    print(f"  avail_share mean        {ok.avail_share.mean():.4f}")
    print(f"  n_rot median            {ok.n_rot.median():.0f}   (target ~8)")
    print(f"  hhi mean                {ok.hhi.mean():.4f}   (target ~0.123)")
    print(f"  continuity_norm mean    {ok.continuity_norm.mean():.4f}")
    corr = ok[["talent", "talent_oracle"]].corr().iloc[0, 1]
    print(f"  corr(talent, oracle)    {corr:.4f}")
    vintage.atomic_to_pickle(df, OUT)
    vintage.stamp_stage("rotation", rows=len(df),
                        seconds=time.perf_counter() - t0,
                        inputs=["interim/" + PLAYER_IDX.name,
                                "interim/" + SPINE.name],
                        extra={"written_by": "nba.features.rotation.main"})
    print(f"  wrote {OUT.name}")
    return df


if __name__ == "__main__":
    main()
