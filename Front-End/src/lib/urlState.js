/**
 * The matchup and the what-if overrides, mirrored into the address bar.
 *
 * Why this exists: everything the app shows was held in component state, so a
 * reload wiped it, a bookmark pointed at an empty picker, the back button did
 * nothing, and there was no way at all to send someone the thing you were
 * looking at. For a product whose whole output is one interesting page, that
 * removes the only way it ever gets passed around.
 *
 * The scheme, kept short enough to paste into a message:
 *
 *   ?home=bos&away=den&date=2025-12-08&out_home=201,202&out_away=301
 *
 *   home      three-letter team code, lower case, home side
 *   away      three-letter team code, lower case, away side
 *   date      the tipoff, YYYY-MM-DD, absent when no date was chosen
 *   out_home  person ids the reader marked out on the home side, comma separated
 *   out_away  the same for the away side
 *
 * Deliberate choices. Unknown codes are dropped rather than passed to the API,
 * so a mistyped link lands on the empty picker instead of an error. Override
 * lists are truncated to the same per-side cap the UI enforces, because a
 * crafted URL must not be able to ask for a line-up the app refuses to draw.
 * Ids are integers only. And it is `replaceState`, not `pushState`: flipping
 * through five opponents should not bury the page under five back-button
 * presses, which is what a history entry per keystroke feels like.
 *
 * One honest limitation. A marked-out player disappears from the API response
 * (his weight is zero, so he falls outside the top rows), so the app learns his
 * name only when the reader ticks the box. A link restored from the URL
 * therefore shows "player 201" on the chip until he is put back. The id is
 * still the right thing to carry: it is what the API takes, and a name in a URL
 * would be both longer and ambiguous.
 */
import { getTeam } from './teamColors';
import { MAX_OUT_PER_SIDE } from './overrides';
import { cleanTipoffDate } from './tipoffDate';

/** A team code that this build actually knows, lower case, or ''. */
function cleanCode(raw) {
  const code = String(raw == null ? '' : raw).trim().toLowerCase();
  if (!/^[a-z]{3}$/.test(code)) return '';
  return getTeam(code) ? code : '';
}

/** A comma separated id list, as unique integers, capped at the per-side limit. */
function cleanIds(raw) {
  if (raw == null) return [];
  const out = [];
  String(raw).split(',').forEach((part) => {
    const t = part.trim();
    if (!/^\d{1,12}$/.test(t)) return;
    const id = Number(t);
    if (!Number.isFinite(id) || id <= 0) return;
    if (out.indexOf(id) === -1 && out.length < MAX_OUT_PER_SIDE) out.push(id);
  });
  return out;
}

/** The state carried by a query string, with everything unusable dropped. */
export function readUrlState(search) {
  let params;
  try {
    params = new URLSearchParams(String(search || ''));
  } catch (e) {
    return { homeCode: '', awayCode: '', gameDate: '', forcedOut: { home: [], away: [] } };
  }
  const homeCode = cleanCode(params.get('home'));
  const gameDate = cleanTipoffDate(params.get('date'));
  let awayCode = cleanCode(params.get('away'));
  // The API refuses a team against itself, and the pickers exclude each
  // other, so a link naming one team twice keeps the home side only.
  if (awayCode && awayCode === homeCode) awayCode = '';
  return {
    homeCode,
    awayCode,
    gameDate,
    forcedOut: {
      home: homeCode ? cleanIds(params.get('out_home')) : [],
      away: awayCode ? cleanIds(params.get('out_away')) : [],
    },
  };
}

/** The query string for a state, including the leading '?', or '' when empty. */
export function buildSearch(homeCode, awayCode, forcedOut, gameDate) {
  const f = forcedOut || {};
  const parts = [];
  const home = cleanCode(homeCode);
  const away = cleanCode(awayCode);
  const date = cleanTipoffDate(gameDate);
  if (home) parts.push(`home=${home}`);
  if (away) parts.push(`away=${away}`);
  // After the teams, because the teams are what a reader scans a link for, and
  // only when a date was actually chosen, so a shared link cannot imply a
  // tipoff nobody picked.
  if (date) parts.push(`date=${date}`);
  const outHome = home ? cleanIds((f.home || []).join(',')) : [];
  const outAway = away ? cleanIds((f.away || []).join(',')) : [];
  if (outHome.length > 0) parts.push(`out_home=${outHome.join(',')}`);
  if (outAway.length > 0) parts.push(`out_away=${outAway.join(',')}`);
  return parts.length === 0 ? '' : `?${parts.join('&')}`;
}

/**
 * Point the address bar at the current state, without adding a history entry.
 *
 * Returns the full URL it settled on, so the share summary quotes exactly what
 * is in the bar. Every step is guarded: `history.replaceState` throws on a
 * file:// page and in some embedded contexts, and a share button is not worth
 * taking the app down for.
 */
export function writeUrlState(homeCode, awayCode, forcedOut, gameDate) {
  if (typeof window === 'undefined' || !window.location) return null;
  const search = buildSearch(homeCode, awayCode, forcedOut, gameDate);
  const base = window.location.href.split('?')[0].split('#')[0];
  const next = base + search;
  try {
    if (window.history && typeof window.history.replaceState === 'function') {
      window.history.replaceState(null, '', search === '' ? base : search);
    }
  } catch (e) {
    // The bar keeps whatever it had. The URL returned below is still correct.
  }
  return next;
}
