import React from 'react';
import { Box, Chip, Typography } from '@mui/material';
import { textOn, INK, PAPER } from '../lib/teamColors';
import {
  readVerdict, formatDay, daysSince, STALE_AFTER_DAYS,
} from '../lib/predictionFields';

/**
 * The verdict. Deliberately does NOT crown a winner.
 *
 * Both probabilities are shown at equal visual weight. The two signals under
 * them are kept apart on purpose:
 *  - a word plus the favoured team, derived from the favoured side's own
 *    probability, so the label can never contradict the number above it
 *  - the distance from the always-home baseline, as a plain number with no
 *    adjective, because that is a different quantity
 * The old single chip mixed the two and called a 58-42 split a coin flip.
 */
export default function ProbabilitySplitBar({ prediction, colors }) {
  if (!prediction) return null;
  const { matchup, meta } = prediction;
  const v = readVerdict(prediction);
  const pHome = v.pHome == null ? 0.5 : v.pHome;
  const pAway = v.pAway == null ? 1 - pHome : v.pAway;
  const pct = (x) => `${(x * 100).toFixed(1)}%`;
  const base = v.baseline;
  const homeCode = String((matchup.home && matchup.home.code) || '').toUpperCase();
  const awayCode = String((matchup.away && matchup.away.code) || '').toUpperCase();

  const gameDay = formatDay(matchup.game_date);
  const stateDay = formatDay(meta && meta.state_as_of);
  const age = daysSince(meta && meta.state_as_of);
  const stale = age != null && age > STALE_AFTER_DAYS;

  const label = [
    'Win probability bar.',
    `Home, ${matchup.home.full_name}, ${(pHome * 100).toFixed(1)} percent.`,
    `Away, ${matchup.away.full_name}, ${(pAway * 100).toFixed(1)} percent.`,
    base != null ? `Home-court baseline ${(base * 100).toFixed(1)} percent.` : '',
  ].filter(Boolean).join(' ');

  return (
    <Box sx={{ width: '100%' }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', mb: 1 }}>
        <Box>
          <Typography variant="overline" sx={{ color: 'text.secondary' }}>Home</Typography>
          <Typography variant="h6" component="p" sx={{ lineHeight: 1.1 }}>
            {matchup.home.full_name}
          </Typography>
          <Typography variant="h4" component="p" sx={{ fontWeight: 700 }}>{pct(pHome)}</Typography>
        </Box>
        <Box sx={{ textAlign: 'right' }}>
          <Typography variant="overline" sx={{ color: 'text.secondary' }}>Away</Typography>
          <Typography variant="h6" component="p" sx={{ lineHeight: 1.1 }}>
            {matchup.away.full_name}
          </Typography>
          <Typography variant="h4" component="p" sx={{ fontWeight: 700 }}>{pct(pAway)}</Typography>
        </Box>
      </Box>

      {/* The date belongs here, next to the number it applies to. */}
      {(gameDay || stateDay) && (
        <Typography
          variant="body2"
          sx={{ mb: 1.5, color: stale ? 'warning.dark' : 'text.secondary',
                fontWeight: stale ? 600 : 400 }}
        >
          {gameDay && `Prediction for ${gameDay}. `}
          {stateDay && (stale
            ? `Team and roster data is from ${stateDay}, ${age} days ago. Trades, injuries and current form since then are not included.`
            : `Team and roster data through ${stateDay}.`)}
        </Typography>
      )}

      <Box sx={{ position: 'relative' }}>
        <svg width="100%" height="44" role="img" aria-label={label}>
          <rect x="0" y="8" width="100%" height="24" rx="4" fill={colors.away} />
          <rect x="0" y="8" width={`${pHome * 100}%`} height="24" rx="4" fill={colors.home} />
          {/* Where "always pick the home team" would sit on this same axis. */}
          {base != null && (
            <>
              <line x1={`${base * 100}%`} y1="2" x2={`${base * 100}%`} y2="38"
                    stroke={INK} strokeWidth="2" strokeDasharray="3 2" />
              <text x={`${base * 100}%`} y="43" fontSize="0.7em" textAnchor="middle" fill="#4B5563">
                home-court baseline {(base * 100).toFixed(1)}%
              </text>
            </>
          )}
          {/* Both codes are drawn, so colour is never the only channel. The
              stroke keeps the text legible on the few brand fills where
              neither black nor white reaches 4.5:1 on its own. */}
          {homeCode && (
            <text x="8" y="25" fontSize="0.78em" fontWeight="700" fill={textOn(colors.home)}
                  stroke={textOn(colors.home) === INK ? PAPER : INK} strokeWidth="2.5"
                  paintOrder="stroke">
              {homeCode}
            </text>
          )}
          {awayCode && (
            <text x="99%" y="25" fontSize="0.78em" fontWeight="700" textAnchor="end"
                  fill={textOn(colors.away)}
                  stroke={textOn(colors.away) === INK ? PAPER : INK} strokeWidth="2.5"
                  paintOrder="stroke">
              {awayCode}
            </text>
          )}
        </svg>
      </Box>

      <Box sx={{ display: 'flex', gap: 1, alignItems: 'center', mt: 2, flexWrap: 'wrap' }}>
        <Chip size="small" variant="outlined" color={v.tossUp ? 'default' : 'primary'}
              label={v.favouredName ? `${v.word}: ${v.favouredName}` : v.word} />
        {v.baselineGap != null && (
          <Chip size="small" variant="outlined"
                label={`${(v.baselineGap * 100).toFixed(1)} points from the home-court baseline`} />
        )}
      </Box>

      <Typography variant="body2" sx={{ mt: 1, color: 'text.secondary' }}>
        {prediction.probability && prediction.probability.frequency_phrase}
      </Typography>

      {/* Text equivalent of the chart, visible to everyone rather than hidden
          in an aria-label where nobody notices it drifting out of date. */}
      {base != null && (
        <Typography variant="body2" sx={{ mt: 0.5, color: 'text.secondary' }}>
          Always picking the home team wins {(base * 100).toFixed(1)}% of the time, marked by the
          dashed line on the bar.
        </Typography>
      )}

      {v.tossUp && (
        <Typography variant="body2" sx={{ mt: 1, fontWeight: 600, color: 'warning.dark' }}>
          This is close to an even split. The model is barely separating these two.
        </Typography>
      )}
    </Box>
  );
}
