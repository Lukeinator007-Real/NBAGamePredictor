import React from 'react';
import { render, screen } from '@testing-library/react';
import ProbabilitySplitBar from '../ProbabilitySplitBar';
import sample from '../../lib/samplePrediction';
import { leanWord, isTossUp } from '../../lib/predictionFields';

const colors = { home: '#007A33', away: '#0E2240' };
const clone = (x) => JSON.parse(JSON.stringify(x));

function renderBar(mutate) {
  const prediction = clone(sample);
  if (mutate) mutate(prediction);
  return render(<ProbabilitySplitBar prediction={prediction} colors={colors} />);
}

describe('the verdict chips', () => {
  test('a 58-42 split is never called a toss-up, whatever tier the API sends', () => {
    renderBar();
    expect(screen.queryByText(/toss-up/i)).toBeNull();
    expect(screen.queryByText(/even split/i)).toBeNull();
    expect(screen.queryByText(/coin flip/i)).toBeNull();
  });

  test('the adjective names the favoured side', () => {
    renderBar();
    expect(screen.getByText('Clear lean: Boston Celtics')).toBeInTheDocument();
  });

  test('the away favourite is named, not the home team', () => {
    renderBar((p) => { p.probability.home = 0.38; p.probability.away = 0.62; });
    expect(screen.getByText('Clear lean: Denver Nuggets')).toBeInTheDocument();
  });

  test('the baseline distance is a separate chip carrying only a number', () => {
    renderBar();
    expect(screen.getByText('3.0 points from the home-court baseline')).toBeInTheDocument();
  });

  test('a near-even split does get the toss-up sentence', () => {
    renderBar((p) => { p.probability.home = 0.504; p.probability.away = 0.496; });
    expect(screen.getByText(/close to an even split/i)).toBeInTheDocument();
    expect(screen.getByText('Too close to call: Boston Celtics')).toBeInTheDocument();
  });

  test('a label supplied by the API wins over the locally derived one', () => {
    renderBar((p) => { p.probability.lean_label = 'Narrow lean'; });
    expect(screen.getByText('Narrow lean: Boston Celtics')).toBeInTheDocument();
  });

  test('it still renders when the API sends none of the new fields', () => {
    renderBar((p) => {
      delete p.probability.edge_over_baseline;
      delete p.probability.confidence_tier;
      delete p.meta.baseline_always_home;
    });
    expect(screen.getByText('Clear lean: Boston Celtics')).toBeInTheDocument();
    expect(screen.queryByText(/home-court baseline/i)).toBeNull();
  });
});

describe('the date under the percentages', () => {
  test('the game date and the state date are both rendered', () => {
    renderBar();
    expect(screen.getByText(/Prediction for Dec 7, 2025/)).toBeInTheDocument();
  });

  test('state older than two weeks is called out with its age in days', () => {
    renderBar();
    const line = screen.getByText(/Team and roster data is from Dec 7, 2025/);
    expect(line.textContent).toMatch(/\d+ days ago/);
    expect(line.textContent).toMatch(/not included/);
  });

  test('fresh state is stated plainly, with no warning', () => {
    const today = new Date();
    renderBar((p) => {
      p.meta.state_as_of = today.toISOString().slice(0, 10) + ' 15:00:00';
      p.matchup.game_date = today.toISOString().slice(0, 10) + ' 14:30:00';
    });
    expect(screen.getByText(/Team and roster data through/)).toBeInTheDocument();
    expect(screen.queryByText(/days ago/)).toBeNull();
  });
});

describe('the chart has a text alternative', () => {
  test('the accessible name says what the numbers are and names both sides', () => {
    renderBar();
    const chart = screen.getByRole('img');
    const name = chart.getAttribute('aria-label');
    expect(name).toMatch(/Win probability bar/);
    expect(name).toMatch(/Home, Boston Celtics, 58.3 percent/);
    expect(name).toMatch(/Away, Denver Nuggets, 41.7 percent/);
    expect(name).toMatch(/baseline 55.3 percent/);
  });

  test('the baseline is also visible text, not only an aria-label', () => {
    renderBar();
    expect(screen.getByText(/Always picking the home team wins 55.3%/)).toBeInTheDocument();
  });
});

describe('the wording cannot fight the number', () => {
  test('the adjective is monotone in the favoured probability', () => {
    const order = ['Too close to call', 'Slight lean', 'Clear lean', 'Strong lean'];
    let last = 0;
    for (let p = 0.5; p <= 0.7001; p += 0.01) {
      const rank = order.indexOf(leanWord(p));
      expect(rank).toBeGreaterThanOrEqual(last);
      last = rank;
    }
  });

  test('nothing wider than 52-48 is ever a toss-up', () => {
    for (let p = 0.3; p <= 0.7001; p += 0.01) {
      if (isTossUp(p)) expect(Math.abs(p - 0.5)).toBeLessThan(0.02);
    }
    expect(isTossUp(0.583)).toBe(false);
    expect(isTossUp(0.5)).toBe(true);
  });
});

describe('an extrapolated prediction stops claiming calibration', () => {
  // The user has marked out most of a roster, the inputs have left everything
  // the model was fitted on, and the backend says so. The card must not go on
  // presenting the number in the same breath as a measured probability.
  const extrapolate = (p) => {
    p.probability.calibrated = false;
    p.probability.confidence_tier = 'extrapolated';
    p.probability.extrapolation = {
      features: [
        { feature: 'D_avail', sd: 17.3 },
        { feature: 'D_hhi', sd: 66.5 },
      ],
    };
  };

  test('both percentages are marked as estimates rather than probabilities', () => {
    renderBar(extrapolate);
    expect(screen.getByText('58.3%')).toBeInTheDocument();
    expect(screen.getAllByText('estimate, not calibrated')).toHaveLength(2);
  });

  test('the explanation is in plain words and names what is unusual', () => {
    renderBar(extrapolate);
    expect(screen.getByText(/This is an estimate, not a calibrated probability/))
      .toBeInTheDocument();
    expect(screen.getByText(/has not seen rosters like these/)).toBeInTheDocument();
    expect(screen.getByText(/Read it as a direction, not as a percentage/)).toBeInTheDocument();
    expect(screen.getByText(/minutes are concentrated.*66.5 standard deviations/))
      .toBeInTheDocument();
    expect(screen.getByText(/rotation is available.*17.3 standard deviations/))
      .toBeInTheDocument();
  });

  test('the two claims about frequency are withheld', () => {
    renderBar(extrapolate);
    // "wins about 6 times in 10 games like this" is exactly the claim that no
    // longer holds, and so is the distance from a calibrated baseline.
    expect(screen.queryByText(/6 times in 10 games/)).toBeNull();
    expect(screen.queryByText(/points from the home-court baseline/)).toBeNull();
  });

  test('the strength adjective drops to a bare direction', () => {
    renderBar(extrapolate);
    expect(screen.queryByText('Clear lean: Boston Celtics')).toBeNull();
    expect(screen.getByText('Leans Boston Celtics')).toBeInTheDocument();
  });

  test('the chart text alternative says the figures are an extrapolation', () => {
    renderBar(extrapolate);
    expect(screen.getByRole('img').getAttribute('aria-label'))
      .toMatch(/extrapolation, not calibrated probabilities/);
  });

  test('a bare calibrated:false with no detail is still enough to mark it', () => {
    renderBar((p) => { p.probability.calibrated = false; });
    expect(screen.getAllByText('estimate, not calibrated')).toHaveLength(2);
    expect(screen.queryByText(/What is unusual about this matchup/)).toBeNull();
  });

  test('a calibrated prediction keeps all of it', () => {
    renderBar();
    expect(screen.queryByText('estimate, not calibrated')).toBeNull();
    expect(screen.queryByText(/not a calibrated probability/)).toBeNull();
    expect(screen.getByText(/6 times in 10 games/)).toBeInTheDocument();
    expect(screen.getByText('Clear lean: Boston Celtics')).toBeInTheDocument();
  });
});

describe('both teams are identified by a code, not only by a fill', () => {
  test('the home and away codes are real text outside the chart', () => {
    renderBar();
    expect(screen.getByText('BOS')).toBeInTheDocument();
    expect(screen.getByText('DEN')).toBeInTheDocument();
  });
});
