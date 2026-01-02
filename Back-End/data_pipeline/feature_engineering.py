import pandas as pd
import numpy as np
import os
from datetime import datetime

def load_game_data():
    """Load game-level features from processed data and merge with TeamStatistics for shooting percentages"""
    print("Loading game-level data...")
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    
    # Load processed game-level features
    game_path = os.path.join(base_dir, "data", "processed", "game_level_features.csv")
    games = pd.read_csv(game_path, low_memory=False)
    
    # Load raw TeamStatistics to get shooting percentages
    team_stats_path = os.path.join(base_dir, "data", "raw", "TeamStatistics.csv")
    if os.path.exists(team_stats_path):
        print("Loading TeamStatistics for shooting percentages...")
        team_stats = pd.read_csv(team_stats_path, low_memory=False)
        
        # Select relevant columns from TeamStatistics
        team_stats_cols = [
            'gameId', 'teamId', 'fieldGoalsPercentage', 'threePointersPercentage',
            'freeThrowsPercentage', 'fieldGoalsAttempted', 'fieldGoalsMade',
            'threePointersAttempted', 'threePointersMade', 'freeThrowsAttempted', 'freeThrowsMade'
        ]
        
        # Merge shooting stats into games
        games = games.merge(
            team_stats[team_stats_cols],
            on=['gameId', 'teamId'],
            how='left'
        )
        print("Merged shooting percentages from TeamStatistics")
    else:
        print("Warning: TeamStatistics.csv not found. Shooting percentages will be missing.")
        # Add placeholder columns
        games['fieldGoalsPercentage'] = np.nan
        games['threePointersPercentage'] = np.nan
        games['freeThrowsPercentage'] = np.nan
    
    # Convert dates to datetime (handle ISO8601 format with timezone)
    games['gameDateTimeEst'] = pd.to_datetime(games['gameDateTimeEst'], format='ISO8601', errors='coerce', utc=True)
    # Convert to timezone-naive by removing timezone info
    if games['gameDateTimeEst'].dt.tz is not None:
        games['gameDateTimeEst'] = games['gameDateTimeEst'].dt.tz_localize(None)
    games = games.rename(columns={'gameDateTimeEst': 'gameDate'})
    
    # Filter to games from 2019 onwards for calculation purposes
    initial_cutoff = pd.to_datetime('2019-01-01')
    games = games[games['gameDate'] >= initial_cutoff]
    print(f"Initial filter: keeping games from {initial_cutoff.date()} onwards")
    
    # Sort by date
    games = games.sort_values('gameDate')
    
    return games

def calculate_rolling_stats(df, window=5):
    """Calculate rolling statistics for each team from game-level data"""
    print(f"Calculating rolling statistics with {window}-game window...")
    
    # Define columns to calculate rolling stats for
    stat_cols = [
        'teamScore', 'fieldGoalsPercentage', 'threePointersPercentage',
        'freeThrowsPercentage', 'reboundsTotal', 'assists', 'turnovers',
        'steals', 'blocks', 'plusMinusPoints', 'win'
    ]
    
    # Group by team and calculate rolling stats with shift to avoid data leakage
    rolling_stats_list = []
    
    for team_id in df['teamId'].unique():
        team_games = df[df['teamId'] == team_id].copy()
        team_games = team_games.sort_values('gameDate')
        
        # Calculate rolling stats with shift (exclude current game)
        rolling_data = {
            'teamId': team_id,
            'gameDate': team_games['gameDate'].values,
            'gameId': team_games['gameId'].values
        }
        
        for col in stat_cols:
            if col in team_games.columns:
                rolling_data[f'last_{window}_{col}'] = (
                    team_games[col].shift(1).rolling(window=window, min_periods=1).mean().values
                )
        
        rolling_df = pd.DataFrame(rolling_data)
        rolling_stats_list.append(rolling_df)
    
    result = pd.concat(rolling_stats_list, ignore_index=True)
    print(f"Calculated rolling stats for {len(result)} team-game records")
    return result

def create_feature_dataset(games_df):
    """Create the feature dataset using game-level data"""
    print("Creating feature dataset...")
    
    # Calculate rolling stats
    rolling_stats = calculate_rolling_stats(games_df, window=5)
    
    # Get only home team records (each game appears twice - once for each team)
    home_games = games_df[games_df['home'] == 1].copy()
    print(f"Number of home games found: {len(home_games)}")
    
    # Create base feature dataset from home games
    features = pd.DataFrame()
    
    # Basic game information
    features['gameId'] = home_games['gameId']
    features['gameDate'] = home_games['gameDate']
    features['home_win'] = home_games['win'].astype(int)
    
    # Team information
    features['home_teamId'] = home_games['teamId']
    features['home_teamCity'] = home_games['teamCity']
    features['home_teamName'] = home_games['teamName']
    features['away_teamId'] = home_games['opponentTeamId']
    features['away_teamCity'] = home_games['opponentTeamCity']
    features['away_teamName'] = home_games['opponentTeamName']
    
    # Merge home team rolling stats
    print("Merging home team rolling statistics...")
    home_rolling = rolling_stats.copy()
    # Filter to only home team records and rename columns
    home_rolling = home_rolling.rename(columns={
        col: f'home_{col}' if col.startswith('last_5_') else col
        for col in home_rolling.columns if col.startswith('last_5_')
    })
    # Merge on gameId and match teamId to home_teamId
    features = features.merge(
        home_rolling[['gameId', 'teamId'] + [col for col in home_rolling.columns if col.startswith('home_last_5_')]],
        left_on=['gameId', 'home_teamId'],
        right_on=['gameId', 'teamId'],
        how='left'
    ).drop(columns=['teamId'], errors='ignore')
    
    # Merge away team rolling stats
    print("Merging away team rolling statistics...")
    away_rolling = rolling_stats.copy()
    # Filter to only away team records and rename columns
    away_rolling = away_rolling.rename(columns={
        col: f'away_{col}' if col.startswith('last_5_') else col
        for col in away_rolling.columns if col.startswith('last_5_')
    })
    # Merge on gameId and match teamId to away_teamId
    features = features.merge(
        away_rolling[['gameId', 'teamId'] + [col for col in away_rolling.columns if col.startswith('away_last_5_')]],
        left_on=['gameId', 'away_teamId'],
        right_on=['gameId', 'teamId'],
        how='left'
    ).drop(columns=['teamId'], errors='ignore')
    
    # Calculate rest days
    print("Calculating rest days...")
    rest_days = {}
    
    # Get all unique games (by gameId) to calculate rest days properly
    all_team_games = games_df[['teamId', 'gameDate', 'gameId', 'home']].copy()
    all_team_games = all_team_games.sort_values(['teamId', 'gameDate'])
    
    for team_id in all_team_games['teamId'].unique():
        team_games = all_team_games[all_team_games['teamId'] == team_id].copy()
        team_games['days_rest'] = team_games['gameDate'].diff().dt.days
        
        for _, game in team_games.iterrows():
            if game['gameId'] not in rest_days:
                rest_days[game['gameId']] = {}
            
            if game['home'] == 1:
                rest_days[game['gameId']]['home_days_rest'] = game['days_rest']
            else:
                rest_days[game['gameId']]['away_days_rest'] = game['days_rest']
    
    # Add rest days to features
    features['home_days_rest'] = features['gameId'].map(lambda x: rest_days.get(x, {}).get('home_days_rest', np.nan))
    features['away_days_rest'] = features['gameId'].map(lambda x: rest_days.get(x, {}).get('away_days_rest', np.nan))
    
    # Fill NaN rest days with 3 days (reasonable for season openers)
    features['home_days_rest'] = features['home_days_rest'].fillna(3)
    features['away_days_rest'] = features['away_days_rest'].fillna(3)
    
    # Final date filter - keep only games from July 30, 2020 onwards
    final_cutoff = pd.to_datetime('2020-07-30')
    features = features[features['gameDate'] >= final_cutoff]
    print(f"\nFinal filter: keeping games from {final_cutoff.date()} onwards")
    print(f"Final dataset contains {len(features)} games")
    
    # Ensure column names match expected format
    # Rename columns to match the old format exactly
    column_renames = {}
    for col in features.columns:
        if col.startswith('home_last_5_'):
            # Keep as is - already in correct format
            pass
        elif col.startswith('away_last_5_'):
            # Keep as is - already in correct format
            pass
    
    return features

def main():
    # Load game data
    games = load_game_data()
    
    # Create feature dataset
    features = create_feature_dataset(games)
    
    # Save to CSV
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    output_file = os.path.join(base_dir, "data", "engineered_features.csv")
    print(f"\nSaving engineered features to {output_file}...")
    features.to_csv(output_file, index=False)
    
    # Print dataset information
    print("\nFeature Dataset Information:")
    print(f"Date range: {features['gameDate'].min().date()} to {features['gameDate'].max().date()}")
    print(f"Number of games: {len(features)}")
    print("\nColumns:")
    for col in features.columns:
        print(f"- {col}")

if __name__ == "__main__":
    main()
