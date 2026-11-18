import React from 'react';
import {
  Alert, AlertTitle, Box, Chip, Typography,
} from '@mui/material';
import {
  INK, HALO_UNDER, HALO_OVER, onFillLabel,
} from '../lib/teamColors';
import {
  readVerdict, readExtrapolation, formatDay, daysSince, STALE_AFTER_DAYS,
} from '../lib/predictionFields';

/**
 * Dark amber, 7.1:1 on white. MUI's `warning.main` is 3.11:1 and `warning.dark`
 * is 3.79:1, both under the 4.5:1 that body text needs, and the two sentences
 * that use this colour (stale data, and "this is close to an even split") are
 * the two the reader most needs to be able to read.
 */
const CAUTION_TEXT = '#92400E';

/** Grey for a number the model cannot stand behind. 4.83:1 on white. */
const UNCALIBRATED_TEXT = '#6B7280';

const NUMERALS = { fontVariantNumeric: 'tabular-nums' };

/**
 * One team's identity chip: a three-letter code on its own colour.
 *
 * The codes used to be drawn inside the bar, where two of the thirty brand
 * fills (#E03A3E, Atlanta and Portland) cannot carry legible small text in any
 * colour. Out here the surface is ours, so `onFillLabel` can darken the brand
 * colour until the pair provably clears 4.5:1, and the code no longer sits on
 * top of the opponent's fill when a team's own segment is only 3 percent wide.
 */
function TeamCode({ code, fill }) {
  if (!code) return null;
  const { bg, fg } = onFillLabel(fill);
  return (
    <Box
      component="span"
      sx={{
        display: 'inline-block', px: 0.75, py: 0.25, borderRadius: '3px',
        bgcolor: bg, color: fg, fontWeight: 700, fontSize: '0.75rem',
        letterSpacing: '0.04em', lineHeight: 1.6,
      }}
    >
      {code}
    </Box>
  );
}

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
 *
 * When the payload says the prediction is an extrapolation, this card stops
 * presenting it as a calibrated probability: the two percentages go grey and
 * are labelled as estimates, the strength adjective drops to a bare direction,
 * the distance-from-baseline chip and the "wins about 6 times in 10" sentence
 * are withheld (both are claims about frequency, and frequency is exactly what
 * is no longer supported), and the reason is spelled out in plain words.
 */
export default function ProbabilitySplitBar({ prediction, colors }) {
  if (!prediction) return null;
  const { matchup, meta } = prediction;
  const v = readVerdict(prediction);
  const x = readExtrapolation(prediction);
  const off = x.extrapolated;
  const pHome = v.pHome == null ? 0.5 : v.pHome;
  const pAway = v.pAway == null ? 1 - pHome : v.pAway;
  const pct = (n) => `${(n * 100).toFixed(1)}%`;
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
    off ? 'These figures are an extrapolation, not calibrated probabilities.' : '',
  ].filter(Boolean).join(' ');

  const numberSx = {
    fontWeight: 700, ...NUMERALS, color: off ? UNCALIBRATED_TEXT : 'text.primary',
  };

  return (
    <Box sx={{ width: '100%' }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between',
                 alignItems: 'flex-start', gap: 2, mb: 1 }}>
        <Box>
          <Typography variant="overline" sx={{ color: 'text.secondary' }}>Home</Typography>
          <Typography variant="h6" component="p" sx={{ lineHeight: 1.1 }}>
            {matchup.home.full_name}
          </Typography>
          <Typography variant="h4" component="p" sx={numberSx}>{pct(pHome)}</Typography>
          {off && (
            <Typography variant="body2" sx={{ color: UNCALIBRATED_TEXT }}>
              estimate, not calibrated
            </Typography>
          )}
          <Box sx={{ mt: 0.5 }}><TeamCode code={homeCode} fill={colors.home} /></Box>
        </Box>
        <Box sx={{ textAlign: 'right' }}>
          <Typography variant="overline" sx={{ color: 'text.secondary' }}>Away</Typography>
          <Typography variant="h6" component="p" sx={{ lineHeight: 1.1 }}>
            {matchup.away.full_name}
          </Typography>
          <Typography variant="h4" component="p" sx={numberSx}>{pct(pAway)}</Typography>
          {off && (
            <Typography variant="body2" sx={{ color: UNCALIBRATED_TEXT }}>
              estimate, not calibrated
            </Typography>
          )}
          <Box sx={{ mt: 0.5 }}><TeamCode code={awayCode} fill={colors.away} /></Box>
        </Box>
      </Box>

      {/* The date belongs here, next to the number it applies to. */}
      {(gameDay || stateDay) && (
        <Typography
          variant="body2"
          sx={{ mb: 1.5, color: stale ? CAUTION_TEXT : 'text.secondary',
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
          {/* Where "always pick the home team" would sit on this same axis. Two
              stacked strokes, because a single ink line vanishes on the six
              darkest brand fills and a single white one vanishes on the
              lightest. At least one of the pair always clears 3:1. */}
          {base != null && (
            <>
              <line x1={`${base * 100}%`} y1="2" x2={`${base * 100}%`} y2="38"
                    stroke={HALO_UNDER} strokeWidth="5" strokeLinecap="butt" />
              <line x1={`${base * 100}%`} y1="2" x2={`${base * 100}%`} y2="38"
                    stroke={HALO_OVER} strokeWidth="2" strokeDasharray="3 2" />
              <text x={`${base * 100}%`} y="43" fontSize="0.7em" textAnchor="middle" fill="#4B5563">
                home-court baseline {(base * 100).toFixed(1)}%
              </text>
            </>
          )}
          {/* The split itself. 109 of the 435 possible matchups put two fills
              below 1.2:1 of each other, and Chicago against New York is exactly
              1.00:1, which is one undifferentiated bar. The haloed separator
              means the split position is readable even when the two fills are
              not distinguishable from one another at all. */}
          <line x1={`${pHome * 100}%`} y1="5" x2={`${pHome * 100}%`} y2="35"
                stroke={HALO_UNDER} strokeWidth="5" />
          <line x1={`${pHome * 100}%`} y1="5" x2={`${pHome * 100}%`} y2="35"
                stroke={HALO_OVER} strokeWidth="2" />
          {/* Outline, so the three near-white brand fills (Denver, Indiana, San
              Antonio) are a bar on the white card rather than a ghost. */}
          <rect x="0" y="8" width="100%" height="24" rx="4"
                fill="none" stroke={INK} strokeWidth="1" />
        </svg>
      </Box>

      <Box sx={{ display: 'flex', gap: 1, alignItems: 'center', mt: 2, flexWrap: 'wrap' }}>
        <Chip size="small" variant="outlined" color={v.tossUp || off ? 'default' : 'primary'}
              label={(() => {
                if (!v.favouredName) return off ? 'Direction only' : v.word;
                return off ? `Leans ${v.favouredName}` : `${v.word}: ${v.favouredName}`;
              })()} />
        {!off && v.baselineGap != null && (
          <Chip size="small" variant="outlined"
                label={`${(v.baselineGap * 100).toFixed(1)} points from the home-court baseline`} />
        )}
      </Box>

      {off ? (
        <Alert severity="warning" sx={{ mt: 2 }} icon={false}>
          <AlertTitle sx={{ fontWeight: 700 }}>
            This is an estimate, not a calibrated probability
          </AlertTitle>
          <Typography variant="body2" sx={{ mb: x.reasons.length > 0 ? 1 : 0 }}>
            The model has not seen rosters like these. The inputs for this matchup sit outside
            the range it was trained and checked on, so the figure above is the model
            extrapolating past its own evidence rather than a probability anyone has measured.
            Read it as a direction, not as a percentage, and do not read the extra decimal
            place as precision.
          </Typography>
          {x.reasons.length > 0 && (
            <>
              <Typography variant="body2" sx={{ fontWeight: 600 }}>
                What is unusual about this matchup:
              </Typography>
              <Box component="ul" sx={{ m: 0, pl: 3 }}>
                {x.reasons.map((r) => (
                  <Typography component="li" variant="body2" key={r.label}>
                    {r.label}
                    {r.sd != null
                      ? `, ${r.sd.toFixed(1)} standard deviations from anything in training`
                      : ', outside the range seen in training'}
                  </Typography>
                ))}
              </Box>
            </>
          )}
        </Alert>
      ) : (
        <Typography variant="body2" sx={{ mt: 1, color: 'text.secondary' }}>
          {prediction.probability && prediction.probability.frequency_phrase}
        </Typography>
      )}

      {/* Text equivalent of the chart, visible to everyone rather than hidden
          in an aria-label where nobody notices it drifting out of date. */}
      {base != null && (
        <Typography variant="body2" sx={{ mt: 0.5, color: 'text.secondary' }}>
          Always picking the home team wins {(base * 100).toFixed(1)}% of the time, marked by the
          dashed line on the bar.
        </Typography>
      )}

      {v.tossUp && (
        <Typography variant="body2" sx={{ mt: 1, fontWeight: 600, color: CAUTION_TEXT }}>
          This is close to an even split. The model is barely separating these two.
        </Typography>
      )}
    </Box>
  );
}
