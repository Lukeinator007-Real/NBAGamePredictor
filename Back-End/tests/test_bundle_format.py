"""The pickle-free text bundle: exactness, precision, and failing closed.

Three claims are made by `nba/bundle_format.py` and all three are tested here
rather than asserted in a docstring.

1. EXACTNESS OF THE ROUND TRIP. Every field of the serving state comes back
   byte-identical, type included, with no rounding. `json` writes a float as
   `repr`, the shortest decimal string that reads back to the identical double,
   so the bound is bitwise equality and not a tolerance. The tests assert
   bitwise equality AND, separately, the precision guarantees the brief named
   (1e-6 on talent and pm_weighted, a few times 1e-8 on avail_share and hhi),
   because those are the numbers a reader will want to check against
   `state_store.ROSTER_ROUND_DP` and the parity bound in
   `test_train_serve_parity.py`.

2. EXACTNESS OF SCORING. Loading the text bundle and scoring must reproduce
   what the pickled scikit-learn pipeline plus Platt calibrator produced.
   Measured on this checkout's committed bundle over all 435 real team pairs
   built through `build_matchup_vector`: the largest absolute difference in the
   served probability was 1.67e-16, which is one ulp at 0.5, and 1.11e-16 on the
   uncalibrated probability. `PARITY_TOL` below is four orders of magnitude
   looser than that and still catches any real divergence. When the pickles are
   absent the same test runs against a synthetic fitted pair if scikit-learn is
   installed, and against a hand-built card otherwise, so a bare checkout still
   proves the arithmetic.

3. FAILING CLOSED. Every way a bundle file can be wrong (absent, empty,
   truncated, checksum-broken, hand-edited, written by a future format version,
   structurally incomplete) raises `BundleFormatError` naming the file and the
   problem. `BundleFormatError` is a `ValueError`, which
   `nba.api.bundle._LOAD_FAILURES` already lists, so in the serving path these
   become `BundleError` and therefore the designed 503, never an HTML 500.

Nothing here writes into `Back-End/artifacts`. The conversion tests read the
committed pickles and write their output into pytest's own tmp_path.
"""
import copy
import json
import math

import numpy as np
import pytest

from nba import bundle_format as bf
from nba import paths
from nba.bundle_format import BundleFormatError, LinearModelCard

#: Files the committed pickled bundle must all have for the parity test to run
#: against the real model rather than a synthetic one.
PICKLED_FILES = ("model.pkl", "calibrator.pkl", "team_state.pkl", "metadata.json")

#: Scoring parity bound. The measured worst case over 435 real matchups was
#: 1.67e-16; this leaves four orders of magnitude of headroom and would still
#: fail on any divergence that mattered, the smallest interesting one being a
#: changed coefficient in the last stored digit.
PARITY_TOL = 1e-12


def _current_bundle_dir():
    ptr = paths.ARTIFACTS / "CURRENT"
    if not ptr.exists():
        return None
    try:
        build_id = ptr.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not build_id:
        return None
    d = paths.ARTIFACTS / build_id
    if d.is_dir() and all((d / f).exists() for f in PICKLED_FILES):
        return d
    return None


PICKLED_BUNDLE = _current_bundle_dir()


def sklearn_available():
    try:
        import sklearn  # noqa: F401
    except Exception:
        return False
    return True


# ---------------------------------------------------------------------------
# Fixtures: a card and a serving state that need no data files.
# ---------------------------------------------------------------------------

FEATURES = ("D_elo", "D_talent", "D_pm", "D_avail", "D_n_rot", "D_hhi",
            "D_rest", "D_b2b", "D_std_net")


def mk_card(**over) -> LinearModelCard:
    """A card with the real bundle's shape and awkward but exact numbers."""
    kwargs = dict(
        feature_names=FEATURES,
        coefficients={n: v for n, v in zip(
            FEATURES, [0.4280676718927339, 0.20936710686802384,
                       0.11698823880527266, 0.06744141747795793,
                       -0.003721878492009504, -0.04140984824690133,
                       0.02373359184450742, -0.14577555435584746,
                       0.15626980364176857])},
        intercept=0.3443431705492631,
        scaler_mean={n: v for n, v in zip(
            FEATURES, [-0.17737764420572366, -0.003656802085411877,
                       -0.014489871763984577, -0.0001237509203451062,
                       -0.018389579238431555, 5.7851496792516764e-05,
                       0.23096911750008328, -0.13435719758803344,
                       -0.0917774275233133])},
        scaler_scale={n: v for n, v in zip(
            FEATURES, [148.4713196455302, 1.330713336888175, 2.525904269637373,
                       0.052790885769192164, 1.4225264855767017,
                       0.013500569084801881, 1.0773417872679982,
                       0.5254345514961044, 7.390177171273218])},
        platt_a=1.0676521793805573,
        platt_b=-0.05027562371854775,
        build_id="20261118T162425Z_c08071d",
        model_name="logistic_l2_C0.05+platt",
        created_utc="2026-11-18T16:24:26.719308+00:00",
    )
    kwargs.update(over)
    return LinearModelCard(**kwargs)


def mk_roster(n=15, seed=7):
    """A roster whose floats carry every digit 6 decimal places can hold."""
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        out.append({
            "person_id": 1630000 + i,
            "name": "Player %d" % i,
            "exp_min": round(float(rng.uniform(4.0, 38.0)), 6),
            "part": round(float(rng.uniform(0.2, 1.0)), 6),
            "gs36": round(float(rng.uniform(-2.0, 20.0)), 6),
            "pm36": round(float(rng.uniform(-3.0, 3.0)), 6),
        })
    out.sort(key=lambda s: -s["exp_min"])
    return out


def mk_team(team_id=1610612737, **over):
    """A per-team serving dict in the shape build_serving_state() emits."""
    d = {
        "team_id": team_id,
        "as_of": "2025-12-06 14:00:00",
        "season_start": 2025,
        "games_played": 25,
        "record": {"w": 14, "l": 11},
        "team_city": "Atlanta",
        "team_name": "Hawks",
        "elo": 1494.575863006351,
        "schedule_known": False,
        "rest_c": 2.0,
        "b2b": 0,
        "rest_days": None,
        "last_game_date": "2025-12-06 14:00:00",
        "std_net": 1.4869711312867695,
        "r10_pd": -0.3,
        "continuity_norm": 0.8357142857142857,
        "talent": 12.145920956798237,
        "pm_weighted": 0.015981060748701096,
        "avail_share": 0.9479180277596299,
        "n_rot": 9,
        "hhi": 0.1180016490607941,
        "top5_share": 0.6705806894456416,
        "vintage": {
            "convention": "measured after the last played game",
            "basis_season": 2025,
            "league_latest_season": 2025,
            "next_game_season": 2025,
            "games_played": 25,
            "as_of": "2025-12-06 14:00:00",
            "carried_forward": False,
            "elo_carryover_applied": False,
            "form_available": True,
            "r10_available": True,
            "rotation_source": "projected_roster",
            "reason": None,
        },
        "roster": mk_roster(seed=team_id % 1000),
    }
    d.update(over)
    return d


def mk_state(n_teams=4, unavailable=True):
    teams = {}
    for i in range(n_teams):
        tid = 1610612737 + i
        teams[tid] = mk_team(tid, team_name="Team%d" % i)
    # A team whose season-to-date form is not defined yet carries NaN, which is
    # the case bare JSON cannot represent and this format tags explicitly.
    teams[1610612737]["std_net"] = float("nan")
    teams[1610612737]["r10_pd"] = float("nan")
    state = {
        "latest_season": 2025,
        "teams": teams,
        "unavailable": ({1610612764: "no player-game rows and no rotation row"}
                        if unavailable else {}),
        "vintage_convention": "every component is measured as of the next game",
    }
    return state


# ---------------------------------------------------------------------------
# 1. Exact round trip.
# ---------------------------------------------------------------------------

def bit_equal(a, b) -> bool:
    """Identical type and identical value, with NaN equal to NaN."""
    if type(a) is not type(b):
        return False
    if isinstance(a, float):
        if math.isnan(a) and math.isnan(b):
            return True
        return a == b and math.copysign(1.0, a) == math.copysign(1.0, b)
    return a == b


def deep_differences(a, b, path=""):
    """Every leaf at which two nested structures differ. Empty means identical."""
    if type(a) is not type(b):
        return [(path, type(a).__name__, type(b).__name__)]
    if isinstance(a, dict):
        if set(a) != set(b):
            return [(path, sorted(set(a) ^ set(b)), "key sets differ")]
        out = []
        for k in a:
            out += deep_differences(a[k], b[k], path + "/" + str(k))
        return out
    if isinstance(a, list):
        if len(a) != len(b):
            return [(path, len(a), len(b))]
        out = []
        for i, (x, y) in enumerate(zip(a, b)):
            out += deep_differences(x, y, path + "[%d]" % i)
        return out
    return [] if bit_equal(a, b) else [(path, a, b)]


def test_serving_state_round_trip_is_bit_exact(tmp_path):
    """Every field, every type, every bit. Not a tolerance."""
    state = mk_state()
    bf.write_serving_state(tmp_path, state, build_id="b1")
    back = bf.read_serving_state(tmp_path)
    assert deep_differences(state, back) == []


def test_round_trip_preserves_int_team_keys(tmp_path):
    """JSON object keys are strings; the snapshot is keyed by int team id."""
    state = mk_state()
    bf.write_serving_state(tmp_path, state)
    back = bf.read_serving_state(tmp_path)
    assert set(back["teams"]) == set(state["teams"])
    for tid in back["teams"]:
        assert isinstance(tid, int) and not isinstance(tid, bool)
    assert set(back["unavailable"]) == set(state["unavailable"])
    for tid in back["unavailable"]:
        assert isinstance(tid, int)


def test_round_trip_distinguishes_bool_from_int(tmp_path):
    """schedule_known is a bool and b2b is an int. They must not swap."""
    state = mk_state()
    state["teams"][1610612738]["schedule_known"] = True
    state["teams"][1610612738]["b2b"] = 1
    bf.write_serving_state(tmp_path, state)
    t = bf.read_serving_state(tmp_path)["teams"][1610612738]
    assert type(t["schedule_known"]) is bool
    assert type(t["b2b"]) is int
    assert t["n_rot"] == 9 and type(t["n_rot"]) is int


def test_nan_survives_and_the_file_is_strict_json(tmp_path):
    """NaN is legitimate in this state, and bare NaN is not legal JSON.

    Python's json writes a bare `NaN` token that no other language's parser
    accepts. The tagged form keeps the file strictly parseable while losing
    nothing, so the text is checked for the illegal token as well as decoded.
    """
    state = mk_state()
    path = bf.write_serving_state(tmp_path, state)
    text = path.read_text(encoding="utf-8")
    assert "NaN" not in text and "Infinity" not in text
    assert bf.NONFINITE_KEY in text
    json.loads(text, parse_constant=lambda c: pytest.fail("bare " + c + " in file"))
    back = bf.read_serving_state(tmp_path)
    assert math.isnan(back["teams"][1610612737]["std_net"])
    assert math.isnan(back["teams"][1610612737]["r10_pd"])


def test_infinities_round_trip():
    """Both infinities, both signs, through the value codec alone."""
    payload = {"a": float("inf"), "b": float("-inf"), "c": float("nan"),
               "d": [1.0, float("inf")]}
    back = bf.decode_values(bf.encode_values(payload))
    assert back["a"] == float("inf")
    assert back["b"] == float("-inf")
    assert math.isnan(back["c"])
    assert back["d"][1] == float("inf")


def test_nothing_is_rounded(tmp_path):
    """A full-precision double must survive. Rounding here caused D-grade skew.

    `state_store.ROSTER_ROUND_DP` was raised to 6 because 2 and 3 decimal places
    moved served talent by 2.90e-4. This format must never be the thing that
    reintroduces that, so it stores what it is given, to the last bit.
    """
    awkward = [1.0 / 3.0, 0.1 + 0.2, 1e-17, 5e-324, 1.7976931348623157e308,
               -0.0, 12.3456789012345678]
    state = mk_state(n_teams=1)
    state["teams"][1610612737]["roster"][0]["gs36"] = awkward[0]
    state["teams"][1610612737]["talent"] = awkward[1]
    state["teams"][1610612737]["hhi"] = awkward[2]
    state["teams"][1610612737]["elo"] = awkward[6]
    state["probe"] = awkward
    bf.write_serving_state(tmp_path, state)
    back = bf.read_serving_state(tmp_path)
    assert back["probe"] == awkward
    for i, v in enumerate(awkward):
        assert bit_equal(back["probe"][i], v), i
    assert bit_equal(back["teams"][1610612737]["roster"][0]["gs36"], awkward[0])
    assert bit_equal(back["teams"][1610612737]["talent"], awkward[1])


def test_unknown_top_level_keys_survive(tmp_path):
    """A key added to build_serving_state later must not be silently dropped."""
    state = mk_state()
    state["a_future_key"] = {"nested": [1, 2.5, None, True]}
    bf.write_serving_state(tmp_path, state)
    back = bf.read_serving_state(tmp_path)
    assert back["a_future_key"] == {"nested": [1, 2.5, None, True]}


def test_model_card_round_trip_is_bit_exact(tmp_path):
    card = mk_card()
    bf.write_model_card(tmp_path, card)
    back = bf.read_model_card(tmp_path)
    assert back.feature_names == card.feature_names
    for n in card.feature_names:
        assert bit_equal(back.coefficients[n], card.coefficients[n]), n
        assert bit_equal(back.scaler_mean[n], card.scaler_mean[n]), n
        assert bit_equal(back.scaler_scale[n], card.scaler_scale[n]), n
    assert bit_equal(back.intercept, card.intercept)
    assert bit_equal(back.platt_a, card.platt_a)
    assert bit_equal(back.platt_b, card.platt_b)
    assert back.build_id == card.build_id
    assert back.model_name == card.model_name
    assert back.created_utc == card.created_utc
    assert back.logit_clip == card.logit_clip


def test_model_card_is_readable_by_a_human(tmp_path):
    """The point of the format: you can see what the model is without running it."""
    path = bf.write_model_card(tmp_path, mk_card())
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert doc["format"] == bf.FORMAT
    assert doc["kind"] == bf.KIND_MODEL
    payload = doc["payload"]
    assert payload["coefficients"]["D_elo"] == pytest.approx(0.42806767, abs=1e-8)
    assert payload["calibration"]["kind"] == "platt"
    assert "sigmoid" in payload["scoring"]
    assert payload["logit_clip"] == bf.LOGIT_CLIP
    assert payload["positive_class"] == 1


# ---------------------------------------------------------------------------
# 2. Precision guarantees on the serving state.
# ---------------------------------------------------------------------------

def test_round_trip_holds_the_parity_tolerances(tmp_path):
    """The brief's bound, asserted as the brief states it.

    talent and pm_weighted to 1e-6, avail_share and hhi to a few times 1e-8.
    The round trip is bit exact, so these pass with zero error; the test exists
    so that a future format change that starts rounding fails HERE, next to the
    numbers it would break, rather than in the train/serve parity sweep.
    """
    from nba.features.state_store import state_from_dict

    state = mk_state(n_teams=6)
    bf.write_serving_state(tmp_path, copy.deepcopy(state))
    back = bf.read_serving_state(tmp_path)

    checked = 0
    for tid, team in state["teams"].items():
        before = state_from_dict(team)
        after = state_from_dict(back["teams"][tid])
        assert after.talent == pytest.approx(before.talent, abs=1e-6), tid
        assert after.pm_weighted == pytest.approx(before.pm_weighted, abs=1e-6), tid
        assert after.avail_share == pytest.approx(before.avail_share, abs=1e-7), tid
        assert after.hhi == pytest.approx(before.hhi, abs=1e-7), tid
        # Bit exact is the actual guarantee; the tolerances above are the floor.
        assert bit_equal(after.talent, before.talent), tid
        assert bit_equal(after.pm_weighted, before.pm_weighted), tid
        assert bit_equal(after.avail_share, before.avail_share), tid
        assert bit_equal(after.hhi, before.hhi), tid
        checked += 1
    assert checked == 6


def test_roster_keeps_six_decimal_places(tmp_path):
    """ROSTER_ROUND_DP is 6 and the format must carry all six, not fewer."""
    from nba.features.state_store import ROSTER_ROUND_DP

    assert ROSTER_ROUND_DP >= 6
    state = mk_state(n_teams=1)
    slot = state["teams"][1610612737]["roster"][0]
    slot["exp_min"] = 37.123456
    slot["gs36"] = 11.833423
    slot["pm36"] = -0.219577
    slot["part"] = 0.933333
    bf.write_serving_state(tmp_path, state)
    back = bf.read_serving_state(tmp_path)["teams"][1610612737]["roster"][0]
    for key in ("exp_min", "gs36", "pm36", "part"):
        assert bit_equal(back[key], slot[key]), key
        assert abs(back[key] - slot[key]) < 1e-12, key


# ---------------------------------------------------------------------------
# 3. Scoring parity.
# ---------------------------------------------------------------------------

def _score_through_pickles(model, platt, X):
    """The exact sequence api/app.py runs today, so parity means parity."""
    p = np.asarray(model.predict_proba(X)[:, 1], dtype=float)
    if platt is None:
        return p
    c = np.clip(p, bf.LOGIT_CLIP, 1 - bf.LOGIT_CLIP)
    z = np.log(c / (1 - c))
    return np.asarray(platt.predict_proba(z.reshape(-1, 1))[:, 1], dtype=float)


@pytest.mark.skipif(PICKLED_BUNDLE is None,
                    reason="no complete pickled bundle under artifacts/CURRENT")
def test_scoring_parity_against_the_pickled_model_on_real_vectors(tmp_path):
    """THE ACCEPTANCE BAR: the text bundle must reproduce the served number.

    Every one of the 435 real team pairs in the committed bundle, with feature
    vectors built by the production builder, scored both ways. Measured worst
    case on this checkout: 1.67e-16, one ulp at 0.5.
    """
    import pickle

    import pandas as pd

    from nba.features.assemble import build_matchup_vector
    from nba.features.spec import default_spec
    from nba.features.state import MatchupContext
    from nba.features.state_store import state_from_dict

    bf.convert_pickled_bundle(PICKLED_BUNDLE, tmp_path)
    card = bf.read_model_card(tmp_path)
    state = bf.read_serving_state(tmp_path)

    with open(PICKLED_BUNDLE / "model.pkl", "rb") as fh:
        model = pickle.load(fh)
    with open(PICKLED_BUNDLE / "calibrator.pkl", "rb") as fh:
        platt = pickle.load(fh)

    spec = default_spec()
    assert list(card.feature_names) == list(spec.names)

    tids = sorted(state["teams"])
    gd = max(pd.Timestamp(t["as_of"]) for t in state["teams"].values())
    rows = []
    for i, h in enumerate(tids):
        for a in tids[i + 1:]:
            home = state_from_dict(state["teams"][h], as_of=gd)
            away = state_from_dict(state["teams"][a], as_of=gd)
            rows.append(build_matchup_vector(MatchupContext(gd, home, away, "2"),
                                             spec))
    X = np.vstack(rows)
    assert len(X) >= 400, "the sweep must cover every pair, not a sample"

    p_pickle = _score_through_pickles(model, platt, X)
    p_text = card.predict_proba(X)
    worst = float(np.max(np.abs(p_pickle - p_text)))
    assert worst < PARITY_TOL, (
        "text bundle and pickled model disagree by " + repr(worst))

    # The drop-in views must give the same answer through the same calls
    # api/app.py makes, one row at a time, which is how it serves.
    pipe = card.as_pipeline()
    view_platt = card.as_calibrator()
    worst_view = 0.0
    for k in range(0, len(X), 37):
        x = X[k]
        p_raw = float(pipe.predict_proba(x.reshape(1, -1))[0, 1])
        c = float(np.clip(p_raw, bf.LOGIT_CLIP, 1 - bf.LOGIT_CLIP))
        z = float(np.log(c / (1 - c)))
        p_view = float(view_platt.predict_proba(np.array([[z]]))[0, 1])
        worst_view = max(worst_view, abs(p_view - p_pickle[k]))
    assert worst_view < PARITY_TOL, worst_view


@pytest.mark.skipif(PICKLED_BUNDLE is None,
                    reason="no complete pickled bundle under artifacts/CURRENT")
def test_pickled_pipeline_contract_is_what_the_card_assumes(tmp_path):
    """The conversion's assumptions, checked against the real estimators."""
    import pickle

    with open(PICKLED_BUNDLE / "model.pkl", "rb") as fh:
        model = pickle.load(fh)
    lr = model.named_steps["logisticregression"]
    sc = model.named_steps["standardscaler"]
    card = bf.read_model_card(bf.convert_pickled_bundle(
        PICKLED_BUNDLE, tmp_path)["model_json"].parent)

    assert list(np.asarray(lr.classes_)) == [0, 1]
    assert card.n_features == lr.n_features_in_ == sc.n_features_in_
    for i, n in enumerate(card.feature_names):
        assert bit_equal(card.coefficients[n], float(lr.coef_[0][i])), n
        assert bit_equal(card.scaler_mean[n], float(sc.mean_[i])), n
        assert bit_equal(card.scaler_scale[n], float(sc.scale_[i])), n
    assert bit_equal(card.intercept, float(lr.intercept_[0]))
    # The view the serving path's fail-fast check reads must still answer.
    assert card.as_pipeline().named_steps["logisticregression"].n_features_in_ \
        == lr.n_features_in_


@pytest.mark.skipif(not sklearn_available(), reason="scikit-learn not installed")
def test_scoring_parity_on_a_synthetic_fit(tmp_path):
    """Parity without the committed bundle, so a bare checkout proves it too."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    rng = np.random.default_rng(11)
    n, k = 900, len(FEATURES)
    X = rng.normal(size=(n, k)) * rng.uniform(0.5, 150.0, size=k)
    y = (X @ rng.normal(size=k) + rng.normal(size=n) > 0).astype(int)
    model = make_pipeline(StandardScaler(), LogisticRegression(C=0.05, max_iter=3000))
    model.fit(X, y)
    raw = model.predict_proba(X)[:, 1]
    c = np.clip(raw, bf.LOGIT_CLIP, 1 - bf.LOGIT_CLIP)
    platt = LogisticRegression(C=1e6, max_iter=1000)
    platt.fit(np.log(c / (1 - c)).reshape(-1, 1), y)

    card = bf.model_card_from_estimators(model, platt, build_id="synthetic",
                                         feature_names=FEATURES)
    bf.write_model_card(tmp_path, card)
    back = bf.read_model_card(tmp_path)

    Xt = rng.normal(size=(300, k)) * rng.uniform(0.5, 150.0, size=k)
    worst = float(np.max(np.abs(_score_through_pickles(model, platt, Xt)
                                - back.predict_proba(Xt))))
    assert worst < PARITY_TOL, worst
    worst_raw = float(np.max(np.abs(model.predict_proba(Xt)[:, 1]
                                    - back.predict_proba_raw(Xt))))
    assert worst_raw < PARITY_TOL, worst_raw


def test_scoring_arithmetic_without_sklearn(tmp_path):
    """The algebra, computed by hand, with no estimator anywhere in sight."""
    card = mk_card()
    bf.write_model_card(tmp_path, card)
    back = bf.read_model_card(tmp_path)

    rng = np.random.default_rng(3)
    X = rng.normal(size=(50, len(FEATURES))) * 10.0
    for row in X:
        z = card.intercept + sum(
            card.coefficients[n] * (row[i] - card.scaler_mean[n])
            / card.scaler_scale[n]
            for i, n in enumerate(card.feature_names))
        p_raw = 1.0 / (1.0 + math.exp(-z))
        c = min(max(p_raw, bf.LOGIT_CLIP), 1 - bf.LOGIT_CLIP)
        p = 1.0 / (1.0 + math.exp(-(card.platt_a * math.log(c / (1 - c))
                                    + card.platt_b)))
        assert back.predict_one(row) == pytest.approx(p, abs=1e-14)


def test_contributions_sum_to_the_served_logit():
    """The explain layer's identity, recomputed from the card alone."""
    card = mk_card()
    x = np.array([120.0, 1.2, 0.8, 0.02, 1.0, -0.004, 0.5, 0.0, 2.5])
    per = card.contribution_vector(x)
    total = card.platt_a * (sum(per.values()) + card.intercept) + card.platt_b
    p = 1.0 / (1.0 + math.exp(-total))
    # Equal to the scored probability up to the clip-and-relogit round trip,
    # which is itself exact away from the clip boundary.
    assert card.predict_one(x) == pytest.approx(p, abs=1e-12)


def test_an_uncalibrated_card_is_allowed():
    card = mk_card(platt_a=None, platt_b=None)
    assert not card.has_calibrator
    assert card.as_calibrator() is None
    x = np.zeros(len(FEATURES))
    assert card.predict_one(x) == pytest.approx(float(card.predict_proba_raw(x)[0]))


def test_sigmoid_does_not_overflow():
    """The two-branch form is why; a single-expression sigmoid warns and loses."""
    out = bf.sigmoid(np.array([-1e4, -800.0, 0.0, 800.0, 1e4]))
    assert out[0] == 0.0 and out[-1] == 1.0
    assert out[2] == 0.5
    assert np.all(np.isfinite(out))


# ---------------------------------------------------------------------------
# 4. Malformed, truncated and mis-versioned input.
# ---------------------------------------------------------------------------

def test_bundle_format_error_is_a_value_error():
    """So nba.api.bundle._LOAD_FAILURES catches it and app.py returns 503."""
    assert issubclass(BundleFormatError, ValueError)
    from nba.api.bundle import _LOAD_FAILURES
    assert any(issubclass(BundleFormatError, exc) for exc in _LOAD_FAILURES)


def test_missing_file_raises_a_typed_error(tmp_path):
    with pytest.raises(BundleFormatError) as excinfo:
        bf.read_model_card(tmp_path)
    assert "model.json" in str(excinfo.value)
    with pytest.raises(BundleFormatError):
        bf.read_serving_state(tmp_path)


def test_empty_file_raises(tmp_path):
    (tmp_path / bf.MODEL_FILE).write_text("", encoding="utf-8")
    with pytest.raises(BundleFormatError, match="empty"):
        bf.read_model_card(tmp_path)


@pytest.mark.parametrize("fraction", [0.1, 0.4, 0.75, 0.97])
def test_truncated_file_raises_rather_than_crashing(tmp_path, fraction):
    """A half-copied bundle is the failure a clone actually hits."""
    path = bf.write_serving_state(tmp_path, mk_state())
    text = path.read_text(encoding="utf-8")
    path.write_text(text[:int(len(text) * fraction)], encoding="utf-8")
    with pytest.raises(BundleFormatError) as excinfo:
        bf.read_serving_state(tmp_path)
    assert "team_state.json" in str(excinfo.value)


def test_garbage_is_not_mistaken_for_a_bundle(tmp_path):
    (tmp_path / bf.MODEL_FILE).write_text("not json at all {", encoding="utf-8")
    with pytest.raises(BundleFormatError, match="not valid JSON"):
        bf.read_model_card(tmp_path)
    (tmp_path / bf.MODEL_FILE).write_text("[1, 2, 3]", encoding="utf-8")
    with pytest.raises(BundleFormatError, match="document object"):
        bf.read_model_card(tmp_path)
    (tmp_path / bf.MODEL_FILE).write_text('{"hello": "world"}', encoding="utf-8")
    with pytest.raises(BundleFormatError, match="not a " + bf.FORMAT):
        bf.read_model_card(tmp_path)


def test_a_newer_format_version_is_refused(tmp_path):
    """The version field exists so a future change is DETECTABLE, not guessed at."""
    path = bf.write_model_card(tmp_path, mk_card())
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["format_version"] = bf.FORMAT_VERSION + 1
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(BundleFormatError) as excinfo:
        bf.read_model_card(tmp_path)
    message = str(excinfo.value)
    assert "format_version" in message and "newer" in message


def test_an_older_format_version_is_refused(tmp_path):
    path = bf.write_model_card(tmp_path, mk_card())
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["format_version"] = 0
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(BundleFormatError, match="older"):
        bf.read_model_card(tmp_path)
    doc["format_version"] = "1"
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(BundleFormatError, match="non-integer format_version"):
        bf.read_model_card(tmp_path)


def test_the_wrong_kind_of_document_is_refused(tmp_path):
    bf.write_serving_state(tmp_path / bf.MODEL_FILE, mk_state())
    with pytest.raises(BundleFormatError, match="document"):
        bf.read_model_card(tmp_path)


def test_a_tampered_payload_fails_its_checksum(tmp_path):
    """One edited coefficient must not load silently."""
    path = bf.write_model_card(tmp_path, mk_card())
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["payload"]["coefficients"]["D_elo"] = 9.9
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(BundleFormatError, match="checksum"):
        bf.read_model_card(tmp_path)
    # And the escape hatch, for someone deliberately hand-editing a card.
    card = bf.read_model_card(tmp_path, verify_checksum=False)
    assert card.coefficients["D_elo"] == 9.9


def test_a_missing_checksum_is_refused(tmp_path):
    path = bf.write_model_card(tmp_path, mk_card())
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc.pop("integrity")
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(BundleFormatError, match="payload_sha256"):
        bf.read_model_card(tmp_path)


def test_a_thin_model_card_is_refused(tmp_path):
    """Every key the serving path indexes outside a try must fail HERE."""
    for dropped in ("feature_names", "coefficients", "intercept",
                    "scaler_mean", "scaler_scale"):
        card = mk_card()
        payload = card.to_payload()
        payload.pop(dropped)
        bf.write_document(tmp_path / bf.MODEL_FILE, bf.KIND_MODEL, payload)
        with pytest.raises(BundleFormatError) as excinfo:
            bf.read_model_card(tmp_path)
        assert dropped in str(excinfo.value)


def test_a_card_whose_vectors_disagree_is_refused(tmp_path):
    payload = mk_card().to_payload()
    payload["scaler_mean"].pop("D_elo")
    bf.write_document(tmp_path / bf.MODEL_FILE, bf.KIND_MODEL, payload)
    with pytest.raises(BundleFormatError, match="scaler_mean"):
        bf.read_model_card(tmp_path)

    payload = mk_card().to_payload()
    payload["coefficients"]["D_bogus"] = 1.0
    bf.write_document(tmp_path / bf.MODEL_FILE, bf.KIND_MODEL, payload)
    with pytest.raises(BundleFormatError, match="coefficients"):
        bf.read_model_card(tmp_path)

    payload = mk_card().to_payload()
    payload["feature_count"] = 99
    bf.write_document(tmp_path / bf.MODEL_FILE, bf.KIND_MODEL, payload)
    with pytest.raises(BundleFormatError, match="feature_count"):
        bf.read_model_card(tmp_path)


def test_unusable_numbers_are_refused():
    with pytest.raises(BundleFormatError, match="not finite"):
        mk_card(intercept=float("nan"))
    with pytest.raises(BundleFormatError, match="not finite"):
        mk_card(coefficients={**mk_card().coefficients, "D_elo": float("inf")})
    with pytest.raises(BundleFormatError, match="zero"):
        mk_card(scaler_scale={**mk_card().scaler_scale, "D_hhi": 0.0})
    with pytest.raises(BundleFormatError, match="Platt"):
        mk_card(platt_b=None)
    with pytest.raises(BundleFormatError, match="logit_clip"):
        mk_card(logit_clip=0.0)
    with pytest.raises(BundleFormatError, match="positive_class"):
        mk_card(positive_class=0)
    with pytest.raises(BundleFormatError, match="at least one feature"):
        LinearModelCard(feature_names=(), coefficients={}, intercept=0.0,
                        scaler_mean={}, scaler_scale={})


def test_a_wrong_width_feature_vector_is_refused():
    card = mk_card()
    with pytest.raises(BundleFormatError, match="expects 9 features"):
        card.predict_proba(np.zeros(4))
    with pytest.raises(BundleFormatError, match="dimensional"):
        card.predict_proba(np.zeros((2, 3, 9)))


def test_a_malformed_serving_state_is_refused(tmp_path):
    with pytest.raises(BundleFormatError, match="teams"):
        bf.serving_state_to_payload({"latest_season": 2025})
    with pytest.raises(BundleFormatError, match="latest_season"):
        bf.serving_state_to_payload({"teams": {}})
    with pytest.raises(BundleFormatError, match="must be a dict"):
        bf.serving_state_to_payload([1, 2])
    with pytest.raises(BundleFormatError, match="team 1"):
        bf.serving_state_to_payload({"latest_season": 2025, "teams": {1: "nope"}})
    with pytest.raises(BundleFormatError, match="team_id"):
        bf.serving_state_to_payload(
            {"latest_season": 2025, "teams": {1: mk_team(team_id=2)}})

    payload = bf.serving_state_to_payload(mk_state())
    payload["teams"][0].pop("team_id")
    bf.write_document(tmp_path / bf.STATE_FILE, bf.KIND_STATE, payload)
    with pytest.raises(BundleFormatError, match="team_id"):
        bf.read_serving_state(tmp_path)

    payload = bf.serving_state_to_payload(mk_state())
    payload["teams"].append(dict(payload["teams"][0]))
    bf.write_document(tmp_path / bf.STATE_FILE, bf.KIND_STATE, payload)
    with pytest.raises(BundleFormatError, match="two records"):
        bf.read_serving_state(tmp_path)

    payload = bf.serving_state_to_payload(mk_state())
    payload["teams"] = {"not": "a list"}
    bf.write_document(tmp_path / bf.STATE_FILE, bf.KIND_STATE, payload)
    with pytest.raises(BundleFormatError, match="array of team records"):
        bf.read_serving_state(tmp_path)


def test_a_value_that_is_not_plain_data_is_refused():
    class Thing:
        pass

    with pytest.raises(BundleFormatError, match="plain data"):
        bf.encode_values({"x": Thing()})
    with pytest.raises(BundleFormatError, match="non-string key"):
        bf.encode_values({1: "x"})
    with pytest.raises(BundleFormatError, match="non-finite marker"):
        bf.decode_values({bf.NONFINITE_KEY: "wat"})


def test_numpy_scalars_are_accepted_and_normalised():
    """A future state builder returning numpy types must not break the writer."""
    encoded = bf.encode_values({"f": np.float64(1.5), "i": np.int64(3),
                                "b": np.bool_(True), "n": np.float32("nan")})
    back = bf.decode_values(encoded)
    assert type(back["f"]) is float and back["f"] == 1.5
    assert type(back["i"]) is int and back["i"] == 3
    assert type(back["b"]) is bool and back["b"] is True
    assert math.isnan(back["n"])


# ---------------------------------------------------------------------------
# 5. Conversion and the command line.
# ---------------------------------------------------------------------------

@pytest.mark.skipif(PICKLED_BUNDLE is None,
                    reason="no complete pickled bundle under artifacts/CURRENT")
def test_conversion_reproduces_the_state_exactly_and_deletes_nothing(tmp_path):
    import pickle

    before = sorted(p.name for p in PICKLED_BUNDLE.iterdir())
    out = bf.convert_pickled_bundle(PICKLED_BUNDLE, tmp_path)
    after = sorted(p.name for p in PICKLED_BUNDLE.iterdir())
    assert before == after, "conversion must not add to or remove from the source"

    assert out["model_json"].name == bf.MODEL_FILE
    assert out["team_state_json"].name == bf.STATE_FILE
    assert out["build_id"] == PICKLED_BUNDLE.name
    assert out["has_calibrator"] is True

    with open(PICKLED_BUNDLE / "team_state.pkl", "rb") as fh:
        original = pickle.load(fh)
    assert deep_differences(original, bf.read_serving_state(tmp_path)) == []

    meta = json.loads((PICKLED_BUNDLE / "metadata.json").read_text(encoding="utf-8"))
    card = bf.read_model_card(tmp_path)
    assert list(card.feature_names) == list(meta["feature_names"])
    for n in card.feature_names:
        assert card.coefficients[n] == pytest.approx(meta["coefficients"][n],
                                                     abs=1e-15), n
    assert card.build_id == PICKLED_BUNDLE.name
    assert card.model_name == meta["model"]


@pytest.mark.skipif(PICKLED_BUNDLE is None,
                    reason="no complete pickled bundle under artifacts/CURRENT")
def test_conversion_is_idempotent(tmp_path):
    first = bf.convert_pickled_bundle(PICKLED_BUNDLE, tmp_path)
    text_one = first["model_json"].read_text(encoding="utf-8")
    state_one = first["team_state_json"].read_text(encoding="utf-8")
    bf.convert_pickled_bundle(PICKLED_BUNDLE, tmp_path)
    assert first["model_json"].read_text(encoding="utf-8") == text_one
    assert first["team_state_json"].read_text(encoding="utf-8") == state_one


@pytest.mark.skipif(PICKLED_BUNDLE is None,
                    reason="no complete pickled bundle under artifacts/CURRENT")
def test_check_and_cli_on_a_converted_bundle(tmp_path, capsys):
    bf.convert_pickled_bundle(PICKLED_BUNDLE, tmp_path)
    report = bf.check_text_bundle(tmp_path)
    assert report["n_teams"] >= 20
    assert 0.0 < report["p_at_scaler_mean"] < 1.0
    assert report["has_calibrator"] is True
    assert bf.main(["check", str(tmp_path)]) == 0
    assert "checksums" in capsys.readouterr().out
    assert bf.main(["convert", str(PICKLED_BUNDLE), str(tmp_path)]) == 0
    assert "nothing was deleted" in capsys.readouterr().out


def test_converting_an_incomplete_bundle_fails_clearly(tmp_path):
    (tmp_path / "model.pkl").write_bytes(b"not a pickle")
    with pytest.raises(BundleFormatError, match="cannot read"):
        bf.convert_pickled_bundle(tmp_path, tmp_path / "out")
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(BundleFormatError, match="is not there"):
        bf.convert_pickled_bundle(empty, tmp_path / "out")
    with pytest.raises(BundleFormatError, match="no such bundle directory"):
        bf.convert_pickled_bundle(tmp_path / "nope")


def test_cli_reports_failure_without_raising(tmp_path, capsys):
    assert bf.main(["check", str(tmp_path)]) == 1
    assert "FAILED" in capsys.readouterr().out
    assert bf.main([]) == 2
    assert bf.main(["wat"]) == 2
    assert bf.main(["help"]) == 0


def test_estimator_contracts_are_checked_not_assumed():
    """A pipeline this format cannot represent must be refused at conversion."""
    class FakeLR:
        coef_ = np.array([[1.0, 2.0]])
        intercept_ = np.array([0.5])
        classes_ = np.array([0, 1])
        n_features_in_ = 2

    class FakeScaler:
        mean_ = np.array([0.0, 1.0])
        scale_ = np.array([1.0, 2.0])
        with_mean = True
        with_std = True
        n_features_in_ = 2

    class FakePipe:
        named_steps = {"standardscaler": FakeScaler(),
                       "logisticregression": FakeLR()}

    card = bf.model_card_from_estimators(FakePipe(), None, build_id="x",
                                         feature_names=("a", "b"))
    assert card.coefficients == {"a": 1.0, "b": 2.0}

    with pytest.raises(BundleFormatError, match="pipeline"):
        bf.model_card_from_estimators(object(), None, feature_names=("a",))

    class Multinomial(FakeLR):
        coef_ = np.array([[1.0, 2.0], [3.0, 4.0]])
        classes_ = np.array([0, 1, 2])

    class MultiPipe(FakePipe):
        named_steps = {"standardscaler": FakeScaler(),
                       "logisticregression": Multinomial()}

    with pytest.raises(BundleFormatError, match="binary"):
        bf.model_card_from_estimators(MultiPipe(), None, feature_names=("a", "b"))

    class Flipped(FakeLR):
        classes_ = np.array([1, 0])

    class FlippedPipe(FakePipe):
        named_steps = {"standardscaler": FakeScaler(),
                       "logisticregression": Flipped()}

    with pytest.raises(BundleFormatError, match="classes_"):
        bf.model_card_from_estimators(FlippedPipe(), None, feature_names=("a", "b"))

    with pytest.raises(BundleFormatError, match="feature names were given"):
        bf.model_card_from_estimators(FakePipe(), None, feature_names=("a", "b", "c"))

    class NoCentre(FakeScaler):
        with_mean = False

    class NoCentrePipe(FakePipe):
        named_steps = {"standardscaler": NoCentre(),
                       "logisticregression": FakeLR()}

    with pytest.raises(BundleFormatError, match="with_mean"):
        bf.model_card_from_estimators(NoCentrePipe(), None, feature_names=("a", "b"))


def test_metadata_disagreement_is_reported(capsys):
    """Two files from different fits is exactly the silent divergence to catch."""
    card = mk_card()
    meta = {"coefficients": dict(card.coefficients),
            "scaler_mean": dict(card.scaler_mean),
            "scaler_scale": dict(card.scaler_scale),
            "intercept": card.intercept}
    assert bf._warn_if_metadata_disagrees(card, meta) == []

    meta["coefficients"]["D_elo"] = 0.5
    meta["intercept"] = 0.0
    problems = bf._warn_if_metadata_disagrees(card, meta)
    assert len(problems) == 2
    out = capsys.readouterr().out
    assert "WARNING" in out and "D_elo" in out


def test_writes_respect_the_read_only_data_guard():
    """Everything in this project calls paths.assert_writable before writing."""
    with pytest.raises(PermissionError):
        bf.write_serving_state(paths.PROCESSED, mk_state())
    with pytest.raises(PermissionError):
        bf.write_model_card(paths.RAW, mk_card())


def test_the_read_path_cannot_unpickle():
    """The security claim, asserted against the source rather than trusted.

    `pickle` must not be imported at module scope: the only import is inside
    `convert_pickled_bundle`, the migration tool.
    """
    source = (paths.BACKEND / "nba" / "bundle_format.py").read_text(encoding="utf-8")
    top_level = [line for line in source.splitlines()
                 if line.startswith("import pickle") or line.startswith("from pickle")]
    assert top_level == [], top_level
    indented = [line for line in source.splitlines()
                if line.strip().startswith("import pickle")]
    assert len(indented) == 1, indented
