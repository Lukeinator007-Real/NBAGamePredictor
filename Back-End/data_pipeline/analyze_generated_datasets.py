import pandas as pd
import json
import os
from pandas.util import hash_pandas_object

# Paths relative to Back-End directory
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PROCESSED_DIR = os.path.join(BASE_DIR, "data", "processed")

FILES = {
    "team_level_features.csv": os.path.join(DATA_PROCESSED_DIR, "team_level_features.csv"),
    "player_season_features.csv": os.path.join(DATA_PROCESSED_DIR, "player_season_features.csv"),
    "player_game_features.csv": os.path.join(DATA_PROCESSED_DIR, "player_game_features.csv"),
    "game_level_features.csv": os.path.join(DATA_PROCESSED_DIR, "game_level_features.csv"),
}

# Known composite keys for each dataset — tuned to your pipeline
COMPOSITE_KEYS = {
    # One row per team per season
    "team_level_features.csv": [
        ["season", "abbreviation"],
    ],
    # One row per player-season
    "player_season_features.csv": [
        ["player_id", "season"],
    ],
    # One row per player per game
    "player_game_features.csv": [
        ["personId", "gameId"],
    ],
    # One row per team per game, plus explicit opponent
    "game_level_features.csv": [
        ["gameId", "teamId"],
        ["gameId", "opponentTeamId"],
    ],
}


def analyze_file(name, path):
    print("\n" + "=" * 80)
    print(f"Analyzing: {name}")
    print("=" * 80)

    if not os.path.exists(path):
        print(f"❌ File not found: {path}")
        return {"error": f"File not found: {path}"}

    df = pd.read_csv(path, low_memory=False)

    report = {}

    # -------------------------------------------------------------------------
    # Basic info
    # -------------------------------------------------------------------------
    report["row_count"] = len(df)
    report["column_count"] = len(df.columns)
    report["columns"] = list(df.columns)

    print(f"Rows: {report['row_count']}")
    print(f"Columns: {report['column_count']}")

    # -------------------------------------------------------------------------
    # Duplicate COLUMN NAMES (headers)
    # -------------------------------------------------------------------------
    col_counts = pd.Series(df.columns).value_counts()
    dup_name_counts = col_counts[col_counts > 1].to_dict()
    report["duplicate_column_names"] = dup_name_counts

    if dup_name_counts:
        print("\n⚠️ Duplicate column names (headers):")
        for col, cnt in dup_name_counts.items():
            print(f"  - '{col}' appears {cnt} times")
    else:
        print("\n✔ No duplicate column names")

    # -------------------------------------------------------------------------
    # Empty columns (no non-NaN values)
    # -------------------------------------------------------------------------
    empty_cols = [col for col in df.columns if df[col].count() == 0]
    report["empty_columns"] = empty_cols
    if empty_cols:
        print("\n⚠️ Empty Columns:")
        for c in empty_cols:
            print(f"  - {c}")
    else:
        print("\n✔ No empty columns")

    # -------------------------------------------------------------------------
    # Columns with >50% missing
    # -------------------------------------------------------------------------
    missing_cols = []
    for col in df.columns:
        missing_ratio = df[col].isna().mean()
        if missing_ratio > 0.50:
            missing_cols.append((col, round(missing_ratio, 3)))
    report["high_missing_columns"] = missing_cols

    if missing_cols:
        print("\n⚠️ Columns with >50% missing values:")
        for col, ratio in missing_cols:
            print(f"  - {col}  ({ratio * 100}%)")
    else:
        print("\n✔ No highly-missing columns")

    # -------------------------------------------------------------------------
    # Constant columns (only 0 or 1 non-null unique value)
    # -------------------------------------------------------------------------
    constant_cols = []
    for col in df.columns:
        nunique = df[col].nunique(dropna=True)
        if nunique <= 1:
            constant_cols.append(col)
    report["constant_columns"] = constant_cols

    if constant_cols:
        print("\n⚠️ Constant columns (0 or 1 unique non-null value):")
        for c in constant_cols:
            print(f"  - {c}")
    else:
        print("\n✔ No constant columns")

    # -------------------------------------------------------------------------
    # Duplicate full rows
    # -------------------------------------------------------------------------
    dup_rows = df.duplicated().sum()
    report["duplicate_rows"] = int(dup_rows)
    print(f"\nDuplicate full rows: {dup_rows}")

    # -------------------------------------------------------------------------
    # Duplicate single-column keys
    # -------------------------------------------------------------------------
    key_candidates = [
        "TEAM", "team",
        "player_id", "PLAYER_ID",
        "personId",
        "gameId", "GAME_ID",
        "teamId", "opponentTeamId",
        "abbreviation", "season",
    ]

    existing_keys = [k for k in key_candidates if k in df.columns]
    report["duplicate_keys"] = {}

    print("\nChecking duplicate single-column keys:")
    if not existing_keys:
        print("  (no known key columns found)")
    else:
        for key in existing_keys:
            duplicates = df[key].duplicated().sum()
            report["duplicate_keys"][key] = int(duplicates)
            print(f"  - {key}: {duplicates} duplicates")

    # -------------------------------------------------------------------------
    # Duplicate COMPOSITE keys (critical for data integrity)
    # -------------------------------------------------------------------------
    report["duplicate_key_combos"] = {}
    combos = COMPOSITE_KEYS.get(name, [])

    if combos:
        print("\nChecking duplicate composite keys:")
        for combo in combos:
            # Only check combos where all columns exist
            if all(col in df.columns for col in combo):
                dup_combo = df.duplicated(subset=combo).sum()
                combo_key = " + ".join(combo)
                report["duplicate_key_combos"][combo_key] = int(dup_combo)
                print(f"  - {combo_key}: {dup_combo} duplicates")
            else:
                missing = [c for c in combo if c not in df.columns]
                combo_key = " + ".join(combo)
                print(f"  - {combo_key}: skipped (missing columns: {missing})")
    else:
        print("\n(No composite key definitions for this file)")

    # -------------------------------------------------------------------------
    # Duplicate COLUMNS BY CONTENT
    #   (different headers, but identical values across all rows)
    # -------------------------------------------------------------------------
    duplicate_column_groups = []
    col_signatures = {}

    # We hash each column's values; columns with the same hash are candidates,
    # then we double-check equality to avoid extremely-rare hash collisions.
    for col in df.columns:
        # hash_pandas_object returns a Series of hashes; we reduce it (sum) to a scalar
        sig = hash_pandas_object(df[col], index=False).sum()
        col_signatures.setdefault(sig, []).append(col)

    for sig, cols in col_signatures.items():
        if len(cols) > 1:
            # Verify they are truly identical to be safe
            base = cols[0]
            group = [base]
            for other in cols[1:]:
                if df[base].equals(df[other]):
                    group.append(other)
            if len(group) > 1:
                duplicate_column_groups.append(group)

    report["duplicate_columns_by_content"] = duplicate_column_groups

    if duplicate_column_groups:
        print("\n⚠️ Duplicate columns by content (identical values):")
        for group in duplicate_column_groups:
            print("  - " + ", ".join(group))
    else:
        print("\n✔ No duplicate columns by content detected")

    # -------------------------------------------------------------------------
    # Data types summary
    # -------------------------------------------------------------------------
    report["dtypes"] = df.dtypes.astype(str).to_dict()

    return report


def main():
    full_report = {}

    print("\n==================== DATASET QUALITY ANALYSIS ====================\n")

    for name, path in FILES.items():
        full_report[name] = analyze_file(name, path)

    # Save report
    reports_dir = os.path.join(BASE_DIR, "reports")
    os.makedirs(reports_dir, exist_ok=True)
    report_path = os.path.join(reports_dir, "dataset_quality_report.json")
    with open(report_path, "w") as f:
        json.dump(full_report, f, indent=4)

    print("\n==============================================================")
    print(f" Analysis Complete — Results saved to {report_path}")
    print("==============================================================\n")


if __name__ == "__main__":
    main()
