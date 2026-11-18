"""Tunable constants. Values chosen against measured distributions -- see
docs/ARCHITECTURE_PLAN.md. Anything marked UNSWEPT is a known lower bound.
"""

# --- Game classes, from digit 0 of gameId (authoritative; never use gameType) ---
CLASS_PRESEASON = "1"
CLASS_REGULAR = "2"
CLASS_PLAYOFF = "4"
CLASS_PLAYIN = "5"
CLASS_CUP_FINAL = "6"
#: Everything that counts as a real, competitive game.
COMPETITIVE_CLASSES = (CLASS_REGULAR, CLASS_PLAYOFF, CLASS_PLAYIN, CLASS_CUP_FINAL)

# --- Era boundaries (measured; see REBUILD_NOTES) ---
#: Four-factor box score inputs are complete from here (max-null 0.0000 from 1985).
MIN_SEASON_TEAM = 1985
#: Player plusMinusPoints is the team differential copied onto every row before this.
MIN_SEASON_PLAYER = 1996
#: MM.SS minute encoding appears only from this season.
MMSS_FIRST_SEASON = 2021

# --- Elo ---
ELO_INIT = 1505.0
ELO_K = 20.0
ELO_HFA = 65.0
ELO_CARRYOVER = 0.75          # elo = 1505 + 0.75*(elo-1505) at each season start
ELO_MOV_EXPONENT = 0.8
#: Bubble arenas -- no true home court. Home term is zeroed for these games.
BUBBLE_ARENA_IDS = (1000039, 1000040, 1000041)

# --- Player rating shrinkage (UNSWEPT: measured result is a lower bound) ---
SHRINK_MINUTES = 400.0        # K, in minutes, toward the league prior
LEAGUE_GS36 = 8.0             # league-average Game Score per 36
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

# --- Acceptance gates (the model must clear these to ship) ---
MAX_HOLDOUT_LOGLOSS = 0.615
MIN_HOLDOUT_ACCURACY = 0.655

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
#: Replacement-level raw plus-minus per 36. The minute-weighted league mean of
#: this quantity is ~0 by construction (margins cancel across the two sides of
#: every game) and rotation.py already fills an unknown player with 0.0, so a
#: replacement body belongs modestly below that. Capped by the player's own
#: pm36 at use, so it can never read as an upgrade.
REPLACEMENT_PM36 = -2.0
