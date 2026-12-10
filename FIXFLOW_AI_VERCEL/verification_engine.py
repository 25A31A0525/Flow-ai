"""
FIXFLOW AI — Fake Complaint Detection & Verification System Engine
Provides non-punitive AI & rule-based verification checks to flag suspicious,
inconsistent, incomplete, contradictory, or potentially irrelevant complaints for
human administrator review.

CRITICAL DESIGN RULES:
- Never automatically reject a complaint based on AI or heuristic checks alone.
- AI/heuristic checks may only assign 'Unverified' or 'Verification Required'.
- Administrators make all final verification decisions ('Verified', 'Under Investigation',
  'Rejected' with mandatory reason, or restore).
- Rule-based image fallback inspects factual image metadata/pixel variance via Pillow
  and NEVER claims to perform AI visual scene recognition.
- Photographs are optional and never mandatory for complaint submission.
"""

from __future__ import annotations

import io
import json
import os
import re
from typing import Any

from PIL import Image, ImageStat

from taxonomy import CATEGORIES, COMPLAINT_TAXONOMY, normalize_category_name

VERIFICATION_STATUSES: list[str] = [
    "Unverified",
    "Verification Required",
    "Verified",
    "Under Investigation",
    "Rejected",
]

PRANK_OR_SPAM_PHRASES: tuple[str, ...] = (
    "just testing",
    "test complaint",
    "testing only",
    "fake complaint",
    "fake report",
    "prank",
    "not a real issue",
    "no real issue",
    "nothing is broken",
    "timepass",
    "just for fun",
    "asdf",
    "qwerty",
    "zxcv",
    "lorem ipsum",
    "dummy text",
    "sample test",
)

VAGUE_LOCATIONS: set[str] = {
    "here",
    "there",
    "somewhere",
    "anywhere",
    "unknown",
    "na",
    "n/a",
    "nil",
    "none",
    "null",
    "abc",
    "xyz",
    "123",
    "1234",
    "test",
    "city",
    "road",
    "street",
}

NEGATIVE_CONTRADICTION_MARKERS: tuple[str, ...] = (
    "no problem",
    "no issue",
    "everything is fine",
    "everything fine",
    "working fine",
    "already fixed",
    "completely dry",
)


def _add_warning(
    warnings: list[dict[str, str]],
    code: str,
    severity: str,
    message: str,
) -> None:
    """Append a structured verification warning if its code is not already present."""
    if any(w["code"] == code for w in warnings):
        return
    warnings.append({"code": code, "severity": severity, "message": message})


def _looks_like_gibberish(text: str) -> bool:
    """Detect obvious keyboard mash, repeated characters, or meaningless filler text."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if len(cleaned) < 8:
        return True
    if re.search(r"(.)\1{4,}", cleaned.lower()):
        return True
    tokens = re.findall(r"[A-Za-z\u0C00-\u0C7F]+", cleaned)
    if len(tokens) < 2:
        return True
    ascii_letters = re.findall(r"[a-z]", cleaned.lower())
    if len(ascii_letters) >= 12:
        vowels = sum(1 for ch in ascii_letters if ch in "aeiou")
        if vowels / len(ascii_letters) < 0.14:
            return True
    return False


def _score_taxonomy_keywords(text_lower: str) -> dict[str, int]:
    """Count category keyword hits across canonical taxonomy entries (excluding 'Other')."""
    scores: dict[str, int] = {}
    for cat in CATEGORIES:
        if cat == "Other":
            continue
        keywords = COMPLAINT_TAXONOMY[cat]["keywords_and_synonyms"]
        hits = 0
        for kw in keywords:
            kw_l = kw.lower()
            if " " in kw_l:
                if kw_l in text_lower:
                    hits += 1
            else:
                if re.search(rf"(?<![a-z0-9]){re.escape(kw_l)}(?![a-z0-9])", text_lower):
                    hits += 1
        if hits > 0:
            scores[cat] = hits
    return scores


def check_location_validity(
    location: str,
    latitude: float | None,
    longitude: float | None,
) -> list[dict[str, str]]:
    """Validate manual location string clarity and GPS coordinate sanity."""
    warnings: list[dict[str, str]] = []
    loc_clean = re.sub(r"\s+", " ", (location or "").strip())
    loc_lower = loc_clean.lower()

    alnum_count = len(re.findall(r"[A-Za-z0-9\u0C00-\u0C7F]", loc_clean))
    if alnum_count < 4 or loc_lower in VAGUE_LOCATIONS or re.fullmatch(r"[\d\W]+", loc_clean):
        _add_warning(
            warnings,
            "vague_location",
            "medium",
            f"Location '{loc_clean or 'N/A'}' appears incomplete or too vague; please add a street name, colony, or landmark.",
        )

    if latitude is not None and longitude is not None:
        try:
            lat_f = float(latitude)
            lng_f = float(longitude)
            if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lng_f <= 180.0):
                _add_warning(
                    warnings,
                    "invalid_gps_range",
                    "high",
                    "GPS coordinates fall outside valid geographic bounds.",
                )
            elif abs(lat_f) < 0.01 and abs(lng_f) < 0.01:
                _add_warning(
                    warnings,
                    "null_island_gps",
                    "high",
                    "GPS coordinates point to (0, 0), which likely indicates an uninitialized or spoofed location.",
                )
        except (TypeError, ValueError):
            _add_warning(
                warnings,
                "invalid_gps_format",
                "high",
                "GPS coordinates could not be parsed as valid numbers.",
            )

    return warnings


def check_image_relevance(
    image_bytes: bytes | None,
    category: str,
    title: str,
    description: str,
    image_mime: str | None = None,
) -> dict[str, Any]:
    """
    Check uploaded photograph relevance when an image is provided.
    - Never requires a photo (returns non-blocking status when absent).
    - Uses Gemini Vision when GEMINI_API_KEY is configured.
    - Uses Pillow factual pixel-variance and dimension checks in offline fallback mode
      without claiming AI visual scene recognition.
    """
    if not image_bytes:
        return {
            "checked": False,
            "method": "none",
            "relevant": True,
            "warning": None,
            "summary": "No photograph attached (photographs are optional).",
        }

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if api_key:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=api_key)
            prompt = (
                "You are assisting a civic infrastructure moderator verify a citizen complaint photo.\n"
                f"Reported Category: {category}\n"
                f"Title: {title}\n"
                f"Description: {description}\n"
                "Determine whether the image plausibly shows a public infrastructure / civic issue matching "
                "the report, or if it is unrelated (selfie, meme, indoor object, blank/black screen, random unrelated photo).\n"
                "Reply strictly in JSON with keys: "
                '{"relevant": true/false, "confidence": "high"|"medium"|"low", "reason": "short factual sentence"}'
            )
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=[
                    prompt,
                    types.Part.from_bytes(
                        data=image_bytes,
                        mime_type=image_mime or "image/jpeg",
                    ),
                ],
            )
            raw_text = (response.text or "").strip()
            match = re.search(r"\{.*\}", raw_text, re.DOTALL)
            if match:
                parsed = json.loads(match.group(0))
                is_rel = bool(parsed.get("relevant", True))
                reason = str(parsed.get("reason", "")).strip() or "Gemini Vision check completed."
                warning = None
                if not is_rel:
                    warning = {
                        "code": "image_irrelevant_ai",
                        "severity": "high",
                        "message": f"AI Vision check flagged uploaded photo as potentially unrelated to '{category}': {reason}",
                    }
                return {
                    "checked": True,
                    "method": "gemini_vision",
                    "relevant": is_rel,
                    "warning": warning,
                    "summary": reason,
                }
        except Exception:
            pass  # Fall through safely to Pillow factual metadata check

    # Rule-based factual image check using Pillow (NOT AI visual scene recognition)
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            width, height = img.size
            rgb_img = img.convert("RGB")
            stddev = ImageStat.Stat(rgb_img).stddev
            max_stddev = max(stddev) if stddev else 0.0
    except Exception:
        return {
            "checked": True,
            "method": "pillow_metadata_fallback",
            "relevant": False,
            "warning": {
                "code": "image_unreadable",
                "severity": "high",
                "message": "Fallback image check could not decode the uploaded image cleanly.",
            },
            "summary": "Image metadata decode failed.",
        }

    if width < 48 or height < 48:
        return {
            "checked": True,
            "method": "pillow_metadata_fallback",
            "relevant": False,
            "warning": {
                "code": "image_too_small",
                "severity": "medium",
                "message": f"Fallback image metadata check (not AI image recognition): image resolution ({width}x{height}) is too small to inspect clearly.",
            },
            "summary": f"Low-resolution image ({width}x{height}).",
        }

    if max_stddev < 4.5:
        return {
            "checked": True,
            "method": "pillow_metadata_fallback",
            "relevant": False,
            "warning": {
                "code": "image_blank_or_uniform",
                "severity": "high",
                "message": "Fallback pixel-variance check (not AI image recognition): uploaded image appears blank or a uniform solid color and may not depict a real issue.",
            },
            "summary": f"Uniform/blank image detected (max RGB stddev={max_stddev:.2f}).",
        }

    aspect = max(width / max(height, 1), height / max(width, 1))
    if aspect > 6.0:
        return {
            "checked": True,
            "method": "pillow_metadata_fallback",
            "relevant": False,
            "warning": {
                "code": "image_unusual_aspect",
                "severity": "medium",
                "message": "Fallback image metadata check (not AI image recognition): image has an extreme strip/banner aspect ratio.",
            },
            "summary": f"Unusual aspect ratio ({width}x{height}).",
        }

    return {
        "checked": True,
        "method": "pillow_metadata_fallback",
        "relevant": True,
        "warning": None,
        "summary": f"Fallback metadata/pixel-variance check passed ({width}x{height}); real AI visual scene verification requires GEMINI_API_KEY.",
    }


def run_ai_verification(
    *,
    category: str,
    selected_category: str | None,
    detected_category: str | None,
    title: str,
    description: str,
    location: str,
    latitude: float | None = None,
    longitude: float | None = None,
    image_bytes: bytes | None = None,
    image_mime: str | None = None,
    is_duplicate: bool = False,
    duplicate_reason: str = "",
    same_user_duplicate_count: int = 0,
    prior_rejected_count: int = 0,
    is_ambiguous: bool = False,
) -> dict[str, Any]:
    """
    Evaluate a complaint for suspicious, inconsistent, incomplete, or duplicate patterns.
    Never returns 'Rejected' automatically; sets either 'Unverified' or 'Verification Required'.
    """
    warnings: list[dict[str, str]] = []
    combined_text = f"{title} {description}".strip()
    combined_lower = combined_text.lower()

    # 1. Incomplete / gibberish / prank text patterns
    if _looks_like_gibberish(description) or _looks_like_gibberish(title):
        _add_warning(
            warnings,
            "gibberish_or_incomplete",
            "high",
            "Complaint title or description appears incomplete, repetitive, or lacks clear issue details.",
        )

    for phrase in PRANK_OR_SPAM_PHRASES:
        if phrase in combined_lower:
            _add_warning(
                warnings,
                "suspicious_test_or_prank",
                "high",
                f"Text contains phrase '{phrase}' suggesting a test, prank, or non-genuine report; queued for human review.",
            )
            break

    # 2. Internal contradiction signals
    for marker in NEGATIVE_CONTRADICTION_MARKERS:
        if marker in combined_lower:
            _add_warning(
                warnings,
                "self_contradictory_text",
                "high",
                f"Description contains contradictory phrase ('{marker}') relative to reporting a civic defect.",
            )
            break

    # 3. Description vs selected/assigned category consistency check
    canonical_cat = normalize_category_name(category) or "Other"
    detected_canon = normalize_category_name(detected_category)
    keyword_scores = _score_taxonomy_keywords(combined_lower)

    if (
        selected_category
        and selected_category != "Auto-Detect"
        and detected_canon
        and detected_canon != canonical_cat
        and canonical_cat != "Other"
    ):
        _add_warning(
            warnings,
            "category_description_mismatch",
            "high",
            f"Selected category '{canonical_cat}' conflicts with text analysis indicating '{detected_canon}'.",
        )
    elif canonical_cat != "Other" and keyword_scores:
        selected_hits = keyword_scores.get(canonical_cat, 0)
        best_other_cat = max(keyword_scores, key=lambda c: keyword_scores[c])
        best_other_hits = keyword_scores[best_other_cat]
        if best_other_cat != canonical_cat and selected_hits == 0 and best_other_hits >= 1:
            _add_warning(
                warnings,
                "category_description_mismatch",
                "high",
                f"Description matches '{best_other_cat}' rather than the assigned category '{canonical_cat}'.",
            )

    if is_ambiguous or (detected_category == "Uncertain" and canonical_cat == "Other"):
        _add_warning(
            warnings,
            "unclear_problem_details",
            "medium",
            "Complaint description is ambiguous; additional details or supporting photo requested for verification.",
        )

    # 4. Location & GPS validity
    for loc_w in check_location_validity(location, latitude, longitude):
        _add_warning(warnings, loc_w["code"], loc_w["severity"], loc_w["message"])

    # 5. Image check (optional — missing image never triggers a penalty)
    img_check = check_image_relevance(
        image_bytes=image_bytes,
        category=canonical_cat,
        title=title,
        description=description,
        image_mime=image_mime,
    )
    if img_check.get("warning"):
        iw = img_check["warning"]
        _add_warning(warnings, iw["code"], iw["severity"], iw["message"])

    # 6. Duplicate & same-user rapid repeat patterns
    if same_user_duplicate_count >= 1:
        _add_warning(
            warnings,
            "same_user_repeat_duplicate",
            "medium",
            f"Citizen submitted {same_user_duplicate_count} previous similar report(s) at this location; verify to avoid duplicate clutter.",
        )
    elif is_duplicate:
        _add_warning(
            warnings,
            "duplicate_cluster_match",
            "info",
            f"Matched existing open complaint cluster ({duplicate_reason or 'same issue and location'}).",
        )

    # 7. Repeated confirmed false complaint flag (human review only, NO auto-ban / NO auto-reject)
    if prior_rejected_count >= 2:
        _add_warning(
            warnings,
            "repeat_false_submitter",
            "high",
            f"Account has {prior_rejected_count} previously admin-rejected complaint(s); flagged for human administrator review (not auto-banned).",
        )
    elif prior_rejected_count == 1:
        _add_warning(
            warnings,
            "prior_rejected_history",
            "info",
            "Account has 1 previously rejected complaint on record.",
        )

    requires_verification = any(w["severity"] in ("medium", "high") for w in warnings)
    verification_status = "Verification Required" if requires_verification else "Unverified"

    return {
        "verification_status": verification_status,
        "verification_warnings": warnings,
        "is_suspicious": requires_verification,
        "image_check": img_check,
        "summary": (
            f"Flagged for human verification ({len(warnings)} signal(s))."
            if requires_verification
            else "No suspicious patterns detected; awaiting routine verification."
        ),
    }
