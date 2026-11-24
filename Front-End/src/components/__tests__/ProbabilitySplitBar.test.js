import React from 'react';
import { render, screen } from '@testing-library/react';
import ProbabilitySplitBar from '../ProbabilitySplitBar';
import sample from '../../lib/samplePrediction';
import { leanWord, isTossUp, wholePercentPair } from '../../lib/predictionFields';
import { withProbability } from '../../testUtils/prediction';
import { CHART_INK } from '../../theme';

const colors = { home: '#007A33', away: '#0E2240' };
const clone = (x) => JSON.parse(JSON.stringify(x));

/**
 * The served figures, read out of the generated fixture rather than retyped
 * from it. A second hand-maintained copy of a server value is the drift this
 * fixture change closed. The whole-percentage rule and the baseline's single
 * decimal are the component's contract; the numbers are the artifact's.
 */
const WHOLE = wholePercentPair(sample.probability.home, sample.probability.away);
const BASE_PCT = `${(sample.meta.baseline_always_home * 100).toFixed(1)}%`;
/** The verdict string the SERVER composed, which the card must print verbatim. */
const VERDICT = sample.probability.pick_strength.text;
/** The captured matchup's distance from the home-court baseline, as served. */
const BASELINE_POINTS = sample.probability.baseline_distance.abs_points;

/**
 * `sample` is a real captured payload, so which tier the captured matchup
 * lands in is a fact about whichever build is promoted rather than a contract.
 * It was a toss-up (48 against 52) while `20261118T162425Z_c08071d` shipped
 * and is a slight lean to Denver under the build holdout opening 6 promoted.
 * So nothing below asserts a tier by name on the unmodified fixture: the
 * served `pick_strength.text` is the expected string, and a test that needs a
 * particular tier builds it with `withProbability`, which derives everything
 * the server derives from the probability. The component then never sees a
 * body no server could send, which is the defect this whole fixture change is
 * about.
 */
function renderBar(mutate) {
  const prediction = clone(sample);
  if (mutate) mutate(prediction);
  return render(<ProbabilitySplitBar prediction={prediction} colors={colors} />);
}

describe('the verdict chips', () => {
  test('a 58-42 split is never called a toss-up, whatever tier the API sends', () => {
    renderBar(withProbability(0.583));
    expect(screen.queryByText(/toss-up/i)).toBeNull();
    expect(screen.queryByText(/even split/i)).toBeNull();
    expect(screen.queryByText(/coin flip/i)).toBeNull();
  });

  test('the adjective names the favoured side', () => {
    renderBar(withProbability(0.62));
    expect(screen.getByText('Clear: Boston Celtics')).toBeInTheDocument();
  });

  test('the away favourite is named, not the home team', () => {
    renderBar(withProbability(0.38));
    expect(screen.getByText('Clear: Denver Nuggets')).toBeInTheDocument();
  });

  test('the baseline distance is a separate chip carrying only a number', () => {
    renderBar();
    expect(screen.getByText(`${BASELINE_POINTS.toFixed(1)} points from the home-court baseline`))
      .toBeInTheDocument();
  });

  test('ON A TOSS-UP THE CHIP NAMES NOBODY, because the server named nobody', () => {
    // The API composes `pick_strength.text` as the label ALONE when the tier
    // is toss_up, and this card used to reassemble "word: team" from the parts
    // and so printed a named pick directly above the sentence saying the model
    // is barely separating the two teams. 80 of the 870 ordered matchups did
    // this.
    //
    // The captured matchup WAS that case and is no longer: it is a slight lean
    // under the promoted build. Rather than let this check lapse with the
    // artifact, the toss-up is built from the fixture, through the same
    // derivation the server uses, so the behaviour stays covered on every
    // build instead of only on the ones whose Boston-Denver happens to land
    // inside three points of even.
    const even = clone(sample);
    withProbability(0.5)(even);
    expect(even.probability.pick_strength.tier).toBe('toss_up');
    render(<ProbabilitySplitBar prediction={even} colors={colors} />);
    expect(screen.getByText('Toss-up')).toBeInTheDocument();
    expect(screen.queryByText(/Toss-up: /)).toBeNull();
    expect(screen.getByText(/close to an even split/i)).toBeInTheDocument();
  });

  test('the unmodified capture prints the verdict the server composed', () => {
    // The tier is not named here on purpose; the contract is that the card
    // prints the server's string and assembles nothing of its own.
    renderBar();
    expect(screen.getByText(VERDICT)).toBeInTheDocument();
    expect(VERDICT).toBe(sample.probability.pick_strength.tier === 'toss_up'
      ? sample.probability.pick_strength.label
      : `${sample.probability.pick_strength.label}: ${sample.probability.favored_team}`);
  });

  test('a near-even split does get the toss-up sentence', () => {
    renderBar(withProbability(0.504));
    expect(screen.getByText(/close to an even split/i)).toBeInTheDocument();
    expect(screen.getByText('Toss-up')).toBeInTheDocument();
  });

  test('the text the API composed wins over anything assembled here', () => {
    renderBar((p) => {
      withProbability(0.62)(p);
      p.probability.pick_strength.text = 'Narrow lean: Boston Celtics';
    });
    expect(screen.getByText('Narrow lean: Boston Celtics')).toBeInTheDocument();
    expect(screen.queryByText('Clear: Boston Celtics')).toBeNull();
  });

  test('it still renders when the API sends none of the new fields', () => {
    renderBar((p) => {
      withProbability(0.62)(p);
      delete p.probability.pick_strength;
      delete p.probability.baseline_distance;
      delete p.probability.edge_over_baseline;
      delete p.probability.confidence_tier;
      delete p.probability.is_toss_up;
      delete p.meta.baseline_always_home;
    });
    expect(screen.getByText('Clear lean: Boston Celtics')).toBeInTheDocument();
    expect(screen.queryByText(/home-court baseline/i)).toBeNull();
  });
});

describe('the team record, which the server sends as an object', () => {
  test('both records are on screen', () => {
    // state_store.py builds {"w": wins, "l": losses} and app.py passes the
    // dict through. This component accepted a string only, so the line it was
    // built for rendered for nobody on any of the 870 ordered pairs while the
    // hand-written fixture said '15-6' and 224 tests passed.
    expect(typeof sample.matchup.home.record).toBe('object');
    renderBar();
    expect(screen.getByText('15-9 this season')).toBeInTheDocument();
    expect(screen.getByText('17-6 this season')).toBeInTheDocument();
  });

  test('a pre-joined string is still accepted', () => {
    renderBar((p) => { p.matchup.home.record = '15-6'; });
    expect(screen.getByText('15-6 this season')).toBeInTheDocument();
  });

  test('a record the server did not send is simply not drawn', () => {
    renderBar((p) => { delete p.matchup.home.record; delete p.matchup.away.record; });
    expect(screen.queryByText(/this season/)).toBeNull();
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
    expect(name).toContain(`Home, Boston Celtics, ${WHOLE.home} percent`);
    expect(name).toContain(`Away, Denver Nuggets, ${WHOLE.away} percent`);
    expect(name).toContain(`baseline ${BASE_PCT.replace('%', ' percent')}`);
  });

  test('the baseline is also visible text, not only an aria-label', () => {
    renderBar();
    expect(screen.getByText(`Always picking the home team wins ${BASE_PCT}`, { exact: false }))
      .toBeInTheDocument();
  });

  test('the baseline figure appears once in words, not three times', () => {
    // It was in the distance chip, in a caption inside the SVG and in a
    // sentence below the bar. The caption was also clipped: it sat on a y=43
    // baseline inside a 44-tall box with no viewBox, so its descenders were
    // outside the drawing.
    const { container } = renderBar();
    expect(container.querySelectorAll('svg text')).toHaveLength(0);
    expect(screen.getAllByText(BASE_PCT, { exact: false })).toHaveLength(1);
  });
});

describe('the card says each thing once', () => {
  test('the frequency sentence and the baseline sentence are one paragraph', () => {
    renderBar();
    const line = screen.getByText(`Always picking the home team wins ${BASE_PCT}`,
      { exact: false });
    expect(line.textContent).toMatch(/If these two played 10 times/);
  });

  test('the no-news line points at factors that are actually somewhere', () => {
    renderBar();
    const line = screen.getByText(/No injury or lineup news is in this/);
    expect(line.textContent).toMatch(/every factor on the Why tab/);
    expect(line.textContent).not.toMatch(/everything below it/);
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

  test('two probabilities that print the same percentage get the same word', () => {
    // The reader sees whole percentages, so the band has to be cut where the
    // reader can see the cut. 0.5695 and 0.5704 both print 57%.
    expect(leanWord(0.5695)).toBe(leanWord(0.5704));
    expect(leanWord(0.6495)).toBe(leanWord(0.6504));
    expect(isTossUp(0.5195)).toBe(isTossUp(0.5204));
  });

  test('nothing wider than 52-48 is ever a toss-up', () => {
    for (let p = 0.3; p <= 0.7001; p += 0.01) {
      if (isTossUp(p)) expect(Math.abs(p - 0.5)).toBeLessThan(0.025);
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
    withProbability(0.62)(p);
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
    expect(screen.getByText('62%')).toBeInTheDocument();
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
    // "the model expects X to win about 6" is exactly the claim that no longer
    // holds, and so is the distance from a calibrated baseline.
    expect(screen.queryByText(/to win about/)).toBeNull();
    expect(screen.queryByText(/points from the home-court baseline/)).toBeNull();
  });

  test('the strength adjective drops to a bare direction', () => {
    renderBar(extrapolate);
    expect(screen.queryByText('Clear: Boston Celtics')).toBeNull();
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
    // The served sentence's own tail, read out of the capture rather than
    // retyped with today's team and count in it. The card wraps the opening
    // clause in its own markup, so the match is on the fragment that sits in
    // one text node.
    const tail = sample.probability.frequency_phrase.split('the model ')[1];
    expect(screen.getByText(new RegExp(tail.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))))
      .toBeInTheDocument();
    expect(screen.getByText(VERDICT)).toBeInTheDocument();
  });
});

describe('both teams are identified by a code, not only by a fill', () => {
  test('the home and away codes are real text outside the chart', () => {
    renderBar();
    expect(screen.getByText('BOS')).toBeInTheDocument();
    expect(screen.getByText('DEN')).toBeInTheDocument();
  });

  test('the code plate carries the outline, so it is visible on either card', () => {
    // onFillLabel guarantees the CODE is legible on the plate and says nothing
    // about the plate being visible against the card behind it. Twelve of the
    // thirty are under 3:1 on the dark card, Milwaukee and Utah at 1.56:1.
    renderBar();
    const plate = screen.getByText('BOS');
    const style = window.getComputedStyle(plate);
    expect(style.borderStyle).toBe('solid');
    expect(style.borderColor.toUpperCase()).toBe(CHART_INK.light.outline);
  });
});

describe('when the record and the probability point opposite ways', () => {
  /**
   * F11 of the 2026-11-23 report. The headline showed Boston at 59 percent
   * with "15-9 this season" directly beside the Lakers at 41 percent with
   * "17-6 this season": the better record given the lower probability, two
   * numbers side by side above the fold with the reason a tab away. A casual
   * reader meets a contradiction before an explanation and concludes the page
   * is broken. The record stays, because it is the first thing a fan asks for
   * after the percentage; what was missing was the one sentence that resolves
   * it, next to the thing it resolves.
   */
  const withRecords = (homeW, homeL, awayW, awayL) => (p) => {
    p.matchup.home.record = { w: homeW, l: homeL };
    p.matchup.away.record = { w: awayW, l: awayL };
  };

  const both = (pHome, records) => (p) => {
    withProbability(pHome)(p);
    records(p);
  };

  test('the sentence appears, and names what the model does not read', () => {
    renderBar(both(0.59, withRecords(15, 9, 17, 6)));
    expect(screen.getByText(/The better record is on the lower probability here/))
      .toBeInTheDocument();
    expect(screen.getByText(/win-loss record is not one of the model's nine inputs/))
      .toBeInTheDocument();
    // Both records are still on screen. The fix is the framing, not removal.
    expect(screen.getByText('15-9 this season')).toBeInTheDocument();
    expect(screen.getByText('17-6 this season')).toBeInTheDocument();
  });

  test('it stays away when the records and the probability agree', () => {
    renderBar(both(0.59, withRecords(17, 6, 15, 9)));
    expect(screen.queryByText(/The better record is on the lower probability/)).toBeNull();
  });

  test('a toss-up gets no such sentence, because it claims no order', () => {
    // At 50.4 against 49.6 the model is not putting one team above the other,
    // so there is nothing for a record to contradict.
    renderBar(both(0.504, withRecords(15, 9, 17, 6)));
    expect(screen.queryByText(/The better record is on the lower probability/)).toBeNull();
  });

  test('equal records produce no sentence either', () => {
    renderBar(both(0.59, withRecords(12, 12, 12, 12)));
    expect(screen.queryByText(/The better record is on the lower probability/)).toBeNull();
  });

  test('a build that sends no record says nothing about records', () => {
    renderBar((p) => {
      withProbability(0.59)(p);
      delete p.matchup.home.record;
      delete p.matchup.away.record;
    });
    expect(screen.queryByText(/The better record is on the lower probability/)).toBeNull();
  });
});
