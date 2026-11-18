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

#: What the published holdout figures are a measurement OF, in one sentence a
#: reader of the app can follow.
#:
#: The published numbers are produced walk-forward: season s is predicted by a
#: fit that saw only seasons up to s-2, so at the moment each of those games
#: was scored the model had not seen it. The weights that are actually SHIPPED
#: are then refitted on every season including the holdout ones, so for the
#: model answering a request those games are training data. Both halves are
#: true and the project had written them down twice, in README.md and
#: START_HERE.md, while the panel the user reads said only the first half and
#: then rendered a "trained 2000-2024" chip ninety lines below it.
#:
#: This is the server's statement of it, carried verbatim in the API's
#: limitations array so that nothing downstream has to reconstruct the
#: sentence. Review round 2, finding F1.
HOLDOUT_IN_SAMPLE_LIMITATION = (
    "The published accuracy and calibration figures were measured one season "
    "at a time, each by a fit that had only seen earlier seasons. The weights "
    "serving this prediction were then refitted on every season including "
    "those ones, so those games are inside this model's training data. Read "
    "the figures as a score for the method, measured as it went, and not for "
    "this particular fit.")

#: ---------------------------------------------------------------------------
#: Out-of-distribution policy, declared next to the spec it is a statement about
#: ---------------------------------------------------------------------------
#:
#: Every shipped feature is standardised before the logistic sees it, so the
#: honest question "was this input ever observed?" has a cheap answer: how many
#: TRAINING standard deviations the served value sits from the training mean.
#: Both numbers are already in the artifact metadata (`scaler_mean` and
#: `scaler_scale`), so no retrain is needed to ask it.
#:
#: THRESHOLD = 4.0 training standard deviations. Justification, in order:
#:
#:   * Support. For a Gaussian, mass beyond 4 sigma is 6.3e-5, which over the
#:     49,524 usable training rows is about 3 rows. The measured figure agrees:
#:     at 4.4 sigma `D_hhi` had 4 supporting rows (0.008 percent of training)
#:     and at 6.9 sigma `D_avail` had none at all. So 4 sigma is where support
#:     stops being thin and starts being absent, and the Platt calibrator, fit
#:     on those same rows, has nothing to say past it.
#:   * It does not fire on routine use. One player marked out reaches 2.9 sigma,
#:     which is inside support and must NOT be labelled; two marked out reaches
#:     4.4 sigma and moves the call from 0.48 to 0.70 on four supporting rows,
#:     which must be labelled. The threshold sits in that gap.
#:   * It also catches the no-override case. The league's most lopsided real
#:     matchup today reaches 4.0 sigma on `D_pm` and 4.3 on `D_std_net` with
#:     nobody marked out, and `D_pm` there is outside the entire training range.
#:     That answer is an extrapolation too, and was previously unlabelled.
#:
#: Lower (3 sigma) would fire on inputs with real support; higher (5 sigma)
#: would pass the two-players-out case, which is the one users reach in two
#: clicks. A tighter test is possible once the build writes each feature's
#: observed training min, max and percentiles into `feature_spec.json`, which
#: this threshold is a stand-in for until then.
EXTRAPOLATION_SIGMA_THRESHOLD = 4.0

#: The confidence tier that replaces the probability-derived adjective when the
#: inputs leave the fitted range. It is deliberately NOT a band on the
#: probability: it is a statement about the inputs, which is why it supersedes
#: the tier rather than joining it.
CONFIDENCE_TIER_EXTRAPOLATED = "extrapolated"

#: The confidence tier for a prediction whose PLAYER layer is carried across a
#: season boundary. Like the extrapolated tier it is a statement about the
#: inputs rather than a band on the probability, and for the same reason it
#: supersedes the probability-derived adjective. It is the weaker of the two, so
#: "extrapolated" wins when both apply.
CONFIDENCE_TIER_STALE_PLAYER_LAYER = "stale_player_layer"

#: The user-facing limitation for that case, in plain words.
#:
#: Why it exists. nba/features/rotation.py groups its rollup by
#: (teamId, season_start) and uses strictly-prior rolling means INSIDE the
#: season, so a team's first game of a season carries NaN talent, NaN
#: pm_weighted, NaN avail_share and NaN hhi, which nba/features/assemble.py
#: imputes to the declared prior of exactly 0.0. nba/features/state_store.py
#: builds a team's whole state from its latest season of play instead, so at a
#: season boundary it serves a real, full player layer where training wrote the
#: prior. Measured on the shipped data by truncating the spine to before the
#: first 2025 tipoff: all 30 teams get a finite served talent between 9.39 and
#: 15.67 where the training row carries NaN, and across the 435 opening-night
#: pairings the served absolute D_talent averages 2.074 and reaches 6.276, which
#: at the fitted coefficient 0.2094 and scale 1.3307 is 0.326 log-odds on
#: average and 0.988 at worst. The extrapolation guard cannot catch it, because
#: it measures distance from the mean of the WHOLE training distribution and
#: these values sit near that mean; the subpopulation they are far from is
#: opening night.
STALE_PLAYER_LAYER_LIMITATION = (
    "The player layer for at least one of these teams is CARRIED FORWARD from "
    "an earlier season. The model was fitted with a team's first game of a "
    "season carrying no player ratings at all, so for a game like this one it "
    "was never shown the numbers it is being shown here. Read the player "
    "talent, availability and rotation factors as last season's picture, not as "
    "a measurement of this game, and read the probability as a direction.")

#: Prefix of the user-facing limitation. The named features and their distances
#: are appended by the API, because they are per request.
EXTRAPOLATION_LIMITATION_PREFIX = (
    "This answer is an EXTRAPOLATION. One or more inputs sit further from the "
    "training average than anything the model was fitted on, so the published "
    "calibration does not cover this matchup and the probability is not a "
    "calibrated chance. Nothing has been clamped or hidden: the number below is "
    "the model's honest output, but read it as a direction rather than a "
    "percentage you can bet on. Out of range: ")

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
