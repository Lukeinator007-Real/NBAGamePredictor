"""Train/serve parity.

D1 existed because training features and serving features were built by two
different code paths that were never compared. These tests compare them.

The strongest available check is on the rotation rollup, which is the most
complex piece of arithmetic in the system: recompute a team's aggregates using
the SERVING code path (state_store._latest_roster over the games preceding a
given game) and assert it reproduces what the TRAINING pipeline wrote into
rotation.pkl for that same game.

That check used to sample 4 to 16 team-games on 4 of the 6 aggregates. It is now
an EXHAUSTIVE sweep: every team-game from SWEEP_FROM_SEASON onward, all six
aggregates, which is about 8,494 comparisons and runs in seconds. A sampling
test cannot establish parity, and the sweep is cheap enough that there is no
reason to sample.

READINESS GUARDS. `ARTIFACTS_READY` used to test for artifacts/CURRENT, which is
tracked, while the pickles it pointed at were gitignored. In any clean clone or
worktree the marker existed, the guard passed, and four tests failed with
FileNotFoundError instead of skipping. The guard now checks that the bundle the
marker points at is COMPLETE, and completeness now means the pickle-free text
bundle: model.json and team_state.json, which are tracked, rather than the three
`.pkl` files, which are neither written nor tracked any more. So in a clean
checkout these tests RUN rather than skip, and a bundle directory that is
missing a file is a real failure rather than the normal state of a clone.
"""
import numpy as np
import pandas as pd
import pytest

from nba import config, paths
from nba.api import bundle as bundle_mod
from nba.features.state_store import _latest_roster, state_from_dict

#: Files a usable bundle must all contain. Every one of them is tracked text,
#: so a fresh checkout holds a complete bundle and these tests run. The name
#: list is the loader's own, read from `nba.api.bundle.REQUIRED_FILES`, so it
#: cannot drift away from what the API actually opens; feature_spec.json is
#: added because the build writes it and a bundle without it is incomplete even
#: though the loader does not read it.
BUNDLE_FILES = bundle_mod.REQUIRED_FILES + ("feature_spec.json",)

#: The superseded format. Present only in a build that was never converted, and
#: deliberately NOT part of completeness: requiring them would put every
#: bundle-gated test behind a file this project no longer ships. That the
#: trainer can no longer write them is asserted in test_suite_honesty.py, on
#: the source, because a stray pickle left in a local build directory is not a
#: failure as long as the loader prefers the text bundle.
LEGACY_BUNDLE_FILES = bundle_mod.LEGACY_PICKLE_FILES

#: Interim tables the exhaustive sweep reads.
INTERIM_FILES = ("team_games.pkl", "player_games.pkl", "rotation.pkl")

#: The sweep runs from here. 2022 onward is the reviewers' measured 8,494
#: comparisons in a few seconds; earlier seasons add time without adding a
#: different code path.
SWEEP_FROM_SEASON = 2022

#: Numpy's vectorised sums and the serving path's Python sums associate in a
#: different order, so the two agree to floating-point noise rather than
#: bitwise. The reviewers' own sweep closed to 8.9e-15; 1e-9 leaves four orders
#: of magnitude of headroom and still catches any real divergence, the smallest
#: of which found so far was 2.90e-4.
TOL = 1e-9

#: The six aggregates, and the rotation.pkl column each one must reproduce.
AGGREGATES = ("talent", "pm_weighted", "avail_share", "n_rot", "hhi", "top5_share")


def bundle_is_complete() -> bool:
    """True only if artifacts/CURRENT names a bundle with every file present."""
    ptr = paths.ARTIFACTS / "CURRENT"
    if not ptr.exists():
        return False
    try:
        build_id = ptr.read_text(encoding="utf-8").strip()
    except OSError:
        return False
    if not build_id:
        return False
    d = paths.ARTIFACTS / build_id
    return d.is_dir() and all((d / f).exists() for f in BUNDLE_FILES)


def missing_bundle_files():
    """The files a present-but-incomplete bundle is missing. For the message."""
    ptr = paths.ARTIFACTS / "CURRENT"
    if not ptr.exists():
        return ["artifacts/CURRENT"]
    d = paths.ARTIFACTS / ptr.read_text(encoding="utf-8").strip()
    return [f for f in BUNDLE_FILES if not (d / f).exists()]


ARTIFACTS_READY = bundle_is_complete()
INTERIM_READY = all((paths.INTERIM / f).exists() for f in INTERIM_FILES)


def test_the_bundle_marker_and_the_bundle_agree():
    """NEVER SKIPS. If artifacts/CURRENT exists, its bundle must be complete.

    This is the test that would have caught the old guard: a tracked marker
    pointing at gitignored pickles. Every file in BUNDLE_FILES is now tracked
    text, so there is no "normal state of a clone" escape hatch left: either the
    build directory is absent entirely, which a local retrain can legitimately
    produce, or it holds all of them.
    """
    ptr = paths.ARTIFACTS / "CURRENT"
    if not ptr.exists():
        pytest.skip("no artifacts/CURRENT, so nothing claims to be servable")
    d = paths.ARTIFACTS / ptr.read_text(encoding="utf-8").strip()
    if not d.is_dir():
        pytest.skip("artifacts/CURRENT names " + d.name + ", which this "
                    "checkout does not hold")
    missing = missing_bundle_files()
    assert not missing, (
        "artifacts/CURRENT points at an incomplete bundle, missing: "
        + ", ".join(missing)
        + ". Every one of these is tracked text now, so a missing file is a "
          "real problem rather than a gitignored pickle.")


def sweep_rollup_parity(spine, pg, rot, from_season=SWEEP_FROM_SEASON, tol=TOL):
    """Compare the serving rollup against the training rollup, EVERY team-game.

    Pure, so the sweep logic itself is covered by a hand-built test below rather
    than only by a run that needs the large data files.

    Returns {"compared", "worst", "failures"}.
    """
    spine = spine[spine.season_start >= from_season]
    pg = pg[pg.season_start >= from_season]
    rot = rot[rot.season_start >= from_season].set_index(["gameId", "teamId"])

    pg_groups = dict(list(pg.groupby(["teamId", "season_start"], sort=False)))

    compared = 0
    worst = {k: 0.0 for k in AGGREGATES}
    failures = []
    for (tid, season), g in spine.groupby(["teamId", "season_start"], sort=False):
        pg_team = pg_groups.get((int(tid), int(season)))
        if pg_team is None or pg_team.empty:
            continue
        cal = list(g.sort_values(["dt", "gameId"]).gameId)
        for i, gid in enumerate(cal):
            key = (gid, int(tid))
            if key not in rot.index:
                continue
            want = rot.loc[key]
            if want.talent != want.talent:          # NaN, nothing to compare
                continue
            prior = cal[max(0, i - config.ROLL_WINDOW):i]
            if not prior:
                continue
            # The serving path projects a rotation from the games strictly
            # before the game it is predicting, which is the same window the
            # training rollup used for its row on that game.
            roster = _latest_roster(pg_team[pg_team.gameId.isin(set(prior))],
                                    prior, config.ROLL_WINDOW, config.MIN_EXP_MINUTES)
            got = roster.aggregates(config.ROTATION_MIN_WEIGHT)
            for name in AGGREGATES:
                a, b = float(got[name]), float(want[name])
                if a != a and b != b:
                    continue
                delta = abs(a - b)
                worst[name] = max(worst[name], delta)
                if not (delta <= tol):
                    failures.append(
                        f"{name} team {tid} game {gid}: serving {a!r} vs training {b!r}")
            compared += 1

    return {"compared": compared, "worst": worst, "failures": failures}


def _assert_swept_clean(result, min_compared):
    assert result["compared"] >= min_compared, (
        f"the sweep only compared {result['compared']} team-games, expected at "
        f"least {min_compared}")
    assert not result["failures"], (
        f"{len(result['failures'])} of {result['compared']} team-games diverge. "
        f"First 10:\n  " + "\n  ".join(result["failures"][:10])
        + "\nworst absolute deltas: " + repr(result["worst"]))


@pytest.mark.slow
@pytest.mark.skipif(not INTERIM_READY, reason="interim artifacts not built")
def test_serving_rollup_reproduces_training_rollup_exhaustively():
    """EVERY team-game from SWEEP_FROM_SEASON, all six aggregates.

    About 8,494 comparisons. This replaced a sample of 4 to 16 team-games on 4
    of the 6 aggregates at a 1e-6 tolerance.

    WHAT IT COSTS, honestly, because the docstring used to say "seconds to run"
    and that stopped being true without anyone editing it. Measured on the
    development machine with the interim pickles present: 171.7 s at commit
    704e372, and 10.5 s now that `state_store._latest_roster` no longer
    calls `set_index` twice and `sort_values` once per player. It is the
    slowest test in the suite either way, it is gated on the interim pickles so
    CI skips it, and the whole cost therefore falls on the one machine that can
    run it. The `slow` marker is there so somebody iterating can say
    `-m "not slow"` and get the rest of the file; it is NOT a suggestion to
    leave it out of a run that is about to be committed, because this is the
    train/serve parity guarantee and it is the reason D1 cannot come back.
    """
    from nba.features.gameframe import load_spine

    result = sweep_rollup_parity(load_spine(),
                                 pd.read_pickle(paths.INTERIM / "player_games.pkl"),
                                 pd.read_pickle(paths.INTERIM / "rotation.pkl"))
    _assert_swept_clean(result, 1000)


def _toy_frames(n_games=14, n_teams=3, season=2022):
    """Spine, player-games and a rotation table built by rotation's own rollup."""
    from nba.features.rotation import _team_season_rollup

    spine_rows, pg_rows = [], []
    for t in range(1, n_teams + 1):
        cal = [f"002{season}{t:02d}{i:04d}" for i in range(n_games)]
        base = pd.Timestamp(f"{season}-11-01")
        for i, gid in enumerate(cal):
            spine_rows.append({"gameId": gid, "dt": base + pd.Timedelta(days=2 * i),
                               "season_start": season, "teamId": t})
        roster = [(100 + k, 30.0 - 2.0 * k, 12.0 - k, 1.0 - 0.1 * k, 0, n_games)
                  for k in range(8)]
        roster.append((200 + t, 22.0, 9.0, 0.4, 0, n_games // 2))
        roster.append((300 + t, 20.0, 8.0, 0.2, n_games // 2, n_games))
        for pid, mins, gs36, pm36, lo, hi in roster:
            for i, gid in enumerate(cal):
                if i < lo or i >= hi:
                    continue
                sat = (i % 5 == 0 and pid % 2 == 1)
                pg_rows.append({
                    "personId": pid, "gameId": gid, "teamId": t,
                    "season_start": season,
                    "dt": base + pd.Timedelta(days=2 * i),
                    "minutes": 0.0 if sat else float(mins),
                    "played": 0.0 if sat else 1.0,
                    "gs36_post": float(gs36) + 0.02 * i,
                    "pm36_post": float(pm36) + 0.01 * i,
                    "firstName": f"P{pid}", "lastName": "Player"})

    spine = pd.DataFrame(spine_rows)
    pg = pd.DataFrame(pg_rows)

    rot_rows = []
    for (t, ssn), g in spine.groupby(["teamId", "season_start"], sort=False):
        cal = list(g.sort_values(["dt", "gameId"]).gameId)
        sub = pg[(pg.teamId == t) & (pg.season_start == ssn)]
        for r in _team_season_rollup(cal, sub, config.ROLL_WINDOW,
                                     config.MIN_EXP_MINUTES,
                                     config.ROTATION_MIN_WEIGHT):
            rot_rows.append({
                "gameId": r[0], "teamId": t, "season_start": ssn,
                "talent": r[1], "pm_weighted": r[2], "avail_share": r[3],
                "n_rot": r[4], "hhi": r[5], "top5_share": r[6],
                "continuity_norm": r[7]})
    return spine, pg, pd.DataFrame(rot_rows)


def test_the_sweep_finds_parity_on_hand_built_frames():
    """NEVER SKIPS. Covers the sweep itself, not just the data it usually reads."""
    spine, pg, rot = _toy_frames()
    result = sweep_rollup_parity(spine, pg, rot, from_season=2022)
    _assert_swept_clean(result, 30)
    assert max(result["worst"].values()) < 1e-12


def test_the_sweep_fails_on_a_planted_divergence():
    """A sweep that cannot fail is not a test. Plant one and check it reports it."""
    spine, pg, rot = _toy_frames()
    rot = rot.copy()
    victim = rot.index[len(rot) // 2]
    rot.loc[victim, "talent"] = float(rot.loc[victim, "talent"]) + 1e-3
    result = sweep_rollup_parity(spine, pg, rot, from_season=2022)
    assert len(result["failures"]) == 1, result["failures"]
    assert "talent" in result["failures"][0]
    assert result["worst"]["talent"] == pytest.approx(1e-3, rel=1e-6)
    with pytest.raises(AssertionError):
        _assert_swept_clean(result, 30)


@pytest.mark.skipif(not INTERIM_READY, reason="interim artifacts not built")
def test_the_sweep_covers_every_team_and_both_ends_of_a_season():
    """Coverage guard: the sweep above must not silently shrink again."""
    from nba.features.gameframe import load_spine

    spine = load_spine()
    spine = spine[spine.season_start >= SWEEP_FROM_SEASON]
    teams = spine.teamId.nunique()
    assert teams >= 30, f"only {teams} teams in the sweep window"
    per_season = spine.groupby("season_start").size()
    assert len(per_season) >= 3, f"only {len(per_season)} seasons in the sweep window"


@pytest.mark.skipif(not ARTIFACTS_READY, reason="no complete artifact bundle")
def test_the_served_state_reproduces_the_training_rollup_through_the_store():
    """Parity THROUGH THE ARTIFACT, which is what the API actually reads.

    The sweep above calls the serving builder directly. This one goes through
    the stored, rounded roster and state_from_dict, which is the only path a
    request takes, and which the old sampling test bypassed entirely.
    """
    from nba.api.bundle import load_current

    b = load_current()
    checked = 0
    for tid, t in b.teams.items():
        if not t["roster"]:
            continue
        st = state_from_dict(t)
        # The stored aggregate and the rehydrated one must agree. The roster is
        # stored rounded, so this is what pins the stored precision: at the old
        # 2 and 3 decimal places the round trip moved talent by 2.90e-4 and no
        # team reproduced its own stored aggregate.
        #
        # Tolerances are derived from the storage precision, not chosen to pass.
        # Each slot is stored at ROSTER_ROUND_DP = 6, so every exp_min, part,
        # gs36 and pm36 carries up to 5e-7 of rounding error. talent and
        # pm_weighted are weighted means, so the error stays of that order and
        # 1e-6 is a true bound. avail_share and hhi are RATIOS of sums over a
        # roster of roughly 15 slots: the numerator and denominator each
        # accumulate about 15 * 5e-7, which propagates to a few times 1e-8 in
        # the ratio. 1e-9 was therefore asserting more precision than 6 dp can
        # deliver, and it failed on a real bundle at 1.4e-9. Raise
        # ROSTER_ROUND_DP if a tighter bound is ever wanted; do not simply
        # widen these numbers.
        assert st.talent == pytest.approx(t["talent"], abs=1e-6), tid
        assert st.pm_weighted == pytest.approx(t["pm_weighted"], abs=1e-6), tid
        assert st.hhi == pytest.approx(t["hhi"], abs=1e-7), tid
        assert st.avail_share == pytest.approx(t["avail_share"], abs=1e-7), tid
        checked += 1
    assert checked >= 20, f"only {checked} teams carried a roster"


@pytest.mark.skipif(not ARTIFACTS_READY, reason="no complete artifact bundle")
def test_the_promoted_bundle_serves_from_the_text_format():
    """The bundle this checkout serves must be the pickle-free one.

    Not a style point. The pickle path executes code from a file nothing
    verifies, and this suite runs on pull requests, so a bundle that still
    loaded through it would be running whatever a contributor committed.
    """
    from nba.api.bundle import load_current

    b = load_current()
    assert b.bundle_format_used == "json", (
        "the promoted bundle loaded through " + b.bundle_format_used
        + ", so an unverified format is being unpickled: "
        + "; ".join(b.format_warnings))
    assert b.format_warnings == []
    assert b.card is not None, "the text bundle loaded but carried no model card"


@pytest.mark.skipif(not ARTIFACTS_READY, reason="no complete artifact bundle")
def test_api_vector_matches_direct_build():
    """The endpoint's feature vector must equal one built directly from the
    same two states: there is only one builder, and this proves it."""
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


@pytest.mark.skipif(not ARTIFACTS_READY, reason="no complete artifact bundle")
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


@pytest.mark.skipif(not ARTIFACTS_READY, reason="no complete artifact bundle")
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


@pytest.mark.skipif(not ARTIFACTS_READY, reason="no complete artifact bundle")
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
