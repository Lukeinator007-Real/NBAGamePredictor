import React from 'react';
import {
  Box, Checkbox, Chip, Table, TableBody, TableCell,
  TableHead, TableRow, Typography,
} from '@mui/material';

/**
 * Who actually drives each team's rating.
 *
 * This panel needs no attribution machinery: minute_share * gs36 sums EXACTLY to
 * the team's talent number, so the arithmetic shown is the arithmetic the model
 * used. That makes it the most literally honest view in the product.
 *
 * The checkbox is a user override, not a data feed. There is no injury source in
 * this dataset, so the only way to model "he sits tonight" is for a human to say so.
 */
function Side({ players, side, color, teamName, onToggleOut, forcedOut }) {
  const rows = players.filter((p) => p.side === side);
  if (rows.length === 0) return null;
  const total = rows.reduce((s, p) => s + p.contribution, 0);

  return (
    <Box sx={{ flex: '1 1 340px', minWidth: 300 }}>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1 }}>
        <Box sx={{ width: 12, height: 12, borderRadius: '2px', bgcolor: color }} />
        <Typography variant="subtitle1">{teamName}</Typography>
        <Chip size="small" variant="outlined" label={`rating ${total.toFixed(2)}`} />
      </Box>
      <Box sx={{ overflowX: 'auto' }}>
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Player</TableCell>
              <TableCell align="right">Proj min</TableCell>
              <TableCell align="right">GS/36</TableCell>
              <TableCell align="right">Share of rating</TableCell>
              <TableCell align="center">Out</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {rows.map((p) => {
              const out = forcedOut.includes(p.person_id);
              return (
                <TableRow key={p.person_id} sx={{ opacity: out ? 0.45 : 1 }}>
                  <TableCell>
                    {p.name}
                    {p.participation_rate < 0.8 && (
                      <Chip size="small" variant="outlined" sx={{ ml: 0.75, height: 18 }}
                            label={`played ${Math.round(p.participation_rate * 5)}/5`} />
                    )}
                  </TableCell>
                  <TableCell align="right">{p.exp_minutes.toFixed(1)}</TableCell>
                  <TableCell align="right">{p.gs36.toFixed(1)}</TableCell>
                  <TableCell align="right">{p.contribution.toFixed(2)}</TableCell>
                  <TableCell align="center" padding="none">
                    <Checkbox size="small" checked={out}
                              onChange={() => onToggleOut(side, p.person_id)}
                              inputProps={{ 'aria-label': `mark ${p.name} out` }} />
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </Box>
    </Box>
  );
}

export default function PlayerImpactPanel({ prediction, colors, forcedOut, onToggleOut }) {
  if (!prediction) return null;
  const { players, matchup } = prediction;

  return (
    <Box>
      <Typography variant="h6" gutterBottom>Players</Typography>
      <Typography variant="body2" sx={{ color: 'text.secondary', mb: 2 }}>
        Projected minutes come from each player&apos;s share of his team&apos;s last 5 games.
        &ldquo;Share of rating&rdquo; is projected-minute share multiplied by career production
        per 36 minutes — these add up exactly to the team rating shown beside each name.
        Tick <em>Out</em> to see the prediction without a player.
      </Typography>
      <Box sx={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
        <Side players={players} side="home" color={colors.home}
              teamName={matchup.home.full_name} onToggleOut={onToggleOut}
              forcedOut={forcedOut.home} />
        <Side players={players} side="away" color={colors.away}
              teamName={matchup.away.full_name} onToggleOut={onToggleOut}
              forcedOut={forcedOut.away} />
      </Box>
    </Box>
  );
}
