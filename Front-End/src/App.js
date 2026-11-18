import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Alert, Box, Container, Divider, Fade, LinearProgress, Paper, Tab, Tabs, Typography,
} from '@mui/material';
import TeamPicker from './components/TeamPicker';
import ProbabilitySplitBar from './components/ProbabilitySplitBar';
import KeyFactorsPanel from './components/KeyFactorsPanel';
import PlayerImpactPanel from './components/PlayerImpactPanel';
import ModelHonestyPanel from './components/ModelHonestyPanel';
import ErrorBoundary from './components/ErrorBoundary';
import CopySummaryButton from './components/CopySummaryButton';
import usePrediction from './hooks/usePrediction';
import { matchupColors } from './lib/teamColors';
import { isScheduleAssumed, readExtrapolation, readVerdict } from './lib/predictionFields';
import { atCap, CAP_MESSAGE, overrideCount, whatIfSentence } from './lib/overrides';
import { readUrlState, writeUrlState } from './lib/urlState';
import './App.css';

const TAB_LABELS = ['Why', 'Players', 'Model'];

const OVERRIDES_CLEARED = 'Team changed, so the players you had marked out for that side '
  + 'are back in the rotation.';

/** True when the reader has asked the system for less movement. */
function prefersReducedMotion() {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return false;
  try {
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  } catch (e) {
    return false;
  }
}

/** The team code a payload carries for one side, or undefined. */
function codeOf(data, side) {
  const matchup = (data && data.matchup) || {};
  const team = matchup[side] || {};
  return team.code;
}

export default function App() {
  // The URL is the app's only shareable unit, so it is also where the state
  // starts: a pasted link, a bookmark or a reload all reproduce the matchup and
  // the what-if line-up instead of landing on an empty picker. Read once, on
  // mount, because after that this component owns the state and writes to the
  // bar rather than reading from it.
  const initial = useMemo(() => readUrlState(
    typeof window !== 'undefined' && window.location ? window.location.search : '',
  ), []);
  const [homeCode, setHomeCode] = useState(initial.homeCode);
  const [awayCode, setAwayCode] = useState(initial.awayCode);
  const [tab, setTab] = useState(0);
  const [forcedOut, setForcedOut] = useState(initial.forcedOut);
  // Names of marked-out players, remembered locally: once a player is marked
  // out the API stops returning his row, so his name is no longer in the
  // payload and the only place left to read it is here.
  const [outNames, setOutNames] = useState({});
  // One short sentence about what just happened to the controls, announced to
  // assistive tech and, where it explains a disabled control, shown on screen.
  const [notice, setNotice] = useState('');

  // replaceState, not pushState: ticking four players should not bury the page
  // under four back-button presses.
  useEffect(() => {
    writeUrlState(homeCode, awayCode, forcedOut);
  }, [homeCode, awayCode, forcedOut]);

  const overrides = useMemo(() => ({
    homeUnavailable: forcedOut.home,
    awayUnavailable: forcedOut.away,
  }), [forcedOut]);

  const { data, loading, showProgress, error } = usePrediction(homeCode, awayCode, overrides);

  // Colours come from the payload, not from the pickers. During a refetch the
  // picker already holds the new teams while `data` still holds the old ones,
  // so deriving from the picker painted one matchup's bar in another matchup's
  // colours: the names said Boston and the bar was purple.
  const colors = useMemo(
    () => matchupColors(codeOf(data, 'home'), codeOf(data, 'away')),
    [data],
  );
  const reduceMotion = prefersReducedMotion();

  const toggleOut = useCallback((side, personId, name) => {
    const list = forcedOut[side] || [];
    if (list.includes(personId)) {
      setForcedOut({ ...forcedOut, [side]: list.filter((p) => p !== personId) });
      setNotice('');
      return;
    }
    // The cap is the point of the feature working at all: past four absences
    // the inputs leave everything the model was fitted on, and the app would
    // answer with a confident-looking number nobody has measured.
    if (atCap(list)) {
      setNotice(CAP_MESSAGE);
      return;
    }
    if (name) setOutNames((prev) => (prev[personId] ? prev : { ...prev, [personId]: name }));
    setForcedOut({ ...forcedOut, [side]: [...list, personId] });
    setNotice('');
  }, [forcedOut]);

  const resetSide = useCallback((side) => {
    setForcedOut((prev) => ({ ...prev, [side]: [] }));
    setNotice('');
  }, []);

  // Changing one team invalidates only that team's roster overrides. The
  // previous version cleared both sides, which silently discarded work the
  // user had done on the team they did not touch. Clearing is still a change
  // the user did not ask for, so it is announced rather than silent.
  const pick = (side, setter) => (code) => {
    const had = (forcedOut[side] || []).length > 0;
    setter(code);
    setForcedOut((prev) => ({ ...prev, [side]: [] }));
    setNotice(had ? OVERRIDES_CLEARED : '');
  };
  const pickHome = pick('home', setHomeCode);
  const pickAway = pick('away', setAwayCode);

  const ready = Boolean(data);
  const restAssumed = isScheduleAssumed(data);
  const outCount = overrideCount(forcedOut);

  /**
   * What the live region says. The product's entire output is one number that
   * changes in response to a checkbox, so a screen reader user who is not told
   * it changed is holding a figure the model no longer stands behind.
   */
  const spokenStatus = useMemo(() => {
    if (loading) return 'Updating prediction.';
    if (!data) return '';
    const v = readVerdict(data);
    const x = readExtrapolation(data);
    const home = (data.matchup && data.matchup.home && data.matchup.home.full_name) || 'Home';
    const away = (data.matchup && data.matchup.away && data.matchup.away.full_name) || 'Away';
    const pHome = v.pHome == null ? 0.5 : v.pHome;
    const pAway = v.pAway == null ? 1 - pHome : v.pAway;
    const parts = [
      `${home} ${(pHome * 100).toFixed(1)} percent at home,`,
      `${away} ${(pAway * 100).toFixed(1)} percent.`,
    ];
    if (x.extrapolated) {
      parts.push(v.favouredName ? `Leans ${v.favouredName}.` : '');
      parts.push('This figure is an extrapolation, not a calibrated probability.');
    } else {
      parts.push(v.favouredName ? `${v.word}: ${v.favouredName}.` : `${v.word}.`);
    }
    return parts.filter(Boolean).join(' ');
  }, [data, loading]);

  return (
    <Box className="App">
      <Container component="main" maxWidth="lg" sx={{ py: 3 }}>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, mb: 3 }}>
          <img src="/assets/app-mark.svg" alt="" width={54} height={54} />
          <Box>
            <Typography variant="h5" component="h1" sx={{ fontWeight: 700, lineHeight: 1.1 }}>
              Game Predictor
            </Typography>
            <Typography variant="body2" sx={{ color: 'text.secondary' }}>
              Calibrated win probability with the reasoning shown
            </Typography>
          </Box>
        </Box>

        {/* Both live regions are rendered unconditionally and start empty.
            A live region injected at the same moment as its text is routinely
            missed by assistive tech, so they have to exist before they speak.
            Neither is role="alert": that is assertive and would interrupt. */}
        <Box className="visually-hidden" role="status" aria-live="polite">{spokenStatus}</Box>
        <Box className="visually-hidden" role="status" aria-live="polite">{notice}</Box>

        <Paper variant="outlined" sx={{ p: 3, mb: 3 }}>
          <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center',
                     gap: 4, flexWrap: 'wrap' }}>
            <TeamPicker label="Home team" value={homeCode} exclude={awayCode} onChange={pickHome} />
            <Typography variant="h6" component="p" sx={{ color: 'text.secondary' }}>vs</Typography>
            <TeamPicker label="Away team" value={awayCode} exclude={homeCode} onChange={pickAway} />
          </Box>
        </Paper>

        {/* The bar itself only appears once a request is slow enough for a
            spinner to mean anything; the live region above carries the state. */}
        <Box sx={{ mb: showProgress ? 2 : 0 }}>
          {showProgress && <LinearProgress aria-label="Updating prediction" />}
        </Box>
        {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}

        {!homeCode || !awayCode ? (
          <Paper variant="outlined" sx={{ p: 4, textAlign: 'center' }}>
            <Typography variant="body1" sx={{ color: 'text.secondary' }}>
              Pick a home and an away team to see a prediction and the reasoning behind it.
            </Typography>
          </Paper>
        ) : null}

        <ErrorBoundary label="The prediction">
          {ready && (
            <Fade in timeout={reduceMotion ? 0 : undefined}>
              {/* Keep the previous result visible while refetching rather than
                  blanking. 0.7 rather than 0.55, which put body text at 3.69:1. */}
              <Box sx={{ opacity: loading ? 0.7 : 1,
                         transition: reduceMotion ? 'none' : 'opacity 120ms' }}>
                {outCount > 0 && (
                  <Alert severity="info" sx={{ mb: 2 }}>{whatIfSentence(outCount)}</Alert>
                )}

                <Paper variant="outlined" sx={{ p: 3, mb: 3 }}>
                  <ProbabilitySplitBar prediction={data} colors={colors} />
                  <CopySummaryButton prediction={data} forcedOut={forcedOut} />
                </Paper>

                <Paper variant="outlined">
                  <Tabs value={tab} onChange={(_, value) => setTab(value)} variant="scrollable"
                        allowScrollButtonsMobile sx={{ borderBottom: 1, borderColor: 'divider' }}>
                    {TAB_LABELS.map((text, i) => (
                      <Tab key={text} label={text} id={`tab-${i}`} aria-controls={`panel-${i}`} />
                    ))}
                  </Tabs>
                  <Box sx={{ p: 3 }} role="tabpanel" tabIndex={0}
                       id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
                    {/* Per-panel, so a malformed explanation cannot take the
                        probability bar down with it. */}
                    <ErrorBoundary label={`The ${TAB_LABELS[tab]} panel`}>
                      {tab === 0 && (
                        <KeyFactorsPanel
                          explanation={data.explanation}
                          colors={colors}
                          homeName={data.matchup.home.full_name}
                          awayName={data.matchup.away.full_name}
                          restAssumed={restAssumed}
                        />
                      )}
                      {tab === 1 && (
                        <PlayerImpactPanel prediction={data} colors={colors}
                                           forcedOut={forcedOut} outNames={outNames}
                                           onToggleOut={toggleOut} onResetSide={resetSide} />
                      )}
                      {tab === 2 && <ModelHonestyPanel prediction={data} />}
                    </ErrorBoundary>
                  </Box>
                </Paper>

                <Divider sx={{ my: 3 }} />
                <Typography variant="body2" sx={{ color: 'text.primary' }}>
                  Predictions are probabilistic, not forecasts of certainty. Even a strong pick
                  loses often. Nothing here is betting advice.
                </Typography>
              </Box>
            </Fade>
          )}
        </ErrorBoundary>
      </Container>
    </Box>
  );
}
