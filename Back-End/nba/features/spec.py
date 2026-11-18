"""The feature specification -- the single source of truth for what the model eats.

Every feature is a home-minus-away DIFFERENTIAL except the context flag. That
gives the model a natural anti-symmetry: swapping the two teams negates every
input, so p(A@B) + p(B@A) = 1 once the home-court term is removed. The
swap-symmetry test in test_assemble.py asserts exactly that, and it fails
instantly on the old code -- which is the point.

null_policy is declared here, never as a literal `else: value = 0` buried in the
serving path. That pattern is what let the old API silently invent 0.45 for any
missing shooting percentage and hide the fact that it had no data at all.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

REQUIRED = "REQUIRED"
ALLOW_NAN = "ALLOW_NAN"
IMPUTE_PRIOR = "IMPUTE_PRIOR"


@dataclass(frozen=True)
class Feature:
    name: str
    group: str
    fn: Callable            # (home: TeamState, away: TeamState, ctx) -> float
    null_policy: str = REQUIRED
    prior: Optional[float] = None
    lo: float = -1e9
    hi: float = 1e9
    description: str = ""


def _d(attr):
    return lambda h, a, c: float(getattr(h, attr)) - float(getattr(a, attr))


#: Core spec. Order here IS the model's column order -- never dict iteration.
CORE_FEATURES = (
    Feature("D_elo", "team_strength", _d("elo"), REQUIRED, None, -600, 600,
            "Elo rating difference, home minus away (home court lives in the intercept)"),
    Feature("D_talent", "player_talent", _d("talent"), IMPUTE_PRIOR, 0.0, -15, 15,
            "Minutes-weighted career Game Score per 36 of the projected rotation"),
    Feature("D_pm", "player_talent", _d("pm_weighted"), IMPUTE_PRIOR, 0.0, -20, 20,
            "Minutes-weighted career plus-minus per 36"),
    Feature("D_avail", "availability", _d("avail_share"), IMPUTE_PRIOR, 0.0, -1, 1,
            "Share of projected minutes expected to be available"),
    Feature("D_n_rot", "rotation_shape", _d("n_rot"), IMPUTE_PRIOR, 0.0, -12, 12,
            "Rotation depth: players projected above the minutes threshold"),
    Feature("D_hhi", "rotation_shape", _d("hhi"), IMPUTE_PRIOR, 0.0, -1, 1,
            "Minutes concentration (Herfindahl) of the projected rotation"),
    Feature("D_rest", "rest_schedule", _d("rest_c"), REQUIRED, None, -6, 6,
            "Days rest, clipped to [0,6] because the effect reverses past +2 (rust)"),
    Feature("D_b2b", "rest_schedule", _d("b2b"), REQUIRED, None, -1, 1,
            "Back-to-back indicator difference"),
    Feature("D_std_net", "team_form", _d("std_net"), IMPUTE_PRIOR, 0.0, -40, 40,
            "Season-to-date net rating difference"),
)

#: MEASURED INERT and therefore not shipped. Training is regular-season-only
#: (the validated protocol), so this is constant 0 in every training row and the
#: fitted coefficient is exactly +0.0000. Shipping it would put a permanently
#: empty bar in the explanation UI. Home advantage really is larger in the
#: playoffs (0.6447 vs 0.6164), so capturing it means training on playoff games
#: too -- an open item, not a free feature.
IS_PLAYOFF_FEATURE = Feature(
    "is_playoff", "context", lambda h, a, c: float(c.is_playoff), REQUIRED, None, 0, 1,
    "Playoff/play-in flag. INERT under regular-season-only training.")

#: The training protocol is regular-season-only, which is a real limitation for
#: four months of every year and belongs next to the prediction rather than in a
#: docstring. Declared here, with the spec that makes it true, and surfaced
#: verbatim by the API's limitations array.
REGULAR_SEASON_ONLY = True
REGULAR_SEASON_ONLY_LIMITATION = (
    "The model is trained on REGULAR SEASON games only. A playoff or play-in "
    "matchup is out of distribution: nothing in the feature set expresses "
    "postseason context, series state, matchup-specific adjustments or the "
    "larger playoff home advantage, and the published calibration was measured "
    "on regular season games.")

#: Gated -- ships only if it improves validation log loss with availability present.
CONTINUITY_FEATURE = Feature(
    "D_continuity", "rotation_shape", _d("continuity_norm"), IMPUTE_PRIOR, 0.0, -20, 20,
    "Normalised pairwise co-appearance of the projected top 8. This is ROTATION "
    "CONTINUITY, not chemistry -- no stint or lineup data exists in this dataset.")


@dataclass(frozen=True)
class FeatureSpec:
    features: tuple

    @property
    def names(self):
        return tuple(f.name for f in self.features)

    @property
    def groups(self):
        return {f.name: f.group for f in self.features}

    def by_name(self, name):
        for f in self.features:
            if f.name == name:
                return f
        raise KeyError(name)

    def to_json(self):
        return {
            "names": list(self.names),
            "features": [
                {"name": f.name, "group": f.group, "null_policy": f.null_policy,
                 "prior": f.prior, "lo": f.lo, "hi": f.hi, "description": f.description}
                for f in self.features
            ],
        }


def default_spec(with_continuity: bool = False) -> FeatureSpec:
    feats = CORE_FEATURES + ((CONTINUITY_FEATURE,) if with_continuity else ())
    return FeatureSpec(feats)
