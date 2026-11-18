"""The committed leakage fixture, and the source permutation that uses it.

Support code for tests/test_no_leakage.py. The fixture itself lives under
tests/fixtures/leakage/ and is rebuilt by
tests/fixtures/build_leakage_fixture.py; see that script for what it contains
and why rest, form and Elo are recomputed rather than committed.

Nothing here reads data/raw, data/processed or data/interim, which is the whole
point: the leakage controls used to execute only on the machine that has the
OneDrive data.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "leakage"
SPINE_CSV = FIXTURE_DIR / "spine.csv.gz"
ROTATION_CSV = FIXTURE_DIR / "rotation.csv.gz"
REST_CSV = FIXTURE_DIR / "rest.csv.gz"
LEGACY_CSV = FIXTURE_DIR / "legacy_engineered.csv.gz"
MANIFEST = FIXTURE_DIR / "MANIFEST.json"

#: Seasons the fixture holds, and the walk-forward folds they support. For test
#: season s, `walk_forward` fits on s-2 and earlier and calibrates on s-1, so
#: six seasons give two folds. Kept here rather than read from the manifest so
#: a test states what it expects.
FIXTURE_SEASONS = (2015, 2016, 2017, 2018, 2019, 2020)
FIXTURE_TRAIN_FROM = 2015
FIXTURE_TEST_SEASONS = (2019, 2020)

#: Result columns that a reversed game must have changed, and how. `win` and
#: `point_diff` and `net_rtg` invert; the score and the two efficiency sides
#: swap, because reversing a game means the other team scored those points.
#: The four-factor rates are a team's own shooting rather than an outcome and
#: are deliberately left alone.
SWAP_PAIRS = (("teamScore", "opponentScore"), ("ortg", "drtg"))
NEGATE_COLS = ("point_diff", "net_rtg")


def available() -> bool:
    return (SPINE_CSV.is_file() and ROTATION_CSV.is_file()
            and REST_CSV.is_file())


def legacy_available() -> bool:
    return LEGACY_CSV.is_file()


def manifest() -> dict:
    try:
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def load_spine() -> pd.DataFrame:
    """The committed spine slice, typed the way the real pickle is typed."""
    df = pd.read_csv(SPINE_CSV, dtype={"gameId": str, "game_class": str},
                     parse_dates=["dt"])
    return df.sort_values(["dt", "gameId", "teamId"]).reset_index(drop=True)


def load_rotation() -> pd.DataFrame:
    return pd.read_csv(ROTATION_CSV, dtype={"gameId": str})


def load_rest() -> pd.DataFrame:
    """The REAL rest rows for the sampled team-games.

    Committed rather than recomputed because rest is schedule-derived and
    carries no result, so it is correct for a permuted frame as well, whereas
    recomputing it over a sampled calendar puts almost every gap past the
    6-day clip. See tests/fixtures/build_leakage_fixture.py.
    """
    return pd.read_csv(REST_CSV, dtype={"gameId": str})


def load_legacy() -> pd.DataFrame:
    return pd.read_csv(LEGACY_CSV, low_memory=False)


def legacy_families(df: pd.DataFrame = None) -> dict:
    """``{"season", "roster", "rolling"}`` column lists in the legacy slice."""
    head = (df if df is not None else pd.read_csv(LEGACY_CSV, nrows=0)).columns
    return {fam: [c for c in head if c.startswith(f"home_{fam}_")]
            for fam in ("season", "roster", "rolling")}


def training_frame(spine: pd.DataFrame = None, rot: pd.DataFrame = None,
                   rest: pd.DataFrame = None) -> pd.DataFrame:
    """The wide training frame, built from the fixture by the real code path.

    `nba.features.assemble.build_derived_tables` recomputes form and Elo from
    the spine, takes the committed rest table as given, and
    `training_frame_from_tables` performs the same join the shipped trainer
    performs, so nothing here is a second implementation of anything.
    """
    from nba.features.assemble import (build_derived_tables,
                                       training_frame_from_tables)
    sp = load_spine() if spine is None else spine
    rt = load_rotation() if rot is None else rot
    rs = load_rest() if rest is None else rest
    t = build_derived_tables(sp, rt, rest=rs)
    return training_frame_from_tables(sp, t["rest"], t["form"], t["rot"],
                                      t["elo"])


def permute_results(spine: pd.DataFrame, seed: int = 0) -> pd.DataFrame:
    """Permute the game RESULTS at the source, keeping the frame consistent.

    The home-win labels are shuffled across games, and every game whose
    shuffled label differs from its real one is REVERSED: its two teams swap
    scores and efficiency sides, and the point differential and net rating
    change sign. So the number of home wins is exactly preserved, each game's
    margin keeps its magnitude, and what is destroyed is the association
    between a team and winning.

    This is the input to the control the old permutation test could not be.
    Shuffling labels on the already-built frame leaves Elo, std_net,
    pm_weighted and the talent layer carrying TRUE outcome information, so it
    bounds only the failure mode where a feature contains its own row's label.
    Permuting here and rebuilding the derived chain means any feature that
    absorbs same-game or future-window outcome information absorbs the
    PERMUTED outcome, and then predicts it, which is detectable.

    What this does NOT permute: the player box scores behind the talent layer.
    Game Score is outcome-independent, but plus-minus is not, and the interim
    player index has already folded it into a cumulative rating, so negating it
    for a reversed game is not possible from the committed tables. The talent
    layer therefore stays as measured, which cannot manufacture signal about a
    permuted label but does leave a plus-minus-routed leak outside this
    control's reach.
    """
    rng = np.random.default_rng(seed)
    home = spine[spine.home == 1][["gameId", "win"]].sort_values("gameId")
    gids = home.gameId.to_numpy()
    real = home.win.to_numpy().astype(int)
    shuffled = real.copy()
    rng.shuffle(shuffled)
    reverse = set(gids[shuffled != real])

    out = spine.copy()
    f = out.gameId.isin(reverse).to_numpy()
    if not f.any():
        return out
    out.loc[f, "win"] = 1 - spine.loc[f, "win"].to_numpy()
    for a, b in SWAP_PAIRS:
        if a in out.columns and b in out.columns:
            av = spine.loc[f, a].to_numpy()
            out.loc[f, a] = spine.loc[f, b].to_numpy()
            out.loc[f, b] = av
    for c in NEGATE_COLS:
        if c in out.columns:
            out.loc[f, c] = -spine.loc[f, c].to_numpy()
    return out


def base_rate_tolerance(base: float, n: int, sigmas: float = 3.0) -> float:
    """How far above the base rate an accuracy may land by chance.

    `sigmas` standard errors of a Bernoulli proportion. Written as a function
    of n rather than as a constant because the same control runs on 480 fixture
    rows and on a few thousand rows of the full frame: at n=3,369 and a base
    rate near 0.57 this returns 0.0256, next to the 0.02 the control used to
    hardcode, and at n=480 it returns 0.0680, which is what 480 rows actually
    support. The measured margins on permuted outcomes are at most +0.0021.
    """
    if n <= 0:
        return 1.0
    se = float(np.sqrt(max(base * (1.0 - base), 1e-12) / n))
    return float(sigmas * se)


#: The log-loss slack the pooled permutation control allowed before it ran on
#: anything but the full frame, and the pooled n it was chosen at (the three
#: full-frame test seasons 2018, 2019 and 2020). Kept as the anchor so the
#: control's behaviour on the full frame is unchanged.
LOGLOSS_SLACK = 0.005
LOGLOSS_SLACK_N = 3369


def log_loss_tolerance(n: int) -> float:
    """How far BELOW the base-rate entropy a null model's log loss may land.

    LOGLOSS_SLACK at LOGLOSS_SLACK_N, scaled as one over root n, because the
    quantity being bounded is a difference of two means over the same n. At the
    full frame's n it returns the 0.005 the control used to hardcode; at the
    fixture's 480 rows it returns 0.0133, against a worst measured margin of
    +0.0044 over five seeds.
    """
    if n <= 0:
        return 1.0
    return float(LOGLOSS_SLACK * np.sqrt(LOGLOSS_SLACK_N / float(n)))
