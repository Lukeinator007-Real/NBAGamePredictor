/**
 * The limit on the what-if override, and the words that explain it.
 *
 * Why there is a limit at all: the model was fitted on real line-ups, where a
 * team is missing one or two rotation players on a bad night. Mark out eleven
 * and the availability and minute-concentration inputs land tens of standard
 * deviations from anything in training, the calibration step has no support
 * there, and the app answers 99.3 percent in the same confident type as a
 * normal prediction. Four per side keeps the feature inside the range of real
 * absences while still covering the question people actually ask, which is
 * "what if these two or three sit".
 *
 * The cap is a product decision, not a model constant, so it lives here on its
 * own where it can be found and changed in one place.
 */
export const MAX_OUT_PER_SIDE = 4;

/** Shown when the user tries to mark out a fifth player on one side. */
export const CAP_MESSAGE = `Four is the most absences this app will model for one team. `
  + `Past four, the line-up stops resembling anything the model was trained on, so the `
  + `answer would look confident without meaning much. Untick someone to free up a slot.`;

/** Has this side used up its four slots? */
export function atCap(list) {
  return (list || []).length >= MAX_OUT_PER_SIDE;
}

/** How many players the user has marked out across both sides. */
export function overrideCount(forcedOut) {
  const f = forcedOut || {};
  return ((f.home || []).length) + ((f.away || []).length);
}

/**
 * How many absences the SERVER says it actually applied.
 *
 * `overrideCount` counts what this client asked for, which is the right number
 * for the four-per-side cap and for the tick boxes. It is the wrong number for
 * the notice above the verdict. An id that is on no roster in the build being
 * served, which is what a stale or cross-team shared link carries, is reported
 * back under `overrides.ignored` and changes nothing, so counting the request
 * put "1 player marked out in this link" above a probability with nobody sat,
 * directly above the server's own warning saying nobody was sat. The page is
 * not allowed to claim a scenario the API declined to run.
 *
 * Falls back to the request when the response carries no `overrides` block, so
 * a payload from a build before this field still renders as it used to.
 */
export function appliedOverrideCount(prediction, forcedOut) {
  const applied = ((prediction || {}).overrides || {}).applied;
  if (!applied) return overrideCount(forcedOut);
  const n = (key) => (Array.isArray(applied[key]) ? applied[key].length : 0);
  return n('homeUnavailable') + n('awayUnavailable');
}

/**
 * The standing notice shown above the verdict whenever an override is active.
 *
 * `fromLink` is true when the absences arrived in the query string rather than
 * from this reader's clicks. The sentence said "marked out by you" either way,
 * so a shared what-if link opened by a recipient attributed somebody else's
 * scenario to them, which is both wrong and the kind of wrong that makes a
 * reader distrust everything else on the page.
 */
export function whatIfSentence(n, fromLink = false) {
  const who = n === 1 ? '1 player' : `${n} players`;
  const by = fromLink ? 'marked out in this link' : 'marked out by you';
  return `What-if scenario: ${who} ${by}. This is not a measured matchup, `
    + `and it gets less reliable the more players you take out.`;
}
