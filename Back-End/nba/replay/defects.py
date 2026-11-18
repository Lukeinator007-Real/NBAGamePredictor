"""Reinjecting a known serving defect, so the harness can prove it still bites.

A regression harness that reports zero is either working or broken, and the
report looks the same either way. The only way to tell is to put a defect back
and check that the number moves. Each entry below is a defect this project
actually shipped, reproduced as narrowly as possible, with the gap it was
measured at when it shipped so a run can be checked against a known answer.

    python -m nba.replay --plant rest_placeholder

This is a diagnostic, never a mode anything else runs in. A planted run stamps
the defect's name into its report, prints it loudly, and `--fail-on-gap` is
deliberately still honoured, because a planted run SHOULD fail a gate.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass

from ..features import state_store
from . import reconstruct


@dataclass(frozen=True)
class Defect:
    """One historical serving defect, and how to put it back."""
    name: str
    summary: str
    measured_when_shipped: str
    expect_feature: str


#: The defects this harness can reproduce. Each one is a single narrow change,
#: so a planted run isolates that defect rather than a bundle of them.
DEFECTS = {
    "rest_placeholder": Defect(
        name="rest_placeholder",
        summary=(
            "defect F1: the serving state's rest_c and b2b are left at the "
            "snapshot placeholders (2.0 days and 0) instead of being derived "
            "from the real gap between the team's last game and the tipoff, so "
            "D_rest and D_b2b are identically zero for every matchup and two of "
            "the nine features carry no information at all"),
        measured_when_shipped="about +0.0030 log loss, per reviewer 02",
        expect_feature="D_rest"),
    "roster_two_decimal_places": Defect(
        name="roster_two_decimal_places",
        summary=(
            "the per player roster is stored in the bundle at 2 decimal places "
            "rather than 6, so the served talent and pm_weighted, which are "
            "re-aggregated from those stored slots, drift away from the "
            "training rollup"),
        measured_when_shipped="2.90e-4 on talent, which is 290 times the "
                              "train/serve parity tolerance",
        expect_feature="D_talent"),
}


def describe(name: str) -> dict:
    """The report block for a planted run."""
    d = DEFECTS[name]
    return {"name": d.name, "summary": d.summary,
            "measured_when_shipped": d.measured_when_shipped,
            "expected_dominant_feature": d.expect_feature,
            "warning": (
                "this run deliberately reintroduced a shipped defect. Its gap "
                "describes the defect, not the current build.")}


@contextmanager
def plant(name):
    """Reinject the named defect for the duration of the block.

    `None` is a no op, so a caller can pass the flag straight through. An
    unknown name raises `ValueError` naming the ones that exist, because a
    silently ignored defect name would make a clean looking run out of a request
    to break something.
    """
    if name is None:
        yield None
        return
    if name not in DEFECTS:
        raise ValueError(
            f"unknown planted defect {name!r}; the harness can reproduce "
            + ", ".join(sorted(DEFECTS)))

    if name == "rest_placeholder":
        saved = reconstruct.DERIVE_REST_FROM_TIPOFF
        reconstruct.DERIVE_REST_FROM_TIPOFF = False
        try:
            yield DEFECTS[name]
        finally:
            reconstruct.DERIVE_REST_FROM_TIPOFF = saved
        return

    if name == "roster_two_decimal_places":
        saved = state_store.ROSTER_ROUND_DP
        state_store.ROSTER_ROUND_DP = 2
        try:
            yield DEFECTS[name]
        finally:
            state_store.ROSTER_ROUND_DP = saved
        return

    raise AssertionError(f"{name} is listed but has no injection")   # unreachable
