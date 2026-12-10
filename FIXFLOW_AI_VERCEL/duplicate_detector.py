"""
FIXFLOW AI — Smart Multilingual Duplicate Complaint Detection Engine
Detects duplicate civic complaints across English, Telugu Unicode, Telugu transliteration,
and misspelled text using category compatibility, location matching, and normalized text similarity.
"""

from __future__ import annotations

import difflib
import re
from typing import Any

from nlp_engine import has_telugu_unicode

# Stopwords excluded from location & text comparison
LOCATION_STOPWORDS = {
    "near", "at", "in", "on", "opposite", "beside", "behind", "outside", "front",
    "of", "the", "a", "an", "and", "to", "from", "by", "road", "street", "lane",
    "rd", "st", "area", "ward", "zone", "daggara", "dagara", "pakkana", "mundu",
    "lo", "veedhi", "hyderabad", "telangana", "andhra", "pradesh", "india",
}

TEXT_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "in", "on", "at",
    "to", "for", "of", "and", "or", "with", "from", "near", "by", "there", "here",
    "this", "that", "it", "our", "my", "very", "big", "large", "small", "please",
    "fix", "urgent", "urgently", "immediately", "requiring", "repair", "inspection",
    "has", "have", "had", "not", "no", "since", "days", "creating", "hazard",
    "daggara", "dagara", "pakkana", "mundu", "undi", "undhi", "umdi", "pedda",
    "chaala", "chala", "lo", "maa", "ma", "veedhi",
}

# Lightweight Telugu Unicode -> Latin phonetic transliteration for place & keyword matching
_TE_VOWELS = {
    "అ": "a", "ఆ": "aa", "ఇ": "i", "ఈ": "ee", "ఉ": "u", "ఊ": "oo",
    "ఎ": "e", "ఏ": "e", "ఐ": "ai", "ఒ": "o", "ఓ": "o", "ఔ": "au",
}
_TE_MATRAS = {
    "ా": "a", "ి": "i", "ీ": "ee", "ు": "u", "ూ": "oo",
    "ె": "e", "ే": "e", "ై": "ai", "ొ": "o", "ో": "o", "ౌ": "au",
    "్": "", "ం": "m", "ః": "h",
}
_TE_CONSONANTS = {
    "క": "k", "ఖ": "kh", "గ": "g", "ఘ": "gh",
    "చ": "ch", "ఛ": "ch", "జ": "j", "ఝ": "jh",
    "ట": "t", "ఠ": "th", "డ": "d", "ఢ": "dh", "ణ": "n",
    "త": "t", "థ": "th", "ద": "d", "ధ": "dh", "న": "n",
    "ప": "p", "ఫ": "f", "బ": "b", "భ": "bh", "మ": "m",
    "య": "y", "ర": "r", "ల": "l", "వ": "v",
    "శ": "sh", "ష": "sh", "స": "s", "హ": "h", "ళ": "l", "ఱ": "r",
}

# Canonical semantic concept mapping for cross-phrasing text similarity
_CONCEPT_SYNONYMS: dict[str, str] = {
    "potholes": "pothole", "crater": "pothole", "craters": "pothole", "pit": "pothole",
    "gunta": "pothole", "gumta": "pothole", "guntalu": "pothole", "goyyi": "pothole",
    "rod": "road", "roddupai": "road", "roddulo": "road", "daari": "road",
    "leaking": "leak", "leakage": "leak", "burst": "leak", "dripping": "leak",
    "kaarutundi": "leak", "karutundi": "leak",
    "pipeline": "pipe", "pipes": "pipe", "paipu": "pipe", "tap": "pipe",
    "trash": "garbage", "waste": "garbage", "rubbish": "garbage", "litter": "garbage",
    "chetta": "garbage", "chetha": "garbage", "kuppa": "garbage", "dustbin": "bin", "bins": "bin",
    "overflowing": "overflow", "pongutundi": "overflow", "nindipoyindi": "overflow",
    "streetlights": "streetlight", "lights": "streetlight", "light": "streetlight",
    "lamp": "streetlight", "lamps": "streetlight", "deepam": "streetlight", "deepalu": "streetlight",
    "dark": "darkness", "cheekati": "darkness",
    "drain": "drainage", "drains": "drainage", "sewer": "drainage", "sewage": "drainage",
    "gutter": "drainage", "mori": "drainage", "kalava": "drainage",
    "clogged": "blocked", "blockage": "blocked", "poochukupoyindi": "blocked",
    "damaged": "broken", "cracked": "broken", "pagilindi": "broken", "non-functional": "broken",
}

SEVERITY_ORDER = ["Low", "Medium", "High", "Critical"]


def transliterate_telugu_to_latin(text: str) -> str:
    """Convert Telugu Unicode syllables into approximate Latin characters for matching."""
    if not has_telugu_unicode(text):
        return text
    out: list[str] = []
    chars = list(text)
    i = 0
    while i < len(chars):
        ch = chars[i]
        if ch in _TE_VOWELS:
            out.append(_TE_VOWELS[ch])
        elif ch in _TE_CONSONANTS:
            base = _TE_CONSONANTS[ch]
            nxt = chars[i + 1] if i + 1 < len(chars) else ""
            if nxt == "్":
                out.append(base)
                i += 1
            elif nxt in _TE_MATRAS:
                out.append(base + _TE_MATRAS[nxt])
                i += 1
            else:
                out.append(base + "a")
        elif ch in _TE_MATRAS:
            out.append(_TE_MATRAS[ch])
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _normalize_location_tokens(loc_text: str) -> tuple[list[str], set[str]]:
    """Return (meaningful_alpha_tokens, numeric_identifiers) for a location string."""
    was_telugu = has_telugu_unicode(loc_text or "")
    latin = transliterate_telugu_to_latin(loc_text or "").lower()
    if was_telugu:
        # Normalize Telugu long-vowel transliterations to match common English spellings
        latin = latin.replace("aa", "a").replace("oo", "u").replace("ee", "i")
    raw_tokens = re.findall(r"[a-z0-9]+", latin)
    nums = {t for t in raw_tokens if t.isdigit()}
    alpha = [t for t in raw_tokens if not t.isdigit() and t not in LOCATION_STOPWORDS and len(t) >= 2]
    return alpha, nums


def compute_location_similarity(loc_a: str, loc_b: str) -> float:
    """
    Compute location similarity in [0.0, 1.0].
    Strictly separates distinct numeric identifiers (e.g. Sector 5 vs Sector 2, Pillar 100 vs Pillar 200).
    """
    tokens_a, nums_a = _normalize_location_tokens(loc_a)
    tokens_b, nums_b = _normalize_location_tokens(loc_b)

    if not tokens_a or not tokens_b:
        return 0.0

    # Distinct numeric identifiers at the same generic place (e.g. Lane 4 vs Lane 9) -> different locations!
    if nums_a and nums_b and not (nums_a & nums_b):
        return 0.0

    matched = 0.0
    used_b: set[int] = set()
    for ta in tokens_a:
        if ta in tokens_b:
            idx = tokens_b.index(ta)
            if idx not in used_b:
                matched += 1.0
                used_b.add(idx)
                continue
        # Fuzzy match for minor spelling/transliteration variants (e.g. madhpur vs madhapur)
        best_ratio = 0.0
        best_idx = -1
        for idx, tb in enumerate(tokens_b):
            if idx in used_b:
                continue
            ratio = difflib.SequenceMatcher(None, ta, tb).ratio()
            if ratio > best_ratio:
                best_ratio = ratio
                best_idx = idx
        if best_ratio >= 0.80 and best_idx != -1:
            matched += best_ratio
            used_b.add(best_idx)

    union_size = len(set(tokens_a) | set(tokens_b))
    jaccard = matched / max(1, union_size)
    min_containment = matched / max(1, min(len(tokens_a), len(tokens_b)))

    # Bonus if numbers also match (e.g. Pillar 1742 == Pillar 1742)
    num_bonus = 0.12 if (nums_a and nums_b and (nums_a & nums_b)) else 0.0
    score = min(1.0, (0.55 * jaccard) + (0.45 * min_containment) + num_bonus)
    return round(score, 3)


def _normalize_text_concepts(text: str) -> set[str]:
    latin = transliterate_telugu_to_latin(text or "").lower()
    words = re.findall(r"[a-z]{2,}", latin)
    concepts: set[str] = set()
    for w in words:
        if w in TEXT_STOPWORDS:
            continue
        concepts.add(_CONCEPT_SYNONYMS.get(w, w))
    return concepts


def compute_text_similarity(text_a: str, text_b: str) -> float:
    """Compute normalized semantic + fuzzy concept similarity in [0.0, 1.0]."""
    c_a = _normalize_text_concepts(text_a)
    c_b = _normalize_text_concepts(text_b)
    if not c_a or not c_b:
        return 0.0

    matched = 0.0
    for ta in c_a:
        if ta in c_b:
            matched += 1.0
        else:
            best = max((difflib.SequenceMatcher(None, ta, tb).ratio() for tb in c_b), default=0.0)
            if best >= 0.80:
                matched += best

    jaccard = matched / max(1, len(c_a | c_b))
    containment = matched / max(1, min(len(c_a), len(c_b)))
    seq = difflib.SequenceMatcher(
        None,
        " ".join(sorted(c_a)),
        " ".join(sorted(c_b)),
    ).ratio()

    return round(min(1.0, 0.45 * jaccard + 0.35 * containment + 0.20 * seq), 3)


def calculate_escalated_severity(base_severity: str, report_count: int) -> str:
    """
    Escalate priority when multiple citizens report the same issue:
    - 1 report: base_severity
    - 2 reports: +1 tier (Low->Medium, Medium->High, High->Critical)
    - 3+ reports: +2 tiers capped at Critical
    """
    if base_severity not in SEVERITY_ORDER:
        base_severity = "Medium"
    idx = SEVERITY_ORDER.index(base_severity)
    if report_count >= 3:
        new_idx = min(len(SEVERITY_ORDER) - 1, idx + 2)
    elif report_count == 2:
        new_idx = min(len(SEVERITY_ORDER) - 1, idx + 1)
    else:
        new_idx = idx
    return SEVERITY_ORDER[new_idx]


def find_duplicate_complaint(
    *,
    category: str,
    location: str,
    title: str,
    corrected_description: str,
    original_description: str,
    candidates: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """
    Find the best matching open main complaint among `candidates`.
    Returns match dict or None if no duplicate qualifies.
    Never merges:
      - Uncertain categories
      - Different categories (unrelated problems)
      - Different locations
    """
    if not category or category == "Uncertain":
        return None
    if not location or len(location.strip()) < 3:
        return None

    combined_new_text = f"{title} {corrected_description or original_description}".strip()
    best_match: dict[str, Any] | None = None
    best_score = 0.0

    for cand in candidates:
        # Only link to main open complaints of the exact same category
        if cand.get("parent_complaint_id") is not None:
            continue
        if cand.get("status") == "Resolved":
            continue
        if cand.get("category") != category:
            continue

        cand_loc = cand.get("location") or cand.get("extracted_location") or ""
        loc_sim = compute_location_similarity(location, cand_loc)
        if loc_sim < 0.55:
            continue

        cand_text = f"{cand.get('title', '')} {cand.get('corrected_description', '')} {cand.get('description', '')}".strip()
        text_sim = compute_text_similarity(combined_new_text, cand_text)
        if text_sim < 0.28:
            continue

        overall = round((0.50 * loc_sim) + (0.35 * text_sim) + 0.15, 3)  # +0.15 for exact category match
        if overall >= 0.62 and overall > best_score:
            best_score = overall
            best_match = {
                "main_complaint_id": cand["id"],
                "main_complaint_code": cand["complaint_code"],
                "main_title": cand.get("title", ""),
                "main_location": cand_loc,
                "main_status": cand.get("status", "Submitted"),
                "main_report_count": int(cand.get("report_count") or 1),
                "similarity_score": min(0.99, overall),
                "similarity_percent": int(round(min(0.99, overall) * 100)),
                "location_similarity": loc_sim,
                "text_similarity": text_sim,
                "reason": (
                    f"Matched main complaint {cand['complaint_code']} "
                    f"({category} at '{cand_loc}', {int(round(min(0.99, overall) * 100))}% combined similarity)."
                ),
            }

    return best_match
