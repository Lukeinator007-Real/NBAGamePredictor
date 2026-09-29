"""Plain-English sentences keyed to features that actually exist.

Every template below is driven by a real, measured quantity. Nothing here
invents a statistic the model does not have.
"""
from __future__ import annotations


def _fmt(x, nd=1):
    return "-" if x is None or x != x else f"{x:.{nd}f}"


def _poss(name):
    """Possessive. Most NBA team names end in 's', which takes a bare apostrophe."""
    return name + "'" if name.endswith("s") else name + "'s"


def sentence_for(gid, home, away, hn, an, evidence):
    """One sentence per explanation group."""
    if gid == "team_strength":
        d = home["elo"] - away["elo"]
        # Order the numbers to match the order the teams are NAMED, or the
        # parenthetical silently contradicts the sentence.
        if d > 0:
            lead, trail, lv, tv = hn, an, home["elo"], away["elo"]
        else:
            lead, trail, lv, tv = an, hn, away["elo"], home["elo"]
        return (f"{lead} carries a {abs(d):.0f}-point Elo edge over {trail} "
                f"({lv:.0f} vs {tv:.0f}) before home court.")

    if gid == "player_talent":
        d = home["talent"] - away["talent"]
        lead = hn if d > 0 else an
        return (f"{_poss(hn)} projected rotation grades {_fmt(home['talent'])} against "
                f"{_poss(an)} {_fmt(away['talent'])} on minutes-weighted career "
                f"production (Game Score per 36) — a {abs(d):.2f}-point edge to {lead}.")

    if gid == "rest_schedule":
        # str.capitalize() lowercases the REST of the string, which mangles the
        # team names. Build the sentence already correctly cased instead.
        if home["b2b"] and not away["b2b"]:
            lead = f"{hn} is on the second night of a back-to-back"
        elif away["b2b"] and not home["b2b"]:
            lead = f"{an} is on the second night of a back-to-back"
        elif home["b2b"] and away["b2b"]:
            lead = "Both teams are on the second night of a back-to-back"
        else:
            lead = "Neither team is on a back-to-back"
        return (f"{lead}. Days of rest: {hn} {home['rest_c']:.0f}, "
                f"{an} {away['rest_c']:.0f}.")

    if gid == "availability":
        d = home["avail_share"] - away["avail_share"]
        worse = an if d > 0 else hn
        return (f"{hn} projects {home['avail_share']*100:.1f}% of its usual rotation "
                f"minutes available versus {away['avail_share']*100:.1f}% for {an}; "
                f"{worse} is missing more of its regular rotation.")

    if gid == "rotation_shape":
        return (f"{hn} projects {home['n_rot']:.0f} rotation players "
                f"(concentration {home['hhi']:.3f}); {an} projects {away['n_rot']:.0f} "
                f"({away['hhi']:.3f}). A more concentrated rotation is thinner if foul "
                f"trouble or an early exit hits.")

    if gid == "team_form":
        d = home["std_net"] - away["std_net"]
        lead = hn if d > 0 else an
        return (f"Season to date, {hn} has outscored opponents by "
                f"{_fmt(home['std_net'], 2)} per 100 possessions and {an} by "
                f"{_fmt(away['std_net'], 2)} — an edge of {abs(d):.2f} to {lead}.")
    return ""


def counter_case(groups, hn, an, favored):
    """The mandatory case AGAINST the pick, built from negative contributions."""
    against = [g for g in groups if (g["favors"] == "away") == (favored == hn)]
    if not against:
        return (f"Nothing in the model's inputs argues against {favored} here, which is "
                f"itself worth treating cautiously — it usually means the matchup is "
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
            f"lineup changes and nothing from today — a single late scratch can "
            f"outweigh everything above.")


def uncertainty_phrase(p_home, hn, an):
    p = max(p_home, 1 - p_home)
    side = hn if p_home >= 0.5 else an
    n = round(p * 10)
    return (f"If these two played 10 times under these conditions, the model expects "
            f"{side} to win about {n}.")
