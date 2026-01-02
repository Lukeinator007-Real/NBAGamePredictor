from flask import Flask, request, jsonify
from flask_cors import CORS
import pandas as pd
import numpy as np
import pickle
import os
from sklearn.preprocessing import StandardScaler
import xgboost as xgb
from datetime import datetime

app = Flask(__name__)
CORS(app)  # Enable CORS for all routes

# Global variables for model and scaler
model = None
scaler = None
feature_columns = None

# Team name mapping (team abbreviation to full name)
TEAM_MAPPING = {
    "atl": "Atlanta Hawks",
    "bkn": "Brooklyn Nets",
    "bos": "Boston Celtics",
    "cha": "Charlotte Hornets",
    "chi": "Chicago Bulls",
    "cle": "Cleveland Cavaliers",
    "dal": "Dallas Mavericks",
    "den": "Denver Nuggets",
    "det": "Detroit Pistons",
    "gsw": "Golden State Warriors",
    "hou": "Houston Rockets",
    "ind": "Indiana Pacers",
    "lac": "Los Angeles Clippers",
    "lal": "Los Angeles Lakers",
    "mem": "Memphis Grizzlies",
    "mia": "Miami Heat",
    "mil": "Milwaukee Bucks",
    "min": "Minnesota Timberwolves",
    "nop": "New Orleans Pelicans",
    "nyk": "New York Knicks",
    "okc": "Oklahoma City Thunder",
    "orl": "Orlando Magic",
    "phi": "Philadelphia 76ers",
    "phx": "Phoenix Suns",
    "por": "Portland Trail Blazers",
    "sac": "Sacramento Kings",
    "sas": "San Antonio Spurs",
    "tor": "Toronto Raptors",
    "uta": "Utah Jazz",
    "was": "Washington Wizards"
}

def load_model():
    """Load the trained model and scaler"""
    global model, scaler, feature_columns
    
    # Paths relative to Back-End directory
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    model_path = os.path.join(base_dir, "saved_models", "model.pkl")
    scaler_path = os.path.join(base_dir, "saved_models", "scaler.pkl")
    feature_path = os.path.join(base_dir, "saved_models", "feature_columns.pkl")
    
    if os.path.exists(model_path) and os.path.exists(scaler_path) and os.path.exists(feature_path):
        print("Loading saved model...")
        with open(model_path, 'rb') as f:
            model = pickle.load(f)
        with open(scaler_path, 'rb') as f:
            scaler = pickle.load(f)
        with open(feature_path, 'rb') as f:
            feature_columns = pickle.load(f)
        print("Model loaded successfully!")
        return True
    else:
        print("Model files not found. Please train the model first by running XGBoostModel.py")
        return False

def get_team_stats_from_data(team_abbr, features_df, feature_columns):
    """Get the most recent stats for a team from the engineered features"""
    # Try to find team by matching team name
    team_full_name = TEAM_MAPPING.get(team_abbr.lower(), "")
    
    if not team_full_name:
        return None
    
    # Extract team name (last word, e.g., "Lakers" from "Los Angeles Lakers")
    team_name_keyword = team_full_name.split()[-1]
    
    # Search for the team in home or away columns
    team_games = features_df[
        (features_df['home_teamName'].astype(str).str.contains(team_name_keyword, case=False, na=False)) |
        (features_df['away_teamName'].astype(str).str.contains(team_name_keyword, case=False, na=False))
    ]
    
    if len(team_games) == 0:
        return None
    
    # Get the most recent game where this team played
    most_recent = team_games.sort_values('gameDate', ascending=False).iloc[0]
    
    # Determine if team was home or away
    is_home = team_name_keyword.lower() in str(most_recent['home_teamName']).lower()
    
    # Extract all available features dynamically
    stats = {}
    for col in feature_columns:
        if col in most_recent:
            stats[col] = most_recent[col]
        else:
            # Provide default values based on feature type
            if 'home_' in col or 'away_' in col:
                prefix = 'home_' if is_home else 'away_'
                if col.startswith(prefix):
                    # Try to get value, otherwise use default
                    if 'last_5_teamScore' in col:
                        stats[col] = 100
                    elif 'fieldGoalsPercentage' in col or 'fg_pct' in col:
                        stats[col] = 0.45
                    elif 'threePointersPercentage' in col or '3p_pct' in col:
                        stats[col] = 0.35
                    elif 'freeThrowsPercentage' in col or 'ft_pct' in col:
                        stats[col] = 0.75
                    elif 'reboundsTotal' in col or 'rebounds' in col:
                        stats[col] = 45
                    elif 'assists' in col:
                        stats[col] = 25
                    elif 'turnovers' in col:
                        stats[col] = 15
                    elif 'steals' in col:
                        stats[col] = 7
                    elif 'blocks' in col:
                        stats[col] = 5
                    elif 'plusMinusPoints' in col or 'plus_minus' in col:
                        stats[col] = 0
                    elif 'win' in col:
                        stats[col] = 0.5
                    elif 'days_rest' in col:
                        stats[col] = 2
                    elif 'season_avg' in col:
                        stats[col] = 100 if 'pts' in col else 0.45
                    elif 'recent_player' in col:
                        stats[col] = 0
                    elif 'roster_' in col:
                        stats[col] = 15.0 if 'per' in col else 0.0
                    else:
                        stats[col] = 0
    
    return stats

def create_prediction_features(home_team_abbr, away_team_abbr):
    """Create feature vector for prediction using all available features"""
    global feature_columns
    
    if feature_columns is None:
        return None
    
    # Try to load engineered features to get real stats
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    features_df = None
    features_path = os.path.join(base_dir, "data", "engineered_features.csv")
    if os.path.exists(features_path):
        try:
            features_df = pd.read_csv(features_path, low_memory=False)
            features_df['gameDate'] = pd.to_datetime(features_df['gameDate'])
        except:
            pass
    
    # Get stats for both teams
    home_stats = get_team_stats_from_data(home_team_abbr, features_df, feature_columns) if features_df is not None else None
    away_stats = get_team_stats_from_data(away_team_abbr, features_df, feature_columns) if features_df is not None else None
    
    # Build feature vector dynamically based on feature_columns
    feature_vector = []
    
    for col in feature_columns:
        value = None
        
        # Try to get value from home_stats or away_stats
        if home_stats is not None and col in home_stats:
            value = home_stats[col]
        elif away_stats is not None:
            # Check if this is a home feature that should come from away team's away stats
            if col.startswith('home_') and away_stats is not None:
                # Try to find corresponding away feature
                away_col = col.replace('home_', 'away_')
                if away_col in away_stats:
                    value = away_stats[away_col]
            elif col.startswith('away_') and away_stats is not None:
                if col in away_stats:
                    value = away_stats[col]
        
        # If still no value, use default based on feature type
        if value is None or pd.isna(value):
            if 'last_5_teamScore' in col:
                value = 100
            elif 'fieldGoalsPercentage' in col or 'fg_pct' in col:
                value = 0.45
            elif 'threePointersPercentage' in col or '3p_pct' in col:
                value = 0.35
            elif 'freeThrowsPercentage' in col or 'ft_pct' in col:
                value = 0.75
            elif 'reboundsTotal' in col or 'rebounds' in col:
                value = 45
            elif 'assists' in col:
                value = 25
            elif 'turnovers' in col:
                value = 15
            elif 'steals' in col:
                value = 7
            elif 'blocks' in col:
                value = 5
            elif 'plusMinusPoints' in col or 'plus_minus' in col:
                value = 0
            elif 'win' in col:
                value = 0.5
            elif 'days_rest' in col:
                value = 2
            elif 'season_avg' in col:
                value = 100 if 'pts' in col else 0.45
            elif 'recent_player' in col:
                value = 0
            elif 'roster_' in col:
                value = 15.0 if 'per' in col else 0.0
            else:
                value = 0
        
        feature_vector.append(value)
    
    return np.array(feature_vector).reshape(1, -1)

@app.route('/api/predict', methods=['POST'])
def predict():
    """Predict game outcome"""
    global model, scaler
    
    if model is None or scaler is None:
        return jsonify({'error': 'Model not loaded. Please train the model first.'}), 500
    
    try:
        data = request.json
        home_team = data.get('homeTeam')
        away_team = data.get('awayTeam')
        
        if not home_team or not away_team:
            return jsonify({'error': 'Both homeTeam and awayTeam are required'}), 400
        
        # Get team abbreviations
        home_abbr = home_team.get('team', '') if isinstance(home_team, dict) else home_team
        away_abbr = away_team.get('team', '') if isinstance(away_team, dict) else away_team
        
        # Create feature vector
        features = create_prediction_features(home_abbr, away_abbr)
        
        if features is None:
            return jsonify({'error': 'Could not create feature vector. Model may not be properly loaded.'}), 500
        
        # Scale features
        features_scaled = scaler.transform(features)
        
        # Make prediction
        prediction = model.predict(features_scaled)[0]
        probability = model.predict_proba(features_scaled)[0]
        
        home_win_prob = float(probability[1])
        away_win_prob = float(probability[0])
        
        predicted_winner = 'home' if prediction == 1 else 'away'
        
        return jsonify({
            'prediction': predicted_winner,
            'homeWinProbability': home_win_prob,
            'awayWinProbability': away_win_prob,
            'homeTeam': home_team,
            'awayTeam': away_team
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/', methods=['GET'])
def root():
    """Root endpoint with API information"""
    return jsonify({
        'message': 'NBA Game Predictor API',
        'version': '1.0',
        'endpoints': {
            'health': '/api/health (GET) - Check API health and model status',
            'predict': '/api/predict (POST) - Predict game outcome'
        },
        'model_loaded': model is not None,
        'status': 'running'
    })

@app.route('/api/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'model_loaded': model is not None
    })

if __name__ == '__main__':
    print("Starting NBA Game Predictor API...")
    if load_model():
        print("\nAPI Server is ready!")
        print("Frontend can connect to: http://localhost:5000")
        print("\nPress Ctrl+C to stop the server\n")
    else:
        print("\nWARNING: Model not loaded. The API will start but predictions may not work.")
        print("Please train the model first by running: python XGBoostModel.py\n")
    app.run(debug=True, port=5000, host='0.0.0.0')

