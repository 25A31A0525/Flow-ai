"""
FIXFLOW AI — Automatic Complaint Priority & Smart Alert Engine
Assigns Low, Medium, High, or Critical priority from category, severity, description,
available evidence, and duplicate report count without false emergencies or fabricated facts.
"""

from __future__ import annotations

import re
from typing import Any

PRIORITY_LEVELS = ["Low", "Medium", "High", "Critical"]

# Acute life-safety / infrastructure failure indicators required for Critical
CRITICAL_HAZARD_PATTERNS: list[tuple[str, str]] = [
    (r"\belectrocution\b", "electrocution risk"),
    (r"\blive wire\b|\bhanging wire\b|\bexposed wire\b|\bwire tegindi\b", "exposed/live electrical wire"),
    (r"\bsparking\b|\bshort circuit\b", "electrical sparking"),
    (r"\bopen manhole\b|\bmissing manhole\b|\bshifted manhole\b|\bcracked.{0,20}manhole\b", "open or unsafe manhole"),
    (r"\bcollaps(e|ed|ing)\b", "structural collapse"),
    (r"\bsinkhole\b", "road sinkhole"),
    (r"\bburst\b.{0,25}\b(pipe|pipeline|main)\b|\b(pipe|pipeline|main)\b.{0,25}\bburst\b|\bgushing\b", "pressurized water main burst"),
    (r"\bmajor flood(ing)?\b|\bsevere flood(ing)?\b", "major flooding"),
    (r"\baccident(s)?\b|\bpramadam\b", "reported accident/safety incident"),
    (r"\btoxic\b|\bfire\b", "acute toxic/fire hazard"),
]

# Elevated public disruption indicators supporting High priority
HIGH_HAZARD_PATTERNS: list[tuple[str, str]] = [
    (r"\bdeep\b|\bpedda\b|\blarge\b", "large/deep physical defect"),
    (r"\bdangerous\b|\bunsafe\b|\bhazard\b", "explicit safety hazard"),
    (r"\bpitch dark\b|\bcompletely dark\b|\bcheekati\b|\bfour consecutive\b|\bmultiple\b", "widespread lighting outage / darkness"),
    (r"\boverflowing\b|\bpongutundi\b|\bblocked\b|\bclogged\b", "active blockage or overflow"),
    (r"\bskid(ding)?\b|\bpadutunnayi\b|\bbraking\b", "commuter skid/traffic risk"),
    (r"\bfoul smell\b|\bdurgandham\b|\bkampu\b|\bhealth hazard\b", "sanitation/odor impact"),
    (r"\bheavy leak(ing|age)?\b|\bkaarutundi\b|\bflooding\b", "significant water/sewage discharge"),
    (r"\bno water\b|\bwater shortage\b|\b(3|4|5|6|7)\s*days\b|\bweeks?\b", "prolonged service disruption"),
]

# Minor / non-urgent modifiers that prevent false emergency inflation
MINOR_MODIFIER_PATTERNS: list[tuple[str, str]] = [
    (r"\bminor\b", "minor issue phrasing"),
    (r"\bsmall\b|\bchinna\b", "small-scale defect phrasing"),
    (r"\bslight(ly)?\b", "slight impact phrasing"),
    (r"\bfaded\b|\bcosmetic\b|\bpaint\b|\btrim\b", "cosmetic/routine maintenance phrasing"),
    (r"\buneven\b.{0,20}\btiles?\b", "localized tile settlement"),
    (r"\bslow\b.{0,15}\bdrip\b", "minor slow drip"),
]

SENSITIVE_ZONE_PATTERNS: list[tuple[str, str]] = [
    (r"\bschool\b|\bbadi\b", "school zone mentioned"),
    (r"\bhospital\b", "hospital zone mentioned"),
    (r"\bhighway\b|\bmain road\b|\bjunction\b", "arterial road/junction mentioned"),
]


def _find_matches(patterns: list[tuple[str, str]], text: str) -> list[str]:
    found: list[str] = []
    for pat, label in patterns:
        if re.search(pat, text, flags=re.IGNORECASE):
            if label not in found:
                found.append(label)
    return found


def determine_complaint_priority(
    *,
    category: str,
    severity: str,
    description: str,
    title: str = "",
    has_image: bool = False,
    vision_used: bool = False,
    report_count: int = 1,
) -> dict[str, Any]:
    """
    Assign Low, Medium, High, or Critical priority factually from observed inputs.
    Avoids false emergencies and never fabricates unstated details.
    """
    combined = f"{title} {description}".strip()
    crit_hits = _find_matches(CRITICAL_HAZARD_PATTERNS, combined)
    high_hits = _find_matches(HIGH_HAZARD_PATTERNS, combined)
    minor_hits = _find_matches(MINOR_MODIFIER_PATTERNS, combined)
    zone_hits = _find_matches(SENSITIVE_ZONE_PATTERNS, combined)

    norm_sev = severity if severity in PRIORITY_LEVELS else "Medium"
    count = max(1, int(report_count or 1))

    # 1. Determine base priority factually without false emergency inflation
    if crit_hits:
        priority = "Critical"
    elif minor_hits and not high_hits:
        # Minor/cosmetic phrasing stays Low even if near a school/hospital/road
        priority = "Low"
    elif norm_sev == "Critical" and (high_hits or category in {"Water Leakage", "Drainage Blockage", "Streetlight Failure"}):
        # Only allow Critical from AI severity when supported by non-minor hazard context
        priority = "Critical"
    elif norm_sev == "High" or len(high_hits) >= 2 or (high_hits and zone_hits):
        priority = "High"
    elif norm_sev == "Low" and not high_hits and not zone_hits:
        priority = "Low"
    else:
        priority = "Medium"

    # 2. Duplicate report escalation (never forces false Critical from a Low minor issue)
    escalated_by_reports = False
    if count >= 2:
        idx = PRIORITY_LEVELS.index(priority)
        if count >= 4 and priority in ("High", "Medium"):
            new_idx = min(3, idx + 2) if priority == "Medium" else 3
        elif count >= 3 and priority == "High":
            new_idx = 3
        elif count >= 2 and idx < 2:
            new_idx = idx + 1
        elif count >= 2 and priority == "Medium":
            new_idx = 2
        else:
            new_idx = idx
        if new_idx > idx:
            priority = PRIORITY_LEVELS[new_idx]
            escalated_by_reports = True

    # 3. Build factual, non-fabricated explanation
    reason_parts: list[str] = [f"Category: {category}", f"Assessed severity: {norm_sev}"]

    if crit_hits:
        reason_parts.append(f"Critical safety indicator(s) reported: {', '.join(crit_hits)}")
    elif high_hits:
        reason_parts.append(f"Elevated impact indicator(s) reported: {', '.join(high_hits)}")
    elif minor_hits:
        reason_parts.append(f"Minor/routine indicator(s) reported: {', '.join(minor_hits)}")
    else:
        reason_parts.append("Standard civic disruption without acute emergency indicators")

    if zone_hits and not minor_hits:
        reason_parts.append(f"Context: {', '.join(zone_hits)}")

    if has_image:
        if vision_used:
            reason_parts.append("Supporting photo evidence analyzed via AI vision")
        else:
            reason_parts.append("Supporting photo evidence attached for officer review")

    if count > 1:
        if escalated_by_reports:
            reason_parts.append(f"Priority elevated due to {count} linked citizen reports")
        else:
            reason_parts.append(f"Supported by {count} citizen reports")

    priority_reason = ". ".join(reason_parts) + "."

    return {
        "priority": priority,
        "priority_reason": priority_reason,
        "requires_alert": priority == "Critical",
        "escalated_by_reports": escalated_by_reports,
    }
