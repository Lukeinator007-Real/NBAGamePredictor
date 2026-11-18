import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import BucketCheck from '../BucketCheck';
import { bucketFor, readCoverage } from '../../lib/coverage';
import sample from '../../lib/samplePrediction';
import { withProbability } from '../../testUtils/prediction';

const clone = (x) => JSON.parse(JSON.stringify(x));

/** The shape /api/coverage serves, trimmed to two buckets. */
const COVERAGE = {
  artifact: {
    segment: 'holdout',
    nominal_coverage: 0.95,
    is_live_record: false,
    verdict: { render_interval_in_ui: false, decision: 'neither' },
    buckets: [
      {
        index: 3, edge_low: 0.5, edge_high: 0.6, n: 1003, predicted_mean: 0.5501,
        observed_rate: 0.5813, season_rate_min: 0.5312, season_rate_max: 0.6104,
        seasons_usable: 4, lo: 0.47, hi: 0.69,
        sentence: 'Of the 1,003 games near 55 percent, 58.1 percent went that way '
          + '(95 percent interval 47 to 69).',
        sentence_descriptive: 'Of the 1,003 games near 55 percent, 58.1 percent went that way.',
      },
      {
        index: 4, edge_low: 0.6, edge_high: 0.7, n: 812, predicted_mean: 0.6471,
        observed_rate: 0.6342, season_rate_min: 0.59, season_rate_max: 0.68,
        seasons_usable: 4,
        sentence_descriptive: 'Of the 812 games near 65 percent, 63.4 percent went that way.',
      },
    ],
  },
};

function renderCheck(mutate, coverage = COVERAGE) {
  const prediction = clone(sample);
  if (mutate) mutate(prediction);
  return render(<BucketCheck prediction={prediction} coveragePayload={coverage} />);
}

describe('reading the coverage artifact', () => {
  test('the buckets come back sorted and complete', () => {
    const c = readCoverage(COVERAGE);
    expect(c.buckets).toHaveLength(2);
    expect(c.buckets[0].low).toBe(0.5);
    expect(c.buckets[0].n).toBe(1003);
    expect(c.buckets[0].observed).toBeCloseTo(0.5813);
    expect(c.segment).toBe('holdout');
    expect(c.live).toBe(false);
  });

  test('an interval is never assumed to be drawable', () => {
    // The shipped artifact says no, and a payload that says nothing also means
    // no: this is the field that decides whether a band appears next to the
    // headline, so silence has to be the safe answer.
    expect(readCoverage(COVERAGE).renderInterval).toBe(false);
    const quiet = clone(COVERAGE);
    delete quiet.artifact.verdict;
    expect(readCoverage(quiet).renderInterval).toBe(false);
    const yes = clone(COVERAGE);
    yes.artifact.verdict.render_interval_in_ui = true;
    expect(readCoverage(yes).renderInterval).toBe(true);
  });

  test('a payload with no buckets is nothing, not an empty shell', () => {
    expect(readCoverage(null)).toBeNull();
    expect(readCoverage({})).toBeNull();
    expect(readCoverage({ artifact: { buckets: [] } })).toBeNull();
    expect(readCoverage({ artifact: { buckets: [{ nonsense: 1 }] } })).toBeNull();
  });

  test('a probability maps to the bucket that contains it, or to nothing', () => {
    const c = readCoverage(COVERAGE);
    expect(bucketFor(c, 0.5).n).toBe(1003);
    expect(bucketFor(c, 0.599).n).toBe(1003);
    expect(bucketFor(c, 0.6).n).toBe(812);
    expect(bucketFor(c, 0.7)).toBeNull();
    expect(bucketFor(c, 0.2)).toBeNull();
    expect(bucketFor(c, null)).toBeNull();
    expect(bucketFor(null, 0.55)).toBeNull();
  });
});

describe('what the reader is told about the number on screen', () => {
  test('the bucket for this prediction is stated as a count of past games', () => {
    // The captured matchup is 48 percent, which falls outside the two buckets
    // this fixture carries, so the probability is moved into the first one.
    renderCheck(withProbability(0.55));
    expect(screen.getByText(/of the 1,003 past games this model put between 50% and 60%/i))
      .toBeInTheDocument();
    expect(screen.getByText(/the home team won 58% of them/i)).toBeInTheDocument();
    expect(screen.getByText(/the 4 seasons in that set ran from 53% to 61%/i))
      .toBeInTheDocument();
  });

  test('it is explicitly not a range for this game, one keystroke away', () => {
    // The careful paragraph is behind a disclosure now. It was the fifth
    // consecutive block of body text on a card readers had started skimming,
    // and the thing they were skipping on the way past was the staleness line.
    renderCheck(withProbability(0.55));
    const button = screen.getByRole('button', { name: /what this count is/i });
    expect(button).toHaveAttribute('aria-expanded', 'false');
    fireEvent.click(button);
    expect(button).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText(/not a range for tonight/i)).toBeInTheDocument();
    expect(screen.getByText(/already been played/i)).toBeInTheDocument();
  });

  test('no interval from the artifact is ever printed', () => {
    // The artifact carries lo, hi and an interval sentence. The build measured
    // that construction and refused to ship it, so neither may appear.
    renderCheck(withProbability(0.55));
    expect(screen.queryByText(/95 percent interval/i)).toBeNull();
    expect(screen.queryByText(/47/)).toBeNull();
  });

  test('an extrapolated prediction gets no historical comparison at all', () => {
    renderCheck((p) => { withProbability(0.55)(p); p.probability.calibrated = false; });
    expect(screen.queryByText(/past games this model put/i)).toBeNull();
  });

  test('a probability outside every bucket renders nothing', () => {
    renderCheck((p) => { p.probability.home = 0.95; p.probability.away = 0.05; });
    expect(screen.queryByText(/past games this model put/i)).toBeNull();
  });

  test('no artifact means no block, which is how an older bundle behaves', () => {
    renderCheck(null, null);
    expect(screen.queryByText(/past games this model put/i)).toBeNull();
  });
});
