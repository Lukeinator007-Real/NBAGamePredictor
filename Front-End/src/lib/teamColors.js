import teamAssets from '../data/team_info.json';

const NEUTRAL_HOME = '#2563EB';
const NEUTRAL_AWAY = '#EA580C';

const byCode = {};
teamAssets.teams.forEach((t) => { byCode[t.team] = t; });

export function getTeam(code) {
  return byCode[code] || null;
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
 * fix it. A few brand fills sit in a band where neither colour reaches 4.5:1,
 * so callers that draw small text on a fill also stroke it (see the split bar).
 */
export function textOn(hex) {
  return contrastRatio(hex, INK) >= contrastRatio(hex, PAPER) ? INK : PAPER;
}

/**
 * Resolve a usable colour pair for a matchup.
 *
 * Two constraints, both real: 11 of the 30 teams carry #FFFFFF or #000000 as a
 * brand colour, which vanishes against the page; and several teams share a
 * byte-identical primary, so two teams in one chart can come out the same. We
 * walk a candidate chain and fall back to a validated neutral pair. Colour is
 * therefore never the only channel, and every chart also carries a label.
 */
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
  if (home.toUpperCase() === away.toUpperCase()) {
    away = NEUTRAL_AWAY;
    if (home.toUpperCase() === away.toUpperCase()) home = NEUTRAL_HOME;
  }
  return { home, away };
}
