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


/**
 * Review round 2, finding F1, and section 8A.
 *
 * The panel told the reader the figures were "Measured on 4,913 games from
 * seasons the model never saw during training or tuning, scored once" and then
 * rendered a `trained 2000-2024` chip from the same payload ninety lines
 * below, against a holdout of 2021 to 2024. Both halves could not be true. A
 * grep for "scored once" across Front-End/src returned exactly one line, so no
 * test pinned it, which is how it survived two rounds.
 *
 * These tests are that pin. Each of them fails against the panel as it was.
 */
describe('the claim this panel exists to make', () => {
  beforeEach(() => {
    global.fetch = jest.fn(() => Promise.reject(new TypeError('Failed to fetch')));
  });

  function body() {
    return document.body.textContent;
  }

  test('it does not claim the model never saw the games it was scored on', async () => {
    render(<Panel prediction={sample} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    const text = body();
    [
      'never saw',
      'scored once',
      'had never seen',
      'games the model has not seen',
    ].forEach((phrase) => {
      expect(text).not.toContain(phrase);
    });
  });

  test('it says the shipped weights were refitted on those same games', async () => {
    render(<Panel prediction={sample} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    const text = body();
    expect(text).toMatch(/one season at a time/i);
    expect(text).toMatch(/only seen earlier seasons/i);
    expect(text).toMatch(/refitted on everything up to 2023/i);
    expect(text).toMatch(/inside its training data/i);
    expect(text).toMatch(/a score for the method/i);
  });

  test('the refit sentence and the training-window chip agree on screen', async () => {
    render(<Panel prediction={sample} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    // The chip that contradicted the old sentence is still there, and the
    // season it names is now the one the sentence names.
    expect(screen.getByText('trained 2015-2023')).toBeInTheDocument();
    expect(body()).toContain('refitted on everything up to 2023');
  });

  test('a payload with no train_window still renders a sentence that is true', async () => {
    const thin = { ...sample, meta: { ...sample.meta, train_window: undefined } };
    render(<Panel prediction={thin} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    expect(body()).toContain('refitted on everything up to the latest season');
    expect(body()).not.toContain('never saw');
  });
});

describe('displayed precision is part of the claim', () => {
  beforeEach(() => {
    global.fetch = jest.fn(() => Promise.reject(new TypeError('Failed to fetch')));
  });

  test('no headline figure is printed to four decimals any more', async () => {
    render(<Panel prediction={sample} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    // The exact strings the panel used to print, from this same fixture.
    ['0.6176', '0.2145', '0.0148', '0.7081'].forEach((old) => {
      expect(document.body.textContent).not.toContain(old);
    });
  });

  test('each figure is printed at the precision its own interval supports', async () => {
    render(<Panel prediction={sample} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    // One significant figure of the standard error sets the decimal place.
    // Fixture standard errors: log loss 0.010133 -> 0.01 -> two decimals,
    // Brier 0.004355 -> 0.004 -> three, AUC 0.016942 -> 0.02 -> two.
    expect(screen.getByText('0.62')).toBeInTheDocument();
    expect(screen.getByText('0.214')).toBeInTheDocument();
    expect(screen.getByText('0.71')).toBeInTheDocument();
  });

  test('the interval is shown beside the figure, not left implied', async () => {
    render(<Panel prediction={sample} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    const text = document.body.textContent;
    expect(text).toContain('plus or minus 0.01');
    expect(text).toContain('plus or minus 0.004');
    expect(text).toContain('plus or minus 0.02');
    // Accuracy gets the Wilson bounds the bundle stores, as two bounds,
    // because that interval is not symmetric about the point estimate.
    expect(text).toContain('95% interval: 64.8% to 67.4%');
  });

  test('the panel names which measure of uncertainty it was given', async () => {
    render(<Panel prediction={sample} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    expect(document.body.textContent)
      .toMatch(/moved from one scored season to the next, over 4 seasons/i);
  });

  test('a payload with no uncertainty block loses the captions, not the figures',
    async () => {
      const thin = {
        ...sample,
        meta: { ...sample.meta, holdout_uncertainty: undefined },
      };
      render(<Panel prediction={thin} />);
      await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
      expect(screen.getByText('0.618')).toBeInTheDocument();     // three decimals
      expect(document.body.textContent).not.toContain('plus or minus');
      expect(document.body.textContent).not.toContain('0.6176');
    });
});

describe('the per-season calibration spread', () => {
  beforeEach(() => {
    global.fetch = jest.fn(() => Promise.reject(new TypeError('Failed to fetch')));
  });

  test('the calibration gap shows the range the seasons spanned', async () => {
    render(<Panel prediction={sample} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    expect(screen.getByText('0.022 to 0.051')).toBeInTheDocument();
  });

  test('it says which number is the range and which is the pooled one', async () => {
    render(<Panel prediction={sample} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    const text = document.body.textContent;
    expect(text).toContain('per season, over 4 scored seasons');
    expect(text).toContain('Averaged over all of them at once it is 0.015');
  });

  test('a payload with no per-season block falls back to the pooled figure',
    async () => {
      const thin = {
        ...sample,
        meta: { ...sample.meta, holdout_per_season: undefined },
      };
      render(<Panel prediction={thin} />);
      await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
      expect(document.body.textContent).not.toContain('0.022 to 0.051');
      expect(document.body.textContent).not.toContain('0.0148');
    });
});
