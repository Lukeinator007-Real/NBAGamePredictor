"""Tunable constants. Values chosen against measured distributions, see
docs/ARCHITECTURE_PLAN.md. UNSWEPT means a value chosen by judgement and never
measured. SWEPT means it was measured on the validation block with paired
per-season deltas, and the recorded result is what the measurement said.
"""

# --- Game classes, from digit 0 of gameId (authoritative; never use gameType) ---
CLASS_PRESEASON = "1"
CLASS_REGULAR = "2"
CLASS_PLAYOFF = "4"
CLASS_PLAYIN = "5"
CLASS_CUP_FINAL = "6"
#: Everything that counts as a real, competitive game.
COMPETITIVE_CLASSES = (CLASS_REGULAR, CLASS_PLAYOFF, CLASS_PLAYIN, CLASS_CUP_FINAL)
#: Every class digit seen in the 72,304-game file. A digit outside this set is a
#: digit nothing in the pipeline knows how to classify, so an ingress gate
#: refuses it rather than letting a bare `isin` filter drop the rows in silence.
KNOWN_CLASSES = (CLASS_PRESEASON, CLASS_REGULAR, CLASS_PLAYOFF,
                 CLASS_PLAYIN, CLASS_CUP_FINAL)

# --- Era boundaries (measured; see REBUILD_NOTES) ---
#: Four-factor box score inputs are complete from here (max-null 0.0000 from 1985).
MIN_SEASON_TEAM = 1985
#: Player plusMinusPoints is the team differential copied onto every row before this.
MIN_SEASON_PLAYER = 1996
#
# The two gates that make MIN_SEASON_PLAYER an enforced boundary rather than a
# default argument. player_index.check_plusminus_validity measures, per season,
# the share of team-games in which plusMinusPoints varies across the players on
# that team. MEASURED 2026-11-18 over all 1,639,236 raw player rows:
#
#   50 seasons before 1996   share 0.0000 in every one of them
#   30 seasons from 1996     min 0.9984 (1996), mean 0.9999, max 1.0000
#
# so the boundary is sharp and these thresholds sit either side of a cliff, not
# inside a gradient.
#: From MIN_SEASON_PLAYER on, every season must clear this.
MIN_PM_VARIES_SHARE = 0.99
#: Before MIN_SEASON_PLAYER, every season must stay under this. A season that
#: breaches it means the boundary itself is in the wrong place.
MAX_PM_VARIES_SHARE_PRE = 0.01
#
#: The player-to-team join rate that player_index asserts. The join key is
#: UPPER(city)|UPPER(name) and it measures at exactly 1.000000 today
#: (920,270 of 920,270 filtered rows, 0 unmatched), so this floor is slack by
#: design: it exists to catch a delta that spells a team differently in
#: PlayerStatistics than in TeamStatistics, which drops those player rows
#: through an inner merge and computes a team's talent from a partial roster.
MIN_PLAYER_TEAM_JOIN_RATE = 0.999
#: First season whose PlayerStatistics.numMinutes carries the MM.SS encoding.
#
# MEASURED 2026-11-18 over all 1,475,688 non-null numMinutes rows of
# data/raw/PlayerStatistics.csv, season taken from digit 1:3 of gameId. Share of
# values that are not whole numbers, per season:
#
#   2015 .. 2023   0.0000   (2021 n=29,855; 2022 n=29,580; 2023 n=30,034)
#   2024           0.9726   (n=30,092)
#   2025           0.9786   (n=9,808)
#
# Zero non-integer values in the 1,346,319 non-null rows before season 2021, so
# the boundary is 2024 and not 2021. The old value came from reading an
# aggregate as a per-season figure: 38,865 fractional rows over the 129,369
# non-null rows in seasons 2021 and later is 0.30042, which is the "30.04%
# fractional" in docs/REBUILD_NOTES.md:141 attributed there to season 2021.
#
# Changing this moves no trained feature: the constant is read nowhere outside
# this definition (`grep -rn MMSS_FIRST_SEASON` returns this line only), and
# ids.decode_minutes is the identity on whole numbers, so it is applied
# unconditionally and does not consult the boundary.
#
# Consequence worth writing down: the holdout window (2021-2024) straddles the
# encoding change, so player minutes are whole-minute-rounded for three of the
# four holdout seasons and second-accurate for the fourth.
MMSS_FIRST_SEASON = 2024

# --- Elo ---
ELO_INIT = 1505.0
# SWEPT 2026-11-18 on the validation block, 20 configurations, no change.
# Every single-factor move and a 2x2 K-by-HFA cross came back inside the noise
# or measurably worse. Two findings worth keeping:
#   HFA is nearly inert. 65 to 95 moves validation log loss by 0.00002, because
#   the home term is absorbed by the model's intercept once D_elo is present.
#   ELO_MOV_EXPONENT is the one that is load-bearing. Turning it off entirely
#   (0.0, plain win/loss updates) costs +0.0035 at t +3.79, and both 0.6 and 1.2
#   measure worse, so 0.8 sits at or near the optimum of a curved response.
ELO_K = 20.0
ELO_HFA = 65.0
ELO_CARRYOVER = 0.75          # elo = 1505 + 0.75*(elo-1505) at each season start
ELO_MOV_EXPONENT = 0.8
#: Bubble arenas, where there is no true home court. Home term is zeroed for these games.
BUBBLE_ARENA_IDS = (1000039, 1000040, 1000041)

# --- Player rating shrinkage (SWEPT 2026-11-18, no change: see below) ---
# Swept on the validation block, seasons 2013 to 2020, paired per-season deltas
# against the shipped values. SHRINK_MINUTES at 800 and 1600 and ROLL_WINDOW at
# 3, 8 and 12 all came back inside the noise; shrinking LESS (100, 200) measured
# worse. The shipped values stand.
SHRINK_MINUTES = 400.0        # K, in minutes, toward the prior below
#
# LEAGUE_GS36 IS NOT THE LEAGUE AVERAGE, despite what this line used to say.
# It is the SHRINKAGE TARGET a short career is pulled toward, and the right
# value for that job sits near replacement level, not near the mean of the
# players who actually earn minutes. The measured minute-weighted league mean is
# 11.91 (13.78 over 2020-2025), and a reviewer reasonably read the old comment
# and proposed correcting the constant to it.
#
# That was measured and it is wrong. Setting this to 11.91 makes validation log
# loss worse by +0.00069 at t +5.00, and 13.78 by +0.00111 at t +5.38, with 0 of
# 8 seasons dissenting in either case. It was the only unambiguously bad
# direction in a 45-configuration sweep: raising the target flatters every
# low-minute player toward a rating only rotation regulars earn. Note that
# REPLACEMENT_GS36 below was derived independently and landed at 7.5, next door.
#
# So: the old comment was a documentation defect, not a value defect. Fix the
# words, keep the number.
LEAGUE_GS36 = 8.0             # shrinkage target, near replacement level
MEASURED_LEAGUE_MEAN_GS36 = 11.91   # recorded as the thing LEAGUE_GS36 is NOT
ROLL_WINDOW = 5               # games, for expected minutes + participation
ROTATION_MIN_WEIGHT = 10.0    # w >= this counts toward n_rot (chosen on the measured distribution)
MIN_EXP_MINUTES = 0.5         # below this a player is not in the projected rotation

# --- Rest / schedule density ---
# The rest clipping rule, in one place. nba/features/rest.py builds the TRAINING
# column and nba/features/state_store.py derives the SERVING value; both must use
# these exact numbers or the two paths drift apart silently.
# FOLLOW-UP: rest.py still spells the same three numbers out inline. Point it at
# these constants when that file is next touched. Until then,
# tests/test_serving_state.py pins the two sides together.
#: rest_days is clipped into this closed band before it becomes a feature. The
#: upper bound is load-bearing, not cosmetic: the raw effect is non-monotonic
#: (3 days of rest beats 5+ because of rust), so an unclipped linear term fits
#: the wrong shape. A season opener has no prior game and takes REST_CLIP_HI.
REST_CLIP_LO = 0.0
REST_CLIP_HI = 6.0
#: A gap of this many days or fewer is the second night of a back-to-back.
B2B_MAX_GAP_DAYS = 1.0
#: The SMALLEST raw gap the training column actually contains. REST_CLIP_LO is
#: 0.0, but no training row ever reaches it: measured on the shipped
#: data/interim/rest.pkl, 99,048 rows, `rest_days` has minimum 1.0 with 1,177
#: NaN season openers and zero rows below 1.0, and `rest_c` takes exactly six
#: values, 1.0 (21,727), 2.0 (53,972), 3.0 (15,640), 4.0 (4,044), 5.0 (1,132)
#: and 6.0 (2,533). No team in this dataset plays twice on one calendar day, so
#: a serving gap below this is a date the training distribution has no row for.
#: The serving path must refuse to call such a gap measured rather than feed the
#: model a rest_c of 0 (defect F2c). The upper bound needs no twin: 664 training
#: rows have a raw gap above REST_CLIP_HI and are clipped to 6.0, so clipping
#: DOWN is ordinary trained-for behaviour and only needs disclosing, not
#: refusing.
REST_MIN_OBSERVED_GAP_DAYS = 1.0

# Placeholders for a team whose NEXT game is not on the schedule yet. These are
# ASSUMPTIONS, never measurements. Any state carrying them must also carry
# schedule_known=False so the API and the narrative layer can suppress the rest
# claim instead of printing a placeholder as a fact (defect F1).
ASSUMED_REST_C = 2.0
ASSUMED_B2B = 0

# --- Team stat hygiene ---
MIN_TEAM_MINUTES = 200        # reject malformed team-games before any per-possession rate

# --- Training protocol ---
TRAIN_FROM_SEASON = 2000
DEV_MAX_SEASON = 2012         # free exploration
VALIDATION_SEASONS = tuple(range(2013, 2021))   # all tuning happens here
HOLDOUT_SEASONS = (2021, 2022, 2023, 2024)      # opened exactly once
RECENCY_HALFLIFE_SEASONS = 6.0
LOGIT_C = 0.05

# --- Holdout TARGETS (reported beside their uncertainty; not gates) ---
# These were called "acceptance gates (the model must clear these to ship)"
# and they were not gates. nba/train/run_training.py computed them, printed a
# PASS or FAIL banner, never read the result again, and flipped CURRENT
# regardless; only the beats-raw-Elo condition ever raised. The shipped build
# missed the log loss target by 0.0023 and promoted itself under a banner
# saying FAIL, twice, and nothing recorded a decision to accept that. The name
# is now what the code does.
#
# WHY TARGETS AND NOT GATES, in arithmetic rather than taste. The holdout is
# 4,913 games over 4 seasons. The season-level standard error of the mean of
# the holdout log loss is about 0.010, so a 0.0023 miss is about 0.22 of it:
# this sample cannot resolve a difference that small, and a gate at that
# precision would block a ship on noise. The miss is reported with both
# standard errors beside it and the verdict is written into the build's own
# metadata.json under "ship_decision", so a build carries its own decision
# instead of leaving it to a console line nobody kept.
#
# THESE NUMBERS ARE NOT WIDENED. Moving a threshold after seeing the number it
# judges is the defect this review programme exists to remove. Both constants
# are the originals. The one binding condition is unchanged and still raises:
# a model that does not beat the raw Elo formula has learned nothing.
#
# Read with: nba.release.acceptance_report, which produces the comparison, the
# standard errors and the verdict.
TARGET_HOLDOUT_LOGLOSS = 0.615
TARGET_HOLDOUT_ACCURACY = 0.655

# --- Replacement level (UNSWEPT: judgement values, not measured here) ---
# When a player is marked out his minutes do not vanish, they are played by the
# next body on the bench. These are that body's ratings, used only by
# RosterState.aggregates (Back-End/nba/features/state.py); nothing in the
# training pipeline reads them, so they cannot move a trained feature.
#: Replacement-level Game Score per 36. The 0.5-to-10 projected-minute band was
#: estimated at roughly 7 to 8 by two independent reviewers, so this is the
#: midpoint. It must sit well below the minute-weighted league mean (measured at
#: 11.9 pooled, 13.8 for 2020-2025) and below shipped team talent (11.8 to 14.0),
#: otherwise sitting a rotation player would flatter his team.
REPLACEMENT_GS36 = 7.5
#: Replacement-level plus-minus per 36. MEASURED, not estimated, and re-derived
#: for holdout ledger opening 6 because the quantity it describes changed scale
#: underneath it.
#
# WHAT IT IS. The sentence above this block is the definition: when a player is
# marked out his minutes are played by the next body on the bench, and this is
# that body's rating. Everything the old comment said about the league mean was
# scaffolding for estimating it before anybody had measured it.
#
# WHY IT COULD NOT STAY AT -2.0. Opening 5 made pm36 team-relative, which moved
# the played-game mean toward zero (-0.451 to -0.118) but also collapsed the
# scale, sd 2.879 to 1.603. The old -2.0 therefore moved from the 28.1st
# percentile of played-game ratings to the 9.8th, so it silently became a far
# more punitive backfill than the value it replaced, on a channel that feeds
# the mark-out arithmetic the ledger's acceptance test is measured on.
#
# HOW THIS VALUE WAS DERIVED. Directly, through the serving roster builder
# (`state_store._latest_roster`), over 341,453 projected slots across seasons
# 2015 to 2025: the mean pm36 of slots in the 0.5-to-10 projected-minute band,
# which is the same band config names for REPLACEMENT_GS36 and is the band a
# freed starter's minutes actually fall to.
#
#   band mean            -0.509   (99,375 slots)
#   band median          -0.352
#   by season            -0.368 (2023) to -0.728 (2020), no trend worth fitting
#   band edge at 2 min   -0.578      at 5 min  -0.546      at 15 min  -0.464
#
# Stable to within 0.12 across every band edge from 2 to 15 minutes and across
# eleven seasons, so -0.5 is the value and the rounding is not load bearing.
#
# NOT a sd-ratio rescale of the old constant, which would have given -1.113.
# That preserves how punitive the old number FELT rather than measuring what it
# was supposed to describe, and the old number was an estimate in the first
# place.
#
# AN INCONSISTENCY THIS EXPOSES, recorded rather than fixed here. The identical
# measurement applied to gs36 gives a band mean of 9.946, against a shipped
# REPLACEMENT_GS36 of 7.5, which sits at the 9.2nd percentile of that band and
# at the 5.0th percentile of all projected slots (7.505). So the two
# replacement constants are not currently derived the same way: this one is now
# the band's centre and that one is near its lower tail. REPLACEMENT_GS36 is
# NOT being changed here. It was not pre-registered in opening 6, and a fourth
# simultaneous change would make the opening's attribution impossible, which is
# the mistake opening 5 was written to avoid. It is recorded as open.
#
# Capped by the player's own pm36 at use, so it can never read as an upgrade.
REPLACEMENT_PM36 = -0.5
