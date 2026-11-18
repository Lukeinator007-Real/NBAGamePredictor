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
function readTiers(block) {
  const raw = block.by_confidence_tier || block.by_tier || block.tiers
    || block.by_confidence || block.confidence_tiers || block.tier_accuracy
    || block.by_strength || block.by_label;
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

function readMisses(block) {
  const raw = block.biggest_misses || block.worst_misses || block.misses
    || block.biggest_errors || block.worst || block.largest_misses;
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
    const tiers = readTiers(block);
    const misses = readMisses(block);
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
      misses,
      live: bool(block.live, block.is_live, block.prospective, block.pre_tipoff),
      note: str(block.note, block.caveat, block.description),
    };
  }
  return null;
}

export default readTrackRecord;
