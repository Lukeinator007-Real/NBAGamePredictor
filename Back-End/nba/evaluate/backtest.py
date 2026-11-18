"""Joining the walk-forward predictions back to the games they were made for.

`nba.train.train.walk_forward` returns pooled outcome and probability vectors
with no identity: no gameId, no date, no teams. A track record without identity
is not a track record, so this module recovers the identity WITHOUT refitting
anything and without changing the training path.

How, and why it is safe: `walk_forward` selects its test rows by a mask that is
a pure function of the training frame (`game_class == regular` and
`season_start == s`, with a season skipped when it has under 100 test rows or
under 500 training rows), and it concatenates the seasons in the order given.
`align_segment` recomputes exactly that index and then ASSERTS that the
outcomes at those rows equal the pooled outcome vector it was handed. If the
two ever disagree the artifact is not written at all, which is the only
acceptable failure mode for a record whose whole value is being checkable.

There is also a degraded path. A build made before this module existed has no
per-game record anywhere, only the equal-width reliability tables in
`metrics.json`. `pseudo_sample_from_per_season` reconstructs a sample that
reproduces those tables exactly, so the bucket and coverage machinery can run
on an old build. Its limits are stated on the function and recorded in the
artifact's `source` field: it is not a substitute for the per-game record.
"""
from __future__ import annotations

import numpy as np

from .. import config


class AlignmentError(RuntimeError):
    """The recovered index does not match the predictions it was handed."""


#: Mirror of the two skip thresholds in `nba.train.train.walk_forward`. The
#: assertion in `align_segment` is what actually protects the join; these only
#: have to be close enough to reproduce the same season list.
MIN_TRAIN_ROWS = 500
MIN_TEST_ROWS = 100


def walk_forward_index(d, test_seasons, train_from=config.TRAIN_FROM_SEASON):
    """Row positions in `d` that `walk_forward` scored, in its own order.

    `d` must be the frame `walk_forward` works on: ``df.loc[keep]`` after
    ``matrix_from_frame``, with the index reset.
    """
    ssn = d.season_start.to_numpy(int)
    reg = (d.game_class == config.CLASS_REGULAR).to_numpy()
    parts = []
    for s in test_seasons:
        s = int(s)
        tr = reg & (ssn >= train_from) & (ssn <= s - 2)
        te = reg & (ssn == s)
        if tr.sum() < MIN_TRAIN_ROWS or te.sum() < MIN_TEST_ROWS:
            continue
        parts.append(np.flatnonzero(te))
    if not parts:
        raise AlignmentError(f"no scored seasons among {list(test_seasons)}")
    return np.concatenate(parts)


def align_segment(name, d, test_seasons, y, p, team_names=None,
                  train_from=config.TRAIN_FROM_SEASON) -> dict:
    """A per-game segment for `track_record.segment_record`.

    Raises `AlignmentError` rather than returning a plausible-looking record if
    the recovered rows do not reproduce the outcome vector exactly.
    """
    idx = walk_forward_index(d, test_seasons, train_from)
    y = np.asarray(y, dtype=int)
    p = np.asarray(p, dtype=float)
    if idx.size != y.size:
        raise AlignmentError(
            f"{name}: recovered {idx.size} rows for {y.size} predictions; the "
            "walk-forward season selection in nba/train/train.py has changed")
    rows = d.iloc[idx]
    if not np.array_equal(rows.h_win.to_numpy(int), y):
        raise AlignmentError(
            f"{name}: recovered rows do not carry the outcomes that were "
            "scored, so the predictions cannot be attributed to games")

    names = team_names or {}

    def ident(team_ids, field):
        return [str(names.get(int(t), {}).get(field, "") or _fallback(field, t))
                for t in team_ids]

    h_ids = rows.h_teamId.to_numpy(int)
    a_ids = rows.a_teamId.to_numpy(int)
    return {
        "name": str(name),
        "y": y,
        "p": p,
        "season": rows.season_start.to_numpy(int),
        "game_id": [str(g) for g in rows.gameId.tolist()],
        "date": [_date(v) for v in rows.dt.tolist()],
        "home_team_id": h_ids,
        "away_team_id": a_ids,
        "home_code": ident(h_ids, "code"),
        "away_code": ident(a_ids, "code"),
        "home_name": ident(h_ids, "name"),
        "away_name": ident(a_ids, "name"),
    }


def _fallback(field, team_id):
    return f"id{int(team_id)}" if field == "code" else f"team {int(team_id)}"


def _date(value):
    try:
        return value.strftime("%Y-%m-%d")
    except AttributeError:
        return str(value)[:10]


def team_identity(serving_state) -> dict:
    """{team_id: {"name", "city", "code"}} from a serving state dict.

    The three-letter code comes from `nba/api/teams.py`, which is the mapping
    the interface's own picker uses, so a row in this artifact and a row in the
    interface name the same team the same way. A franchise the current serving
    state does not know (a relocation, or a team absent from the latest season)
    falls back to its id, never to a guess.
    """
    from ..api.teams import CODE_TO_NAME

    by_name = {v.upper(): k for k, v in CODE_TO_NAME.items()}
    out = {}
    for tid, t in (serving_state or {}).get("teams", {}).items():
        name = str(t.get("team_name", ""))
        out[int(tid)] = {"name": name,
                         "city": str(t.get("team_city", "")),
                         "code": by_name.get(name.upper(), f"id{int(tid)}")}
    return out


def pseudo_sample_from_per_season(per_season_rows):
    """Reconstruct (y, p, season) from per-season equal-width reliability tables.

    Each bin of each season becomes `n` rows carrying that bin's predicted mean
    and `round(observed_rate * n)` wins. This reproduces every bin's count,
    predicted mean and observed rate exactly, which is all the bucket and
    coverage machinery reads.

    What it does NOT reproduce: the spread of probabilities inside a bin, so
    pooled log loss, Brier and AUC computed from it are wrong and must not be
    reported; and because every row in a bin shares one probability, equal-count
    bucketing of this sample can only ever merge whole equal-width bins. Any
    artifact built from it carries ``source: "reliability_tables"``.
    """
    ys, ps, ss = [], [], []
    for row in per_season_rows:
        label = str(row.get("label", ""))
        if not label.isdigit():
            continue
        season = int(label)
        for b in row.get("reliability") or []:
            n = int(b["n"])
            if n <= 0:
                continue
            k = int(round(float(b["observed_rate"]) * n))
            k = max(0, min(n, k))
            ys.append(np.concatenate([np.ones(k, int), np.zeros(n - k, int)]))
            ps.append(np.full(n, float(b["predicted_mean"])))
            ss.append(np.full(n, season, dtype=int))
    if not ys:
        raise ValueError("no usable per-season reliability rows")
    return np.concatenate(ys), np.concatenate(ps), np.concatenate(ss)
