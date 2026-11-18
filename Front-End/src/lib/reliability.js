/**
 * Reading the calibration table that /api/model already returns.
 *
 * The backend computes a 10-bin reliability table at training time, serves it
 * on /api/model, and until now nothing in the interface asked for it. The UI
 * showed a single ECE number instead, which is an average and therefore hides
 * the thing a reader most wants to know: in the range this prediction sits in,
 * has the model been running high or low?
 *
 * Everything here is defensive in the same way as predictionFields.js. The
 * shipped rows spell the fields `bin_low`, `bin_high`, `predicted_mean`,
 * `observed_rate` and `n`, but this table is also the obvious thing for a
 * future build to re-emit under different names, and a chart is not worth a
 * white screen. Any row missing a usable predicted rate, observed rate or
 * count is dropped rather than guessed at.
 */

/** First finite number among the candidates, else null. */
function num(...values) {
  for (const v of values) {
    if (typeof v === 'number' && Number.isFinite(v)) return v;
  }
  return null;
}

/** A rate given either as a fraction or as a percentage, returned as a fraction. */
function rate(...values) {
  const n = num(...values);
  if (n == null) return null;
  if (n < 0) return null;
  if (n > 1 && n <= 100) return n / 100;
  return n > 1 ? null : n;
}

/** One reliability row, or null when it does not carry the three numbers a point needs. */
function readRow(row) {
  if (!row || typeof row !== 'object') return null;
  const predicted = rate(
    row.predicted_mean, row.predicted, row.predicted_rate, row.mean_predicted,
    row.p_mean, row.mean_probability, row.prob_mean,
  );
  const observed = rate(
    row.observed_rate, row.observed, row.observed_mean, row.actual_rate,
    row.actual, row.empirical_rate, row.win_rate,
  );
  const n = num(row.n, row.count, row.games, row.n_games, row.size);
  if (predicted == null || observed == null || n == null || n <= 0) return null;
  const low = rate(row.bin_low, row.low, row.lo, row.bin_start, row.from);
  const high = rate(row.bin_high, row.high, row.hi, row.bin_end, row.to);
  return {
    predicted,
    observed,
    n: Math.round(n),
    low,
    high,
    gap: observed - predicted,
  };
}

/** Every place a reliability table might arrive in a payload. */
function candidateLists(payload) {
  if (!payload || typeof payload !== 'object') return [];
  const meta = payload.meta || {};
  const metrics = payload.metrics || {};
  const blocks = [
    payload, payload.holdout, payload.calibration, payload.backtest,
    meta, meta.holdout, meta.calibration,
    metrics, metrics.holdout,
  ];
  const lists = [];
  blocks.forEach((b) => {
    if (!b || typeof b !== 'object') return;
    lists.push(b.reliability, b.reliability_bins, b.calibration_bins, b.bins);
  });
  return lists.filter((l) => Array.isArray(l) && l.length > 0);
}

/**
 * The reliability rows in a payload, sorted along the x axis, or an empty array.
 *
 * An empty array is the signal to draw nothing. The caller must not fall back
 * to a made-up curve: an invented calibration picture would be worse than no
 * picture in exactly the way this project cares about.
 */
export function readReliabilityRows(payload) {
  const lists = candidateLists(payload);
  for (const list of lists) {
    const rows = list.map(readRow).filter(Boolean);
    if (rows.length >= 2) {
      return rows.slice().sort((a, b) => a.predicted - b.predicted);
    }
  }
  return [];
}

/** The 95 percent Wilson interval for k successes in n tries, from a rate and a count. */
export function wilsonInterval(p, n, z = 1.96) {
  if (typeof p !== 'number' || !Number.isFinite(p) || typeof n !== 'number' || n <= 0) {
    return null;
  }
  const zz = z * z;
  const denom = 1 + zz / n;
  const centre = (p + zz / (2 * n)) / denom;
  const half = (z * Math.sqrt((p * (1 - p)) / n + zz / (4 * n * n))) / denom;
  return { low: Math.max(0, centre - half), high: Math.min(1, centre + half) };
}

/** A bin with fewer games than this is noise, and the chart says so out loud. */
export const THIN_BIN = 200;

/**
 * The two rows a plain-English caption should talk about: the one holding the
 * most games, and the one where the model was furthest off with enough games
 * behind it to mean something.
 */
export function reliabilityHighlights(rows) {
  const list = Array.isArray(rows) ? rows.filter(Boolean) : [];
  if (list.length === 0) return { biggest: null, worst: null, total: 0 };
  const total = list.reduce((s, r) => s + r.n, 0);
  const biggest = list.reduce((best, r) => (best == null || r.n > best.n ? r : best), null);
  const solid = list.filter((r) => r.n >= THIN_BIN);
  const pool = solid.length > 0 ? solid : list;
  const worst = pool.reduce(
    (best, r) => (best == null || Math.abs(r.gap) > Math.abs(best.gap) ? r : best),
    null,
  );
  return { biggest, worst, total };
}
