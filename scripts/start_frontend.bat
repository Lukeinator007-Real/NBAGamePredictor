@echo off
REM Resolve paths from this script, not the caller cwd, so a double-click works.
cd /d "%~dp0\.."
echo Starting NBA Game Predictor Frontend...
echo.

REM Try to refresh environment if Chocolatey is available
where choco >nul 2>&1
if %errorlevel% equ 0 (
    echo Refreshing environment variables (Chocolatey detected)...
    call refreshenv >nul 2>&1
)

REM Try to find Node.js in common locations
set "NODE_PATH="
set "NPM_PATH="

REM Check PATH first
where node >nul 2>&1
if %errorlevel% equ 0 (
    set "NODE_PATH=node"
    where npm >nul 2>&1
    if %errorlevel% equ 0 (
        set "NPM_PATH=npm"
        goto :found
    )
)

REM Check Program Files
if exist "C:\Program Files\nodejs\node.exe" (
    set "NODE_PATH=C:\Program Files\nodejs\node.exe"
    set "NPM_PATH=C:\Program Files\nodejs\npm.cmd"
    goto :found
)

REM Check Program Files (x86)
if exist "%ProgramFiles(x86)%\nodejs\node.exe" (
    set "NODE_PATH=%ProgramFiles(x86)%\nodejs\node.exe"
    set "NPM_PATH=%ProgramFiles(x86)%\nodejs\npm.cmd"
    goto :found
)

REM Check AppData Local
if exist "%LOCALAPPDATA%\Programs\nodejs\node.exe" (
    set "NODE_PATH=%LOCALAPPDATA%\Programs\nodejs\node.exe"
    set "NPM_PATH=%LOCALAPPDATA%\Programs\nodejs\npm.cmd"
    goto :found
)

REM Not found
echo ERROR: Node.js is not on this terminal's PATH.
echo.
echo If you have just installed it, this terminal session will not see it yet.
echo If you have not installed it, see docs\INSTALL_NODEJS.md.
echo.
echo Either way: close this window, open a NEW terminal/command prompt, and
echo run this script again, or run:
echo   cd Front-End
echo   npm install
echo   npm start
echo.
pause
exit /b 1

:found
echo Node.js found! Using: %NODE_PATH%
echo.

echo Node.js and npm found!
echo.
cd Front-End

echo Checking if dependencies are installed...
if not exist "node_modules" (
    echo.
    echo Installing dependencies (this may take a few minutes)...
    if defined NPM_PATH (
        call "%NPM_PATH%" install
    ) else (
        call npm install
    )
    if %errorlevel% neq 0 (
        echo.
        echo ERROR: Failed to install dependencies.
        pause
        exit /b 1
    )
)

echo.
echo Starting React development server...
echo The app will open automatically in your browser at http://localhost:3000
echo.
if defined NPM_PATH (
    "%NPM_PATH%" start
) else (
    npm start
)
pause

