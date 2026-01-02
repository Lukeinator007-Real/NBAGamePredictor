@echo off
echo Refreshing PATH environment variable...
echo.

REM Refresh PATH from registry
for /f "tokens=2*" %%A in ('reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment" /v PATH') do set "SYSTEM_PATH=%%B"
for /f "tokens=2*" %%A in ('reg query "HKCU\Environment" /v PATH 2^>nul') do set "USER_PATH=%%B"

set "PATH=%SYSTEM_PATH%;%USER_PATH%"

echo Updated PATH. Testing Node.js...
where node >nul 2>&1
if %errorlevel% equ 0 (
    echo SUCCESS: Node.js is now available!
    node --version
    npm --version
    echo.
    echo You can now run start_frontend.bat
) else (
    echo Node.js still not found in PATH.
    echo.
    echo Please:
    echo 1. Close this terminal completely
    echo 2. Open a NEW terminal/command prompt
    echo 3. Try again
    echo.
    echo Or manually add Node.js to PATH:
    echo - Right-click "This PC" - Properties
    echo - Advanced system settings
    echo - Environment Variables
    echo - Edit PATH and add: C:\Program Files\nodejs
)

pause

