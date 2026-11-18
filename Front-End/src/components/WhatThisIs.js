import React from 'react';
import { Alert, AlertTitle, Box, Link, Typography } from '@mui/material';

/**
 * What the product is, what it is not, and where to get help.
 *
 * WHY THIS IS AT THE TOP AND NOT IN A FOOTER
 *
 * The caveat used to be caption text under the tables, inside the block that
 * only renders once a prediction exists. So it was absent on the landing
 * screen, absent while the first request was in flight, absent on every error,
 * and below the fold the rest of the time. The reader who most needs the
 * sentence is the one who has not seen a number yet, and they never saw it.
 *
 * It is also the only place the product acknowledges what it is in effect. The
 * output is a win probability on a real game, with a confidence word and a
 * per-player what-if toggle. Whatever the intent, that is a thing people bet
 * with, and the honest response is to say plainly that it has no edge over a
 * market and to point somewhere useful, rather than to print five words of
 * small type and look away.
 *
 * The helpline is the National Council on Problem Gambling's, checked against
 * ncpgambling.org on 2026-11-18. It is a US service, which is said out loud
 * rather than implied. NCPG changed the number it publishes during 2025, so if
 * this block is ever more than a year old, check it again before trusting it.
 */
// role="note", not MUI's default role="alert". This block is on screen from the
// first paint and never changes, and an alert is an assertive live region: left
// as MUI ships it, every page load would interrupt a screen reader to read a
// paragraph that is not news.
export default function WhatThisIs() {
  return (
    <Alert severity="info" icon={false} role="note" sx={{ mb: 3 }}>
      <AlertTitle sx={{ fontWeight: 700 }}>What this is</AlertTitle>
      {/* The no-injury-news claim is NOT repeated here. It is made on the
          verdict card, in bold, immediately under the percentages it
          qualifies, which is the place a reader can act on it. It was being
          made four times across the product, and a caveat made four times is
          a caveat a reader has learned to skip. This block keeps the harder
          job: saying what the product is. */}
      <Typography variant="body2">
        A statistical estimate of who wins a basketball game, with the reasoning and the
        limits shown. It is not a forecast of what will happen. It has never been scored
        against a betting line, and even its strongest calls lose often. Nothing here is
        betting advice.
      </Typography>
      <Box sx={{ mt: 1 }}>
        <Typography variant="body2">
          If gambling is harming you or someone close to you, the National Council on Problem
          Gambling runs a free helpline in the United States on 1-800-MY-RESET
          (1-800-697-3738), with online chat and help by state at{' '}
          <Link href="https://ncpgambling.org/help-treatment/" target="_blank"
                rel="noopener noreferrer">
            ncpgambling.org
          </Link>
          .
        </Typography>
      </Box>
    </Alert>
  );
}
