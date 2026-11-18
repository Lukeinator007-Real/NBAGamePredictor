import {
  readExtrapolation, formatNumber, featureWords, participationWindow, wholePercentPair,
} from '../predictionFields';
import sample from '../samplePrediction';

const clone = (x) => JSON.parse(JSON.stringify(x));

describe('the extrapolation flag is read defensively', () => {
  // The backend is adding these fields in parallel and the spelling is not
  // settled, so the UI has to recognise every plausible one. Each case here is
  // a spelling the server might ship; none of them may be required.
  const cases = [
    ['probability.calibrated false', { probability: { calibrated: false } }],
    ['meta.calibrated false', { meta: { calibrated: false } }],
    ['probability.is_calibrated false', { probability: { is_calibrated: false } }],
    ['an extrapolated confidence tier', { probability: { confidence_tier: 'extrapolated' } }],
    ['an out_of_distribution tier', { probability: { confidence_tier: 'out_of_distribution' } }],
    ['a tier under another name', { probability: { tier: 'EXTRAPOLATED' } }],
    ['meta.confidence_tier', { meta: { confidence_tier: 'extrapolated' } }],
    ['probability.extrapolated true', { probability: { extrapolated: true } }],
    ['meta.out_of_distribution true', { meta: { out_of_distribution: true } }],
    ['a top level extrapolation block', { extrapolation: { features: ['D_avail'] } }],
    ['an extrapolation block on meta', { meta: { extrapolation: { features: ['D_hhi'] } } }],
    ['a single feature block', { probability: { extrapolation: { feature: 'D_pm', sd: 4 } } }],
    ['a bare list of names', { probability: { out_of_range_features: ['D_talent'] } }],
  ];
  test.each(cases)('%s is understood', (_name, payload) => {
    expect(readExtrapolation(payload).extrapolated).toBe(true);
  });

  test('a normal calibrated payload is not flagged', () => {
    expect(readExtrapolation(clone(sample)).extrapolated).toBe(false);
    expect(readExtrapolation(null).extrapolated).toBe(false);
    expect(readExtrapolation({}).extrapolated).toBe(false);
    expect(readExtrapolation({ probability: { calibrated: true } }).extrapolated).toBe(false);
  });

  test('a tier that is not about extrapolation is left alone', () => {
    expect(readExtrapolation({ probability: { confidence_tier: 'coin_flip' } }).extrapolated)
      .toBe(false);
  });
});

describe('the reasons carry a plain label and a distance', () => {
  test('feature names are translated and the distance is read under any spelling', () => {
    const { reasons } = readExtrapolation({
      probability: {
        extrapolation: {
          features: [
            { feature: 'D_avail', sd: 17.3 },
            { name: 'D_hhi', z_score: -66.5 },
            { feature: 'D_pm', standard_deviations: 2.1 },
          ],
        },
      },
    });
    expect(reasons).toHaveLength(3);
    // Worst first, and the sign of a z score is distance, not direction.
    expect(reasons[0].sd).toBeCloseTo(66.5);
    expect(reasons[0].label).toMatch(/minutes are concentrated/);
    expect(reasons[1].sd).toBeCloseTo(17.3);
    expect(reasons[1].label).toMatch(/rotation is available/);
  });

  test('a server supplied label beats the local translation', () => {
    const { reasons } = readExtrapolation({
      extrapolation: [{ feature: 'D_avail', label: 'how many players can play', sd: 9 }],
    });
    expect(reasons[0].label).toBe('how many players can play');
  });

  test('an unknown feature name is printed rather than guessed at', () => {
    expect(featureWords('D_brand_new')).toBe('D_brand_new');
    expect(featureWords('')).toBeNull();
    expect(featureWords(null)).toBeNull();
  });

  test('a feature with no distance still produces a reason', () => {
    const { reasons } = readExtrapolation({ extrapolation: { features: ['D_elo'] } });
    expect(reasons).toEqual([{ label: 'team strength', sd: null }]);
  });

  test('the same feature arriving twice is listed once', () => {
    const { reasons } = readExtrapolation({
      probability: { out_of_range_features: ['D_avail'], extrapolation: { features: ['D_avail'] } },
    });
    expect(reasons).toHaveLength(1);
  });

  test('junk in the list cannot throw', () => {
    const { reasons } = readExtrapolation({
      extrapolation: { features: [null, 42, {}, 'D_elo'] },
    });
    expect(reasons).toHaveLength(1);
  });
});

describe('formatNumber never prints a crash', () => {
  test('a missing or non-numeric value falls back', () => {
    expect(formatNumber(null, 1)).toBe('not reported');
    expect(formatNumber(undefined, 1)).toBe('not reported');
    expect(formatNumber('12.4', 1)).toBe('not reported');
    expect(formatNumber(NaN, 1)).toBe('not reported');
    expect(formatNumber(null, 1, '')).toBe('');
  });

  test('a real number is formatted to the digits asked for', () => {
    expect(formatNumber(12.345, 2)).toBe('12.35');
    expect(formatNumber(0, 1)).toBe('0.0');
  });
});

describe('the headline pair is whole percentages that add to 100', () => {
  test('an ordinary split rounds both ways', () => {
    expect(wholePercentPair(0.583, 0.417)).toEqual({ home: 58, away: 42 });
    expect(wholePercentPair(0.5, 0.5)).toEqual({ home: 50, away: 50 });
    expect(wholePercentPair(0.712, 0.288)).toEqual({ home: 71, away: 29 });
  });

  test('a pair that would each round up still sums to 100', () => {
    // Rounded independently this is 59 and 42, and two numbers adding to 101
    // undo exactly the credibility the rounding is for.
    const pair = wholePercentPair(0.585, 0.415);
    expect(pair.home + pair.away).toBe(100);
    expect(pair).toEqual({ home: 59, away: 41 });
  });

  test('every probability from 1 to 99 percent sums to 100', () => {
    for (let p = 0.01; p < 0.995; p += 0.001) {
      const pair = wholePercentPair(p, 1 - p);
      expect(pair.home + pair.away).toBe(100);
    }
  });

  test('a missing side is derived, and two missing sides give nothing', () => {
    expect(wholePercentPair(0.6, null)).toEqual({ home: 60, away: 40 });
    expect(wholePercentPair(null, 0.4)).toEqual({ home: 60, away: 40 });
    expect(wholePercentPair(null, null)).toEqual({ home: null, away: null });
    expect(wholePercentPair(NaN, undefined)).toEqual({ home: null, away: null });
  });

  test('a pair that does not sum to one is reported as sent, not quietly fixed', () => {
    // If the service ever sends two inconsistent numbers, hiding it by deriving
    // the second from the first would make a server bug invisible.
    expect(wholePercentPair(0.6, 0.6)).toEqual({ home: 60, away: 60 });
  });
});

describe('the participation window is never invented', () => {
  test('it is read from the payload when the service sends one', () => {
    expect(participationWindow({ meta: { participation_window: 5 } })).toBe(5);
    expect(participationWindow({ meta: { roll_window: 8 } })).toBe(8);
  });

  test('a payload without it yields null, so the copy says "recent games"', () => {
    expect(participationWindow({ meta: {} })).toBeNull();
    expect(participationWindow({})).toBeNull();
    expect(participationWindow(null)).toBeNull();
    expect(participationWindow({ meta: { participation_window: 0 } })).toBeNull();
  });
});
