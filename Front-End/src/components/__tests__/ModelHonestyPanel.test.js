import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import ModelHonestyPanel from '../ModelHonestyPanel';
import useModelInfo from '../../hooks/useModelInfo';
import sample from '../../lib/samplePrediction';
import { FALLBACK_DECIMALS } from '../../lib/uncertainty';

/**
 * WHERE THE EXPECTED NUMBERS IN THIS FILE COME FROM
 *
 * `samplePrediction` is generated from a captured POST /api/predict body, so
 * every published figure the panel renders already lives in the artifact. None
 * of it is retyped here. A literal copy of a served value is the defect this
 * fixture change closed, and retyping today's numbers would rebuild it: the
 * payload is regenerated whenever the backend adds a field, and a test that
 * derives survives that while a test that hardcodes fails again.
 *
 * What IS hardcoded here is only what is a contract independent of the data:
 * field names, the sentences the panel composes, and the two rounding rules
 * below. Entity identity (which teams, which players, which dates the capture
 * holds) also stays literal, because it says which capture this is rather than
 * what the model measured.
 */
const H = sample.meta.holdout;
const TRAIN = sample.meta.train_window;
const SE = sample.meta.holdout_uncertainty.standard_errors;
const ACC_CI = sample.meta.holdout_uncertainty.accuracy_interval;
const ECE_SPREAD = sample.meta.holdout_per_season.spread.ece;

/**
 * The scientific rule the panel prints by: quote the uncertainty to one
 * significant figure and the figure to the same decimal place. Written out
 * here rather than imported from lib/uncertainty, so these tests still fail if
 * that module ever changes the rule. The rule is the contract; the figures it
 * is applied to are the artifact's.
 */
const placesFor = (se) => Math.ceil(-Math.log10(se));
const atSePrecision = (value, se) => value.toFixed(placesFor(se));
/** A percentage gains two digits of scale, so it loses two decimals. */
const atSePercent = (value, se) => `${(value * 100).toFixed(placesFor(se) - 2)}%`;

/** The panel's own rule for the calibration-gap range: three decimals. */
const SPREAD_DECIMALS = 3;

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
 * sequence (GET /api/model, then GET /api/routes for the route list, then the
 * route it advertises) is exercised rather than assumed. This is the part that
 * cannot be checked without either the backend running or a mock of it.
 *
 * The route list moved off "/" when Flask started serving the built front end
 * there: "/" is the application now and answers with HTML, so discovery needed
 * a name under /api that a static file cannot take.
 */
function mockApi(routes) {
  global.fetch = jest.fn((url) => {
    const path = String(url).replace(/^https?:\/\/[^/]+/, '');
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
    expect(screen.getByText(atSePercent(H.accuracy, SE.accuracy))).toBeInTheDocument();
    // One try at /api/model, one at /api/coverage, one at /api/routes for the route
    // list, then the two conventional record paths. All five refused, and the
    // panel is unaffected.
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    expect(screen.queryByRole('img')).toBeNull();
    expect(screen.queryByText(/Backtest record/)).toBeNull();
  });

  test('the calibration table on /api/model is drawn', async () => {
    mockApi({ '/api/model': { reliability: RELIABILITY }, '/api/routes': { routes: [] } });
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
      '/api/routes': { routes: [{ path: '/api/backtest', methods: ['GET'] }] },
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
    mockApi({ '/api/model': {}, '/api/routes': {}, '/api/backtest': BACKTEST });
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
    // The sentence is the contract; the season in it is the artifact's.
    expect(text).toContain(`refitted on everything up to ${TRAIN.to_season}`);
    expect(text).toMatch(/inside its training data/i);
    expect(text).toMatch(/a score for the method/i);
  });

  test('the refit sentence and the training-window chip agree on screen', async () => {
    render(<Panel prediction={sample} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    // The chip that contradicted the old sentence is still there, and the
    // season it names is the one the sentence names.
    //
    // The chip is read as RENDERED and the sentence is then required to name
    // the same season, which is what makes this a test of agreement rather
    // than two separate tests of one number: if the two halves of the panel
    // ever disagree again, one of them will not match the other, whatever the
    // artifact says. The window is checked against the fixture on top of that,
    // so the pair cannot agree on a season the payload never carried.
    const chip = screen.getByText(/^trained \d+-\d+$/);
    const [chipFrom, chipTo] = chip.textContent.replace('trained ', '').split('-');
    expect(chipFrom).toBe(String(TRAIN.from_season));
    expect(chipTo).toBe(String(TRAIN.to_season));
    expect(body()).toContain(`refitted on everything up to ${chipTo}`);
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
    // Each headline figure AS THE PANEL USED TO PRINT IT, four decimals of the
    // artifact's own value. This used to be four literal strings copied from
    // the old hand-written fixture, which meant that once the fixture was
    // regenerated the test asserted the absence of four strings the panel
    // could not have printed anyway, and would have passed against a panel
    // that had gone straight back to four decimals.
    [H.log_loss, H.brier, H.ece, H.auc].forEach((figure) => {
      expect(document.body.textContent).not.toContain(figure.toFixed(4));
    });
  });

  test('each figure is printed at the precision its own interval supports', async () => {
    render(<Panel prediction={sample} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    // One significant figure of the standard error sets the decimal place, so
    // each figure is paired with its OWN standard error and gets its own
    // width.
    expect(screen.getByText(atSePrecision(H.log_loss, SE.log_loss))).toBeInTheDocument();
    expect(screen.getByText(atSePrecision(H.brier, SE.brier))).toBeInTheDocument();
    expect(screen.getByText(atSePrecision(H.auc, SE.auc))).toBeInTheDocument();
  });

  test('the width is set by the standard error, not fixed', async () => {
    // What the assertion above cannot show on its own. While the service sent
    // the season-to-season standard errors, log loss and Brier happened to get
    // different widths and `placesFor(SE.brier) > placesFor(SE.log_loss)` sat
    // here to prove the width was derived. Holdout opening 6 moved the service
    // to per-game standard errors, which are all the same order of magnitude,
    // so on this artifact every headline figure legitimately gets three
    // decimals and that ordering is no longer true of the data. It was a fact
    // about one bundle's numbers rather than a contract.
    //
    // So the property is demonstrated directly instead, which is strictly
    // stronger: hand the panel a Brier standard error two orders of magnitude
    // larger and the Brier figure has to lose two decimals while the others
    // keep theirs. A panel printing a fixed width fails this; the old ordering
    // check would not have noticed.
    const coarse = JSON.parse(JSON.stringify(sample));
    coarse.meta.holdout_uncertainty.standard_errors.brier = SE.brier * 100;
    render(<Panel prediction={coarse} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    const widened = placesFor(SE.brier * 100);
    expect(widened).toBe(placesFor(SE.brier) - 2);
    expect(screen.getByText(H.brier.toFixed(widened))).toBeInTheDocument();
    expect(screen.getByText(atSePrecision(H.log_loss, SE.log_loss))).toBeInTheDocument();
  });

  test('the interval is shown beside the figure, not left implied', async () => {
    render(<Panel prediction={sample} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    const text = document.body.textContent;
    // The interval is printed to the same place as the figure beside it, which
    // is the other half of the rule.
    expect(text).toContain(`plus or minus ${atSePrecision(SE.log_loss, SE.log_loss)}`);
    expect(text).toContain(`plus or minus ${atSePrecision(SE.brier, SE.brier)}`);
    expect(text).toContain(`plus or minus ${atSePrecision(SE.auc, SE.auc)}`);
    // Accuracy gets the Wilson bounds the bundle stores, as two bounds,
    // because that interval is not symmetric about the point estimate.
    expect(text).toContain(`${(ACC_CI.level * 100).toFixed(0)}% interval: `
      + `${(ACC_CI.lo * 100).toFixed(1)}% to ${(ACC_CI.hi * 100).toFixed(1)}%`);
  });

  test('the panel names which measure of uncertainty it was given', async () => {
    // The whole point of this test is that the two measures are NOT
    // interchangeable and the reader is told which one is on screen, so the
    // expected sentence is selected by the served `method` rather than by
    // which bundle happens to be promoted. Holdout opening 6 moved the service
    // from `between_season` to `per_game`, and a hardcoded sentence here would
    // have read as a panel regression rather than as the artifact gaining a
    // better measure.
    const unc = sample.meta.holdout_uncertainty;
    render(<Panel prediction={sample} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    const text = document.body.textContent;
    if (unc.method === 'between_season') {
      expect(text).toContain('moved from one scored season to the next, '
        + `over ${unc.n_seasons} seasons`);
      expect(text).not.toContain('over the games it was scored on');
    } else {
      expect(unc.method).toBe('per_game');
      expect(text).toContain('margin of error on that measurement, over the games '
        + 'it was scored on');
      expect(text).not.toContain('moved from one scored season to the next');
    }
  });

  test('a payload with no uncertainty block loses the captions, not the figures',
    async () => {
      const thin = {
        ...sample,
        meta: { ...sample.meta, holdout_uncertainty: undefined },
      };
      render(<Panel prediction={thin} />);
      await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
      // No interval, so no derived precision: the fallback width, which is
      // three decimals and not the four the panel used to print.
      expect(FALLBACK_DECIMALS).toBe(3);
      expect(screen.getByText(H.log_loss.toFixed(FALLBACK_DECIMALS))).toBeInTheDocument();
      expect(document.body.textContent).not.toContain('plus or minus');
      expect(document.body.textContent).not.toContain(H.log_loss.toFixed(4));
    });
});

describe('the per-season calibration spread', () => {
  beforeEach(() => {
    global.fetch = jest.fn(() => Promise.reject(new TypeError('Failed to fetch')));
  });

  test('the calibration gap shows the range the seasons spanned', async () => {
    render(<Panel prediction={sample} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    expect(screen.getByText(`${ECE_SPREAD.min.toFixed(SPREAD_DECIMALS)} to `
      + `${ECE_SPREAD.max.toFixed(SPREAD_DECIMALS)}`)).toBeInTheDocument();
    // A range, which is the whole claim: the pooled point is not what a reader
    // of one season faces.
    expect(ECE_SPREAD.min).toBeLessThan(ECE_SPREAD.max);
  });

  test('it says which number is the range and which is the pooled one', async () => {
    render(<Panel prediction={sample} />);
    await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
    const text = document.body.textContent;
    expect(text).toContain(`per season, over ${ECE_SPREAD.n_seasons} scored seasons`);
    expect(text).toContain('Averaged over all of them at once it is '
      + `${H.ece.toFixed(SPREAD_DECIMALS)}`);
    // And the two are different numbers, which is why both are on screen.
    expect(H.ece.toFixed(SPREAD_DECIMALS))
      .not.toBe(ECE_SPREAD.max.toFixed(SPREAD_DECIMALS));
  });

  test('a payload with no per-season block falls back to the pooled figure',
    async () => {
      const thin = {
        ...sample,
        meta: { ...sample.meta, holdout_per_season: undefined },
      };
      render(<Panel prediction={thin} />);
      await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(5));
      expect(document.body.textContent).not.toContain(
        `${ECE_SPREAD.min.toFixed(SPREAD_DECIMALS)} to `
        + `${ECE_SPREAD.max.toFixed(SPREAD_DECIMALS)}`,
      );
      expect(document.body.textContent).not.toContain(H.ece.toFixed(4));
      // What it falls back to. The pooled figure carries no standard error of
      // its own in this bundle, so it gets the fallback width.
      expect(screen.getByText(H.ece.toFixed(FALLBACK_DECIMALS))).toBeInTheDocument();
    });
});
