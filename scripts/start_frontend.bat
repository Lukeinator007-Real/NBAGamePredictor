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

REM SAY SO WHEN PORT 3000 IS TAKEN, instead of printing a URL that is wrong.
REM
REM react-scripts assumes port 3000, and when something else holds 3000 it
REM moves to the next free port without being asked. That used to break the app
REM outright: the API allowed localhost:3000 and localhost:5000 by name, so
REM every request from the moved page was blocked by the browser and the whole
REM thing looked like a backend that was not running. It happened for real on
REM this laptop, twice in one day, and both times the first guess was wrong.
REM
REM The API calls are relative now and the dev server proxies them, server
REM side, so a moved port no longer breaks anything. What it still does is make
REM every URL printed below wrong, which is its own small waste of somebody's
REM afternoon. So this says what it found and lets the reader choose.
netstat -ano | findstr /R /C:"LISTENING" | findstr /C:":3000 " >nul 2>&1
if %errorlevel% equ 0 (
    echo.
    echo NOTE: something is already listening on port 3000.
    echo.
    echo react-scripts will offer to start on a different port. The app will
    echo still work there, because its API calls are relative and the dev server
    echo proxies them to localhost:5000 from its own process, so the browser
    echo never makes a cross-origin request and there is no CORS to get wrong.
    echo The only thing that will be wrong is the address printed below.
    echo.
    echo Find what holds the port:
    echo   netstat -ano ^| findstr :3000
    echo   tasklist /fi "pid eq THE_PID_FROM_ABOVE"
    echo.
    echo Or choose the port yourself:  set PORT=3001
    echo.
    echo A built bundle served by Flask itself has one origin and no dev server
    echo at all: see docs\DEPLOYMENT.md.
    echo.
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

