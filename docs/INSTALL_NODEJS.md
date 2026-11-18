# Installing Node.js, for the front end

The front end is a React app and needs Node.js and npm. The backend does not: it runs on the
Python virtual environment described in [../START_HERE.md](../START_HERE.md) and has no Node
dependency at all. If you only want to retrain the model or run the tests, you can skip this
page entirely.

This is the only Node page in this folder. `QUICK_INSTALL_NODEJS.md` and
`QUICK_FIX_NODEJS.md` covered the same ground before the September 2026 rebuild and are kept
only as a record.

## What version

Any current Node LTS. The build runs on `react-scripts@5.0.1`, which needs Node 14 or newer,
and the app has been built and tested on Node 20 and Node 24. Install the LTS build unless you
have a reason not to.

## Installing it

Download the Windows installer from <https://nodejs.org/> and take the defaults. The installer
adds Node to `PATH` for you. Then **open a new terminal**: an existing one keeps the `PATH` it
started with, which is the whole of the "npm is not recognized" problem.

Check it took:

```powershell
node --version
npm --version
```

If you want several Node versions side by side, nvm-windows
(<https://github.com/coreybutler/nvm-windows/releases>) does that, and `nvm install lts` then
`nvm use lts` is the whole of it.

## Then the front end

From the repository root:

```powershell
cd Front-End; npm install
npm start
```

That serves the app on <http://localhost:3000> and opens a browser at it. The backend has to be
running too, on port 5000, or every prediction fails with a message saying so. See
[../START_HERE.md](../START_HERE.md) for both halves.

The batch files under `scripts\` do the same thing by double-click:
`scripts\install_frontend_dependencies.bat` and `scripts\start_frontend.bat`. They have to be
run from that folder, not from the repository root.

## When it does not work

- **"node is not recognized" or "npm is not recognized" right after installing.** The terminal
  you are in predates the install. Close it and open a new one. In a terminal where Chocolatey
  is set up, `refreshenv` does the same job without closing anything.
- **Port 3000 is already in use.** Something else is on it, often an earlier `npm start` that
  did not exit. Close it, or answer yes when React offers another port. The backend's CORS
  allowlist only names ports 3000 and 5000, so a front end on another port is refused by the
  API until you set `NBA_API_CORS_ORIGINS` for it.
- **`npm install` fails part way through.** Delete `Front-End\node_modules` and run it again.
  Do not delete `package-lock.json`: it is what pins the dependency tree, and
  `scripts\fix_npm_errors.bat` deletes it, which is why that script is not recommended here.
- **Permission errors.** An ordinary user account is enough for everything above. If a step
  insists on administrator rights, something is installing outside the project; check what it
  is before agreeing.
