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

/**
 * The 30 teams, sorted once.
 *
 * Sorted at module scope rather than per call: the data is a static import that
 * cannot change, and this was being copied and re-sorted on every render of
 * both pickers, which also meant 30 fresh menu items each time for no reason.
 */
export const ALL_TEAMS = teamAssets.teams
  .slice()
  .sort((a, b) => a.full_name.localeCompare(b.full_name));

export function allTeams() {
  return ALL_TEAMS;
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

/** Mix a colour towards white by `t`, so it lightens without changing hue much. */
function lightenHex(hex, t) {
  const c = hexToRgb(hex);
  if (!c) return hex;
  const byte = (v) => {
    const n = Math.max(0, Math.min(255, Math.round(v + (255 - v) * t)));
    return (n < 16 ? '0' : '') + n.toString(16);
  };
  return `#${byte(c.r)}${byte(c.g)}${byte(c.b)}`.toUpperCase();
}

/** True when a surface is light enough that dark things read on it. */
export function isLightSurface(surface) {
  return luminance(surface == null ? PAPER : surface) > 0.5;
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
 *
 * `surface` is the page colour the plate itself will sit on, and it decides
 * which way the walk goes. This is the one place the second theme genuinely
 * changes the arithmetic: on the light page the plate is darkened, and on the
 * dark page darkening it would hide the plate in the background it is drawn on,
 * so it is lightened instead and the text flips to ink. Both directions end at
 * a provably passing pair, because pure black under white text and pure white
 * under ink text are the two extremes of the range.
 */
export function onFillLabel(hex, surface) {
  const onInk = contrastRatio(hex, INK);
  const onPaper = contrastRatio(hex, PAPER);
  if (onInk >= MIN_TEXT_CONTRAST || onPaper >= MIN_TEXT_CONTRAST) {
    return { bg: hex, fg: onInk >= onPaper ? INK : PAPER, derived: false };
  }
  if (isLightSurface(surface)) {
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
  for (let t = 5; t <= 100; t += 5) {
    const tint = lightenHex(hex, t / 100);
    if (contrastRatio(tint, INK) >= MIN_TEXT_CONTRAST) {
      return { bg: tint, fg: INK, derived: true };
    }
  }
  return { bg: PAPER, fg: INK, derived: true };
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
 *
 * A TEAM IS THE SAME COLOUR IN BOTH THEMES
 *
 * The near-ink test above rejects a fill that is nearly white OR nearly black,
 * in either theme, even though on the dark page it is only the near-black end
 * that disappears. Keeping the test symmetric means a team looks like itself
 * whichever theme the reader is in, which matters because the colour is how the
 * team is identified. The cost is that a brand fill can land close to the
 * surface at one end or the other, and that is paid for where it belongs: every
 * filled shape in the app is drawn with a 1px outline in `chart.outline`, which
 * is proved to clear 3:1 against the page in both modes, so the shape keeps its
 * silhouette even when the fill inside it does not.
 */
const COLLISION_RATIO = 1.1;

/**
 * THE one colour for a team, before any pair is considered.
 *
 * Exported because the picker needs the same answer the charts get. The picker
 * used to read `primary_color` straight out of the team table while every
 * chart went through the near-ink rejection below, so for 9 of the 30 teams
 * the disc in the picker was one colour and the same team's bar, code plate and
 * factor bars were another. The worst case was Utah at home to Milwaukee,
 * where Milwaukee's picker green is Utah's chart fill: with the logos gone,
 * colour plus the three-letter code is the whole identity system, and it
 * disagreed with itself.
 *
 * `fallback` is only reached by a team this build does not know, or one whose
 * primary AND secondary are both near the ink.
 */
export function teamFill(code, fallback = NEUTRAL_HOME) {
  const t = getTeam(code);
  if (!t) return fallback;
  const ok = [t.primary_color, t.secondary_color].find((c) => c && !isNearInk(c));
  return ok || fallback;
}

export function matchupColors(homeCode, awayCode) {
  let home = teamFill(homeCode, NEUTRAL_HOME);
  let away = teamFill(awayCode, NEUTRAL_AWAY);
  if (contrastRatio(home, away) <= COLLISION_RATIO) {
    away = NEUTRAL_AWAY;
    if (contrastRatio(home, away) <= COLLISION_RATIO) home = NEUTRAL_HOME;
  }
  return { home, away };
}
