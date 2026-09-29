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

/** Text colour with adequate contrast against a filled swatch. */
export function textOn(hex) {
  return luminance(hex) > 0.45 ? '#111827' : '#FFFFFF';
}

/**
 * Resolve a usable colour pair for a matchup.
 *
 * Two constraints, both real: 11 of the 30 teams carry #FFFFFF or #000000 as a
 * brand colour, which vanishes against the page; and several teams share a
 * byte-identical primary, so two teams in one chart can come out the same. We
 * walk a candidate chain and fall back to a validated neutral pair. Colour is
 * therefore never the only channel — every chart also carries a label.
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
