@echo off
REM Start the Flask API from the project's virtual environment.
REM Works when double-clicked from Explorer as well as from a shell.

cd /d "%~dp0\..\Back-End"

echo Starting NBA Game Predictor Backend...
echo.

set "PY=.venv\Scripts\python.exe"

if not exist "%PY%" (
    echo ERROR: %CD%\%PY% not found.
    echo.
    echo Create the virtual environment first:
    echo   cd Back-End
    echo   py -m venv .venv
    echo   .venv\Scripts\python.exe -m pip install -r config\requirements.txt
    echo.
    echo Or run scripts\install_dependencies.bat from the repo root.
    echo.
    pause
    exit /b 1
)

if not exist "artifacts\CURRENT" (
    echo ERROR: Back-End\artifacts\CURRENT not found, so there is no model to serve.
    echo.
    echo The artifact .pkl files are gitignored, so a fresh clone has none. Either copy
    echo an artifacts\^<build_id^>\ directory across from a machine that has one, or
    echo retrain with:
    echo   .venv\Scripts\python.exe -m nba.train.run_training
    echo.
    pause
    exit /b 1
)

"%PY%" api\app.py
pause
