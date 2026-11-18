@echo off
REM Create Back-End\.venv if needed and install the Python dependencies into it.
REM Works when double-clicked from Explorer as well as from a shell.
REM
REM There is deliberately NO fallback that installs unpinned package names. The
REM old version fell back to "pip install flask flask-cors pandas numpy
REM scikit-learn pytest" when it could not find the requirements file, which
REM would silently resolve to whatever was newest that day and defeat the point
REM of pinning. If the requirements file is missing, something is wrong with the
REM checkout and the right answer is to stop and say so.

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

if not exist "config\requirements.txt" (
    echo.
    echo ERROR: config\requirements.txt is missing.
    echo.
    echo This script will not guess at package versions. The pinned files are
    echo part of the repository, so a missing one means an incomplete checkout.
    echo Restore it with:  git checkout -- Back-End/config/requirements.txt
    pause
    exit /b 1
)

"%PY%" -m pip install --upgrade pip

echo.
echo Which set do you need?
echo   1. Serving only    ^(run the API: Flask, pandas, numpy, scikit-learn, waitress^)
echo   2. Full            ^(also rebuild features and retrain: adds xgboost, matplotlib, seaborn^)
echo   3. Full plus tests ^(adds pytest; this is what CI installs^)
echo.
set "CHOICE="
set /p "CHOICE=Enter 1, 2 or 3 (default 3): "
if "%CHOICE%"=="" set "CHOICE=3"

if "%CHOICE%"=="1" (
    echo.
    echo Installing pinned serving dependencies ...
    "%PY%" -m pip install -r config\requirements.txt
) else if "%CHOICE%"=="2" (
    echo.
    echo Installing pinned training dependencies ...
    "%PY%" -m pip install -r config\requirements-train.txt
) else (
    echo.
    echo Installing pinned training and test dependencies ...
    "%PY%" -m pip install -r config\requirements-train.txt -r config\requirements-dev.txt
)

if %errorlevel% neq 0 (
    echo.
    echo ERROR: Could not install dependencies.
    echo.
    echo Install manually with one of:
    echo   Back-End\.venv\Scripts\python.exe -m pip install -r Back-End\config\requirements.txt
    echo   Back-End\.venv\Scripts\python.exe -m pip install -r Back-End\config\requirements-train.txt
    pause
    exit /b 1
)

echo.
echo Installation complete. Start the API with scripts\start_backend.bat
pause
