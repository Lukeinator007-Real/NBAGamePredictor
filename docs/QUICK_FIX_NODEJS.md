> **HISTORICAL RECORD. Superseded by [INSTALL_NODEJS.md](INSTALL_NODEJS.md), which carries
> the troubleshooting that is still true. Kept as a record of what was here before the
> September 2026 rebuild.**
>
> Why it was retired rather than updated: all of it is about one problem, a terminal that
> predates the install and so has a stale `PATH`, and that is two lines in the page above. The
> version numbers quoted below, Node v24.12.0 and npm 11.6.2, are whatever was on one machine
> on one day and were never a requirement. It also describes `start_frontend.bat` and
> `install_frontend_dependencies.bat` as living at the repository root; they are in `scripts\`.

# Quick Fix: Node.js Installed but Not Recognized

## If you installed Node.js via Chocolatey:

**The installation message says:**
> "Environment Vars (like PATH) have changed. Close/reopen your shell to see the changes (or in powershell/cmd.exe just type `refreshenv`)."

### Solution 1: Use refreshenv (Easiest)
```powershell
refreshenv
node --version
npm --version
```

### Solution 2: Close and Reopen Terminal
1. Close your current terminal/IDE completely
2. Open a new terminal/IDE
3. Node.js should now be available

### Solution 3: Use the Updated Scripts
The batch files (`start_frontend.bat` and `install_frontend_dependencies.bat`) now automatically run `refreshenv` if Chocolatey is detected.

## Verify Installation

After refreshing, test:
```bash
node --version   # Should show v24.12.0
npm --version    # Should show 11.6.2
```

## Next Steps

Once Node.js is working:

1. **Install frontend dependencies:**
   ```bash
   cd Front-End
   npm install
   ```

2. **Start the frontend:**
   ```bash
   npm start
   ```

Or just double-click `start_frontend.bat` - it will handle everything automatically!

