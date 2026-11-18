import React from 'react';
import { Box, Chip, Divider, List, ListItem, ListItemText, Typography } from '@mui/material';
import Explain from './Explain';
import ReliabilityCurve from './ReliabilityCurve';
import TrackRecordPanel from './TrackRecordPanel';
import { readExtrapolation } from '../lib/predictionFields';
import { readReliabilityRows, reliabilityHighlights, THIN_BIN } from '../lib/reliability';
import { readTrackRecord } from '../lib/trackRecord';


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
 *
 * Two blocks here need data the prediction response does not carry: the
 * calibration curve, which only GET /api/model returns, and the backtest
 * record, which the backend added while this was being written. Both arrive as
 * `payloads`, fetched once by the app rather than once per panel, both are read
 * defensively, and both render nothing when the data is not there, so this
 * panel works against the service exactly as it is today.
 */
export default function ModelHonestyPanel({ prediction, payloads }) {
  if (!prediction) return null;
  const { meta, limitations } = prediction;
  const m = meta || {};
  const h = m.holdout || {};
  const trained = m.train_window || {};
  const x = readExtrapolation(prediction);

  // The prediction payload is checked first in both cases, so that if either
  // block is ever folded into /api/predict this panel picks it up without a
  // change here.
  const sources = [prediction].concat(payloads || []);
  const curveSource = sources.find((p) => readReliabilityRows(p).length > 0) || null;
  const recordSource = sources.find((p) => readTrackRecord(p)) || null;

  // The ECE is an average, and an average hides the thing a reader needs: how
  // far off the model has been in one particular range. When the bins are
  // available, the note beside the number says what the worst of them was.
  const worst = curveSource ? reliabilityHighlights(readReliabilityRows(curveSource)).worst : null;
  const eceNote = worst
    ? `average gap. In its worst range it was off by ${Math.abs(worst.gap * 100).toFixed(1)} points`
    : 'ECE, lower is better';

  const stat = (label, value, note, term) => (
    <Box sx={{ minWidth: 132, mb: 1.5 }}>
      <Typography variant="overline" component="p"
                  sx={{ color: 'text.secondary', lineHeight: 1 }}>
        {term ? <Explain term={term}>{label}</Explain> : label}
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
        saw during training or tuning, scored once. Any word below with a dotted underline can be
        clicked, or reached with the Tab key, for what it means in plain language.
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
          h.always_home != null ? `always-home: ${(h.always_home * 100).toFixed(1)}%` : null,
          'accuracy')}
        {stat('Log loss', h.log_loss != null ? h.log_loss.toFixed(4) : 'not reported',
          'lower is better', 'logloss')}
        {stat('Brier', h.brier != null ? h.brier.toFixed(4) : 'not reported',
          'lower is better', 'brier')}
        {stat('Calibration gap', h.ece != null ? h.ece.toFixed(4) : 'not reported',
          eceNote, 'ece')}
        {stat('AUC', h.auc != null ? h.auc.toFixed(4) : 'not reported',
          'ranking quality', 'auc')}
      </Box>

      {/* This block used to say that professional betting markets land in the
          high 60s and that the model sits in a realistic band. Set beside the
          accuracy figure above it, that invites one inference: this is nearly
          as good as the book, so it can be bet with. The number was also
          unsourced, and the project's own build spec recorded that it could not
          be verified because there is no odds data anywhere in the repository.
          The comparison that CAN be backed is the always-home baseline, which
          is measured on the same games, so that is the only one left here. */}
      <Typography variant="body2" sx={{ mt: 1, mb: 2 }}>
        For scale: simply always picking the home team gets about{' '}
        {h.always_home != null ? `${(h.always_home * 100).toFixed(1)}%` : '55%'}. This model
        has never been scored against a betting line, because this project has no odds data
        of any kind. Straight-up accuracy is also not what decides whether a bet wins: a
        price already carries the book&apos;s margin, and beating it needs same-day injury
        and rest news that exists nowhere in this dataset. Do not read the figure above as an
        edge over a market, and treat any similar project claiming much more as broken rather
        than brilliant.
      </Typography>

      {curveSource && (
        <>
          <Divider sx={{ my: 2 }} />
          <ReliabilityCurve payload={curveSource} />
          <Typography variant="body2" sx={{ mt: 1, color: 'text.secondary' }}>
            A group holding fewer than {THIN_BIN.toLocaleString()} games is marked as thin,
            because a handful of results can move it a long way. These are the same{' '}
            <Explain term="holdout">holdout</Explain> games as the numbers above.
          </Typography>
        </>
      )}

      {recordSource && (
        <>
          <Divider sx={{ my: 2 }} />
          <TrackRecordPanel payload={recordSource} />
        </>
      )}

      <Divider sx={{ my: 2 }} />
      <Typography variant="subtitle2" component="h3" gutterBottom>
        What the model does not know
      </Typography>
      <List dense disablePadding>
        {/* Keyed by position: the text is a whole sentence from the server, so
            two identical limitations would collide, and a long string is a poor
            key for a static list that never reorders. */}
        {(limitations || []).map((l, i) => (
          <ListItem key={`limitation-${i}`} sx={{ pl: 0, alignItems: 'flex-start' }}>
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
