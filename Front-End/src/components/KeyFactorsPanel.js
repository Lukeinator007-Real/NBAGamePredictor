import React, { useState } from 'react';
import {
  Alert, Box, Button, Chip, Divider, Table, TableBody, TableCell,
  TableHead, TableRow, Typography,
} from '@mui/material';

const ASSUMED_REST_NOTE = 'No schedule is loaded, so rest and back to backs are assumed to '
  + 'be the same for both teams. This factor is an assumption, not a measurement, and it is '
  + 'not telling you anything about tonight.';

const GREY = '#9CA3AF';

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
  if (!explanation || !explanation.groups || explanation.groups.length === 0) return null;
  const groups = explanation.groups;
  const max = Math.max(...groups.map((g) => Math.abs(g.logodds)), 0.01);
  const isAssumed = (g) => Boolean(restAssumed) && g.id === 'rest_schedule';
  const signed = (x) => `${x > 0 ? '+' : ''}${x.toFixed(3)}`;
  const spoken = (x) => `${x > 0 ? 'plus' : 'minus'} ${Math.abs(x).toFixed(3)} log-odds`;

  return (
    <Box>
      <Typography variant="h6" component="h2" gutterBottom>Why</Typography>
      <Typography variant="body2" sx={{ color: 'text.secondary', mb: 1 }}>
        Each bar is that factor&apos;s exact contribution in log-odds. They sum, with the
        baseline, to the final number above. Right favours {homeName}; left favours {awayName}.
      </Typography>
      <Typography variant="body2" sx={{ color: 'text.secondary', mb: 2 }}>
        A positive number favours the home team, a negative one favours the away team, and the
        further from zero the more that factor moved the prediction.
      </Typography>

      {!explanation.reconciles && (
        <Alert severity="warning" sx={{ mb: 2 }}>
          These contributions did not reconcile with the headline probability. Treat the
          breakdown with suspicion and check the server logs.
        </Alert>
      )}

      <Button size="small" variant="outlined" sx={{ mb: 2 }}
              aria-expanded={asTable} onClick={() => setAsTable((x) => !x)}>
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
            {groups.map((g) => (
              <TableRow key={g.id}>
                <TableCell component="th" scope="row">
                  {g.label}{isAssumed(g) ? ' (assumed, not measured)' : ''}
                </TableCell>
                <TableCell align="right" sx={{ fontFamily: 'monospace' }}>
                  <span aria-label={spoken(g.logodds)}>{signed(g.logodds)}</span>
                </TableCell>
                <TableCell>{g.logodds > 0 ? homeName : awayName}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : groups.map((g) => {
        const w = (Math.abs(g.logodds) / max) * 48;
        const favHome = g.logodds > 0;
        const assumed = isAssumed(g);
        const fill = assumed ? GREY : (favHome ? colors.home : colors.away);
        return (
          <Box key={g.id} sx={{ mb: 2.5, opacity: assumed ? 0.7 : 1 }}>
            <Box sx={{ display: 'flex', justifyContent: 'space-between', mb: 0.5, gap: 1 }}>
              <Typography variant="subtitle2" component="h3">
                {g.label}
                {assumed && (
                  <Chip size="small" variant="outlined" sx={{ ml: 0.75, height: 18 }}
                        label="assumed, not measured" />
                )}
              </Typography>
              <Typography variant="caption" aria-label={spoken(g.logodds)}
                          sx={{ fontFamily: 'monospace', color: 'text.secondary' }}>
                {signed(g.logodds)}
              </Typography>
            </Box>
            <svg width="100%" height="16" role="img"
                 aria-label={`${g.label}: ${spoken(g.logodds)}, favours ${favHome ? homeName : awayName}${assumed ? ', assumed rather than measured' : ''}`}>
              <line x1="50%" y1="0" x2="50%" y2="16" stroke="#6B7280" strokeWidth="1" />
              <rect
                x={favHome ? '50%' : `${50 - w}%`}
                y="3"
                width={`${w}%`}
                height="10"
                rx="2"
                fill={fill}
              />
            </svg>
            <Typography variant="body2" sx={{ mt: 0.75, color: 'text.primary' }}>
              {assumed ? ASSUMED_REST_NOTE : g.sentence}
            </Typography>
          </Box>
        );
      })}

      <Divider sx={{ my: 2 }} />
      <Typography variant="subtitle2" component="h3" gutterBottom>The case against</Typography>
      <Typography variant="body2" sx={{ color: 'text.secondary' }}>
        {explanation.counter_case}
      </Typography>
    </Box>
  );
}
