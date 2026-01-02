@echo off
echo Training NBA Game Predictor Model...
cd Back-End
echo.
echo Step 1: Running feature engineering (if needed)...
py feature_engineering.py
echo.
echo Step 2: Training XGBoost model...
py XGBoostModel.py
echo.
echo Model training complete!
pause

