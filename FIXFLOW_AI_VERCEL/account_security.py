"""
FIXFLOW AI — Fake Registration Prevention, OTP/CAPTCHA Verification & Account Trust Engine
Implements:
- Backend 18+ Date of Birth validation (transparently noting DOB input does not prove physical age)
- Random 6-digit salted-hashed Email & Mobile OTP generation, 5-minute expiry, resend & attempt limits
- Environment-configured SMTP Email & Twilio/Webhook SMS delivery with honest Development Mode fallback
- Environment-configured external CAPTCHA (Turnstile / reCAPTCHA / hCaptcha) or signed session math CAPTCHA
- Duplicate email, duplicate verified mobile normalization, rate limiting, and non-punitive suspicious activity checks
- Internal Account Trust Score & Trust Levels (Trusted, Normal, Under Review) without age/location/shared-IP bias
"""

from __future__ import annotations

import base64
import json
import os
import re
import secrets
import smtplib
import sqlite3
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any

from werkzeug.security import check_password_hash, generate_password_hash

ACCOUNT_STATUSES: tuple[str, ...] = ("Pending Verification", "Active", "Suspended")
TRUST_LEVELS: tuple[str, ...] = ("Trusted", "Normal", "Under Review")

OTP_EXPIRY_SECONDS = 300        # 5 minutes
RESET_EXPIRY_SECONDS = 900      # 15 minutes
OTP_MAX_ATTEMPTS = 5
OTP_MAX_RESENDS = 3
REG_RATE_LIMIT_MAX = 5          # max registrations per 15 min from same IP
REG_RATE_WINDOW_SECONDS = 900
LOGIN_FAIL_LIMIT_MAX = 5        # max failed logins per 15 min
LOGIN_FAIL_WINDOW_SECONDS = 900

DISPOSABLE_EMAIL_DOMAINS: set[str] = {
    "mailinator.com",
    "tempmail.com",
    "guerrillamail.com",
    "yopmail.com",
    "10minutemail.com",
    "throwawaymail.com",
    "fakeinbox.com",
    "trashmail.com",
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_str(dt: datetime | None = None) -> str:
    val = dt or utc_now()
    return val.strftime("%Y-%m-%d %H:%M:%S")


def is_production_env() -> bool:
    env_mode = (os.environ.get("APP_ENV") or os.environ.get("FLASK_ENV") or "development").strip().lower()
    return env_mode == "production"


def normalize_phone(raw_phone: str | None) -> tuple[str, str]:
    """
    Validate and normalize a phone number into (formatted_display, canonical_key).
    Canonical key strips country prefixes/punctuation down to the last 10 digits when >= 10 digits
    so duplicate numbers formatted differently (e.g. '+91 98765 43210' vs '9876543210') match reliably.
    """
    cleaned = re.sub(r"\s+", " ", (raw_phone or "").strip())
    digits = re.sub(r"\D", "", cleaned)
    if len(digits) < 7 or len(digits) > 15:
        return cleaned, ""
    canonical = digits[-10:] if len(digits) >= 10 else digits
    return cleaned, canonical


def mask_email(email: str) -> str:
    """Privacy helper to redact email addresses in non-essential displays."""
    if not email or "@" not in email:
        return "***"
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        masked_local = local[0] + "*"
    else:
        masked_local = local[0] + ("*" * min(4, len(local) - 2)) + local[-1]
    return f"{masked_local}@{domain}"


def mask_phone(phone: str) -> str:
    """Privacy helper to redact mobile numbers in admin security summaries."""
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) < 4:
        return "****"
    return f"******{digits[-4:]}"


def validate_and_calculate_age(
    dob_str: str | None,
    reference_date: date | None = None,
) -> dict[str, Any]:
    """
    Strictly validate Date of Birth on the backend and compute exact age.
    Blocks invalid formats, impossible years, today/future dates, and age < 18.
    Never claims that entering a DOB proves real-world age.
    """
    raw = (dob_str or "").strip()
    if not raw:
        return {
            "valid": False,
            "age": None,
            "error": "Date of birth is required to verify 18+ eligibility.",
        }
    try:
        dob = datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        return {
            "valid": False,
            "age": None,
            "error": "Invalid date of birth format. Please enter a valid calendar date (YYYY-MM-DD).",
        }

    today = reference_date or utc_now().date()
    if dob >= today:
        return {
            "valid": False,
            "age": None,
            "error": "Date of birth cannot be today or a future date.",
        }
    if dob.year < 1900:
        return {
            "valid": False,
            "age": None,
            "error": "Please enter a realistic date of birth (year 1900 or later).",
        }

    age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    if age < 18:
        return {
            "valid": False,
            "age": age,
            "error": (
                f"Registration blocked: minimum required age is 18 (calculated age: {age}). "
                "Note: Date of birth checks declared eligibility rules only and does not prove actual physical age."
            ),
        }
    if age > 120:
        return {
            "valid": False,
            "age": age,
            "error": "Date of birth indicates an unrealistic age above 120 years.",
        }

    return {"valid": True, "age": age, "dob": raw, "error": None}


def get_captcha_config() -> dict[str, str]:
    provider = os.environ.get("CAPTCHA_PROVIDER", "").strip().lower()
    site_key = os.environ.get("CAPTCHA_SITE_KEY", "").strip()
    secret_key = os.environ.get("CAPTCHA_SECRET_KEY", "").strip()
    if provider in ("turnstile", "recaptcha", "hcaptcha") and site_key and secret_key:
        return {"mode": provider, "site_key": site_key, "secret_key": secret_key}
    return {"mode": "builtin_challenge", "site_key": "", "secret_key": ""}


def create_session_captcha(session_obj: dict[str, Any]) -> str:
    """Create a fresh built-in math CAPTCHA question stored hashed in session."""
    a = secrets.randbelow(18) + 3
    b = secrets.randbelow(14) + 2
    answer = str(a + b)
    question = f"Security Check: What is {a} + {b}?"
    session_obj["_captcha_question"] = question
    session_obj["_captcha_hash"] = generate_password_hash(answer)
    session_obj["_captcha_expires"] = (utc_now() + timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S")
    return question


def verify_captcha_submission(
    form_data: dict[str, Any],
    session_obj: dict[str, Any],
    remote_ip: str = "",
) -> tuple[bool, str]:
    """
    Validate CAPTCHA on backend using either configured external provider
    or the signed per-session math challenge. Consumes the challenge to prevent replay.
    """
    cfg = get_captcha_config()
    if cfg["mode"] in ("turnstile", "recaptcha", "hcaptcha"):
        token = (
            form_data.get("cf-turnstile-response")
            or form_data.get("g-recaptcha-response")
            or form_data.get("h-captcha-response")
            or form_data.get("captcha_token")
            or ""
        ).strip()
        if not token:
            return False, "Please complete the CAPTCHA verification check."
        verify_urls = {
            "turnstile": "https://challenges.cloudflare.com/turnstile/v0/siteverify",
            "recaptcha": "https://www.google.com/recaptcha/api/siteverify",
            "hcaptcha": "https://hcaptcha.com/siteverify",
        }
        try:
            body = urllib.parse.urlencode(
                {"secret": cfg["secret_key"], "response": token, "remoteip": remote_ip}
            ).encode("utf-8")
            req = urllib.request.Request(verify_urls[cfg["mode"]], data=body, method="POST")
            with urllib.request.urlopen(req, timeout=8) as resp:
                result = json.loads(resp.read().decode("utf-8"))
            if result.get("success"):
                return True, ""
            return False, "CAPTCHA verification failed. Please try again."
        except Exception:
            return False, "Could not verify CAPTCHA with external provider. Please retry."

    expected_hash = session_obj.pop("_captcha_hash", "")
    exp_str = session_obj.pop("_captcha_expires", "")
    session_obj.pop("_captcha_question", None)
    user_ans = str(form_data.get("captcha_answer", "")).strip()

    if not expected_hash or not exp_str or not user_ans:
        return False, "CAPTCHA verification failed: please answer the security check correctly."

    try:
        exp_dt = datetime.strptime(exp_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        if utc_now() > exp_dt:
            return False, "CAPTCHA challenge expired. Please try the refreshed security check."
    except ValueError:
        return False, "Invalid CAPTCHA session state."

    if not check_password_hash(expected_hash, user_ans):
        return False, "Incorrect CAPTCHA answer. Please solve the refreshed security check."
    return True, ""


def generate_otp_code() -> str:
    """Cryptographically secure random 6-digit OTP string."""
    return f"{secrets.randbelow(900000) + 100000:06d}"


def deliver_email_otp(recipient_email: str, otp_code: str, purpose: str = "Account Verification") -> dict[str, Any]:
    """
    Send OTP via SMTP when configured; otherwise use an honest Development Mode banner
    without pretending an email was sent externally. Never exposes OTP in production fallback.
    """
    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    smtp_port = int(os.environ.get("SMTP_PORT", "587") or 587)
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASSWORD", "").strip()
    smtp_from = os.environ.get("SMTP_FROM", smtp_user).strip()

    if smtp_host and smtp_from:
        try:
            msg = EmailMessage()
            msg["Subject"] = f"FIXFLOW AI — {purpose} Code"
            msg["From"] = smtp_from
            msg["To"] = recipient_email
            msg.set_content(
                f"Your FIXFLOW AI {purpose} code is: {otp_code}\n\n"
                "This code expires in 5 minutes. Do not share this code with anyone."
            )
            with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
                server.ehlo()
                try:
                    server.starttls()
                except smtplib.SMTPException:
                    pass
                if smtp_user and smtp_pass:
                    server.login(smtp_user, smtp_pass)
                server.send_message(msg)
            return {
                "sent": True,
                "mode": "smtp",
                "dev_otp": None,
                "message": f"6-digit OTP sent via email to {mask_email(recipient_email)}.",
            }
        except Exception:
            pass

    if is_production_env():
        return {
            "sent": False,
            "mode": "provider_unavailable",
            "dev_otp": None,
            "message": "Email delivery service is not configured or unavailable.",
        }

    return {
        "sent": False,
        "mode": "development_fallback",
        "dev_otp": otp_code,
        "message": "Development Mode: SMTP credentials are not configured, so no real email was sent.",
    }


def deliver_mobile_otp(phone_display: str, otp_code: str) -> dict[str, Any]:
    """
    Send mobile OTP via Twilio or configured SMS provider env credentials.
    When unavailable in non-production, clearly reports Development Mode instead of claiming SMS delivery.
    """
    tw_sid = os.environ.get("TWILIO_ACCOUNT_SID", "").strip()
    tw_token = os.environ.get("TWILIO_AUTH_TOKEN", "").strip()
    tw_from = os.environ.get("TWILIO_FROM_NUMBER", "").strip()

    if tw_sid and tw_token and tw_from:
        try:
            url = f"https://api.twilio.com/2010-04-01/Accounts/{tw_sid}/Messages.json"
            payload = urllib.parse.urlencode(
                {
                    "To": phone_display,
                    "From": tw_from,
                    "Body": f"FIXFLOW AI verification code: {otp_code} (expires in 5 minutes).",
                }
            ).encode("utf-8")
            auth_b64 = base64.b64encode(f"{tw_sid}:{tw_token}".encode("utf-8")).decode("ascii")
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Authorization": f"Basic {auth_b64}"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                if 200 <= resp.status < 300:
                    return {
                        "sent": True,
                        "mode": "twilio_sms",
                        "dev_otp": None,
                        "message": f"6-digit SMS OTP sent to {mask_phone(phone_display)}.",
                    }
        except Exception:
            pass

    if is_production_env():
        return {
            "sent": False,
            "mode": "provider_unavailable",
            "dev_otp": None,
            "message": "SMS provider credentials are unavailable in production.",
        }

    return {
        "sent": False,
        "mode": "development_fallback",
        "dev_otp": otp_code,
        "message": "Development Mode: SMS provider credentials (TWILIO_*) are not configured, so no real SMS was sent.",
    }


def issue_otp_challenge(
    db: sqlite3.Connection,
    *,
    user_id: int,
    channel: str,
    target_masked: str,
    expiry_seconds: int = OTP_EXPIRY_SECONDS,
    delivery_mode: str = "development_fallback",
    increment_resend: bool = False,
) -> tuple[str, int]:
    """
    Create a hashed OTP challenge in sqlite, invalidating older unused challenges for same channel.
    Returns (plain_otp_for_delivery_only, resend_count).
    """
    now = utc_now()
    prev_resends = 0
    if increment_resend:
        cutoff = utc_str(now - timedelta(minutes=15))
        row = db.execute(
            """
            SELECT COALESCE(MAX(resend_count), 0) AS max_r
            FROM otp_verifications
            WHERE user_id = ? AND channel = ? AND created_at >= ?
            """,
            (user_id, channel, cutoff),
        ).fetchone()
        prev_resends = int(row["max_r"] if row else 0) + 1
        if prev_resends > OTP_MAX_RESENDS:
            raise ValueError(f"Resend limit reached ({OTP_MAX_RESENDS} resends per 15 minutes). Please wait before requesting another code.")

    db.execute(
        "UPDATE otp_verifications SET is_used = 1 WHERE user_id = ? AND channel = ? AND is_used = 0",
        (user_id, channel),
    )

    plain_otp = generate_otp_code()
    otp_hash = generate_password_hash(plain_otp)
    exp_str = utc_str(now + timedelta(seconds=expiry_seconds))
    db.execute(
        """
        INSERT INTO otp_verifications (
            user_id, channel, target_masked, otp_hash, expires_at, attempts, resend_count, is_used, delivery_mode, created_at
        )
        VALUES (?, ?, ?, ?, ?, 0, ?, 0, ?, ?)
        """,
        (user_id, channel, target_masked, otp_hash, exp_str, prev_resends, delivery_mode, utc_str(now)),
    )
    return plain_otp, prev_resends


def verify_otp_challenge(
    db: sqlite3.Connection,
    *,
    user_id: int,
    channel: str,
    submitted_otp: str,
) -> tuple[bool, str]:
    """
    Verify submitted 6-digit OTP against salted hash in SQLite.
    Enforces expiry and maximum attempt limit cleanly.
    """
    code = re.sub(r"\s+", "", (submitted_otp or "").strip())
    if not re.fullmatch(r"\d{6}", code):
        return False, f"Please enter a valid 6-digit {channel} verification code."

    row = db.execute(
        """
        SELECT * FROM otp_verifications
        WHERE user_id = ? AND channel = ? AND is_used = 0
        ORDER BY id DESC LIMIT 1
        """,
        (user_id, channel),
    ).fetchone()
    if row is None:
        return False, f"No active {channel} OTP challenge found. Please request a new code."

    try:
        exp_dt = datetime.strptime(row["expires_at"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        if utc_now() > exp_dt:
            db.execute("UPDATE otp_verifications SET is_used = 1 WHERE id = ?", (row["id"],))
            return False, f"The {channel} OTP has expired (5-minute validity). Please request a new code."
    except ValueError:
        return False, f"Invalid {channel} OTP expiry record."

    attempts = int(row["attempts"] or 0)
    if attempts >= OTP_MAX_ATTEMPTS:
        db.execute("UPDATE otp_verifications SET is_used = 1 WHERE id = ?", (row["id"],))
        return False, f"Maximum wrong verification attempts ({OTP_MAX_ATTEMPTS}) exceeded. Please request a new code."

    if not check_password_hash(row["otp_hash"], code):
        new_attempts = attempts + 1
        mark_used = 1 if new_attempts >= OTP_MAX_ATTEMPTS else 0
        db.execute(
            "UPDATE otp_verifications SET attempts = ?, is_used = ? WHERE id = ?",
            (new_attempts, mark_used, row["id"]),
        )
        rem = max(0, OTP_MAX_ATTEMPTS - new_attempts)
        if rem == 0:
            return False, f"Incorrect {channel} OTP. Maximum attempts reached; please request a new code."
        return False, f"Incorrect {channel} OTP ({rem} attempt(s) remaining)."

    db.execute("UPDATE otp_verifications SET is_used = 1 WHERE id = ?", (row["id"],))
    return True, f"{channel.capitalize()} OTP verified successfully."


def log_security_event(
    db: sqlite3.Connection,
    *,
    user_id: int | None,
    email: str,
    ip_address: str,
    event_type: str,
    status: str,
    details: str,
) -> None:
    db.execute(
        """
        INSERT INTO account_security_logs (user_id, email, ip_address, event_type, status, details, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (user_id, email, ip_address, event_type, status, details, utc_str()),
    )


def log_suspicious_activity(
    db: sqlite3.Connection,
    *,
    user_id: int | None,
    email: str,
    phone_canonical: str,
    ip_address: str,
    reason_code: str,
    severity: str,
    details: str,
) -> None:
    db.execute(
        """
        INSERT INTO suspicious_activity_logs (
            user_id, email, phone_canonical, ip_address, reason_code, severity, details, reviewed, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
        """,
        (user_id, email, phone_canonical, ip_address, reason_code, severity, details, utc_str()),
    )


def check_registration_abuse_and_rate_limit(
    db: sqlite3.Connection,
    *,
    full_name: str,
    email: str,
    phone_canonical: str,
    ip_address: str,
) -> dict[str, Any]:
    """
    Check rate limits and suspicious registration signals.
    NEVER permanently bans users or blocks strictly because two citizens share an IP.
    Returns {blocked, retry_msg, suspicious_reasons: list[str]}.
    """
    cutoff = utc_str(utc_now() - timedelta(seconds=REG_RATE_WINDOW_SECONDS))
    ip_attempts = int(
        db.execute(
            """
            SELECT COUNT(*) FROM account_security_logs
            WHERE ip_address = ? AND event_type = 'register_attempt' AND created_at >= ?
            """,
            (ip_address, cutoff),
        ).fetchone()[0]
    )

    if ip_attempts >= REG_RATE_LIMIT_MAX:
        log_suspicious_activity(
            db,
            user_id=None,
            email=email,
            phone_canonical=phone_canonical,
            ip_address=ip_address,
            reason_code="registration_rate_limit",
            severity="high",
            details=f"Temporary registration cooldown triggered after {ip_attempts} attempts within 15 minutes.",
        )
        return {
            "blocked": True,
            "retry_msg": "Too many registration attempts detected in a short period. Please wait 15 minutes before trying again.",
            "suspicious_reasons": ["registration_rate_limit"],
        }

    suspicious: list[str] = []
    if ip_attempts >= 3:
        suspicious.append("frequent_registration_burst")

    domain = email.split("@", 1)[-1].lower() if "@" in email else ""
    if domain in DISPOSABLE_EMAIL_DOMAINS:
        suspicious.append("disposable_email_domain")

    name_clean = re.sub(r"[^a-z]", "", full_name.lower())
    if re.search(r"(.)\1{3,}", name_clean) or any(tok in name_clean for tok in ("asdf", "qwerty", "testfake", "botuser")):
        suspicious.append("suspicious_name_pattern")

    recent_email_fails = int(
        db.execute(
            """
            SELECT COUNT(*) FROM account_security_logs
            WHERE email = ? AND event_type = 'register_blocked' AND created_at >= ?
            """,
            (email, cutoff),
        ).fetchone()[0]
    )
    if recent_email_fails >= 2:
        suspicious.append("repeated_registration_retries")

    return {
        "blocked": False,
        "retry_msg": "",
        "suspicious_reasons": suspicious,
    }


def compute_account_trust(
    *,
    email_verified: bool,
    mobile_verified: bool,
    created_at_str: str,
    suspicious_flag: bool = False,
    confirmed_false_count: int = 0,
    account_status: str = "Active",
    reference_time: datetime | None = None,
) -> tuple[int, str]:
    """
    Calculate internal Trust Score (0-100) and Trust Level ('Trusted', 'Normal', 'Under Review').
    Explicitly DOES NOT penalize for age, location, shared IP/device, or unverified complaints.
    """
    score = 30
    if email_verified:
        score += 25
    if mobile_verified:
        score += 25

    age_days = 0
    try:
        created_dt = datetime.strptime(created_at_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        now_dt = reference_time or utc_now()
        age_days = max(0, (now_dt - created_dt).days)
    except (ValueError, TypeError):
        age_days = 0

    if age_days >= 30:
        score += 20
    elif age_days >= 7:
        score += 10
    else:
        score += 5

    if suspicious_flag:
        score -= 30
    if confirmed_false_count > 0:
        score -= min(40, confirmed_false_count * 20)
    if account_status == "Suspended":
        score -= 30

    score = max(0, min(100, score))

    if suspicious_flag or confirmed_false_count >= 2 or account_status == "Suspended" or score < 40:
        level = "Under Review"
    elif email_verified and mobile_verified and score >= 75:
        level = "Trusted"
    else:
        level = "Normal"

    return score, level


def recalculate_user_trust(db: sqlite3.Connection, user_id: int) -> tuple[int, str] | None:
    row = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        return None
    if int(row["trust_override"] or 0) == 1 and row["trust_level"] in TRUST_LEVELS:
        return int(row["trust_score"] or 50), row["trust_level"]

    confirmed_false = int(
        db.execute(
            "SELECT COUNT(*) FROM complaints WHERE user_id = ? AND verification_status = 'Rejected'",
            (user_id,),
        ).fetchone()[0]
    )
    score, level = compute_account_trust(
        email_verified=bool(row["email_verified"]),
        mobile_verified=bool(row["mobile_verified"]),
        created_at_str=row["created_at"],
        suspicious_flag=bool(row["suspicious_flag"]),
        confirmed_false_count=confirmed_false,
        account_status=row["account_status"] or "Active",
    )
    db.execute(
        "UPDATE users SET trust_score = ?, trust_level = ? WHERE id = ?",
        (score, level, user_id),
    )
    return score, level
