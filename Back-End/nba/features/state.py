"""Immutable point-in-time state objects.

The whole point of these types is that a matchup is built from TWO SEPARATE
objects. D1 -- where every feature silently came from the home team's row --
is not expressible against this interface, because there is no single record
that carries both sides.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Optional, Tuple

from .. import config
from . import team_form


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

    @property
    def nominal_weight(self) -> float:
        """Projected minutes weight ignoring any mark-out.

        Team minutes are conserved: if this player sits, somebody else plays
        those minutes. This is the weight that stays in the denominator, while
        `weight` above is the availability-only view used for `avail_share`.
        """
        return self.exp_min * self.part

    @property
    def effective_gs36(self) -> float:
        """Rating of whoever actually plays this slot's minutes.

        A forced-out player's minutes are played by a replacement-level body,
        never deleted. The `min` is deliberate: a team does not upgrade by
        sitting someone, so the backfill is capped at the player's own rating
        for the handful of slots already rated below replacement (the shipped
        serving state bottoms out near 4.9 gs36).
        """
        if not self.is_forced_out:
            return self.gs36
        return min(config.REPLACEMENT_GS36, self.gs36)

    @property
    def effective_pm36(self) -> float:
        """Plus-minus per 36 of whoever actually plays this slot's minutes."""
        if not self.is_forced_out:
            return self.pm36
        return min(config.REPLACEMENT_PM36, self.pm36)

    @property
    def availability_quality(self) -> float:
        """How much of the team's availability this slot's minutes are worth.

        `avail_share` used to price an absence by PROJECTED MINUTES ALONE, so
        two players on the same minutes cost their team the same amount by
        being out however far apart they were as players. Measured on the
        shipped state, that was the single largest channel for 9 of Oklahoma
        City's 12 slots, and it was what kept the mark-out ordering wrong after
        the plus-minus channel had been fixed: Holmgren led Gilgeous-Alexander
        by 0.0290 log-odds on availability against 0.0144 on plus-minus, on
        projected minutes of 27.56 against 27.13.

        So the channel is weighted by each slot's rating. Three choices in
        that sentence, all deliberate:

        * THE RATING IS `gs36`, the one `talent` already uses. Inventing a
          second notion of player quality here would mean two channels could
          disagree about who the good players are, and nothing would say which
          was right.
        * IT IS `gs36` AND NOT `effective_gs36`. A mark-out must move this
          channel through the availability weight only. If the rating fell too
          the absence would be counted twice, once as missing minutes and again
          as worse minutes, and `talent` is already the channel that carries
          the second one.
        * IT IS FLOORED AT ZERO. A negative rating would make sitting that
          player RAISE his team's availability, which is the non-monotonicity
          the F3 fix removed from `talent` and it is not being reintroduced
          here. No shipped rating is negative (the measured range is 4.23 to
          24.53), so the floor is a guard rather than a behaviour.
        """
        return self.gs36 if self.gs36 > 0.0 else 0.0


@dataclass(frozen=True)
class RosterState:
    players: Tuple[PlayerSlot, ...] = ()

    def aggregates(self, rot_min_weight: float = 10.0) -> dict:
        """Recompute team aggregates from the slots.

        Used at serve time so that a user 'mark out' override flows through the
        same arithmetic the training features were built with.

        MINUTES ARE CONSERVED. A mark-out used to drop the player from BOTH the
        numerator and the denominator of the weighted mean, so removing anyone
        below his team's average RAISED the team's rating (measured: 250 of 410
        single mark-outs), the aggregate was non-monotonic, and an all-out
        roster produced bare NaN. Instead the freed minutes are played by a
        replacement-level body at config.REPLACEMENT_GS36 (see
        PlayerSlot.effective_gs36), which is what happens on a real bench.

        So the weight vector does not shrink when a player is marked out, only
        the RATINGS attached to it fall. Consequences, all deliberate:

        * talent / pm_weighted can only fall on a mark-out, by
          share * (rating - replacement), so ordering by projected minutes and
          rating is preserved.
        * avail_share keeps the availability-only weight sum, so it is still the
          channel that carries "this team is missing people". It is now
          QUALITY WEIGHTED: the numerator and the denominator are both weighted
          by `PlayerSlot.availability_quality`, so missing a star costs more
          than missing a bench player on the same minutes. With every slot on
          the same rating it reduces exactly to the minutes-only share it used
          to be, which is the sanity property, and it still lies in [0, 1].
        * n_rot / hhi / top5_share describe the MINUTES distribution, which is
          conserved, so they no longer move on a mark-out. That also removes the
          old non-monotonic hhi excursion (0.689 -> 0.500 at 10 of 12 out) and
          keeps these features inside their training range.

        With no forced-out players every value is bit-identical to the previous
        implementation and therefore to the training rollup in rotation.py
        (`nominal_weight` == `weight` termwise and in order, `effective_gs36`
        == `gs36`), so the trained model stays valid. tests/test_roster_math.py
        pins that.

        The only NaN left is a roster with no projected minutes at all (no
        slots, or every slot at zero weight), which is absent data rather than
        a mark-out; the API boundary handles it.
        """
        ws = [p.nominal_weight for p in self.players]
        ws_avail = [p.weight for p in self.players]
        qs = [p.availability_quality for p in self.players]
        sw = sum(ws)
        # Quality-weighted availability. The denominator carries the team's
        # whole projected rating-minutes and does not shrink on a mark-out, for
        # the same reason the talent denominator does not: the minutes are
        # still played, by somebody.
        avail_num = sum(w * q for w, q in zip(ws_avail, qs))
        avail_den = sum(p.exp_min * q for p, q in zip(self.players, qs))
        if sw <= 0:
            return {"talent": float("nan"), "pm_weighted": float("nan"),
                    "avail_share": float("nan"), "n_rot": 0,
                    "hhi": float("nan"), "top5_share": float("nan")}
        shares = sorted((w / sw for w in ws), reverse=True)
        return {
            "talent": sum(w * p.effective_gs36 for w, p in zip(ws, self.players)) / sw,
            "pm_weighted": sum(w * p.effective_pm36 for w, p in zip(ws, self.players)) / sw,
            "avail_share": avail_num / avail_den if avail_den > 0 else float("nan"),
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
    #: Which of the three form-layer states this team is in, from
    #: `nba.features.team_form.classify_form`. It exists because std_net being
    #: NaN has two completely different meanings (a season three games old,
    #: which is honest, and a form layer that came back empty, which is a
    #: defect) and nothing downstream could tell them apart. Defaults to
    #: FORM_AVAILABLE so every existing construction is unchanged; the two
    #: paths that know the answer (nba/features/state_store.py and
    #: nba/features/assemble.py) set it explicitly.
    form_status: str = team_form.FORM_AVAILABLE
    roster: RosterState = field(default_factory=RosterState)
    display: Mapping = field(default_factory=dict)

    @property
    def form_defect(self):
        """A clause naming the defect, or None when there is not one.

        None for an available form layer and None for the early-season case:
        there, NaN is what the training rows carried too, the spec imputes the
        declared prior, and refusing to serve would be refusing the answer
        training itself was built on. FORM_EMPTY is different and is the one
        serving field that could go all-NaN and still serve: it would impute
        D_std_net to 0.0, assert the two teams equal on season-to-date
        efficiency, sit 0.012 standard deviations from the fitted mean so the
        extrapolation check passes, pass the health probe, and serve, on the
        feature with the third largest coefficient.

        The clause is written to follow a team name, so a caller prints
        f"{team_name} {st.form_defect}".
        """
        if self.form_status != team_form.FORM_EMPTY:
            return None
        return ("has no usable season-to-date form: the form layer returned "
                f"nothing for team {self.team_id} after {self.games_played} "
                "games played, so season-to-date net rating would be imputed "
                "to its prior and the two teams asserted equal on efficiency")


@dataclass(frozen=True)
class MatchupContext:
    game_date: object
    home: TeamState
    away: TeamState
    game_class: str = "2"

    @property
    def is_playoff(self) -> int:
        return 1 if self.game_class in ("4", "5", "6") else 0
