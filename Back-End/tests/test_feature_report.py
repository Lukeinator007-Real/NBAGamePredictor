"""The imputation mask, the drop accounting, the per-build report and its gate.

Each test here pins one half of a defect the pipeline had no instrument for:

  the mask              six of nine features are IMPUTE_PRIOR, so a non-finite
                        value became the declared prior and the matrix carried
                        no record of it
  the narrowed except   a bare `except (TypeError, ValueError, AttributeError)`
                        made a broken accessor indistinguishable from missing
                        data, so a half-wired state object imputed silently
  the drop accounting   the builder returned the keep mask and nothing else, so
                        a refused row was a difference between two numbers
                        neither caller compared
  the gate              nothing compared this build's rates to the last one's,
                        and nothing refused a build whose rates were absurd

Every number quoted is measured on the real data: the pre-impute rates are
1.4455 percent for D_talent, D_pm, D_avail and D_hhi and 4.0894 percent for
D_std_net over the 30,371 rows the shipped model is fitted and calibrated on,
the post-build NaN share is exactly 0.0 for all nine, and 0 rows are dropped.
"""
import json

import numpy as np
import pandas as pd
import pytest

from nba.features import feature_report as freport
from nba.features.assemble import (DROP_REQUIRED_UNAVAILABLE,
                                   FeatureAccessorError, FeatureUnavailable,
                                   build_design_matrix, build_matchup_vector,
                                   matrix_from_frame)
from nba.features.spec import (ALLOW_NAN, CORE_FEATURES, IMPUTE_PRIOR,
                               FeatureSpec, default_spec)
from nba.features.state import MatchupContext, TeamState

#: The measured rates, as literals, so the gate is tested against the build it
#: has to not fire on.
MEASURED_RATES = {
    "D_elo": 0.0, "D_talent": 0.014455, "D_pm": 0.014455,
    "D_avail": 0.014455, "D_n_rot": 0.0, "D_hhi": 0.014455,
    "D_rest": 0.0, "D_b2b": 0.0, "D_std_net": 0.040894,
}
MEASURED_RANGES = {
    "D_elo": (-539.192476, 568.023748),
    "D_talent": (-5.938062, 5.572925),
    "D_pm": (-9.265173, 9.611102),
    "D_avail": (-0.299672, 0.316707),
    "D_n_rot": (-12.0, 11.0),
    "D_hhi": (-0.064816, 0.057502),
    "D_rest": (-5.0, 5.0),
    "D_b2b": (-1.0, 1.0),
    "D_std_net": (-31.179531, 40.0),
}
MEASURED_ROWS = 30371


def mk(team_id=1, **over):
    base = dict(team_id=team_id, as_of=pd.Timestamp("2024-01-01"),
                season_start=2023, games_played=40, elo=1500.0, rest_c=2.0,
                b2b=0, std_net=0.0, talent=11.0, pm_weighted=0.0,
                avail_share=0.95, n_rot=8, hhi=0.12, continuity_norm=0.7)
    base.update(over)
    return TeamState(**base)


def ctx(h, a, date="2024-01-02"):
    return MatchupContext(game_date=pd.Timestamp(date), home=h, away=a,
                          game_class="2")


def frame_rows(n=3, **over):
    """A tiny training frame, one row per game, in the shape the builder eats."""
    rows = []
    for i in range(n):
        r = {
            "gameId": f"002240{i:04d}", "dt": pd.Timestamp("2024-01-02"),
            "season_start": 2023, "game_class": "2", "h_win": i % 2,
            "margin": 3.0, "h_teamId": 1, "a_teamId": 2,
            "elo_home": 1520.0 + i, "elo_away": 1480.0, "elo_p": 0.55,
        }
        for side in ("h", "a"):
            r.update({
                f"{side}_teamId": 1 if side == "h" else 2,
                f"{side}_rest_c": 2.0, f"{side}_b2b": 0,
                f"{side}_std_net_rtg": 1.0 if side == "h" else -1.0,
                f"{side}_talent": 12.0 if side == "h" else 11.0,
                f"{side}_pm_weighted": 0.5, f"{side}_avail_share": 0.9,
                f"{side}_n_rot": 8.0, f"{side}_hhi": 0.12,
                f"{side}_continuity_norm": 0.7, f"{side}_games_played": 40,
            })
        r.update(over)
        rows.append(r)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# The imputation mask
# ---------------------------------------------------------------------------

def test_the_mask_marks_an_imputed_feature_and_leaves_measured_ones_alone():
    spec = default_spec()
    mask = np.zeros(len(spec.features), dtype=bool)
    v = build_matchup_vector(ctx(mk(1, talent=float("nan")), mk(2)), spec,
                             imputed_out=mask)
    i = spec.names.index("D_talent")
    assert mask[i], "D_talent was imputed and the mask does not say so"
    assert v[i] == spec.by_name("D_talent").prior
    others = [n for j, n in enumerate(spec.names) if j != i]
    assert not mask[[spec.names.index(n) for n in others]].any(), (
        "features with a measured value must not be marked imputed")


def test_an_infinity_is_imputed_and_masked_like_a_nan():
    """An inf used to survive the isnan check and go straight into the model."""
    spec = default_spec()
    mask = np.zeros(len(spec.features), dtype=bool)
    build_matchup_vector(ctx(mk(1, hhi=float("inf")), mk(2)), spec,
                         imputed_out=mask)
    assert mask[spec.names.index("D_hhi")]


def test_passing_a_mask_cannot_change_the_vector():
    """Train/serve parity rests on there being one code path, so prove it.

    The mask is filled in the same loop that fills the vector, and the vector
    must come out bit-identical whether or not a caller asked for the mask.
    """
    spec = default_spec()
    c = ctx(mk(1, talent=float("nan"), std_net=float("nan")), mk(2))
    plain = build_matchup_vector(c, spec)
    masked = build_matchup_vector(c, spec,
                                  imputed_out=np.zeros(len(spec.features), bool))
    assert plain.tobytes() == masked.tobytes()


def test_the_rate_is_measured_per_feature_over_the_kept_rows():
    spec = default_spec()
    df = frame_rows(4)
    df.loc[[1, 3], "h_talent"] = float("nan")
    build = build_design_matrix(df, spec)
    rates = build.imputation_rate()
    assert rates["D_talent"] == pytest.approx(0.5)
    assert rates["D_elo"] == 0.0
    assert build.nan_share()["D_talent"] == 0.0, (
        "an imputed feature leaves no NaN in the matrix, which is exactly why "
        "a NaN-share assertion alone can never fire")


# ---------------------------------------------------------------------------
# The narrowed except
# ---------------------------------------------------------------------------

class HalfWired:
    """A state object missing one of the attributes the spec reads.

    The pipeline's own state objects always carry all of them, which is the
    point: before the narrowing, a state that did NOT was indistinguishable
    from one whose value was absent, and the feature took its prior.
    """

    def __init__(self, src, drop):
        for f in src.__dataclass_fields__:
            if f != drop:
                setattr(self, f, getattr(src, f))


def test_a_broken_accessor_raises_instead_of_being_imputed():
    spec = FeatureSpec(tuple(f for f in CORE_FEATURES if f.name == "D_talent"))
    assert spec.features[0].null_policy == IMPUTE_PRIOR
    broken = HalfWired(mk(1), "talent")
    with pytest.raises(FeatureAccessorError) as exc:
        build_matchup_vector(ctx(broken, mk(2)), spec)
    assert "D_talent" in str(exc.value)
    assert "not imputed" in str(exc.value)


def test_a_broken_accessor_is_not_a_dropped_row():
    """It must not be swallowed by the drop path either.

    FeatureAccessorError is deliberately not a FeatureUnavailable, so
    build_design_matrix does not catch it: a state object that cannot be read
    is a defect in the code, and dropping the row quietly is how half of a
    broken accessor reaches a fitted model.
    """
    assert not issubclass(FeatureAccessorError, FeatureUnavailable)


def test_a_value_shaped_failure_is_still_treated_as_missing_data():
    """None and a non-numeric string are absent data, and still take the policy."""
    spec = FeatureSpec(tuple(f for f in CORE_FEATURES if f.name == "D_talent"))
    for bad in (None, "not a number"):
        mask = np.zeros(1, dtype=bool)
        v = build_matchup_vector(ctx(mk(1, talent=bad), mk(2)), spec,
                                 imputed_out=mask)
        assert mask[0] and v[0] == spec.features[0].prior


# ---------------------------------------------------------------------------
# The drop accounting
# ---------------------------------------------------------------------------

def test_a_refused_row_is_counted_and_attributed():
    spec = default_spec()
    df = frame_rows(3)
    df.loc[1, "elo_home"] = float("nan")          # D_elo is REQUIRED
    build = build_design_matrix(df, spec)
    assert build.n_rows == 3 and build.n_kept == 2 and build.n_dropped == 1
    assert build.drops == ((1, DROP_REQUIRED_UNAVAILABLE, "D_elo"),)
    assert build.drop_reasons() == {f"{DROP_REQUIRED_UNAVAILABLE}:D_elo": 1}
    assert not build.keep[1]


def test_matrix_from_frame_still_returns_just_the_matrix_and_the_keep_mask():
    """Every existing caller is unchanged by the richer builder underneath."""
    spec = default_spec()
    df = frame_rows(2)
    X, keep = matrix_from_frame(df, spec)
    build = build_design_matrix(df, spec)
    assert X.shape == build.X.shape and keep.tolist() == build.keep.tolist()
    assert np.array_equal(X[keep], build.X[build.keep])


def test_select_restricts_the_build_to_a_subset_of_rows():
    """The report is a statement about the FITTED rows, not about every row.

    Over all 49,524 frame rows the imputation rates are 26 percent, because no
    player data exists before 1996; over the 30,371 fitted rows they are 1.4455
    and 4.0894 percent. Slicing the one build is what keeps those two facts
    from coming out of two different code paths.
    """
    spec = default_spec()
    df = frame_rows(4)
    df.loc[[0, 1], "h_talent"] = float("nan")
    build = build_design_matrix(df, spec)
    assert build.imputation_rate()["D_talent"] == pytest.approx(0.5)
    tail = build.select(np.array([False, False, True, True]))
    assert tail.n_rows == 2
    assert tail.imputation_rate()["D_talent"] == 0.0
    with pytest.raises(ValueError):
        build.select(np.array([True, False]))


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------

def test_the_report_carries_every_measurement_the_gate_needs():
    spec = default_spec()
    df = frame_rows(4)
    df.loc[[0], "h_std_net_rtg"] = float("nan")
    build = build_design_matrix(df, spec)
    rep = freport.build_feature_report(build, spec, build_id="b1",
                                       rows_basis="four synthetic rows")
    assert rep["schema"] == freport.REPORT_SCHEMA
    assert rep["n_rows_in"] == 4 and rep["n_rows_kept"] == 4
    assert rep["n_rows_dropped"] == 0 and rep["drop_share"] == 0.0
    assert set(rep["names"]) == set(spec.names)
    f = rep["features"]["D_std_net"]
    assert f["null_policy"] == IMPUTE_PRIOR and f["prior"] == 0.0
    assert f["imputation_rate"] == pytest.approx(0.25)
    assert f["imputed_rows"] == 1
    assert f["nan_share"] == 0.0
    assert f["observed_min"] is not None and f["observed_max"] is not None
    assert freport.imputation_rates(rep)["D_std_net"] == pytest.approx(0.25)
    assert freport.observed_ranges(rep)["D_elo"]["min"] is not None


def shipped_report(**over):
    """A report carrying the MEASURED shipped numbers."""
    rep = {
        "schema": freport.REPORT_SCHEMA, "build_id": "shipped",
        "rows_basis": "the 30,371 fitted and calibrated rows",
        "n_rows_in": MEASURED_ROWS, "n_rows_kept": MEASURED_ROWS,
        "n_rows_dropped": 0, "drop_share": 0.0, "drop_reasons": {},
        "names": list(MEASURED_RATES),
        "features": {
            name: {"null_policy": IMPUTE_PRIOR if rate else "REQUIRED",
                   "prior": 0.0 if rate else None,
                   "imputation_rate": rate,
                   "imputed_rows": int(rate * MEASURED_ROWS),
                   "nan_share": 0.0, "n_distinct": 500,
                   "observed_min": MEASURED_RANGES[name][0],
                   "observed_max": MEASURED_RANGES[name][1]}
            for name, rate in MEASURED_RATES.items()
        },
    }
    rep.update(over)
    return rep


def test_the_gate_does_not_fire_on_the_shipped_build():
    """The thresholds have to let the real build through, or they are useless."""
    v = freport.gate(shipped_report(), shipped_report())
    assert v.ok and not v.hard and not v.soft, (v.hard, v.soft)
    assert v.summary() == "pass"


def test_the_hard_gate_fires_on_a_degraded_player_join():
    """The review's scenario: a refresh takes the rates to 60 percent."""
    rep = shipped_report()
    for name in ("D_talent", "D_pm", "D_avail", "D_hhi"):
        rep["features"][name]["imputation_rate"] = 0.60
    v = freport.gate(rep, shipped_report())
    assert not v.ok
    assert len(v.hard) == 4
    assert all("imputation rate 0.6000" in h for h in v.hard)
    assert "BROKEN" in v.summary()


def test_the_hard_gate_fires_on_a_constant_column_and_on_a_stray_nan():
    rep = shipped_report()
    rep["features"]["D_hhi"]["n_distinct"] = 1
    rep["features"]["D_pm"]["nan_share"] = 0.02
    v = freport.gate(rep)
    assert not v.ok
    assert any("constant" in h for h in v.hard)
    assert any("NaN share" in h for h in v.hard)


def test_an_allow_nan_feature_is_not_faulted_for_being_nan():
    rep = shipped_report()
    rep["features"]["D_pm"]["null_policy"] = ALLOW_NAN
    rep["features"]["D_pm"]["nan_share"] = 0.3
    assert freport.gate(rep).ok


def test_the_hard_gate_fires_when_the_builder_refuses_too_many_rows():
    rep = shipped_report(n_rows_dropped=400, drop_share=400 / MEASURED_ROWS,
                         drop_reasons={"required_feature_unavailable:D_elo": 400})
    v = freport.gate(rep)
    assert not v.ok and any("refused 400" in h for h in v.hard)


def test_any_dropped_row_at_all_is_a_soft_finding():
    """Measured 0 dropped, so one dropped row has a cause worth printing."""
    rep = shipped_report(n_rows_dropped=1, drop_share=1 / MEASURED_ROWS,
                         drop_reasons={"required_feature_unavailable:D_rest": 1})
    v = freport.gate(rep, shipped_report())
    assert v.ok, "one dropped row is movement, not a broken build"
    assert any("1 row(s) were refused" in s for s in v.soft)


def test_the_soft_gate_fires_on_imputation_movement_against_the_last_build():
    rep = shipped_report()
    rep["features"]["D_std_net"]["imputation_rate"] = 0.040894 + 0.02
    v = freport.gate(rep, shipped_report())
    assert v.ok
    assert any("D_std_net: imputation rate moved" in s for s in v.soft)


def test_small_imputation_movement_is_not_a_finding():
    rep = shipped_report()
    rep["features"]["D_std_net"]["imputation_rate"] = 0.040894 + 0.002
    assert not freport.gate(rep, shipped_report()).soft


def test_the_soft_gate_fires_when_an_observed_bound_jumps():
    rep = shipped_report()
    lo, hi = MEASURED_RANGES["D_elo"]
    rep["features"]["D_elo"]["observed_max"] = hi + 0.5 * (hi - lo)
    v = freport.gate(rep, shipped_report())
    assert v.ok
    assert any("D_elo: observed_max moved" in s for s in v.soft)


def test_the_soft_gate_notices_a_feature_appearing_or_disappearing():
    prev = shipped_report()
    rep = shipped_report()
    rep["features"].pop("D_hhi")
    rep["names"].remove("D_hhi")
    assert any("D_hhi: present in the previous" in s
               for s in freport.gate(rep, prev).soft)

    rep2 = shipped_report()
    prev2 = shipped_report()
    prev2["features"].pop("D_hhi")
    assert any("D_hhi: no entry in the previous" in s
               for s in freport.gate(rep2, prev2).soft)


def test_the_gate_still_judges_a_build_with_nothing_to_compare_against():
    rep = shipped_report()
    rep["features"]["D_talent"]["imputation_rate"] = 0.9
    v = freport.gate(rep, None)
    assert not v.ok and v.compared_to is None
    assert "no previous report" in "\n".join(freport.render(rep, v))


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def test_the_report_round_trips_and_the_previous_one_is_the_newest_other_build(tmp_path):
    a = tmp_path / "20260101T000000Z_aaaaaaa"
    b = tmp_path / "20260201T000000Z_bbbbbbb"
    c = tmp_path / "20260301T000000Z_ccccccc"
    for d in (a, b, c):
        d.mkdir()
    freport.write_report(a, shipped_report(build_id=a.name))
    freport.write_report(b, shipped_report(build_id=b.name))

    assert freport.read_report(a)["build_id"] == a.name
    assert freport.read_report(a / freport.REPORT_FILENAME)["build_id"] == a.name
    # c has no report, so the newest one that has is b.
    assert freport.previous_report(tmp_path, exclude_build_id=c.name)["build_id"] == b.name
    # Excluding b falls back to a rather than giving up.
    assert freport.previous_report(tmp_path, exclude_build_id=b.name)["build_id"] == a.name


def test_an_unreadable_previous_report_costs_the_comparison_not_the_build(tmp_path):
    d = tmp_path / "20260101T000000Z_aaaaaaa"
    d.mkdir()
    (d / freport.REPORT_FILENAME).write_text("{ not json", encoding="utf-8")
    assert freport.read_report(d) == {}
    assert freport.previous_report(tmp_path) == {}
    assert freport.gate(shipped_report(), freport.previous_report(tmp_path)).ok


def test_render_prints_every_feature_and_the_verdict():
    rep = shipped_report()
    text = "\n".join(freport.render(rep, freport.gate(rep, shipped_report())))
    for name in MEASURED_RATES:
        assert name in text
    assert "0.0409" in text, "the measured std_net rate must be visible"
    assert "gate: pass" in text


def test_the_written_report_is_json_a_later_build_can_read(tmp_path):
    d = tmp_path / "20260101T000000Z_aaaaaaa"
    d.mkdir()
    path = freport.write_report(d, shipped_report())
    assert json.loads(path.read_text(encoding="utf-8"))["n_rows_kept"] == MEASURED_ROWS
