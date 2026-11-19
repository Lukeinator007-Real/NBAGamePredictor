# NBA Game Predictor — Rebuild Notes

Running log of analysis, decisions, and progress. Newest phase at the bottom.

**Metric provenance.** Figures in the development and validation sections are measurements made
during the rebuild on the validation seasons 2013 to 2020, and they are not re-measured. The
final holdout table is from build `20261119T003555Z_specc08071dc`, the bundle named by
`Back-End/artifacts/CURRENT`, re-read on 2026-11-19. Anywhere this file and that bundle's
`metrics.json` disagree, the bundle wins; `Back-End/tests/test_docs_truth.py` enforces that for
the headline table in `README.md` and for the build id quoted in this file.

This file is a running log, so most of it is a record of a particular day's work and is meant
to stay as written. The two parts that are not are the final holdout table and the "Still
open" list at the end: both make claims about the present, and both had gone stale by
the 2026-11-19 review round. They are now pinned by `test_docs_truth.py`.

---

## Phase 0 — Baseline audit (2026-09-08)

### Data inventory (all present, verified intact)

| File | Rows | Notes |
|---|---|---|
| `data/raw/PlayerStatistics.csv` | ~1.6M | Player box score per game. The crown jewel for player-level modeling. |
| `data/raw/TeamStatistics.csv` | 144,608 | Team-game rows, rich (paint pts, fast break, lead changes, coachId, seasonWins/Losses). |
| `data/raw/Games.csv` | ~72k games | Game metadata incl. `gameType`, `attendance`, `arenaId`, series info. |
| `data/processed/game_level_features.csv` | 144,608 | Team-game level merge of Games + TeamStatistics. |
| `data/processed/player_game_features.csv` | 1,639,236 | Player-game box scores. |
| `data/processed/player_season_features.csv` | 26,875 | Advanced: PER, TS%, BPM, VORP, WS, USG%, position shares, on-court +/-. |
| `data/processed/team_level_features.csv` | 1,961 | Team-season aggregates incl. opponent stats (per-100-poss). |

`engineered_features.csv`: **7,359 games**, 2020-07-30 → 2025-12-07, 1,157 columns.
Home win base rate = **0.5532** (so "always pick home" = 55.3% accuracy — the floor any model must beat).

### CRITICAL DEFECTS FOUND

**D1 — The deployed API's predictions are meaningless.** *(severity: fatal)*
`api/app.py::get_team_stats_from_data` pulls the team's **most recent game row** from
`engineered_features.csv`. That row is a whole-game record containing *both* `home_*` and
`away_*` columns. Then `create_prediction_features` does:
```python
if home_stats is not None and col in home_stats:
    value = home_stats[col]
elif away_stats is not None:   # <-- dead code
```
Because `most_recent` contains every feature column, `col in home_stats` is true for **all**
columns. The entire feature vector is therefore taken from a single arbitrary historical game
involving the home team; the away team is never consulted. The `elif` branch never executes.
Worse: if that historical game was one where the team played *away*, the `home_*` features
describe their opponent.
Observed symptom: BOS(h) vs LAL -> away 76.3%; LAL(h) vs BOS -> away 64.3%. Both "away" because
the output is a function of an unrelated past game, not the requested matchup.

**D2 — Test-set leakage in model selection.** *(severity: high)*
`ComprehensiveGameWinnerModel.py` runs 5 hyperparameter configs, passes
`eval_set=[(X_test_scaled, y_test)]`, and keeps the one with the best **test** accuracy.
The reported accuracy is therefore optimistically biased and is not an out-of-sample estimate.

**D3 — Season-aggregate lookahead leakage.** *(severity: high)*
`home_season_*` / `away_season_*` (94 features each) come from `team_level_features.csv`, which
is **full-season** aggregate. `roster_*` (300 each) come from `player_season_features.csv`,
also full-season. Predicting a January game using end-of-April season totals leaks the future.
Rolling features are clean — they correctly use `.shift(1)`.

**D4 — 90% of the data is unused.** *(severity: high)*
Only 7,359 games engineered vs ~72k games available in `Games.csv`. Cause to be determined
(likely an inner join against the season-level tables restricting to recent seasons).

**D5 — No real player/rotation modeling.** *(severity: high — this is the user's core ask)*
`roster_*` features are crude season aggregates (sum/mean/max) over a roster. There is no
minutes weighting, no availability/injury handling, no rotation depth, no lineup chemistry.

**D6 — No explainability.** The API returns only a probability. No reasons, no drivers.

### Constraints (from user)
- Do **not** delete `data/processed/` or `data/raw/`. Preserve both.
- Goal: predict games using player-level detail rolled up to team strength (quality, minutes,
  rotation, chemistry).
- Frontend must explain *why*, surfacing insight from the data — not just a winner.
- Later: investigate auto-refreshing data on model run.

### Decisions
- **DEC-1**: Rebuild the feature pipeline from `data/raw/` + `data/processed/` into a new
  point-in-time-correct dataset. Leave existing CSVs untouched; write new artifacts alongside.
- **DEC-2**: Every feature must be computable strictly from information available *before tipoff*.
  Enforced by construction (shift/expanding) and verified by an explicit leakage audit.
- **DEC-3**: Benchmarks the model must beat: always-home (0.553), Elo, and a market-free
  team-strength baseline. Report calibration (Brier, log loss, reliability), not just accuracy.

### D1 confirmed empirically

Held the home team fixed at BOS and varied the away team across five very different opponents:

| Matchup | Home win prob | Away win prob | Pick |
|---|---|---|---|
| BOS vs LAL | 0.236786 | 0.763214 | away |
| BOS vs GSW | 0.236786 | 0.763214 | away |
| BOS vs MIA | 0.236786 | 0.763214 | away |
| BOS vs DEN | 0.236786 | 0.763214 | away |
| BOS vs SAS | 0.236786 | 0.763214 | away |

Identical to six decimal places. The opponent has **zero** effect on the prediction. This is not a
bias to be tuned away — the deployed model output is a constant per home team.

---

## Phase 1 — Expert fleet analysis (in progress)

Dispatched 9 domain experts (data integrity, leakage audit, NBA analytics, player/rotation modeling,
ML methodology, explainability, backend architecture, frontend UX, data refresh), each followed by a
skeptical reviewer tasked with refuting any recommendation that doesn't survive contact with the real
data, then a lead architect to synthesize one buildable plan.

### Phase 1 result — 19 agents, 2.09M tokens, 0 failures

Full plan: [ARCHITECTURE_PLAN.md](ARCHITECTURE_PLAN.md). The lead architect **re-ran every contested
measurement** rather than arbitrating between experts. Headlines:

**Measured baseline ladder** (walk-forward, 12 test seasons 2013-2024, n=14,237, single fit per
season, test opened once, no test-set selection):

| Model | Accuracy | Log loss | Brier |
|---|---|---|---|
| always-home | 0.5668 | 0.6857 | 0.2463 |
| raw Elo formula (no fitting) | 0.6527 | 0.6186 | 0.2151 |
| logistic: Elo + rest | 0.6579 | 0.6160 | 0.2138 |
| **logistic: Elo + rest + player layer** | **0.6683** | **0.6079** | **0.2103** |

**The player layer — the user's core ask — is the single largest legitimate gain available**:
-0.0081 logloss over Elo+rest, paired SE 0.0012, ~7 sigma. Everything the old pipeline added on top
(season-to-date efficiency, four factors, 10-game form) is worth -0.0007 (SE 0.0004) — a tenth as
much. Those features earn a place on the explanation panels, not in the model.

**Ship target: accuracy 0.66-0.67, logloss 0.605-0.615, ECE < 0.020.** Anything >= 0.72 on a full
season is a leakage bug, not a result. The old pipeline's claimed 0.6588 decomposes as ~0.626 true
signal + ~2 points of season-aggregate leakage + ~0.4 points of best-of-5 test selection.

### Data facts that overturn assumptions (all measured)

- **Season must come from `gameId`, never from the date.** `gameId` is 8 chars; digit 0 is the class
  ('1' preseason 1,873 / '2' regular 65,957 / '4' playoffs 4,441 / '5' play-in 31 / '6' cup final 2),
  digits 1-2 are the season start year. `gameDate.dt.year` is correct for only **37.3%** of games and
  the month>=8 heuristic breaks on the 164 COVID-bubble games.
- **The player->team join is exact**: 1,639,236 / 1,639,236 = 100.0000% on
  `(gameId, UPPER(city)|UPPER(name))`, zero fan-out.
- **Root cause of a second silent bug**: `player_game_features.csv` stores `playerteamName`
  UPPERCASE while `game_level_features.csv` stores it Title Case. That single case mismatch is why
  all **108 `player_*` columns in engineered_features.csv are constant 0.0**.
- Box-score completeness starts at season 1985 (not 1996). Player `plusMinusPoints` is fabricated
  before 1996 — it is literally the team point differential copied onto every player row (100.0%
  constant within team-game for every season 1985-1995).
- `numMinutes` uses **MM.SS encoding only from season 2021** (30.04% fractional). Decode as
  `floor(m)+(m-floor(m))*100/60`. Team minutes are clean integers — never apply the decode there.
- Home-win base rate is **non-stationary**: 0.600 (1985+), 0.5872 (1996+), 0.5516 (2020+). The
  0.5532 figure I quoted earlier is specific to the old 7,359-game window. Every fold must be scored
  against **its own** always-home rate.
- 2 of 72,304 games are placeholders with 0-0 scores and a fabricated winner (22400627, 22400988).
- `pd.to_datetime` **crashes** on this data: 46 rows carry a UTC offset. Parse with
  `.str.slice(0,19)` + `format='ISO8601'` to stay naive-local.

### Decisions made on measurement, not preference

- **Logistic regression beats XGBoost** (0.6079 vs 0.6106, paired SE 0.0006). Ship the linear model;
  XGBoost survives only as a challenger that must win by > 1 paired SE.
- **Platt beats isotonic** (0.6093 vs 0.6140). The model is overconfident by 1.5-3.3 points in every
  bin above 0.35 (ECE 0.0245).
- **Availability as a soft weight closes the deployment gap.** Weighting by
  `projected_minutes x prior-5-game participation` scores 0.6103 vs 0.6095 with post-tipoff oracle
  knowledge. The oracle is worth 0.0008 — so we can ship the honest number.
- **Chemistry in the causal sense is NOT derivable.** No stint, lineup, substitution, or on/off
  column exists in any file. Five-man lineup ratings and on/off differentials are impossible at any
  cost. We ship *rotation continuity* (pairwise co-appearance, normalised by games played) and label
  it exactly that. The UI gets a "what the model does not know" panel.
- No SHAP dependency: for a logistic model `contribution_j = beta_j * (x_j - mean_j)/sd_j` is
  **exact** and sums to `logit(p) - intercept`. Bars are in log-odds because attributions are only
  additive there.
- Dropped: `team_level_features.csv` entirely (full-season aggregates = the D3 leak source),
  arena/travel/timezone features (arenaId is '0' on 18.5% of games, no coordinate table), and
  Basketball-Reference enrichment (no id bridge; personId is an NBA int, player_id is a BBRef slug;
  intersection empty).

---

## Phase 2 — Implementation (in progress)

### Build complete — 16 steps, all verified

Independent reproduction of the architect's measurements (I re-ran everything rather than
trusting the report):

| Quantity | Architect | Mine |
|---|---|---|
| Games in `Games.csv` | 72,304 | 72,304 |
| Class counts | 2:65957 4:4441 1:1873 5:31 6:2 | identical |
| Player->team join | 100.0000%, 0 fan-out | 100.0000%, 0 fan-out |
| Raw Elo accuracy (2013-24) | 0.6527 | 0.6529 |
| Raw Elo log loss | 0.6186 | 0.6181 |
| Validation log loss | 0.6079 | 0.6078 |
| Validation accuracy | 0.6683 | 0.6680 |
| n_rot median / hhi mean | 8 / 0.123 | 8 / 0.1185 |

**Player plus-minus boundary confirmed exactly**: share of team-games where player
plusMinusPoints varies is 0.0000 for every season 1990-1995 and 0.9984+ from 1996. Razor sharp.

### FINAL HOLDOUT (seasons 2021-2024, opened once, 4,913 games)

Source: build `20261119T003555Z_specc08071dc`, the bundle named by
`Back-End/artifacts/CURRENT`. Figures re-read from its `metrics.json` on 2026-11-19.

<!-- docs-truth: metrics-begin holdout,holdout_elo log_loss accuracy brier auc ece -->

| Model | Log loss | Accuracy | Brier | AUC | ECE |
|---|---|---|---|---|---|
| always-home | 0.6875 | 0.5530 | n/a | n/a | n/a |
| raw Elo formula | 0.6273 | 0.6483 | 0.2188 | 0.6971 | 0.0278 |
| **shipped model** | **0.6176** | **0.6574** | 0.2145 | 0.7082 | 0.0129 |

<!-- docs-truth: metrics-end -->

Correction, 2026-11-18: this row had carried the figures of build
`20260908T202607Z_c08071d`, which `CURRENT` no longer named. It was re-read from the build
that superseded it. The always-home log loss is the base-rate entropy at a 0.5530 home win
rate, not a measured model output. The raw Elo Brier, AUC and ECE were blank here and were
filled in from `holdout_elo`.

Correction, 2026-11-19: re-read again after holdout opening 6 promoted
`20261119T003555Z_specc08071dc`. What the shipped row used to say, kept because the
direction matters: log loss 0.6173, accuracy 0.6609, Brier 0.2144, AUC 0.7086, ECE 0.0120.
**Accuracy fell by 0.0035 and that fall is not noise**: it fell in all four holdout seasons,
paired t = -5.50, about 17 calls out of 4,913. The other four moved inside the noise. The
build shipped on a correctness argument and not on an accuracy one, and
[HOLDOUT-LEDGER.md](HOLDOUT-LEDGER.md) is the pre-registration and the reasoning.

<!-- docs-truth: metrics-begin holdout,validation log_loss accuracy brier_skill -->
Brier skill vs base rate **0.1322**. Beats the raw Elo formula, which is the "has it learned
anything" gate.

**Honest note on the gates.** Accuracy 0.6574 clears the >=0.655 gate, by less than it used
to. Log loss 0.6176 **misses** the <=0.615 gate by 0.0026. I did not retune to fix this,
because tuning against a holdout is exactly the D2 defect. The validation block reads 0.6076
at accuracy 0.6675 and Brier skill 0.1394, against the holdout's 0.6176; the gap is real and
is driven by 2022 (log loss 0.6430, the worst of the four). The pre-registered target band
was 0.605-0.615, so we land just outside it. That is the honest number, and `README.md`
states the same miss of 0.0026.
<!-- docs-truth: metrics-end -->

### Decisions made on measurement, and the ones that went against the plan

- **Rotation continuity: DROPPED.** Pre-committed gate, paired delta -0.00013 (SE 0.00013) — pure
  noise. It almost certainly re-measures what `D_avail`/`D_n_rot`/`D_hhi` already capture. The UI
  states that true chemistry is not computable rather than shipping a proxy that adds nothing.
- **`is_playoff`: DROPPED.** Fitted coefficient was exactly +0.0000, because training is
  regular-season-only so it is constant in every training row. Shipping it would have put a
  permanently empty bar in the explanation UI.
- **Shuffled-label control PASSES**: on permuted labels the model scores +0.0008 *worse* than the
  base-rate entropy floor (accuracy delta +0.0001); on real labels it beats the floor by -0.0740.
  My first version of this test hardcoded `log_loss > 0.68`, which was wrong — the correct floor is
  the base-rate entropy (0.6712 here). Same hardcoded-baseline mistake the plan warns about.
- **Constancy detector corrected**: it originally counted entirely-NULL groups as "constant",
  flagging 285 pre-1996 team-seasons that simply have no player data. Coverage gaps and leakage are
  now reported separately — conflating them would let a real leak hide behind a coverage number.
- **Train/serve parity bug found and fixed.** The parity test caught serving 12.977 vs training
  13.003 on team talent. Cause: training used a player's rating *as recorded at game i*; serving
  used his last appearance's rating, which excludes that appearance. Both leak-free, but they
  disagreed — and the training value is unreproducible at serve time because the game hasn't
  happened. Both paths now use the POST-game rating of the most recent prior appearance: identical,
  and strictly fresher. Metrics unchanged over that change, confirming a correctness fix rather
  than a performance hack. The figures as measured at the time are not quoted here, because the
  build they described has been superseded; the live ones are in the table above.

### Verified outcomes

- **D1 is dead.** Five opponents against the same home team now give five different probabilities;
  a test asserts it at the HTTP layer. Denver is favoured *on the road* at Boston (0.483) — an
  answer the old model was structurally incapable of producing.
- **Player layer works as intended.** Nikola Jokic is identified as Denver's top contributor
  (GS/36 = 24.5, highest in the data). Marking him out swings Boston from 0.483 to 0.631,
  **+14.75 points**, and drops Denver's talent from 13.93 to 12.10.
- **Explanation reconciles exactly**: base 0.311 + group sum 0.2005 = 0.5115, sigma(0.5115) = 0.6252.
  Asserted every request and in tests.
- **Latency**: server-side p50 **0.9 ms** when this line was written in September 2026, against
  old code that spent 0.61 s per request just reading a CSV. That number is no longer current and
  was not re-measured for this entry. The most recent measurement on record is p50 **2.01 ms**
  (p95 2.59, max 3.83, n=300 after 20 warm calls), taken in the 2026-11-19 review round and
  `docs/reviews/2026-11-19/13-performance.md`. The regression is owned separately; this line
  exists so the file does not advertise a figure nobody has measured since.
- **The suite**: 537 tests collected, 512 executed and passing, 25 skipped on files that are not
  in git, measured on 2026-11-18 with `python -m pytest -q` from `Back-End`. The "31 tests pass"
  this line used to claim was the September 2026 count. Among them is the leakage detector
  validated against the OLD artifact: it catches the known-bad `season_*` and `roster_*` families
  without false-positiving on the correctly-shifted `rolling_*` ones.
- **Originals preserved**, and here is what that does and does not mean. The files were
  transferred through OneDrive during setup. This line previously claimed they are
  byte-identical to the OneDrive source; that was never verified and cannot be now, because
  a search of the whole of OneDrive on 2026-11-18 found no copy of the three files and no
  NBA folder at all (`docs/DATA-PROVENANCE.md`, U8 and section 4 step 2). What IS verified is
  recorded there instead: the three SHA-256 hashes in section 1, which are the identity of
  this snapshot, and all fifteen files in `data/raw` still carrying exactly the row and
  column counts `Back-End/config/data_schema.json` recorded, with no mismatch on any file.
  Compare against those hashes, not against a copy nobody can produce. The only addition
  under `data/` is the `interim/` directory.

### Closed since this list was written

Kept rather than deleted, because a reader who followed the old list would have redone this
work. Each line names the file that settles it.

- **Sweep the Elo hyperparameters.** DONE, 2026-11-18, 20 configurations on the validation
  block with paired per-season deltas, conclusion: no change. The recorded result is in
  `Back-End/nba/config.py`, above `ELO_K`. Two findings worth keeping: HFA is nearly inert
  because the home term is absorbed by the intercept once `D_elo` is present, and
  `ELO_MOV_EXPONENT` is the load-bearing one.
- **Sweep the player-rating shrinkage.** DONE, 2026-11-18, conclusion: no change. The recorded
  result is in `Back-End/nba/config.py`, above `SHRINK_MINUTES`. It also settled a reviewer
  proposal to raise `LEAGUE_GS36` to the measured league mean, which measured worse.
- **An 80 percent probability interval.** BUILT AND MEASURED; none is drawn.
  `Back-End/nba/evaluate/intervals.py` builds the bucket-coverage construction, measures its
  coverage leave-one-season-out, and declines to let the UI draw a band. The verdict, the
  construction and the measured coverage are in
  `Back-End/artifacts/20261119T003555Z_specc08071dc/probability_intervals.json` under
  `verdict` and `coverage`; read the figure there rather than from this file, so there is one
  copy of it. `/api/coverage` serves the same artifact, including its own verdict. Note that
  the verdict is a measurement and not a settled policy: on the bundle promoted by holdout
  opening 6 the leave-one-season-out coverage came out at 0.9250 over 40 (bucket, season)
  pairs, at or above the 0.90 accept floor, where the previous build measured 0.8571 over 28
  and was refused. Read the artifact, not this sentence.

### Still open

- Log loss sits 0.0026 outside the pre-registered band. The two sweeps above came back inside
  the noise, so the band is not closed by tuning the constants that were suspected. The one
  candidate from the original list that is not settled is **interaction terms** (talent x
  availability, pace mismatch x rest). The harness for it exists and is tested:
  `Back-End/nba/experiments/sweeps.py::sweep_interactions` runs the candidates declared in
  `Back-End/nba/experiments/features.py`, each with a pre-registered expected sign, and
  `Back-End/tests/test_experiments.py` asserts every candidate builds and declares one. What
  does not exist is a recorded result: `Back-End/reports/` is gitignored, so no sweep report is
  in the repository, and this file therefore cannot say what the interaction terms measured.
  To verify: run `python -m nba.experiments.sweeps` from `Back-End` and commit the report
  somewhere tracked. The holdout is not read by that run.
- Training excludes playoffs, so playoff home advantage (0.6447 vs 0.6164) is uncaptured.
- The snapshot ends 2025-12-07. Correction, 2026-11-18: this line previously claimed "every
  panel states its as-of date", which is false. The date appears on the Model tab, in the
  `limitations` list the API returns, and in the closing sentence of the Why tab. It is not on
  the headline probability. Three disclosures, not every panel.
- Live refresh: the seam exists (`scripts/refresh_state.py`), the network fetch does not — per the
  user's "once we have a real working product".
