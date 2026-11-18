import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { createTheme, ThemeProvider } from '@mui/material/styles';
import ReliabilityCurve from '../ReliabilityCurve';

const PAYLOAD = {
  reliability: [
    { bin_low: 0.3, bin_high: 0.4, predicted_mean: 0.3528, observed_rate: 0.3198, n: 541 },
    { bin_low: 0.5, bin_high: 0.6, predicted_mean: 0.5501, observed_rate: 0.5813, n: 1003 },
    { bin_low: 0.0, bin_high: 0.1, predicted_mean: 0.0796, observed_rate: 0.1429, n: 21 },
  ],
};

describe('the calibration curve', () => {
  test('it draws nothing when the endpoint sends no table', () => {
    const { container } = render(<ReliabilityCurve payload={{ build_id: 'x' }} />);
    expect(container).toBeEmptyDOMElement();
  });

  test('it draws nothing rather than a one-point chart', () => {
    const { container } = render(
      <ReliabilityCurve payload={{ reliability: [PAYLOAD.reliability[0]] }} />,
    );
    expect(container).toBeEmptyDOMElement();
  });

  test('the chart has an accessible name carrying the numbers it draws', () => {
    render(<ReliabilityCurve payload={PAYLOAD} />);
    const name = screen.getByRole('img').getAttribute('aria-label');
    expect(name).toMatch(/1,565 games in 3 groups/);
    expect(name).toMatch(/The largest group: it said 55% and the home team won 58%/);
  });

  test('the bin counts are on screen, not only encoded as dot size', () => {
    const { container } = render(<ReliabilityCurve payload={PAYLOAD} />);
    const labels = Array.from(container.querySelectorAll('text')).map((t) => t.textContent);
    expect(labels).toContain('1,003');
    expect(labels).toContain('21');
  });

  test('dot size tracks the number of games, so a thin group reads as thin', () => {
    const { container } = render(<ReliabilityCurve payload={PAYLOAD} />);
    const radii = Array.from(container.querySelectorAll('circle'))
      .map((c) => Number(c.getAttribute('r')));
    expect(radii).toHaveLength(3);
    expect(Math.min(...radii)).toBeLessThan(Math.max(...radii));
  });

  test('each point carries the interval its count supports', () => {
    const { container } = render(<ReliabilityCurve payload={PAYLOAD} />);
    const bars = Array.from(container.querySelectorAll('g line'));
    expect(bars.length).toBeGreaterThanOrEqual(3);
  });

  test('the same data is available as a table', () => {
    render(<ReliabilityCurve payload={PAYLOAD} />);
    fireEvent.click(screen.getByRole('button', { name: /show as table/i }));
    const table = screen.getByRole('table', { name: /calibration by predicted probability/i });
    expect(table).toBeInTheDocument();
    expect(screen.getByText('+3.1 points')).toBeInTheDocument();
    expect(screen.getByText(/21 \(thin\)/)).toBeInTheDocument();
  });

  test('the caption says what the picture means in plain words', () => {
    render(<ReliabilityCurve payload={PAYLOAD} />);
    expect(screen.getByText(/the home team actually won 58% of the time/)).toBeInTheDocument();
    expect(screen.getByText(/A dot on the dashed line means/)).toBeInTheDocument();
  });

  test('it takes its ink from the theme, so a dark surface is drawn differently', () => {
    const draw = (mode) => {
      const { container } = render(
        <ThemeProvider theme={createTheme({ palette: { mode } })}>
          <ReliabilityCurve payload={PAYLOAD} />
        </ThemeProvider>,
      );
      const diagonal = container.querySelector('line[stroke-dasharray]');
      const dot = container.querySelector('circle');
      return { ink: diagonal.getAttribute('stroke'), dotStroke: dot.getAttribute('stroke') };
    };
    const light = draw('light');
    const dark = draw('dark');
    // A chart that hardcoded light-mode ink would be identical in both.
    expect(dark.ink).not.toBe(light.ink);
    expect(dark.dotStroke).not.toBe(light.dotStroke);
  });
});
