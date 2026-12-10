"""
FIXFLOW AI — Central Complaint Taxonomy, Category Configuration & Strict Validator
Single source of truth for categories, departments, approved solutions,
clarification questions, and cross-category validation.
"""

from __future__ import annotations

import re
from typing import Any

# Canonical 8-category taxonomy
COMPLAINT_TAXONOMY: dict[str, dict[str, Any]] = {
    "Pothole": {
        "category_id": "POTHOLE",
        "name": "Pothole",
        "department": "Roads Department",
        "keywords_and_synonyms": [
            "pothole", "potholes", "road pit", "crater", "sinkhole", "road cavity",
            "gunta", "guntalu", "goyyi", "goyyalu", "గుంత", "గుంతలు", "గోయి",
            "road lo gunta", "tar hole", "asphalt hole",
        ],
        "approved_solution_templates": [
            "Road inspection and repair: barricade the pothole hazard, inspect sub-base depth, and fill with compacted hot-mix or cold-mix asphalt.",
        ],
        "recommended_actions": [
            "Deploy warning cones and reflective barricades around the pothole immediately.",
            "Dispatch Roads Department inspection team to measure crater depth and sub-base damage.",
            "Perform asphalt patching, compact evenly, and verify smooth traffic flow.",
        ],
        "clarification_questions": [
            "How large or deep is the pothole, and is it on the main carriageway or a residential lane?",
            "Please share the nearest landmark or road name so the Roads Department can locate the pothole.",
        ],
        "relevance_anchors": [
            "road", "pothole", "asphalt", "patching", "barricade", "inspection", "crater", "traffic", "surface",
        ],
        "forbidden_cross_terms": [
            "water leakage", "pipeline inspection", "burst pipe", "drinking water", "feeder valve",
            "waste collection", "compactor truck", "garbage bin", "sanitation fleet",
            "streetlight inspection", "led driver", "luminaire", "feeder timer",
            "desilting jetting", "sewage channel", "sewer blockage",
        ],
    },
    "Water Leakage": {
        "category_id": "WATER_LEAKAGE",
        "name": "Water Leakage",
        "department": "Water Supply Department",
        "keywords_and_synonyms": [
            "water leakage", "water leak", "pipe leak", "leaking pipe", "burst pipe",
            "pipeline leak", "broken water pipe", "drinking water leak", "tap leak",
            "manchi neeru", "manci neeru", "neeru kaarutundi", "neellu karutunnayi",
            "pipe pagilindi", "nalla", "kullayi", "మంచి నీరు", "పైపు పగిలింది", "నీరు కారుతోంది",
        ],
        "approved_solution_templates": [
            "Pipeline inspection: isolate the leaking supply valve, inspect the damaged pipeline joint, and repair or replace the broken pipe collar.",
        ],
        "recommended_actions": [
            "Dispatch Water Supply Department technician to isolate the affected feeder valve.",
            "Perform pipeline inspection to locate the cracked joint, seal, or burst section.",
            "Repair or replace the damaged pipe segment, flush the line, and verify supply pressure.",
        ],
        "clarification_questions": [
            "Is clean/drinking water actively leaking from an underground pipe, joint, or public tap?",
            "Could you specify the street or landmark near the leaking pipeline?",
        ],
        "relevance_anchors": [
            "pipeline", "pipe", "water", "leak", "valve", "joint", "supply", "inspection", "repair",
        ],
        "forbidden_cross_terms": [
            "pothole", "asphalt patching", "road crater", "hot-mix", "cold-mix",
            "waste collection", "compactor truck", "garbage bin", "sanitation fleet",
            "streetlight inspection", "luminaire", "feeder timer", "led",
            "sewage channel", "manhole cover", "desilting",
        ],
    },
    "Garbage Overflow": {
        "category_id": "GARBAGE_OVERFLOW",
        "name": "Garbage Overflow",
        "department": "Sanitation Department",
        "keywords_and_synonyms": [
            "garbage overflow", "garbage", "trash", "waste", "rubbish", "litter",
            "dustbin full", "overflowing bin", "uncollected waste", "foul smell",
            "chetta", "chetha", "kuppa", "durgandham", "kampu", "nindipoyindi",
            "చెత్త", "కుప్ప", "దుర్గంధం", "కంపు", "నిండిపోయింది",
        ],
        "approved_solution_templates": [
            "Waste collection: deploy sanitation collection vehicle to clear overflowing bins, sanitize the surrounding area, and restore scheduled waste pickup.",
        ],
        "recommended_actions": [
            "Schedule priority Sanitation Department waste collection vehicle for immediate clearance.",
            "Clear spilled garbage and sanitize/deodorize the surrounding footpath.",
            "Review bin capacity and collection frequency for this zone.",
        ],
        "clarification_questions": [
            "Is this an overflowing public dustbin or open waste dumping on the street?",
            "Please share the nearest landmark so the Sanitation Department can route a collection truck.",
        ],
        "relevance_anchors": [
            "waste", "garbage", "collection", "sanitation", "bin", "clear", "sanitize", "pickup",
        ],
        "forbidden_cross_terms": [
            "pothole", "asphalt patching", "road crater",
            "pipeline inspection", "feeder valve", "water leakage", "burst pipe",
            "streetlight inspection", "luminaire", "led driver",
            "sewage channel", "manhole cover", "desilting jetting",
        ],
    },
    "Streetlight Failure": {
        "category_id": "STREETLIGHT_FAILURE",
        "name": "Streetlight Failure",
        "department": "Electrical Department",
        "keywords_and_synonyms": [
            "streetlight failure", "streetlight", "street light", "streetlights",
            "broken streetlight", "lamp not working", "dark street", "bulb fused",
            "veedhi deepam", "veedhi deepalu", "deepalu velagatledu", "laitu",
            "cheekati", "current pole", "వీధి దీపం", "దీపాలు", "వెలగట్లేదు", "చీకటి",
        ],
        "approved_solution_templates": [
            "Streetlight inspection: test the feeder timer and pole wiring, replace faulty LED luminaires or drivers, and verify evening illumination.",
        ],
        "recommended_actions": [
            "Dispatch Electrical Department inspection van to check the feeder timer box and phase supply.",
            "Perform streetlight inspection on the affected poles and replace faulty bulbs, drivers, or wiring.",
            "Verify automatic dusk-to-dawn illumination across the street stretch.",
        ],
        "clarification_questions": [
            "How many consecutive streetlight poles are off or flickering, and is any wire hanging dangerously?",
            "Please provide the street name or pole landmark for Electrical Department inspection.",
        ],
        "relevance_anchors": [
            "streetlight", "electrical", "pole", "lamp", "led", "luminaire", "feeder", "illumination", "inspection",
        ],
        "forbidden_cross_terms": [
            "pothole", "asphalt patching", "road crater",
            "pipeline inspection", "water leakage", "burst pipe", "drinking water",
            "waste collection", "compactor truck", "garbage bin",
            "sewage channel", "desilting jetting", "manhole",
        ],
    },
    "Drainage Blockage": {
        "category_id": "DRAINAGE_BLOCKAGE",
        "name": "Drainage Blockage",
        "department": "Drainage Department",
        "keywords_and_synonyms": [
            "drainage blockage", "drainage", "drainage overflow", "blocked drain",
            "clogged drain", "sewer", "sewage", "manhole", "gutter", "storm drain",
            "mori", "morilu", "kalava", "muriki neeru", "pongutundi", "poochukupoyindi",
            "డ్రైనేజీ", "మోరి", "కాలువ", "మురికి నీరు", "పొంగుతోంది", "మూసుకుపోయింది",
        ],
        "approved_solution_templates": [
            "Drainage inspection and cleaning: secure any open manhole, deploy desilting or jetting equipment to clear the blockage, and verify downstream flow.",
        ],
        "recommended_actions": [
            "Place hazard barriers around any overflowing or open manhole immediately.",
            "Deploy Drainage Department desilting / jetting crew for drainage inspection and cleaning.",
            "Flush downstream chambers, verify steady drainage flow, and secure manhole covers.",
        ],
        "clarification_questions": [
            "Is the drainage water overflowing from a clogged gutter/manhole or is a manhole cover broken/open?",
            "Please mention the exact lane or landmark for the Drainage Department team.",
        ],
        "relevance_anchors": [
            "drainage", "drain", "sewage", "sewer", "manhole", "desilting", "cleaning", "blockage", "inspection",
        ],
        "forbidden_cross_terms": [
            "pothole", "asphalt patching", "hot-mix",
            "drinking water", "potable water", "water leakage", "feeder valve",
            "waste collection", "compactor truck", "garbage bin",
            "streetlight inspection", "luminaire", "led driver",
        ],
    },
    "Road Damage": {
        "category_id": "ROAD_DAMAGE",
        "name": "Road Damage",
        "department": "Roads Department",
        "keywords_and_synonyms": [
            "road damage", "damaged road", "broken road", "cracked road",
            "uneven pavement", "footpath damage", "curb tiles", "road collapse",
            "road pagilindi", "road virigindi", "daari damage", "రోడ్డు పగిలింది", "దెబ్బతిన్న రోడ్డు",
        ],
        "approved_solution_templates": [
            "Road inspection and repair: assess structural surface damage, barricade unsafe edges, and resurface or re-level the damaged road/footpath section.",
        ],
        "recommended_actions": [
            "Barricade severely cracked or subsided road/footpath edges to protect commuters.",
            "Dispatch Roads Department engineers to inspect structural surface and sub-grade condition.",
            "Carry out road resurfacing, curb re-leveling, and safety verification.",
        ],
        "clarification_questions": [
            "Is the road damage a surface crack, subsided pavement, or broken footpath curbing?",
            "Please share the street stretch or nearby landmark for Roads Department inspection.",
        ],
        "relevance_anchors": [
            "road", "pavement", "footpath", "resurface", "repair", "inspection", "surface", "curb",
        ],
        "forbidden_cross_terms": [
            "water leakage", "pipeline inspection", "burst pipe", "drinking water",
            "waste collection", "compactor truck", "garbage bin",
            "streetlight inspection", "luminaire", "led driver",
            "desilting jetting", "sewage channel",
        ],
    },
    "Water Supply Problem": {
        "category_id": "WATER_SUPPLY_PROBLEM",
        "name": "Water Supply Problem",
        "department": "Water Supply Department",
        "keywords_and_synonyms": [
            "water supply problem", "no water", "low water pressure", "water shortage",
            "irregular water supply", "contaminated tap water", "water not coming",
            "manchi neeru ravatledu", "neellu ravatledu", "pressure ledu",
            "నీరు రావడం లేదు", "మంచి నీరు రావట్లేదు", "నీటి సరఫరా",
        ],
        "approved_solution_templates": [
            "Water supply inspection: check distribution valve schedules, test household line pressure, and inspect for upstream supply blockage or contamination.",
        ],
        "recommended_actions": [
            "Verify municipal distribution schedule and main feeder valve status for the ward.",
            "Dispatch Water Supply Department crew to test line pressure and inspect supply valves.",
            "Resolve pressure drop or supply interruption and notify affected residents.",
        ],
        "clarification_questions": [
            "Are you experiencing zero water supply, very low pressure, or discolored/contaminated tap water?",
            "Please mention your street/ward name so the Water Supply Department can check the feeder line.",
        ],
        "relevance_anchors": [
            "water", "supply", "pressure", "valve", "distribution", "feeder", "inspection", "tap",
        ],
        "forbidden_cross_terms": [
            "pothole", "asphalt patching", "road crater",
            "waste collection", "compactor truck", "garbage bin",
            "streetlight inspection", "luminaire", "led driver",
            "sewage channel", "desilting jetting", "manhole cover",
        ],
    },
    "Other": {
        "category_id": "OTHER",
        "name": "Other",
        "department": "Public Works Department",
        "keywords_and_synonyms": [
            "guardrail", "railing", "fallen tree", "broken wall", "traffic sign",
            "park bench", "public wall", "signboard", "other infrastructure",
        ],
        "approved_solution_templates": [
            "Public works inspection: dispatch a field maintenance engineer to assess the reported civic asset damage and schedule targeted repair.",
        ],
        "recommended_actions": [
            "Log site inspection visit by a Public Works Department field engineer.",
            "Secure any sharp or hazardous public structure temporarily.",
            "Schedule material allocation and complete structural maintenance.",
        ],
        "clarification_questions": [
            "Which public structure or civic asset is damaged, and does it pose an immediate safety hazard?",
            "Please describe the exact defect and landmark for Public Works inspection.",
        ],
        "relevance_anchors": [
            "public", "works", "inspection", "maintenance", "repair", "asset", "civic", "hazard",
        ],
        "forbidden_cross_terms": [],
    },
}

CATEGORIES: list[str] = list(COMPLAINT_TAXONOMY.keys())

DEPARTMENT_MAP: dict[str, str] = {
    name: cfg["department"] for name, cfg in COMPLAINT_TAXONOMY.items()
}

DEPARTMENTS: list[str] = list(dict.fromkeys(DEPARTMENT_MAP.values()))

# Legacy category / department aliases for backward-compatible DB migration & normalization
LEGACY_CATEGORY_ALIASES: dict[str, str] = {
    "pothole": "Pothole",
    "potholes": "Pothole",
    "water leakage": "Water Leakage",
    "water leak": "Water Leakage",
    "pipe leak": "Water Leakage",
    "garbage overflow": "Garbage Overflow",
    "garbage": "Garbage Overflow",
    "sanitation": "Garbage Overflow",
    "streetlight failure": "Streetlight Failure",
    "broken streetlights": "Streetlight Failure",
    "streetlights": "Streetlight Failure",
    "streetlight": "Streetlight Failure",
    "drainage blockage": "Drainage Blockage",
    "drainage problems": "Drainage Blockage",
    "drainage": "Drainage Blockage",
    "sewer": "Drainage Blockage",
    "road damage": "Road Damage",
    "damaged road": "Road Damage",
    "water supply problem": "Water Supply Problem",
    "water supply": "Water Supply Problem",
    "other": "Other",
    "other infrastructure issues": "Other",
}

LEGACY_DEPARTMENT_ALIASES: dict[str, str] = {
    "Roads and Transportation Department": "Roads Department",
    "Public Works & General Maintenance Department": "Public Works Department",
}


def normalize_category_name(raw_category: str | None) -> str | None:
    """Normalize canonical or legacy category string; returns None if unknown/uncertain."""
    if not raw_category:
        return None
    cleaned = raw_category.strip().lower()
    if cleaned in ("uncertain", "ambiguous", "unknown", "auto-detect", ""):
        return None
    if cleaned in LEGACY_CATEGORY_ALIASES:
        return LEGACY_CATEGORY_ALIASES[cleaned]
    for canonical in CATEGORIES:
        if canonical.lower() == cleaned:
            return canonical
    for alias, canonical in LEGACY_CATEGORY_ALIASES.items():
        if alias in cleaned:
            return canonical
    return None


def get_category_config(category: str) -> dict[str, Any] | None:
    canonical = normalize_category_name(category)
    if canonical is None:
        return None
    return COMPLAINT_TAXONOMY.get(canonical)


def validate_complaint_result(
    category: str | None,
    department: str | None,
    solution: str | list[str] | dict[str, Any] | None,
) -> tuple[bool, str]:
    """
    Final strict validation gate.
    Verifies that:
    - The category exists in the central taxonomy.
    - The department strictly belongs to that category.
    - The solution is non-empty, relevant to the category, and contains NO unrelated category terms.
    Returns (is_valid, reason).
    """
    canonical = normalize_category_name(category)
    if canonical is None:
        return False, f"Invalid or uncertain category '{category}' cannot receive a confirmed solution."

    cfg = COMPLAINT_TAXONOMY[canonical]
    expected_dept = cfg["department"]
    if not department or department.strip() != expected_dept:
        return (
            False,
            f"Department mismatch for category '{canonical}': expected '{expected_dept}', got '{department}'.",
        )

    # Flatten solution into lowercase text for validation
    if isinstance(solution, dict):
        parts = [str(solution.get("summary", ""))]
        actions = solution.get("recommended_actions", [])
        if isinstance(actions, list):
            parts.extend(str(a) for a in actions)
        solution_text = " ".join(parts).strip()
    elif isinstance(solution, list):
        solution_text = " ".join(str(x) for x in solution).strip()
    elif isinstance(solution, str):
        solution_text = solution.strip()
    else:
        solution_text = ""

    if len(solution_text) < 12:
        return False, f"Solution for category '{canonical}' is empty or too short."

    lower_sol = solution_text.lower()

    # Check forbidden cross-category contamination terms
    for forbidden in cfg["forbidden_cross_terms"]:
        if re.search(r"\b" + re.escape(forbidden) + r"\b", lower_sol):
            return (
                False,
                f"Cross-category contamination rejected: solution for '{canonical}' contains unrelated term '{forbidden}'.",
            )

    # Check relevance: at least one category relevance anchor must appear
    anchors = cfg["relevance_anchors"]
    if anchors and not any(re.search(r"\b" + re.escape(a) + r"\b", lower_sol) for a in anchors):
        return (
            False,
            f"Relevance check failed: solution for '{canonical}' lacks category-relevant terms.",
        )

    return True, f"Validated '{canonical}' -> '{expected_dept}' with category-specific solution."
