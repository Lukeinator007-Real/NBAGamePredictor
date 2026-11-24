/**
 * Every defensive read of the /api/predict payload lives here.
 *
 * Two of the fields below are being added by the backend at the same time as
 * this front end is being fixed, and the exact spelling is not settled yet. The
 * UI must render correctly whether or not they arrive, so each reader accepts
 * the plausible spellings, falls back to something computed locally, and never
 * throws on a missing branch.
 */

/** First value that is a finite number, else null. */
function firstNumber(...values) {
  for (const v of values) {
    if (typeof v === 'number' && Number.isFinite(v)) return v;
  }
  return null;
}

/** First value that is a non-empty string, else null. */
function firstString(...values) {
  for (const v of values) {
    if (typeof v === 'string' && v.trim() !== '') return v.trim();
  }
  return null;
}

/**
 * Parse the API's timestamps, which look like "2025-12-07 15:00:00".
 * A bare space is not valid ISO 8601, so normalise it before parsing.
 */
export function parseApiDate(value) {
  if (!value) return null;
  const s = String(value).trim();
  const t = Date.parse(s.replace(' ', 'T'));
  if (!Number.isNaN(t)) return new Date(t);
  const t2 = Date.parse(s);
  return Number.isNaN(t2) ? null : new Date(t2);
}

/** Whole days between a payload timestamp and now, or null if unparseable. */
export function daysSince(value, now = new Date()) {
  const d = parseApiDate(value);
  if (!d) return null;
  return Math.floor((now.getTime() - d.getTime()) / 86400000);
}

/** Date only, in the reader's own locale, from a payload timestamp. */
export function formatDay(value) {
  const d = parseApiDate(value);
  if (!d) return null;
  return d.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
}

/** Team and roster state older than this reads as a warning, not a footnote. */
export const STALE_AFTER_DAYS = 14;

/**
 * The two probabilities as whole percentages that add up to 100.
 *
 * WHY WHOLE PERCENTAGES
 *
 * The headline used to read "58.3%" in the largest, boldest type on the page.
 * That tenth of a point is not a thing the model knows. Its average calibration
 * gap on the holdout is over a point, and in its worst populated range it has
 * been off by three, so the first decimal place is noise presented in the most
 * confident typeface in the product. Rounding it away costs nothing a reader
 * can use and removes a claim the model cannot support.
 *
 * Measured aggregates elsewhere in the app (holdout accuracy, the always-home
 * base rate, calibration gaps, the backtest record) keep their decimals on
 * purpose: those are averages over thousands of games, where the extra digit is
 * genuinely resolved, and the docs-truth test quotes them at that precision.
 *
 * The pair is computed together rather than rounded twice, because rounding
 * each side independently can print 59 and 42, and two numbers that sum to 101
 * undo exactly the credibility this rounding is for.
 */
export function wholePercentPair(pHome, pAway) {
  const h = typeof pHome === 'number' && Number.isFinite(pHome) ? pHome : null;
  const a = typeof pAway === 'number' && Number.isFinite(pAway) ? pAway : null;
  if (h == null && a == null) return { home: null, away: null };
  if (h == null) return { home: 100 - Math.round(a * 100), away: Math.round(a * 100) };
  const home = Math.round(h * 100);
  if (a == null || Math.abs(h + a - 1) < 0.005) return { home, away: 100 - home };
  return { home, away: Math.round(a * 100) };
}

/**
 * The adjective, derived from the FAVOURED side's probability.
 *
 * Used only when the backend sends no word of its own. The ordering is
 * monotone in the favoured probability, so the word can never fight the
 * number printed above it. "Edge" is deliberately avoided: it is betting
 * vocabulary for value against a price, and nothing here is a price.
 */
export function leanWord(pFavoured) {
  const raw = typeof pFavoured === 'number' && Number.isFinite(pFavoured) ? pFavoured : 0.5;
  // Banded on the probability AS PRINTED, which is a whole percentage. Cutting
  // on the unrounded figure made the word disagree with the number beside it:
  // two probabilities that both print "60%" took different words. Rounding is
  // monotone, so the ordering guarantee above is unaffected.
  const p = Math.round(raw * 100) / 100;
  if (p < 0.52) return 'Too close to call';
  if (p < 0.57) return 'Slight lean';
  if (p < 0.65) return 'Clear lean';
  return 'Strong lean';
}

/** A toss-up is a near-even split, measured from 50 percent and nothing else. */
export function isTossUp(pHome) {
  if (typeof pHome !== 'number' || !Number.isFinite(pHome)) return false;
  return Math.abs(Math.round(pHome * 100) / 100 - 0.5) < 0.02;
}

/**
 * A team's win-loss record, as the one string a reader wants to see.
 *
 * The server sends an object: `state_store.py` builds `{"w": wins, "l": losses}`
 * and the API passes the dict straight through. The reader here used to accept
 * a string and nothing else, because the hand-maintained fixture said
 * `'15-6'`, so a shipped feature rendered for nobody on any of the 870 ordered
 * pairs while 224 tests passed. Both shapes are accepted now: the object the
 * server actually sends, and a pre-joined string, because a server that
 * formats it later should not take the line off the screen again.
 *
 * Null, never a placeholder: a team with no record is a team whose record line
 * is simply not drawn, which is what the component already does with null.
 */
export function teamRecord(team) {
  const t = team || {};
  const r = t.record;
  if (typeof r === 'string') return r.trim() === '' ? null : r.trim();
  if (r && typeof r === 'object') {
    const w = firstNumber(r.w, r.wins, r.won);
    const l = firstNumber(r.l, r.losses, r.lost);
    if (w == null || l == null) return null;
    return `${Math.round(w)}-${Math.round(l)}`;
  }
  return null;
}

/**
 * A team's win rate from the record the payload carries, or null.
 *
 * Only for comparing the two sides. It is NOT a model input: the nine features
 * are Elo, rotation talent, plus-minus, availability, rotation depth, minutes
 * concentration, rest, back-to-back and season-to-date net rating, and no
 * win-loss record is among them. The one caller uses this to notice when the
 * records and the probabilities point opposite ways, which is the moment a
 * reader decides the page is broken.
 */
export function recordWinRate(team) {
  const text = teamRecord(team);
  if (text == null) return null;
  const parts = /^(\d+)-(\d+)$/.exec(text);
  if (!parts) return null;
  const w = Number(parts[1]);
  const l = Number(parts[2]);
  if (!Number.isFinite(w) || !Number.isFinite(l) || w + l === 0) return null;
  return w / (w + l);
}

/**
 * The verdict, as two independent signals.
 *
 * word + favouredName is a statement about the probability. baselineGap is a
 * plain number and carries no adjective, because distance from the
 * always-home base rate is a different quantity and must not be read as
 * strength.
 */
export function readVerdict(prediction) {
  const probability = (prediction && prediction.probability) || {};
  const matchup = (prediction && prediction.matchup) || {};
  const meta = (prediction && prediction.meta) || {};
  const home = matchup.home || {};
  const away = matchup.away || {};

  const pHome = firstNumber(probability.home);
  const pAway = firstNumber(probability.away, pHome == null ? null : 1 - pHome);
  const homeFavoured = pHome == null ? true : pHome >= 0.5;
  const pFavoured = pHome == null ? null : Math.max(pHome, pAway == null ? 1 - pHome : pAway);

  const sideField = firstString(probability.favoured_side, probability.favored_side);
  let favouredName = firstString(
    probability.favoured_name, probability.favored_name,
    probability.favoured_team, probability.favored_team,
  );
  if (!favouredName && sideField === 'home') favouredName = firstString(home.full_name);
  if (!favouredName && sideField === 'away') favouredName = firstString(away.full_name);
  if (!favouredName) {
    favouredName = firstString(homeFavoured ? home.full_name : away.full_name);
  }

  // The API ships the adjective at probability.pick_strength.label, derived
  // from the favoured side's own probability. The other names are older
  // spellings kept as a fallback, and leanWord is the last resort so the chip
  // still reads correctly against a server that sends none of them.
  const pickStrength = probability.pick_strength || {};
  const word = firstString(
    pickStrength.label,
    probability.lean_label, probability.confidence_label,
    probability.strength_label, probability.descriptor,
  ) || leanWord(pFavoured);

  const base = firstNumber(meta.baseline_always_home);
  // Distance from the always-home baseline. The API ships this already in
  // PERCENTAGE POINTS at baseline_distance.abs_points; every other source here
  // is a FRACTION, so it is converted once and the component renders a ready
  // number. Mixing the two units would print "270.0 points" for 2.7.
  const baselineDistance = probability.baseline_distance || {};
  const gapPoints = firstNumber(baselineDistance.abs_points);
  const gap = gapPoints != null ? gapPoints / 100 : firstNumber(
    probability.points_over_baseline,
    probability.edge_over_baseline,
    pHome != null && base != null ? Math.abs(pHome - base) : null,
  );

  // The server owns this threshold (it ships toss_up_half_width alongside),
  // so prefer its verdict and fall back to the local gate only when absent.
  // Deciding it in two places let the chip say "Toss-up" while the sentence
  // under it stayed hidden.
  const tossUp = typeof probability.is_toss_up === 'boolean'
    ? probability.is_toss_up
    : isTossUp(pHome);

  // THE WHOLE VERDICT STRING, AS THE SERVER COMPOSED IT.
  //
  // `app.py:_pick_strength` builds `text` deliberately: the label alone on a
  // toss-up, and "label: team" otherwise, because naming a favourite on a
  // near-even split contradicts the sentence printed directly under it.
  // Nothing here read that field, so the chip reassembled the word and the
  // team name unconditionally and printed a named pick on 80 of the 870
  // ordered matchups, including into the clipboard. The local composition is
  // kept only as a fallback for a server that sends no text, and it applies
  // the same rule.
  const text = firstString(pickStrength.text, probability.verdict_text)
    || (favouredName && !tossUp ? `${word}: ${favouredName}` : word);

  return {
    pHome,
    pAway,
    word,
    text,
    favouredName,
    pFavoured,
    baseline: base,
    baselineGap: gap,
    tossUp,
  };
}

/**
 * True when rest and back-to-back are assumed rather than measured.
 *
 * The serving state ships a constant 2 days of rest and no back-to-back for
 * every team, so the factor says nothing about any particular night. The
 * backend is adding a flag for this; until the spelling is fixed, accept any
 * of them, and treat a null rest_days as the same claim.
 */
export function isScheduleAssumed(prediction) {
  if (!prediction) return false;
  const meta = prediction.meta || {};
  const matchup = prediction.matchup || {};
  const home = matchup.home || {};
  const away = matchup.away || {};
  const flags = [
    meta.assumed_schedule, meta.schedule_assumed, meta.rest_assumed,
    matchup.assumed_schedule, matchup.schedule_assumed, matchup.rest_assumed,
    home.rest_assumed, away.rest_assumed,
  ];
  if (flags.some((f) => f === true)) return true;
  const restReported = 'rest_days' in home || 'rest_days' in away;
  if (restReported && home.rest_days == null && away.rest_days == null) return true;
  return false;
}

/**
 * How many recent games the participation rate is measured over, if the service
 * says. The window is a server constant (`config.ROLL_WINDOW`) that the front
 * end cannot see, so copy that hardcoded a 5 would start lying silently the day
 * it changed. Null means the UI says "recent games" instead of inventing a
 * number.
 */
export function participationWindow(prediction) {
  const meta = (prediction && prediction.meta) || {};
  const n = firstNumber(
    meta.participation_window, meta.roll_window, meta.rolling_window_games,
  );
  return n != null && n > 0 ? Math.round(n) : null;
}

/** The team rating the model actually used, not a sum of the listed rows. */
export function rotationTalent(prediction, side) {
  const rotation = (prediction && prediction.rotation) || {};
  const s = rotation[side] || {};
  return firstNumber(s.talent);
}

/** A number formatted to `digits`, or `fallback` when the field is missing or junk. */
export function formatNumber(value, digits = 2, fallback = 'not reported') {
  const n = firstNumber(value);
  return n == null ? fallback : n.toFixed(digits);
}

/**
 * Plain words for the model's internal feature names.
 *
 * The backend names features like `D_avail`. Nobody outside the project knows
 * what that is, so the UI translates the ones it recognises and prints anything
 * else exactly as sent rather than guessing at a meaning.
 */
const FEATURE_WORDS = {
  d_avail: 'how much of the rotation is available to play',
  d_hhi: 'how much the minutes are concentrated in a few players',
  d_talent: 'the quality of the players available',
  d_pm: 'the career plus-minus of the players available',
  d_elo: 'team strength',
  d_std_net: 'recent scoring margin',
  d_rest: 'days of rest',
  d_b2b: 'back-to-back games',
  d_n_rot: 'how many players are in the rotation',
};

/** Plain words for a feature name, falling back to the name as sent. */
export function featureWords(name) {
  const key = String(name == null ? '' : name).trim().toLowerCase();
  if (!key) return null;
  return FEATURE_WORDS[key] || String(name).trim();
}

/** First real boolean, else null, so false stays distinguishable from absent. */
function firstBool(...values) {
  for (const v of values) {
    if (typeof v === 'boolean') return v;
  }
  return null;
}

/** Tier words that mean the model is past the edge of its own evidence. */
const EXTRAPOLATED_TIERS = [
  'extrapolated', 'extrapolating', 'extrapolation',
  'out_of_distribution', 'out-of-distribution', 'ood', 'unsupported',
];

/** Every place a list of features that left the training range might arrive. */
function extrapolationLists(prediction) {
  const probability = (prediction && prediction.probability) || {};
  const meta = (prediction && prediction.meta) || {};
  const lists = [
    probability.out_of_range_features, probability.features_out_of_range,
    probability.extrapolated_features, probability.out_of_range,
    meta.out_of_range_features, meta.features_out_of_range,
    meta.extrapolated_features, meta.out_of_range,
  ];
  [prediction && prediction.extrapolation, probability.extrapolation, meta.extrapolation]
    .forEach((block) => {
      if (!block) return;
      if (Array.isArray(block)) { lists.push(block); return; }
      if (typeof block !== 'object') return;
      lists.push(block.features, block.out_of_range, block.out_of_range_features);
      // A single-feature block, the shape the feature review proposed.
      if (block.feature || block.name) lists.push([block]);
    });
  return lists.filter((l) => Array.isArray(l));
}

/** One out-of-range feature, reduced to a label and a distance in standard deviations. */
function readReason(item) {
  if (typeof item === 'string') {
    const label = featureWords(item);
    return label ? { label, sd: null } : null;
  }
  if (!item || typeof item !== 'object') return null;
  const label = firstString(item.label, item.description)
    || featureWords(firstString(item.feature, item.name, item.feature_name, item.id));
  if (!label) return null;
  const sd = firstNumber(
    item.sd, item.sds, item.z, item.z_score, item.sigma,
    item.std_devs, item.standard_deviations, item.n_sd, item.sd_from_mean,
  );
  return { label, sd: sd == null ? null : Math.abs(sd) };
}

/**
 * Is this prediction an extrapolation rather than a calibrated probability?
 *
 * The backend is adding these fields while this front end is being fixed and
 * the spellings are not settled, so every plausible one is accepted and none is
 * required. Any one of three independent signals is enough: `calibrated` sent
 * as false, a confidence tier that says extrapolated, or a named list of
 * features that left the training range. The list is extra detail rather than
 * the trigger, so a bare flag still greys the headline, and a list with no flag
 * still raises the notice.
 */
export function readExtrapolation(prediction) {
  const probability = (prediction && prediction.probability) || {};
  const meta = (prediction && prediction.meta) || {};

  const tier = firstString(
    probability.confidence_tier, probability.tier, probability.confidence,
    meta.confidence_tier,
  );
  const tierSaysSo = tier != null && EXTRAPOLATED_TIERS.indexOf(tier.toLowerCase()) !== -1;

  const calibrated = firstBool(
    probability.calibrated, probability.is_calibrated,
    meta.calibrated, meta.is_calibrated,
  );

  const flagged = firstBool(
    probability.extrapolated, probability.extrapolating, probability.out_of_distribution,
    meta.extrapolated, meta.extrapolating, meta.out_of_distribution,
  );

  const reasons = [];
  const seen = {};
  extrapolationLists(prediction).forEach((list) => {
    list.forEach((item) => {
      const r = readReason(item);
      if (r && !seen[r.label]) { seen[r.label] = true; reasons.push(r); }
    });
  });
  // Worst offender first so the list leads with the number that explains most.
  // An unmeasured distance sorts last rather than first.
  reasons.sort((a, b) => (b.sd == null ? -1 : b.sd) - (a.sd == null ? -1 : a.sd));

  return {
    extrapolated: Boolean(
      flagged === true || tierSaysSo || calibrated === false || reasons.length > 0,
    ),
    calibrated,
    tier,
    reasons,
  };
}
