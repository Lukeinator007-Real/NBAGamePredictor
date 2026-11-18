"""Elo ratings -- the team-strength backbone.

Measured on its own (no fitted model) this reaches accuracy 0.6527 /
log loss 0.6186 on regular seasons 2013-2024, which is most of the total
achievable signal. Everything else in the model is an increment on this.

Leakage control: a single sequential pass. The rating attached to game i is
stored BEFORE game i's result is applied, so it is a pure function of games
1..i-1. `test_elo.py` asserts exactly that.
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from .. import config, paths
from . import vintage
from .gameframe import SPINE, load_spine, to_game_frame

OUT = paths.INTERIM / "elo.pkl"
STATE_OUT = paths.INTERIM / "elo_state.json"


def _expected(diff: float) -> float:
    return 1.0 / (1.0 + 10.0 ** (-diff / 400.0))


def compute_elo(games: pd.DataFrame,
                k: float = config.ELO_K,
                hfa: float = config.ELO_HFA,
                carryover: float = config.ELO_CARRYOVER,
                init: float = config.ELO_INIT,
                mov_exponent: float = config.ELO_MOV_EXPONENT,
                neutralize_bubble: bool = True):
    """Sequential Elo pass. Returns (per-game frame, final ratings dict).

    The returned frame carries PRE-GAME ratings for both sides.
    """
    games = games.sort_values(["dt", "gameId"]).reset_index(drop=True)

    rating: dict[int, float] = {}
    last_season: dict[int, int] = {}
    bubble = set(config.BUBBLE_ARENA_IDS)

    n = len(games)
    h_elo = np.empty(n); a_elo = np.empty(n)
    h_pre = np.empty(n); elo_p = np.empty(n); hfa_used = np.empty(n)

    h_ids = games.h_teamId.to_numpy()
    a_ids = games.a_teamId.to_numpy()
    seasons = games.season_start.to_numpy()
    margins = games.margin.to_numpy(dtype=float)
    arenas = games.arenaId.to_numpy()

    for i in range(n):
        ht, at, ssn = int(h_ids[i]), int(a_ids[i]), int(seasons[i])

        for t in (ht, at):
            if t not in rating:
                rating[t] = init
                last_season[t] = ssn
            elif last_season[t] != ssn:
                # Between-season regression toward the mean.
                rating[t] = init + carryover * (rating[t] - init)
                last_season[t] = ssn

        rh, ra = rating[ht], rating[at]
        # The 2020 bubble had no true home court -- all games at 3 neutral arenas.
        arena = arenas[i]
        this_hfa = 0.0 if (neutralize_bubble and arena == arena and int(arena) in bubble) else hfa

        d = rh + this_hfa - ra
        p = _expected(d)

        h_elo[i], a_elo[i], h_pre[i], elo_p[i], hfa_used[i] = rh, ra, d, p, this_hfa

        mov = margins[i]
        y = 1.0 if mov > 0 else 0.0
        winner_diff = d if y == 1.0 else -d
        mult = ((abs(mov) + 3.0) ** mov_exponent) / (7.5 + 0.006 * winner_diff)
        delta = k * mult * (y - p)

        rating[ht] = rh + delta
        rating[at] = ra - delta

    out = games[["gameId", "dt", "season_start", "game_class",
                 "h_teamId", "a_teamId", "h_win", "margin"]].copy()
    out["elo_home"] = h_elo
    out["elo_away"] = a_elo
    out["elo_diff"] = h_pre          # includes the home-court term
    out["elo_raw_diff"] = h_elo - a_elo
    out["elo_p"] = elo_p
    out["elo_hfa_used"] = hfa_used

    state = {
        "ratings": {str(t): float(r) for t, r in rating.items()},
        "last_season": {str(t): int(s) for t, s in last_season.items()},
        "last_game": {"gameId": str(games.gameId.iloc[-1]),
                      "dt": str(games.dt.iloc[-1])},
        "params": {"k": k, "hfa": hfa, "carryover": carryover,
                   "init": init, "mov_exponent": mov_exponent,
                   "neutralize_bubble": neutralize_bubble},
    }
    return out, state


def main():
    print("Computing Elo...")
    t0 = time.perf_counter()
    spine = load_spine()
    games = to_game_frame(spine)
    elo, state = compute_elo(games)

    reg = elo[(elo.game_class == config.CLASS_REGULAR) &
              (elo.season_start.between(2013, 2024))]
    y = reg.h_win.to_numpy()
    p = reg.elo_p.to_numpy().clip(1e-9, 1 - 1e-9)
    acc = float(((p > 0.5).astype(int) == y).mean())
    ll = float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))
    brier = float(np.mean((p - y) ** 2))
    print(f"  games                 {len(elo):,}")
    print(f"  raw Elo formula on regular seasons 2013-2024 (n={len(reg):,}):")
    print(f"    accuracy            {acc:.4f}   (target ~0.6527)")
    print(f"    log loss            {ll:.4f}   (target ~0.6186)")
    print(f"    brier               {brier:.4f}   (target ~0.2151)")
    print(f"    always-home         {y.mean():.4f}")

    vintage.atomic_to_pickle(elo, OUT)
    vintage.atomic_write_text(STATE_OUT, json.dumps(state, indent=2))
    vintage.stamp_stage("elo", rows=len(elo), seconds=time.perf_counter() - t0,
                        inputs=["interim/" + SPINE.name],
                        extra={"written_by": "nba.features.elo.main"})
    print(f"  wrote {OUT.name} and {STATE_OUT.name}")
    return elo


if __name__ == "__main__":
    main()
