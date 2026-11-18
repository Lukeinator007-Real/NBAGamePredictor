"""Guards for the validation-block experiment harness (`nba.experiments`).

Three groups, in descending order of how much damage their absence would do.

1. THE HOLDOUT GUARD. Seasons 2021 to 2024 must be unreachable from this
   package, and that has to be asserted rather than reviewed, because the whole
   value of a sweep result is the claim that the holdout did not take part in
   it. These tests need no data: they build frames by hand.

2. THE PAIRED-SE ARITHMETIC, against values computed by hand. This is where a
   sign error or a ddof mistake would silently turn noise into a
   recommendation.

3. THE HARNESS REPRODUCING A KNOWN BASELINE. Gated on the interim pickles,
   which are not in git. When they are present, `run_config` on the shipped
   spec must reproduce the per-season validation log losses that the trained
   bundle recorded, and the input rebuilders must reproduce the shipped Elo and
   rotation columns at the shipped constants.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from nba import config
from nba.experiments import guard, paired

BACKEND = Path(__file__).resolve().parents[1]
ARTIFACTS = BACKEND / "artifacts"


# ==========================================================================
# 1. The holdout guard
# ==========================================================================

def _frame(seasons):
    return pd.DataFrame({"season_start": list(seasons),
                         "gameId": [f"002{i:07d}" for i in range(len(seasons))]})


def test_the_holdout_block_is_exactly_the_closed_seasons():
    """The guard's idea of what is closed must come from config, not a literal."""
    assert guard.FIRST_HOLDOUT_SEASON == min(config.HOLDOUT_SEASONS)
    assert guard.MAX_EXPERIMENT_SEASON == max(config.VALIDATION_SEASONS)
    assert guard.MAX_EXPERIMENT_SEASON < guard.FIRST_HOLDOUT_SEASON


@pytest.mark.parametrize("season", list(config.HOLDOUT_SEASONS))
def test_a_holdout_season_cannot_be_scored(season):
    with pytest.raises(guard.HoldoutViolation):
        guard.assert_seasons_allowed([season])


def test_a_holdout_season_hidden_among_valid_ones_is_still_refused():
    """The realistic accident: someone appends a season to the validation list."""
    seasons = list(config.VALIDATION_SEASONS) + [min(config.HOLDOUT_SEASONS)]
    with pytest.raises(guard.HoldoutViolation) as exc:
        guard.assert_seasons_allowed(seasons)
    assert str(min(config.HOLDOUT_SEASONS)) in str(exc.value)


def test_a_development_season_is_refused_too():
    """Stricter than 'not the holdout': only the validation block is allowed."""
    with pytest.raises(guard.HoldoutViolation):
        guard.assert_seasons_allowed([config.DEV_MAX_SEASON])


def test_the_whole_validation_block_is_allowed():
    assert guard.assert_seasons_allowed(config.VALIDATION_SEASONS) == \
        tuple(int(s) for s in config.VALIDATION_SEASONS)


def test_no_seasons_at_all_is_refused():
    with pytest.raises(guard.HoldoutViolation):
        guard.assert_seasons_allowed([])


def test_the_window_filter_removes_every_closed_row():
    df = _frame([2012, 2013, 2019, 2020, 2021, 2022, 2023, 2024, 2025])
    cut = guard.filter_to_experiment_window(df)
    assert int(cut.season_start.max()) == guard.MAX_EXPERIMENT_SEASON
    assert len(cut) == 4
    guard.assert_frame_excludes_holdout(cut)


def test_a_frame_holding_a_closed_season_is_refused_and_named():
    df = _frame([2019, 2020, 2023])
    with pytest.raises(guard.HoldoutViolation) as exc:
        guard.assert_frame_excludes_holdout(df)
    assert "2023" in str(exc.value)


def test_a_frame_with_no_season_column_is_refused_rather_than_passed():
    """Absence of the column must fail closed. Silently passing is the hazard."""
    df = pd.DataFrame({"gameId": ["0022000001"]})
    with pytest.raises(guard.HoldoutViolation):
        guard.assert_frame_excludes_holdout(df)
    with pytest.raises(guard.HoldoutViolation):
        guard.filter_to_experiment_window(df)


def test_run_config_refuses_a_holdout_season_before_fitting_anything():
    """The entry point every sweep uses must refuse, not just the guard module.

    A frame with no usable columns is passed deliberately: if the refusal came
    after the walk-forward rather than before it, this would raise something
    other than HoldoutViolation.
    """
    from nba.experiments import harness

    df = _frame([2019, 2020])
    with pytest.raises(guard.HoldoutViolation):
        harness.run_config(df, None, seasons=[2021])


def test_run_config_refuses_a_frame_that_still_contains_the_holdout():
    from nba.experiments import harness

    df = _frame([2020, 2021])
    with pytest.raises(guard.HoldoutViolation):
        harness.run_config(df, None, seasons=[2020])


def test_no_module_in_the_package_has_a_holdout_year_as_a_literal():
    """No holdout year may appear as EXECUTABLE code anywhere in the package.

    Comments and docstrings are excluded, since the whole package explains
    itself in prose and that prose has to be able to name the closed seasons.
    What is checked is the numeric literals the interpreter actually sees: a
    bare 2021 there would mean somebody typed a season instead of reading
    `nba.config`, which is how a guard gets walked around.
    """
    import io
    import tokenize

    closed = {str(s) for s in config.HOLDOUT_SEASONS}
    pkg = BACKEND / "nba" / "experiments"
    assert pkg.is_dir(), f"{pkg} is missing"

    offenders = {}
    for path in sorted(pkg.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        hits = []
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.NUMBER and tok.string in closed:
                hits.append(f"line {tok.start[0]}: {tok.string}")
        if hits:
            offenders[path.name] = hits
    assert not offenders, (
        "holdout seasons appear as numeric literals in executable code: "
        f"{offenders}. Read them from nba.config instead.")


# ==========================================================================
# 2. The paired-SE arithmetic, against hand-computed values
# ==========================================================================

def test_se_of_mean_against_a_hand_computed_case():
    """xs = [1, 2, 3, 4]: mean 2.5, sample sd sqrt(5/3), SE sd/2."""
    xs = [1.0, 2.0, 3.0, 4.0]
    assert paired.mean(xs) == pytest.approx(2.5)
    assert paired.sample_sd(xs) == pytest.approx(math.sqrt(5.0 / 3.0))
    assert paired.se_of_mean(xs) == pytest.approx(math.sqrt(5.0 / 3.0) / 2.0)


def test_se_of_mean_uses_ddof_one_not_zero():
    """The population formula would give sqrt(1.25)/2; the sample one sqrt(5/3)/2."""
    xs = [1.0, 2.0, 3.0, 4.0]
    population = math.sqrt(1.25) / 2.0
    assert paired.se_of_mean(xs) != pytest.approx(population)


def test_a_single_season_has_no_standard_error_rather_than_a_fake_one():
    assert paired.sample_sd([0.6]) == 0.0
    assert paired.se_of_mean([0.6]) == 0.0


def test_paired_delta_arithmetic_by_hand():
    """Four seasons, deltas -0.004, -0.002, 0.000, +0.002 by construction.

    mean   = -0.001
    sample sd of (-0.004, -0.002, 0.0, 0.002):
        deviations -0.003, -0.001, +0.001, +0.003
        sum of squares = 9e-6 + 1e-6 + 1e-6 + 9e-6 = 2.0e-5
        sd = sqrt(2.0e-5 / 3)
    SE     = sd / 2
    """
    base = {2013: 0.600, 2014: 0.610, 2015: 0.620, 2016: 0.630}
    var = {2013: 0.596, 2014: 0.608, 2015: 0.620, 2016: 0.632}
    d = paired.paired_delta(base, var, label="hand")

    assert d["per_season"] == pytest.approx(
        {2013: -0.004, 2014: -0.002, 2015: 0.0, 2016: 0.002}, abs=1e-12)
    assert d["mean_delta"] == pytest.approx(-0.001)
    sd = math.sqrt(2.0e-5 / 3.0)
    assert d["se"] == pytest.approx(sd / 2.0)
    assert d["t"] == pytest.approx(-0.001 / (sd / 2.0))
    assert d["n_seasons"] == 4
    assert d["seasons_better"] == 2 and d["seasons_worse"] == 2
    assert d["baseline_mean"] == pytest.approx(0.615)
    assert d["variant_mean"] == pytest.approx(0.614)


def test_paired_delta_sign_convention_is_variant_minus_baseline():
    """Negative means the variant has the lower log loss, i.e. it is better."""
    better = paired.paired_delta({2013: 0.61, 2014: 0.62},
                                 {2013: 0.60, 2014: 0.60})
    worse = paired.paired_delta({2013: 0.60, 2014: 0.60},
                                {2013: 0.61, 2014: 0.62})
    assert better["mean_delta"] < 0 and better["verdict"] == "better"
    assert worse["mean_delta"] > 0 and worse["verdict"] == "worse"


def test_paired_delta_refuses_mismatched_seasons():
    with pytest.raises(ValueError):
        paired.paired_delta({2013: 0.6}, {2014: 0.6})


def test_the_verdict_boundary_is_two_standard_errors():
    assert paired.verdict(-0.0021, 0.001) == "better"
    assert paired.verdict(-0.0019, 0.001) == "inside the noise"
    assert paired.verdict(+0.0021, 0.001) == "worse"
    assert paired.verdict(+0.0019, 0.001) == "inside the noise"


def test_a_zero_standard_error_is_read_by_sign_not_discarded():
    """Every season moving by the same amount is the strongest evidence, not the weakest."""
    assert paired.verdict(-0.0005, 0.0, n_seasons=8) == "better"
    assert paired.verdict(+0.0005, 0.0, n_seasons=8) == "worse"
    # A control that reproduces the baseline exactly is inside the noise.
    assert paired.verdict(0.0, 0.0, n_seasons=8) == "inside the noise"
    # One season is not a pairing, so nothing can be concluded from it.
    assert paired.verdict(-0.0005, 0.0, n_seasons=1) == "inside the noise"


def test_a_consistent_small_improvement_is_not_inside_the_noise():
    """The case the house style exists to catch, and its mirror.

    Eight seasons each better by 0.0005 is a real effect with a tiny SE. Eight
    seasons averaging the same 0.0005 while swinging by 0.004 is not, even
    though the pooled point estimate is identical.
    """
    seasons = list(range(2013, 2021))
    base = {s: 0.61 for s in seasons}
    steady = paired.paired_delta(base, {s: 0.6095 for s in seasons})
    assert steady["mean_delta"] == pytest.approx(-0.0005)
    assert steady["verdict"] == "better"

    noisy_vals = [0.6055, 0.6135, 0.6055, 0.6135, 0.6055, 0.6135, 0.6055, 0.6135]
    noisy = paired.paired_delta(base, dict(zip(seasons, noisy_vals)))
    assert noisy["mean_delta"] == pytest.approx(-0.0005)
    assert noisy["verdict"] == "inside the noise"


def test_norm_ppf_against_known_quantiles():
    assert paired._norm_ppf(0.5) == pytest.approx(0.0, abs=1e-12)
    assert paired._norm_ppf(0.975) == pytest.approx(1.959963984540054, abs=1e-6)
    assert paired._norm_ppf(0.95) == pytest.approx(1.6448536269514722, abs=1e-6)
    assert paired._norm_ppf(0.025) == pytest.approx(-1.959963984540054, abs=1e-6)
    assert paired._norm_ppf(0.001) == pytest.approx(-3.090232306167813, abs=1e-5)


def test_the_selection_discount_is_a_positive_magnitude_that_grows_with_m():
    """m = 1 discounts nothing; more candidates demand a bigger t."""
    assert paired.expected_best_of(1) == 0.0
    vals = [paired.expected_best_of(m) for m in (2, 5, 10, 45, 200)]
    assert all(v > 0 for v in vals)
    assert vals == sorted(vals)
    # Blom's approximation at m = 45, computed independently here.
    assert paired.expected_best_of(45) == pytest.approx(
        paired._norm_ppf((45 - 0.375) / (45 + 0.25)), abs=1e-12)
    assert paired.expected_best_of(45) == pytest.approx(2.2, abs=0.05)


def test_bonferroni_threshold_matches_the_uncorrected_case_at_m_one():
    assert paired.bonferroni_threshold(1) == pytest.approx(1.959963984540054, abs=1e-6)
    assert paired.bonferroni_threshold(45) == pytest.approx(3.26, abs=0.02)
    assert paired.bonferroni_threshold(45) > paired.bonferroni_threshold(5)


def test_survives_multiplicity_compares_against_the_magnitude_not_the_sign():
    """A delta of -1.97 SE must NOT pass a 45-way search. The sign trap.

    Comparing a negative t against a negative threshold is the error this
    checks for: it would make every candidate, including a worse one, 'survive'.
    """
    marginal = paired.survives_multiplicity(-0.000206, 0.000104, 45)
    assert marginal["t"] == pytest.approx(-1.98, abs=0.02)
    assert not marginal["beats_selection_noise"]
    assert not marginal["beats_bonferroni"]

    strong = paired.survives_multiplicity(-0.0100, 0.001, 45)
    assert strong["beats_selection_noise"] and strong["beats_bonferroni"]

    worse = paired.survives_multiplicity(+0.0100, 0.001, 45)
    assert not worse["beats_selection_noise"] and not worse["beats_bonferroni"]


# ==========================================================================
# 3. The harness against a known baseline (gated on the interim pickles)
# ==========================================================================

def _interim_dir():
    """The interim directory, or skip. Honours $NBA_EXPERIMENTS_INTERIM."""
    from nba.experiments import harness

    try:
        return harness.resolve_interim_dir(os.environ.get(harness.INTERIM_ENV))
    except harness.InputsMissing as exc:
        pytest.skip(f"interim pickles unavailable: {exc}")


def _recorded_validation_per_season():
    """The per-season validation log losses the CURRENT bundle recorded, or skip."""
    ptr = ARTIFACTS / "CURRENT"
    if not ptr.is_file():
        pytest.skip("no Back-End/artifacts/CURRENT to compare the harness against")
    build = ptr.read_text(encoding="utf-8").strip()
    mpath = ARTIFACTS / build / "metrics.json"
    if not mpath.is_file():
        pytest.skip(f"artifacts/{build}/metrics.json is absent")
    rows = json.loads(mpath.read_text(encoding="utf-8")).get("validation_per_season")
    if not rows:
        pytest.skip(f"artifacts/{build}/metrics.json has no validation_per_season")
    return build, {int(r["label"]): (float(r["log_loss"]), int(r["n"])) for r in rows}


@pytest.fixture(scope="module")
def validation_frame():
    from nba.experiments import harness

    d = _interim_dir()
    df, _ = harness.load_validation_frame(d, verbose=False)
    return df


def test_the_loaded_frame_stops_at_the_last_validation_season(validation_frame):
    guard.assert_frame_excludes_holdout(validation_frame)
    assert int(validation_frame.season_start.max()) == guard.MAX_EXPERIMENT_SEASON


def test_the_harness_reproduces_the_shipped_validation_numbers(validation_frame):
    """`run_config` on the shipped spec must match the bundle, season by season.

    The bundle rounds log loss to four decimals, so that is the tolerance. The
    game counts must match exactly: a different n means a different population
    and every paired delta in the sweep would be meaningless.
    """
    from nba.experiments import harness
    from nba.features.spec import default_spec

    build, recorded = _recorded_validation_per_season()
    run = harness.run_config(validation_frame, default_spec(), name="baseline")

    assert run["seasons"] == sorted(recorded), (
        f"harness scored {run['seasons']} but build {build} recorded "
        f"{sorted(recorded)}")
    for s in run["seasons"]:
        want_ll, want_n = recorded[s]
        assert run["n_by_season"][s] == want_n, (
            f"season {s}: harness scored {run['n_by_season'][s]} games, "
            f"build {build} scored {want_n}")
        assert round(run["log_loss_by_season"][s], 4) == pytest.approx(want_ll, abs=1e-4), (
            f"season {s}: harness log loss {run['log_loss_by_season'][s]:.6f} "
            f"against {want_ll} recorded by build {build}")


def test_the_harness_returns_unrounded_per_season_log_loss(validation_frame):
    """Four-decimal numbers cannot resolve a 0.0002 delta, so they must not be used."""
    from nba.experiments import harness
    from nba.features.spec import default_spec

    run = harness.run_config(validation_frame, default_spec(), name="baseline")
    vals = list(run["log_loss_by_season"].values())
    assert any(abs(v - round(v, 4)) > 1e-7 for v in vals), (
        "every per-season log loss is a four-decimal number, which suggests the "
        "harness is reading the rounded metrics rather than recomputing them")


def test_rebuilding_elo_at_the_shipped_constants_reproduces_the_shipped_column(
        validation_frame):
    from nba.experiments import inputs

    spine = inputs.load_experiment_spine()
    elo = inputs.elo_at(spine, k=config.ELO_K, hfa=config.ELO_HFA,
                        carryover=config.ELO_CARRYOVER,
                        mov_exponent=config.ELO_MOV_EXPONENT)
    rebuilt = inputs.frame_with_elo(validation_frame, elo)
    for col in ("elo_home", "elo_away", "elo_p"):
        err = float(np.nanmax(np.abs(rebuilt[col].to_numpy(float)
                                     - validation_frame[col].to_numpy(float))))
        assert err == 0.0, f"{col} differs by {err:.3e} at the shipped constants"


def test_rebuilding_the_rotation_at_the_shipped_constants_reproduces_the_frame(
        validation_frame):
    """Also exercises the career-sum reconstruction, which asserts its own round trip."""
    from nba.experiments import inputs

    d = _interim_dir()
    pg = pd.read_pickle(Path(d) / "player_games.pkl")
    pg = guard.filter_to_experiment_window(pg)
    pg2 = inputs.reshrink_player_frame(pg, config.SHRINK_MINUTES, config.LEAGUE_GS36)
    spine = inputs.load_experiment_spine()
    rot = inputs.rotation_at(pg2, spine)
    rebuilt = inputs.frame_with_rotation(validation_frame, rot, spine)

    for col in ("talent", "pm_weighted", "avail_share", "n_rot", "hhi"):
        for tag in ("h", "a"):
            name = f"{tag}_{col}"
            a = rebuilt[name].to_numpy(float)
            b = validation_frame[name].to_numpy(float)
            assert int(np.isnan(a).sum()) == int(np.isnan(b).sum()), \
                f"{name} null count changed on rebuild"
            err = float(np.nanmax(np.abs(a - b)))
            assert err < 1e-12, f"{name} differs by {err:.3e} at the shipped constants"


def test_the_pace_plumbing_leaves_the_shipped_nine_features_untouched(validation_frame):
    """A candidate must not perturb the features it is being compared against."""
    from nba.experiments import features as feat_mod
    from nba.experiments import inputs
    from nba.features.assemble import matrix_from_frame
    from nba.features.spec import default_spec

    spine = inputs.load_experiment_spine()
    pace, prev = inputs.pace_form(spine)
    dfp = inputs.frame_with_pace(validation_frame, pace, prev, spine)

    spec = default_spec()
    plain, keep_plain = matrix_from_frame(dfp, spec)
    with feat_mod.pace_context():
        widened, keep_widened = matrix_from_frame(dfp, spec)
    assert (keep_plain == keep_widened).all()
    assert float(np.nanmax(np.abs(plain - widened))) == 0.0


def test_every_interaction_candidate_builds_and_is_finite(validation_frame):
    """A candidate that quietly imputes its prior everywhere measures nothing."""
    from nba.experiments import features as feat_mod
    from nba.experiments import inputs
    from nba.features.assemble import matrix_from_frame

    spine = inputs.load_experiment_spine()
    pace, prev = inputs.pace_form(spine)
    dfp = inputs.frame_with_pace(validation_frame, pace, prev, spine)

    for name in feat_mod.CANDIDATES:
        spec = feat_mod.spec_with([name])
        with feat_mod.pace_context():
            X, keep = matrix_from_frame(dfp, spec)
        col = X[keep][:, -1]
        assert np.isfinite(col).all(), f"{name} produced non-finite values"
        assert float(np.nanstd(col)) > 0.0, f"{name} is constant, so it measures nothing"


def test_every_interaction_candidate_pre_registers_an_expected_sign():
    """A term with no predicted direction cannot be told from a lucky product."""
    from nba.experiments import features as feat_mod

    assert feat_mod.CANDIDATES, "no interaction candidates are declared"
    for name, entry in feat_mod.CANDIDATES.items():
        assert len(entry) == 3, f"{name} does not declare an expected sign"
        assert feat_mod.expected_sign(name) in (-1, 1), \
            f"{name} declares a sign of {entry[2]}, which is not +1 or -1"
        assert entry[0].name == name, f"{name} is keyed against {entry[0].name}"
        assert (entry[0].fn.__doc__ or "").find("CLAIM:") >= 0, \
            f"{name} has no stated basketball claim"


def test_the_candidate_count_matches_the_declared_grids():
    """`m` is part of the result, so it must be derived from the grids, not typed."""
    from nba.experiments import sweeps

    declared = (sum(len(v) for v in sweeps.ELO_OFAT.values())
                + len(sweeps.ELO_CROSS)
                + len(sweeps.SHRINK_MINUTES_GRID)
                + len(sweeps.LEAGUE_GS36_GRID)
                + len(sweeps.ROLL_WINDOW_GRID)
                + len(sweeps.SHRINK_CROSS) + 1
                + len(sweeps.INTERACTION_SINGLES) + 1
                + len(sweeps.TRAIN_FROM_GRID))
    assert sweeps.candidate_count() == declared


def test_no_sweep_grid_names_a_season_the_guard_would_refuse():
    from nba.experiments import sweeps

    for start in sweeps.TRAIN_FROM_GRID:
        assert start < guard.FIRST_HOLDOUT_SEASON
