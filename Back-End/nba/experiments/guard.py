"""The holdout guard. Nothing in this package may see seasons 2021 to 2024.

This is the load-bearing module of the experiments package, so it is the
smallest one and it depends on nothing but `config`.

Why it exists. Every sweep here runs many configurations against one block of
seasons and keeps the best. That procedure overfits the block it is run on, by
construction. The project's answer is that the block it overfits is the
VALIDATION block (2013 to 2020), which was created to be spent that way, and
that the HOLDOUT block (2021 to 2024) is never read by a tuning run at all. A
log loss measured on the holdout after a sweep is not an out-of-sample number
and cannot be made into one afterwards.

So the guard is enforced three times over, because one check is a comment:

  1. `assert_seasons_allowed` refuses any test season outside VALIDATION_SEASONS.
  2. `filter_to_experiment_window` physically drops every row at or after the
     first holdout season before a frame reaches a sweep, so a holdout game is
     not merely unscored, it is absent from the process.
  3. `assert_frame_excludes_holdout` re-checks a frame at the point of use, so a
     frame assembled by some other route still cannot get in.

`Back-End/tests/test_experiments.py` asserts all three, including the case of a
caller who asks for a holdout season explicitly.
"""
from __future__ import annotations

from .. import config


class HoldoutViolation(Exception):
    """Raised when an experiment touches a holdout season. Never caught in here."""


#: The last season any experiment in this package may read, in any role:
#: training, calibration or scoring. 2020 is the final validation season.
MAX_EXPERIMENT_SEASON = int(max(config.VALIDATION_SEASONS))

#: The first season that is closed. Spelled from config, not retyped.
FIRST_HOLDOUT_SEASON = int(min(config.HOLDOUT_SEASONS))

_WHY = (
    "The holdout block {lo} to {hi} is closed. Experiments in nba.experiments "
    "run on the validation block {vlo} to {vhi} only, because a metric measured "
    "on the holdout after a sweep is a tuned number, not an out-of-sample one, "
    "and tuning on the holdout is the defect this programme exists to remove."
).format(lo=min(config.HOLDOUT_SEASONS), hi=max(config.HOLDOUT_SEASONS),
         vlo=min(config.VALIDATION_SEASONS), vhi=max(config.VALIDATION_SEASONS))


def why() -> str:
    """The reason, as one paragraph, for printing in a report header."""
    return _WHY


def assert_seasons_allowed(seasons) -> tuple:
    """Return `seasons` as a tuple of ints, or raise.

    A season is allowed only if it is one of `config.VALIDATION_SEASONS`. That
    is stricter than "not in HOLDOUT_SEASONS": a season after the holdout, or a
    development season used as a test fold, would also be outside the protocol
    this package claims to follow.
    """
    out = tuple(int(s) for s in seasons)
    if not out:
        raise HoldoutViolation("no test seasons given; " + _WHY)
    allowed = set(int(s) for s in config.VALIDATION_SEASONS)
    bad = sorted(s for s in out if s not in allowed)
    if bad:
        raise HoldoutViolation(
            f"refusing to score season(s) {bad}: outside the validation block "
            f"{sorted(allowed)}. " + _WHY)
    return out


def filter_to_experiment_window(df, season_col: str = "season_start"):
    """Drop every row at or after the first holdout season.

    Applied once, as early as possible, so the holdout games are not in memory
    during a sweep rather than merely unscored by it. Nothing is lost: the
    latest validation fold (2020) trains through 2018 and calibrates on 2019.
    """
    if season_col not in df.columns:
        raise HoldoutViolation(
            f"frame has no {season_col!r} column, so the holdout cannot be "
            "excluded and it must not be used. " + _WHY)
    return df[df[season_col].astype(int) <= MAX_EXPERIMENT_SEASON].reset_index(drop=True)


def assert_frame_excludes_holdout(df, season_col: str = "season_start") -> None:
    """Raise if any row of `df` is from a closed season."""
    if season_col not in df.columns:
        raise HoldoutViolation(
            f"frame has no {season_col!r} column, so the holdout cannot be "
            "excluded and it must not be used. " + _WHY)
    seasons = df[season_col].astype(int)
    present = sorted(set(seasons[seasons >= FIRST_HOLDOUT_SEASON].tolist()))
    if present:
        raise HoldoutViolation(
            f"frame contains {len(present)} closed season(s) {present}. " + _WHY)
