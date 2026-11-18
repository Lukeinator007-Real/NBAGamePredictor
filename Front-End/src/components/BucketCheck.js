import React, { useState } from 'react';
import { Box, Button, Collapse, Typography } from '@mui/material';
import { bucketFor, readCoverage } from '../lib/coverage';
import { readExtrapolation, readVerdict } from '../lib/predictionFields';

const whole = (v) => `${Math.round(v * 100)}%`;
const count = (n) => n.toLocaleString();

/**
 * What happened last time the model said something like this.
 *
 * This is the closest thing to an interval that this build will put next to the
 * headline, and it is deliberately not one. The bundle's own coverage artifact
 * measured whether a 95 percent band could be drawn around the probability and
 * concluded it could not be drawn honestly, so what ships instead is the
 * descriptive statement it nominates: the share of past games in this range
 * that went the home team's way, and how far the individual seasons spread
 * around it.
 *
 * The wording is doing real work. "Of the games it put in this range" is a
 * statement about a group of past games, not about this one, and the second
 * sentence says the model is not promising this game lands anywhere in
 * particular. Without that framing the number reads as a corrected probability,
 * which is exactly the misreading the artifact's authors refused to ship a band
 * for.
 *
 * It renders nothing at all when the service has no coverage artifact, when the
 * probability falls outside every bucket, or when the prediction is an
 * extrapolation, because in that last case the model is outside the range these
 * buckets were measured over and a historical hit rate says nothing about it.
 */
export default function BucketCheck({ prediction, coveragePayload }) {
  // The second paragraph is the careful one, and it was the fifth consecutive
  // block of body text on a card readers had started skimming. Behind a
  // disclosure it is still one keystroke away and it no longer costs the
  // staleness line its last reader. `aria-expanded` is correct here, unlike on
  // the two chart toggles: this label does not flip and the content really is
  // revealed rather than replaced.
  const [open, setOpen] = useState(false);
  if (!prediction) return null;
  const coverage = readCoverage(coveragePayload);
  if (!coverage) return null;
  if (readExtrapolation(prediction).extrapolated) return null;

  const v = readVerdict(prediction);
  const bucket = bucketFor(coverage, v.pHome);
  if (!bucket) return null;

  const spread = bucket.seasonMin != null && bucket.seasonMax != null && bucket.seasons
    ? ` Season by season, the ${bucket.seasons} seasons in that set ran from `
      + `${whole(bucket.seasonMin)} to ${whole(bucket.seasonMax)}.`
    : '';

  return (
    <Box sx={{ mt: 1.5 }}>
      <Typography variant="body2">
        <Box component="span" sx={{ fontWeight: 600 }}>
          What happened when it said something like this:
        </Box>
        {' '}of the {count(bucket.n)} past games this model put between {whole(bucket.low)} and{' '}
        {whole(bucket.high)}, the home team won {whole(bucket.observed)} of them.{spread}
      </Typography>
      <Button size="small" variant="text" sx={{ mt: 0.25, px: 0.5 }}
              aria-expanded={open} onClick={() => setOpen((on) => !on)}>
        What this count is, and is not
      </Button>
      <Collapse in={open}>
        <Typography variant="body2" sx={{ color: 'text.secondary' }}>
          That is a count over games that have already been played and that the model was kept
          away from while it was trained. It is not a range for tonight: this game is one
          result, and one result is either a win or a loss.
        </Typography>
      </Collapse>
    </Box>
  );
}
