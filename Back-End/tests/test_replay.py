"""Tests for the serve-path replay harness: nba/replay/

What is pinned here, in the order the harness depends on it:

* THE LEAK GUARD. A frame carrying a post cutoff row is refused, and the
  refusal names the offending row. A reconstruction that reads forward is
  caught by the empirical proof rather than reported as a small gap. A rebuild
  that deliberately peeks past the cutoff makes the proof fail, so the proof is
  shown to be capable of failing rather than merely observed to pass.

* THE ZERO GAP. For a game whose state the training path also produced, the
  serving reconstruction and the training replay give the same probability to
  float tolerance. This is the invariant the whole fix programme exists to
  maintain, and it is asserted end to end: synthetic spine and player index in,
  real `build_training_frame`, real `serving_state_from_frames`, real bundle
  format round trip, real `build_matchup_vector`, one probability out of each
  path.

* A PLANTED DIVERGENCE IS DETECTED AND ATTRIBUTED TO THE RIGHT FEATURE. Two of
  them, both defects this project shipped: the rest placeholder (which must
  show up on the rest features) and the 2 decimal place roster (which must show
  up on talent). A harness that cannot name the culprit is a harness that
  reports a number nobody can act on.

* THE SAMPLING. Proportional allocation sums to the requested size, never
  over-draws a cell, is deterministic in the seed, spreads over seasons and
  months, and fingerprints its draw. The exclusions are counted rather than
  silent.

* THE ARITHMETIC. The attribution is exact, the paired error is the error on
  the difference, and the detectability block says what the sample cannot see.

The synthetic fixtures are built so the expected answers are known, and they
are written to a temporary interim directory so the REAL loaders run against
them. Nothing here touches the large data files; the one test that reads the
shipped bundle skips when it is absent.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from nba import bundle_format, config, paths
from nba.features import rest as rest_mod, state_store, team_form as form_mod
from nba.features.elo import compute_elo
from nba.features.gameframe import to_game_frame
from nba.features.rotation import build_rotation
from nba.features.spec import default_spec
from nba.replay import compare, defects, harness, leakguard, reconstruct, sampling
from nba.replay.leakguard import LeakGuardError
from nba.replay.reconstruct import ReplayUnavailable

BACKEND = Path(__file__).resolve().parent.parent
SPEC = default_spec()


# --------------------------------------------------------------------------
# Synthetic league, small enough to reason about and shaped like the real one.
# --------------------------------------------------------------------------

#: Four teams, a double round robin repeated so every team has a long enough
#: calendar for the 5 game rotation windows and the 10 game rolling mean.
N_TEAMS = 4
SEASON = 2023
ROUNDS = 12


def _schedule(seed=3):
    """One game per day, home and away alternating, four teams, one season."""
    rng = np.random.default_rng(seed)
    pairs = [(h, a) for h in range(N_TEAMS) for a in range(N_TEAMS) if h != a]
    rows = []
    day = pd.Timestamp("2023-10-24")
    gnum = 0
    for _ in range(ROUNDS):
        for h, a in pairs:
            # A 1 or 2 day step, so rest_c and b2b actually vary and the rest
            # features are not accidentally constant.
            day = day + pd.Timedelta(days=int(rng.integers(1, 3)))
            gnum += 1
            rows.append({"gameId": f"002{SEASON % 100:02d}{gnum:05d}",
                         "dt": day + pd.Timedelta(hours=19),
                         "h": h, "a": a,
                         "h_score": float(100 + rng.integers(-12, 13)),
                         "a_score": float(100 + rng.integers(-12, 13))})
    return pd.DataFrame(rows)


def _spine(sched):
    """The team game spine, with every column the real transforms read."""
    rows = []
    for r in sched.itertuples():
        for side, (tid, opp, own, other) in enumerate(
                ((r.h, r.a, r.h_score, r.a_score),
                 (r.a, r.h, r.a_score, r.h_score))):
            rows.append({
                "gameId": r.gameId, "dt": r.dt, "season_start": SEASON,
                "game_class": config.CLASS_REGULAR,
                "teamId": 1610612737 + tid,
                "teamCity": f"City{tid}", "teamName": f"Team{tid}",
                "opponentTeamId": 1610612737 + opp,
                "home": 1 if side == 0 else 0,
                "win": int(own > other),
                "teamScore": own, "opponentScore": other,
                "arenaId": 10000 + tid, "attendance": 18000.0,
                "point_diff": own - other,
                "poss": 100.0, "pace": 100.0,
                "ortg": own, "drtg": other, "net_rtg": own - other,
                "eFG": 0.52, "TOVpct": 0.13, "ORBpct": 0.26, "FTr": 0.24,
            })
    return (pd.DataFrame(rows).sort_values(["dt", "gameId", "teamId"])
            .reset_index(drop=True))


def _player_games(spine, seed=5, per_team=9):
    """Player game rows, with ratings that differ between players and drift.

    Ratings drift game to game so that the strictly prior rollup and the
    serving re-aggregation are testing something: a constant rating would make
    every vintage look identical and the zero gap test would pass for the wrong
    reason.
    """
    rng = np.random.default_rng(seed)
    rows = []
    for tid, g in spine.groupby("teamId", sort=True):
        g = g.sort_values(["dt", "gameId"])
        base = rng.uniform(7.0, 17.0, size=per_team)
        pm_base = rng.uniform(-5.0, 6.0, size=per_team)
        minutes = np.linspace(34.0, 9.0, per_team)
        for k, row in enumerate(g.itertuples()):
            for j in range(per_team):
                # A real absence pattern, so avail_share and participation are
                # not degenerate.
                out = (j >= per_team - 2) and ((k + j) % 5 == 0)
                played = 0.0 if out else 1.0
                rows.append({
                    "personId": int(tid) * 100 + j,
                    "gameId": row.gameId, "dt": row.dt,
                    "season_start": SEASON,
                    "game_class": config.CLASS_REGULAR,
                    "teamId": int(tid),
                    "firstName": f"P{j}", "lastName": f"T{int(tid) % 100}",
                    "minutes": 0.0 if out else float(minutes[j]),
                    "played": played,
                    "gs": 0.0, "cum_min": 500.0 + 20.0 * k,
                    "career_games": 50 + k, "gs36": base[j], "pm36": pm_base[j],
                    "gs36_post": float(base[j] + 0.01 * k),
                    "pm36_post": float(pm_base[j] + 0.005 * k),
                })
    return (pd.DataFrame(rows).sort_values(["dt", "gameId", "teamId"])
            .reset_index(drop=True))


@pytest.fixture(scope="module")
def synthetic():
    """The source frames, plus the game schedule they were built from."""
    sched = _schedule()
    spine = _spine(sched)
    pg = _player_games(spine)
    return {"sched": sched, "spine": spine, "pg": pg,
            "frames": reconstruct.Frames(spine=spine, pg=pg)}


@pytest.fixture(scope="module")
def interim(tmp_path_factory, synthetic):
    """A temporary interim directory holding every pickle the real loaders read.

    Written so the REAL `build_training_frame`, `build_rotation`,
    `compute_rest`, `compute_form` and `compute_elo` run against the synthetic
    league. Nothing is written inside `Back-End/data`.
    """
    root = tmp_path_factory.mktemp("interim")
    spine, pg = synthetic["spine"], synthetic["pg"]
    spine.to_pickle(root / "team_games.pkl")
    pg.to_pickle(root / "player_games.pkl")
    with reconstruct.redirect_interim(root):
        rest_mod.compute_rest(spine).to_pickle(root / "rest.pkl")
        form_mod.compute_form(spine).to_pickle(root / "team_form.pkl")
        build_rotation(verbose=False).to_pickle(root / "rotation.pkl")
        elo, state = compute_elo(to_game_frame(spine))
        elo.to_pickle(root / "elo.pkl")
        (root / "elo_state.json").write_text(json.dumps(state), encoding="utf-8")
    return root


@pytest.fixture(scope="module")
def card(interim, synthetic):
    """A model card over the live spec, with coefficients that are all non zero.

    Built directly rather than fitted: the harness is being tested, not the
    model, and a hand built card makes the attribution arithmetic checkable by
    hand. Scales come from the synthetic training matrix so the standardisation
    is real.
    """
    from nba.features import assemble
    with reconstruct.redirect_interim(interim):
        frame = assemble.build_training_frame()
    X, keep = assemble.matrix_from_frame(frame, SPEC)
    X = X[keep]
    names = list(SPEC.names)
    mean = {n: float(np.nanmean(X[:, i])) for i, n in enumerate(names)}
    scale = {}
    for i, n in enumerate(names):
        sd = float(np.nanstd(X[:, i]))
        scale[n] = sd if sd > 1e-9 else 1.0
    coef = {n: float(0.35 - 0.06 * i) for i, n in enumerate(names)}
    return bundle_format.LinearModelCard(
        feature_names=tuple(names), coefficients=coef, intercept=0.22,
        scaler_mean=mean, scaler_scale=scale, platt_a=0.94, platt_b=0.03,
        build_id="synthetic", model_name="synthetic-logistic")


def _late_game(synthetic, which=-6):
    """A game late enough in the season for every window to be full."""
    sched = synthetic["sched"].sort_values("dt").reset_index(drop=True)
    row = sched.iloc[which]
    # row["dt"], never row.dt: on a Series the latter resolves to the datetime
    # accessor rather than to the column.
    return {"gameId": row["gameId"], "dt": row["dt"],
            "h_teamId": 1610612737 + int(row["h"]),
            "a_teamId": 1610612737 + int(row["a"])}


# ==========================================================================
# 1. The leak guard
# ==========================================================================

def test_assert_strictly_prior_accepts_a_clean_frame(synthetic):
    cutoff = pd.Timestamp("2023-12-01")
    clean = synthetic["spine"].loc[synthetic["spine"].dt < cutoff]
    checked = leakguard.assert_strictly_prior("spine", clean, cutoff)
    assert checked == len(clean) > 0


def test_assert_strictly_prior_refuses_a_post_cutoff_row(synthetic):
    cutoff = pd.Timestamp("2023-12-01")
    dirty = synthetic["spine"]            # the whole history, uncut
    with pytest.raises(LeakGuardError) as err:
        leakguard.assert_strictly_prior("the spine", dirty, cutoff)
    message = str(err.value)
    assert "the spine" in message
    assert "at or after the cutoff" in message
    # The refusal must NAME an offender, so a failure is diagnosable.
    assert "2023-12" in message or "gameId" in message


def test_the_cutoff_is_exclusive_at_the_boundary(synthetic):
    """A row exactly at the cutoff fails: it has not been played yet."""
    spine = synthetic["spine"]
    cutoff = pd.Timestamp(spine.dt.iloc[10])
    at_boundary = spine.iloc[[10]]
    with pytest.raises(LeakGuardError):
        leakguard.assert_strictly_prior("spine", at_boundary, cutoff)


def test_a_frame_with_a_missing_date_is_refused(synthetic):
    """An unknown date cannot be shown to precede the cutoff, so it is refused."""
    spine = synthetic["spine"].head(5).copy()
    spine.loc[spine.index[2], "dt"] = pd.NaT
    with pytest.raises(LeakGuardError) as err:
        leakguard.assert_strictly_prior("spine", spine, pd.Timestamp("2030-01-01"))
    assert "no dt" in str(err.value)


def test_reconstruction_passes_the_leak_proof(synthetic):
    """The real proof: mutilate the future, rebuild, require the same bytes."""
    game = _late_game(synthetic)
    as_of = reconstruct.cutoff_for(game["dt"])
    sides = (game["h_teamId"], game["a_teamId"])

    def rebuild(fr):
        return reconstruct.snapshot_fingerprint(
            reconstruct.reconstruct_snapshot(fr, as_of, sides))

    proof = leakguard.prove_no_future_dependence(
        rebuild, synthetic["frames"], as_of, trials=2, seed=1)
    assert proof["proved"] is True
    assert {t["kind"] for t in proof["trials"]} == {"dropped", "scrambled"}
    assert all(t["identical"] for t in proof["trials"])
    # The proof must not be vacuous: there has to BE a future to perturb.
    assert proof["perturbed_spine_rows"] > 0
    assert proof["perturbed_player_rows"] > 0


def test_the_leak_proof_can_fail(synthetic):
    """A rebuild that peeks past the cutoff must be caught, not tolerated.

    Without this, a passing proof means nothing: it could be a proof that
    always passes. The peeking rebuild reads a single post cutoff score, which
    is the smallest possible version of the mistake the guard exists to catch.
    """
    game = _late_game(synthetic)
    as_of = reconstruct.cutoff_for(game["dt"])

    def peeking_rebuild(fr):
        future = fr.spine.loc[fr.spine.dt >= as_of]
        return float(future.teamScore.sum()) if len(future) else 0.0

    with pytest.raises(LeakGuardError) as err:
        leakguard.prove_no_future_dependence(
            peeking_rebuild, synthetic["frames"], as_of, trials=1, seed=1)
    assert "reads data from after the cutoff" in str(err.value)
    assert "do not publish the number" in str(err.value)


def test_scramble_leaves_the_past_untouched(synthetic):
    """The perturbation must change the future and ONLY the future."""
    spine = synthetic["spine"]
    cutoff = pd.Timestamp("2023-12-01")
    rng = np.random.default_rng(0)
    scrambled = leakguard.scramble_after(spine, cutoff, rng)
    before = spine.dt < cutoff
    pd.testing.assert_frame_equal(
        spine.loc[before, ["teamScore", "net_rtg", "point_diff"]],
        scrambled.loc[before, ["teamScore", "net_rtg", "point_diff"]],
        check_dtype=False)
    assert not np.allclose(spine.loc[~before, "teamScore"].to_numpy(),
                           scrambled.loc[~before, "teamScore"].to_numpy())
    # Identity columns survive, or the rerun would fail for the wrong reason.
    pd.testing.assert_series_equal(spine.gameId, scrambled.gameId)
    pd.testing.assert_series_equal(spine.dt, scrambled.dt)


def test_drop_games_after_keeps_both_sides_of_every_game(synthetic):
    """Dropping by timestamp keeps the home/away merge one to one."""
    cutoff = pd.Timestamp("2023-12-01")
    kept = leakguard.drop_games_after(synthetic["spine"], cutoff)
    per_game = kept.groupby("gameId").home.agg(["sum", "size"])
    assert (per_game["size"] == 2).all()
    assert (per_game["sum"] == 1).all()
    assert len(to_game_frame(kept)) == len(per_game)


def test_the_elo_input_is_cut_too(synthetic, monkeypatch):
    """Elo is the argument a leak would hide in, so it gets the same assertion.

    `data/interim/elo_state.json` holds END OF HISTORY ratings. Serving those
    for a historical game is a lookahead of however many seasons stand between,
    so the reconstruction must never read it. Asserted by making a read fail.
    """
    called = []
    monkeypatch.setattr(state_store, "ELO_STATE",
                        Path("this-path-must-never-be-read.json"))
    real = compute_elo

    def watched(games, *a, **kw):
        called.append(pd.Timestamp(games.dt.max()))
        return real(games, *a, **kw)

    monkeypatch.setattr("nba.replay.reconstruct.elo_mod.compute_elo", watched)
    game = _late_game(synthetic)
    as_of = reconstruct.cutoff_for(game["dt"])
    reconstruct.reconstruct_snapshot(
        synthetic["frames"], as_of, (game["h_teamId"], game["a_teamId"]))
    assert called, "the reconstruction must recompute Elo, not read a stored state"
    assert all(ts < as_of for ts in called)


# ==========================================================================
# 2. The zero gap
# ==========================================================================

def _replay_one(synthetic, interim, card, game):
    """One game through both paths. Returns (p_serve, p_train, x_serve, x_train)."""
    x_serve, _snap, _served, _h, _a = reconstruct.replay_serving_vector(
        synthetic["frames"], game["dt"], game["h_teamId"], game["a_teamId"],
        spec=SPEC, build_id=card.build_id)
    frame, X_train, keep = reconstruct.training_vectors(
        [game["gameId"]], spec=SPEC, interim=interim)
    assert len(frame) == 1 and bool(keep[0])
    return (float(card.predict_proba(x_serve)[0]),
            float(card.predict_proba(X_train[0])[0]),
            x_serve, X_train[0])


def test_the_gap_is_zero_for_a_game_the_training_path_also_produced(
        synthetic, interim, card):
    """The invariant. Serving and training must agree to float tolerance.

    Not a tautology: the two paths share only the pure feature builder. The
    serving side rebuilds season to date form and the rotation rollup through
    the next game sentinel, rounds the roster into the bundle, goes through
    strict JSON and a checksum, rehydrates with `state_from_dict` and derives
    rest from the tipoff. The training side reads `team_form.pkl`,
    `rotation.pkl`, `rest.pkl` and `elo.pkl` and joins them. Agreement here is
    a measured property of those two paths, which is exactly what every defect
    in this round broke.
    """
    game = _late_game(synthetic)
    p_serve, p_train, x_serve, x_train = _replay_one(
        synthetic, interim, card, game)
    np.testing.assert_allclose(x_serve, x_train, rtol=0, atol=1e-6)
    assert abs(p_serve - p_train) < 1e-7


@pytest.mark.parametrize("which", [-4, -6, -9, -14, -21])
def test_the_gap_is_zero_across_several_games(synthetic, interim, card, which):
    game = _late_game(synthetic, which)
    p_serve, p_train, x_serve, x_train = _replay_one(
        synthetic, interim, card, game)
    np.testing.assert_allclose(x_serve, x_train, rtol=0, atol=1e-6)
    assert abs(p_serve - p_train) < 1e-7


def test_rest_is_derived_rather_than_assumed(synthetic, interim, card):
    """The F1 contract, on the replay path: rest must be measured, not invented."""
    game = _late_game(synthetic)
    _x, _snap, _served, home, away = reconstruct.replay_serving_vector(
        synthetic["frames"], game["dt"], game["h_teamId"], game["a_teamId"],
        spec=SPEC, build_id=card.build_id)
    assert home.display[state_store.SCHEDULE_KNOWN_KEY] is True
    assert away.display[state_store.SCHEDULE_KNOWN_KEY] is True
    assert home.display["rest_days"] is not None


def test_the_state_round_trips_through_the_checksummed_bundle(synthetic):
    """The replayed state must be a valid bundle document, not a lookalike.

    The 2 decimal place roster defect lived exactly at this boundary, so the
    harness scores a state that has really been through the format.
    """
    game = _late_game(synthetic)
    as_of = reconstruct.cutoff_for(game["dt"])
    sides = (game["h_teamId"], game["a_teamId"])
    snapshot = reconstruct.reconstruct_snapshot(synthetic["frames"], as_of, sides)
    served = reconstruct.through_bundle_format(snapshot, build_id="t")
    assert set(served["teams"]) == set(sides)
    for tid in sides:
        assert served["teams"][tid]["roster"], "the replayed roster must survive"
    # A tampered payload must not pass the checksum the harness relies on.
    payload = bundle_format.serving_state_to_payload(snapshot)
    doc = bundle_format.build_envelope(bundle_format.KIND_STATE, payload)
    doc["payload"]["teams"][0]["elo"] = 9999.0
    with pytest.raises(bundle_format.BundleFormatError):
        bundle_format.open_envelope(doc, bundle_format.KIND_STATE)


def test_a_team_with_no_history_is_skipped_not_invented(synthetic):
    """An unreplayable game raises with a reason rather than serving a guess."""
    game = _late_game(synthetic)
    first_day = reconstruct.cutoff_for(synthetic["spine"].dt.min())
    with pytest.raises(ReplayUnavailable) as err:
        reconstruct.reconstruct_snapshot(
            synthetic["frames"], first_day,
            (game["h_teamId"], game["a_teamId"]))
    assert "no games" in str(err.value)


# ==========================================================================
# 3. A planted divergence is detected and attributed to the right feature
# ==========================================================================

def test_planted_rest_placeholder_is_detected_and_blamed_on_rest(
        synthetic, interim, card):
    """Defect F1, reinjected. The gap must appear ON THE REST FEATURES.

    Detection alone is not enough: a harness that reports a gap without naming
    the feature leaves a reader to bisect the serving path by hand, which is how
    these defects survived in the first place.
    """
    game = _late_game(synthetic)
    _ps, p_train, _xs, x_train = _replay_one(synthetic, interim, card, game)
    with defects.plant("rest_placeholder"):
        x_bad, _snap, _served, home, _away = reconstruct.replay_serving_vector(
            synthetic["frames"], game["dt"], game["h_teamId"],
            game["a_teamId"], spec=SPEC, build_id=card.build_id)
    p_bad = float(card.predict_proba(x_bad)[0])

    assert home.display[state_store.SCHEDULE_KNOWN_KEY] is False
    assert abs(p_bad - p_train) > 1e-4, "the harness failed to see the defect"

    terms = compare.logodds_divergence(card, x_bad, x_train)
    blamed = max((n for n in SPEC.names), key=lambda n: abs(terms[n]))
    assert blamed in ("D_rest", "D_b2b"), (
        f"the divergence was blamed on {blamed}, but the planted defect is in "
        f"rest and b2b")
    # The features the defect did not touch must carry a negligible SHARE of
    # the divergence. Not exactly zero: the roster is stored at 6 decimal
    # places, so D_talent and D_pm carry a few parts in 1e9 on every game, and
    # asserting an exact zero here would be asserting something false.
    for untouched in ("D_elo", "D_talent", "D_std_net"):
        assert abs(terms[untouched]) < 1e-4 * abs(terms[blamed])
        assert abs(terms[untouched]) < 1e-7


def test_planted_roster_rounding_is_detected_and_blamed_on_talent(
        synthetic, interim, card):
    """The 2 decimal place roster, reinjected. It must land on D_talent."""
    game = _late_game(synthetic)
    _ps, p_train, _xs, x_train = _replay_one(synthetic, interim, card, game)
    with defects.plant("roster_two_decimal_places"):
        x_bad, _snap, _served, _h, _a = reconstruct.replay_serving_vector(
            synthetic["frames"], game["dt"], game["h_teamId"],
            game["a_teamId"], spec=SPEC, build_id=card.build_id)
    p_bad = float(card.predict_proba(x_bad)[0])
    assert abs(p_bad - p_train) > 1e-9

    terms = compare.logodds_divergence(card, x_bad, x_train)
    movers = {n for n in SPEC.names if abs(terms[n]) > 1e-12}
    assert movers <= {"D_talent", "D_pm", "D_avail", "D_n_rot", "D_hhi"}, (
        f"rounding the roster moved {movers}, which includes a feature the "
        f"roster does not feed")
    assert "D_talent" in movers
    # Rest, Elo and form do not come from the roster and must be untouched.
    for untouched in ("D_elo", "D_rest", "D_b2b", "D_std_net"):
        assert abs(terms[untouched]) < 1e-12


def test_planting_is_reversible(synthetic, interim, card):
    """A planted defect must not survive the block, or a later run is poisoned."""
    assert reconstruct.DERIVE_REST_FROM_TIPOFF is True
    assert state_store.ROSTER_ROUND_DP == 6
    with defects.plant("rest_placeholder"):
        assert reconstruct.DERIVE_REST_FROM_TIPOFF is False
    assert reconstruct.DERIVE_REST_FROM_TIPOFF is True
    with defects.plant("roster_two_decimal_places"):
        assert state_store.ROSTER_ROUND_DP == 2
    assert state_store.ROSTER_ROUND_DP == 6


def test_an_unknown_planted_defect_is_refused():
    """A typo must not quietly produce a clean looking run."""
    with pytest.raises(ValueError) as err:
        with defects.plant("no_such_defect"):
            pass
    assert "rest_placeholder" in str(err.value)
    with defects.plant(None):
        pass


def test_every_listed_defect_can_be_planted_and_describes_itself():
    for name in defects.DEFECTS:
        block = defects.describe(name)
        assert block["name"] == name
        assert block["expected_dominant_feature"] in SPEC.names
        assert block["measured_when_shipped"]
        with defects.plant(name):
            pass


# ==========================================================================
# 4. The attribution arithmetic
# ==========================================================================

def test_the_attribution_is_exact_and_sums_to_the_whole_divergence(card):
    """No residual: the decomposition is the model's own algebra, not a proxy."""
    rng = np.random.default_rng(4)
    n = len(SPEC.names)
    xs = rng.normal(size=n)
    xt = rng.normal(size=n)
    terms = compare.logodds_divergence(card, xs, xt)
    recomputed = sum(terms[nm] for nm in SPEC.names)
    assert recomputed == pytest.approx(terms["__total__"], rel=0, abs=1e-12)
    # And it must equal the difference of the card's own decision function.
    direct = float(card.decision_function(xs.reshape(1, -1))[0]
                   - card.decision_function(xt.reshape(1, -1))[0])
    assert terms["__total__"] == pytest.approx(direct, rel=0, abs=1e-10)


def test_identical_vectors_attribute_nothing(card):
    x = np.linspace(-1, 1, len(SPEC.names))
    terms = compare.logodds_divergence(card, x, x)
    assert terms["__total__"] == 0.0
    attribution = compare.attribute(card, [terms], [{n: 0.0 for n in SPEC.names}])
    assert attribution["dominant_feature"] is None
    assert attribution["total_abs_logodds"] == 0.0
    assert all(r["top_contributor_games"] == 0
               for r in attribution["by_feature"])


def test_attribution_names_the_single_moved_feature(card):
    """One feature moved; the diagnosis must be that feature and nothing else."""
    base = np.zeros(len(SPEC.names))
    moved = base.copy()
    j = list(SPEC.names).index("D_std_net")
    moved[j] = 3.0
    terms = compare.logodds_divergence(card, moved, base)
    dx = {n: float(moved[i] - base[i]) for i, n in enumerate(SPEC.names)}
    attribution = compare.attribute(card, [terms] * 5, [dx] * 5)
    assert attribution["dominant_feature"] == "D_std_net"
    assert attribution["dominant_share_of_abs_logodds"] == pytest.approx(1.0)
    assert attribution["most_often_largest"] == "D_std_net"
    shares = sum(r["share_of_abs_logodds"] for r in attribution["by_feature"])
    assert shares == pytest.approx(1.0)


def test_a_nonfinite_feature_is_counted_not_treated_as_agreement(card):
    xs = np.zeros(len(SPEC.names))
    xt = np.zeros(len(SPEC.names))
    xs[0] = float("nan")
    terms = compare.logodds_divergence(card, xs, xt)
    assert math.isnan(terms[SPEC.names[0]])
    attribution = compare.attribute(card, [terms],
                                    [{n: 0.0 for n in SPEC.names}])
    row = next(r for r in attribution["by_feature"] if r["name"] == SPEC.names[0])
    assert row["nonfinite_games"] == 1


# ==========================================================================
# 5. The sampling
# ==========================================================================

def test_allocation_sums_to_the_request_and_never_overdraws():
    for sizes, want in (([10, 10, 10], 7), ([1, 1, 50], 10),
                        ([3], 3), ([5, 0, 5], 8), ([2, 2], 100)):
        got = sampling._allocate(sizes, want)
        assert sum(got) == min(want, sum(sizes))
        assert all(0 <= g <= s for g, s in zip(got, sizes))


def test_the_sample_is_deterministic_in_the_seed(synthetic):
    candidates, _ = sampling.eligible_games(synthetic["spine"], seasons=[SEASON],
                                            min_games_played=8)
    a, _ = sampling.stratified_sample(candidates, 12, seed=1)
    b, _ = sampling.stratified_sample(candidates, 12, seed=1)
    c, _ = sampling.stratified_sample(candidates, 12, seed=2)
    assert list(a.gameId) == list(b.gameId)
    assert list(a.gameId) != list(c.gameId)
    assert (sampling.sample_fingerprint(a.gameId, 1)
            == sampling.sample_fingerprint(b.gameId, 1))
    assert (sampling.sample_fingerprint(a.gameId, 1)
            != sampling.sample_fingerprint(a.gameId, 2))


def test_the_sample_spreads_over_the_strata(synthetic):
    """The reason to stratify: a draw must not pile into one month."""
    candidates, _ = sampling.eligible_games(synthetic["spine"], seasons=[SEASON],
                                            min_games_played=8)
    drawn, strata = sampling.stratified_sample(candidates, 20, seed=3)
    assert len(drawn) == 20
    assert sum(s["drawn"] for s in strata) == 20
    assert all(s["drawn"] <= s["population"] for s in strata)
    populated = [s for s in strata if s["population"] > 0]
    assert len({s["month"] for s in populated if s["drawn"]}) >= 2
    assert set(drawn.gameId) <= set(candidates.gameId)


def test_asking_for_more_than_exists_returns_everything(synthetic):
    candidates, _ = sampling.eligible_games(synthetic["spine"], seasons=[SEASON],
                                            min_games_played=8)
    drawn, _ = sampling.stratified_sample(candidates, 10 ** 6, seed=1)
    assert len(drawn) == len(candidates)


def test_exclusions_are_counted_and_named(synthetic):
    """Every narrowing of the population is reported rather than applied silently."""
    candidates, excluded = sampling.eligible_games(
        synthetic["spine"], seasons=[SEASON], min_games_played=15)
    assert excluded["too_few_games_played"] > 0
    assert excluded["two_games_same_day"] == 0
    assert set(excluded) <= set(sampling.EXCLUSION_REASONS)
    assert (candidates.h_games_played >= 15).all()
    assert (candidates.a_games_played >= 15).all()


def test_playoff_games_are_excluded_by_default(synthetic):
    spine = synthetic["spine"].copy()
    late = spine.dt > spine.dt.quantile(0.9)
    spine.loc[late, "game_class"] = config.CLASS_PLAYOFF
    kept, excluded = sampling.eligible_games(spine, seasons=[SEASON],
                                             min_games_played=8)
    assert excluded["not_regular_season"] == int(late.sum()) // 2
    assert (kept.game_class == config.CLASS_REGULAR).all()
    both, _ = sampling.eligible_games(spine, seasons=[SEASON],
                                      min_games_played=8, regular_only=False)
    assert len(both) > len(kept)


def test_an_empty_population_samples_to_nothing(synthetic):
    candidates, _ = sampling.eligible_games(synthetic["spine"], seasons=[1999])
    assert candidates.empty
    drawn, strata = sampling.stratified_sample(candidates, 10, seed=1)
    assert len(drawn) == 0 and strata == []


# ==========================================================================
# 6. The statistics
# ==========================================================================

def test_the_paired_error_is_the_error_on_the_difference():
    """Two noisy levels with a tiny constant offset: the pair must see it.

    This is why the headline is paired. The two levels here have a standard
    deviation of about 1.0 and differ by exactly 0.003, which no unpaired
    comparison at n=200 could resolve.
    """
    rng = np.random.default_rng(11)
    level = rng.normal(0.62, 1.0, size=200)
    diffs = (level + 0.003) - level
    out = compare.paired_difference(diffs, population=4000)
    assert out["mean"] == pytest.approx(0.003)
    assert out["se"] == pytest.approx(0.0, abs=1e-12)
    assert out["se_fpc"] <= out["se"] + 1e-18
    assert out["ci95"][0] == pytest.approx(0.003, abs=1e-12)
    assert out["ci95"][1] == pytest.approx(0.003, abs=1e-12)


def test_a_single_game_reports_no_error_rather_than_zero():
    out = compare.paired_difference([0.01])
    assert out["n"] == 1 and out["se"] is None and out["ci95"] is None
    assert "no sampling error is estimable" in out["note"]


def test_the_finite_population_correction_only_tightens():
    rng = np.random.default_rng(2)
    diffs = rng.normal(0.002, 0.05, size=50)
    small = compare.paired_difference(diffs, population=60)
    big = compare.paired_difference(diffs, population=100000)
    assert small["se_fpc"] < big["se_fpc"] < big["se"] * 1.000001


def test_detectability_states_what_the_sample_cannot_see():
    rng = np.random.default_rng(7)
    diffs = rng.normal(0.0, 0.08, size=120)
    out = compare.detectability(diffs, np.abs(diffs))
    ll = out["logloss"]
    assert ll["min_detectable_gap_95"] > 0
    # The required n must scale as the inverse square of the target gap.
    needed = ll["sample_needed_for"]
    assert needed["0.0010"] > needed["0.0030"] > 1
    ratio = needed["0.0010"] / needed["0.0030"]
    assert 8.0 < ratio < 10.0
    assert "probability_mean_abs" in out


def test_logloss_matches_the_textbook_value():
    assert compare.logloss_terms([0.5], [1])[0] == pytest.approx(math.log(2))
    assert compare.logloss_terms([0.25], [0])[0] == pytest.approx(
        -math.log(0.75))


def test_summarize_reports_the_shape_not_only_the_mean():
    records = [
        {"y": 1, "p_serve": 0.60, "p_train": 0.60, "ll_serve": 0.5,
         "ll_train": 0.5},
        {"y": 0, "p_serve": 0.30, "p_train": 0.20, "ll_serve": 0.36,
         "ll_train": 0.22},
        {"y": 1, "p_serve": 0.70, "p_train": 0.80, "ll_serve": 0.36,
         "ll_train": 0.22},
    ]
    out = compare.summarize(records, population=100, seed=0)
    pg = out["probability_gap_distribution"]
    # A signed mean of zero that hides two tenth point divergences is exactly
    # the failure mode a mean-only report has.
    assert pg["mean_signed"] == pytest.approx(0.0)
    assert pg["mean_abs"] == pytest.approx(0.2 / 3)
    assert pg["max_abs"] == pytest.approx(0.1)
    assert pg["games_over_0_05"] == 2
    assert out["headline"]["n"] == 3


def test_worst_offenders_rank_on_the_probability_divergence():
    records = [{"game_id": str(i), "p_serve": 0.5 + 0.01 * i, "p_train": 0.5,
                "y": 1, "ll_serve": 0.1, "ll_train": 0.1} for i in range(6)]
    worst = compare.worst_offenders(records, 2)
    assert [r["game_id"] for r in worst] == ["5", "4"]


# ==========================================================================
# 7. The run, the report and the CLI
# ==========================================================================

def test_a_missing_interim_directory_skips_cleanly(tmp_path):
    """A bare checkout must get a reason, not a traceback and not a number."""
    report = harness.run_replay(interim=tmp_path, n=4, leak_games=0)
    assert report["status"] == "skipped"
    assert "team_games.pkl" in report["reason"]
    assert "headline" not in report
    assert report["cutoff_rule"] == reconstruct.CUTOFF_RULE


def test_the_report_is_strict_json_with_the_documented_shape(tmp_path):
    report = harness.run_replay(interim=tmp_path, n=4, leak_games=0)
    text = json.dumps(bundle_format.encode_values(report), allow_nan=False)
    assert json.loads(text)["schema"] == harness.SCHEMA
    out = harness.write_report(report, tmp_path / "r.json")
    assert json.loads(out.read_text(encoding="utf-8"))["schema_version"] == (
        harness.SCHEMA_VERSION)


def test_the_default_report_path_is_inside_the_gitignored_reports_dir():
    """A run must leave nothing to commit, and must never write to the originals."""
    target = paths.REPORTS / f"{harness.REPORT_STEM}_b_20260101T000000Z.json"
    assert not paths.is_protected(target)
    assert paths.REPORTS.name == "reports"
    gitignore = (BACKEND.parent / ".gitignore").read_text(encoding="utf-8")
    assert "Back-End/reports/" in gitignore
    # And the preserved data tree stays refused, so a mistyped --out cannot
    # overwrite one of the user's originals.
    for protected in (paths.RAW / "x.json", paths.PROCESSED / "x.json"):
        with pytest.raises(PermissionError):
            harness.write_report({"generated_utc": "x"}, protected)


def test_the_cli_parses_season_specs():
    from nba.replay.__main__ import _parse_seasons
    assert _parse_seasons(["2024"]) == [2024]
    assert _parse_seasons(["2021-2024"]) == [2021, 2022, 2023, 2024]
    assert _parse_seasons(["2021,2023"]) == [2021, 2023]
    assert _parse_seasons(["2021-2022", "2024"]) == [2021, 2022, 2024]
    assert _parse_seasons(None) == []
    for bad in (["twenty"], ["2024-2021"], ["2021-x"]):
        with pytest.raises(ValueError):
            _parse_seasons(bad)


def test_the_cli_rejects_contradictory_arguments(capsys, tmp_path):
    from nba.replay.__main__ import main
    assert main(["--all-seasons", "--season", "2024"]) == 2
    assert main(["--n", "0"]) == 2


def test_the_cli_exit_codes_on_a_skipped_run(tmp_path, capsys):
    from nba.replay.__main__ import main
    base = ["--interim", str(tmp_path), "--n", "4", "--no-write", "--quiet",
            "--leak-games", "0"]
    assert main(base) == 0
    assert main(base + ["--require-data"]) == 3
    assert "SKIPPED" in capsys.readouterr().out


def test_render_lines_reads_as_a_summary_not_a_dump(tmp_path):
    lines = harness.render_lines(harness.run_replay(interim=tmp_path, n=2,
                                                    leak_games=0))
    assert any("SKIPPED" in line for line in lines)
    assert len(lines) <= 4


# ==========================================================================
# 8. End to end on the synthetic league, then on the shipped bundle
# ==========================================================================

def test_a_whole_run_over_the_synthetic_league(interim, card, monkeypatch):
    """The harness end to end: sample, reconstruct, score, prove, attribute.

    The synthetic bundle is injected in place of `artifacts/CURRENT`, so this
    exercises `run_replay` itself rather than its parts, on a checkout with no
    data files and no trained model.
    """
    monkeypatch.setattr(bundle_format, "resolve_bundle_dir",
                        lambda which=None: interim)
    monkeypatch.setattr(bundle_format, "read_model_card",
                        lambda src, verify_checksum=True: card)
    monkeypatch.setattr("nba.replay.harness.verify_bundled_feature_spec",
                        lambda d, s=None: None)

    report = harness.run_replay(interim=interim, seasons=[SEASON], n=10, seed=5,
                                min_games=12, leak_games=1, leak_trials=1)
    assert report["status"] == "ok", report.get("reason")
    assert report["sample"]["scored"] >= 5
    assert report["leak_guard"]["proved"] is True
    assert report["leak_guard"]["static_assertions"]
    head = report["headline"]
    assert abs(head["logloss_gap"]) < 1e-7
    assert head["calls_flipped"] == 0
    assert report["probability_gap_distribution"]["max_abs"] < 1e-7
    assert report["detectability"]["logloss"]["min_detectable_gap_95"] > 0
    assert report["sample"]["fingerprint"]
    # Every record carries what a reader needs to go and look at the game.
    for row in report["worst_offenders"]:
        assert row["date"] and row["home"] and row["away"]
        assert set(row["feature_deltas"]) == set(SPEC.names)
    json.dumps(bundle_format.encode_values(report), allow_nan=False)


def test_a_whole_run_catches_a_planted_defect(interim, card, monkeypatch):
    """The sensitivity check, end to end. A planted run must not look clean."""
    monkeypatch.setattr(bundle_format, "resolve_bundle_dir",
                        lambda which=None: interim)
    monkeypatch.setattr(bundle_format, "read_model_card",
                        lambda src, verify_checksum=True: card)
    monkeypatch.setattr("nba.replay.harness.verify_bundled_feature_spec",
                        lambda d, s=None: None)

    report = harness.run_replay(interim=interim, seasons=[SEASON], n=10, seed=5,
                                min_games=12, leak_games=0,
                                plant="rest_placeholder")
    assert report["status"] == "ok_with_planted_defect"
    assert report["planted_defect"]["name"] == "rest_placeholder"
    assert report["probability_gap_distribution"]["mean_abs"] > 1e-4
    assert report["attribution"]["dominant_feature"] in ("D_rest", "D_b2b")
    lines = harness.render_lines(report)
    assert any("PLANTED DEFECT" in line for line in lines)


@pytest.mark.skipif(
    not (paths.ARTIFACTS / "CURRENT").exists(),
    reason="no artifacts/CURRENT, so there is no shipped bundle to score with")
def test_the_shipped_bundle_scores_a_hand_built_vector():
    """The documented scoring call works on the real bundle.

    `bundle_format.read_model_card(dir).predict_proba(X)` is the contract this
    harness is built on, so it is asserted against the real artifact. No data
    file is needed.
    """
    bundle_dir = bundle_format.resolve_bundle_dir(None)
    if not (bundle_dir / bundle_format.MODEL_FILE).exists():
        pytest.skip("the current bundle has no model.json text document")
    real = bundle_format.read_model_card(bundle_dir)
    assert list(real.feature_names) == list(SPEC.names)
    p = real.predict_proba(np.zeros(real.n_features))
    assert p.shape == (1,) and 0.0 < float(p[0]) < 1.0
    # A nudge on D_elo must move the home probability the right way, or the
    # harness would be comparing two paths through a model that is wired
    # backwards.
    x = np.zeros(real.n_features)
    x[list(real.feature_names).index("D_elo")] = 200.0
    assert float(real.predict_proba(x)[0]) > float(p[0])
