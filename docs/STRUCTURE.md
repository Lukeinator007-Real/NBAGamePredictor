# Back-End Directory Structure

This document explains the reorganized Back-End folder structure.

## Directory Organization

```
Back-End/
├── api/                    # API Server
│   └── app.py              # Flask API server with prediction endpoints
│
├── models/                 # Model Training Scripts
│   ├── XGBoostModel.py    # XGBoost model training and evaluation
│   └── Model.py            # Alternative LSTM model (legacy)
│
├── saved_models/          # Trained Model Files
│   ├── model.pkl          # Trained XGBoost model
│   ├── scaler.pkl         # Feature scaler
│   └── feature_columns.pkl # Feature column names
│
├── data_pipeline/         # Data Processing Scripts
│   ├── build_datasets.py           # Build structured datasets from raw data
│   ├── feature_engineering.py      # Create engineered features for training
│   ├── validate_csvs.py            # Validate data integrity
│   └── analyze_generated_datasets.py # Dataset quality analysis
│
├── data/                  # All Data Files
│   ├── raw/               # Raw CSV files (from Updates/data_raw)
│   │   ├── Games.csv
│   │   ├── TeamStatistics.csv
│   │   └── ... (other raw data files)
│   │
│   ├── processed/         # Processed datasets (from Updates/data_processed)
│   │   ├── game_level_features.csv
│   │   ├── player_game_features.csv
│   │   ├── player_season_features.csv
│   │   └── team_level_features.csv
│   │
│   ├── engineered_features.csv    # Final features for model training
│   └── preprocessed_h2h.csv       # Preprocessed head-to-head data
│
├── config/                # Configuration Files
│   ├── requirements.txt    # Python dependencies
│   └── schema_config.json # Dataset building configuration
│
├── README.md              # Main documentation
├── STRUCTURE.md           # This file
└── UPDATES_IMPLEMENTED.md # Implementation notes
```

## Purpose of Each Directory

### `api/`
Contains the Flask API server that serves predictions to the frontend.
- **app.py**: Main API server with `/api/predict` and `/api/health` endpoints

### `models/`
Contains scripts for training machine learning models.
- **XGBoostModel.py**: Trains XGBoost classifier, saves model to `saved_models/`
- **Model.py**: Alternative LSTM model (legacy/unused)

### `saved_models/`
Stores trained model artifacts (pickle files).
- Created automatically when training models
- Loaded by API server for predictions

### `data_pipeline/`
Contains all data processing and feature engineering scripts.
- **build_datasets.py**: Merges raw CSVs into structured datasets
- **feature_engineering.py**: Creates rolling stats and engineered features
- **validate_csvs.py**: Validates data integrity
- **analyze_generated_datasets.py**: Quality analysis and reporting

### `data/`
Central location for all data files.
- **raw/**: Original CSV files from data sources
- **processed/**: Structured datasets created by build_datasets.py
- **engineered_features.csv**: Final features used for training
- **preprocessed_h2h.csv**: Preprocessed game data with head-to-head stats

### `config/`
Configuration and dependency files.
- **requirements.txt**: Python package dependencies
- **schema_config.json**: Configuration for dataset building pipeline

## Running Scripts

All scripts use relative paths and can be run from the Back-End directory:

```bash
# Train model
cd Back-End
cd models
py XGBoostModel.py

# Run feature engineering
cd Back-End
cd data_pipeline
py feature_engineering.py

# Run API server
cd Back-End
cd api
py app.py

# Build datasets
cd Back-End
cd data_pipeline
py build_datasets.py --merge
```

Or use the batch files in the project root which handle the directory changes automatically.

## Path Resolution

All scripts use `os.path` to resolve paths relative to the Back-End directory, so they work regardless of where you run them from. The structure is self-contained and portable.

