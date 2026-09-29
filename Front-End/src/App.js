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
import './App.css';

export default function App() {
  const [homeCode, setHomeCode] = useState('');
  const [awayCode, setAwayCode] = useState('');
  const [tab, setTab] = useState(0);
  const [forcedOut, setForcedOut] = useState({ home: [], away: [] });

  const overrides = useMemo(() => ({
    homeUnavailable: forcedOut.home,
    awayUnavailable: forcedOut.away,
  }), [forcedOut]);

  const { data, loading, error } = usePrediction(homeCode, awayCode, overrides);
  const colors = useMemo(() => matchupColors(homeCode, awayCode), [homeCode, awayCode]);

  const toggleOut = useCallback((side, personId) => {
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

  // Changing a team invalidates the other team's roster overrides.
  const pickHome = (code) => { setHomeCode(code); setForcedOut({ home: [], away: [] }); };
  const pickAway = (code) => { setAwayCode(code); setForcedOut({ home: [], away: [] }); };

  const ready = Boolean(data);

  return (
    <Box className="App">
      <Container maxWidth="lg" sx={{ py: 3 }}>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, mb: 3 }}>
          <img src="/assets/logo-nba.svg" alt="" width={54} />
          <Box>
            <Typography variant="h5" sx={{ fontWeight: 700, lineHeight: 1.1 }}>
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
            <Typography variant="h6" sx={{ color: 'text.secondary' }}>vs</Typography>
            <TeamPicker label="Away team" value={awayCode} exclude={homeCode} onChange={pickAway} />
          </Box>
        </Paper>

        {loading && <LinearProgress sx={{ mb: 2 }} />}
        {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}

        {!homeCode || !awayCode ? (
          <Paper variant="outlined" sx={{ p: 4, textAlign: 'center' }}>
            <Typography variant="body1" sx={{ color: 'text.secondary' }}>
              Pick a home and an away team to see a prediction and the reasoning behind it.
            </Typography>
          </Paper>
        ) : null}

        {ready && (
          <Fade in>
            {/* Keep the previous result visible while refetching rather than blanking. */}
            <Box sx={{ opacity: loading ? 0.55 : 1, transition: 'opacity 120ms' }}>
              <Paper variant="outlined" sx={{ p: 3, mb: 3 }}>
                <ProbabilitySplitBar prediction={data} colors={colors} />
              </Paper>

              <Paper variant="outlined">
                <Tabs value={tab} onChange={(_, v) => setTab(v)} variant="scrollable"
                      allowScrollButtonsMobile sx={{ borderBottom: 1, borderColor: 'divider' }}>
                  <Tab label="Why" />
                  <Tab label="Players" />
                  <Tab label="Model" />
                </Tabs>
                <Box sx={{ p: 3 }}>
                  {tab === 0 && (
                    <KeyFactorsPanel
                      explanation={data.explanation}
                      colors={colors}
                      homeName={data.matchup.home.full_name}
                      awayName={data.matchup.away.full_name}
                    />
                  )}
                  {tab === 1 && (
                    <PlayerImpactPanel prediction={data} colors={colors}
                                       forcedOut={forcedOut} onToggleOut={toggleOut} />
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
