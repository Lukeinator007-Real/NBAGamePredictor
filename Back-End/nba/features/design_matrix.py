"""Build the design matrix once per (frame, spec), and account for every row.

Two jobs, both of them things `matrix_from_frame` deliberately does not do.

1. THE KEEP AUDIT. `assemble.matrix_from_frame` catches `FeatureUnavailable`
   per row and clears a bit in a `keep` mask. Its callers then do
   `df.loc[keep]` and report nothing, so a row that could not be built
   disappears from training and from the holdout count with no message
   anywhere. Measured on the current 49,524-row training frame: `keep.sum()` is
   49,524, dropped 0. That zero is exactly why the assertion is cheap, and it
   is the half that makes an unvalidated ingress silent: a delta missing a
   column NaN-fills its rows, `build_matchup_vector` raises on the NaN in a
   REQUIRED feature, and the affected games vanish quietly. `audit_keep` turns
   that into a failure that names the count and, on the failure path only,
   which features were unavailable.

2. ONE BUILD PER FRAME. `matrix_from_frame` runs every row through the pure
   builder in Python: measured at 1.048 s for 49,524 rows. A training run calls
   it three times on the same frame and the same spec (twice through
   `walk_forward`, once for the final fit), so two of the three builds are
   recomputation. The cache below is CONTENT ADDRESSED, not keyed on object
   identity: the key is a hash of the frame's values plus a fingerprint of the
   spec, so a frame that has been mutated in place is a different key and gets
   a fresh build. Hashing the frame costs 0.019 s, 1.8 percent of one build.

The cache is not a micro-optimisation layer. It exists because the alternative
offered was to thread `X` and `keep` through `walk_forward`'s signature, which
puts the same object in two places and makes "is this the matrix for this
frame?" a question about call sites rather than about content.
"""
from __future__ import annotations

from collections import Counter

import numpy as np
import pandas as pd

from .assemble import (FeatureUnavailable, build_design_matrix,
                       build_matchup_vector, context_from_row)

#: Content-addressed store: {(frame_digest, spec_digest): (X, keep)}. Bounded,
#: because a training run uses one frame and one or two specs, and an unbounded
#: cache of 49,524 x 9 float64 matrices is a memory leak with a nice name.
_CACHE: dict = {}
_MAX_ENTRIES = 4

#: Counters a test can assert on, so "the matrix was built once" is checkable
#: rather than claimed.
STATS = {"builds": 0, "hits": 0}


def clear_cache() -> None:
    """Drop every cached matrix and reset the counters."""
    _CACHE.clear()
    STATS["builds"] = 0
    STATS["hits"] = 0


def frame_digest(df: pd.DataFrame) -> tuple:
    """A content digest of `df`: same values and same column order, same digest.

    `hash_pandas_object` hashes per row over the values and the index, so a
    changed cell changes the digest. The column names go in separately, because
    two frames can hash the same per row and still mean different things.
    """
    rows = pd.util.hash_pandas_object(df, index=True).to_numpy()
    return (len(df), tuple(df.columns), int(rows.sum()), int(np.bitwise_xor.reduce(rows))
            if len(rows) else 0)


def spec_digest(spec) -> tuple:
    """A fingerprint of `spec`, including the identity of each feature function.

    `to_json` carries the names, order, null policies, priors and clip bounds.
    It does NOT carry the functions, and two specs that agree on all of that
    while computing different numbers would otherwise share a cache entry, so
    the function identities are part of the key. They are stable for as long as
    the spec is alive, and the cache key holds no reference to the spec, so an
    entry outliving its spec can at worst collide with a function allocated at
    the same address later. _MAX_ENTRIES plus clear_cache keep that window
    short; a training run never reaches it.
    """
    j = spec.to_json()
    return (tuple(j["names"]),
            tuple((f["null_policy"], f["prior"], f["lo"], f["hi"])
                  for f in j["features"]),
            tuple(id(f.fn) for f in spec.features))


def unavailable_reasons(df: pd.DataFrame, spec, keep: np.ndarray,
                        limit: int = 200) -> Counter:
    """Why each dropped row was dropped, keyed by the message.

    Only ever called when something has already gone wrong, so it is free to be
    slow: it rebuilds the dropped rows one at a time to recover the exception
    text that `matrix_from_frame` swallowed. `limit` stops a wholly broken frame
    from spending minutes producing the same message 49,524 times.
    """
    reasons: Counter = Counter()
    idx = np.flatnonzero(~np.asarray(keep))[:limit]
    for pos in idx:
        row = df.iloc[int(pos)].to_dict()
        try:
            build_matchup_vector(context_from_row(row), spec)
        except FeatureUnavailable as exc:
            reasons[str(exc)] += 1
        except Exception as exc:                 # noqa: BLE001  diagnosis only
            reasons[f"{type(exc).__name__}: {exc}"] += 1
        else:
            reasons["no longer reproducible"] += 1
    return reasons


def audit_keep(df: pd.DataFrame, spec, keep: np.ndarray, *, label: str = "",
               require_all_rows: bool = True, verbose: bool = True) -> int:
    """Report, and by default refuse, rows the design matrix could not build.

    Returns the dropped count. Raises `FeatureUnavailable` when
    `require_all_rows` is set and anything was dropped. The measured drop on the
    current frame is 0, so the assertion costs nothing today and is the thing
    that makes a future bad delta loud instead of silent.
    """
    keep = np.asarray(keep)
    dropped = int(len(keep) - keep.sum())
    if verbose:
        tag = f"{label}: " if label else ""
        print(f"    {tag}design matrix n={int(keep.sum()):,} of {len(keep):,}, "
              f"dropped {dropped:,}")
    if dropped and require_all_rows:
        reasons = unavailable_reasons(df, spec, keep)
        top = ", ".join(f"{n} x {msg}" for msg, n in reasons.most_common(5))
        raise FeatureUnavailable(
            f"{dropped:,} of {len(keep):,} rows could not be built into the "
            f"design matrix, so they would leave training and the reported "
            f"sample size with no message. Reasons: {top}. Pass "
            f"require_all_rows=False only if dropping them is the intent.")
    return dropped


def build_for(df: pd.DataFrame, spec, *, label: str = "",
              require_all_rows: bool = True, use_cache: bool = True,
              verbose: bool = True):
    """`build_design_matrix`, built at most once per (frame content, spec).

    Returns the whole `MatrixBuild`, so a caller that needs the imputation mask
    or the drop accounting shares the cache with one that wants only `X` and
    `keep`. That is the point: `matrix_from_frame` is itself a two-line wrapper
    over `build_design_matrix`, so caching only `(X, keep)` meant the final fit,
    which reads the mask for the feature report, paid for a third full build of
    a matrix two callers already had. Measured on the 49,524-row frame: one
    build is 1.048 s, so the run did about 2.1 s of recomputation.

    The returned arrays are the cached ones: callers index them (`X[keep]`)
    rather than writing into them, which is what makes sharing safe. Treat them
    as read-only.
    """
    key = None
    if use_cache:
        key = (frame_digest(df), spec_digest(spec))
        hit = _CACHE.get(key)
        if hit is not None:
            STATS["hits"] += 1
            audit_keep(df, spec, hit.keep, label=label,
                       require_all_rows=require_all_rows, verbose=verbose)
            return hit

    build = build_design_matrix(df, spec)
    STATS["builds"] += 1
    if key is not None:
        if len(_CACHE) >= _MAX_ENTRIES:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[key] = build
    audit_keep(df, spec, build.keep, label=label,
               require_all_rows=require_all_rows, verbose=verbose)
    return build


def matrix_for(df: pd.DataFrame, spec, *, label: str = "",
               require_all_rows: bool = True, use_cache: bool = True,
               verbose: bool = True):
    """`matrix_from_frame`, built at most once per (frame content, spec), audited.

    Returns `(X, keep)` exactly as `matrix_from_frame` does, from the same
    cached build `build_for` serves, so a run that calls both pays for one
    build and not two. The returned arrays are the cached ones: treat them as
    read-only.
    """
    build = build_for(df, spec, label=label,
                      require_all_rows=require_all_rows, use_cache=use_cache,
                      verbose=verbose)
    return build.X, build.keep
