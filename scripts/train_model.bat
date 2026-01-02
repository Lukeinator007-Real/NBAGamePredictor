@echo off
echo ========================================
echo Training NBA Game Predictor Model
echo ========================================
echo.
echo This will:
echo   1. Run comprehensive feature engineering (uses ALL processed data)
echo   2. Analyze correlations with game winners
echo   3. Train model and validate against actual winners
echo.

cd /d "%~dp0\.."

echo Step 1: Running comprehensive feature engineering...
cd Back-End
py data_pipeline\comprehensive_feature_engineering.py
if errorlevel 1 (
    echo ERROR: Feature engineering failed!
    pause
    exit /b 1
)

echo.
echo Step 2: Training comprehensive game winner prediction model...
echo This will analyze correlations and validate predictions...
py models\ComprehensiveGameWinnerModel.py
if errorlevel 1 (
    echo ERROR: Model training failed!
    pause
    exit /b 1
)

echo.
echo ========================================
echo Model training complete!
echo Check saved_models folder for:
echo   - reports/feature_correlations.csv (top correlated features)
echo   - reports/feature_importance.csv (most important features)
echo   - reports/validation_results.csv (prediction validation)
echo   - reports/model_analysis.png (visualizations)
echo ========================================
pause

