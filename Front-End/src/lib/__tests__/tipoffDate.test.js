import {
  cleanTipoffDate, earliestUsefulDate, readScheduleNotes, todayIso,
} from '../tipoffDate';

describe('cleaning a tipoff date', () => {
  test('a plain YYYY-MM-DD day is kept exactly', () => {
    expect(cleanTipoffDate('2025-12-08')).toBe('2025-12-08');
    expect(cleanTipoffDate('  2025-12-08  ')).toBe('2025-12-08');
  });

  test('anything the API could not parse becomes no date rather than an error', () => {
    ['', null, undefined, 'tomorrow', '8/12/2025', '2025-12-08T19:30',
      '2025-12', '20251208'].forEach((raw) => {
      expect(cleanTipoffDate(raw)).toBe('');
    });
  });

  test('a day the calendar does not have is rejected, not rolled over', () => {
    // The shape is right and Date would happily roll these forward, which
    // would send the API a day the reader did not pick.
    expect(cleanTipoffDate('2026-02-31')).toBe('');
    expect(cleanTipoffDate('2026-13-01')).toBe('');
    expect(cleanTipoffDate('2026-00-10')).toBe('');
    expect(cleanTipoffDate('2024-02-29')).toBe('2024-02-29');   // a real leap day
  });

  test('today is formatted in the reader own zone, zero padded', () => {
    expect(todayIso(new Date(2026, 0, 5))).toBe('2026-01-05');
    expect(/^\d{4}-\d{2}-\d{2}$/.test(todayIso())).toBe(true);
  });
});

describe('reading what the response says about the date', () => {
  test('no payload says nothing', () => {
    const n = readScheduleNotes(null);
    expect(n.supplied).toBe(false);
    expect(n.measured).toBe(false);
    expect(n.messages).toEqual([]);
  });

  test('a clean request with no date raises nothing to show', () => {
    const n = readScheduleNotes({
      matchup: { game_date_supplied: false, game_date_clamped: false },
      schedule: { assumed: true },
      player_layer: { stale_across_season_boundary: false },
      warnings: [],
    });
    expect(n.supplied).toBe(false);
    expect(n.measured).toBe(false);
    expect(n.messages).toEqual([]);
  });

  test('a measured date is measured and silent', () => {
    const n = readScheduleNotes({
      matchup: { game_date_supplied: true, game_date_clamped: false },
      schedule: { assumed: false },
      player_layer: { stale_across_season_boundary: false },
      warnings: [],
    });
    expect(n.supplied).toBe(true);
    expect(n.measured).toBe(true);
    expect(n.messages).toEqual([]);
  });

  test("the server's own warning text is what gets shown", () => {
    const n = readScheduleNotes({
      matchup: { game_date_supplied: true, game_date_clamped: true },
      schedule: { assumed: true },
      player_layer: { stale_across_season_boundary: true },
      warnings: [
        { code: 'game_date_clamped', message: 'the requested tipoff is earlier than the state' },
        { code: 'player_layer_carried_forward', message: 'the player layer for X is stale' },
        { code: 'blank', message: '   ' },
      ],
    });
    expect(n.clamped).toBe(true);
    expect(n.stalePlayerLayer).toBe(true);
    expect(n.messages.map((m) => m.code))
      .toEqual(['game_date_clamped', 'player_layer_carried_forward']);
    expect(n.messages[0].message).toBe('the requested tipoff is earlier than the state');
  });

  test('a date that was not measured never leaves a silent blank', () => {
    // The case that matters for the control: the reader chose a date, the
    // server declined to measure rest from it, and said nothing about why. The
    // UI must still have a sentence rather than an empty rest factor.
    const n = readScheduleNotes({
      matchup: { game_date_supplied: true, game_date_clamped: false },
      schedule: { assumed: true },
      warnings: [],
    });
    expect(n.measured).toBe(false);
    expect(n.messages).toHaveLength(1);
    expect(n.messages[0].message).toMatch(/could not be measured/);
  });

  test('an ignored override is carried through as a message like any other', () => {
    // The reader is generic on purpose: the server owns the sentence, so a new
    // warning code reaches the screen without a front-end change.
    const n = readScheduleNotes({
      matchup: { game_date_supplied: false, game_date_clamped: false },
      schedule: { assumed: true },
      warnings: [
        { code: 'override_key_unknown', message: 'homeOut was ignored' },
        { code: 'override_player_not_on_roster', message: 'nobody was sat for 99999999' },
      ],
    });
    expect(n.messages.map((m) => m.code))
      .toEqual(['override_key_unknown', 'override_player_not_on_roster']);
    expect(n.messages[1].message).toBe('nobody was sat for 99999999');
  });
});

describe('the earliest date worth offering', () => {
  test('is the later of the two last played games', () => {
    expect(earliestUsefulDate({
      matchup: {
        home: { last_game_date: '2025-12-05 19:30:00' },
        away: { last_game_date: '2025-12-07 13:00:00' },
      },
    })).toBe('2025-12-07');
  });

  test('is empty when the payload does not say', () => {
    expect(earliestUsefulDate(null)).toBe('');
    expect(earliestUsefulDate({ matchup: { home: {}, away: {} } })).toBe('');
  });
});
