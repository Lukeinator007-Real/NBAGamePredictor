import {
  readReliabilityRows, reliabilityHighlights, THIN_BIN, wilsonInterval,
} from '../reliability';

/** The shape /api/model actually serves today. */
const SHIPPED = [
  { bin_low: 0.3, bin_high: 0.4, predicted_mean: 0.3528, observed_rate: 0.3198, n: 541 },
  { bin_low: 0.5, bin_high: 0.6, predicted_mean: 0.5501, observed_rate: 0.5813, n: 1003 },
  { bin_low: 0.0, bin_high: 0.1, predicted_mean: 0.0796, observed_rate: 0.1429, n: 21 },
];

describe('finding the calibration table', () => {
  test('it is read from the /api/model shape', () => {
    const rows = readReliabilityRows({ reliability: SHIPPED });
    expect(rows).toHaveLength(3);
    expect(rows.map((r) => r.n)).toEqual([21, 541, 1003]);
  });

  test('it is read from a nested holdout block as well', () => {
    const rows = readReliabilityRows({ meta: { holdout: { reliability: SHIPPED } } });
    expect(rows).toHaveLength(3);
  });

  test('other plausible field names are accepted', () => {
    const rows = readReliabilityRows({
      calibration: {
        bins: [
          { low: 0.5, high: 0.6, predicted: 0.55, observed: 0.58, games: 1003 },
          { low: 0.6, high: 0.7, mean_predicted: 0.65, actual_rate: 0.64, count: 900 },
        ],
      },
    });
    expect(rows).toHaveLength(2);
    expect(rows[1].observed).toBeCloseTo(0.64, 5);
  });

  test('rates sent as percentages are understood as percentages', () => {
    const rows = readReliabilityRows({
      reliability: [
        { predicted_mean: 55, observed_rate: 58, n: 1003 },
        { predicted_mean: 35, observed_rate: 32, n: 541 },
      ],
    });
    expect(rows[0].predicted).toBeCloseTo(0.35, 5);
    expect(rows[1].observed).toBeCloseTo(0.58, 5);
  });

  test('a row missing any of the three numbers a point needs is dropped', () => {
    const rows = readReliabilityRows({
      reliability: [
        { predicted_mean: 0.55, observed_rate: 0.58, n: 1003 },
        { predicted_mean: 0.65, n: 900 },
        { predicted_mean: 0.75, observed_rate: 0.74, n: 0 },
        { predicted_mean: 0.85, observed_rate: 0.84, n: 100 },
      ],
    });
    expect(rows).toHaveLength(2);
  });

  test('no table anywhere gives an empty list, never an invented curve', () => {
    expect(readReliabilityRows(null)).toEqual([]);
    expect(readReliabilityRows({})).toEqual([]);
    expect(readReliabilityRows({ reliability: [] })).toEqual([]);
    expect(readReliabilityRows({ reliability: [{ predicted_mean: 0.5 }] })).toEqual([]);
  });
});

describe('what the caption talks about', () => {
  test('the largest group and the worst miss with enough games behind it', () => {
    const rows = readReliabilityRows({ reliability: SHIPPED });
    const { biggest, worst, total } = reliabilityHighlights(rows);
    expect(total).toBe(1565);
    expect(biggest.n).toBe(1003);
    // The 21-game bin is off by 6.3 points and is deliberately NOT the one
    // quoted: with 21 games that number is noise.
    expect(worst.n).toBe(541);
    expect(worst.n).toBeGreaterThanOrEqual(THIN_BIN);
  });

  test('with only thin bins it still names one rather than nothing', () => {
    const rows = readReliabilityRows({
      reliability: [
        { predicted_mean: 0.1, observed_rate: 0.3, n: 10 },
        { predicted_mean: 0.9, observed_rate: 0.91, n: 12 },
      ],
    });
    expect(reliabilityHighlights(rows).worst.n).toBe(10);
  });

  test('an empty list reports nothing to say', () => {
    expect(reliabilityHighlights([])).toEqual({ biggest: null, worst: null, total: 0 });
  });
});

describe('the interval on an observed rate', () => {
  test('a thin bin gets a wide interval and a fat bin a narrow one', () => {
    const thin = wilsonInterval(0.5, 21);
    const fat = wilsonInterval(0.5, 1003);
    expect(thin.high - thin.low).toBeGreaterThan(fat.high - fat.low);
  });

  test('it never runs past 0 or 1', () => {
    const edge = wilsonInterval(1, 5);
    expect(edge.low).toBeGreaterThanOrEqual(0);
    expect(edge.high).toBeLessThanOrEqual(1);
  });

  test('a count of zero has no interval at all', () => {
    expect(wilsonInterval(0.5, 0)).toBeNull();
    expect(wilsonInterval(null, 10)).toBeNull();
  });
});
