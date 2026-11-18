import React, { useCallback, useMemo, useState } from 'react';
import {
  Alert, Box, Container, Divider, Fade, LinearProgress, Paper, Tab, Tabs, Typography,
} from '@mui/material';
import TeamPicker from './components/TeamPicker';
import ProbabilitySplitBar from './components/ProbabilitySplitBar';
import KeyFactorsPanel from './components/KeyFactorsPanel';
import PlayerImpactPanel from './components/PlayerImpactPanel';
import ModelHonestyPanel from './components/ModelHonestyPanel';
import usePrediction from './hooks/usePrediction';
import { matchupColors } from './lib/teamColors';
import { isScheduleAssumed } from './lib/predictionFields';
import './App.css';

const TAB_LABELS = ['Why', 'Players', 'Model'];

/** True when the reader has asked the system for less movement. */
function prefersReducedMotion() {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return false;
  try {
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  } catch (e) {
    return false;
  }
}

export default function App() {
  const [homeCode, setHomeCode] = useState('');
  const [awayCode, setAwayCode] = useState('');
  const [tab, setTab] = useState(0);
  const [forcedOut, setForcedOut] = useState({ home: [], away: [] });
  // Names of marked-out players, remembered locally: once a player is marked
  // out the API stops returning his row, so his name is no longer in the
  // payload and the only place left to read it is here.
  const [outNames, setOutNames] = useState({});

  const overrides = useMemo(() => ({
    homeUnavailable: forcedOut.home,
    awayUnavailable: forcedOut.away,
  }), [forcedOut]);

  const { data, loading, showProgress, error } = usePrediction(homeCode, awayCode, overrides);
  const colors = useMemo(() => matchupColors(homeCode, awayCode), [homeCode, awayCode]);
  const reduceMotion = prefersReducedMotion();

  const toggleOut = useCallback((side, personId, name) => {
    if (name) setOutNames((prev) => (prev[personId] ? prev : { ...prev, [personId]: name }));
    setForcedOut((prev) => {
      const list = prev[side];
      return {
        ...prev,
        [side]: list.includes(personId)
          ? list.filter((x) => x !== personId)
          : [...list, personId],
      };
    });
  }, []);

  const resetSide = useCallback((side) => {
    setForcedOut((prev) => ({ ...prev, [side]: [] }));
  }, []);

  // Changing one team invalidates only that team's roster overrides. The
  // previous version cleared both sides, which silently discarded work the
  // user had done on the team they did not touch.
  const pickHome = (code) => { setHomeCode(code); resetSide('home'); };
  const pickAway = (code) => { setAwayCode(code); resetSide('away'); };

  const ready = Boolean(data);
  const restAssumed = isScheduleAssumed(data);

  return (
    <Box className="App">
      <Container maxWidth="lg" sx={{ py: 3 }}>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, mb: 3 }}>
          <img src="/assets/logo-nba.svg" alt="" width={54} />
          <Box>
            <Typography variant="h5" component="h1" sx={{ fontWeight: 700, lineHeight: 1.1 }}>
              Game Predictor
            </Typography>
            <Typography variant="body2" sx={{ color: 'text.secondary' }}>
              Calibrated win probability with the reasoning shown
            </Typography>
          </Box>
        </Box>

        <Paper variant="outlined" sx={{ p: 3, mb: 3 }}>
          <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center',
                     gap: 4, flexWrap: 'wrap' }}>
            <TeamPicker label="Home team" value={homeCode} exclude={awayCode} onChange={pickHome} />
            <Typography variant="h6" component="p" sx={{ color: 'text.secondary' }}>vs</Typography>
            <TeamPicker label="Away team" value={awayCode} exclude={homeCode} onChange={pickAway} />
          </Box>
        </Paper>

        {/* Announced to assistive tech; the bar itself only appears once a
            request is slow enough for a spinner to mean anything. */}
        <Box role="status" aria-live="polite" sx={{ mb: showProgress ? 2 : 0 }}>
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

        {ready && (
          <Fade in timeout={reduceMotion ? 0 : undefined}>
            {/* Keep the previous result visible while refetching rather than blanking. */}
            <Box sx={{ opacity: loading ? 0.55 : 1,
                       transition: reduceMotion ? 'none' : 'opacity 120ms' }}>
              <Paper variant="outlined" sx={{ p: 3, mb: 3 }}>
                <ProbabilitySplitBar prediction={data} colors={colors} />
              </Paper>

              <Paper variant="outlined">
                <Tabs value={tab} onChange={(_, v) => setTab(v)} variant="scrollable"
                      allowScrollButtonsMobile sx={{ borderBottom: 1, borderColor: 'divider' }}>
                  {TAB_LABELS.map((label, i) => (
                    <Tab key={label} label={label} id={`tab-${i}`} aria-controls={`panel-${i}`} />
                  ))}
                </Tabs>
                <Box sx={{ p: 3 }} role="tabpanel" tabIndex={0}
                     id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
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
                </Box>
              </Paper>

              <Divider sx={{ my: 3 }} />
              <Typography variant="caption" sx={{ color: 'text.secondary' }}>
                Predictions are probabilistic, not forecasts of certainty. Even a strong pick
                loses often. Nothing here is betting advice.
              </Typography>
            </Box>
          </Fade>
        )}
      </Container>
    </Box>
  );
}
