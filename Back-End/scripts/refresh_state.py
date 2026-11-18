"""Incremental data refresh: the seam, built now; the network fetch, later.

DESIGN CONSTRAINT, non-negotiable: data/raw and data/processed are the user's
originals and are opened READ-ONLY forever. New games land in
data/updates/delta/<build>/ as an overlay. nba/ingest/readers.py already applies
that overlay with delete-then-insert at gameId granularity, so once a delta is
staged, every downstream artifact rebuilds through the normal path with no
further changes.

WHY DELETE-THEN-INSERT rather than an upsert: an upsert cannot express a REMOVED
row. A postponed game whose player rows disappear upstream would otherwise leave
stale player rows in the overlay forever.

WATERMARK: max(dt) over rows that have a RESULT, minus a 7-day lookback.
Never max(gameId), because gameId is not monotone in date (2,035 ordering
violations). Never max over all rows, because scheduled-but-unplayed games would
push the watermark past the last completed game and silently skip it.

REBUILD is a full recompute, not an incremental one. Elo replays from scratch in
seconds and idempotence is worth far more than the saved time.

PROMOTION IS A CHECKPOINT. `--stage-delta` runs `readers.validate_delta` first,
prints the report, and refuses to flip CURRENT on any failure. It never deletes:
restaging a build name that already exists requires --force and moves the old
directory aside under a timestamped name.

Usage:
    python scripts/refresh_state.py --status
    python scripts/refresh_state.py --rebuild            # recompute from current data
    python scripts/refresh_state.py --check-delta DIR    # validate, promote nothing
    python scripts/refresh_state.py --stage-delta DIR    # validate, then promote
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

from nba import paths
from nba.ingest import readers

LOOKBACK_DAYS = 7


def watermark() -> dict:
    """Latest completed game, and the date from which a fetch should re-pull."""
    g = readers.load_games()
    played = g[(g.homeScore > 0) & (g.awayScore > 0)]
    last_dt = played.dt.max()
    return {
        "last_completed_game_dt": str(last_dt),
        "last_completed_gameId": str(played.sort_values("dt").gameId.iloc[-1]),
        "refetch_from": str(last_dt - timedelta(days=LOOKBACK_DAYS)),
        "n_games_total": int(len(g)),
        "n_games_completed": int(len(played)),
        "latest_season_start": int(g.season_start.max()),
    }


#: A build id is a directory name under data/updates/delta, so it has to be one
#: on every filesystem and it has to be descriptive enough to recognise later.
#: The length floor is what rejects "." and "..", whose Path.name is "" and "..".
BUILD_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$")

#: The only filenames a staged delta may contain. Keeping this closed is what
#: lets _prove_own_staging_dir below say, with evidence rather than by
#: assumption, that a directory it is about to move aside is one this script
#: created. Anything else in there means it is not, and the answer is to refuse.
ALLOWED_DELTA_FILES = frozenset(f"{stem}.csv" for stem in readers.DELTA_STEMS)


def _resolved_build_dest(build: str) -> Path:
    """The destination for `build`, or SystemExit if it is not a safe one.

    Three separate things are checked, because the round 1 defect needed only
    one of them to be missing. `Path(".").name` is the empty string and
    `paths.DELTA / "" == paths.DELTA`, so `--stage-delta .` used to compute the
    staging root itself as the destination and then remove it whole: every
    staged build and the CURRENT pointer, permanently, not to the Recycle Bin.
    """
    if not BUILD_NAME_RE.match(build or ""):
        raise SystemExit(
            f"refusing to stage: {build!r} is not a usable build name.\n"
            "A build name is 3 to 64 characters of letters, digits, dot, "
            "underscore or hyphen, starting with a letter or digit. Name the "
            "source directory after the build, for example 20261119T1200Z.")
    delta_root = paths.DELTA.resolve()
    dest = (paths.DELTA / build).resolve()
    if dest == delta_root:
        raise SystemExit(f"refusing to stage: destination is the staging root itself ({dest})")
    if dest.parent != delta_root:
        raise SystemExit(
            f"refusing to stage: {dest} is not directly inside {delta_root}")
    return dest


def _prove_own_staging_dir(dest: Path) -> list[str]:
    """Reasons `dest` is NOT provably a staging directory this script created.

    An empty list means it is: a plain directory (not a link), one level under
    the staging root, named like a build, holding nothing but delta CSVs. Only
    such a directory is ever moved aside, and the move is a rename, never a
    delete, because the owner's rule is that deletes go to the Recycle Bin and
    nothing is removed without sign-off.
    """
    why: list[str] = []
    if dest.is_symlink() or dest.resolve() != (paths.DELTA.resolve() / dest.name):
        why.append("it is a link, or it does not resolve to its own place under the staging root")
        return why                               # do not walk a link
    if not dest.is_dir():
        why.append("it is not a directory")
        return why
    for entry in sorted(dest.iterdir()):
        if entry.is_dir():
            why.append(f"it contains a subdirectory ({entry.name})")
        elif entry.name not in ALLOWED_DELTA_FILES:
            why.append(f"it contains {entry.name}, which no staged delta has")
    return why


def stage_delta(src: Path, force: bool = False) -> str:
    """Copy a prepared delta directory into data/updates/delta and point CURRENT at it.

    `src` must contain any of Games.csv / TeamStatistics.csv / PlayerStatistics.csv
    with the SAME column names as the originals, and nothing else.

    `readers.validate_delta` runs first and its report is printed either way.
    CURRENT is not flipped on a failed report unless `force` is set, and then
    the overridden problems are printed. `force` also allows restaging a build
    name that is already present, by moving the existing directory aside to a
    timestamped sibling. Nothing here deletes anything, ever.
    """
    src = Path(src)
    if not src.is_dir():
        raise SystemExit(f"not a directory: {src}")

    build = src.name
    dest = _resolved_build_dest(build)

    stray = sorted(p.name for p in src.iterdir() if p.name not in ALLOWED_DELTA_FILES)
    if stray:
        raise SystemExit(
            f"refusing to stage: {src} contains {', '.join(stray)}.\n"
            "A delta directory holds only Games.csv, TeamStatistics.csv and "
            "PlayerStatistics.csv. Anything else would be copied into the "
            "staging tree and would stop a later restage from proving what it "
            "is moving aside.")

    report = readers.validate_delta(src)
    print(readers.format_delta_report(report))
    if not report["ok"]:
        if not force:
            raise SystemExit(
                f"\nrefusing to stage {build}: {len(report['problems'])} problem(s) "
                "above. Fix the delta, or pass --force to stage it anyway.")
        print(f"\n--force: staging {build} over {len(report['problems'])} problem(s).")

    paths.ensure_dir(paths.DELTA)
    paths.assert_writable(dest)

    if dest.exists():
        why = _prove_own_staging_dir(dest)
        if why:
            raise SystemExit(
                f"refusing to stage: {dest} already exists and is not provably a "
                f"staged delta directory ({'; '.join(why)}). Move it out of the "
                "way yourself.")
        if not force:
            raise SystemExit(
                f"refusing to stage: {dest} already exists. Staging over it would "
                "lose the delta already there. Use a new build name, or pass "
                "--force to move the existing one aside.")
        aside = dest.with_name(
            f"{build}.superseded-{dt.datetime.now().strftime('%Y%m%dT%H%M%SZ')}")
        paths.assert_writable(aside)
        dest.rename(aside)                       # a rename, never a delete
        print(f"moved the existing {build} aside to {aside.name}")

    shutil.copytree(src, dest)

    ptr = paths.DELTA / "CURRENT"
    tmp = paths.DELTA / "CURRENT.tmp"
    paths.assert_writable(tmp)
    tmp.write_text(build, encoding="utf-8")
    os.replace(tmp, ptr)                      # atomic; rollback is a pointer flip
    return build


def rebuild(train: bool = False):
    """Full recompute of every derived artifact. Idempotent."""
    from nba.features import elo, player_index, rest, rotation, spine, team_form

    print("[1/6] team-game spine");   spine.main()
    print("[2/6] elo");               elo.main()
    print("[3/6] rest");              rest.main()
    print("[4/6] player index");      player_index.main()
    print("[5/6] rotation rollup");   rotation.main()
    print("[6/6] team form");         team_form.main()
    if train:
        from nba.train import run_training
        run_training.main()
    else:
        print("\nFeatures rebuilt. Run `python -m nba.train.run_training` to refit "
              "and publish a new artifact bundle.")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--status", action="store_true", help="show the current watermark")
    ap.add_argument("--rebuild", action="store_true", help="recompute derived features")
    ap.add_argument("--train", action="store_true", help="also refit and publish")
    ap.add_argument("--stage-delta", metavar="DIR", help="promote a prepared delta directory")
    ap.add_argument("--check-delta", metavar="DIR",
                    help="validate a prepared delta directory and promote nothing")
    ap.add_argument("--force", action="store_true",
                    help="with --stage-delta: stage over a failed check, and move an "
                         "existing build of the same name aside instead of refusing")
    args = ap.parse_args()

    if args.check_delta:
        report = readers.validate_delta(Path(args.check_delta))
        print(readers.format_delta_report(report))
        raise SystemExit(0 if report["ok"] else 3)

    if args.stage_delta:
        build = stage_delta(Path(args.stage_delta), force=args.force)
        print(f"Staged delta {build}. Now run --rebuild --train.")
        return

    if args.status or not (args.rebuild or args.train):
        wm = watermark()
        print(json.dumps(wm, indent=2))
        ptr = paths.DELTA / "CURRENT"
        print(f"active delta: {ptr.read_text().strip() if ptr.exists() else '(none)'}")
        print("\nNOTE: no network fetch is implemented. This is deliberate: the "
              "user asked to revisit live updates once the core product works. "
              "Everything except the fetch call already exists: point a fetcher at "
              "`refetch_from`, write the rows to a directory with the original "
              "column names, then --stage-delta it.")
        return

    rebuild(train=args.train)


if __name__ == "__main__":
    main()
