"""Incremental data refresh -- the seam, built now; the network fetch, later.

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
Never max(gameId) -- gameId is not monotone in date (2,035 ordering violations).
Never max over all rows -- scheduled-but-unplayed games would push the watermark
past the last completed game and silently skip it.

REBUILD is a full recompute, not an incremental one. Elo replays from scratch in
seconds and idempotence is worth far more than the saved time.

Usage:
    python scripts/refresh_state.py --status
    python scripts/refresh_state.py --rebuild            # recompute from current data
    python scripts/refresh_state.py --stage-delta DIR    # promote a prepared delta
"""
from __future__ import annotations

import argparse
import json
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


def stage_delta(src: Path) -> str:
    """Copy a prepared delta directory into data/updates/delta and point CURRENT at it.

    `src` must contain any of Games.csv / TeamStatistics.csv / PlayerStatistics.csv
    with the SAME column names as the originals.
    """
    src = Path(src)
    if not src.is_dir():
        raise SystemExit(f"not a directory: {src}")
    build = src.name
    dest = paths.DELTA / build
    paths.ensure_dir(paths.DELTA)
    paths.assert_writable(dest)
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest)

    ptr = paths.DELTA / "CURRENT"
    tmp = paths.DELTA / "CURRENT.tmp"
    tmp.write_text(build, encoding="utf-8")
    import os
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
    args = ap.parse_args()

    if args.stage_delta:
        build = stage_delta(Path(args.stage_delta))
        print(f"Staged delta {build}. Now run --rebuild --train.")
        return

    if args.status or not (args.rebuild or args.train):
        wm = watermark()
        print(json.dumps(wm, indent=2))
        ptr = paths.DELTA / "CURRENT"
        print(f"active delta: {ptr.read_text().strip() if ptr.exists() else '(none)'}")
        print("\nNOTE: no network fetch is implemented. This is deliberate -- the "
              "user asked to revisit live updates once the core product works. "
              "Everything except the fetch call already exists: point a fetcher at "
              "`refetch_from`, write the rows to a directory with the original "
              "column names, then --stage-delta it.")
        return

    rebuild(train=args.train)


if __name__ == "__main__":
    main()
