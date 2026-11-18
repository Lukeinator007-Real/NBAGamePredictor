import teamAssets from '../data/team_info.json';

const NEUTRAL_HOME = '#2563EB';
const NEUTRAL_AWAY = '#EA580C';

const byCode = {};
teamAssets.teams.forEach((t) => { byCode[t.team] = t; });

/**
 * Look a team up by its three-letter code.
 *
 * The codes in team_info.json are lower case and the API echoes whatever case
 * it was given, so the lookup is case-insensitive. Colours are now derived from
 * the returned payload rather than from the picker state, which is exactly
 * where a case mismatch would silently fall back to the neutral pair.
 */
export function getTeam(code) {
  if (code == null) return null;
  return byCode[String(code).trim().toLowerCase()] || null;
}

export function allTeams() {
  return teamAssets.teams.slice().sort((a, b) => a.full_name.localeCompare(b.full_name));
}

function hexToRgb(hex) {
  const h = String(hex || '').replace('#', '');
  if (h.length !== 6) return null;
  return {
    r: parseInt(h.slice(0, 2), 16),
    g: parseInt(h.slice(2, 4), 16),
    b: parseInt(h.slice(4, 6), 16),
  };
}

function luminance(hex) {
  const c = hexToRgb(hex);
  if (!c) return 0.5;
  const f = (v) => {
    const s = v / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b);
}

/** True when a colour is so close to white or black that it disappears on the page. */
function isNearInk(hex) {
  const l = luminance(hex);
  return l > 0.85 || l < 0.03;
}

export const INK = '#111827';
export const PAPER = '#FFFFFF';

/** WCAG 2.x contrast ratio between two colours, 1 to 21. */
export function contrastRatio(a, b) {
  const la = luminance(a);
  const lb = luminance(b);
  const hi = Math.max(la, lb);
  const lo = Math.min(la, lb);
  return (hi + 0.05) / (lo + 0.05);
}

/**
 * Best of the two text colours against a filled swatch.
 *
 * The old version compared luminance to 0.45, which is wrong by more than a
 * factor of two: white text only reaches 4.5:1 below about 0.183. Computing
 * the real ratio and picking the winner fixes every team where a threshold can
 * fix it. Two brand fills sit in a band where neither colour reaches 4.5:1; for
 * those, callers draw the label on a plate instead, see `onFillLabel`.
 */
export function textOn(hex) {
  return contrastRatio(hex, INK) >= contrastRatio(hex, PAPER) ? INK : PAPER;
}

/** Small text needs this much contrast to pass WCAG 2.x AA. */
export const MIN_TEXT_CONTRAST = 4.5;

/** Graphical objects you need in order to read a chart need this much. */
export const MIN_OBJECT_CONTRAST = 3;

/** Multiply every channel, so a brand colour darkens without changing hue. */
function scaleHex(hex, k) {
  const c = hexToRgb(hex);
  if (!c) return hex;
  const byte = (v) => {
    const n = Math.max(0, Math.min(255, Math.round(v * k)));
    return (n < 16 ? '0' : '') + n.toString(16);
  };
  return `#${byte(c.r)}${byte(c.g)}${byte(c.b)}`.toUpperCase();
}

/**
 * A label colour pair that provably clears 4.5:1, for text drawn on a team fill.
 *
 * This is the honest answer to the Atlanta and Portland dead band. Their fill
 * #E03A3E has relative luminance 0.1922, which sits between the 0.1833 where
 * white text stops clearing 4.5:1 and the 0.2164 where dark text starts
 * clearing it, so NO choice of text colour passes on that fill. A text stroke
 * does make the glyphs readable, but it is a halo around letters rather than a
 * contrast ratio, and it is not what the success criterion measures. So rather
 * than stroke the text and call the row green, the caller changes the surface:
 * when neither candidate passes, the brand colour is darkened, hue intact,
 * until white text on it clears 4.5:1, and that darker shade is painted as a
 * plate behind the label. The arithmetic is checkable, every team passes, and
 * the team's own colour is still what identifies it.
 *
 * `derived` tells the caller whether it must paint the plate: false means the
 * raw fill already passes and the text can sit directly on it.
 */
export function onFillLabel(hex) {
  const onInk = contrastRatio(hex, INK);
  const onPaper = contrastRatio(hex, PAPER);
  if (onInk >= MIN_TEXT_CONTRAST || onPaper >= MIN_TEXT_CONTRAST) {
    return { bg: hex, fg: onInk >= onPaper ? INK : PAPER, derived: false };
  }
  // Walk the fill towards black. k = 0 is black at 17.7:1 against white text,
  // so this always terminates with a passing pair.
  for (let k = 95; k >= 0; k -= 5) {
    const shade = scaleHex(hex, k / 100);
    if (contrastRatio(shade, PAPER) >= MIN_TEXT_CONTRAST) {
      return { bg: shade, fg: PAPER, derived: true };
    }
  }
  return { bg: INK, fg: PAPER, derived: true };
}

/**
 * Two stacked strokes for a line that must stay visible on any fill.
 *
 * Returns the wide under-stroke first and the narrow over-stroke second. This
 * is provably sufficient rather than a hope: for the under-stroke (white) to
 * miss 3:1 the fill's luminance must exceed 0.3, and for the over-stroke (ink)
 * to miss it the luminance must be under 0.128, so at least one of the two
 * always clears 3:1, whatever colour it is drawn over. A single ink line, which
 * is what the baseline tick used to be, disappears on the six darkest fills.
 */
export const HALO_UNDER = PAPER;
export const HALO_OVER = INK;

/**
 * Resolve a usable colour pair for a matchup.
 *
 * Three constraints, all real: 11 of the 30 teams carry #FFFFFF or #000000 as a
 * brand colour, which vanishes against the page; several teams share a
 * byte-identical primary; and some pairs that differ in hex are
 * indistinguishable once luminance is what you measure, which is what a
 * red-green viewer is left with. Chicago against New York is 1.00:1. So the
 * collision test is a contrast ratio rather than string equality, and anything
 * at or under 1.1:1 falls through to a validated neutral.
 *
 * Pairs that differ but only a little (1.1:1 to 1.5:1) keep their brand colours
 * on purpose: recolouring a team is its own kind of lie, and the split bar draws
 * a haloed separator at the boundary plus both team codes, so the split is
 * readable without relying on the two fills differing at all.
 */
const COLLISION_RATIO = 1.1;

export function matchupColors(homeCode, awayCode) {
  const h = getTeam(homeCode);
  const a = getTeam(awayCode);
  const pick = (t, fallback) => {
    if (!t) return fallback;
    const candidates = [t.primary_color, t.secondary_color];
    const ok = candidates.find((c) => c && !isNearInk(c));
    return ok || fallback;
  };
  let home = pick(h, NEUTRAL_HOME);
  let away = pick(a, NEUTRAL_AWAY);
  if (contrastRatio(home, away) <= COLLISION_RATIO) {
    away = NEUTRAL_AWAY;
    if (contrastRatio(home, away) <= COLLISION_RATIO) home = NEUTRAL_HOME;
  }
  return { home, away };
}
