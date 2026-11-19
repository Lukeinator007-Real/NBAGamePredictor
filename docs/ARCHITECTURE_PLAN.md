> **This is the plan the September 2026 rebuild was built to, kept as written.** It is a
> design document, not a report of the shipped build. Every number in it is the plan's own
> measurement from development and validation work, and some differ from what the shipped
> model scored.
>
> For what was actually built and measured, read [REBUILD_NOTES.md](REBUILD_NOTES.md). The
> authoritative figures are in the artifact bundle named by `Back-End/artifacts/CURRENT`.
>
> <!-- docs-truth: metrics-begin holdout log_loss accuracy brier auc ece -->
> Currently `20261119T003555Z_specc08071dc`: holdout log loss 0.6176, accuracy 0.6574,
> Brier 0.2145, AUC 0.7082, ECE 0.0129 on 4,913 games from seasons 2021 to 2024, as of
> 2026-11-19. Those five figures are checked against that bundle's `metrics.json` by
> `Back-End/tests/test_docs_truth.py`, which is the only reason it is safe to quote live
> numbers in a document that is otherwise a record of a plan.
> <!-- docs-truth: metrics-end -->
>
> Two places where the plan and the shipped build diverge, both recorded deliberately:
> `is_playoff` and rotation continuity were pre-registered here and then measured inert
> and dropped, and holdout log loss landed 0.0026 outside the pre-registered 0.605 to
> 0.615 band without being retuned.

---

# NBA Game Predictor - Architecture Plan

Produced by a 9-expert fleet + skeptical reviewers + lead architect (2026-09-08).
All numbers below are MEASURED on this repo, not projected.

## Executive summary

The project's problems are code-inflicted, not data-inflicted, and the fix is smaller and more valuable than the dossier's volume suggests. I re-ran the contested measurements myself rather than arbitrating on assertion, on a walk-forward over 12 test seasons (season_start 2013-2024, regular season only, n=14,237 games, trained from 2000 forward, single fit per season, test opened once).

Measured ladder: always-home acc 0.5668 / logloss 0.6857 / Brier 0.2463. Raw Elo formula (no fitted model) 0.6527 / 0.6186 / 0.2151 / AUC 0.7035. Logistic Elo+rest 0.6579 / 0.6160. Logistic Elo+rest+PLAYER LAYER 0.6683 / 0.6079 / 0.2103 / AUC 0.7194. The player layer is worth -0.0081 logloss with a paired per-season SE of 0.0012 — roughly seven sigma, the single largest legitimate gain available, and it is exactly the user's core ask. Everything else the old pipeline tried to do is noise or leakage: adding season-to-date net rating, four-factor differentials and 10-game form on top of the player layer moves logloss by -0.0007 (SE 0.0004), i.e. about one-tenth of the player layer's contribution.

Two findings change the architecture. First, the player layer needs ZERO Basketball-Reference data. Every rating I used (minutes-weighted shrunk Game-Score-per-36, plus-minus-per-36, availability share, rotation depth, minutes HHI) comes from raw/PlayerStatistics.csv box scores with strict shift(1). That deletes the personId-to-BBRef-slug crosswalk from the critical path, and with it an entire leakage family and a 6-10% name-matching failure mode. Second, the deployment gap is small if availability is modelled as a SOFT weight rather than a binary flag: weighting each player by (projected minutes x prior-5-game participation rate) scores logloss 0.6103 versus 0.6095 with oracle post-tipoff knowledge of who actually played. The oracle is worth 0.0008. That refutes the reviewer's claim that ~42% of the player-layer gain is unattainable live, and it means we can ship the honest number.

Three more measured resolutions. Logistic regression BEATS regularized depth-3 XGBoost by 0.0028 logloss (SE 0.0006) on identical features — ship the linear model. Platt scaling on the immediately-prior season helps (0.6093 vs 0.6106 uncalibrated on the same protocol); isotonic HURTS on one season (0.6140) and still hurts on three (0.6113) — the model is systematically overconfident by 1.5-3.3 points in every bin above 0.35 (ECE 0.0245) and Platt is the correct fix. Recency weighting at a 6-season half-life gives a further 0.0008.

The build is therefore: one read-only ingest layer keyed on gameId-derived season, one player-game index, one pure `build_matchup_vector(home_state, away_state, spec)` used identically by training and serving (which makes D1 structurally inexpressible), a ~15-feature regularized logistic with Platt calibration, exact additive log-odds contributions for the explanation layer, and a state-artifact store so the API never opens a CSV. Preserve a correct, calibrated, explainable model over a complicated one.

## Realistic target

MEASURED, not projected. Protocol: walk-forward by season, train on all regular-season games from season_start 2000 up to but excluding the test season, single fit, test season scored once, no test-set model selection, no eval_set. Twelve test seasons (2013-2024), 14,237 regular-season games, features strictly shift(1).

Ladder (mean over test seasons):
- always-home: acc 0.5668, logloss 0.6857, Brier 0.2463
- raw Elo formula, no fitted model: acc 0.6527, logloss 0.6186, Brier 0.2151, AUC 0.7035
- logistic on Elo + rest: acc 0.6579, logloss 0.6160, Brier 0.2138, AUC 0.7085
- logistic on Elo + rest + PLAYER LAYER (deployable availability): acc 0.6683, logloss 0.6079, Brier 0.2103, AUC 0.7194
- the same with Platt calibration and 6-season-half-life recency weighting: logloss ~0.6093 on the stricter train<s-1 protocol that reserves a calibration season, acc ~0.667

THE HONEST SHIP TARGET: accuracy 0.66-0.67, logloss 0.605-0.615, Brier 0.208-0.215, AUC 0.715-0.720, ECE below 0.020 after Platt, against a per-fold always-home floor that will sit between 0.543 and 0.593 depending on the season. Expect a per-season logloss standard deviation of about 0.018, so the standard error on a single test season is roughly 0.011 and any two configurations within ~0.012 mean logloss are tied — take the simpler one.

What that buys, stated plainly: the player layer is worth about +1.0 accuracy point and -0.0081 logloss over Elo+rest (paired SE 0.0012, ~7 sigma). Rest and back-to-backs are worth about -0.0026 logloss. Season-to-date team efficiency, four factors, and recent form together are worth -0.0007 logloss (SE 0.0004) — real but roughly a tenth of the player layer; they earn their place on the explanation panels, not on the model's résumé. Post-tipoff oracle knowledge of who actually played is worth a further -0.0008, so the deployment gap is small and we can quote the live number.

WHAT WOULD BE A LIE. Any out-of-sample accuracy at or above 0.72 on a full season is a leakage bug, not a result, and must be investigated with the constancy detector and the as-of assertion before it is reported to anyone. The old pipeline's shipped 0.6588 was roughly 2 points of season-aggregate leakage plus 0.4 points of best-of-5 test-set selection on top of a ~0.626 true signal. The structural ceiling is the sportsbook closing line, generally cited in the high-60s to ~70% straight-up with logloss around 0.59-0.61 — I have no odds data in this repo to verify that, and I flag it as an expectation band rather than a measurement. The gap between us and the book is almost entirely same-day injury and rest news that exists in no file here. Say that in the UI.

## Ground truth (the build must respect these)

- SEASON: gameId is 8 chars for all 72,304 games. Digit 0 = class ('1' preseason 1,873, '2' regular 65,957, '4' playoffs 4,441, '5' play-in 31, '6' cup final 2 — I re-verified these counts). Digits 1-2 = season START year: yy>=46 -> 1900+yy else 2000+yy. This is exact. NEVER derive season from a date: gameDate.dt.year is right for only 37.3% of games, and the month>=8 rule breaks on the 164 COVID-bubble games.
- PLAYER->TEAM JOIN IS EXACT. I measured it on the full file: merging raw/PlayerStatistics.csv to raw/TeamStatistics.csv on (gameId, UPPER(city)|UPPER(name)) matches 1,639,236 / 1,639,236 = 100.0000%, zero unmatched, zero fan-out. Name-only (gameId, UPPER(teamName)) is also 100.0000% with zero fan-out. The processed player_game_features.csv stores playerteamName UPPERCASE while game_level_features.csv stores it Title Case — that single case mismatch is why all 108 player_* columns in engineered_features.csv are constant 0.0.
- BOX-SCORE COMPLETENESS BOUNDARY IS season_start 1985, NOT 1996/1997. I measured per-season max-null across FGA/FTA/ORB/DRB/TOV/3PA in TeamStatistics.csv: 0.93 in 1984, 0.0000 in 1985 and every season after (max 0.0014 across all of 1985-2025). Non-preseason rows from 1985: 99,052 team-games / 49,526 games. From 1996: 74,106 / 37,053.
- PLAYER PLUS-MINUS BOUNDARY IS season_start 1996. I measured the share of team-games where plusMinusPoints is constant across all players who played: 1.0000 for every season 1985-1995 (it is the team point differential copied onto every row) and 0.0017 in 1996, 0.0000 from 1997. Any per-player impact metric is fabricated before season_start 1996.
- numMinutes MM.SS ENCODING EXISTS ONLY FROM season_start 2021. I measured the fractional-part share of non-null numMinutes per era in PlayerStatistics.csv: 0.0000 for 1946-2020 in every bucket, 0.3004 for 2021-2026, with a hard wall at 0.600 (81 rows exactly at 0.60). Decode as floor(m)+(m-floor(m))*100/60 — it is the identity on integers so apply it unconditionally to PlayerStatistics, but NEVER to TeamStatistics.numMinutes, which is clean integer team minutes taking only {240,265,290,315,340} with zero values below 200 in the non-preseason 1996+ set.
- numMinutes GUARDS: 3 negative values (min -5.0), 9 values >70 (max 96.0), 163,548 nulls (DNP marker), 103,116 explicit zeros. Clip to [0,70]. Decoded player minutes per team-game sum to a median of 235.0, not 240 — always normalise minute shares by that game's own observed team sum, never by a hardcoded 240.
- HOME-WIN BASE RATE IS NON-STATIONARY AND 0.5532 IS NOT A UNIVERSAL FLOOR. I measured regular-season, scored games: 0.6000 (ss>=1985), 0.5872 (ss>=1996), 0.5856 (ss>=2000), 0.5738 (ss>=2010), 0.5653 (ss>=2015), 0.5516 (ss>=2020). Per season: 2018=0.5927, 2019=0.5515, 2020=0.5435, 2021=0.5439, 2022=0.5805, 2023=0.5431, 2024=0.5446. The floor MUST be recomputed on each walk-forward fold's own test season.
- TIMESTAMPS CRASH pandas BY DEFAULT. raw/Games.csv has 1 row with a UTC offset ('2025-10-06 20:00:00-04:00', gameId 12500014) and raw/PlayerStatistics.csv has 45 such rows across 2 gameIds (12500014 and 22500160, a real regular-season game). Plain pd.to_datetime raises 'Mixed timezones detected'. Parse as pd.to_datetime(s.astype(str).str.slice(0,19), format='ISO8601') to keep everything naive-local; do NOT use utc=True, which would shift only those 2 games by 4-5h and corrupt their rest-day diffs.
- FOUR POISONED ROWS, TWO GAMES, ONE FILTER. gameId 22400627 (Jazz/Wizards 2025-03-19) and 22400988 (Magic/Spurs 2025-04-01) have homeScore=0 and awayScore=0, carry a fabricated real teamId in `winner`, and are the only 2 of 72,304 games with no PlayerStatistics rows at all. Requiring homeScore>0 AND awayScore>0 removes both.
- THE PLAYER LAYER NEEDS NO BASKETBALL-REFERENCE DATA. All measured player-layer gain came from raw/PlayerStatistics.csv box scores alone. There is genuinely no id bridge (personId is an NBA integer, player_id is a BBRef slug like 'curryst01', intersection is empty), name matching tops out around 94% of player-seasons, and every BBRef season table is a full-season aggregate and therefore a lookahead hazard. The crosswalk is optional enrichment, not a dependency.
- AVAILABILITY AS A SOFT WEIGHT CLOSES THE DEPLOYMENT GAP. Weighting by (projected minutes x prior-5-team-game participation rate) scored logloss 0.6103; substituting oracle post-tipoff participation scored 0.6095. The projected and oracle availability shares correlate only 0.31, which tells you the value is in the minutes-weighted talent term, not in guessing tonight's inactives. There is no injury or inactive feed anywhere in data/raw.
- CHEMISTRY IN THE CAUSAL SENSE IS NOT DERIVABLE. raw/PlayerStatistics.csv has 35 columns of per-game box-score totals; there is no stint, lineup, substitution, period, or on/off field in any file in data/raw or data/processed. True five-man lineup ratings and on/off differentials cannot be computed at any cost.
- THE PROCESSED CSVs ARE A SUBSET, NOT AN UPGRADE. game_level_features.csv is a lossless 1:1 pass-through of TeamStatistics.csv but drops FGA/FTA/3PA/ORB/DRB, so possessions and four factors cannot be built from it. player_game_features.csv is a column subset of PlayerStatistics.csv that additionally drops names, gameType and any team id, and uppercases the team nickname. team_level_features.csv holds 143 rows whose abbreviation is the literal 'NAN' (League Average rows fanned out by an unfiltered merge) and has no teamId. player_season_features.csv collapses traded players by taking an UNWEIGHTED MEAN across the combined nTM row and each per-team row, producing impossible values (abdulta01 2000: g=40.67 when he played 61). We read the raw files and preserve all four processed files untouched.
- DEPLOYED LEAKAGE IS NARROWER THAN D3 IMPLIES. saved_models/feature_columns.pkl holds 442 features = 221 per side = 126 rolling + 94 season_ + 1 days_rest. All 600 roster_* and all 108 player_* columns are constant 0.0 in engineered_features.csv and were dropped by the model's nunique()>1 filter before training. So the roster family leaks nothing because it contains nothing, and the user's core ask is not 'crude' — it is entirely absent from the shipped model. Only the 188 season_* columns leak, worth about +2.0 accuracy points.

## Dropped (infeasible or leaky)

- Star-availability from a declared inactive list (data-audit R6d, nba-domain F14 option 1): no injury, inactive, or roster-declaration table exists in data/raw. PlayerStatistics contains only players who appeared, so 'absent from the box score' cannot be distinguished from 'not on the roster' before tipoff. REPLACED by the soft participation-rate weight, which I measured to capture ~90% of the oracle gain.
- Any player-level feature before season_start 1996: plusMinusPoints is verifiably the team point differential copied onto every player row (100.0% constant within team-game for every season 1985-1995). A minutes-weighted impact metric there reduces to a constant times total minutes.
- Deep-history (pre-1985) modelling with box-score features: FGA/FTA/ORB/DRB/TOV/3PA are 93-100% null before 1985. Only points/scores/margin exist. Not worth a second model.
- team_level_features.csv entirely: 143 rows carry the literal string 'NAN' as abbreviation (League Average rows), it has no teamId column, and every row is a completed-full-season aggregate — the direct source of the D3 lookahead. Nothing in it is needed once season-to-date expanding stats exist.
- TeamStatistics 'rich detail' columns (benchPoints, pointsInThePaint, pointsFastBreak, pointsSecondChance, pointsFromTurnovers, q1-q4Points, biggestLead, biggestScoringRun, leadChanges, timesTied, timeoutsRemaining, seasonWins, seasonLosses) as a model layer or as a second model: populated for only 1,802 games (season_start 2024-2025 plus 4 stray 2007-2008 rows). Too thin to fit anything on. Permitted ONLY as an optional 2024+ display panel that degrades to absent. coachId is 100% null and is dropped from every schema.
- arenaId as venue identity, neutral-site detection, travel distance and timezone features: Games.csv uses '0' as an unknown sentinel on 12,978 games (18.5% unusable with nulls), a home franchise carries multiple arenaIds, there is no arena-name or coordinate table anywhere, and I accept the measured finding that travel/timezone add zero incremental value once rest and back-to-backs are present (and slightly degrade the full player model). Travel is display-only at most.
- The truncation-invariance test as the leakage guard (leakage R4): it cannot catch the leak it was prescribed for. create_comprehensive_features receives the season tables as separate arguments, so truncating the game list leaves them untouched and the currently-leaking pipeline passes every column. REPLACED by a provenance rule plus the two-pass within-team-season constancy detector.
- The `shap` package: not installed, and unnecessary. For the shipped logistic model, contribution_j = beta_j * (x_j - mean_j)/sd_j is exact and sums to logit(p) - intercept. If a tree challenger ever wins, xgboost's native Booster.predict(pred_contribs=True) is the same exact TreeSHAP in C++ with no new dependency.
- SHAP/contribution bars expressed in probability units: attributions are additive only in log-odds. Probability-unit deltas do not sum to (p - p_base) through the logistic link, so a waterfall drawn in probability units visibly fails to reconcile with the headline — which destroys the exact honesty the panel exists to provide. Bars are log-odds; a probability delta may be shown as secondary text with an explicit 'these do not sum' note.
- Isotonic calibration: I measured it. Fit on the prior season it gives logloss 0.6140 versus 0.6106 uncalibrated; pooled over three prior seasons it is still 0.6113. Platt on the prior season gives 0.6093 and wins.
- XGBoost as the primary model: I measured regularized depth-3 XGBoost at logloss 0.6106 versus logistic 0.6079 on identical features, a paired difference of +0.0028 with SE 0.0006. Deeper configurations are catastrophically miscalibrated. XGBoost survives only as a challenger that must beat logistic on the validation seasons by more than one paired SE.
- The bref_season(month>=7) rule: it misassigns all 171 COVID-bubble games to the wrong season and pushes the July-2021 Finals into 2022. The gameId decode is exact; no date heuristic is used anywhere.
- Chemistry as on/off net rating, five-man lineup ratings, or pairwise plus-minus with a player on vs off: no stint, lineup, substitution, or possession-level table exists. player_season_features.on_court_plus_minus_per_100_poss has no off-court counterpart so it cannot be differenced. We ship rotation continuity and label it as rotation continuity.
- A four-state availability chip (active/questionable/out/unknown) in the UI: three of those four states have no data source. The UI shows a projected rotation weight plus a user 'mark out' override, and says so.
- matchup.venue name and matchup.neutralSite in the API contract: no arena-name lookup table exists and arenaId is 34% missing on recent games. Only hometeamCity is reliable.
- Head-to-head 'at this venue' splits: same arenaId problem, and the split is emptiest for exactly the recent meetings a user would look at.
- The personId -> BBRef player_id crosswalk as a build dependency (data-audit R7, player-model R1, explainability R2, backend-arch R13): descoped to optional Phase 2 enrichment. The measured player layer needs none of it, the join is name-based and tops out near 94% of player-seasons, its 27 ambiguous (name, season) pairs and 4 corrupted source names (personId 1629048 stored as firstName 'ga'; Kenyon Martin Jr. vs 'KJ Martin'; Nigel Hayes-Davis; Fanbo Zeng name-order flip) need a hand-maintained override table, and every downstream BBRef metric is a full-season aggregate.
- Basketball-Reference scraping: robots.txt sets Crawl-delay 3 and explicitly Disallows */gamelog/, */splits/, */on-off/, */lineups/, */shooting/ — precisely the per-game pages that would be wanted.
- gunicorn: requires fcntl and does not run on Windows. Use waitress.
- Parquet artifacts as specified: neither pyarrow nor fastparquet is installed. Ship .pkl/.csv artifacts, or install pyarrow deliberately as a named dependency.
- The nightly delta validation thresholds as specified (auto-update R7): the [0.40,0.70] home-win band fires on pure binomial noise with probability 0.20-0.48 on a typical 8-12 game slate, and the '<2% quarantined' rule aborts on a single postponement. The 235-minute lower bound rejects 28% of legitimate team-games. Guards ship with plumbing only; thresholds are calibrated by replaying 90 days of history before being armed.
- %DATE% in a .cmd log path and 'tee' in cmd.exe: %DATE% expands to 'Tue 09/08/2026' (space and slashes, invalid path) and cmd.exe has no tee. The Python entry point writes its own log.
- Recharts / MUI X Charts / any chart library on the frontend: React installed is 19.2.3, Recharts 2.x needs --legacy-peer-deps and Recharts 3 pulls the d3 cluster for four static charts. Five hand-rolled inline SVGs at 40-90 lines each, 0KB added.
- 0.5532 as the model's benchmark: it is the base rate of the 7,359-game 2020-07-30..2025-12-07 all-gameType window only. Every metric is reported against the test fold's own always-home rate.

## Feature spec

### Team strength (Elo)

**Features:** elo_home, elo_away, elo_diff = elo_home + 65 - elo_away, elo_p = 1/(1+10**(-elo_diff/400)). K=20, HFA=65, MOV multiplier ((|MOV|+3)**0.8)/(7.5+0.006*signed_elo_diff), between-season regression elo = 1505 + 0.75*(elo-1505). Model consumes elo_diff; elo_p is carried as a monotone prior and as the baseline-ladder rung.

**Sources:** raw/TeamStatistics.csv (gameId, gameDateTimeEst, teamId, opponentTeamId, home, teamScore, opponentScore) or equivalently raw/Games.csv (homeScore, awayScore, hometeamId, awayteamId). Note winner in Games.csv is a teamId, never a 0/1 flag — compare it to hometeamId or just use homeScore>awayScore.

**Leakage control:** Single sequential pass in (dt, gameId) order. The rating attached to game i is stored BEFORE the update is applied. Test asserts the stored value equals a rating recomputed from games 1..i-1 only. Never sort by gameId as a chronological proxy — it has 2,035 date-order violations.

### Player talent, minutes-weighted (the core ask)

**Features:** Per player, career expanding with shift(1): cum_min, cum_gs, cum_pm. gs36 = 36*(cum_gs + 400*8.0/36)/(cum_min + 400); pm36 = 36*cum_pm/(cum_min + 400). Per team-game with weight w = exp_min * part: team_talent = sum(w*gs36)/sum(w); team_pm = sum(w*pm36)/sum(w). Model consumes D_talent and D_pm as home-minus-away. Game Score = PTS + 0.4*FGM - 0.7*FGA - 0.4*(FTA-FTM) + 0.7*ORB + 0.3*DRB + STL + 0.7*AST + 0.7*BLK - 0.4*PF - TOV.

**Sources:** raw/PlayerStatistics.csv columns personId, gameId, gameDateTimeEst, playerteamCity, playerteamName, numMinutes, points, assists, blocks, steals, fieldGoalsAttempted, fieldGoalsMade, freeThrowsAttempted, freeThrowsMade, reboundsDefensive, reboundsOffensive, foulsPersonal, turnovers, plusMinusPoints. teamId resolved by merging on (gameId, UPPER(playerteamCity)|UPPER(playerteamName)) against raw/TeamStatistics.csv — measured 100.0000% on all 1,639,236 rows with zero fan-out. NO Basketball-Reference data is used.

**Leakage control:** shift(1) inside groupby(personId) sorted by (dt, gameId), so a player's rating for game i uses only games 1..i-1. K=400-minute shrinkage toward a league prior prevents a 12-minute career from producing a +130 rating. Restricted to season_start >= 1996: before that plusMinusPoints is 100.0% constant within team-game and gs36 would be the only real signal. Guard: assert the within-(gameId, teamId) nunique of plusMinusPoints exceeds 1 on >=95% of team-games in the training window.

### Availability and expected minutes

**Features:** Per (teamId, season_start), pivot decoded minutes and a played flag onto the team's own game calendar with fillna(0), then exp_min = minutes.shift(1).rolling(5, min_periods=1).mean() and part = played.shift(1).rolling(5, min_periods=1).mean(). Weight w = exp_min * part. avail_share = sum(w)/sum(exp_min). Model consumes D_avail_share.

**Sources:** Same player-game index; the calendar comes from data/interim/team_games.pkl.

**Leakage control:** SOFT weighting, not a binary flag, and everything is shift(1) on the TEAM calendar (rolling on the player's own game sequence skips his missed games and makes an injured player look like a starter). This is the deployable definition: I measured logloss 0.6103 with it versus 0.6095 substituting post-tipoff actual participation, so the oracle is worth 0.0008. The oracle variant may be computed for diagnostics but MUST never enter the serving vector — training on information the model can never have is a second D1-class defect. There is no injury feed anywhere in data/raw; the UI exposes a manual override instead.

### Rotation shape (depth and concentration)

**Features:** n_rot = count of players with w >= 10; hhi = sum((w/sum(w))**2) over the projected rotation. Model consumes D_n_rot and D_hhi. Measured distributions to sanity-check against: median n_rot 8, mean hhi 0.123.

**Sources:** Same rollup as the availability family.

**Leakage control:** Derived entirely from shift(1) team-calendar rolling means. Note the reviewer-corrected fact that a '>=15 minutes over the prior 10 games' threshold selects only 7-9 players, not 8-10 — the >=10-minute threshold used here was chosen against the measured distribution, not by intuition.

### Rest and schedule

**Features:** rest_c = clip(rest_days, 0, 6) with NaN at season boundaries filled to 6; b2b = rest_days <= 1. Model consumes D_rest_c and D_b2b. Display-only: games_in_last_4, games_in_last_7.

**Sources:** data/interim/team_games.pkl (dt per team appearance, season_start from gameId).

**Leakage control:** Purely schedule-derived and known before tipoff. The clip is required because the effect reverses past +2 days (rust): rest differential +2 gives a 0.633 home win rate, +3 gives 0.561. Computed on the full history, not inside a pre-filtered slice — the current code computes diff() inside the already-filtered frame and fills every team's first game with a constant 3.

### Team form and efficiency (small model weight, large explanation weight)

**Features:** Within (teamId, season_start): std_net, std_ortg, std_drtg, std_eFG, std_TOVpct, std_ORBpct, std_FTr as X.shift(1).expanding(min_periods=3).mean(); r10_pd = point_diff.shift(1).rolling(10, min_periods=5).mean(). Model consumes only D_std_net. Everything else is display. Possessions = FGA + 0.44*FTA - 1.07*(ORB/(ORB+opp_DRB))*(FGA-FGM) + TOV, rates on pace_poss = (poss+opp_poss)/2.

**Sources:** raw/TeamStatistics.csv only, self-merged on (gameId, opponentTeamId) <-> (gameId, teamId) for the opponent side. data/processed/game_level_features.csv CANNOT supply these — it lacks FGA, FTA, 3PA, ORB and DRB. data/processed/team_level_features.csv is never read.

**Leakage control:** shift(1) before expanding, reset at (teamId, season_start), so a team's opening night does not carry last season's playoffs. Be honest about the value: on top of Elo+rest+player these moved logloss by -0.0007 with SE 0.0004. Requires season_start >= 1985 (measured max-null 0.93 in 1984, 0.0000 from 1985). Filter numMinutes >= 200 before any per-possession rate.

### Context flags

**Features:** is_playoff and is_playin from the gameId class digit ('4' and '5'). Home advantage differs materially: 0.6164 regular season, 0.6447 playoffs, 0.6774 play-in — though play-in is only 31 games and cannot support its own coefficient, so fold it into is_playoff or drop it.

**Sources:** gameId digit 0. NEVER the gameType string — it is null for all 293 regular-season games of 2025-26, carries three different labels for the in-season tournament, and 67 of its 360 nulls are actually preseason.

**Leakage control:** Known at schedule time. Preseason (class '1') is excluded from training and from every rolling window; exhibition opponents (teamIds 15016, 50013, 50014, 15018) disappear with it.

### Rotation continuity (gated, and NOT called chemistry)

**Features:** continuity = mean over all pairs in the projected top-8 of the count of prior same-season games in which both logged >= 5 minutes, DIVIDED BY the team's games played to date. Normalisation is mandatory: the raw count mechanically increases with games elapsed. Residualising on team game index raises its correlation with point differential from +0.063 to +0.116 with a clean monotone win-rate gradient (0.437 to 0.551 across quintiles).

**Sources:** The player-game index; accumulate a pairwise co-appearance counter game by game over the team calendar.

**Leakage control:** Prior games only. SHIPS ONLY IF it improves validation-season logloss with the availability block already present — it plausibly measures the same thing (the best eight guys stayed healthy and in the rotation) that D_avail_share and D_n_rot already encode. Label it 'rotation continuity' in the UI. True chemistry is not derivable: there is no stint, lineup, substitution or on/off column in any file, so five-man lineup ratings and on/off differentials are impossible at any cost, and the UI must say so in its 'what the model does not know' panel.

## Build order

### Step 1 - Scaffold, read-only guard, and the exact season/class decoder

Depends on: nothing

Files:
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/paths.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/config.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/ids.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/tests/test_ids.py`

Create the package plus data/interim/ and artifacts/ (both new, both empty). paths.py exports RAW, PROCESSED, INTERIM, ARTIFACTS and a guard `assert_writable(path)` implemented as `RAW.resolve() not in path.resolve().parents and PROCESSED.resolve() not in path.resolve().parents` on casefolded paths (never startswith — it is case-sensitive on Windows and prefix-matches siblings like data/raw_backup). Also protect Back-End/data/engineered_features.csv, which sits at data/ not under raw/. ids.py: `decode_gameid(series) -> (season_start, game_class)` where s=str.zfill(8), yy=int(s[1:3]), season_start = 1900+yy if yy>=46 else 2000+yy, game_class=s[0]; and `parse_dt(series) = pd.to_datetime(s.astype(str).str.slice(0,19), format='ISO8601')`. Test asserts: all 72,304 gameIds are 8 chars; class counts are exactly {'2':65957,'4':4441,'1':1873,'5':31,'6':2}; season_start for gameId prefix '215' spans 2015-10-27..2016-04-13 with 1,230 regular-season games; parse_dt produces zero NaT on Games.csv and on PlayerStatistics.csv. Add a CI grep that fails on any `.dt.year` applied to a game date anywhere in nba/.

### Step 2 - Read-only loaders with a base+delta seam

Depends on: [1]

Files:
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/ingest/readers.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/tests/test_readers.py`

load_games(), load_team_stats(), load_player_stats(), each with an explicit usecols allowlist (never a blocklist — that is how the 2024-only rich-detail columns creep back in). Each reads the frozen base from data/raw/ then, if data/updates/delta/CURRENT exists, applies delete-then-insert at gameId granularity: touched=set(delta.gameId); out=concat([base[~base.gameId.isin(touched)], delta]). Upsert-only dedup cannot express a removed row and would strand stale player rows forever, so do not use drop_duplicates for this. Each loader attaches season_start and game_class from step 1 and parses dates with parse_dt. Create data/updates/delta/ empty today; no network code. Rule enforced in CI: nothing outside readers.py calls pd.read_csv on a path under data/raw or data/processed, with an explicit exemption list for the two existing diagnostic scripts. Assert post-load uniqueness: Games on gameId, TeamStatistics on (gameId,teamId) with exactly 2 rows per game, PlayerStatistics on (personId,gameId).

### Step 3 - Team-game spine with quality gates

Depends on: [2]

Files:
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/features/spine.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/tests/test_spine.py`

Build data/interim/team_games.pkl, one row per (gameId, teamId). Columns from raw/TeamStatistics.csv: gameId, dt, teamId, teamCity, teamName, opponentTeamId, home, win, teamScore, opponentScore, FGA, FGM, 3PA, 3PM, FTA, FTM, ORB, DRB, TOV, AST, STL, BLK, numMinutes, plusMinusPoints. Merge Games.csv on gameId for homeScore/awayScore/attendance. Gates, in order: keep game_class in {'2','4','5','6'} (drops 1,873 preseason + exhibitions); require homeScore>0 and awayScore>0 (drops the two placeholder games 22400627 and 22400988 that carry a fabricated winner); require season_start>=1985 for the team panel. Derive point_diff, poss = FGA + 0.44*FTA - 1.07*(ORB/(ORB+opp_DRB))*(FGA-FGM) + TOV via a self-merge on (gameId, opponentTeamId)<->(gameId, teamId), ortg/drtg on pace_poss=(poss+opp_poss)/2, eFG, TOV%, ORB%, FTr. Filter numMinutes>=200 before any per-possession rate. Drop plusMinusPoints (it equals point_diff on 99.2% of rows). Assertions: 99,052 team-game rows / 49,526 games at ss>=1985; exactly 2 rows and exactly one home=1 per gameId; max-null across the four-factor inputs < 0.002.

### Step 4 - Elo module (the team-strength backbone)

Depends on: [3]

Files:
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/features/elo.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/tests/test_elo.py`

One sequential pass over games sorted by (dt, gameId) — NEVER by gameId, which has 2,035 date-order violations. Init 1505; at a team's first game of a new season regress elo = 1505 + 0.75*(elo-1505). Per game: d = elo_home + HFA - elo_away with HFA=65; p = 1/(1+10**(-d/400)); mult = ((abs(MOV)+3)**0.8)/(7.5+0.006*(d if home won else -d)); delta = K*mult*(y-p) with K=20; store elo_home and elo_away BEFORE applying the update, then apply. Emit elo_home, elo_away, elo_diff = elo_home+HFA-elo_away, and elo_p as the raw formula probability. Run over all non-preseason classes so ratings stay current through playoffs. Tests: the stored rating for game i must equal the rating computed from games 1..i-1 only; the raw elo_p must reproduce acc 0.6527 / logloss 0.6186 on regular-season seasons 2013-2024; HFA=65-70 must beat HFA=100. Persist the final ratings dict into the artifact bundle — the API needs pre-game ratings for tonight, which no historical row contains.

### Step 5 - Rest and schedule density

Depends on: [3]

Files:
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/features/rest.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/tests/test_rest.py`

Per team, over the union of home and away appearances sorted by (dt, gameId), within (teamId, season_start): rest_days = dt.diff().days with NaN at the season boundary; rest_c = clip(rest_days, 0, 6) filled with 6 (the raw effect is non-monotonic — home rest of 3 days gives a 0.596 win rate but 5+ days gives 0.544, so the clip is load-bearing); b2b = (rest_days <= 1); games_in_last_4 and games_in_last_7 as trailing calendar-day counts. Model consumes only D_rest_c and D_b2b; the density counts are display-only (they measured zero incremental value once rest and b2b are present, but the raw gradient — away team on 3-in-4 gives a 0.601 home win rate versus 0.553 on 1-in-4 — is excellent explanation material). Test: no team's first game of a season gets a 200-day rest value.

### Step 6 - Player-game index with leak-free per-player ratings

Depends on: [3]

Files:
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/features/player_index.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/tests/test_player_index.py`

Build data/interim/player_games.pkl from raw/PlayerStatistics.csv, filtered to season_start>=1996 and game_class in {'2','4','5','6'}. Resolve teamId by merging on (gameId, UPPER(playerteamCity)|UPPER(playerteamName)) against the same key from the team spine — I measured this at 100.0000% with zero fan-out; assert it, do not hope for it. Decode minutes: mins = floor(m) + (m-floor(m))*100/60, then clip(0,70), then fillna(0); set played = (decoded minutes before fillna) > 0. Game Score = PTS + 0.4*FGM - 0.7*FGA - 0.4*(FTA-FTM) + 0.7*ORB + 0.3*DRB + STL + 0.7*AST + 0.7*BLK - 0.4*PF - TOV. Sort by (personId, dt, gameId) and compute career expanding sums with shift(1): cum_min, cum_gs, cum_pm (plus-minus counted only on games played). Shrink toward the league mean: gs36 = 36*(cum_gs + K*LG/36)/(cum_min + K) with K=400 minutes and LG=8.0 Game Score per 36; pm36 = 36*cum_pm/(cum_min + K). Without shrinkage gs36 ranges to +/-130 on players with almost no minutes. Assertions: teamId non-null on 100% of rows; the within-(gameId,teamId) nunique of plusMinusPoints must exceed 1 on at least 95% of team-games (this passes from 1996 and fails outright for every season <=1995, and it is the guard that a plain nunique()<=1 check would miss).

### Step 7 - Minutes-weighted, availability-aware team rollup — the user's core ask

Depends on: [6]

Files:
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/features/rotation.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/tests/test_rotation.py`

For each (teamId, season_start), build the team's game calendar ordered by (dt, gameId) and pivot two matrices over it: decoded minutes and a played flag, reindexed onto the calendar with fillna(0) so a missing player row counts as zero rather than being skipped. Roll on the TEAM calendar, never the player's own game sequence — rolling on the player's own games silently omits the games he missed and makes an injured player look like a full-time starter. exp_min = minutes.shift(1).rolling(5, min_periods=1).mean(); part = played.shift(1).rolling(5, min_periods=1).mean(). Keep players with exp_min > 0.5. Weight w = exp_min * part — a SOFT availability weight, which is the single design choice that closes the deployment gap (measured logloss 0.6103 soft-projected versus 0.6095 with post-tipoff oracle participation). Then per (gameId, teamId): tal = weighted mean of gs36 by w; pmw = weighted mean of pm36 by w; avail = sum(w)/sum(exp_min); n_rot = count of w >= 10; hhi = sum((w/sum(w))**2). Also emit the oracle variants (w = exp_min * played) for backtest diagnostics ONLY — never into the serving feature vector. Assertions: minute shares normalise against the game's own observed sum (median 235.0, never 240); output covers 68,226 of 69,064 team-games for ss>=1998, with the shortfall confined to each team's first game of its first season; hhi mean about 0.123; median n_rot about 8.

### Step 8 - Season-to-date team efficiency (small model value, large explanation value)

Depends on: [3]

Files:
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/features/team_form.py`

Within (teamId, season_start) sorted by (dt, gameId): std_X = X.shift(1).expanding(min_periods=3).mean() for net rating, ortg, drtg, eFG, TOV%, ORB%, FTr; and r10_pd = point_diff.shift(1).rolling(10, min_periods=5).mean(). The shift(1) BEFORE the expanding/rolling is the entire discipline — the existing pipeline already gets this right for its rolling block and it must stay right. Be honest in the code comment about what these are worth: added on top of Elo+rest+player they moved logloss by -0.0007 with SE 0.0004. Feed only D_std_net into the model; route the rest to the explanation panels. This step also permanently replaces the 188 leaking home_season_*/away_season_* columns, and team_level_features.csv is never read again.

### Step 9 - FeatureSpec and the single pure builder

Depends on: [4, 5, 7, 8]

Files:
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/features/state.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/features/spec.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/features/assemble.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/tests/test_assemble.py`

Frozen dataclasses TeamState (team_id, as_of, season_start, games_played, elo, rest_days, b2b, roster: RosterState, form: Mapping) and RosterState (tuple of PlayerSlot: person_id, exp_min, part, gs36, pm36, is_forced_out). MatchupContext(game_date, home: TeamState, away: TeamState, game_class). build_matchup_vector(ctx, spec) -> FeatureVector is the ONLY producer of model input, in training and in serving. Hard invariants, each a test: it imports no file reader and touches no module global; column order comes from spec.names, never dict iteration; every TeamState carries as_of and the builder asserts every contributing source record is strictly earlier; ctx.home and ctx.away are separate objects so D1's failure mode is not expressible. FeatureSpec declares per feature: name, dtype, group, null_policy in {REQUIRED, ALLOW_NAN, IMPUTE_PRIOR with the prior stored in the spec, never a literal in code}, and valid_range. Delete every `else: value = 0` in the codebase and add a CI grep for it. Swap-symmetry test: with the home-court term zeroed, p(A vs B) + p(B vs A) must equal 1 within tolerance, and every differential feature must be exactly negated — this fails instantly on the current code, which is the point.

### Step 10 - Leakage guard rails as pytest, wired into CI

Depends on: [9]

Files:
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/tests/test_no_leakage.py`

Four tests. (a) AS-OF ASSERTION: materialise the max source-game date behind every feature during construction and assert it is strictly less than the row's own tipoff. This is the structural guard and it subsumes truncation-invariance. (b) TWO-PASS CONSTANCY DETECTOR: on the long team-game frame (single teamId per row), assert no feature is constant within more than 5% of (teamId, season_start) groups. Run it once on the wide frame grouped by h_teamId over h_* columns and again by a_teamId over a_* columns — the single-pass form silently passes 94 of the 188 leaking season_* columns because the away opponent varies within a home team-season. Verified to flag 94/94 home_season_, 94/94 away_season_, 600/600 roster_ and 0/252 rolling on the existing artifact. (c) SHUFFLED-LABEL CONTROL: permute y_train only, keep features and folds, assert accuracy < base_rate + 0.02 and logloss > 0.68 (a clean pipeline reproduces exactly the base rate). (d) NO-CONSTANT-COLUMN gate: fail the build if any shipped feature has nunique() <= 1, if any join match rate falls below its declared threshold (1.0 for the player-team join, no exceptions), or if any column is more than 50% imputed. Print a per-group table of {n_cols, n_constant, n_null, imputed_fraction} in the run log. PROVENANCE RULE, enforced by review not code: no feature may derive from a table whose row is a completed-period aggregate covering the period containing the game being predicted.

### Step 11 - Walk-forward training, Platt calibration, and the baseline ladder

Depends on: [9, 10]

Files:
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/train/dataset.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/train/train.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/train/evaluate.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/reports/metrics.json`

Three disjoint blocks by season_start: DEVELOPMENT <=2012 free to explore; VALIDATION 2013-2020 for every hyperparameter, feature-set and model-family decision; HOLDOUT 2021-2024 opened exactly once. Loop: for test season s, train on all regular-season games 2000..s-2, fit the Platt calibrator on season s-1 only, score season s once. Sample weight 0.5**((s-1-season_start)/6) — measured worth -0.0008 logloss. Primary model make_pipeline(StandardScaler(), LogisticRegression(C=0.05, penalty='l2', max_iter=3000)). Calibrator: LogisticRegression(C=1e6) fitted on the LOGIT of the uncalibrated probability, not the probability. Report per season and as a mean +/- SD: logloss and Brier first, then Brier skill score against that fold's own base rate, then ECE and the reliability table, then AUC, then accuracy last and always printed beside that season's always-home rate. Write reports/metrics.json with the full ladder. FORBIDDEN: eval_set on the test fold, best-of-N selection by test accuracy, any median imputation or variance screen computed before the split, and any correlation ranking that feeds feature selection. Acceptance: mean holdout logloss <= 0.615 and mean accuracy >= 0.655; if the model does not beat the raw Elo formula on logloss it has learned nothing and must not ship.

### Step 12 - Artifact bundle, state store, and the train/serve parity test

Depends on: [11]

Files:
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/features/state_store.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/train/registry.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/tests/test_train_serve_parity.py`

Mint build_id = <UTC timestamp>_<short hash of the input manifest>. Write artifacts/<build_id>/ containing model.pkl (or model.json if a booster ever wins — never bare pickle for xgboost, which already warns on cross-version load), calibrator.pkl, feature_spec.json with the ordered feature list, elo_state.json (per-team pre-game rating and last-processed (dt,gameId)), team_state_latest.pkl (about 30 rows), roster_latest.pkl (a few hundred rows: person_id, display name sourced from raw/PlayerStatistics by MODE across that personId's rows — never .first(), which is chunk-order dependent — exp_min, part, gs36, pm36), reliability.json, metadata.json and metrics.json. Promotion is one atomic os.replace of artifacts/CURRENT; rollback is a pointer flip and deletes nothing. PARITY TEST, the regression test that would have caught D1: sample 200 historical games across several seasons, build each vector through the training replay path and again through state_store as the API would with as_of = tipoff, and assert np.testing.assert_array_equal on the raw values and identical name tuples (assert_array_equal takes no atol kwarg — it is already exact). Plus an independence test: mutate one field of ctx.away and assert at least one away-derived output changes.

### Step 13 - API rewrite — no CSV on the request path

Depends on: [12]

Files:
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/api/app.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/api/deps.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/api/routes/predict.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/api/schemas.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/errors.py`

Delete create_prediction_features and get_team_stats_from_data entirely — they re-read the 45.7MB engineered_features.csv on every request (measured 0.61s for the read alone) and their away branch is unreachable. Load the artifact bundle ONCE in create_app() into an immutable StateBundle of plain dicts keyed by teamId. A request becomes: two dict lookups -> MatchupContext -> build_matchup_vector -> predict -> Platt -> exact contributions. At startup, refuse to boot unless the model's n_features_in_ equals len(spec.names) and the spec hash matches metadata.json — that single assertion makes the D1 deployment impossible to start. Error taxonomy mapped to codes: UnknownTeam 404, TeamStateUnavailable/StaleState/ModelNotLoaded 503, FeatureUnavailable/FeatureRange 422, unknown 500 with a request_id and no raw exception string. Serve behind waitress, never Flask debug with host 0.0.0.0. Add an LRU capped at 2,000 entries keyed on (build_id, home_id, away_id, date, overrides_hash) — there are only 870 ordered matchups. Target p50 under 15ms. Add an /api/predict override field so the user can force a player out, which recomputes only the rotation aggregates with that player's weight removed and the remainder renormalised pro rata.

### Step 14 - Explanation layer — exact additive contributions

Depends on: [13]

Files:
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/explain/contributions.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/explain/narrative.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/reports/effect_tables.json`

For the logistic model, contribution_j = beta_j * (x_j - mean_j)/sd_j in log-odds, which sums EXACTLY to logit(p) - intercept; assert that identity in a test. Aggregate the ~15 features into five groups the model actually contains — team_strength (Elo), player_talent, availability, rotation_shape, rest_schedule — and report one signed number per group in log-odds. Do not ship an empty bar for a group the model has no input for. The per-player table needs no attribution machinery at all and is the most honest panel in the product: w(p) * gs36(p) terms sum exactly to the team's talent number, so the UI can truthfully say 'X of the Y-point rating edge comes from these three players'. Generate reports/effect_tables.json from the pipeline itself (never transcribed from the dossier — several of those figures did not reproduce): home-win rate and margin by (home_b2b, away_b2b), by rest differential, by availability-share quintile, and by era. Sentence templates key only to columns that exist. Mandatory counter-case paragraph built from the top negative contributions.

### Step 15 - Frontend rewrite

Depends on: [14]

Files:
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Front-End/src/components/TeamPicker.js`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Front-End/src/hooks/usePrediction.js`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Front-End/src/lib/teamColors.js`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Front-End/src/components/ProbabilitySplitBar.js`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Front-End/src/components/KeyFactorsPanel.js`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Front-End/src/components/PlayerImpactPanel.js`

Key the Select on the 3-letter team code with '' as the null sentinel (the console warning is SelectInput.js:403's out-of-range-value warning, not a controlled/uncontrolled one) and use useId for the label/select ids. usePrediction adds a 350ms debounce, an AbortController, a monotonic request id to kill out-of-order responses, and keeps the previous result dimmed while refetching. Fix App.css height:100vh -> min-height and the Container width:'75vh' (a viewport-HEIGHT unit used for width). Three folds: verdict (split bar with the 80% band and the FOLD'S OWN always-home baseline tick drawn on the same axis, never a hardcoded 0.5532), why (diverging log-odds contribution bars plus prose), depth (players, rotation, form, head-to-head as lazy tabs). Confidence is measured as distance from the base rate, not from 50% — a 58% home pick is a coin flip and must read as one. Both probabilities always at equal weight; no trophy, no green/red winner. Hand-rolled inline SVG for all five charts, zero new dependencies. teamColors.js resolves a matchup palette with a candidate chain that EXCLUDES near-ink and near-surface colors (11 of 30 teams carry #FFFFFF or #000000) and falls back to a validated neutral pair — 7 groups of teams share a byte-identical primary hex, so team color can never be the sole identity channel; every chart pairs it with position and a logo chip. Ship the 'view as table' dialog as the accessibility relief.

### Step 16 - Incremental-update seam (build the seam now, defer the network)

Depends on: [12]

Files:
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/scripts/refresh_state.py`
- `C:/Users/luke/CodingProjects/NBAGamePredictor/Back-End/nba/ingest/validate.py`

Everything here except the fetch call already exists after step 2. Watermark = max(dt) over rows with a valid result, minus a 7-day lookback — never max(gameId), which is not monotone in date, and never max over all rows, which would jump past the last completed game if scheduled games ever appear. Deltas are cumulative from the frozen base watermark forward and are written to data/updates/delta/<name>_delta_<ts>.csv with a CURRENT pointer; data/raw and data/processed are opened read-only forever. Validation ships with plumbing only — violations file, non-zero exit, log line — and every threshold disarmed until 90 days of history has been replayed through it, because the proposed guards abort on legitimate data (the [0.40,0.70] home-win band fires with probability 0.20-0.48 on a normal 8-12 game slate; the 235-minute floor rejects 28% of real team-games). Schema drift is already present and must be survivable: gameType is null for all 293 regular-season games of 2025-26, so nothing may ever filter on that string — the gameId class digit is authoritative. Rebuild is a full recompute, not incremental; Elo replays from scratch in seconds and idempotence is worth more than the saved time. Retrain on a separate, slower cadence than state refresh, gated on beating the incumbent's Brier on a fixed, versioned holdout whose gameId range is recorded in the build manifest.

## API contract

{
  "endpoint": "POST /api/predict",
  "request": {
    "homeTeam": "bos",
    "awayTeam": "nyk",
    "gameDate": "2026-01-14 (optional; defaults to state_as_of)",
    "overrides": { "unavailable": [1628369] }
  },
  "response": {
    "meta": {
      "build_id": "2026-09-10T14-22-05Z_a91f3c2",
      "model": "logistic_l2_C0.05 + platt",
      "state_as_of": "2025-12-07T19:00:00",
      "staleness_days": { "home": 2, "away": 1 },
      "train_window": { "from_season": 2000, "to_season": 2024, "n_games": 30371 },
      "holdout": { "seasons": [2021, 2022, 2023, 2024], "n_games": 4713,
                   "accuracy": null, "log_loss": null, "brier": null, "auc": null, "ece": null },
      "baseline_always_home": { "value": null, "scope": "computed on the holdout seasons, NEVER hardcoded" },
      "reliability": [ { "bin_low": 0.55, "bin_high": 0.65, "predicted_mean": null, "observed_rate": null, "n": null } ],
      "feature_count": 15,
      "notes": ["availability is projected from prior-5-game participation; there is no injury feed in this dataset"]
    },
    "matchup": {
      "home": { "code": "bos", "team_id": 1610612738, "full_name": "Boston Celtics",
                "record": { "w": 21, "l": 9, "source": "cumulative count of the win column; TeamStatistics.seasonWins is 97.5% null and unusable" },
                "elo": 1612.4, "elo_rank": 3, "rest_days": 2, "is_back_to_back": false, "games_in_last_7": 3,
                "last_game_date": "2026-01-12" },
      "away": { "code": "nyk", "team_id": 1610612752, "full_name": "New York Knicks",
                "record": { "w": 18, "l": 12 }, "elo": 1571.9, "elo_rank": 8,
                "rest_days": 1, "is_back_to_back": true, "games_in_last_7": 4, "last_game_date": "2026-01-13" },
      "game_date": "2026-01-14", "game_class": "2", "is_playoff": false, "home_city": "Boston"
    },
    "probability": {
      "home": 0.6412, "away": 0.3588,
      "calibrated": true, "calibration_method": "platt_prior_season",
      "predicted_margin": 4.2,
      "margin_note": "from a separate Ridge head; shipped for interpretability, it is a statistical tie with the classifier on log loss",
      "interval": { "low": 0.55, "high": 0.72, "level": 0.8,
                    "method": "empirical spread of holdout outcomes in this predicted-probability bin",
                    "crosses_even": false },
      "edge_over_baseline": 0.0885,
      "confidence_tier": "clear",
      "tier_rule": "measured as |p - fold_base_rate|: <0.03 coin_flip, 0.03-0.08 lean, 0.08-0.15 clear, >0.15 strong; cutoffs recomputed from the holdout distribution, not hardcoded",
      "frequency_phrase": "If these two played 10 times under these conditions, the model expects Boston to win about 6."
    },
    "explanation": {
      "method": "exact_logistic_contributions",
      "units": "log_odds",
      "base_value_logodds": 0.2158,
      "reconciles": true,
      "prob_delta_note": "group values sum exactly in log-odds; probability deltas are shown for readability and do NOT sum",
      "groups": [
        { "id": "player_talent", "label": "Minutes-weighted player quality", "logodds": 0.3140, "favors": "home",
          "evidence": { "home": 11.42, "away": 10.18, "unit": "minutes-weighted Game Score per 36" },
          "sentence": "Boston's projected rotation grades 11.4 against New York's 10.2 on minutes-weighted production — the largest single edge in this matchup." },
        { "id": "team_strength", "label": "Elo rating", "logodds": 0.2330, "favors": "home",
          "evidence": { "home": 1612.4, "away": 1571.9, "unit": "Elo" },
          "sentence": "Boston carries a 40-point Elo edge before home court." },
        { "id": "rest_schedule", "label": "Rest and back-to-backs", "logodds": 0.0910, "favors": "home",
          "evidence": { "home_rest": 2, "away_rest": 1, "away_b2b": true },
          "sentence": "New York is on the second night of a back-to-back. Historically the home team wins 62.3% of those and by 4.4 points, versus 56.9% when both sides are rested." },
        { "id": "availability", "label": "Projected rotation availability", "logodds": -0.0470, "favors": "away",
          "evidence": { "home": 0.912, "away": 0.968, "unit": "share of projected minutes expected available" },
          "sentence": "Boston is missing more of its usual rotation than New York is." },
        { "id": "rotation_shape", "label": "Depth and concentration", "logodds": -0.0120, "favors": "away",
          "evidence": { "home_hhi": 0.131, "away_hhi": 0.119, "home_n_rot": 8, "away_n_rot": 9 },
          "sentence": "New York goes nine deep; Boston leans on eight, which is thinner if foul trouble hits." }
      ],
      "counter_case": "The case against Boston: they are missing more of their expected minutes than New York, and their rotation is more concentrated. If one of the two heaviest-minute players sits, most of the edge above goes with them."
    },
    "players": [
      { "person_id": 1628369, "name": "Jayson Tatum", "side": "home", "team_id": 1610612738,
        "exp_minutes": 36.2, "minute_share": 0.154, "participation_rate": 1.0,
        "gs36": 21.4, "pm36": 6.1, "contribution": 3.30,
        "contribution_note": "minute_share * gs36; these sum EXACTLY to the team talent number",
        "swing_if_out": 0.041,
        "swing_note": "model sensitivity: the team aggregates recomputed with this player's weight removed and the rest renormalised pro rata. Not a causal injury estimate.",
        "status": "projected_in_rotation",
        "status_domain": ["projected_in_rotation", "projected_out", "user_marked_out"],
        "status_note": "there is no injury or inactive feed in this dataset; status is inferred from prior participation or set by the user" }
    ],
    "rotation": {
      "home": { "n_rotation": 8, "top5_minute_share": 0.62, "minutes_hhi": 0.131,
                "talent": 11.42, "availability_share": 0.912, "continuity_norm": 3.41 },
      "away": { "n_rotation": 9, "top5_minute_share": 0.58, "minutes_hhi": 0.119,
                "talent": 10.18, "availability_share": 0.968, "continuity_norm": 2.88 },
      "continuity_note": "rotation continuity, not chemistry — no lineup or on/off data exists in this dataset"
    },
    "form": {
      "window": 15,
      "home": [ { "gameId": 22500311, "date": "2026-01-12", "opponent": "mia", "is_home": true, "won": true, "margin": 11, "net_rating": 8.2, "rolling_net_rating": 5.1 } ],
      "away": [],
      "note": "net rating is estimated from derived possessions; margin is exact"
    },
    "head_to_head": {
      "seasons_back": 3,
      "summary": { "home_wins": 4, "away_wins": 3, "avg_margin_home": 2.1, "n": 7,
                   "small_sample_warning": true },
      "games": [ { "date": "2025-11-20", "home_code": "nyk", "away_code": "bos", "home_score": 108, "away_score": 114 } ],
      "note": "context only — head-to-head history is not a model input, and 7 meetings is too few to mean much"
    },
    "counterfactuals": [
      { "scenario": "home_without_1628369", "label": "If Jayson Tatum sits", "home_win_probability": 0.6002, "delta": -0.0410, "flips_pick": false }
    ],
    "data_quality": {
      "degraded": false,
      "missing_features": [],
      "imputed_features": [],
      "assumptions": [
        "availability projected from participation in the team's prior 5 games; a player injured in the most recent game still reads available for up to five games, and a returning player reads partly out",
        "no injury, inactive, lineup, or on-off data exists in this dataset",
        "player ratings are box-score derived and shift(1)-guarded; no Basketball-Reference season aggregate is used"
      ]
    },
    "warnings": [],
    "request_id": "c1f0…"
  },
  "error_envelope": { "error": { "code": "UNKNOWN_TEAM", "message": "…", "details": {}, "request_id": "…" } },
  "contract_rules": [
    "every nullable metrics field is null until measured — no illustrative number is ever shipped as a literal",
    "explanation.groups values are log-odds and sum to logit(p) - base_value_logodds; assert this in a test",
    "any optional block (players, rotation, form, head_to_head, counterfactuals) may be null and the corresponding panel renders its own scoped empty state",
    "baseline_always_home is computed on the evaluation fold, never hardcoded to 0.5532",
    "the response always carries build_id and state_as_of so a stale prediction is visible"
  ]
}

## Open questions

- Continuity's incremental value is untested. I did not measure whether normalised rotation continuity improves held-out log loss on top of D_avail_share, D_n_rot and D_hhi, which plausibly already encode it. Step 7's gate decides this empirically; if it fails, drop it and say so in the UI rather than shipping a proxy that adds nothing.
- The 80% probability interval has no source yet. Nothing in the plan produces one, and a fabricated band would be worse than none given that the interval is the honesty backstop. The cheapest honest construction is the empirical spread of holdout outcomes within each predicted-probability bin, which is what the contract specifies — but it must be built and validated before the UI draws a bracket.
- Elo hyperparameters (K=20, HFA=65, 0.75 carryover, MOV exponent 0.8) were used as reasonable defaults and lightly checked, not tuned on the validation block. K=14 and K=20 measured as a tie elsewhere. A small walk-forward sweep on seasons 2013-2020 only is worth one experiment; do not tune it on anything the holdout will see.
- Whether extending training below season_start 2000 helps or hurts is unmeasured. Home advantage drifts from 0.60 (1985+) to 0.55 (2020+), so adding 1985-1999 games biases the model toward over-predicting home in a modern test season. The recency weight at a 6-season half-life should absorb it, but the direction should be measured before the window is widened, not asserted.
- The shrinkage constants K=400 minutes and LG=8.0 Game Score per 36 in the player rating, and the 5-game window for exp_min and participation, were chosen by inspection and not swept. The measured result is therefore a lower bound on the player layer, not a tuned one.
- I did not test explicit interaction terms (home ORB% x away DRB%, pace mismatch x rest, talent x availability). All my ablations were main-effect differentials on a linear model, so style and matchup effects are untested rather than disproven. Budget exactly one XGBoost pass with product terms against the 0.6079 benchmark; if it does not win by more than one paired SE, close the question permanently.
- The Ridge margin head is specified but unmeasured in my runs. The dossier's own reviewer found it a statistical tie with the classifier. It is justified on UI value (a predicted spread is more informative than a bare percentage), and should be shipped on that basis or not at all — do not claim an accuracy edge for it.
- Whether the 2020 bubble and the 2020-21 no-fan season need explicit regime indicators is unresolved for the shipped window. The bubble is exactly identifiable by arenaId in {1000039, 1000040, 1000041} (205 games, all with null attendance) and the home team actually LOST the playoff portion. With recency weighting and a 2000+ window it is a small contamination, but the cleanest answer is to zero the home-court term for those 205 games in the Elo update and test whether it moves anything.
- The 2025-26 season is present but partial (425 games, ending 2025-12-07) and the whole snapshot is roughly nine months stale relative to today. Every metric and every UI panel must state its as-of date, and the tier logic should refuse to render 'clear' or 'strong' on inputs this old. The refresh feed's licence terms, update cadence and maintainer reliability are all unverified from here and need a human to read the dataset pages in a browser.
- If the BBRef crosswalk is ever built in Phase 2, its guard rails must be set against measured numbers, not the dossier's: the '<=20 ambiguous pairs' gate fails on the real data (27 pairs measured), the reversed-name key buys 10 matches while introducing 20 collisions, and four personIds carry corrupted or reordered names that no normaliser can repair and that require a checked-in override table.