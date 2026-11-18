import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import App from './App';
import sample from './lib/samplePrediction';

/**
 * A fetch that answers by path.
 *
 * The app asks the service for its model card and its coverage artifact on
 * mount, independently of any matchup, so a mock that answers everything with a
 * prediction payload no longer resembles the server. Only /api/predict gets the
 * body here; everything else 404s, which is the normal answer from a bundle
 * that predates those artifacts.
 */
function mockFetchOnce(body, ok = true) {
  global.fetch = jest.fn((url) => {
    if (!String(url).includes('/api/predict')) {
      return Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) });
    }
    return Promise.resolve({
      ok,
      status: ok ? 200 : 500,
      json: () => Promise.resolve(body),
    });
  });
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

test('the empty state asks for two teams and fires no request', () => {
  mockFetchOnce(sample);
  render(<App />);
  expect(screen.getByRole('heading', { name: 'Game Predictor' })).toBeInTheDocument();
  expect(screen.getByText(/Pick a home and an away team/)).toBeInTheDocument();
  expect(predictCalls()).toHaveLength(0);
});

test('picking both teams renders the verdict with its date', async () => {
  mockFetchOnce(sample);
  render(<App />);

  fireEvent.mouseDown(screen.getByRole('combobox', { name: /home team/i }));
  fireEvent.click(screen.getByRole('option', { name: 'Boston Celtics' }));
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /away team/i }));
  fireEvent.click(screen.getByRole('option', { name: 'Denver Nuggets' }));

  await waitFor(() => expect(predictCalls().length).toBeGreaterThan(0));
  expect(await screen.findByText('58%')).toBeInTheDocument();
  expect(screen.getByText(/Prediction for Dec 7, 2025/)).toBeInTheDocument();
  expect(screen.getByText('Clear lean: Boston Celtics')).toBeInTheDocument();
});

test('the tabs are wired to a panel', async () => {
  mockFetchOnce(sample);
  render(<App />);
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /home team/i }));
  fireEvent.click(screen.getByRole('option', { name: 'Boston Celtics' }));
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /away team/i }));
  fireEvent.click(screen.getByRole('option', { name: 'Denver Nuggets' }));

  const why = await screen.findByRole('tab', { name: 'Why' });
  expect(why).toHaveAttribute('aria-controls', 'panel-0');
  const panel = screen.getByRole('tabpanel');
  expect(panel).toHaveAttribute('aria-labelledby', 'tab-0');

  fireEvent.click(screen.getByRole('tab', { name: 'Players' }));
  expect(screen.getByRole('tabpanel')).toHaveAttribute('aria-labelledby', 'tab-1');
  expect(await screen.findByText('rating 12.38 against 11.76')).toBeInTheDocument();
});

test('a fast response never shows the progress bar', async () => {
  mockFetchOnce(sample);
  render(<App />);
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /home team/i }));
  fireEvent.click(screen.getByRole('option', { name: 'Boston Celtics' }));
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /away team/i }));
  fireEvent.click(screen.getByRole('option', { name: 'Denver Nuggets' }));
  await waitFor(() => expect(predictCalls().length).toBeGreaterThan(0));
  expect(screen.queryByRole('progressbar')).toBeNull();
});

const clone = (x) => JSON.parse(JSON.stringify(x));

/** A fetch whose behaviour the test can change between calls. */
function mockFetchControlled(state) {
  global.fetch = jest.fn((url) => {
    if (!String(url).includes('/api/predict')) {
      return Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) });
    }
    if (state.fail) return Promise.reject(new TypeError('Failed to fetch'));
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(state.body) });
  });
}

function pickBosDen() {
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /home team/i }));
  fireEvent.click(screen.getByRole('option', { name: 'Boston Celtics' }));
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /away team/i }));
  fireEvent.click(screen.getByRole('option', { name: 'Denver Nuggets' }));
}

/** The sample with enough home players to reach the four-absence cap. */
function withDeepBench() {
  const body = clone(sample);
  const extra = ['Jaylen Brown', 'Kristaps Porzingis', 'Al Horford', 'Payton Pritchard'];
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
    await screen.findByText('58%');
    const spoken = screen.getAllByRole('status').map((r) => r.textContent).join(' | ');
    expect(spoken).toMatch(/Boston Celtics 58 percent at home/);
    expect(spoken).toMatch(/Denver Nuggets 42 percent/);
    expect(spoken).toMatch(/Clear lean: Boston Celtics/);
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
    await screen.findByText('58%');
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
    expect(await screen.findByText('58%')).toBeInTheDocument();

    state.fail = true;
    fireEvent.mouseDown(screen.getByRole('combobox', { name: /home team/i }));
    fireEvent.click(screen.getByRole('option', { name: 'Atlanta Hawks' }));

    await waitFor(() => expect(screen.queryByText('58%')).toBeNull());
    expect(screen.getByText(/Could not reach the prediction service/)).toBeInTheDocument();
    expect(screen.queryByText('Boston Celtics')).toBeNull();
  });

  test('a failed override refetch for the SAME matchup keeps the number on screen', async () => {
    const state = { body: withDeepBench(), fail: false };
    mockFetchControlled(state);
    render(<App />);
    pickBosDen();
    expect(await screen.findByText('58%')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Players' }));
    state.fail = true;
    fireEvent.click(await screen.findByRole('checkbox', { name: /mark Jayson Tatum/ }));

    await screen.findByText(/Could not reach the prediction service/);
    // Same two teams, one tick out of date, so dimming it is right and
    // blanking it would be a worse answer than the slightly stale one.
    expect(screen.getByText('58%')).toBeInTheDocument();
  });
});

describe('the override is capped at four absences per side', () => {
  test('the fifth tick is refused, explained, and the remaining boxes go disabled', async () => {
    mockFetchOnce(withDeepBench());
    render(<App />);
    pickBosDen();
    await screen.findByText('58%');
    fireEvent.click(screen.getByRole('tab', { name: 'Players' }));

    const four = ['Jayson Tatum', 'Derrick White', 'Jaylen Brown', 'Kristaps Porzingis'];
    for (let i = 0; i < four.length; i += 1) {
      // eslint-disable-next-line no-await-in-loop
      const box = await screen.findByRole('checkbox', { name: new RegExp(`mark ${four[i]}`) });
      fireEvent.click(box);
    }

    expect(await screen.findByText(/Four is the most absences/)).toBeInTheDocument();
    const fifth = screen.getByRole('checkbox', { name: /mark Al Horford/ });
    expect(fifth).toBeDisabled();
    fireEvent.click(fifth);
    expect(screen.queryByRole('button', { name: /put Al Horford back/i })).toBeNull();
    expect(screen.getByText(/Marked out by you \(4 of 4\)/)).toBeInTheDocument();
  });

  test('a player already marked out can always be put back', async () => {
    mockFetchOnce(withDeepBench());
    render(<App />);
    pickBosDen();
    await screen.findByText('58%');
    fireEvent.click(screen.getByRole('tab', { name: 'Players' }));
    const tatum = await screen.findByRole('checkbox', { name: /mark Jayson Tatum/ });
    fireEvent.click(tatum);
    expect(await screen.findByRole('checkbox', { name: /mark Jayson Tatum/ })).toBeEnabled();
  });

  test('an active override is labelled as a what-if above the verdict', async () => {
    mockFetchOnce(withDeepBench());
    render(<App />);
    pickBosDen();
    await screen.findByText('58%');
    fireEvent.click(screen.getByRole('tab', { name: 'Players' }));
    fireEvent.click(await screen.findByRole('checkbox', { name: /mark Jayson Tatum/ }));
    expect(await screen.findByText(/What-if scenario: 1 player marked out by you/))
      .toBeInTheDocument();
  });
});

describe('changing a team says so rather than silently discarding the overrides', () => {
  test('the cleared side is announced', async () => {
    mockFetchOnce(withDeepBench());
    render(<App />);
    pickBosDen();
    await screen.findByText('58%');
    fireEvent.click(screen.getByRole('tab', { name: 'Players' }));
    fireEvent.click(await screen.findByRole('checkbox', { name: /mark Jayson Tatum/ }));
    await screen.findByText(/What-if scenario/);

    fireEvent.mouseDown(screen.getByRole('combobox', { name: /home team/i }));
    fireEvent.click(screen.getByRole('option', { name: 'Atlanta Hawks' }));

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
    expect(await screen.findByText('58%')).toBeInTheDocument();
  });

  test('a what-if line-up in the link is restored and sent to the API', async () => {
    window.history.replaceState(null, '', '/?home=bos&away=den&out_home=101');
    mockFetchOnce(withDeepBench());
    render(<App />);
    await waitFor(() => expect(predictCalls().length).toBeGreaterThan(0));
    const body = firstPredictBody();
    expect(body.overrides).toEqual({ homeUnavailable: [101], awayUnavailable: [] });
    expect(await screen.findByText(/What-if scenario: 1 player marked out by you/))
      .toBeInTheDocument();
  });

  test('picking two teams writes them into the address bar', async () => {
    mockFetchOnce(sample);
    render(<App />);
    pickBosDen();
    await screen.findByText('58%');
    expect(window.location.search).toBe('?home=bos&away=den');
  });

  test('a marked-out player reaches the address bar too', async () => {
    mockFetchOnce(withDeepBench());
    render(<App />);
    pickBosDen();
    await screen.findByText('58%');
    fireEvent.click(screen.getByRole('tab', { name: 'Players' }));
    fireEvent.click(await screen.findByRole('checkbox', { name: /mark Jayson Tatum/ }));
    await waitFor(() => expect(window.location.search).toBe('?home=bos&away=den&out_home=101'));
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
    await screen.findByText('58%');
    expect(screen.getByText(/No injury or lineup news is in this/)).toBeInTheDocument();
  });
});

describe('swapping home and away', () => {
  test('the teams change places and the swap is announced', async () => {
    mockFetchOnce(sample);
    render(<App />);
    pickBosDen();
    await screen.findByText('58%');
    expect(window.location.search).toBe('?home=bos&away=den');

    fireEvent.click(screen.getByRole('button', { name: /swap sides/i }));
    await waitFor(() => expect(window.location.search).toBe('?home=den&away=bos'));
    // Twice: once in the live region that announces it, once on screen for a
    // reader who is looking at the page rather than listening to it.
    expect(screen.getAllByText(/Home and away swapped/)).toHaveLength(2);
  });

  test('there is nothing to swap until both teams are chosen', () => {
    mockFetchOnce(sample);
    render(<App />);
    expect(screen.getByRole('button', { name: /swap sides/i })).toBeDisabled();
  });
});

describe('a failed request can be retried from the page', () => {
  test('the retry asks again and the answer replaces the error', async () => {
    let asked = 0;
    global.fetch = jest.fn((url) => {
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
    expect(await screen.findByText('58%')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).toBeNull();
    expect(asked).toBe(2);
  });
});

describe('the tipoff date reaches the API and is honest about what it bought', () => {
  test('no date chosen sends no gameDate, which is the shipped behaviour', async () => {
    mockFetchOnce(sample);
    render(<App />);
    pickBosDen();
    await screen.findByText('58%');
    expect(firstPredictBody()).not.toHaveProperty('gameDate');
    expect(window.location.search).toBe('?home=bos&away=den');
  });

  test('choosing a date sends it, so D_rest and D_b2b stop being dead', async () => {
    mockFetchOnce(sample);
    render(<App />);
    pickBosDen();
    await screen.findByText('58%');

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
    await screen.findByText('58%');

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
    await screen.findByText('58%');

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
    await screen.findByText('58%');
    expect(await screen.findByText(/built from season 2025/)).toBeInTheDocument();
  });
});
