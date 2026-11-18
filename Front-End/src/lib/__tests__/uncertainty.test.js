import {
  accuracyInterval, decimalsForSe, figureWithSe, FALLBACK_DECIMALS, MAX_DECIMALS,
  methodSentence, readPerSeason, readUncertainty, seFor, spreadFor,
} from '../uncertainty';
import sample from '../samplePrediction';

/**
 * The rule under test is the ordinary one: quote the uncertainty to one
 * significant figure and the figure to the same decimal place. Before this
 * existed the panel printed four decimals of every holdout metric against
 * standard errors near 0.005 and 0.010, so three of the four digits were
 * noise. Review round 2, section 8A.
 */
describe('decimalsForSe', () => {
  test('one significant figure of the standard error sets the decimal place', () => {
    expect(decimalsForSe(0.005)).toBe(3);      // 0.617 plus or minus 0.005
    expect(decimalsForSe(0.0068)).toBe(3);
    expect(decimalsForSe(0.0102)).toBe(2);     // 0.62 plus or minus 0.01
    expect(decimalsForSe(0.0169)).toBe(2);
    expect(decimalsForSe(0.12)).toBe(1);
    expect(decimalsForSe(1.4)).toBe(0);
  });

  test('a tiny standard error cannot ask for more decimals than the ceiling', () => {
    expect(decimalsForSe(1e-9)).toBe(MAX_DECIMALS);
  });

  test('no standard error means no derived precision, not a guessed one', () => {
    [null, undefined, NaN, 0, -1, 'small', {}].forEach((bad) => {
      expect(decimalsForSe(bad)).toBeNull();
    });
  });
});

describe('figureWithSe', () => {
  test('the figure and its interval are printed to the same place', () => {
    expect(figureWithSe(0.6173, 0.005)).toEqual({
      text: '0.617', note: 'plus or minus 0.005',
    });
  });

  test('a percentage loses two decimals because the scale gains them', () => {
    expect(figureWithSe(0.6609, 0.0068, { percent: true })).toEqual({
      text: '66.1%', note: 'plus or minus 0.7 points',
    });
  });

  test('with no standard error it falls back to three decimals and no caption', () => {
    const out = figureWithSe(0.6176, null);
    expect(out.text).toBe('0.618');
    expect(out.note).toBeNull();
    expect(FALLBACK_DECIMALS).toBe(3);
  });

  test('a missing figure says so rather than printing a zero', () => {
    expect(figureWithSe(null, 0.005).text).toBe('not reported');
    expect(figureWithSe(undefined, null).text).toBe('not reported');
  });
});

describe('reading the served blocks', () => {
  test('the uncertainty block is found under meta on a prediction payload', () => {
    const u = readUncertainty(sample);
    expect(u.method).toBe('between_season');
    expect(seFor(u, 'log_loss')).toBeCloseTo(0.010133, 6);
  });

  test('it is also found at the root, which is where /api/model puts it', () => {
    const modelCard = { holdout_uncertainty: { method: 'per_game', standard_errors: { auc: 0.0075 } } };
    expect(readUncertainty(modelCard).method).toBe('per_game');
    expect(seFor(readUncertainty(modelCard), 'auc')).toBe(0.0075);
  });

  test('a payload from a build without it yields null, not an empty shape', () => {
    expect(readUncertainty({ meta: {} })).toBeNull();
    expect(readUncertainty(null)).toBeNull();
    expect(seFor(null, 'log_loss')).toBeNull();
  });

  test('the accuracy interval comes back as two bounds, not a plus or minus', () => {
    const ci = accuracyInterval(readUncertainty(sample));
    expect(ci).toEqual({ lo: 0.6475, hi: 0.674, level: 0.95 });
    // Wilson is asymmetric about the point estimate, which is the reason it is
    // rendered as bounds.
    expect(0.6609 - ci.lo).not.toBeCloseTo(ci.hi - 0.6609, 6);
  });

  test('an inverted or half-built interval is refused', () => {
    expect(accuracyInterval({ accuracy_interval: { lo: 0.7, hi: 0.6 } })).toBeNull();
    expect(accuracyInterval({ accuracy_interval: { lo: 0.6 } })).toBeNull();
  });
});

describe('the per-season spread', () => {
  test('the ECE range and the pooled figure both come through', () => {
    const s = spreadFor(readPerSeason(sample), 'ece');
    expect(s.min).toBe(0.0221);
    expect(s.max).toBe(0.0512);
    expect(s.pooled).toBe(0.0148);
    expect(s.nSeasons).toBe(4);
    // The fact that makes this worth rendering at all.
    expect(s.seasonMean / s.pooled).toBeGreaterThan(2);
  });

  test('a single season is not a range and is refused as one', () => {
    const one = { spread: { ece: { min: 0.03, max: 0.03, n_seasons: 1 } } };
    expect(spreadFor(one, 'ece')).toBeNull();
  });

  test('a metric the block does not carry yields null', () => {
    expect(spreadFor(readPerSeason(sample), 'spiegelhalter_z')).toBeNull();
    expect(spreadFor(null, 'ece')).toBeNull();
  });
});

describe('naming the measure', () => {
  test('the two measures get different sentences, because they differ', () => {
    const perGame = methodSentence({ method: 'per_game' });
    const season = methodSentence({ method: 'between_season', n_seasons: 4 });
    expect(perGame).toMatch(/over the games it was scored on/);
    expect(season).toMatch(/one scored season to the next, over 4 seasons/);
    expect(perGame).not.toBe(season);
  });

  test('a build with neither measure gets no sentence rather than a vague one', () => {
    expect(methodSentence({ method: 'none' })).toBeNull();
    expect(methodSentence(null)).toBeNull();
  });
});
