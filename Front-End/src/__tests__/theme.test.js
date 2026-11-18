import buildTheme, { chartInk, CHART_INK } from '../theme';
import {
  contrastRatio, matchupColors, onFillLabel, isLightSurface,
  HALO_UNDER, HALO_OVER, MIN_TEXT_CONTRAST, MIN_OBJECT_CONTRAST,
} from '../lib/teamColors';
import teamAssets from '../data/team_info.json';

const MODES = ['light', 'dark'];
const codes = teamAssets.teams.map((t) => t.team);

/** Every resolved team fill in the league, as home or as away. */
const allFills = () => {
  const fills = new Set();
  codes.forEach((home) => {
    codes.filter((away) => away !== home).forEach((away) => {
      const colors = matchupColors(home, away);
      fills.add(colors.home);
      fills.add(colors.away);
    });
  });
  return [...fills];
};

/**
 * The contrast work the reviewers asked for was done on a white page, and the
 * second theme is exactly where that kind of work silently stops holding. So
 * every claim is re-made here against BOTH surfaces, from the same arithmetic
 * the app uses rather than from a screenshot.
 */
describe('both themes are built, and the surfaces differ', () => {
  test('each mode produces its own page and card colour', () => {
    const light = buildTheme('light');
    const dark = buildTheme('dark');
    expect(light.palette.mode).toBe('light');
    expect(dark.palette.mode).toBe('dark');
    expect(light.palette.background.paper).not.toBe(dark.palette.background.paper);
    expect(isLightSurface(light.palette.background.paper)).toBe(true);
    expect(isLightSurface(dark.palette.background.paper)).toBe(false);
  });

  test('an unknown mode resolves to the light set rather than to nothing', () => {
    expect(chartInk(undefined)).toBe(CHART_INK.light);
    expect(chartInk('sepia')).toBe(CHART_INK.light);
    expect(buildTheme('sepia').palette.mode).toBe('light');
  });

  test('the card is distinguishable from the page in both modes', () => {
    MODES.forEach((mode) => {
      const t = buildTheme(mode);
      expect(t.palette.background.paper).not.toBe(t.palette.background.default);
    });
  });
});

describe('text clears AA on the card it is printed on, in both modes', () => {
  test.each(MODES)('%s mode', (mode) => {
    const t = buildTheme(mode);
    const paper = t.palette.background.paper;
    const page = t.palette.background.default;
    [t.palette.text.primary, t.palette.text.secondary, t.palette.primary.main]
      .forEach((colour) => {
        expect(contrastRatio(colour, paper)).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST);
        expect(contrastRatio(colour, page)).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST);
      });
  });
});

describe('chart ink clears the threshold for what it is used for', () => {
  // caution carries two sentences (stale data, close to an even split) and
  // uncalibrated carries the greyed headline, so both are text. mutedInk is the
  // baseline caption drawn inside the SVG, also text. axis, outline and assumed
  // are shapes a reader needs in order to read the chart.
  const TEXT_TOKENS = ['caution', 'uncalibrated', 'mutedInk'];
  const OBJECT_TOKENS = ['axis', 'outline', 'assumed', 'focus'];

  test.each(MODES)('%s mode', (mode) => {
    const paper = buildTheme(mode).palette.background.paper;
    const ink = chartInk(mode);
    TEXT_TOKENS.forEach((name) => {
      expect(contrastRatio(ink[name], paper)).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST);
    });
    OBJECT_TOKENS.forEach((name) => {
      expect(contrastRatio(ink[name], paper)).toBeGreaterThanOrEqual(MIN_OBJECT_CONTRAST);
    });
  });

  test('every token has a value in both modes, with none inherited by accident', () => {
    expect(Object.keys(CHART_INK.light).sort()).toEqual(Object.keys(CHART_INK.dark).sort());
    Object.keys(CHART_INK.light).forEach((name) => {
      expect(CHART_INK.light[name]).toMatch(/^#[0-9A-F]{6}$/i);
      expect(CHART_INK.dark[name]).toMatch(/^#[0-9A-F]{6}$/i);
    });
  });
});

describe('a filled shape keeps its silhouette whatever is inside it', () => {
  // This is what lets the 30 brand colours stay the same in both themes. Eight
  // of them are near the dark page and three are near the light one, so the
  // guarantee cannot come from the fill. It comes from the outline, which is
  // proved here to clear 3:1 against the surface in both modes, for every fill
  // in the league.
  test.each(MODES)('%s mode: the outline reads on the page for all 30 teams', (mode) => {
    const paper = buildTheme(mode).palette.background.paper;
    const outline = chartInk(mode).outline;
    const fills = allFills();
    expect(fills.length).toBeGreaterThan(10);
    fills.forEach((fill) => {
      const bounded = contrastRatio(outline, paper) >= MIN_OBJECT_CONTRAST
        || contrastRatio(fill, paper) >= MIN_OBJECT_CONTRAST;
      expect(bounded).toBe(true);
    });
  });
});

describe('the split bar separator and baseline tick survive both themes', () => {
  test('the halo pair is drawn on the fill, so the page cannot break it', () => {
    // Both strokes are theme-independent on purpose: they sit on a team fill,
    // never on the page. At least one of the two clears 3:1 against any fill.
    allFills().forEach((fill) => {
      const best = Math.max(contrastRatio(fill, HALO_UNDER), contrastRatio(fill, HALO_OVER));
      expect(best).toBeGreaterThanOrEqual(MIN_OBJECT_CONTRAST);
    });
  });
});

describe('the team colour plates still clear AA on the dark page', () => {
  test.each(MODES)('%s mode: every team code is legible on its own plate', (mode) => {
    const paper = buildTheme(mode).palette.background.paper;
    codes.forEach((home) => {
      codes.filter((away) => away !== home).forEach((away) => {
        const colors = matchupColors(home, away);
        ['home', 'away'].forEach((side) => {
          const { bg, fg } = onFillLabel(colors[side], paper);
          expect(contrastRatio(bg, fg)).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST);
        });
      });
    });
  });

  test('a derived plate is darkened on a light page and lightened on a dark one', () => {
    // #E03A3E is Atlanta and Portland, the fill where neither text colour can
    // pass. Darkening it on the dark page would hide the plate in the page, so
    // the walk has to go the other way and the text flips to ink.
    const onLight = onFillLabel('#E03A3E', buildTheme('light').palette.background.paper);
    const onDark = onFillLabel('#E03A3E', buildTheme('dark').palette.background.paper);
    expect(onLight.derived).toBe(true);
    expect(onDark.derived).toBe(true);
    expect(onLight.fg).toBe('#FFFFFF');
    expect(onDark.fg).toBe('#111827');
    // And the plate itself is visible against the page it sits on.
    expect(contrastRatio(onDark.bg, buildTheme('dark').palette.background.paper))
      .toBeGreaterThanOrEqual(MIN_OBJECT_CONTRAST);
  });

  test('a fill that already passes is untouched in either theme', () => {
    MODES.forEach((mode) => {
      const pair = onFillLabel('#007A33', buildTheme(mode).palette.background.paper);
      expect(pair.derived).toBe(false);
      expect(pair.bg).toBe('#007A33');
    });
  });
});
