@echo off
echo Training NBA Game Predictor Model...
cd Back-End
echo.
echo Step 1: Running feature engineering (if needed)...
cd data_pipeline
py feature_engineering.py
cd ..
echo.
echo Step 2: Training XGBoost model...
cd models
py XGBoostModel.py
cd ..
echo.
echo Model training complete!
pause

