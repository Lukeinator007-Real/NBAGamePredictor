@echo off
echo Installing Python dependencies for NBA Game Predictor...
echo.
cd Back-End
echo Installing packages compatible with Python 3.13...
py -m pip install flask flask-cors pandas numpy scikit-learn xgboost matplotlib
if %errorlevel% neq 0 (
    echo.
    echo Trying alternative: python -m pip install flask flask-cors pandas numpy scikit-learn xgboost matplotlib
    python -m pip install flask flask-cors pandas numpy scikit-learn xgboost matplotlib
    if %errorlevel% neq 0 (
        echo.
        echo ERROR: Could not install dependencies.
        echo Please install manually using:
        echo   py -m pip install flask flask-cors pandas numpy scikit-learn xgboost
    )
)
echo.
echo Installation complete!
pause

