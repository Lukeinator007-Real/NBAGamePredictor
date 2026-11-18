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
    // Computed by nba/api/uncertainty.py from this same build's metrics.json,
    // not typed in by hand. The method is named because the two measures the
    // service can send are not interchangeable.
    holdout_uncertainty: {
      level: 0.95,
      segment: 'holdout',
      n: 4913,
      method: 'between_season',
      n_seasons: 4,
      note: 'This build does not carry per-game standard errors, so the interval shown is '
        + 'the standard error of the mean of the holdout seasons.',
      standard_errors: {
        log_loss: 0.010133, brier: 0.004355, auc: 0.016942, accuracy: 0.007987,
      },
      accuracy_interval: {
        lo: 0.6475, hi: 0.674, level: 0.95, method: 'wilson',
        source: 'computed from the holdout accuracy and game count',
      },
    },
    // The block that sat in metrics.json for two rounds with no reader. The
    // pooled ECE is 0.0148 and one season of it was 0.0512.
    holdout_per_season: {
      n_seasons: 4,
      seasons: [
        { season: '2021', n: 1230, ece: 0.0329, log_loss: 0.6259, brier: 0.2176, auc: 0.7026, accuracy: 0.6634 },
        { season: '2022', n: 1230, ece: 0.0512, log_loss: 0.642, brier: 0.2254, auc: 0.6631, accuracy: 0.6382 },
        { season: '2023', n: 1230, ece: 0.0317, log_loss: 0.6048, brier: 0.209, auc: 0.7319, accuracy: 0.6667 },
        { season: '2024', n: 1223, ece: 0.0221, log_loss: 0.5975, brier: 0.2062, auc: 0.7368, accuracy: 0.6754 },
      ],
      spread: {
        ece: { min: 0.0221, max: 0.0512, season_mean: 0.034475, pooled: 0.0148, n_seasons: 4 },
        log_loss: { min: 0.5975, max: 0.642, season_mean: 0.61755, pooled: 0.6176, n_seasons: 4 },
        brier: { min: 0.2062, max: 0.2254, season_mean: 0.21455, pooled: 0.2145, n_seasons: 4 },
        auc: { min: 0.6631, max: 0.7368, season_mean: 0.7086, pooled: 0.7081, n_seasons: 4 },
        accuracy: { min: 0.6382, max: 0.6754, season_mean: 0.660925, pooled: 0.6609, n_seasons: 4 },
      },
      note: '`pooled` is the figure measured over all the games at once; `min`, `max` and '
        + '`season_mean` describe the same figure recomputed one season at a time.',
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
    // Derived from metadata.json now, not hardcoded. This bundle calibrated on
    // the latest season present and records no game count for it, so the
    // method is the bare "platt" and n_games is null rather than invented.
    calibration_method: 'platt',
    calibration: {
      method: 'platt', season: 2025, n_games: null,
      from_date: null, to_date: null, is_complete_season: null,
      note: 'This bundle records which season the calibrator was fitted on (2025) but not '
        + 'how many games of it, so the size of that fit is unknown. Every fold in the '
        + 'published figures calibrated on a complete prior season.',
    },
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
      gs36: 16.4, pm36: 7.1, contribution: 2.98, status: 'projected_in_rotation',
    },
    {
      person_id: 102, name: 'Derrick White', side: 'home', team_id: 1610612738,
      exp_minutes: 31.2, minute_share: 0.161, participation_rate: 0.6,
      gs36: 11.9, pm36: 4.2, contribution: 1.92, status: 'projected_in_rotation',
    },
    {
      person_id: 201, name: 'Nikola Jokic', side: 'away', team_id: 1610612743,
      exp_minutes: 34.1, minute_share: 0.176, participation_rate: 1.0,
      gs36: 21.3, pm36: 9.4, contribution: 3.75, status: 'projected_in_rotation',
    },
    {
      person_id: 202, name: 'Jamal Murray', side: 'away', team_id: 1610612743,
      exp_minutes: 32.8, minute_share: 0.169, participation_rate: 0.8,
      gs36: 13.1, pm36: 3.3, contribution: 2.21, status: 'projected_in_rotation',
    },
  ],
  rotation: {
    home: { n_rotation: 10, minutes_hhi: 0.112, talent: 12.38, availability_share: 0.97 },
    away: { n_rotation: 11, minutes_hhi: 0.104, talent: 11.76, availability_share: 0.94 },
  },
  limitations: [
    'No injury or inactive feed exists in this dataset.',
    // Verbatim from nba/features/spec.py::HOLDOUT_IN_SAMPLE_LIMITATION. The
    // served list never mentioned the refit, which is why nothing repaired
    // the panel's claim in context.
    'The published accuracy and calibration figures were measured one season at a time, '
      + 'each by a fit that had only seen earlier seasons. The weights serving this '
      + 'prediction were then refitted on every season including those ones, so those games '
      + 'are inside this model\'s training data. Read the figures as a score for the '
      + 'method, measured as it went, and not for this particular fit.',
    'Team state is as of 2025-12-07 15:00:00.',
  ],
};

export default samplePrediction;
