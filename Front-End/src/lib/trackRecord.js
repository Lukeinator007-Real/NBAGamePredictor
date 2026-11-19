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
 * The tier table and the biggest misses always arrive inside a container,
 * `{available, reason, ...rows}`, in both of its states. When the bundle could
 * not reconstruct them it ships `available: false`, no rows and a `reason`
 * that says what is missing, and `tiersReason` and `missesReason` carry that
 * string through so the panel can print it where the table would be instead of
 * rendering nothing and leaving the reader to guess. When it could, the same
 * container carries the rows under `tiers` and `items`, and `rowsIn` below is
 * what unwraps them. Reading only the second-hand bare-array form, which is
 * what this module did until holdout opening 6 persisted the per-game
 * predictions, produced the worst of the three outcomes: the artifact had the
 * tables, the reason path correctly declined to explain a table that was
 * present, and the panel showed neither.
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
  // `label` before `tier`. The panel prints this string to a reader under
  // "It said", and the shipped artifact carries BOTH: `tier` is the slug the
  // API keys on (`toss_up`) and `label` is the words the interface uses
  // ("Toss-up"). Reading the slug first put "toss_up" on screen the moment the
  // real tier table started arriving.
  const label = str(
    raw.label, raw.name, raw.word, raw.strength, raw.tier, raw.confidence_tier,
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

/** The keys a container object puts its rows under. */
const ROW_KEYS = ['rows', 'tiers', 'items', 'entries', 'records', 'data'];

/**
 * The rows inside a sub-table, whatever wrapper they arrived in.
 *
 * `by_tier` and `biggest_misses` are NOT bare arrays in the shipped artifact.
 * Both are containers, `{available, reason, ...rows}`, so that a bundle which
 * cannot build one can ship the same object with an empty row list and a
 * reason instead of dropping the key. That is the shape `unavailableReason`
 * was written for, and it is also the shape the rows arrive in when they DO
 * exist: holdout opening 6 persisted the per-game predictions, so
 * `by_tier.available` and `biggest_misses.available` are now true and the rows
 * sit under `tiers` and `items`. Reading only the bare-array form meant the
 * available case rendered as nothing at all, with no reason either, because
 * `unavailableReason` correctly declines to explain a table that is present.
 *
 * Returns null, not [], when `raw` is not a container of rows, so a caller can
 * still fall back to the keyed-object form.
 */
function rowsIn(raw) {
  if (Array.isArray(raw)) return raw;
  if (!raw || typeof raw !== 'object') return null;
  for (const k of ROW_KEYS) {
    if (Array.isArray(raw[k])) return raw[k];
  }
  return null;
}

/** The tier table, from an array of rows, a container of them, or an object keyed by tier name. */
function readTiers(raw) {
  const rows = rowsIn(raw);
  if (rows) return rows.map((r) => readTier(r)).filter(Boolean);
  if (raw && typeof raw === 'object') {
    return Object.keys(raw).map((k) => readTier(raw[k], k)).filter(Boolean);
  }
  return [];
}

/**
 * A team as a name, however it was spelled.
 *
 * The shipped artifact sends `{team_id, code, name}` per side, not a string.
 * Accepting only a string meant a miss row parsed with no teams on it, and the
 * panel then printed "not reported" for the game and "the home team won" for
 * the result, which is strictly worse than the row it had the data to render.
 */
function teamName(...values) {
  for (const v of values) {
    if (typeof v === 'string' && v.trim() !== '') return v.trim();
    if (v && typeof v === 'object' && !Array.isArray(v)) {
      const inner = str(v.name, v.full_name, v.team_name, v.code, v.abbreviation);
      if (inner != null) return inner;
    }
  }
  return null;
}

/** One badly missed game, reduced to what a reader can check. */
function readMiss(raw) {
  if (!raw || typeof raw !== 'object') return null;
  const home = teamName(raw.home, raw.home_team, raw.home_name, raw.home_full_name);
  const away = teamName(raw.away, raw.away_team, raw.away_name, raw.away_full_name);
  const date = str(raw.date, raw.game_date, raw.played_on, raw.tipoff);
  const predicted = rate(
    raw.predicted, raw.p_home, raw.probability, raw.prob_home, raw.predicted_home,
    raw.home_probability,
  );
  const homeWonFlag = bool(raw.home_won, raw.home_win, raw.actual_home_win);
  // The artifact writes `home_won` as 0 or 1, not as a boolean, so the numeric
  // reading below is what actually carries the result for a shipped record.
  const actual = num(raw.home_won, raw.home_win, raw.actual_home_win, raw.actual,
                     raw.outcome, raw.home_win_actual, raw.y, raw.label);
  const winner = str(raw.winner, raw.actual_winner, raw.won, raw.winning_side);
  let homeWon = homeWonFlag;
  if (homeWon == null && actual != null) homeWon = actual >= 0.5;
  if (homeWon == null && winner != null) {
    const w = winner.toLowerCase();
    if (w === 'home') homeWon = true;
    else if (w === 'away') homeWon = false;
    else if (home != null && w === home.toLowerCase()) homeWon = true;
    else if (away != null && w === away.toLowerCase()) homeWon = false;
  }
  if (predicted == null || homeWon == null) return null;
  return { home, away, date, predicted, homeWon };
}

function readMisses(raw) {
  const rows = rowsIn(raw);
  if (!rows) return [];
  return rows.map(readMiss).filter(Boolean);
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
