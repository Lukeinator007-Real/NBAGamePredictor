# PyCharm Setup Guide

## Fix "Import flask could not be resolved" Error

This error occurs because PyCharm is using a different Python interpreter than where Flask is installed.

### Solution 1: Configure PyCharm to Use System Python (Recommended)

1. **Open PyCharm Settings:**
   - File → Settings (or Ctrl+Alt+S)
   - Or PyCharm → Preferences on Mac

2. **Set Python Interpreter:**
   - Go to: Project → Python Interpreter
   - Click the gear icon ⚙️ → Add Interpreter → Add Local Interpreter
   - Select "System Interpreter"
   - Choose: `C:\Users\luke\AppData\Local\Programs\Python\Python313\python.exe`
   - Click OK

3. **Verify Flask is Available:**
   - In the interpreter dropdown, you should see Flask 3.1.2 listed
   - The import error should disappear

### Solution 2: Use Virtual Environment (Alternative)

If you prefer using a virtual environment:

1. **Create Virtual Environment:**
   ```bash
   cd Back-End
   py -m venv venv
   ```

2. **Activate and Install:**
   ```bash
   venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. **Set in PyCharm:**
   - File → Settings → Project → Python Interpreter
   - Select the `venv` interpreter from `Back-End\venv`

### Quick Fix: Install Flask in Current Interpreter

If PyCharm is using a virtual environment:

1. Open PyCharm's terminal (View → Tool Windows → Terminal)
2. Run:
   ```bash
   pip install flask flask-cors pandas numpy scikit-learn xgboost matplotlib
   ```

### Verify Fix

After setting the interpreter:
- The red squiggly line under `import flask` should disappear
- You can run `app.py` directly from PyCharm

