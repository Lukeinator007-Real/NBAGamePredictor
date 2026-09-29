"""Train/serve parity.

D1 existed because training features and serving features were built by two
different code paths that were never compared. These tests compare them.

The strongest available check is on the rotation rollup, which is the most
complex piece of arithmetic in the system: recompute a team's aggregates using
the SERVING code path (state_store._latest_roster over the 5 games preceding a
given game) and assert it reproduces what the TRAINING pipeline wrote into
rotation.pkl for that same game.
"""
import numpy as np
import pandas as pd
import pytest

from nba import config, paths
from nba.features.state_store import _latest_roster, state_from_dict

ARTIFACTS_READY = (paths.ARTIFACTS / "CURRENT").exists()
INTERIM_READY = (paths.INTERIM / "rotation.pkl").exists()


@pytest.mark.skipif(not INTERIM_READY, reason="interim artifacts not built")
def test_serving_rollup_reproduces_training_rollup():
    """The serving roster builder must agree with the training rollup."""
    from nba.features.gameframe import load_spine

    spine = load_spine()
    pg = pd.read_pickle(paths.INTERIM / "player_games.pkl")
    rot = pd.read_pickle(paths.INTERIM / "rotation.pkl").set_index(["gameId", "teamId"])

    season = int(spine.season_start.max())
    recent = spine[spine.season_start == season]

    checked = 0
    for tid, g in list(recent.groupby("teamId"))[:8]:
        g = g.sort_values(["dt", "gameId"])
        cal = list(g.gameId)
        if len(cal) < 12:
            continue
        pg_team = pg[(pg.teamId == tid) & (pg.season_start == season)]

        for i in (8, len(cal) - 1):
            # Serving path: the 5 games BEFORE game i, exactly as the API would
            # project a rotation for an upcoming game.
            prior = cal[max(0, i - config.ROLL_WINDOW):i]
            roster = _latest_roster(pg_team[pg_team.gameId.isin(set(prior))],
                                    prior, config.ROLL_WINDOW, config.MIN_EXP_MINUTES)
            got = roster.aggregates(config.ROTATION_MIN_WEIGHT)

            want = rot.loc[(cal[i], tid)]
            if want.talent != want.talent:      # NaN -> nothing to compare
                continue
            assert got["talent"] == pytest.approx(want.talent, abs=1e-6), (
                f"talent mismatch team {tid} game {cal[i]}: "
                f"serving {got['talent']} vs training {want.talent}")
            assert got["hhi"] == pytest.approx(want.hhi, abs=1e-6)
            assert got["avail_share"] == pytest.approx(want.avail_share, abs=1e-6)
            assert got["n_rot"] == want.n_rot
            checked += 1

    assert checked >= 4, f"only {checked} team-games actually compared"


@pytest.mark.skipif(not ARTIFACTS_READY, reason="no trained artifact bundle")
def test_api_vector_matches_direct_build():
    """The endpoint's feature vector must equal one built directly from the
    same two states -- there is only one builder, and this proves it."""
    from nba.api.bundle import load_current
    from nba.api.teams import CODE_TO_NAME
    from nba.features.assemble import build_matchup_vector
    from nba.features.state import MatchupContext

    b = load_current()
    h_id = b.resolve(CODE_TO_NAME["bos"])
    a_id = b.resolve(CODE_TO_NAME["den"])
    home = state_from_dict(b.teams[h_id])
    away = state_from_dict(b.teams[a_id])
    gd = max(pd.Timestamp(home.as_of), pd.Timestamp(away.as_of))
    home = state_from_dict(b.teams[h_id], as_of=gd)
    away = state_from_dict(b.teams[a_id], as_of=gd)
    x = build_matchup_vector(MatchupContext(gd, home, away, "2"), b.spec)

    p_direct = float(b.model.predict_proba(x.reshape(1, -1))[0, 1])
    c = float(np.clip(p_direct, 1e-6, 1 - 1e-6))
    z = float(np.log(c / (1 - c)))
    p_direct = float(b.platt.predict_proba(np.array([[z]]))[0, 1])

    from api.app import app, get_bundle
    get_bundle()
    resp = app.test_client().post("/api/predict",
                                  json={"homeTeam": "bos", "awayTeam": "den"})
    p_api = resp.get_json()["probability"]["home"]
    assert p_api == pytest.approx(p_direct, abs=1e-4)


@pytest.mark.skipif(not ARTIFACTS_READY, reason="no trained artifact bundle")
def test_api_opponent_changes_the_answer():
    """THE D1 REGRESSION TEST at the HTTP layer.

    The old API returned byte-identical probabilities for five different
    opponents. Any recurrence fails here.
    """
    from api.app import app, get_bundle
    get_bundle()
    c = app.test_client()
    probs = []
    for away in ("lal", "gsw", "mia", "den", "sas"):
        r = c.post("/api/predict", json={"homeTeam": "bos", "awayTeam": away})
        assert r.status_code == 200, r.get_json()
        probs.append(r.get_json()["probability"]["home"])
    assert len(set(round(p, 6) for p in probs)) == len(probs), (
        f"opponent had no effect on the prediction: {probs}")


@pytest.mark.skipif(not ARTIFACTS_READY, reason="no trained artifact bundle")
def test_explanation_reconciles_with_headline():
    """Contributions must sum, through the link, to the reported probability."""
    from api.app import app, get_bundle
    get_bundle()
    r = app.test_client().post("/api/predict", json={"homeTeam": "bos", "awayTeam": "den"})
    d = r.get_json()
    e = d["explanation"]
    assert e["reconciles"] is True
    total = e["base_value_logodds"] + sum(g["logodds"] for g in e["groups"])
    assert total == pytest.approx(e["total_logodds"], abs=1e-3)
    assert 1 / (1 + np.exp(-e["total_logodds"])) == pytest.approx(
        d["probability"]["home"], abs=1e-3)


@pytest.mark.skipif(not ARTIFACTS_READY, reason="no trained artifact bundle")
def test_marking_a_player_out_moves_the_prediction():
    from api.app import app, get_bundle
    get_bundle()
    c = app.test_client()
    base = c.post("/api/predict", json={"homeTeam": "bos", "awayTeam": "den"}).get_json()
    away = [p for p in base["players"] if p["side"] == "away"]
    top = max(away, key=lambda p: p["contribution"])
    out = c.post("/api/predict", json={
        "homeTeam": "bos", "awayTeam": "den",
        "overrides": {"awayUnavailable": [top["person_id"]]}}).get_json()
    # Removing the away team's best player must help the home team.
    assert out["probability"]["home"] > base["probability"]["home"]
    assert out["rotation"]["away"]["talent"] < base["rotation"]["away"]["talent"]
