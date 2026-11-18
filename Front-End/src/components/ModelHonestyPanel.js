import React from 'react';
import { Box, Chip, Divider, List, ListItem, ListItemText, Typography } from '@mui/material';

/**
 * What the model is, how well it actually does, and what it cannot see.
 *
 * This panel is not a disclaimer bolted on at the end. A probability UI that
 * does not show its own calibration and its own blind spots is inviting the
 * reader to trust it more than the evidence supports.
 */
export default function ModelHonestyPanel({ prediction }) {
  if (!prediction) return null;
  const { meta, limitations } = prediction;
  const h = meta.holdout || {};
  const stat = (label, value, note) => (
    <Box sx={{ minWidth: 132, mb: 1.5 }}>
      <Typography variant="overline" sx={{ color: 'text.secondary', lineHeight: 1 }}>{label}</Typography>
      <Typography variant="h6" sx={{ lineHeight: 1.2 }}>{value}</Typography>
      {note && <Typography variant="caption" sx={{ color: 'text.secondary' }}>{note}</Typography>}
    </Box>
  );

  return (
    <Box>
      <Typography variant="h6" gutterBottom>How good is this model?</Typography>
      <Typography variant="body2" sx={{ color: 'text.secondary', mb: 2 }}>
        Measured on {h.n ? h.n.toLocaleString() : 'not reported'} games from seasons the model never
        saw during training or tuning, scored once.
      </Typography>

      <Box sx={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
        {stat('Accuracy', h.accuracy != null ? `${(h.accuracy * 100).toFixed(1)}%` : 'not reported',
          h.always_home != null ? `always-home: ${(h.always_home * 100).toFixed(1)}%` : null)}
        {stat('Log loss', h.log_loss != null ? h.log_loss.toFixed(4) : 'not reported', 'lower is better')}
        {stat('Brier', h.brier != null ? h.brier.toFixed(4) : 'not reported', 'lower is better')}
        {stat('Calibration err', h.ece != null ? h.ece.toFixed(4) : 'not reported', 'ECE, lower is better')}
        {stat('AUC', h.auc != null ? h.auc.toFixed(4) : 'not reported', 'ranking quality')}
      </Box>

      <Typography variant="body2" sx={{ mt: 1, mb: 2 }}>
        For scale: simply always picking the home team gets about{' '}
        {h.always_home != null ? `${(h.always_home * 100).toFixed(1)}%` : '55%'}, and
        professional betting markets land in the high 60s. This model is in a realistic
        band, so treat anything claiming much more as broken rather than brilliant.
      </Typography>

      <Divider sx={{ my: 2 }} />
      <Typography variant="subtitle2" gutterBottom>What the model does not know</Typography>
      <List dense disablePadding>
        {(limitations || []).map((l) => (
          <ListItem key={l} sx={{ pl: 0, alignItems: 'flex-start' }}>
            <ListItemText primaryTypographyProps={{ variant: 'body2', color: 'text.secondary' }}
                          primary={l} />
          </ListItem>
        ))}
      </List>

      <Box sx={{ mt: 2, display: 'flex', gap: 1, flexWrap: 'wrap' }}>
        <Chip size="small" variant="outlined" label={`build ${meta.build_id}`} />
        <Chip size="small" variant="outlined" label={meta.model} />
        <Chip size="small" variant="outlined" label={`${meta.feature_count} features`} />
        <Chip size="small" variant="outlined"
              label={`trained ${meta.train_window.from_season}-${meta.train_window.to_season}`} />
        <Chip size="small" variant="outlined" label={`state as of ${String(meta.state_as_of).slice(0, 10)}`} />
      </Box>
    </Box>
  );
}
