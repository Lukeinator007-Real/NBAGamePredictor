"""The experiment harness: one walk-forward over the validation block, honestly.

Three jobs, and nothing else.

1. FIND THE INPUTS. The interim pickles are not in git, and a worktree checked
   out for an experiment usually has none of them. `use_interim_dir` points the
   feature modules' module-level output paths at a directory that does, so that
   `nba.features.assemble.build_training_frame` is reused exactly as training
   uses it rather than being reimplemented here with a different join.

2. RUN THE FOLDS. `run_config` calls `nba.train.train.walk_forward`. It does not
   fit a model itself, does not reimplement the fold boundaries and does not
   touch the recency weight. Those live in one place and this package is a
   caller.

3. RETURN UNROUNDED PER-SEASON NUMBERS. `nba.train.evaluate.evaluate` rounds
   log loss to four decimals, which is the same order as the differences a
   sweep is trying to resolve, so a rounded number cannot answer the question.
   `run_config` recovers the per-season predictions from the pooled vectors
   that `walk_forward` already returns and recomputes log loss at full
   precision, in the same order and over the same games. Nothing is refitted to
   get them.

The holdout guard from `guard.py` is applied on the way in and on the way out.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np

from .. import config
from ..train import train as train_mod
from ..train.evaluate import accuracy, brier, log_loss
from . import guard

#: Environment variable naming the directory that holds the interim pickles
#: (team_games.pkl, rest.pkl, team_form.pkl, rotation.pkl, elo.pkl,
#: player_games.pkl). Set it when running from a worktree whose own
#: Back-End/data/interim is empty. No path to another checkout is hardcoded
#: anywhere in this package.
INTERIM_ENV = "NBA_EXPERIMENTS_INTERIM"

#: The files `build_training_frame` needs, and the module attribute each one is
#: read through. Redirecting the attribute rather than copying the file is what
#: keeps this package read-only with respect to everybody else's data.
_REDIRECTS = (
    ("nba.features.gameframe", "SPINE", "team_games.pkl"),
    ("nba.features.rest", "OUT", "rest.pkl"),
    ("nba.features.team_form", "OUT", "team_form.pkl"),
    ("nba.features.rotation", "OUT", "rotation.pkl"),
    ("nba.features.rotation", "PLAYER_IDX", "player_games.pkl"),
    ("nba.features.elo", "OUT", "elo.pkl"),
    ("nba.features.player_index", "OUT", "player_games.pkl"),
)

#: Only these are needed to assemble the training frame. player_games.pkl is
#: needed as well, but only by the shrinkage sweep, so it is checked there.
FRAME_FILES = ("team_games.pkl", "rest.pkl", "team_form.pkl", "rotation.pkl",
               "elo.pkl")


class InputsMissing(Exception):
    """The interim pickles could not be found. Says where it looked."""


def resolve_interim_dir(explicit=None) -> Path:
    """The directory to read interim pickles from, or raise saying where it looked.

    Order: an explicit argument, then $NBA_EXPERIMENTS_INTERIM, then the
    checkout's own Back-End/data/interim.
    """
    from .. import paths

    tried = []
    for cand in (explicit, os.environ.get(INTERIM_ENV), paths.INTERIM):
        if not cand:
            continue
        p = Path(cand)
        tried.append(str(p))
        if all((p / f).is_file() for f in FRAME_FILES):
            return p
    raise InputsMissing(
        "none of these directories holds the interim pickles "
        f"{list(FRAME_FILES)}: {tried or ['(nothing to try)']}. "
        f"Set ${INTERIM_ENV} to a directory that does, or build them with "
        "`python -m nba.features.spine` and the other feature modules. "
        "This package never writes to data/raw or data/processed and never "
        "writes into another checkout.")


def use_interim_dir(directory) -> Path:
    """Point the feature modules' input paths at `directory`. Returns the path.

    This mutates module attributes in memory. It writes nothing, and it changes
    no file on disk, so it cannot affect another process or another checkout.
    `build_training_frame` resolves these attributes at call time, which is why
    redirecting them is enough for the real builder to be reused unchanged.
    """
    import importlib

    d = Path(directory)
    for mod_name, attr, filename in _REDIRECTS:
        mod = importlib.import_module(mod_name)
        setattr(mod, attr, d / filename)
    return d


def load_validation_frame(interim_dir=None, verbose: bool = True):
    """The training frame, with every closed season physically removed.

    Returns (frame, interim_dir). The frame is what `walk_forward` eats.
    """
    d = use_interim_dir(resolve_interim_dir(interim_dir))
    from ..features.assemble import build_training_frame

    t0 = time.time()
    df = build_training_frame()
    n_all = len(df)
    hi_all = int(df.season_start.max())
    df = guard.filter_to_experiment_window(df)
    guard.assert_frame_excludes_holdout(df)
    if verbose:
        print(f"  interim dir             {d}")
        print(f"  frame                   {n_all:,} games through {hi_all}")
        print(f"  after the holdout cut   {len(df):,} games through "
              f"{int(df.season_start.max())}  ({time.time() - t0:.1f}s)")
    return df, d


def _split_pooled(rows, y, p, elo_p):
    """Recover the per-season slices from the vectors `walk_forward` pooled.

    `walk_forward` concatenates the folds in the order it ran them and reports
    each fold's own `n`, so the split is exact. Asserted, not assumed: the
    lengths must add up to the pooled length.
    """
    counts = [int(r["n"]) for r in rows]
    total = sum(counts)
    if total != len(y) or total != len(p) or total != len(elo_p):
        raise AssertionError(
            f"fold sizes {counts} sum to {total} but the pooled vectors are "
            f"{len(y)}, {len(p)} and {len(elo_p)} long; the split would be wrong")
    out, at = {}, 0
    for r, n in zip(rows, counts):
        s = int(r["label"])
        out[s] = (y[at:at + n], p[at:at + n], elo_p[at:at + n])
        at += n
    return out


def run_config(df, spec, name="", seasons=None,
               train_from=config.TRAIN_FROM_SEASON,
               halflife=config.RECENCY_HALFLIFE_SEASONS,
               verbose=False) -> dict:
    """One walk-forward over the validation block. Returns per-season metrics.

    `df` must already be holdout free; it is re-checked here anyway. `seasons`
    defaults to `config.VALIDATION_SEASONS` and is refused if it names anything
    else. Everything about the fit itself comes from `nba.train.train`.
    """
    guard.assert_frame_excludes_holdout(df)
    test_seasons = guard.assert_seasons_allowed(
        config.VALIDATION_SEASONS if seasons is None else seasons)

    t0 = time.time()
    rows, y, p, elo_p = train_mod.walk_forward(
        df, spec, list(test_seasons), train_from=train_from,
        halflife=halflife, calibrate=True, verbose=verbose)
    by_season = _split_pooled(rows, y, p, elo_p)

    ll, br, acc, n, ell = {}, {}, {}, {}, {}
    for s, (ys, ps, es) in by_season.items():
        ll[s] = log_loss(ys, ps)
        br[s] = brier(ys, ps)
        acc[s] = accuracy(ys, ps)
        ell[s] = log_loss(ys, es)
        n[s] = int(len(ys))

    return {
        "name": name,
        "seasons": sorted(ll),
        "n_by_season": n,
        "log_loss_by_season": ll,
        "brier_by_season": br,
        "accuracy_by_season": acc,
        "elo_log_loss_by_season": ell,
        "pooled_log_loss": log_loss(y, p),
        "pooled_accuracy": accuracy(y, p),
        "n_games": int(len(y)),
        "n_train_last_fold": int(rows[-1]["n_train"]) if rows else 0,
        "train_from": int(train_from),
        "halflife": float(halflife),
        "seconds": time.time() - t0,
    }


def assert_same_games(a: dict, b: dict) -> None:
    """Refuse to pair two runs that did not score the same games.

    A sweep that changes a feature can change which rows survive
    `matrix_from_frame`, and pairing two different sets of games season by
    season would quietly compare different populations. Cheap to check, fatal
    if ignored.
    """
    if a["seasons"] != b["seasons"]:
        raise AssertionError(
            f"{a['name']!r} scored seasons {a['seasons']} but {b['name']!r} "
            f"scored {b['seasons']}; they cannot be paired")
    bad = {s: (a["n_by_season"][s], b["n_by_season"][s])
           for s in a["seasons"] if a["n_by_season"][s] != b["n_by_season"][s]}
    if bad:
        raise AssertionError(
            f"{a['name']!r} and {b['name']!r} scored different numbers of games "
            f"in {sorted(bad)}: {bad}; they cannot be paired")


def coefficients(df, spec, train_from=config.TRAIN_FROM_SEASON,
                 halflife=config.RECENCY_HALFLIFE_SEASONS) -> dict:
    """Standardised coefficients from one fit over the whole experiment window.

    A POST HOC DIAGNOSTIC, not a candidate and not a metric. Its only job is to
    let a reader ask whether a term that measured as an improvement did so with
    the sign its basketball claim predicted. A term that helps log loss with
    the wrong sign is a term that found something else, and that is worth
    knowing before anybody acts on it.

    The fit is the last validation fold's training window, through the shipped
    `fit_fold`, so nothing about the model is reimplemented here either.
    """
    from ..features.assemble import matrix_from_frame

    guard.assert_frame_excludes_holdout(df)
    last = guard.MAX_EXPERIMENT_SEASON
    X, keep = matrix_from_frame(df, spec)
    d = df.loc[keep].reset_index(drop=True)
    X = X[keep]
    ssn = d.season_start.to_numpy(int)
    reg = (d.game_class == config.CLASS_REGULAR).to_numpy()
    tr = reg & (ssn >= int(train_from)) & (ssn <= last - 2)
    w = 0.5 ** ((last - 1 - ssn[tr]) / halflife)
    model, _platt = train_mod.fit_fold(X[tr], d.h_win.to_numpy(int)[tr], w, None, None)
    lr = model.named_steps["logisticregression"]
    return {name: float(c) for name, c in zip(spec.names, lr.coef_[0])}


def elo_baseline(run: dict) -> dict:
    """The raw Elo formula's per-season log loss from the same run.

    `walk_forward` already returns `elo_p` for the scored rows, so the floor the
    model has to beat comes out of the same pass at no cost.
    """
    return dict(run["elo_log_loss_by_season"])
