import React from 'react';
import { Box, Chip, Divider, List, ListItem, ListItemText, Typography } from '@mui/material';
import Explain from './Explain';
import ReliabilityCurve from './ReliabilityCurve';
import TrackRecordPanel from './TrackRecordPanel';
import { readExtrapolation } from '../lib/predictionFields';
import { readReliabilityRows, reliabilityHighlights, THIN_BIN } from '../lib/reliability';
import { readTrackRecord } from '../lib/trackRecord';
import {
  accuracyInterval, figureWithSe, methodSentence, readPerSeason, readUncertainty,
  seFor, spreadFor,
} from '../lib/uncertainty';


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
 *
 * TWO CLAIMS THIS PANEL USED TO MAKE AND NO LONGER DOES
 *
 * 1. That the figures came from "seasons the model never saw during training or
 *    tuning". They did not, for the model answering the request. The published
 *    numbers are produced walk-forward, one season at a time by a fit that had
 *    only seen earlier seasons, and then the shipped weights are REFITTED on
 *    every season including those. Ninety lines below this, the same payload
 *    rendered a `trained 2000-2024` chip against a holdout of 2021 to 2024, so
 *    the panel contradicted itself on screen. README.md and START_HERE.md had
 *    the correct sentence; the surface the user reads did not. Review round 2,
 *    finding F1. The server now carries the sentence too, in `limitations`.
 *
 * 2. Four decimals of every headline figure. The standard error on log loss is
 *    about 0.010 season to season, so three of those four digits were noise in
 *    the panel whose purpose is not overstating the model. Every figure is now
 *    printed at the precision its own published interval supports, with that
 *    interval beside it, and the calibration gap is shown as the range the
 *    scored seasons actually spanned rather than as the pooled point, because
 *    pooled 0.0120 against a season mean of 0.0316 are two answers to two
 *    different questions. See `lib/uncertainty.js`.
 */
/** The notes that exist, in order, as one caption. */
function joinNotes(...parts) {
  const kept = parts.filter((p) => typeof p === 'string' && p.length > 0);
  return kept.length > 0 ? kept.join('. ') : null;
}

/** A confidence level as a percentage word, defaulting to the 95 the API sends. */
function pct(level) {
  const l = typeof level === 'number' && Number.isFinite(level) ? level : 0.95;
  return `${(l * 100).toFixed(0)}%`;
}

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

  // The interval behind each printed figure, and the per-season spread. Both
  // are read from the prediction first and then from the fetched payloads, so
  // a build that publishes neither simply loses the captions.
  const unc = sources.map(readUncertainty).find(Boolean) || null;
  const perSeason = sources.map(readPerSeason).find(Boolean) || null;
  const accCi = accuracyInterval(unc);
  const eceSpread = spreadFor(perSeason, 'ece');
  const method = methodSentence(unc);

  // The ECE is an average, and an average hides the thing a reader needs: how
  // far off the model has been in one particular range. When the bins are
  // available, the note beside the number says what the worst of them was.
  const worst = curveSource ? reliabilityHighlights(readReliabilityRows(curveSource)).worst : null;
  const eceNote = worst
    ? `average gap. In its worst range it was off by ${Math.abs(worst.gap * 100).toFixed(1)} points`
    : 'ECE, lower is better';

  // Each figure at the precision its own published interval supports. When the
  // service publishes no interval, figureWithSe falls back to three decimals
  // and returns a null note, so no caption is invented.
  const acc = figureWithSe(h.accuracy, seFor(unc, 'accuracy'), { percent: true });
  const ll = figureWithSe(h.log_loss, seFor(unc, 'log_loss'));
  const br = figureWithSe(h.brier, seFor(unc, 'brier'));
  const au = figureWithSe(h.auc, seFor(unc, 'auc'));
  const ece = figureWithSe(h.ece, seFor(unc, 'ece'));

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
      {/* F1. The first two sentences are the claim this panel exists to make,
          and they have to match README.md:42-45 and the server's own
          `limitations` entry. Scored one season at a time by a fit that had
          only seen earlier seasons, then refitted on everything before
          shipping, so those games are training data for the weights that
          answered this request. Both halves are said, in that order, in plain
          language, and `ModelHonestyPanel.test.js` fails if either drifts. */}
      <Typography variant="body2" sx={{ color: 'text.secondary', mb: 2 }}>
        Measured on {h.n ? h.n.toLocaleString() : 'not reported'} games, one season at a time:
        each of those seasons was predicted by a version of the model that had only seen
        earlier seasons. The version answering you now was then refitted on everything up to{' '}
        {trained.to_season != null ? trained.to_season : 'the latest season'}, so those games
        are inside its training data. Read the figures below as a score for the method,
        measured as it went, and not for this exact fit. Any word with a dotted underline can
        be clicked, or reached with the Tab key, for what it means in plain language.
      </Typography>

      {x.extrapolated && (
        <Typography variant="body2" sx={{ mb: 2, fontWeight: 600 }}>
          None of these figures describe the prediction currently on screen. That one is an
          extrapolation: the inputs sit outside the range these numbers were measured over, so
          its error could be anything.
        </Typography>
      )}

      <Box sx={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
        {stat('Accuracy', acc.text,
          joinNotes(
            // Stated as an interval, not as "right this often": a confidence
            // interval is a statement about the measurement, and the frequency
            // reading of one is the commonest way to overstate it.
            accCi
              ? `${pct(accCi.level)} interval: ${(accCi.lo * 100).toFixed(1)}% `
                + `to ${(accCi.hi * 100).toFixed(1)}%`
              : acc.note,
            h.always_home != null ? `always-home: ${(h.always_home * 100).toFixed(1)}%` : null),
          'accuracy')}
        {stat('Log loss', ll.text, joinNotes(ll.note, 'lower is better'), 'logloss')}
        {stat('Brier', br.text, joinNotes(br.note, 'lower is better'), 'brier')}
        {/* The range, not the point, and labelled. A pooled ECE averages over
            every season at once; a reader of one season faces the per-season
            figure, which on the current bundle is 2.6 times larger. */}
        {stat('Calibration gap',
          eceSpread
            ? `${eceSpread.min.toFixed(3)} to ${eceSpread.max.toFixed(3)}`
            : ece.text,
          joinNotes(
            eceSpread
              ? `per season, over ${eceSpread.nSeasons} scored seasons. `
                + `Averaged over all of them at once it is `
                + `${h.ece != null ? h.ece.toFixed(3) : 'not reported'}`
              : ece.note,
            eceNote),
          'ece')}
        {stat('AUC', au.text, joinNotes(au.note, 'ranking quality'), 'auc')}
      </Box>

      {method && (
        <Typography variant="caption" component="p"
                    sx={{ color: 'text.secondary', mt: 0.5, display: 'block' }}>
          {method}
        </Typography>
      )}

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
