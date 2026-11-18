"""The ONE feature builder, used identically by training and by serving.

`build_matchup_vector` imports no reader, touches no module global and reads no
file. It is a pure function of (MatchupContext, FeatureSpec). Train/serve skew --
the root cause of D1 -- cannot arise if this is the only path, and
test_train_serve_parity.py asserts both paths produce byte-identical vectors.

MEASUREMENT, added because the builder used to throw its own evidence away.
Six of the nine shipped features are IMPUTE_PRIOR, so a non-finite value
becomes the declared prior and the matrix that comes out carries no record that
it happened. The measured pre-impute rates on the 30,371 fitted rows are 1.4455
percent for D_talent, D_pm, D_avail and D_hhi and 4.0894 percent for D_std_net,
and the post-build NaN share is exactly 0.0 for all nine, which is why a
NaN-share assertion on the matrix can never fire: the imputation happens before
the matrix exists. So the builder now fills an optional per-feature imputation
mask (`imputed_out`), `build_design_matrix` aggregates it into a
`MatrixBuild`, and `nba.features.feature_report` turns that into the per-build
report and the build gate.

The same `MatrixBuild` carries the drop accounting. `matrix_from_frame` used to
return the keep mask and nothing else, so a row the builder refused was a
silent difference between two numbers neither caller compared.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .. import config, paths
from . import team_form
from .spec import ALLOW_NAN, IMPUTE_PRIOR, REQUIRED, FeatureSpec, default_spec
from .state import MatchupContext, PlayerSlot, RosterState, TeamState

#: Canonical drop reasons, so the breakdown is grouped on a stable token rather
#: than on a message that carries a feature name and a timestamp.
DROP_REQUIRED_UNAVAILABLE = "required_feature_unavailable"
DROP_STATE_AFTER_TIPOFF = "state_as_of_after_tipoff"


class FeatureUnavailable(Exception):
    """A REQUIRED feature could not be computed. Fail loudly; never invent a value.

    `feature` and `reason` are optional and exist so that a caller can count
    drops by cause without parsing the message. `reason` is one of the
    DROP_* tokens above when it is set.
    """

    def __init__(self, message, feature=None, reason=None):
        super().__init__(message)
        self.feature = feature
        self.reason = reason


class FeatureAccessorError(RuntimeError):
    """A feature's accessor is broken, as opposed to its input being missing.

    Deliberately NOT a subclass of FeatureUnavailable: FeatureUnavailable means
    "this row cannot be built", which `build_design_matrix` handles by dropping
    the row, and a state object that does not carry the attribute a feature
    reads is a code or schema defect that must stop the build instead.

    This is the narrowing of the old `except (TypeError, ValueError,
    AttributeError)`. An AttributeError there made a partially broken accessor
    indistinguishable from genuinely missing data: the feature quietly took its
    declared prior and the imputation rate it moved was never looked at.
    """


def _is_finite(v):
    """True only for a real, finite number. NaN, +-Inf and non-numbers are False."""
    try:
        return math.isfinite(float(v))
    except (TypeError, ValueError):
        return False


def build_matchup_vector(ctx: MatchupContext, spec: FeatureSpec,
                         imputed_out=None) -> np.ndarray:
    """Pure. Returns a float64 array ordered exactly as spec.names.

    `imputed_out`, when given, must be an indexable of length
    len(spec.features); element i is set True when feature i's measured value
    was not finite and the declared IMPUTE_PRIOR value was substituted. It is
    the caller's buffer and the only thing this function writes to, so there is
    still exactly ONE code path producing the vector and no second
    implementation to drift from this one.
    """
    # As-of discipline: both sides must be stated as of a time at or before tipoff.
    for side in (ctx.home, ctx.away):
        if side.as_of is not None and ctx.game_date is not None:
            if pd.Timestamp(side.as_of) > pd.Timestamp(ctx.game_date):
                raise FeatureUnavailable(
                    f"team {side.team_id} state as_of {side.as_of} is AFTER tipoff {ctx.game_date}",
                    reason=DROP_STATE_AFTER_TIPOFF)

    vals = np.empty(len(spec.features), dtype=float)
    for i, f in enumerate(spec.features):
        try:
            v = f.fn(ctx.home, ctx.away, ctx)
        except AttributeError as exc:
            # The state object does not carry what this feature reads. That is
            # a broken accessor, not absent data, so it must not be imputed.
            raise FeatureAccessorError(
                f"feature {f.name!r} could not read the state it needs "
                f"({type(exc).__name__}: {exc}); this is a broken accessor, "
                f"not missing data, so it is not imputed") from exc
        except (TypeError, ValueError):
            # A value-shaped failure: the input was None, or a string that is
            # not a number. That IS absent data and takes the null policy.
            v = float("nan")
        imputed = False
        # Infinity is as unusable as NaN and must take the same path: an inf
        # survived the old isnan() check, skipped the clip and went straight
        # into the model, and json would then write it as a bare Infinity token.
        if v is None or not _is_finite(v):
            if f.null_policy == REQUIRED:
                raise FeatureUnavailable(
                    f"required feature {f.name!r} is unavailable",
                    feature=f.name, reason=DROP_REQUIRED_UNAVAILABLE)
            if f.null_policy == IMPUTE_PRIOR:
                v = float(f.prior)
                imputed = True
            # ALLOW_NAN falls through as NaN
        if _is_finite(v):
            v = min(max(float(v), f.lo), f.hi)
        else:
            v = float("nan")
        vals[i] = v
        if imputed_out is not None:
            imputed_out[i] = imputed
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


def training_frame_from_tables(spine, rest, form, rot, elo) -> pd.DataFrame:
    """The join, as a pure function of the five tables it reads.

    `build_training_frame` below is this function plus five `read_pickle`
    calls. Separating them is what lets a committed fixture and a
    source-permuted rebuild go through the SAME join the shipped trainer uses,
    rather than through a second copy of it that could drift.
    """
    from .gameframe import to_game_frame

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


def build_derived_tables(spine: pd.DataFrame, rot: pd.DataFrame,
                         rest: pd.DataFrame = None) -> dict:
    """Recompute every OUTCOME-DERIVED table from one spine.

    Returns ``{"rest", "form", "elo", "rot"}``, ready for
    `training_frame_from_tables`.

    form and elo are both functions of the RESULTS in `spine`, which is exactly
    why this function exists: permute the results in the spine and call this,
    and the whole derived chain is rebuilt from the permuted outcomes instead
    of being carried over from the real ones.

    The rotation rollup is passed through, because it is a function of player
    box scores rather than of game results. `rest` may be passed through for
    the same reason: it is derived from the SCHEDULE, so no permutation of
    results can change it. Pass it only when the supplied table was built over
    a calendar the spine does not hold in full, which is what the committed
    test fixture does; otherwise leave it and it is recomputed here.
    """
    from .elo import compute_elo
    from .gameframe import to_game_frame
    from .rest import compute_rest
    from .team_form import compute_form

    elo, _ = compute_elo(to_game_frame(spine))
    return {"rest": compute_rest(spine) if rest is None else rest,
            "form": compute_form(spine), "elo": elo, "rot": rot}


def build_training_frame(with_continuity: bool = False) -> pd.DataFrame:
    """Wide, one row per game, with h_/a_ state columns plus the label."""
    from .elo import OUT as ELO_OUT
    from .gameframe import load_spine
    from .rest import OUT as REST_OUT
    from .rotation import OUT as ROT_OUT
    from .team_form import OUT as FORM_OUT

    return training_frame_from_tables(
        load_spine(),
        pd.read_pickle(REST_OUT),
        pd.read_pickle(FORM_OUT),
        pd.read_pickle(ROT_OUT),
        pd.read_pickle(ELO_OUT),
    )


def _state_from_row(row, side, dt):
    p = f"{side}_"
    std_net = (float(row[p + "std_net_rtg"])
               if pd.notna(row[p + "std_net_rtg"]) else float("nan"))
    games_played = int(row.get(p + "games_played") or 0)
    return TeamState(
        team_id=int(row[p + "teamId"]),
        as_of=dt,
        season_start=int(row["season_start"]),
        games_played=games_played,
        elo=float(row["elo_home"] if side == "h" else row["elo_away"]),
        rest_c=float(row[p + "rest_c"]),
        b2b=int(row[p + "b2b"]),
        std_net=std_net,
        # The same verdict the serving state carries, from the same function,
        # so a training row and a served state describe their form layer in
        # one vocabulary. No feature reads it, so the vector is unchanged.
        form_status=team_form.classify_form(std_net, games_played),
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


@dataclass(frozen=True)
class MatrixBuild:
    """One design matrix plus the evidence of how it was produced.

    X        : (n_rows, n_features) float64, rows in the order they came in
    keep     : (n_rows,) bool, False where the builder refused the row
    imputed  : (n_rows, n_features) bool, True where a declared prior was
               substituted for a non-finite measured value
    drops    : tuple of (row_position, reason_token, feature_name_or_None)
    names    : the feature names, in column order
    """

    X: np.ndarray
    keep: np.ndarray
    imputed: np.ndarray
    drops: tuple
    names: tuple

    @property
    def n_rows(self) -> int:
        return int(self.X.shape[0])

    @property
    def n_kept(self) -> int:
        return int(self.keep.sum())

    @property
    def n_dropped(self) -> int:
        return int((~self.keep).sum())

    def drop_reasons(self) -> dict:
        """Count of dropped rows by (reason token, feature name)."""
        out: dict = {}
        for _, reason, feature in self.drops:
            key = reason if feature is None else f"{reason}:{feature}"
            out[key] = out.get(key, 0) + 1
        return out

    def imputation_rate(self) -> dict:
        """Share of KEPT rows on which each feature was imputed.

        Kept rows, because a dropped row has no vector in the matrix and
        counting it would mix two different facts into one rate.
        """
        k = self.keep
        n = int(k.sum())
        if n == 0:
            return {name: 0.0 for name in self.names}
        sub = self.imputed[k]
        return {name: float(sub[:, i].mean()) for i, name in enumerate(self.names)}

    def nan_share(self) -> dict:
        """Share of KEPT rows on which each feature is NaN in the matrix."""
        k = self.keep
        n = int(k.sum())
        if n == 0:
            return {name: 0.0 for name in self.names}
        sub = self.X[k]
        return {name: float(np.isnan(sub[:, i]).mean())
                for i, name in enumerate(self.names)}

    def observed_range(self) -> dict:
        """Per feature {"min", "max"} over the KEPT rows, NaNs ignored.

        This is the number the four-sigma stand-in was standing in for. It is
        measured on the rows that actually entered the matrix, so it is the
        range a served value can be compared against without inventing a
        distribution.
        """
        k = self.keep
        out: dict = {}
        if int(k.sum()) == 0:
            return {name: {"min": None, "max": None} for name in self.names}
        sub = self.X[k]
        for i, name in enumerate(self.names):
            col = sub[:, i]
            col = col[~np.isnan(col)]
            if col.size == 0:
                out[name] = {"min": None, "max": None}
            else:
                out[name] = {"min": float(col.min()), "max": float(col.max())}
        return out

    def select(self, row_mask) -> "MatrixBuild":
        """The same build restricted to a subset of its ORIGINAL rows.

        The report and the observed range are statements about the rows a model
        was actually fitted on, not about every row the frame happened to
        carry: measured over all 49,524 rows the imputation rates are 26
        percent because no player data exists before 1996, and over the 30,371
        fitted rows they are 1.4455 and 4.0894 percent. Slicing here rather
        than rebuilding keeps those two facts from being produced by two
        different code paths.
        """
        m = np.asarray(row_mask, dtype=bool)
        if m.shape != (self.n_rows,):
            raise ValueError(
                f"row_mask has shape {m.shape}, expected ({self.n_rows},)")
        pos = {old: new for new, old in enumerate(np.flatnonzero(m))}
        drops = tuple((pos[i], reason, feature)
                      for i, reason, feature in self.drops if i in pos)
        return MatrixBuild(X=self.X[m], keep=self.keep[m],
                           imputed=self.imputed[m], drops=drops,
                           names=self.names)

    def n_distinct(self) -> dict:
        """Count of distinct non-NaN values per feature over the KEPT rows."""
        k = self.keep
        if int(k.sum()) == 0:
            return {name: 0 for name in self.names}
        sub = self.X[k]
        return {name: int(np.unique(sub[:, i][~np.isnan(sub[:, i])]).size)
                for i, name in enumerate(self.names)}


def build_design_matrix(df: pd.DataFrame, spec: FeatureSpec) -> MatrixBuild:
    """Build X by running every row through the SAME pure builder used at serve
    time, and keep the imputation mask and the drop accounting.

    A FeatureAccessorError is NOT caught here. A state object that cannot be
    read is a defect in the code, not a row with missing data, and dropping it
    quietly is how a half-broken accessor reaches a fitted model.
    """
    rows = df.to_dict("records")
    n, m = len(rows), len(spec.features)
    X = np.empty((n, m), dtype=float)
    keep = np.ones(n, dtype=bool)
    imputed = np.zeros((n, m), dtype=bool)
    drops = []
    buf = np.zeros(m, dtype=bool)
    for i, r in enumerate(rows):
        buf[:] = False
        try:
            X[i] = build_matchup_vector(context_from_row(r), spec, imputed_out=buf)
        except FeatureUnavailable as exc:
            keep[i] = False
            X[i] = np.nan
            drops.append((i, getattr(exc, "reason", None) or "unspecified",
                          getattr(exc, "feature", None)))
        else:
            imputed[i] = buf
    return MatrixBuild(X=X, keep=keep, imputed=imputed, drops=tuple(drops),
                       names=tuple(spec.names))


def matrix_from_frame(df: pd.DataFrame, spec: FeatureSpec):
    """(X, keep) only, for the callers that want just the matrix.

    Kept so that every existing caller is unchanged. Anything that wants to
    know what the build did (the imputation rate, the drop breakdown, the
    observed range) calls `build_design_matrix` and reads the MatrixBuild.
    """
    b = build_design_matrix(df, spec)
    return b.X, b.keep
