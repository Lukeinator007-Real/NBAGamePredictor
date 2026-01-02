import pandas as pd

required_feature_cols = [
    "gameId", "teamId", "teamScore", "fieldGoalsPercentage",
    "threePointersPercentage", "freeThrowsPercentage",
    "reboundsTotal", "assists", "turnovers", "steals",
    "blocks", "plusMinusPoints", "gameDate"
]

import os

# Paths relative to Back-End directory
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")

files = {
    "engineered_features.csv": (required_feature_cols, os.path.join(DATA_DIR, "engineered_features.csv")),
    # New processed files
    "game_level_features.csv": (["gameId", "gameDateTimeEst", "teamId", "opponentTeamId", "win"], 
                                 os.path.join(DATA_DIR, "processed", "game_level_features.csv")),
    "team_level_features.csv": (["season", "abbreviation"], 
                                 os.path.join(DATA_DIR, "processed", "team_level_features.csv")),
}

for file, (required, file_path) in files.items():
    print(f"\nChecking {file}...")
    if not os.path.exists(file_path):
        print(f"❌ File not found: {file_path}")
        continue
    df = pd.read_csv(file_path, low_memory=False)

    # check missing columns
    missing = [col for col in required if col not in df.columns]
    if missing:
        print("❌ Missing columns:", missing)
    else:
        print("✅ All required columns present.")

    # check missing data
    nulls = df.isnull().sum()
    print("Null counts:")
    print(nulls[nulls > 0])
