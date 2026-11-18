/**
 * Displayed precision, and where the interval behind it comes from.
 *
 * WHY THIS EXISTS
 *
 * The honesty panel printed `0.6173`, `0.2144`, `0.0120` and `0.7086` to four
 * decimals. The standard error on the first of those is about 0.0102 measured
 * season to season and about 0.0050 measured per game, so three of the four
 * printed digits were noise, rendered in the panel whose entire purpose is not
 * overstating the model. For a product whose claim is honesty, displayed
 * precision IS part of the claim.
 *
 * The rule here is the ordinary scientific one and it is deliberately dull:
 * quote the uncertainty to one significant figure, and the figure to the same
 * decimal place. A standard error of 0.0102 therefore gives three decimals and
 * reads `0.617 plus or minus 0.010`; one of 0.0068 gives three as well.
 *
 * WHAT IS NOT DONE HERE
 *
 * Nothing is invented. When the service publishes no standard error for a
 * figure, `decimalsForSe` returns null and the caller falls back to
 * `FALLBACK_DECIMALS`, which is three rather than four: three is the precision
 * every interval the project has ever measured on these metrics supports, and
 * a fourth digit has never been resolved by anything. No interval is drawn
 * from a figure's own value, no standard error is estimated from a count, and
 * the two measures the API can serve are never averaged or blended. The
 * service names which one it sent in `method`, and that name is shown to the
 * reader, because a season-to-season spread and a per-game sampling error
 * answer different questions and the wider one is not a worse version of the
 * narrower one.
 */

/** What to print when the service publishes no interval for a figure. */
export const FALLBACK_DECIMALS = 3;

/** Hard ceiling, so a tiny standard error cannot ask for fifteen decimals. */
export const MAX_DECIMALS = 4;

function finite(x) {
  return typeof x === 'number' && Number.isFinite(x) ? x : null;
}

/**
 * Decimal places the figure may be printed to, given its standard error.
 *
 * Returns null when there is no usable standard error, which is the signal to
 * use FALLBACK_DECIMALS rather than to guess a width.
 */
export function decimalsForSe(se) {
  const s = finite(se);
  if (s === null || s <= 0) return null;
  const d = Math.ceil(-Math.log10(s));
  return Math.max(0, Math.min(MAX_DECIMALS, d));
}

/** Every place the uncertainty block might arrive, root first then `meta`. */
function blocks(payload) {
  if (!payload || typeof payload !== 'object') return [];
  const meta = payload.meta && typeof payload.meta === 'object' ? payload.meta : {};
  return [payload, meta];
}

/**
 * The served uncertainty block, or null.
 *
 * `/api/model` carries it at the root and `/api/predict` under `meta`, so both
 * are read, and a payload from a build that has neither yields null.
 */
export function readUncertainty(payload) {
  for (const b of blocks(payload)) {
    const u = b.holdout_uncertainty;
    if (u && typeof u === 'object' && typeof u.method === 'string') return u;
  }
  return null;
}

/** The served per-season block, or null. */
export function readPerSeason(payload) {
  for (const b of blocks(payload)) {
    const s = b.holdout_per_season;
    if (s && typeof s === 'object' && s.spread && typeof s.spread === 'object') return s;
  }
  return null;
}

/** The standard error the service published for one metric, or null. */
export function seFor(uncertainty, metric) {
  if (!uncertainty || typeof uncertainty !== 'object') return null;
  const ses = uncertainty.standard_errors;
  if (!ses || typeof ses !== 'object') return null;
  return finite(ses[metric]);
}

/**
 * The 95 percent interval on accuracy, as the service sent it.
 *
 * Accuracy is a proportion, so the bundle stores a Wilson interval for it and
 * the service prefers those stored bounds. It is asymmetric about the point
 * estimate, which is why it is rendered as two bounds rather than as a plus or
 * minus.
 */
export function accuracyInterval(uncertainty) {
  if (!uncertainty || typeof uncertainty !== 'object') return null;
  const ci = uncertainty.accuracy_interval;
  if (!ci || typeof ci !== 'object') return null;
  const lo = finite(ci.lo);
  const hi = finite(ci.hi);
  if (lo === null || hi === null || hi < lo) return null;
  return { lo, hi, level: finite(ci.level) };
}

/**
 * The per-season spread of one metric, with the pooled figure beside it.
 *
 * Returns null unless the block carries a real range, because a range of one
 * season is not a range and printing it as one would overstate what was
 * measured.
 */
export function spreadFor(perSeason, metric) {
  if (!perSeason || typeof perSeason !== 'object') return null;
  const s = perSeason.spread && perSeason.spread[metric];
  if (!s || typeof s !== 'object') return null;
  const lo = finite(s.min);
  const hi = finite(s.max);
  if (lo === null || hi === null || !(finite(s.n_seasons) > 1)) return null;
  return {
    min: lo,
    max: hi,
    seasonMean: finite(s.season_mean),
    pooled: finite(s.pooled),
    nSeasons: finite(s.n_seasons),
  };
}

/**
 * A figure and the interval behind it, both as strings ready to render.
 *
 * `{ text, note }`. `note` is null when the service published no interval, so
 * the caller can keep whatever caption it already had instead of printing an
 * empty one.
 */
export function figureWithSe(value, se, { percent = false } = {}) {
  const v = finite(value);
  if (v === null) return { text: 'not reported', note: null };
  const s = finite(se);
  const scale = percent ? 100 : 1;
  const decimals = decimalsForSe(s);
  const places = decimals === null ? FALLBACK_DECIMALS : decimals;
  const shown = percent ? Math.max(0, places - 2) : places;
  const text = percent
    ? `${(v * scale).toFixed(shown)}%`
    : v.toFixed(shown);
  if (s === null) return { text, note: null };
  const half = percent ? (s * scale).toFixed(shown) : s.toFixed(shown);
  return { text, note: percent ? `plus or minus ${half} points` : `plus or minus ${half}` };
}

/**
 * One short sentence naming which measure the service sent.
 *
 * The reader has to be told, because the two are not interchangeable: a
 * per-game standard error describes these particular games and a
 * between-season one describes a new season, and the second is the larger.
 */
export function methodSentence(uncertainty) {
  if (!uncertainty) return null;
  if (uncertainty.method === 'per_game') {
    return 'Each range below is the margin of error on that measurement, over the games it was scored on.';
  }
  if (uncertainty.method === 'between_season') {
    const n = finite(uncertainty.n_seasons);
    return `Each range below is how much that figure moved from one scored season to the next${
      n ? `, over ${n} seasons` : ''}, which is the spread that matters for a season this model has not seen.`;
  }
  return null;
}

export default readUncertainty;
