import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import KeyFactorsPanel from '../KeyFactorsPanel';
import sample from '../../lib/samplePrediction';
import { isScheduleAssumed } from '../../lib/predictionFields';

const colors = { home: '#007A33', away: '#0E2240' };
const clone = (x) => JSON.parse(JSON.stringify(x));

function renderPanel(restAssumed) {
  const prediction = clone(sample);
  render(
    <KeyFactorsPanel
      explanation={prediction.explanation}
      colors={colors}
      homeName="Boston Celtics"
      awayName="Denver Nuggets"
      restAssumed={restAssumed}
    />,
  );
}

describe('an assumed schedule is not presented as fact', () => {
  test('without the flag the server sentence is shown as-is', () => {
    renderPanel(false);
    expect(screen.getByText(/Days of rest: Boston Celtics 2/)).toBeInTheDocument();
    expect(screen.queryByText(/assumed, not measured/)).toBeNull();
  });

  test('with the flag the rest claim about two named teams is gone', () => {
    renderPanel(true);
    expect(screen.queryByText(/Days of rest: Boston Celtics 2/)).toBeNull();
    expect(screen.getByText('assumed, not measured')).toBeInTheDocument();
    expect(screen.getByText(/not telling you anything about tonight/)).toBeInTheDocument();
  });

  test('other factors are untouched by the flag', () => {
    renderPanel(true);
    expect(screen.getByText(/rated 34 Elo points above/)).toBeInTheDocument();
  });
});

describe('the contribution chart has a text equivalent', () => {
  test('each bar has an accessible name carrying its value and direction', () => {
    renderPanel(false);
    const charts = screen.getAllByRole('img');
    const names = charts.map((c) => c.getAttribute('aria-label'));
    expect(names).toContain('Team strength (Elo): plus 0.241 log-odds, favours Boston Celtics');
    expect(names).toContain('Rest and schedule: minus 0.036 log-odds, favours Denver Nuggets');
  });

  test('the same data can be read as a table', () => {
    renderPanel(false);
    fireEvent.click(screen.getByRole('button', { name: /show as table/i }));
    const table = screen.getByRole('table', { name: /factor contributions in log-odds/i });
    expect(table).toBeInTheDocument();
    expect(screen.getByRole('rowheader', { name: /Team strength/ })).toBeInTheDocument();
    expect(screen.getByText('+0.241')).toBeInTheDocument();
    expect(screen.getByText('-0.036')).toBeInTheDocument();
  });

  test('the meaning of the sign is static text, not a hover-only tooltip', () => {
    renderPanel(false);
    expect(screen.getByText(/positive number favours the home team/i)).toBeInTheDocument();
  });
});

describe('the assumed-schedule flag is read defensively', () => {
  const cases = [
    ['meta.assumed_schedule', { meta: { assumed_schedule: true } }],
    ['meta.schedule_assumed', { meta: { schedule_assumed: true } }],
    ['matchup.rest_assumed', { matchup: { rest_assumed: true } }],
    ['per-side rest_assumed', { matchup: { home: { rest_assumed: true } } }],
    ['null rest_days on both sides', { matchup: { home: { rest_days: null }, away: { rest_days: null } } }],
  ];
  test.each(cases)('%s is understood', (_name, payload) => {
    expect(isScheduleAssumed(payload)).toBe(true);
  });

  test('a measured schedule is not flagged', () => {
    expect(isScheduleAssumed(clone(sample))).toBe(false);
    expect(isScheduleAssumed(null)).toBe(false);
    expect(isScheduleAssumed({})).toBe(false);
  });
});
