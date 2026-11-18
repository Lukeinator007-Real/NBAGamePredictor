import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import ModelHonestyPanel from '../ModelHonestyPanel';
import useModelInfo from '../../hooks/useModelInfo';
import sample from '../../lib/samplePrediction';

/**
 * The app fetches the service's own payloads once, at the top, and hands them
 * down. These tests go through the same hook so the discovery sequence is still
 * exercised end to end rather than mocked away.
 */
function Panel({ prediction }) {
  const { payloads } = useModelInfo();
  return <ModelHonestyPanel prediction={prediction} payloads={payloads} />;
}

const RELIABILITY = [
  { bin_low: 0.3, bin_high: 0.4, predicted_mean: 0.3528, observed_rate: 0.3198, n: 541 },
  { bin_low: 0.5, bin_high: 0.6, predicted_mean: 0.5501, observed_rate: 0.5813, n: 1003 },
];

const BACKTEST = {
  backtest: {
    n: 4913,
    accuracy: 0.6609,
    always_home: 0.553,
    end_date: '2025-12-07',
    by_confidence_tier: [{ tier: 'Strong lean', n: 612, accuracy: 0.7418 }],
  },
};

/**
 * A fetch that answers by path, the way the service does, so the discovery
 * sequence (GET /api/model, then GET / for the route list, then the route it
 * advertises) is exercised rather than assumed. This is the part that cannot be
 * checked without either the backend running or a mock of it.
 */
function mockApi(routes) {
  global.fetch = jest.fn((url) => {
    const path = String(url).replace('http://localhost:5000', '');
    if (!Object.prototype.hasOwnProperty.call(routes, path)) {
      return Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) });
    }
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(routes[path]) });
  });
}

afterEach(() => { delete global.fetch; });

describe('the model panel against the service as it is today', () => {
  test('the holdout numbers render with no extra endpoint answering at all', async () => {
    global.fetch = jest.fn(() => Promise.reject(new TypeError('Failed to fetch')));
    render(<Panel prediction={sample} />);
    expect(screen.getByRole('heading', { name: /how good is this model/i })).toBeInTheDocument();
    expect(screen.getByText('66.1%')).toBeInTheDocument();
    // One try at /api/model, one at /api/coverage, one at / for the route
    // list, then the two conventional record paths. All five refused, and the
    // panel is unaffected.
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    expect(screen.queryByRole('img')).toBeNull();
    expect(screen.queryByText(/Backtest record/)).toBeNull();
  });

  test('the calibration table on /api/model is drawn', async () => {
    mockApi({ '/api/model': { reliability: RELIABILITY }, '/': { routes: [] } });
    render(<Panel prediction={sample} />);
    expect(await screen.findByRole('img')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /did it happen 60 percent of the time/i }))
      .toBeInTheDocument();
    // The ECE note stops being a bare average once the bins are known.
    expect(screen.getByText(/In its worst range it was off by 3.3 points/)).toBeInTheDocument();
  });

  test('a backtest record is found through the route the service advertises', async () => {
    mockApi({
      '/api/model': { reliability: RELIABILITY },
      '/': { routes: [{ path: '/api/backtest', methods: ['GET'] }] },
      '/api/backtest': BACKTEST,
    });
    render(<Panel prediction={sample} />);
    expect(await screen.findByRole('heading', { name: 'Backtest record' })).toBeInTheDocument();
    expect(screen.getByText('This is a backtest, not a live record')).toBeInTheDocument();
    expect(screen.getByRole('rowheader', { name: 'Strong lean' })).toBeInTheDocument();
  });

  test('a record folded into /api/model itself is found without any probing', async () => {
    mockApi({ '/api/model': { reliability: RELIABILITY, ...BACKTEST } });
    render(<Panel prediction={sample} />);
    expect(await screen.findByRole('heading', { name: 'Backtest record' })).toBeInTheDocument();
    // /api/model answered with the record, so the route search stops. The one
    // other call is the coverage artifact, which this payload does not carry.
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(2));
  });

  test('a record on an unadvertised but conventional path is still found', async () => {
    mockApi({ '/api/model': {}, '/': {}, '/api/backtest': BACKTEST });
    render(<Panel prediction={sample} />);
    expect(await screen.findByRole('heading', { name: 'Backtest record' })).toBeInTheDocument();
  });

  test('the jargon on this panel is explained in place', async () => {
    global.fetch = jest.fn(() => Promise.reject(new TypeError('Failed to fetch')));
    render(<Panel prediction={sample} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    // Named by the label the reader sees, not by a "What X means" aria-label.
    // That label is right for a standalone glossary chip and wrong when the
    // button IS the text of a heading or a column header, because the
    // accessible name computation then substitutes it for that text: the
    // GS/36 column header was renamed "What Game Score per 36 minutes (GS/36)
    // means" and every cell under it announced with that sentence first.
    ['Accuracy', 'Log loss', 'Brier', 'Calibration gap', 'AUC'].forEach((term) => {
      expect(screen.getByRole('button', { name: term })).toBeInTheDocument();
    });
  });
});
