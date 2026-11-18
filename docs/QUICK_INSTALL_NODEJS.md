> **HISTORICAL RECORD. Superseded by [INSTALL_NODEJS.md](INSTALL_NODEJS.md), which is now the
> only Node page in this folder. Kept as a record of what was here before the September 2026
> rebuild.**
>
> Why it was retired rather than updated: it is a second copy of one five-line task, and the
> copies had already drifted apart. It tells the reader to double-click `install_nodejs.bat`
> and `start_frontend.bat` at the repository root, where they have not been since the batch
> files moved to `scripts\`, and the rest of it is the download page at nodejs.org in other
> words.

# Quick Node.js Installation Guide

## Option 1: Automatic Installation (Easiest)

1. **Double-click `install_nodejs.bat`**
2. Choose option 1 (Automatic Installation)
3. Follow the prompts
4. **Restart your terminal/IDE** after installation

## Option 2: Manual Installation

1. **Go to:** https://nodejs.org/
2. **Download:** Click the LTS (Long Term Support) version button
3. **Install:** Run the downloaded `.msi` file
4. **Important:** During installation, make sure "Add to PATH" is checked!
5. **Restart** your terminal/IDE

## Verify Installation

After restarting, open a new terminal and run:
```bash
node --version
npm --version
```

You should see version numbers (like v20.x.x and 10.x.x).

## After Installation

Once Node.js is installed:

1. **Install frontend dependencies:**
   - Double-click `install_frontend_dependencies.bat`
   - Or run: `cd Front-End` then `npm install`

2. **Start the frontend:**
   - Double-click `start_frontend.bat`
   - Or run: `cd Front-End` then `npm start`

## Troubleshooting

- **"node is not recognized"**: Restart your terminal/IDE
- **Still not working**: Check if Node.js is in PATH:
  - Windows: Settings → System → About → Advanced system settings → Environment Variables
  - Look for Node.js path in System Variables → Path


