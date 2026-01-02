@echo off
echo Fixing npm installation errors...
echo.

REM Try to refresh environment if Chocolatey is available
where choco >nul 2>&1
if %errorlevel% equ 0 (
    echo Refreshing environment variables...
    call refreshenv >nul 2>&1
)

cd Front-End\main

echo.
echo Step 1: Cleaning npm cache...
call npm cache clean --force

echo.
echo Step 2: Removing old files...
if exist "package-lock.json" (
    del /f /q "package-lock.json"
    echo Removed package-lock.json
)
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

