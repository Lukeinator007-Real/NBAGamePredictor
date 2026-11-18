"""Rebuild the committed leakage-control fixture from the real data.

WHY THIS EXISTS. Every control in tests/test_no_leakage.py used to be gated on
data/interim/team_games.pkl, which is gitignored, so the detector validation
against the old leaking artifact, the two-pass constancy check, the Elo
pre-game recomputation and the permutation controls executed only on the one
machine that has the OneDrive data. Those are the four checks that stand
between this project and the defect class it was rebuilt to eliminate, and they
were the one load-bearing guarantee with no CI. This script produces a small,
deterministic slice that is committed, so the controls run on every checkout,
and the full frame is still used as well wherever it is present.

WHAT IT PRODUCES, under tests/fixtures/leakage/:

  spine.csv.gz              the team-game spine for a sample of games
  rotation.csv.gz           the rotation rollup rows for the same games
  rest.csv.gz               the REAL rest rows for the same team-games
  legacy_engineered.csv.gz  a narrow slice of the OLD pipeline's output
  MANIFEST.json             what was taken, from where, and with which seed

team_form.pkl and elo.pkl are NOT committed, because both are functions of the
RESULTS in the spine, and the source-permutation control has to be able to
recompute them from permuted results;
`nba.features.assemble.build_derived_tables` does exactly that. Keeping them
out also keeps the fixture small and makes the tests exercise the real
derivation rather than a frozen copy of its output.

rest IS committed, and the asymmetry is deliberate. Rest is derived from the
SCHEDULE and carries no result, so permuting outcomes cannot change it and the
real values stay correct for every frame built here. Recomputing it over
sampled games does not: measured, a sampled calendar puts almost every gap past
the 6-day clip, so rest_c sits at 6.0 for nearly every row and comes out
constant within 6.1 percent of (team, season) groups, which trips the constancy
control for a reason that has nothing to do with leakage.

What is left is a miniature league, not a replica: form and Elo recomputed over
sampled games differ from the shipped values, and the sparse calendar leaves
each team's first few sampled games inside the expanding mean's warm-up, so
D_std_net's imputation rate on the fixture is about 0.24 against 0.0409 on the
real frame. That is fine, because every control here is a structural statement
(does this column vary within a team-season, is this rating computable from
earlier games only, can the model beat the base rate on permuted outcomes)
rather than a claim about a number.

Run, from Back-End, on a machine that has the data:

    python tests/fixtures/build_leakage_fixture.py
    python tests/fixtures/build_leakage_fixture.py --interim <dir> --legacy <csv>

Nothing here writes anywhere near data/raw or data/processed: the inputs are
opened read only and the outputs go under tests/fixtures/leakage/.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from nba import config, paths                                   # noqa: E402

OUT_DIR = HERE / "leakage"

#: Seasons taken. Six consecutive seasons is the minimum that lets
#: `walk_forward` run two folds: for test season s it fits on s-2 and earlier
#: and calibrates on s-1, so six seasons give test folds at the fifth and the
#: sixth. They sit inside the VALIDATION block on purpose, so no fixture
#: built from this script can be read as a holdout result.
SEASONS = (2015, 2016, 2017, 2018, 2019, 2020)

#: Games kept per season. 240 of about 1,230 keeps every (team, season) group
#: at roughly 16 games, which is far more than the 3 the expanding mean needs
#: and more than enough for the constancy detector to have something to see,
#: while leaving `walk_forward` 720 training rows at the first fold (its own
#: floor is 500) and 240 test rows (its floor is 100).
GAMES_PER_SEASON = 240

#: Fixed, and recorded in the manifest, so the fixture is reproducible.
SEED = 20261119

#: Float precision in the committed CSVs. Four decimals on a rate near 1 and
#: on a rating near 1500 is far finer than any assertion here looks at, and it
#: roughly halves the compressed size.
ROUND_DP = 4

#: gzip with the modification time zeroed. Gzip stores an mtime in its header,
#: so the default settings make every rebuild of unchanged content produce
#: different bytes and therefore a diff in a committed file. Measured: two
#: consecutive runs of this script gave four different checksums with identical
#: contents. mtime 0 makes the output a function of the data alone.
GZIP = {"method": "gzip", "mtime": 0}

#: Columns taken from the spine. Everything the derived chain and the join
#: need, and nothing else: the four-factor rates feed team_form, teamScore and
#: arenaId feed Elo through to_game_frame, and the identity columns feed every
#: groupby.
SPINE_COLS = (
    "gameId", "dt", "season_start", "game_class", "teamId", "teamCity",
    "teamName", "opponentTeamId", "home", "win", "teamScore", "opponentScore",
    "arenaId", "attendance", "point_diff", "ortg", "drtg", "net_rtg",
    "eFG", "TOVpct", "ORBpct", "FTr",
)

#: Columns taken from the rotation rollup. `talent_oracle` is deliberately
#: excluded: it is a backtest diagnostic that must never reach a feature
#: vector, so it must not reach a fixture either.
ROTATION_COLS = (
    "gameId", "teamId", "season_start", "talent", "pm_weighted", "avail_share",
    "n_rot", "hhi", "top5_share", "continuity_norm",
)

#: Columns taken from the real rest table. See the module docstring for why
#: this one table is committed rather than recomputed.
REST_COLS = ("gameId", "teamId", "rest_days", "rest_c", "b2b",
             "games_in_last_4", "games_in_last_7")

#: How many columns of each legacy family to keep. The detector validation
#: needs enough known-leaking columns for its hit-rate assertion to mean
#: something and enough correctly-shifted ones to catch a false positive; it
#: does not need all 1,157 columns of a file this fixture must stay small
#: beside.
LEGACY_PER_FAMILY = 12

#: WHOLE (home team, calendar year) groups kept from the legacy file, not a row
#: sample. The detector's unit is the group: it asks in what share of groups a
#: column is constant, so a group holding one row is constant in EVERY column
#: and a row sample produces exactly that. Measured: 1,200 rows sampled across
#: six calendar years gave 172 groups with a median of 7 rows and a minimum of
#: 1, which put the correctly-shifted rolling family at a 0.0640 constant share
#: and tripped the detector's own false-positive guard at its 0.05 threshold.
#: Twenty whole groups give about 45 rows each and no degenerate group.
LEGACY_GROUPS = 20

#: Smallest group the slice will take, so no kept group is near-degenerate.
LEGACY_MIN_GROUP_ROWS = 20


def _interim(args) -> Path:
    return Path(args.interim) if args.interim else Path(paths.INTERIM)


def _read(interim: Path, name: str) -> pd.DataFrame:
    path = interim / name
    if not path.is_file():
        raise SystemExit(
            f"{path} is missing. Point --interim at a directory holding the "
            f"interim pickles, or build them with `python -m nba.features.spine` "
            f"and the other feature modules.")
    return pd.read_pickle(path)


def sample_games(spine: pd.DataFrame, seasons=SEASONS,
                 per_season: int = GAMES_PER_SEASON, seed: int = SEED):
    """Deterministically pick regular-season gameIds, season by season.

    Both team rows of a chosen game are kept by the caller, because a spine row
    without its opponent breaks `to_game_frame` and every antisymmetry the
    tests rest on.
    """
    rng = np.random.default_rng(seed)
    chosen = []
    for season in seasons:
        ids = spine[(spine.season_start == season)
                    & (spine.game_class == config.CLASS_REGULAR)]
        # Both rows of a game share a gameId, so count games not rows, and sort
        # before sampling so the result does not depend on frame order.
        gids = np.array(sorted(ids.gameId.unique()))
        if len(gids) == 0:
            raise SystemExit(f"no regular-season games for season {season}")
        take = min(per_season, len(gids))
        pick = rng.choice(gids, size=take, replace=False)
        chosen.append(np.array(sorted(pick)))
    return np.concatenate(chosen)


def _round_floats(df: pd.DataFrame, dp: int = ROUND_DP) -> pd.DataFrame:
    out = df.copy()
    for c in out.columns:
        if pd.api.types.is_float_dtype(out[c]):
            out[c] = out[c].round(dp)
    return out


def build_spine_slice(spine: pd.DataFrame, gids) -> pd.DataFrame:
    keep = [c for c in SPINE_COLS if c in spine.columns]
    sub = spine[spine.gameId.isin(set(gids))][keep].copy()
    sub = sub.sort_values(["dt", "gameId", "teamId"]).reset_index(drop=True)
    per_game = sub.groupby("gameId").size()
    bad = per_game[per_game != 2]
    if len(bad):
        raise SystemExit(f"{len(bad)} sampled games do not have two team rows")
    return _round_floats(sub)


def build_rotation_slice(rot: pd.DataFrame, gids) -> pd.DataFrame:
    keep = [c for c in ROTATION_COLS if c in rot.columns]
    sub = rot[rot.gameId.isin(set(gids))][keep].copy()
    sub = sub.sort_values(["gameId", "teamId"]).reset_index(drop=True)
    return _round_floats(sub)


def build_rest_slice(rest: pd.DataFrame, gids) -> pd.DataFrame:
    keep = [c for c in REST_COLS if c in rest.columns]
    sub = rest[rest.gameId.isin(set(gids))][keep].copy()
    sub = sub.sort_values(["gameId", "teamId"]).reset_index(drop=True)
    return _round_floats(sub)


def build_legacy_slice(legacy_csv: Path, per_family: int = LEGACY_PER_FAMILY,
                       groups: int = LEGACY_GROUPS,
                       min_group_rows: int = LEGACY_MIN_GROUP_ROWS,
                       seed: int = SEED):
    """A narrow, deterministic slice of the OLD pipeline's output.

    Three families, because the detector has to be shown to catch the leaking
    ones AND to leave the clean one alone: `home_season_*` and `home_roster_*`
    are completed-full-season aggregates and must be flagged, `home_rolling_*`
    is correctly shifted and must not be.
    """
    head = pd.read_csv(legacy_csv, nrows=0).columns.tolist()
    fams = {
        "season": [c for c in head if c.startswith("home_season_")][:per_family],
        "roster": [c for c in head if c.startswith("home_roster_")][:per_family],
        "rolling": [c for c in head if c.startswith("home_rolling_")][:per_family],
    }
    for fam, cols in fams.items():
        if len(cols) < 4:
            raise SystemExit(
                f"only {len(cols)} home_{fam}_* columns in {legacy_csv}; the "
                f"detector validation needs several of each family")
    cols = ["gameId", "gameDate", "home_teamId"] + sum(fams.values(), [])
    df = pd.read_csv(legacy_csv, usecols=lambda c: c in set(cols),
                     low_memory=False)
    df = df[[c for c in cols if c in df.columns]]
    # WHOLE groups, deterministically. The detector's unit is the (home team,
    # calendar year) group, so a row sample manufactures single-row groups that
    # are constant in every column, including the correctly-shifted family the
    # detector must leave alone.
    df = df.sort_values(["gameId"]).reset_index(drop=True)
    year = pd.to_datetime(df.gameDate).dt.year
    key = list(zip(df.home_teamId.to_numpy(), year.to_numpy()))
    df = df.assign(_grp=key)
    sizes = df.groupby("_grp").size()
    big = sorted(str(g) for g in sizes[sizes >= min_group_rows].index)
    if len(big) < 4:
        raise SystemExit(
            f"only {len(big)} legacy groups hold {min_group_rows}+ rows; the "
            f"detector needs several populated groups")
    rng = np.random.default_rng(seed)
    take = rng.choice(np.array(big), size=min(groups, len(big)), replace=False)
    chosen = set(take.tolist())
    df = df[df._grp.astype(str).isin(chosen)].drop(columns=["_grp"])
    df = df.sort_values(["gameId"]).reset_index(drop=True)
    return _round_floats(df, 3), fams


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--interim", default=None,
                    help="directory holding the interim pickles "
                         "(default: Back-End/data/interim)")
    ap.add_argument("--legacy", default=None,
                    help="path to engineered_features.csv, the old pipeline's "
                         "output (default: Back-End/data/engineered_features.csv)")
    ap.add_argument("--out", default=None,
                    help="output directory (default: tests/fixtures/leakage)")
    args = ap.parse_args(argv)

    interim = _interim(args)
    legacy_csv = Path(args.legacy) if args.legacy else Path(paths.LEGACY_ENGINEERED)
    out = Path(args.out) if args.out else OUT_DIR
    paths.assert_writable(out)
    out.mkdir(parents=True, exist_ok=True)

    spine = _read(interim, "team_games.pkl")
    rot = _read(interim, "rotation.pkl")
    rest = _read(interim, "rest.pkl")

    gids = sample_games(spine)
    spine_slice = build_spine_slice(spine, gids)
    rot_slice = build_rotation_slice(rot, gids)
    rest_slice = build_rest_slice(rest, gids)
    if len(rest_slice) != len(spine_slice):
        raise SystemExit(
            f"rest covers {len(rest_slice)} of {len(spine_slice)} sampled "
            f"team-games; the real rest table must cover all of them")

    missing = set(spine_slice.gameId) - set(rot_slice.gameId)
    if missing:
        raise SystemExit(
            f"{len(missing)} sampled games have no rotation rows; pick seasons "
            f"inside the era where player data exists "
            f"(from {config.MIN_SEASON_PLAYER})")

    files = {}
    sp = out / "spine.csv.gz"
    spine_slice.to_csv(sp, index=False, compression=GZIP)
    files["spine.csv.gz"] = {"rows": len(spine_slice),
                             "columns": list(spine_slice.columns)}

    rp = out / "rotation.csv.gz"
    rot_slice.to_csv(rp, index=False, compression=GZIP)
    files["rotation.csv.gz"] = {"rows": len(rot_slice),
                                "columns": list(rot_slice.columns)}

    stp = out / "rest.csv.gz"
    rest_slice.to_csv(stp, index=False, compression=GZIP)
    files["rest.csv.gz"] = {"rows": len(rest_slice),
                            "columns": list(rest_slice.columns)}

    legacy_info = None
    if legacy_csv.is_file():
        legacy_slice, fams = build_legacy_slice(legacy_csv)
        lp = out / "legacy_engineered.csv.gz"
        legacy_slice.to_csv(lp, index=False, compression=GZIP)
        files["legacy_engineered.csv.gz"] = {
            "rows": len(legacy_slice), "columns": list(legacy_slice.columns)}
        legacy_info = {"families": fams,
                       "leaking_families": ["season", "roster"],
                       "clean_families": ["rolling"]}
    else:
        print(f"  NOTE: {legacy_csv} absent, detector slice not rebuilt")

    for name, info in files.items():
        info["bytes"] = (out / name).stat().st_size

    manifest = {
        "built_by": "Back-End/tests/fixtures/build_leakage_fixture.py",
        "built_at_utc": datetime.now(timezone.utc).isoformat(),
        "seed": SEED,
        "seasons": list(SEASONS),
        "games_per_season": GAMES_PER_SEASON,
        "n_games": int(len(gids)),
        "round_dp": ROUND_DP,
        "derived_tables": (
            "team_form and elo are NOT committed: both are functions of the "
            "RESULTS in the spine, and nba.features.assemble."
            "build_derived_tables recomputes them, which is what the "
            "source-permutation control needs and also means the tests "
            "exercise the real derivation instead of a frozen copy of its "
            "output. rest IS committed, because it is schedule-derived and "
            "carries no result, so permuting outcomes cannot change it, while "
            "recomputing it over sampled games puts almost every gap past the "
            "6-day clip and makes rest_c constant within 6.1 percent of "
            "(team, season) groups"),
        "what_this_is_not": (
            "a miniature league, not a replica. Form and Elo recomputed over "
            "sampled games differ from the shipped values, and the sparse "
            "calendar leaves each team's first few sampled games inside the "
            "expanding mean's warm-up, so D_std_net's imputation rate here is "
            "about 0.24 against 0.0409 on the real frame. Every control that "
            "reads this fixture is a structural statement rather than a claim "
            "about a particular number"),
        "files": files,
        "legacy": legacy_info,
    }
    (out / "MANIFEST.json").write_text(json.dumps(manifest, indent=2),
                                       encoding="utf-8")

    total = sum(i["bytes"] for i in files.values())
    print(f"Wrote {out}")
    for name, info in sorted(files.items()):
        print(f"  {name:28s} {info['rows']:6d} rows  "
              f"{info['bytes'] / 1024:7.1f} KiB")
    print(f"  {'total':28s} {'':6s}       {total / 1024:7.1f} KiB")
    return manifest


if __name__ == "__main__":
    main()
