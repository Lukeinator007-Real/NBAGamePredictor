"""Tests for the realized track record: nba/evaluate/{track_record,tiers,backtest}.py

What is pinned here:

* the tier breakdown partitions the segment, so the per-tier counts sum to the
  pooled counts exactly and the table cannot quietly drop or double-count games
* the tier bands still match the ones `api/app.py` prints, because a tier table
  cut on different boundaries from the interface is worse than no table
* the identity join: the recovered rows carry the outcomes that were scored, and
  a mismatch raises instead of producing a plausible-looking record
* the artifact is well-formed JSON with the documented keys, and the sections
  that need per-game data say so plainly when they do not have it
* the record says, in the artifact itself, that it is a backtest

No data file, model or bundle is read. The one test that touches the shipped
artifacts skips when they are not there.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from nba import paths
from nba.evaluate import artifacts, backtest, tiers, track_record

BACKEND = Path(__file__).resolve().parent.parent


# --------------------------------------------------------------------------
# Synthetic games, built so the expected answers are known by hand.
# --------------------------------------------------------------------------

def _games(n_per_season=400, seasons=(2021, 2022, 2023, 2024), seed=1):
    rng = np.random.default_rng(seed)
    rows = []
    for s in seasons:
        for i in range(n_per_season):
            p = float(rng.uniform(0.12, 0.88))
            rows.append({
                "game_id": f"002{str(s)[2:]}{i:05d}",
                "date": f"{s}-{(i % 12) + 1:02d}-{(i % 27) + 1:02d}",
                "season": s,
                "p": p,
                "y": int(rng.random() < p),
                "home_team_id": 1610612737 + (i % 30),
                "away_team_id": 1610612737 + ((i + 7) % 30),
            })
    df = pd.DataFrame(rows)
    return {
        "name": "holdout",
        "y": df.y.to_numpy(int),
        "p": df.p.to_numpy(float),
        "season": df.season.to_numpy(int),
        "game_id": df.game_id.tolist(),
        "date": df.date.tolist(),
        "home_team_id": df.home_team_id.to_numpy(int),
        "away_team_id": df.away_team_id.to_numpy(int),
        "home_code": [f"h{i % 30:02d}" for i in range(len(df))],
        "away_code": [f"a{i % 30:02d}" for i in range(len(df))],
        "home_name": [f"Home {i % 30}" for i in range(len(df))],
        "away_name": [f"Away {i % 30}" for i in range(len(df))],
    }


# --------------------------------------------------------------------------
# The tier breakdown must partition the segment.
# --------------------------------------------------------------------------

def test_tier_counts_and_correct_counts_sum_to_the_total():
    seg = _games()
    out = tiers.tier_breakdown(seg["y"], seg["p"])
    assert sum(t["n"] for t in out["tiers"]) == out["totals"]["n"] == seg["y"].size
    assert sum(t["correct"] for t in out["tiers"]) == out["totals"]["correct"]
    assert sum(t["wrong"] for t in out["tiers"]) == (out["totals"]["n"]
                                                     - out["totals"]["correct"])
    assert sum(t["share"] for t in out["tiers"]) == pytest.approx(1.0, abs=1e-4)


def test_tier_accuracy_reconciles_with_the_pooled_accuracy():
    """The pooled accuracy is the n-weighted mean of the tier accuracies. If it
    is not, the table and the headline number are measuring different things.
    """
    seg = _games(seed=4)
    out = tiers.tier_breakdown(seg["y"], seg["p"])
    pooled = track_record._core_metrics(seg["y"], seg["p"])
    weighted = sum(t["n"] * t["accuracy"] for t in out["tiers"] if t["n"])
    assert weighted / out["totals"]["n"] == pytest.approx(pooled["accuracy"],
                                                          abs=5e-4)
    assert out["totals"]["correct"] == pooled["correct"]


def test_tier_bands_partition_the_favoured_probability_with_no_gap():
    bands = [(b["p_fav_low"], b["p_fav_high"]) for b in
             tiers.tier_breakdown(np.array([1, 0]), np.array([0.7, 0.3]))["bands"]]
    assert bands[0][0] == 0.5
    assert bands[-1][1] == 1.0
    for (_lo1, hi1), (lo2, _hi2) in zip(bands, bands[1:]):
        assert hi1 == lo2


def test_tier_of_is_symmetric_about_a_half_and_monotone():
    """The adjective is a statement about the favoured side, so it must read the
    same whichever side is favoured, and it must never soften as the favourite
    gets stronger.
    """
    order = {"toss_up": 0, "slight_lean": 1, "clear": 2, "strong": 3}
    edges = [b[0] for b in tiers.PICK_STRENGTH_BANDS[:-1]]
    last = -1
    for i in range(50, 100):
        p = i / 100.0
        mirrored = round(1.0 - p, 4)
        # Both this module and api/app.py take p_fav as max(p, 1-p), so a value
        # exactly on a band edge can land one unit in the last place below it
        # when it arrives as the away side's probability (1 - 0.32 is
        # 0.6799999999999999, not 0.68). A served probability is a model output
        # and never sits exactly on a cut, so the edges themselves are excluded
        # here rather than papered over with an epsilon that would make this
        # mirror disagree with the interface.
        if all(abs(p - e) > 1e-9 for e in edges):
            assert tiers.tier_of(p) == tiers.tier_of(mirrored)
        rank = order[tiers.tier_of(p)]
        assert rank >= last
        last = rank
    assert tiers.tier_of(0.50) == "toss_up"
    assert tiers.tier_of(0.549) == "toss_up"
    assert tiers.tier_of(0.55) == "slight_lean"
    assert tiers.tier_of(0.60) == "clear"
    assert tiers.tier_of(0.68) == "strong"


def test_tier_bands_still_match_the_ones_the_api_prints():
    """A drift guard, read out of the serving source rather than by importing
    it (importing the app pulls in flask and the bundle). If this fails, one of
    the two band tables changed: make them agree again, because a realized
    accuracy cut on different boundaries from the displayed label is a
    misleading number, not a mismatched constant.

    The table moved from api/app.py to nba/api/routes/matchup.py when the
    serving layer was decomposed, and this guard SKIPPED for one run because of
    it. A skip is not a pass, so the source is a list of candidates and a
    failure to find the table anywhere is a failure rather than a skip: a drift
    guard that quietly stops running is worse than not having one.
    """
    candidates = (BACKEND / "nba" / "api" / "routes" / "matchup.py",
                  BACKEND / "api" / "app.py")
    block = None
    for path in candidates:
        if not path.is_file():
            continue
        src = path.read_text(encoding="utf-8")
        block = re.search(r"PICK_STRENGTH_BANDS\s*=\s*\((.*?)\)\n", src, re.S)
        if block:
            break
    assert block is not None, (
        "none of " + repr([p.name for p in candidates]) + " spells "
        "PICK_STRENGTH_BANDS as a literal any more, so this guard cannot read "
        "the table the API prints. Point it at wherever the table went.")
    found = re.findall(r"\(\s*([0-9.]+|float\(\"inf\"\))\s*,\s*\"([a-z_]+)\"",
                       block.group(1))
    in_app = [(float("inf") if a.startswith("float") else float(a), b)
              for a, b in found]
    mirror = [(float(hi), key) for hi, key, _label in tiers.PICK_STRENGTH_BANDS]
    assert in_app == mirror


# --------------------------------------------------------------------------
# Metrics and calibration.
# --------------------------------------------------------------------------

def test_core_metrics_report_accuracy_beside_its_own_baseline():
    seg = _games(seed=8)
    m = track_record._core_metrics(seg["y"], seg["p"])
    assert m["n"] == seg["y"].size
    assert m["accuracy_wilson_lo"] < m["accuracy"] < m["accuracy_wilson_hi"]
    assert m["always_home"] == pytest.approx(float(seg["y"].mean()), abs=5e-5)
    assert m["always_home_accuracy"] >= 0.5


def test_spiegelhalter_z_is_small_when_calibrated_and_large_when_not():
    rng = np.random.default_rng(12)
    p = rng.uniform(0.1, 0.9, 6000)
    y = (rng.random(6000) < p).astype(int)
    assert abs(track_record.spiegelhalter_z(y, p)) < 3.0
    shifted = np.clip(p - 0.10, 0.01, 0.99)
    assert track_record.spiegelhalter_z(y, shifted) > 4.0


def test_undefined_metrics_are_null_and_never_a_bare_nan_token():
    """A segment where every game went one way has no AUC and no Brier skill.
    Those must come back as JSON null: a bare NaN is not JSON, nothing in a
    browser can parse it, and this project has already shipped that bug once.
    """
    seg = _games(n_per_season=200, seasons=(2021, 2022))
    seg["y"] = np.ones_like(seg["y"])
    rec = track_record.segment_record(seg)
    assert rec["overall"]["auc"] is None
    assert rec["overall"]["brier_skill"] is None
    text = json.dumps(rec, allow_nan=False)      # raises on NaN or Infinity
    assert "NaN" not in text and "Infinity" not in text


def test_calibration_buckets_are_equal_count_and_cover_every_game():
    seg = _games(n_per_season=800)
    cal = track_record.calibration_block(seg["y"], seg["p"])
    assert cal["strategy"] == "equal_count"
    assert sum(b["n"] for b in cal["bins"]) == seg["y"].size
    assert min(b["n"] for b in cal["bins"]) >= cal["min_bin_n"]
    assert 0.0 <= cal["ece"] <= 1.0


# --------------------------------------------------------------------------
# The row-level record and the misses.
# --------------------------------------------------------------------------

def test_biggest_misses_are_wrong_calls_ranked_by_confidence():
    seg = _games(seed=21)
    rec = track_record.segment_record(seg)
    misses = rec["biggest_misses"]
    assert misses["available"] is True
    assert 0 < misses["n_listed"] <= track_record.N_BIGGEST_MISSES
    confidences = [m["p_favoured"] for m in misses["items"]]
    assert confidences == sorted(confidences, reverse=True)
    for m in misses["items"]:
        assert m["p_favoured"] >= 0.5
        called_home = m["p_home"] > 0.5
        assert called_home != bool(m["home_won"])      # it really was wrong
        assert m["favoured_side"] != m["winning_side"]
        assert m["date"] and m["home"]["name"] and m["away"]["name"]
        assert m["log_loss"] > 0.69                    # worse than a coin flip


def test_row_level_games_are_columnar_and_complete_under_the_cap():
    seg = _games(n_per_season=100)
    rec = track_record.segment_record(seg, max_rows=1000)
    games = rec["games"]
    assert games["included"] is True
    assert games["columns"] == list(track_record.GAME_COLUMNS)
    assert games["n"] == len(games["rows"]) == seg["y"].size
    assert all(len(r) == len(track_record.GAME_COLUMNS) for r in games["rows"])
    first = dict(zip(games["columns"], games["rows"][0]))
    assert first["game_id"] == seg["game_id"][0]
    assert first["date"] == seg["date"][0]
    assert first["home_code"] == seg["home_code"][0]
    assert first["home_won"] in (0, 1)
    assert 0.0 <= first["p_home"] <= 1.0


def test_row_level_games_are_written_one_row_per_line():
    """The row block is the bulk of the artifact. Indented at two spaces, json
    would put each field of each row on its own line and quadruple the file,
    so `artifacts.dumps` keeps the rows compact. If that ever stops working the
    artifact still parses, which is why it is asserted rather than eyeballed.
    """
    seg = _games(n_per_season=250)
    record = track_record.build_track_record([seg], "test_build")
    text = artifacts.dumps(record)
    indented = json.dumps(record, indent=2, allow_nan=False)
    assert json.loads(text) == json.loads(indented)      # same data either way
    rows = json.loads(text)["segments"][0]["games"]["rows"]
    assert len(rows) == seg["y"].size
    assert f'["{seg["game_id"][0]}","{seg["date"][0]}"' in text
    # One line per row rather than one per field, which is most of the file.
    assert text.count("\n") < indented.count("\n") / 3
    assert len(text) < len(indented) / 2


def test_row_level_games_are_dropped_with_a_reason_over_the_cap():
    seg = _games(n_per_season=400)
    rec = track_record.segment_record(seg, max_rows=100)
    assert rec["games"]["included"] is False
    assert rec["games"]["rows"] == []
    assert "cap" in rec["games"]["reason"]
    assert rec["overall"]["n"] == seg["y"].size      # aggregates still there


def test_trailing_windows_are_the_most_recent_games_in_date_order():
    seg = _games(n_per_season=800)
    rec = track_record.segment_record(seg)
    windows = rec["trailing_windows"]
    assert [w["window_games"] for w in windows] == [
        w for w in track_record.TRAILING_WINDOWS if w <= seg["y"].size]
    for w in windows:
        assert w["n"] == w["window_games"]
        assert w["first_date"] <= w["last_date"]
        assert w["last_date"] == max(seg["date"])
        assert 0.0 <= w["ece"] <= 1.0


def test_per_season_rows_cover_every_season_once():
    seg = _games()
    rec = track_record.segment_record(seg)
    seasons = [r["season"] for r in rec["per_season"]]
    assert seasons == sorted(set(seg["season"].tolist()))
    assert sum(r["n"] for r in rec["per_season"]) == seg["y"].size


# --------------------------------------------------------------------------
# The identity join.
# --------------------------------------------------------------------------

def _frame(seasons=(2017, 2018, 2019, 2020, 2021), n=200):
    rng = np.random.default_rng(2)
    rows = []
    for s in seasons:
        for i in range(n):
            rows.append({
                "gameId": f"002{str(s)[2:]}{i:05d}",
                "dt": pd.Timestamp(f"{s}-11-01") + pd.Timedelta(days=i % 150),
                "season_start": s,
                "game_class": "2",
                "h_win": int(rng.random() < 0.55),
                "h_teamId": 1610612737 + (i % 30),
                "a_teamId": 1610612737 + ((i + 11) % 30),
            })
    return pd.DataFrame(rows)


def test_align_segment_recovers_the_games_behind_the_pooled_vectors():
    d = _frame()
    seasons = [2021]
    idx = backtest.walk_forward_index(d, seasons)
    y = d.h_win.to_numpy(int)[idx]
    p = np.linspace(0.2, 0.8, idx.size)
    seg = backtest.align_segment("holdout", d, seasons, y, p)
    assert seg["y"].size == idx.size
    assert list(seg["game_id"]) == d.iloc[idx].gameId.tolist()
    assert seg["date"][0] == d.iloc[idx].dt.iloc[0].strftime("%Y-%m-%d")
    assert set(seg["season"].tolist()) == {2021}
    assert seg["home_code"][0].startswith("id")       # no name map supplied


def test_align_segment_refuses_a_mismatched_join():
    """The failure that would matter: predictions attributed to the wrong
    games. It must raise, not return something that looks right.
    """
    d = _frame()
    idx = backtest.walk_forward_index(d, [2021])
    y = d.h_win.to_numpy(int)[idx].copy()
    y[0] = 1 - y[0]
    with pytest.raises(backtest.AlignmentError):
        backtest.align_segment("holdout", d, [2021], y,
                               np.full(idx.size, 0.5))
    with pytest.raises(backtest.AlignmentError):
        backtest.align_segment("holdout", d, [2021], y[:-5],
                               np.full(idx.size - 5, 0.5))


def test_align_segment_skips_a_season_with_too_little_training_history():
    """`walk_forward` scores a season only when at least 500 training rows
    exist through s-2, and the recovered index has to skip exactly the same
    seasons or every prediction after the first gap is attributed to the wrong
    game. At 200 games a season, only 2021 has 600 rows behind it.
    """
    d = _frame()
    idx = backtest.walk_forward_index(d, [2019, 2020, 2021])
    assert set(d.iloc[idx].season_start.tolist()) == {2021}


def test_team_identity_maps_ids_to_the_codes_the_interface_uses():
    state = {"teams": {1610612738: {"team_city": "Boston", "team_name": "Celtics"},
                       99: {"team_city": "Nowhere", "team_name": "Nobodies"}}}
    ident = backtest.team_identity(state)
    assert ident[1610612738] == {"name": "Celtics", "city": "Boston", "code": "bos"}
    assert ident[99]["code"] == "id99"


# --------------------------------------------------------------------------
# The artifact.
# --------------------------------------------------------------------------

def test_track_record_artifact_is_well_formed_json_with_documented_keys():
    seg = _games(n_per_season=300)
    record = track_record.build_track_record(
        [seg], "test_build", protocol=artifacts.protocol_record(),
        data_snapshot_end="2025-12-07")
    back = json.loads(json.dumps(record, indent=2, allow_nan=False))
    for key in ("schema_version", "artifact", "build_id", "generated_utc",
                "record_kind", "is_live_record", "disclosure",
                "data_snapshot_end", "protocol", "segments"):
        assert key in back, key
    assert back["artifact"] == "track_record"
    assert track_record.FILENAME == "track_record.json"
    seg_out = back["segments"][0]
    for key in ("name", "source", "seasons", "n", "date_range", "overall",
                "per_season", "trailing_windows", "calibration", "by_tier",
                "biggest_misses", "games"):
        assert key in seg_out, key


def test_the_artifact_says_it_is_a_backtest_and_not_a_live_record():
    """The one claim in this file that nobody downstream may have to infer.
    Today is well past the end of the snapshot, so a reader who took this for a
    live log would be reading a year of silence as a year of accuracy.
    """
    record = track_record.build_track_record([_games(n_per_season=200)], "b")
    assert record["record_kind"] == "backtest"
    assert record["is_live_record"] is False
    text = record["disclosure"].lower()
    assert "backtest" in text and "not a live record" in text
    assert "2025-12-07" in record["disclosure"]


def test_aggregate_only_segment_states_what_it_cannot_know():
    pooled = {"label": "holdout", "n": 4913, "log_loss": 0.6173, "brier": 0.2144,
              "brier_skill": 0.1327, "ece": 0.012, "auc": 0.7086,
              "accuracy": 0.6609, "always_home": 0.553,
              "reliability": [{"bin_low": 0.5, "bin_high": 0.6,
                               "predicted_mean": 0.5502, "observed_rate": 0.5814,
                               "n": 1003}]}
    per_season = [{"label": "2021", "n": 1230, "accuracy": 0.6593,
                   "log_loss": 0.6249, "brier": 0.2173, "auc": 0.7028,
                   "always_home": 0.5439, "reliability": []}]
    seg = track_record.aggregate_only_segment("holdout", pooled, per_season)
    assert seg["source"] == "reliability_tables"
    assert seg["overall"]["accuracy"] == 0.6609
    assert seg["overall"]["correct"] == 3247          # 0.6609 * 4913, rounded
    for section in ("by_tier", "biggest_misses"):
        assert seg[section]["available"] is False
        assert "metrics.json" in seg[section]["reason"]
    assert seg["games"]["included"] is False
    assert seg["games"]["rows"] == []
    # The copied bin keeps the measured bias the review reported.
    assert seg["calibration"]["bins"][0]["bias_z"] == pytest.approx(1.99, abs=0.01)


def test_from_metrics_builds_both_artifacts_without_any_data_file():
    metrics_path = BACKEND / "artifacts"
    sample = {
        "holdout": {"label": "holdout", "n": 2460, "accuracy": 0.66,
                    "log_loss": 0.617, "brier": 0.214, "always_home": 0.553,
                    "ece": 0.012, "auc": 0.709, "brier_skill": 0.13,
                    "reliability": []},
        "holdout_per_season": [
            {"label": str(s), "n": 1230, "accuracy": 0.66, "log_loss": 0.617,
             "brier": 0.214, "auc": 0.709, "always_home": 0.553, "ece": 0.012,
             "reliability": [
                 {"bin_low": lo / 10, "bin_high": (lo + 1) / 10,
                  "predicted_mean": lo / 10 + 0.05,
                  "observed_rate": min(0.99, lo / 10 + 0.06), "n": 205}
                 for lo in range(2, 8)]}
            for s in (2021, 2022, 2023, 2024)],
    }
    track, report = artifacts.from_metrics(sample, "test_build")
    assert track and report
    assert metrics_path.exists()                   # the tree is where we think
    assert report["source"] == "reliability_tables"
    assert report["method"]["binning"]["strategy"] == "fixed_edges_merged"
    assert report["verdict"]["decision"] in ("bucket_coverage", "neither")
    json.dumps(track, allow_nan=False)
    json.dumps(report, allow_nan=False)


def test_write_json_refuses_the_protected_data_tree():
    with pytest.raises(PermissionError):
        artifacts.write_json(paths.RAW, "track_record.json", {"a": 1})


def test_read_json_returns_none_for_a_build_without_the_artifact():
    assert artifacts.read_json(BACKEND / "artifacts" / "no_such_build",
                               artifacts.TRACK_RECORD_FILENAME) is None
    assert artifacts.read_for_build("no_such_build_either",
                                    artifacts.INTERVALS_FILENAME) is None


def test_the_shipped_artifacts_parse_and_carry_their_documented_keys():
    """Integration check on whatever artifacts/CURRENT points at. Skipped when
    the bundle has no backtest artifacts, which is a legal bundle.
    """
    ptr = paths.ARTIFACTS / "CURRENT"
    if not ptr.exists():
        pytest.skip("no artifacts/CURRENT in this checkout")
    build_id = ptr.read_text(encoding="utf-8").strip()
    record = artifacts.read_for_build(build_id, artifacts.TRACK_RECORD_FILENAME)
    report = artifacts.read_for_build(build_id, artifacts.INTERVALS_FILENAME)
    if record is None and report is None:
        pytest.skip(f"build {build_id} ships no backtest artifacts")
    if record is not None:
        assert record["artifact"] == "track_record"
        assert record["is_live_record"] is False
        assert record["segments"]
        for seg in record["segments"]:
            assert seg["n"] > 0
            assert seg["source"] in ("per_game", "reliability_tables")
    if report is not None:
        assert report["artifact"] == "probability_intervals"
        assert report["buckets"]
        assert report["verdict"]["ship_band_on_estimate"] is False
        assert report["verdict"]["decision"] in ("bucket_coverage", "neither")
