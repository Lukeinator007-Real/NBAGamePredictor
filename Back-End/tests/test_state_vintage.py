"""The single-vintage property of the serving state, and the rollover contract.

THE DEFECT THIS FILE REGRESSES. Every interim table in this project is strictly
prior: the row keyed on game i describes the state going INTO game i. A serving
state describes the state going into the team's NEXT, UNPLAYED game, so the row
for the last PLAYED game is one game stale. The old build read that stale row
for std_net and continuity_norm while taking the rotation aggregates from the
last five played games inclusive, which put three feature families at three
different as-of points. Reviewers measured the std_net gap at 0.670 net-rating
points on average and 1.488 at worst, 18.2 percent of the cross-team standard
deviation.

The property asserted here is the testable form of the convention:

    WITHIN A SEASON, every component of a served state equals the value the
    training pipeline would have written on the row for that team's next game,
    had it been played.

So the tests play one more game and compare. Nothing here touches the large data
files: every frame is built by hand, so the whole file runs in a bare checkout.
The handful of tests that do want real interim tables skip cleanly.

ACROSS A SEASON BOUNDARY THE PROPERTY IS FALSE, DELIBERATELY, AND THE EXCEPTION
IS NAMED HERE RATHER THAN LEFT AS A CONTRADICTION. The two sides disagree by
construction: nba/features/rotation.py groups its rollup by
(teamId, season_start) and rolls strictly INSIDE the season, so a team's first
game of a season carries NaN talent, pm_weighted, avail_share and hhi, which
nba/features/assemble.py imputes to the declared prior of exactly 0.0, while
serving builds a team's whole state from its latest season of play and so hands
over a real, full player layer. Measured on the real data by truncating the
spine to before the first 2025 tipoff: all 30 teams get a finite served talent
between 9.39 and 15.67 against a NaN training row on all 30, and across the 435
opening-night pairings the served absolute D_talent averages 2.074 and reaches
6.276, which at the fitted coefficient 0.2094 and scale 1.3307 is 0.326
log-odds on average and 0.988 at worst.

Serving keeps the carried layer, because an Elo-only opening night is worse, and
the price of keeping it is that the API must SAY SO. That is the contract
test_a_rollover_state_is_not_the_training_row_and_serving_must_say_so pins
below, and the companion in tests/test_api_contract.py pins the response.
Changing training to carry forward as well is a refit and is the owner's
decision, not this file's.
"""
import json

import numpy as np
import pandas as pd
import pytest

from nba import config, paths
from nba.features import team_form
from nba.features.rotation import _team_season_rollup
from nba.features.spec import default_spec
from nba.features.state_store import (ROSTER_ROUND_DP, SpecMismatch, VINTAGE_KEY,
                                      _latest_roster, carry_forward,
                                      feature_spec_mismatches, next_game_elo,
                                      next_game_form, next_game_rotation,
                                      read_feature_spec_json,
                                      serving_state_from_frames, state_from_dict,
                                      verify_bundled_feature_spec,
                                      verify_feature_spec)

WINDOW = config.ROLL_WINDOW
MIN_EXP = config.MIN_EXP_MINUTES
ROT_W = config.ROTATION_MIN_WEIGHT

INTERIM_READY = all((paths.INTERIM / f).exists() for f in (
    "team_games.pkl", "player_games.pkl", "team_form.pkl", "rotation.pkl",
    "elo_state.json"))


# --- Hand-built frames ---------------------------------------------------------

def mk_spine(n, team_id=1, season=2024, start="2024-01-02", nets=None, diffs=None,
             city="Test", name="Teams", first_game=0):
    """A spine slice for one team-season, with the columns compute_form reads."""
    nets = list(nets or [float(10 - 2 * i) for i in range(n)])
    diffs = list(diffs or [float(8 - i) for i in range(n)])
    base = pd.Timestamp(start)
    rows = []
    for i in range(n):
        rows.append({
            "gameId": f"002{season}{team_id:02d}{first_game + i:04d}",
            "dt": base + pd.Timedelta(days=2 * i),
            "season_start": season,
            "game_class": "2",
            "teamId": team_id,
            "teamCity": city,
            "teamName": name,
            "opponentTeamId": 99,
            "home": i % 2,
            "win": int(diffs[i] > 0),
            "point_diff": diffs[i],
            "net_rtg": nets[i],
            "ortg": 110.0 + nets[i],
            "drtg": 110.0,
            "eFG": 0.52,
            "TOVpct": 0.13,
            "ORBpct": 0.26,
            "FTr": 0.24,
        })
    return pd.DataFrame(rows)


def mk_pg(spine_rows, roster=None):
    """Player-game rows for the given spine rows.

    `roster` is a list of (person_id, minutes, played_share_pattern, gs36, pm36,
    first_game, last_game) tuples, so a test can retire a player part way
    through the season or debut one in the final game.

    The default roster deliberately CHURNS inside the top eight and carries one
    part-time player. A roster where everyone plays every game saturates
    continuity_norm at exactly 1.0 and holds avail_share at exactly 1.0, which
    would make a lagged read indistinguishable from a current one.
    """
    cal = list(spine_rows.gameId)
    n = len(cal)
    dts = dict(zip(spine_rows.gameId, spine_rows.dt))
    team_id = int(spine_rows.teamId.iloc[0])
    season = int(spine_rows.season_start.iloc[0])
    if roster is None:
        roster = [(100 + k, 32.0 - 2.0 * k, 1.0, 12.0 - k, 1.5 - 0.2 * k, 0, n)
                  for k in range(9)]
        roster[1] = (101, 30.0, 0.5, 11.0, 1.3, 0, n)          # misses some games
        roster[3] = (103, 26.0, 1.0, 9.0, 0.9, max(1, n // 3), n)   # arrives later
        roster.append((200, 24.0, 1.0, 8.5, 0.5, 0, max(1, n // 3)))  # and leaves
    rows = []
    for pid, mins, part, gs36, pm36, lo, hi in roster:
        for i, gid in enumerate(cal):
            if i < lo or i >= hi:
                continue
            played = 1.0 if (i % 7) or part >= 1.0 else 0.0
            rows.append({
                "personId": pid,
                "gameId": gid,
                "dt": dts[gid],
                "season_start": season,
                "teamId": team_id,
                "minutes": float(mins) * (1.0 if played else 0.0),
                "played": played,
                # The rating moves game to game so a lagged read is detectable.
                "gs36_post": float(gs36) + 0.01 * i,
                "pm36_post": float(pm36) + 0.005 * i,
                "firstName": f"P{pid}",
                "lastName": "Player",
            })
    return pd.DataFrame(rows)


def _f(v):
    return float("nan") if pd.isna(v) else float(v)


# --- Form: the next game's row, not the last played game's ---------------------

def test_next_game_form_equals_the_row_the_next_real_game_carries():
    """THE REGRESSION TEST for the lagged std_net, on the form side."""
    full = mk_spine(11)
    played = full.iloc[:10]

    served = next_game_form(played)
    training = team_form.compute_form(full)
    row = training[training.gameId == full.gameId.iloc[10]].iloc[0]

    assert served["std_net"] == pytest.approx(_f(row.std_net_rtg), abs=1e-12)
    assert served["r10_pd"] == pytest.approx(_f(row.r10_pd), abs=1e-12)
    assert served["games_played"] == int(row.games_played) == 10


def test_next_game_form_is_not_the_lagged_row():
    """The stale value must be measurably different, or the test above is vacuous."""
    played = mk_spine(10)
    lagged = team_form.compute_form(played)
    lagged_row = lagged[lagged.gameId == played.gameId.iloc[-1]].iloc[0]

    served = next_game_form(played)
    assert served["std_net"] != pytest.approx(_f(lagged_row.std_net_rtg), abs=1e-6)
    # And it is exactly the mean INCLUDING the last played game.
    assert served["std_net"] == pytest.approx(float(played.net_rtg.mean()), abs=1e-12)


def test_next_game_form_respects_team_forms_own_min_periods():
    """A short season yields NaN, which is what the training rows carry too."""
    assert np.isnan(next_game_form(mk_spine(2))["std_net"])
    assert not np.isnan(next_game_form(mk_spine(3))["std_net"])
    assert np.isnan(next_game_form(mk_spine(4))["r10_pd"])
    assert not np.isnan(next_game_form(mk_spine(5))["r10_pd"])
    assert next_game_form(mk_spine(0).iloc[:0])["games_played"] == 0


def test_next_game_form_ignores_the_unplayed_game_entirely():
    """The sentinel must contribute no result of its own."""
    played = mk_spine(8)
    a = next_game_form(played)
    # Change nothing about the played games, only how far the calendar runs.
    b = next_game_form(played.sort_values("dt", ascending=False))
    assert a == b


# --- Rotation: the next game's row, not the last played game's -----------------

def _rollup_rows(cal, pg):
    return _team_season_rollup(list(cal), pg, WINDOW, MIN_EXP, ROT_W)


def test_next_game_rotation_equals_the_row_the_next_real_game_carries():
    """THE REGRESSION TEST for continuity_norm and the rotation aggregates."""
    full = mk_spine(11)
    roster = [(100 + k, 32.0 - 2.0 * k, 1.0, 12.0 - k, 1.5 - 0.2 * k, 0, 11)
              for k in range(9)]
    roster.append((200, 18.0, 1.0, 9.0, 0.3, 0, 4))      # retires after game 4
    roster.append((201, 25.0, 1.0, 7.0, -0.4, 10, 11))   # debuts in the next game
    pg_full = mk_pg(full, roster)

    cal = list(full.gameId)
    training = _rollup_rows(cal, pg_full)[10]
    played_ids = set(cal[:10])
    served = next_game_rotation(cal[:10], pg_full[pg_full.gameId.isin(played_ids)],
                                WINDOW, MIN_EXP, ROT_W)

    names = ("talent", "pm_weighted", "avail_share", "n_rot", "hhi",
             "top5_share", "continuity_norm")
    for i, key in enumerate(names, start=1):
        assert served[key] == pytest.approx(float(training[i]), abs=1e-12), key


def test_next_game_rotation_is_not_the_lagged_row():
    full = mk_spine(10)
    pg = mk_pg(full)
    cal = list(full.gameId)
    lagged = _rollup_rows(cal, pg)[-1]
    served = next_game_rotation(cal, pg, WINDOW, MIN_EXP, ROT_W)
    # continuity_norm accumulates a game, and talent advances a game of ratings.
    assert served["continuity_norm"] != pytest.approx(float(lagged[7]), abs=1e-9)
    assert served["talent"] != pytest.approx(float(lagged[1]), abs=1e-9)


def test_next_game_rotation_is_none_without_player_rows():
    full = mk_spine(6)
    assert next_game_rotation(list(full.gameId), mk_pg(full).iloc[:0]) is None
    assert next_game_rotation([], mk_pg(full)) is None
    assert next_game_rotation(list(full.gameId), None) is None


def test_projected_roster_agrees_with_the_next_game_rollup():
    """The two sources used inside ONE state must be the same vintage.

    `_latest_roster` supplies talent, hhi and the rest, and the rollup supplies
    continuity_norm. If the two disagree they are reading different windows.
    """
    full = mk_spine(10)
    pg = mk_pg(full)
    cal = list(full.gameId)
    roster = _latest_roster(pg, cal, WINDOW, MIN_EXP)
    got = roster.aggregates(ROT_W)
    want = next_game_rotation(cal, pg, WINDOW, MIN_EXP, ROT_W)
    for key in ("talent", "pm_weighted", "avail_share", "n_rot", "hhi", "top5_share"):
        assert got[key] == pytest.approx(want[key], abs=1e-12), key


def test_a_roster_window_that_stops_a_game_early_is_detectably_wrong():
    """Pins the vintage of `_latest_roster`'s calendar argument."""
    full = mk_spine(10)
    pg = mk_pg(full)
    cal = list(full.gameId)
    current = _latest_roster(pg, cal, WINDOW, MIN_EXP).aggregates(ROT_W)
    stale = _latest_roster(pg, cal[:-1], WINDOW, MIN_EXP).aggregates(ROT_W)
    assert current["talent"] != pytest.approx(stale["talent"], abs=1e-9)


# --- Elo: the carryover is part of the same point in the calendar --------------

def test_next_game_elo_applies_the_carryover_only_across_a_season():
    ratings = {7: 1600.0}
    same = next_game_elo(ratings, {7: 2025}, 7, 2025)
    assert same == (1600.0, False)
    rolled, applied = next_game_elo(ratings, {7: 2024}, 7, 2025)
    assert applied is True
    assert rolled == pytest.approx(
        config.ELO_INIT + config.ELO_CARRYOVER * (1600.0 - config.ELO_INIT))
    # An unknown team falls back to the initial rating, not to a KeyError.
    assert next_game_elo({}, {}, 404, 2025) == (config.ELO_INIT, False)


# --- carry_forward: the invariant ----------------------------------------------

def _rot_table():
    return pd.DataFrame([
        {"gameId": "0022024000A", "dt": pd.Timestamp("2024-01-01"), "teamId": 1,
         "talent": 10.0, "pm_weighted": 1.0, "avail_share": 0.9, "n_rot": 8,
         "hhi": 0.12, "top5_share": 0.6, "continuity_norm": 0.5},
        {"gameId": "0022024000C", "dt": pd.Timestamp("2024-01-05"), "teamId": 1,
         "talent": 12.0, "pm_weighted": 1.4, "avail_share": 0.95, "n_rot": 9,
         "hhi": 0.13, "top5_share": 0.62, "continuity_norm": np.nan},
        {"gameId": "0022024000B", "dt": pd.Timestamp("2024-01-03"), "teamId": 1,
         "talent": 11.0, "pm_weighted": 1.2, "avail_share": 0.92, "n_rot": 8,
         "hhi": 0.125, "top5_share": 0.61, "continuity_norm": 0.55},
    ])


COLS = ("talent", "pm_weighted", "continuity_norm")


def test_carry_forward_reports_nothing_rather_than_inventing_it():
    for rows in (None, _rot_table().iloc[:0]):
        c = carry_forward(rows, COLS)
        assert c.found is False
        assert c.source_game_id is None
        assert all(np.isnan(v) for v in c.values.values())


def test_carry_forward_takes_the_latest_row_in_time_not_in_position():
    c = carry_forward(_rot_table(), COLS)
    assert c.found is True
    assert c.source_game_id == "0022024000C"
    assert c.values["talent"] == 12.0


def test_carry_forward_never_mixes_two_rows():
    """THE INVARIANT. A NaN in the chosen row stays NaN.

    Filling column by column from whichever row happens to have a value would
    manufacture a row that never existed, which is the mixed-vintage defect in
    miniature.
    """
    c = carry_forward(_rot_table(), COLS)
    assert np.isnan(c.values["continuity_norm"])      # NaN on the latest row
    assert c.values["pm_weighted"] == 1.4             # same row, not 1.2
    assert set(c.values) == set(COLS)


def test_carry_forward_orders_by_what_the_frame_actually_has():
    t = _rot_table().drop(columns=["dt"])
    c = carry_forward(t, COLS)
    assert c.found is True
    assert c.source_game_id == "0022024000C"          # ordered by gameId alone
    missing = carry_forward(_rot_table(), ("talent", "not_a_column"))
    assert np.isnan(missing.values["not_a_column"])
    assert missing.values["talent"] == 12.0


# --- The whole snapshot: one vintage per state ---------------------------------

def _frames_for_one_team(n_played=10, season=2025):
    spine = mk_spine(n_played, team_id=1, season=season)
    pg = mk_pg(spine)
    return spine, pg


def test_every_served_component_is_the_next_games_training_row_within_a_season():
    """THE PROPERTY: the state is the row the next game would have carried.

    One team, ten played games. Play an eleventh, rebuild the TRAINING tables
    over all eleven, and compare every component of the state that was served
    before that game against the eleventh row.

    All eleven games are in ONE season, which is the scope of the property. The
    season-boundary case is the named exception, and
    test_a_rollover_state_is_not_the_training_row_and_serving_must_say_so is
    where it is pinned. This test asserts `carried_forward is False` below, so
    it cannot silently start covering that case.
    """
    full = mk_spine(11, team_id=1, season=2025)
    pg_full = mk_pg(full)
    played, pg_played = full.iloc[:10], pg_full[pg_full.gameId.isin(set(full.gameId[:10]))]

    snap = serving_state_from_frames(played, pg_played, {1: 1600.0}, {1: 2025})
    st = snap["teams"][1]

    form = team_form.compute_form(full)
    frow = form[form.gameId == full.gameId.iloc[10]].iloc[0]
    rrow = _rollup_rows(list(full.gameId), pg_full)[10]

    assert st["std_net"] == pytest.approx(_f(frow.std_net_rtg), abs=1e-12)
    assert st["r10_pd"] == pytest.approx(_f(frow.r10_pd), abs=1e-12)
    assert st["continuity_norm"] == pytest.approx(float(rrow[7]), abs=1e-12)
    for i, key in enumerate(("talent", "pm_weighted", "avail_share", "n_rot",
                             "hhi", "top5_share"), start=1):
        assert st[key] == pytest.approx(float(rrow[i]), abs=1e-9), key
    # Elo is the pre-game rating for that eleventh game, with no carryover.
    assert st["elo"] == 1600.0
    # And the state is stamped at the last PLAYED game.
    assert st["as_of"] == str(played.dt.iloc[-1])
    assert st["last_game_date"] == str(played.dt.iloc[-1])
    assert st[VINTAGE_KEY]["carried_forward"] is False
    assert st[VINTAGE_KEY]["form_available"] is True
    assert st[VINTAGE_KEY]["reason"] is None


def test_no_component_of_a_state_is_the_lagged_row():
    """The direct regression: the old values must not survive anywhere."""
    played, pg = _frames_for_one_team()
    snap = serving_state_from_frames(played, pg, {1: 1600.0}, {1: 2025})
    st = snap["teams"][1]

    form = team_form.compute_form(played)
    lagged_form = form[form.gameId == played.gameId.iloc[-1]].iloc[0]
    lagged_rot = _rollup_rows(list(played.gameId), pg)[-1]

    assert st["std_net"] != pytest.approx(_f(lagged_form.std_net_rtg), abs=1e-6)
    assert st["r10_pd"] != pytest.approx(_f(lagged_form.r10_pd), abs=1e-6)
    assert st["continuity_norm"] != pytest.approx(float(lagged_rot[7]), abs=1e-9)
    assert st["talent"] != pytest.approx(float(lagged_rot[1]), abs=1e-9)


def test_the_served_state_round_trips_through_state_from_dict():
    """What the API actually gets must still be the same vintage.

    The roster is stored rounded, so this is also what pins ROSTER_ROUND_DP:
    at 2 and 3 places the round trip moved talent by 2.9e-4.
    """
    played, pg = _frames_for_one_team()
    snap = serving_state_from_frames(played, pg, {1: 1600.0}, {1: 2025})
    st = snap["teams"][1]
    rehydrated = state_from_dict(st)

    assert rehydrated.talent == pytest.approx(st["talent"], abs=1e-6)
    assert rehydrated.pm_weighted == pytest.approx(st["pm_weighted"], abs=1e-6)
    assert rehydrated.hhi == pytest.approx(st["hhi"], abs=1e-9)
    assert rehydrated.std_net == pytest.approx(st["std_net"], abs=1e-12)
    assert rehydrated.continuity_norm == pytest.approx(st["continuity_norm"], abs=1e-12)
    assert rehydrated.display[VINTAGE_KEY]["basis_season"] == 2025
    assert ROSTER_ROUND_DP >= 6


# --- Season rollover -----------------------------------------------------------

def _rollover_frames():
    """The night after the league's first game of season 2025.

    team 1: six games into 2025.
    team 2: nothing in 2025 yet, a full 2024 behind it.
    team 3: exactly one game into 2025.
    team 4: in 2025 with spine rows but no player-game rows at all.
    """
    t1 = pd.concat([mk_spine(10, team_id=1, season=2024, start="2024-01-02"),
                    mk_spine(6, team_id=1, season=2025, start="2025-10-21")])
    t2 = mk_spine(10, team_id=2, season=2024, start="2024-01-02", city="Old", name="Guard")
    t3 = mk_spine(1, team_id=3, season=2025, start="2025-10-22", city="New", name="Comers")
    t4 = mk_spine(4, team_id=4, season=2025, start="2025-10-21", city="No", name="Players")
    spine = pd.concat([t1, t2, t3, t4], ignore_index=True)
    pg = pd.concat([mk_pg(t1[t1.season_start == 2024]),
                    mk_pg(t1[t1.season_start == 2025]),
                    mk_pg(t2), mk_pg(t3)], ignore_index=True)
    ratings = {1: 1600.0, 2: 1550.0, 3: 1490.0, 4: 1500.0}
    last_season = {1: 2025, 2: 2024, 3: 2025, 4: 2025}
    return spine, pg, ratings, last_season


def test_rollover_keeps_every_team_in_the_picker():
    spine, pg, ratings, last_season = _rollover_frames()
    snap = serving_state_from_frames(spine, pg, ratings, last_season)

    assert snap["latest_season"] == 2025
    assert set(snap["teams"]) == {1, 2, 3}
    assert set(snap["unavailable"]) == {4}
    assert "no player-game rows" in snap["unavailable"][4]
    for st in snap["teams"].values():
        assert st[VINTAGE_KEY]["next_game_season"] == 2025


def test_a_team_with_no_games_in_the_new_season_is_carried_whole_and_flagged():
    spine, pg, ratings, last_season = _rollover_frames()
    st = serving_state_from_frames(spine, pg, ratings, last_season)["teams"][2]
    v = st[VINTAGE_KEY]

    assert v["carried_forward"] is True
    assert v["basis_season"] == 2024
    assert v["league_latest_season"] == 2025
    assert "no games played yet in season 2025" in v["reason"]
    # Single vintage: the WHOLE state is that team's 2024 state, not a blend.
    own = spine[(spine.teamId == 2) & (spine.season_start == 2024)]
    assert st["std_net"] == pytest.approx(next_game_form(own)["std_net"], abs=1e-12)
    assert st["as_of"] == str(own.dt.max())
    assert st["season_start"] == 2024
    # Elo is regressed to the new season, because that is where it next plays.
    assert v["elo_carryover_applied"] is True
    assert st["elo"] == pytest.approx(
        config.ELO_INIT + config.ELO_CARRYOVER * (1550.0 - config.ELO_INIT))
    # Usable: nothing about the state is missing.
    assert np.isfinite(st["talent"]) and np.isfinite(st["std_net"])


def test_a_rollover_state_is_not_the_training_row_and_serving_must_say_so():
    """The named exception to THE PROPERTY, in one place, stated as a contract.

    Team 2 has a full 2024 and nothing in 2025. Serving hands over its real 2024
    player layer. Play its first 2025 game and rebuild the TRAINING rollup over
    that season: rotation.py groups by (teamId, season_start), so the row it
    writes for that game carries NaN talent, which assemble.py imputes to the
    declared prior. The two are not the same number and this test says so out
    loud rather than leaving the file asserting both.

    The price of keeping the carried layer is the disclosure, so the second half
    checks the flags the API reads to produce it. tests/test_api_contract.py
    checks that the response actually carries it.
    """
    spine, pg, ratings, last_season = _rollover_frames()
    served = serving_state_from_frames(spine, pg, ratings, last_season)["teams"][2]

    # What training writes for team 2's FIRST 2025 game.
    first_2025 = mk_spine(1, team_id=2, season=2025, start="2025-10-22",
                          city="Old", name="Guard")
    full = pd.concat([spine[spine.teamId == 2], first_2025], ignore_index=True)
    full_pg = pd.concat([pg[pg.teamId == 2], mk_pg(first_2025)], ignore_index=True)
    season_games = list(full[full.season_start == 2025].gameId)
    rows = _team_season_rollup(season_games,
                              full_pg[full_pg.gameId.isin(set(season_games))],
                              WINDOW, MIN_EXP, ROT_W)
    training_talent = rows[0][1]

    assert np.isnan(training_talent), (
        "rotation.py is expected to carry NaN on a season's first game; if this "
        "fails, training now carries forward and the exception can be removed")
    assert np.isfinite(served["talent"])
    assert served["talent"] != pytest.approx(0.0), (
        "the served layer is a real measurement, not the imputed prior, which "
        "is the whole divergence")

    # The disclosure contract: the state must carry enough for a caller to know.
    v = served[VINTAGE_KEY]
    assert v["carried_forward"] is True
    assert v["basis_season"] == 2024
    assert v["league_latest_season"] == 2025
    assert v["next_game_season"] == 2025
    assert v["basis_season"] < v["next_game_season"]
    # And it survives rehydration, which is the only path a request takes.
    assert state_from_dict(served).display[VINTAGE_KEY]["carried_forward"] is True


def test_a_snapshot_built_before_a_new_season_cannot_flag_itself():
    """Why carried_forward alone is not the whole detector.

    When the snapshot predates the new season entirely, every team's
    basis_season IS the snapshot's latest season, so carried_forward is False
    for all of them and `next_game_season` names the OLD season. Reproduced on
    the real data: truncating the spine to before the first 2025 tipoff gives
    latest_season 2025 minus one and carried_forward False on all 30 teams,
    while every one of those teams' first 2025 training rows carries NaN.

    So the second half of the detector has to come from the REQUESTED tipoff,
    which only the API has. This test pins the state-side fact that makes that
    necessary, so nobody later concludes the flag is sufficient.
    """
    spine, pg, ratings, last_season = _rollover_frames()
    before = spine[spine.season_start < 2025]
    before_pg = pg[pg.gameId.isin(set(before.gameId))]

    snap = serving_state_from_frames(before, before_pg, ratings, last_season)
    assert snap["latest_season"] == 2024
    for tid, st in snap["teams"].items():
        v = st[VINTAGE_KEY]
        assert v["carried_forward"] is False, tid
        assert v["basis_season"] == 2024, tid
        # The giveaway is here, and it is not a flag: the state names 2024 as
        # the season of the next game, so a tipoff in 2025 is outside it.
        assert v["next_game_season"] == 2024, tid
        assert np.isfinite(st["talent"]), tid


def test_a_team_one_game_into_the_season_is_usable_and_says_what_is_missing():
    spine, pg, ratings, last_season = _rollover_frames()
    st = serving_state_from_frames(spine, pg, ratings, last_season)["teams"][3]
    v = st[VINTAGE_KEY]

    assert v["carried_forward"] is False
    assert v["basis_season"] == 2025
    assert v["games_played"] == 1
    assert v["form_available"] is False
    assert v["r10_available"] is False
    assert np.isnan(st["std_net"])          # the training rows carry NaN too
    assert "not defined yet after 1 games" in v["reason"]
    # Still usable: the player layer and Elo are real, and the vector builds.
    assert np.isfinite(st["talent"])
    assert state_from_dict(st).talent == pytest.approx(st["talent"], abs=1e-6)
    assert st["elo"] == 1490.0


def test_a_team_with_no_player_rows_carries_one_rotation_row_forward():
    spine, pg, ratings, last_season = _rollover_frames()
    rot = pd.DataFrame([{
        "gameId": spine[spine.teamId == 4].gameId.iloc[0], "teamId": 4,
        "season_start": 2025, "talent": 9.5, "pm_weighted": 0.2,
        "avail_share": 0.88, "n_rot": 8, "hhi": 0.14, "top5_share": 0.63,
        "continuity_norm": 0.33}])
    snap = serving_state_from_frames(spine, pg, ratings, last_season,
                                     rotation_table=rot)
    st = snap["teams"][4]

    assert snap["unavailable"] == {}
    assert st["talent"] == 9.5
    assert st["continuity_norm"] == 0.33
    assert st[VINTAGE_KEY]["rotation_source"].startswith("carried_forward:")
    assert "carried forward as one row" in st[VINTAGE_KEY]["reason"]
    assert st["roster"] == []
    # The API's no-roster path still rehydrates it.
    assert state_from_dict(st).talent == 9.5


def test_a_franchise_outside_the_lookback_window_is_not_offered():
    spine, pg, ratings, last_season = _rollover_frames()
    ghost = mk_spine(10, team_id=5, season=2019, start="2019-01-02",
                     city="Gone", name="Franchise")
    snap = serving_state_from_frames(pd.concat([spine, ghost], ignore_index=True),
                                     pg, ratings, last_season)
    assert 5 not in snap["teams"]
    assert 5 not in snap["unavailable"]


# --- The bundled spec contract -------------------------------------------------

def test_the_live_spec_matches_itself():
    assert feature_spec_mismatches(default_spec().to_json()) == ()
    verify_feature_spec(default_spec().to_json())


def test_a_changed_prior_or_bound_is_caught():
    bundled = default_spec().to_json()
    bundled["features"][1]["prior"] = 5.0
    bundled["features"][6]["hi"] = 8
    bundled["features"][0]["null_policy"] = "ALLOW_NAN"
    bundled["features"][0]["group"] = "elo"
    problems = feature_spec_mismatches(bundled)
    joined = " | ".join(problems)
    assert "D_talent.prior" in joined
    assert "D_rest.hi" in joined
    assert "D_elo.null_policy" in joined
    assert "D_elo.group" in joined
    with pytest.raises(SpecMismatch) as e:
        verify_feature_spec(bundled, source="bundle/feature_spec.json")
    assert "bundle/feature_spec.json" in str(e.value)


def test_a_changed_description_is_not_a_mismatch():
    bundled = default_spec().to_json()
    bundled["features"][0]["description"] = "reworded, same semantics"
    assert feature_spec_mismatches(bundled) == ()


def test_extra_and_missing_features_are_both_caught():
    with_cont = default_spec(with_continuity=True).to_json()
    problems = " | ".join(feature_spec_mismatches(with_cont))
    assert "feature names differ" in problems
    assert "D_continuity" in problems

    short = default_spec().to_json()
    short["features"] = short["features"][:-1]
    assert any("carries no definition" in p for p in feature_spec_mismatches(short))


def test_read_feature_spec_json_reports_an_unusable_file_as_a_mismatch(tmp_path):
    with pytest.raises(SpecMismatch):
        read_feature_spec_json(tmp_path / "nope.json")
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(SpecMismatch):
        read_feature_spec_json(bad)
    listy = tmp_path / "listy.json"
    listy.write_text("[]", encoding="utf-8")
    with pytest.raises(SpecMismatch):
        read_feature_spec_json(listy)
    good = tmp_path / "good.json"
    good.write_text(json.dumps(default_spec().to_json()), encoding="utf-8")
    assert read_feature_spec_json(good)["names"] == list(default_spec().names)


def test_the_current_bundles_spec_matches_the_live_spec():
    """Never skips: feature_spec.json is tracked even though the pickles are not."""
    ptr = paths.ARTIFACTS / "CURRENT"
    if not ptr.exists():
        pytest.skip("no artifacts/CURRENT")
    bundle = paths.ARTIFACTS / ptr.read_text(encoding="utf-8").strip()
    if not (bundle / "feature_spec.json").exists():
        pytest.skip("feature_spec.json missing from the current bundle")
    verify_bundled_feature_spec(bundle)


def test_the_one_call_bundle_check_reports_a_missing_file(tmp_path):
    """The form a bundle loader will call, on a directory with no spec in it."""
    with pytest.raises(SpecMismatch) as e:
        verify_bundled_feature_spec(tmp_path)
    assert "feature_spec.json" in str(e.value)


def test_an_older_bundle_built_from_a_different_spec_is_detected():
    """Two of the four tracked bundles ship a 10th feature, is_playoff.

    Serving one of those against today's 9-feature spec is exactly the silent
    substitution this check exists to stop, so assert the check sees it.
    """
    found = False
    for d in sorted(paths.ARTIFACTS.glob("*/feature_spec.json")):
        spec = read_feature_spec_json(d)
        if "is_playoff" in (spec.get("names") or []):
            found = True
            problems = feature_spec_mismatches(spec)
            assert problems, f"{d} ships is_playoff but was not flagged"
            assert any("is_playoff" in p for p in problems)
    if not found:
        pytest.skip("no legacy bundle with a different spec is present")


# --- Against the real interim tables ------------------------------------------

@pytest.mark.skipif(not INTERIM_READY, reason="interim artifacts not built")
def test_real_state_is_a_full_game_ahead_of_the_stored_form_row():
    """On real data, the served std_net must not equal the stored lagged row.

    Reviewers measured the gap at 0.670 net-rating points on average over all
    30 teams, so this is a sweep, not a spot check.
    """
    from nba.features.gameframe import load_spine

    spine = load_spine()
    form = pd.read_pickle(paths.INTERIM / "team_form.pkl")
    latest = int(spine.season_start.max())
    recent = spine[spine.season_start == latest]

    gaps = []
    for tid, g in recent.groupby("teamId"):
        g = g.sort_values(["dt", "gameId"])
        if len(g) < 5:
            continue
        served = next_game_form(g)["std_net"]
        stored = form[(form.teamId == tid) & (form.gameId == g.gameId.iloc[-1])]
        if not len(stored) or pd.isna(stored.std_net_rtg.iloc[0]):
            continue
        lagged = float(stored.std_net_rtg.iloc[0])
        # The served value must be the mean including the last played game.
        expect = float(g.net_rtg.mean())
        assert served == pytest.approx(expect, abs=1e-9), tid
        gaps.append(abs(served - lagged))

    assert gaps, "no team-season was long enough to compare"
    assert max(gaps) > 1e-6, "the served form is still the lagged row"


@pytest.mark.skipif(not INTERIM_READY, reason="interim artifacts not built")
def test_the_recomputed_lagged_row_still_matches_the_stored_table():
    """Guards against a stale interim table.

    The serving path now recomputes form through team_form's own transform
    rather than reading team_form.pkl. If the pickle on disk was built from a
    different spine, the model was trained on numbers this path would not
    reproduce, and that must be visible.
    """
    from nba.features.gameframe import load_spine

    spine = load_spine()
    form = pd.read_pickle(paths.INTERIM / "team_form.pkl").set_index(["gameId", "teamId"])
    latest = int(spine.season_start.max())
    recent = spine[spine.season_start == latest]

    checked = 0
    for tid, g in list(recent.groupby("teamId"))[:6]:
        g = g.sort_values(["dt", "gameId"])
        mine = team_form.compute_form(g)
        for gid in list(g.gameId)[-5:]:
            want = form.loc[(gid, tid)]
            got = mine[mine.gameId == gid].iloc[0]
            if pd.isna(want.std_net_rtg) and pd.isna(got.std_net_rtg):
                continue
            assert float(got.std_net_rtg) == pytest.approx(
                float(want.std_net_rtg), abs=1e-9), (tid, gid)
            checked += 1
    assert checked > 0


@pytest.mark.skipif(not INTERIM_READY, reason="interim artifacts not built")
def test_real_snapshot_is_single_vintage_for_every_team():
    """The property, on the shipped data, for every team in the snapshot."""
    from nba.features.gameframe import load_spine
    from nba.features.state_store import ELO_STATE, PLAYER_IDX

    spine = load_spine()
    pg = pd.read_pickle(PLAYER_IDX)
    elo_state = json.loads(ELO_STATE.read_text(encoding="utf-8"))
    ratings = {int(k): float(v) for k, v in elo_state["ratings"].items()}
    last_season = {int(k): int(v) for k, v in elo_state.get("last_season", {}).items()}

    snap = serving_state_from_frames(spine, pg, ratings, last_season)
    assert snap["teams"], "the snapshot is empty"

    for tid, st in snap["teams"].items():
        season = st[VINTAGE_KEY]["basis_season"]
        g = spine[(spine.teamId == tid) & (spine.season_start == season)]
        g = g.sort_values(["dt", "gameId"])
        cal = list(g.gameId)
        pg_team = pg[(pg.teamId == tid) & (pg.season_start == season)]

        assert st["as_of"] == str(g.dt.iloc[-1]), tid
        form = next_game_form(g)
        assert (st["std_net"] == pytest.approx(form["std_net"], abs=1e-12)
                or (np.isnan(st["std_net"]) and np.isnan(form["std_net"]))), tid
        rot = next_game_rotation(cal, pg_team, WINDOW, MIN_EXP, ROT_W)
        if rot is not None and st[VINTAGE_KEY]["rotation_source"] == "projected_roster":
            assert st["continuity_norm"] == pytest.approx(
                rot["continuity_norm"], abs=1e-12), tid
            assert st["talent"] == pytest.approx(rot["talent"], abs=1e-9), tid
            assert st["hhi"] == pytest.approx(rot["hhi"], abs=1e-9), tid
