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
    echo This should not happen in a complete checkout. The serving bundle IS tracked in
    echo git: artifacts\CURRENT, and the build directory it names, hold model.json and
    echo team_state.json as checksummed text. No .pkl file is tracked and none is needed.
    echo A fresh clone has a working bundle, so retraining is NOT the fix here.
    echo.
    echo The likely cause is a partial or damaged checkout. Restore the tracked files:
    echo   git checkout -- Back-End/artifacts
    echo.
    echo Then verify the bundle without starting the API:
    echo   .venv\Scripts\python.exe -m nba.bundle_format check
    echo.
    echo See README.md, "Running it", which says the same thing at more length.
    pause
    exit /b 1
)

"%PY%" api\app.py
pause
