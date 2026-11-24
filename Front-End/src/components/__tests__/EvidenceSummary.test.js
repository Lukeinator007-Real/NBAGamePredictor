import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import EvidenceSummary from '../EvidenceSummary';
import sample from '../../lib/samplePrediction';

const clone = (x) => JSON.parse(JSON.stringify(x));

/**
 * A model card and a record, shaped the way the service serves them.
 *
 * The reliability rows and the biggest misses live on `/api/model` and
 * `/api/track-record`, which the app fetches once and hands down as
 * `payloads`. The figures here are invented, and that is the point: this
 * component must print what it was GIVEN, so a number a test can recognise
 * has to come from the payload rather than from anything the component could
 * have produced on its own.
 */
const MODEL = {
  holdout: {
    reliability: [
      { bin_low: 0.3, bin_high: 0.4, predicted_mean: 0.35, observed_rate: 0.33, n: 900 },
      { bin_low: 0.4, bin_high: 0.5, predicted_mean: 0.45, observed_rate: 0.52, n: 1200 },
      { bin_low: 0.5, bin_high: 0.6, predicted_mean: 0.55, observed_rate: 0.56, n: 1500 },
    ],
  },
};

const RECORD = {
  backtest: {
    n: 4913,
    accuracy: 0.6609,
    biggest_misses: {
      available: true,
      items: [
        { date: '2024-02-11', home: 'Boston Celtics', away: 'Denver Nuggets',
          predicted: 0.8123, home_won: 0 },
        { date: '2023-11-02', home: 'Miami Heat', away: 'Atlanta Hawks',
          predicted: 0.6, home_won: 0 },
      ],
    },
  },
};

describe('the evidence summary', () => {
  test('it renders nothing when the build serves neither block', () => {
    const bare = clone(sample);
    delete bare.meta.holdout;
    expect(render(<EvidenceSummary prediction={bare} payloads={[]} />).container)
      .toBeEmptyDOMElement();
  });

  test('it renders nothing without a prediction', () => {
    expect(render(<EvidenceSummary prediction={null} payloads={[MODEL]} />).container)
      .toBeEmptyDOMElement();
  });

  test('the calibration line counts the games the table counts', () => {
    render(<EvidenceSummary prediction={sample} payloads={[MODEL]} />);
    // 900 + 1200 + 1500, from the rows, not from anywhere else.
    expect(screen.getByText(/3,600 scored games/)).toBeInTheDocument();
  });

  test('the worst range it names is the worst range in the table', () => {
    render(<EvidenceSummary prediction={sample} payloads={[MODEL]} />);
    // The 0.45 bin is off by 0.07, which is further than 0.02 or 0.01.
    expect(screen.getByText(/off by 7\.0 points over 1,200 games/)).toBeInTheDocument();
  });

  test('the average gap is the one the served payload carries', () => {
    render(<EvidenceSummary prediction={sample} payloads={[MODEL]} />);
    const ece = sample.meta.holdout.ece;
    expect(screen.getByText(new RegExp(`${(ece * 100).toFixed(1)} points on average`)))
      .toBeInTheDocument();
  });

  test('the miss it leads with is the worst one, named, dated and resolved', () => {
    render(<EvidenceSummary prediction={sample} payloads={[MODEL, RECORD]} />);
    expect(screen.getByText(/the 2 worst calls are listed by name/)).toBeInTheDocument();
    // 0.8123 against a home loss is a bigger error than 0.6 against one, so
    // the Boston game leads even though both are in the list.
    expect(screen.getByText(/led by Denver Nuggets at Boston Celtics on 2024-02-11/))
      .toBeInTheDocument();
    expect(screen.getByText(/gave the home team 81% and the home team lost/))
      .toBeInTheDocument();
  });

  test('the link hands off to the panel instead of repeating it', () => {
    const onShowDetail = jest.fn();
    render(<EvidenceSummary prediction={sample} payloads={[MODEL]}
                            onShowDetail={onShowDetail} />);
    fireEvent.click(screen.getByRole('button', { name: /calibration plot/i }));
    expect(onShowDetail).toHaveBeenCalledTimes(1);
  });

  test('no control appears when there is nowhere to hand off to', () => {
    render(<EvidenceSummary prediction={sample} payloads={[MODEL]} />);
    expect(screen.queryByRole('button')).toBeNull();
  });
});
