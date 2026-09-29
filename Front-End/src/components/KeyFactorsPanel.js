import React from 'react';
import { Alert, Box, Divider, Tooltip, Typography } from '@mui/material';

/**
 * Why the model landed where it did.
 *
 * Bars are in LOG-ODDS, which is the only space where these are additive: the
 * group values plus the base value sum exactly to the final log-odds. Showing
 * them in probability points would look friendlier and would not reconcile with
 * the headline number, which would quietly destroy the honesty this panel exists
 * to provide. The API asserts the identity and reports `reconciles`.
 */
export default function KeyFactorsPanel({ explanation, colors, homeName, awayName }) {
  if (!explanation || !explanation.groups || explanation.groups.length === 0) return null;
  const groups = explanation.groups;
  const max = Math.max(...groups.map((g) => Math.abs(g.logodds)), 0.01);

  return (
    <Box>
      <Typography variant="h6" gutterBottom>Why</Typography>
      <Typography variant="body2" sx={{ color: 'text.secondary', mb: 2 }}>
        Each bar is that factor&apos;s exact contribution in log-odds. They sum, with the
        baseline, to the final number above. Right favours {homeName}; left favours {awayName}.
      </Typography>

      {!explanation.reconciles && (
        <Alert severity="warning" sx={{ mb: 2 }}>
          These contributions did not reconcile with the headline probability. Treat the
          breakdown with suspicion and check the server logs.
        </Alert>
      )}

      {groups.map((g) => {
        const w = (Math.abs(g.logodds) / max) * 48;
        const favHome = g.logodds > 0;
        return (
          <Box key={g.id} sx={{ mb: 2.5 }}>
            <Box sx={{ display: 'flex', justifyContent: 'space-between', mb: 0.5 }}>
              <Typography variant="subtitle2">{g.label}</Typography>
              <Tooltip title="Contribution in log-odds. Positive favours the home team.">
                <Typography variant="caption" sx={{ fontFamily: 'monospace', color: 'text.secondary' }}>
                  {g.logodds > 0 ? '+' : ''}{g.logodds.toFixed(3)}
                </Typography>
              </Tooltip>
            </Box>
            <svg width="100%" height="16" role="img"
                 aria-label={`${g.label}: ${g.logodds.toFixed(3)} log-odds, favours ${favHome ? homeName : awayName}`}>
              <line x1="50%" y1="0" x2="50%" y2="16" stroke="#D1D5DB" strokeWidth="1" />
              <rect
                x={favHome ? '50%' : `${50 - w}%`}
                y="3"
                width={`${w}%`}
                height="10"
                rx="2"
                fill={favHome ? colors.home : colors.away}
              />
            </svg>
            <Typography variant="body2" sx={{ mt: 0.75, color: 'text.primary' }}>
              {g.sentence}
            </Typography>
          </Box>
        );
      })}

      <Divider sx={{ my: 2 }} />
      <Typography variant="subtitle2" gutterBottom>The case against</Typography>
      <Typography variant="body2" sx={{ color: 'text.secondary' }}>
        {explanation.counter_case}
      </Typography>
    </Box>
  );
}
