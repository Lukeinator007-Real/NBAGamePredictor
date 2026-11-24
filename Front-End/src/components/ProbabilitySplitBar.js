import React from 'react';
import {
  Alert, AlertTitle, Box, Chip, Typography,
} from '@mui/material';
import { useTheme } from '@mui/material/styles';
import {
  HALO_UNDER, HALO_OVER, onFillLabel,
} from '../lib/teamColors';
import {
  readVerdict, readExtrapolation, formatDay, daysSince, recordWinRate, teamRecord,
  wholePercentPair, STALE_AFTER_DAYS,
} from '../lib/predictionFields';
import { useChartInk } from '../theme';

const NUMERALS = { fontVariantNumeric: 'tabular-nums' };

/**
 * The limitation that outranks everything else on the page.
 *
 * It was only on the third tab, under a label that read as internals, so a
 * reader could take in the probability, the full factor breakdown and the
 * rotation table without ever learning that the model has no idea who is
 * playing tonight. It belongs next to the number it qualifies.
 */
const NO_NEWS = 'No injury or lineup news is in this. A late scratch can outweigh every '
  + 'factor on the Why tab.';

/**
 * One team's identity chip: a three-letter code on its own colour.
 *
 * The codes used to be drawn inside the bar, where two of the thirty brand
 * fills (#E03A3E, Atlanta and Portland) cannot carry legible small text in any
 * colour. Out here the surface is ours, so `onFillLabel` can darken the brand
 * colour until the pair provably clears 4.5:1, and the code no longer sits on
 * top of the opponent's fill when a team's own segment is only 3 percent wide.
 */
function TeamCode({ code, fill, surface, outline }) {
  if (!code) return null;
  const { bg, fg } = onFillLabel(fill, surface);
  return (
    <Box
      component="span"
      sx={{
        display: 'inline-block', px: 0.75, py: 0.25, borderRadius: '3px',
        bgcolor: bg, color: fg, fontWeight: 700, fontSize: '0.75rem',
        letterSpacing: '0.04em', lineHeight: 1.6,
        // `onFillLabel` guarantees the CODE is legible on the plate. It says
        // nothing about whether the plate is visible against the card, and
        // twelve of the thirty are under 3:1 on the dark one (Milwaukee and
        // Utah at 1.56:1) and three on the light one. This plate is the only
        // thing that maps a team's name to its colour in the bar, so it gets
        // the same 1px outline every other filled shape in the app has, which
        // is proved to clear 3:1 against the card in both themes.
        border: '1px solid', borderColor: outline,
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
  const ink = useChartInk();
  const surface = useTheme().palette.background.paper;
  if (!prediction) return null;
  const { matchup, meta } = prediction;
  const v = readVerdict(prediction);
  const x = readExtrapolation(prediction);
  const off = x.extrapolated;
  const pHome = v.pHome == null ? 0.5 : v.pHome;
  const pAway = v.pAway == null ? 1 - pHome : v.pAway;
  // Whole percentages, and computed as a pair so they always add to 100. See
  // wholePercentPair for why the tenth of a point went.
  const whole = wholePercentPair(pHome, pAway);
  const base = v.baseline;
  const homeCode = String((matchup.home && matchup.home.code) || '').toUpperCase();
  const awayCode = String((matchup.away && matchup.away.code) || '').toUpperCase();

  const gameDay = formatDay(matchup.game_date);
  const stateDay = formatDay(meta && meta.state_as_of);
  const age = daysSince(meta && meta.state_as_of);
  const stale = age != null && age > STALE_AFTER_DAYS;

  const label = [
    'Win probability bar.',
    `Home, ${matchup.home.full_name}, ${whole.home} percent.`,
    `Away, ${matchup.away.full_name}, ${whole.away} percent.`,
    base != null ? `Home-court baseline ${(base * 100).toFixed(1)} percent.` : '',
    off ? 'These figures are an extrapolation, not calibrated probabilities.' : '',
  ].filter(Boolean).join(' ');

  // The two sentences that used to be separate paragraphs. See the comment at
  // the point of use.
  const freq = off ? null
    : (prediction.probability && prediction.probability.frequency_phrase) || null;
  const contextLine = [
    freq,
    base != null
      ? `Always picking the home team wins ${(base * 100).toFixed(1)}% of the time, marked by `
        + 'the dashed line on the bar.'
      : null,
  ].filter(Boolean).join(' ');

  const numberSx = {
    fontWeight: 700, ...NUMERALS, color: off ? ink.uncalibrated : 'text.primary',
  };

  // The record is in the payload and was never shown. It is the first thing a
  // fan asks for after the percentage, and without it the number arrives with
  // no context at all. It is read through `teamRecord`, which accepts the
  // object the server actually sends; this component used to require a string
  // and so printed the line for nobody on any of the 870 ordered pairs.
  const recordOf = (side) => teamRecord(matchup[side]);

  // WHEN THE RECORD AND THE PROBABILITY POINT OPPOSITE WAYS, SAY WHY.
  //
  // The headline can show the home team at 59 percent with "15-9 this season"
  // directly beside the away team at 41 percent with "17-6 this season": the
  // better record given the lower probability, two numbers side by side above
  // the fold, with the reason a tab away. A casual reader meets a
  // contradiction before they meet an explanation and concludes the page is
  // broken. The reason is sound, and the honest fix is to put it where the
  // contradiction is rather than to drop the record, which is the first thing
  // a fan asks for after the percentage.
  //
  // Shown ONLY when the two really do disagree, so it is an explanation of
  // something on screen rather than a standing caveat a reader learns to skip.
  // A toss-up is excluded: at 50.4 against 49.6 the model is not claiming an
  // order for the records to contradict.
  const homeRate = recordWinRate(matchup.home);
  const awayRate = recordWinRate(matchup.away);
  const recordsDisagree = !off && !v.tossUp && homeRate != null && awayRate != null
    && homeRate !== awayRate && (homeRate > awayRate) !== (pHome > pAway);

  return (
    <Box sx={{ width: '100%' }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between',
                 alignItems: 'flex-start', gap: 2, mb: 1 }}>
        <Box>
          <Typography variant="overline" sx={{ color: 'text.secondary' }}>Home</Typography>
          <Typography variant="h6" component="p" sx={{ lineHeight: 1.1 }}>
            {matchup.home.full_name}
          </Typography>
          <Typography variant="h4" component="p" sx={numberSx}>{whole.home}%</Typography>
          {off && (
            <Typography variant="body2" sx={{ color: ink.uncalibrated }}>
              estimate, not calibrated
            </Typography>
          )}
          {recordOf('home') && (
            <Typography variant="body2" sx={{ color: 'text.secondary' }}>
              {recordOf('home')} this season
            </Typography>
          )}
          <Box sx={{ mt: 0.5 }}>
            <TeamCode code={homeCode} fill={colors.home} surface={surface}
                      outline={ink.outline} />
          </Box>
        </Box>
        <Box sx={{ textAlign: 'right' }}>
          <Typography variant="overline" sx={{ color: 'text.secondary' }}>Away</Typography>
          <Typography variant="h6" component="p" sx={{ lineHeight: 1.1 }}>
            {matchup.away.full_name}
          </Typography>
          <Typography variant="h4" component="p" sx={numberSx}>{whole.away}%</Typography>
          {off && (
            <Typography variant="body2" sx={{ color: ink.uncalibrated }}>
              estimate, not calibrated
            </Typography>
          )}
          {recordOf('away') && (
            <Typography variant="body2" sx={{ color: 'text.secondary' }}>
              {recordOf('away')} this season
            </Typography>
          )}
          <Box sx={{ mt: 0.5 }}>
            <TeamCode code={awayCode} fill={colors.away} surface={surface}
                      outline={ink.outline} />
          </Box>
        </Box>
      </Box>

      {recordsDisagree && (
        <Typography variant="body2" sx={{ mb: 1.5, color: 'text.secondary' }}>
          The better record is on the lower probability here, which is not a mistake:{' '}
          <Box component="span" sx={{ fontWeight: 600 }}>
            win-loss record is not one of the model&apos;s nine inputs.
          </Box>
          {' '}It reads team rating, rotation strength and availability, and rest, and a
          record carries none of who a team played or who was fit when. The Why tab shows
          which factors moved this one.
        </Typography>
      )}

      {/* The date belongs here, next to the number it applies to. */}
      {(gameDay || stateDay) && (
        <Typography
          variant="body2"
          sx={{ mb: 1.5, color: stale ? ink.caution : 'text.secondary',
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
                fill="none" stroke={ink.outline} strokeWidth="1" />
        </svg>
      </Box>

      <Box sx={{ display: 'flex', gap: 1, alignItems: 'center', mt: 2, flexWrap: 'wrap' }}>
        {/* The server composes this string itself, and composes it carefully:
            on a toss-up it is the adjective ALONE, with no team named, because
            naming a favourite and then saying underneath that the model is
            barely separating the two teams is the card contradicting itself.
            This chip used to reassemble the words from their parts and so
            named a pick on 80 of the 870 ordered matchups, clipboard
            included. See readVerdict. */}
        <Chip size="small" variant="outlined" color={v.tossUp || off ? 'default' : 'primary'}
              label={(() => {
                if (off) return v.favouredName ? `Leans ${v.favouredName}` : 'Direction only';
                return v.text;
              })()} />
        {!off && v.baselineGap != null && (
          <Chip size="small" variant="outlined"
                label={`${(v.baselineGap * 100).toFixed(1)} points from the home-court baseline`} />
        )}
      </Box>

      <Typography variant="body2" sx={{ mt: 1, fontWeight: 600 }}>
        {NO_NEWS}
      </Typography>

      {off && (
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
      )}

      {/* ONE line of context, not three paragraphs.
          This card had grown to five consecutive blocks of body text under the
          percentages, every sentence true and the stack of them read as a
          product apologising for itself, which made readers skim the one line
          that matters most. So the frequency sentence and the text equivalent
          of the dashed baseline line are one paragraph now, and the baseline
          figure, which appeared three times on this card, appears once in
          words and once as the distance chip above. The frequency claim is
          still withheld while the model is extrapolating, because frequency is
          exactly what is no longer supported. */}
      {contextLine && (
        <Typography variant="body2" sx={{ mt: 1, color: 'text.secondary' }}>
          {contextLine}
        </Typography>
      )}

      {v.tossUp && (
        <Typography variant="body2" sx={{ mt: 1, fontWeight: 600, color: ink.caution }}>
          This is close to an even split. The model is barely separating these two.
        </Typography>
      )}
    </Box>
  );
}
