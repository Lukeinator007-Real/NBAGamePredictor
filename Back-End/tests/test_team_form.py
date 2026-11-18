"""compute_form: the vectorised formulation must be BIT-identical to the old one.

compute_form is on the training path and on the serving path, so a change of one
part in a billion is a train/serve parity failure, not a rounding detail. The
reference implementation below is the formulation that shipped through round 2,
copied verbatim. Every test here compares against it with a uint64 view of the
float bits, so NaN positions and payloads are compared too and "close enough"
cannot pass.

A cumsum-over-count formulation was also measured: 4.6x faster than the old
code, and wrong by up to 3.553e-15 on std_net_rtg, the one column fed to the
model. `test_a_cumsum_formulation_would_not_be_bit_identical` keeps that fact in
the repository so nobody has to rediscover it.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from nba.features import team_form

COLS = team_form.EXPANDING_COLS


# --------------------------------------------------------------------------
# The previous formulation, verbatim, as the reference.
# --------------------------------------------------------------------------

def reference_compute_form(spine: pd.DataFrame) -> pd.DataFrame:
    df = spine.sort_values(["teamId", "season_start", "dt", "gameId"]).reset_index(drop=True)
    g = df.groupby(["teamId", "season_start"], sort=False)
    out = df[["gameId", "teamId", "season_start"]].copy()
    for c in COLS:
        out[f"std_{c}"] = g[c].transform(
            lambda s: s.shift(1).expanding(min_periods=3).mean())
    out["r10_pd"] = g["point_diff"].transform(
        lambda s: s.shift(1).rolling(10, min_periods=5).mean())
    out["games_played"] = g.cumcount()
    out["wins_to_date"] = g["win"].transform(lambda s: s.shift(1).cumsum())
    return out


def cumsum_compute_form(spine: pd.DataFrame) -> pd.DataFrame:
    """The rejected candidate: cumsum over a running non-null count."""
    df = spine.sort_values(["teamId", "season_start", "dt", "gameId"]).reset_index(drop=True)
    keys = ["teamId", "season_start"]
    g = df.groupby(keys, sort=False)
    out = df[["gameId", "teamId", "season_start"]].copy()
    for c in COLS:
        v = df[c].to_numpy(float)
        cs = g[c].cumsum().to_numpy() - v
        notna = df[c].notna().astype("int64")
        cnt = (notna.groupby([df[k] for k in keys], sort=False).cumsum().to_numpy()
               - notna.to_numpy())
        with np.errstate(invalid="ignore", divide="ignore"):
            m = cs / cnt
        m[cnt < 3] = np.nan
        out[f"std_{c}"] = m
    out["r10_pd"] = g["point_diff"].transform(
        lambda s: s.shift(1).rolling(10, min_periods=5).mean())
    out["games_played"] = g.cumcount()
    out["wins_to_date"] = g["win"].transform(lambda s: s.shift(1).cumsum())
    return out


def bit_mismatches(a: pd.DataFrame, b: pd.DataFrame) -> list[str]:
    """Columns that are not bit-for-bit equal, NaN positions included."""
    assert list(a.columns) == list(b.columns), "column order moved"
    out = []
    for c in a.columns:
        x, y = a[c], b[c]
        if x.dtype != y.dtype:
            out.append(f"{c}: dtype {x.dtype} vs {y.dtype}")
            continue
        if x.dtype.kind == "f":
            xv, yv = np.ascontiguousarray(x.to_numpy()), np.ascontiguousarray(y.to_numpy())
            if not (xv.view(np.uint64) == yv.view(np.uint64)).all():
                out.append(f"{c}: not bit-identical")
        elif not x.equals(y):
            out.append(f"{c}: values differ")
    return out


# --------------------------------------------------------------------------
# Synthetic spines.
# --------------------------------------------------------------------------

def make_spine(seed: int, teams=6, seasons=(2022, 2023), games=24) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for season in seasons:
        for t in range(teams):
            team_id = 1610612737 + t
            for i in range(games):
                rows.append({
                    "gameId": f"2{str(season)[2:]}{t:02d}{i:03d}",
                    "teamId": team_id,
                    "season_start": season,
                    "dt": pd.Timestamp(f"{season}-10-20") + pd.Timedelta(days=2 * i),
                    "win": int(rng.random() < 0.5),
                    "point_diff": float(rng.normal(0, 12)),
                    "net_rtg": float(rng.normal(0, 8)),
                    "ortg": float(rng.normal(112, 7)),
                    "drtg": float(rng.normal(112, 7)),
                    "eFG": float(rng.normal(0.53, 0.05)),
                    "TOVpct": float(rng.normal(0.13, 0.02)),
                    "ORBpct": float(rng.normal(0.27, 0.04)),
                    "FTr": float(rng.normal(0.25, 0.05)),
                })
    return pd.DataFrame(rows)


@pytest.mark.parametrize("seed", [1, 2, 3, 17, 2026])
def test_bit_identical_to_the_previous_formulation(seed):
    """PINS: the vectorised compute_form. Exact, not approximate."""
    spine = make_spine(seed)
    assert bit_mismatches(reference_compute_form(spine),
                          team_form.compute_form(spine)) == []


def test_bit_identical_with_nulls_scattered_through_every_column():
    """min_periods and the NaN-skipping semantics have to match too."""
    spine = make_spine(5)
    rng = np.random.default_rng(99)
    for c in COLS + ["point_diff"]:
        mask = rng.random(len(spine)) < 0.15
        spine.loc[mask, c] = np.nan
    ref = reference_compute_form(spine)
    got = team_form.compute_form(spine)
    assert bit_mismatches(ref, got) == []
    assert ref.isna().sum().equals(got.isna().sum())


def test_bit_identical_on_short_team_seasons():
    """One, two and three games: either side of min_periods=3 and of rolling 5."""
    spine = make_spine(7, teams=4, seasons=(2023,), games=1)
    for games in (1, 2, 3, 5, 9):
        s = make_spine(7, teams=4, seasons=(2023,), games=games)
        assert bit_mismatches(reference_compute_form(s),
                              team_form.compute_form(s)) == [], f"{games} games"
    assert bit_mismatches(reference_compute_form(spine),
                          team_form.compute_form(spine)) == []


def test_bit_identical_when_the_input_arrives_out_of_order():
    """compute_form sorts internally; a shuffled input must not change a value."""
    spine = make_spine(11)
    shuffled = spine.sample(frac=1.0, random_state=4).reset_index(drop=True)
    assert bit_mismatches(team_form.compute_form(spine),
                          team_form.compute_form(shuffled)) == []


def test_bit_identical_across_a_season_boundary_with_one_team():
    """The reset at (teamId, season) is what stops last season leaking in."""
    s = make_spine(13, teams=1, seasons=(2022, 2023), games=10)
    got = team_form.compute_form(s)
    assert bit_mismatches(reference_compute_form(s), got) == []
    first_of_2023 = got[got.season_start == 2023].iloc[0]
    assert pd.isna(first_of_2023.std_net_rtg)
    assert first_of_2023.games_played == 0


def test_row_order_is_the_sorted_order_not_the_group_order():
    """PINS: _restore_row_order.

    GroupBy.expanding returns its result group by group. The frame is sorted by
    the group keys first so the two orders coincide, and the output is keyed to
    the sorted order: gameId must line up with its own std_ values.
    """
    spine = make_spine(21)
    got = team_form.compute_form(spine)
    expect_order = spine.sort_values(
        ["teamId", "season_start", "dt", "gameId"]).reset_index(drop=True)
    assert list(got.gameId) == list(expect_order.gameId)
    assert list(got.teamId) == list(expect_order.teamId)

    # And the values belong to the right rows: the fourth game of a team-season
    # must carry the mean of that team's first three net_rtg values. This is an
    # alignment check, so it uses a tolerance: Series.mean sums differently from
    # the expanding kernel and lands about 4e-16 away. Bit-identity against the
    # previous formulation is what the other tests in this file assert.
    one = expect_order[(expect_order.teamId == expect_order.teamId.iloc[0])
                       & (expect_order.season_start == expect_order.season_start.iloc[0])]
    gid = one.gameId.iloc[3]
    expected = one.net_rtg.iloc[:3].mean()
    actual = got.set_index("gameId").loc[gid, "std_net_rtg"]
    assert actual == pytest.approx(expected, abs=1e-12)
    # and it is NOT the mean of some other team's rows
    assert abs(actual - expect_order.net_rtg.iloc[:3].mean()) > 1e-9 or \
        one.index[0] == 0


def test_a_cumsum_formulation_would_not_be_bit_identical():
    """The measured reason the obvious speedup was rejected.

    If this ever stops reproducing, the floating-point behaviour has changed and
    the cumsum formulation becomes worth another look. Until then it is a
    feature-moving change dressed as an optimisation.
    """
    spine = make_spine(3)
    bad = bit_mismatches(reference_compute_form(spine), cumsum_compute_form(spine))
    assert "std_net_rtg: not bit-identical" in bad

    ref = reference_compute_form(spine)
    alt = cumsum_compute_form(spine)
    d = float(np.nanmax(np.abs(ref.std_net_rtg.to_numpy() - alt.std_net_rtg.to_numpy())))
    assert 0 < d < 1e-12, f"disagreement was {d:.3e}"


def test_expanding_cols_is_read_at_call_time(monkeypatch):
    """PINS a regression the vectorised version introduced and then fixed.

    `nba/experiments/inputs.pace_form` adds "pace" to the module global around
    its own call, so the candidate feature goes through the shipped
    shift-then-expand code. A list captured at import time ignored that and
    raised KeyError: Columns not found: 'pace'.
    """
    spine = make_spine(31, teams=3, seasons=(2023,), games=12)
    rng = np.random.default_rng(31)
    spine["pace"] = rng.normal(99.5, 3.0, len(spine))

    monkeypatch.setattr(team_form, "EXPANDING_COLS",
                        list(team_form.EXPANDING_COLS) + ["pace"])
    got = team_form.compute_form(spine)
    assert "std_pace" in got.columns

    ref = reference_compute_form(spine)           # reads COLS, the unpatched list
    for c in ref.columns:
        assert c in got.columns
    assert bit_mismatches(ref, got[list(ref.columns)]) == []


def test_output_columns_and_order_are_unchanged():
    got = team_form.compute_form(make_spine(1))
    assert list(got.columns) == (
        ["gameId", "teamId", "season_start"]
        + [f"std_{c}" for c in COLS]
        + ["r10_pd", "games_played", "wins_to_date"])
