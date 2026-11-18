"""The serve-path replay harness.

WHY THIS PACKAGE EXISTS

Every serving defect this project has found was invisible to the training side
tests and visible only when somebody reconstructed what the SERVER would
actually have said about a game that had already been played:

  * rest hardcoded at 2.0 days for every team, so two of nine features
    contributed an identical amount in all 870 possible matchups
  * the roster mark out inversion, where removing a below average starter
    raised his team's rating
  * the one game stale `std_net` vintage, where season to date form arrived
    lagged by a game while the rotation aggregates were current
  * roster aggregates stored at 2 decimal places, which moved served talent
    away from the training rollup by 290 times the parity tolerance

None of those four changes a single training number. All four change the number
a user sees. There was no standing measurement of the difference. This is it.

WHAT IT MEASURES

For a sample of historical games it reconstructs each side's serving state as
it stood the day before tipoff, pushes it through the bundle format the API
reads, assembles the matchup vector through the SAME pure builder the API uses
(`nba.features.assemble.build_matchup_vector`), scores it through the shipped
model card, and compares the result against the training replay probability for
that same game. It reports the log loss gap, the distribution of the
probability difference, the worst offenders, and which FEATURE accounts for most
of the divergence.

A single pooled number would say that something is wrong. The per feature
attribution says what.

THE HONESTY PROBLEM, AND THE GUARD

Reconstructing "what the server would have said on date D" is only meaningful
if the reconstruction is itself leak free. The interim tables carry the whole
history, so it is easy to let a game played after D into the rebuild and
produce a flattering gap. `nba.replay.leakguard` is the answer, and it does two
separate things:

  1. A static assertion. Every frame handed to the state builder is checked to
     contain no row at or after the cutoff, and the Elo ratings dict is itself
     the output of a pass over that same truncated frame. The builder is pure,
     so its output is a function of those arguments alone.

  2. An empirical proof. The post cutoff half of the SOURCE frames is scrambled
     and separately deleted, the whole reconstruction is run again, and the
     resulting bundle payload must be byte identical. If any post cutoff datum
     reached the answer, that comparison fails.

The second is the one that is worth trusting, because it tests the pipeline
rather than the intention. Its result, and the number of rows it perturbed, are
recorded in every report.

ENTRY POINT

    python -m nba.replay --help
"""
from __future__ import annotations

from .leakguard import (LeakGuardError, assert_strictly_prior,
                        drop_games_after, prove_no_future_dependence,
                        scramble_after)
from .reconstruct import (CUTOFF_RULE, Frames, ReplayUnavailable, cutoff_for,
                          load_frames, reconstruct_snapshot, redirect_interim,
                          serve_matchup, through_bundle_format)
from .sampling import (DEFAULT_MIN_GAMES_PLAYED, eligible_games,
                       sample_fingerprint, stratified_sample)
from .harness import (DEFAULT_SAMPLE, SCHEMA, SCHEMA_VERSION, render_lines,
                      run_replay, write_report)

__all__ = [
    "CUTOFF_RULE",
    "DEFAULT_MIN_GAMES_PLAYED",
    "DEFAULT_SAMPLE",
    "SCHEMA",
    "SCHEMA_VERSION",
    "Frames",
    "LeakGuardError",
    "ReplayUnavailable",
    "assert_strictly_prior",
    "cutoff_for",
    "drop_games_after",
    "eligible_games",
    "load_frames",
    "prove_no_future_dependence",
    "reconstruct_snapshot",
    "redirect_interim",
    "render_lines",
    "run_replay",
    "sample_fingerprint",
    "scramble_after",
    "serve_matchup",
    "stratified_sample",
    "through_bundle_format",
    "write_report",
]
