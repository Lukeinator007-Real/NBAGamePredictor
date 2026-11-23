"""The served-prediction ledger: one row per answer that actually left the API.

WHY THIS EXISTS. The project can state how the model did on 4,913 holdout games
from 2021 to 2024 and cannot state how it did on the eight games somebody looked
at last Tuesday, because nothing recorded them. A prediction that was served and
not written down is gone: the bundle moves on, the team state is refreshed, and
the inputs that produced that number are no longer reconstructable. So this
module's whole job is to START WRITING ROWS, correctly, now. There is
deliberately no reader, no UI and no outcome join here. The join needs a data
refresh that does not exist yet, and designing the row so that the join is
possible later is the only part of it that can be done today.

WHERE IT HOOKS IN. `nba/api/routes/matchup.py::_predict_payload` is the single
serving path and it is deliberately pure: it touches neither `request` nor a
Flask response, which is what lets the batch route call it in a loop instead of
duplicating it. Writing a file inside it would destroy that property, and would
also make the health probe, which calls it, log a row for a prediction nobody
asked for. So logging lives at the route boundary, in `api/app.py`, once per
item: the batch route records every item it answered, not one row per request,
because a ledger that under-counts exactly when the app is used most is worse
than no ledger.

WHAT IS IN A ROW, and what is not. Everything needed to grade the number later:
the timestamp, the build that answered, the two teams, the date asked for and
the date actually used, the overrides AS APPLIED rather than as requested,
whether every override asked for was applied, the state the answer was computed
against, both probabilities, and the join keys. There is NO game id on the
serving path today, so the row says so in `join` rather than inventing one; see
`_join_block`.

NO PERSONAL DATA, BY CONSTRUCTION. This is a single-user laptop app with no
accounts, and a row carries no client address, no headers, no user agent, no
request body echo and no free text from the request. The only identifiers in a
row are NBA team ids and NBA player ids, which are public league identifiers,
plus the build id. That is a decision, not an accident: the fields are built one
by one in `row_for` out of a payload the server itself composed, so a new
request field cannot reach the ledger by being passed through.

THE FILE FORMAT, and surviving a crash. Newline-delimited JSON, appended one
whole line at a time, one UTC day per file, as `logs/predictions-<date>.jsonl`.
NDJSON rather than a JSON array because an array needs a closing bracket, so a
process killed mid-run leaves a file that no longer parses at all and takes
every earlier row down with it. Here the worst a kill can do is truncate the
LAST line; every row before it is still a complete, parseable record. A reader
must therefore skip a line it cannot parse rather than stop, and `read_rows`
does exactly that.

ROTATION. One file per UTC day, which is segmentation rather than rotation:
nothing is ever renamed, moved or deleted by this module, because renaming the
file you are appending to is a race and deleting a row is the one thing a ledger
may not do. A day of heavy use is a few hundred kilobytes, so the directory
grows by about that much per day the app is used and gains nothing on the days
it is not. Pruning old days, if that ever matters, is a decision for whoever
owns the machine rather than something this writer should do behind their back.

WHAT HAPPENS WHEN THE WRITE FAILS. It fails soft, always. `record` catches
everything, returns False and lets the prediction go out unharmed: a full disk,
a read-only directory or a permission error must never turn a correct answer
into an error for the reader, because the reader asked for a prediction and the
ledger is this project's bookkeeping, not theirs. The failure is still not
silent. The FIRST failure in a process writes one line to stderr naming the
reason, later failures are counted only (a disk that is full should not be
filled faster by the log complaining about it), and the running totals are
served on GET /api/health under `request_ledger`, so "how many rows did this
process lose" is a question with an answer.
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
from datetime import datetime, timezone

from .. import paths

#: Bumped when the meaning of a field changes or a field is removed. Every row
#: carries it, so a later join does not have to guess which shape it is reading.
#: Adding a field does NOT bump it: a reader that ignores unknown keys is fine.
SCHEMA = 1

#: Set to 0, false, no or off to stop writing rows. Present so that a run can be
#: made to leave no trace without editing code, and so the suite can exercise
#: both branches. Anything else, including unset, means the ledger is on.
ENABLE_VAR = "NBA_PREDICTION_LEDGER"

#: An absolute directory to write rows into, instead of Back-End/logs. Still
#: passed through paths.assert_writable, so this cannot be used to aim the
#: ledger at data/raw or data/processed.
DIR_VAR = "NBA_PREDICTION_LEDGER_DIR"

#: Filenames are predictions-<UTC date>.jsonl, so one day is one file and the
#: whole ledger is the sorted concatenation of them.
FILE_PREFIX = "predictions-"
FILE_SUFFIX = ".jsonl"

_OFF = {"0", "false", "no", "off", ""}

_LOCK = threading.Lock()
_STATS = {"rows_written": 0, "write_failures": 0, "last_error": None,
          "last_row_at": None, "last_file": None}
_ANNOUNCED = False


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def enabled():
    """Is the ledger switched on? Read every call, never cached."""
    return str(os.environ.get(ENABLE_VAR, "1")).strip().lower() not in _OFF


def ledger_dir():
    """The directory rows are written into, checked against the write guard."""
    override = str(os.environ.get(DIR_VAR, "") or "").strip()
    target = override if override else paths.LOGS
    return paths.assert_writable(target)


def path_for(stamp):
    """The file one UTC day's rows belong in."""
    return ledger_dir() / (FILE_PREFIX + stamp.strftime("%Y-%m-%d") + FILE_SUFFIX)


def files():
    """Every ledger file now on disk, in date order. For a reader, later."""
    try:
        directory = ledger_dir()
    except Exception:                      # noqa: BLE001 - never raise at a caller
        return []
    if not directory.is_dir():
        return []
    return sorted(p for p in directory.iterdir()
                  if p.name.startswith(FILE_PREFIX)
                  and p.name.endswith(FILE_SUFFIX))


def read_rows(path):
    """Parse one ledger file, skipping any line that is not whole JSON.

    The skip is the point rather than leniency: a process killed mid-append
    leaves a truncated final line, and a reader that raised on it would lose
    every good row in the file to the one bad one.
    """
    out = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def stats():
    """What this process has written and lost. Served on /api/health."""
    with _LOCK:
        snapshot = dict(_STATS)
    snapshot["enabled"] = enabled()
    try:
        snapshot["dir"] = str(ledger_dir())
    except Exception as exc:               # noqa: BLE001 - a guard rejection
        snapshot["dir"] = None
        snapshot["dir_error"] = type(exc).__name__
    snapshot["schema"] = SCHEMA
    snapshot["policy"] = (
        "one newline-delimited JSON row per served prediction, one file per UTC "
        "day, appended and never rewritten. A write failure is counted here and "
        "announced once on stderr; it never fails the prediction, so "
        "write_failures above zero means rows were lost while the answers were "
        "still correct.")
    return snapshot


def reset_stats():
    """For the suite. Does not touch anything on disk."""
    global _ANNOUNCED
    with _LOCK:
        _STATS.update({"rows_written": 0, "write_failures": 0,
                       "last_error": None, "last_row_at": None,
                       "last_file": None})
        _ANNOUNCED = False


# ---------------------------------------------------------------------------
# The row
# ---------------------------------------------------------------------------

def _obj(parent, key):
    value = (parent or {}).get(key)
    return value if isinstance(value, dict) else {}


def _ids(block, key):
    value = (block or {}).get(key)
    return list(value) if isinstance(value, list) else []


#: A calendar date at the front of a stringified timestamp.
_DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")


def _calendar_date(used):
    """The calendar date of the tipoff the answer was computed for, or None.

    `matchup.game_date` is a timestamp and it carries a time of day that comes
    from the state snapshot rather than from the tipoff: measured on the live
    bundle, three matchups served in the same second reported 15:00, 13:00 and
    07:00. That is fine in the payload and useless as a join key, so the key is
    the date and the timestamp is kept verbatim beside it under `game_date`.
    """
    found = _DATE_RE.match(str(used or ""))
    return found.group(1) if found else None


#: The sentence both branches of _join_block end on, because the caveat about
#: what makes a row a clean prediction is true whether or not a game id is
#: present and must not drift between the two.
_CLEAN_ROW_NOTE = (
    "A row is a clean prediction of the real game only when what_if is false, "
    "game_date.clamped is false and game_date.supplied is true; otherwise it "
    "answers a question about a date or a roster that was not the real one.")


def _join_block(home_id, away_id, used, game_id=None):
    """What this row can be joined to a real game by, stated plainly.

    THE KEYS NEVER CHANGE, and that is the point of this function. The join is
    the home team id, the away team id and the calendar date, whether or not a
    game id happens to be available. When a schedule supplies a real gameId it
    is recorded as a CROSS-CHECK beside that triple rather than replacing it,
    because two join conventions in one repository means rows written before and
    after a change cannot be joined to each other, and this is a permanent
    record that is meant to be read years later.

    A game id is written only when the serving path genuinely resolved the
    fixture. Inventing one would put a fabricated key in that record, which is
    worse than having no key.
    """
    present = game_id is not None and str(game_id).strip() != ""
    if present:
        note = ("joined on the team id pair plus game_date, which is the "
                "calendar date of the timestamp in this row's game_date.used. "
                "game_id is a real scheduled fixture id resolved at serving "
                "time and is a CROSS-CHECK on that triple, not a replacement "
                "for it: rows written before a schedule existed carry the "
                "triple alone, so the triple is what joins every row in this "
                "ledger. A game_id that disagrees with the triple means the "
                "fixture moved, and the triple is what the prediction was "
                "actually computed for. " + _CLEAN_ROW_NOTE)
    else:
        note = ("no game id was resolved for this row, so join on the team id "
                "pair plus game_date, which is the calendar date of the "
                "timestamp in this row's game_date.used. That triple is the "
                "join for every row in this ledger; where a later row also "
                "carries game_id it is a cross-check on the triple rather than "
                "a second convention. " + _CLEAN_ROW_NOTE)
    return {
        "game_id": str(game_id) if present else None,
        "game_id_available": bool(present),
        "keys": {"home_team_id": home_id, "away_team_id": away_id,
                 "game_date": _calendar_date(used)},
        "note": note,
    }


def row_for(payload, route, index=None, now=None):
    """One ledger row from one served payload. Pure.

    Reads only fields the server itself composed. `index` is the position in a
    batch and is null for the single route, so "did this batch log every item"
    is answerable from the rows alone.
    """
    meta = _obj(payload, "meta")
    matchup = _obj(payload, "matchup")
    home = _obj(matchup, "home")
    away = _obj(matchup, "away")
    prob = _obj(payload, "probability")
    overrides = _obj(payload, "overrides")
    applied = _obj(overrides, "applied")
    ignored = _obj(overrides, "ignored")
    unmatched = _obj(ignored, "unmatched_player_ids")
    applied_home = _ids(applied, "homeUnavailable")
    applied_away = _ids(applied, "awayUnavailable")
    stamp = now or datetime.now(timezone.utc)
    used = matchup.get("game_date")
    return {
        "schema": SCHEMA,
        "logged_at": stamp.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
        "route": route,
        # Null on /api/predict, the 0-based position on /api/predict/batch.
        "batch_index": None if index is None else int(index),
        "build_id": meta.get("build_id"),
        "model": meta.get("model"),
        # The photograph the answer was computed against. Without it a row
        # cannot be told apart from the same matchup served a refresh later.
        "state_as_of": meta.get("state_as_of"),
        "state_age_days": meta.get("state_age_days"),
        "home": {"code": home.get("code"), "team_id": home.get("team_id")},
        "away": {"code": away.get("code"), "team_id": away.get("team_id")},
        # Both dates, always: `used` is what the model answered for and
        # `requested` is what was asked. They differ when the request was
        # earlier than the state this build can serve.
        "game_date": {
            "used": used,
            "requested": matchup.get("game_date_requested"),
            "supplied": bool(matchup.get("game_date_supplied")),
            "clamped": bool(matchup.get("game_date_clamped")),
        },
        # AS APPLIED, not as asked for. An override the build could not act on
        # left the probability where it would have been without it, so logging
        # the request would record a what-if that was never run.
        "overrides": {
            "fully_applied": bool(overrides.get("fully_applied", True)),
            "applied": {"homeUnavailable": applied_home,
                        "awayUnavailable": applied_away},
            "applied_count": len(applied_home) + len(applied_away),
            "ignored_count": (len(_ids(ignored, "unknown_keys"))
                              + len(_ids(unmatched, "homeUnavailable"))
                              + len(_ids(unmatched, "awayUnavailable"))),
        },
        # True when at least one player was actually sat, which is what makes
        # the row a hypothetical rather than a prediction of the real game.
        "what_if": bool(applied_home or applied_away),
        "probability": {
            "home_served": prob.get("home"),
            "home_raw": prob.get("home_raw"),
            # Whether the served number may be CALLED calibrated, which is a
            # statement about support at these inputs and not about which code
            # ran. A row scored later has to know which it was.
            "served_is_calibrated": bool(prob.get("calibrated")),
            "calibration_method": prob.get("calibration_method"),
        },
        "confidence_tier": prob.get("confidence_tier"),
        "extrapolated": bool(prob.get("extrapolated")),
        "player_layer_stale": bool(
            _obj(payload, "player_layer").get("stale_across_season_boundary")),
        # Codes only. The messages are long, they are composed from the same
        # codes, and a row is a record rather than a copy of the response.
        "warning_codes": [w.get("code") for w in (payload.get("warnings") or [])
                          if isinstance(w, dict)],
        # The fixture id, when the serving path resolved one against a schedule.
        # Absent today, because schedule consultation is gated off: see
        # features/schedule_store.py. Read from the payload rather than looked
        # up here, so the ledger keeps recording what the server actually
        # answered instead of recomputing it and possibly disagreeing.
        "join": _join_block(home.get("team_id"), away.get("team_id"), used,
                            game_id=_obj(payload, "schedule").get("game_id")),
    }


# ---------------------------------------------------------------------------
# The write
# ---------------------------------------------------------------------------

def _note_failure(exc):
    """Count a failure, and say so once per process."""
    global _ANNOUNCED
    announce = False
    with _LOCK:
        _STATS["write_failures"] += 1
        _STATS["last_error"] = type(exc).__name__ + ": " + str(exc)
        if not _ANNOUNCED:
            _ANNOUNCED = True
            announce = True
    if announce:
        try:
            sys.stderr.write(
                "WARNING: the served-prediction ledger could not be written ("
                + type(exc).__name__ + ": " + str(exc) + "). Predictions are "
                "still being served correctly; they are no longer being "
                "recorded. Further failures are counted on GET /api/health "
                "under request_ledger rather than printed.\n")
            sys.stderr.flush()
        except Exception:                  # noqa: BLE001 - stderr itself is gone
            pass


def record(payload, route, index=None, now=None):
    """Append one row for one served prediction. Returns True if it landed.

    Never raises, never changes the payload. Every caller is a route that has
    already computed a correct answer, so the only acceptable failure mode here
    is to lose the row.
    """
    if not enabled():
        return False
    try:
        stamp = now or datetime.now(timezone.utc)
        row = row_for(payload, route, index=index, now=stamp)
        line = json.dumps(row, ensure_ascii=False, default=str) + "\n"
        target = path_for(stamp)
        paths.ensure_dir(target.parent)
        with _LOCK:
            # One open, one write, one close, under the lock: the line reaches
            # the OS in a single call, so two threads cannot interleave halves
            # of two rows into one line.
            with open(target, "a", encoding="utf-8", newline="\n") as fh:
                fh.write(line)
            _STATS["rows_written"] += 1
            _STATS["last_row_at"] = row["logged_at"]
            _STATS["last_file"] = target.name
        return True
    except Exception as exc:               # noqa: BLE001 - fail soft, by design
        _note_failure(exc)
        return False
