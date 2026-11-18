"""Leakage guard rails.

The constancy detector is validated against the OLD leaking artifact: if it
cannot flag the known-bad columns, it cannot be trusted to clear the new ones.

EVERY CONTROL IN THIS FILE RUNS TWICE, and that is the point of the parameter
on each one. All five used to be gated on data/interim/team_games.pkl, which is
gitignored, so the detector validation, the two-pass constancy check, the Elo
pre-game recomputation and the permutation control executed only on the one
machine holding the OneDrive data. These are the four checks that stand between
this project and the defect class it was rebuilt to eliminate, and they were
the one load-bearing guarantee with no CI.

  source "fixture"  the committed slice under tests/fixtures/leakage, built by
                    tests/fixtures/build_leakage_fixture.py. Always runs.
  source "full"     the real frame over all 49,524 games. Runs where the
                    interim pickles are present, and skips elsewhere.

The fixture is a miniature league rather than a replica, so every assertion
below is a structural statement (does this column vary within a team-season, is
this rating computable from earlier games only, can the model beat the base
rate on permuted outcomes) and never a claim about a particular shipped
number. Where a threshold has to scale with the number of rows, it is written
as a function of n (see tests/leakage_fixture.py) rather than hardcoded, and at
the full frame's n it reproduces the constant it replaced.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd
import pytest

from tests import leakage_fixture as lf
from nba import config, paths
from nba.features.assemble import build_design_matrix
from nba.features.spec import default_spec
from nba.train.leakcheck import constancy_by_group

INTERIM_READY = (paths.INTERIM / "team_games.pkl").exists()
FULL_SKIP = "interim artifacts not built"

#: Test seasons for the full frame's walk-forward controls. Inside the
#: validation block, so no control here can be read as a holdout result.
FULL_TEST_SEASONS = (2018, 2019, 2020)


@dataclass(frozen=True)
class Source:
    """One frame, plus everything a control needs to know about it."""

    name: str
    frame: pd.DataFrame
    spine: pd.DataFrame
    train_from: int
    test_seasons: tuple
    constancy_from_season: int
    #: The rotation rollup and the real rest table, so the source-permutation
    #: control can rebuild the frame without reading disk a second time.
    rotation: pd.DataFrame
    rest: pd.DataFrame


@pytest.fixture(scope="module")
def fixture_source():
    if not lf.available():
        pytest.skip("committed leakage fixture absent: rebuild it with "
                    "tests/fixtures/build_leakage_fixture.py")
    spine, rot, rest = lf.load_spine(), lf.load_rotation(), lf.load_rest()
    frame = lf.training_frame(spine, rot, rest)
    return Source("fixture", frame, spine, lf.FIXTURE_TRAIN_FROM,
                  lf.FIXTURE_TEST_SEASONS, lf.FIXTURE_SEASONS[0],
                  rotation=rot, rest=rest)


@pytest.fixture(scope="module")
def full_source():
    if not INTERIM_READY:
        pytest.skip(FULL_SKIP)
    from nba.features.assemble import build_training_frame
    from nba.features.gameframe import load_spine
    from nba.features.rest import OUT as REST_OUT
    from nba.features.rotation import OUT as ROT_OUT
    return Source("full", build_training_frame(), load_spine(),
                  config.TRAIN_FROM_SEASON, FULL_TEST_SEASONS, 2010,
                  rotation=pd.read_pickle(ROT_OUT),
                  rest=pd.read_pickle(REST_OUT))


@pytest.fixture(params=["fixture", "full"])
def source(request):
    """The parameterised source. `full` skips where the interim data is absent.

    Resolved through getfixturevalue rather than by declaring both as
    arguments, because declaring both would make the `full` skip fire on the
    `fixture` parameter too and the committed half would never run. Each
    builder is module-scoped, so a frame is still built once per module.
    """
    name = "fixture_source" if request.param == "fixture" else "full_source"
    return request.getfixturevalue(name)


@pytest.fixture(params=["fixture", "full"])
def legacy_frame(request):
    """The old pipeline's output: the committed slice, or the whole file."""
    if request.param == "fixture":
        if not lf.legacy_available():
            pytest.skip("committed legacy slice absent: rebuild it with "
                        "tests/fixtures/build_leakage_fixture.py")
        return lf.load_legacy()
    if not paths.LEGACY_ENGINEERED.exists():
        pytest.skip("legacy artifact absent")
    head = pd.read_csv(paths.LEGACY_ENGINEERED, nrows=0).columns.tolist()
    fams = {fam: [c for c in head if c.startswith(f"home_{fam}_")][:25]
            for fam in ("season", "roster", "rolling")}
    cols = set(["gameId", "gameDate", "home_teamId"] + sum(fams.values(), []))
    return pd.read_csv(paths.LEGACY_ENGINEERED, usecols=lambda c: c in cols,
                       low_memory=False)


def test_the_committed_fixture_is_whole():
    """A half-regenerated fixture must fail here, not inside a control.

    Every control below rests on this slice, so the properties the slice has to
    have are asserted once, in one place: both team rows of every game, a
    rotation row and a real rest row for every team-game, the seasons the
    walk-forward folds assume, and a manifest that matches what is on disk.
    """
    if not lf.available():
        pytest.skip("committed leakage fixture absent")
    spine, rot, rest = lf.load_spine(), lf.load_rotation(), lf.load_rest()
    per_game = spine.groupby("gameId").size()
    assert (per_game == 2).all(), (
        f"{int((per_game != 2).sum())} games do not carry two team rows")
    assert spine.groupby("gameId")["home"].sum().eq(1).all()
    keys = set(zip(spine.gameId, spine.teamId))
    assert keys == set(zip(rot.gameId, rot.teamId)), (
        "the rotation slice does not cover exactly the sampled team-games")
    assert keys == set(zip(rest.gameId, rest.teamId)), (
        "the rest slice does not cover exactly the sampled team-games")
    assert tuple(sorted(spine.season_start.unique())) == lf.FIXTURE_SEASONS
    for s in lf.FIXTURE_TEST_SEASONS:
        assert s in lf.FIXTURE_SEASONS and s - 2 >= lf.FIXTURE_TRAIN_FROM, (
            f"test season {s} has no fit window inside the fixture")

    man = lf.manifest()
    assert man.get("seasons") == list(lf.FIXTURE_SEASONS)
    assert man["files"]["spine.csv.gz"]["rows"] == len(spine)
    assert man["files"]["rest.csv.gz"]["rows"] == len(rest)
    total = sum(f["bytes"] for f in man["files"].values())
    assert total < 1_000_000, (
        f"the committed fixture is {total / 1024:.0f} KiB, which is not small")


def test_detector_flags_the_old_leaking_columns(legacy_frame):
    """Validation of the DETECTOR against the known-bad artifact.

    engineered_features.csv is the output of the old pipeline. Its season_* and
    roster_* families are full-season aggregates and must be flagged; its
    rolling_* family is correctly shifted and must NOT be.
    """
    df = legacy_frame.copy()
    fams = lf.legacy_families(df)
    season, roster, rolling = fams["season"], fams["roster"], fams["rolling"]
    assert season and roster and rolling, (
        "the legacy frame carries no season_/roster_/rolling_ families, so the "
        "detector cannot be validated against it")
    df["season"] = pd.to_datetime(df.gameDate).dt.year

    share, flagged = constancy_by_group(df, ["home_teamId", "season"],
                                        season + roster + rolling)
    leaky = set(season) | set(roster)
    caught = leaky & set(flagged.index)
    assert len(caught) / max(len(leaky), 1) > 0.8, (
        f"detector only caught {len(caught)}/{len(leaky)} known-leaking columns")
    clean_flagged = set(rolling) & set(flagged.index)
    assert not clean_flagged, f"detector false-positived on shifted rolling cols: {clean_flagged}"


def test_new_features_are_not_season_constant(source):
    """Two-pass: home columns by home team, away columns by away team.

    Scoped to the modelling window. Before 1996 there is no player data at all,
    so those team-seasons are entirely null -- a coverage gap, which
    constancy_by_group now reports separately rather than flagging as constant.
    """
    df = source.frame[(source.frame.game_class == config.CLASS_REGULAR)
                      & (source.frame.season_start >= source.train_from)]
    h_cols = ["h_talent", "h_avail_share", "h_n_rot", "h_hhi", "h_std_net_rtg", "h_rest_c"]
    a_cols = ["a_talent", "a_avail_share", "a_n_rot", "a_hhi", "a_std_net_rtg", "a_rest_c"]

    _, flagged_h = constancy_by_group(df, ["h_teamId", "season_start"], h_cols)
    _, flagged_a = constancy_by_group(df, ["a_teamId", "season_start"], a_cols)
    assert flagged_h.empty, f"home-side features constant within team-season: {dict(flagged_h)}"
    assert flagged_a.empty, f"away-side features constant within team-season: {dict(flagged_a)}"


def test_no_constant_or_mostly_null_shipped_features(source):
    """No shipped feature may be constant, and none may be mostly absent.

    THE NaN SHARE IS NOT THE MEASUREMENT THAT CAN MOVE. Six of the nine
    features are IMPUTE_PRIOR, so a non-finite value becomes the declared prior
    before the matrix exists, and the post-build NaN share is exactly 0.0 for
    all nine on the shipped data. An assertion on that number alone can
    therefore never fire, which is why it is joined here by an assertion on the
    PRE-IMPUTE rate from the builder's imputation mask, which is the number
    that would actually move if a refresh degraded the player join.
    """
    spec = default_spec()
    # Include playoff classes: is_playoff is by construction constant within a
    # regular-season-only slice, which would be a meaningless failure.
    df = source.frame[source.frame.season_start >= source.constancy_from_season]
    build = build_design_matrix(df, spec)
    rates = build.imputation_rate()
    nans = build.nan_share()
    distinct = build.n_distinct()
    for name in spec.names:
        assert distinct[name] > 1, f"{name} is constant"
        assert nans[name] < 0.5, f"{name} is >50% NaN in the matrix"
        assert rates[name] < 0.5, (
            f"{name} was imputed on {rates[name]:.4f} of rows, so more than "
            f"half of the column is the declared prior rather than a "
            f"measurement")


def test_the_design_matrix_accounts_for_every_row_it_drops(source):
    """Rows the builder refuses must be counted and attributed, not differenced.

    `matrix_from_frame` used to return the matrix and the keep mask and nothing
    else, and both callers discarded the difference, so a refusal was a silent
    gap between two numbers nobody compared. Measured 0 dropped today, which is
    what makes the counter cheap to add and worth asserting.
    """
    build = build_design_matrix(source.frame, default_spec())
    assert build.n_rows == len(source.frame)
    assert build.n_kept + build.n_dropped == build.n_rows
    assert build.n_dropped == len(build.drops)
    assert sum(build.drop_reasons().values()) == build.n_dropped
    assert build.n_dropped == 0, (
        f"the builder refused {build.n_dropped} rows: "
        f"{build.drop_reasons()}")


def test_elo_is_strictly_pre_game(source):
    """The rating attached to game i must be computable from games 1..i-1 only."""
    from nba.features.elo import compute_elo
    from nba.features.gameframe import to_game_frame
    g = to_game_frame(source.spine)
    seasons = sorted(g.season_start.unique())[:2]
    g = g[g.season_start.isin(seasons)].reset_index(drop=True)
    full, _ = compute_elo(g)
    # Recompute using only the first k games; the k-th row must be identical.
    # The cut points scale with the frame, because the fixture holds a few
    # hundred games where the full frame holds a few thousand.
    n = len(g)
    assert n >= 100, f"only {n} games to recompute Elo over"
    for k in sorted({max(10, n // 10), n // 2, n - 1}):
        part, _ = compute_elo(g.iloc[:k].copy())
        assert part.elo_home.iloc[-1] == pytest.approx(full.elo_home.iloc[k - 1], abs=1e-9)
        assert part.elo_away.iloc[-1] == pytest.approx(full.elo_away.iloc[k - 1], abs=1e-9)


def test_shuffled_label_control(source):
    """Labels permuted on the ALREADY-BUILT frame. Read what this bounds.

    THIS IS THE WEAKER OF THE TWO PERMUTATION CONTROLS, and it is worth being
    precise about which failure mode it covers. The shuffle happens after the
    frame exists, so Elo, std_net, pm_weighted and the talent layer all still
    carry TRUE outcome information while the label no longer matches it. What
    that bounds is the case where a feature contains its own row's label, or a
    transform of it: such a feature would still predict the real outcome and
    could not predict the shuffled one, so the model lands at the base rate.

    What it CANNOT detect is same-game or future-window contamination, which is
    the defect the old pipeline actually had: a season aggregate computed over
    the whole season is not this row's label, so shuffling the label leaves it
    pointing at the real outcomes and the control passes. That case is covered
    by test_shuffled_source_control below, which permutes the outcomes at the
    source and rebuilds the derived chain.

    Scored against the base-rate ENTROPY, not a hardcoded constant -- the
    home-win rate is non-stationary, so a fixed threshold is meaningless.
    """
    from nba.train.evaluate import log_loss
    from nba.train.train import walk_forward

    rng = np.random.default_rng(0)
    sh = source.frame.copy()
    m = sh.game_class == config.CLASS_REGULAR
    lab = sh.loc[m, "h_win"].to_numpy().copy()
    rng.shuffle(lab)
    sh.loc[m, "h_win"] = lab

    _, y, p, _ = walk_forward(sh, default_spec(), list(source.test_seasons),
                              train_from=source.train_from, verbose=False)
    _assert_no_signal(y, p, "shuffled labels")


def test_shuffled_source_control(source):
    """Outcomes permuted AT THE SOURCE, with the derived chain rebuilt.

    This is the control the project was rebuilt to be able to make. The home
    win labels are shuffled across games and every game whose label changed is
    reversed at the spine, so the two teams swap scores and efficiency sides;
    then Elo and the whole season-to-date form layer are RECOMPUTED from those
    permuted results by their own functions. Any feature that absorbs
    same-game or future-window outcome information now absorbs the permuted
    outcome and predicts it, which shows up immediately as a model that beats
    the base rate on noise.

    Run on both sources, and on the full frame this is the first time the
    defect class the old pipeline had has been bounded empirically rather than
    by reading the transforms.

    One gap, stated rather than papered over: the player box scores behind the
    talent layer are not permuted. Game Score does not depend on the outcome,
    but plus-minus does, and the interim player index has already folded it
    into a cumulative rating, so a leak routed through plus-minus is outside
    this control. See tests/leakage_fixture.py::permute_results.
    """
    from nba.features.assemble import (build_derived_tables,
                                       training_frame_from_tables)
    from nba.train.train import walk_forward

    permuted = lf.permute_results(source.spine, seed=0)
    assert int(permuted.win.sum()) == int(source.spine.win.sum()), (
        "the permutation changed the number of wins, so it is not a "
        "permutation of the labels")
    moved = (permuted.win.to_numpy() != source.spine.win.to_numpy()).mean()
    assert moved > 0.2, (
        f"only {moved:.3f} of team-game results changed, so the permutation "
        f"barely moved anything")

    # rest is passed through, not recomputed: it is schedule-derived, so the
    # permutation cannot change it, and on the fixture the real table covers a
    # calendar the sampled spine does not hold in full.
    t = build_derived_tables(permuted, source.rotation, rest=source.rest)
    df = training_frame_from_tables(permuted, t["rest"], t["form"], t["rot"],
                                    t["elo"])
    _, y, p, _ = walk_forward(df, default_spec(), list(source.test_seasons),
                              train_from=source.train_from, verbose=False)
    _assert_no_signal(y, p, "outcomes permuted at the source")


def _assert_no_signal(y, p, what):
    """The model must do no better than the base rate on permuted outcomes.

    Both tolerances scale with n, because the same control runs on 480 fixture
    rows and on a few thousand rows of the full frame. At the full frame's n
    they reproduce the constants they replaced; at the fixture's n they are
    what 480 rows actually support. See tests/leakage_fixture.py.
    """
    from nba.train.evaluate import log_loss

    n = int(len(y))
    base = float(y.mean())
    floor = log_loss(y, np.full_like(p, base))
    got = log_loss(y, p)
    slack = lf.log_loss_tolerance(n)
    assert got > floor - slack, (
        f"model extracted signal from {what}: log loss {got:.4f} against a "
        f"base-rate floor of {floor:.4f} over n={n}, which is more than the "
        f"{slack:.4f} that n supports")
    acc = float(((p > 0.5).astype(int) == y).mean())
    tol = lf.base_rate_tolerance(base, n)
    assert acc < base + tol, (
        f"model beat the base rate on {what}: accuracy {acc:.4f} against a "
        f"base rate of {base:.4f} over n={n}, which is more than the "
        f"{tol:.4f} that n supports")


# ---------------------------------------------------------------------------
# The as_of gate. `leakcheck.as_of_violations` was dead code for two rounds.
# ---------------------------------------------------------------------------

def test_the_as_of_gate_runs_over_the_whole_frame_and_is_clean(source):
    """`docs/ARCHITECTURE_PLAN.md` step 9 specified the invariant this
    implements, "every TeamState carries as_of and the builder asserts every
    contributing source record is strictly earlier", the helper was written for
    it, and nothing called it for two review rounds.

    The trainer calls it now, before a single fold is fitted, and raises
    SystemExit on a non-zero count. This is the same call over the same frame,
    so the gate cannot pass in the trainer and fail here. It is parameterised
    over both sources, so the committed fixture exercises it in CI rather than
    only on the one machine with the interim pickles.

    `rows` is asserted as well as the counts: zero violations over zero rows is
    the answer a silently emptied frame gives, and it is not the same answer.
    Measured: 1,440 rows on the committed fixture, 49,524 on the full frame,
    0 violations on both sides of both.
    """
    from nba.train.leakcheck import (TRAINING_AS_OF_PAIRS,
                                     training_frame_as_of_report)

    report = training_frame_as_of_report(source.frame)
    assert report["rows"] == len(source.frame)
    assert report["rows"] > 1000, (
        "the " + source.name + " frame has " + str(report["rows"]) + " rows, "
        "so a clean as_of report says much less than it looks like it does")
    for as_of_col, _ in TRAINING_AS_OF_PAIRS:
        assert report["violations"][as_of_col] == 0, (
            as_of_col + " is dated at or after the tipoff it informs in "
            + str(report["violations"][as_of_col]) + " rows of the "
            + source.name + " frame, which means the feature saw the game it "
            "is predicting")
    assert report["clean"] is True


def test_the_as_of_gate_catches_a_planted_violation(source):
    """A control on the gate: it must fail when there is something to find.

    One row's home state is backdated to the day AFTER its own tipoff. If the
    gate cannot see that, a clean report from it means nothing.
    """
    from nba.train.leakcheck import training_frame_as_of_report

    planted = source.frame.copy()
    first = planted.index[0]
    planted.loc[first, "h_dt"] = (pd.to_datetime(planted.loc[first, "dt"])
                                  + pd.Timedelta(days=1))
    report = training_frame_as_of_report(planted)
    assert report["violations"]["h_dt"] == 1, report
    assert report["violations"]["a_dt"] == 0, report
    assert report["clean"] is False


def test_the_as_of_gate_does_not_call_an_empty_frame_clean():
    """Zero violations over zero rows is not a pass."""
    from nba.train.leakcheck import training_frame_as_of_report

    empty = pd.DataFrame({"dt": [], "h_dt": [], "a_dt": []})
    report = training_frame_as_of_report(empty)
    assert report["rows"] == 0
    assert report["clean"] is False
