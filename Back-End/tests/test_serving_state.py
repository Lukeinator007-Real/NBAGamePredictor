"""Serving-state rest contract (regression tests for defect F1).

F1: the serving snapshot hardcoded rest_c=2.0 and b2b=0 for every team, so two
of the nine model features contributed an identical amount in 870 of 870
possible matchups, and the narrative layer printed the placeholder as a factual
claim about two named teams.

Nothing here touches the large data files: every test builds its own tiny frames,
so these run in a bare checkout.
"""
import numpy as np
import pandas as pd
import pytest

from nba import config
from nba.features.rest import compute_rest
from nba.features.state_store import (SCHEDULE_KNOWN_KEY, assumed_rest,
                                      derive_rest, state_from_dict)


def mk_state(team_id=1, last_game_date="2024-01-10", **over):
    """A per-team serving dict in the shape build_serving_state() emits."""
    assumed = assumed_rest(last_game_date=last_game_date)
    d = {
        "team_id": team_id,
        "as_of": last_game_date,
        "season_start": 2023,
        "games_played": 40,
        "record": {"w": 25, "l": 15},
        "team_city": "Test",
        "team_name": "Teams",
        "elo": 1520.0,
        SCHEDULE_KNOWN_KEY: assumed["rest"][SCHEDULE_KNOWN_KEY],
        "rest_c": assumed["rest"]["rest_c"],
        "b2b": assumed["rest"]["b2b"],
        "rest_days": assumed["rest"]["rest_days"],
        "last_game_date": assumed["last_game_date"],
        "std_net": 1.5,
        "r10_pd": 2.0,
        "continuity_norm": 0.7,
        "talent": 11.0,
        "pm_weighted": 0.4,
        "avail_share": 0.95,
        "n_rot": 9,
        "hhi": 0.12,
        "top5_share": 0.6,
        "roster": [],
    }
    d.update(over)
    return d


# --- The assumed flag ----------------------------------------------------------

def test_assumed_rest_is_flagged_not_known():
    a = assumed_rest(last_game_date="2024-01-10")
    assert a["rest"][SCHEDULE_KNOWN_KEY] is False
    assert a["rest"]["rest_days"] is None
    assert a["rest"]["rest_c"] == config.ASSUMED_REST_C
    assert a["rest"]["b2b"] == config.ASSUMED_B2B
    # The real previous game date is carried through so a caller can recompute.
    assert a["last_game_date"].startswith("2024-01-10")


def test_state_with_no_game_date_is_marked_assumed():
    """No tipoff supplied: the state must still build, but flagged as assumed."""
    st = state_from_dict(mk_state())
    assert st.display[SCHEDULE_KNOWN_KEY] is False
    assert st.display["rest_days"] is None
    assert st.display["last_game_date"].startswith("2024-01-10")
    # Still usable: the feature vector can be built.
    assert st.rest_c == config.ASSUMED_REST_C
    assert st.b2b == config.ASSUMED_B2B


def test_as_of_alone_does_not_count_as_a_known_schedule():
    """as_of is a stamp, not a tipoff. It must not trigger derivation."""
    st = state_from_dict(mk_state(), as_of="2024-02-20")
    assert st.display[SCHEDULE_KNOWN_KEY] is False
    assert st.rest_c == config.ASSUMED_REST_C


def test_game_date_makes_the_schedule_known():
    st = state_from_dict(mk_state(last_game_date="2024-01-10"),
                         game_date="2024-01-13")
    assert st.display[SCHEDULE_KNOWN_KEY] is True
    assert st.rest_c == 3.0
    assert st.b2b == 0
    assert st.display["rest_days"] == 3.0


def test_game_date_actually_changes_the_features():
    """The F1 regression: two different tipoffs must not give the same features."""
    d = mk_state(last_game_date="2024-01-10")
    b2b_night = state_from_dict(d, game_date="2024-01-11")
    rested = state_from_dict(d, game_date="2024-01-15")
    assert (b2b_night.rest_c, b2b_night.b2b) != (rested.rest_c, rested.b2b)


def test_explicit_overrides_win_and_are_treated_as_known():
    st = state_from_dict(mk_state(), game_date="2024-01-15", rest_c=0.0, b2b=1)
    assert st.rest_c == 0.0
    assert st.b2b == 1
    assert st.display[SCHEDULE_KNOWN_KEY] is True


def test_legacy_snapshot_without_the_flag_is_treated_as_unknown():
    """Fail safe: an old bundle with no flag must suppress, not assert."""
    d = mk_state()
    del d[SCHEDULE_KNOWN_KEY]
    st = state_from_dict(d)
    assert st.display[SCHEDULE_KNOWN_KEY] is False


# --- The helper's arithmetic ---------------------------------------------------

@pytest.mark.parametrize("last,tip,rest_c,b2b", [
    ("2024-01-10", "2024-01-11", 1.0, 1),    # back-to-back boundary: gap == 1
    ("2024-01-10", "2024-01-12", 2.0, 0),    # just past it
    ("2024-01-10", "2024-01-16", 6.0, 0),    # upper clip boundary: gap == 6
    ("2024-01-10", "2024-01-17", 6.0, 0),    # clipped: 7 raw days -> 6
    ("2024-01-10", "2024-03-01", 6.0, 0),    # long layoff still clips to 6
    ("2024-01-10", "2024-01-13", 3.0, 0),
])
def test_derive_rest_known_pairs(last, tip, rest_c, b2b):
    r = derive_rest(last, tip)
    assert r[SCHEDULE_KNOWN_KEY] is True
    assert r["rest_c"] == pytest.approx(rest_c)
    assert r["b2b"] == b2b
    assert r["reason"] is None


def test_derive_rest_refuses_a_gap_the_training_column_never_contains():
    """F2c: a same-day tipoff must not be served as a measured zero-rest fact.

    REST_CLIP_LO is 0.0, but no training row reaches it. Measured on the shipped
    data/interim/rest.pkl: 99,048 rows, raw `rest_days` minimum 1.0, zero rows
    below 1.0, and `rest_c` taking exactly 1.0 through 6.0. Feeding the model a
    rest_c of 0 is therefore an input the fit has no support for, and narrating
    it printed "Both teams are on the second night of a back-to-back. Days of
    rest: 0, 0" about a date already played.

    The serving path must be INCAPABLE of emitting it: the block comes back
    assumed, carrying the neutral placeholder and a reason, which is the branch
    the API already knows to suppress.
    """
    r = derive_rest("2024-01-10", "2024-01-10")
    assert r[SCHEDULE_KNOWN_KEY] is False
    assert r["rest_days"] is None
    assert r["rest_c"] == config.ASSUMED_REST_C
    assert r["rest_c"] != config.REST_CLIP_LO
    assert r["b2b"] == config.ASSUMED_B2B
    assert "no gap shorter than 1 day" in r["reason"]
    # And an earlier tipoff than the last played game, which is the same defect
    # reached through the API's past-date clamp, is refused for the same reason.
    assert derive_rest("2024-01-10", "2024-01-09")[SCHEDULE_KNOWN_KEY] is False


def test_derive_rest_clip_band_matches_config():
    """The upper clip is reachable and trained for; the lower one is not.

    664 training rows carry a raw gap above REST_CLIP_HI and are clipped to 6.0,
    so clipping DOWN is ordinary behaviour the model was fitted with and the
    serving path reproduces it. Clipping UP to REST_CLIP_LO never happens in
    training, so the serving path refuses rather than reproducing it.
    """
    r_hi = derive_rest("2024-01-10", "2024-05-01")
    assert r_hi[SCHEDULE_KNOWN_KEY] is True
    assert r_hi["rest_c"] == config.REST_CLIP_HI
    assert r_hi["rest_days"] == 112.0          # the raw gap is NOT the clip
    assert derive_rest("2024-01-10", "2024-01-10")[SCHEDULE_KNOWN_KEY] is False


def test_derive_rest_keeps_the_raw_gap_unclipped():
    r = derive_rest("2024-01-10", "2024-01-20")
    assert r["rest_days"] == 10.0          # raw gap preserved for display
    assert r["rest_c"] == config.REST_CLIP_HI


def test_derive_rest_handles_intraday_timestamps():
    """A gap under a day is still a back-to-back, and clips at the lower bound."""
    r = derive_rest("2024-01-10 19:30", "2024-01-11 19:30")
    assert r["rest_c"] == pytest.approx(1.0)
    assert r["b2b"] == 1


def test_derive_rest_without_dates_falls_back_to_assumed():
    for last, tip in [(None, "2024-01-13"), ("2024-01-10", None), (None, None),
                      (pd.NaT, "2024-01-13"), ("2024-01-10", pd.NaT)]:
        r = derive_rest(last, tip)
        assert r[SCHEDULE_KNOWN_KEY] is False
        assert r["rest_days"] is None
        assert r["rest_c"] == config.ASSUMED_REST_C
        assert r["b2b"] == config.ASSUMED_B2B


# --- Agreement with the training pipeline --------------------------------------

def _spine(dates, team_id=1, season_start=2023):
    """The four columns compute_rest() reads, nothing more."""
    return pd.DataFrame({
        "gameId": [f"002230000{i}" for i in range(len(dates))],
        "dt": pd.to_datetime(list(dates), format="ISO8601"),
        "season_start": season_start,
        "teamId": team_id,
    })


def test_helper_agrees_with_rest_py_rule():
    """derive_rest must reproduce rest.py's column exactly, gap for gap.

    This is the anti-drift test: if either side of the rule is edited alone, this
    fails, which is the whole reason the band lives in nba.config. The gaps here
    are every gap the training column actually contains, from the back-to-back
    boundary up past the upper clip.
    """
    dates = ["2024-01-01", "2024-01-02", "2024-01-04", "2024-01-05",
             "2024-01-11", "2024-01-18", "2024-02-20"]
    training = compute_rest(_spine(dates)).sort_values("gameId").reset_index(drop=True)

    for i in range(1, len(dates)):
        row = training.iloc[i]
        served = derive_rest(dates[i - 1], dates[i])
        assert served[SCHEDULE_KNOWN_KEY] is True, dates[i]
        assert served["rest_c"] == pytest.approx(float(row.rest_c)), dates[i]
        assert served["b2b"] == int(row.b2b), dates[i]
        assert served["rest_days"] == pytest.approx(float(row.rest_days)), dates[i]


def test_the_one_place_the_two_rules_deliberately_diverge_is_unreachable_in_training():
    """rest.py would code a same-day gap as rest_c 0; derive_rest refuses to.

    The divergence is deliberate and it cannot move a served number on anything
    the model was fitted on, because the case does not occur: across all 99,048
    rows of the shipped rest column the raw minimum is 1.0 and no row sits
    below it. compute_rest only reaches rest_c 0 on a frame like the synthetic
    one below, which no NBA schedule produces.
    """
    two_on_one_day = ["2024-02-20", "2024-02-20 22:00"]
    training = compute_rest(_spine(two_on_one_day)).sort_values("gameId")
    assert float(training.iloc[1].rest_c) == config.REST_CLIP_LO   # training would
    served = derive_rest(two_on_one_day[0], two_on_one_day[1])
    assert served[SCHEDULE_KNOWN_KEY] is False                      # serving will not
    assert served["rest_c"] == config.ASSUMED_REST_C


def test_season_opener_convention_matches_rest_py():
    """rest.py fills a season opener's NaN gap with the upper clip and b2b 0."""
    opener = compute_rest(_spine(["2023-10-24", "2023-10-26"])).iloc[0]
    assert float(opener.rest_c) == config.REST_CLIP_HI
    assert int(opener.b2b) == 0
    # The serving side reaches the same place when the previous game is unknown.
    unknown = derive_rest(None, "2023-10-24")
    assert unknown[SCHEDULE_KNOWN_KEY] is False


def test_rest_py_still_uses_the_config_band():
    """Guard the constants themselves against a silent one-sided edit."""
    long_gap = compute_rest(_spine(["2024-01-01", "2024-03-01"])).iloc[1]
    assert float(long_gap.rest_c) == config.REST_CLIP_HI
    boundary = compute_rest(
        _spine(["2024-01-01", "2024-01-02", "2024-01-03"]))
    assert int(boundary.iloc[1].b2b) == 1          # gap == B2B_MAX_GAP_DAYS
    assert float(boundary.iloc[1].rest_c) == config.B2B_MAX_GAP_DAYS
    assert np.isclose(compute_rest(_spine(["2024-01-01", "2024-01-01"])).iloc[1].rest_c,
                      config.REST_CLIP_LO)
