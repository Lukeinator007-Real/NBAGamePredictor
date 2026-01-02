# Project Structure Documentation

This document provides a comprehensive overview of the NBA Game Predictor project structure.

## 📂 Root Directory

```
NBAGamePredictor-1/
├── Back-End/          # Python backend and machine learning
├── Front-End/         # React frontend application
├── scripts/           # Utility scripts and automation
├── docs/              # Documentation files
├── README.md          # Main project README
├── START_HERE.md      # Quick start guide
└── .gitignore         # Git ignore rules
```

## 🔧 Back-End Structure

```
Back-End/
├── api/                           # Flask API Server
│   └── app.py                    # Main API application
│
├── models/                        # Model Training
│   └── ComprehensiveGameWinnerModel.py  # XGBoost classifier training
│
├── data_pipeline/                 # Data Processing
│   ├── comprehensive_feature_engineering.py  # Create comprehensive features
│   ├── build_datasets.py         # Build structured datasets from raw data
│   ├── validate_csvs.py          # Validate data integrity
│   └── analyze_generated_datasets.py  # Dataset quality analysis
│
├── data/                          # All Data Files
│   ├── raw/                      # Raw CSV files from data sources
│   │   ├── Games.csv
│   │   ├── TeamStatistics.csv
│   │   ├── PlayerStatistics.csv
│   │   └── ... (other raw files)
│   │
│   ├── processed/                # Structured datasets
│   │   ├── game_level_features.csv
│   │   ├── team_level_features.csv
│   │   ├── player_game_features.csv
│   │   └── player_season_features.csv
│   │
│   └── engineered_features.csv   # Final features for model training
│
├── saved_models/                  # Trained Model Artifacts
│   ├── model.pkl                 # Trained XGBoost model
│   ├── scaler.pkl                # Feature scaler
│   └── feature_columns.pkl       # Feature column names
│
├── reports/                      # Analysis and Reports
│   ├── dataset_quality_report.json  # Dataset quality analysis
│   ├── feature_correlations.csv    # Feature correlation analysis
│   ├── feature_importance.csv      # Feature importance rankings
│   ├── validation_results.csv      # Model validation results
│   └── model_analysis.png         # Model performance visualizations
│
└── config/                        # Configuration
    ├── requirements.txt           # Python dependencies
    ├── schema_config.json         # Dataset building configuration
    └── data_schema.json           # Data schema definitions
```

### Back-End Purpose

- **API Layer**: Serves predictions via REST API
- **Model Training**: XGBoost classifier with feature engineering
- **Data Pipeline**: Processes raw data into structured features
- **Data Storage**: Organized by type (raw, processed, engineered)

## 🎨 Front-End Structure

```
Front-End/
├── src/                           # React Source Code
│   ├── App.js                    # Main application component
│   ├── App.css                   # Application styles
│   ├── index.js                  # React entry point
│   ├── index.css                 # Global styles
│   ├── components/               # React Components
│   │   └── TeamPicker.js         # Team selection component
│   └── data/                     # Static Data Files
│       └── team_info.json        # Team data and logos
│
├── public/                        # Static Assets
│   ├── index.html                # HTML template
│   ├── assets/                   # Images and logos
│   │   ├── logo-nba.svg
│   │   └── team_logos/           # Team logo SVGs
│   └── manifest.json             # PWA manifest
│
├── package.json                   # Node.js dependencies
├── package-lock.json             # Locked dependency versions
└── README.md                     # Frontend documentation
```

### Front-End Purpose

- **User Interface**: React-based web application
- **Team Selection**: Interactive team picker with logos
- **Visualization**: Win probability display with sliders
- **API Integration**: Communicates with Flask backend

## 📜 Scripts Directory

```
scripts/
├── install_dependencies.bat          # Install Python dependencies
├── install_frontend_dependencies.bat # Install Node.js dependencies
├── install_nodejs.bat               # Install Node.js (Windows)
├── install_nodejs.ps1                # Install Node.js (PowerShell)
├── train_model.bat                   # Train the ML model
├── start_backend.bat                 # Start Flask API server
├── start_frontend.bat               # Start React development server
├── fix_npm_errors.bat               # Fix npm installation issues
└── refresh_path.bat                  # Refresh PATH environment variable
```

### Scripts Purpose

- **Automation**: One-click setup and execution
- **Cross-platform**: Windows batch files for easy use
- **Error Handling**: Includes troubleshooting steps

## 📚 Documentation Directory

```
docs/
├── PROJECT_STRUCTURE.md          # This file
├── INSTALL_NODEJS.md            # Node.js installation guide
├── QUICK_INSTALL_NODEJS.md      # Quick Node.js setup
├── QUICK_FIX_NODEJS.md          # Node.js troubleshooting
├── PYCHARM_SETUP.md             # PyCharm IDE configuration
├── FUTURE_IMPROVEMENTS.md       # Advanced feature ideas
├── COMPREHENSIVE_MODEL_APPROACH.md  # Comprehensive model documentation
├── NEXT_STEPS_AFTER_TRAINING.md # Post-training guide
└── QUICK_START.md               # Quick start reference
```

### Documentation Purpose

- **Setup Guides**: Installation and configuration instructions
- **Architecture**: Project structure and organization
- **Troubleshooting**: Common issues and solutions
- **Future Plans**: Enhancement ideas and roadmap

## 🔄 Data Flow

```
Raw Data (data/raw/)
    ↓
build_datasets.py
    ↓
Processed Data (data/processed/)
    ├── game_level_features.csv
    ├── team_level_features.csv
    ├── player_game_features.csv
    └── player_season_features.csv
    ↓
comprehensive_feature_engineering.py
    ↓
Engineered Features (data/engineered_features.csv)
    ↓
ComprehensiveGameWinnerModel.py
    ↓
Trained Model (saved_models/)
    ├── model.pkl
    ├── scaler.pkl
    └── feature_columns.pkl
    ↓
API Server (api/app.py)
    ↓
Frontend (Front-End/src/)
```

## 📦 Key Files

### Configuration Files
- `Back-End/config/requirements.txt` - Python dependencies
- `Back-End/config/schema_config.json` - Dataset configuration
- `Front-End/package.json` - Node.js dependencies
- `.gitignore` - Git ignore patterns

### Entry Points
- `Back-End/api/app.py` - Flask API server
- `Front-End/src/index.js` - React application entry
- `scripts/start_backend.bat` - Backend launcher
- `scripts/start_frontend.bat` - Frontend launcher

### Documentation Entry Points
- `README.md` - Main project overview
- `START_HERE.md` - Quick start guide
- `docs/PROJECT_STRUCTURE.md` - This file

## 🎯 Best Practices

1. **Data Organization**: Keep raw, processed, and engineered data separate
2. **Script Organization**: All utility scripts in `scripts/` folder
3. **Documentation**: All docs in `docs/` folder for easy access
4. **Clean Root**: Only essential files at project root
5. **Modular Structure**: Clear separation between backend, frontend, and utilities

## 🔍 Finding Files

- **Backend Code**: `Back-End/`
- **Frontend Code**: `Front-End/src/`
- **Scripts**: `scripts/`
- **Documentation**: `docs/`
- **Data Files**: `Back-End/data/`
- **Models**: `Back-End/saved_models/`

