# NBA Game Predictor - Backend

This directory contains the backend code for the NBA Game Predictor application.

## Setup

1. Install Python dependencies:
```bash
# On Windows, use:
py -m pip install flask flask-cors pandas numpy scikit-learn xgboost matplotlib
# OR
python -m pip install flask flask-cors pandas numpy scikit-learn xgboost
```

## Training the Model

Before running the API server, you need to train and save the model:

```bash
py XGBoostModel.py
# OR
python XGBoostModel.py
```

This will:
- Load the engineered features
- Train the XGBoost model
- Save the model, scaler, and feature columns to pickle files (`model.pkl`, `scaler.pkl`, `feature_columns.pkl`)

## Running the API Server

After training the model, start the Flask API server:

```bash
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

- `feature_engineering.py` - Creates engineered features from raw data
- `XGBoostModel.py` - Trains and saves the XGBoost model
- `app.py` - Flask API server
- `engineered_features.csv` - Processed features dataset
- `preprocessed_h2h.csv` - Preprocessed game data
