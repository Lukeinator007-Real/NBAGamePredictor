# NBA Game Predictor - Quick Start Guide

This guide will help you get the NBA Game Predictor running in your browser.

## Prerequisites

- Python 3.8+ installed
- Node.js and npm installed
- The required data files in `Back-End/`:
  - `preprocessed_h2h.csv`
  - `engineered_features.csv` (or run feature engineering first)

## Step 1: Train the Model (Backend)

1. Navigate to the Back-End directory:
```bash
cd Back-End
```

2. Install Python dependencies:
```bash
# On Windows, use one of these:
py -m pip install flask flask-cors pandas numpy scikit-learn xgboost matplotlib
# OR
python -m pip install flask flask-cors pandas numpy scikit-learn xgboost
# OR use the batch file:
install_dependencies.bat
```

3. If you don't have `engineered_features.csv`, run feature engineering first:
```bash
cd Back-End\data_pipeline
py comprehensive_feature_engineering.py
# OR
python comprehensive_feature_engineering.py
```

4. Train and save the model:
```bash
cd Back-End\models
py ComprehensiveGameWinnerModel.py
# OR
python ComprehensiveGameWinnerModel.py
```

This will create:
- `model.pkl` - The trained XGBoost model
- `scaler.pkl` - The feature scaler
- `feature_columns.pkl` - The feature column names

## Step 2: Start the Backend API Server

In the `Back-End/api` directory, run:
```bash
cd Back-End\api
py app.py
# OR
python app.py
```

**Or use the batch file:**
```bash
start_backend.bat
```

The server will start on `http://localhost:5000`

You should see:
```
Starting NBA Game Predictor API...
Loading saved model...
Model loaded successfully!
 * Running on http://0.0.0.0:5000
```

## Step 3: Install Node.js (If Not Already Installed)

**Easiest way:**
1. **Double-click `install_nodejs.bat`** in the project root
2. Choose automatic installation
3. Follow the prompts
4. **Restart your terminal/IDE** after installation

**Or manual installation:**
1. Go to https://nodejs.org/
2. Download the LTS version
3. Install it (make sure "Add to PATH" is checked)
4. Restart your terminal/IDE

**Verify installation:**
```bash
node --version
npm --version
```

See `QUICK_INSTALL_NODEJS.md` for more details.

## Step 4: Start the Frontend

**Option 1: Use the batch file (easiest):**
```bash
start_frontend.bat
```

**Option 2: Manual installation:**
```bash
cd Front-End
npm install    # First time only
npm start      # Start the React app
```

The frontend will open automatically in your browser at `http://localhost:3000`

## Step 4: Use the Application

1. Select a home team from the dropdown
2. Select an away team from the dropdown
3. The prediction will automatically appear showing:
   - Which team is predicted to win
   - Win probability percentage
   - A visual slider showing the probability split

## Troubleshooting

### Model not found error
- Make sure you've run `ComprehensiveGameWinnerModel.py` to train and save the model
- Check that `model.pkl`, `scaler.pkl`, and `feature_columns.pkl` exist in the `Back-End/saved_models` directory

### CORS errors
- Make sure the backend server is running on port 5000
- Check that `flask-cors` is installed: `pip install flask-cors`

### Frontend can't connect to backend
- Verify the backend is running: visit `http://localhost:5000/api/health`
- Check the browser console for error messages
- Make sure both servers are running simultaneously

### Data files missing
- You need the processed datasets in `Back-End/data/processed/`:
  - `game_level_features.csv`
  - `team_level_features.csv`
  - `player_game_features.csv`
  - `player_season_features.csv`
- Run `comprehensive_feature_engineering.py` to generate `engineered_features.csv`

## Project Structure

```
NBAGamePredictor-1/
├── Back-End/                 # Python backend and ML models
│   ├── api/                  # Flask API server
│   ├── models/               # Model training scripts
│   ├── data_pipeline/        # Data processing
│   ├── data/                 # Data files
│   └── config/               # Configuration
├── Front-End/                # React frontend
│   ├── src/                  # React source code
│   └── public/               # Static assets
├── scripts/                  # Utility scripts
├── docs/                     # Documentation
└── START_HERE.md             # This file
```

See **[docs/PROJECT_STRUCTURE.md](docs/PROJECT_STRUCTURE.md)** for detailed structure.

## Next Steps

Once everything is running, you can:
- Test different team matchups
- View predictions and probabilities
- Improve the model by adding more features
- Enhance the UI with additional statistics

