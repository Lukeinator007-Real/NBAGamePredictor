"""Rebuilding the serving state as it stood the day before tipoff.

THE CUTOFF

One rule, applied to every reconstruction: cut at midnight at the start of the
tipoff's calendar date, and keep only rows strictly before it. So the state
sees games played on strictly earlier days and nothing else, which is what
"the state the server held the day before the game" means.

Midnight rather than the tipoff instant is deliberate. Spine timestamps carry a
tip time (20:00, 19:00 and so on), so cutting at the instant would admit other
teams' games played earlier the same evening. Those cannot touch either side's
own form or rotation (a team plays at most once a day, and the harness refuses a
game where that is not true), but they do move other teams' Elo, which makes
the boundary depend on tip times rather than on days. A day boundary is the
honest reading of the chair's request and is stable.

THE EQUIVALENCE THAT MAKES THIS FAST

`serving_state_from_frames` builds a state for every team in its spine, and the
rollup per team is the expensive part. A replay only needs the two sides, so the
spine and the player index are restricted to them. That restriction is
observationally equivalent to passing the whole league ONLY IF the league wide
quantity the builder derives from its spine, `latest_season`, is unchanged, and
if each side's own basis season is unchanged. Both are asserted per game rather
than assumed, and a game that fails either assertion is skipped with a reason
rather than silently reconstructed from a different vintage.

Elo is the exception and is never restricted: it is a sequential league wide
pass, so it is recomputed over EVERY team's games before the cutoff. That also
removes the obvious leak, since `data/interim/elo_state.json` holds end of
history ratings and serving them for a 2022 game would be a lookahead of three
seasons.

WHAT IS NOT RECONSTRUCTED

The user override surface (marking a player out) is not replayed. A historical
game has no override, and the question this harness answers is what the server
would have said about the matchup as it stood, so every state is built with no
forced absences. `tests/test_train_serve_parity.py` and
`tests/test_roster_math.py` cover the override arithmetic.
"""
from __future__ import annotations

import json
from contextlib import contextmanager
from dataclasses import dataclass, replace as _dc_replace
from pathlib import Path

import pandas as pd

from .. import bundle_format, config, paths
from ..features import assemble, elo as elo_mod, gameframe, rest as rest_mod
from ..features import rotation as rot_mod, state_store, team_form as form_mod
from ..features.assemble import build_matchup_vector
from ..features.gameframe import to_game_frame
from ..features.spec import FeatureSpec, default_spec
from ..features.state import MatchupContext
from ..features.state_store import serving_state_from_frames, state_from_dict
from .leakguard import assert_strictly_prior

#: One sentence, stored in every report so a reader never has to guess what
#: "as of" meant.
CUTOFF_RULE = (
    "the state is cut at midnight at the start of the tipoff date, so it is "
    "built from games played on strictly earlier calendar days and from "
    "nothing else; this is the state the server would have held the day before "
    "the game"
)


#: The serving contract under test: a caller that knows the real tipoff derives
#: rest and b2b from it instead of serving the snapshot's placeholder. This is a
#: module level toggle only so that `nba.replay.defects` can flip it to
#: reproduce defect F1 and show the harness still catches it. Nothing else may
#: change it, and `serve_matchup` takes an explicit argument for ordinary use.
DERIVE_REST_FROM_TIPOFF = True


class ReplayUnavailable(Exception):
    """This game cannot be replayed honestly. Carries the reason for the report."""


# ---------------------------------------------------------------------------
# Source frames.
# ---------------------------------------------------------------------------

#: Interim files the harness reads, and the module attribute each one is bound
#: to. `redirect_interim` rebinds exactly these, so a checkout whose own
#: `data/interim` is empty can replay against another checkout's copy without
#: any module growing a second definition of where its input lives.
_INTERIM_BINDINGS = (
    (gameframe, "SPINE", "team_games.pkl"),
    (rest_mod, "OUT", "rest.pkl"),
    (form_mod, "OUT", "team_form.pkl"),
    (rot_mod, "OUT", "rotation.pkl"),
    (rot_mod, "PLAYER_IDX", "player_games.pkl"),
    (elo_mod, "OUT", "elo.pkl"),
    (elo_mod, "STATE_OUT", "elo_state.json"),
    (state_store, "PLAYER_IDX", "player_games.pkl"),
    (state_store, "ROTATION_TABLE", "rotation.pkl"),
    (state_store, "ELO_STATE", "elo_state.json"),
)

#: The two files the serving reconstruction cannot do without.
SERVING_INPUTS = ("team_games.pkl", "player_games.pkl")

#: Everything the TRAINING replay needs on top of those two.
TRAINING_INPUTS = ("rest.pkl", "team_form.pkl", "rotation.pkl", "elo.pkl")


@contextmanager
def redirect_interim(interim):
    """Point the feature modules' interim file constants at `interim`.

    READ ONLY by construction: this harness never writes an interim file, and
    `nba.paths.assert_writable` still protects the preserved data tree. The
    redirect exists so a worktree or a CI job can replay against a checkout
    that has the 160 MB of pickles without copying them and without this
    package growing its own loader for each table, which would be a second
    definition of each file's location.

    `None` is a no op, so the default path stays `nba.paths.INTERIM`.
    """
    if interim is None:
        yield paths.INTERIM
        return
    root = Path(interim)
    saved = [(mod, attr, getattr(mod, attr)) for mod, attr, _ in _INTERIM_BINDINGS]
    try:
        for mod, attr, filename in _INTERIM_BINDINGS:
            setattr(mod, attr, root / filename)
        yield root
    finally:
        for mod, attr, value in saved:
            setattr(mod, attr, value)


def missing_inputs(interim, names) -> list:
    """Which of `names` is absent from `interim`. Drives a clean skip."""
    root = Path(paths.INTERIM if interim is None else interim)
    return [n for n in names if not (root / n).exists()]


@dataclass(frozen=True)
class Frames:
    """The source tables, loaded once and reused across every sampled game.

    `spine` is the team game spine and `pg` the player game index. Nothing else
    is needed for the SERVING side: the serving state is deliberately rebuilt
    from `team_form`'s and `rotation`'s own functions rather than read out of
    their output tables, because the row it needs is the row for a game that has
    not been played, which no interim table contains.
    """
    spine: pd.DataFrame
    pg: pd.DataFrame
    interim: object = None

    def replace(self, **kw) -> "Frames":
        """A copy with some frames swapped. Used by the leak guard's trials."""
        return _dc_replace(self, **kw)


def load_frames(interim=None) -> Frames:
    """Read the spine and the player index. Raises `ReplayUnavailable` if absent."""
    with redirect_interim(interim) as root:
        gone = missing_inputs(root, SERVING_INPUTS)
        if gone:
            raise ReplayUnavailable(
                "the serving replay needs " + ", ".join(SERVING_INPUTS)
                + " under " + str(root) + " and these are missing: "
                + ", ".join(gone) + ". They are built by "
                "`python -m nba.features.spine` and "
                "`python -m nba.features.player_index`, and they are not in "
                "git. Pass --interim to point at a checkout that has them.")
        spine = gameframe.load_spine()
        pg = pd.read_pickle(state_store.PLAYER_IDX)
    return Frames(spine=spine, pg=pg, interim=None if interim is None else Path(interim))


# ---------------------------------------------------------------------------
# The cutoff.
# ---------------------------------------------------------------------------

def cutoff_for(tipoff) -> pd.Timestamp:
    """Midnight at the start of the tipoff's calendar date. See `CUTOFF_RULE`."""
    return pd.Timestamp(tipoff).normalize()


# ---------------------------------------------------------------------------
# The reconstruction.
# ---------------------------------------------------------------------------

def reconstruct_snapshot(frames: Frames, as_of, sides,
                         window: int = config.ROLL_WINDOW,
                         min_exp: float = config.MIN_EXP_MINUTES,
                         rot_w: float = config.ROTATION_MIN_WEIGHT) -> dict:
    """The serving snapshot for `sides` as it stood at `as_of`.

    Args:
        frames: the source tables, which carry the WHOLE history. Cutting them
            is this function's job and the leak guard checks the result.
        as_of: the exclusive cutoff from `cutoff_for`.
        sides: the two team ids being replayed.
        window, min_exp, rot_w: the rotation knobs, defaulted from `nba.config`
            so a replay uses the same ones the build used.

    Returns the snapshot `build_serving_state` would have produced, restricted
    to `sides`. Raises `ReplayUnavailable` when the restriction would not be
    equivalent to the whole league, or when a side has no servable state.
    Raises `LeakGuardError` if any frame reaching the builder holds a post
    cutoff row, which would be a defect in this function.
    """
    as_of = pd.Timestamp(as_of)
    sides = [int(s) for s in sides]

    spine_cut = frames.spine.loc[frames.spine.dt < as_of]
    if spine_cut.empty:
        raise ReplayUnavailable(f"no games at all before {as_of.date()}")

    league_latest_season = int(spine_cut.season_start.max())

    # Elo is a sequential LEAGUE WIDE pass, so it is recomputed over every
    # team's games before the cutoff. The stored elo_state.json is end of
    # history and must never be used here.
    games_cut = to_game_frame(spine_cut)
    assert_strictly_prior("the game frame handed to compute_elo", games_cut, as_of)
    _, elo_state = elo_mod.compute_elo(games_cut)
    ratings = {int(k): float(v) for k, v in elo_state["ratings"].items()}
    last_season = {int(k): int(v) for k, v in elo_state["last_season"].items()}

    spine_sides = spine_cut.loc[spine_cut.teamId.isin(sides)]
    # The equivalence assertion behind the restriction, checked per side rather
    # than assumed: the builder reads `latest_season` off the spine it is given,
    # and each team's basis season is that team's own latest. Both must match
    # what the whole league's spine would have produced.
    for tid in sides:
        own = spine_sides.loc[spine_sides.teamId == tid]
        if own.empty:
            raise ReplayUnavailable(
                f"team {tid} has no games before {as_of.date()}")
        if int(own.season_start.max()) != league_latest_season:
            raise ReplayUnavailable(
                f"team {tid} has not played in season {league_latest_season} "
                f"before {as_of.date()}, so restricting the spine to the two "
                f"sides would change the builder's latest_season and the "
                f"Elo carryover with it")

    pg_cut = frames.pg.loc[(frames.pg.dt < as_of) & (frames.pg.teamId.isin(sides))]

    assert_strictly_prior("the spine handed to the state builder", spine_sides, as_of)
    assert_strictly_prior("the player index handed to the state builder", pg_cut, as_of)

    snapshot = serving_state_from_frames(
        spine_sides, pg_cut, ratings, last_season, rotation_table=None,
        window=window, min_exp=min_exp, rot_w=rot_w)

    if int(snapshot["latest_season"]) != league_latest_season:
        raise ReplayUnavailable(
            f"the restricted spine produced latest_season "
            f"{snapshot['latest_season']} where the whole league gives "
            f"{league_latest_season}")
    for tid in sides:
        if tid not in snapshot["teams"]:
            reason = (snapshot.get("unavailable") or {}).get(
                tid, "the builder served no state for this team")
            raise ReplayUnavailable(f"team {tid}: {reason}")
    return snapshot


def through_bundle_format(snapshot: dict, build_id=None) -> dict:
    """Round trip the snapshot through the checksummed text bundle format.

    This is not ceremony. The state the API reads has been through
    `serving_state_to_payload`, strict JSON and back, and that passage is where
    a precision defect lives: the per player roster stored at 2 decimal places
    moved served talent by 2.90e-4, which is 290 times the parity tolerance,
    and no training side test could see it. Replaying the in memory snapshot
    would measure a state nobody serves.

    The checksum is verified on the way back in, so a report can state that the
    state it scored was a valid bundle document.
    """
    payload = bundle_format.serving_state_to_payload(snapshot)
    doc = bundle_format.build_envelope(bundle_format.KIND_STATE, payload,
                                       build_id=build_id)
    # allow_nan=False, exactly as the writer does: a bare NaN token is not JSON
    # and the encoder must have replaced every one of them already.
    text = json.dumps(doc, allow_nan=False)
    decoded, _ = bundle_format.open_envelope(
        json.loads(text), bundle_format.KIND_STATE, source="<replay>",
        verify_checksum=True)
    return bundle_format.serving_state_from_payload(decoded, source="<replay>")


def snapshot_fingerprint(snapshot: dict) -> str:
    """A byte stable sha256 of the bundle payload, for the leak guard's trials."""
    payload = bundle_format.serving_state_to_payload(snapshot)
    return bundle_format.payload_checksum(bundle_format.encode_values(payload))


def serve_matchup(served: dict, home_id: int, away_id: int, tipoff,
                  spec: FeatureSpec = None, game_class: str = config.CLASS_REGULAR,
                  derive_rest: bool = None):
    """Assemble and return the matchup vector the API would have built.

    Mirrors `api/app.py` exactly: rehydrate each side with `state_from_dict`,
    stamping `as_of` at the tipoff and passing `game_date` so rest and b2b are
    DERIVED from the real gap rather than left at the placeholder, then build
    the vector with the one pure builder. No override is applied; see the module
    docstring.

    `derive_rest` defaults to `DERIVE_REST_FROM_TIPOFF`. Setting it False serves
    the snapshot's placeholder instead, which is defect F1 and exists here only
    so `nba.replay.defects` can show the harness catches it.

    Returns `(x, home_state, away_state)`.
    """
    spec = default_spec() if spec is None else spec
    tipoff = pd.Timestamp(tipoff)
    if derive_rest is None:
        derive_rest = DERIVE_REST_FROM_TIPOFF
    game_date = tipoff if derive_rest else None
    teams = served["teams"]
    home = state_from_dict(teams[int(home_id)], as_of=tipoff, game_date=game_date)
    away = state_from_dict(teams[int(away_id)], as_of=tipoff, game_date=game_date)
    ctx = MatchupContext(game_date=tipoff, home=home, away=away,
                         game_class=str(game_class))
    return build_matchup_vector(ctx, spec), home, away


def replay_serving_vector(frames: Frames, tipoff, home_id: int, away_id: int,
                          spec: FeatureSpec = None, build_id=None,
                          game_class: str = config.CLASS_REGULAR):
    """The whole serving path for one game, from source frames to a vector.

    Source frames in, matchup vector out, with the cut, the leak assertions,
    the Elo recompute, the bundle format round trip and the API's own
    rehydration in between. This is the callable the leak guard perturbs, which
    is why it starts at the uncut frames rather than at a snapshot.
    """
    as_of = cutoff_for(tipoff)
    snapshot = reconstruct_snapshot(frames, as_of, (home_id, away_id))
    served = through_bundle_format(snapshot, build_id=build_id)
    x, home, away = serve_matchup(served, home_id, away_id, tipoff, spec,
                                  game_class=game_class)
    return x, snapshot, served, home, away


# ---------------------------------------------------------------------------
# The training replay, for the comparison.
# ---------------------------------------------------------------------------

def training_vectors(game_ids, spec: FeatureSpec = None, interim=None):
    """The TRAINING replay's feature vectors for `game_ids`.

    Built by `nba.features.assemble.build_training_frame` and
    `matrix_from_frame`, called verbatim, because the point of the comparison is
    that the serving path is measured against the training path AS IT IS rather
    than against a restatement of it.

    Returns `(frame, X, keep)` where `frame` is the per game training rows in
    the order they were scored, `X` their vectors and `keep` the mask
    `matrix_from_frame` set False for a row whose REQUIRED features were
    unavailable. That mask is the drop a reviewer noted is never measured, so it
    is returned rather than applied.
    """
    spec = default_spec() if spec is None else spec
    wanted = [str(g) for g in game_ids]
    with redirect_interim(interim) as root:
        gone = missing_inputs(root, SERVING_INPUTS + TRAINING_INPUTS)
        if gone:
            raise ReplayUnavailable(
                "the training replay needs " + ", ".join(gone) + " under "
                + str(root) + ", built by `python -m nba.features.rest`, "
                "`team_form`, `rotation` and `elo`")
        frame = assemble.build_training_frame()
    frame = frame.loc[frame.gameId.astype(str).isin(set(wanted))].copy()
    frame["_order"] = frame.gameId.astype(str).map({g: i for i, g in enumerate(wanted)})
    frame = frame.sort_values("_order").drop(columns="_order").reset_index(drop=True)
    X, keep = assemble.matrix_from_frame(frame, spec)
    return frame, X, keep
