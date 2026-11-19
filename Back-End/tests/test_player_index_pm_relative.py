"""Team-relative plus-minus: the identity, and the zero-sum property.

`docs/HOLDOUT-LEDGER.md` opening 5 replaced RAW career plus-minus with a
team-relative figure, on the argument that the player plus-minus rows of one
team-game sum to five times the team margin, so the margin can be subtracted
without a join. Two separate claims live in that sentence:

  * the SUM claim. True. Pinned below on hand-built rows, and measured on the
    real file: M equals the team's margin from the spine exactly in 94.82
    percent of the 74,102 team-games from 1996.

  * the ZERO-SUM claim, that the relative figures cancel within a team-game.
    True of the transform, but NOT of the divisor opening 5 specified. With a
    constant 48 the residual is exactly `M * (5 - S / 48)` for a team-game
    recording S player-minutes, so it is zero only at S = 240, and S is 240 in
    3.5 percent of team-games: the source truncates numMinutes to whole minutes
    before season 2024, giving a median of 235, and overtime takes it the other
    way. Measured under that divisor: residual sd 1.7221, max absolute 16.04,
    correlated 0.8168 with the margin.

Opening 6 corrects the divisor to the team-game's own S, which delivers the
property the specification asked for: measured residual max absolute 2.7e-14
over all 74,102 team-games, and the regression of the residual on the margin
has slope 6.4e-18. The tests below pin the corrected behaviour AND what the
replaced divisor did, because an entry whose errors are quietly dropped teaches
the next reader nothing.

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
# Zero-sum, which is the property the divisor was corrected to deliver.
# --------------------------------------------------------------------------

#: Minute totals that break the 240 assumption, with why each one is real.
AWKWARD_TEAM_GAMES = (
    ([47, 47, 47, 47, 47], [12, 12, 12, 12, 12], "S = 235, whole-minute truncation"),
    ([48, 48, 48, 48, 48, 5, 5], [9, 9, 9, 9, 9, 3, 3], "S = 250"),
    ([30, 25, 40, 44, 48, 36, 12], [4, -3, 9, 1, 7, -6, 2], "S = 235, ragged"),
    ([53, 53, 53, 53, 53], [7, 7, 7, 7, 7], "S = 265, one overtime"),
    ([48.6, 47.4, 50.2, 46.1, 47.7], [3, -5, 11, 0, 2], "S = 240, second accurate"),
)


def test_the_relative_figures_sum_to_zero_whatever_the_minute_total_is():
    """HYPOTHESIS 4, as a unit law. The whole point of the corrected divisor.

    Opening 5 divided by a constant 48, which assumes every team-game records
    240 player-minutes. Measured on the real file they record a median of 235
    before season 2024 and more than 240 whenever there is overtime, and the
    residual that left was `M * (5 - S / 48)`, with sd 1.72 and a maximum of
    16.04 over the 74,102 team-games. Dividing by the team-game's own S instead
    is zero-sum by construction and measures at a maximum absolute residual of
    2.7e-14 over the same team-games.
    """
    for mins, pm, why in AWKWARD_TEAM_GAMES:
        d = _team_game(mins, pm)
        got = float(_residual(d).iloc[0])
        assert got == pytest.approx(0.0, abs=1e-12), f"{why}: residual {got!r}"


def test_whole_minute_truncation_no_longer_breaks_the_zero_sum_property():
    """The cause that used to break it, isolated, now closing on both recordings.

    The same game recorded two ways: exact minutes totalling 240, and the same
    minutes truncated to whole numbers totalling 237. Under the 48 divisor the
    second left a residual of 0.75; under the team-game's own total both close.
    """
    exact = _team_game([47.6, 47.6, 47.6, 47.6, 49.6], [12] * 5)
    assert float(exact.minutes.sum()) == pytest.approx(240.0, abs=1e-9)
    assert float(_residual(exact).iloc[0]) == pytest.approx(0.0, abs=1e-12)

    truncated = _team_game([47, 47, 47, 47, 49], [12] * 5)
    assert float(truncated.minutes.sum()) == 237.0
    assert float(_residual(truncated).iloc[0]) == pytest.approx(0.0, abs=1e-12)

    # And what the replaced divisor would have left on that same frame, so the
    # contrast is checked rather than remembered.
    old = (truncated.pm_played
           - 12.0 * truncated.minutes / pi.REGULATION_MINUTES)
    assert float(old.sum()) == pytest.approx(
        12.0 * (pi.PLAYERS_ON_COURT - 237.0 / pi.REGULATION_MINUTES), abs=1e-12)
    assert abs(float(old.sum())) > 0.1


def test_the_divisor_that_was_replaced_left_a_residual_proportional_to_the_margin():
    """The record of what was corrected, kept as arithmetic rather than prose.

    Under the 48 divisor the leftover was `M * (5 - S / 48)`, so it carried the
    sign and the size of the team's margin. Measured on the real file it
    correlated 0.8168 with M and regressed on it at slope 0.1015, which is why
    about 2 percent of the raw team-margin signal survived a transform whose
    stated purpose was to remove all of it. Under the corrected divisor the
    same regression has slope 6.4e-18.
    """
    for sign in (+1.0, -1.0):
        d = _team_game([47] * 5, [sign * 12] * 5)
        S = float(d.minutes.sum())
        M = float(d.pm_played.sum()) / pi.PLAYERS_ON_COURT
        old = float((d.pm_played - M * d.minutes / pi.REGULATION_MINUTES).sum())
        assert old == pytest.approx(
            M * (pi.PLAYERS_ON_COURT - S / pi.REGULATION_MINUTES), abs=1e-12)
        assert old * sign > 0, "the old residual took the sign of the margin"
        assert float(_residual(d).iloc[0]) == pytest.approx(0.0, abs=1e-12)


def test_a_team_game_with_no_recorded_minutes_is_zero_rather_than_nan():
    """The S == 0 guard, which is reachable: 2 real team-games, 37 player rows.

    Without it the arithmetic is 0 * (0 / 0) and every career sum downstream of
    such a row goes NaN, which would be a silent hole in 2,868 players' ratings
    rather than a visible failure.
    """
    d = _team_game([0, 0, 0, 0, 0], [0, 0, 0, 0, 0])
    margin, rel = pi.team_relative_pm(d)
    assert not rel.isna().any(), "S == 0 produced NaN"
    assert float(rel.abs().max()) == 0.0
    assert float(margin.abs().max()) == 0.0

    # A team-game with no minutes must not poison a normal one beside it.
    both = pd.concat([d, _team_game([48] * 5, [10] * 5, game="0022300002")],
                     ignore_index=True)
    _, rel2 = pi.team_relative_pm(both)
    assert not rel2.isna().any()
    assert float(rel2.abs().max()) == pytest.approx(0.0, abs=1e-12)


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


def test_the_two_divisors_agree_exactly_when_the_minutes_really_do_total_240():
    """Why this is a correction and not a different transform.

    The corrected divisor is not a new idea about what to subtract. It is the
    same quantity, computed without the 240-minute assumption, so on any
    team-game where that assumption happens to be true the two are identical to
    the bit. Every difference between opening 5 and opening 6 on this channel
    is therefore attributable to team-games whose recorded minutes are not 240,
    which is 96.5 percent of them.
    """
    d = _team_game([48] * 5, [5, -2, 9, 0, 8])
    assert float(d.minutes.sum()) == 240.0
    M = float(d.pm_played.sum()) / pi.PLAYERS_ON_COURT
    old = d.pm_played - M * d.minutes / pi.REGULATION_MINUTES
    _, new = pi.team_relative_pm(d)
    assert list(new.to_numpy()) == list(old.to_numpy()), (
        "the two divisors must agree exactly at S = 240")
