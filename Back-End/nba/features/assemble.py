"""The ONE feature builder, used identically by training and by serving.

`build_matchup_vector` imports no reader, touches no module global and reads no
file. It is a pure function of (MatchupContext, FeatureSpec). Train/serve skew --
the root cause of D1 -- cannot arise if this is the only path, and
test_train_serve_parity.py asserts both paths produce byte-identical vectors.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .. import config, paths
from .spec import ALLOW_NAN, IMPUTE_PRIOR, REQUIRED, FeatureSpec, default_spec
from .state import MatchupContext, PlayerSlot, RosterState, TeamState


class FeatureUnavailable(Exception):
    """A REQUIRED feature could not be computed. Fail loudly; never invent a value."""


def _is_finite(v):
    """True only for a real, finite number. NaN, +-Inf and non-numbers are False."""
    try:
        return math.isfinite(float(v))
    except (TypeError, ValueError):
        return False


def build_matchup_vector(ctx: MatchupContext, spec: FeatureSpec) -> np.ndarray:
    """Pure. Returns a float64 array ordered exactly as spec.names."""
    # As-of discipline: both sides must be stated as of a time at or before tipoff.
    for side in (ctx.home, ctx.away):
        if side.as_of is not None and ctx.game_date is not None:
            if pd.Timestamp(side.as_of) > pd.Timestamp(ctx.game_date):
                raise FeatureUnavailable(
                    f"team {side.team_id} state as_of {side.as_of} is AFTER tipoff {ctx.game_date}")

    vals = np.empty(len(spec.features), dtype=float)
    for i, f in enumerate(spec.features):
        try:
            v = f.fn(ctx.home, ctx.away, ctx)
        except (TypeError, ValueError, AttributeError):
            v = float("nan")
        # Infinity is as unusable as NaN and must take the same path: an inf
        # survived the old isnan() check, skipped the clip and went straight
        # into the model, and json would then write it as a bare Infinity token.
        if v is None or not _is_finite(v):
            if f.null_policy == REQUIRED:
                raise FeatureUnavailable(f"required feature {f.name!r} is unavailable")
            if f.null_policy == IMPUTE_PRIOR:
                v = float(f.prior)
            # ALLOW_NAN falls through as NaN
        if _is_finite(v):
            v = min(max(float(v), f.lo), f.hi)
        else:
            v = float("nan")
        vals[i] = v
    return vals


# --------------------------------------------------------------------------
# Training path: join the interim tables into per-game TeamStates.
# --------------------------------------------------------------------------

def _side_frame(spine, rest, form, rot, side):
    """Per team-game state columns, prefixed for one side of the matchup."""
    d = spine[["gameId", "teamId", "season_start", "dt"]].merge(
        rest[["gameId", "teamId", "rest_c", "b2b", "games_in_last_7"]],
        on=["gameId", "teamId"], how="left", validate="one_to_one")
    d = d.merge(form[["gameId", "teamId", "std_net_rtg", "r10_pd", "games_played", "wins_to_date"]],
                on=["gameId", "teamId"], how="left", validate="one_to_one")
    d = d.merge(rot[["gameId", "teamId", "talent", "pm_weighted", "avail_share",
                     "n_rot", "hhi", "top5_share", "continuity_norm"]],
                on=["gameId", "teamId"], how="left", validate="one_to_one")
    ren = {c: f"{side}_{c}" for c in d.columns if c not in ("gameId",)}
    return d.rename(columns=ren)


def build_training_frame(with_continuity: bool = False) -> pd.DataFrame:
    """Wide, one row per game, with h_/a_ state columns plus the label."""
    from .elo import OUT as ELO_OUT
    from .gameframe import load_spine, to_game_frame
    from .rest import OUT as REST_OUT
    from .rotation import OUT as ROT_OUT
    from .team_form import OUT as FORM_OUT

    spine = load_spine()
    rest = pd.read_pickle(REST_OUT)
    form = pd.read_pickle(FORM_OUT)
    rot = pd.read_pickle(ROT_OUT)
    elo = pd.read_pickle(ELO_OUT)

    # h_teamId / a_teamId are supplied by the side frames below; excluding them
    # here avoids a silent _x/_y suffix collision in the merge.
    games = to_game_frame(spine)[["gameId", "dt", "season_start", "game_class",
                                  "h_win", "margin"]]

    home_side = spine[spine.home == 1]
    away_side = spine[spine.home == 0]
    h = _side_frame(home_side, rest, form, rot, "h")
    a = _side_frame(away_side, rest, form, rot, "a")

    df = games.merge(h, on="gameId", how="left", validate="one_to_one")
    df = df.merge(a, on="gameId", how="left", validate="one_to_one")
    df = df.merge(elo[["gameId", "elo_home", "elo_away", "elo_p"]],
                  on="gameId", how="left", validate="one_to_one")
    return df


def _state_from_row(row, side, dt):
    p = f"{side}_"
    return TeamState(
        team_id=int(row[p + "teamId"]),
        as_of=dt,
        season_start=int(row["season_start"]),
        games_played=int(row.get(p + "games_played") or 0),
        elo=float(row["elo_home"] if side == "h" else row["elo_away"]),
        rest_c=float(row[p + "rest_c"]),
        b2b=int(row[p + "b2b"]),
        std_net=float(row[p + "std_net_rtg"]) if pd.notna(row[p + "std_net_rtg"]) else float("nan"),
        talent=float(row[p + "talent"]) if pd.notna(row[p + "talent"]) else float("nan"),
        pm_weighted=float(row[p + "pm_weighted"]) if pd.notna(row[p + "pm_weighted"]) else float("nan"),
        avail_share=float(row[p + "avail_share"]) if pd.notna(row[p + "avail_share"]) else float("nan"),
        n_rot=float(row[p + "n_rot"]) if pd.notna(row[p + "n_rot"]) else float("nan"),
        hhi=float(row[p + "hhi"]) if pd.notna(row[p + "hhi"]) else float("nan"),
        continuity_norm=float(row[p + "continuity_norm"]) if pd.notna(row[p + "continuity_norm"]) else float("nan"),
    )


def context_from_row(row) -> MatchupContext:
    dt = row["dt"]
    return MatchupContext(game_date=dt,
                          home=_state_from_row(row, "h", dt),
                          away=_state_from_row(row, "a", dt),
                          game_class=str(row["game_class"]))


def matrix_from_frame(df: pd.DataFrame, spec: FeatureSpec):
    """Build X by running every row through the SAME pure builder used at serve time."""
    rows = df.to_dict("records")
    X = np.empty((len(rows), len(spec.features)), dtype=float)
    keep = np.ones(len(rows), dtype=bool)
    for i, r in enumerate(rows):
        try:
            X[i] = build_matchup_vector(context_from_row(r), spec)
        except FeatureUnavailable:
            keep[i] = False
    return X, keep
