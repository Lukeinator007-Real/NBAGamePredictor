/**
 * A real POST /api/predict body, captured from the serving path.
 *
 * GENERATED FILE. Do not edit by hand.
 *
 * Source:    Back-End/tests/fixtures/predict_bos_den.json
 * Generator: Back-End/scripts/gen_sample_prediction.py
 *
 * Keeping the field names and the field TYPES identical to the server's is the
 * whole point of having this. It used to be maintained by hand and drifted
 * from the API in at least six fields, which meant 224 front-end tests
 * rendered the app in its fallback configuration on every run while production
 * took the untested primary branches. Back-End/tests/test_frontend_contract.py
 * now asserts that a freshly served body still has this shape, and that this
 * file is exactly what the generator renders from the captured JSON, so the
 * two cannot drift apart again without a build failing.
 *
 * It is deliberately not imported by any component, so it never reaches the
 * bundle.
 */
const samplePrediction = {
  "data_quality": {
    "has_non_finite": false,
    "non_finite_fields": [],
    "policy": "non-finite numbers are emitted as null and listed here, never as an unparseable JSON literal"
  },
  "explanation": {
    "base_value_logodds": 0.317,
    "counter_case": "The case against Denver Nuggets: rotation depth and shape points the other way. The model sees no injury news, no lineup changes and nothing from today, so a single late scratch can outweigh everything above.",
    "groups": [
      {
        "assumed": false,
        "evidence": {
          "away": 13.93,
          "home": 12.1,
          "unit": "minutes-weighted Game Score per 36"
        },
        "favors": "away",
        "id": "player_talent",
        "label": "Minutes-weighted player quality",
        "logodds": -0.3093,
        "sentence": "Boston Celtics' projected rotation grades 12.1 against Denver Nuggets' 13.9 on minutes-weighted career production (Game Score per 36), a 1.82-point edge to Denver Nuggets. On career plus-minus per 36 the order reverses: Boston Celtics -0.4 against Denver Nuggets -0.5, favouring Boston Celtics. This factor's bar combines the two, so it follows whichever is larger."
      },
      {
        "assumed": false,
        "evidence": {
          "away": 0.99,
          "home": 0.901,
          "unit": "share of projected minutes available"
        },
        "favors": "away",
        "id": "availability",
        "label": "Projected availability",
        "logodds": -0.1159,
        "sentence": "Boston Celtics projects 90.1% of its usual rotation minutes available versus 99.0% for Denver Nuggets; Boston Celtics is missing more of its regular rotation."
      },
      {
        "assumed": false,
        "evidence": {
          "away": 1651.5,
          "home": 1621.8,
          "unit": "Elo"
        },
        "favors": "away",
        "id": "team_strength",
        "label": "Team strength (Elo)",
        "logodds": -0.1087,
        "sentence": "Denver Nuggets carries a 30-point Elo edge over Boston Celtics (1652 vs 1622) before home court."
      },
      {
        "assumed": false,
        "evidence": {
          "away_hhi": 0.124,
          "away_n_rot": 8.0,
          "home_hhi": 0.102,
          "home_n_rot": 10.0
        },
        "favors": "home",
        "id": "rotation_shape",
        "label": "Rotation depth and shape",
        "logodds": 0.073,
        "sentence": "Boston Celtics projects 10 rotation players (concentration 0.102); Denver Nuggets projects 8 (0.124). A more concentrated rotation is thinner if foul trouble or an early exit hits."
      },
      {
        "assumed": true,
        "evidence": {
          "assumed": true,
          "away_b2b": null,
          "away_rest": null,
          "away_rest_model_input": 2.0,
          "home_b2b": null,
          "home_rest": null,
          "home_rest_model_input": 2.0,
          "note": "rest and back-to-backs are assumed neutral for both sides and are not shown; the figures beside this note are the neutral placeholders the model received, not measurements"
        },
        "favors": "away",
        "id": "rest_schedule",
        "label": "Rest and schedule",
        "logodds": -0.0455,
        "sentence": "Rest and back-to-backs were not measured for this game, so they are assumed neutral and equal for both teams. This factor is not telling you anything about this game. No tipoff date was supplied, so the gap since this team's last played game is not computable."
      },
      {
        "assumed": false,
        "evidence": {
          "away": 8.94,
          "home": 7.02,
          "unit": "net rating, season to date"
        },
        "favors": "away",
        "id": "team_form",
        "label": "Season-to-date efficiency",
        "logodds": -0.0426,
        "sentence": "Season to date, Boston Celtics has outscored opponents by 7.02 per 100 possessions and Denver Nuggets by 8.94, an edge of 1.91 to Denver Nuggets."
      }
    ],
    "method": "exact_logistic_contributions",
    "prob_delta_note": "group values sum exactly in log-odds; probability deltas do NOT sum through the logistic link",
    "reconciles": true,
    "reconciliation_policy": "the route fails closed with a typed ModelIntegrity error rather than serving a probability whose factor breakdown does not sum to it",
    "reconciliation_residual": 0.0,
    "reconciliation_tolerance": 1e-06,
    "total_logodds": -0.2319,
    "units": "log_odds"
  },
  "extrapolation": {
    "basis": "standardised_distance_from_training_mean",
    "basis_note": "distance is (value minus scaler_mean) divided by scaler_scale, the same standardisation the fitted pipeline applies, so the unit is one TRAINING standard deviation of that feature",
    "features": [],
    "features_out_of_support": [],
    "features_unscored": [],
    "is_extrapolated": false,
    "max_abs_sigma": 1.64,
    "max_abs_sigma_feature": "D_hhi",
    "n_features_out_of_support": 0,
    "note": "Every input sits within 4.0 training standard deviations of its training average, which is the range the published calibration was measured on.",
    "threshold_sigma": 4.0
  },
  "limitations": [
    "No injury or inactive feed exists in this dataset. Availability is PROJECTED from each player's participation in his team's last 5 games.",
    "No stint or lineup data exists, so true on/off chemistry is not computable. Rotation continuity was measured and found to add nothing beyond availability, so it is not in the model.",
    "The model sees nothing from today: no trades, no rest decisions, no late scratches.",
    "The published accuracy and calibration figures were measured one season at a time, each by a fit that had only seen earlier seasons. The weights serving this prediction were then refitted on every season including those ones, so those games are inside this model's training data. Read the figures as a score for the method, measured as it went, and not for this particular fit.",
    "The model is trained on REGULAR SEASON games only. A playoff or play-in matchup is out of distribution: nothing in the feature set expresses postseason context, series state, matchup-specific adjustments or the larger playoff home advantage, and the published calibration was measured on regular season games.",
    "Team state is as of 2025-12-07 15:00:00.",
    "The final probability adjustment was fitted on 354 games from season 2025, which is the most recent season in this dataset rather than a complete one. The calibration gap reported above was measured with complete-season adjustments, so it describes the method and not this exact adjustment.",
    "Days of rest and back-to-backs were NOT measured for this game, so they are ASSUMED neutral and equal for both teams. The rest and schedule factor is telling you nothing about this specific game. no tipoff date was supplied, so the gap since this team's last played game is not computable; no tipoff date was supplied, so the gap since this team's last played game is not computable."
  ],
  "matchup": {
    "away": {
      "code": "den",
      "elo": 1651.5,
      "full_name": "Denver Nuggets",
      "is_back_to_back": null,
      "last_game_date": "2025-12-07 13:00:00",
      "record": {
        "l": 6,
        "w": 17
      },
      "rest_assumed": true,
      "rest_assumed_reason": "no tipoff date was supplied, so the gap since this team's last played game is not computable",
      "rest_c_model_input": 2.0,
      "rest_clipped": false,
      "rest_days": null,
      "team_id": 1610612743,
      "vintage": {
        "as_of": "2025-12-07 13:00:00",
        "basis_season": 2025,
        "carried_forward": false,
        "convention": "every component of a team's state is measured as of after that team's last played game and before its next game, which is the row the training pipeline would write for the next game",
        "elo_carryover_applied": false,
        "form_available": true,
        "form_status": "available",
        "games_played": 23,
        "league_latest_season": 2025,
        "next_game_season": 2025,
        "r10_available": true,
        "reason": null,
        "rotation_source": "projected_roster"
      }
    },
    "game_date": "2025-12-07 13:00:00",
    "game_date_clamped": false,
    "game_date_requested": null,
    "game_date_supplied": false,
    "home": {
      "code": "bos",
      "elo": 1621.8,
      "full_name": "Boston Celtics",
      "is_back_to_back": null,
      "last_game_date": "2025-12-07 10:30:00",
      "record": {
        "l": 9,
        "w": 15
      },
      "rest_assumed": true,
      "rest_assumed_reason": "no tipoff date was supplied, so the gap since this team's last played game is not computable",
      "rest_c_model_input": 2.0,
      "rest_clipped": false,
      "rest_days": null,
      "team_id": 1610612738,
      "vintage": {
        "as_of": "2025-12-07 10:30:00",
        "basis_season": 2025,
        "carried_forward": false,
        "convention": "every component of a team's state is measured as of after that team's last played game and before its next game, which is the row the training pipeline would write for the next game",
        "elo_carryover_applied": false,
        "form_available": true,
        "form_status": "available",
        "games_played": 24,
        "league_latest_season": 2025,
        "next_game_season": 2025,
        "r10_available": true,
        "reason": null,
        "rotation_source": "projected_roster"
      }
    }
  },
  "meta": {
    "baseline_always_home": 0.553,
    "build_id": "20261119T003555Z_specc08071dc",
    "bundle_format": "json",
    "data_provenance": {
      "delta_build": null,
      "files_recorded": 3,
      "note": "every recorded input file is present with the bytes and mtime_utc this build recorded",
      "present": true,
      "problems": [],
      "schema": "nba-data-fingerprint/1",
      "state": "verified"
    },
    "data_warnings": [],
    "feature_count": 9,
    "format_warnings": [],
    "holdout": {
      "accuracy": 0.6574,
      "always_home": 0.553,
      "auc": 0.7082,
      "brier": 0.2145,
      "ece": 0.0129,
      "log_loss": 0.6176,
      "n": 4913
    },
    "holdout_per_season": {
      "n_seasons": 4,
      "note": "`pooled` is the figure measured over all the games at once; `min`, `max` and `season_mean` describe the same figure recomputed one season at a time, which is the spread a reader of a single season faces",
      "spread": {
        "accuracy": {
          "max": 0.6713,
          "min": 0.6358,
          "n_seasons": 4,
          "pooled": 0.6574,
          "season_mean": 0.657475
        },
        "auc": {
          "max": 0.738,
          "min": 0.6621,
          "n_seasons": 4,
          "pooled": 0.7082,
          "season_mean": 0.708675
        },
        "brier": {
          "max": 0.2258,
          "min": 0.2057,
          "n_seasons": 4,
          "pooled": 0.2145,
          "season_mean": 0.2145
        },
        "ece": {
          "max": 0.0474,
          "min": 0.0159,
          "n_seasons": 4,
          "pooled": 0.0129,
          "season_mean": 0.030075
        },
        "log_loss": {
          "max": 0.643,
          "min": 0.5964,
          "n_seasons": 4,
          "pooled": 0.6176,
          "season_mean": 0.617525
        }
      }
    },
    "holdout_uncertainty": {
      "accuracy_interval": {
        "hi": 0.6706,
        "level": 0.95,
        "lo": 0.6441,
        "method": "wilson",
        "source": "track_record.json accuracy_wilson_lo/hi"
      },
      "level": 0.95,
      "method": "per_game",
      "n": 4913,
      "n_seasons": null,
      "note": "Each figure is followed by the standard error of that measurement over the games it was scored on. Digits beyond it are noise.",
      "segment": "holdout",
      "standard_errors": {
        "accuracy": 0.006771,
        "auc": 0.007266,
        "brier": 0.002242,
        "log_loss": 0.005023
      }
    },
    "model": "logistic_l2_C0.05+platt",
    "regular_season_only": true,
    "state_age_days": 351.0,
    "state_as_of": "2025-12-07 15:00:00",
    "train_window": {
      "from_season": 2000,
      "n_games": 30017,
      "to_season": 2024
    }
  },
  "overrides": {
    "applied": {
      "awayUnavailable": [],
      "homeUnavailable": []
    },
    "fully_applied": true,
    "ignored": {
      "unknown_keys": [],
      "unmatched_player_ids": {
        "awayUnavailable": [],
        "homeUnavailable": []
      }
    },
    "known_keys": [
      "homeUnavailable",
      "awayUnavailable"
    ],
    "note": "An ignored override leaves the probability at the value it would have had without it. Check fully_applied before presenting this number as the answer to a what-if."
  },
  "player_layer": {
    "note": "Both teams' player layers come from the season the requested tipoff falls in.",
    "reasons": [],
    "stale_across_season_boundary": false
  },
  "players": [
    {
      "contribution": 1.933,
      "effective_gs36": 13.13,
      "exp_minutes": 32.2,
      "gs36": 13.13,
      "markable": true,
      "minute_share": 0.1472,
      "name": "Payton Pritchard",
      "participation_rate": 1.0,
      "person_id": 1630202,
      "pm36": -0.45,
      "side": "home",
      "status": "projected_in_rotation",
      "team_id": 1610612738
    },
    {
      "contribution": 1.118,
      "effective_gs36": 8.81,
      "exp_minutes": 27.8,
      "gs36": 8.81,
      "markable": true,
      "minute_share": 0.1269,
      "name": "Jordan Walsh",
      "participation_rate": 1.0,
      "person_id": 1641775,
      "pm36": -1.28,
      "side": "home",
      "status": "projected_in_rotation",
      "team_id": 1610612738
    },
    {
      "contribution": 1.253,
      "effective_gs36": 10.97,
      "exp_minutes": 25.0,
      "gs36": 10.97,
      "markable": true,
      "minute_share": 0.1142,
      "name": "Sam Hauser",
      "participation_rate": 1.0,
      "person_id": 1630573,
      "pm36": 0.83,
      "side": "home",
      "status": "projected_in_rotation",
      "team_id": 1610612738
    },
    {
      "contribution": 1.676,
      "effective_gs36": 15.28,
      "exp_minutes": 30.0,
      "gs36": 15.28,
      "markable": true,
      "minute_share": 0.1097,
      "name": "Jaylen Brown",
      "participation_rate": 0.8,
      "person_id": 1627759,
      "pm36": -0.02,
      "side": "home",
      "status": "projected_in_rotation",
      "team_id": 1610612738
    },
    {
      "contribution": 1.357,
      "effective_gs36": 13.16,
      "exp_minutes": 22.6,
      "gs36": 13.16,
      "markable": true,
      "minute_share": 0.1031,
      "name": "Anfernee Simons",
      "participation_rate": 1.0,
      "person_id": 1629014,
      "pm36": -1.26,
      "side": "home",
      "status": "projected_in_rotation",
      "team_id": 1610612738
    },
    {
      "contribution": 1.335,
      "effective_gs36": 13.96,
      "exp_minutes": 26.2,
      "gs36": 13.96,
      "markable": true,
      "minute_share": 0.0956,
      "name": "Derrick White",
      "participation_rate": 0.8,
      "person_id": 1628401,
      "pm36": 0.85,
      "side": "home",
      "status": "projected_in_rotation",
      "team_id": 1610612738
    },
    {
      "contribution": 1.085,
      "effective_gs36": 12.47,
      "exp_minutes": 19.0,
      "gs36": 12.47,
      "markable": true,
      "minute_share": 0.087,
      "name": "Josh Minott",
      "participation_rate": 1.0,
      "person_id": 1631169,
      "pm36": -2.36,
      "side": "home",
      "status": "projected_in_rotation",
      "team_id": 1610612738
    },
    {
      "contribution": 1.047,
      "effective_gs36": 14.07,
      "exp_minutes": 20.4,
      "gs36": 14.07,
      "markable": true,
      "minute_share": 0.0744,
      "name": "Neemias Queta",
      "participation_rate": 0.8,
      "person_id": 1629674,
      "pm36": 1.84,
      "side": "home",
      "status": "projected_in_rotation",
      "team_id": 1610612738
    },
    {
      "contribution": 0.511,
      "effective_gs36": 8.69,
      "exp_minutes": 12.9,
      "gs36": 8.69,
      "markable": true,
      "minute_share": 0.0587,
      "name": "Baylor Scheierman",
      "participation_rate": 1.0,
      "person_id": 1631248,
      "pm36": -2.08,
      "side": "home",
      "status": "projected_in_rotation",
      "team_id": 1610612738
    },
    {
      "contribution": 0.436,
      "effective_gs36": 8.24,
      "exp_minutes": 11.6,
      "gs36": 8.24,
      "markable": true,
      "minute_share": 0.0529,
      "name": "Hugo Gonzalez",
      "participation_rate": 1.0,
      "person_id": 1642864,
      "pm36": 1.08,
      "side": "home",
      "status": "projected_in_rotation",
      "team_id": 1610612738
    },
    {
      "contribution": 0.247,
      "effective_gs36": 11.9,
      "exp_minutes": 7.6,
      "gs36": 11.9,
      "markable": true,
      "minute_share": 0.0207,
      "name": "Xavier Tillman",
      "participation_rate": 0.6,
      "person_id": 1630214,
      "pm36": -3.33,
      "side": "home",
      "status": "projected_in_rotation",
      "team_id": 1610612738
    },
    {
      "contribution": 0.038,
      "effective_gs36": 7.93,
      "exp_minutes": 1.7,
      "gs36": 7.93,
      "markable": true,
      "minute_share": 0.0048,
      "name": "Amari Williams",
      "participation_rate": 0.6,
      "person_id": 1642873,
      "pm36": -0.89,
      "side": "home",
      "status": "projected_in_rotation",
      "team_id": 1610612738
    },
    {
      "contribution": 0.066,
      "effective_gs36": null,
      "exp_minutes": 3.1,
      "gs36": null,
      "markable": false,
      "minute_share": 0.0047,
      "name": "Replacement and bench minutes (2 players not listed)",
      "participation_rate": null,
      "person_id": null,
      "pm36": null,
      "side": "home",
      "status": "minutes_not_listed",
      "team_id": 1610612738
    },
    {
      "contribution": 1.998,
      "effective_gs36": 13.24,
      "exp_minutes": 35.7,
      "gs36": 13.24,
      "markable": true,
      "minute_share": 0.1509,
      "name": "Cameron Johnson",
      "participation_rate": 1.0,
      "person_id": 1629661,
      "pm36": 0.15,
      "side": "away",
      "status": "projected_in_rotation",
      "team_id": 1610612743
    },
    {
      "contribution": 3.614,
      "effective_gs36": 24.53,
      "exp_minutes": 34.8,
      "gs36": 24.53,
      "markable": true,
      "minute_share": 0.1473,
      "name": "Nikola Jokic",
      "participation_rate": 1.0,
      "person_id": 203999,
      "pm36": 3.65,
      "side": "away",
      "status": "projected_in_rotation",
      "team_id": 1610612743
    },
    {
      "contribution": 2.317,
      "effective_gs36": 15.85,
      "exp_minutes": 34.6,
      "gs36": 15.85,
      "markable": true,
      "minute_share": 0.1462,
      "name": "Jamal Murray",
      "participation_rate": 1.0,
      "person_id": 1627750,
      "pm36": 2.03,
      "side": "away",
      "status": "projected_in_rotation",
      "team_id": 1610612743
    },
    {
      "contribution": 1.384,
      "effective_gs36": 10.41,
      "exp_minutes": 31.4,
      "gs36": 10.41,
      "markable": true,
      "minute_share": 0.133,
      "name": "Peyton Watson",
      "participation_rate": 1.0,
      "person_id": 1631212,
      "pm36": -4.22,
      "side": "away",
      "status": "projected_in_rotation",
      "team_id": 1610612743
    },
    {
      "contribution": 1.363,
      "effective_gs36": 11.56,
      "exp_minutes": 27.9,
      "gs36": 11.56,
      "markable": true,
      "minute_share": 0.1179,
      "name": "Tim Hardaway Jr.",
      "participation_rate": 1.0,
      "person_id": 203501,
      "pm36": 0.02,
      "side": "away",
      "status": "projected_in_rotation",
      "team_id": 1610612743
    },
    {
      "contribution": 0.853,
      "effective_gs36": 7.66,
      "exp_minutes": 26.3,
      "gs36": 7.66,
      "markable": true,
      "minute_share": 0.1114,
      "name": "Spencer Jones",
      "participation_rate": 1.0,
      "person_id": 1642461,
      "pm36": -2.99,
      "side": "away",
      "status": "projected_in_rotation",
      "team_id": 1610612743
    },
    {
      "contribution": 1.169,
      "effective_gs36": 11.04,
      "exp_minutes": 25.0,
      "gs36": 11.04,
      "markable": true,
      "minute_share": 0.1059,
      "name": "Bruce Brown",
      "participation_rate": 1.0,
      "person_id": 1628971,
      "pm36": -1.68,
      "side": "away",
      "status": "projected_in_rotation",
      "team_id": 1610612743
    },
    {
      "contribution": 0.884,
      "effective_gs36": 16.74,
      "exp_minutes": 12.5,
      "gs36": 16.74,
      "markable": true,
      "minute_share": 0.0528,
      "name": "Jonas Valanciunas",
      "participation_rate": 1.0,
      "person_id": 202685,
      "pm36": -0.48,
      "side": "away",
      "status": "projected_in_rotation",
      "team_id": 1610612743
    },
    {
      "contribution": 0.236,
      "effective_gs36": 10.42,
      "exp_minutes": 6.7,
      "gs36": 10.42,
      "markable": true,
      "minute_share": 0.0226,
      "name": "Zeke Nnaji",
      "participation_rate": 0.8,
      "person_id": 1630192,
      "pm36": -8.22,
      "side": "away",
      "status": "projected_in_rotation",
      "team_id": 1610612743
    },
    {
      "contribution": 0.09,
      "effective_gs36": 9.25,
      "exp_minutes": 3.8,
      "gs36": 9.25,
      "markable": true,
      "minute_share": 0.0098,
      "name": "Jalen Pickett",
      "participation_rate": 0.6,
      "person_id": 1629618,
      "pm36": -2.5,
      "side": "away",
      "status": "projected_in_rotation",
      "team_id": 1610612743
    },
    {
      "contribution": 0.009,
      "effective_gs36": 8.2,
      "exp_minutes": 0.6,
      "gs36": 8.2,
      "markable": true,
      "minute_share": 0.0011,
      "name": "Hunter Tyson",
      "participation_rate": 0.4,
      "person_id": 1641816,
      "pm36": -6.5,
      "side": "away",
      "status": "projected_in_rotation",
      "team_id": 1610612743
    },
    {
      "contribution": 0.009,
      "effective_gs36": 8.05,
      "exp_minutes": 0.6,
      "gs36": 8.05,
      "markable": true,
      "minute_share": 0.0011,
      "name": "Curtis Jones",
      "participation_rate": 0.4,
      "person_id": 1642938,
      "pm36": 0.17,
      "side": "away",
      "status": "projected_in_rotation",
      "team_id": 1610612743
    }
  ],
  "probability": {
    "away": 0.5577,
    "baseline_distance": {
      "abs_points": 11.1,
      "baseline": 0.553,
      "baseline_label": "always-pick-home holdout rate",
      "direction": "away",
      "signed_points": -11.1,
      "units": "percentage points of home win probability"
    },
    "calibrated": true,
    "calibration": {
      "from_date": "2025-10-21",
      "is_complete_season": false,
      "method": "platt_latest_season",
      "n_games": 354,
      "note": "The calibrator shipped here was fitted on 354 games from season 2025. Every fold in the published figures calibrated on a complete prior season of about 1,230 games, so those figures describe that construction.",
      "season": 2025,
      "to_date": "2025-12-07"
    },
    "calibration_method": "platt_latest_season",
    "calibration_note": "Platt scaled on season 2025, with every input inside the range that calibration was measured on.",
    "confidence_tier": "slight_lean",
    "edge_over_baseline": 0.1107,
    "extrapolated": false,
    "favored_probability": 0.5577,
    "favored_side": "away",
    "favored_team": "Denver Nuggets",
    "frequency_phrase": "If these two played 10 times under these conditions, the model expects Denver Nuggets to win about 6.",
    "home": 0.4423,
    "home_raw": 0.458454,
    "is_toss_up": false,
    "pick_strength": {
      "basis": "favoured_side_probability",
      "extrapolated": false,
      "favored_probability": 0.5577,
      "label": "Slight lean",
      "player_layer_stale": false,
      "side": "away",
      "team": "Denver Nuggets",
      "text": "Slight lean: Denver Nuggets",
      "tier": "slight_lean"
    },
    "toss_up_half_width": 0.03
  },
  "rotation": {
    "away": {
      "availability_share": 0.99,
      "minutes_hhi": 0.124,
      "n_rotation": 8.0,
      "table": {
        "basis": "contribution is minute_share times the rating of whoever plays those minutes, so the rows sum to talent",
        "listed_contribution": 13.926,
        "listed_minute_share": 1.0,
        "n_listed": 12,
        "n_marked_out": 0,
        "n_not_listed": 0,
        "n_slots": 12,
        "not_listed_contribution": 0.0,
        "not_listed_minute_share": 0.0,
        "replacement_gs36": 7.5
      },
      "talent": 13.93
    },
    "home": {
      "availability_share": 0.901,
      "minutes_hhi": 0.102,
      "n_rotation": 10.0,
      "table": {
        "basis": "contribution is minute_share times the rating of whoever plays those minutes, so the rows sum to talent",
        "listed_contribution": 12.035,
        "listed_minute_share": 0.9953,
        "n_listed": 12,
        "n_marked_out": 0,
        "n_not_listed": 2,
        "n_slots": 14,
        "not_listed_contribution": 0.066,
        "not_listed_minute_share": 0.0047,
        "replacement_gs36": 7.5
      },
      "talent": 12.1
    }
  },
  "schedule": {
    "assumed": true,
    "game_id": null,
    "note": "Rest and back-to-backs were not measured for this game, so they are assumed neutral and equal for both teams.",
    "rest_c_clip": [
      0.0,
      6.0
    ],
    "rest_days_unit": "whole calendar days since the last played game",
    "source": "assumed_neutral"
  },
  "warnings": []
};

export default samplePrediction;
