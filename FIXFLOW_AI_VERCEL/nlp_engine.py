"""
FIXFLOW AI — Two-Stage Multilingual Complaint Classification & Solution System
Stage A: Independent Classification (Main Problem, Category, Keywords, Location, Confidence)
Stage B: Verified Solution Generation strictly locked to taxonomy.py + Final Validation Gate
Stateless per request: zero cross-contamination between complaints or users.
"""

from __future__ import annotations

import difflib
import json
import logging
import os
import re
from typing import Any

from taxonomy import (
    CATEGORIES,
    COMPLAINT_TAXONOMY,
    DEPARTMENT_MAP,
    get_category_config,
    normalize_category_name,
    validate_complaint_result,
)

logger = logging.getLogger("fixflow_ai.nlp")

SEVERITIES = ["Low", "Medium", "High", "Critical"]

# Common English & civic misspellings -> clean corrections
MISSPELLING_MAP: dict[str, str] = {
    "pothol": "pothole", "pothols": "potholes", "pothle": "pothole", "pothles": "potholes",
    "pathole": "pothole", "patholes": "potholes", "potehole": "pothole", "potholle": "pothole",
    "pothool": "pothole", "potthole": "pothole", "pottholes": "potholes",
    "rood": "road", "raod": "road", "roadd": "road", "asphlat": "asphalt", "asphlt": "asphalt",
    "pavment": "pavement", "paveemnt": "pavement", "footpth": "footpath", "sidewlk": "sidewalk",
    "sinkhol": "sinkhole", "cratr": "crater", "crak": "crack", "craks": "cracks",
    "skiding": "skidding", "skidng": "skidding", "vehcle": "vehicle", "vehcles": "vehicles",
    "vehicel": "vehicle", "traffc": "traffic", "trafic": "traffic", "accidnt": "accident",
    "acident": "accident",
    "garbge": "garbage", "garbege": "garbage", "garbag": "garbage", "garabage": "garbage",
    "garbaje": "garbage", "gargage": "garbage", "tras": "trash", "trsh": "trash",
    "wste": "waste", "wast": "waste", "rubish": "rubbish", "rubbsh": "rubbish",
    "duump": "dump", "dustbn": "dustbin", "smeling": "smelling", "smellng": "smelling",
    "stinkng": "stinking", "sanitaton": "sanitation", "sanitaion": "sanitation",
    "watar": "water", "watre": "water", "waater": "water", "leek": "leak",
    "leekage": "leakage", "lekage": "leakage", "leakge": "leakage", "leking": "leaking",
    "leeking": "leaking", "pipline": "pipeline", "pipelne": "pipeline", "pype": "pipe",
    "pipp": "pipe", "brust": "burst", "burts": "burst", "driping": "dripping",
    "drinkng": "drinking", "suplly": "supply", "suply": "supply", "presure": "pressure",
    "shortge": "shortage",
    "stretlight": "streetlight", "stretlights": "streetlights", "streetlite": "streetlight",
    "streetlites": "streetlights", "streetligh": "streetlight", "streatlight": "streetlight",
    "stret": "street", "streat": "street", "ligt": "light", "ligts": "lights",
    "ligh": "light", "liht": "light", "brokn": "broken", "brocken": "broken", "brken": "broken",
    "damagd": "damaged", "damged": "damaged", "damge": "damage", "curnt": "current",
    "currnt": "current", "electrik": "electric", "electrc": "electric", "elctric": "electric",
    "electricty": "electricity", "bulp": "bulb", "poel": "pole", "fliker": "flicker",
    "flickring": "flickering", "workng": "working", "wrkng": "working", "glowng": "glowing",
    "drainag": "drainage", "drinage": "drainage", "dranage": "drainage", "drianage": "drainage",
    "dran": "drain", "drans": "drains", "sewr": "sewer", "sewge": "sewage",
    "sewagee": "sewage", "manhol": "manhole", "manhoel": "manhole", "cloggd": "clogged",
    "cloged": "clogged", "blockd": "blocked", "blokd": "blocked", "blokage": "blockage",
    "gutterr": "gutter", "stagnnt": "stagnant", "ovreflow": "overflow", "overflw": "overflow",
    "overflowng": "overflowing", "flod": "flood", "floodng": "flooding",
    "neer": "near", "opposit": "opposite", "oppposite": "opposite", "behnd": "behind",
    "besid": "beside", "juncton": "junction", "juncion": "junction", "markte": "market",
    "markt": "market", "schol": "school", "skool": "school", "hospitl": "hospital",
    "hosptal": "hospital", "colny": "colony", "clony": "colony", "villge": "village",
    "pleas": "please", "plese": "please", "plz": "please", "urgnt": "urgent",
    "urjent": "urgent", "urgentt": "urgent", "emergncy": "emergency",
    "dangrous": "dangerous", "dangrus": "dangerous", "hazzard": "hazard", "hasard": "hazard",
    "problm": "problem", "probelm": "problem", "prblm": "problem", "isue": "issue",
    "issu": "issue", "complnt": "complaint", "complant": "complaint", "repar": "repair",
    "repiar": "repair", "fiks": "fix", "chldren": "children", "peopl": "people",
    "pepole": "people", "hous": "house", "houes": "house", "arround": "around",
    "yesterdy": "yesterday", "mornng": "morning", "evning": "evening", "nght": "night",
    "deeep": "deep", "verry": "very", "realy": "really", "havy": "heavy", "hevy": "heavy",
    "immeadiately": "immediately", "immediatly": "immediately", "imediately": "immediately",
    "becaus": "because", "causng": "causing", "caussing": "causing", "smal": "small",
    "larg": "large", "sevear": "severe", "sevre": "severe", "happning": "happening",
    "hapening": "happening",
}

ENGLISH_CIVIC_VOCAB: list[str] = sorted(
    set(MISSPELLING_MAP.values())
    | {
        "about", "above", "across", "after", "already", "also", "always", "another",
        "around", "because", "before", "being", "below", "between", "broken",
        "building", "bus", "causing", "children", "clean", "clear", "closed",
        "collapsed", "colony", "coming", "complaint", "completely", "concrete",
        "consecutive", "corner", "could", "covered", "crater", "crossing", "danger",
        "dangerous", "dark", "days", "debris", "deep", "department", "dirty",
        "drain", "drainage", "drinking", "dripping", "dumping", "during", "dustbin",
        "eight", "electric", "electricity", "emergency", "evening", "every",
        "everyone", "falling", "filled", "first", "flickering", "flooding",
        "footpath", "foul", "front", "garbage", "gate", "going", "ground",
        "guardrail", "gutter", "hanging", "happening", "having", "hazard", "heavy",
        "highway", "hospital", "hours", "house", "immediately", "impact", "inside",
        "issue", "junction", "lane", "large", "leaking", "leakage", "leaving",
        "light", "lights", "litter", "located", "main", "making", "manhole",
        "market", "might", "minutes", "month", "morning", "multiple", "municipal",
        "near", "night", "odour", "odor", "open", "opposite", "other", "outside",
        "overflow", "overflowing", "park", "pavement", "pedestrian", "people",
        "pipe", "pipeline", "place", "plastic", "please", "pole", "pothole",
        "potholes", "pressure", "problem", "public", "rainwater", "repair",
        "residential", "right", "road", "rubbish", "safety", "sanitation", "school",
        "sector", "seven", "several", "severe", "sewage", "sewer", "shifted",
        "shock", "should", "sidewalk", "since", "sinkhole", "skidding", "small",
        "smell", "sparking", "stagnant", "still", "stinking", "stormwater",
        "street", "streetlight", "streetlights", "supply", "temple", "thank",
        "their", "there", "these", "thing", "things", "those", "three", "through",
        "today", "traffic", "transformer", "trash", "tree", "two-wheeler", "under",
        "underground", "unsafe", "until", "urgent", "urgently", "valve", "vehicle",
        "vehicles", "village", "wasting", "waste", "water", "weeks", "where",
        "which", "while", "wiring", "within", "without", "working", "would",
        "years", "yesterday",
    }
)

TELUGU_TRANSLIT_TYPOS: dict[str, str] = {
    "guntlu": "guntalu", "guntha": "gunta", "gunthalu": "guntalu", "veedi": "veedhi",
    "cheta": "chetta", "chettha": "chetta", "nelu": "neellu", "neelu": "neellu",
    "neru": "neeru", "velgatledu": "velagatledu", "velgatam": "velagatam",
    "panicheyatam": "panicheyatledu", "chikati": "cheekati", "chikatiga": "cheekati",
    "dagara": "daggara", "ayndi": "aindi", "avtundi": "avutundi", "karutundi": "kaarutundi",
    "chala": "chaala", "twaraga": "tvaraga", "karrent": "current", "kollayi": "kullayi",
    "morilu": "mori", "kaluva": "kalava", "undhi": "undi",
}

TELUGU_TRANSLIT_TOKENS: set[str] = {
    "maa", "ma", "mana", "lo", "daggara", "dagara", "pakkana", "mundu", "venaka",
    "undi", "undhi", "unnayi", "unnadi", "unnai", "indi", "aindi", "ayindi",
    "avutundi", "avtundi", "vastundi", "vastunnayi", "ravatledu", "velagatledu",
    "velagatam", "panicheyatledu", "cheyatledu", "ledu", "leru", "chaala", "chala",
    "pedda", "chinna", "mottam", "ninda", "bayataki", "ekkuva", "ikkada", "akkada",
    "veedhi", "veedi", "inti", "illu", "badi", "gudi", "roju", "rojulu", "varam",
    "raatri", "ratri", "pramadam", "ibbandi", "kashtam", "dayachesi", "tvaraga",
    "cheyandi", "cheyyandi", "gunta", "guntalu", "goyyi", "goyyalu", "daari",
    "rasta", "pagilindi", "pagilipoyindi", "virigindi", "kankara", "chetta",
    "chetha", "kuppa", "kundi", "durgandham", "kampu", "nindipoyindi", "muriki",
    "neeru", "neellu", "manchi", "manci", "thagu", "taagu", "nalla", "kullayi",
    "kollayi", "kaarutundi", "karutundi", "karutunnayi", "paipu", "deepam",
    "deepalu", "laitu", "cheekati", "chikati", "stambham", "tegindi", "mori",
    "morilu", "kalava", "kaluva", "pongutundi", "poochukupoyindi", "poochindi",
    "nala", "padutunnayi", "jarugutunnayi", "padipoyindi", "poyindi",
}


def has_telugu_unicode(text: str) -> bool:
    return bool(re.search(r"[\u0C00-\u0C7F]", text))


def detect_language(text: str) -> str:
    has_te_script = has_telugu_unicode(text)
    words = re.findall(r"[A-Za-z]+", text.lower())
    te_hits = [w for w in words if w in TELUGU_TRANSLIT_TOKENS or w in TELUGU_TRANSLIT_TYPOS]

    if has_te_script and any("a" <= ch <= "z" for ch in text.lower()):
        return "Mixed English/Telugu"
    if has_te_script:
        return "Telugu"
    if len(te_hits) >= 2:
        ratio = len(te_hits) / max(1, len(words))
        return "Telugu (Transliterated)" if ratio >= 0.35 else "Mixed English/Telugu"
    if len(te_hits) == 1:
        return "Mixed English/Telugu"
    return "English"


def correct_spelling(text: str) -> tuple[str, list[dict[str, str]]]:
    """Stateless English & Telugu-transliteration spelling correction."""
    corrections: list[dict[str, str]] = []
    seen_pairs: set[tuple[str, str]] = set()
    tokens = re.findall(r"[A-Za-z]+|[^A-Za-z]+", text)
    out_parts: list[str] = []

    for idx, tok in enumerate(tokens):
        if not tok.isalpha():
            out_parts.append(tok)
            continue

        lower = tok.lower()
        if lower in TELUGU_TRANSLIT_TYPOS:
            fixed = TELUGU_TRANSLIT_TYPOS[lower]
            out_tok = fixed.capitalize() if tok[0].isupper() else fixed
            if (lower, fixed) not in seen_pairs and fixed != lower:
                if not (lower == "undhi" and fixed == "undi"):
                    corrections.append({"original": tok, "corrected": out_tok, "kind": "transliteration"})
                    seen_pairs.add((lower, fixed))
            out_parts.append(out_tok)
            continue

        if lower in TELUGU_TRANSLIT_TOKENS:
            out_parts.append(tok)
            continue

        if lower in MISSPELLING_MAP:
            fixed = MISSPELLING_MAP[lower]
            out_tok = fixed.capitalize() if tok[0].isupper() else fixed
            if (lower, fixed) not in seen_pairs and lower != fixed:
                corrections.append({"original": tok, "corrected": out_tok, "kind": "spelling"})
                seen_pairs.add((lower, fixed))
            out_parts.append(out_tok)
            continue

        if (
            len(lower) >= 5
            and not tok.isupper()
            and not (idx > 0 and tok[0].isupper())
            and lower not in ENGLISH_CIVIC_VOCAB
        ):
            matches = difflib.get_close_matches(lower, ENGLISH_CIVIC_VOCAB, n=1, cutoff=0.85)
            if matches and matches[0] != lower and matches[0][0] == lower[0]:
                fixed = matches[0]
                out_tok = fixed.capitalize() if tok[0].isupper() else fixed
                if (lower, fixed) not in seen_pairs:
                    corrections.append({"original": tok, "corrected": out_tok, "kind": "spelling"})
                    seen_pairs.add((lower, fixed))
                out_parts.append(out_tok)
                continue

        out_parts.append(tok)

    return "".join(out_parts), corrections


def extract_location_from_text(text: str) -> str:
    tenglish_patterns = [
        r"(?:maa\s+veedhi\s+lo|ma\s+veedhi\s+lo|veedhi\s+lo|in|at|near|opposite|beside|behind)?\s*([A-Z0-9][A-Za-z0-9\s\-]{2,45}?)\s+(?:daggara|dagara|pakkana|mundu)\b",
        r"\b([A-Z][A-Za-z0-9\-]*(?:\s+[A-Z0-9][A-Za-z0-9\-]*){0,3}\s+(?:metro|market|junction|circle|colony|nagar|road|street|gate|school|hospital|stop))\b",
    ]
    for pat in tenglish_patterns:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            candidate = re.sub(
                r"^(?:(?:maa|ma|mana)\s+(?:veedhi|colony|area|street)?\s*(?:lo)?\s*|in\s+|at\s+|near\s+|lo\s+)+",
                "",
                m.group(1).strip(),
                flags=re.IGNORECASE,
            ).strip(" ,.")
            generic = {"maa", "ma", "mana", "our street", "our colony", "the road", "veedhi", "colony"}
            if len(candidate) >= 3 and candidate.lower() not in generic:
                return candidate

    en_patterns = [
        r"\b(?:near|at|opposite|outside|beside|behind|in front of)\s+([A-Za-z0-9][A-Za-z0-9\.\s,\-]{2,48}?)(?=[,\.;!\?]|$|\s+(?:there|and|is|are|was|has|causing|with|for|since)\b)",
    ]
    for pat in en_patterns:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            candidate = m.group(1).strip(" ,.")
            generic = {"my house", "our house", "the house", "here", "this area", "our street", "the street", "the road"}
            if len(candidate) >= 3 and candidate.lower() not in generic:
                return candidate

    te_m = re.search(r"(?:మా\s+వీధిలో\s+|మన\s+వీధిలో\s+)?([\u0C00-\u0C7F0-9\s]{3,40}?)\s+(?:దగ్గర|వద్ద|పక్కన|ముందు)", text)
    if te_m:
        cand = te_m.group(1).strip(" ,.")
        cand = re.sub(r"^(?:మా|మన)\s+(?:వీధిలో|కాలనీలో)?\s*", "", cand).strip()
        if len(cand) >= 3:
            return cand

    return ""


def _estimate_severity(text: str, category: str) -> tuple[str, str]:
    lower = text.lower()
    critical_terms = [
        "electrocution", "live wire", "sparking", "collapse", "collapsed", "open manhole",
        "burst", "gushing", "accident", "pramadam",
        "emergency", "sinkhole", "deep crater", "major flood", "toxic", "shock", "tegindi",
    ]
    high_terms = [
        "deep", "pedda", "big", "dangerous", "dark", "cheekati", "pitch dark", "overflowing",
        "pongutundi", "blocked", "main road", "junction", "heavy", "chaala", "weeks",
        "days", "rojulu", "traffic", "skid", "skidding", "padutunnayi", "foul",
        "durgandham", "kampu", "multiple",
    ]
    low_terms = ["minor", "small", "chinna", "cosmetic", "faded", "slight", "paint", "trim"]

    crit_hits = [t for t in critical_terms if t in lower]
    high_hits = [t for t in high_terms if t in lower]
    low_hits = [t for t in low_terms if t in lower]

    if crit_hits:
        return "Critical", f"critical safety indicator(s): {', '.join(crit_hits[:3])}"
    if len(high_hits) >= 2 or (high_hits and category in {"Water Leakage", "Drainage Blockage", "Pothole"}):
        return "High", f"elevated public impact indicator(s): {', '.join(high_hits[:3])}"
    if low_hits and not high_hits:
        return "Low", f"minor impact indicator(s): {', '.join(low_hits[:2])}"
    return "Medium", "standard civic priority based on complaint details"


def _translate_telugu_to_english(
    cleaned_text: str,
    extracted_loc: str,
    category: str,
) -> str:
    lower = cleaned_text.lower()
    loc_phrase = f" near {extracted_loc}" if extracted_loc else " on the road/street"

    if category == "Pothole":
        size = "large " if any(k in lower for k in ["pedda", "deep", "big", "పెద్ద"]) else ""
        return f"There is a {size}pothole on the road{loc_phrase} requiring repair."
    if category == "Road Damage":
        return f"The road surface or pavement is damaged{loc_phrase} requiring inspection and resurfacing."
    if category == "Garbage Overflow":
        smell = " causing a strong foul smell" if any(k in lower for k in ["durgandham", "kampu", "smell", "దుర్గంధం"]) else ""
        return f"Garbage is overflowing{loc_phrase}{smell}."
    if category == "Water Leakage":
        return f"A drinking/clean water pipeline is leaking{loc_phrase} and wasting water."
    if category == "Water Supply Problem":
        return f"Residents are facing a water supply interruption or low water pressure{loc_phrase}."
    if category == "Streetlight Failure":
        dark = ", leaving the street dark at night" if any(k in lower for k in ["cheekati", "raatri", "ratri", "night", "చీకటి"]) else ""
        return f"Streetlights are not working{loc_phrase}{dark}."
    if category == "Drainage Blockage":
        return f"The drainage line is blocked{loc_phrase} and dirty sewage water is overflowing."
    return cleaned_text


# ---------------------------------------------------------------------------
# STAGE A: INDEPENDENT CLASSIFICATION
# ---------------------------------------------------------------------------


def _stage_a_rule_based(
    title: str,
    description: str,
    selected_category: str,
    location: str,
    has_image: bool,
) -> dict[str, Any]:
    """
    Stage A rule-based classifier: identifies main problem, category, keywords,
    location, and honest confidence without inventing precision.
    """
    raw_desc = description.strip()
    detected_lang = detect_language(f"{title} {raw_desc}".strip())
    corrected_desc, spelling_corrections = correct_spelling(raw_desc)
    corrected_title, _ = correct_spelling(title.strip())
    combined_clean = f"{corrected_title} {corrected_desc}".strip()
    lower = combined_clean.lower()

    extracted_loc = extract_location_from_text(corrected_desc) or extract_location_from_text(raw_desc)
    effective_loc = location.strip() or extracted_loc

    # Ambiguous water-on-road check (e.g., "Road lo water undhi.")
    mentions_road_water = bool(
        re.search(r"\b(road|street|veedhi|daari|lane)\b", lower)
        and re.search(r"\b(water|neeru|neellu|నీరు|నీళ్ళు)\b", lower)
    )
    has_specific_water_cause = bool(
        re.search(
            r"\b(pipe|pipeline|paipu|tap|nalla|kullayi|leak|leaking|leakage|kaarutundi|burst|drain|drainage|sewage|sewer|mori|muriki|manhole|gutter|pothole|gunta|goyyi|supply|pressure|shortage)\b|పైపు|కారుతోంది|డ్రైనేజీ|మోరి|మురికి|గుంత",
            lower,
        )
    )
    if mentions_road_water and not has_specific_water_cause:
        return {
            "original_description": raw_desc,
            "corrected_description": corrected_desc,
            "detected_language": detected_lang,
            "spelling_corrections": spelling_corrections,
            "main_problem": "Water accumulated or present on the road with unspecified cause.",
            "category": "Uncertain",
            "important_keywords": ["road", "water"],
            "location": effective_loc,
            "extracted_location": extracted_loc,
            "severity": "Medium",
            "severity_reason": "preliminary severity pending cause clarification",
            "confidence_score": None,
            "confidence_percent": None,
            "confidence_level": "Uncertain",
            "is_ambiguous": True,
            "clarification_question": (
                "Water is reported on the road, but the cause is uncertain. Is it caused by a leaking "
                "drinking water pipeline, an overflowing drainage/sewer line, or rainwater collected in a pothole?"
            ),
            "analysis_source": "rule_based_fallback",
            "fallback_reason": "GEMINI_API_KEY unavailable",
            "vision_used": False,
        }

    # Contextual scoring across all 8 canonical taxonomy categories
    scores: dict[str, int] = {cat: 0 for cat in CATEGORIES}
    matched_kw: dict[str, list[str]] = {cat: [] for cat in CATEGORIES}

    if re.search(r"(pothole|gunta|guntalu|goyyi|crater).*(water|neeru|neellu)|(water|neeru).*(pothole|gunta|goyyi)", lower):
        scores["Pothole"] += 7
        matched_kw["Pothole"].append("water-filled pothole")

    if re.search(r"(drainage|drain|sewage|sewer|mori|kalava|gutter|muriki).*(water|neeru|overflow|pongutundi|block|clog)|drainage\s+water", lower):
        scores["Drainage Blockage"] += 7
        matched_kw["Drainage Blockage"].append("drainage overflow")

    if re.search(r"(pipe|pipeline|paipu|tap|nalla|kullayi|manchi neeru|manci neeru).*(leak|leaking|leakage|burst|kaarutundi|karutundi|pagilindi)", lower):
        scores["Water Leakage"] += 7
        matched_kw["Water Leakage"].append("pipeline water leak")

    if re.search(r"(no water|low water pressure|water shortage|water supply|manchi neeru ravatledu|neellu ravatledu|not coming).*(water|supply|tap|neeru|neellu)?", lower):
        scores["Water Supply Problem"] += 7
        matched_kw["Water Supply Problem"].append("water supply disruption")

    for cat_name, cfg in COMPLAINT_TAXONOMY.items():
        for syn in cfg["keywords_and_synonyms"]:
            if has_telugu_unicode(syn):
                if syn in combined_clean:
                    scores[cat_name] += 4
                    matched_kw[cat_name].append(syn)
            else:
                if re.search(r"\b" + re.escape(syn.lower()) + r"\b", lower):
                    scores[cat_name] += 4
                    matched_kw[cat_name].append(syn)

    if re.search(r"(street\s*light|streetlight|veedhi deepam|deepalu|lamp|bulb).*(not working|broken|off|dead|dark|velagatledu|flicker|outage)", lower):
        scores["Streetlight Failure"] += 6
        matched_kw["Streetlight Failure"].append("streetlight not working")

    if scores["Pothole"] > 0 and scores["Road Damage"] > 0:
        if any(k in lower for k in ["pothole", "potholes", "gunta", "guntalu", "goyyi", "గుంత"]):
            scores["Pothole"] += 3

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    top_cat, top_score = ranked[0]
    second_cat, second_score = ranked[1]

    normalized_selected = normalize_category_name(selected_category)
    word_count = len(re.findall(r"[\w\u0C00-\u0C7F]+", raw_desc))

    if top_score == 0 and normalized_selected is None:
        return {
            "original_description": raw_desc,
            "corrected_description": corrected_desc,
            "detected_language": detected_lang,
            "spelling_corrections": spelling_corrections,
            "main_problem": "Unspecified civic issue — description does not identify a concrete infrastructure problem.",
            "category": "Uncertain",
            "important_keywords": [],
            "location": effective_loc,
            "extracted_location": extracted_loc,
            "severity": "Medium",
            "severity_reason": "preliminary severity pending clarification",
            "confidence_score": None,
            "confidence_percent": None,
            "confidence_level": "Uncertain",
            "is_ambiguous": True,
            "clarification_question": (
                "Your complaint does not specify the exact infrastructure issue. Could you clarify whether "
                "it is a Pothole, Water Leakage, Garbage Overflow, Streetlight Failure, Drainage Blockage, "
                "Road Damage, or Water Supply Problem?"
            ),
            "analysis_source": "rule_based_fallback",
            "fallback_reason": "GEMINI_API_KEY unavailable",
            "vision_used": False,
        }

    if second_score >= 4 and (top_score - second_score) <= 1 and normalized_selected is None:
        return {
            "original_description": raw_desc,
            "corrected_description": corrected_desc,
            "detected_language": detected_lang,
            "spelling_corrections": spelling_corrections,
            "main_problem": f"Conflicting civic symptoms mentioning both {top_cat} and {second_cat}.",
            "category": "Uncertain",
            "important_keywords": list(dict.fromkeys(matched_kw[top_cat] + matched_kw[second_cat]))[:6],
            "location": effective_loc,
            "extracted_location": extracted_loc,
            "severity": "Medium",
            "severity_reason": "preliminary severity pending clarification",
            "confidence_score": None,
            "confidence_percent": None,
            "confidence_level": "Uncertain",
            "is_ambiguous": True,
            "clarification_question": (
                f"Your description mentions both '{top_cat}' and '{second_cat}'. "
                "Which specific issue should be addressed first?"
            ),
            "analysis_source": "rule_based_fallback",
            "fallback_reason": "GEMINI_API_KEY unavailable",
            "vision_used": False,
        }

    if top_score == 0 and normalized_selected is not None:
        if word_count < 6:
            return {
                "original_description": raw_desc,
                "corrected_description": corrected_desc,
                "detected_language": detected_lang,
                "spelling_corrections": spelling_corrections,
                "main_problem": f"Brief report submitted under {normalized_selected} requiring more detail.",
                "category": "Uncertain",
                "important_keywords": [],
                "location": effective_loc,
                "extracted_location": extracted_loc,
                "severity": "Medium",
                "severity_reason": "insufficient detail",
                "confidence_score": 0.40,
                "confidence_percent": 40,
                "confidence_level": "Low",
                "is_ambiguous": True,
                "clarification_question": COMPLAINT_TAXONOMY[normalized_selected]["clarification_questions"][0],
                "analysis_source": "rule_based_fallback",
                "fallback_reason": "GEMINI_API_KEY unavailable",
                "vision_used": False,
            }
        chosen_cat = normalized_selected
        conf_score = 0.65
        conf_level = "Medium"
        clar_q = COMPLAINT_TAXONOMY[chosen_cat]["clarification_questions"][0]
    else:
        chosen_cat = top_cat
        margin = top_score - second_score
        if top_score >= 7 or (top_score >= 4 and margin >= 3 and word_count >= 5):
            conf_score = round(min(0.95, 0.80 + min(0.15, top_score * 0.015)), 2)
            conf_level = "High"
            clar_q = ""
        else:
            conf_score = round(min(0.76, 0.60 + top_score * 0.02), 2)
            conf_level = "Medium"
            clar_q = COMPLAINT_TAXONOMY[chosen_cat]["clarification_questions"][0]

    severity, sev_reason = _estimate_severity(combined_clean, chosen_cat)

    if detected_lang in ("Telugu", "Telugu (Transliterated)", "Mixed English/Telugu"):
        corrected_desc = _translate_telugu_to_english(corrected_desc, extracted_loc, chosen_cat)

    keywords_found = list(dict.fromkeys(matched_kw[chosen_cat]))[:6]
    main_problem_map = {
        "Pothole": "Pothole / road crater hazard on public carriageway",
        "Water Leakage": "Active water pipeline or tap leakage",
        "Garbage Overflow": "Overflowing or uncollected municipal garbage",
        "Streetlight Failure": "Non-functional or broken street lighting",
        "Drainage Blockage": "Blocked drainage channel or overflowing sewage",
        "Road Damage": "Structural road surface or footpath damage",
        "Water Supply Problem": "Interrupted or low-pressure municipal water supply",
        "Other": "General public civic infrastructure damage",
    }

    return {
        "original_description": raw_desc,
        "corrected_description": corrected_desc,
        "detected_language": detected_lang,
        "spelling_corrections": spelling_corrections,
        "main_problem": main_problem_map.get(chosen_cat, "Public infrastructure issue"),
        "category": chosen_cat,
        "important_keywords": keywords_found,
        "location": effective_loc,
        "extracted_location": extracted_loc,
        "severity": severity,
        "severity_reason": sev_reason,
        "confidence_score": conf_score,
        "confidence_percent": int(round(conf_score * 100)),
        "confidence_level": conf_level,
        "is_ambiguous": False,
        "clarification_question": clar_q,
        "analysis_source": "rule_based_fallback",
        "fallback_reason": "GEMINI_API_KEY unavailable",
        "vision_used": False,
    }


def stage_a_classify(
    title: str,
    description: str,
    selected_category: str = "Auto-Detect",
    location: str = "",
    image_bytes: bytes | None = None,
    image_mime: str | None = None,
) -> dict[str, Any]:
    """
    STAGE A: Independent classification.
    Supports Gemini API (when GEMINI_API_KEY is set) and falls back cleanly to
    _stage_a_rule_based when unavailable. Zero shared state between calls.
    """
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    has_image = bool(image_bytes and image_mime)
    raw_desc = description.strip()

    if not api_key:
        return _stage_a_rule_based(title, raw_desc, selected_category, location, has_image)

    try:
        from google import genai
        from google.genai import types
    except ImportError:
        return _stage_a_rule_based(title, raw_desc, selected_category, location, has_image)

    model_name = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    cat_list_str = "\n".join(f"- {c}" for c in CATEGORIES)

    prompt = f"""
You are Stage A (Classification Only) of FIXFLOW AI.
Analyze ONLY this single citizen complaint independently{' and the attached photo' if has_image else ''}.
Do NOT generate repair solutions in Stage A.

Complaint:
- Title: {title}
- Location Field: {location or '(extract from description if mentioned)'}
- User-Selected Category: {selected_category}
- Raw Description: {raw_desc}

Supported Categories (exact names):
{cat_list_str}
- Uncertain (if the cause or category is ambiguous, e.g. 'water on road' without saying whether it is a broken pipe, drainage overflow, or pothole)

Return ONLY valid JSON:
{{
  "detected_language": "<English|Telugu|Telugu (Transliterated)|Mixed English/Telugu>",
  "spelling_corrections": [{{"original": "...", "corrected": "...", "kind": "spelling|transliteration"}}],
  "corrected_description": "<clean corrected English description>",
  "main_problem": "<1 concise sentence identifying the main problem>",
  "category": "<one of the 8 supported categories or Uncertain>",
  "important_keywords": ["<kw1>", "<kw2>"],
  "extracted_location": "<extracted location or empty string>",
  "severity": "<Low|Medium|High|Critical>",
  "confidence_score": 0.85,
  "is_ambiguous": false,
  "clarification_question": "<question if Medium/Low/Uncertain else empty string>"
}}
""".strip()

    try:
        client = genai.Client(api_key=api_key)
        contents: list[Any] = [prompt]
        if has_image and image_bytes and image_mime:
            contents.append(types.Part.from_bytes(data=image_bytes, mime_type=image_mime))

        response = client.models.generate_content(
            model=model_name,
            contents=contents,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.1,
            ),
        )
        raw_text = (response.text or "").strip()
        if raw_text.startswith("```"):
            raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
            raw_text = re.sub(r"\s*```$", "", raw_text)

        parsed = json.loads(raw_text)
        is_ambiguous = bool(parsed.get("is_ambiguous", False))
        canonical_cat = normalize_category_name(parsed.get("category"))

        raw_conf = parsed.get("confidence_score")
        conf_score: float | None
        if raw_conf is None:
            conf_score = None
        else:
            try:
                conf_score = round(min(1.0, max(0.0, float(raw_conf))), 2)
            except (TypeError, ValueError):
                conf_score = None

        if canonical_cat is None or is_ambiguous or (conf_score is not None and conf_score < 0.55):
            is_ambiguous = True
            final_cat = "Uncertain"
            conf_level = "Low" if conf_score is not None else "Uncertain"
        elif conf_score is None:
            final_cat = canonical_cat
            conf_level = "Uncertain"
            is_ambiguous = True
        elif conf_score >= 0.80:
            final_cat = canonical_cat
            conf_level = "High"
        else:
            final_cat = canonical_cat
            conf_level = "Medium"

        sev = str(parsed.get("severity", "Medium")).strip().capitalize()
        if sev not in SEVERITIES:
            sev = "Medium"

        extracted_loc = str(parsed.get("extracted_location", "")).strip()
        effective_loc = location.strip() or extracted_loc
        clar_q = str(parsed.get("clarification_question", "")).strip()
        if is_ambiguous and not clar_q:
            clar_q = (
                "The complaint details are not specific enough to confirm a category. "
                "Please clarify the exact cause and location of the issue."
            )
        elif conf_level == "Medium" and not clar_q and final_cat in COMPLAINT_TAXONOMY:
            clar_q = COMPLAINT_TAXONOMY[final_cat]["clarification_questions"][0]

        raw_corr = parsed.get("spelling_corrections", [])
        corrs = [
            {
                "original": str(c["original"]),
                "corrected": str(c["corrected"]),
                "kind": str(c.get("kind", "spelling")),
            }
            for c in (raw_corr if isinstance(raw_corr, list) else [])
            if isinstance(c, dict) and c.get("original") and c.get("corrected")
        ][:12]

        return {
            "original_description": raw_desc,
            "corrected_description": str(parsed.get("corrected_description", "")).strip() or raw_desc,
            "detected_language": str(parsed.get("detected_language", "English")),
            "spelling_corrections": corrs,
            "main_problem": str(parsed.get("main_problem", "")).strip() or "Public infrastructure complaint.",
            "category": final_cat,
            "important_keywords": [str(k) for k in parsed.get("important_keywords", [])][:8],
            "location": effective_loc,
            "extracted_location": extracted_loc,
            "severity": sev,
            "severity_reason": "assessed during Gemini Stage A classification",
            "confidence_score": conf_score,
            "confidence_percent": int(round(conf_score * 100)) if conf_score is not None else None,
            "confidence_level": conf_level,
            "is_ambiguous": is_ambiguous,
            "clarification_question": clar_q,
            "analysis_source": "gemini_vision" if has_image else "gemini_text",
            "fallback_reason": "",
            "vision_used": has_image,
        }
    except Exception as exc:
        logger.warning("Gemini Stage A failed, switching to rule-based fallback: %s", exc)
        fb = _stage_a_rule_based(title, raw_desc, selected_category, location, has_image)
        fb["fallback_reason"] = "Gemini API unavailable or rejected"
        return fb


# ---------------------------------------------------------------------------
# STAGE B: CATEGORY-LOCKED SOLUTION GENERATION + STRICT VALIDATION
# ---------------------------------------------------------------------------


def stage_b_generate_solution(
    stage_a: dict[str, Any],
    override_solution: str | list[str] | None = None,
) -> dict[str, Any]:
    """
    STAGE B: Generates department & solution ONLY after Stage A classification.
    - Never changes the category independently.
    - Never generates a definitive solution when confidence is Low or Uncertain.
    - Validates final (category, department, solution) via validate_complaint_result()
      and falls back to the verified taxonomy template if validation rejects a mismatch.
    """
    category = stage_a["category"]
    conf_level = stage_a["confidence_level"]
    is_ambiguous = stage_a["is_ambiguous"] or category == "Uncertain"

    # Low confidence or ambiguous -> DO NOT generate a definitive solution
    if is_ambiguous or conf_level in ("Low", "Uncertain"):
        clar_q = stage_a.get("clarification_question") or (
            "Please provide more details about the issue so FIXFLOW AI can route it to the right department."
        )
        return {
            "detected_category": "Uncertain",
            "recommended_department": "Pending Clarification (Needs User Input)",
            "solution_summary": "",
            "next_steps": [],
            "classification_status": "Uncertain — Clarification Needed",
            "clarification_question": clar_q,
            "validation_passed": False,
            "validation_message": "Definitive solution withheld because classification confidence is Low/Uncertain.",
        }

    cfg = get_category_config(category)
    if cfg is None:
        return {
            "detected_category": "Uncertain",
            "recommended_department": "Pending Clarification (Needs User Input)",
            "solution_summary": "",
            "next_steps": [],
            "classification_status": "Uncertain — Clarification Needed",
            "clarification_question": "Unable to map category cleanly. Please clarify the issue type.",
            "validation_passed": False,
            "validation_message": f"Unknown category '{category}'.",
        }

    locked_category = cfg["name"]
    locked_department = cfg["department"]
    approved_summary = cfg["approved_solution_templates"][0]
    approved_actions = list(cfg["recommended_actions"])

    validation_note = ""
    if override_solution is not None:
        is_valid, val_msg = validate_complaint_result(
            locked_category, locked_department, override_solution
        )
        if not is_valid:
            logger.warning("Stage B validation rejected mismatched solution: %s", val_msg)
            validation_note = f"Rejected mismatched solution ({val_msg}); applied verified {locked_category} template."
        else:
            if isinstance(override_solution, list):
                approved_actions = [str(s) for s in override_solution]
            else:
                approved_summary = str(override_solution)

    final_ok, final_msg = validate_complaint_result(
        locked_category,
        locked_department,
        {"summary": approved_summary, "recommended_actions": approved_actions},
    )
    if not final_ok:
        approved_summary = cfg["approved_solution_templates"][0]
        approved_actions = list(cfg["recommended_actions"])
        final_ok, final_msg = validate_complaint_result(
            locked_category, locked_department, approved_summary
        )

    if conf_level == "Medium":
        status_label = "Medium Confidence — Clarification Suggested"
        clar_q = stage_a.get("clarification_question") or cfg["clarification_questions"][0]
    else:
        status_label = "High Confidence — Ready for User Confirmation"
        clar_q = ""

    return {
        "detected_category": locked_category,
        "recommended_department": locked_department,
        "solution_summary": approved_summary,
        "next_steps": approved_actions,
        "classification_status": status_label,
        "clarification_question": clar_q,
        "validation_passed": final_ok,
        "validation_message": validation_note or final_msg,
    }


def analyze_complaint_intelligent(
    title: str,
    description: str,
    selected_category: str = "Auto-Detect",
    location: str = "",
    image_bytes: bytes | None = None,
    image_mime: str | None = None,
) -> dict[str, Any]:
    """
    Full two-stage pipeline:
      1. Stage A classifies the complaint independently.
      2. Stage B retrieves and validates the category-locked solution.
    """
    stage_a = stage_a_classify(
        title=title,
        description=description,
        selected_category=selected_category,
        location=location,
        image_bytes=image_bytes,
        image_mime=image_mime,
    )
    stage_b = stage_b_generate_solution(stage_a)

    source = stage_a["analysis_source"]
    label_map = {
        "gemini_vision": "Google Gemini Vision + Text AI",
        "gemini_text": "Google Gemini Multilingual AI",
        "rule_based_fallback": "Rule-Based Multilingual Fallback (Text Only)",
    }
    image_note = (
        " Uploaded image was stored securely; note that rule-based fallback performs text analysis only and does NOT run AI visual image recognition."
        if (image_bytes and source == "rule_based_fallback")
        else ""
    )
    kw_str = ", ".join(stage_a["important_keywords"][:4])
    kw_note = f" Important keywords: {kw_str}." if kw_str else ""
    reasoning = (
        f"Stage A ({stage_a['detected_language']}, {stage_a['confidence_level']} confidence): "
        f"{stage_a['main_problem']}.{kw_note} "
        f"Stage B validation: {stage_b['validation_message']}{image_note}"
    )

    return {
        "original_description": stage_a["original_description"],
        "corrected_description": stage_a["corrected_description"],
        "detected_language": stage_a["detected_language"],
        "spelling_corrections": stage_a["spelling_corrections"],
        "extracted_intent": stage_a["main_problem"],
        "important_keywords": stage_a["important_keywords"],
        "extracted_location": stage_a["extracted_location"],
        "detected_category": stage_b["detected_category"],
        "severity": stage_a["severity"],
        "recommended_department": stage_b["recommended_department"],
        "solution_summary": stage_b["solution_summary"],
        "next_steps": stage_b["next_steps"],
        "confidence_score": stage_a["confidence_score"],
        "confidence_percent": stage_a["confidence_percent"],
        "confidence_level": stage_a["confidence_level"],
        "is_ambiguous": stage_a["is_ambiguous"] or stage_b["detected_category"] == "Uncertain",
        "clarification_question": stage_b["clarification_question"],
        "classification_status": stage_b["classification_status"],
        "validation_passed": stage_b["validation_passed"],
        "validation_message": stage_b["validation_message"],
        "reasoning": reasoning,
        "analysis_source": source,
        "analysis_label": label_map.get(source, "Rule-Based Multilingual Fallback (Text Only)"),
        "vision_used": stage_a["vision_used"],
    }
