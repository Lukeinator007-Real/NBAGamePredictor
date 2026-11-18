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
 * The adjective, derived from the FAVOURED side's probability.
 *
 * Used only when the backend sends no word of its own. The ordering is
 * monotone in the favoured probability, so the word can never fight the
 * number printed above it. "Edge" is deliberately avoided: it is betting
 * vocabulary for value against a price, and nothing here is a price.
 */
export function leanWord(pFavoured) {
  const p = typeof pFavoured === 'number' && Number.isFinite(pFavoured) ? pFavoured : 0.5;
  if (p < 0.52) return 'Too close to call';
  if (p < 0.57) return 'Slight lean';
  if (p < 0.65) return 'Clear lean';
  return 'Strong lean';
}

/** A toss-up is a near-even split, measured from 50 percent and nothing else. */
export function isTossUp(pHome) {
  if (typeof pHome !== 'number' || !Number.isFinite(pHome)) return false;
  return Math.abs(pHome - 0.5) < 0.02;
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

  return {
    pHome,
    pAway,
    word,
    favouredName,
    pFavoured,
    baseline: base,
    baselineGap: gap,
    // The server owns this threshold (it ships toss_up_half_width alongside),
    // so prefer its verdict and fall back to the local gate only when absent.
    // Deciding it in two places let the chip say "Toss-up" while the sentence
    // under it stayed hidden.
    tossUp: typeof probability.is_toss_up === 'boolean'
      ? probability.is_toss_up
      : isTossUp(pHome),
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

/** The team rating the model actually used, not a sum of the listed rows. */
export function rotationTalent(prediction, side) {
  const rotation = (prediction && prediction.rotation) || {};
  const s = rotation[side] || {};
  return firstNumber(s.talent);
}
