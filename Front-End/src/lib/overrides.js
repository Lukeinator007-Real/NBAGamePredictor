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

/** The standing notice shown above the verdict whenever an override is active. */
export function whatIfSentence(n) {
  const who = n === 1 ? '1 player' : `${n} players`;
  return `What-if scenario: ${who} marked out by you. This is not a measured matchup, `
    + `and it gets less reliable the more players you take out.`;
}
