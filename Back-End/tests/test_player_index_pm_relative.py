"""Team-relative plus-minus: the identity, and the residual the 48 leaves.

`docs/HOLDOUT-LEDGER.md` opening 5 replaced RAW career plus-minus with a
team-relative figure, on the argument that the player plus-minus rows of one
team-game sum to five times the team margin, so the margin can be subtracted
without a join. Two separate claims live in that sentence and they do not have
the same status on this dataset:

  * the SUM claim is true. It is pinned below on hand-built rows, and it was
    measured on the real file: M equals the team's margin from the spine
    exactly in 94.82 percent of the 74,102 team-games from 1996.

  * the ZERO-SUM claim, that the relative figures cancel within a team-game, is
    FALSE here, and the ledger asserts it "by construction". The residual is
    exactly `M * (5 - S / 48)` for a team-game whose recorded minutes total S,
    so it is zero only at S = 240. Recorded minutes have median 235 before
    season 2024 because the source truncates numMinutes to whole minutes, and
    overtime takes S the other way. Measured over the real file: residual mean
    +0.0063, sd 1.7221, max absolute 16.04, and 3.52 percent of team-games
    within 1e-9 of zero.

The second bullet is a finding, not a bug to be papered over, so it is pinned
here as an exact arithmetic law rather than left as a surprise. If somebody
amends the ledger to divide by the team-game's own minute total, the law test
below is the one that has to change, and it will say why.

Nothing here reads a data file. Every frame is built in the test.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from nba.features import player_index as pi


def _team_game(minutes, pm, game="0022300001", team=1610612760):
    """One team's rows for one game. `pm` is raw plus-minus, `minutes` played."""
    minutes = [float(x) for x in minutes]
    pm = [float(x) for x in pm]
    played = [1 if x > 0 else 0 for x in minutes]
    return pd.DataFrame({
        "gameId": game,
        "teamId": team,
        "personId": np.arange(len(minutes)),
        "minutes": minutes,
        "played": played,
        "pm_played": [p * q for p, q in zip(pm, played)],
    })


def _residual(d):
    """sum(pm_rel) within each (gameId, teamId)."""
    margin, rel = pi.team_relative_pm(d)
    return d.assign(pm_rel=rel).groupby(["gameId", "teamId"])["pm_rel"].sum()


# --------------------------------------------------------------------------
# The identity the change rests on.
# --------------------------------------------------------------------------

def test_the_recovered_margin_is_five_times_the_team_margin():
    """PINS the identity: sum(pm_played) over a team-game is 5 * margin.

    Ten players, a real 12-point win, each credited with the margin movement
    during his stint. The stints sum to the margin five times over because
    five men are on court throughout.
    """
    mins = [48, 48, 48, 48, 48]
    pm = [12, 12, 12, 12, 12]
    d = _team_game(mins, pm)
    margin, _ = pi.team_relative_pm(d)
    assert margin.nunique() == 1
    assert float(margin.iloc[0]) == pytest.approx(12.0, abs=1e-12)
    assert float(d.pm_played.sum()) == pytest.approx(5.0 * 12.0, abs=1e-12)


def test_a_uniformly_contributing_team_rates_every_player_at_zero():
    """THE POINT OF THE CHANGE, in its cleanest case.

    A team that wins by 12 with every man contributing in proportion to his
    minutes tells you nothing about any individual. Raw plus-minus gives all
    five of them +12, which is a team fact wearing a player's name. The
    relative figure gives all five of them 0.
    """
    d = _team_game([48] * 5, [12] * 5)
    _, rel = pi.team_relative_pm(d)
    assert float(d.pm_played.mean()) == pytest.approx(12.0, abs=1e-12), (
        "raw plus-minus hands every player the team's margin")
    assert np.allclose(rel.to_numpy(), 0.0, atol=1e-12), (
        "the team effect must be gone, not merely reduced: " + repr(list(rel)))


def test_a_player_above_his_team_keeps_what_he_did_above_it():
    """The signal that survives: performance against the team's own average."""
    # 240 recorded minutes. Four players at 48 contributing +10 each, one at
    # 48 contributing +20: the team margin is 60/5 = 12.
    d = _team_game([48] * 5, [10, 10, 10, 10, 20])
    margin, rel = pi.team_relative_pm(d)
    assert float(margin.iloc[0]) == pytest.approx(12.0, abs=1e-12)
    # Each man's expected share at 48 minutes is the whole margin, 12.
    assert list(np.round(rel.to_numpy(), 12)) == [-2.0, -2.0, -2.0, -2.0, 8.0]
    assert float(rel.sum()) == pytest.approx(0.0, abs=1e-12)


def test_a_player_who_did_not_play_is_neither_credited_nor_charged():
    """A DNP carries zero minutes, so it carries no expected share either."""
    d = _team_game([48, 48, 48, 48, 48, 0], [12, 12, 12, 12, 12, 0])
    _, rel = pi.team_relative_pm(d)
    assert float(rel.iloc[-1]) == pytest.approx(0.0, abs=1e-12)


def test_two_teams_in_one_game_are_relativised_separately():
    """The group key is (gameId, teamId), not gameId: the two sides differ."""
    home = _team_game([48] * 5, [12] * 5, team=1610612760)
    away = _team_game([48] * 5, [-12] * 5, team=1610612738)
    d = pd.concat([home, away], ignore_index=True)
    margin, rel = pi.team_relative_pm(d)
    assert sorted(set(np.round(margin.to_numpy(), 12))) == [-12.0, 12.0]
    assert np.allclose(rel.to_numpy(), 0.0, atol=1e-12)


# --------------------------------------------------------------------------
# The residual the fixed 48-minute divisor leaves behind.
# --------------------------------------------------------------------------

def test_the_zero_sum_residual_is_exactly_the_margin_times_the_minute_shortfall():
    """PINS THE MEASURED DEFECT as an exact law rather than a surprise.

    sum(pm_rel) == M * (5 - S / 48). The ledger says the decomposition is
    "zero-sum within a team-game by construction"; it is zero-sum only when the
    recorded minutes total exactly 240, and on this dataset they usually do
    not.
    """
    for mins, pm in (
            ([47, 47, 47, 47, 47], [12, 12, 12, 12, 12]),      # S = 235, truncation
            ([48, 48, 48, 48, 48, 5, 5], [9, 9, 9, 9, 9, 3, 3]),   # S = 250
            ([30, 25, 40, 44, 48, 36, 12], [4, -3, 9, 1, 7, -6, 2]),
    ):
        d = _team_game(mins, pm)
        S = float(d.minutes.sum())
        M = float(d.pm_played.sum()) / pi.PLAYERS_ON_COURT
        want = M * (pi.PLAYERS_ON_COURT - S / pi.REGULATION_MINUTES)
        got = float(_residual(d).iloc[0])
        assert got == pytest.approx(want, abs=1e-12), (
            f"minutes {mins}: residual {got!r} against the law's {want!r}")


def test_whole_minute_truncation_is_what_breaks_the_zero_sum_property():
    """The cause, isolated: the same game, recorded two ways.

    Every player's minutes truncated down by under a minute is enough. That is
    what `config.MMSS_FIRST_SEASON` documents happening to every season before
    2024, and it is why the measured residual has sd 1.72 rather than 0.
    """
    exact = _team_game([47.6, 47.6, 47.6, 47.6, 49.6], [12] * 5)
    assert float(exact.minutes.sum()) == pytest.approx(240.0, abs=1e-9)
    assert float(_residual(exact).iloc[0]) == pytest.approx(0.0, abs=1e-12)

    truncated = _team_game([47, 47, 47, 47, 49], [12] * 5)
    assert float(truncated.minutes.sum()) == 237.0
    resid = float(_residual(truncated).iloc[0])
    assert abs(resid) > 0.1, (
        "truncating the same minutes to whole numbers must break the property, "
        "otherwise this test is not watching what it claims to watch")
    assert resid == pytest.approx(12.0 * (5.0 - 237.0 / 48.0), abs=1e-12)


def test_a_losing_team_keeps_the_residual_with_the_opposite_sign():
    """The residual is proportional to M, which is why it is team quality.

    This is the measured consequence worth remembering: the residual correlates
    0.8168 with the team margin on the real file and regresses on it at slope
    0.1015, so roughly 2 percent of the raw team-margin signal survives a
    transform whose stated purpose is to remove it ENTIRELY.
    """
    win = _team_game([47] * 5, [12] * 5)
    loss = _team_game([47] * 5, [-12] * 5)
    a = float(_residual(win).iloc[0])
    b = float(_residual(loss).iloc[0])
    assert a > 0 and b < 0
    assert a == pytest.approx(-b, abs=1e-12)


def test_the_career_rating_itself_is_team_relative_end_to_end():
    """THE BEHAVIOUR CHANGE, through `build_player_index` rather than a helper.

    FAILS ON THE OLD DEFINITION, which is the point. Two players, each playing
    every minute of every game, each contributing exactly in proportion to his
    minutes, on two teams that are 40 points apart: one wins every game by 20,
    the other loses every game by 20. They are indistinguishable as players and
    the rating has to say so.

    Raw career plus-minus says the opposite, loudly: over this twelve-game
    schedule it puts the winner at 36 * 240 / 976 = +8.85 and the loser at
    -8.85, a gap of nearly eighteen points of rating between two players who
    did exactly the same thing. The team-relative rating puts both at 0.

    No file is read. `readers.load_player_stats` and `load_spine` are replaced
    with frames built here, which is also what keeps this runnable in a clean
    checkout.
    """
    n_games, margin = 12, 20.0
    teams = [(1610612760, "OKLAHOMA CITY", "THUNDER", +margin),
             (1610612758, "SACRAMENTO", "KINGS", -margin)]

    spine_rows, ps_rows = [], []
    for i in range(n_games):
        gid = "0022300%03d" % i
        dt = pd.Timestamp("2023-10-24") + pd.Timedelta(days=2 * i)
        for tid, city, name, m in teams:
            spine_rows.append({"gameId": gid, "teamCity": city, "teamName": name,
                               "teamId": tid, "dt": dt, "season_start": 2023,
                               "game_class": "2"})
            for k in range(5):            # five men, 48 minutes each, S = 240
                ps_rows.append({
                    "gameId": gid, "personId": tid * 10 + k,
                    "playerteamCity": city, "playerteamName": name,
                    "firstName": name[0], "lastName": "P%d" % k,
                    "season_start": 2023, "game_class": "2", "dt": dt,
                    "numMinutes": 48.0, "plusMinusPoints": m,
                    # Game Score inputs. Deliberately identical across both
                    # teams so that `talent` cannot explain any difference the
                    # plus-minus assertions find.
                    "points": 20.0, "fieldGoalsMade": 8.0,
                    "fieldGoalsAttempted": 16.0, "freeThrowsMade": 4.0,
                    "freeThrowsAttempted": 5.0, "reboundsOffensive": 2.0,
                    "reboundsDefensive": 5.0, "steals": 1.0, "assists": 4.0,
                    "blocks": 1.0, "foulsPersonal": 2.0, "turnovers": 2.0,
                })

    spine = pd.DataFrame(spine_rows)
    ps = pd.DataFrame(ps_rows)

    import nba.features.gameframe as gameframe
    from nba.ingest import readers

    old_loader, old_spine = readers.load_player_stats, gameframe.load_spine
    readers.load_player_stats = lambda: ps.copy()
    gameframe.load_spine = lambda: spine.copy()
    pi_spine = pi.load_spine
    pi.load_spine = lambda: spine.copy()
    try:
        out = pi.build_player_index(min_season=2023, verbose=False,
                                    check_plusminus=False)
    finally:
        readers.load_player_stats = old_loader
        gameframe.load_spine = old_spine
        pi.load_spine = pi_spine

    assert len(out) == n_games * 2 * 5
    last = out.sort_values("dt").groupby("personId").tail(1)
    by_team = last.groupby("teamId")["pm36_post"]

    assert float(last.pm36_post.abs().max()) == pytest.approx(0.0, abs=1e-9), (
        "every player contributed exactly his share of his team's margin, so "
        "the team-relative rating must be 0 for all of them. Got "
        + repr(by_team.agg(["min", "max"]).to_dict()))

    # The control: what the OLD definition would have produced on these exact
    # rows. This test has to be able to tell the two apart or it is not
    # watching anything.
    raw = 36.0 * (margin * n_games) / (48.0 * n_games + 400.0)
    assert raw == pytest.approx(8.852459016393443, abs=1e-9)
    assert raw > 8.0, (
        "the fixture must put the two players far apart under raw plus-minus, "
        "otherwise the assertion above passes for the wrong reason")
    assert float(last.gs36_post.std()) == pytest.approx(0.0, abs=1e-9), (
        "the Game Score channel is identical by construction here, so a "
        "difference in it would mean the fixture is not what it claims")


def test_a_player_who_beats_his_own_team_still_rates_above_zero():
    """The rating must not be identically zero: the signal has to survive."""
    d = pd.concat([
        _team_game([48] * 5, [10, 10, 10, 10, 30], game="0022300001"),
        _team_game([48] * 5, [10, 10, 10, 10, 30], game="0022300002"),
    ], ignore_index=True)
    _, rel = pi.team_relative_pm(d)
    d = d.assign(pm_rel=rel)
    star = d[d.personId == 4]
    assert float(star.pm_rel.mean()) == pytest.approx(16.0, abs=1e-12)
    assert float(d[d.personId == 0].pm_rel.mean()) == pytest.approx(-4.0, abs=1e-12)


def test_dividing_by_the_teams_own_minutes_would_close_the_residual():
    """The amendment, measured but NOT applied. See the ledger note.

    Kept as a test so the claim in `team_relative_pm`'s docstring is checked
    rather than asserted: it is the arithmetic a future ledger entry would
    adopt, and this says what it buys.
    """
    d = _team_game([30, 25, 40, 44, 48, 36, 12], [4, -3, 9, 1, 7, -6, 2])
    S = float(d.minutes.sum())
    M = float(d.pm_played.sum()) / pi.PLAYERS_ON_COURT
    amended = d.pm_played - pi.PLAYERS_ON_COURT * M * d.minutes / S
    assert float(amended.sum()) == pytest.approx(0.0, abs=1e-12)
    assert abs(float(_residual(d).iloc[0])) > 1e-6, (
        "the shipped divisor must still leave a residual on this frame, or the "
        "contrast this test draws is vacuous")
