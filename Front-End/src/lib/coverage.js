/**
 * Reading the bucket-coverage artifact, and finding the bucket a prediction
 * falls in.
 *
 * WHAT THIS IS FOR
 *
 * The one question the headline cannot answer about itself is "how much should
 * I trust this particular number". The build spec asked for an interval on the
 * bar, and the build that produced the shipped bundle measured whether one
 * could honestly be drawn and decided it could not: its own verdict block says
 * `render_interval_in_ui: false`, because the construction that covered at its
 * nominal level was so wide a reader would take it for a range of plausible
 * probabilities for the game in front of them.
 *
 * What the same artifact does carry, and marks as the thing to render instead,
 * is a descriptive statement per bucket: of the games the model put in this
 * range, this is the share that went that way, and this is how far the
 * individual seasons spread. That is a fact about the model's past, not a band
 * on tonight, and it is the only claim here that a reader can check.
 *
 * So this module refuses to invent one. If the artifact says an interval is
 * fine to draw, `renderInterval` reports that and a caller may use `lo`/`hi`.
 * If it says no, or says nothing, the caller gets the descriptive numbers and
 * nothing that looks like a confidence band.
 *
 * Every field is optional and every spelling the producer might have chosen is
 * accepted, same rule as the rest of lib/: return null rather than a half-built
 * object, so the panel simply does not render against a bundle that predates
 * the artifact.
 */

function num(...values) {
  for (const v of values) {
    if (typeof v === 'number' && Number.isFinite(v)) return v;
  }
  return null;
}

function str(...values) {
  for (const v of values) {
    if (typeof v === 'string' && v.trim() !== '') return v.trim();
  }
  return null;
}

/** Roots an artifact route might hide the payload under. */
function rootsOf(payload) {
  if (!payload || typeof payload !== 'object') return [];
  return [payload, payload.artifact, payload.summary, payload.coverage]
    .filter((r) => r && typeof r === 'object' && !Array.isArray(r));
}

/** The first array of bucket-shaped rows found in the payload. */
function bucketRows(payload) {
  const names = ['buckets', 'bins', 'rows', 'table', 'coverage_by_bucket', 'bucket_coverage'];
  for (const root of rootsOf(payload)) {
    for (const n of names) {
      const v = root[n];
      if (Array.isArray(v) && v.length > 0) return v;
    }
  }
  return [];
}

/** The verdict block, where the producer says whether a band may be drawn. */
function verdictOf(payload) {
  for (const root of rootsOf(payload)) {
    const v = root.verdict || root.decision_block || root.ui;
    if (v && typeof v === 'object') return v;
  }
  return {};
}

/** One bucket, reduced to what a sentence needs. */
function readBucket(row) {
  if (!row || typeof row !== 'object') return null;
  const low = num(row.edge_low, row.low_edge, row.bin_low, row.p_min);
  const high = num(row.edge_high, row.high_edge, row.bin_high, row.p_max);
  const observed = num(row.observed_rate, row.observed, row.realized_rate, row.rate);
  const n = num(row.n, row.n_games, row.count, row.games);
  if (low == null || high == null || observed == null || n == null) return null;
  return {
    low,
    high,
    n,
    observed,
    predicted: num(row.predicted_mean, row.predicted, row.p_mean),
    seasonMin: num(row.season_rate_min, row.min_season_rate),
    seasonMax: num(row.season_rate_max, row.max_season_rate),
    seasons: num(row.seasons_usable, row.n_seasons),
    lo: num(row.lo, row.interval_low),
    hi: num(row.hi, row.interval_high),
    // The producer writes both a bare interval sentence and a descriptive one.
    // Only the descriptive one is ever shown, because it is the one whose
    // claims were measured. The other is kept so a caller that has been told an
    // interval is allowed can use it.
    sentence: str(row.sentence_descriptive, row.descriptive_sentence),
    intervalSentence: str(row.sentence),
  };
}

/**
 * The coverage artifact, or null.
 *
 * `renderInterval` is false unless the artifact positively says otherwise, so
 * the safe reading is the default rather than the exception.
 */
export function readCoverage(payload) {
  const rows = bucketRows(payload).map(readBucket).filter(Boolean);
  if (rows.length === 0) return null;
  const verdict = verdictOf(payload);
  const roots = rootsOf(payload);
  const live = roots.some((r) => r.is_live_record === true);
  const segment = str(...roots.map((r) => r.segment)) || null;
  return {
    buckets: rows.sort((a, b) => a.low - b.low),
    renderInterval: verdict.render_interval_in_ui === true || verdict.render === true,
    live,
    segment,
    nominal: num(...roots.map((r) => r.nominal_coverage)),
  };
}

/** The bucket a probability falls in, or null when it falls outside them all. */
export function bucketFor(coverage, p) {
  if (!coverage || typeof p !== 'number' || !Number.isFinite(p)) return null;
  const hit = coverage.buckets.find((b) => p >= b.low && p < b.high);
  if (hit) return hit;
  // The test above is half open, so a probability sitting exactly on the final
  // upper edge would otherwise match nothing. That closes the top bucket and
  // only the top bucket: an edge in the middle of the range belongs to the
  // bucket above it, and a probability past the last edge belongs to neither.
  const last = coverage.buckets[coverage.buckets.length - 1];
  return last && last.high >= 1 && p >= last.low && p <= last.high ? last : null;
}

export default readCoverage;
