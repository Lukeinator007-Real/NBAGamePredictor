/**
 * A frozen, trimmed copy of a real /api/predict response, used by the tests.
 *
 * It is deliberately not imported by any component, so it never reaches the
 * bundle. Keep the field names identical to the server's: that is the whole
 * point of having it.
 */
const samplePrediction = {
  meta: {
    build_id: '20260908T202607Z_c08071d',
    model: 'logistic_l2_C0.05+platt',
    state_as_of: '2025-12-07 15:00:00',
    train_window: { from_season: 2015, to_season: 2023 },
    holdout: {
      n: 4913, log_loss: 0.6176, brier: 0.2145, ece: 0.0148,
      auc: 0.7081, accuracy: 0.6609, always_home: 0.553,
    },
    baseline_always_home: 0.553,
    feature_count: 14,
  },
  matchup: {
    home: {
      code: 'bos', team_id: 1610612738, full_name: 'Boston Celtics',
      record: '15-6', elo: 1612.4, rest_days: 2.0, is_back_to_back: false,
      last_game_date: '2025-12-05 00:00:00',
    },
    away: {
      code: 'den', team_id: 1610612743, full_name: 'Denver Nuggets',
      record: '13-8', elo: 1578.1, rest_days: 2.0, is_back_to_back: false,
      last_game_date: '2025-12-05 00:00:00',
    },
    game_date: '2025-12-07 14:30:00',
  },
  probability: {
    home: 0.583, away: 0.417, calibrated: true,
    calibration_method: 'platt_prior_season',
    edge_over_baseline: 0.03,
    confidence_tier: 'coin_flip',
    frequency_phrase: 'Boston Celtics wins about 6 times in 10 games like this.',
  },
  explanation: {
    method: 'exact_logistic_contributions',
    units: 'log_odds',
    base_value_logodds: 0.1234,
    total_logodds: 0.3351,
    reconciles: true,
    prob_delta_note: 'group values sum exactly in log-odds',
    groups: [
      {
        id: 'team_strength', label: 'Team strength (Elo)', logodds: 0.2412,
        sentence: 'Boston Celtics is rated 34 Elo points above Denver Nuggets.',
        evidence: { home: 1612.4, away: 1578.1, unit: 'Elo' },
      },
      {
        id: 'rest_schedule', label: 'Rest and schedule', logodds: -0.0361,
        sentence: 'Neither team is on a back-to-back. Days of rest: Boston Celtics 2, '
          + 'Denver Nuggets 2.',
        evidence: { home_rest: 2.0, away_rest: 2.0, home_b2b: false, away_b2b: false },
      },
    ],
    counter_case: 'Denver Nuggets has the better rotation availability tonight.',
  },
  players: [
    {
      person_id: 101, name: 'Jayson Tatum', side: 'home', team_id: 1610612738,
      exp_minutes: 35.4, minute_share: 0.182, participation_rate: 1.0,
      gs36: 16.4, effective_gs36: 16.4, pm36: 7.1, contribution: 2.98,
      status: 'projected_in_rotation',
    },
    {
      person_id: 102, name: 'Derrick White', side: 'home', team_id: 1610612738,
      exp_minutes: 31.2, minute_share: 0.161, participation_rate: 0.6,
      gs36: 11.9, effective_gs36: 11.9, pm36: 4.2, contribution: 1.92,
      status: 'projected_in_rotation',
    },
    {
      person_id: 201, name: 'Nikola Jokic', side: 'away', team_id: 1610612743,
      exp_minutes: 34.1, minute_share: 0.176, participation_rate: 1.0,
      gs36: 21.3, effective_gs36: 21.3, pm36: 9.4, contribution: 3.75,
      status: 'projected_in_rotation',
    },
    {
      person_id: 202, name: 'Jamal Murray', side: 'away', team_id: 1610612743,
      exp_minutes: 32.8, minute_share: 0.169, participation_rate: 0.8,
      gs36: 13.1, effective_gs36: 13.1, pm36: 3.3, contribution: 2.21,
      status: 'projected_in_rotation',
    },
  ],
  rotation: {
    home: { n_rotation: 10, minutes_hhi: 0.112, talent: 12.38, availability_share: 0.97 },
    away: { n_rotation: 11, minutes_hhi: 0.104, talent: 11.76, availability_share: 0.94 },
  },
  limitations: [
    'No injury or inactive feed exists in this dataset.',
    'Team state is as of 2025-12-07 15:00:00.',
  ],
};

export default samplePrediction;
