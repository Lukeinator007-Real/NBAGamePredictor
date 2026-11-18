import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import PlayerImpactPanel from '../PlayerImpactPanel';
import sample from '../../lib/samplePrediction';

const colors = { home: '#007A33', away: '#0E2240' };
const clone = (x) => JSON.parse(JSON.stringify(x));

function renderPanel({ forcedOut, outNames, mutate } = {}) {
  const prediction = clone(sample);
  if (mutate) mutate(prediction);
  const onToggleOut = jest.fn();
  const onResetSide = jest.fn();
  render(
    <PlayerImpactPanel
      prediction={prediction}
      colors={colors}
      forcedOut={forcedOut || { home: [], away: [] }}
      outNames={outNames || {}}
      onToggleOut={onToggleOut}
      onResetSide={onResetSide}
    />,
  );
  return { onToggleOut, onResetSide };
}

describe('marking a player out stays reversible', () => {
  test('a marked-out player whose row the API dropped still has a control', () => {
    // This is the defect: the API sorts a forced-out player last and slices to
    // 12, so his row, and with it his checkbox, leaves the payload.
    renderPanel({
      forcedOut: { home: [999], away: [] },
      outNames: { 999: 'Jaylen Brown' },
    });
    expect(screen.queryByRole('checkbox', { name: /Jaylen Brown/ })).toBeNull();
    expect(screen.getByRole('button', { name: /put Jaylen Brown back/i })).toBeInTheDocument();
  });

  test('the undo control calls back with the same side and person id', () => {
    const { onToggleOut } = renderPanel({
      forcedOut: { home: [999], away: [] },
      outNames: { 999: 'Jaylen Brown' },
    });
    fireEvent.click(screen.getByRole('button', { name: /put Jaylen Brown back/i }));
    expect(onToggleOut).toHaveBeenCalledWith('home', 999, 'Jaylen Brown');
  });

  test('each side can be reset on its own', () => {
    const { onResetSide } = renderPanel({
      forcedOut: { home: [999], away: [] },
      outNames: { 999: 'Jaylen Brown' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Reset Boston Celtics/i }));
    expect(onResetSide).toHaveBeenCalledWith('home');
  });

  test('a name the payload never carried still gets a usable label', () => {
    renderPanel({ forcedOut: { home: [], away: [777] }, outNames: {} });
    expect(screen.getByRole('button', { name: /put player 777 back/i })).toBeInTheDocument();
  });

  test('ticking a listed player reports his name so it can be remembered', () => {
    const { onToggleOut } = renderPanel();
    fireEvent.click(screen.getByRole('checkbox', { name: /mark Jayson Tatum/ }));
    expect(onToggleOut).toHaveBeenCalledWith('home', 101, 'Jayson Tatum');
  });
});

describe('the rating is the model\'s own number', () => {
  test('the chip shows rotation talent, not the sum of the listed rows', () => {
    renderPanel();
    // Rows sum to 4.90; the model used 12.38.
    expect(screen.getByText('rating 12.38 against 11.76')).toBeInTheDocument();
    expect(screen.queryByText('rating 4.90')).toBeNull();
  });

  test('the row sum is labelled as a partial', () => {
    renderPanel();
    expect(screen.getByText(/2 players listed account for 4.90 of the 12.38 rating/))
      .toBeInTheDocument();
  });

  test('it falls back to the row sum if rotation talent is missing', () => {
    renderPanel({ mutate: (p) => { delete p.rotation; } });
    expect(screen.getByText('rating 4.90')).toBeInTheDocument();
  });

  test('the rating is shown against the other team, so the number has a scale', () => {
    renderPanel();
    expect(screen.getByText('rating 12.38 against 11.76')).toBeInTheDocument();
    expect(screen.getByText('rating 11.76 against 12.38')).toBeInTheDocument();
  });
});

describe('the participation chip states a share, not a games count', () => {
  test('a rate is rendered as a percentage of recent games', () => {
    // It used to read "played 3/5", where the 5 was the server's rolling window
    // hardcoded in the component and the 3 was a rounded reconstruction: a rate
    // of 0.5 printed as 3 of 5 when the truth was 2 or 3.
    renderPanel();
    expect(screen.getByText('played 60% of recent games')).toBeInTheDocument();
    expect(screen.queryByText(/\/5/)).toBeNull();
  });

  test('the window is named only when the service says what it is', () => {
    renderPanel({ mutate: (p) => { p.meta.participation_window = 5; } });
    expect(screen.getByText('played 60% of last 5 games')).toBeInTheDocument();
  });
});

describe('an empty rotation says so rather than rendering nothing', () => {
  test('a side with no players and no overrides explains itself', () => {
    renderPanel({ mutate: (p) => { p.players = p.players.filter((x) => x.side === 'home'); } });
    expect(screen.getByText(/No projected rotation came back for this team/))
      .toBeInTheDocument();
  });
});
