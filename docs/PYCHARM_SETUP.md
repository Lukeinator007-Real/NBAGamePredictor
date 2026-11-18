# PyCharm Setup Guide

Current as of 2026-11-18. The project's interpreter is the virtual environment at
`Back-End\.venv`, which is what `START_HERE.md` and the batch launchers use.

## Fix "Import flask could not be resolved" Error

This error occurs because PyCharm is using a different Python interpreter than where Flask is installed.

### Solution 1: Use the Project Virtual Environment (Recommended)

1. **Open PyCharm Settings:**
   - File, then Settings (or Ctrl+Alt+S)

2. **Set Python Interpreter:**
   - Go to: Project, then Python Interpreter
   - Gear icon, then Add Interpreter, then Add Local Interpreter
   - Select "Existing" and choose: `Back-End\.venv\Scripts\python.exe`
   - Click OK

This is the interpreter the app actually runs under, so what PyCharm resolves matches what
the server imports.

If `Back-End\.venv` does not exist yet, create it first:

```bash
cd Back-End
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r config\requirements.txt
```

### Solution 2: Configure PyCharm to Use System Python

1. **Open PyCharm Settings:**
   - File → Settings (or Ctrl+Alt+S)
   - Or PyCharm → Preferences on Mac

2. **Set Python Interpreter:**
   - Go to: Project → Python Interpreter
   - Click the gear icon ⚙️ → Add Interpreter → Add Local Interpreter
   - Select "System Interpreter"
   - Choose the interpreter that `py -0p` lists as the default. On this machine that is
     `C:\Users\luke\AppData\Local\Python\pythoncore-3.14-64\python.exe`, not the
     `AppData\Local\Programs\Python\Python313` path older versions of this guide named,
     which no longer exists.
   - Click OK

3. **Verify Flask is Available:**
   - Flask should appear in the interpreter's package list (3.1.3 in `Back-End\.venv`
     as of 2026-11-18)
   - The import error should disappear

Note that the global interpreter has no pytest, so the test suite will not run under it.
Prefer Solution 1.

### Quick Fix: Install the Dependencies in the Current Interpreter

1. Open PyCharm's terminal (View → Tool Windows → Terminal)
2. Run one of these, depending on what you are doing:
   ```bash
   pip install -r Back-End/config/requirements.txt                    # run the API
   pip install -r Back-End/config/requirements-train.txt              # also rebuild and retrain
   pip install -r Back-End/config/requirements-train.txt -r Back-End/config/requirements-dev.txt
   ```

Always install from a requirements file. Typing package names directly installs whatever is
newest that day, which is how this project ended up on pandas 3 and scikit-learn 1.9 without
anyone deciding to, and the model artifact is unpickled by scikit-learn, so the version matters.

The files are split by what actually imports what. Nothing under `Back-End\nba` or
`Back-End\api` imports xgboost, matplotlib or seaborn, so they live in `requirements-train.txt`
and a serving install skips roughly 200 MB.

### Verify Fix

After setting the interpreter:
- The red squiggly line under `import flask` should disappear
- You can run `app.py` directly from PyCharm

