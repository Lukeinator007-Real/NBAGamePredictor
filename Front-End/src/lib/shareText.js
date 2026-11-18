/**
 * The prediction as a block of plain text, for pasting into a conversation.
 *
 * The thing people actually do with this app is argue with their friends, and
 * the only tool they had for it was a screenshot: it crops badly, it carries no
 * date, and the qualifiers are the first thing cropped out.
 *
 * So the rule for this text is that it cannot be more confident than the page
 * it came from. Everything the interface attaches to the number travels with
 * it: how old the team data is, that rest is assumed rather than looked up,
 * that a what-if line-up is not a measured matchup, and, when the model is
 * extrapolating, that the figure is not a calibrated probability at all. A
 * summary that dropped those would be the product's own copy arguing against
 * its own interface.
 */
import {
  daysSince, formatDay, isScheduleAssumed, readExtrapolation, readVerdict,
  wholePercentPair, STALE_AFTER_DAYS,
} from './predictionFields';
import { overrideCount } from './overrides';

/** For measured aggregates over thousands of games, where a tenth is resolved. */
const pct = (v) => `${(v * 100).toFixed(1)}%`;

/** The two or three factors that moved this prediction most, as sentences. */
function topFactors(prediction, limit = 2) {
  const groups = (prediction && prediction.explanation && prediction.explanation.groups) || [];
  return groups
    .filter((g) => g && typeof g.logodds === 'number' && Number.isFinite(g.logodds) && g.sentence)
    .slice()
    .sort((a, b) => Math.abs(b.logodds) - Math.abs(a.logodds))
    .slice(0, limit)
    .map((g) => `${g.label}: ${g.sentence}`);
}

/**
 * The share text for a prediction, or '' when there is nothing to share.
 *
 * `url` is the link the reader should get, normally the address bar as
 * urlState.writeUrlState left it. `forcedOut` is the override state, which the
 * payload cannot be asked for: the API answers a what-if without saying it was
 * one.
 */
export function shareSummary(prediction, options = {}) {
  if (!prediction || !prediction.matchup) return '';
  const { url, forcedOut } = options;
  const matchup = prediction.matchup;
  const home = (matchup.home && matchup.home.full_name) || 'Home';
  const away = (matchup.away && matchup.away.full_name) || 'Away';
  const v = readVerdict(prediction);
  const x = readExtrapolation(prediction);
  const pHome = v.pHome == null ? 0.5 : v.pHome;
  const pAway = v.pAway == null ? 1 - pHome : v.pAway;

  // The two game probabilities are whole percentages, exactly as the page shows
  // them: a summary that quoted a tenth of a point would be more confident than
  // the screen it was copied from. See wholePercentPair.
  const whole = wholePercentPair(pHome, pAway);
  const lines = [];
  lines.push(`${home} ${whole.home}% at home against ${away} ${whole.away}%`);

  if (x.extrapolated) {
    lines.push(`${v.favouredName ? `Leans ${v.favouredName}. ` : ''}These are not calibrated `
      + 'probabilities. The model has not seen line-ups like these, so it is extrapolating '
      + 'past its own evidence. Read the figures as a direction, not as percentages.');
  } else {
    // The server's own composed verdict string, which names no favourite on a
    // toss-up. Reassembling the word and the team name here is how the pasted
    // summary came to name a pick and then say underneath that the model was
    // barely separating the two teams.
    if (v.text) lines.push(v.text);
    const phrase = prediction.probability && prediction.probability.frequency_phrase;
    if (phrase) lines.push(String(phrase));
    if (v.tossUp) {
      lines.push('This is close to an even split. The model is barely separating these two.');
    }
  }

  // The line the page prints in bold directly under the percentages. It was
  // the one qualifier the share text dropped, while keeping the accuracy
  // figure, so the pasted version was more confident than the screen it came
  // from. That is the one thing this text is not allowed to be.
  lines.push('No injury or lineup news is in this. A late scratch can outweigh every factor '
    + 'behind it.');

  const gameDay = formatDay(matchup.game_date);
  if (gameDay) lines.push(`Prediction for ${gameDay}.`);

  const meta = prediction.meta || {};
  const stateDay = formatDay(meta.state_as_of);
  const age = daysSince(meta.state_as_of);
  if (stateDay) {
    lines.push(age != null && age > STALE_AFTER_DAYS
      ? `Team and roster data is from ${stateDay}, ${age} days ago. Trades, injuries and `
        + 'current form since then are not in it.'
      : `Team and roster data through ${stateDay}.`);
  }

  if (isScheduleAssumed(prediction)) {
    lines.push('No schedule is loaded, so rest and back-to-backs are assumed to be the same '
      + 'for both teams. That part is an assumption, not a measurement.');
  }

  const out = overrideCount(forcedOut);
  if (out > 0) {
    lines.push(`What-if: ${out === 1 ? '1 player' : `${out} players`} marked out by hand, so `
      + 'this is not a measured matchup.');
  }

  const factors = topFactors(prediction);
  if (factors.length > 0) lines.push(`Why: ${factors.join(' ')}`);

  const h = meta.holdout || {};
  if (typeof h.accuracy === 'number' && Number.isFinite(h.accuracy)) {
    const base = typeof h.always_home === 'number' && Number.isFinite(h.always_home)
      ? ` Always picking the home team gets ${pct(h.always_home)}.`
      : '';
    // Not "games it had never seen". Those games were scored one season at a
    // time by a fit that had only seen earlier seasons, and the shipped
    // weights were then refitted on them, so the pasted summary carried the
    // same false claim the honesty panel did. Review round 2, finding F1.
    lines.push(`Backtest: the model called ${pct(h.accuracy)} of games correctly, scored one `
      + `season at a time before the shipped version was refitted on them.${base}`);
  }

  if (url) lines.push(url);
  lines.push('Probabilities, not forecasts. Even a strong lean loses often, and nothing here '
    + 'is betting advice.');

  return lines.join('\n');
}

export default shareSummary;
