# PowerShell script to download and install Node.js
# Run this script as Administrator for best results

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Node.js Installation Script" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Check if running as Administrator
$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

if (-not $isAdmin) {
    Write-Host "WARNING: Not running as Administrator." -ForegroundColor Yellow
    Write-Host "Some features may require admin privileges." -ForegroundColor Yellow
    Write-Host ""
}

# Node.js LTS version download URL (Windows 64-bit MSI installer)
$nodejsUrl = "https://nodejs.org/dist/v20.18.0/node-v20.18.0-x64.msi"
$installerPath = "$env:TEMP\nodejs-installer.msi"

Write-Host "Step 1: Downloading Node.js LTS installer..." -ForegroundColor Green
Write-Host "URL: $nodejsUrl" -ForegroundColor Gray
Write-Host ""

try {
    # Download Node.js installer
    Invoke-WebRequest -Uri $nodejsUrl -OutFile $installerPath -UseBasicParsing
    Write-Host "Download complete!" -ForegroundColor Green
    Write-Host ""
    
    Write-Host "Step 2: Starting Node.js installer..." -ForegroundColor Green
    Write-Host "Please follow the installation wizard:" -ForegroundColor Yellow
    Write-Host "  1. Click 'Next' through the setup" -ForegroundColor Yellow
    Write-Host "  2. Accept the license agreement" -ForegroundColor Yellow
    Write-Host "  3. IMPORTANT: Make sure 'Add to PATH' is checked!" -ForegroundColor Red
    Write-Host "  4. Click 'Install' and wait for completion" -ForegroundColor Yellow
    Write-Host ""
    
    # Run the installer
    Start-Process msiexec.exe -ArgumentList "/i `"$installerPath`" /quiet /norestart" -Wait
    
    Write-Host ""
    Write-Host "Step 3: Installation complete!" -ForegroundColor Green
    Write-Host ""
    Write-Host "IMPORTANT: You must restart your terminal/IDE for changes to take effect!" -ForegroundColor Red
    Write-Host ""
    Write-Host "After restarting, verify installation with:" -ForegroundColor Cyan
    Write-Host "  node --version" -ForegroundColor White
    Write-Host "  npm --version" -ForegroundColor White
    Write-Host ""
    
    # Clean up installer
    Remove-Item $installerPath -ErrorAction SilentlyContinue
    
} catch {
    Write-Host ""
    Write-Host "ERROR: Failed to download or install Node.js" -ForegroundColor Red
    Write-Host "Error: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host ""
    Write-Host "Manual installation:" -ForegroundColor Yellow
    Write-Host "1. Go to https://nodejs.org/" -ForegroundColor White
    Write-Host "2. Download the LTS version for Windows" -ForegroundColor White
    Write-Host "3. Run the installer and make sure 'Add to PATH' is checked" -ForegroundColor White
    Write-Host ""
}

Write-Host "Press any key to exit..."
$null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")


