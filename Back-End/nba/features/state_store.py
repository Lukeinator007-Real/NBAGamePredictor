"""Precomputed per-team serving state.

The old API re-read a 45.7MB CSV on EVERY request. This builds the ~30 rows the
API actually needs once, at training time, so a request is two dict lookups plus
pure arithmetic.

ONE VINTAGE PER STATE. This is the distinction the previous version got wrong,
so it is spelled out here in full.

Every interim table in this project is STRICTLY PRIOR by construction. The row
keyed on game i describes the state going INTO game i and deliberately excludes
game i's own result:

  * team_form.py     shift(1) then expanding/rolling, so std_net_rtg on game i
                     is the mean over games 1..i-1.
  * rotation.py      shift(1) then rolling on the team calendar, and the
                     co-appearance matrix is accumulated after the row for
                     game i is emitted, so talent, hhi, avail_share and
                     continuity_norm on game i all cover games 1..i-1.
  * elo.py           the rating stored against game i is the pre-game rating,
                     and the between-season carryover is applied lazily at a
                     team's first game of a new season.

A serving state does not describe a game that was played. It describes the state
going into the team's NEXT, UNPLAYED game. So the row for the team's last PLAYED
game is ONE GAME STALE for serving purposes, and reading it was the defect:
std_net arrived lagged by a game while the rotation aggregates (built from the
last `window` played games, inclusive) were current. Three feature families at
three different as-of points is train/serve skew by definition.

THE CONVENTION, applied to every component of every served state:

    as of AFTER the team's last played game and BEFORE its next game.

Equivalently, and this is the testable form: each component equals the value the
training pipeline would have written on the row for that team's next game, had
it been played. tests/test_state_vintage.py asserts exactly that by appending a
real next game and comparing. The values are therefore obtained by running
team_form's and rotation's OWN functions over the team's games plus one sentinel
row for the unplayed game (NEXT_GAME_ID), never by re-deriving the arithmetic
here, so the two definitions cannot drift apart.

The Elo carryover is part of the same convention and not an exception to it: it
is a deterministic function of the target season rather than new information
about the team, so applying it for a team whose next game is in a later season
keeps that team's state at a single point in its own calendar.

REST IS NOT KNOWABLE AT SNAPSHOT TIME. A team's rest and back-to-back status
depend on the NEXT game's date, which the snapshot does not have. Every per-team
dict therefore carries `schedule_known` (False in the snapshot) alongside the
placeholder rest_c / b2b and the real `last_game_date`. A caller that knows the
tipoff calls `derive_rest()`, or passes `game_date=` to `state_from_dict()`, to
get the measured values. Callers must suppress any factual rest claim while
`schedule_known` is False. See defect F1: the placeholder was previously printed
as a statement about two named teams, and left two of nine model features at a
constant zero contribution for every matchup.

SEASON ROLLOVER. The snapshot is rebuilt across the boundary between seasons, so
on the night of the league's first game one team-season holds two teams and the
other 28 hold none. Building a state only for teams with a game in the league's
latest season silently dropped those 28 from the picker. The rule now is: a
team's state is built from the latest season in which that TEAM has played, and
the state says so in its `vintage` block. Nothing is mixed across seasons; see
`serving_state_from_frames` for the three cases and their flags.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .. import config, paths
from . import team_form
from .elo import STATE_OUT as ELO_STATE
from .gameframe import load_spine
# Deliberate private import: the serving path must use the TRAINING rollup
# itself, not a second copy of its arithmetic. See the vintage note above.
from .rotation import _team_season_rollup
from .spec import FeatureSpec, default_spec
from .state import PlayerSlot, RosterState, TeamState

PLAYER_IDX = paths.INTERIM / "player_games.pkl"
ROTATION_TABLE = paths.INTERIM / "rotation.pkl"

#: Key carried by every per-team serving dict and by TeamState.display.
#: False means rest_c and b2b are ASSUMED placeholders, not measurements.
SCHEDULE_KNOWN_KEY = "schedule_known"

#: Key carried by every per-team serving dict, holding the provenance of the
#: state: which season it was built from, how many games stand behind it, and
#: whether anything about it is stale or unavailable.
VINTAGE_KEY = "vintage"

#: Key carried by every per-team serving dict and by its vintage block, holding
#: `nba.features.team_form.classify_form`'s verdict. A snapshot written before
#: this key existed does not carry it, so `state_from_dict` re-derives the
#: verdict from the stored std_net and games_played rather than assuming the
#: form layer was fine.
FORM_STATUS_KEY = "form_status"

#: gameId stamped on the sentinel row that stands in for the team's next,
#: unplayed game. It never collides with a real gameId, which is all digits.
NEXT_GAME_ID = "__next_game__"

#: One sentence, stored in the snapshot so a consumer does not have to guess.
VINTAGE_CONVENTION = (
    "every component of a team's state is measured as of after that team's last "
    "played game and before its next game, which is the row the training "
    "pipeline would write for the next game"
)

#: Decimal places the per-player roster is stored with. This is a train/serve
#: parity knob, not cosmetics: the stored roster is what state_from_dict
#: rehydrates and re-aggregates, so rounding it coarsely moves the SERVED
#: talent away from the training rollup (measured at 2.90e-4 on talent with the
#: old 2 and 3 place rounding, which is 290 times the parity tolerance below).
ROSTER_ROUND_DP = 6

#: How many seasons back to look for teams. A team that has not played inside
#: this window is not a current franchise and is not offered.
TEAM_LOOKBACK_SEASONS = 2

#: Columns carried as a unit when a rotation row has to be carried forward.
ROTATION_CARRY_COLS = ("talent", "pm_weighted", "avail_share", "n_rot", "hhi",
                       "top5_share", "continuity_norm")

#: Spine columns that identify a game rather than describe its result. The
#: sentinel row copies these and nulls everything else, so no result from the
#: last played game can leak into the next game's row.
_SENTINEL_IDENTITY_COLS = ("dt", "season_start", "teamId", "teamCity", "teamName",
                           "game_class", "home", "opponentTeamId")


def derive_rest(last_game_date, game_date) -> dict:
    """Derive rest_c and b2b for a tipoff, from the team's previous game date.

    This is the SERVING half of the rule that nba/features/rest.py applies to the
    training column. Both read the band from nba.config so there is one source of
    truth: clip the day gap to [config.REST_CLIP_LO, config.REST_CLIP_HI] and set
    b2b when the gap is config.B2B_MAX_GAP_DAYS days or fewer.

    If either date is missing the gap is not computable, so this returns the
    assumed_rest() block (schedule_known False) rather than guessing. That is a
    deliberate difference from rest.py, which fills a season opener's NaN gap
    with REST_CLIP_HI: in training the opener really has no prior game, whereas
    here a missing date means we simply do not know yet.

    Args:
        last_game_date: the team's most recent played game, or None/NaT.
        game_date: the tipoff of the game being predicted, or None/NaT.

    A gap BELOW config.REST_MIN_OBSERVED_GAP_DAYS is also not measurable, and
    for a different reason worth stating: the arithmetic is fine, but no
    training row carries it. The training column's raw minimum is 1.0 across all
    99,048 rows, because no team in this dataset plays twice on one calendar
    day, so a gap of 0 would feed the model a rest_c of 0 that nothing in the
    fit supports and would narrate a both-sides back-to-back nobody measured
    (defect F2c). Such a gap takes the assumed_rest() block with a reason.

    A gap ABOVE config.REST_CLIP_HI is NOT refused: 664 training rows have a raw
    gap above it and are clipped to 6.0, so clipping down is the behaviour the
    model was fitted with. The raw gap is reported under ``rest_days`` and the
    clipped model input under ``rest_c``, and the caller discloses the gap
    between them rather than printing the clipped number as the day count
    (defect F2a).

    Returns a dict, always with the same keys:
        schedule_known (bool): True only when BOTH dates were usable AND the gap
            is one the training distribution contains, so the values below are
            measured. False means they are assumptions and the caller must not
            state them as fact.
        rest_days (float or None): the raw, unclipped day gap. None when unknown.
        rest_c (float): the clipped model input.
        b2b (int): 0 or 1.
        reason (str or None): why the block is assumed, when it is.

    Gaps are whole CALENDAR days between the two dates, the same arithmetic
    rest.py uses (``grp["game_day"].diff().dt.days`` over normalised dates).
    """
    if last_game_date is None or game_date is None:
        return assumed_rest(last_game_date=None,
                            reason=NO_DATE_REASON)["rest"]

    last = pd.Timestamp(last_game_date)
    tip = pd.Timestamp(game_date)
    if pd.isna(last) or pd.isna(tip):
        return assumed_rest(last_game_date=None,
                            reason=NO_DATE_REASON)["rest"]

    # Whole CALENDAR days, matching rest.py's grp["game_day"].diff().dt.days.
    # A back to back is a calendar-day concept in basketball: a 7pm game followed
    # by a 5pm game the next day is 22 hours apart and is still a back to back,
    # while two games on one calendar day are zero days apart. Measuring raw
    # elapsed hours here miscoded 29.4 percent of real back to backs as rested.
    gap = float((tip.normalize() - last.normalize()).days)
    if gap < config.REST_MIN_OBSERVED_GAP_DAYS:
        return assumed_rest(
            last_game_date=last,
            reason=("the tipoff is " + _days(gap) + " after this team's last "
                    "played game, and the training data contains no gap shorter "
                    "than " + _days(config.REST_MIN_OBSERVED_GAP_DAYS)
                    + ", so there is no measured rest figure for it"))["rest"]
    return {
        SCHEDULE_KNOWN_KEY: True,
        "rest_days": gap,
        "rest_c": float(np.clip(gap, config.REST_CLIP_LO, config.REST_CLIP_HI)),
        "b2b": int(gap <= config.B2B_MAX_GAP_DAYS),
        "reason": None,
    }


def _days(n) -> str:
    """"1 day" / "0 days", so a reason string reads like English."""
    whole = int(n) if float(n) == int(n) else float(n)
    return str(whole) + (" day" if whole == 1 else " days")


#: Why the rest block is assumed when no usable pair of dates reached derive_rest.
NO_DATE_REASON = ("no tipoff date was supplied, so the gap since this team's "
                  "last played game is not computable")


def assumed_rest(last_game_date=None, reason=None) -> dict:
    """The rest block for a team whose next game is not on the schedule yet.

    Returns ``{"rest": <same shape as derive_rest>, "last_game_date": str|None}``
    with schedule_known False and rest_days None. The values are usable so the
    feature vector still builds, but the flag records that they were invented,
    and ``reason`` records why in words a caller can show a reader.
    """
    lgd = None
    if last_game_date is not None and not pd.isna(pd.Timestamp(last_game_date)):
        lgd = str(pd.Timestamp(last_game_date))
    return {
        "rest": {
            SCHEDULE_KNOWN_KEY: False,
            "rest_days": None,
            "rest_c": float(config.ASSUMED_REST_C),
            "b2b": int(config.ASSUMED_B2B),
            "reason": reason or NO_DATE_REASON,
        },
        "last_game_date": lgd,
    }


# --- Carry forward -------------------------------------------------------------

@dataclass(frozen=True)
class Carried:
    """The result of a carry-forward lookup.

    found: False means the table had no usable row at all, and `values` is then
        all NaN. A caller must branch on this rather than on the values, because
        a real row may legitimately hold NaN.
    values: one value per requested column, ALL FROM THE SAME ROW.
    source_game_id: the gameId the values came from, or None when found is False.
    """
    found: bool
    values: dict = field(default_factory=dict)
    source_game_id: object = None


def carry_forward(rows, columns, order_cols=("dt", "gameId")) -> Carried:
    """Carry one interim-table row forward, as a UNIT.

    Used when a team has no row in a given interim table at the point we need,
    which happens at a season rollover (a team-season with spine games but no
    player-game rows yet) and for a franchise whose table is simply behind.

    The invariant that makes this vintage-safe: every value returned comes from
    a SINGLE row, or they are all NaN. A column-by-column fill, taking each
    field from the most recent row that happens to have it, would manufacture a
    row that never existed and reintroduce exactly the mixed-vintage defect this
    module exists to prevent. So a NaN in the chosen row stays NaN.

    Args:
        rows: the candidate rows, already restricted to ONE team. May be None or
            empty. Not required to be sorted.
        columns: the column names to carry.
        order_cols: chronological key, most recent last. Names absent from the
            frame are ignored, so a table without `dt` is ordered by whatever
            remains.

    Returns a Carried. Never raises on an empty, unsorted or short frame.
    """
    cols = tuple(columns)
    nan_values = {c: float("nan") for c in cols}
    if rows is None or len(rows) == 0:
        return Carried(found=False, values=nan_values, source_game_id=None)

    by = [c for c in order_cols if c in rows.columns]
    ordered = rows.sort_values(by) if by else rows
    row = ordered.iloc[-1]
    values = {}
    for c in cols:
        v = row[c] if c in ordered.columns else float("nan")
        values[c] = float("nan") if pd.isna(v) else float(v)
    gid = row["gameId"] if "gameId" in ordered.columns else None
    return Carried(found=True, values=values,
                   source_game_id=None if gid is None else str(gid))


# --- The next game's row -------------------------------------------------------

def _with_next_game_sentinel(team_season_rows: pd.DataFrame) -> pd.DataFrame:
    """Append one row standing for the team's next, unplayed game.

    The sentinel copies the identity columns and NULLS every result column, so
    the strictly-prior transforms in team_form see exactly the games that have
    been played and nothing else. Its timestamp is one day after the last played
    game purely so that it sorts last.
    """
    g = team_season_rows.sort_values(["dt", "gameId"])
    last = g.iloc[-1]
    nxt = {c: (last[c] if c in _SENTINEL_IDENTITY_COLS else np.nan) for c in g.columns}
    nxt["gameId"] = NEXT_GAME_ID
    nxt["dt"] = pd.Timestamp(last["dt"]) + pd.Timedelta(days=1)
    return pd.concat([g, pd.DataFrame([nxt])], ignore_index=True)


def next_game_form(team_season_rows: pd.DataFrame) -> dict:
    """Team form as of the team's NEXT game, via team_form's own transforms.

    `team_season_rows` is the spine restricted to ONE (teamId, season_start).

    Returns ``{"std_net", "r10_pd", "games_played", "status"}``. std_net and
    r10_pd are NaN when the season is too short for team_form's own min_periods
    (3 games for the expanding mean, 5 for the 10-game rolling mean). That NaN
    is the honest answer and it is also the parity-preserving one: an
    early-season training row carries the same NaN and the spec imputes it to
    the declared prior, so a short season serves what training saw rather than
    a number carried over from a different season.

    `status` is `team_form.classify_form`'s verdict and is the thing that NaN
    alone could not say: FORM_TOO_FEW_GAMES is the honest early-season case
    above, FORM_EMPTY means the form layer produced nothing on a team-season
    that had enough games for it to, which is a defect and not a short season.
    """
    if team_season_rows is None or len(team_season_rows) == 0:
        return {"std_net": float("nan"), "r10_pd": float("nan"),
                "games_played": 0, "status": team_form.FORM_EMPTY}

    ext = _with_next_game_sentinel(team_season_rows)
    form = team_form.compute_form(ext)
    rows = form[form.gameId == NEXT_GAME_ID]
    if not len(rows):
        # The transform returned no row for the sentinel at all, which is the
        # emptiest the form layer can come back and is never a short season.
        return {"std_net": float("nan"), "r10_pd": float("nan"),
                "games_played": int(len(team_season_rows)),
                "status": team_form.FORM_EMPTY}
    row = rows.iloc[0]

    def _f(v):
        return float("nan") if pd.isna(v) else float(v)

    std_net, played = _f(row.std_net_rtg), int(row.games_played)
    return {"std_net": std_net, "r10_pd": _f(row.r10_pd),
            "games_played": played,
            "status": team_form.classify_form(std_net, played)}


def next_game_rotation(cal_games, pg_team, window: int = config.ROLL_WINDOW,
                       min_exp: float = config.MIN_EXP_MINUTES,
                       rot_w: float = config.ROTATION_MIN_WEIGHT):
    """Rotation rollup as of the team's NEXT game, via rotation's own rollup.

    `cal_games` is the team's ordered gameId calendar for one season and
    `pg_team` its player-game rows for that same team-season. The sentinel game
    is appended to the calendar and carries no player rows, so the rollup's
    shift(1) windows cover every played game including the last one, and the
    co-appearance matrix includes the last played game as well.

    Returns the rollup values for that sentinel row, or None when there are no
    player rows to roll up at all (the caller then carries a row forward).
    """
    if pg_team is None or len(pg_team) == 0 or not len(cal_games):
        return None
    cal = list(cal_games)
    sub = pg_team[pg_team.gameId.isin(set(cal))]
    if sub.empty:
        return None

    rows = _team_season_rollup(cal + [NEXT_GAME_ID], sub, window, min_exp, rot_w)
    gid, talent, pm_weighted, avail_share, n_rot, hhi, top5_share, cont, _oracle = rows[-1]
    if gid != NEXT_GAME_ID:
        raise AssertionError("the rollup must end on the sentinel row")
    return {"talent": float(talent), "pm_weighted": float(pm_weighted),
            "avail_share": float(avail_share), "n_rot": float(n_rot),
            "hhi": float(hhi), "top5_share": float(top5_share),
            "continuity_norm": float(cont)}


def next_game_elo(ratings, last_season_by_team, team_id: int, next_season: int,
                  init: float = config.ELO_INIT,
                  carryover: float = config.ELO_CARRYOVER):
    """Elo as the sequential pass would hold it at tipoff of the next game.

    elo.py applies the between-season regression lazily, at a team's first game
    of a new season, so the stored rating for a team that has not played yet in
    `next_season` is still its end-of-last-season rating. Serving that raw would
    put Elo at a different point in the calendar from the rest of the state. The
    carryover is not new information, only a deterministic function of the
    target season, so applying it here keeps the state single-vintage.

    Returns (rating, carryover_applied).
    """
    r = float(ratings.get(int(team_id), init))
    ls = None if last_season_by_team is None else last_season_by_team.get(int(team_id))
    if ls is not None and int(ls) != int(next_season):
        return float(init + carryover * (r - init)), True
    return r, False


#: datetime64 NaT as its int64 representation.
_NAT_I8 = int(np.iinfo(np.int64).min)


def _row_order_keys(dt_vals, gid_vals):
    """Comparable sort keys reproducing `sort_values(["dt", "gameId"])`.

    One tuple per row: (is_null, dt, gameId). The leading null flag reproduces
    pandas' default `na_position="last"`, and nulls then fall through to the
    gameId tie-break exactly as a two-key pandas sort does. Integers and
    strings compare far faster than Timestamp objects, which is why the
    datetime column is taken as int64 rather than iterated.
    """
    if getattr(dt_vals, "dtype", None) is not None and dt_vals.dtype.kind == "M":
        raw = dt_vals.astype("int64")
        nulls = raw == _NAT_I8
        if nulls.any():
            raw = np.where(nulls, 0, raw)
        return list(zip(nulls.tolist(), raw.tolist(), gid_vals.tolist()))
    # Object dtype, or anything else a future pandas hands back. Timestamps
    # still compare, and a null still has to sort last.
    nulls = pd.isna(dt_vals)
    return [(bool(n), 0 if n else v, g)
            for n, v, g in zip(nulls, dt_vals, gid_vals)]


def _latest_roster(pg_team, cal_games, window, min_exp):
    """Projected roster for the team's NEXT game, from its last `window` games.

    `cal_games` must END on the team's last PLAYED game, so that the window is
    inclusive of it. That makes this the next game's vintage, and it matches
    what rotation.py computes for a row whose shift(1) window ends on the same
    game. Passing a calendar that stops one game earlier is how the lagged
    vintage got in, so the parity sweep pins the two against each other.
    """
    recent = cal_games[-window:]
    if not len(recent):
        return RosterState(())
    sub = pg_team[pg_team.gameId.isin(set(recent))]
    if sub.empty:
        return RosterState(())

    # WHY THIS IS NOT A GROUPBY ANY MORE (round 2, regression 27). The previous
    # implementation called set_index twice per player and sort_values once per
    # player, which is about eight pandas calls per player on a frame of at
    # most `window` games. It cost 20 ms per call, and the train/serve parity
    # sweep that makes 8,494 of them took 172 seconds of a test loop that used
    # to take 8. This is also the serving path, so the same cost was being paid
    # 60 times per prediction.
    #
    # The arithmetic is deliberately unchanged, down to the floating-point
    # operations: each player still gets a length-`window` vector in CALENDAR
    # order with absences as zeros, and the mean is still numpy's reduction
    # over that vector, so the sums associate in exactly the same order as
    # `reindex(recent).fillna(0.0).mean()` did. The sweep and the 210 golden
    # serving vectors in tests/fixtures/serving_parity_golden.json are what
    # prove it, and both are unmoved.
    k = len(recent)
    pos = {gid: i for i, gid in enumerate(recent)}
    pids = sub["personId"].to_numpy()
    gids = sub["gameId"].to_numpy()
    mins_col = sub["minutes"].to_numpy(dtype="float64", copy=True)
    played_col = sub["played"].to_numpy(dtype="float64", copy=True)
    # fillna(0.0) ran AFTER the reindex, so a row that exists with a null in it
    # is a zero exactly as a missing game is.
    mins_col[np.isnan(mins_col)] = 0.0
    played_col[np.isnan(played_col)] = 0.0

    windows = {}
    for r in range(len(pids)):
        pid = pids[r]
        pair = windows.get(pid)
        if pair is None:
            pair = windows[pid] = (np.zeros(k), np.zeros(k))
        i = pos[gids[r]]
        pair[0][i] = mins_col[r]
        pair[1][i] = played_col[r]

    # The identifying row is the player's latest appearance in the window, by
    # (dt, gameId) with nulls last, which is what `sort_values(["dt",
    # "gameId"]).iloc[-1]` selected. The ordering key is compared directly
    # rather than by sorting the subframe once per player.
    keys = _row_order_keys(sub["dt"].to_numpy(), gids)
    best = {}
    for r in range(len(pids)):
        pid = pids[r]
        prev = best.get(pid)
        if prev is None or keys[r] > prev[0]:
            best[pid] = (keys[r], r)

    first = sub["firstName"].to_numpy()
    last_name = sub["lastName"].to_numpy()
    gs36 = sub["gs36_post"].to_numpy(dtype="float64")
    pm36 = sub["pm36_post"].to_numpy(dtype="float64")

    slots = []
    # groupby("personId") yielded players in personId order, and the sort below
    # is stable, so iterating the keys sorted keeps the display order of two
    # players on identical projected minutes exactly as it was.
    for pid in sorted(windows):
        mins, played = windows[pid]
        exp_min = float(mins.mean())
        if exp_min <= min_exp:
            continue
        r = best[pid][1]
        name = f"{first[r]} {last_name[r]}".strip()
        slots.append(PlayerSlot(person_id=int(pid), name=name,
                                exp_min=exp_min, part=float(played.mean()),
                                gs36=float(gs36[r]), pm36=float(pm36[r])))
    slots.sort(key=lambda s: -s.exp_min)
    return RosterState(tuple(slots))


# --- Assembling the snapshot ---------------------------------------------------

def serving_state_from_frames(spine: pd.DataFrame, pg: pd.DataFrame,
                              elo_ratings: dict, elo_last_season=None,
                              rotation_table=None,
                              window: int = config.ROLL_WINDOW,
                              min_exp: float = config.MIN_EXP_MINUTES,
                              rot_w: float = config.ROTATION_MIN_WEIGHT,
                              lookback_seasons: int = TEAM_LOOKBACK_SEASONS) -> dict:
    """Build the snapshot from frames already in memory. Pure, so it is testable.

    Every state is single-vintage (see the module docstring). Three rollover
    cases, each flagged rather than silently resolved:

    1. The team has played in the league's latest season. Its state is built
       from that season and `vintage.carried_forward` is False. A season only a
       game or two old simply yields NaN for the season-to-date form, which is
       what the training rows of those same games carry, and
       `vintage.form_available` records it.
    2. The team has not played in the latest season yet, but played inside the
       lookback window. Its state is built WHOLE from its own last season, which
       keeps it single-vintage, with `vintage.carried_forward` True, a reason
       string, and the Elo carryover applied because its next game is in the new
       season. This is the case the previous version dropped from the picker: 28
       teams vanished on the night of the league's first game.
    3. The team has spine games but no player-game rows for its basis season, so
       no rotation can be rolled up. One rotation row is carried forward as a
       unit (see `carry_forward`) and `vintage.rotation_source` names the game it
       came from. If nothing can be carried, the team is reported in
       `unavailable` with a reason instead of being served a hollow state.

    Returns ``{"latest_season", "teams", "unavailable", "vintage_convention"}``.
    """
    latest_season = int(spine.season_start.max())
    first_season = latest_season - int(lookback_seasons) + 1
    recent = spine[spine.season_start >= first_season]

    states: dict = {}
    unavailable: dict = {}

    for tid, team_rows in recent.groupby("teamId"):
        tid = int(tid)
        basis_season = int(team_rows.season_start.max())
        g = team_rows[team_rows.season_start == basis_season].sort_values(["dt", "gameId"])
        last = g.iloc[-1]
        cal_games = list(g.gameId)
        carried = basis_season != latest_season

        pg_team = None
        if pg is not None and len(pg):
            pg_team = pg[(pg.teamId == tid) & (pg.season_start == basis_season)]

        roster = (_latest_roster(pg_team, cal_games, window, min_exp)
                  if pg_team is not None and len(pg_team) else RosterState(()))
        rot = next_game_rotation(cal_games, pg_team, window, min_exp, rot_w)
        form = next_game_form(g)
        elo, carryover_applied = next_game_elo(elo_ratings, elo_last_season,
                                               tid, latest_season)

        reasons = []
        if carried:
            reasons.append(
                f"no games played yet in season {latest_season}, so the whole "
                f"state is this team's own state going into its next game, "
                f"carried from season {basis_season}")

        if roster.players:
            agg = roster.aggregates(rot_w)
            rotation_source = "projected_roster"
            continuity = rot["continuity_norm"] if rot else float("nan")
        else:
            # Case 3: nothing to roll up for this team-season.
            team_rot = None
            if rotation_table is not None and len(rotation_table):
                team_rot = rotation_table[rotation_table.teamId == tid]
                if "dt" not in team_rot.columns:
                    dates = spine[["gameId", "dt"]].drop_duplicates("gameId")
                    team_rot = team_rot.merge(dates, on="gameId", how="left")
            c = carry_forward(team_rot, ROTATION_CARRY_COLS)
            if not c.found:
                unavailable[tid] = (
                    f"no player-game rows and no rotation row for team {tid} in "
                    f"or before season {basis_season}, so there is no rotation "
                    f"state to serve")
                continue
            agg = {k: c.values[k] for k in
                   ("talent", "pm_weighted", "avail_share", "n_rot", "hhi", "top5_share")}
            continuity = c.values["continuity_norm"]
            rotation_source = f"carried_forward:{c.source_game_id}"
            reasons.append(
                f"no player-game rows for season {basis_season}, so the rotation "
                f"aggregates were carried forward as one row from game "
                f"{c.source_game_id}")

        form_status = form.get("status") or team_form.classify_form(
            form["std_net"], form["games_played"])
        form_available = form_status == team_form.FORM_AVAILABLE
        if form_status == team_form.FORM_TOO_FEW_GAMES:
            reasons.append(
                f"season-to-date net rating is not defined yet after "
                f"{form['games_played']} games, so the model imputes its prior")
        elif form_status == team_form.FORM_EMPTY:
            # Not a short season: the form layer had enough games and produced
            # nothing. Recorded as a defect so the API can refuse rather than
            # serve two teams asserted equal on efficiency.
            reasons.append(
                f"the form layer returned nothing for season {basis_season} "
                f"after {form['games_played']} games, so season-to-date net "
                f"rating is MISSING rather than not yet defined")

        wins = int(g.win.sum())
        losses = int(len(g) - wins)
        # The next game is unscheduled in this snapshot, so rest and b2b are not
        # knowable here. Carry the ASSUMPTION plus the flag that says so plus the
        # real last_game_date, and let a caller that knows the tipoff recompute
        # the truth with derive_rest(). Do not present the placeholder as a fact.
        assumed = assumed_rest(last_game_date=last["dt"])
        states[tid] = {
            "team_id": tid,
            "as_of": str(last["dt"]),
            "season_start": basis_season,
            "games_played": int(len(g)),
            "record": {"w": wins, "l": losses},
            "team_city": str(last.teamCity),
            "team_name": str(last.teamName),
            "elo": elo,
            SCHEDULE_KNOWN_KEY: assumed["rest"][SCHEDULE_KNOWN_KEY],
            "rest_c": assumed["rest"]["rest_c"],
            "b2b": assumed["rest"]["b2b"],
            "rest_days": assumed["rest"]["rest_days"],
            "schedule_reason": assumed["rest"]["reason"],
            "last_game_date": assumed["last_game_date"],
            "std_net": form["std_net"],
            FORM_STATUS_KEY: form_status,
            "r10_pd": form["r10_pd"],
            "continuity_norm": continuity,
            "talent": agg["talent"], "pm_weighted": agg["pm_weighted"],
            "avail_share": agg["avail_share"], "n_rot": agg["n_rot"],
            "hhi": agg["hhi"], "top5_share": agg["top5_share"],
            VINTAGE_KEY: {
                "convention": VINTAGE_CONVENTION,
                "basis_season": basis_season,
                "league_latest_season": latest_season,
                "next_game_season": latest_season,
                "games_played": int(len(g)),
                "as_of": str(last["dt"]),
                "carried_forward": bool(carried),
                "elo_carryover_applied": bool(carryover_applied),
                "form_available": bool(form_available),
                FORM_STATUS_KEY: form_status,
                "r10_available": bool(form["r10_pd"] == form["r10_pd"]),
                "rotation_source": rotation_source,
                "reason": "; ".join(reasons) if reasons else None,
            },
            "roster": [
                {"person_id": s.person_id, "name": s.name,
                 "exp_min": round(s.exp_min, ROSTER_ROUND_DP),
                 "part": round(s.part, ROSTER_ROUND_DP),
                 "gs36": round(s.gs36, ROSTER_ROUND_DP),
                 "pm36": round(s.pm36, ROSTER_ROUND_DP)}
                for s in roster.players
            ],
        }

    return {"latest_season": latest_season, "teams": states,
            "unavailable": unavailable, "vintage_convention": VINTAGE_CONVENTION}


def build_serving_state(window: int = config.ROLL_WINDOW,
                        min_exp: float = config.MIN_EXP_MINUTES) -> dict:
    """Read the interim tables and build the snapshot. See the module docstring.

    Only the spine, the player index and the Elo state are load-bearing here.
    team_form.pkl and rest.pkl are not read at all, and rotation.pkl is read
    only as the carry-forward source for a team with no player rows in its
    basis season. The reason is the vintage convention: the row this snapshot
    needs is the row for a game that has not been played, which no interim
    table contains. The values come from team_form's and rotation's own
    functions instead, so there is still exactly one definition of each.
    """
    spine = load_spine()
    pg = pd.read_pickle(PLAYER_IDX)
    rot_table = pd.read_pickle(ROTATION_TABLE) if ROTATION_TABLE.exists() else None
    elo_state = json.loads(ELO_STATE.read_text(encoding="utf-8"))
    ratings = {int(k): float(v) for k, v in elo_state["ratings"].items()}
    last_season = {int(k): int(v) for k, v in elo_state.get("last_season", {}).items()}

    return serving_state_from_frames(
        spine, pg, ratings, last_season, rotation_table=rot_table,
        window=window, min_exp=min_exp)


# --- The bundled spec contract -------------------------------------------------

class SpecMismatch(ValueError):
    """The feature spec shipped in a bundle disagrees with the live spec."""


#: Per-feature fields that are part of the contract. `description` is prose and
#: is deliberately excluded: a wording fix must not refuse to boot.
SPEC_SEMANTIC_FIELDS = ("group", "null_policy", "prior", "lo", "hi")


def read_feature_spec_json(path) -> dict:
    """Read a bundled feature_spec.json, raising SpecMismatch if it is unusable.

    Separate from the comparison so that a caller can report a missing or
    corrupt file with the same error type as a genuine mismatch.
    """
    from pathlib import Path
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8")
    except OSError as e:
        raise SpecMismatch(f"cannot read the bundled feature spec at {p}: {e}") from e
    try:
        d = json.loads(text)
    except ValueError as e:
        raise SpecMismatch(f"bundled feature spec at {p} is not valid JSON: {e}") from e
    if not isinstance(d, dict):
        raise SpecMismatch(f"bundled feature spec at {p} is not a JSON object")
    return d


def feature_spec_mismatches(bundled_spec: dict,
                            live_spec: FeatureSpec = None) -> tuple:
    """Compare a bundled feature_spec.json against the live spec.

    Args:
        bundled_spec: the parsed contents of a bundle's feature_spec.json, in
            the shape FeatureSpec.to_json() writes.
        live_spec: the spec the running process will actually build vectors
            with. Defaults to spec.default_spec().

    Returns a tuple of human-readable mismatch strings, empty when the bundle
    and the live spec agree. Compares the feature NAMES in order and, per
    feature, the fields in SPEC_SEMANTIC_FIELDS. `description` is ignored.

    This exists because a bundle records null_policy, prior, lo and hi while
    nothing ever verified them, so editing a prior or a clip bound would serve
    vectors built by a different spec than the model was trained on, with every
    existing assertion still passing.
    """
    live = default_spec() if live_spec is None else live_spec
    problems = []

    bundled_names = list(bundled_spec.get("names") or
                         [f.get("name") for f in bundled_spec.get("features", [])])
    live_names = list(live.names)
    if bundled_names != live_names:
        problems.append(
            f"feature names differ: bundle has {bundled_names}, "
            f"live spec has {live_names}")

    bundled_feats = {f.get("name"): f for f in bundled_spec.get("features", [])}
    for name in live_names:
        bf = bundled_feats.get(name)
        if bf is None:
            if name in bundled_names:
                problems.append(f"{name}: the bundle names it but carries no definition")
            continue
        lf = live.by_name(name)
        for fieldname in SPEC_SEMANTIC_FIELDS:
            want = getattr(lf, fieldname)
            got = bf.get(fieldname)
            if _spec_value_differs(got, want):
                problems.append(f"{name}.{fieldname}: bundle {got!r}, live spec {want!r}")

    for name in bundled_feats:
        if name not in live_names:
            problems.append(f"{name}: in the bundle but not in the live spec")

    return tuple(problems)


def _spec_value_differs(got, want) -> bool:
    if got is None or want is None:
        return not (got is None and want is None)
    if isinstance(want, (int, float)) and not isinstance(want, bool):
        try:
            return not np.isclose(float(got), float(want), rtol=0.0, atol=1e-12)
        except (TypeError, ValueError):
            return True
    return got != want


def verify_feature_spec(bundled_spec: dict, live_spec: FeatureSpec = None,
                        source: str = "feature_spec.json") -> None:
    """Raise SpecMismatch unless a bundled feature spec matches the live spec.

    A thin wrapper over feature_spec_mismatches for a fail-fast loader.
    `source` is used only in the message, so the error names the file.
    """
    problems = feature_spec_mismatches(bundled_spec, live_spec)
    if problems:
        raise SpecMismatch(
            f"{source} does not match the live feature spec, refusing to serve "
            f"vectors that a different spec would build:\n  " + "\n  ".join(problems))


#: The filename run_training writes the spec to inside each bundle.
FEATURE_SPEC_FILENAME = "feature_spec.json"


def verify_bundled_feature_spec(bundle_dir, live_spec: FeatureSpec = None) -> None:
    """Read `<bundle_dir>/feature_spec.json` and verify it against the live spec.

    The one-call form for a bundle loader: raises SpecMismatch (a ValueError) if
    the file is missing, unreadable, not JSON, or describes a different spec.
    """
    from pathlib import Path
    path = Path(bundle_dir) / FEATURE_SPEC_FILENAME
    verify_feature_spec(read_feature_spec_json(path), live_spec, source=str(path))


# --- Rehydration ---------------------------------------------------------------

def state_from_dict(d: dict, as_of=None, rest_c=None, b2b=None,
                    forced_out=(), game_date=None) -> TeamState:
    """Rehydrate a TeamState, applying any user 'mark out' overrides.

    Overrides flow through RosterState.aggregates, the SAME arithmetic the
    training features were built with, rather than through a parallel path.

    REST AND B2B, three cases, in precedence order:

    1. ``rest_c`` / ``b2b`` passed explicitly: used as given and treated as
       measured (schedule_known True). The caller is asserting it knows.
    2. ``game_date`` passed (and the stored last_game_date is usable): rest_c and
       b2b are DERIVED by derive_rest() from the real gap, so they match what the
       training pipeline would have computed for that tipoff. schedule_known True.
    3. Neither: the stored placeholder is used so the feature vector still
       builds, and schedule_known is False.

    Note that ``as_of`` alone does NOT trigger derivation. ``as_of`` is the
    timestamp stamped on the state, and callers legitimately pass the snapshot
    date there when no real tipoff is known; deriving from it would reintroduce
    the invented value this contract exists to prevent. Pass ``game_date``
    explicitly, and only when it is a real scheduled tipoff.

    The returned TeamState also exposes ``.form_status`` and
    ``.form_defect``. The status is `team_form.classify_form`'s verdict, taken
    from the snapshot when it recorded one and re-derived from std_net and
    games_played when it did not, so an older snapshot is not assumed to be
    fine. ``.form_defect`` is None unless the status is FORM_EMPTY, which is
    the case a caller must refuse: a NaN std_net with enough games played is a
    form layer that returned nothing, not a season three games old.

    The returned TeamState exposes, in ``.display``:
        schedule_known (bool): False means .rest_c and .b2b are assumptions.
            Suppress any sentence or field that states rest or back-to-back as
            fact when this is False.
        rest_days (float or None): raw unclipped gap, None when not known.
        last_game_date (str or None): the team's previous game.
        vintage (dict or None): the provenance block described in the module
            docstring, carrying basis_season, carried_forward, form_available
            and a reason string. None for a snapshot built before the block
            existed, which a caller should treat as unknown rather than as
            current.
    """
    out = set(int(x) for x in forced_out)
    slots = tuple(
        PlayerSlot(person_id=int(p["person_id"]), name=p["name"], exp_min=float(p["exp_min"]),
                   part=float(p["part"]), gs36=float(p["gs36"]), pm36=float(p["pm36"]),
                   is_forced_out=int(p["person_id"]) in out)
        for p in d.get("roster", [])
    )
    roster = RosterState(slots)
    agg = roster.aggregates(config.ROTATION_MIN_WEIGHT) if slots else {
        "talent": d["talent"], "pm_weighted": d["pm_weighted"],
        "avail_share": d["avail_share"], "n_rot": d["n_rot"], "hhi": d["hhi"]}

    last_game_date = d.get("last_game_date")
    if rest_c is not None or b2b is not None:
        rest = {
            SCHEDULE_KNOWN_KEY: True,
            "rest_days": None,
            "rest_c": float(d.get("rest_c", config.ASSUMED_REST_C)
                            if rest_c is None else rest_c),
            "b2b": int(d.get("b2b", config.ASSUMED_B2B) if b2b is None else b2b),
            "reason": None,
        }
    elif game_date is not None and last_game_date is not None:
        rest = derive_rest(last_game_date, game_date)
    else:
        # Fall back to whatever the snapshot stored, and trust its own flag. An
        # older snapshot without the flag is treated as NOT known, which is the
        # safe direction: it suppresses the claim rather than asserting a guess.
        rest = {
            SCHEDULE_KNOWN_KEY: bool(d.get(SCHEDULE_KNOWN_KEY, False)),
            "rest_days": d.get("rest_days"),
            "rest_c": float(d.get("rest_c", config.ASSUMED_REST_C)),
            "b2b": int(d.get("b2b", config.ASSUMED_B2B)),
            "reason": d.get("schedule_reason"),
        }

    # The form layer's verdict, preferring what the snapshot recorded and
    # re-deriving it otherwise. A snapshot written before FORM_STATUS_KEY
    # existed carries std_net and games_played, which is everything
    # classify_form needs, so an older bundle gets the same answer rather than
    # a default of "fine".
    std_net = float(d.get("std_net", float("nan")))
    games_played = int(d["games_played"])
    form_status = d.get(FORM_STATUS_KEY) or team_form.classify_form(
        std_net, games_played)

    return TeamState(
        team_id=int(d["team_id"]),
        as_of=pd.Timestamp(as_of) if as_of is not None else pd.Timestamp(d["as_of"]),
        season_start=int(d["season_start"]),
        games_played=games_played,
        elo=float(d["elo"]),
        rest_c=rest["rest_c"],
        b2b=rest["b2b"],
        std_net=std_net,
        form_status=form_status,
        talent=float(agg["talent"]), pm_weighted=float(agg["pm_weighted"]),
        avail_share=float(agg["avail_share"]), n_rot=float(agg["n_rot"]),
        hhi=float(agg["hhi"]),
        continuity_norm=float(d.get("continuity_norm", float("nan"))),
        roster=roster,
        display={"record": d.get("record"), "team_city": d.get("team_city"),
                 "team_name": d.get("team_name"), "r10_pd": d.get("r10_pd"),
                 "top5_share": d.get("top5_share"),
                 "last_game_date": last_game_date,
                 SCHEDULE_KNOWN_KEY: rest[SCHEDULE_KNOWN_KEY],
                 "rest_days": rest["rest_days"],
                 "schedule_reason": rest.get("reason"),
                 VINTAGE_KEY: d.get(VINTAGE_KEY)},
    )
