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
