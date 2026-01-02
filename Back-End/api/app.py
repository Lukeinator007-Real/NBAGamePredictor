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

def get_team_stats_from_data(team_abbr, features_df):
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
    
    if is_home:
        # Extract home team features
        stats = {
            'home_last_5_teamScore': most_recent.get('home_last_5_teamScore', 100),
            'home_last_5_fieldGoalsPercentage': most_recent.get('home_last_5_fieldGoalsPercentage', 0.45),
            'home_last_5_threePointersPercentage': most_recent.get('home_last_5_threePointersPercentage', 0.35),
            'home_last_5_freeThrowsPercentage': most_recent.get('home_last_5_freeThrowsPercentage', 0.75),
            'home_last_5_reboundsTotal': most_recent.get('home_last_5_reboundsTotal', 45),
            'home_last_5_assists': most_recent.get('home_last_5_assists', 25),
            'home_last_5_turnovers': most_recent.get('home_last_5_turnovers', 15),
            'home_last_5_steals': most_recent.get('home_last_5_steals', 8),
            'home_last_5_blocks': most_recent.get('home_last_5_blocks', 5),
            'home_last_5_plusMinusPoints': most_recent.get('home_last_5_plusMinusPoints', 0),
            'home_last_5_win': most_recent.get('home_last_5_win', 0.5),
            'home_days_rest': most_recent.get('home_days_rest', 2)
        }
    else:
        # Extract away team features
        stats = {
            'home_last_5_teamScore': most_recent.get('away_last_5_teamScore', 100),
            'home_last_5_fieldGoalsPercentage': most_recent.get('away_last_5_fieldGoalsPercentage', 0.45),
            'home_last_5_threePointersPercentage': most_recent.get('away_last_5_threePointersPercentage', 0.35),
            'home_last_5_freeThrowsPercentage': most_recent.get('away_last_5_freeThrowsPercentage', 0.75),
            'home_last_5_reboundsTotal': most_recent.get('away_last_5_reboundsTotal', 45),
            'home_last_5_assists': most_recent.get('away_last_5_assists', 25),
            'home_last_5_turnovers': most_recent.get('away_last_5_turnovers', 15),
            'home_last_5_steals': most_recent.get('away_last_5_steals', 8),
            'home_last_5_blocks': most_recent.get('away_last_5_blocks', 5),
            'home_last_5_plusMinusPoints': most_recent.get('away_last_5_plusMinusPoints', 0),
            'home_last_5_win': most_recent.get('away_last_5_win', 0.5),
            'home_days_rest': most_recent.get('away_days_rest', 2)
        }
    
    return stats

def create_prediction_features(home_team_abbr, away_team_abbr):
    """Create feature vector for prediction"""
    global feature_columns
    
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
    home_stats = get_team_stats_from_data(home_team_abbr, features_df) if features_df is not None else None
    away_stats = get_team_stats_from_data(away_team_abbr, features_df) if features_df is not None else None
    
    # If we couldn't get real stats, use default/average values
    if home_stats is None:
        home_stats = {
            'home_last_5_teamScore': 110,
            'home_last_5_fieldGoalsPercentage': 0.46,
            'home_last_5_threePointersPercentage': 0.36,
            'home_last_5_freeThrowsPercentage': 0.78,
            'home_last_5_reboundsTotal': 44,
            'home_last_5_assists': 26,
            'home_last_5_turnovers': 14,
            'home_last_5_steals': 7,
            'home_last_5_blocks': 5,
            'home_last_5_plusMinusPoints': 2,
            'home_last_5_win': 0.55,
            'home_days_rest': 2
        }
    
    if away_stats is None:
        away_stats = {
            'away_last_5_teamScore': 108,
            'away_last_5_fieldGoalsPercentage': 0.45,
            'away_last_5_threePointersPercentage': 0.35,
            'away_last_5_freeThrowsPercentage': 0.77,
            'away_last_5_reboundsTotal': 43,
            'away_last_5_assists': 25,
            'away_last_5_turnovers': 15,
            'away_last_5_steals': 7,
            'away_last_5_blocks': 4,
            'away_last_5_plusMinusPoints': 0,
            'away_last_5_win': 0.50,
            'away_days_rest': 2
        }
    else:
        # Convert away stats to proper feature names
        away_stats = {
            'away_last_5_teamScore': away_stats['home_last_5_teamScore'],
            'away_last_5_fieldGoalsPercentage': away_stats['home_last_5_fieldGoalsPercentage'],
            'away_last_5_threePointersPercentage': away_stats['home_last_5_threePointersPercentage'],
            'away_last_5_freeThrowsPercentage': away_stats['home_last_5_freeThrowsPercentage'],
            'away_last_5_reboundsTotal': away_stats['home_last_5_reboundsTotal'],
            'away_last_5_assists': away_stats['home_last_5_assists'],
            'away_last_5_turnovers': away_stats['home_last_5_turnovers'],
            'away_last_5_steals': away_stats['home_last_5_steals'],
            'away_last_5_blocks': away_stats['home_last_5_blocks'],
            'away_last_5_plusMinusPoints': away_stats['home_last_5_plusMinusPoints'],
            'away_last_5_win': away_stats['home_last_5_win'],
            'away_days_rest': away_stats['home_days_rest']
        }
    
    # Combine into feature vector in the correct order
    feature_vector = [
        home_stats['home_last_5_teamScore'],
        home_stats['home_last_5_fieldGoalsPercentage'],
        home_stats['home_last_5_threePointersPercentage'],
        home_stats['home_last_5_freeThrowsPercentage'],
        home_stats['home_last_5_reboundsTotal'],
        home_stats['home_last_5_assists'],
        home_stats['home_last_5_turnovers'],
        home_stats['home_last_5_steals'],
        home_stats['home_last_5_blocks'],
        home_stats['home_last_5_plusMinusPoints'],
        home_stats['home_last_5_win'],
        away_stats['away_last_5_teamScore'],
        away_stats['away_last_5_fieldGoalsPercentage'],
        away_stats['away_last_5_threePointersPercentage'],
        away_stats['away_last_5_freeThrowsPercentage'],
        away_stats['away_last_5_reboundsTotal'],
        away_stats['away_last_5_assists'],
        away_stats['away_last_5_turnovers'],
        away_stats['away_last_5_steals'],
        away_stats['away_last_5_blocks'],
        away_stats['away_last_5_plusMinusPoints'],
        away_stats['away_last_5_win'],
        home_stats['home_days_rest'],
        away_stats['away_days_rest']
    ]
    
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

