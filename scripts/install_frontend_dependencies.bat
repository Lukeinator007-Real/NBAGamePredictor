@echo off
REM Resolve paths from this script, not the caller cwd, so a double-click works.
cd /d "%~dp0\.."
echo Installing Frontend Dependencies for NBA Game Predictor...
echo.

REM Try to refresh environment if Chocolatey is available
where choco >nul 2>&1
if %errorlevel% equ 0 (
    echo Refreshing environment variables (Chocolatey detected)...
    call refreshenv >nul 2>&1
)

echo Checking for Node.js and npm...
where node >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: Node.js is not installed or not in PATH.
    echo.
    echo If you just installed Node.js, try:
    echo   1. Close and reopen this terminal
    echo   2. Or run: refreshenv
    echo   3. Then run this script again
    echo.
    echo Or install Node.js from https://nodejs.org/
    echo See docs\INSTALL_NODEJS.md for detailed instructions.
    echo.
    pause
    exit /b 1
)

where npm >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: npm is not found.
    echo.
    echo If you just installed Node.js, try:
    echo   1. Close and reopen this terminal
    echo   2. Or run: refreshenv
    echo   3. Then run this script again
    echo.
    pause
    exit /b 1
)

echo Node.js and npm found!
echo.
cd Front-End
echo Installing dependencies...
echo This may take a few minutes on first run...
echo.
call npm install

if %errorlevel% neq 0 (
    echo.
    echo ERROR: Failed to install dependencies.
    pause
    exit /b 1
)

echo.
echo Installation complete!
echo You can now run start_frontend.bat to start the React app.
pause

