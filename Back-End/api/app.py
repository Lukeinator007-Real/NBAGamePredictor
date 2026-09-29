"""NBA Game Predictor API.

Rewritten. The previous implementation re-read a 45.7MB CSV on every request and
built its feature vector entirely from one arbitrary past game of the HOME team,
so the away team had no effect on the output whatsoever (verified: five
different opponents produced byte-identical probabilities). Both problems are
structural here:

  * the artifact bundle is loaded ONCE at startup; requests touch no file
  * features come from build_matchup_vector(ctx, spec), the same pure function
    used to build every training row, fed from two SEPARATE team states

Run:  python api/app.py                                  (dev)
      waitress-serve --port=5000 api.app:app             (production; gunicorn
                                                          needs fcntl and does
                                                          not run on Windows)
"""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
from flask import Flask, jsonify, request
from flask_cors import CORS

from nba import config
from nba.api.bundle import BundleError, StateBundle, load_current
from nba.api.teams import CODE_TO_NAME
from nba.explain.contributions import contributions, grouped, verify_reconciliation
from nba.explain.narrative import counter_case, sentence_for, uncertainty_phrase
from nba.features.assemble import FeatureUnavailable, build_matchup_vector
from nba.features.state import MatchupContext
from nba.features.state_store import state_from_dict

app = Flask(__name__)
CORS(app)

BUNDLE = None


def get_bundle():
    global BUNDLE
    if BUNDLE is None:
        BUNDLE = load_current()
    return BUNDLE


def _err(code, message, status):
    return jsonify({"error": {"code": code, "message": message,
                              "request_id": uuid.uuid4().hex[:12]}}), status


def _team_code(x):
    if isinstance(x, dict):
        return str(x.get("team") or x.get("code") or "").lower()
    return str(x or "").lower()


def _resolve(bundle, code):
    name = CODE_TO_NAME.get(code)
    if not name:
        return None
    return bundle.resolve(name)


def _confidence(p, base):
    """Distance from the BASE RATE, not from 0.5.

    A 58% home pick is barely different from always picking the home team, and
    must not read as a strong call.
    """
    d = abs(p - base)
    if d < 0.03:
        return "coin_flip"
    if d < 0.08:
        return "lean"
    if d < 0.15:
        return "clear"
    return "strong"


@app.route("/api/health", methods=["GET"])
def health():
    try:
        b = get_bundle()
    except BundleError as e:
        return _err("ModelNotLoaded", str(e), 503)
    return jsonify({"status": "healthy", "model_loaded": True,
                    "build_id": b.build_id, "teams": len(b.teams)})


@app.route("/api/model", methods=["GET"])
def model_info():
    try:
        b = get_bundle()
    except BundleError as e:
        return _err("ModelNotLoaded", str(e), 503)
    hold = b.metrics.get("holdout", {})
    elo = b.metrics.get("holdout_elo", {})
    return jsonify({
        "build_id": b.build_id,
        "model": b.meta["model"],
        "features": b.meta["feature_names"],
        "coefficients": b.meta["coefficients"],
        "train_window": b.meta["train_window"],
        "state_as_of": b.meta["state_as_of"],
        "holdout": {k: hold.get(k) for k in
                    ("n", "log_loss", "brier", "brier_skill", "ece", "auc",
                     "accuracy", "always_home")},
        "baseline_raw_elo_logloss": elo.get("log_loss"),
        "reliability": hold.get("reliability", []),
        "notes": b.meta["notes"],
    })


@app.route("/api/teams", methods=["GET"])
def teams():
    try:
        b = get_bundle()
    except BundleError as e:
        return _err("ModelNotLoaded", str(e), 503)
    out = []
    for code, name in sorted(CODE_TO_NAME.items()):
        tid = b.resolve(name)
        if tid is None:
            continue
        t = b.teams[tid]
        talent = t["talent"]
        out.append({"code": code, "team_id": tid,
                    "full_name": t["team_city"] + " " + t["team_name"],
                    "record": t["record"], "elo": round(t["elo"], 1),
                    "talent": round(talent, 2) if talent == talent else None})
    out.sort(key=lambda d: -d["elo"])
    for i, t in enumerate(out, 1):
        t["elo_rank"] = i
    return jsonify({"teams": out, "as_of": b.meta["state_as_of"]})


def _evidence_for(gid, home, away):
    table = {
        "team_strength": {"home": round(home.elo, 1), "away": round(away.elo, 1),
                          "unit": "Elo"},
        "player_talent": {"home": round(home.talent, 2), "away": round(away.talent, 2),
                          "unit": "minutes-weighted Game Score per 36"},
        "availability": {"home": round(home.avail_share, 3),
                         "away": round(away.avail_share, 3),
                         "unit": "share of projected minutes available"},
        "rotation_shape": {"home_n_rot": home.n_rot, "away_n_rot": away.n_rot,
                           "home_hhi": round(home.hhi, 3), "away_hhi": round(away.hhi, 3)},
        "rest_schedule": {"home_rest": home.rest_c, "away_rest": away.rest_c,
                          "home_b2b": bool(home.b2b), "away_b2b": bool(away.b2b)},
        "team_form": {"home": round(home.std_net, 2), "away": round(away.std_net, 2),
                      "unit": "net rating, season to date"},
    }
    return table.get(gid, {})


@app.route("/api/predict", methods=["POST"])
def predict():
    try:
        b = get_bundle()
    except BundleError as e:
        return _err("ModelNotLoaded", str(e), 503)

    data = request.get_json(silent=True) or {}
    hc = _team_code(data.get("homeTeam"))
    ac = _team_code(data.get("awayTeam"))
    if not hc or not ac:
        return _err("BadRequest", "homeTeam and awayTeam are required", 400)
    if hc == ac:
        return _err("BadRequest", "a team cannot play itself", 400)

    h_id = _resolve(b, hc)
    a_id = _resolve(b, ac)
    if h_id is None:
        return _err("UnknownTeam", "unknown team code: " + hc, 404)
    if a_id is None:
        return _err("UnknownTeam", "unknown team code: " + ac, 404)

    ov = data.get("overrides") or {}
    out_home = ov.get("homeUnavailable") or []
    out_away = ov.get("awayUnavailable") or []

    try:
        h0 = state_from_dict(b.teams[h_id], forced_out=out_home)
        a0 = state_from_dict(b.teams[a_id], forced_out=out_away)
        as_of = max(pd.Timestamp(h0.as_of), pd.Timestamp(a0.as_of))
        gd = pd.Timestamp(data["gameDate"]) if data.get("gameDate") else as_of
        if gd < as_of:
            gd = as_of
        home = state_from_dict(b.teams[h_id], as_of=gd, forced_out=out_home)
        away = state_from_dict(b.teams[a_id], as_of=gd, forced_out=out_away)
        ctx = MatchupContext(game_date=gd, home=home, away=away, game_class="2")
        x = build_matchup_vector(ctx, b.spec)
    except FeatureUnavailable as e:
        return _err("FeatureUnavailable", str(e), 422)

    p_raw = float(b.model.predict_proba(x.reshape(1, -1))[0, 1])
    p = p_raw
    if b.platt is not None:
        c = float(np.clip(p_raw, 1e-6, 1 - 1e-6))
        z = float(np.log(c / (1 - c)))
        p = float(b.platt.predict_proba(np.array([[z]]))[0, 1])

    per, base_lo, total_lo = contributions(x, b.spec, b.meta, b.platt)
    groups = grouped(per, b.spec)

    ht = b.teams[h_id]
    at = b.teams[a_id]
    hn = ht["team_city"] + " " + ht["team_name"]
    an = at["team_city"] + " " + at["team_name"]

    hs = {"elo": home.elo, "talent": home.talent, "avail_share": home.avail_share,
          "n_rot": home.n_rot, "hhi": home.hhi, "rest_c": home.rest_c,
          "b2b": home.b2b, "std_net": home.std_net}
    as_ = {"elo": away.elo, "talent": away.talent, "avail_share": away.avail_share,
           "n_rot": away.n_rot, "hhi": away.hhi, "rest_c": away.rest_c,
           "b2b": away.b2b, "std_net": away.std_net}
    for g in groups:
        g["sentence"] = sentence_for(g["id"], hs, as_, hn, an, per)
        g["evidence"] = _evidence_for(g["id"], home, away)

    hold = b.metrics.get("holdout", {})
    fold_base = hold.get("always_home", 0.55)
    favored = hn if p >= 0.5 else an

    players = []
    for side, st, tid in (("home", home, h_id), ("away", away, a_id)):
        sw = sum(s.weight for s in st.roster.players) or 1.0
        for s in sorted(st.roster.players, key=lambda q: -q.weight)[:12]:
            share = s.weight / sw
            players.append({
                "person_id": s.person_id, "name": s.name, "side": side, "team_id": tid,
                "exp_minutes": round(s.exp_min, 1), "minute_share": round(share, 4),
                "participation_rate": round(s.part, 3),
                "gs36": round(s.gs36, 2), "pm36": round(s.pm36, 2),
                "contribution": round(share * s.gs36, 3),
                "status": "user_marked_out" if s.is_forced_out else "projected_in_rotation",
            })

    return jsonify({
        "meta": {
            "build_id": b.build_id, "model": b.meta["model"],
            "state_as_of": b.meta["state_as_of"],
            "train_window": b.meta["train_window"],
            "holdout": {k: hold.get(k) for k in
                        ("n", "log_loss", "brier", "ece", "auc", "accuracy",
                         "always_home")},
            "baseline_always_home": fold_base,
            "feature_count": len(b.spec.names),
        },
        "matchup": {
            "home": {"code": hc, "team_id": h_id, "full_name": hn,
                     "record": ht["record"], "elo": round(home.elo, 1),
                     "rest_days": home.rest_c, "is_back_to_back": bool(home.b2b),
                     "last_game_date": ht.get("last_game_date")},
            "away": {"code": ac, "team_id": a_id, "full_name": an,
                     "record": at["record"], "elo": round(away.elo, 1),
                     "rest_days": away.rest_c, "is_back_to_back": bool(away.b2b),
                     "last_game_date": at.get("last_game_date")},
            "game_date": str(gd),
        },
        "probability": {
            "home": round(p, 4), "away": round(1 - p, 4),
            "calibrated": b.platt is not None,
            "calibration_method": "platt_prior_season",
            "edge_over_baseline": round(abs(p - fold_base), 4),
            "confidence_tier": _confidence(p, fold_base),
            "frequency_phrase": uncertainty_phrase(p, hn, an),
        },
        "explanation": {
            "method": "exact_logistic_contributions",
            "units": "log_odds",
            "base_value_logodds": round(base_lo, 4),
            "total_logodds": round(total_lo, 4),
            "reconciles": bool(verify_reconciliation(total_lo, p)),
            "prob_delta_note": ("group values sum exactly in log-odds; probability "
                                "deltas do NOT sum through the logistic link"),
            "groups": groups,
            "counter_case": counter_case(groups, hn, an, favored),
        },
        "players": players,
        "rotation": {
            "home": {"n_rotation": home.n_rot, "minutes_hhi": round(home.hhi, 3),
                     "talent": round(home.talent, 2),
                     "availability_share": round(home.avail_share, 3)},
            "away": {"n_rotation": away.n_rot, "minutes_hhi": round(away.hhi, 3),
                     "talent": round(away.talent, 2),
                     "availability_share": round(away.avail_share, 3)},
        },
        "limitations": [
            "No injury or inactive feed exists in this dataset. Availability is "
            "PROJECTED from each player's participation in his team's last 5 games.",
            "No stint or lineup data exists, so true on/off chemistry is not "
            "computable. Rotation continuity was measured and found to add nothing "
            "beyond availability, so it is not in the model.",
            "The model sees nothing from today: no trades, no rest decisions, no "
            "late scratches.",
            "Team state is as of " + str(b.meta["state_as_of"]) + ".",
        ],
    })


@app.route("/", methods=["GET"])
def root():
    return jsonify({"service": "NBA Game Predictor API",
                    "endpoints": ["/api/health", "/api/model", "/api/teams",
                                  "/api/predict"]})


if __name__ == "__main__":
    try:
        bundle = get_bundle()
    except BundleError as exc:
        print("FATAL: " + str(exc))
        raise SystemExit(1)
    print("Loaded bundle " + bundle.build_id + " with " + str(len(bundle.teams)) + " teams")
    app.run(host="127.0.0.1", port=5000, debug=False)
