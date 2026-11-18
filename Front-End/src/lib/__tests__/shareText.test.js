import { shareSummary } from '../shareText';
import sample from '../samplePrediction';
import { withProbability } from '../../testUtils/prediction';

const clone = (x) => JSON.parse(JSON.stringify(x));
const NEWLINE = String.fromCharCode(10);

/** The captured matchup with a clear home favourite instead of a toss-up. */
const favoured = (p) => withProbability(0.62)(p);

describe('the pasteable summary', () => {
  test('carries both teams, both numbers and the verdict', () => {
    const text = shareSummary(favoured(clone(sample)));
    expect(text).toMatch(/Boston Celtics 62% at home against Denver Nuggets 38%/);
    expect(text).toMatch(/Clear: Boston Celtics/);
    expect(text).toMatch(/to win about 6/);
  });

  test('on a toss-up it names nobody, because the server named nobody', () => {
    // The captured matchup is a toss-up and the server composes the verdict
    // string itself. This text used to reassemble "word: team" from the parts,
    // so a pasted summary named a pick and then said underneath that the model
    // was barely separating the two teams.
    const text = shareSummary(sample);
    expect(text).toMatch(/^Boston Celtics 48% at home against Denver Nuggets 52%/);
    expect(text.split(NEWLINE)).toContain('Toss-up');
    expect(text).not.toMatch(/Toss-up: /);
    expect(text).toMatch(/close to an even split/);
  });

  test('it carries the bolded no-news line the page puts under the number', () => {
    // It carried the accuracy figure and dropped this, which made the pasted
    // version more confident than the screen it came from.
    const text = shareSummary(sample);
    expect(text).toMatch(/No injury or lineup news is in this/);
    expect(text).toMatch(/called 66.1% of games it had never seen/);
  });

  test('carries the date the team data stops on, so the figures cannot travel alone', () => {
    const text = shareSummary(sample);
    expect(text).toMatch(/Team and roster data (is from|through) Dec 7, 2025/);
  });

  test('says when the model is extrapolating instead of quoting a probability', () => {
    const p = clone(sample);
    p.probability.calibrated = false;
    const text = shareSummary(p);
    expect(text).toMatch(/not calibrated probabilities/);
    expect(text).toMatch(/direction, not as percentages/);
    expect(text).not.toMatch(/to win about/);
  });

  test('labels a what-if line-up as one', () => {
    const text = shareSummary(sample, { forcedOut: { home: [101], away: [] } });
    expect(text).toMatch(/What-if: 1 player marked out by hand/);
    expect(text).toMatch(/not a measured matchup/);
  });

  test('says when rest is assumed rather than measured', () => {
    const p = clone(sample);
    p.matchup.home.rest_days = null;
    p.matchup.away.rest_days = null;
    expect(shareSummary(p)).toMatch(/rest and back-to-backs are assumed/);
  });

  test('includes the top factors and the link, and ends on the caveat', () => {
    const text = shareSummary(sample, { url: 'http://localhost:3000/?home=bos&away=den' });
    // The two largest contributions in the captured payload, in order.
    expect(text).toMatch(/Why: Minutes-weighted player quality: /);
    expect(text).toMatch(/Projected availability: /);
    expect(text).toMatch(/http:\/\/localhost:3000\/\?home=bos&away=den/);
    expect(text.trim().endsWith('nothing here is betting advice.')).toBe(true);
  });

  test('an empty payload produces nothing rather than a broken message', () => {
    expect(shareSummary(null)).toBe('');
    expect(shareSummary({})).toBe('');
  });

  test('a payload missing every optional field still produces a usable summary', () => {
    const p = { matchup: { home: { full_name: 'A' }, away: { full_name: 'B' } } };
    const text = shareSummary(p);
    expect(text).toMatch(/A 50% at home against B 50%/);
    expect(text).toMatch(/betting advice/);
  });
});


/**
 * Review round 2, finding F1, second surface.
 *
 * The honesty panel was not the only place the claim appeared. The pasted
 * summary read "The model called 66.1% of games it had never seen correctly",
 * which is the same false statement about the weights that produced the
 * number, and it travels out of the app into a group chat where no caveat
 * follows it.
 */
describe('the share text does not claim the model never saw those games', () => {
  test('the retired phrasing is gone', () => {
    const text = shareSummary(sample);
    expect(text).not.toContain('it had never seen');
    expect(text).not.toContain('never saw');
  });

  test('it says the figure is a backtest scored before the refit', () => {
    const text = shareSummary(sample);
    expect(text).toMatch(/Backtest: the model called 66\.1% of games correctly/);
    expect(text).toMatch(/scored one season at a time before the shipped version was refitted/);
  });

  test('the always-home baseline still travels with it', () => {
    expect(shareSummary(sample)).toContain('Always picking the home team gets 55.3%.');
  });
});
