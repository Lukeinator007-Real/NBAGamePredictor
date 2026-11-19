import {
  accuracyInterval, decimalsForSe, figureWithSe, FALLBACK_DECIMALS, MAX_DECIMALS,
  methodSentence, readPerSeason, readUncertainty, seFor, spreadFor,
} from '../uncertainty';
import sample from '../samplePrediction';

/**
 * The ddof=1 standard error of the mean of n per-season figures, as a window.
 *
 * A predict body serves `holdout_per_season` COMPACT: one object per metric
 * carrying min, max, pooled and season_mean. The per-season rows themselves
 * are only on /api/model, so the exact standard error cannot be recomputed
 * from this payload. What the compact block does determine is a range, because
 * n values with a known min, a known max and a known mean cannot have an
 * arbitrary spread: one value sits on min and one on max by definition, and
 * each of the rest is somewhere inside [min, max], so the sum of squared
 * deviations is smallest when they all sit on the mean and largest when they
 * sit at whichever end is further from it.
 *
 * Every input is read out of the artifact, so a regenerated fixture moves the
 * window with it.
 */
function semBounds({ min, max, season_mean: mean, n_seasons: n }) {
  const sem = (sumSq) => Math.sqrt(sumSq / (n - 1)) / Math.sqrt(n);
  const dMin = (min - mean) ** 2;
  const dMax = (max - mean) ** 2;
  const rest = n - 2;
  if (rest <= 0) {
    const exact = sem(dMin + dMax);
    return { lo: exact, hi: exact };
  }
  // The mean of whatever is left once one value is at min and one is at max.
  const restMean = (n * mean - min - max) / rest;
  return {
    lo: sem(dMin + dMax + rest * (restMean - mean) ** 2),
    hi: sem(dMin + dMax + rest * Math.max(dMin, dMax)),
  };
}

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
    // Derived from the fixture rather than hardcoded, including WHICH measure
    // it is. This read 'between_season' as a literal until holdout opening 6,
    // and that was a fact about the bundles then on disk rather than a
    // contract: every one of them predated the per-game standard errors, so
    // the service had only the season-to-season spread to serve. The build
    // promoted by that opening writes `log_loss_se` and its siblings into
    // metrics.json, so the service now serves `per_game`. A literal here would
    // have had to be retyped, which is the defect this file exists to stop.
    expect(['per_game', 'between_season']).toContain(u.method);
    expect(u.method).toBe(sample.meta.holdout_uncertainty.method);
    // The lookup this test is named for: on a predict body the block sits
    // under `meta` rather than at the root, and the metric is read by name out
    // of `standard_errors`.
    const served = sample.meta.holdout_uncertainty.standard_errors.log_loss;
    expect(seFor(u, 'log_loss')).toBe(served);
    // Then the check that keeps the served number honest, which is different
    // for each measure and is made for whichever one arrived.
    //
    // The literal that used to sit beside the between-season branch was
    // 0.010133, which matches neither the ddof=1 nor the ddof=0 standard error
    // of the mean, and it survived only because nothing recomputed it. An
    // earlier attempt to recompute mapped over `meta.holdout_per_season`,
    // which throws: a predict body serves that block compact as an object and
    // only /api/model carries the rows. So the rows cannot be rebuilt here;
    // the window they allow can, and a season-to-season figure has to sit
    // inside it. See semBounds above.
    const { lo, hi } = semBounds(sample.meta.holdout_per_season.spread.log_loss);
    if (u.method === 'between_season') {
      expect(served).toBeGreaterThanOrEqual(lo);
      expect(served).toBeLessThanOrEqual(hi);
    } else {
      // A per-game standard error is the smaller of the two measures, by
      // construction: it divides by the games rather than by the four seasons,
      // so it carries none of the season-to-season dispersion. Serving it
      // where the panel prints "margin of error" and having it come out at or
      // above the between-season window would mean the two had been confused,
      // which is the one way this swap could go wrong quietly.
      expect(served).toBeGreaterThan(0);
      expect(served).toBeLessThan(lo);
    }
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
    const servedCi = sample.meta.holdout_uncertainty.accuracy_interval;
    const ci = accuracyInterval(readUncertainty(sample));
    expect(ci).toEqual({ lo: servedCi.lo, hi: servedCi.hi, level: servedCi.level });
    // Wilson is asymmetric about the point estimate, which is the reason it is
    // rendered as bounds.
    const point = sample.meta.holdout.accuracy;
    expect(point - ci.lo).not.toBeCloseTo(ci.hi - point, 6);
  });

  test('an inverted or half-built interval is refused', () => {
    expect(accuracyInterval({ accuracy_interval: { lo: 0.7, hi: 0.6 } })).toBeNull();
    expect(accuracyInterval({ accuracy_interval: { lo: 0.6 } })).toBeNull();
  });
});

describe('the per-season spread', () => {
  test('the ECE range and the pooled figure both come through', () => {
    // Read out of the fixture, not retyped from it. The three literals that
    // used to be here (min 0.0221, max 0.0512, pooled 0.0148) were a
    // superseded build's figures: they were measured before the refit, and
    // nothing moved them when the artifact moved.
    const served = sample.meta.holdout_per_season.spread.ece;
    const s = spreadFor(readPerSeason(sample), 'ece');
    expect(s.min).toBe(served.min);
    expect(s.max).toBe(served.max);
    expect(s.pooled).toBe(served.pooled);
    expect(s.seasonMean).toBe(served.season_mean);
    expect(s.nSeasons).toBe(served.n_seasons);
    expect(s.min).toBeLessThan(s.max);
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
