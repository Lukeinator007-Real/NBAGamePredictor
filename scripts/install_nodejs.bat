@echo off
echo ========================================
echo Node.js Installation Helper
echo ========================================
echo.
echo This script will help you install Node.js
echo.
echo Option 1: Automatic Installation (Recommended)
echo   - Downloads and installs Node.js automatically
echo   - Requires PowerShell
echo.
echo Option 2: Manual Installation
echo   - Opens Node.js download page in your browser
echo   - You install it manually
echo.
echo.
set /p choice="Choose option (1 or 2): "

if "%choice%"=="1" (
    echo.
    echo Starting automatic installation...
    echo.
    powershell -ExecutionPolicy Bypass -File "%~dp0install_nodejs.ps1"
) else if "%choice%"=="2" (
    echo.
    echo Opening Node.js download page...
    start https://nodejs.org/
    echo.
    echo Please:
    echo 1. Download the LTS version for Windows
    echo 2. Run the installer
    echo 3. Make sure "Add to PATH" is checked during installation
    echo 4. Restart your terminal/IDE after installation
    echo.
) else (
    echo Invalid choice. Exiting.
    pause
    exit /b 1
)

pause


