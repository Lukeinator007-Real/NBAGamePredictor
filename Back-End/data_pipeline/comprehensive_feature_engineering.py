import pandas as pd
import numpy as np
import os
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

def create_team_mapping():
    """Create mapping between team names, IDs, and abbreviations"""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    abbrev_path = os.path.join(base_dir, "data", "raw", "Team Abbrev.csv")
    if os.path.exists(abbrev_path):
        team_abbrev = pd.read_csv(abbrev_path, low_memory=False)
        team_map = {}
        for _, row in team_abbrev.iterrows():
            team_name = str(row['team']).upper()
            abbrev = str(row['abbreviation']).upper()
            team_map[team_name] = abbrev
        return team_map
    return {}

def load_all_data():
    """Load all processed datasets with ALL columns"""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    
    print("="*80)
    print("Loading ALL processed datasets with ALL columns...")
    print("="*80)
    
    # 1. Game-level features - ALL columns
    game_path = os.path.join(base_dir, "data", "processed", "game_level_features.csv")
    games = pd.read_csv(game_path, low_memory=False)
    games['gameDateTimeEst'] = pd.to_datetime(games['gameDateTimeEst'], format='ISO8601', errors='coerce', utc=True)
    if games['gameDateTimeEst'].dt.tz is not None:
        games['gameDateTimeEst'] = games['gameDateTimeEst'].dt.tz_localize(None)
    games = games.rename(columns={'gameDateTimeEst': 'gameDate'})
    print(f"  ✓ Game-level: {len(games)} records, {len(games.columns)} columns")
    
    # 2. Team-level features - ALL columns
    team_path = os.path.join(base_dir, "data", "processed", "team_level_features.csv")
    team_season = pd.read_csv(team_path, low_memory=False)
    print(f"  ✓ Team-level: {len(team_season)} records, {len(team_season.columns)} columns")
    
    # 3. Player game features - ALL columns
    player_game_path = os.path.join(base_dir, "data", "processed", "player_game_features.csv")
    print("  - Loading player game features (large file, loading in chunks)...")
    chunk_size = 100000
    player_games_chunks = []
    for chunk in pd.read_csv(player_game_path, low_memory=False, chunksize=chunk_size):
        # Handle date column - check if it exists
        if 'gameDateTimeEst' in chunk.columns:
            chunk['gameDateTimeEst'] = pd.to_datetime(chunk['gameDateTimeEst'], format='ISO8601', errors='coerce', utc=True)
            if chunk['gameDateTimeEst'].dt.tz is not None:
                chunk['gameDateTimeEst'] = chunk['gameDateTimeEst'].dt.tz_localize(None)
            chunk = chunk.rename(columns={'gameDateTimeEst': 'gameDate'})
        elif 'gameDate' not in chunk.columns:
            # If no date column, we'll add it later via merge
            pass
        player_games_chunks.append(chunk)
    player_games = pd.concat(player_games_chunks, ignore_index=True)
    
    # Ensure gameDate column exists
    if 'gameDate' not in player_games.columns:
        print("  Warning: gameDate not found in player_game_features, will merge from games_df")
    
    print(f"  ✓ Player-game: {len(player_games)} records, {len(player_games.columns)} columns")
    if 'gameDate' in player_games.columns:
        print(f"    gameDate column: {player_games['gameDate'].notna().sum()} non-null values")
    
    # 4. Player season features - ALL columns
    player_season_path = os.path.join(base_dir, "data", "processed", "player_season_features.csv")
    player_season = pd.read_csv(player_season_path, low_memory=False)
    print(f"  ✓ Player-season: {len(player_season)} records, {len(player_season.columns)} columns")
    
    # 5. TeamStatistics for shooting percentages
    team_stats_path = os.path.join(base_dir, "data", "raw", "TeamStatistics.csv")
    shooting_stats = None
    if os.path.exists(team_stats_path):
        print("  - Loading TeamStatistics for shooting percentages...")
        shooting_stats = pd.read_csv(team_stats_path, low_memory=False, usecols=[
            'gameId', 'teamId', 'fieldGoalsPercentage', 'threePointersPercentage', 
            'freeThrowsPercentage', 'fieldGoalsAttempted', 'fieldGoalsMade',
            'threePointersAttempted', 'threePointersMade', 'freeThrowsAttempted', 
            'freeThrowsMade'
        ])
        print(f"  ✓ Shooting stats: {len(shooting_stats)} records")
    
    return games, team_season, player_games, player_season, shooting_stats

def calculate_comprehensive_rolling_stats(games_df, shooting_stats, windows=[3, 5, 10]):
    """Calculate rolling statistics for multiple windows from ALL game-level data"""
    print(f"\nCalculating comprehensive rolling statistics (windows: {windows})...")
    
    # Merge shooting stats
    if shooting_stats is not None:
        games_df = games_df.merge(shooting_stats, on=['gameId', 'teamId'], how='left')
    
    # ALL numeric columns from game-level data (excluding IDs and dates)
    exclude_cols = ['gameId', 'gameDate', 'teamId', 'opponentTeamId', 'hometeamId', 
                   'awayteamId', 'winner', 'home', 'win']
    numeric_cols = [col for col in games_df.columns 
                   if games_df[col].dtype in [np.int64, np.float64, np.int32, np.float32]
                   and col not in exclude_cols]
    
    print(f"  Calculating rolling stats for {len(numeric_cols)} numeric columns")
    
    all_rolling_stats = []
    
    for team_id in games_df['teamId'].unique():
        team_games = games_df[games_df['teamId'] == team_id].copy()
        team_games = team_games.sort_values('gameDate')
        
        rolling_data = {
            'teamId': team_id,
            'gameDate': team_games['gameDate'].values,
            'gameId': team_games['gameId'].values
        }
        
        for col in numeric_cols:
            if col in team_games.columns:
                for window in windows:
                    # Rolling mean
                    rolling_data[f'rolling_{window}_{col}_mean'] = (
                        team_games[col].shift(1).rolling(window=window, min_periods=1).mean().values
                    )
                    # Rolling std (volatility)
                    rolling_data[f'rolling_{window}_{col}_std'] = (
                        team_games[col].shift(1).rolling(window=window, min_periods=1).std().fillna(0).values
                    )
                    # Win rate for win column
                    if col == 'win':
                        rolling_data[f'rolling_{window}_win_rate'] = (
                            team_games[col].shift(1).rolling(window=window, min_periods=1).mean().values
                        )
        
        rolling_df = pd.DataFrame(rolling_data)
        all_rolling_stats.append(rolling_df)
    
    result = pd.concat(all_rolling_stats, ignore_index=True)
    print(f"  ✓ Created {len(result.columns)} rolling feature columns")
    return result

def get_comprehensive_team_season_stats(team_season_df, games_df, team_map):
    """Extract ALL team season statistics"""
    print("\nExtracting comprehensive team season statistics...")
    
    games_with_season = games_df.copy()
    games_with_season['season'] = games_with_season['gameDate'].dt.year
    
    # Get ALL numeric columns from team_season (excluding season and abbreviation)
    exclude_cols = ['season', 'abbreviation']
    numeric_cols = [col for col in team_season_df.columns 
                   if team_season_df[col].dtype in [np.int64, np.float64, np.int32, np.float32]
                   and col not in exclude_cols]
    
    print(f"  Extracting {len(numeric_cols)} team season statistics")
    
    team_strength_list = []
    unique_games = games_with_season[['gameId', 'gameDate', 'teamId', 'teamName', 'season']].drop_duplicates()
    
    for _, game in unique_games.iterrows():
        season = game['season']
        team_name = str(game['teamName']).upper()
        
        # Find abbreviation
        abbrev = None
        for key, val in team_map.items():
            if key in team_name or team_name in key:
                abbrev = val
                break
        
        if abbrev:
            team_stats = team_season_df[
                (team_season_df['season'] == season) &
                (team_season_df['abbreviation'] == abbrev)
            ]
        else:
            team_stats = team_season_df[team_season_df['season'] == season]
        
        stats_dict = {'gameId': game['gameId'], 'teamId': game['teamId']}
        
        if len(team_stats) > 0:
            stats = team_stats.iloc[0]
            for col in numeric_cols:
                stats_dict[f'season_{col}'] = stats.get(col, np.nan) if pd.notna(stats.get(col)) else np.nan
        else:
            # Use season median as fallback
            season_stats = team_season_df[team_season_df['season'] == season]
            if len(season_stats) > 0:
                for col in numeric_cols:
                    stats_dict[f'season_{col}'] = season_stats[col].median()
            else:
                for col in numeric_cols:
                    stats_dict[f'season_{col}'] = team_season_df[col].median()
        
        team_strength_list.append(stats_dict)
    
    result = pd.DataFrame(team_strength_list)
    print(f"  ✓ Extracted season stats for {len(result)} team-games")
    return result

def aggregate_comprehensive_player_stats(player_games_df, games_df, window_days=14):
    """Aggregate ALL player statistics per team"""
    print(f"\nAggregating comprehensive player statistics (last {window_days} days)...")
    
    # Ensure player_games_df has gameDate - merge if needed
    if 'gameDate' not in player_games_df.columns:
        game_dates = games_df[['gameId', 'gameDate']].drop_duplicates()
        player_games_with_dates = player_games_df.merge(
            game_dates,
            on='gameId',
            how='left'
        )
    else:
        player_games_with_dates = player_games_df.copy()
    
    # Ensure gameDate is datetime
    if 'gameDate' in player_games_with_dates.columns:
        player_games_with_dates['gameDate'] = pd.to_datetime(player_games_with_dates['gameDate'], errors='coerce')
    else:
        # If still no gameDate, try to get it from games_df
        game_dates = games_df[['gameId', 'gameDate']].drop_duplicates()
        player_games_with_dates = player_games_with_dates.merge(
            game_dates,
            on='gameId',
            how='left'
        )
        player_games_with_dates['gameDate'] = pd.to_datetime(player_games_with_dates['gameDate'], errors='coerce')
    
    # Get ALL numeric columns from player games
    exclude_cols = ['personId', 'gameId', 'gameDate', 'playerteamName', 'opponentteamName']
    numeric_cols = [col for col in player_games_with_dates.columns 
                   if player_games_with_dates[col].dtype in [np.int64, np.float64, np.int32, np.float32]
                   and col not in exclude_cols]
    
    print(f"  Aggregating {len(numeric_cols)} player statistics")
    
    # Filter to recent games only if gameDate exists
    if 'gameDate' in player_games_with_dates.columns and player_games_with_dates['gameDate'].notna().any():
        min_date = games_df['gameDate'].min() - pd.Timedelta(days=window_days)
        player_games_recent = player_games_with_dates[
            player_games_with_dates['gameDate'].notna() &
            (player_games_with_dates['gameDate'] >= min_date)
        ].copy()
    else:
        print("  Warning: gameDate not available, using all player games")
        player_games_recent = player_games_with_dates.copy()
    
    team_player_stats = []
    
    for game_id in games_df['gameId'].unique():
        game_info = games_df[games_df['gameId'] == game_id].iloc[0]
        game_date = game_info['gameDate']
        cutoff_date = game_date - pd.Timedelta(days=window_days)
        
        home_team_name = game_info['teamName'] if game_info['home'] == 1 else game_info['opponentTeamName']
        away_team_name = game_info['opponentTeamName'] if game_info['home'] == 1 else game_info['teamName']
        home_team_id = game_info['teamId'] if game_info['home'] == 1 else game_info['opponentTeamId']
        away_team_id = game_info['opponentTeamId'] if game_info['home'] == 1 else game_info['teamId']
        
        for team_name, team_id, prefix in [(home_team_name, home_team_id, 'home'), 
                                           (away_team_name, away_team_id, 'away')]:
            # Filter by team name
            team_players = player_games_recent[
                (player_games_recent['playerteamName'] == team_name)
            ].copy()
            
            # Filter by date if gameDate column exists and is valid
            if 'gameDate' in team_players.columns and team_players['gameDate'].notna().any():
                team_players = team_players[
                    (team_players['gameDate'].notna()) &
                    (team_players['gameDate'] >= cutoff_date) &
                    (team_players['gameDate'] < game_date)
                ]
            
            agg_stats = {'gameId': game_id, 'teamId': team_id}
            
            if len(team_players) > 0:
                for col in numeric_cols:
                    if col in team_players.columns:
                        # Sum for totals, mean for percentages/rates
                        if 'Percentage' in col or 'percent' in col.lower() or 'pct' in col.lower():
                            agg_stats[f'{prefix}_player_{col}_mean'] = team_players[col].mean()
                        else:
                            agg_stats[f'{prefix}_player_{col}_sum'] = team_players[col].sum()
                            agg_stats[f'{prefix}_player_{col}_mean'] = team_players[col].mean()
                            agg_stats[f'{prefix}_player_{col}_max'] = team_players[col].max()
            else:
                # Default values
                for col in numeric_cols:
                    if 'Percentage' in col or 'percent' in col.lower() or 'pct' in col.lower():
                        agg_stats[f'{prefix}_player_{col}_mean'] = 0.45 if 'fg' in col.lower() else 0.35
                    else:
                        agg_stats[f'{prefix}_player_{col}_sum'] = 0
                        agg_stats[f'{prefix}_player_{col}_mean'] = 0
                        agg_stats[f'{prefix}_player_{col}_max'] = 0
            
            team_player_stats.append(agg_stats)
    
    result = pd.DataFrame(team_player_stats)
    print(f"  ✓ Aggregated player stats for {len(result)} team-game combinations")
    return result

def get_comprehensive_roster_quality(player_season_df, games_df):
    """Extract ALL roster quality metrics from player season data"""
    print("\nExtracting comprehensive roster quality metrics...")
    
    games_with_season = games_df.copy()
    games_with_season['season'] = games_with_season['gameDate'].dt.year
    
    # Get ALL numeric columns from player_season
    exclude_cols = ['player_id', 'season', 'team']
    numeric_cols = [col for col in player_season_df.columns 
                   if player_season_df[col].dtype in [np.int64, np.float64, np.int32, np.float32]
                   and col not in exclude_cols]
    
    print(f"  Extracting {len(numeric_cols)} roster quality metrics")
    
    unique_team_seasons = games_with_season[['teamId', 'teamName', 'season']].drop_duplicates()
    
    roster_quality_list = []
    
    for _, team_season in unique_team_seasons.iterrows():
        season = team_season['season']
        team_name = str(team_season['teamName']).upper()
        
        team_players = player_season_df[
            (player_season_df['season'] == season) &
            (player_season_df['team'].astype(str).str.upper() == team_name)
        ]
        
        roster_metrics = {
            'teamId': team_season['teamId'],
            'season': season
        }
        
        if len(team_players) > 0:
            for col in numeric_cols:
                if col in team_players.columns:
                    roster_metrics[f'roster_{col}_mean'] = team_players[col].mean()
                    roster_metrics[f'roster_{col}_sum'] = team_players[col].sum()
                    roster_metrics[f'roster_{col}_max'] = team_players[col].max()
        else:
            # Default values
            for col in numeric_cols:
                roster_metrics[f'roster_{col}_mean'] = 0
                roster_metrics[f'roster_{col}_sum'] = 0
                roster_metrics[f'roster_{col}_max'] = 0
        
        roster_quality_list.append(roster_metrics)
    
    roster_quality_df = pd.DataFrame(roster_quality_list)
    games_with_season = games_df.copy()
    games_with_season['season'] = games_with_season['gameDate'].dt.year
    
    result = games_with_season[['gameId', 'teamId', 'season']].merge(
        roster_quality_df,
        on=['teamId', 'season'],
        how='left'
    )
    
    # Fill missing with median
    for col in result.columns:
        if col not in ['gameId', 'teamId', 'season']:
            if result[col].dtype in [np.float64, np.int64]:
                result[col] = result[col].fillna(result[col].median())
    
    print(f"  ✓ Extracted roster quality for {len(result)} team-games")
    return result

def create_comprehensive_features(games_df, team_season_df, player_games_df, player_season_df, shooting_stats):
    """Create comprehensive feature dataset using ALL data from all 4 processed datasets"""
    print("\n" + "="*80)
    print("Creating COMPREHENSIVE feature dataset using ALL processed data")
    print("="*80)
    
    team_map = create_team_mapping()
    
    # Filter to games from 2019 onwards
    initial_cutoff = pd.to_datetime('2019-01-01')
    games_df = games_df[games_df['gameDate'] >= initial_cutoff].copy()
    print(f"\nFiltered to games from {initial_cutoff.date()} onwards: {len(games_df)} games")
    
    # 1. Comprehensive rolling stats from game-level data
    rolling_stats = calculate_comprehensive_rolling_stats(games_df, shooting_stats, windows=[3, 5, 10])
    
    # 2. Comprehensive team season stats
    team_strength = get_comprehensive_team_season_stats(team_season_df, games_df, team_map)
    
    # 3. Comprehensive player stats
    player_perf = aggregate_comprehensive_player_stats(player_games_df, games_df, window_days=14)
    
    # 4. Comprehensive roster quality
    roster_quality = get_comprehensive_roster_quality(player_season_df, games_df)
    
    # Create base features from home games
    home_games = games_df[games_df['home'] == 1].copy()
    print(f"\nNumber of home games: {len(home_games)}")
    
    features = pd.DataFrame()
    features['gameId'] = home_games['gameId']
    features['gameDate'] = home_games['gameDate']
    features['home_win'] = home_games['win'].astype(int)
    
    # Team information
    features['home_teamId'] = home_games['teamId']
    features['home_teamName'] = home_games['teamName']
    features['away_teamId'] = home_games['opponentTeamId']
    features['away_teamName'] = home_games['opponentTeamName']
    
    # Merge all features
    print("\nMerging all comprehensive features...")
    
    # Rolling stats
    print("  - Merging rolling statistics...")
    home_rolling = rolling_stats[rolling_stats['teamId'].isin(features['home_teamId'])].copy()
    home_rolling_cols = [col for col in home_rolling.columns if col.startswith('rolling_')]
    home_rolling = home_rolling.rename(columns={col: f'home_{col}' for col in home_rolling_cols})
    features = features.merge(
        home_rolling[['gameId', 'teamId'] + [f'home_{col}' for col in home_rolling_cols]],
        left_on=['gameId', 'home_teamId'],
        right_on=['gameId', 'teamId'],
        how='left'
    ).drop(columns=['teamId'], errors='ignore')
    
    away_rolling = rolling_stats[rolling_stats['teamId'].isin(features['away_teamId'])].copy()
    away_rolling_cols = [col for col in away_rolling.columns if col.startswith('rolling_')]
    away_rolling = away_rolling.rename(columns={col: f'away_{col}' for col in away_rolling_cols})
    features = features.merge(
        away_rolling[['gameId', 'teamId'] + [f'away_{col}' for col in away_rolling_cols]],
        left_on=['gameId', 'away_teamId'],
        right_on=['gameId', 'teamId'],
        how='left'
    ).drop(columns=['teamId'], errors='ignore')
    
    # Season stats
    print("  - Merging season statistics...")
    home_strength = team_strength[team_strength['teamId'].isin(features['home_teamId'])].copy()
    home_strength_cols = [col for col in home_strength.columns if col.startswith('season_')]
    home_strength = home_strength.rename(columns={col: f'home_{col}' for col in home_strength_cols})
    features = features.merge(
        home_strength[['gameId', 'teamId'] + [f'home_{col}' for col in home_strength_cols]],
        left_on=['gameId', 'home_teamId'],
        right_on=['gameId', 'teamId'],
        how='left'
    ).drop(columns=['teamId'], errors='ignore')
    
    away_strength = team_strength[team_strength['teamId'].isin(features['away_teamId'])].copy()
    away_strength_cols = [col for col in away_strength.columns if col.startswith('season_')]
    away_strength = away_strength.rename(columns={col: f'away_{col}' for col in away_strength_cols})
    features = features.merge(
        away_strength[['gameId', 'teamId'] + [f'away_{col}' for col in away_strength_cols]],
        left_on=['gameId', 'away_teamId'],
        right_on=['gameId', 'teamId'],
        how='left'
    ).drop(columns=['teamId'], errors='ignore')
    
    # Player stats
    if player_perf is not None and len(player_perf) > 0:
        print("  - Merging player statistics...")
        home_player_cols = [col for col in player_perf.columns if col.startswith('home_player_')]
        if home_player_cols:
            home_player = player_perf[player_perf['teamId'].isin(features['home_teamId'])].copy()
            features = features.merge(
                home_player[['gameId', 'teamId'] + home_player_cols],
                left_on=['gameId', 'home_teamId'],
                right_on=['gameId', 'teamId'],
                how='left'
            ).drop(columns=['teamId'], errors='ignore')
        
        away_player_cols = [col for col in player_perf.columns if col.startswith('away_player_')]
        if away_player_cols:
            away_player = player_perf[player_perf['teamId'].isin(features['away_teamId'])].copy()
            features = features.merge(
                away_player[['gameId', 'teamId'] + away_player_cols],
                left_on=['gameId', 'away_teamId'],
                right_on=['gameId', 'teamId'],
                how='left'
            ).drop(columns=['teamId'], errors='ignore')
    
    # Roster quality
    if roster_quality is not None and len(roster_quality) > 0:
        print("  - Merging roster quality...")
        home_roster_cols = [col for col in roster_quality.columns if col.startswith('roster_')]
        if home_roster_cols:
            home_roster = roster_quality[roster_quality['teamId'].isin(features['home_teamId'])].copy()
            home_roster = home_roster.rename(columns={col: f'home_{col}' for col in home_roster_cols})
            features = features.merge(
                home_roster[['gameId', 'teamId'] + [f'home_{col}' for col in home_roster_cols]],
                left_on=['gameId', 'home_teamId'],
                right_on=['gameId', 'teamId'],
                how='left'
            ).drop(columns=['teamId'], errors='ignore')
        
        away_roster_cols = [col for col in roster_quality.columns if col.startswith('roster_')]
        if away_roster_cols:
            away_roster = roster_quality[roster_quality['teamId'].isin(features['away_teamId'])].copy()
            away_roster = away_roster.rename(columns={col: f'away_{col}' for col in away_roster_cols})
            features = features.merge(
                away_roster[['gameId', 'teamId'] + [f'away_{col}' for col in away_roster_cols]],
                left_on=['gameId', 'away_teamId'],
                right_on=['gameId', 'teamId'],
                how='left'
            ).drop(columns=['teamId'], errors='ignore')
    
    # Calculate rest days
    print("  - Calculating rest days...")
    all_team_games = games_df[['teamId', 'gameDate', 'gameId', 'home']].copy()
    all_team_games = all_team_games.sort_values(['teamId', 'gameDate'])
    
    rest_days = {}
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
    
    features['home_days_rest'] = features['gameId'].map(lambda x: rest_days.get(x, {}).get('home_days_rest', np.nan))
    features['away_days_rest'] = features['gameId'].map(lambda x: rest_days.get(x, {}).get('away_days_rest', np.nan))
    features['home_days_rest'] = features['home_days_rest'].fillna(3)
    features['away_days_rest'] = features['away_days_rest'].fillna(3)
    
    # Final date filter
    final_cutoff = pd.to_datetime('2020-07-30')
    features = features[features['gameDate'] >= final_cutoff]
    print(f"\nFinal filter: keeping games from {final_cutoff.date()} onwards")
    print(f"Final dataset contains {len(features)} games with {len(features.columns)} columns")
    
    return features

def main():
    # Load all data
    games, team_season, player_games, player_season, shooting_stats = load_all_data()
    
    # Create comprehensive features
    features = create_comprehensive_features(games, team_season, player_games, player_season, shooting_stats)
    
    # Save to CSV
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    output_file = os.path.join(base_dir, "data", "engineered_features.csv")
    print(f"\nSaving comprehensive engineered features to {output_file}...")
    features.to_csv(output_file, index=False)
    
    # Print summary
    print("\n" + "="*80)
    print("COMPREHENSIVE Feature Dataset Summary")
    print("="*80)
    print(f"Date range: {features['gameDate'].min().date()} to {features['gameDate'].max().date()}")
    print(f"Number of games: {len(features)}")
    print(f"Total features: {len(features.columns)}")
    print("\nFeature breakdown:")
    rolling_cols = [c for c in features.columns if 'rolling_' in c]
    season_cols = [c for c in features.columns if 'season_' in c]
    player_cols = [c for c in features.columns if 'player_' in c]
    roster_cols = [c for c in features.columns if 'roster_' in c]
    print(f"  - Rolling stats: {len(rolling_cols)} features")
    print(f"  - Season stats: {len(season_cols)} features")
    print(f"  - Player stats: {len(player_cols)} features")
    print(f"  - Roster quality: {len(roster_cols)} features")
    print(f"  - Other: {len(features.columns) - len(rolling_cols) - len(season_cols) - len(player_cols) - len(roster_cols) - 5} features")
    print("\n✓ Comprehensive feature engineering complete!")

if __name__ == "__main__":
    main()

