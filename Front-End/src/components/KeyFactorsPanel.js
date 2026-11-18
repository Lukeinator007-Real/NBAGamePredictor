import React, { useState } from 'react';
import {
  Alert, Box, Button, Chip, Divider, Table, TableBody, TableCell,
  TableHead, TableRow, Typography,
} from '@mui/material';
import Explain from './Explain';
import { useChartInk } from '../theme';

const ASSUMED_REST_NOTE = 'No schedule is loaded, so rest and back to backs are assumed to '
  + 'be the same for both teams. This factor is an assumption, not a measurement, and it is '
  + 'not telling you anything about tonight.';

/**
 * The end of the scale, in log-odds, and the half-width it occupies.
 *
 * The bars used to be normalised to the largest contribution in the current
 * response, so the longest bar was always 48 percent of the width whatever it
 * actually measured: across 40 probed matchups the top group ranged from 0.057
 * to 1.291 log-odds and every one of them rendered an identical full-length
 * bar. Length, the loudest channel in the chart, encoded nothing. A fixed
 * domain costs nothing and makes a long bar mean the same thing every time.
 *
 * It was plus or minus 1.0, which was ten times too wide for the data. Probed
 * over 360 group values: median absolute contribution 0.076, p90 0.453, p99
 * 0.766. At 1.0 the median bar was 3.6 percent of the half-width, about 16px
 * on a 911px panel, roughly 90 percent of the chart's ink area was permanently
 * empty, and the differences between factors, which is the entire point of a
 * diverging bar chart, were compressed into a 150px strip around the axis. At
 * 0.5 every typical bar doubles and 6.9 percent of values are clipped, which
 * the chart already handles honestly: anything past the end is drawn at full
 * length with a caret, and the exact number is printed beside the factor's
 * name whether it is clipped or not.
 */
const DOMAIN = 0.5;
const HALF_WIDTH = 48;

/** Enough width that a genuinely tiny factor reads as tiny rather than absent. */
const MIN_BAR = 0.4;

/**
 * Why the model landed where it did.
 *
 * Bars are in LOG-ODDS, which is the only space where these are additive: the
 * group values plus the base value sum exactly to the final log-odds. Showing
 * them in probability points would look friendlier and would not reconcile with
 * the headline number, which would quietly destroy the honesty this panel exists
 * to provide. The API asserts the identity and reports `reconciles`.
 *
 * Every bar also exists as text: the sentence under it, the signed number
 * beside it, and the whole set as a table on request. The chart is never the
 * only route to the data.
 */
export default function KeyFactorsPanel({ explanation, colors, homeName, awayName, restAssumed }) {
  const [asTable, setAsTable] = useState(false);
  const ink = useChartInk();
  const AXIS = ink.axis;
  // An empty breakdown used to render nothing at all, so the tab opened onto
  // blank padding and the reader could not tell a missing field from a bug.
  if (!explanation || !explanation.groups || explanation.groups.length === 0) {
    return (
      <Box>
        <Typography variant="h6" component="h2" gutterBottom>Why</Typography>
        <Alert severity="info">
          This prediction arrived without its factor breakdown, so there is nothing to draw
          here. The probability above is unaffected. The breakdown normally comes from the
          same request, so this usually means the service answered with an older shape.
        </Alert>
      </Box>
    );
  }
  const groups = explanation.groups;
  const isAssumed = (g) => Boolean(restAssumed) && g.id === 'rest_schedule';
  const valueOf = (g) => (typeof g.logodds === 'number' && Number.isFinite(g.logodds)
    ? g.logodds : null);
  const signed = (n) => `${n > 0 ? '+' : ''}${n.toFixed(3)}`;
  const spoken = (n) => `${n > 0 ? 'plus' : 'minus'} ${Math.abs(n).toFixed(3)} log-odds`;

  const ticks = [-0.5, -0.25, 0, 0.25, 0.5];
  const tickX = (t) => 50 + (t / DOMAIN) * HALF_WIDTH;

  return (
    <Box>
      <Typography variant="h6" component="h2" gutterBottom>Why</Typography>
      <Typography variant="body2" sx={{ color: 'text.secondary', mb: 1 }}>
        Each bar is that factor&apos;s exact contribution in log-odds. They sum, with the
        baseline, to the final number above. Right favours {homeName}; left favours {awayName}.
      </Typography>
      <Typography variant="body2" sx={{ color: 'text.secondary', mb: 1 }}>
        A positive number favours the home team, a negative one favours the away team, and the
        further from zero the more that factor moved the prediction.
      </Typography>
      <Typography variant="body2" sx={{ color: 'text.secondary', mb: 2 }}>
        The scale below is fixed from minus 0.5 to plus 0.5 log-odds, so a bar of a given length
        means the same thing in every matchup. A factor past the end of the scale is drawn full
        length with a pointer, and its exact value is always printed beside its name.
      </Typography>

      {/* The three words this panel cannot avoid using, each one click or one
          Tab stop from a plain-language definition. They used to appear with no
          definition anywhere in the interface, and the only tooltip in the
          whole app explained log-odds on hover, which a touch screen and a
          keyboard both miss. */}
      <Box sx={{ display: 'flex', gap: 2, alignItems: 'baseline', flexWrap: 'wrap', mb: 2 }}>
        <Typography variant="body2" sx={{ color: 'text.secondary' }}>
          What these words mean:
        </Typography>
        <Typography variant="body2" component="span"><Explain term="logodds" /></Typography>
        <Typography variant="body2" component="span"><Explain term="elo" /></Typography>
        <Typography variant="body2" component="span"><Explain term="gamescore" /></Typography>
      </Box>

      {!explanation.reconciles && (
        <Alert severity="warning" sx={{ mb: 2 }}>
          These contributions did not reconcile with the headline probability. Treat the
          breakdown with suspicion and check the server logs.
        </Alert>
      )}

      {/* No aria-expanded. This is not a disclosure: the content is replaced,
          not revealed, and there is nothing for the state to describe. With
          both the attribute and a flipping label the control announced as
          "Show as bars, button, expanded", which asserts that the thing named
          "Show as bars" is the thing that is open, when it is the thing that
          is closed. A label that says what the next press does needs no
          state. */}
      <Button size="small" variant="outlined" sx={{ mb: 2 }}
              onClick={() => setAsTable((on) => !on)}>
        {asTable ? 'Show as bars' : 'Show as table'}
      </Button>

      {asTable ? (
        <Table size="small" aria-label="Factor contributions in log-odds">
          <TableHead>
            <TableRow>
              <TableCell>Factor</TableCell>
              <TableCell align="right">Log-odds</TableCell>
              <TableCell>Favours</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {groups.map((g) => {
              const value = valueOf(g);
              return (
                <TableRow key={g.id}>
                  <TableCell component="th" scope="row">
                    {g.label}{isAssumed(g) ? ' (assumed, not measured)' : ''}
                  </TableCell>
                  <TableCell align="right"
                             sx={{ fontFamily: 'monospace', fontVariantNumeric: 'tabular-nums' }}>
                    {value == null
                      ? 'not reported'
                      : <span aria-label={spoken(value)}>{signed(value)}</span>}
                  </TableCell>
                  <TableCell>
                    {value == null ? 'unknown' : (value > 0 ? homeName : awayName)}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      ) : (
        <>
          {/* The scale, drawn once above the bars. aria-hidden because the
              sentence above says the same thing in words. */}
          <Box sx={{ mb: 1 }}>
            {/* height 26 with the ticks on a y=11 baseline, not 22 with y=7.
                The font sizes in this file became relative (`em`) so they grow
                with the reader's own text size, while the heights stayed
                absolute: at the inherited 16px the 0.65em digits already had
                their tops at the edge of the box, and the outermost svg clips
                anything outside its declared height. */}
            <svg width="100%" height="26" aria-hidden="true" focusable="false">
              <line x1={`${tickX(-DOMAIN)}%`} y1="18" x2={`${tickX(DOMAIN)}%`} y2="18"
                    stroke={AXIS} strokeWidth="1" />
              {ticks.map((t) => (
                <g key={t}>
                  <line x1={`${tickX(t)}%`} y1="14" x2={`${tickX(t)}%`} y2="22"
                        stroke={AXIS} strokeWidth="1" />
                  <text x={`${tickX(t)}%`} y="11" fontSize="0.65em" textAnchor="middle" fill={AXIS}>
                    {t > 0 ? `+${t}` : t}
                  </text>
                </g>
              ))}
            </svg>
            <Box sx={{ display: 'flex', justifyContent: 'space-between' }}>
              <Typography variant="caption" sx={{ color: 'text.secondary' }}>
                favours {awayName}
              </Typography>
              <Typography variant="caption" sx={{ color: 'text.secondary' }}>
                favours {homeName}
              </Typography>
            </Box>
          </Box>

          {/* ONE zero line, behind all the bars, rather than a stub per row.
              The per-row line ran y 0 to 16 while the bar occupied y 3 to 13
              and painted its own 1px outline over the shared edge, so what
              survived was a 3px stub above and below each bar with a 20px gap
              between rows and no continuous reference anywhere. This rule is
              2px wide and centred on the boundary, so 1px of it stays visible
              beside every bar whichever way the bar points. */}
          <Box sx={{ position: 'relative' }}>
            <Box
              aria-hidden="true"
              sx={{ position: 'absolute', top: 0, bottom: 0, left: 'calc(50% - 1px)',
                    width: '2px', bgcolor: AXIS, pointerEvents: 'none' }}
            />
            {groups.map((g) => {
              const value = valueOf(g);
              const assumed = isAssumed(g);
              if (value == null) {
                return (
                  <Box key={g.id} sx={{ mb: 2.5 }}>
                    <Typography variant="subtitle2" component="h3">{g.label}</Typography>
                    <Typography variant="body2" sx={{ mt: 0.75 }}>
                      This factor&apos;s contribution was not reported, so no bar is drawn for it.
                    </Typography>
                  </Box>
                );
              }
              const capped = Math.abs(value) > DOMAIN;
              const w = Math.max((Math.min(Math.abs(value), DOMAIN) / DOMAIN) * HALF_WIDTH, MIN_BAR);
              const favHome = value > 0;
              const fill = assumed ? ink.assumed : (favHome ? colors.home : colors.away);
              const spokenValue = `${spoken(value)}, favours ${favHome ? homeName : awayName}`
                + `${capped ? ', past the end of the scale' : ''}`
                + `${assumed ? ', assumed rather than measured' : ''}`;
              return (
                <Box key={g.id} sx={{ mb: 2.5, opacity: assumed ? 0.85 : 1 }}>
                  <Box sx={{ display: 'flex', justifyContent: 'space-between', mb: 0.5, gap: 1 }}>
                    <Typography variant="subtitle2" component="h3">
                      {g.label}
                      {assumed && (
                        <Chip size="small" variant="outlined" sx={{ ml: 0.75, height: 18 }}
                              label="assumed, not measured" />
                      )}
                    </Typography>
                    <Typography variant="caption" aria-label={spoken(value)}
                                sx={{ fontFamily: 'monospace', color: 'text.secondary',
                                      fontVariantNumeric: 'tabular-nums' }}>
                      {signed(value)}
                    </Typography>
                  </Box>
                  <svg width="100%" height="16" role="img" aria-label={`${g.label}: ${spokenValue}`}>
                    {/* The 1px outline is what keeps the bar a bar when the fill
                        is close to the page: three brand colours are near white
                        on the light theme and eight are near black on the dark
                        one. The outline token is proved to clear 3:1 against the
                        surface in both, so the silhouette never depends on the
                        fill inside it. */}
                    <rect
                      x={favHome ? '50%' : `${50 - w}%`}
                      y="3"
                      width={`${w}%`}
                      height="10"
                      rx="2"
                      fill={fill}
                      stroke={ink.outline}
                      strokeWidth="1"
                    />
                    {/* Past the end of the fixed scale. Drawn as a character
                        rather than a polygon because only x, not points, can be
                        given as a percentage of a fluid width. Drawn in
                        `ink.outline`, not the team fill: every other mark in
                        this SVG was given that colour precisely because a brand
                        fill can sit close to the surface, and this one was
                        missed. Measured through the app's own resolver the worst
                        cases were 1.59:1 (Denver) on the white card and 1.56:1
                        (Milwaukee, Utah) on the dark one, for a glyph that is
                        the only mark saying the bar is clipped. */}
                    {capped && (
                      <text
                        x={`${tickX(favHome ? DOMAIN : -DOMAIN)}%`}
                        y="13"
                        fontSize="0.85em"
                        fontWeight="700"
                        textAnchor={favHome ? 'start' : 'end'}
                        fill={ink.outline}
                      >
                        {favHome ? '>' : '<'}
                      </text>
                    )}
                  </svg>
                  <Typography variant="body2" sx={{ mt: 0.75, color: 'text.primary' }}>
                    {assumed ? ASSUMED_REST_NOTE : g.sentence}
                  </Typography>
                </Box>
              );
            })}
          </Box>
        </>
      )}

      <Divider sx={{ my: 2 }} />
      <Typography variant="subtitle2" component="h3" gutterBottom>The case against</Typography>
      <Typography variant="body2" sx={{ color: 'text.secondary' }}>
        {explanation.counter_case}
      </Typography>
    </Box>
  );
}
