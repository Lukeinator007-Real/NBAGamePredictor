import React from 'react';
import { Box, Chip, Typography } from '@mui/material';
import { textOn } from '../lib/teamColors';

const TIER_TEXT = {
  coin_flip: 'Coin flip',
  lean: 'Slight lean',
  clear: 'Clear edge',
  strong: 'Strong edge',
};

/**
 * The verdict. Deliberately does NOT crown a winner.
 *
 * Both probabilities are shown at equal visual weight, and the confidence tier
 * is measured as distance from the ALWAYS-HOME BASE RATE rather than from 50%.
 * A 58% home pick is barely different from just picking the home team every
 * time, and it must not read like a lock. The baseline tick is drawn on the same
 * axis so the reader can see how much of the number is home court.
 */
export default function ProbabilitySplitBar({ prediction, colors }) {
  if (!prediction) return null;
  const { probability, matchup, meta } = prediction;
  const pHome = probability.home;
  const pct = (v) => `${(v * 100).toFixed(1)}%`;
  const base = meta.baseline_always_home;
  const tier = probability.confidence_tier;

  return (
    <Box sx={{ width: '100%' }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', mb: 1 }}>
        <Box>
          <Typography variant="overline" sx={{ color: 'text.secondary' }}>Home</Typography>
          <Typography variant="h6" sx={{ lineHeight: 1.1 }}>{matchup.home.full_name}</Typography>
          <Typography variant="h4" sx={{ fontWeight: 700 }}>{pct(pHome)}</Typography>
        </Box>
        <Box sx={{ textAlign: 'right' }}>
          <Typography variant="overline" sx={{ color: 'text.secondary' }}>Away</Typography>
          <Typography variant="h6" sx={{ lineHeight: 1.1 }}>{matchup.away.full_name}</Typography>
          <Typography variant="h4" sx={{ fontWeight: 700 }}>{pct(probability.away)}</Typography>
        </Box>
      </Box>

      <Box sx={{ position: 'relative', height: 44 }}>
        <svg width="100%" height="44" role="img"
             aria-label={`${matchup.home.full_name} ${pct(pHome)}, ${matchup.away.full_name} ${pct(probability.away)}`}>
          <rect x="0" y="8" width="100%" height="24" rx="4" fill={colors.away} />
          <rect x="0" y="8" width={`${pHome * 100}%`} height="24" rx="4" fill={colors.home} />
          {/* Where "always pick the home team" would sit on this same axis. */}
          <line x1={`${base * 100}%`} y1="2" x2={`${base * 100}%`} y2="38"
                stroke="#111827" strokeWidth="2" strokeDasharray="3 2" />
          <text x={`${base * 100}%`} y="43" fontSize="9" textAnchor="middle" fill="#6B7280">
            home-court baseline {(base * 100).toFixed(1)}%
          </text>
          <text x="8" y="25" fontSize="12" fontWeight="700" fill={textOn(colors.home)}>
            {matchup.home.code.toUpperCase()}
          </text>
        </svg>
      </Box>

      <Box sx={{ display: 'flex', gap: 1, alignItems: 'center', mt: 2, flexWrap: 'wrap' }}>
        <Chip size="small" label={TIER_TEXT[tier] || tier}
              color={tier === 'coin_flip' ? 'default' : 'primary'} variant="outlined" />
        <Typography variant="body2" sx={{ color: 'text.secondary' }}>
          {probability.frequency_phrase}
        </Typography>
      </Box>
      {tier === 'coin_flip' && (
        <Typography variant="body2" sx={{ mt: 1, color: 'warning.main' }}>
          This is essentially a toss-up. The model is barely separating these two.
        </Typography>
      )}
    </Box>
  );
}
