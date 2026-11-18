import React, { useState } from 'react';
import {
  Box, Button, Table, TableBody, TableCell, TableHead, TableRow, Typography,
} from '@mui/material';
import { useTheme } from '@mui/material/styles';
import {
  readReliabilityRows, reliabilityHighlights, THIN_BIN, wilsonInterval,
} from '../lib/reliability';

/** The drawing is square and in user units; the element itself is fluid. */
const SIZE = 280;
const PAD_LEFT = 48;
const PAD_TOP = 10;
const PAD_RIGHT = 14;
/** The plot is square, so its side is set by the width and the rest is the
    room below the x axis for the tick labels and the axis title. */
const PLOT = SIZE - PAD_LEFT - PAD_RIGHT;

const TICKS = [0, 0.25, 0.5, 0.75, 1];

const pctWhole = (v) => `${Math.round(v * 100)}%`;
const count = (n) => n.toLocaleString();

/**
 * Where the model has been right and where it has been off.
 *
 * This is the one picture that lets a reader check the calibration claim for
 * themselves instead of taking a single averaged number on trust. The x axis is
 * what the model said, the y axis is what then happened, and the dashed
 * diagonal is where a perfectly honest model would sit.
 *
 * Three decisions worth keeping.
 *
 * Every colour comes from the theme palette rather than a hex literal, so the
 * chart stays readable if the app is ever rendered on a dark surface: the axes
 * and labels are `text.secondary`, the reference diagonal is `text.primary`,
 * and the dots carry a `background.paper` stroke so two overlapping dots are
 * still two dots.
 *
 * Bin counts are on screen twice, as the area of each dot and as a number
 * beside it, because the whole point of showing the curve is that a reader can
 * tell a 1,000-game bin from a 21-game one. A bin with few games is marked as
 * thin in the table and gets a wide interval bar, since its observed rate is
 * mostly noise.
 *
 * It renders nothing at all when the table is absent. A calibration chart drawn
 * from assumed numbers would be worse than no chart.
 */
export default function ReliabilityCurve({ payload }) {
  const [asTable, setAsTable] = useState(false);
  const theme = useTheme();
  const rows = readReliabilityRows(payload);
  if (rows.length === 0) return null;

  const { biggest, worst, total } = reliabilityHighlights(rows);
  const maxN = rows.reduce((m, r) => Math.max(m, r.n), 1);

  const axis = theme.palette.text.secondary;
  const ink = theme.palette.text.primary;
  const dot = theme.palette.primary.main;
  const paper = theme.palette.background.paper;

  const x = (v) => PAD_LEFT + v * PLOT;
  const y = (v) => PAD_TOP + (1 - v) * PLOT;
  const radius = (n) => Math.max(2.5, Math.min(9, Math.sqrt(n / maxN) * 9));

  const spoken = [
    'Calibration chart.',
    `What the model said against what happened, over ${count(total)} games in`,
    `${rows.length} groups.`,
    biggest ? `The largest group: it said ${pctWhole(biggest.predicted)} and the home team won`
      + ` ${pctWhole(biggest.observed)} of the time, over ${count(biggest.n)} games.` : '',
    worst ? `The furthest off: it said ${pctWhole(worst.predicted)} and the home team won`
      + ` ${pctWhole(worst.observed)} of the time, over ${count(worst.n)} games.` : '',
    'The full table is available below the chart.',
  ].filter(Boolean).join(' ');

  return (
    <Box>
      <Typography variant="subtitle2" component="h3" gutterBottom>
        When it said 60 percent, did it happen 60 percent of the time?
      </Typography>
      <Typography variant="body2" sx={{ color: 'text.secondary', mb: 1 }}>
        Each dot is a group of games the model gave a similar chance to. Left to right is what
        the model said. Up and down is what actually happened. A dot on the dashed line means
        the model was right on average for that group. Above the line, the home team won more
        often than the model expected; below it, less often. Bigger dots are groups with more
        games in them, and the number beside each dot is how many games.
      </Typography>

      {/* No aria-expanded: the content is replaced, not revealed, and the
          label already says what the next press does. With both, the control
          announced as "Show as chart, button, expanded", which says the thing
          named "Show as chart" is the one that is open. */}
      <Button size="small" variant="outlined" sx={{ mb: 1 }}
              onClick={() => setAsTable((on) => !on)}>
        {asTable ? 'Show as chart' : 'Show as table'}
      </Button>

      {asTable ? (
        <Table size="small" aria-label="Calibration by predicted probability">
          <TableHead>
            <TableRow>
              <TableCell>Model said</TableCell>
              <TableCell align="right">Home team actually won</TableCell>
              <TableCell align="right">Games</TableCell>
              <TableCell align="right">Gap</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {rows.map((r) => (
              <TableRow key={`${r.predicted}-${r.n}`}>
                <TableCell component="th" scope="row">
                  {pctWhole(r.predicted)}
                  {r.low != null && r.high != null
                    ? ` (group ${pctWhole(r.low)} to ${pctWhole(r.high)})`
                    : ''}
                </TableCell>
                <TableCell align="right" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                  {pctWhole(r.observed)}
                </TableCell>
                <TableCell align="right" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                  {count(r.n)}
                  {r.n < THIN_BIN ? ' (thin)' : ''}
                </TableCell>
                <TableCell align="right" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                  {`${r.gap > 0 ? '+' : ''}${(r.gap * 100).toFixed(1)} points`}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : (
        <Box sx={{ maxWidth: 360 }}>
          {/* Four user units taller than it is wide, because the x-axis title
              sits on a y = SIZE - 2 baseline and its descenders ran past the
              bottom of a square viewBox and were clipped. */}
          <svg viewBox={`0 0 ${SIZE} ${SIZE + 4}`} width="100%" role="img" aria-label={spoken}>
            {/* Axes, then the perfect-calibration diagonal, then the data, so a
                dot is never hidden under a rule. */}
            <line x1={x(0)} y1={y(0)} x2={x(1)} y2={y(0)} stroke={axis} strokeWidth="1" />
            <line x1={x(0)} y1={y(0)} x2={x(0)} y2={y(1)} stroke={axis} strokeWidth="1" />
            {TICKS.map((t) => (
              <g key={`tx-${t}`}>
                <line x1={x(t)} y1={y(0)} x2={x(t)} y2={y(0) + 4}
                      stroke={axis} strokeWidth="1" />
                <text x={x(t)} y={y(0) + 15} fontSize="10" textAnchor="middle" fill={axis}>
                  {pctWhole(t)}
                </text>
              </g>
            ))}
            {TICKS.map((t) => (
              <g key={`ty-${t}`}>
                <line x1={x(0) - 4} y1={y(t)} x2={x(0)} y2={y(t)}
                      stroke={axis} strokeWidth="1" />
                <text x={x(0) - 7} y={y(t) + 3} fontSize="10" textAnchor="end" fill={axis}>
                  {pctWhole(t)}
                </text>
              </g>
            ))}
            <line x1={x(0)} y1={y(0)} x2={x(1)} y2={y(1)}
                  stroke={ink} strokeWidth="1" strokeDasharray="4 3" />
            {rows.map((r) => {
              const ci = wilsonInterval(r.observed, r.n);
              return (
                <g key={`pt-${r.predicted}-${r.n}`}>
                  {ci && (
                    <line x1={x(r.predicted)} y1={y(ci.low)} x2={x(r.predicted)} y2={y(ci.high)}
                          stroke={ink} strokeWidth="1" />
                  )}
                  <circle cx={x(r.predicted)} cy={y(r.observed)} r={radius(r.n)}
                          fill={dot} stroke={paper} strokeWidth="1" />
                  {/* The count goes above the dot near the floor and to its
                      left near the right-hand edge. Below and right is the
                      default, but the smallest bin sits at an observed rate
                      near zero, where its label landed inside the x-axis tick
                      band between "0%" and "25%" and read as a stray axis
                      label rather than as that bin's count. */}
                  <text
                    x={r.predicted > 0.8
                      ? x(r.predicted) - radius(r.n) - 3
                      : x(r.predicted) + radius(r.n) + 3}
                    y={r.observed < 0.15 ? y(r.observed) - 6 : y(r.observed) + 10}
                    textAnchor={r.predicted > 0.8 ? 'end' : 'start'}
                    fontSize="10"
                    fill={axis}
                  >
                    {count(r.n)}
                  </text>
                </g>
              );
            })}
            <text x={x(0.5)} y={SIZE - 2} fontSize="10" textAnchor="middle" fill={axis}>
              what the model said
            </text>
            {/* The rotated title sits clear of the tick labels: PAD_LEFT has to
                stay wide enough for "100%" plus this, or the two collide at the
                middle of the axis. */}
            <text x="11" y={y(0.5)} fontSize="10" textAnchor="middle" fill={axis}
                  transform={`rotate(-90 11 ${y(0.5)})`}>
              what happened
            </text>
          </svg>
          <Typography variant="caption" component="p" sx={{ color: 'text.secondary' }}>
            The vertical bar through each dot is the range the true rate could plausibly sit in,
            given how many games are in that group. Groups with few games have long bars because
            a handful of results can move them a long way.
          </Typography>
        </Box>
      )}

      {biggest && (
        <Typography variant="body2" sx={{ mt: 1.5 }}>
          What this picture says: in the group it gave about {pctWhole(biggest.predicted)}, the
          largest group with {count(biggest.n)} games, the home team actually won{' '}
          {pctWhole(biggest.observed)} of the time.
          {worst && worst !== biggest
            ? ` The furthest it has been off, among groups with at least ${count(THIN_BIN)} games,`
              + ` is the group it gave about ${pctWhole(worst.predicted)}, where the home team won`
              + ` ${pctWhole(worst.observed)} of the time.`
            : ''}
          {' '}Read it as the model being close but not exact, and closer in the middle of the
          scale where most games sit than at the ends where few do.
        </Typography>
      )}
    </Box>
  );
}
