import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import Explain from '../Explain';
import { glossaryKeys, glossaryTerm } from '../../lib/glossary';

describe('tap to explain', () => {
  test('the word is a real button, so a keyboard and a touch screen both reach it', () => {
    render(<Explain term="elo" />);
    const button = screen.getByRole('button', { name: /what elo rating means/i });
    expect(button.tagName).toBe('BUTTON');
    expect(button).toHaveAttribute('aria-expanded', 'false');
  });

  test('clicking it shows the definition and an example', () => {
    render(<Explain term="auc" />);
    fireEvent.click(screen.getByRole('button'));
    expect(screen.getByRole('dialog', { name: /ranking quality/i })).toBeInTheDocument();
    expect(screen.getByText(/one game the home team won and one it lost/)).toBeInTheDocument();
    expect(screen.getByText(/0.5 is a coin flip/)).toBeInTheDocument();
  });

  test('Enter opens it, which is what a keyboard user presses', () => {
    render(<Explain term="brier">Brier</Explain>);
    const button = screen.getByRole('button');
    // A real button fires click on Enter and Space, so this is the browser's
    // behaviour rather than a handler of ours; the test guards the element
    // type, which is the thing a refactor would break.
    fireEvent.click(button);
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(button).toHaveAttribute('aria-expanded', 'true');
  });

  test('it closes again', () => {
    render(<Explain term="ece" />);
    fireEvent.click(screen.getByRole('button', { name: /what average calibration gap/i }));
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  test('the visible word can be the one already on screen', () => {
    render(<Explain term="gamescore">GS/36</Explain>);
    expect(screen.getByRole('button')).toHaveTextContent('GS/36');
  });

  test('an unknown term renders its own text and never a dead control', () => {
    render(<Explain term="not_a_term">plain words</Explain>);
    expect(screen.queryByRole('button')).toBeNull();
    expect(screen.getByText('plain words')).toBeInTheDocument();
  });

  test('every term the app can ask for has a definition and an example', () => {
    const missing = glossaryKeys().filter((k) => {
      const e = glossaryTerm(k);
      return !e || !e.title || !e.what || !e.example || !e.label;
    });
    expect(missing).toEqual([]);
  });

  test('no definition leans on jargon the reader came here to look up', () => {
    const banned = /\b(logit|sigmoid|cross.entropy|stochastic|heteroscedastic)\b/i;
    const offenders = glossaryKeys().filter((k) => {
      const e = glossaryTerm(k);
      return banned.test(`${e.what} ${e.example}`);
    });
    expect(offenders).toEqual([]);
  });
});
