@echo off
REM Resolve paths from this script, not the caller cwd, so a double-click works.
cd /d "%~dp0\.."
echo Fixing npm installation errors...
echo.

REM Try to refresh environment if Chocolatey is available
where choco >nul 2>&1
if %errorlevel% equ 0 (
    echo Refreshing environment variables...
    call refreshenv >nul 2>&1
)

cd Front-End

echo.
echo Step 1: Cleaning npm cache...
call npm cache clean --force

echo.
echo Step 2: Removing node_modules...
REM package-lock.json is deliberately left alone: deleting it unpins every
REM transitive dependency, which is a bigger change than fixing an install.
REM If npm still fails after this, delete it by hand and rerun.
if exist "node_modules" (
    echo Removing node_modules folder (this may take a moment)...
    rmdir /s /q "node_modules"
    echo Removed node_modules folder
)

echo.
echo Step 3: Reinstalling dependencies...
call npm install

if %errorlevel% equ 0 (
    echo.
    echo SUCCESS! Dependencies installed successfully.
    echo.
    echo You can now run: npm start
    echo Or use: start_frontend.bat
) else (
    echo.
    echo ERROR: Installation failed.
    echo Please check the error messages above.
)

pause

