/**
 * The app's two themes, and every colour that is not a team's own.
 *
 * WHY THIS FILE EXISTS
 *
 * There was no theme at all. MUI ran on its defaults, the page background was a
 * literal in App.css, and the chart inks were hex literals scattered across
 * four components. That made a second theme impossible: half the colours were
 * in CSS, half were in JSX, and the contrast work that the accessibility review
 * asked for assumed a white surface in places that never said so.
 *
 * So there are now exactly two places a colour can come from. Anything that is
 * text, a surface, a border or a control comes from the MUI palette below.
 * Anything drawn inside an SVG comes from `chartInk(mode)`, because an SVG
 * attribute cannot take an `sx` token. A team's own brand colour is the one
 * exception and still comes from `lib/teamColors`, which resolves it against
 * the surface it will be drawn on.
 *
 * FOLLOWING THE READER, NOT A SWITCH
 *
 * The mode follows `prefers-color-scheme` and nothing else. There is no toggle
 * and no stored preference, which is a deliberate simplification: a toggle
 * means a third state to keep in sync with the CSS in App.css, and the CSS
 * there uses the same media query, so the two can never disagree as long as
 * neither is overridable. If a toggle is ever wanted, it belongs here, as the
 * argument to `buildTheme`, with the CSS variables in App.css moved onto a
 * `data-theme` attribute at the same time.
 *
 * WHAT IS PROVED ABOUT THESE VALUES
 *
 * `src/lib/__tests__/theme.test.js` recomputes the WCAG contrast ratio of every
 * token below against the surface it is drawn on, in BOTH modes, and fails if
 * any of them drops under the threshold for what it is used for: 4.5:1 for
 * text, 3:1 for a line or a shape a reader needs in order to read a chart. The
 * numbers in the comments are from that test, not from an eyedropper.
 */
import { createTheme, useTheme } from '@mui/material/styles';

/** The same stack index.css puts on `body`, so there is only one type system. */
const FONT_STACK = [
  '-apple-system', 'BlinkMacSystemFont', '"Segoe UI"', 'Roboto', '"Helvetica Neue"',
  'Arial', 'sans-serif',
].join(',');

/**
 * Surfaces and text, per mode.
 *
 * The dark surfaces are deliberately not black. A pure black page under a
 * saturated brand fill smears on an OLED panel, and the cards need to be
 * distinguishable from the page behind them, which two near-blacks are not.
 */
const SURFACES = {
  light: {
    pageBg: '#F3F4F6',
    paper: '#FFFFFF',
    textPrimary: '#111827', //            16.9:1 on paper
    textSecondary: '#4B5563', //           7.4:1 on paper
    divider: '#D0D5DD',
    // MUI's own #1976D2 clears 4.5:1 on the white card and only 4.2:1 on the
    // page behind it, and controls sit on both, so this is one step darker.
    primary: '#1565C0', //                 5.7:1 on paper, 5.2:1 on the page
  },
  dark: {
    pageBg: '#0F1319',
    paper: '#171C24',
    textPrimary: '#E8EAED', //            14.0:1 on paper
    textSecondary: '#A6ADBB', //           7.6:1 on paper
    divider: '#39414F',
    primary: '#90CAF9', //                 9.8:1 on paper
  },
};

/**
 * Ink for things drawn inside an SVG, where `sx` tokens do not reach.
 *
 * `halo*` is the exception to the per-mode rule and is identical in both: those
 * two strokes are drawn on top of a TEAM FILL, not on the page, so the surface
 * is irrelevant to them. The pair is a white under-stroke and a near-black
 * over-stroke, and the proof in `lib/teamColors` is that at least one of the two
 * clears 3:1 against any fill whatsoever. That proof does not involve the page,
 * so it holds unchanged in dark mode.
 *
 * Everything else here IS drawn on the page and therefore has two values.
 */
export const CHART_INK = {
  light: {
    // Outline around a filled shape. Its job is to keep a bar's silhouette when
    // the fill itself is close to the surface: three brand colours are near
    // white, which on the light page is a ghost without this.
    outline: '#111827', //                16.9:1 on paper
    axis: '#6B7280', //                    4.8:1 on paper
    // A bar for a factor the model assumed rather than measured.
    assumed: '#6B7280', //                 4.8:1 on paper
    // Small print inside an SVG, for example the baseline tick's caption.
    mutedInk: '#4B5563', //                7.4:1 on paper
    // The two sentences a reader most needs to be able to read: the data is
    // stale, and this is close to an even split. MUI's own warning.main is
    // 3.1:1 on white, which is why neither of them uses it.
    caution: '#92400E', //                 7.1:1 on paper
    // A number the model cannot stand behind.
    uncalibrated: '#6B7280', //            4.8:1 on paper
    focus: '#1565C0', //                   5.7:1 on paper, matches --focus-ring
  },
  dark: {
    outline: '#C3C9D4', //                10.3:1 on paper
    axis: '#A6ADBB', //                    7.6:1 on paper
    assumed: '#9CA3AF', //                 6.7:1 on paper
    mutedInk: '#A6ADBB', //                7.6:1 on paper
    caution: '#FBBF24', //                10.2:1 on paper
    uncalibrated: '#9CA3AF', //            6.7:1 on paper
    focus: '#90CAF9', //                   9.8:1 on paper
  },
};

/** The SVG ink set for a mode. Unknown modes resolve to light, never to empty. */
export function chartInk(mode) {
  return CHART_INK[mode === 'dark' ? 'dark' : 'light'];
}

/**
 * The SVG ink set for the theme in scope.
 *
 * Reading the mode rather than a custom palette key is what lets a component be
 * rendered in a test with no ThemeProvider at all: MUI's default theme reports
 * mode "light", so the component gets the light set instead of undefined.
 */
export function useChartInk() {
  return chartInk(useTheme().palette.mode);
}

/** The app's theme for one mode. */
export function buildTheme(mode) {
  const s = SURFACES[mode === 'dark' ? 'dark' : 'light'];
  // Numbers that change under the reader (the headline percentage moves when a
  // player is ticked out) must not reflow their digits as they change.
  const numerals = { fontVariantNumeric: 'tabular-nums' };
  return createTheme({
    palette: {
      mode: mode === 'dark' ? 'dark' : 'light',
      background: { default: s.pageBg, paper: s.paper },
      text: { primary: s.textPrimary, secondary: s.textSecondary },
      divider: s.divider,
      primary: { main: s.primary },
    },
    typography: {
      fontFamily: FONT_STACK,
      h4: numerals,
      h5: { fontWeight: 700 },
      h6: numerals,
    },
    components: {
      // Keeps the page colour in the token layer instead of in a stylesheet.
      MuiCssBaseline: {
        styleOverrides: {
          body: { backgroundColor: s.pageBg, color: s.textPrimary },
        },
      },
    },
  });
}

export default buildTheme;
