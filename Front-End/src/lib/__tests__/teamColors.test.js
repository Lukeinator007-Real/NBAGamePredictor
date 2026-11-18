import {
  contrastRatio, getTeam, matchupColors, onFillLabel, textOn,
  INK, PAPER, HALO_UNDER, HALO_OVER, MIN_TEXT_CONTRAST, MIN_OBJECT_CONTRAST,
} from '../teamColors';
import teamAssets from '../../data/team_info.json';

const codes = teamAssets.teams.map((t) => t.team);

describe('the team lookup', () => {
  test('is case insensitive, because the colours now come from the payload', () => {
    expect(getTeam('bos').full_name).toBe('Boston Celtics');
    expect(getTeam('BOS').full_name).toBe('Boston Celtics');
    expect(getTeam(' Bos ').full_name).toBe('Boston Celtics');
  });

  test('an unknown or missing code resolves to nothing rather than throwing', () => {
    expect(getTeam('zzz')).toBeNull();
    expect(getTeam(undefined)).toBeNull();
    expect(getTeam(null)).toBeNull();
  });
});

describe('every label drawn on a team colour clears AA', () => {
  // This is the test the accessibility review asked for. It is written over the
  // real palette rather than over a sample, so a palette change cannot quietly
  // reintroduce the Atlanta and Portland dead band.
  test('all 30 teams, as home and as away, produce a label pair at 4.5:1 or better', () => {
    codes.forEach((home) => {
      codes.filter((away) => away !== home).forEach((away) => {
        const colors = matchupColors(home, away);
        ['home', 'away'].forEach((side) => {
          const { bg, fg } = onFillLabel(colors[side]);
          const ratio = contrastRatio(bg, fg);
          expect(ratio).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST);
        });
      });
    });
  });

  test('the dead band is handled by changing the surface, not by hoping', () => {
    // #E03A3E is Atlanta and Portland. Luminance 0.1922 sits between the 0.1833
    // where white text stops passing and the 0.2164 where dark text starts, so
    // neither candidate can clear 4.5:1 on the raw fill.
    expect(contrastRatio('#E03A3E', PAPER)).toBeLessThan(MIN_TEXT_CONTRAST);
    expect(contrastRatio('#E03A3E', INK)).toBeLessThan(MIN_TEXT_CONTRAST);
    const pair = onFillLabel('#E03A3E');
    expect(pair.derived).toBe(true);
    expect(pair.bg).not.toBe('#E03A3E');
    expect(contrastRatio(pair.bg, pair.fg)).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST);
  });

  test('a fill that already passes is left exactly as it is', () => {
    const pair = onFillLabel('#007A33'); // Boston, dark enough for white text
    expect(pair.derived).toBe(false);
    expect(pair.bg).toBe('#007A33');
    expect(pair.fg).toBe(PAPER);
  });

  test('textOn still picks the better of the two inks', () => {
    // Phoenix was the pure threshold bug: white at 3.49:1 where ink gives 5.09:1.
    expect(textOn('#E56020')).toBe(INK);
    expect(contrastRatio('#E56020', INK)).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST);
    expect(textOn('#0E2240')).toBe(PAPER);
  });
});

describe('the haloed separator is provably visible on any fill', () => {
  test('at least one of the two strokes clears 3:1 against every resolved fill', () => {
    const fills = new Set();
    codes.forEach((home) => {
      codes.filter((away) => away !== home).forEach((away) => {
        const colors = matchupColors(home, away);
        fills.add(colors.home);
        fills.add(colors.away);
      });
    });
    expect(fills.size).toBeGreaterThan(10);
    fills.forEach((fill) => {
      const best = Math.max(contrastRatio(fill, HALO_UNDER), contrastRatio(fill, HALO_OVER));
      expect(best).toBeGreaterThanOrEqual(MIN_OBJECT_CONTRAST);
    });
  });
});

describe('the collision guard measures contrast, not bytes', () => {
  test('two fills that differ in hex but not in luminance fall through', () => {
    // Chicago #CE1141 against New York #006BB6 is 1.00:1: one undifferentiated
    // bar for a red-green viewer, and byte equality never caught it.
    expect(contrastRatio('#CE1141', '#006BB6')).toBeLessThan(1.1);
    const colors = matchupColors('chi', 'nyk');
    expect(contrastRatio(colors.home, colors.away)).toBeGreaterThan(1.1);
  });

  test('no matchup in the league resolves to two colliding fills', () => {
    codes.forEach((home) => {
      codes.filter((away) => away !== home).forEach((away) => {
        const colors = matchupColors(home, away);
        expect(contrastRatio(colors.home, colors.away)).toBeGreaterThan(1.1);
      });
    });
  });

  test('an unknown pair still returns a usable, distinguishable pair', () => {
    const colors = matchupColors(undefined, undefined);
    expect(contrastRatio(colors.home, colors.away)).toBeGreaterThan(1.1);
  });
});
