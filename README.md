# NBA Game Predictor

A machine learning application that predicts NBA game outcomes using XGBoost classification. The system uses historical game data, team statistics, and player performance metrics to generate win probability predictions.

## 🏀 Features

- **Game Prediction**: Predict win probabilities for NBA matchups
- **Real-time API**: Flask backend serving predictions via REST API
- **Modern UI**: React frontend with team selection and probability visualization
- **Data Pipeline**: Automated feature engineering from structured datasets
- **Model Training**: XGBoost classifier with 62%+ accuracy

## 📁 Project Structure

```
NBAGamePredictor-1/
├── Back-End/              # Python backend and ML models
│   ├── api/               # Flask API server
│   ├── models/            # Model training scripts
│   ├── data_pipeline/     # Data processing and feature engineering
│   ├── data/              # Data files (raw, processed, engineered)
│   ├── config/            # Configuration files
│   └── saved_models/      # Trained model artifacts
├── Front-End/             # React frontend application
│   ├── src/               # React source code
│   ├── public/            # Static assets and team logos
│   └── package.json       # Node.js dependencies
├── scripts/               # Utility scripts (batch files, PowerShell)
├── docs/                  # Documentation files
└── START_HERE.md          # Quick start guide
```

See **[PROJECT_STRUCTURE.md](docs/PROJECT_STRUCTURE.md)** for detailed documentation.

## 🚀 Quick Start

### Prerequisites

- **Python 3.8+** (use `py` launcher on Windows)
- **Node.js 14+** and npm
- Virtual environment (recommended)

### Installation

1. **Install Python dependencies:**
   ```bash
   scripts\install_dependencies.bat
   # OR manually:
   cd Back-End\config
   py -m pip install -r requirements.txt
   ```

2. **Install Node.js dependencies:**
   ```bash
   scripts\install_frontend_dependencies.bat
   # OR manually:
   cd Front-End
   npm install
   ```

### Running the Application

1. **Train the model** (first time only):
   ```bash
   scripts\train_model.bat
   ```

2. **Start the backend API:**
   ```bash
   scripts\start_backend.bat
   ```
   Server runs on `http://localhost:5000`

3. **Start the frontend** (in a new terminal):
   ```bash
   scripts\start_frontend.bat
   ```
   App opens at `http://localhost:3000`

## 📚 Documentation

- **[START_HERE.md](START_HERE.md)** - Complete setup and usage guide
- **[docs/PROJECT_STRUCTURE.md](docs/PROJECT_STRUCTURE.md)** - Detailed project organization
- **[Back-End/README.md](Back-End/README.md)** - Backend documentation
- **[Front-End/README.md](Front-End/README.md)** - Frontend documentation

## 🛠️ Development

### Data Pipeline

The project uses structured datasets in `Back-End/data/processed/`:
- `game_level_features.csv` - Game-by-game statistics
- `team_level_features.csv` - Team season statistics
- `player_game_features.csv` - Player game performance
- `player_season_features.csv` - Player season statistics

### Feature Engineering

Generate features from processed data:
```bash
cd Back-End\data_pipeline
py comprehensive_feature_engineering.py
```

### Model Training

Train the XGBoost model:
```bash
cd Back-End\models
py ComprehensiveGameWinnerModel.py
```

## 📊 Model Performance

- **Accuracy**: ~62% on test set
- **Training Data**: 5,882 games (2020-07-30 to 2024-11-27)
- **Test Data**: 1,477 games (2024-11-27 to 2025-12-07)
- **Key Features**: Rolling statistics, shooting percentages, rest days

## 🔧 Troubleshooting

See **[START_HERE.md](START_HERE.md)** for common issues and solutions.

## 📝 License

This project is for educational purposes.

## 🤝 Contributing

This is a personal/educational project. Suggestions and improvements are welcome!
