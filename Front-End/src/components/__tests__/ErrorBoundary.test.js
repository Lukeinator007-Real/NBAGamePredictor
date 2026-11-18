import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import ErrorBoundary from '../ErrorBoundary';

/** Stands in for the real crash: a payload number that is not a number. */
function Boom({ value }) {
  return <div>{value.toFixed(2)}</div>;
}

describe('a render error shows a usable message instead of a blank page', () => {
  let logged;
  beforeEach(() => {
    // React logs the caught error itself, and the boundary logs the component
    // stack. Neither is a test failure, but both would drown the output.
    logged = jest.spyOn(console, 'error').mockImplementation(() => {});
  });
  afterEach(() => logged.mockRestore());

  test('the fallback names the section, explains itself and offers a way on', () => {
    render(
      <ErrorBoundary label="The Why panel">
        <Boom value={null} />
      </ErrorBoundary>,
    );
    expect(screen.getByRole('alert')).toBeInTheDocument();
    expect(screen.getByText(/The Why panel could not be displayed/)).toBeInTheDocument();
    expect(screen.getByText(/shape this page did not expect/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /try again/i })).toBeInTheDocument();
  });

  test('healthy children are rendered untouched', () => {
    render(<ErrorBoundary label="x"><Boom value={1.5} /></ErrorBoundary>);
    expect(screen.getByText('1.50')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  test('Try again remounts the subtree, and catches again rather than looping', () => {
    render(<ErrorBoundary label="The Why panel"><Boom value={null} /></ErrorBoundary>);
    fireEvent.click(screen.getByRole('button', { name: /try again/i }));
    // The payload is still bad, so the fallback comes straight back. What
    // matters is that the click is the only thing that retries.
    expect(screen.getByText(/The Why panel could not be displayed/)).toBeInTheDocument();
  });
});
