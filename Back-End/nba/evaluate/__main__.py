"""Rebuild the two backtest artifacts for a build that already exists.

    python -m nba.evaluate            # the build artifacts/CURRENT points at
    python -m nba.evaluate <build_id>

A training run writes both artifacts from the per-game walk-forward
predictions. This entry point is for the other case: a build that was trained
before this package existed. It works from that build's own `metrics.json`,
so it needs no data files and refits nothing, and it labels what it produces
``source: "reliability_tables"`` because that is all it had. It does not open
the holdout: every number it reads was already measured and written down.

It never touches `model.pkl`, `metrics.json`, `metadata.json` or the CURRENT
pointer. It writes exactly two new files.
"""
from __future__ import annotations

import json
import sys

from .. import paths
from . import artifacts


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    build_id = argv[0] if argv else None
    if not build_id:
        ptr = paths.ARTIFACTS / "CURRENT"
        if not ptr.exists():
            print("no artifacts/CURRENT and no build id given", file=sys.stderr)
            return 2
        build_id = ptr.read_text(encoding="utf-8").strip()

    out = paths.ARTIFACTS / build_id
    metrics_path = out / "metrics.json"
    if not metrics_path.exists():
        print(f"no metrics.json in {out}", file=sys.stderr)
        return 2
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))

    meta_path = out / "metadata.json"
    snapshot = None
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        snapshot = str(meta.get("state_as_of") or "")[:10] or None

    track, report = artifacts.from_metrics(metrics, build_id,
                                           data_snapshot_end=snapshot)
    wrote = []
    if track:
        wrote.append(artifacts.write_json(out, artifacts.TRACK_RECORD_FILENAME,
                                          track))
    if report:
        wrote.append(artifacts.write_json(out, artifacts.INTERVALS_FILENAME,
                                          report))
    if not wrote:
        print("metrics.json carries no holdout or validation block; "
              "nothing to write", file=sys.stderr)
        return 1
    for path in wrote:
        print(f"wrote {path}")
    if report:
        v = report["verdict"]
        print(f"interval verdict: {v['decision']}  "
              f"measured coverage {v['measured_coverage']} "
              f"over {v['pairs']} (bucket, season) pairs "
              f"against a {v['nominal']} nominal level")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
