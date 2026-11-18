"""The serve-path replay harness, as a command.

    python -m nba.replay                                 the holdout seasons
    python -m nba.replay --season 2024                   one season
    python -m nba.replay --season 2021-2024 --n 300       a wider, slower run
    python -m nba.replay --from 2024-01-01 --to 2024-03-01
    python -m nba.replay --fail-on-gap 0.002             as a regression gate
    python -m nba.replay --plant rest_placeholder        prove it still bites
    python -m nba.replay --interim ../../Back-End/data/interim

It reconstructs each side's serving state as it stood the day before tipoff for
a sample of historical games, scores it through the shipped bundle, and reports
the gap against the training replay. A JSON report lands under
`Back-End/reports`, which is gitignored.

Exit codes, so this can be a build step:

    0   the run completed, or it skipped cleanly on a missing input
    1   the measured gap exceeded --fail-on-gap
    2   the arguments do not make sense
    3   an input was missing and --require-data was given
    4   the leak guard caught the reconstruction reading past the cutoff, so
        every number the run would have printed is invalid

Nothing here writes to data/raw or data/processed, nothing retrains, and the
interim tables are opened read only.
"""
from __future__ import annotations

import argparse
import json
import sys

from . import defects, harness
from .leakguard import LeakGuardError


def _parse_seasons(tokens):
    """Accept `2024`, `2021-2024`, `2021,2023` and any mixture of them."""
    out = set()
    for token in tokens or ():
        for piece in str(token).split(","):
            piece = piece.strip()
            if not piece:
                continue
            if "-" in piece.lstrip("-"):
                lo, _, hi = piece.partition("-")
                try:
                    lo_i, hi_i = int(lo), int(hi)
                except ValueError:
                    raise ValueError(f"not a season range: {piece!r}")
                if hi_i < lo_i:
                    raise ValueError(f"season range runs backwards: {piece!r}")
                out.update(range(lo_i, hi_i + 1))
            else:
                try:
                    out.add(int(piece))
                except ValueError:
                    raise ValueError(f"not a season: {piece!r}")
    return sorted(out)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m nba.replay",
        description=("Reconstruct the serving state as of the day before "
                     "tipoff for a sample of historical games, score it "
                     "through the shipped bundle, and report the gap against "
                     "the training replay."),
        epilog=("The gap is a train/serve agreement metric. It is not a "
                "measure of how well the model predicts basketball, and a gap "
                "of zero says only that the two paths agree."),
        formatter_class=argparse.RawDescriptionHelpFormatter)

    p.add_argument("--season", action="append", metavar="SPEC",
                   help=("a season, a comma separated list or a RANGE such as "
                         "2021-2024; repeatable. Defaults to the holdout "
                         "seasons " + ", ".join(str(s) for s in harness.DEFAULT_SEASONS)))
    p.add_argument("--all-seasons", action="store_true",
                   help="sample every season in the spine instead")
    p.add_argument("--from", dest="date_from", metavar="YYYY-MM-DD",
                   help="earliest tipoff to sample")
    p.add_argument("--to", dest="date_to", metavar="YYYY-MM-DD",
                   help="latest tipoff to sample")
    p.add_argument("--n", type=int, default=harness.DEFAULT_SAMPLE,
                   metavar="N", help="sample size (default %(default)s)")
    p.add_argument("--seed", type=int, default=7, metavar="S",
                   help="the draw's seed, so a run is reproducible "
                        "(default %(default)s)")
    p.add_argument("--min-games", type=int, default=None, metavar="K",
                   help=("minimum games played by BOTH sides before tipoff "
                         "(default %d)" % harness.sampling.DEFAULT_MIN_GAMES_PLAYED))
    p.add_argument("--include-nonregular", action="store_true",
                   help=("also sample playoff and play in games. The model is "
                         "trained on regular season games only, so this "
                         "compares two paths out of distribution"))
    p.add_argument("--bundle", metavar="BUILD_OR_DIR",
                   help="a build id or bundle directory (default artifacts/CURRENT)")
    p.add_argument("--interim", metavar="DIR",
                   help=("directory holding the interim pickles, opened read "
                         "only (default Back-End/data/interim)"))
    p.add_argument("--leak-games", type=int, default=harness.DEFAULT_LEAK_GAMES,
                   metavar="K",
                   help=("how many sampled games get the full empirical leak "
                         "proof; 0 leaves only the static assertions, which "
                         "every game gets regardless (default %(default)s)"))
    p.add_argument("--leak-trials", type=int, default=1, metavar="K",
                   help=("scramble trials per proved game, on top of the one "
                         "deletion trial (default %(default)s)"))
    p.add_argument("--worst", type=int, default=10, metavar="K",
                   help="how many worst offenders to list (default %(default)s)")
    p.add_argument("--out", metavar="PATH",
                   help="where to write the JSON report")
    p.add_argument("--no-write", action="store_true",
                   help="print the summary and write no file")
    p.add_argument("--json", action="store_true",
                   help="print the whole report to stdout as JSON")
    p.add_argument("--fail-on-gap", type=float, default=None, metavar="X",
                   help=("exit 1 when the absolute log loss gap exceeds X. Set "
                         "it above the sampling error, not below it. Measured "
                         "on this harness the log loss gap is the noisier of "
                         "the two gates; see --fail-on-prob-gap"))
    p.add_argument("--fail-on-prob-gap", type=float, default=None, metavar="X",
                   help=("exit 1 when the MEAN ABSOLUTE probability difference "
                         "exceeds X. This is the recommended gate: it is about "
                         "7 times more sensitive than the log loss gap at the "
                         "same sample size and its sign cannot be flipped by "
                         "which way an outcome fell"))
    p.add_argument("--require-data", action="store_true",
                   help=("exit 3 instead of 0 when an input is missing, for a "
                         "build that must not pass on a skipped run"))
    p.add_argument("--plant", choices=sorted(defects.DEFECTS), metavar="DEFECT",
                   help=("reinject a shipped serving defect and measure it, to "
                         "check the harness is still sensitive. One of: "
                         + ", ".join(sorted(defects.DEFECTS))))
    p.add_argument("--quiet", action="store_true",
                   help="suppress the progress line")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(list(sys.argv[1:] if argv is None else argv))

    if args.all_seasons and args.season:
        print("--all-seasons and --season contradict each other", file=sys.stderr)
        return 2
    try:
        seasons = _parse_seasons(args.season)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if args.all_seasons:
        seasons = None
    elif not seasons:
        seasons = None if (args.date_from or args.date_to) else harness.DEFAULT_SEASONS
    if args.n <= 0:
        print("--n must be at least 1", file=sys.stderr)
        return 2

    def progress(done, total):
        if args.quiet or not total:
            return
        end = "\n" if done >= total else "\r"
        sys.stderr.write(f"  replaying {done}/{total} games...{' ' * 8}{end}")
        sys.stderr.flush()

    try:
        report = harness.run_replay(
            bundle=args.bundle, interim=args.interim, seasons=seasons,
            date_from=args.date_from, date_to=args.date_to, n=args.n,
            seed=args.seed,
            min_games=(harness.sampling.DEFAULT_MIN_GAMES_PLAYED
                       if args.min_games is None else args.min_games),
            regular_only=not args.include_nonregular,
            leak_games=args.leak_games, leak_trials=args.leak_trials,
            worst=args.worst, progress=progress, plant=args.plant)
    except LeakGuardError as exc:
        print("LEAK GUARD FAILED, no number was reported:", file=sys.stderr)
        print(str(exc), file=sys.stderr)
        return 4

    if args.json:
        print(json.dumps(harness.bundle_format.encode_values(report), indent=2,
                         allow_nan=False))
    else:
        for line in harness.render_lines(report):
            print(line)

    if not args.no_write:
        path = harness.write_report(report, args.out)
        print(f"  wrote {path}")

    if report.get("status") == "skipped":
        return 3 if args.require_data else 0

    gates = [
        ("--fail-on-gap", args.fail_on_gap, "log loss gap",
         abs((report.get("headline") or {}).get("logloss_gap") or 0.0)
         if (report.get("headline") or {}).get("logloss_gap") is not None else None),
        ("--fail-on-prob-gap", args.fail_on_prob_gap,
         "mean absolute probability difference",
         (report.get("probability_gap_distribution") or {}).get("mean_abs")),
    ]
    failed = False
    for flag, limit, label, measured in gates:
        if limit is None:
            continue
        if measured is None:
            print(f"no {label} was measured, so {flag} cannot be applied",
                  file=sys.stderr)
            if args.require_data:
                return 3
            continue
        if measured > limit:
            print(f"FAIL: the {label} {measured:.6f} exceeds the allowed "
                  f"{limit:.6f}", file=sys.stderr)
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
