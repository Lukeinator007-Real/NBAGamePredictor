import React from 'react';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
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

describe('the bars are drawn on a fixed scale, not a per-render maximum', () => {
  function renderWith(values) {
    const explanation = {
      reconciles: true,
      counter_case: 'none',
      groups: values.map((logodds, i) => ({
        id: `g${i}`, label: `Factor ${i}`, logodds, sentence: `Sentence ${i}`,
      })),
    };
    const { container } = render(
      <KeyFactorsPanel explanation={explanation} colors={colors}
                       homeName="Boston Celtics" awayName="Denver Nuggets" />,
    );
    // The first rect belongs to the scale strip, so read the bars by row.
    return Array.from(container.querySelectorAll('svg[role="img"] rect'))
      .map((r) => parseFloat(r.getAttribute('width')));
  }

  test('the same value draws the same length whatever else is in the response', () => {
    // This is the defect the fixed domain fixes: a 0.24 factor used to render
    // full length next to a 0.03 one and also full length on its own.
    const [small] = renderWith([0.24, 0.03]);
    cleanup();
    const [alone] = renderWith([0.24, 0.20]);
    expect(small).toBeCloseTo(alone, 5);
  });

  test('a bigger contribution draws a longer bar', () => {
    const [big, little] = renderWith([0.8, 0.1]);
    expect(big).toBeGreaterThan(little * 4);
  });

  test('a contribution past the end of the scale is capped and marked', () => {
    const widths = renderWith([2.72]);
    expect(widths[0]).toBeCloseTo(48, 5);
    expect(screen.getByRole('img').getAttribute('aria-label'))
      .toMatch(/past the end of the scale/);
  });

  test('a tiny contribution is still drawn, as tiny rather than absent', () => {
    const widths = renderWith([0.0001]);
    expect(widths[0]).toBeGreaterThan(0);
    expect(widths[0]).toBeLessThan(1);
  });

  test('the scale is described in words as well as drawn', () => {
    renderWith([0.2]);
    expect(screen.getByText(/fixed from minus 1 to plus 1 log-odds/)).toBeInTheDocument();
    expect(screen.getByText('favours Boston Celtics')).toBeInTheDocument();
    expect(screen.getByText('favours Denver Nuggets')).toBeInTheDocument();
  });
});

describe('a missing contribution does not take the panel down', () => {
  test('a null logodds is reported as not reported, in bars and in the table', () => {
    const explanation = {
      reconciles: true,
      counter_case: 'none',
      groups: [
        { id: 'a', label: 'Team strength', logodds: null, sentence: 'x' },
        { id: 'b', label: 'Rest and schedule', logodds: -0.04, sentence: 'y' },
      ],
    };
    render(
      <KeyFactorsPanel explanation={explanation} colors={colors}
                       homeName="Boston Celtics" awayName="Denver Nuggets" />,
    );
    expect(screen.getByText(/contribution was not reported/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /show as table/i }));
    expect(screen.getByText('not reported')).toBeInTheDocument();
    expect(screen.getByText('unknown')).toBeInTheDocument();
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

describe('a breakdown that did not arrive says so', () => {
  test('an empty group list explains the gap instead of rendering nothing', () => {
    render(
      <KeyFactorsPanel
        explanation={{ groups: [] }}
        colors={colors}
        homeName="Boston Celtics"
        awayName="Denver Nuggets"
      />,
    );
    expect(screen.getByRole('heading', { name: 'Why' })).toBeInTheDocument();
    expect(screen.getByText(/arrived without its factor breakdown/)).toBeInTheDocument();
  });

  test('a missing explanation object is handled the same way', () => {
    render(
      <KeyFactorsPanel
        explanation={null}
        colors={colors}
        homeName="Boston Celtics"
        awayName="Denver Nuggets"
      />,
    );
    expect(screen.getByText(/arrived without its factor breakdown/)).toBeInTheDocument();
  });
});
