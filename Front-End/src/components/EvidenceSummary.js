import React from 'react';
import { Box, Button, Typography } from '@mui/material';
import { readReliabilityRows, reliabilityHighlights } from '../lib/reliability';
import { readTrackRecord } from '../lib/trackRecord';

/**
 * The two pieces of evidence that make this a model rather than a number
 * generator, in two lines, on the card the reader is already looking at.
 *
 * WHY THIS EXISTS. The calibration plot with its per-bucket counts, the
 * confidence bars, the strength-label table and the "games it got most wrong"
 * table are the most convincing material in the project, and they could not be
 * reached without first choosing two teams and then opening a third tab. The
 * claim "when it said 60 percent it happened about 60 percent of the time, and
 * here are the games it got most wrong" is the difference between a measured
 * model and a confident-looking number, and a visitor had to go looking for it.
 *
 * EVERY FIGURE IS DERIVED FROM THE RESPONSE. Not one number below is a literal
 * in this file. The whole point of the summary is that it is the same evidence
 * the panel shows, so a figure typed here would be a figure nothing checks: the
 * API contract tests and `Back-End/tests/test_docs_truth.py` hold the served
 * values, and they can only hold what the page reads rather than what it
 * states. It is also why this renders NOTHING rather than something vague when
 * a build serves no reliability table and no record.
 *
 * The link goes to the panel that owns the detail rather than duplicating it.
 * Two copies of the calibration story is how the two drift apart.
 */

/** Whole points of probability, as a reader reads a gap. */
function points(fraction) {
  return (Math.abs(fraction) * 100).toFixed(1);
}

/** A percentage of a fraction, to the nearest whole point. */
function whole(fraction) {
  return `${Math.round(fraction * 100)}%`;
}

/** The miss with the largest distance between what was said and what happened. */
function worstMiss(misses) {
  return (misses || []).reduce((best, m) => {
    const err = Math.abs(m.predicted - (m.homeWon ? 1 : 0));
    if (best == null || err > best.err) return { ...m, err };
    return best;
  }, null);
}

export default function EvidenceSummary({ prediction, payloads, onShowDetail }) {
  if (!prediction) return null;

  // The prediction payload is searched first in both cases, exactly as
  // ModelHonestyPanel does, so a build that ever folds either block into
  // /api/predict is picked up here without a change.
  const sources = [prediction].concat(payloads || []);
  const rows = sources.map(readReliabilityRows).find((r) => r.length > 0) || [];
  const record = sources.map(readTrackRecord).find(Boolean) || null;

  const highlights = reliabilityHighlights(rows);
  const ece = prediction.meta && prediction.meta.holdout
    ? prediction.meta.holdout.ece : null;
  const hasCalibration = highlights.total > 0 && highlights.worst != null;

  const misses = record ? record.misses : [];
  const worst = worstMiss(misses);
  const hasMisses = worst != null && worst.predicted != null;

  if (!hasCalibration && !hasMisses) return null;

  return (
    <Box sx={{ mt: 1.5 }}>
      {hasCalibration && (
        <Typography variant="body2">
          <Box component="span" sx={{ fontWeight: 600 }}>Was it calibrated?</Box>
          {' '}Over {highlights.total.toLocaleString()} scored games
          {typeof ece === 'number' && Number.isFinite(ece)
            ? `, what it said and what happened differed by ${points(ece)} points on average`
            : ''}
          , and in the range where it was furthest out it was off by{' '}
          {points(highlights.worst.gap)} points
          {highlights.worst.n ? ` over ${highlights.worst.n.toLocaleString()} games` : ''}.
        </Typography>
      )}
      {hasMisses && (
        <Typography variant="body2" sx={{ mt: 0.5 }}>
          <Box component="span" sx={{ fontWeight: 600 }}>Where it was most wrong:</Box>
          {' '}the {misses.length} worst calls are listed by name
          {worst.home && worst.away ? `, led by ${worst.away} at ${worst.home}` : ''}
          {worst.date ? ` on ${worst.date}` : ''}, where it gave the home team{' '}
          {whole(worst.predicted)} and the home team {worst.homeWon ? 'won' : 'lost'}.
        </Typography>
      )}
      {onShowDetail && (
        <Button size="small" variant="text" sx={{ mt: 0.25, px: 0.5 }} onClick={onShowDetail}>
          See the calibration plot and both tables
        </Button>
      )}
    </Box>
  );
}
