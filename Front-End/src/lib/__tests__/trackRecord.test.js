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

  // The other half of DEGRADED, and the gap that let F4 reopen quietly.
  //
  // `DEGRADED` above is the shipped container with `available: false` and no
  // rows. Until holdout opening 6 persisted the per-game predictions that was
  // the only form of it any bundle produced, so nothing here ever exercised
  // the SAME container carrying rows, and the reader only understood the
  // tables as bare arrays. The result was the worst of the three outcomes: the
  // artifact served the tables, `unavailableReason` correctly declined to
  // explain a table that was present, and the panel rendered neither the table
  // nor a reason.
  //
  // Field names and nesting are the contract and are literal here. The numbers
  // are not asserted; what is asserted is that the rows survive the container,
  // that the words a reader sees are the artifact's `label` rather than its
  // `tier` slug, and that a miss row built from team OBJECTS and a 0/1
  // `home_won` still resolves both teams and the result.
  const AVAILABLE = {
    kind: 'track_record',
    available: true,
    summary: {
      n: 4913,
      accuracy: 0.6574,
      by_confidence_tier: {
        available: true,
        basis: 'favoured_side_probability',
        reason: null,
        bands: [{ tier: 'strong', label: 'Strong', p_fav_low: 0.68, p_fav_high: 1.0 }],
        tiers: [{
          tier: 'strong', label: 'Strong', n: 1813, correct: 1391, wrong: 422,
          accuracy: 0.7672, log_loss: 0.5294, brier: 0.1741, mean_p_fav: 0.7766,
        }],
        totals: { n: 4913, correct: 3230, accuracy: 0.6574 },
      },
      biggest_misses: {
        available: true,
        reason: null,
        n_wrong: 1683,
        n_listed: 1,
        items: [{
          game_id: '22400690',
          date: '2025-02-01',
          season: 2024,
          home: { team_id: 1610612750, code: 'min', name: 'Timberwolves' },
          away: { team_id: 1610612764, code: 'was', name: 'Wizards' },
          p_home: 0.9207,
          p_favoured: 0.9207,
          favoured_side: 'home',
          favoured_team: 'Timberwolves',
          home_won: 0,
          winning_side: 'away',
          log_loss: 2.5345,
        }],
      },
    },
  };

  test('the tier rows survive the container they ship in', () => {
    const r = readTrackRecord(AVAILABLE);
    const row = AVAILABLE.summary.by_confidence_tier.tiers[0];
    expect(r.tiers).toHaveLength(1);
    expect(r.tiers[0].n).toBe(row.n);
    expect(r.tiers[0].correct).toBe(row.correct);
    expect(r.tiers[0].accuracy).toBe(row.accuracy);
    expect(r.tiersReason).toBeNull();
  });

  test('the tier is named in the words the artifact labels it with', () => {
    const r = readTrackRecord(AVAILABLE);
    const row = AVAILABLE.summary.by_confidence_tier.tiers[0];
    expect(r.tiers[0].label).toBe(row.label);
    expect(r.tiers[0].label).not.toBe(row.tier);
  });

  test('a miss row resolves both teams and the result from the shipped shape', () => {
    const r = readTrackRecord(AVAILABLE);
    const item = AVAILABLE.summary.biggest_misses.items[0];
    expect(r.misses).toHaveLength(1);
    // Teams arrive as objects, not strings.
    expect(r.misses[0].home).toBe(item.home.name);
    expect(r.misses[0].away).toBe(item.away.name);
    expect(r.misses[0].predicted).toBe(item.p_home);
    // `home_won` arrives as 0 or 1, not as a boolean.
    expect(r.misses[0].homeWon).toBe(false);
    expect(r.missesReason).toBeNull();
  });
});
