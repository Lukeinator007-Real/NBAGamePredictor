# Installing Node.js and npm

Node.js is required to run the frontend React application. Follow these steps:

## Option 1: Install Node.js (Recommended)

1. **Download Node.js:**
   - Go to https://nodejs.org/
   - Download the **LTS (Long Term Support)** version for Windows
   - Choose the Windows Installer (.msi) for your system (64-bit recommended)

2. **Install Node.js:**
   - Run the downloaded installer
   - Follow the installation wizard (use default settings)
   - Make sure to check "Add to PATH" during installation

3. **Verify Installation:**
   - Open a **new** PowerShell/Command Prompt window
   - Run: `node --version` (should show version like v20.x.x)
   - Run: `npm --version` (should show version like 10.x.x)

4. **Restart your terminal/IDE** after installation

## Option 2: Use nvm-windows (Node Version Manager)

If you want to manage multiple Node.js versions:

1. Download nvm-windows from: https://github.com/coreybutler/nvm-windows/releases
2. Install nvm-windows
3. Open a new terminal and run:
   ```bash
   nvm install lts
   nvm use lts
   ```

## After Installation

Once Node.js is installed, you can:

1. **Install frontend dependencies:**
   ```bash
   cd Front-End/main
   npm install
   ```

2. **Start the frontend:**
   ```bash
   npm start
   ```

The React app will open automatically at `http://localhost:3000`

## Troubleshooting

- **"npm is not recognized"**: Restart your terminal/IDE after installing Node.js
- **Permission errors**: Run terminal as Administrator if needed
- **Port 3000 already in use**: Close other applications using port 3000, or React will ask to use a different port

