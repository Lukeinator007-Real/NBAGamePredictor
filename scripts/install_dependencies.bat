@echo off
REM Create Back-End\.venv if needed and install the Python dependencies into it.
REM Works when double-clicked from Explorer as well as from a shell.

cd /d "%~dp0\..\Back-End"

echo Installing Python dependencies for NBA Game Predictor...
echo.

set "PY=.venv\Scripts\python.exe"

if not exist "%PY%" (
    echo Creating virtual environment at Back-End\.venv ...
    py -m venv .venv
    if not exist "%PY%" (
        echo.
        echo ERROR: could not create Back-End\.venv.
        echo Check that the 'py' launcher is on PATH ^(try: py -0p^).
        pause
        exit /b 1
    )
)

"%PY%" -m pip install --upgrade pip

if exist "config\requirements.txt" (
    echo.
    echo Installing from config\requirements.txt ...
    echo NOTE: that file is the pre-rebuild list and also pulls in xgboost, matplotlib
    echo and seaborn, which the maintained code does not import.
    "%PY%" -m pip install -r config\requirements.txt
) else (
    echo.
    echo config\requirements.txt not found, installing what the code needs directly...
    "%PY%" -m pip install flask flask-cors pandas numpy scikit-learn pytest
)

if %errorlevel% neq 0 (
    echo.
    echo ERROR: Could not install dependencies.
    echo Install manually with:
    echo   Back-End\.venv\Scripts\python.exe -m pip install flask flask-cors pandas numpy scikit-learn pytest
    pause
    exit /b 1
)

echo.
echo Installation complete. Start the API with scripts\start_backend.bat
pause
