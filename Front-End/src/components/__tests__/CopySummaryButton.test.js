import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import CopySummaryButton from '../CopySummaryButton';
import sample from '../../lib/samplePrediction';
import { wholePercentPair } from '../../lib/predictionFields';

/**
 * The two percentages as the page rounds them, read out of the generated
 * fixture rather than retyped from it. A hand-maintained copy of a served
 * value is the drift this fixture change closed.
 */
const WHOLE = wholePercentPair(sample.probability.home, sample.probability.away);

/** Replace navigator.clipboard, which jsdom does not provide. */
function withClipboard(writeText) {
  Object.defineProperty(window.navigator, 'clipboard', {
    value: writeText ? { writeText } : undefined,
    configurable: true,
  });
}

afterEach(() => { withClipboard(null); });

describe('copy summary as text', () => {
  test('the click writes the summary, qualifiers included, to the clipboard', async () => {
    const writeText = jest.fn(() => Promise.resolve());
    withClipboard(writeText);
    render(<CopySummaryButton prediction={sample} />);

    fireEvent.click(screen.getByRole('button', { name: /copy summary as text/i }));

    expect(writeText).toHaveBeenCalledTimes(1);
    const text = writeText.mock.calls[0][0];
    expect(text).toContain(`Boston Celtics ${WHOLE.home}% at home against `
      + `Denver Nuggets ${WHOLE.away}%`);
    expect(text).toMatch(/No injury or lineup news is in this/);
    expect(text).toMatch(/Team and roster data/);
    expect(text).toMatch(/betting advice/);
    expect(await screen.findByText(/^Copied\./)).toBeInTheDocument();
  });

  test('a refused clipboard falls back to text the reader can select and copy', async () => {
    const writeText = jest.fn(() => Promise.reject(new Error('denied')));
    withClipboard(writeText);
    render(<CopySummaryButton prediction={sample} />);

    fireEvent.click(screen.getByRole('button', { name: /copy summary as text/i }));

    const area = await screen.findByLabelText(/prediction summary, ready to copy/i);
    expect(area.value).toContain(`Boston Celtics ${WHOLE.home}% at home`);
    expect(screen.getByText(/would not let the page write to the clipboard/))
      .toBeInTheDocument();
  });

  test('a browser with no clipboard API at all gets the same fallback', async () => {
    withClipboard(null);
    render(<CopySummaryButton prediction={sample} />);
    fireEvent.click(screen.getByRole('button', { name: /copy summary as text/i }));
    expect(await screen.findByLabelText(/prediction summary, ready to copy/i)).toBeInTheDocument();
  });

  test('the confirmation does not sit under a different prediction', async () => {
    const writeText = jest.fn(() => Promise.resolve());
    withClipboard(writeText);
    const { rerender } = render(<CopySummaryButton prediction={sample} />);
    fireEvent.click(screen.getByRole('button', { name: /copy summary as text/i }));
    await screen.findByText(/^Copied\./);

    const other = JSON.parse(JSON.stringify(sample));
    other.matchup.home.full_name = 'Atlanta Hawks';
    rerender(<CopySummaryButton prediction={other} />);
    expect(screen.queryByText(/^Copied\./)).toBeNull();
  });

  test('nothing renders without a prediction', () => {
    const { container } = render(<CopySummaryButton prediction={null} />);
    expect(container).toBeEmptyDOMElement();
  });
});
