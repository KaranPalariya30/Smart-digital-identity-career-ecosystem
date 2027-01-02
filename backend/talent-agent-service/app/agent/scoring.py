"""Transparent candidate scoring. Pure functions: same input, same score.

Eligibility is decided separately and never adds points. Names and other
personal details are not inputs.
"""
from app.services import named_in


def is_eligible(profile, criteria) -> bool:
    if criteria.graduation_year and profile.graduation_year != criteria.graduation_year:
        return False
    if criteria.availability:
        if profile.availability not in (criteria.availability, "both"):
            return False
    elif profile.availability == "not_looking":
        return False
    if criteria.requires_project:
        # A relevant project is one that names a required skill.
        return any(named_in(s, profile.projects) for s in criteria.required_skills)
    return True


def _signal(name: str, weight: float, wanted: list[str], has, note: str | None = None) -> dict:
    matched = [s for s in wanted if has(s)]
    return {"signal": name, "weight": weight, "matched": matched,
            "missing": [s for s in wanted if s not in matched],
            "points": weight * len(matched) / len(wanted), "note": note}


def score(profile, verified: set[str] | None, criteria, weights: dict) -> dict:
    """verified is None when credentials could not be checked."""
    required = list(dict.fromkeys(criteria.required_skills))
    preferred = [s for s in dict.fromkeys(criteria.preferred_skills) if s not in required]
    proven = verified or set()
    listed = set(profile.skills) | proven

    def has(skill: str) -> bool:
        # Listed, verified, or shown in the student's own project or experience lines.
        return skill in listed or named_in(skill, profile.projects + profile.experience)

    signals = [
        _signal("required", weights["required"], required, has),
        _signal("projects", weights["projects"], required, lambda s: named_in(s, profile.projects),
                None if profile.projects else "not provided"),
        _signal("experience", weights["experience"], required, lambda s: named_in(s, profile.experience),
                None if profile.experience else "not provided"),
        _signal("verified", weights["verified"], required, proven.__contains__,
                "credentials could not be checked" if verified is None else None),
    ]
    if preferred:
        signals.append(_signal("preferred", weights["preferred"], preferred, has))

    # Out of 100 over the signals that apply, so asking for no preferred skills costs nobody points.
    total_weight = sum(s["weight"] for s in signals) or 1
    for s in signals:
        s["weight"] = round(s["weight"] * 100 / total_weight, 1)
        s["points"] = round(s["points"] * 100 / total_weight, 1)

    have, checked = signals[0], signals[3]
    summary = f"Has {len(have['matched'])} of {len(required)} required skills, {len(checked['matched'])} verified."
    if have["missing"]:
        summary += f" Missing: {', '.join(have['missing'])}."
    return {"score": round(sum(s["points"] for s in signals), 1), "summary": summary, "breakdown": signals}
