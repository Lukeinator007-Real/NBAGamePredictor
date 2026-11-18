"""Equal-count (quantile) binning of predicted probabilities.

The shipped reliability table uses ten equal-width bins, which at n = 4,913
puts 5 games in the 0.0-to-0.1 bin and 41 in the 0.9-to-1.0 bin. Those bins
cannot support a coverage statement: a bin of 5 has a Wilson interval 43 points
wide. Equal-count bins put roughly n/10 games in every bin instead, and any bin
still below `min_n` is merged into its smaller neighbour, so every bucket this
module emits has enough games to say something about.

Bin membership is decided by the predicted probability only. No outcome is ever
read here, which is what makes it legitimate to fix the bin edges once on the
whole sample and then validate coverage season by season: the thing under test
is the outcome rate, not the edge.
"""
from __future__ import annotations

import numpy as np

#: Below this many games a bucket is merged into a neighbour. 150 keeps the
#: Wilson half width under about 8 points at rates near 0.5, which is the
#: coarsest statement still worth printing.
DEFAULT_MIN_BIN_N = 150

#: Target bucket count before merging.
DEFAULT_N_BINS = 10


def bin_assignments(p, n_bins: int = DEFAULT_N_BINS, min_n: int = DEFAULT_MIN_BIN_N):
    """Assign each predicted probability to an equal-count bucket.

    Returns `(labels, edges)` where `labels` is an int array of bucket indices
    0..B-1 in the order of `p`, and `edges` is a float array of length B+1 with
    `edges[0] = 0.0` and `edges[-1] = 1.0`. A probability x belongs to bucket b
    when `edges[b] <= x < edges[b+1]`, with the last bucket closed on the right.

    Two properties the caller depends on:

    * Equal values never straddle a boundary. Ties are pulled down into the
      lower bucket as a whole group, so the function is a function of the value
      and not of the row order. This matters most when `p` has few distinct
      values.
    * Every returned bucket holds at least `min_n` rows, unless the whole
      sample is smaller than that, in which case a single bucket comes back.
    """
    p = np.asarray(p, dtype=float)
    if p.ndim != 1 or p.size == 0:
        raise ValueError("bin_assignments needs a non-empty 1-D array of probabilities")
    if not np.all(np.isfinite(p)):
        raise ValueError("bin_assignments needs finite probabilities; got NaN or inf")
    n = p.size
    n_bins = max(1, int(n_bins))

    # Equal-count chunks over the sorted order, then collapse ties.
    order = np.argsort(p, kind="mergesort")
    labels = np.empty(n, dtype=int)
    bounds = [int(round(i * n / n_bins)) for i in range(n_bins + 1)]
    for b in range(n_bins):
        labels[order[bounds[b]:bounds[b + 1]]] = b
    values, inverse = np.unique(p, return_inverse=True)
    lowest = np.full(values.size, np.iinfo(np.int64).max, dtype=np.int64)
    np.minimum.at(lowest, inverse, labels)      # lowest label seen per value
    labels = lowest[inverse].astype(int)
    labels = _compact(labels)

    # Merge any bucket below the floor into whichever neighbour is smaller.
    while True:
        counts = np.bincount(labels)
        if counts.size <= 1 or counts.min() >= min_n:
            break
        b = int(counts.argmin())
        left = counts[b - 1] if b > 0 else np.inf
        right = counts[b + 1] if b + 1 < counts.size else np.inf
        into = b - 1 if left <= right else b + 1
        labels[labels == b] = into
        labels = _compact(labels)

    return labels, bin_edges(p, labels)


def assignments_from_edges(p, edges, min_n: int = DEFAULT_MIN_BIN_N):
    """Assign to buckets defined by `edges`, merging any bucket below `min_n`.

    Used when the bucket boundaries are not ours to choose. The degraded path
    rebuilds a sample from the equal-width reliability tables in `metrics.json`,
    where every game in a bin carries that bin's mean probability; equal-count
    bucketing of such a sample cuts across the bin means of different seasons
    and produces buckets that mix one season's 0.4-to-0.5 bin with another's
    0.5-to-0.6 bin. Holding the original 0.1-wide edges and merging only the
    thin tails keeps every bucket a real range of probabilities.

    Returns `(labels, edges)` with the surviving edges, a subset of the input.
    """
    p = np.asarray(p, dtype=float)
    edges = [float(e) for e in np.asarray(edges, dtype=float)]
    if len(edges) < 2 or any(b <= a for a, b in zip(edges, edges[1:])):
        raise ValueError("edges must be strictly increasing with at least two values")
    while True:
        labels = place(p, np.asarray(edges, dtype=float))
        counts = np.bincount(labels, minlength=len(edges) - 1)
        empty = [b for b, c in enumerate(counts) if c == 0]
        if empty and len(edges) > 2:   # join an empty bucket to a neighbour
            b = empty[0]
            edges.pop(1 if b == 0 else b)
            continue
        if counts.size <= 1 or counts.min() >= min_n:
            return _compact(labels), np.asarray(edges, dtype=float)
        b = int(counts.argmin())
        left = counts[b - 1] if b > 0 else np.inf
        right = counts[b + 1] if b + 1 < counts.size else np.inf
        # Removing edge b joins this bucket to the one on its left; removing
        # edge b+1 joins it to the one on its right.
        edges.pop(b if left <= right else b + 1)


def bin_edges(p, labels):
    """Cut points for `labels`, as a float array of length B+1 spanning [0, 1].

    Interior edges sit midway between the top of one bucket and the bottom of
    the next, so a probability from a different sample can be placed in the
    same bucket scheme by `numpy.searchsorted`.
    """
    p = np.asarray(p, dtype=float)
    labels = np.asarray(labels, dtype=int)
    n_b = int(labels.max()) + 1
    edges = [0.0]
    for b in range(n_b - 1):
        top = p[labels == b].max()
        nxt = p[labels == b + 1].min()
        edges.append(float((top + nxt) / 2.0))
    edges.append(1.0)
    return np.asarray(edges, dtype=float)


def place(p, edges):
    """Bucket index for each value of `p` under `edges` from `bin_assignments`.

    The first bucket absorbs anything at or below `edges[0]` and the last
    absorbs anything at or above `edges[-1]`, so a probability outside the
    range the buckets were built from is still placed rather than dropped.
    """
    p = np.asarray(p, dtype=float)
    edges = np.asarray(edges, dtype=float)
    idx = np.searchsorted(edges, p, side="right") - 1
    return np.clip(idx, 0, edges.size - 2).astype(int)


def _compact(labels):
    """Relabel to consecutive integers from 0, preserving order."""
    uniq = np.unique(labels)
    remap = {int(v): i for i, v in enumerate(uniq)}
    return np.asarray([remap[int(v)] for v in labels], dtype=int)
