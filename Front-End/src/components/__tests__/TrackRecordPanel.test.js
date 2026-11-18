import React from 'react';
import { render, screen } from '@testing-library/react';
import TrackRecordPanel from '../TrackRecordPanel';

const PAYLOAD = {
  backtest: {
    n: 4913,
    accuracy: 0.6609,
    log_loss: 0.6176,
    brier: 0.2145,
    always_home: 0.553,
    start_date: '2021-10-19',
    end_date: '2025-12-07',
    by_confidence_tier: [
      { tier: 'Strong lean', n: 612, accuracy: 0.7418 },
      { tier: 'Clear lean', n: 1944, accuracy: 0.6821 },
      { tier: 'Too close to call', n: 12, accuracy: 0.5 },
    ],
    biggest_misses: [
      {
        date: '2024-02-11', home: 'Boston Celtics', away: 'Denver Nuggets',
        predicted: 0.8123, home_won: false,
      },
    ],
  },
};

describe('the backtest panel', () => {
  test('it does not render at all when the data is absent', () => {
    expect(render(<TrackRecordPanel payload={null} />).container).toBeEmptyDOMElement();
    expect(render(<TrackRecordPanel payload={{}} />).container).toBeEmptyDOMElement();
    expect(render(<TrackRecordPanel payload={{ holdout: { n: 10, accuracy: 0.5 } }} />).container)
      .toBeEmptyDOMElement();
  });

  test('it says plainly that this is a backtest and not a live record', () => {
    render(<TrackRecordPanel payload={PAYLOAD} />);
    expect(screen.getByRole('heading', { name: 'Backtest record' })).toBeInTheDocument();
    expect(screen.getByText('This is a backtest, not a live record')).toBeInTheDocument();
    expect(screen.getByText(/Nothing here was published before tipoff/)).toBeInTheDocument();
  });

  test('it says the record has stopped growing, with the date it stopped', () => {
    render(<TrackRecordPanel payload={PAYLOAD} />);
    expect(screen.getByText(/The data stops on Dec 7, 2025/)).toBeInTheDocument();
    expect(screen.getByText(/no new results are arriving/)).toBeInTheDocument();
  });

  test('it answers the question a reader has about the strength label', () => {
    render(<TrackRecordPanel payload={PAYLOAD} />);
    const table = screen.getByRole('table', { name: /accuracy by strength label/i });
    expect(table).toBeInTheDocument();
    expect(screen.getByRole('rowheader', { name: 'Strong lean' })).toBeInTheDocument();
    expect(screen.getByText('74.2%')).toBeInTheDocument();
  });

  test('a tier with too few games behind it is labelled as such', () => {
    render(<TrackRecordPanel payload={PAYLOAD} />);
    expect(screen.getByText(/50\.0% \(too few games to read much into\)/)).toBeInTheDocument();
  });

  test('the biggest misses name the teams, the figure and the result', () => {
    render(<TrackRecordPanel payload={PAYLOAD} />);
    expect(screen.getByText('Denver Nuggets at Boston Celtics')).toBeInTheDocument();
    expect(screen.getByText('Boston Celtics 81.2%')).toBeInTheDocument();
    expect(screen.getByText('Denver Nuggets won')).toBeInTheDocument();
  });

  test('the overall numbers appear beside the always-home baseline', () => {
    render(<TrackRecordPanel payload={PAYLOAD} />);
    expect(screen.getByText('66.1%')).toBeInTheDocument();
    expect(screen.getByText('always-home: 55.3%')).toBeInTheDocument();
    expect(screen.getByText('4,913')).toBeInTheDocument();
  });

  test('a record the server marks as published before tipoff is described as one', () => {
    render(<TrackRecordPanel payload={{ backtest: { ...PAYLOAD.backtest, live: true } }} />);
    expect(screen.getByText(/published before the games were played/)).toBeInTheDocument();
    expect(screen.queryByText('This is a backtest, not a live record')).toBeNull();
  });
});

describe('when the bundle cannot produce the tables', () => {
  const TIER_REASON = 'the tier bands cut the favoured side probability at 0.55, 0.60 and '
    + '0.68, which the 0.1-wide reliability bins cannot partition';
  const MISS_REASON = 'this segment was rebuilt from the aggregates in metrics.json, which '
    + 'hold no per-game probability, outcome, team or date';
  const DEGRADED = {
    backtest: {
      n: 4913,
      accuracy: 0.6609,
      end_date: '2025-12-07',
      by_confidence_tier: { available: false, tiers: [], reason: TIER_REASON },
      biggest_misses: { available: false, items: [], reason: MISS_REASON },
    },
  };

  test('the strength-label section renders the reason instead of nothing', () => {
    render(<TrackRecordPanel payload={DEGRADED} />);
    expect(screen.getByRole('heading', { name: /how often was it right/i }))
      .toBeInTheDocument();
    expect(screen.getByText('This build cannot answer that question')).toBeInTheDocument();
    expect(screen.getByText(TIER_REASON)).toBeInTheDocument();
    expect(screen.queryByRole('table', { name: /accuracy by strength label/i })).toBeNull();
  });

  test('the biggest-misses section renders its reason too', () => {
    render(<TrackRecordPanel payload={DEGRADED} />);
    expect(screen.getByRole('heading', { name: /games it got most wrong/i }))
      .toBeInTheDocument();
    expect(screen.getByText('This build does not carry the list')).toBeInTheDocument();
    expect(screen.getByText(MISS_REASON)).toBeInTheDocument();
  });

  test('a bundle that does carry the tables shows no such notice', () => {
    render(<TrackRecordPanel payload={PAYLOAD} />);
    expect(screen.queryByText('This build cannot answer that question')).toBeNull();
    expect(screen.queryByText('This build does not carry the list')).toBeNull();
  });
});
