# NBA Game Predictor - Backend

This directory contains the backend code for the NBA Game Predictor application.

## 📁 Directory Structure

The Back-End has been organized into a clear structure by purpose:

- **`api/`** - Flask API server
- **`models/`** - Model training scripts
- **`saved_models/`** - Trained model files (.pkl)
- **`data_pipeline/`** - Data processing and feature engineering
- **`data/`** - All data files (raw, processed, engineered)
- **`config/`** - Configuration files

See **[docs/PROJECT_STRUCTURE.md](../docs/PROJECT_STRUCTURE.md)** for detailed documentation of the folder organization.

## Setup

1. Install Python dependencies:
```bash
# On Windows, use:
cd Back-End\config
py -m pip install -r requirements.txt
# OR
python -m pip install -r requirements.txt
```

## Data Pipeline

The project now uses structured processed datasets located in `data/processed/`:

- **`game_level_features.csv`** - Game-by-game statistics for matchups
- **`team_level_features.csv`** - Team season-level statistics  
- **`player_game_features.csv`** - Player performance in individual games
- **`player_season_features.csv`** - Player season-level statistics

### Building Datasets (If Needed)

If you have raw data files in `data/raw/`, you can rebuild the processed datasets:

```bash
cd Back-End\data_pipeline

# Discover schema from raw CSV files
py build_datasets.py --discover

# Build merged datasets (team, player, game level)
py build_datasets.py --merge

# Validate generated CSV files
py validate_csvs.py

# Analyze dataset quality
py analyze_generated_datasets.py
```

This creates structured datasets in `data/processed/`:
- `team_level_features.csv` - Team season statistics
- `player_season_features.csv` - Player season aggregates
- `player_game_features.csv` - Player game statistics
- `game_level_features.csv` - Game-level features with matchups

## Training the Model

Before running the API server, you need to train and save the model:

```bash
cd Back-End\models
py ComprehensiveGameWinnerModel.py
# OR
python ComprehensiveGameWinnerModel.py
```

This will:
- Load the engineered features
- Train the XGBoost model
- Save the model, scaler, and feature columns to pickle files (`model.pkl`, `scaler.pkl`, `feature_columns.pkl`)

## Running the API Server

After training the model, start the Flask API server:

```bash
cd Back-End\api
py app.py
# OR
python app.py
```

The server will run on `http://localhost:5000`

## API Endpoints

### POST `/api/predict`
Predicts the outcome of a game between two teams.

**Request Body:**
```json
{
  "homeTeam": {
    "team": "lal",
    "full_name": "Los Angeles Lakers",
    "logo": "/assets/team_logos/lal.svg",
    "primary_color": "#552583",
    "secondary_color": "#FDB927"
  },
  "awayTeam": {
    "team": "bos",
    "full_name": "Boston Celtics",
    "logo": "/assets/team_logos/bos.svg",
    "primary_color": "#007A33",
    "secondary_color": "#FFFFFF"
  }
}
```

**Response:**
```json
{
  "prediction": "home",
  "homeWinProbability": 0.65,
  "awayWinProbability": 0.35,
  "homeTeam": {...},
  "awayTeam": {...}
}
```

### GET `/api/health`
Health check endpoint to verify the server is running and model is loaded.

## Files

### Directory Structure

- **`api/app.py`** - Flask API server with prediction endpoints
- **`models/ComprehensiveGameWinnerModel.py`** - Trains and saves the XGBoost model
- **`data_pipeline/comprehensive_feature_engineering.py`** - Creates comprehensive engineered features
- **`data_pipeline/build_datasets.py`** - Builds structured datasets from raw CSV files
- **`data_pipeline/validate_csvs.py`** - Validates required columns and data integrity
- **`data_pipeline/analyze_generated_datasets.py`** - Dataset quality analysis
- **`config/schema_config.json`** - Configuration for dataset building
- **`config/requirements.txt`** - Python dependencies
- **`data/`** - All data files (raw, processed, engineered features)
- **`saved_models/`** - Trained model files (.pkl)
- **`reports/`** - Analysis outputs and reports (CSV, JSON, PNG)

See **[docs/PROJECT_STRUCTURE.md](../docs/PROJECT_STRUCTURE.md)** for complete directory documentation.
