"""Plain-English sentences keyed to features that actually exist.

Every template below is driven by a real, measured quantity. Nothing here
invents a statistic the model does not have.

Two rules hold throughout, because breaking either one shipped a wrong sentence
to the user:

  * EVERY numeric interpolation goes through _fmt or _pct, so a non-finite
    value prints "not available" rather than "nan%".
  * EVERY comparison is an explicit three-way check through _cmp. A bare
    `d > 0` is False when d is NaN, so the NaN branch silently fell through to
    the home team and the sentence named the WRONG side as short-handed.
"""
from __future__ import annotations

import math

from .. import config

#: Printed wherever a quantity could not be computed.
UNKNOWN = "not available"


def _finite(x):
    try:
        return math.isfinite(float(x))
    except (TypeError, ValueError):
        return False


def _fmt(x, nd=1):
    return "-" if not _finite(x) else f"{float(x):.{nd}f}"


def _pct(x, nd=1):
    """A share formatted as a percentage, or UNKNOWN. Never prints 'nan%'."""
    return UNKNOWN if not _finite(x) else f"{float(x) * 100:.{nd}f}%"


def _cmp(a, b, tol=0.0):
    """Explicit three-way comparison. Returns 'home', 'away', 'equal' or None.

    None means at least one side is not computable, which is NOT the same thing
    as the two sides being equal and must never be narrated as a lead.
    """
    if not _finite(a) or not _finite(b):
        return None
    d = float(a) - float(b)
    if abs(d) <= tol:
        return "equal"
    return "home" if d > 0 else "away"


def _diff(a, b):
    """Absolute difference, or None when either side is not computable."""
    if not _finite(a) or not _finite(b):
        return None
    return abs(float(a) - float(b))


def _poss(name):
    """Possessive. Most NBA team names end in 's', which takes a bare apostrophe."""
    return name + "'" if name.endswith("s") else name + "'s"


def _get(side, key, default=None):
    """Tolerate either a dict or an object for the two side arguments."""
    if hasattr(side, "get"):
        return side.get(key, default)
    return getattr(side, key, default)


def sentence_for(gid, home, away, hn, an, evidence):
    """One sentence per explanation group."""
    if gid == "team_strength":
        he, ae = _get(home, "elo"), _get(away, "elo")
        who = _cmp(he, ae)
        if who is None:
            return (f"Elo is {UNKNOWN} for at least one of {hn} and {an}, so no "
                    f"strength comparison is shown.")
        if who == "equal":
            return (f"{hn} and {an} carry the same Elo rating ({_fmt(he, 0)}), so "
                    f"team strength separates them by nothing before home court.")
        # Order the numbers to match the order the teams are NAMED, or the
        # parenthetical silently contradicts the sentence.
        if who == "home":
            lead, trail, lv, tv = hn, an, he, ae
        else:
            lead, trail, lv, tv = an, hn, ae, he
        return (f"{lead} carries a {_fmt(_diff(he, ae), 0)}-point Elo edge over "
                f"{trail} ({_fmt(lv, 0)} vs {_fmt(tv, 0)}) before home court.")

    if gid == "player_talent":
        # This group's bar is the SUM of two features, production (D_talent) and
        # plus-minus (D_pm). Narrating only production let the sentence name one
        # team while the bar above it favoured the other, which happens whenever
        # the two disagree and plus-minus is the larger of the pair. Both are
        # stated, and the sentence says plainly when they point opposite ways.
        ht, at = _get(home, "talent"), _get(away, "talent")
        hp, ap = _get(home, "pm_weighted"), _get(away, "pm_weighted")
        who = _cmp(ht, at)
        base = (f"{_poss(hn)} projected rotation grades {_fmt(ht)} against "
                f"{_poss(an)} {_fmt(at)} on minutes-weighted career production "
                f"(Game Score per 36)")
        if who is None:
            return base + (", but one of the two could not be computed, so no edge "
                           "is claimed.")
        if who == "equal":
            prod = base + ", an exact tie on production"
        else:
            lead = hn if who == "home" else an
            prod = base + f", a {_fmt(_diff(ht, at), 2)}-point edge to {lead}"

        who_pm = _cmp(hp, ap)
        if who_pm is None:
            return prod + ". Career plus-minus per 36 could not be computed."
        if who_pm == "equal":
            return prod + f". The two are level on career plus-minus per 36 ({_fmt(hp)})."
        pm_lead = hn if who_pm == "home" else an
        pm_text = (f". On career plus-minus per 36 the order reverses" if who_pm != who
                   else f". Career plus-minus per 36 agrees")
        return (prod + pm_text + f": {hn} {_fmt(hp)} against {an} {_fmt(ap)}, "
                f"favouring {pm_lead}. This factor's bar combines the two, so it "
                f"follows whichever is larger.")

    if gid == "rest_schedule":
        # When the schedule is ASSUMED rather than measured, state the
        # assumption. The old branch printed "Neither team is on a
        # back-to-back. Days of rest: X 2, Y 2." as fact, about two named
        # teams, from a hardcoded placeholder that nothing measured.
        if _get(home, "schedule_assumed") or _get(away, "schedule_assumed"):
            # Say WHY it was not measured, which is not always "no schedule is
            # loaded": a tipoff on or before the last played game is refused by
            # derive_rest, and the old fixed wording described a request the
            # caller had not made.
            text = ("Rest and back-to-backs were not measured for this game, so "
                    "they are assumed neutral and equal for both teams. This "
                    "factor is not telling you anything about this game.")
            why = (_get(home, "schedule_reason") or _get(away, "schedule_reason"))
            if isinstance(why, str) and why.strip():
                why = why.strip()
                text += " " + why[0].upper() + why[1:] + "."
            return text
        hb, ab = _get(home, "b2b"), _get(away, "b2b")
        # The RAW calendar gap, not rest_c. rest_c is the model input, clipped
        # into [REST_CLIP_LO, REST_CLIP_HI], and printing it after the words
        # "Days of rest" turned a 347-day layoff into "Days of rest: 6" in a
        # sentence about two named teams (defect F2a). Fall back to rest_c only
        # for a caller that does not supply the raw gap, so an older client of
        # this function still gets a sentence rather than an exception.
        hr = _get(home, "rest_days")
        ar = _get(away, "rest_days")
        if not _finite(hr):
            hr = _get(home, "rest_c")
        if not _finite(ar):
            ar = _get(away, "rest_c")
        hc, ac = _get(home, "rest_c"), _get(away, "rest_c")
        # str.capitalize() lowercases the REST of the string, which mangles the
        # team names. Build the sentence already correctly cased instead.
        if not _finite(hb) or not _finite(ab):
            lead = "Back-to-back status is " + UNKNOWN + " for at least one team"
        elif int(hb) and not int(ab):
            lead = f"{hn} is on the second night of a back-to-back"
        elif int(ab) and not int(hb):
            lead = f"{an} is on the second night of a back-to-back"
        elif int(hb) and int(ab):
            lead = "Both teams are on the second night of a back-to-back"
        else:
            lead = "Neither team is on a back-to-back"
        text = f"{lead}. Days of rest: {hn} {_fmt(hr, 0)}, {an} {_fmt(ar, 0)}."
        # When the raw gap was capped before it reached the model, say so in the
        # same breath, so nobody reads the day count as the thing the model saw.
        capped = [n for n, raw, inp in ((hn, hr, hc), (an, ar, ac))
                  if _finite(raw) and _finite(inp) and float(raw) != float(inp)]
        if capped:
            who = capped[0] if len(capped) == 1 else " and ".join(capped)
            text += (f" The model input is capped at {_fmt(config.REST_CLIP_HI, 0)}"
                     f" days, as it is in training, so it cannot tell "
                     f"{who} apart from "
                     f"{_fmt(config.REST_CLIP_HI, 0)} days of rest.")
        return text

    if gid == "availability":
        ha, aa = _get(home, "avail_share"), _get(away, "avail_share")
        who = _cmp(ha, aa)
        base = (f"{hn} projects {_pct(ha)} of its usual rotation minutes available "
                f"versus {_pct(aa)} for {an}")
        if who is None:
            return base + ("; one of the two could not be computed, so neither team "
                           "is named as the more short-handed side.")
        if who == "equal":
            return base + "; both are missing the same share of their regular rotation."
        # The short-handed side is the one with the LOWER available share.
        worse = an if who == "home" else hn
        return base + f"; {worse} is missing more of its regular rotation."

    if gid == "rotation_shape":
        h_rot, a_rot = _get(home, "n_rot"), _get(away, "n_rot")
        hh, ah = _get(home, "hhi"), _get(away, "hhi")
        return (f"{hn} projects {_fmt(h_rot, 0)} rotation players "
                f"(concentration {_fmt(hh, 3)}); {an} projects {_fmt(a_rot, 0)} "
                f"({_fmt(ah, 3)}). A more concentrated rotation is thinner if foul "
                f"trouble or an early exit hits.")

    if gid == "team_form":
        hsn, asn = _get(home, "std_net"), _get(away, "std_net")
        who = _cmp(hsn, asn)
        base = (f"Season to date, {hn} has outscored opponents by {_fmt(hsn, 2)} per "
                f"100 possessions and {an} by {_fmt(asn, 2)}")
        if who is None:
            return base + ", and the comparison is not computable for one of them."
        if who == "equal":
            return base + ", and the two are identical."
        lead = hn if who == "home" else an
        return base + f", an edge of {_fmt(_diff(hsn, asn), 2)} to {lead}."
    return ""


def counter_case(groups, hn, an, favored):
    """The mandatory case AGAINST the pick, built from negative contributions."""
    against = [g for g in groups if (g["favors"] == "away") == (favored == hn)]
    if not against:
        return (f"Nothing in the model's inputs argues against {favored} here, which is "
                f"itself worth treating cautiously, because it usually means the matchup is "
                f"one-sided in the few dimensions the model can see, not that the game "
                f"is decided.")
    labels = [g["label"].lower() for g in against[:3]]
    if len(labels) == 1:
        phrase = f"{labels[0]} points the other way"
    elif len(labels) == 2:
        phrase = f"{labels[0]} and {labels[1]} both point the other way"
    else:
        phrase = f"{', '.join(labels[:-1])} and {labels[-1]} all point the other way"
    return (f"The case against {favored}: {phrase}. The model sees no injury news, no "
            f"lineup changes and nothing from today, so a single late scratch can "
            f"outweigh everything above.")


def uncertainty_phrase(p_home, hn, an):
    if not _finite(p_home):
        return ("The model could not produce a probability for this matchup, so no "
                "frequency is quoted.")
    p_home = float(p_home)
    p = max(p_home, 1 - p_home)
    side = hn if p_home >= 0.5 else an
    n = round(p * 10)
    return (f"If these two played 10 times under these conditions, the model expects "
            f"{side} to win about {n}.")
