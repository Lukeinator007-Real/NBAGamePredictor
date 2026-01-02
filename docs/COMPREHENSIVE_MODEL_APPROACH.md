# Comprehensive Game Winner Prediction Model

## Overview

This document describes the comprehensive approach to predicting NBA game winners using ALL available data from the 4 processed datasets.

## Key Features

### 1. **Comprehensive Feature Engineering**

The model uses **ALL** data points from all 4 processed datasets:

- **Game-Level Features** (`game_level_features.csv`):
  - All 29 columns including scores, assists, blocks, steals, rebounds, turnovers, plus/minus
  - Rolling statistics calculated for multiple windows (3, 5, 10 games)
  - Both rolling means and standard deviations (volatility measures)

- **Team-Level Features** (`team_level_features.csv`):
  - All 96 columns including per-game stats, per-100-possession stats, opponent stats
  - Season averages (NOT rolling - represents overall team strength)
  - Used for context about team quality, not recent form

- **Player-Game Features** (`player_game_features.csv`):
  - All 25 columns aggregated per team
  - Recent player performance (last 14 days)
  - Sum, mean, and max aggregations for different stat types

- **Player-Season Features** (`player_season_features.csv`):
  - All 103 columns including advanced metrics (PER, BPM, VORP, WS, etc.)
  - Roster quality metrics (mean, sum, max per team)
  - Represents overall roster strength

### 2. **Correlation Analysis**

Before training, the model:
- Calculates correlation of every feature with `home_win` (the target)
- Identifies the top 30 features with highest correlation
- Shows which features favor home wins vs away wins
- Saves correlation analysis to `reports/feature_correlations.csv`

### 3. **Model Training & Validation**

The model:
- Uses XGBoost with hyperparameter optimization (5 runs, selects best)
- Trains on 80% of data chronologically
- Tests on 20% most recent games
- **Validates every prediction against actual game winners**
- Provides detailed metrics:
  - Accuracy
  - Precision
  - Recall
  - F1 Score
  - ROC AUC
  - Confusion Matrix

### 4. **Prediction Validation**

For each game in the test set:
- Makes prediction (home win or away win)
- Compares to actual winner
- Tracks correct/incorrect predictions
- Shows sample predictions with probabilities
- Saves all validation results to `reports/validation_results.csv`

### 5. **Feature Importance**

After training:
- Shows top 30 most important features for predictions
- Saves feature importance to `reports/feature_importance.csv`
- Creates visualizations showing:
  - Feature importance rankings
  - Confusion matrix
  - Prediction probability distributions
  - Accuracy over time

## How It Works

### Feature Engineering Process

1. **Rolling Statistics** (from game-level data):
   - For each team, calculates rolling means and stds for last 3, 5, and 10 games
   - Uses actual game results, NOT season averages
   - Captures recent form and momentum

2. **Season Statistics** (from team-level data):
   - Gets season averages for each team
   - NOT rolling - represents overall team quality
   - Provides context about team strength

3. **Player Performance** (from player-game data):
   - Aggregates recent player stats (last 14 days) per team
   - Sums totals, averages percentages
   - Captures roster impact on recent games

4. **Roster Quality** (from player-season data):
   - Aggregates season-level player metrics per team
   - Mean, sum, max of advanced stats (PER, BPM, VORP, etc.)
   - Represents overall roster talent

### Model Training Process

1. **Data Preparation**:
   - Filters to valid features (50%+ non-null, has variance)
   - Fills missing values appropriately
   - Scales all features

2. **Training**:
   - Chronological split (80/20)
   - Multiple XGBoost runs with different hyperparameters
   - Selects best model based on test accuracy

3. **Validation**:
   - Makes predictions on test set
   - Compares to actual winners
   - Calculates comprehensive metrics
   - Shows sample predictions

## Output Files

After training, check `Back-End/saved_models/` for:

- `model.pkl` - Trained model
- `scaler.pkl` - Feature scaler
- `feature_columns.pkl` - List of features used
- `reports/feature_correlations.csv` - Correlation analysis
- `reports/feature_importance.csv` - Feature importance rankings
- `reports/validation_results.csv` - All predictions vs actual results
- `reports/model_analysis.png` - Visualizations

## Usage

### Step 1: Run Feature Engineering

```bash
cd Back-End
py data_pipeline/comprehensive_feature_engineering.py
```

This creates `data/engineered_features.csv` with ALL features from all 4 datasets.

### Step 2: Train Model

```bash
py models/ComprehensiveGameWinnerModel.py
```

Or use the batch script:

```bash
scripts/train_model.bat
```

## Key Insights

The model analyzes:
- **What features correlate most with winning?** (correlation analysis)
- **What features does the model find most important?** (feature importance)
- **How accurate are the predictions?** (validation metrics)
- **Which predictions were correct/incorrect?** (validation results)

This comprehensive approach ensures:
1. ✅ Uses ALL available data
2. ✅ Analyzes every data point
3. ✅ Shows highest correlations
4. ✅ Validates predictions against actual winners
5. ✅ Is a proper game winner prediction model

