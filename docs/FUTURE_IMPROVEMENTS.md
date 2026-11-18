> **HISTORICAL RECORD. Written against the pre-rebuild pipeline, before the September 2026
> rebuild. Kept for the ideas, not the instructions.**
>
> Where these proposals stand now, measured during the rebuild
> ([REBUILD_NOTES.md](REBUILD_NOTES.md), [ARCHITECTURE_PLAN.md](ARCHITECTURE_PLAN.md)):
>
> - **Built and shipped:** per-possession and four-factor rates, net rating, rest days and
>   back-to-backs, season-to-date efficiency, and a minutes-weighted player layer (talent,
>   availability, rotation depth, minutes concentration). The player layer turned out to be
>   the single largest legitimate gain, about one accuracy point over Elo plus rest.
> - **Built, measured, dropped:** rotation continuity, a paired delta of -0.00013 log loss
>   at SE 0.00013, which is noise. It was dropped rather than shipped as filler.
> - **Not computable from this data:** five-man lineup ratings and on/off differentials.
>   There is no stint or lineup data in any file here, at any price.
> - **Still untested:** explicit interaction terms (talent by availability, pace mismatch
>   by rest), strength-of-schedule adjustment, and clutch-situation splits. All ablations
>   so far were main-effect differentials on a linear model, so style and matchup effects
>   are untested rather than disproven.
> - **Obsolete framing:** the "current" state this document describes, including
>   `engineered_features.csv` and the model's expected feature columns, is the pre-rebuild
>   pipeline. The maintained pipeline reads `data/raw` and `data/processed` only through
>   `nba/ingest/readers.py` and builds its 9 features through `nba/features/spec.py`.
>   Backward compatibility with the old feature columns is no longer a constraint.

---

# Future Feature Engineering Improvements

## Overview

Now that we're using the new structured data files (`game_level_features.csv`, `team_level_features.csv`, `player_game_features.csv`, `player_season_features.csv`), we can implement more sophisticated feature engineering that takes advantage of the different data levels and contextual information.

## Proposed Enhancements

### 1. Context-Aware Statistics

#### Rebounds vs Misses Relationship
- **Current**: We use raw rebound totals
- **Improvement**: Calculate rebound rate relative to opponent misses
  - `rebound_opportunity_rate = rebounds / (opponent_fga - opponent_fgm)`
  - Teams that capitalize on misses better will have higher rates
  - This accounts for the fact that more misses = more rebound opportunities

#### Opponent-Adjusted Statistics
- **Current**: Raw statistics without opponent quality consideration
- **Improvement**: Weight statistics by opponent strength
  - Calculate opponent's win rate or point differential
  - Weight team stats: `adjusted_stat = raw_stat * opponent_strength_multiplier`
  - Stats against good teams (high win rate) are more valuable than stats against bad teams

### 2. Multi-Level Feature Integration

#### Game-Level Features (for specific matchups)
- Use `game_level_features.csv` for:
  - Head-to-head historical performance
  - Recent matchup trends
  - Home/away performance in similar matchups

#### Team-Level Features (for overall team strength)
- Use `team_level_features.csv` for:
  - Season-long team averages
  - Offensive/defensive ratings
  - Pace of play
  - Strength of schedule adjustments

#### Player-Level Features (for roster impact)
- Use `player_game_features.csv` and `player_season_features.csv` for:
  - Key player availability (injuries, rest)
  - Recent player performance trends
  - Player matchup advantages
  - Depth/bench strength

### 3. Advanced Feature Engineering Ideas

#### Efficiency Metrics
- **True Shooting Percentage**: Accounts for 2PT, 3PT, and FT efficiency
- **Effective Field Goal Percentage**: Adjusts for 3PT value
- **Pace-Adjusted Stats**: Normalize for game tempo
- **Per-Possession Stats**: More accurate than per-game stats

#### Momentum Features
- **Recent Form**: Last 5, 10, 15 game trends
- **Streak Analysis**: Win/loss streaks and their impact
- **Rest Days Impact**: How rest affects performance (already implemented, can be enhanced)

#### Matchup-Specific Features
- **Style Matchups**: Fast-paced vs slow-paced teams
- **Size Matchups**: Rebounding advantages based on team size
- **Shooting Matchups**: 3PT shooting teams vs interior-focused teams

#### Advanced Team Metrics
- **Net Rating**: Offensive rating - Defensive rating
- **Pythagorean Win Expectation**: Based on points scored/allowed
- **Strength of Schedule**: Adjusted for opponent quality
- **Clutch Performance**: Performance in close games (last 5 minutes, <5 point differential)

### 4. Implementation Priority

**Phase 1 (Quick Wins)**
1. ✅ Remove old `preprocessed_h2h.csv` (completed)
2. Add rebound opportunity rate (rebounds / opponent misses)
3. Add opponent strength weighting to key statistics

**Phase 2 (Medium Complexity)**
1. Integrate player-level features for key players
2. Add pace-adjusted statistics
3. Implement true shooting percentage and effective field goal percentage

**Phase 3 (Advanced)**
1. Full opponent-adjusted statistics
2. Strength of schedule calculations
3. Clutch performance metrics
4. Advanced matchup analysis

## Data Sources by Use Case

### For Overall Team Performance
- **Primary**: `team_level_features.csv` (season averages)
- **Secondary**: `player_season_features.csv` (roster quality)

### For Specific Matchups
- **Primary**: `game_level_features.csv` (historical matchups)
- **Secondary**: `player_game_features.csv` (recent player performance)

### For Context-Aware Features
- **All sources**: Combine game, team, and player data for comprehensive analysis

## Notes

- The current `engineered_features.csv` is generated from `game_level_features.csv` and `TeamStatistics.csv`
- Future versions could generate features from all four processed files
- Consider creating separate feature engineering scripts for different feature types
- Maintain backward compatibility with the model's expected feature columns

