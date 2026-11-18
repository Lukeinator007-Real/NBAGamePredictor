"""The leak guard: proving a reconstruction used nothing after the cutoff.

A replay harness that accidentally reads a game played after the cutoff reports
a gap that looks good for the wrong reason, and it is the easiest mistake to
make here because every interim table carries the whole history in one frame.

Two independent guards live in this module, and the report records both.

STATIC GUARD, `assert_strictly_prior`
    Called on every frame immediately before it is handed to the state builder.
    The builder (`nba.features.state_store.serving_state_from_frames` and the
    `team_form` / `rotation` functions it calls) opens no file and reads no
    module global other than constants in `nba.config`, so its output is a
    function of its arguments. If none of those arguments carries a row at or
    after the cutoff, no post cutoff datum can be in the answer. The assertion
    names the offending rows rather than reporting a count, so a failure is
    diagnosable.

EMPIRICAL PROOF, `prove_no_future_dependence`
    The static guard tests the frames that reach the builder. It cannot see a
    leak that enters through some other argument, such as a ratings dict built
    over the full history. So this takes the SOURCE frames, mutilates
    everything at or after the cutoff, reruns the entire reconstruction, and
    requires the result to be byte identical. Two kinds of mutilation, because
    they fail differently:

      * `scramble_after` replaces every measured value in the post cutoff rows
        with noise. A reconstruction that reads a post cutoff score, minute or
        rating changes its answer.
      * `drop_games_after` deletes those games outright. A reconstruction that
        reads a post cutoff row COUNT, or the shape of the future schedule,
        changes its answer.

    Identity columns are preserved by the scramble and whole games are dropped
    as a unit, so the frames stay well formed and the rerun exercises the real
    path rather than failing on a malformed input.

    This is the guard worth trusting. The static one asserts that the code does
    the right thing; this one measures that it did.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


class LeakGuardError(AssertionError):
    """A frame or a reconstruction was found to depend on post cutoff data."""


#: Columns that identify a row rather than describe a result. The scramble
#: leaves these alone so the frames stay joinable and the rerun fails for the
#: right reason if it fails at all.
IDENTITY_COLUMNS = frozenset({
    "gameId", "teamId", "personId", "opponentTeamId", "dt", "season_start",
    "game_class", "home", "teamCity", "teamName", "firstName", "lastName",
    "arenaId",
})


def assert_strictly_prior(name: str, frame, cutoff, date_col: str = "dt",
                          max_named: int = 3) -> int:
    """Raise `LeakGuardError` unless every row of `frame` precedes `cutoff`.

    Args:
        name: what this frame is, used in the message. A failure has to say
            which input leaked, not merely that one did.
        frame: a DataFrame, or None or empty, both of which pass trivially.
        cutoff: the as-of boundary. Rows at the boundary FAIL: the cutoff is
            exclusive, because a game at the cutoff instant has not been played
            as far as the state is concerned.
        date_col: the timestamp column to test.
        max_named: how many offending rows to name in the message.

    Returns the number of rows checked, so a caller can record that the guard
    actually looked at something rather than passing on an empty frame.
    """
    if frame is None or len(frame) == 0:
        return 0
    if date_col not in frame.columns:
        raise LeakGuardError(
            f"cannot verify {name}: it has no {date_col!r} column, so there is "
            f"no way to show it holds nothing after {cutoff}")
    ts = pd.to_datetime(frame[date_col])
    if ts.isna().any():
        n_na = int(ts.isna().sum())
        raise LeakGuardError(
            f"{name} has {n_na} row(s) with no {date_col}, which cannot be "
            f"shown to precede {cutoff}; refusing to call the reconstruction "
            f"leak free")
    future = ts >= pd.Timestamp(cutoff)
    n = int(future.sum())
    if n:
        offenders = frame.loc[future].head(max_named)
        shown = ", ".join(
            str(tuple(r[c] for c in ("gameId", "teamId", date_col) if c in offenders.columns))
            for _, r in offenders.iterrows())
        raise LeakGuardError(
            f"{name} carries {n} row(s) at or after the cutoff {cutoff}, so a "
            f"state built from it would not be the state the server held the "
            f"day before tipoff. First offenders: {shown}")
    return int(len(frame))


def _measured_columns(frame) -> list:
    """Numeric columns that describe an outcome rather than identify a row."""
    return [c for c in frame.columns
            if c not in IDENTITY_COLUMNS
            and pd.api.types.is_numeric_dtype(frame[c])]


def scramble_after(frame, cutoff, rng, date_col: str = "dt"):
    """Replace every measured value in the post cutoff rows with noise.

    Returns a copy. Identity columns (see `IDENTITY_COLUMNS`) are untouched, so
    joins, calendars and groupings survive and the rerun exercises the real
    reconstruction. The noise is deliberately far outside the real range of
    every column so that a leak shows up as a large difference rather than a
    difference in the last bit.

    Also returns nothing about what it did: use `count_after` for that.
    """
    out = frame.copy()
    ts = pd.to_datetime(out[date_col])
    mask = (ts >= pd.Timestamp(cutoff)).to_numpy()
    if not mask.any():
        return out
    k = int(mask.sum())
    for col in _measured_columns(out):
        noise = rng.normal(loc=500.0, scale=250.0, size=k)
        values = out[col].to_numpy(dtype="float64", copy=True)
        values[mask] = noise
        out[col] = values
    return out


def drop_games_after(frame, cutoff, date_col: str = "dt"):
    """Delete every row at or after the cutoff. Returns a copy.

    Dropping is done on the row's own timestamp, so both sides of a post cutoff
    game go together and the home/away self merge in
    `nba.features.gameframe.to_game_frame` stays one to one.
    """
    ts = pd.to_datetime(frame[date_col])
    return frame.loc[ts < pd.Timestamp(cutoff)].copy()


def count_after(frame, cutoff, date_col: str = "dt") -> int:
    """How many rows sit at or after the cutoff. Used to prove a trial bit."""
    if frame is None or len(frame) == 0 or date_col not in frame.columns:
        return 0
    ts = pd.to_datetime(frame[date_col])
    return int((ts >= pd.Timestamp(cutoff)).sum())


def prove_no_future_dependence(rebuild, frames, cutoff, trials: int = 2,
                               seed: int = 0) -> dict:
    """Rerun `rebuild` on mutilated source frames and require the same answer.

    Args:
        rebuild: a callable taking a `Frames` and returning a hashable,
            comparable fingerprint of the reconstruction, normally the
            canonical JSON of the bundle format payload. It must be the WHOLE
            reconstruction, starting from the source frames, so that the cut
            itself is inside what is being tested.
        frames: the real source frames (see `nba.replay.reconstruct.Frames`).
        cutoff: the as-of boundary.
        trials: how many scramble trials to run on top of the one drop trial.
            Each trial uses a different draw, so a leak that happened to land
            on an identical value once is not mistaken for invariance.
        seed: the RNG seed, so the proof is reproducible.

    Returns a dict for the report:
        proved (bool): True only when every trial reproduced the baseline.
        trials (list): one record per trial with its kind, the number of post
            cutoff rows it perturbed, and whether the answer was identical.
        perturbed_spine_rows / perturbed_player_rows (int): the post cutoff row
            counts, so a reader can see the proof was not vacuous.
        note (str): what a pass and a failure each mean.

    Raises `LeakGuardError` when a trial changes the answer. A changed answer
    is not a measurement to be reported as a caveat; it means every number the
    harness would print is wrong, so it stops.
    """
    baseline = rebuild(frames)
    rng = np.random.default_rng(seed)

    n_spine = count_after(frames.spine, cutoff)
    n_pg = count_after(frames.pg, cutoff)

    records = []
    plans = [("dropped", None)]
    plans += [("scrambled", i) for i in range(max(0, int(trials)))]

    for kind, _ in plans:
        if kind == "dropped":
            trial_frames = frames.replace(
                spine=drop_games_after(frames.spine, cutoff),
                pg=drop_games_after(frames.pg, cutoff))
        else:
            trial_frames = frames.replace(
                spine=scramble_after(frames.spine, cutoff, rng),
                pg=scramble_after(frames.pg, cutoff, rng))
        got = rebuild(trial_frames)
        identical = bool(got == baseline)
        records.append({
            "kind": kind,
            "perturbed_spine_rows": n_spine,
            "perturbed_player_rows": n_pg,
            "identical": identical,
        })
        if not identical:
            raise LeakGuardError(
                f"the reconstruction changed when the {n_spine} spine rows and "
                f"{n_pg} player rows at or after {cutoff} were {kind}. The "
                f"rebuild therefore reads data from after the cutoff, so every "
                f"gap this harness would report is measured against a state the "
                f"server could not have held. Fix the reconstruction; do not "
                f"publish the number.")

    return {
        "proved": True,
        "method": (
            "the source frames were mutilated at or after the cutoff and the "
            "whole reconstruction was rerun; the bundle format payload had to "
            "come back byte identical"),
        "trials": records,
        "perturbed_spine_rows": n_spine,
        "perturbed_player_rows": n_pg,
        "note": (
            "a pass means no value from after the cutoff reached the answer, "
            "because changing or deleting every such value left the answer "
            "unchanged; a failure aborts the run rather than annotating it"),
    }
