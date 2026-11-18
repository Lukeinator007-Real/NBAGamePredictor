import React from 'react';
import {
  Alert, AlertTitle, Box, Table, TableBody, TableCell, TableHead, TableRow, Typography,
} from '@mui/material';
import Explain from './Explain';
import { readTrackRecord } from '../lib/trackRecord';
import { formatDay } from '../lib/predictionFields';

/** Below this many games a tier's hit rate is mostly luck, and the panel says so. */
const THIN_TIER = 60;

const pctOne = (v) => `${(v * 100).toFixed(1)}%`;
const count = (n) => n.toLocaleString();

/**
 * A payload date rendered as a day, falling back to whatever string was sent.
 *
 * A bare `2025-12-07` is defined to parse as UTC midnight, which in any
 * timezone behind UTC prints as the 6th: the backtest's own end date, off by
 * one, in the sentence that exists to tell the reader the record has stopped.
 * Anchoring a date-only value at local midday makes it immune to that, and a
 * value that already carries a time is left exactly as the rest of the app
 * reads it.
 */
function day(value) {
  if (!value) return null;
  const raw = String(value).trim();
  const dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(raw);
  return formatDay(dateOnly ? `${raw} 12:00:00` : raw) || raw.slice(0, 10);
}

/**
 * How the model has actually done on games it never trained on.
 *
 * The honesty problem this panel has to solve is in its own title. A table of
 * realized accuracy by confidence tier reads, to anyone who has seen a
 * gambling product, as "here is our live record". It is not that. It is a
 * replay: finished games the model never learned from, scored after the fact,
 * ending on a fixed date with no new results arriving. Every one of those
 * qualifiers changes what a reader should do with the numbers, so they are
 * stated at the top in plain words rather than left to a footnote, and the
 * heading says backtest rather than record.
 *
 * The tier table is the part people came for: it answers "when it says Strong,
 * how often is it right" with a count rather than an adjective. A tier with
 * too few games behind it is labelled as such, because a 4 and 1 tier is not
 * an 80 percent tier.
 *
 * A bundle rebuilt from aggregates cannot produce that table, or the list of
 * biggest misses, and says so in a `reason` of its own. Where that is the
 * case the section still renders, with the heading and the artifact's reason
 * in place of the table. Rendering nothing was worse than rendering bad
 * numbers: it left the panel silently missing the one answer it exists to
 * give, with nothing on screen to say the answer had been withheld.
 *
 * Every field is read through lib/trackRecord.js, which accepts the plausible
 * spellings and returns null when the record is absent. The whole panel then
 * does not render, which is the correct behaviour while the backend half of
 * this feature is still being written.
 */
export default function TrackRecordPanel({ payload }) {
  const record = readTrackRecord(payload);
  if (!record) return null;

  const from = day(record.from);
  const to = day(record.to);
  const window = from && to ? `${from} to ${to}` : (to || from);
  const live = record.live === true;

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
      <Typography variant="subtitle2" component="h3" gutterBottom>
        {live ? 'Record of predictions made before tipoff' : 'Backtest record'}
      </Typography>

      <Alert severity="info" icon={false} sx={{ mb: 2 }}>
        <AlertTitle sx={{ fontWeight: 700 }}>
          {live
            ? 'These predictions were published before the games were played'
            : 'This is a backtest, not a live record'}
        </AlertTitle>
        <Typography variant="body2">
          {live
            ? 'Each of these was recorded before tipoff and scored afterwards against the '
              + 'result.'
            : 'The model was run over games that had already finished and that were kept out '
              + 'of its training, then scored against what actually happened. Nothing here was '
              + 'published before tipoff and nobody waited to find out, so this shows what the '
              + 'model would have said, not what it did say.'}
          {' '}
          {to
            ? `The data stops on ${to}, so this record does not grow: no new results are `
              + 'arriving.'
            : 'The data stops on a fixed date, so this record does not grow: no new results '
              + 'are arriving.'}
          {' '}A backtest is still worth reading, because the games in it were genuinely
          unseen. It is not evidence about how the model does on tonight.
        </Typography>
      </Alert>

      {window && (
        <Typography variant="body2" sx={{ color: 'text.secondary', mb: 1 }}>
          Games covered: {window}.
        </Typography>
      )}

      <Box sx={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
        {record.n != null && stat('Games', count(record.n))}
        {record.accuracy != null && stat(
          'Accuracy', pctOne(record.accuracy),
          record.alwaysHome != null
            ? `always-home: ${pctOne(record.alwaysHome)}`
            : null,
          'accuracy',
        )}
        {record.logLoss != null && stat(
          'Log loss', record.logLoss.toFixed(4), 'lower is better', 'logloss',
        )}
        {record.brier != null && stat(
          'Brier', record.brier.toFixed(4), 'lower is better', 'brier',
        )}
        {record.ece != null && stat(
          'Calibration gap', record.ece.toFixed(4), 'lower is better', 'ece',
        )}
      </Box>

      {record.tiers.length > 0 && (
        <Box sx={{ mt: 1 }}>
          <Typography variant="subtitle2" component="h4" gutterBottom>
            When it said this, how often was it right?
          </Typography>
          <Typography variant="body2" sx={{ color: 'text.secondary', mb: 1 }}>
            The strength label on a prediction is a claim about how often that kind of
            prediction comes in. These are the counts behind each label over the games above,
            so you can check the claim rather than take the word for it.
          </Typography>
          <Table size="small" aria-label="Accuracy by strength label">
            <TableHead>
              <TableRow>
                <TableCell>It said</TableCell>
                <TableCell align="right">Games</TableCell>
                <TableCell align="right">Right</TableCell>
                <TableCell align="right">How often</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {record.tiers.map((t) => (
                <TableRow key={t.label}>
                  <TableCell component="th" scope="row">{t.label}</TableCell>
                  <TableCell align="right" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                    {count(t.n)}
                  </TableCell>
                  <TableCell align="right" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                    {count(t.correct)}
                  </TableCell>
                  <TableCell align="right" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                    {pctOne(t.accuracy)}
                    {t.n < THIN_TIER ? ' (too few games to read much into)' : ''}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <Typography variant="body2" sx={{ mt: 1, color: 'text.secondary' }}>
            Even the strongest label loses often. A label that was right 7 times in 10 was also
            wrong 3 times in 10, and those three are not spread out politely.
          </Typography>
        </Box>
      )}

      {record.tiers.length === 0 && record.tiersReason && (
        <Box sx={{ mt: 1 }}>
          <Typography variant="subtitle2" component="h4" gutterBottom>
            When it said this, how often was it right?
          </Typography>
          <Alert severity="warning" icon={false}>
            <AlertTitle sx={{ fontWeight: 700 }}>
              This build cannot answer that question
            </AlertTitle>
            <Typography variant="body2">
              The strength label on a prediction is a claim about how often that kind of
              prediction comes in, and the table that would let you check the claim is not
              in the shipped bundle. The record says why in its own words:
            </Typography>
            <Typography variant="body2" sx={{ mt: 1 }}>
              {record.tiersReason}
            </Typography>
          </Alert>
        </Box>
      )}

      {record.misses.length > 0 && (
        <Box sx={{ mt: 2 }}>
          <Typography variant="subtitle2" component="h4" gutterBottom>
            The games it got most wrong
          </Typography>
          <Typography variant="body2" sx={{ color: 'text.secondary', mb: 1 }}>
            The point of showing these is that a model this confident and this wrong, this
            often, is normal. Any model that never appears on a list like this is hiding one.
          </Typography>
          <Table size="small" aria-label="Biggest misses in the backtest">
            <TableHead>
              <TableRow>
                <TableCell>Date</TableCell>
                <TableCell>Game</TableCell>
                <TableCell align="right">It said</TableCell>
                <TableCell>What happened</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {record.misses.map((m, i) => {
                const game = m.home && m.away ? `${m.away} at ${m.home}` : 'not reported';
                const said = m.home
                  ? `${m.home} ${pctOne(m.predicted)}`
                  : `home ${pctOne(m.predicted)}`;
                const result = m.homeWon
                  ? `${m.home || 'the home team'} won`
                  : `${m.away || 'the away team'} won`;
                return (
                  <TableRow key={`${m.date || 'x'}-${game}-${i}`}>
                    <TableCell component="th" scope="row">{day(m.date) || 'not reported'}</TableCell>
                    <TableCell>{game}</TableCell>
                    <TableCell align="right" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                      {said}
                    </TableCell>
                    <TableCell>{result}</TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </Box>
      )}

      {record.misses.length === 0 && record.missesReason && (
        <Box sx={{ mt: 2 }}>
          <Typography variant="subtitle2" component="h4" gutterBottom>
            The games it got most wrong
          </Typography>
          <Alert severity="warning" icon={false}>
            <AlertTitle sx={{ fontWeight: 700 }}>
              This build does not carry the list
            </AlertTitle>
            <Typography variant="body2">
              A model this confident and this wrong, this often, is normal, and the list is
              here so you can see it rather than take the word for it. It is not in the
              shipped bundle. The record says why in its own words:
            </Typography>
            <Typography variant="body2" sx={{ mt: 1 }}>
              {record.missesReason}
            </Typography>
          </Alert>
        </Box>
      )}

      {record.note && (
        <Typography variant="body2" sx={{ mt: 1.5, color: 'text.secondary' }}>
          {record.note}
        </Typography>
      )}
    </Box>
  );
}
