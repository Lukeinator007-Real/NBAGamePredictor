import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import App from './App';
import sample from './lib/samplePrediction';
import { wholePercentPair } from './lib/predictionFields';
import { allTeams } from './lib/teamColors';

/**
 * The probability on screen, derived from the fixture instead of typed here.
 *
 * `samplePrediction` is generated from a captured POST /api/predict body. The
 * captured matchup is Boston at home to Denver, which is a toss-up, and these
 * tests used to look for `58%`: a number from the hand-written fixture that
 * had drifted from the server and that no served payload has ever carried.
 * Reading it out of the artifact means the next regeneration moves it rather
 * than breaking the suite again. `wholePercentPair` is the same rule the page
 * rounds by, so this is the figure as a reader sees it.
 *
 * The team names, the player names and the dates below stay literal: they say
 * which capture this is, not what the model measured.
 */
const WHOLE = wholePercentPair(sample.probability.home, sample.probability.away);
const HOME_PCT = `${WHOLE.home}%`;

/**
 * The team list as GET /api/teams answers it, for all 30 teams.
 *
 * Built from the same static table the pickers draw their names from, so this
 * cannot fall behind the set of teams the app knows. The records and the ranks
 * are made up, and that is the point: the app must print what the SERVICE
 * said, so a figure a test can recognise has to come from here rather than
 * from anything the front end could have invented on its own.
 */
const TEAMS_BODY = {
  teams: allTeams().map((t, i) => ({
    code: t.team,
    team_id: 1610612737 + i,
    full_name: t.full_name,
    record: { w: 30 - i, l: i + 1 },
    elo: 1600 - i,
    elo_rank: i + 1,
    talent: 1.5,
  })),
  as_of: '2025-12-07',
};

/**
 * A fetch that answers by path.
 *
 * The app asks the service for its model card, its coverage artifact and its
 * team list on mount, independently of any matchup, so a mock that answers
 * everything with a prediction payload no longer resembles the server.
 * /api/predict gets the body here and /api/teams gets the list the real route
 * always serves; everything else 404s, which is the normal answer from a
 * bundle that predates those artifacts.
 */
function mockFetchOnce(body, ok = true) {
  global.fetch = jest.fn((url, init) => {
    if (String(url).includes('/api/teams')) {
      return Promise.resolve({ ok: true, status: 200,
                               json: () => Promise.resolve(TEAMS_BODY) });
    }
    if (!String(url).includes('/api/predict')) {
      return Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) });
    }
    return Promise.resolve({
      ok,
      status: ok ? 200 : 500,
      json: () => Promise.resolve(withAppliedEcho(body, init)),
    });
  });
}

/**
 * Answer like the server does about which overrides it applied.
 *
 * The what-if notice is driven by the server's own `overrides.applied`, not by
 * what this client asked for, because an id on no roster in the served build
 * sits nobody. A static captured body always reports none applied, so a test
 * that ticks a box would never see the notice even though the real server
 * echoes the id straight back. This echoes a valid request the same way.
 *
 * A test that is simulating an IGNORED override sets `fully_applied: false`
 * itself and keeps control of the whole block.
 */
function withAppliedEcho(body, init) {
  if (!body || (body.overrides && body.overrides.fully_applied === false)) return body;
  let sent = {};
  try {
    sent = (JSON.parse((init && init.body) || '{}').overrides) || {};
  } catch (e) {
    sent = {};
  }
  const list = (key) => (Array.isArray(sent[key]) ? sent[key] : []);
  return {
    ...body,
    overrides: {
      fully_applied: true,
      applied: { homeUnavailable: list('homeUnavailable'),
                 awayUnavailable: list('awayUnavailable') },
      ignored: {
        unknown_keys: [],
        unmatched_player_ids: { homeUnavailable: [], awayUnavailable: [] },
      },
      known_keys: ['homeUnavailable', 'awayUnavailable'],
    },
  };
}

/** Only the requests for a prediction, which is what these tests are about. */
function predictCalls() {
  return global.fetch.mock.calls.filter(([url]) => String(url).includes('/api/predict'));
}

/** The JSON body of the first prediction request. */
function firstPredictBody() {
  return JSON.parse(predictCalls()[0][1].body);
}

afterEach(() => { delete global.fetch; });

// The app mirrors the matchup and the overrides into the address bar, and jsdom
// keeps one URL for the whole file, so without this each test would inherit the
// previous test's matchup and marked-out players through the query string.
beforeEach(() => { window.history.replaceState(null, '', '/'); });

test('the page lands on a worked example rather than an empty form', async () => {
  // THE CHANGE. The first screen was a heading, a block of caution text, two
  // empty dropdowns and "Pick a home and an away team", so nothing had
  // happened and nothing would until the reader made two choices. It also
  // meant a visitor who never picked a team never saw the staleness
  // disclosure, which lives on the result.
  mockFetchOnce(sample);
  render(<App />);
  expect(screen.getByRole('heading', { name: 'NBA Game Predictor' })).toBeInTheDocument();
  // One request, for the example matchup, down the ordinary serving path.
  await waitFor(() => expect(predictCalls().length).toBe(1));
  const body = firstPredictBody();
  expect(body.homeTeam).toBe('bos');
  expect(body.awayTeam).toBe('den');
  // A real probability from that response, not a number this page could have
  // invented, and the staleness sentence beside it.
  expect(await screen.findByText(HOME_PCT)).toBeInTheDocument();
  expect(screen.getByText(/Team and roster data/)).toBeInTheDocument();
  // And it says what it is, above the number, so the reader does not take it
  // for an answer to a question they asked.
  expect(screen.getByText('Example matchup.')).toBeInTheDocument();
  expect(screen.getByText(/Change either team above/)).toBeInTheDocument();
  expect(screen.queryByText(/Pick a home and an away team/)).toBeNull();
});

test('the example is not written into the address bar', async () => {
  // The URL means "what the reader chose". Writing the example into it would
  // make a reload land on a matchup the reader appears to have picked, and
  // would put a matchup nobody asked for into every copied link.
  mockFetchOnce(sample);
  render(<App />);
  await screen.findByText(HOME_PCT);
  expect(window.location.search).toBe('');
});

test('changing a team makes the page the reader\'s own question', async () => {
  mockFetchOnce(sample);
  render(<App />);
  await screen.findByText(HOME_PCT);
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /home team/i }));
  fireEvent.click(screen.getByRole('option', { name: new RegExp('^Atlanta Hawks') }));
  await waitFor(() => expect(window.location.search).toBe('?home=atl&away=den'));
  expect(screen.queryByText('Example matchup.')).toBeNull();
});

test('picking both teams renders the verdict with its date', async () => {
  mockFetchOnce(sample);
  render(<App />);

  fireEvent.mouseDown(screen.getByRole('combobox', { name: /home team/i }));
  fireEvent.click(screen.getByRole('option', { name: new RegExp('^Boston Celtics') }));
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /away team/i }));
  fireEvent.click(screen.getByRole('option', { name: new RegExp('^Denver Nuggets') }));

  await waitFor(() => expect(predictCalls().length).toBeGreaterThan(0));
  expect(await screen.findByText(HOME_PCT)).toBeInTheDocument();
  expect(screen.getByText(/Prediction for Dec 7, 2025/)).toBeInTheDocument();
  // The server's own verdict string, read from the capture. Naming a tier here
  // would pin which band Boston-Denver falls in on the promoted build, which
  // moved with holdout opening 6 and is not what this test is about.
  expect(screen.getByText(sample.probability.pick_strength.text)).toBeInTheDocument();
});

test('the tabs are wired to a panel', async () => {
  mockFetchOnce(sample);
  render(<App />);
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /home team/i }));
  fireEvent.click(screen.getByRole('option', { name: new RegExp('^Boston Celtics') }));
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /away team/i }));
  fireEvent.click(screen.getByRole('option', { name: new RegExp('^Denver Nuggets') }));

  const why = await screen.findByRole('tab', { name: 'Why' });
  expect(why).toHaveAttribute('aria-controls', 'panel-0');
  const panel = screen.getByRole('tabpanel');
  expect(panel).toHaveAttribute('aria-labelledby', 'tab-0');

  fireEvent.click(screen.getByRole('tab', { name: 'Players' }));
  expect(screen.getByRole('tabpanel')).toHaveAttribute('aria-labelledby', 'tab-1');
  // The rotation ratings as the chip prints them, read out of the fixture.
  expect(await screen.findByText(`rating ${sample.rotation.home.talent.toFixed(2)} `
    + `against ${sample.rotation.away.talent.toFixed(2)}`)).toBeInTheDocument();
});

test('a fast response never shows the progress bar', async () => {
  mockFetchOnce(sample);
  render(<App />);
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /home team/i }));
  fireEvent.click(screen.getByRole('option', { name: new RegExp('^Boston Celtics') }));
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /away team/i }));
  fireEvent.click(screen.getByRole('option', { name: new RegExp('^Denver Nuggets') }));
  await waitFor(() => expect(predictCalls().length).toBeGreaterThan(0));
  expect(screen.queryByRole('progressbar')).toBeNull();
});

const clone = (x) => JSON.parse(JSON.stringify(x));

/** A fetch whose behaviour the test can change between calls. */
function mockFetchControlled(state) {
  global.fetch = jest.fn((url) => {
    if (String(url).includes('/api/teams')) {
      return Promise.resolve({ ok: true, status: 200,
                               json: () => Promise.resolve(TEAMS_BODY) });
    }
    if (!String(url).includes('/api/predict')) {
      return Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) });
    }
    if (state.fail) return Promise.reject(new TypeError('Failed to fetch'));
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(state.body) });
  });
}

function pickBosDen() {
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /home team/i }));
  fireEvent.click(screen.getByRole('option', { name: new RegExp('^Boston Celtics') }));
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /away team/i }));
  fireEvent.click(screen.getByRole('option', { name: new RegExp('^Denver Nuggets') }));
}

/** The sample with enough home players to reach the four-absence cap. */
function withDeepBench() {
  const body = clone(sample);
  const extra = ['Kristaps Porzingis', 'Al Horford', 'Luke Kornet', 'Drew Peterson'];
  extra.forEach((name, i) => {
    body.players.push({
      person_id: 110 + i, name, side: 'home', team_id: 1610612738,
      exp_minutes: 24 - i, minute_share: 0.12, participation_rate: 1.0,
      gs36: 10 - i, pm36: 2.0, contribution: 1.5, status: 'projected_in_rotation',
    });
  });
  return body;
}

describe('a changed probability is announced, not only the loading state', () => {
  test('the live region carries both teams, both numbers and the verdict', async () => {
    mockFetchOnce(sample);
    render(<App />);
    pickBosDen();
    await screen.findByText(HOME_PCT);
    const spoken = screen.getAllByRole('status').map((r) => r.textContent).join(' | ');
    // Spoken as whole percentages, the same two the bar draws.
    expect(spoken).toContain(`Boston Celtics ${WHOLE.home} percent at home`);
    expect(spoken).toContain(`Denver Nuggets ${WHOLE.away} percent`);
    // The server's own verdict string, verbatim. The live region used to
    // reassemble "word: team" from the parts, which named a pick on a toss-up;
    // the toss-up case itself is covered in ProbabilitySplitBar.test.js and in
    // shareText.test.js, where the probability can be set to produce one.
    expect(spoken).toContain(sample.probability.pick_strength.text);
  });

  test('the regions exist before they have anything to say', () => {
    mockFetchOnce(sample);
    render(<App />);
    // A live region injected together with its text is routinely missed by
    // assistive tech, so both must be mounted on the empty state too.
    expect(screen.getAllByRole('status')).toHaveLength(2);
  });

  test('an extrapolated answer is announced as an extrapolation', async () => {
    const body = clone(sample);
    body.probability.calibrated = false;
    mockFetchOnce(body);
    render(<App />);
    pickBosDen();
    await screen.findByText(HOME_PCT);
    const spoken = screen.getAllByRole('status').map((r) => r.textContent).join(' | ');
    expect(spoken).toMatch(/extrapolation, not a calibrated probability/);
  });
});

describe('a stale prediction cannot sit under a different matchup', () => {
  test('a failed request for a new matchup drops the old number', async () => {
    const state = { body: sample, fail: false };
    mockFetchControlled(state);
    render(<App />);
    pickBosDen();
    expect(await screen.findByText(HOME_PCT)).toBeInTheDocument();

    state.fail = true;
    fireEvent.mouseDown(screen.getByRole('combobox', { name: /home team/i }));
    fireEvent.click(screen.getByRole('option', { name: new RegExp('^Atlanta Hawks') }));

    await waitFor(() => expect(screen.queryByText(HOME_PCT)).toBeNull());
    expect(screen.getByText(/Could not reach the prediction service/)).toBeInTheDocument();
    expect(screen.queryByText('Boston Celtics')).toBeNull();
  });

  test('a failed override refetch for the SAME matchup keeps the number on screen', async () => {
    const state = { body: withDeepBench(), fail: false };
    mockFetchControlled(state);
    render(<App />);
    pickBosDen();
    expect(await screen.findByText(HOME_PCT)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Players' }));
    state.fail = true;
    fireEvent.click(await screen.findByRole('checkbox', { name: /mark Payton Pritchard/ }));

    await screen.findByText(/Could not reach the prediction service/);
    // Same two teams, one tick out of date, so dimming it is right and
    // blanking it would be a worse answer than the slightly stale one.
    expect(screen.getByText(HOME_PCT)).toBeInTheDocument();
  });
});

describe('the override is capped at four absences per side', () => {
  test('the fifth tick is refused, explained, and the remaining boxes go disabled', async () => {
    mockFetchOnce(withDeepBench());
    render(<App />);
    pickBosDen();
    await screen.findByText(HOME_PCT);
    fireEvent.click(screen.getByRole('tab', { name: 'Players' }));

    const four = ['Payton Pritchard', 'Kristaps Porzingis', 'Al Horford', 'Luke Kornet'];
    for (let i = 0; i < four.length; i += 1) {
      // eslint-disable-next-line no-await-in-loop
      const box = await screen.findByRole('checkbox', { name: new RegExp(`mark ${four[i]}`) });
      fireEvent.click(box);
    }

    expect(await screen.findByText(/Four is the most absences/)).toBeInTheDocument();
    const fifth = screen.getByRole('checkbox', { name: /mark Drew Peterson/ });
    expect(fifth).toBeDisabled();
    fireEvent.click(fifth);
    expect(screen.queryByRole('button', { name: /put Drew Peterson back/i })).toBeNull();
    expect(screen.getByText(/Marked out by you \(4 of 4\)/)).toBeInTheDocument();
  });

  test('a player already marked out can always be put back', async () => {
    mockFetchOnce(withDeepBench());
    render(<App />);
    pickBosDen();
    await screen.findByText(HOME_PCT);
    fireEvent.click(screen.getByRole('tab', { name: 'Players' }));
    const first = await screen.findByRole('checkbox', { name: /mark Payton Pritchard/ });
    fireEvent.click(first);
    expect(await screen.findByRole('checkbox', { name: /mark Payton Pritchard/ })).toBeEnabled();
  });

  test('an active override is labelled as a what-if above the verdict', async () => {
    mockFetchOnce(withDeepBench());
    render(<App />);
    pickBosDen();
    await screen.findByText(HOME_PCT);
    fireEvent.click(screen.getByRole('tab', { name: 'Players' }));
    fireEvent.click(await screen.findByRole('checkbox', { name: /mark Payton Pritchard/ }));
    expect(await screen.findByText(/What-if scenario: 1 player marked out by you/))
      .toBeInTheDocument();
  });
});

describe('changing a team says so rather than silently discarding the overrides', () => {
  test('the cleared side is announced', async () => {
    mockFetchOnce(withDeepBench());
    render(<App />);
    pickBosDen();
    await screen.findByText(HOME_PCT);
    fireEvent.click(screen.getByRole('tab', { name: 'Players' }));
    fireEvent.click(await screen.findByRole('checkbox', { name: /mark Payton Pritchard/ }));
    await screen.findByText(/What-if scenario/);

    fireEvent.mouseDown(screen.getByRole('combobox', { name: /home team/i }));
    fireEvent.click(screen.getByRole('option', { name: new RegExp('^Atlanta Hawks') }));

    await waitFor(() => {
      const spoken = screen.getAllByRole('status').map((r) => r.textContent).join(' | ');
      expect(spoken).toMatch(/players you had marked out for that side are back in/);
    });
  });
});

describe('the matchup and the overrides live in the URL', () => {
  test('a pasted link reproduces the prediction with no picker interaction', async () => {
    window.history.replaceState(null, '', '/?home=bos&away=den');
    mockFetchOnce(sample);
    render(<App />);
    await waitFor(() => expect(predictCalls().length).toBeGreaterThan(0));
    const body = firstPredictBody();
    expect(body.homeTeam).toBe('bos');
    expect(body.awayTeam).toBe('den');
    expect(await screen.findByText(HOME_PCT)).toBeInTheDocument();
  });

  test('a what-if line-up in the link is restored and sent to the API', async () => {
    window.history.replaceState(null, '', '/?home=bos&away=den&out_home=1630202');
    mockFetchOnce(withDeepBench());
    render(<App />);
    await waitFor(() => expect(predictCalls().length).toBeGreaterThan(0));
    const body = firstPredictBody();
    expect(body.overrides).toEqual({ homeUnavailable: [1630202], awayUnavailable: [] });
    // Restored from a link, so the scenario is the link's, not the reader's.
    expect(await screen.findByText(/What-if scenario: 1 player marked out in this link/))
      .toBeInTheDocument();
    expect(screen.queryByText(/marked out by you/)).toBeNull();
  });

  test('picking two teams writes them into the address bar', async () => {
    mockFetchOnce(sample);
    render(<App />);
    // Away first, so neither choice is the example's own team and both halves
    // of the address are written by a real pick.
    fireEvent.mouseDown(screen.getByRole('combobox', { name: /away team/i }));
    fireEvent.click(screen.getByRole('option', { name: new RegExp('^Atlanta Hawks') }));
    fireEvent.mouseDown(screen.getByRole('combobox', { name: /home team/i }));
    fireEvent.click(screen.getByRole('option', { name: new RegExp('^Denver Nuggets') }));
    await waitFor(() => expect(window.location.search).toBe('?home=den&away=atl'));
  });

  test('a marked-out player reaches the address bar too', async () => {
    mockFetchOnce(withDeepBench());
    render(<App />);
    pickBosDen();
    await screen.findByText(HOME_PCT);
    fireEvent.click(screen.getByRole('tab', { name: 'Players' }));
    fireEvent.click(await screen.findByRole('checkbox', { name: /mark Payton Pritchard/ }));
    await waitFor(() => expect(window.location.search)
      .toBe('?home=bos&away=den&out_home=1630202'));
  });

  test('a link naming a team this build does not know lands on the empty state', () => {
    window.history.replaceState(null, '', '/?home=zzz&away=den');
    mockFetchOnce(sample);
    render(<App />);
    expect(screen.getByText(/Pick a home and an away team/)).toBeInTheDocument();
    expect(predictCalls()).toHaveLength(0);
  });
});

describe('what the product is, said before any number appears', () => {
  test('the caveat and the helpline are on the landing screen', () => {
    mockFetchOnce(sample);
    render(<App />);
    expect(screen.getByText(/never been scored against a betting line/)).toBeInTheDocument();
    expect(screen.getByText(/Nothing here is betting advice/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /ncpgambling.org/ }))
      .toHaveAttribute('href', 'https://ncpgambling.org/help-treatment/');
  });

  /**
   * THE CONSTRAINT ON COLLAPSING THAT BLOCK.
   *
   * The 2026-11-23 report records that the gambling disclaimers and the
   * helpline being unconditional and above the fold is most of the mitigation
   * this product has for gambling-adjacent exposure, and that the exposure
   * grows the moment the thing is reachable from outside this laptop. The
   * block is now collapsible, because on a phone it cost the entire first
   * screen. So what may and may not be behind the control is pinned here
   * rather than left to the next person's judgement: the two lines below must
   * be VISIBLE with nothing opened, which is a stronger claim than being in
   * the document.
   */
  test('collapsing the block does not take the helpline or the advice line with it', () => {
    mockFetchOnce(sample);
    render(<App />);
    expect(screen.getByText(/Nothing here is betting advice/)).toBeVisible();
    expect(screen.getByText(/National Council on Problem/)).toBeVisible();
    expect(screen.getByText(/1-800-697-3738/)).toBeVisible();
    expect(screen.getByRole('link', { name: /ncpgambling.org/ })).toBeVisible();
  });

  test('every word of the longer caveat is kept, one control away', () => {
    mockFetchOnce(sample);
    render(<App />);
    const opener = screen.getByRole('button', { name: /more about what this is/i });
    expect(opener).toHaveAttribute('aria-expanded', 'false');
    // Present but not shown, which is what collapsed means. Nothing was cut.
    const longer = screen.getByText(/It is not a forecast of what will happen\./);
    expect(longer).toHaveTextContent('never been scored against a betting line');
    expect(longer).toHaveTextContent('even its strongest calls lose often');
    expect(longer).not.toBeVisible();

    fireEvent.click(opener);
    expect(opener).toHaveAttribute('aria-expanded', 'true');
    expect(longer).toBeVisible();
  });

  test('the helpline number itself is pinned, both the word and the digits', () => {
    // The href was asserted and the NUMBER was not, so the one safety-relevant
    // string in the product was the one thing nothing held in place. NCPG
    // changed the number it publishes during 2025 and New Jersey reclaimed the
    // old 1-800-GAMBLER, so a careless edit back to it would point a reader in
    // distress at the wrong service. Verified against
    // https://ncpgambling.org/help-treatment/ on 2026-11-18: the published
    // National Problem Gambling Helpline is 1-800-MY-RESET, and MY-RESET keys
    // as 697-3738.
    mockFetchOnce(sample);
    render(<App />);
    const block = screen.getByText(/National Council on Problem/);
    expect(block.textContent).toContain('1-800-MY-RESET');
    expect(block.textContent).toContain('1-800-697-3738');
    expect(block.textContent).not.toContain('GAMBLER');
    expect(document.body.textContent).not.toContain('1-800-GAMBLER');
  });

  test('it survives an error, which is when the old footer version vanished', async () => {
    global.fetch = jest.fn(() => Promise.reject(new TypeError('Failed to fetch')));
    render(<App />);
    pickBosDen();
    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(screen.getByText(/never been scored against a betting line/)).toBeInTheDocument();
  });
});

describe('the missing-news caveat sits with the number it qualifies', () => {
  test('it is on the verdict card, not two taps away on another tab', async () => {
    mockFetchOnce(sample);
    render(<App />);
    pickBosDen();
    await screen.findByText(HOME_PCT);
    expect(screen.getByText(/No injury or lineup news is in this/)).toBeInTheDocument();
  });
});

describe('swapping home and away', () => {
  test('the teams change places and the swap is announced', async () => {
    // From a link, so the matchup is the reader's own and is in the address
    // bar from the first paint rather than being the page's example.
    window.history.replaceState(null, '', '/?home=bos&away=den');
    mockFetchOnce(sample);
    render(<App />);
    await screen.findByText(HOME_PCT);
    expect(window.location.search).toBe('?home=bos&away=den');

    fireEvent.click(screen.getByRole('button', { name: /swap sides/i }));
    await waitFor(() => expect(window.location.search).toBe('?home=den&away=bos'));
    // Twice: once in the live region that announces it, once on screen for a
    // reader who is looking at the page rather than listening to it.
    expect(screen.getAllByText(/Home and away swapped/)).toHaveLength(2);
  });

  test('there is nothing to swap until both teams are chosen', () => {
    // A link carrying one usable code is the state with half a matchup: the
    // example deliberately does not fill the other side in, because that
    // would answer a question the sender did not ask.
    window.history.replaceState(null, '', '/?home=bos');
    mockFetchOnce(sample);
    render(<App />);
    expect(screen.getByRole('button', { name: /swap sides/i })).toBeDisabled();
  });
});

describe('a failed request can be retried from the page', () => {
  test('the retry asks again and the answer replaces the error', async () => {
    let asked = 0;
    global.fetch = jest.fn((url) => {
      if (String(url).includes('/api/teams')) {
        return Promise.resolve({ ok: true, status: 200,
                                 json: () => Promise.resolve(TEAMS_BODY) });
      }
      if (!String(url).includes('/api/predict')) {
        return Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) });
      }
      asked += 1;
      if (asked === 1) return Promise.reject(new TypeError('Failed to fetch'));
      return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(sample) });
    });
    render(<App />);
    pickBosDen();
    expect(await screen.findByRole('alert')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /try again/i }));
    expect(await screen.findByText(HOME_PCT)).toBeInTheDocument();
    expect(screen.queryByRole('alert')).toBeNull();
    expect(asked).toBe(2);
  });
});

describe('the tipoff date reaches the API and is honest about what it bought', () => {
  test('no date chosen sends no gameDate, which is the shipped behaviour', async () => {
    window.history.replaceState(null, '', '/?home=bos&away=den');
    mockFetchOnce(sample);
    render(<App />);
    await screen.findByText(HOME_PCT);
    expect(firstPredictBody()).not.toHaveProperty('gameDate');
    expect(window.location.search).toBe('?home=bos&away=den');
  });

  test('choosing a date sends it, so D_rest and D_b2b stop being dead', async () => {
    mockFetchOnce(sample);
    render(<App />);
    pickBosDen();
    await screen.findByText(HOME_PCT);

    fireEvent.change(screen.getByLabelText(/tipoff date/i), { target: { value: '2025-12-08' } });
    await waitFor(() => expect(predictCalls().length).toBeGreaterThan(1));
    const last = JSON.parse(predictCalls()[predictCalls().length - 1][1].body);
    expect(last.gameDate).toBe('2025-12-08');
    expect(last.homeTeam).toBe('bos');
    // And it travels in the link, so a shared page shows the same game.
    await waitFor(() => expect(window.location.search)
      .toBe('?home=bos&away=den&date=2025-12-08'));
  });

  test('a date restored from a link is sent on the first request', async () => {
    window.history.replaceState(null, '', '/?home=bos&away=den&date=2025-12-09');
    mockFetchOnce(sample);
    render(<App />);
    await waitFor(() => expect(predictCalls().length).toBeGreaterThan(0));
    expect(firstPredictBody().gameDate).toBe('2025-12-09');
    expect(screen.getByLabelText(/tipoff date/i)).toHaveValue('2025-12-09');
  });

  test('clearing the date goes back to sending none', async () => {
    window.history.replaceState(null, '', '/?home=bos&away=den&date=2025-12-09');
    mockFetchOnce(sample);
    render(<App />);
    await screen.findByText(HOME_PCT);

    fireEvent.click(screen.getByRole('button', { name: /clear date/i }));
    await waitFor(() => expect(window.location.search).toBe('?home=bos&away=den'));
    const last = JSON.parse(predictCalls()[predictCalls().length - 1][1].body);
    expect(last).not.toHaveProperty('gameDate');
  });

  test('a date the state cannot measure says so instead of printing a number', async () => {
    // The defect this control had to wait for: a clamped date used to come back
    // as a confident zero-rest both-sides back-to-back. The API now reports it,
    // and the page must repeat what the API said.
    const body = clone(sample);
    body.matchup.game_date_supplied = true;
    body.matchup.game_date_clamped = true;
    body.matchup.game_date_requested = '2025-11-01 00:00:00';
    body.matchup.home.rest_days = null;
    body.matchup.home.rest_assumed = true;
    body.matchup.away.rest_days = null;
    body.matchup.away.rest_assumed = true;
    body.schedule = { assumed: true, source: 'assumed_neutral' };
    body.warnings = [{
      code: 'game_date_clamped',
      message: 'the requested tipoff 2025-11-01 is earlier than the team state this '
        + 'build can serve, so rest is reported as NOT measured.',
    }];
    mockFetchOnce(body);
    render(<App />);
    pickBosDen();
    await screen.findByText(HOME_PCT);

    expect(await screen.findByText(/earlier than the team state/)).toBeInTheDocument();
    // And no day count anywhere, which was the thing that could not ship.
    expect(screen.queryByText(/Days of rest/)).toBeNull();
  });

  test('a stale player layer warning from the server is shown too', async () => {
    const body = clone(sample);
    body.matchup.game_date_supplied = true;
    body.schedule = { assumed: false, source: 'derived_from_last_played_game' };
    body.player_layer = { stale_across_season_boundary: true, reasons: ['x'] };
    body.warnings = [{
      code: 'player_layer_carried_forward',
      message: 'the player layer for Boston Celtics was built from season 2025, and the '
        + 'requested tipoff falls in season 2026',
    }];
    mockFetchOnce(body);
    render(<App />);
    pickBosDen();
    await screen.findByText(HOME_PCT);
    expect(await screen.findByText(/built from season 2025/)).toBeInTheDocument();
  });

  test('an override the server could not apply is shown, not hidden behind the number',
    async () => {
      // THE DEFECT. An unrecognised override key, or a player id on no roster
      // here, returned 200 with the BASELINE probability. A hand-edited or
      // shared what-if link therefore rendered a confident number as the
      // answer to a question the server had declined to answer, and the page
      // said nothing. The server now reports it and the page has to show it.
      const body = clone(sample);
      body.overrides = {
        fully_applied: false,
        applied: { homeUnavailable: [], awayUnavailable: [] },
        ignored: {
          unknown_keys: ['homeOut'],
          unmatched_player_ids: { homeUnavailable: [], awayUnavailable: [] },
        },
        known_keys: ['homeUnavailable', 'awayUnavailable'],
      };
      body.warnings = [{
        code: 'override_key_unknown',
        message: 'the overrides object carries a key this build does not read, homeOut, '
          + 'so it was ignored and the probability shown does not contain it.',
        key: 'homeOut',
      }];
      mockFetchOnce(body);
      render(<App />);
      pickBosDen();
      await screen.findByText(HOME_PCT);
      expect(await screen.findByText(/does not contain it/)).toBeInTheDocument();
    });

  test('a player the server could not sit is named on screen', async () => {
    const body = clone(sample);
    body.overrides = {
      fully_applied: false,
      applied: { homeUnavailable: [], awayUnavailable: [] },
      ignored: {
        unknown_keys: [],
        unmatched_player_ids: { homeUnavailable: [99999999], awayUnavailable: [] },
      },
      known_keys: ['homeUnavailable', 'awayUnavailable'],
    };
    body.warnings = [{
      code: 'override_player_not_on_roster',
      message: 'homeUnavailable asked to sit 99999999, which no player on the Boston '
        + 'Celtics roster in this snapshot matches, so nobody was sat for it.',
      side: 'home',
      player_ids: [99999999],
    }];
    mockFetchOnce(body);
    render(<App />);
    pickBosDen();
    await screen.findByText(HOME_PCT);
    expect(await screen.findByText(/nobody was sat for it/)).toBeInTheDocument();
  });

  test('a what-if the server did not run is not announced as one', async () => {
    // The page used to count the ids in the link, so a stale or cross-team
    // shared link put "1 player marked out in this link" directly above the
    // server's own warning that nobody had been sat, and above a probability
    // with the full roster playing. Three statements, two of them false.
    const body = clone(sample);
    body.overrides = {
      fully_applied: false,
      applied: { homeUnavailable: [], awayUnavailable: [] },
      ignored: {
        unknown_keys: [],
        unmatched_player_ids: { homeUnavailable: [99999999], awayUnavailable: [] },
      },
      known_keys: ['homeUnavailable', 'awayUnavailable'],
    };
    body.warnings = [{
      code: 'override_player_not_on_roster',
      message: 'nobody was sat for it and the probability shown is the one without that '
        + 'change.',
      side: 'home',
      player_ids: [99999999],
    }];
    mockFetchOnce(body);
    window.history.replaceState({}, '', '/?home=bos&away=den&out_home=99999999');
    render(<App />);
    await screen.findByText(HOME_PCT);
    expect(await screen.findByText(/nobody was sat for it/)).toBeInTheDocument();
    expect(screen.queryByText(/What-if scenario/)).toBeNull();
  });
});

describe('a caught error does not follow the reader to a healthy tab', () => {
  test('a tab change clears the panel error instead of relabelling it', async () => {
    // The per-panel boundary had no key, so it was the same element across a
    // tab change and kept its caught error, while its label interpolated the
    // tab now selected. A reader who hit a malformed payload on one tab was
    // told the next, healthy tab was broken too, and there was no way back
    // except the boundary's own Try again.
    const broken = clone(sample);
    broken.players = {};
    mockFetchOnce(broken);
    const logged = jest.spyOn(console, 'error').mockImplementation(() => {});
    try {
      render(<App />);
      pickBosDen();
      await screen.findByText(HOME_PCT);

      fireEvent.click(screen.getByRole('tab', { name: 'Players' }));
      expect(await screen.findByText(/The Players panel could not be displayed/))
        .toBeInTheDocument();

      fireEvent.click(screen.getByRole('tab', { name: 'How reliable?' }));
      expect(screen.queryByText(/could not be displayed/)).toBeNull();
      expect(screen.getByRole('heading', { name: /How good is this model/ }))
        .toBeInTheDocument();
    } finally {
      logged.mockRestore();
    }
  });
});

describe('a team is one colour everywhere', () => {
  /** '#007A33' as jsdom reports it back. */
  const asRgb = (hex) => {
    const n = parseInt(hex.slice(1), 16);
    /* eslint-disable no-bitwise */
    return `rgb(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255})`;
    /* eslint-enable no-bitwise */
  };

  test('the picker disc draws the same fill the bar is drawn with', async () => {
    // TeamPicker read primary_color straight out of the team table while every
    // chart resolved the same team through matchupColors, which rejects a
    // near-ink fill and substitutes the secondary. For 9 of the 30 teams the
    // disc was a different colour from that team's own bar, and for Utah
    // against Milwaukee the two teams' colours swapped places.
    mockFetchOnce(sample);
    render(<App />);
    pickBosDen();
    await screen.findByText(HOME_PCT);
    // The second rect in the split bar is the home fill drawn over the away
    // one; the first is the away fill behind it.
    const rects = Array.from(document.querySelectorAll('svg[role="img"] rect'));
    const homeFill = rects[1].getAttribute('fill');
    const awayFill = rects[0].getAttribute('fill');
    expect(window.getComputedStyle(screen.getByText('BOS', { selector: 'div' })).backgroundColor)
      .toBe(asRgb(homeFill));
    expect(window.getComputedStyle(screen.getByText('DEN', { selector: 'div' })).backgroundColor)
      .toBe(asRgb(awayFill));
  });
});

describe('the landing page notices that the service is down', () => {
  /**
   * THE DEFECT. The team names in the pickers are a static import, so with the
   * backend stopped, which is the exact order a stranger starts things in, the
   * landing page rendered its header, its disclaimer and both pickers filled
   * with all 30 teams and showed no error of any kind. A regex for
   * "could not reach|unavailable|error|offline" over the whole rendered body
   * returned false. Nothing on the page was asking the service anything that
   * it would admit had failed, so the page looked healthy against a service
   * that was not running, and a visitor concluded the app was broken rather
   * than that one process was down.
   */
  test('an unreachable service is reported before any team is picked', async () => {
    global.fetch = jest.fn(() => Promise.reject(new TypeError('Failed to fetch')));
    render(<App />);
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent(/Could not reach the prediction service/);
    expect(screen.getByRole('button', { name: /try again/i })).toBeInTheDocument();
  });

  test('a refusal from the team list is reported in the service\'s own words', async () => {
    global.fetch = jest.fn((url) => {
      if (String(url).includes('/api/teams')) {
        return Promise.resolve({
          ok: false,
          status: 503,
          json: () => Promise.resolve({ error: { code: 'ModelNotLoaded',
                                                 message: 'the bundle could not be loaded' } }),
        });
      }
      return Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) });
    });
    render(<App />);
    expect(await screen.findByText(/the bundle could not be loaded/)).toBeInTheDocument();
  });

  test('Try again asks the service for the team list again', async () => {
    let asked = 0;
    global.fetch = jest.fn((url) => {
      if (String(url).includes('/api/teams')) {
        asked += 1;
        if (asked === 1) return Promise.reject(new TypeError('Failed to fetch'));
        return Promise.resolve({ ok: true, status: 200,
                                 json: () => Promise.resolve(TEAMS_BODY) });
      }
      return Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) });
    });
    render(<App />);
    expect(await screen.findByRole('alert')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /try again/i }));
    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull());
    expect(asked).toBe(2);
  });

  test('a healthy service produces no banner at all', async () => {
    mockFetchOnce(sample);
    render(<App />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalled());
    expect(screen.queryByRole('alert')).toBeNull();
  });
});

describe('the picker gives a reader something to choose on', () => {
  test('the record and the rating rank come from the service, not from the client', async () => {
    mockFetchOnce(sample);
    render(<App />);
    // Boston is the first team alphabetically after Atlanta and Brooklyn, so
    // its row in the mocked list is the third. Read the figures out of the
    // payload rather than typing them, so this pins that the page prints what
    // the SERVICE said.
    const bos = TEAMS_BODY.teams.find((t) => t.code === 'bos');
    const expected = `${bos.record.w}-${bos.record.l}`;
    fireEvent.mouseDown(screen.getByRole('combobox', { name: /home team/i }));
    const option = await screen.findByRole('option', { name: new RegExp('^Boston Celtics') });
    expect(option).toHaveTextContent(expected);
    expect(option).toHaveTextContent(`rated ${bos.elo_rank}`);
  });

  test('without the service the names still work and no figure is invented', async () => {
    global.fetch = jest.fn(() => Promise.reject(new TypeError('Failed to fetch')));
    render(<App />);
    await screen.findByRole('alert');
    fireEvent.mouseDown(screen.getByRole('combobox', { name: /home team/i }));
    const options = await screen.findAllByRole('option');
    expect(options).toHaveLength(30);
    expect(options.map((o) => o.textContent).join(' ')).not.toMatch(/rated \d/);
  });
});

describe('a failure that did not come from this API', () => {
  /**
   * The case the browser check found. With the backend stopped, the dev
   * server's proxy answers the prediction request itself with a 500 and a
   * non-JSON body, and the page said "The prediction service refused the
   * request (status 500)". Nothing refused anything: the service was not
   * running. Every refusal this API makes carries a typed JSON body, which
   * the stress test confirmed across 168 malformed requests on every route,
   * so a non-JSON failure provably came from something in between.
   */
  test('a non-JSON failure is not reported as a refusal', async () => {
    global.fetch = jest.fn((url) => {
      if (String(url).includes('/api/teams')) {
        return Promise.resolve({ ok: true, status: 200,
                                 json: () => Promise.resolve(TEAMS_BODY) });
      }
      return Promise.resolve({
        ok: false,
        status: 500,
        json: () => Promise.reject(new SyntaxError('Unexpected token < in JSON')),
      });
    });
    render(<App />);
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent(/did not come from the API at all/);
    expect(alert).toHaveTextContent(/the backend is not running/);
    expect(alert).not.toHaveTextContent(/refused the request/);
  });

  test('a typed refusal is still reported in the service\'s own words', async () => {
    global.fetch = jest.fn((url) => {
      if (String(url).includes('/api/teams')) {
        return Promise.resolve({ ok: true, status: 200,
                                 json: () => Promise.resolve(TEAMS_BODY) });
      }
      return Promise.resolve({
        ok: false,
        status: 400,
        json: () => Promise.resolve({ error: { code: 'BadRequest',
                                               message: 'gameDate carries a time zone' } }),
      });
    });
    render(<App />);
    expect(await screen.findByText(/gameDate carries a time zone/)).toBeInTheDocument();
  });
});
