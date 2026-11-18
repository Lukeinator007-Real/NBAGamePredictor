import fs from 'fs';
import path from 'path';
import buildTheme, { chartInk, CHART_INK } from '../theme';
import {
  contrastRatio, matchupColors, onFillLabel, isLightSurface, teamFill,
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

  test('the plate is visible against the card, for all 870 ordered matchups', () => {
    // onFillLabel guarantees the CODE is legible on the plate and says nothing
    // about the plate being legible against the card behind it. Computed over
    // every ordered pair: twelve teams get a plate under 3:1 on the dark card,
    // worst Milwaukee and Utah at 1.56:1, and three do on the light one
    // (Denver 1.59, San Antonio 1.60, Indiana 1.70). The plate is the only
    // thing that maps a team's name to its colour in the bar, so the
    // guarantee cannot come from the fill: it comes from the 1px outline that
    // ProbabilitySplitBar's TeamCode and TeamPicker's disc now both draw, in
    // the one colour proved above to clear 3:1 against the card in both modes.
    MODES.forEach((mode) => {
      const paper = buildTheme(mode).palette.background.paper;
      const outline = chartInk(mode).outline;
      let needingTheOutline = 0;
      allFills().forEach((fill) => {
        const { bg } = onFillLabel(fill, paper);
        if (contrastRatio(bg, paper) < MIN_OBJECT_CONTRAST) needingTheOutline += 1;
        const visible = contrastRatio(bg, paper) >= MIN_OBJECT_CONTRAST
          || contrastRatio(outline, paper) >= MIN_OBJECT_CONTRAST;
        expect(visible).toBe(true);
      });
      // Not a hypothetical: the outline is load-bearing for most of the league.
      expect(needingTheOutline).toBeGreaterThan(0);
    });
  });

  test('a fill that already passes is untouched in either theme', () => {
    MODES.forEach((mode) => {
      const pair = onFillLabel('#007A33', buildTheme(mode).palette.background.paper);
      expect(pair.derived).toBe(false);
      expect(pair.bg).toBe('#007A33');
    });
  });
});

describe('one colour per team, picker and chart alike', () => {
  test('the single-team resolution and the matchup resolution agree', () => {
    // The picker used to read primary_color directly. These are the 9 of 30
    // teams where that disagrees with what every chart draws, because the
    // primary is near the ink and the resolver substitutes the secondary.
    const substituted = codes.filter((code) => {
      const team = teamAssets.teams.find((t) => t.team === code);
      return teamFill(code) !== team.primary_color;
    });
    expect(substituted.length).toBe(9);
    expect(substituted).toContain('uta');
    expect(substituted).toContain('den');

    codes.forEach((home) => {
      codes.filter((away) => away !== home).forEach((away) => {
        const colors = matchupColors(home, away);
        // Every pair resolves each side to that team's own single fill, with
        // two documented exceptions, both properties of the PAIR or of a team
        // with no usable colour at all rather than of the resolution: a team
        // whose primary and secondary are both near the ink (Brooklyn is
        // black and white), and a pair whose two fills are indistinguishable,
        // where one side falls through to a validated neutral.
        const ownHome = teamFill(home, null);
        const ownAway = teamFill(away, null);
        if (colors.home !== ownHome || colors.away !== ownAway) {
          const bothKnown = Boolean(ownHome && ownAway);
          const collides = bothKnown && contrastRatio(ownHome, ownAway) <= 1.1;
          expect(collides || !bothKnown).toBe(true);
        }
      });
    });
  });

  test('the worst case the review found no longer transfers a colour', () => {
    // Utah at home to Milwaukee. Both resolve to the same #00471B, so the pair
    // collides and the away side takes the validated neutral. The defect was
    // that the PICKER showed Milwaukee's raw #00471B while the chart drew Utah
    // in exactly that colour, so one team's colour was handed to the other.
    // The picker is passed the chart's own resolved fill now, so the two
    // cannot differ, and the resolved pair is distinguishable.
    const colors = matchupColors('uta', 'mil');
    expect(teamFill('uta')).toBe('#00471B');
    expect(teamFill('mil')).toBe('#00471B');
    expect(colors.home).toBe('#00471B');
    expect(colors.away).not.toBe('#00471B');
    expect(contrastRatio(colors.home, colors.away)).toBeGreaterThan(1.1);
  });
});

describe('every control has a focus indicator', () => {
  // MUI sets outline: 0 on ButtonBase and leaves a 0.3-opacity ripple, so the
  // ring has to be put back in CSS. The rule used to name Checkbox, Chip and
  // Tab, which was every control in the app when it was written; the eight
  // Button elements added since matched nothing, including the Reset
  // availability button, one of the two ways back from an override whose row
  // has vanished. jsdom does not apply App.css, so the stylesheet is read.
  const css = fs.readFileSync(path.join(__dirname, '..', 'App.css'), 'utf8');

  test('the focus-visible rule is on ButtonBase, which every control shares', () => {
    expect(css).toContain('.MuiButtonBase-root.Mui-focusVisible');
    const rule = css.slice(css.indexOf('.MuiButtonBase-root.Mui-focusVisible'));
    expect(rule).toContain('outline: 2px solid var(--focus-ring)');
  });

  test('the ring colour is defined in both themes and clears 3:1 on the page', () => {
    expect(css).toContain('--focus-ring: #1565C0');
    expect(css).toContain('--focus-ring: #90CAF9');
    MODES.forEach((mode) => {
      const page = buildTheme(mode).palette.background.default;
      expect(contrastRatio(chartInk(mode).focus, page))
        .toBeGreaterThanOrEqual(MIN_OBJECT_CONTRAST);
    });
  });
});
