"""std_net is the one serving field that could go all-NaN and still serve.

THE DEFECT. `ROSTER_NUMERIC_FIELDS` in api/app.py is talent, pm_weighted,
avail_share, n_rot and hhi. std_net is not in it, so a form layer that came
back empty would impute D_std_net to 0.0, which ASSERTS the two teams are equal
on season-to-date efficiency, sit 0.012 standard deviations from the fitted
mean and so pass the extrapolation check, pass the health probe, and serve, on
the feature with the third largest coefficient.

THE FIX IN THIS TERRITORY. A NaN std_net has two completely different meanings
and nothing downstream could tell them apart:

  too_few_games  the season is fewer than team_form's three games old. The NaN
                 is honest AND parity-preserving: an early-season training row
                 carried the same NaN and the spec imputes the declared prior,
                 so refusing to serve would refuse the answer training itself
                 was built on.
  empty          the form layer had enough games and produced nothing anyway.
                 A defect, and the case above is what used to hide it.

`team_form.classify_form` decides which, the serving state records it,
`TeamState.form_status` carries it and `TeamState.form_defect` turns the broken
case into a sentence. The API change that uses it is one line and lives in
api/app.py, which this agent does not own.
"""
import pandas as pd
import pytest

from nba.features import team_form
from nba.features.assemble import context_from_row
from nba.features.spec import default_spec
from nba.features.state import TeamState
from nba.features.state_store import FORM_STATUS_KEY, next_game_form, state_from_dict


def mk(**over):
    base = dict(team_id=7, as_of=pd.Timestamp("2024-01-01"), season_start=2023,
                games_played=40, elo=1500.0, rest_c=2.0, b2b=0, std_net=1.5,
                talent=11.0, pm_weighted=0.0, avail_share=0.95, n_rot=8,
                hhi=0.12, continuity_norm=0.7)
    base.update(over)
    return TeamState(**base)


def serving_dict(**over):
    d = {"team_id": 7, "as_of": "2024-01-01", "season_start": 2023,
         "games_played": 40, "elo": 1500.0, "rest_c": 2.0, "b2b": 0,
         "std_net": 1.5, "talent": 11.0, "pm_weighted": 0.0,
         "avail_share": 0.95, "n_rot": 8, "hhi": 0.12,
         "continuity_norm": 0.7, "roster": []}
    d.update(over)
    return d


# ---------------------------------------------------------------------------
# classify_form
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("std_net,played,want", [
    (1.5, 40, team_form.FORM_AVAILABLE),
    (0.0, 0, team_form.FORM_AVAILABLE),
    (-3.2, 2, team_form.FORM_AVAILABLE),
    (float("nan"), 0, team_form.FORM_TOO_FEW_GAMES),
    (float("nan"), 1, team_form.FORM_TOO_FEW_GAMES),
    (float("nan"), 2, team_form.FORM_TOO_FEW_GAMES),
    (float("nan"), 3, team_form.FORM_EMPTY),
    (float("nan"), 41, team_form.FORM_EMPTY),
    (None, 41, team_form.FORM_EMPTY),
    ("", 41, team_form.FORM_EMPTY),
    (float("inf"), 41, team_form.FORM_EMPTY),
])
def test_classify_form(std_net, played, want):
    assert team_form.classify_form(std_net, played) == want


def test_the_boundary_is_team_forms_own_min_periods():
    """One number separates the honest case from the defect, so name it once."""
    assert team_form.EXPANDING_MIN_PERIODS == 3
    n = team_form.EXPANDING_MIN_PERIODS
    assert team_form.classify_form(float("nan"), n - 1) == team_form.FORM_TOO_FEW_GAMES
    assert team_form.classify_form(float("nan"), n) == team_form.FORM_EMPTY


def test_compute_form_really_needs_that_many_games():
    """The constant is not just declared, it is what the transform does."""
    rows = []
    for i in range(6):
        rows.append({"gameId": f"g{i}", "teamId": 1, "season_start": 2023,
                     "dt": pd.Timestamp("2024-01-01") + pd.Timedelta(days=i),
                     "net_rtg": 1.0 * i, "ortg": 110.0, "drtg": 108.0,
                     "eFG": 0.5, "TOVpct": 0.13, "ORBpct": 0.25, "FTr": 0.24,
                     "point_diff": 2.0, "win": i % 2})
    out = team_form.compute_form(pd.DataFrame(rows))
    defined = out.std_net_rtg.notna().to_numpy()
    assert not defined[:team_form.EXPANDING_MIN_PERIODS].any()
    assert defined[team_form.EXPANDING_MIN_PERIODS:].all()


# ---------------------------------------------------------------------------
# TeamState.form_defect
# ---------------------------------------------------------------------------

def test_an_empty_form_layer_produces_a_message_naming_what_would_happen():
    st = mk(std_net=float("nan"), form_status=team_form.FORM_EMPTY)
    msg = st.form_defect
    assert msg is not None
    assert "no usable season-to-date form" in msg
    assert "7" in msg and "40" in msg, "the message must name the team and n"
    # It is written to follow a team name.
    assert not msg[0].isupper()


def test_an_early_season_nan_is_not_a_defect():
    """Refusing here would refuse the answer training itself was built on."""
    st = mk(std_net=float("nan"), games_played=2,
            form_status=team_form.FORM_TOO_FEW_GAMES)
    assert st.form_defect is None


def test_an_available_form_layer_is_not_a_defect():
    assert mk().form_defect is None
    assert mk().form_status == team_form.FORM_AVAILABLE


def test_the_default_keeps_every_existing_construction_working():
    """The field is additive, so nothing that built a TeamState has to change."""
    assert mk().form_status == team_form.FORM_AVAILABLE
    assert "form_status" in TeamState.__dataclass_fields__
    assert TeamState.__dataclass_fields__["form_status"].default == \
        team_form.FORM_AVAILABLE


# ---------------------------------------------------------------------------
# The serving path
# ---------------------------------------------------------------------------

def test_next_game_form_reports_a_status_alongside_the_value():
    rows = []
    for i in range(8):
        rows.append({"gameId": f"g{i}", "teamId": 1, "season_start": 2023,
                     "dt": pd.Timestamp("2024-01-01") + pd.Timedelta(days=i),
                     "net_rtg": 2.0 * i, "ortg": 110.0, "drtg": 108.0,
                     "eFG": 0.5, "TOVpct": 0.13, "ORBpct": 0.25, "FTr": 0.24,
                     "point_diff": 2.0, "win": i % 2, "teamScore": 110.0,
                     "opponentScore": 108.0, "game_class": "2", "home": 1,
                     "teamCity": "X", "teamName": "Y", "opponentTeamId": 2,
                     "arenaId": 1.0, "attendance": 100.0})
    df = pd.DataFrame(rows)
    full = next_game_form(df)
    assert full["status"] == team_form.FORM_AVAILABLE
    assert full["std_net"] == full["std_net"]

    short = next_game_form(df.iloc[:2])
    assert short["status"] == team_form.FORM_TOO_FEW_GAMES
    assert short["std_net"] != short["std_net"]

    assert next_game_form(df.iloc[:0])["status"] == team_form.FORM_EMPTY
    assert next_game_form(None)["status"] == team_form.FORM_EMPTY


def test_state_from_dict_carries_a_recorded_status():
    st = state_from_dict(serving_dict(std_net=float("nan"), games_played=40,
                                      **{FORM_STATUS_KEY: team_form.FORM_EMPTY}))
    assert st.form_status == team_form.FORM_EMPTY
    assert st.form_defect is not None


def test_state_from_dict_rederives_the_status_for_an_older_snapshot():
    """Four bundles on disk were written before the key existed.

    They carry std_net and games_played, which is everything classify_form
    needs, so an older snapshot gets the right answer rather than a default of
    "fine" -- which is the direction that would have kept the defect hidden.
    """
    broken = state_from_dict(serving_dict(std_net=float("nan"),
                                          games_played=40))
    assert FORM_STATUS_KEY not in serving_dict()
    assert broken.form_status == team_form.FORM_EMPTY
    assert broken.form_defect is not None

    early = state_from_dict(serving_dict(std_net=float("nan"), games_played=1))
    assert early.form_status == team_form.FORM_TOO_FEW_GAMES
    assert early.form_defect is None

    fine = state_from_dict(serving_dict())
    assert fine.form_status == team_form.FORM_AVAILABLE


# ---------------------------------------------------------------------------
# The training path uses the same vocabulary, and no feature reads it
# ---------------------------------------------------------------------------

def test_the_training_path_classifies_its_own_form_layer():
    row = {"gameId": "0022400001", "dt": pd.Timestamp("2024-01-02"),
           "season_start": 2023, "game_class": "2",
           "elo_home": 1520.0, "elo_away": 1480.0}
    for side, std_net, played in (("h", float("nan"), 40), ("a", 1.0, 40)):
        row.update({f"{side}_teamId": 1, f"{side}_rest_c": 2.0,
                    f"{side}_b2b": 0, f"{side}_std_net_rtg": std_net,
                    f"{side}_talent": 11.0, f"{side}_pm_weighted": 0.0,
                    f"{side}_avail_share": 0.9, f"{side}_n_rot": 8.0,
                    f"{side}_hhi": 0.12, f"{side}_continuity_norm": 0.7,
                    f"{side}_games_played": played})
    ctx = context_from_row(row)
    assert ctx.home.form_status == team_form.FORM_EMPTY
    assert ctx.away.form_status == team_form.FORM_AVAILABLE


def test_no_shipped_feature_reads_the_status():
    """It is a statement about the state, not an input to the model."""
    spec = default_spec()
    good = mk()
    broken = mk(form_status=team_form.FORM_EMPTY)
    from nba.features.assemble import build_matchup_vector
    from nba.features.state import MatchupContext
    a = build_matchup_vector(
        MatchupContext(pd.Timestamp("2024-01-02"), good, mk(team_id=8)), spec)
    b = build_matchup_vector(
        MatchupContext(pd.Timestamp("2024-01-02"), broken, mk(team_id=8)), spec)
    assert a.tobytes() == b.tobytes(), (
        "form_status moved a feature vector, which would move a served "
        "probability")
