import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import TipoffDatePicker from '../TipoffDatePicker';

/**
 * F13 of the 2026-11-23 report. "Clear date" was a disabled text button with
 * no border, in small caps, compositing at 2.71:1 against the card, and it was
 * read as a caption rather than as a control on first look: a label saying
 * "clear date" sitting under a date field. Disabled controls are exempt from
 * WCAG 1.4.3, so this was never an accessibility failure. It was still read
 * wrongly by the first person who looked at the page, which is the thing that
 * matters here.
 */
describe('the clear control', () => {
  test('there is no control at all when there is no date to clear', () => {
    render(<TipoffDatePicker value="" onChange={() => {}} />);
    expect(screen.queryByRole('button', { name: /clear date/i })).toBeNull();
    // And nothing reading "Clear date" is left on screen to be taken for a
    // label, which was the whole complaint.
    expect(screen.queryByText(/clear date/i)).toBeNull();
  });

  test('it is a real, enabled, bordered control once a date is set', () => {
    render(<TipoffDatePicker value="2025-12-08" onChange={() => {}} />);
    const button = screen.getByRole('button', { name: /clear date/i });
    expect(button).toBeEnabled();
    expect(button.className).toMatch(/MuiButton-outlined/);
  });

  test('it clears the date it is offered for', () => {
    const onChange = jest.fn();
    render(<TipoffDatePicker value="2025-12-08" onChange={onChange} />);
    fireEvent.click(screen.getByRole('button', { name: /clear date/i }));
    expect(onChange).toHaveBeenCalledWith('');
  });

  test('a disabled picker disables the control rather than hiding it', () => {
    // Hiding it here would be the page deciding the reader had no date set
    // when they do, which is a different statement from "not now".
    render(<TipoffDatePicker value="2025-12-08" disabled onChange={() => {}} />);
    expect(screen.getByRole('button', { name: /clear date/i })).toBeDisabled();
  });

  test('the helper text still says what choosing a date buys', () => {
    render(<TipoffDatePicker value="" onChange={() => {}} />);
    expect(screen.getByText(/rest and back-to-backs are assumed neutral/))
      .toBeInTheDocument();
    render(<TipoffDatePicker value="2025-12-08" onChange={() => {}} />);
    expect(screen.getByText(/Days of rest and back-to-backs are read from this date/))
      .toBeInTheDocument();
  });
});
