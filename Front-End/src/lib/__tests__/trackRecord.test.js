import { readTrackRecord } from '../trackRecord';

/** The shape this panel was written against, as a best guess at the route. */
const RECORD = {
  backtest: {
    n: 4913,
    accuracy: 0.6609,
    log_loss: 0.6176,
    brier: 0.2145,
    always_home: 0.553,
    start_date: '2021-10-19',
    end_date: '2025-12-07',
    by_confidence_tier: [
      { tier: 'Strong lean', n: 612, accuracy: 0.7418, correct: 454 },
      { tier: 'Clear lean', n: 1944, accuracy: 0.6821 },
      { tier: 'Too close to call', n: 701, accuracy: 0.5321 },
    ],
    biggest_misses: [
      {
        date: '2024-02-11', home: 'Boston Celtics', away: 'Denver Nuggets',
        predicted: 0.8123, home_won: false,
      },
    ],
  },
};

describe('finding the record', () => {
  test('the overall numbers, the window and the tiers are read', () => {
    const r = readTrackRecord(RECORD);
    expect(r.n).toBe(4913);
    expect(r.accuracy).toBeCloseTo(0.6609, 5);
    expect(r.alwaysHome).toBeCloseTo(0.553, 5);
    expect(r.from).toBe('2021-10-19');
    expect(r.to).toBe('2025-12-07');
    expect(r.tiers).toHaveLength(3);
  });

  test('a tier that sends no correct count has one derived from its rate', () => {
    const r = readTrackRecord(RECORD);
    expect(r.tiers[0].correct).toBe(454);
    expect(r.tiers[1].correct).toBe(Math.round(0.6821 * 1944));
  });

  test('the biggest misses carry both teams and which way it went', () => {
    const r = readTrackRecord(RECORD);
    expect(r.misses).toEqual([{
      date: '2024-02-11',
      home: 'Boston Celtics',
      away: 'Denver Nuggets',
      predicted: 0.8123,
      homeWon: false,
    }]);
  });

  test('nothing claims to be live unless the server says so', () => {
    expect(readTrackRecord(RECORD).live).toBeNull();
    expect(readTrackRecord({ backtest: { ...RECORD.backtest, live: true } }).live).toBe(true);
  });
});

describe('the shapes it tolerates, because the backend half is unsettled', () => {
  test('a differently named block with an object of tiers', () => {
    const r = readTrackRecord({
      track_record: {
        games: 300,
        hit_rate: 0.64,
        tiers: {
          strong: { n: 50, win_rate: 0.72 },
          lean: { n: 250, win_rate: 0.61 },
        },
      },
    });
    expect(r.n).toBe(300);
    expect(r.accuracy).toBeCloseTo(0.64, 5);
    expect(r.tiers.map((t) => t.label)).toEqual(['strong', 'lean']);
  });

  test('the record sitting at the top level of its own route', () => {
    const r = readTrackRecord({
      n_games: 120, realized_accuracy: 66.1, by_tier: [{ label: 'Strong', games: 20, accuracy: 0.8 }],
    });
    expect(r.n).toBe(120);
    expect(r.accuracy).toBeCloseTo(0.661, 5);
    expect(r.tiers[0].n).toBe(20);
  });

  test('a nested block under meta', () => {
    expect(readTrackRecord({ meta: { backtest: RECORD.backtest } }).n).toBe(4913);
  });

  test('an outcome sent as a 0 or 1 label is read', () => {
    const r = readTrackRecord({
      backtest: {
        n: 10,
        accuracy: 0.5,
        misses: [{ game_date: '2024-01-01', home_team: 'A', away_team: 'B', p_home: 0.9, y: 0 }],
      },
    });
    expect(r.misses[0].homeWon).toBe(false);
  });
});

describe('when it is absent, nothing renders', () => {
  test('null, an empty object and an unrelated payload all give null', () => {
    expect(readTrackRecord(null)).toBeNull();
    expect(readTrackRecord({})).toBeNull();
    expect(readTrackRecord({ build_id: 'x', holdout: { n: 10, accuracy: 0.5 } })).toBeNull();
  });

  test('a block with neither overall numbers nor tiers gives null', () => {
    expect(readTrackRecord({ backtest: { note: 'coming soon' } })).toBeNull();
  });

  test('a half-built tier row is dropped rather than drawn empty', () => {
    const r = readTrackRecord({
      backtest: { n: 5, accuracy: 0.5, by_tier: [{ tier: 'Strong' }, { n: 3, accuracy: 0.5 }] },
    });
    expect(r.tiers).toEqual([]);
  });
});

describe('a bundle that cannot produce the tables says so, and the reason survives', () => {
  // The shape /api/track-record actually answers with on the promoted build:
  // the flattened summary at the response root, the artifact one level down,
  // and both tables present but empty, each carrying a reason of its own.
  const TIER_REASON = "the tier bands cut the favoured side's probability at 0.55, 0.60 and "
    + '0.68, which the 0.1-wide reliability bins cannot partition';
  const MISS_REASON = 'this segment was rebuilt from the aggregates in metrics.json, which '
    + 'hold no per-game probability, outcome, team or date';
  const DEGRADED = {
    kind: 'track_record',
    available: true,
    summary: {
      n: 4913,
      accuracy: 0.6609,
      by_confidence_tier: {
        available: false, basis: 'favoured_side_probability', bands: [], tiers: [],
        totals: null, reason: TIER_REASON,
      },
      biggest_misses: {
        available: false, n_wrong: null, n_listed: 0, items: [], reason: MISS_REASON,
      },
    },
    artifact: {
      segments: [{
        name: 'holdout',
        overall: { n: 4913, accuracy: 0.6609 },
        by_tier: { available: false, bands: [], tiers: [], reason: TIER_REASON },
        biggest_misses: { available: false, items: [], reason: MISS_REASON },
      }],
    },
  };

  test('the tier table is empty and the record says why', () => {
    const r = readTrackRecord(DEGRADED);
    expect(r.tiers).toEqual([]);
    expect(r.tiersReason).toBe(TIER_REASON);
  });

  test('the biggest-misses reason comes through the same way', () => {
    const r = readTrackRecord(DEGRADED);
    expect(r.misses).toEqual([]);
    expect(r.missesReason).toBe(MISS_REASON);
  });

  test('a record that does carry the tables reports no reason', () => {
    const r = readTrackRecord(RECORD);
    expect(r.tiersReason).toBeNull();
    expect(r.missesReason).toBeNull();
  });
});
