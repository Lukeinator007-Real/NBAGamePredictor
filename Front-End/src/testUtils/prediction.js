/**
 * Consistent edits to a captured payload, for tests that need a different split.
 *
 * WHY THIS EXISTS
 *
 * `lib/samplePrediction.js` is now a real captured `POST /api/predict` body,
 * generated from `Back-End/tests/fixtures/predict_bos_den.json`. One captured
 * body is one matchup at one tier, and which tier that is moves with the
 * promoted build: Boston at home to Denver was a toss-up under
 * `20261118T162425Z_c08071d` and is a slight lean to Denver under the build
 * holdout opening 6 promoted. So a test that wants a particular tier, a clear
 * favourite or a toss-up alike, has to set the probability here rather than
 * rely on where the capture happens to land.
 *
 * It must not change it by hand. The old suite did, and that is how the
 * fixture drifted from the server in the first place: setting
 * `probability.home = 0.62` and nothing else produces a body no server could
 * ever emit, because `pick_strength`, `favored_team`, `is_toss_up`,
 * `confidence_tier`, `baseline_distance` and the frequency sentence are all
 * derived from that number by `Back-End/api/app.py`. A component tested
 * against an impossible payload is a component tested against nothing.
 *
 * So the derivation lives here, once, and mirrors the server's. The bands are
 * `PICK_STRENGTH_BANDS` in `Back-End/api/app.py`, cut on the probability as
 * the reader sees it (a whole percentage), and
 * `Back-End/tests/test_api_contract.py` pins both the bands and the rounding
 * on the server's side.
 */

/** The server's bands, on the favoured side's rounded probability. */
const BANDS = [
  [0.55, 'toss_up', 'Toss-up'],
  [0.60, 'slight_lean', 'Slight lean'],
  [0.68, 'clear', 'Clear'],
  [Infinity, 'strong', 'Strong'],
];

const TOSS_UP_HALF_WIDTH = 0.03;

function band(pFavoured) {
  const shown = Math.round(pFavoured * 100) / 100;
  const found = BANDS.find(([hi]) => shown < hi);
  return { tier: found[1], label: found[2] };
}

const round = (v, digits) => {
  const k = 10 ** digits;
  return Math.round(v * k) / k;
};

/**
 * Set the home probability on a payload, and everything the server derives
 * from it. Mutates and returns the payload, which is what the test helpers
 * that call it expect.
 */
export function setProbability(prediction, pHome) {
  const p = prediction;
  const probability = p.probability || {};
  p.probability = probability;
  const matchup = p.matchup || {};
  const homeName = (matchup.home && matchup.home.full_name) || 'Home';
  const awayName = (matchup.away && matchup.away.full_name) || 'Away';

  const pFav = Math.max(pHome, 1 - pHome);
  const side = pHome >= 0.5 ? 'home' : 'away';
  const team = side === 'home' ? homeName : awayName;
  const { tier, label } = band(pFav);

  probability.home = round(pHome, 4);
  probability.away = round(1 - pHome, 4);
  probability.favored_side = side;
  probability.favored_team = team;
  probability.favored_probability = round(pFav, 4);
  probability.pick_strength = {
    basis: 'favoured_side_probability',
    extrapolated: Boolean(probability.extrapolated),
    favored_probability: round(pFav, 4),
    label,
    side,
    team,
    text: tier === 'toss_up' ? label : `${label}: ${team}`,
    tier,
  };
  probability.is_toss_up = Math.abs(Math.round(pHome * 100) / 100 - 0.5) < TOSS_UP_HALF_WIDTH;
  probability.toss_up_half_width = TOSS_UP_HALF_WIDTH;
  if (probability.confidence_tier !== 'extrapolated') probability.confidence_tier = tier;

  const base = (p.meta && p.meta.baseline_always_home) != null
    ? p.meta.baseline_always_home : 0.553;
  const signed = round((pHome - base) * 100, 1);
  probability.baseline_distance = {
    abs_points: Math.abs(signed),
    baseline: round(base, 4),
    baseline_label: 'always-pick-home holdout rate',
    direction: signed >= 0 ? 'home' : 'away',
    signed_points: signed,
    units: 'percentage points of home win probability',
  };
  probability.edge_over_baseline = round(Math.abs(pHome - base), 4);
  probability.frequency_phrase = 'If these two played 10 times under these conditions, the '
    + `model expects ${team} to win about ${Math.round(pFav * 10)}.`;
  return p;
}

/** A mutator for the `renderX(mutate)` helpers the component tests already use. */
export const withProbability = (pHome) => (prediction) => setProbability(prediction, pHome);

export default setProbability;
