/**
 * Reading the backtest record, whatever shape it turns up in.
 *
 * The record itself is being added to the build bundle and served by the
 * backend at the same time as this panel is being written, so not one field
 * name below is settled. The rule is the same as in predictionFields.js: accept
 * every plausible spelling, never require a field, and return null rather than
 * a half-built object, so the panel can simply not render.
 *
 * What the record is, and what it is not, matters more than the field names.
 * It is a replay over finished games that the model never trained on, scored
 * after the fact. It is not a log of predictions published before tipoff. The
 * panel has to say that in words, so `readTrackRecord` also reports the window
 * it covers and whether anything claims to be live, and the component defaults
 * to the honest reading when nothing says otherwise.
 *
 * A record can also arrive with its tier table and its biggest misses present
 * but empty, carrying a `reason` that says what the bundle could not
 * reconstruct. `tiersReason` and `missesReason` carry that string through, so
 * the panel can print the reason where the table would be instead of rendering
 * nothing at all and leaving the reader to guess.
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

function bool(...values) {
  for (const v of values) {
    if (typeof v === 'boolean') return v;
  }
  return null;
}

/** A rate given as a fraction or as a percentage, returned as a fraction. */
function rate(...values) {
  const n = num(...values);
  if (n == null || n < 0) return null;
  if (n > 1 && n <= 100) return n / 100;
  return n > 1 ? null : n;
}

/** The places a backtest block might sit in a payload. */
function blocksIn(payload) {
  if (!payload || typeof payload !== 'object') return [];
  const found = [];
  const push = (b) => {
    if (b && typeof b === 'object' && !Array.isArray(b)) found.push(b);
  };
  const names = [
    'backtest', 'backtest_record', 'back_test', 'track_record', 'trackRecord',
    'record', 'realized', 'realised', 'replay', 'history',
  ];
  // `artifact` and `summary` are where the API's read-only artifact routes put
  // the payload and its flattened view. Without them a record served by
  // /api/track-record was invisible here, because nothing at the response root
  // carries the numbers.
  const roots = [payload, payload.artifact, payload.summary,
                 payload.meta, payload.metrics, payload.model];
  roots.forEach((root) => {
    if (!root || typeof root !== 'object') return;
    names.forEach((n) => push(root[n]));
  });
  // Last resort: a dedicated route may well answer with the record itself at
  // the top level rather than under a key. It is checked last and still has to
  // carry either overall numbers or a tier table, so a payload that merely
  // happens to be an object is not mistaken for a record.
  push(payload);
  push(payload.summary);

  // A segmented record keeps its numbers under segments[].overall, with one
  // entry per evaluated block. Holdout first: it is the block no decision was
  // taken on. The segment itself is pushed too, because the tier table and the
  // biggest misses sit beside `overall` rather than inside it.
  [payload, payload.artifact].forEach((root) => {
    if (!root || typeof root !== 'object') return;
    const segments = Array.isArray(root.segments) ? root.segments : [];
    const preferred = ['holdout', 'validation'];
    const ordered = segments.filter((s) => s && typeof s === 'object').sort(
      (a, b) => preferred.indexOf(String(a.name || '').toLowerCase())
              - preferred.indexOf(String(b.name || '').toLowerCase()),
    );
    ordered.forEach((seg) => {
      push(seg.overall);
      push(seg);
    });
  });
  return found;
}

/** The spellings a tier table and a miss list are known to arrive under. */
const TIER_KEYS = ['by_confidence_tier', 'by_tier', 'tiers', 'by_confidence',
  'confidence_tiers', 'tier_accuracy', 'by_strength', 'by_label'];
const MISS_KEYS = ['biggest_misses', 'worst_misses', 'misses', 'biggest_errors',
  'worst', 'largest_misses'];

/** The first of `names` present on any of `sources`, or null. */
function firstOf(sources, names) {
  for (const src of sources) {
    if (!src || typeof src !== 'object') continue;
    for (const n of names) {
      if (src[n]) return src[n];
    }
  }
  return null;
}

/**
 * Why a sub-table is empty, when the record says so itself.
 *
 * A bundle rebuilt from aggregates does not drop `by_tier` and
 * `biggest_misses`. It ships them with `available: false` and a `reason` that
 * names what is missing and what would produce it. Reading that string is the
 * whole difference between a section that renders as nothing and a section
 * that says why there is nothing, so it is returned verbatim rather than
 * paraphrased: the artifact's own words are the checkable part.
 */
function unavailableReason(raw) {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null;
  if (raw.available === true || raw.included === true) return null;
  return str(raw.reason, raw.unavailable_reason, raw.why, raw.note);
}

/** One confidence-tier row: the label, the games behind it, and how often it was right. */
function readTier(raw, fallbackLabel) {
  if (!raw || typeof raw !== 'object') return null;
  const label = str(
    raw.tier, raw.label, raw.name, raw.word, raw.strength, raw.confidence_tier,
    fallbackLabel,
  );
  const n = num(raw.n, raw.games, raw.n_games, raw.count, raw.size);
  const accuracy = rate(
    raw.accuracy, raw.realized_accuracy, raw.realised_accuracy, raw.hit_rate,
    raw.win_rate, raw.correct_rate, raw.observed_rate,
  );
  const correct = num(raw.correct, raw.n_correct, raw.hits, raw.wins);
  const predicted = rate(
    raw.predicted_mean, raw.mean_probability, raw.predicted, raw.avg_probability,
  );
  const derived = accuracy != null ? accuracy
    : (correct != null && n != null && n > 0 ? correct / n : null);
  if (label == null || n == null || derived == null) return null;
  return {
    label,
    n: Math.round(n),
    accuracy: derived,
    predicted,
    correct: correct != null ? Math.round(correct) : Math.round(derived * n),
    logLoss: num(raw.log_loss, raw.logloss, raw.loss),
    brier: num(raw.brier, raw.brier_score),
  };
}

/** The tier table, from either an array of rows or an object keyed by tier name. */
function readTiers(raw) {
  if (Array.isArray(raw)) return raw.map((r) => readTier(r)).filter(Boolean);
  if (raw && typeof raw === 'object') {
    return Object.keys(raw).map((k) => readTier(raw[k], k)).filter(Boolean);
  }
  return [];
}

/** One badly missed game, reduced to what a reader can check. */
function readMiss(raw) {
  if (!raw || typeof raw !== 'object') return null;
  const home = str(raw.home, raw.home_team, raw.home_name, raw.home_full_name);
  const away = str(raw.away, raw.away_team, raw.away_name, raw.away_full_name);
  const date = str(raw.date, raw.game_date, raw.played_on, raw.tipoff);
  const predicted = rate(
    raw.predicted, raw.p_home, raw.probability, raw.prob_home, raw.predicted_home,
    raw.home_probability,
  );
  const homeWonFlag = bool(raw.home_won, raw.home_win, raw.actual_home_win);
  const actual = num(raw.actual, raw.outcome, raw.home_win_actual, raw.y, raw.label);
  const winner = str(raw.winner, raw.actual_winner, raw.won);
  let homeWon = homeWonFlag;
  if (homeWon == null && actual != null) homeWon = actual >= 0.5;
  if (homeWon == null && winner != null && home != null && away != null) {
    if (winner.toLowerCase() === home.toLowerCase()) homeWon = true;
    else if (winner.toLowerCase() === away.toLowerCase()) homeWon = false;
  }
  if (predicted == null || homeWon == null) return null;
  return { home, away, date, predicted, homeWon };
}

function readMisses(raw) {
  if (!Array.isArray(raw)) return [];
  return raw.map(readMiss).filter(Boolean);
}

/**
 * The backtest record in a payload, or null when there is nothing to show.
 *
 * `live` is deliberately three-valued. true only if the server explicitly says
 * these are predictions that were published before the games were played;
 * anything else, including a missing field, is treated by the panel as a
 * backtest, which is the honest default.
 */
export function readTrackRecord(payload) {
  const blocks = blocksIn(payload);
  for (const block of blocks) {
    const overall = block.overall || block.totals || block.summary || block;
    const n = num(overall.n, overall.games, overall.n_games, overall.count);
    const accuracy = rate(
      overall.accuracy, overall.realized_accuracy, overall.realised_accuracy,
      overall.hit_rate, overall.win_rate,
    );
    // Both the segment and the API's flattened `summary` are searched, because
    // /api/track-record answers with the summary at the root and the segment
    // one level down under `artifact`; the degraded tables, and their reasons,
    // reach a reader through whichever of the two this block came from.
    const tierRaw = firstOf([block, overall], TIER_KEYS);
    const missRaw = firstOf([block, overall], MISS_KEYS);
    const tiers = readTiers(tierRaw);
    const misses = readMisses(missRaw);
    const hasAnything = (n != null && accuracy != null) || tiers.length > 0;
    if (!hasAnything) continue;
    const window = block.window || block.period || block.span || {};
    return {
      n,
      accuracy,
      logLoss: num(overall.log_loss, overall.logloss, overall.loss),
      brier: num(overall.brier, overall.brier_score),
      ece: num(overall.ece, overall.calibration_error, overall.avg_calibration_gap),
      alwaysHome: rate(
        overall.always_home, overall.baseline, overall.baseline_always_home,
        overall.home_base_rate,
      ),
      from: str(
        window.from, window.start, block.from, block.start, block.start_date,
        block.from_date, block.first_game,
      ),
      to: str(
        window.to, window.end, block.to, block.end, block.end_date,
        block.to_date, block.last_game, block.as_of, block.state_as_of,
      ),
      tiers,
      tiersReason: tiers.length === 0 ? unavailableReason(tierRaw) : null,
      misses,
      missesReason: misses.length === 0 ? unavailableReason(missRaw) : null,
      live: bool(block.live, block.is_live, block.prospective, block.pre_tipoff),
      note: str(block.note, block.caveat, block.description),
    };
  }
  return null;
}

export default readTrackRecord;
