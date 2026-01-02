import pandas as pd
import json
import argparse
import os

# Paths relative to Back-End directory
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_PATH = os.path.join(BASE_DIR, "data", "raw")
OUT_PATH = os.path.join(BASE_DIR, "data", "processed")
CONFIG_PATH = os.path.join(BASE_DIR, "config", "schema_config.json")

# Ensure directories exist
os.makedirs(RAW_PATH, exist_ok=True)
os.makedirs(OUT_PATH, exist_ok=True)


# ============================================================
#  UTIL — LOAD ALL FILES
# ============================================================

def load_all_files():
    files = {}
    if not os.path.exists(RAW_PATH):
        print(f"[WARNING] Raw data directory not found: {RAW_PATH}")
        print(f"Please ensure raw CSV files are in: {RAW_PATH}")
        return files
    for fname in os.listdir(RAW_PATH):
        if fname.lower().endswith(".csv"):
            try:
                df = pd.read_csv(os.path.join(RAW_PATH, fname), low_memory=False)
                files[fname] = df
            except Exception as e:
                print(f"[ERROR] Could not load {fname}: {e}")
    return files


# ============================================================
#  UTIL — NORMALIZE TEAM NAMES
# ============================================================

def normalize_team_names(df, team_map, col_team=None):
    """
    Normalize string team name columns using canonical uppercase team names
    mapped to abbreviations (e.g. 'BOSTON CELTICS' -> 'BOS').

    Only used for string-based team columns like 'team', 'playerteamName', etc.
    """
    if col_team and col_team in df.columns:
        df[col_team] = df[col_team].astype(str).str.upper()
        df[col_team] = df[col_team].replace(team_map)
    return df


# ============================================================
#  UTIL — SANITIZE EXISTING _x / _y COLUMNS BEFORE MERGE
# ============================================================

def sanitize_suffix_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Rename any existing columns ending in _x or _y so they do not collide
    with pandas merge suffixes.
    """
    rename_map = {}
    for col in df.columns:
        if col.endswith("_x") or col.endswith("_y"):
            new_name = col + "_orig"
            i = 2
            while new_name in df.columns or new_name in rename_map.values():
                new_name = f"{col}_orig{i}"
                i += 1
            rename_map[col] = new_name

    if rename_map:
        df = df.rename(columns=rename_map)
    return df


# ============================================================
#  UTIL — RECONCILE _x / _y COLUMN PAIRS AFTER MERGE
# ============================================================

def reconcile_suffix_pairs(df: pd.DataFrame) -> pd.DataFrame:
    """
    After a merge with suffixes ('_x', '_y'), reconcile pairs:

      - If both <col>_x and <col>_y exist:
          * If identical → keep one as <col>.
          * Else → combine_first so NaNs get filled, preferring _x.

      - If only one exists → rename to base name if base not present,
        or combine_first into existing base column.

    This ensures:
      - No lingering *_x / *_y columns.
      - One clean column per feature.
    """
    cols = list(df.columns)
    base_names = set()

    for c in cols:
        if c.endswith("_x"):
            base_names.add(c[:-2])
        elif c.endswith("_y"):
            base_names.add(c[:-2])

    for base in base_names:
        cx = base + "_x"
        cy = base + "_y"
        has_x = cx in df.columns
        has_y = cy in df.columns
        has_base = base in df.columns

        s_final = None

        if has_x and has_y:
            s1 = df[cx]
            s2 = df[cy]

            # Align dtypes if needed
            if s1.dtype != s2.dtype:
                try:
                    s2 = s2.astype(s1.dtype)
                except Exception:
                    s1 = s1.astype("object")
                    s2 = s2.astype("object")

            if s1.equals(s2):
                s_final = s1
            else:
                s_final = s1.combine_first(s2)

            df.drop(columns=[cx, cy], inplace=True)

        elif has_x:
            s_final = df[cx]
            df.drop(columns=[cx], inplace=True)

        elif has_y:
            s_final = df[cy]
            df.drop(columns=[cy], inplace=True)

        if s_final is not None:
            if has_base:
                df[base] = df[base].combine_first(s_final)
            else:
                df[base] = s_final

    return df


# ============================================================
#  UTIL — SAFE MERGE WRAPPER
# ============================================================

def safe_merge(left: pd.DataFrame, right: pd.DataFrame, keys):
    """
    Future-proof merge that:
      - Ensures no existing *_x / *_y columns before merge.
      - Uses standard pandas suffixes (_x, _y).
      - Reconciles *_x / *_y pairs into single columns afterward.
    """
    if isinstance(keys, str):
        keys = [keys]

    left = sanitize_suffix_columns(left)
    right = sanitize_suffix_columns(right)

    merged = left.merge(right, on=keys, how="outer", suffixes=("_x", "_y"))
    merged = reconcile_suffix_pairs(merged)
    return merged


# ============================================================
#  UTIL — AGGREGATE PER PLAYER-SEASON
# ============================================================

def aggregate_player_season(df: pd.DataFrame, keys):
    """
    Collapse a player-season source to ONE row per (player_id, season).

    - Numeric columns → mean (you can later change to 'sum' or custom).
    - Non-numeric columns → first non-null entry.
    """
    if isinstance(keys, str):
        keys = [keys]

    df = df.drop_duplicates()

    if df.duplicated(subset=keys).sum() == 0:
        return df

    feature_cols = [c for c in df.columns if c not in keys]
    if not feature_cols:
        return df.drop_duplicates(subset=keys)

    numeric_cols = df[feature_cols].select_dtypes(include="number").columns.tolist()
    other_cols = [c for c in feature_cols if c not in numeric_cols]

    agg_dict = {}
    for c in numeric_cols:
        agg_dict[c] = "mean"
    for c in other_cols:
        agg_dict[c] = "first"

    grouped = df.groupby(keys, as_index=False).agg(agg_dict)
    return grouped


# ============================================================
#  DISCOVER SCHEMA
# ============================================================

def discover_schema():
    files = load_all_files()
    schema = {}

    print("\n===== DISCOVERING SCHEMA =====\n")

    for fname, df in files.items():
        schema[fname] = {
            "columns": list(df.columns),
            "n_columns": len(df.columns),
            "n_rows": len(df),
            "dtypes": df.dtypes.astype(str).to_dict()
        }

        print(f"\n--- {fname} ---")
        print("Columns:", schema[fname]["columns"])
        print("Row count:", schema[fname]["n_rows"])

    schema_path = os.path.join(BASE_DIR, "data_schema.json")
    with open(schema_path, "w") as f:
        json.dump(schema, f, indent=4)

    print("\n=== SCHEMA WRITTEN TO data_schema.json ===\n")


# ============================================================
#  MAIN MERGE PIPELINE
# ============================================================

def merge_datasets():
    # -------------------------------------------
    # Load CONFIG
    # -------------------------------------------
    with open(CONFIG_PATH, "r") as f:
        cfg = json.load(f)

    files = load_all_files()

    # -------------------------------------------
    # Build TEAM → ABBREV map from Team Abbrev.csv
    # -------------------------------------------
    team_abbrev_df = files[cfg["team_abbrev_file"]]
    team_map = {}

    for _, row in team_abbrev_df.iterrows():
        team_map[str(row["team"]).upper()] = str(row["abbreviation"]).upper()

    print("\n=== TEAM MAP BUILT ===")
    print(team_map)

    os.makedirs(OUT_PATH, exist_ok=True)

    # ============================================================
    #  TEAM-LEVEL DATASET
    # ============================================================

    print("\nBuilding TEAM-LEVEL dataset...")

    team_df = None

    for fname, cols in cfg["team_columns"].items():
        use_cols = list(dict.fromkeys(cols + cfg["team_merge_keys"]))
        df = files[fname][use_cols].copy()

        # Normalize team if present
        if "team" in df.columns:
            df = normalize_team_names(df, team_map, col_team="team")

        # Normalize abbreviation if present
        if "abbreviation" in df.columns:
            df["abbreviation"] = df["abbreviation"].astype(str).str.upper()

        df = df.drop_duplicates()

        if team_df is None:
            team_df = df
        else:
            team_df = safe_merge(team_df, df, cfg["team_merge_keys"])

    team_df = team_df.drop_duplicates()
    team_df.to_csv(os.path.join(OUT_PATH, "team_level_features.csv"), index=False)
    print("Saved team_level_features.csv")

    # ============================================================
    #  PLAYER-SEASON DATASET (player_id + season)
    # ============================================================

    print("\nBuilding PLAYER-SEASON dataset...")

    player_season_df = None
    p_keys = cfg["player_season_merge_keys"]

    for fname, cols in cfg["player_season_columns"].items():
        use_cols = list(dict.fromkeys(cols + p_keys))
        df = files[fname][use_cols].copy()

        # Normalize team name if present
        if "team" in df.columns:
            df = normalize_team_names(df, team_map, col_team="team")

        # Collapse to one row per (player_id, season)
        df = aggregate_player_season(df, p_keys)

        if player_season_df is None:
            player_season_df = df
        else:
            player_season_df = safe_merge(player_season_df, df, p_keys)

    player_season_df = player_season_df.drop_duplicates(subset=p_keys)
    player_season_output = os.path.join(OUT_PATH, "player_season_features.csv")
    player_season_df.to_csv(player_season_output, index=False)
    print("Saved player_season_features.csv")

    # ============================================================
    #  PLAYER-GAME DATASET (PlayerStatistics.csv)
    # ============================================================

    print("\nBuilding PLAYER-GAME dataset...")

    pg_file = cfg["player_game_file"]
    pg_cols = cfg["player_game_columns"][pg_file]

    player_game_df = files[pg_file][pg_cols].copy()

    # Normalize team names in player-game stats
    for col in ["playerteamName", "opponentteamName"]:
        if col in player_game_df.columns:
            player_game_df[col] = player_game_df[col].astype(str).str.upper()
            player_game_df[col] = player_game_df[col].replace(team_map)

    player_game_df = player_game_df.drop_duplicates()
    player_game_output = os.path.join(OUT_PATH, "player_game_features.csv")
    player_game_df.to_csv(player_game_output, index=False)
    print("Saved player_game_features.csv")

    # ============================================================
    #  GAME-LEVEL DATASET (Games.csv + TeamStatistics.csv)
    # ============================================================

    print("\nBuilding GAME-LEVEL dataset...")

    game_df = None
    g_keys = cfg["game_merge_keys"]

    for fname, cols in cfg["game_columns"].items():

        if fname == "Games.csv":
            # --- SPECIAL CASE: Games.csv has home/away team IDs, not teamId ---

            games = files[fname].copy()

            # Use config-driven list for flexibility
            base_cols = cols
            missing = [c for c in base_cols if c not in games.columns]
            if missing:
                raise KeyError(f"Games.csv is missing expected columns: {missing}")

            games = games[base_cols]

            # HOME team row per game
            home = games.copy()
            home["teamId"] = home["hometeamId"]
            home["opponentTeamId"] = home["awayteamId"]
            home["teamCity"] = home["hometeamCity"]
            home["teamName"] = home["hometeamName"]
            home["opponentTeamCity"] = home["awayteamCity"]
            home["opponentTeamName"] = home["awayteamName"]
            home["teamScore"] = home["homeScore"]
            home["opponentScore"] = home["awayScore"]
            home["home"] = 1  # home team flag

            # AWAY team row per game
            away = games.copy()
            away["teamId"] = away["awayteamId"]
            away["opponentTeamId"] = away["hometeamId"]
            away["teamCity"] = away["awayteamCity"]
            away["teamName"] = away["awayteamName"]
            away["opponentTeamCity"] = away["hometeamCity"]
            away["opponentTeamName"] = away["hometeamName"]
            away["teamScore"] = away["awayScore"]
            away["opponentScore"] = away["homeScore"]
            away["home"] = 0  # away team flag

            # Two rows per game: one per team, with explicit opponentTeamId
            team_games = pd.concat([home, away], ignore_index=True)

            df = team_games

        else:
            # All other game-level files (e.g. TeamStatistics.csv) are already team-game level
            use_cols = list(dict.fromkeys(cols + g_keys))
            existing = [c for c in use_cols if c in files[fname].columns]
            df = files[fname][existing].copy()

        df = df.drop_duplicates()

        if game_df is None:
            game_df = df
        else:
            # Merge on (gameId, teamId)
            game_df = safe_merge(game_df, df, g_keys)

    # Final cleanup & matchup features
    game_df = game_df.drop_duplicates()

    # Ensure we really have per-team-per-game rows
    if "gameId" not in game_df.columns or "teamId" not in game_df.columns:
        raise KeyError("game_level_features is missing 'gameId' or 'teamId' after merge.")

    game_df = game_df.sort_values(["gameId", "teamId"]).reset_index(drop=True)

    # Derived matchup features: how this team did vs that specific opponent in this game
    if {"teamScore", "opponentScore"}.issubset(game_df.columns):
        game_df["point_diff"] = game_df["teamScore"] - game_df["opponentScore"]
        game_df["total_points"] = game_df["teamScore"] + game_df["opponentScore"]

    # Normalize win to 0/1 integer if present
    if "win" in game_df.columns:
        game_df["win"] = game_df["win"].astype("float").fillna(0).astype(int)

    # Sanity: opponentTeamId should be present for matchup modeling
    if "opponentTeamId" not in game_df.columns:
        print("⚠ WARNING: 'opponentTeamId' missing in game_level_features; "
              "matchup-based features vs specific opponents will be limited.")

    game_output = os.path.join(OUT_PATH, "game_level_features.csv")
    game_df.to_csv(game_output, index=False)
    print("Saved game_level_features.csv")

    print("\n=== ALL DATASETS BUILT SUCCESSFULLY ===\n")


# ============================================================
#  ENTRY POINT
# ============================================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--discover", action="store_true", help="Discover raw CSV schema")
    parser.add_argument("--merge", action="store_true", help="Build merged datasets")
    args = parser.parse_args()

    if args.discover:
        discover_schema()
    elif args.merge:
        merge_datasets()
    else:
        print("\n❌ No mode selected. Use:")
        print("  py build_datasets.py --discover")
        print("  py build_datasets.py --merge\n")
