import React from 'react';
import { Box, Chip, Divider, List, ListItem, ListItemText, Typography } from '@mui/material';
import { readExtrapolation } from '../lib/predictionFields';

/**
 * What the model is, how well it actually does, and what it cannot see.
 *
 * This panel is not a disclaimer bolted on at the end. A probability UI that
 * does not show its own calibration and its own blind spots is inviting the
 * reader to trust it more than the evidence supports.
 *
 * Two structural notes. The headings are levelled explicitly: MUI maps
 * `variant="h6"` to an `<h6>` element and `variant="subtitle2"` to one as well,
 * so the defaults put a level-6 heading straight under the page's `<h1>` and
 * rendered every holdout statistic as a heading. And every field is read
 * defensively, including `train_window`, which used to be dereferenced two
 * levels deep immediately after a block that null-guards each metric one by
 * one: a payload without it white-screened the app.
 */
export default function ModelHonestyPanel({ prediction }) {
  if (!prediction) return null;
  const { meta, limitations } = prediction;
  const m = meta || {};
  const h = m.holdout || {};
  const trained = m.train_window || {};
  const x = readExtrapolation(prediction);
  const stat = (label, value, note) => (
    <Box sx={{ minWidth: 132, mb: 1.5 }}>
      <Typography variant="overline" component="p"
                  sx={{ color: 'text.secondary', lineHeight: 1 }}>
        {label}
      </Typography>
      <Typography variant="h6" component="p"
                  sx={{ lineHeight: 1.2, fontVariantNumeric: 'tabular-nums' }}>
        {value}
      </Typography>
      {note && <Typography variant="caption" sx={{ color: 'text.secondary' }}>{note}</Typography>}
    </Box>
  );

  return (
    <Box>
      <Typography variant="h6" component="h2" gutterBottom>How good is this model?</Typography>
      <Typography variant="body2" sx={{ color: 'text.secondary', mb: 2 }}>
        Measured on {h.n ? h.n.toLocaleString() : 'not reported'} games from seasons the model never
        saw during training or tuning, scored once.
      </Typography>

      {x.extrapolated && (
        <Typography variant="body2" sx={{ mb: 2, fontWeight: 600 }}>
          None of these figures describe the prediction currently on screen. That one is an
          extrapolation: the inputs sit outside the range these numbers were measured over, so
          its error could be anything.
        </Typography>
      )}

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
      <Typography variant="subtitle2" component="h3" gutterBottom>
        What the model does not know
      </Typography>
      <List dense disablePadding>
        {(limitations || []).map((l) => (
          <ListItem key={l} sx={{ pl: 0, alignItems: 'flex-start' }}>
            <ListItemText primaryTypographyProps={{ variant: 'body2', color: 'text.secondary' }}
                          primary={l} />
          </ListItem>
        ))}
      </List>

      <Box sx={{ mt: 2, display: 'flex', gap: 1, flexWrap: 'wrap' }}>
        {m.build_id && <Chip size="small" variant="outlined" label={`build ${m.build_id}`} />}
        {m.model && <Chip size="small" variant="outlined" label={m.model} />}
        {m.feature_count != null && (
          <Chip size="small" variant="outlined" label={`${m.feature_count} features`} />
        )}
        {trained.from_season != null && trained.to_season != null && (
          <Chip size="small" variant="outlined"
                label={`trained ${trained.from_season}-${trained.to_season}`} />
        )}
        {m.state_as_of && (
          <Chip size="small" variant="outlined"
                label={`state as of ${String(m.state_as_of).slice(0, 10)}`} />
        )}
      </Box>
    </Box>
  );
}
