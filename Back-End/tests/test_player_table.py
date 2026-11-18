"""The Players table must agree with the model it is explaining (round 2, F7).

The defect these tests pin: `api/app.py` shared each player's minutes on
`PlayerSlot.weight`, which is zero for a slot the user marked out, and priced
the share at `gs36` rather than `effective_gs36`. Two consequences, both
measured on the shipped bundle before the fix:

  * sitting Denver's Nikola Jokic raised every one of the eleven remaining
    players' Rating points by 17.3 percent on unchanged projected minutes;
  * the rows then summed to 12.09 against a model talent of 11.42, and the
    panel caption reported -0.67 coming from "players outside this list" when
    Denver has exactly 12 slots and the list was complete.

Half of this file is pure and runs in any clone. The other half goes through
the real route and skips without the artifact bundle.
"""
from __future__ import annotations

import pytest

from nba import config
from nba.features.state import PlayerSlot, RosterState

app_module = None
IMPORT_PROBLEM = None
try:
    from api import app as app_module          # noqa: F401  (namespace package)
except Exception as exc:                        # pragma: no cover - env dependent
    IMPORT_PROBLEM = f"{type(exc).__name__}: {exc}"

BUNDLE_PROBLEM = None
if app_module is None:
    BUNDLE_PROBLEM = IMPORT_PROBLEM
else:
    try:
        app_module.get_bundle()
    except Exception as exc:
        BUNDLE_PROBLEM = f"{type(exc).__name__}: {exc}"

needs_app = pytest.mark.skipif(
    app_module is None,
    reason=f"api.app could not be imported ({IMPORT_PROBLEM})")

needs_bundle = pytest.mark.skipif(
    BUNDLE_PROBLEM is not None,
    reason=f"artifact bundle unavailable, so the API cannot serve ({BUNDLE_PROBLEM})")


class _Side:
    """Just enough of TeamState for _player_rows: a roster."""

    def __init__(self, roster):
        self.roster = roster


def _roster(n, out_ids=()):
    """n slots with descending minutes and ratings, some of them sat."""
    return RosterState(tuple(
        PlayerSlot(person_id=100 + k, name=f"Player {k}",
                   exp_min=34.0 - 2.0 * k, part=1.0,
                   gs36=24.0 - 1.2 * k, pm36=6.0 - 0.5 * k,
                   is_forced_out=(100 + k) in out_ids)
        for k in range(n)))


def _rows_and_talent(n, out_ids=()):
    st = _Side(_roster(n, out_ids))
    totals = {}
    rows = app_module._player_rows("home", st, 1, totals)
    talent = st.roster.aggregates(config.ROTATION_MIN_WEIGHT)["talent"]
    return rows, totals["home"], talent


# --------------------------------------------------------------------------
# Pure. These are the assertions that fail on the pre-fix arithmetic.
# --------------------------------------------------------------------------

@needs_app
@pytest.mark.parametrize("n", [5, 12, 18])
def test_the_rating_points_column_sums_to_the_talent_the_model_used(n):
    rows, totals, talent = _rows_and_talent(n)
    total = sum(r["contribution"] for r in rows)
    assert total == pytest.approx(talent, abs=5e-3), (
        f"{n} slots: rows sum to {total} against a model talent of {talent}")
    assert totals["n_slots"] == n


@needs_app
@pytest.mark.parametrize("n", [5, 12, 18])
def test_the_column_still_sums_after_a_mark_out(n):
    """THE DEFECT. Pre-fix, 12 slots summed to 12.09 against a talent of 11.42."""
    rows, _, talent = _rows_and_talent(n, out_ids=(100,))
    total = sum(r["contribution"] for r in rows)
    assert total == pytest.approx(talent, abs=5e-3), (
        f"{n} slots with one player out: rows sum to {total} against {talent}")


@needs_app
def test_a_mark_out_leaves_every_other_row_untouched():
    """Pre-fix, every remaining row rose by the same 17.3 percent factor."""
    before, _, _ = _rows_and_talent(12)
    after, _, _ = _rows_and_talent(12, out_ids=(100,))
    by_id = {r["person_id"]: r for r in before}
    moved = []
    for r in after:
        b = by_id.get(r["person_id"])
        if b is None or r["person_id"] == 100:
            continue
        if (r["minute_share"] != b["minute_share"]
                or r["contribution"] != b["contribution"]):
            moved.append((r["name"], b["contribution"], r["contribution"]))
    assert not moved, (
        "marking one player out moved other players' rows, which tells the "
        "reader his team-mates got better: " + repr(moved))


@needs_app
def test_the_sat_player_keeps_his_minutes_and_loses_his_rating():
    rows, totals, _ = _rows_and_talent(12, out_ids=(100,))
    sat = next(r for r in rows if r["person_id"] == 100)
    assert sat["status"] == "user_marked_out"
    assert sat["minute_share"] > 0.0, (
        "minutes are conserved: a sat player's minutes are played by somebody")
    assert sat["gs36"] == pytest.approx(24.0, abs=0.01)
    assert sat["effective_gs36"] == pytest.approx(config.REPLACEMENT_GS36, abs=0.01)
    assert totals["n_marked_out"] == 1


@needs_app
def test_a_sat_player_keeps_his_row_instead_of_sorting_off_the_table():
    """Sorting on `weight` sent a sat player to the end and off the top 12."""
    rows, _, _ = _rows_and_talent(18, out_ids=(100,))
    assert any(r["person_id"] == 100 for r in rows)


@needs_app
def test_minute_share_is_sent_and_is_the_share_the_rating_uses():
    rows, totals, _ = _rows_and_talent(12)
    for r in rows:
        assert r["minute_share"] is not None
        assert r["contribution"] == pytest.approx(
            r["minute_share"] * r["effective_gs36"], abs=5e-3)
    assert sum(r["minute_share"] for r in rows) == pytest.approx(1.0, abs=5e-4)
    assert totals["n_not_listed"] == 0


@needs_app
def test_a_long_roster_gets_one_visible_row_for_the_minutes_not_listed():
    rows, totals, talent = _rows_and_talent(18)
    extra = [r for r in rows if r["status"] == app_module.UNLISTED_STATUS]
    assert len(extra) == 1, "a roster longer than the table needs exactly one"
    assert extra[0]["person_id"] is None
    assert totals["n_not_listed"] == 6
    assert extra[0]["contribution"] == pytest.approx(
        totals["not_listed_contribution"], abs=5e-4)
    assert sum(r["contribution"] for r in rows) == pytest.approx(talent, abs=5e-3)


# --------------------------------------------------------------------------
# Through the real route, on the shipped bundle.
# --------------------------------------------------------------------------

@pytest.fixture()
def client():
    app_module.app.config.update(TESTING=True)
    return app_module.app.test_client()


def _predict(client, home, away, overrides=None):
    body = {"homeTeam": home, "awayTeam": away}
    if overrides is not None:
        body["overrides"] = overrides
    resp = client.post("/api/predict", json=body)
    assert resp.status_code == 200, resp.get_data(as_text=True)[:400]
    return resp.get_json()


@needs_app
@needs_bundle
def test_the_live_payload_reconciles_for_every_team(client):
    """Swept over the whole league, both sides, with and without a mark-out."""
    from nba.api.teams import CODE_TO_NAME

    codes = sorted(CODE_TO_NAME)
    for i, hc in enumerate(codes):
        ac = codes[(i + 1) % len(codes)]
        if hc == ac:
            continue
        body = _predict(client, hc, ac)
        for side in ("home", "away"):
            rows = [p for p in body["players"] if p["side"] == side]
            if not rows:
                continue
            talent = body["rotation"][side]["talent"]
            total = sum(r["contribution"] for r in rows)
            assert total == pytest.approx(talent, abs=0.02), (
                f"{hc} vs {ac}, {side}: rows sum to {total} against {talent}")


@needs_app
@needs_bundle
def test_sitting_the_best_player_does_not_improve_his_team_mates(client):
    """The Denver / Jokic case from the review, through the real route."""
    body = _predict(client, "DEN", "BOS")
    rows = [p for p in body["players"] if p["side"] == "home"]
    best = max(rows, key=lambda r: r["contribution"])

    after = _predict(client, "DEN", "BOS",
                     {"homeUnavailable": [best["person_id"]]})
    rows2 = [p for p in after["players"] if p["side"] == "home"]
    talent2 = after["rotation"]["home"]["talent"]

    assert sum(r["contribution"] for r in rows2) == pytest.approx(talent2, abs=0.02)
    before_by_id = {r["person_id"]: r for r in rows}
    for r in rows2:
        if r["person_id"] in (None, best["person_id"]):
            continue
        b = before_by_id.get(r["person_id"])
        if b is None:
            continue
        assert r["contribution"] == pytest.approx(b["contribution"], abs=5e-3), (
            r["name"] + " got better when a team-mate sat")


@needs_app
@needs_bundle
def test_the_payload_carries_the_table_reconciliation(client):
    body = _predict(client, "DEN", "BOS")
    for side in ("home", "away"):
        table = body["rotation"][side]["table"]
        assert table is not None
        assert table["replacement_gs36"] == pytest.approx(
            config.REPLACEMENT_GS36, abs=0.01)
        assert table["n_listed"] <= app_module.PLAYERS_PER_SIDE
        assert table["listed_minute_share"] is not None
