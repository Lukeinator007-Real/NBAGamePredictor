import React from 'react';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import KeyFactorsPanel from '../KeyFactorsPanel';
import sample from '../../lib/samplePrediction';
import { isScheduleAssumed } from '../../lib/predictionFields';
import { CHART_INK } from '../../theme';

const colors = { home: '#007A33', away: '#0E2240' };
const clone = (x) => JSON.parse(JSON.stringify(x));

/** One group out of the captured payload, by id. */
const group = (id) => sample.explanation.groups.find((g) => g.id === id);

/**
 * How the panel writes one contribution, spoken and in the table. Three
 * decimals and the sign words are the component's contract; the numbers they
 * are applied to come out of the captured payload, so a regenerated fixture
 * moves these expectations with it instead of breaking them.
 */
const spoken = ({ logodds: n }) => `${n > 0 ? 'plus' : 'minus'} ${Math.abs(n).toFixed(3)} log-odds`;
const signed = ({ logodds: n }) => `${n > 0 ? '+' : ''}${n.toFixed(3)}`;

/** The payload with a schedule actually loaded, which the fixture does not have. */
function measuredSchedule(p) {
  ['home', 'away'].forEach((side) => {
    p.matchup[side].rest_assumed = false;
    p.matchup[side].rest_days = 2;
    p.matchup[side].is_back_to_back = false;
  });
  delete p.schedule;
  return p;
}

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
    // Read out of the captured payload rather than quoted, because the point
    // of the flag is that the component prints what the server said when it
    // is not told otherwise, whatever the server happens to be saying.
    renderPanel(false);
    expect(screen.getByText(group('rest_schedule').sentence)).toBeInTheDocument();
    expect(screen.queryByText(/assumed, not measured/)).toBeNull();
  });

  test('with the flag the rest claim about two named teams is gone', () => {
    renderPanel(true);
    expect(screen.queryByText(group('rest_schedule').sentence)).toBeNull();
    expect(screen.getByText('assumed, not measured')).toBeInTheDocument();
    expect(screen.getByText(/not telling you anything about tonight/)).toBeInTheDocument();
  });

  test('other factors are untouched by the flag', () => {
    renderPanel(true);
    expect(screen.getByText(group('team_strength').sentence)).toBeInTheDocument();
  });
});

describe('the contribution chart has a text equivalent', () => {
  test('each bar has an accessible name carrying its value and direction', () => {
    renderPanel(false);
    const charts = screen.getAllByRole('img');
    const names = charts.map((c) => c.getAttribute('aria-label'));
    expect(names).toContain(`Team strength (Elo): ${spoken(group('team_strength'))}, `
      + 'favours Denver Nuggets');
    expect(names).toContain(`Rotation depth and shape: ${spoken(group('rotation_shape'))}, `
      + 'favours Boston Celtics');
    // The direction word is the half a reader could be misled by, so the sign
    // that produced it is pinned rather than the value retyped: a negative
    // contribution has to say minus and name the away team.
    expect(group('team_strength').logodds).toBeLessThan(0);
    expect(group('rotation_shape').logodds).toBeGreaterThan(0);
  });

  test('the same data can be read as a table', () => {
    renderPanel(false);
    fireEvent.click(screen.getByRole('button', { name: /show as table/i }));
    const table = screen.getByRole('table', { name: /factor contributions in log-odds/i });
    expect(table).toBeInTheDocument();
    expect(screen.getByRole('rowheader', { name: /Team strength/ })).toBeInTheDocument();
    expect(screen.getByText(signed(group('team_strength')))).toBeInTheDocument();
    expect(screen.getByText(signed(group('rotation_shape')))).toBeInTheDocument();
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
    expect(screen.getByText(/fixed from minus 0.5 to plus 0.5 log-odds/)).toBeInTheDocument();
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
    // The captured payload IS assumed: no schedule is loaded in this build, so
    // the server withholds rest and says so. The negative case has to be built.
    expect(isScheduleAssumed(clone(sample))).toBe(true);
    expect(isScheduleAssumed(measuredSchedule(clone(sample)))).toBe(false);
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

describe('the chart is drawn for the data it actually carries', () => {
  function renderBars(values) {
    const explanation = {
      reconciles: true,
      counter_case: 'none',
      groups: values.map((logodds, i) => ({
        id: `g${i}`, label: `Factor ${i}`, logodds, sentence: `Sentence ${i}`,
      })),
    };
    return render(
      <KeyFactorsPanel explanation={explanation} colors={colors}
                       homeName="Boston Celtics" awayName="Denver Nuggets" />,
    );
  }

  test('a median contribution is a bar a reader can see', () => {
    // Measured over 360 probed group values: median absolute contribution
    // 0.076, p90 0.453, p99 0.766. At the old domain of plus or minus 1.0 the
    // median bar was 3.6 percent of the half-width, about 16px on a 911px
    // panel, and roughly 90 percent of the chart's ink area was permanently
    // empty. The half-width is 48 percent of the panel either side of zero.
    const { container } = renderBars([0.076]);
    const w = parseFloat(container.querySelector('svg[role="img"] rect').getAttribute('width'));
    expect(w).toBeCloseTo((0.076 / 0.5) * 48, 5);
    expect(w).toBeGreaterThan(7);
  });

  test('one continuous zero rule is drawn behind all the bars, not a stub each', () => {
    // The per-row line was occluded by the bar's own outline and survived only
    // as a 3px stub above and below each bar, with 20px of nothing between
    // rows, so there was no continuous reference anywhere in the chart.
    const { container } = renderBars([0.2, -0.3, 0.05]);
    const perRow = container.querySelectorAll('svg[role="img"] line');
    expect(perRow).toHaveLength(0);
    const rules = Array.from(container.querySelectorAll('div[aria-hidden="true"]'))
      .map((d) => window.getComputedStyle(d))
      .filter((style) => style.position === 'absolute' && style.width === '2px');
    expect(rules).toHaveLength(1);
    expect(rules[0].left).toBe('calc(50% - 1px)');
    expect(rules[0].top).toBe('0px');
    expect(rules[0].bottom).toBe('0px');
  });

  test('the off-scale caret is drawn in the validated outline, not a brand fill', () => {
    // It was the one mark in this SVG using the raw team colour, measured at
    // 1.59:1 (Denver) on the white card and 1.56:1 (Milwaukee, Utah) on the
    // dark one, for the only mark that says the bar is clipped.
    const { container } = renderBars([0.9]);
    const caret = container.querySelector('svg[role="img"] text');
    expect(caret.textContent).toBe('>');
    expect(caret.getAttribute('fill')).toBe(CHART_INK.light.outline);
    expect(caret.getAttribute('fill')).not.toBe(colors.home);
  });

  test('neither chart toggle claims to be a disclosure', () => {
    renderBars([0.2]);
    const button = screen.getByRole('button', { name: /show as table/i });
    expect(button).not.toHaveAttribute('aria-expanded');
    fireEvent.click(button);
    expect(screen.getByRole('button', { name: /show as bars/i }))
      .not.toHaveAttribute('aria-expanded');
  });
});
