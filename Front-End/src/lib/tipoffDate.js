/**
 * The tipoff date the reader can choose, and what the API says about it.
 *
 * Why this exists. Two of the model's nine features, D_rest and D_b2b, are
 * computed from the gap between a team's last played game and the tipoff. The
 * API has always honoured a `gameDate` in the request body; the front end never
 * sent one, so both features were identically zero for every prediction any
 * real reader has ever seen, and a constant tilt was applied against the home
 * team on every request.
 *
 * Why it could not ship earlier. Until the API stopped reporting the CLIPPED
 * feature value under the name `rest_days`, a date control would have narrated
 * a 346-day gap as six days of rest to every reader who picked a date. That is
 * fixed on the server first, and this module is the client half of keeping it
 * honest: the helpers below read what the response says about the date it was
 * given, so the UI can state a limitation instead of printing a number nobody
 * measured.
 *
 * The date format is the one `<input type="date">` produces and the API parses:
 * YYYY-MM-DD, no time, no zone. A date with a time would invite the reader to
 * believe the model sees tipoff times, which it does not.
 */

/** YYYY-MM-DD and nothing else. */
const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/;

/**
 * A usable YYYY-MM-DD string, or '' for "no date chosen".
 *
 * Anything unparseable becomes '', which is the neutral state rather than an
 * error: a mistyped date in a pasted link must land on "no date" and the
 * existing assumed-schedule disclosure, never on a request the API will refuse.
 */
export function cleanTipoffDate(raw) {
  const text = String(raw == null ? '' : raw).trim();
  if (!ISO_DAY.test(text)) return '';
  // Reject the calendar impossibilities the regex lets through, such as
  // 2026-02-31, by round-tripping through Date.
  const [y, m, d] = text.split('-').map(Number);
  const probe = new Date(Date.UTC(y, m - 1, d));
  if (Number.isNaN(probe.getTime())) return '';
  if (probe.getUTCFullYear() !== y || probe.getUTCMonth() !== m - 1
      || probe.getUTCDate() !== d) return '';
  return text;
}

/** Today in the reader's own zone, as YYYY-MM-DD. */
export function todayIso(now) {
  const t = now instanceof Date ? now : new Date();
  const pad = (n) => String(n).padStart(2, '0');
  return `${t.getFullYear()}-${pad(t.getMonth() + 1)}-${pad(t.getDate())}`;
}

/**
 * What the response says about the date it was given, as plain sentences.
 *
 * Returns `{ supplied, measured, clamped, stalePlayerLayer, messages }`.
 * `messages` is what the UI shows, and it is built from the server's own
 * `warnings` array wherever there is one, so the client is not inventing its
 * own account of why a number is missing.
 */
export function readScheduleNotes(prediction) {
  const out = {
    supplied: false, measured: false, clamped: false, stalePlayerLayer: false,
    messages: [],
  };
  if (!prediction) return out;

  const matchup = prediction.matchup || {};
  const schedule = prediction.schedule || {};
  const layer = prediction.player_layer || {};
  const warnings = Array.isArray(prediction.warnings) ? prediction.warnings : [];

  out.supplied = matchup.game_date_supplied === true;
  out.clamped = matchup.game_date_clamped === true;
  out.measured = out.supplied && schedule.assumed === false;
  out.stalePlayerLayer = layer.stale_across_season_boundary === true;

  warnings.forEach((w) => {
    if (!w || typeof w.message !== 'string' || w.message.trim() === '') return;
    out.messages.push({ code: String(w.code || 'warning'), message: w.message.trim() });
  });

  // A date was sent and the server still would not measure rest from it, and it
  // said nothing about why. Say that much rather than leaving the reader to
  // notice a blank where a day count was.
  if (out.supplied && !out.measured && out.messages.length === 0) {
    out.messages.push({
      code: 'rest_not_measured',
      message: 'Rest and back-to-backs could not be measured for this date, so they are '
        + 'assumed neutral and equal for both teams.',
    });
  }
  return out;
}

/** The earliest date worth offering: the day after the state was taken. */
export function earliestUsefulDate(prediction) {
  const matchup = (prediction && prediction.matchup) || {};
  const dates = ['home', 'away']
    .map((side) => (matchup[side] || {}).last_game_date)
    .filter((d) => typeof d === 'string' && d.length >= 10)
    .map((d) => d.slice(0, 10));
  if (dates.length === 0) return '';
  return dates.sort()[dates.length - 1];
}
