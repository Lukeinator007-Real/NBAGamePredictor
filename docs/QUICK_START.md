# Quick Start Guide - Reorganized Back-End

## New Structure Overview

```
Back-End/
├── api/              → Flask API server
├── models/           → Model training scripts  
├── saved_models/     → Trained model files
├── data_pipeline/    → Data processing scripts
├── data/             → All data files
└── config/           → Configuration files
```

## Quick Commands

### Install Dependencies
```bash
cd Back-End\config
py -m pip install -r requirements.txt
```

### Train Model
```bash
cd Back-End\models
py XGBoostModel.py
```

### Run API Server
```bash
cd Back-End\api
py app.py
```

### Feature Engineering
```bash
cd Back-End\data_pipeline
py feature_engineering.py
```

### Build Datasets (Advanced)
```bash
cd Back-End\data_pipeline
py build_datasets.py --merge
```

## Or Use Batch Files

From project root:
- `train_model.bat` - Trains the model
- `start_backend.bat` - Starts the API server
- `install_dependencies.bat` - Installs Python packages

All batch files handle directory navigation automatically!

