import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import App from './App';
import sample from './lib/samplePrediction';

function mockFetchOnce(body, ok = true) {
  global.fetch = jest.fn(() => Promise.resolve({
    ok,
    status: ok ? 200 : 500,
    json: () => Promise.resolve(body),
  }));
}

afterEach(() => { delete global.fetch; });

test('the empty state asks for two teams and fires no request', () => {
  mockFetchOnce(sample);
  render(<App />);
  expect(screen.getByRole('heading', { name: 'Game Predictor' })).toBeInTheDocument();
  expect(screen.getByText(/Pick a home and an away team/)).toBeInTheDocument();
  expect(global.fetch).not.toHaveBeenCalled();
});

test('picking both teams renders the verdict with its date', async () => {
  mockFetchOnce(sample);
  render(<App />);

  fireEvent.mouseDown(screen.getByRole('combobox', { name: /home team/i }));
  fireEvent.click(screen.getByRole('option', { name: 'Boston Celtics' }));
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /away team/i }));
  fireEvent.click(screen.getByRole('option', { name: 'Denver Nuggets' }));

  await waitFor(() => expect(global.fetch).toHaveBeenCalled());
  expect(await screen.findByText('58.3%')).toBeInTheDocument();
  expect(screen.getByText(/Prediction for Dec 7, 2025/)).toBeInTheDocument();
  expect(screen.getByText('Clear lean: Boston Celtics')).toBeInTheDocument();
});

test('the tabs are wired to a panel', async () => {
  mockFetchOnce(sample);
  render(<App />);
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /home team/i }));
  fireEvent.click(screen.getByRole('option', { name: 'Boston Celtics' }));
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /away team/i }));
  fireEvent.click(screen.getByRole('option', { name: 'Denver Nuggets' }));

  const why = await screen.findByRole('tab', { name: 'Why' });
  expect(why).toHaveAttribute('aria-controls', 'panel-0');
  const panel = screen.getByRole('tabpanel');
  expect(panel).toHaveAttribute('aria-labelledby', 'tab-0');

  fireEvent.click(screen.getByRole('tab', { name: 'Players' }));
  expect(screen.getByRole('tabpanel')).toHaveAttribute('aria-labelledby', 'tab-1');
  expect(await screen.findByText('rating 12.38')).toBeInTheDocument();
});

test('a fast response never shows the progress bar', async () => {
  mockFetchOnce(sample);
  render(<App />);
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /home team/i }));
  fireEvent.click(screen.getByRole('option', { name: 'Boston Celtics' }));
  fireEvent.mouseDown(screen.getByRole('combobox', { name: /away team/i }));
  fireEvent.click(screen.getByRole('option', { name: 'Denver Nuggets' }));
  await waitFor(() => expect(global.fetch).toHaveBeenCalled());
  expect(screen.queryByRole('progressbar')).toBeNull();
});
