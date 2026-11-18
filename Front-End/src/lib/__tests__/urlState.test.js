import { buildSearch, readUrlState } from '../urlState';
import { MAX_OUT_PER_SIDE } from '../overrides';

describe('reading state out of a link', () => {
  test('two team codes and both override lists come back', () => {
    const s = readUrlState('?home=bos&away=den&out_home=101,102&out_away=201');
    expect(s.homeCode).toBe('bos');
    expect(s.awayCode).toBe('den');
    expect(s.forcedOut).toEqual({ home: [101, 102], away: [201] });
  });

  test('an empty query string gives an empty picker rather than a guess', () => {
    expect(readUrlState('')).toEqual({
      homeCode: '', awayCode: '', gameDate: '', forcedOut: { home: [], away: [] },
    });
  });

  test('a code this build does not know is dropped, not passed to the API', () => {
    const s = readUrlState('?home=zzz&away=den');
    expect(s.homeCode).toBe('');
    expect(s.awayCode).toBe('den');
  });

  test('case and padding in a hand-typed link still resolve', () => {
    const s = readUrlState('?home=BOS&away=%20den%20');
    expect(s.homeCode).toBe('bos');
    expect(s.awayCode).toBe('den');
  });

  test('the same team on both sides keeps the home side only', () => {
    const s = readUrlState('?home=bos&away=bos');
    expect(s.homeCode).toBe('bos');
    expect(s.awayCode).toBe('');
  });

  test('a crafted link cannot exceed the per-side absence cap', () => {
    const ids = [1, 2, 3, 4, 5, 6, 7, 8, 9].join(',');
    const s = readUrlState(`?home=bos&away=den&out_home=${ids}`);
    expect(s.forcedOut.home).toHaveLength(MAX_OUT_PER_SIDE);
  });

  test('junk ids are skipped and duplicates collapse', () => {
    const s = readUrlState('?home=bos&away=den&out_home=101,abc,,101,-5,102');
    expect(s.forcedOut.home).toEqual([101, 102]);
  });

  test('overrides for a side with no team are discarded', () => {
    const s = readUrlState('?home=bos&out_away=201');
    expect(s.forcedOut.away).toEqual([]);
  });
});

describe('writing state into a link', () => {
  test('a full state round trips', () => {
    const search = buildSearch('bos', 'den', { home: [101], away: [201, 202] });
    expect(search).toBe('?home=bos&away=den&out_home=101&out_away=201,202');
    expect(readUrlState(search)).toEqual({
      homeCode: 'bos', awayCode: 'den', gameDate: '',
      forcedOut: { home: [101], away: [201, 202] },
    });
  });

  test('a chosen tipoff date travels in the link', () => {
    const search = buildSearch('bos', 'den', { home: [], away: [] }, '2025-12-08');
    expect(search).toBe('?home=bos&away=den&date=2025-12-08');
    expect(readUrlState(search)).toEqual({
      homeCode: 'bos', awayCode: 'den', gameDate: '2025-12-08',
      forcedOut: { home: [], away: [] },
    });
  });

  test('an unchosen date adds nothing, so a link cannot imply a tipoff', () => {
    expect(buildSearch('bos', 'den', { home: [], away: [] })).toBe('?home=bos&away=den');
    expect(buildSearch('bos', 'den', { home: [], away: [] }, '')).toBe('?home=bos&away=den');
  });

  test('a junk date in a pasted link lands on no date, not on a bad request', () => {
    expect(readUrlState('?home=bos&away=den&date=tomorrow').gameDate).toBe('');
    expect(readUrlState('?home=bos&away=den&date=2026-02-31').gameDate).toBe('');
    expect(readUrlState('?home=bos&away=den&date=2026-13-01').gameDate).toBe('');
    expect(buildSearch('bos', 'den', { home: [], away: [] }, 'tomorrow'))
      .toBe('?home=bos&away=den');
  });

  test('an empty state writes no query string at all', () => {
    expect(buildSearch('', '', { home: [], away: [] })).toBe('');
  });

  test('a half-chosen matchup is still linkable', () => {
    expect(buildSearch('bos', '', { home: [], away: [] })).toBe('?home=bos');
  });
});
