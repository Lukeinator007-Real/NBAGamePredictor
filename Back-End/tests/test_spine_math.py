"""Hand-checkable arithmetic for the spine and the rest calendar.

Everything here builds its own small frames, so none of it touches
data/raw or data/processed and none of it skips when the large files are absent.

Two defects are locked down:

1. The Oliver possession estimate needs, for each side, THAT side's offensive
   rebound rate measured against the OTHER side's defensive rebounds. The old
   code computed one side's rate as ORB/(ORB + opp_DRB) and then used
   `1 - that` for the opponent, which is the opponent's DEFENSIVE rebound rate
   (about 0.73 where about 0.27 is wanted). That understated opponent
   possessions, deflated pace, and inflated ortg and net_rtg by about 15.7
   percent.
2. A back-to-back is a calendar-day concept. The old code diffed tipoff
   timestamps, so 19:00 Monday into 20:00 Tuesday measured 1.042 days and was
   not counted as a back-to-back.
"""
import numpy as np
import pandas as pd
import pytest

from nba import config
from nba.features import rest as rest_mod
from nba.features import spine as spine_mod
from nba.ids import attach_ids
from nba.ingest import readers


# ---------------------------------------------------------------- hand numbers
#
# One game, built so the rebound counts tie out against each side's misses and
# so the two offensive rebound rates are NOT complements of each other. That
# asymmetry is what separates the correct formula from the old one.
#
#   A: FGA 100, FGM 45 -> 55 misses.  A ORB 15 + B DRB 40 = 55.
#   B: FGA  90, FGM 40 -> 50 misses.  B ORB 10 + A DRB 40 = 50.
#
#   A ORB% = 15 / (15 + 40) = 0.272727...     (A's ORB vs B's DRB)
#   B ORB% = 10 / (10 + 40) = 0.200000        (B's ORB vs A's DRB)
#   1 - A ORB% = 0.727273, which is nowhere near B's 0.20.
#
#   poss_A = 100 + 0.44*20 - 1.07*0.272727*55 + 15 = 107.75
#   poss_B =  90 + 0.44*10 - 1.07*0.200000*50 + 10 =  93.70
#   pace   = (107.75 + 93.70) / 2                  = 100.725   (shared)
#
# The old formula, from A's row, took B's offensive rebound rate to be
# 1 - 0.272727 = 0.727273:
#   buggy poss_B = 90 + 4.4 - 1.07*0.727273*50 + 10 = 65.490909...
#   buggy pace   = (107.75 + 65.490909) / 2         = 86.620455
A = dict(FGA=100.0, FGM=45.0, FTA=20.0, TPM=12.0, ORB=15.0, DRB=40.0, TOV=15.0, score=112.0)
B = dict(FGA=90.0, FGM=40.0, FTA=10.0, TPM=10.0, ORB=10.0, DRB=40.0, TOV=10.0, score=108.0)

ORB_PCT_A = 15.0 / 55.0
ORB_PCT_B = 10.0 / 50.0
POSS_A = 107.75
POSS_B = 93.70
PACE = 100.725
BUGGY_POSS_B = 90.0 + 4.4 - 1.07 * (1.0 - ORB_PCT_A) * 50.0 + 10.0
BUGGY_PACE_FROM_A = (POSS_A + BUGGY_POSS_B) / 2.0


# ------------------------------------------------------- pure formula helpers

def test_offensive_rebound_rate_pairs_orb_with_the_other_sides_drb():
    rate = spine_mod.offensive_rebound_rate([A["ORB"], B["ORB"]],
                                            [B["DRB"], A["DRB"]])
    assert rate[0] == pytest.approx(ORB_PCT_A)
    assert rate[1] == pytest.approx(ORB_PCT_B)
    # The two rates are not complements, so "1 - the other one" cannot stand in.
    assert rate[1] != pytest.approx(1.0 - rate[0])


def test_offensive_rebound_rate_zero_denominator_is_nan_not_zero():
    rate = spine_mod.offensive_rebound_rate([0.0, 5.0], [0.0, 0.0])
    assert np.isnan(rate[0])
    assert rate[1] == pytest.approx(1.0)


def test_possessions_matches_the_hand_computation_on_both_sides():
    poss = spine_mod.possessions([A["FGA"], B["FGA"]], [A["FGM"], B["FGM"]],
                                 [A["FTA"], B["FTA"]], [A["TOV"], B["TOV"]],
                                 [ORB_PCT_A, ORB_PCT_B])
    assert poss[0] == pytest.approx(POSS_A)
    assert poss[1] == pytest.approx(POSS_B)


def test_possessions_treats_a_nan_rate_as_no_offensive_rebound_credit():
    poss = spine_mod.possessions([A["FGA"]], [A["FGM"]], [A["FTA"]],
                                 [A["TOV"]], [np.nan])
    assert poss[0] == pytest.approx(100.0 + 0.44 * 20.0 + 15.0)


def test_the_old_substitution_gives_a_materially_different_answer():
    """Guard against someone reinstating `1 - orb_pct` for the opponent."""
    correct = spine_mod.possessions([B["FGA"]], [B["FGM"]], [B["FTA"]],
                                    [B["TOV"]], [ORB_PCT_B])[0]
    old = spine_mod.possessions([B["FGA"]], [B["FGM"]], [B["FTA"]],
                                [B["TOV"]], [1.0 - ORB_PCT_A])[0]
    assert correct == pytest.approx(POSS_B)
    assert old == pytest.approx(BUGGY_POSS_B)
    assert abs(correct - old) > 25.0


# ------------------------------------------------------ build_spine end to end

def _fake_raw():
    """Minimal TeamStatistics / Games pair for one regular-season 2024 game."""
    gid = "22400001"
    rows = []
    for team_id, opp_id, home, win, own, opp in ((1, 2, 1, 1, A, B), (2, 1, 0, 0, B, A)):
        rows.append({
            "gameId": gid,
            "gameDateTimeEst": "2024-10-22 20:00:00",
            "teamCity": f"City{team_id}", "teamName": f"Name{team_id}",
            "teamId": team_id,
            "opponentTeamCity": f"City{opp_id}", "opponentTeamName": f"Name{opp_id}",
            "opponentTeamId": opp_id,
            "home": home, "win": win,
            "teamScore": own["score"], "opponentScore": opp["score"],
            "fieldGoalsAttempted": own["FGA"], "fieldGoalsMade": own["FGM"],
            "threePointersMade": own["TPM"],
            "freeThrowsAttempted": own["FTA"],
            "reboundsOffensive": own["ORB"], "reboundsDefensive": own["DRB"],
            "turnovers": own["TOV"], "numMinutes": 240.0,
        })
    ts = attach_ids(pd.DataFrame(rows), date_col="gameDateTimeEst")
    g = attach_ids(pd.DataFrame([{
        "gameId": gid, "gameDateTimeEst": "2024-10-22 20:00:00",
        "homeScore": A["score"], "awayScore": B["score"],
        "attendance": 18000, "arenaId": 7,
        "hometeamId": 1, "awayteamId": 2,
    }]), date_col="gameDateTimeEst")
    return ts, g


def test_build_spine_possessions_pace_and_ortg_on_a_hand_built_game(monkeypatch):
    ts, g = _fake_raw()
    monkeypatch.setattr(readers, "load_team_stats", lambda: ts)
    monkeypatch.setattr(readers, "load_games", lambda: g)

    df = spine_mod.build_spine(min_season=2000, verbose=False).set_index("teamId")

    assert df.loc[1, "poss"] == pytest.approx(POSS_A)
    assert df.loc[2, "poss"] == pytest.approx(POSS_B)
    # Each row keeps its OWN offensive rebound rate, not the other side's.
    assert df.loc[1, "ORBpct"] == pytest.approx(ORB_PCT_A)
    assert df.loc[2, "ORBpct"] == pytest.approx(ORB_PCT_B)
    # One pace per game, shared by both rows.
    assert df.loc[1, "pace"] == pytest.approx(PACE)
    assert df.loc[2, "pace"] == pytest.approx(PACE)
    # The old formula produced 86.62 from this same frame.
    assert df.loc[1, "pace"] != pytest.approx(BUGGY_PACE_FROM_A, abs=1e-6)

    assert df.loc[1, "ortg"] == pytest.approx(100.0 * A["score"] / PACE)
    assert df.loc[1, "drtg"] == pytest.approx(100.0 * B["score"] / PACE)
    # net_rtg is each side's negation once pace is shared.
    assert df.loc[1, "net_rtg"] == pytest.approx(-df.loc[2, "net_rtg"])
    assert df["net_rtg"].sum() == pytest.approx(0.0, abs=1e-9)


# ------------------------------------------------------- validate_spine bands

def _spine_frame(pace=PACE, home_score=112.0, away_score=108.0, n_games=12,
                 season=2024):
    rows = []
    for i in range(n_games):
        for home, own, opp in ((1, home_score, away_score), (0, away_score, home_score)):
            ortg = 100.0 * own / pace
            drtg = 100.0 * opp / pace
            rows.append({
                "gameId": f"2{season % 100:02d}{i:05d}",
                "season_start": season,
                "game_class": config.CLASS_REGULAR,
                "teamId": 1 if home else 2,
                "home": home,
                "win": int(own > opp),
                "pace": pace, "poss": pace,
                "ortg": ortg, "drtg": drtg, "net_rtg": ortg - drtg,
                "eFG": 0.53, "TOVpct": 0.13, "ORBpct": 0.25, "FTr": 0.22,
            })
    return pd.DataFrame(rows)


def test_validate_spine_accepts_plausible_league_averages():
    stats = spine_mod.validate_spine(_spine_frame())
    assert stats["recent_mean_pace"] == pytest.approx(PACE, abs=0.01)
    assert spine_mod.ORTG_BAND[0] < stats["recent_mean_ortg"] < spine_mod.ORTG_BAND[1]
    assert stats["net_rtg_worst_abs_game_sum"] == pytest.approx(0.0, abs=1e-9)


def test_validate_spine_rejects_the_deflated_pace_the_old_formula_produced():
    with pytest.raises(ValueError, match="pace"):
        spine_mod.validate_spine(_spine_frame(pace=86.42))


def test_validate_spine_rejects_an_implausible_offensive_rating():
    with pytest.raises(ValueError, match="ortg"):
        spine_mod.validate_spine(_spine_frame(pace=100.0, home_score=125.0,
                                              away_score=122.0))


def test_validate_spine_rejects_a_game_whose_two_rows_disagree_on_pace():
    df = _spine_frame()
    df.loc[0, "net_rtg"] = df.loc[0, "net_rtg"] + 1.0
    with pytest.raises(ValueError, match="antisymmetric"):
        spine_mod.validate_spine(df)


# -------------------------------------------------------- rest: calendar days

def _schedule(stamps, season=2024, team_id=1):
    """Spine-shaped frame: one team, one or more seasons, given tipoffs."""
    seasons = list(season) if isinstance(season, (list, tuple)) else [season] * len(stamps)
    return pd.DataFrame({
        "gameId": [f"2{s % 100:02d}{i:05d}" for i, s in enumerate(seasons)],
        "dt": pd.to_datetime(list(stamps)),
        "season_start": seasons,
        "teamId": team_id,
    })


def test_25_hours_apart_on_consecutive_days_is_a_back_to_back():
    """The regression case: 19:00 Monday into 20:00 Tuesday is 25 hours."""
    out = rest_mod.compute_rest(_schedule(["2024-10-21 19:00", "2024-10-22 20:00"]))
    assert out.rest_days.iloc[1] == 1.0          # calendar days, not 1.042
    assert out.rest_c.iloc[1] == 1.0
    assert out.b2b.iloc[1] == 1


def test_23_hours_apart_on_the_same_calendar_day_is_zero_days_rest():
    out = rest_mod.compute_rest(_schedule(["2024-11-01 00:30", "2024-11-01 23:30"]))
    assert out.rest_days.iloc[1] == 0.0          # not 0.958
    assert out.rest_c.iloc[1] == 0.0
    assert out.b2b.iloc[1] == 1


def test_two_calendar_days_apart_is_not_a_back_to_back_however_long_the_gap():
    # 45 hours, two nights of sleep: rest, not a back-to-back.
    out = rest_mod.compute_rest(_schedule(["2024-10-21 22:00", "2024-10-23 19:00"]))
    assert out.rest_days.iloc[1] == 2.0
    assert out.b2b.iloc[1] == 0


def test_rest_days_are_whole_days_and_rest_c_takes_at_most_8_values():
    out = rest_mod.compute_rest(_schedule([
        "2024-10-21 19:00", "2024-10-22 22:00", "2024-10-24 18:00",
        "2024-10-27 15:30", "2024-11-02 20:00", "2024-11-03 13:00",
    ]))
    observed = out.rest_days.dropna()
    assert ((observed % 1.0) == 0.0).all()
    assert list(observed) == [1.0, 2.0, 3.0, 6.0, 1.0]
    assert list(out.rest_c) == [6.0, 1.0, 2.0, 3.0, 6.0, 1.0]
    assert list(out.b2b) == [0, 1, 0, 0, 0, 1]
    assert out.rest_c.nunique() <= 8


def test_season_boundary_still_yields_nan_rest_and_a_rested_opener():
    """A team's opener must not inherit the summer gap, in either direction."""
    out = rest_mod.compute_rest(_schedule(
        ["2023-04-09 15:00", "2023-04-10 19:00", "2023-10-25 19:30", "2023-10-26 20:00"],
        season=[2022, 2022, 2023, 2023]))
    assert np.isnan(out.rest_days.iloc[0])
    assert np.isnan(out.rest_days.iloc[2])
    assert out.rest_c.iloc[0] == 6.0 and out.rest_c.iloc[2] == 6.0
    assert out.b2b.iloc[0] == 0 and out.b2b.iloc[2] == 0
    # The in-season pairs are both genuine back-to-backs.
    assert out.b2b.iloc[1] == 1 and out.b2b.iloc[3] == 1


def test_rest_is_computed_per_team_not_across_the_league():
    df = pd.concat([_schedule(["2024-10-21 19:00", "2024-10-22 20:00"], team_id=1),
                    _schedule(["2024-10-22 19:00", "2024-10-26 20:00"], team_id=2)],
                   ignore_index=True)
    df["gameId"] = [f"224000{i:02d}" for i in range(len(df))]
    out = rest_mod.compute_rest(df).set_index("teamId")
    assert list(out.loc[1, "b2b"]) == [0, 1]
    assert list(out.loc[2, "b2b"]) == [0, 0]
    assert out.loc[2, "rest_days"].iloc[1] == 4.0
