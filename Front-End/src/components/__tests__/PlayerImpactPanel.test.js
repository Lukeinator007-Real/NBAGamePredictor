import React from 'react';
import { fireEvent, render, screen, within } from '@testing-library/react';
import PlayerImpactPanel from '../PlayerImpactPanel';
import sample from '../../lib/samplePrediction';

const colors = { home: '#007A33', away: '#0E2240' };
const clone = (x) => JSON.parse(JSON.stringify(x));

/** The first row the payload lists for a side, so no name is hardcoded here. */
const firstOf = (side) => sample.players.find((p) => p.side === side);

/** The captured rotation figures, read rather than quoted. */
const rowsOf = (side) => sample.players.filter((p) => p.side === side);
const rowSum = (side) => rowsOf(side).reduce((s, p) => s + p.contribution, 0);
/** The NAMED players, which is what the caption counts: the synthetic row
 *  carries the minutes the table does not list and is not a player. */
const namedOf = (side) => rowsOf(side)
  .filter((p) => p.status !== 'minutes_not_listed');

/** The synthetic row the API appends when a side has more slots than rows. */
const unlistedRow = (side) => ({
  person_id: null,
  name: 'Replacement and bench minutes (4 players not listed)',
  side,
  team_id: 1610612738,
  exp_minutes: 60.0,
  minute_share: 0.0,
  participation_rate: null,
  gs36: null,
  pm36: null,
  effective_gs36: null,
  contribution: 0.0,
  status: 'minutes_not_listed',
});

/**
 * Each side's rotation rating as the chip prints it. Two decimals is the
 * component's rule; the figures are the captured payload's.
 */
const RATING = {
  home: sample.rotation.home.talent.toFixed(2),
  away: sample.rotation.away.talent.toFixed(2),
};

function renderPanel({ forcedOut, outNames, mutate, fromLink } = {}) {
  const prediction = clone(sample);
  if (mutate) mutate(prediction);
  const onToggleOut = jest.fn();
  const onResetSide = jest.fn();
  const view = render(
    <PlayerImpactPanel
      prediction={prediction}
      colors={colors}
      forcedOut={forcedOut || { home: [], away: [] }}
      outNames={outNames || {}}
      onToggleOut={onToggleOut}
      onResetSide={onResetSide}
      fromLink={fromLink}
    />,
  );
  return { onToggleOut, onResetSide, view, prediction };
}

describe('marking a player out stays reversible', () => {
  test('a marked-out player whose row the API dropped still has a control', () => {
    // This is the defect: the API sorts a forced-out player last and slices to
    // 12, so his row, and with it his checkbox, leaves the payload.
    renderPanel({
      forcedOut: { home: [999], away: [] },
      outNames: { 999: 'Kristaps Porzingis' },
    });
    expect(screen.queryByRole('checkbox', { name: /Kristaps Porzingis/ })).toBeNull();
    expect(screen.getByRole('button', { name: /put Kristaps Porzingis back/i })).toBeInTheDocument();
  });

  test('the undo control calls back with the same side and person id', () => {
    const { onToggleOut } = renderPanel({
      forcedOut: { home: [999], away: [] },
      outNames: { 999: 'Kristaps Porzingis' },
    });
    fireEvent.click(screen.getByRole('button', { name: /put Kristaps Porzingis back/i }));
    expect(onToggleOut).toHaveBeenCalledWith('home', 999, 'Kristaps Porzingis');
  });

  test('each side can be reset on its own', () => {
    const { onResetSide } = renderPanel({
      forcedOut: { home: [999], away: [] },
      outNames: { 999: 'Kristaps Porzingis' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Reset Boston Celtics/i }));
    expect(onResetSide).toHaveBeenCalledWith('home');
  });

  test('a name the payload never carried still gets a usable label', () => {
    renderPanel({ forcedOut: { home: [], away: [777] }, outNames: {} });
    expect(screen.getByRole('button', { name: /put player 777 back/i })).toBeInTheDocument();
  });

  test('ticking a listed player reports his name so it can be remembered', () => {
    const player = firstOf('home');
    const { onToggleOut } = renderPanel();
    fireEvent.click(screen.getByRole('checkbox', { name: new RegExp(`mark ${player.name}`) }));
    expect(onToggleOut).toHaveBeenCalledWith('home', player.person_id, player.name);
  });
});

describe('the keyboard is not dropped when the control unmounts', () => {
  // Marking a player out zeroes his weight, so the API drops his row from the
  // top twelve, so the checkbox the reader just activated is removed from the
  // document and focus falls to the body. That happened on every single use of
  // the only interactive control in the product.
  test('focus lands on the chip that replaces the vanished checkbox', () => {
    const player = firstOf('home');
    const onToggleOut = jest.fn();
    const base = {
      colors,
      outNames: { [player.person_id]: player.name },
      onToggleOut,
      onResetSide: jest.fn(),
    };
    const { rerender } = render(
      <PlayerImpactPanel prediction={clone(sample)}
                         forcedOut={{ home: [], away: [] }} {...base} />,
    );
    const box = screen.getByRole('checkbox', { name: new RegExp(`mark ${player.name}`) });
    box.focus();
    fireEvent.click(box);
    expect(onToggleOut).toHaveBeenCalled();

    // What the app does next: the override goes into state and the API answers
    // with a payload that no longer lists him.
    const dropped = clone(sample);
    dropped.players = dropped.players.filter((p) => p.person_id !== player.person_id);
    rerender(
      <PlayerImpactPanel prediction={dropped}
                         forcedOut={{ home: [player.person_id], away: [] }} {...base} />,
    );

    const chip = screen.getByRole('button', { name: new RegExp(`put ${player.name} back`) });
    expect(document.activeElement).toBe(chip);
  });

  /**
   * F16 of the 2026-11-23 report, which is the same defect one control along.
   * "Reset <team> availability" lives inside the block that only exists while
   * something is marked out, so a successful reset removes the button that did
   * it, focus falls to the body, and the control whose whole job was to put
   * things back returns a keyboard reader to the top of the page.
   */
  test('a successful reset does not drop the keyboard on the floor', () => {
    const player = firstOf('home');
    const base = {
      colors,
      outNames: { [player.person_id]: player.name },
      onToggleOut: jest.fn(),
      onResetSide: jest.fn(),
    };
    const dropped = clone(sample);
    dropped.players = dropped.players.filter((p) => p.person_id !== player.person_id);
    const { rerender } = render(
      <PlayerImpactPanel prediction={dropped}
                         forcedOut={{ home: [player.person_id], away: [] }} {...base} />,
    );
    const reset = screen.getByRole('button', { name: /Reset .* availability/ });
    reset.focus();
    expect(document.activeElement).toBe(reset);
    fireEvent.click(reset);
    expect(base.onResetSide).toHaveBeenCalledWith('home');

    // What the app does next: the side's overrides are cleared and the API
    // answers with the full rotation again, which unmounts the button.
    rerender(
      <PlayerImpactPanel prediction={clone(sample)}
                         forcedOut={{ home: [], away: [] }} {...base} />,
    );

    expect(screen.queryByRole('button', { name: /Reset .* availability/ })).toBeNull();
    expect(document.activeElement).not.toBe(document.body);
    // On the control that replaces it: the first Out box on that side, which
    // starts the same action again.
    expect(document.activeElement).toHaveAttribute('type', 'checkbox');
  });

  test('a reset while focus is elsewhere leaves focus where the reader put it', () => {
    const player = firstOf('home');
    const base = {
      colors,
      outNames: { [player.person_id]: player.name },
      onToggleOut: jest.fn(),
      onResetSide: jest.fn(),
    };
    const dropped = clone(sample);
    dropped.players = dropped.players.filter((p) => p.person_id !== player.person_id);
    const { rerender } = render(
      <PlayerImpactPanel prediction={dropped}
                         forcedOut={{ home: [player.person_id], away: [] }} {...base} />,
    );
    fireEvent.click(screen.getByRole('button', { name: /Reset .* availability/ }));
    // Something else takes focus before the answer lands, which is a thing a
    // reader can do. The rescue must not steal it back.
    const away = screen.getAllByRole('checkbox')[screen.getAllByRole('checkbox').length - 1];
    away.focus();
    rerender(
      <PlayerImpactPanel prediction={clone(sample)}
                         forcedOut={{ home: [], away: [] }} {...base} />,
    );
    expect(document.activeElement).toBe(away);
  });

  test('focus is left alone when the row is still there', () => {
    const player = firstOf('home');
    const base = {
      colors, outNames: {}, onToggleOut: jest.fn(), onResetSide: jest.fn(),
    };
    const { rerender } = render(
      <PlayerImpactPanel prediction={clone(sample)}
                         forcedOut={{ home: [], away: [] }} {...base} />,
    );
    const box = screen.getByRole('checkbox', { name: new RegExp(`mark ${player.name}`) });
    box.focus();
    fireEvent.click(box);
    rerender(
      <PlayerImpactPanel prediction={clone(sample)}
                         forcedOut={{ home: [player.person_id], away: [] }} {...base} />,
    );
    expect(document.activeElement).toBe(box);
  });
});

describe('whose what-if this is', () => {
  test('by default the reader is told they marked the player out', () => {
    renderPanel({ forcedOut: { home: [999], away: [] }, outNames: { 999: 'Kristaps Porzingis' } });
    expect(screen.getByText(/Marked out by you/)).toBeInTheDocument();
  });

  test('a scenario restored from a shared link is not attributed to the reader', () => {
    renderPanel({
      forcedOut: { home: [999], away: [] },
      outNames: { 999: 'Kristaps Porzingis' },
      fromLink: true,
    });
    expect(screen.getByText(/Marked out in this link/)).toBeInTheDocument();
    expect(screen.queryByText(/Marked out by you/)).toBeNull();
  });
});

describe('the recovery controls look like controls', () => {
  test('the chip and the reset button both carry a visible outline', () => {
    // These two are the only way back from an override whose row has
    // vanished. A filled MUI chip composites at 1.19:1 against the light card
    // and 1.64:1 against the dark one, so it read as plain text at rest.
    renderPanel({ forcedOut: { home: [999], away: [] }, outNames: { 999: 'Kristaps Porzingis' } });
    const chip = screen.getByRole('button', { name: /put Kristaps Porzingis back/i });
    expect(chip.className).toMatch(/MuiChip-outlined/);
    const reset = screen.getByRole('button', { name: /Reset Boston Celtics/i });
    expect(reset.className).toMatch(/MuiButton-outlined/);
  });
});

describe('the GS/36 column is named by its own header text', () => {
  test('the column header is GS/36, not a sentence about what GS/36 means', () => {
    // A th takes its name from its contents, and the accessible name
    // computation substitutes a descendant's aria-label for that descendant's
    // text. The glossary button therefore renamed the column, and in table
    // navigation every one of the twelve cells under it was announced with
    // "What Game Score per 36 minutes (GS/36) means" in front.
    renderPanel();
    const header = screen.getAllByRole('columnheader', { name: 'GS/36' });
    expect(header.length).toBe(2);
    expect(screen.queryByRole('columnheader', { name: /What Game Score/ })).toBeNull();
    // And the control is still there, still reachable, still named.
    expect(within(header[0]).getByRole('button', { name: 'GS/36' })).toBeInTheDocument();
  });
});

describe('the rating is the model\'s own number', () => {
  // THESE TWO TESTS WERE REWRITTEN, and the reason belongs here rather than in
  // a commit message. They asserted that the rows do NOT sum to the chip, and
  // that the caption calls the list "Partial". Both were true only because of
  // round 2's F7: the API shared each player's minutes on a weight that is
  // zero for a sat slot and priced the share at his own GS/36 rather than at
  // the rating of whoever plays those minutes, so the column could not add up.
  // It adds up now, so the old assertions pinned the defect. The INTENT they
  // were written for is preserved below and is the thing worth keeping: the
  // chip must be the model's own figure, not a number this component computed.
  // The figures are read from the captured payload, as the rest of this file
  // now does, so a regenerated fixture moves them.
  test('the chip is the payload figure, not a sum this component computed', () => {
    // Proved by divergence rather than by coincidence: knock a contribution
    // out of the payload and the chip must not move, because it never read the
    // rows in the first place.
    renderPanel({ mutate: (p) => { p.players[0].contribution = 99; } });
    expect(screen.getByText(`rating ${RATING.home} against ${RATING.away}`))
      .toBeInTheDocument();
    expect(screen.queryByText(/rating 1[0-9][0-9]/)).toBeNull();
  });

  test('the caption says the column adds up, because it does', () => {
    renderPanel();
    expect(rowSum('home')).toBeCloseTo(sample.rotation.home.talent, 2);
    expect(screen.getByText(
      new RegExp(`These ${namedOf('home').length} rows add up to the `
        + `${RATING.home} rating the model used`),
    )).toBeInTheDocument();
    expect(screen.queryByText(/Partial:/)).toBeNull();
  });

  test('a genuine shortfall is still reported as one', () => {
    // The residual branch is kept for the case where the payload and the model
    // really do disagree, which is a finding rather than the normal state of
    // the table.
    renderPanel({ mutate: (p) => { p.players = p.players.filter((x, i) => i !== 0); } });
    expect(screen.getByText(/is unaccounted for/)).toBeInTheDocument();
  });

  test('it falls back to the row sum if rotation talent is missing', () => {
    renderPanel({ mutate: (p) => { delete p.rotation; } });
    // No rotation block means no opponent figure either, so the chip is the
    // bare row sum and says so.
    expect(screen.getByText(`rating ${rowSum('home').toFixed(2)}`)).toBeInTheDocument();
  });

  test('the rating is shown against the other team, so the number has a scale', () => {
    renderPanel();
    expect(screen.getByText(`rating ${RATING.home} against ${RATING.away}`))
      .toBeInTheDocument();
    expect(screen.getByText(`rating ${RATING.away} against ${RATING.home}`))
      .toBeInTheDocument();
  });
});

describe('the participation chip states a share, not a games count', () => {
  test('a rate is rendered as a percentage of recent games', () => {
    // It used to read "played 3/5", where the 5 was the server's rolling window
    // hardcoded in the component and the 3 was a rounded reconstruction: a rate
    // of 0.5 printed as 3 of 5 when the truth was 2 or 3.
    renderPanel();
    expect(screen.getAllByText('played 60% of recent games')).toHaveLength(3);
    expect(screen.getAllByText('played 40% of recent games')).toHaveLength(2);
    expect(screen.queryByText(/\/5/)).toBeNull();
  });

  test('a full-participation player gets no chip at all', () => {
    renderPanel();
    expect(screen.queryByText('played 100% of recent games')).toBeNull();
  });

  test('the window is named only when the service says what it is', () => {
    renderPanel({ mutate: (p) => { p.meta.participation_window = 5; } });
    expect(screen.getAllByText('played 60% of last 5 games')).toHaveLength(3);
  });
});

describe('an empty rotation says so rather than rendering nothing', () => {
  test('a side with no players and no overrides explains itself', () => {
    renderPanel({ mutate: (p) => { p.players = p.players.filter((x) => x.side === 'home'); } });
    expect(screen.getByText(/No projected rotation came back for this team/))
      .toBeInTheDocument();
  });
});

describe('the layout stops clipping the Out column', () => {
  test('each side is a full-width row until there is room for two tables', () => {
    // Measured in a browser: at a 1024px window each side box was 440px wide
    // against a table that wants 474, so the Out header rendered as one
    // clipped glyph and 34 of the checkbox's 38px were off screen, for a
    // control the copy tells the reader to use. Two of these tables need about
    // 1100px of container, so they stack below lg rather than below md.
    const { view } = renderPanel();
    const table = view.container.querySelector('table');
    const sideBox = table.closest('div').parentElement;
    // jsdom's computed style does not carry flex-basis, so the rule emotion
    // emitted is read out of the stylesheet instead. lg is MUI's 1200px.
    const cls = Array.from(sideBox.classList).find((c) => c.startsWith('css-'));
    const css = Array.from(document.styleSheets)
      .flatMap((sheet) => Array.from(sheet.cssRules || []))
      .map((rule) => rule.cssText)
      .filter((text) => text.includes(cls))
      .join('')
      .split(' ')
      .join('');
    expect(css).toContain('flex-basis:100%');
    expect(css).toContain('min-width:1200px');
    expect(css).toContain('flex-basis:calc(50%-16px)');
  });

  test('below sm each player is a card with a labelled Out control', () => {
    const real = window.matchMedia;
    window.matchMedia = (query) => ({
      matches: /max-width/.test(query),
      media: query,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    });
    try {
      const { view } = renderPanel();
      expect(view.container.querySelector('table')).toBeNull();
      const player = firstOf('home');
      expect(screen.getByRole('checkbox', { name: new RegExp(`mark ${player.name}`) }))
        .toBeInTheDocument();
      expect(screen.getAllByText('Out').length).toBeGreaterThan(1);
      expect(screen.getByText(new RegExp(`Proj min ${player.exp_minutes.toFixed(1)}`)))
        .toBeInTheDocument();
    } finally {
      window.matchMedia = real;
    }
  });
});


// Round 2, F7. The API sends minute_share and nothing rendered it, which is
// why no reader could check a row: Rating points is minute share times the
// rating of whoever plays those minutes, and only one of the three was shown.
describe('the table can be reconciled by eye', () => {
  test('the minute share column is rendered', () => {
    renderPanel();
    // One header per side.
    expect(screen.getAllByRole('columnheader', { name: 'Min share' })).toHaveLength(2);
    const share = rowsOf('home')[0].minute_share;
    expect(screen.getAllByText(`${(share * 100).toFixed(1)}%`).length).toBeGreaterThan(0);
  });

  test('a share the payload omitted leaves the cell empty rather than printing junk', () => {
    renderPanel({ mutate: (p) => { delete p.players[0].minute_share; } });
    expect(screen.queryByText(/NaN/)).toBeNull();
  });

  test('a sat player shows the replacement rating his minutes are priced at', () => {
    renderPanel({
      mutate: (p) => {
        p.players[0].status = 'user_marked_out';
        p.players[0].gs36 = 16.4;
        p.players[0].effective_gs36 = 7.5;
      },
    });
    // Both figures: his own, struck through, and the one the model used.
    expect(screen.getAllByText('16.4').length).toBeGreaterThan(0);
    expect(screen.getAllByText('7.5').length).toBeGreaterThan(0);
  });

  test('the row carrying the minutes not listed has no checkbox', () => {
    renderPanel({ mutate: (p) => { p.players.push(unlistedRow('home')); } });
    expect(screen.getByText(/4 players not listed/)).toBeInTheDocument();
    expect(screen.queryByRole('checkbox', { name: /not listed/ })).toBeNull();
  });

  test('the unlisted row is not counted as a player in the caption', () => {
    // Both sides list twelve, so "These 12 rows" appears twice; what matters
    // is that pushing a thirteenth ROW onto the home side does not make it
    // thirteen PLAYERS.
    renderPanel({ mutate: (p) => { p.players.push(unlistedRow('home')); } });
    expect(screen.getAllByText(/These 12 rows/)).toHaveLength(2);
    expect(screen.queryByText(/These 13 rows/)).toBeNull();
  });

  test('the unlisted row never grows a participation chip from a null rate', () => {
    renderPanel({ mutate: (p) => { p.players.push(unlistedRow('home')); } });
    expect(screen.queryByText(/played NaN/)).toBeNull();
  });
});
