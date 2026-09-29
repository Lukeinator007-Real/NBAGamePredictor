"""Immutable point-in-time state objects.

The whole point of these types is that a matchup is built from TWO SEPARATE
objects. D1 -- where every feature silently came from the home team's row --
is not expressible against this interface, because there is no single record
that carries both sides.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Optional, Tuple


@dataclass(frozen=True)
class PlayerSlot:
    person_id: int
    name: str
    exp_min: float          # projected minutes, from the prior-N team games
    part: float             # participation rate over the same window
    gs36: float             # shrunk career Game Score per 36, strictly prior
    pm36: float
    is_forced_out: bool = False

    @property
    def weight(self) -> float:
        """Soft availability weight. Zero if the user marked the player out."""
        return 0.0 if self.is_forced_out else self.exp_min * self.part


@dataclass(frozen=True)
class RosterState:
    players: Tuple[PlayerSlot, ...] = ()

    def aggregates(self, rot_min_weight: float = 10.0) -> dict:
        """Recompute team aggregates from the slots.

        Used at serve time so that a user 'mark out' override flows through the
        same arithmetic the training features were built with.
        """
        ws = [p.weight for p in self.players]
        sw = sum(ws)
        exp_total = sum(p.exp_min for p in self.players)
        if sw <= 0:
            return {"talent": float("nan"), "pm_weighted": float("nan"),
                    "avail_share": float("nan"), "n_rot": 0,
                    "hhi": float("nan"), "top5_share": float("nan")}
        shares = sorted((w / sw for w in ws), reverse=True)
        return {
            "talent": sum(w * p.gs36 for w, p in zip(ws, self.players)) / sw,
            "pm_weighted": sum(w * p.pm36 for w, p in zip(ws, self.players)) / sw,
            "avail_share": sw / exp_total if exp_total > 0 else float("nan"),
            "n_rot": sum(1 for w in ws if w >= rot_min_weight),
            "hhi": sum(s * s for s in shares),
            "top5_share": sum(shares[:5]),
        }


@dataclass(frozen=True)
class TeamState:
    team_id: int
    as_of: object                  # tipoff of the game this state precedes
    season_start: int
    games_played: int
    elo: float
    rest_c: float
    b2b: int
    std_net: float
    talent: float
    pm_weighted: float
    avail_share: float
    n_rot: float
    hhi: float
    continuity_norm: float
    roster: RosterState = field(default_factory=RosterState)
    display: Mapping = field(default_factory=dict)


@dataclass(frozen=True)
class MatchupContext:
    game_date: object
    home: TeamState
    away: TeamState
    game_class: str = "2"

    @property
    def is_playoff(self) -> int:
        return 1 if self.game_class in ("4", "5", "6") else 0
