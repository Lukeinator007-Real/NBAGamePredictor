import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Alert, Box, Button, Container, CssBaseline, Divider, Fade,
  LinearProgress, Paper, Skeleton, Tab, Tabs, Typography, useMediaQuery,
} from '@mui/material';
import { ThemeProvider } from '@mui/material/styles';
import TeamPicker from './components/TeamPicker';
import TipoffDatePicker from './components/TipoffDatePicker';
import ProbabilitySplitBar from './components/ProbabilitySplitBar';
import KeyFactorsPanel from './components/KeyFactorsPanel';
import PlayerImpactPanel from './components/PlayerImpactPanel';
import ModelHonestyPanel from './components/ModelHonestyPanel';
import ErrorBoundary from './components/ErrorBoundary';
import CopySummaryButton from './components/CopySummaryButton';
import WhatThisIs from './components/WhatThisIs';
import ServiceErrorAlert from './components/ServiceErrorAlert';
import EvidenceSummary from './components/EvidenceSummary';
import usePrediction from './hooks/usePrediction';
import useModelInfo from './hooks/useModelInfo';
import useTeams from './hooks/useTeams';
import BucketCheck from './components/BucketCheck';
import { matchupColors } from './lib/teamColors';
import {
  isScheduleAssumed, readExtrapolation, readVerdict, wholePercentPair,
} from './lib/predictionFields';
import {
  appliedOverrideCount, atCap, CAP_MESSAGE, overrideCount, whatIfSentence,
} from './lib/overrides';
import { readUrlState, writeUrlState } from './lib/urlState';
import { cleanTipoffDate, earliestUsefulDate, readScheduleNotes } from './lib/tipoffDate';
import buildTheme from './theme';
import './App.css';

/**
 * Tab names written for the person who has to choose one.
 *
 * The third tab was called "Model", and two reviewers independently said the
 * same thing about it: it reads as internals, so the one place that says how
 * often the thing is right, and what it cannot see, was behind the label a
 * normal reader is least likely to tap.
 */
const TAB_LABELS = ['Why', 'Players', 'How reliable?'];

const OVERRIDES_CLEARED = 'Team changed, so the players you had marked out for that side '
  + 'are back in the rotation.';

/**
 * The matchup the page opens on when the reader has not asked for one.
 *
 * WHY THE PAGE LANDS ON A RESULT. The first screen was a heading, a block of
 * caution text, two empty dropdowns, two empty grey circles and the sentence
 * "Pick a home and an away team". Nothing had happened and nothing would until
 * the reader made two choices, so the reflex read was "this is a form", and
 * everything that makes the project unusual sat behind those two choices. It
 * also meant a visitor who never picked a team never saw the staleness
 * disclosure at all, because that sentence lives on the result.
 *
 * THE NUMBER IS NOT CANNED. This constant is two team codes and nothing else.
 * The probability, the factor bars, the staleness note and the calibration
 * sentence on first paint all come from a real POST /api/predict against the
 * shipped bundle, down the same path a chosen matchup takes, and the page shows
 * the service's error instead if that request fails. There is no fixture, no
 * stored probability and no fallback number anywhere in this path: a figure
 * typed here would be a figure nothing could check, which is the one thing
 * this product must not put on its own landing screen.
 *
 * Boston at home to Denver, because it is the matchup the API fixture, the
 * share-text tests and every example in the documents already use, so one
 * capture covers the example and the tests both. It is deliberately not a
 * blowout: a toss-up or a slight lean shows the strength wording and the
 * close-split caution doing their job.
 */
const EXAMPLE_MATCHUP = { home: 'bos', away: 'den' };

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
  // The example applies only when the URL named NO usable team at all. A link
  // carrying one good code and one bad one keeps the good one and lands on the
  // picker, because filling the other side from an example would answer a
  // question the sender did not ask and label it as theirs.
  const onExample = !initial.homeCode && !initial.awayCode;
  const [homeCode, setHomeCode] = useState(
    onExample ? EXAMPLE_MATCHUP.home : initial.homeCode);
  const [awayCode, setAwayCode] = useState(
    onExample ? EXAMPLE_MATCHUP.away : initial.awayCode);
  // True while the matchup on screen is the one this page chose rather than one
  // the reader did. Cleared by the first action that makes the page describe
  // the reader's own question.
  const [isExample, setIsExample] = useState(onExample);
  // The tipoff, YYYY-MM-DD, or '' for "not chosen". '' is the shipped default:
  // see TipoffDatePicker for why this control does not start on today.
  const [gameDate, setGameDate] = useState(initial.gameDate || '');
  const [tab, setTab] = useState(0);
  const [forcedOut, setForcedOut] = useState(initial.forcedOut);
  // Did these absences come out of the URL rather than out of this reader's
  // clicks? A shared what-if link carries the out-list in its query string,
  // and the page told the recipient that THEY had marked those players out,
  // about a scenario somebody else built. Cleared by the first action that
  // changes the scenario, after which the page really is describing their own.
  const [fromLink, setFromLink] = useState(overrideCount(initial.forcedOut) > 0);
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
    // The example is NOT written to the address bar. The URL means "what the
    // reader chose", so an untouched landing page stays at the bare address: a
    // reload then lands on the example again rather than on a matchup the
    // reader appears to have picked, and a link copied from it reproduces the
    // same page for whoever opens it.
    if (isExample) return;
    writeUrlState(homeCode, awayCode, forcedOut, gameDate);
  }, [homeCode, awayCode, forcedOut, gameDate, isExample]);

  const overrides = useMemo(() => ({
    homeUnavailable: forcedOut.home,
    awayUnavailable: forcedOut.away,
  }), [forcedOut]);

  const {
    data, loading, showProgress, error, refetch,
  } = usePrediction(homeCode, awayCode, overrides, gameDate);

  // The theme follows the reader's system setting. The same media query drives
  // the CSS variables in App.css, so the stylesheet and the palette cannot
  // disagree about which theme is on.
  // Fetched once here, not once per panel: the calibration curve, the backtest
  // record and the coverage artifact are all served by routes that have nothing
  // to do with a matchup, and two of the three are needed outside the tab that
  // used to own them.
  const { payloads, coverage } = useModelInfo();
  // The 30 teams as the SERVING build sees them: the record and the rating
  // rank for the pickers, and, more importantly, the one request the landing
  // page makes that it is allowed to be visibly wrong about. The names in the
  // pickers are a static import, so before this the page filled itself in
  // completely against a backend that was not running and said nothing at all.
  const { byCode: teamInfo, error: teamsError, refetch: refetchTeams } = useTeams();

  const prefersDark = useMediaQuery('(prefers-color-scheme: dark)');
  const theme = useMemo(() => buildTheme(prefersDark ? 'dark' : 'light'), [prefersDark]);

  // Colours come from the payload, not from the pickers. During a refetch the
  // picker already holds the new teams while `data` still holds the old ones,
  // so deriving from the picker painted one matchup's bar in another matchup's
  // colours: the names said Boston and the bar was purple.
  const colors = useMemo(
    () => matchupColors(codeOf(data, 'home'), codeOf(data, 'away')),
    [data],
  );
  const reduceMotion = prefersReducedMotion();

  // The fill a picker should draw, which is the fill the charts are drawing
  // with whenever the payload on screen is this team's. Before a payload
  // arrives, and during a refetch that has changed the teams, the picker falls
  // back to the same single-team resolution inside TeamPicker.
  const pickerFill = (side, code) => (
    code && codeOf(data, side) && String(codeOf(data, side)).toLowerCase()
      === String(code).toLowerCase()
      ? colors[side] : undefined);

  const toggleOut = useCallback((side, personId, name) => {
    setFromLink(false);
    setIsExample(false);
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
    setFromLink(false);
    setIsExample(false);
    setForcedOut((prev) => ({ ...prev, [side]: [] }));
    setNotice('');
  }, []);

  // Changing one team invalidates only that team's roster overrides. The
  // previous version cleared both sides, which silently discarded work the
  // user had done on the team they did not touch. Clearing is still a change
  // the user did not ask for, so it is announced rather than silent.
  const pick = (side, setter) => (code) => {
    setFromLink(false);
    setIsExample(false);
    const had = (forcedOut[side] || []).length > 0;
    setter(code);
    setForcedOut((prev) => ({ ...prev, [side]: [] }));
    setNotice(had ? OVERRIDES_CLEARED : '');
  };
  const pickHome = pick('home', setHomeCode);
  const pickAway = pick('away', setAwayCode);

  // "What if this were at their place" is the most common follow-up question
  // there is, and without this it took two dropdown operations and lost both
  // out-lists on the way. The out-lists travel with their teams.
  const swapSides = useCallback(() => {
    setFromLink(false);
    setIsExample(false);
    setHomeCode(awayCode);
    setAwayCode(homeCode);
    setForcedOut((prev) => ({ home: prev.away || [], away: prev.home || [] }));
    setNotice('Home and away swapped. The players you marked out moved with their teams.');
  }, [homeCode, awayCode]);

  const ready = Boolean(data);
  const restAssumed = isScheduleAssumed(data);
  // The count the SERVER applied, not the count this client asked for. An id
  // on no roster in the served build is reported ignored and sits nobody, and
  // the notice must not announce a what-if that did not happen.
  const outCount = appliedOverrideCount(data, forcedOut);
  // What the server said about the date it was given. Everything shown below
  // comes from the response, never from the client's own idea of the date, so
  // the page cannot claim a measurement the API declined to make.
  const scheduleNotes = useMemo(() => readScheduleNotes(data), [data]);
  const earliestDate = useMemo(() => earliestUsefulDate(data), [data]);

  // Where the evidence actually lives. The summary on the result card links
  // here rather than repeating the plot and the tables, and the scroll is
  // guarded because jsdom and older browsers have no scrollIntoView.
  const evidenceRef = useRef(null);
  const showEvidence = useCallback(() => {
    setTab(2);
    const node = evidenceRef.current;
    if (node && typeof node.scrollIntoView === 'function') {
      // 'auto', not 'smooth'. Measured in the browser: with 'smooth' this call
      // did nothing at all in the embedded engine it was checked in, so the
      // tab changed 1,500 pixels below the reader and the page did not move.
      // A control whose entire job is to take somebody somewhere must not have
      // a silent no-op as one of its outcomes. An instant jump is also what a
      // reader who has asked for reduced motion should get, so this is one
      // behaviour rather than two.
      node.scrollIntoView({ behavior: 'auto', block: 'start' });
    }
  }, []);

  const pickDate = useCallback((raw) => {
    setIsExample(false);
    setGameDate(cleanTipoffDate(raw));
    setNotice('');
  }, []);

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
    const whole = wholePercentPair(pHome, pAway);
    const parts = [
      `${home} ${whole.home} percent at home,`,
      `${away} ${whole.away} percent.`,
    ];
    if (x.extrapolated) {
      parts.push(v.favouredName ? `Leans ${v.favouredName}.` : '');
      parts.push('This figure is an extrapolation, not a calibrated probability.');
    } else {
      // The server's composed verdict, which names no favourite on a toss-up.
      parts.push(v.text ? `${v.text}.` : '');
    }
    return parts.filter(Boolean).join(' ');
  }, [data, loading]);

  return (
    <ThemeProvider theme={theme}>
      <CssBaseline />
      <Box className="App" sx={{ bgcolor: 'background.default' }}>
        <Container component="main" maxWidth="lg" sx={{ py: 3 }}>
          <Box component="header" sx={{ display: 'flex', alignItems: 'center', gap: 2, mb: 3 }}>
            <img src="/assets/app-mark.svg" alt="" width={54} height={54} />
            <Box>
              {/* The sport is in the heading. `<title>` and every meta tag
                  read "NBA Game Predictor" and this read "Game Predictor", so
                  a screenshot of the app did not say which sport it was. */}
              <Typography variant="h5" component="h1" sx={{ fontWeight: 700, lineHeight: 1.1 }}>
                NBA Game Predictor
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

          <WhatThisIs />

          <Paper variant="outlined" sx={{ p: 3, mb: 3 }}>
            <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center',
                       gap: { xs: 2, sm: 4 }, flexWrap: 'wrap' }}>
              <TeamPicker label="Home team" value={homeCode} exclude={awayCode}
                          onChange={pickHome} fill={pickerFill('home', homeCode)}
                          info={teamInfo} />
              <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 1 }}>
                <Typography variant="h6" component="p" sx={{ color: 'text.secondary' }}>vs</Typography>
                <Button size="small" variant="outlined" onClick={swapSides}
                        disabled={!homeCode || !awayCode}>
                  Swap sides
                </Button>
              </Box>
              <TeamPicker label="Away team" value={awayCode} exclude={homeCode}
                          onChange={pickAway} fill={pickerFill('away', awayCode)}
                          info={teamInfo} />
              <TipoffDatePicker value={gameDate} min={earliestDate} onChange={pickDate} />
            </Box>
            {notice && (
              <Typography variant="body2" sx={{ mt: 2, color: 'text.secondary' }}>
                {notice}
              </Typography>
            )}
          </Paper>

          {/* The bar itself only appears once a request is slow enough for a
              spinner to mean anything; the live region above carries the state. */}
          <Box sx={{ mb: showProgress ? 2 : 0 }}>
            {showProgress && <LinearProgress aria-label="Updating prediction" />}
          </Box>
          {/* ONE banner for one problem. A prediction that could not be
              fetched and a team list that could not be fetched are the same
              service being down, and showing both would read as two faults.
              The prediction error wins when there is one, because it names the
              question that went unanswered; the team-list error is what a
              reader sees when nothing has been asked for yet, which is exactly
              the cold landing state that used to look healthy. Try again
              retries both, because either one may be the one that failed. */}
          <ServiceErrorAlert
            message={error || teamsError}
            onRetry={() => { refetch(); refetchTeams(); }}
          />

          {!homeCode || !awayCode ? (
            <Paper variant="outlined" sx={{ p: 4, textAlign: 'center' }}>
              <Typography variant="body1" sx={{ color: 'text.secondary' }}>
                Pick a home and an away team to see a prediction and the reasoning behind it.
              </Typography>
            </Paper>
          ) : null}

          {/* The first answer used to arrive into an empty page: between picking
              the second team and the response landing there was a 4px bar and
              nothing else, then the whole result appeared at full height. This
              holds the space the answer will occupy so the page does not jump,
              and it only shows on a COLD load, because a refetch already has the
              previous result on screen to dim. */}
          {!data && !error && loading && homeCode && awayCode && (
            <Paper variant="outlined" sx={{ p: 3 }} aria-hidden="true">
              <Skeleton variant="text" width="45%" height={40} />
              <Skeleton variant="rectangular" height={44} sx={{ my: 2, borderRadius: 1 }} />
              <Skeleton variant="text" width="70%" />
              <Skeleton variant="text" width="60%" />
            </Paper>
          )}

          <ErrorBoundary label="The prediction">
            {ready && (
              <Fade in timeout={reduceMotion ? 0 : undefined}>
                {/* Keep the previous result visible while refetching rather than
                    blanking. 0.7 rather than 0.55, which put body text at 3.69:1. */}
                <Box sx={{ opacity: loading ? 0.7 : 1,
                           transition: reduceMotion ? 'none' : 'opacity 120ms' }}>
                  {outCount > 0 && (
                    <Alert severity="info" sx={{ mb: 2 }}>
                      {whatIfSentence(outCount, fromLink)}
                    </Alert>
                  )}

                  {/* The honesty half of the date control. A date the state
                      cannot measure rest for must produce a sentence, not a
                      blank where a day count was, and the sentences are the
                      server's own so the two cannot drift apart. */}
                  {scheduleNotes.messages.length > 0 && (
                    <Alert severity="warning" sx={{ mb: 2 }}>
                      {scheduleNotes.messages.map((m) => (
                        <Typography key={m.code + m.message} variant="body2"
                                    sx={{ '& + &': { mt: 1 } }}>
                          {m.message}
                        </Typography>
                      ))}
                    </Alert>
                  )}

                  {/* Said above the result, not under it: the reader has to
                      know this matchup is an example BEFORE they read a number
                      as an answer to a question they did not ask. */}
                  {isExample && (
                    <Typography variant="body2" sx={{ mb: 1, color: 'text.secondary' }}>
                      <Box component="span" sx={{ fontWeight: 700 }}>Example matchup.</Box>
                      {' '}The page opens on a worked prediction rather than an empty form.
                      Change either team above to ask about another game.
                    </Typography>
                  )}

                  <Paper variant="outlined" sx={{ p: 3, mb: 3 }}>
                    <ProbabilitySplitBar prediction={data} colors={colors} />
                    <BucketCheck prediction={data} coveragePayload={coverage} />
                    <EvidenceSummary prediction={data} payloads={payloads}
                                     onShowDetail={showEvidence} />
                    <CopySummaryButton prediction={data} forcedOut={forcedOut} />
                  </Paper>

                  <Paper variant="outlined" ref={evidenceRef}>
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
                      {/* Keyed by tab. Without a key this is the same element
                          across a tab change, so React keeps its state, and a
                          boundary that had caught an error on one tab went on
                          showing the error on a healthy tab, under a label
                          interpolated from the tab now selected. The key makes
                          a tab change a remount, which is also the only way to
                          clear a caught error at all. */}
                      <ErrorBoundary key={tab} label={`The ${TAB_LABELS[tab]} panel`}>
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
                                             onToggleOut={toggleOut} onResetSide={resetSide}
                                             fromLink={fromLink} />
                        )}
                        {tab === 2 && (
                          <ModelHonestyPanel prediction={data} payloads={payloads} />
                        )}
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
    </ThemeProvider>
  );
}
