"""
FIXFLOW AI - Public Infrastructure Complaint Management & Automation Platform
Tagline: Detect. Analyse. Assign. Resolve.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import math
import os
import re
import secrets
import sqlite3
import tempfile
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from flask import (
    Flask,
    Response,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from db_adapter import is_postgres_enabled, open_db_connection

from duplicate_detector import (
    calculate_escalated_severity,
    find_duplicate_complaint,
)
from nlp_engine import analyze_complaint_intelligent
from priority_engine import PRIORITY_LEVELS, determine_complaint_priority
from taxonomy import (
    CATEGORIES,
    COMPLAINT_TAXONOMY,
    DEPARTMENT_MAP,
    DEPARTMENTS,
    LEGACY_CATEGORY_ALIASES,
    LEGACY_DEPARTMENT_ALIASES,
    normalize_category_name,
    validate_complaint_result,
)
from verification_engine import VERIFICATION_STATUSES, run_ai_verification
from account_security import (
    ACCOUNT_STATUSES,
    LOGIN_FAIL_LIMIT_MAX,
    LOGIN_FAIL_WINDOW_SECONDS,
    OTP_EXPIRY_SECONDS,
    RESET_EXPIRY_SECONDS,
    TRUST_LEVELS,
    check_registration_abuse_and_rate_limit,
    create_session_captcha,
    deliver_email_otp,
    deliver_mobile_otp,
    get_captcha_config,
    issue_otp_challenge,
    log_security_event,
    log_suspicious_activity,
    mask_email,
    mask_phone,
    normalize_phone,
    recalculate_user_trust,
    utc_now,
    utc_str,
    validate_and_calculate_age,
    verify_captcha_submission,
    verify_otp_challenge,
)

# ---------------------------------------------------------------------------
# Configuration & Constants
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

IS_VERCEL = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))
TMP_DIR = Path(tempfile.gettempdir())

UPLOAD_FOLDER = (TMP_DIR / "fixflow_uploads") if IS_VERCEL else (BASE_DIR / "uploads")
DATABASE_PATH = (TMP_DIR / "fixflow_database.db") if IS_VERCEL else (BASE_DIR / "database.db")
SECRET_FILE = (TMP_DIR / ".flask_secret") if IS_VERCEL else (BASE_DIR / ".flask_secret")

try:
    UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
except OSError:
    pass

ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
MIME_BY_EXT = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}

STATUSES = [
    "Submitted",
    "Under Review",
    "Assigned",
    "In Progress",
    "Resolved",
    "Reopened",
    "Rejected",
]

SEVERITIES = ["Low", "Medium", "High", "Critical"]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("fixflow_ai")


def _load_or_create_secret_key() -> str:
    env_key = os.environ.get("SECRET_KEY", "").strip()
    if env_key and env_key != "change-this-to-a-secure-random-string":
        return env_key
    if SECRET_FILE.exists():
        stored = SECRET_FILE.read_text(encoding="utf-8").strip()
        if stored:
            return stored
    generated = uuid.uuid4().hex + uuid.uuid4().hex
    try:
        SECRET_FILE.write_text(generated, encoding="utf-8")
    except OSError:
        pass
    return generated


app = Flask(__name__)
app.config["SECRET_KEY"] = _load_or_create_secret_key()
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB limit
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
if IS_VERCEL:
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)  # type: ignore[method-assign]


# ---------------------------------------------------------------------------
# Database Helpers & Schema Initialization
# ---------------------------------------------------------------------------


def utc_now_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def get_db():
    if "db" not in g:
        g.db = open_db_connection(DATABASE_PATH)
    return g.db


@app.teardown_appcontext
def close_db(_exception: BaseException | None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    conn = open_db_connection(DATABASE_PATH)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                phone TEXT DEFAULT '',
                phone_canonical TEXT DEFAULT '',
                date_of_birth TEXT DEFAULT '',
                age_verified_18plus INTEGER NOT NULL DEFAULT 0,
                email_verified INTEGER NOT NULL DEFAULT 0,
                mobile_verified INTEGER NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1,
                account_status TEXT NOT NULL DEFAULT 'Active' CHECK(account_status IN ('Pending Verification', 'Active', 'Suspended')),
                suspension_reason TEXT DEFAULT '',
                trust_score INTEGER NOT NULL DEFAULT 50,
                trust_level TEXT NOT NULL DEFAULT 'Normal' CHECK(trust_level IN ('Trusted', 'Normal', 'Under Review')),
                trust_override INTEGER NOT NULL DEFAULT 0,
                suspicious_flag INTEGER NOT NULL DEFAULT 0,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('citizen', 'admin')),
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS complaints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                complaint_code TEXT NOT NULL UNIQUE,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                category TEXT NOT NULL,
                location TEXT NOT NULL,
                image_filename TEXT,
                status TEXT NOT NULL CHECK(status IN ('Submitted', 'Under Review', 'Assigned', 'In Progress', 'Resolved', 'Reopened', 'Rejected')),
                severity TEXT NOT NULL CHECK(severity IN ('Low', 'Medium', 'High', 'Critical')),
                recommended_department TEXT NOT NULL,
                assigned_department TEXT NOT NULL,
                ai_category TEXT NOT NULL,
                ai_reasoning TEXT NOT NULL,
                ai_next_steps TEXT NOT NULL,
                analysis_source TEXT NOT NULL,
                resolution_notes TEXT DEFAULT '',
                original_description TEXT DEFAULT '',
                corrected_description TEXT DEFAULT '',
                detected_language TEXT DEFAULT 'English',
                extracted_intent TEXT DEFAULT '',
                extracted_location TEXT DEFAULT '',
                spelling_corrections TEXT DEFAULT '[]',
                ai_confidence REAL DEFAULT 0.85,
                confidence_level TEXT DEFAULT 'High',
                classification_status TEXT DEFAULT 'Confirmed by User',
                parent_complaint_id INTEGER DEFAULT NULL,
                is_duplicate INTEGER NOT NULL DEFAULT 0,
                duplicate_similarity REAL DEFAULT NULL,
                duplicate_reason TEXT DEFAULT '',
                report_count INTEGER NOT NULL DEFAULT 1,
                base_severity TEXT DEFAULT '',
                latitude REAL DEFAULT NULL,
                longitude REAL DEFAULT NULL,
                priority TEXT DEFAULT 'Medium',
                priority_reason TEXT DEFAULT '',
                reopen_requested INTEGER NOT NULL DEFAULT 0,
                is_demo INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS complaint_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                complaint_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                department TEXT NOT NULL,
                note TEXT NOT NULL,
                updated_by_name TEXT NOT NULL,
                updated_by_role TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (complaint_id) REFERENCES complaints(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS admin_alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                complaint_id INTEGER NOT NULL,
                complaint_code TEXT NOT NULL,
                priority TEXT NOT NULL,
                alert_type TEXT NOT NULL DEFAULT 'critical_priority',
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                is_acknowledged INTEGER NOT NULL DEFAULT 0,
                acknowledged_by TEXT DEFAULT '',
                acknowledged_at TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (complaint_id) REFERENCES complaints(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS complaint_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                complaint_id INTEGER NOT NULL UNIQUE,
                complaint_code TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
                feedback_text TEXT DEFAULT '',
                problem_still_exists INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (complaint_id) REFERENCES complaints(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS complaint_evidence (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                complaint_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                image_filename TEXT DEFAULT '',
                note TEXT DEFAULT '',
                updated_description TEXT DEFAULT '',
                updated_location TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (complaint_id) REFERENCES complaints(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS verification_audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                complaint_id INTEGER NOT NULL,
                complaint_code TEXT NOT NULL,
                action TEXT NOT NULL,
                previous_status TEXT DEFAULT '',
                new_status TEXT NOT NULL,
                actor_user_id INTEGER DEFAULT NULL,
                actor_name TEXT NOT NULL,
                actor_role TEXT NOT NULL,
                reason TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (complaint_id) REFERENCES complaints(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS departments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                description TEXT DEFAULT '',
                default_categories TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                complaint_id INTEGER DEFAULT NULL,
                complaint_code TEXT DEFAULT '',
                event_type TEXT NOT NULL DEFAULT 'info',
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (complaint_id) REFERENCES complaints(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS admin_activity_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                admin_id INTEGER DEFAULT NULL,
                admin_name TEXT NOT NULL,
                complaint_id INTEGER NOT NULL,
                complaint_code TEXT NOT NULL,
                action_type TEXT NOT NULL,
                previous_value TEXT DEFAULT '',
                new_value TEXT DEFAULT '',
                details TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (admin_id) REFERENCES users(id) ON DELETE SET NULL,
                FOREIGN KEY (complaint_id) REFERENCES complaints(id) ON DELETE CASCADE
            );

            CREATE VIEW IF NOT EXISTS feedback AS
            SELECT id, complaint_id, complaint_code, user_id, rating,
                   feedback_text, problem_still_exists, created_at
            FROM complaint_feedback;

            CREATE TABLE IF NOT EXISTS otp_verifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                channel TEXT NOT NULL CHECK(channel IN ('email', 'mobile', 'password_reset')),
                target_masked TEXT DEFAULT '',
                otp_hash TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                resend_count INTEGER NOT NULL DEFAULT 0,
                is_used INTEGER NOT NULL DEFAULT 0,
                delivery_mode TEXT DEFAULT 'development_fallback',
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS account_security_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER DEFAULT NULL,
                email TEXT DEFAULT '',
                ip_address TEXT DEFAULT '',
                event_type TEXT NOT NULL,
                status TEXT NOT NULL,
                details TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS suspicious_activity_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER DEFAULT NULL,
                email TEXT DEFAULT '',
                phone_canonical TEXT DEFAULT '',
                ip_address TEXT DEFAULT '',
                reason_code TEXT NOT NULL,
                severity TEXT DEFAULT 'medium',
                details TEXT DEFAULT '',
                reviewed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS admin_account_audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                admin_id INTEGER DEFAULT NULL,
                admin_name TEXT NOT NULL,
                target_user_id INTEGER NOT NULL,
                action_type TEXT NOT NULL,
                previous_state TEXT DEFAULT '',
                new_state TEXT DEFAULT '',
                reason TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (admin_id) REFERENCES users(id) ON DELETE SET NULL,
                FOREIGN KEY (target_user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS uploaded_media (
                filename TEXT PRIMARY KEY,
                mime_type TEXT NOT NULL,
                data_base64 TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )

        # Safe migration of users table columns for existing SQLite databases
        existing_user_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(users)").fetchall()
        }
        user_migration_cols = {
            "phone_canonical": "TEXT DEFAULT ''",
            "date_of_birth": "TEXT DEFAULT ''",
            "age_verified_18plus": "INTEGER NOT NULL DEFAULT 0",
            "email_verified": "INTEGER NOT NULL DEFAULT 0",
            "mobile_verified": "INTEGER NOT NULL DEFAULT 0",
            "is_active": "INTEGER NOT NULL DEFAULT 1",
            "account_status": "TEXT NOT NULL DEFAULT '__LEGACY__'",
            "suspension_reason": "TEXT DEFAULT ''",
            "trust_score": "INTEGER NOT NULL DEFAULT 50",
            "trust_level": "TEXT NOT NULL DEFAULT 'Normal'",
            "trust_override": "INTEGER NOT NULL DEFAULT 0",
            "suspicious_flag": "INTEGER NOT NULL DEFAULT 0",
        }
        for col_name, col_def in user_migration_cols.items():
            if col_name not in existing_user_cols:
                conn.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_def}")

        conn.execute(
            """
            UPDATE users
            SET account_status = 'Active',
                is_active = 1,
                email_verified = 1,
                mobile_verified = 1,
                age_verified_18plus = 1,
                trust_score = 90,
                trust_level = 'Trusted'
            WHERE account_status = '__LEGACY__'
            """
        )
        # Ensure phone_canonical is populated for all legacy accounts cleanly
        for ur in conn.execute("SELECT id, phone FROM users WHERE phone != '' AND (phone_canonical IS NULL OR phone_canonical = '')").fetchall():
            _, p_canon = normalize_phone(ur["phone"])
            if p_canon:
                conn.execute("UPDATE users SET phone_canonical = ? WHERE id = ?", (p_canon, ur["id"]))

        # Safe schema migration for existing SQLite databases
        existing_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(complaints)").fetchall()
        }
        migration_cols = {
            "original_description": "TEXT DEFAULT ''",
            "corrected_description": "TEXT DEFAULT ''",
            "detected_language": "TEXT DEFAULT 'English'",
            "extracted_intent": "TEXT DEFAULT ''",
            "extracted_location": "TEXT DEFAULT ''",
            "spelling_corrections": "TEXT DEFAULT '[]'",
            "ai_confidence": "REAL DEFAULT 0.85",
            "confidence_level": "TEXT DEFAULT 'High'",
            "classification_status": "TEXT DEFAULT 'Confirmed by User'",
            "parent_complaint_id": "INTEGER DEFAULT NULL",
            "is_duplicate": "INTEGER NOT NULL DEFAULT 0",
            "duplicate_similarity": "REAL DEFAULT NULL",
            "duplicate_reason": "TEXT DEFAULT ''",
            "report_count": "INTEGER NOT NULL DEFAULT 1",
            "base_severity": "TEXT DEFAULT ''",
            "latitude": "REAL DEFAULT NULL",
            "longitude": "REAL DEFAULT NULL",
            "priority": "TEXT DEFAULT 'Medium'",
            "priority_reason": "TEXT DEFAULT ''",
            "reopen_requested": "INTEGER NOT NULL DEFAULT 0",
            "verification_status": "TEXT NOT NULL DEFAULT 'Unverified'",
            "verification_warnings": "TEXT DEFAULT '[]'",
            "verification_note": "TEXT DEFAULT ''",
            "rejection_reason": "TEXT DEFAULT ''",
            "appeal_status": "TEXT DEFAULT 'None'",
            "appeal_reason": "TEXT DEFAULT ''",
            "appealed_at": "TEXT DEFAULT ''",
            "resolved_at": "TEXT DEFAULT ''",
            "resolution_evidence_filename": "TEXT DEFAULT ''",
        }
        for col_name, col_def in migration_cols.items():
            if col_name not in existing_cols:
                conn.execute(f"ALTER TABLE complaints ADD COLUMN {col_name} {col_def}")

        alert_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(admin_alerts)").fetchall()
        }
        if "alert_type" not in alert_cols:
            conn.execute("ALTER TABLE admin_alerts ADD COLUMN alert_type TEXT NOT NULL DEFAULT 'critical_priority'")

        conn.execute(
            """
            UPDATE complaints
            SET original_description = CASE WHEN original_description = '' OR original_description IS NULL THEN description ELSE original_description END,
                corrected_description = CASE WHEN corrected_description = '' OR corrected_description IS NULL THEN description ELSE corrected_description END,
                extracted_location = CASE WHEN extracted_location = '' OR extracted_location IS NULL THEN location ELSE extracted_location END,
                base_severity = CASE WHEN base_severity = '' OR base_severity IS NULL THEN severity ELSE base_severity END,
                report_count = CASE WHEN report_count IS NULL OR report_count < 1 THEN 1 ELSE report_count END
            """
        )

        # Normalize any legacy category/department strings in existing SQLite DBs to central taxonomy
        legacy_cat_updates = {
            "Potholes": "Pothole",
            "Broken Streetlights": "Streetlight Failure",
            "Drainage Problems": "Drainage Blockage",
            "Other Infrastructure Issues": "Other",
        }
        for old_cat, new_cat in legacy_cat_updates.items():
            conn.execute("UPDATE complaints SET category = ? WHERE category = ?", (new_cat, old_cat))
            conn.execute("UPDATE complaints SET ai_category = ? WHERE ai_category = ?", (new_cat, old_cat))
        for old_dept, new_dept in LEGACY_DEPARTMENT_ALIASES.items():
            conn.execute("UPDATE complaints SET recommended_department = ? WHERE recommended_department = ?", (new_dept, old_dept))
            conn.execute("UPDATE complaints SET assigned_department = ? WHERE assigned_department = ?", (new_dept, old_dept))
            conn.execute("UPDATE complaint_history SET department = ? WHERE department = ?", (new_dept, old_dept))

        # Backfill valid coordinates for demonstration complaints if missing
        demo_coords = {
            "FXF-2026-0001": (17.4486, 78.3908),  # Madhapur Main Junction, Hyderabad
            "FXF-2026-0002": (17.4849, 78.4138),  # Kukatpally Market, Hyderabad
            "FXF-2026-0003": (16.4971, 80.6540),  # Benz Circle, Vijayawada
            "FXF-2026-0004": (17.7413, 83.3324),  # MVP Colony Sector 5, Visakhapatnam
            "FXF-2026-0005": (18.0072, 79.5584),  # Hanamkonda Chowrasta, Warangal
            "FXF-2026-0006": (17.4436, 78.4622),  # Begumpet Flyover, Hyderabad
            "FXF-2026-0007": (17.4562, 78.3635),  # Gachibowli Botanical Park, Hyderabad
            "FXF-2026-0008": (16.3067, 80.4365),  # Arundelpet, Guntur
        }
        for d_code, (d_lat, d_lng) in demo_coords.items():
            conn.execute(
                """
                UPDATE complaints
                SET latitude = ?, longitude = ?
                WHERE complaint_code = ? AND is_demo = 1 AND (latitude IS NULL OR longitude IS NULL)
                """,
                (d_lat, d_lng, d_code),
            )

        conn.execute(
            """
            UPDATE complaints
            SET verification_status = 'Verified',
                verification_note = CASE
                    WHEN verification_note = '' OR verification_note IS NULL THEN 'Demonstration record pre-verified.'
                    ELSE verification_note
                END
            WHERE is_demo = 1 AND (verification_status IS NULL OR verification_status = '' OR verification_status = 'Unverified')
            """
        )

        conn.execute(
            """
            UPDATE complaints
            SET resolved_at = updated_at
            WHERE status = 'Resolved' AND (resolved_at IS NULL OR resolved_at = '')
            """
        )

        # Safe non-destructive CHECK constraint migration for existing SQLite databases
        tbl_sql_row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'complaints'"
        ).fetchone()
        if tbl_sql_row and tbl_sql_row["sql"] and "'Reopened'" not in tbl_sql_row["sql"]:
            conn.commit()
            conn.execute("PRAGMA foreign_keys = OFF")
            old_cols = [r["name"] for r in conn.execute("PRAGMA table_info(complaints)").fetchall()]
            cols_csv = ", ".join(old_cols)
            new_def_sql = tbl_sql_row["sql"].replace(
                "CHECK(status IN ('Submitted', 'Under Review', 'Assigned', 'In Progress', 'Resolved'))",
                "CHECK(status IN ('Submitted', 'Under Review', 'Assigned', 'In Progress', 'Resolved', 'Reopened', 'Rejected'))",
            )
            new_def_sql = re.sub(
                r"CREATE TABLE\s+(?:IF NOT EXISTS\s+)?(?:\"complaints\"|complaints)",
                "CREATE TABLE complaints_migrated",
                new_def_sql,
                count=1,
            )
            conn.execute("DROP TABLE IF EXISTS complaints_migrated")
            conn.execute(new_def_sql)
            conn.execute(f"INSERT INTO complaints_migrated ({cols_csv}) SELECT {cols_csv} FROM complaints")
            conn.execute("DROP TABLE complaints")
            conn.execute("ALTER TABLE complaints_migrated RENAME TO complaints")
            conn.commit()
            conn.execute("PRAGMA foreign_keys = ON")

        # Populate departments master table cleanly from central taxonomy
        dept_cats: dict[str, list[str]] = {}
        for cat_name, cfg in COMPLAINT_TAXONOMY.items():
            dept_cats.setdefault(cfg["department"], []).append(cat_name)
        dept_now = utc_now_str()
        for dept_name, cats in dept_cats.items():
            conn.execute(
                """
                INSERT OR IGNORE INTO departments (name, description, default_categories, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    dept_name,
                    f"Simulated municipal unit responsible for {', '.join(cats)} issues.",
                    ", ".join(cats),
                    dept_now,
                ),
            )

        # Backfill priority & priority_reason for existing rows and seed alerts for unalerted Critical rows
        missing_prio_rows = conn.execute(
            "SELECT * FROM complaints WHERE priority IS NULL OR priority = '' OR priority_reason IS NULL OR priority_reason = ''"
        ).fetchall()
        for mr in missing_prio_rows:
            p_info = determine_complaint_priority(
                category=mr["category"],
                severity=mr["severity"],
                description=mr["corrected_description"] or mr["description"],
                title=mr["title"],
                has_image=bool(mr["image_filename"]),
                vision_used=(mr["analysis_source"] == "gemini_vision"),
                report_count=int(mr["report_count"] or 1),
            )
            conn.execute(
                "UPDATE complaints SET priority = ?, priority_reason = ? WHERE id = ?",
                (p_info["priority"], p_info["priority_reason"], mr["id"]),
            )

        alert_count = conn.execute("SELECT COUNT(*) FROM admin_alerts").fetchone()[0]
        if alert_count == 0:
            crit_rows = conn.execute(
                "SELECT id, complaint_code, priority, title, priority_reason, created_at FROM complaints WHERE priority = 'Critical' AND status != 'Resolved'"
            ).fetchall()
            for cr in crit_rows:
                conn.execute(
                    """
                    INSERT INTO admin_alerts (complaint_id, complaint_code, priority, title, message, created_at)
                    VALUES (?, ?, 'Critical', ?, ?, ?)
                    """,
                    (
                        cr["id"],
                        cr["complaint_code"],
                        cr["title"],
                        cr["priority_reason"] or f"Critical complaint {cr['complaint_code']} requires immediate attention.",
                        cr["created_at"],
                    ),
                )

        # Seed environment-configured administrator & optional demonstration accounts
        now = utc_now_str()
        env_admin_email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
        env_admin_password = os.environ.get("ADMIN_PASSWORD", "").strip()
        env_admin_name = os.environ.get("ADMIN_NAME", "Municipal System Admin").strip() or "Municipal System Admin"
        env_admin_phone = os.environ.get("ADMIN_PHONE", "").strip()

        if env_admin_email and env_admin_password:
            existing_env_admin = conn.execute(
                "SELECT id FROM users WHERE email = ?", (env_admin_email,)
            ).fetchone()
            if existing_env_admin is None:
                _, env_p_canon = normalize_phone(env_admin_phone)
                conn.execute(
                    """
                    INSERT INTO users (
                        full_name, email, phone, phone_canonical, age_verified_18plus,
                        email_verified, mobile_verified, is_active, account_status,
                        trust_score, trust_level, password_hash, role, created_at
                    )
                    VALUES (?, ?, ?, ?, 1, 1, 1, 1, 'Active', 95, 'Trusted', ?, 'admin', ?)
                    """,
                    (
                        env_admin_name,
                        env_admin_email,
                        env_admin_phone,
                        env_p_canon,
                        generate_password_hash(env_admin_password),
                        now,
                    ),
                )

        allow_demo = os.environ.get("ALLOW_DEMO_SEED", "1").strip().lower() not in ("0", "false", "no")
        user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if user_count == 0 and allow_demo:
            conn.execute(
                """
                INSERT INTO users (
                    full_name, email, phone, phone_canonical, age_verified_18plus,
                    email_verified, mobile_verified, is_active, account_status,
                    trust_score, trust_level, password_hash, role, created_at
                )
                VALUES (?, ?, ?, ?, 1, 1, 1, 1, 'Active', 90, 'Trusted', ?, ?, ?)
                """,
                (
                    "Ravi Kumar (Demo Citizen)",
                    "citizen@fixflow.demo",
                    "+91 98765 43210",
                    "9876543210",
                    generate_password_hash("Citizen@123"),
                    "citizen",
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO users (
                    full_name, email, phone, phone_canonical, age_verified_18plus,
                    email_verified, mobile_verified, is_active, account_status,
                    trust_score, trust_level, password_hash, role, created_at
                )
                VALUES (?, ?, ?, ?, 1, 1, 1, 1, 'Active', 95, 'Trusted', ?, ?, ?)
                """,
                (
                    "Civic Operations Admin (Demo)",
                    "admin@fixflow.demo",
                    "+91 90000 11111",
                    "9000011111",
                    generate_password_hash("Admin@123"),
                    "admin",
                    now,
                ),
            )
            conn.commit()

        # Seed demonstration complaints if empty and demo seeding is enabled
        complaint_count = conn.execute("SELECT COUNT(*) FROM complaints").fetchone()[0]
        if complaint_count == 0 and allow_demo:
            citizen_row = conn.execute(
                "SELECT id, full_name FROM users WHERE role = 'citizen' ORDER BY id LIMIT 1"
            ).fetchone()
            admin_row = conn.execute(
                "SELECT id, full_name FROM users WHERE role = 'admin' ORDER BY id LIMIT 1"
            ).fetchone()
            if citizen_row:
                _seed_demo_complaints(
                    conn,
                    citizen_id=citizen_row["id"],
                    citizen_name=citizen_row["full_name"],
                    admin_name=admin_row["full_name"] if admin_row else "Civic Operations Admin (Demo)",
                )
        conn.commit()
    finally:
        conn.close()


def _seed_demo_complaints(
    conn: sqlite3.Connection,
    citizen_id: int,
    citizen_name: str,
    admin_name: str,
) -> None:
    base_time = datetime.now(timezone.utc)
    demo_records = [
        {
            "code": "FXF-2026-0001",
            "title": "Deep pothole cluster near Madhapur Main Junction",
            "description": "Two large water-filled potholes near the Madhapur metro pillar are causing sudden braking and two-wheeler skids during peak evening traffic.",
            "category": "Pothole",
            "location": "Madhapur Main Road, Pillar 1742, Hyderabad",
            "status": "In Progress",
            "severity": "High",
            "reasoning": "Demonstration triage record: High-traffic arterial road crater creating immediate commuter skid risk; routed to Roads Department.",
            "next_steps": list(COMPLAINT_TAXONOMY["Pothole"]["recommended_actions"]),
            "resolution_notes": "Patching crew dispatched with barricades; resurfacing scheduled overnight.",
            "hours_ago": 54,
            "history": [
                ("Submitted", "Roads Department", "Complaint registered by citizen via FIXFLOW AI.", citizen_name, "citizen", 54),
                ("Under Review", "Roads Department", "AI triage flagged High severity near metro corridor.", admin_name, "admin", 48),
                ("Assigned", "Roads Department", "Assigned to Zone-4 Road Maintenance Unit (Simulated Demo).", admin_name, "admin", 36),
                ("In Progress", "Roads Department", "Barricades placed; asphalt crew scheduled for night shift.", admin_name, "admin", 12),
            ],
        },
        {
            "code": "FXF-2026-0002",
            "title": "Overflowing municipal garbage bins outside Kukatpally Market",
            "description": "Three community waste containers have not been cleared for 4 days, spilling wet waste onto the pedestrian footpath and emitting foul odor.",
            "category": "Garbage Overflow",
            "location": "Kukatpally Rythu Bazaar Gate 2, Hyderabad",
            "status": "Assigned",
            "severity": "High",
            "reasoning": "Demonstration triage record: Uncollected wet waste near a busy market creates sanitation and vector-borne health hazards.",
            "next_steps": [
                "Schedule priority compactor truck clearance within 6 hours.",
                "Sanitize and deodorize the surrounding footpath area.",
                "Increase bin pickup frequency to twice daily for market zones.",
            ],
            "resolution_notes": "Sanitation route supervisor notified for priority afternoon clearance.",
            "hours_ago": 30,
            "history": [
                ("Submitted", "Sanitation Department", "Complaint submitted with market gate location details.", citizen_name, "citizen", 30),
                ("Under Review", "Sanitation Department", "Verified location against Zone-2 collection schedule.", admin_name, "admin", 22),
                ("Assigned", "Sanitation Department", "Assigned to Ward-18 Sanitation Fleet (Simulated Demo).", admin_name, "admin", 14),
            ],
        },
        {
            "code": "FXF-2026-0003",
            "title": "Burst potable water pipeline flooding residential lane",
            "description": "Pressurized clean water has been gushing out of a cracked underground supply joint since early morning, lowering pressure in nearby homes.",
            "category": "Water Leakage",
            "location": "Benz Circle, Lane 4, Vijayawada",
            "status": "Resolved",
            "severity": "Critical",
            "reasoning": "Demonstration triage record: Active pressurized water main leak causes severe water loss, road undermining, and household supply disruption.",
            "next_steps": [
                "Isolate the feeder valve to stop active water wastage.",
                "Excavate joint and replace damaged gasket/collar.",
                "Flush line and restore normal municipal supply pressure.",
            ],
            "resolution_notes": "Feeder valve isolated, damaged coupler replaced, pressure tested normal, and trench backfilled.",
            "hours_ago": 96,
            "history": [
                ("Submitted", "Water Supply Department", "Emergency water leak reported by resident.", citizen_name, "citizen", 96),
                ("Under Review", "Water Supply Department", "Escalated to Critical priority due to active pressurized loss.", admin_name, "admin", 92),
                ("Assigned", "Water Supply Department", "Emergency pipeline repair squad dispatched (Simulated Demo).", admin_name, "admin", 88),
                ("In Progress", "Water Supply Department", "Valve closed; cracked pipe collar excavation underway.", admin_name, "admin", 80),
                ("Resolved", "Water Supply Department", "Pipe joint replaced and water supply restored cleanly.", admin_name, "admin", 64),
            ],
        },
        {
            "code": "FXF-2026-0004",
            "title": "Four consecutive streetlights non-functional near school road",
            "description": "The entire stretch from the Government High School gate to the bus stop is pitch dark after 6:30 PM due to four dead LED poles.",
            "category": "Streetlight Failure",
            "location": "MVP Colony Sector 5, Visakhapatnam",
            "status": "Under Review",
            "severity": "High",
            "reasoning": "Demonstration triage record: Multi-pole outage along a pedestrian school route creates evening visibility and public safety risks.",
            "next_steps": list(COMPLAINT_TAXONOMY["Streetlight Failure"]["recommended_actions"]),
            "resolution_notes": "Queued for Electrical Department night inspection van.",
            "hours_ago": 18,
            "history": [
                ("Submitted", "Electrical Department", "Outage logged by citizen for 4 consecutive poles.", citizen_name, "citizen", 18),
                ("Under Review", "Electrical Department", "Reviewing feeder circuit map for Sector 5 (Simulated Demo).", admin_name, "admin", 10),
            ],
        },
        {
            "code": "FXF-2026-0005",
            "title": "Open storm-water manhole and clogged street drain",
            "description": "Heavy silt and plastic debris have completely blocked the corner storm drain, and the concrete manhole cover is cracked and shifted.",
            "category": "Drainage Blockage",
            "location": "Hanamkonda Chowrasta, Near Bus Depot, Warangal",
            "status": "Submitted",
            "severity": "Critical",
            "reasoning": "Demonstration triage record: Shifted/open manhole coupled with blocked storm drain poses severe pedestrian fall and flood hazards.",
            "next_steps": list(COMPLAINT_TAXONOMY["Drainage Blockage"]["recommended_actions"]),
            "resolution_notes": "",
            "hours_ago": 4,
            "history": [
                ("Submitted", "Drainage Department", "Urgent open manhole and drain blockage submitted.", citizen_name, "citizen", 4),
            ],
        },
        {
            "code": "FXF-2026-0006",
            "title": "Damaged pedestrian guardrail on flyover ramp",
            "description": "A 3-meter section of steel pedestrian railing on the service ramp is bent outward after a minor scrape, leaving sharp edges.",
            "category": "Other",
            "location": "Begumpet Flyover Service Ramp, Hyderabad",
            "status": "Resolved",
            "severity": "Medium",
            "reasoning": "Demonstration triage record: Damaged roadside railing poses moderate pedestrian safety risk along elevated ramp.",
            "next_steps": list(COMPLAINT_TAXONOMY["Other"]["recommended_actions"]),
            "resolution_notes": "Damaged guardrail panel replaced, welded, and painted with reflective markings.",
            "hours_ago": 120,
            "history": [
                ("Submitted", "Public Works Department", "Guardrail damage reported on service ramp.", citizen_name, "citizen", 120),
                ("Under Review", "Public Works Department", "Fabrication team reviewed measurements.", admin_name, "admin", 110),
                ("Assigned", "Public Works Department", "Assigned to Structural Maintenance Crew (Simulated Demo).", admin_name, "admin", 100),
                ("In Progress", "Public Works Department", "Cutting damaged section and fitting new railing.", admin_name, "admin", 90),
                ("Resolved", "Public Works Department", "Welding complete and reflective paint applied.", admin_name, "admin", 72),
            ],
        },
        {
            "code": "FXF-2026-0007",
            "title": "Minor pavement cracks and uneven curb tiles",
            "description": "Interlocking footpath tiles near the neighborhood park entrance have settled unevenly by about an inch, making wheelchair access bumpy.",
            "category": "Road Damage",
            "location": "Gachibowli Botanical Park Gate, Hyderabad",
            "status": "Under Review",
            "severity": "Low",
            "reasoning": "Demonstration triage record: Localized footpath tile settlement causes minor accessibility inconvenience without acute traffic hazard.",
            "next_steps": list(COMPLAINT_TAXONOMY["Road Damage"]["recommended_actions"]),
            "resolution_notes": "Scheduled under routine monthly footpath maintenance.",
            "hours_ago": 40,
            "history": [
                ("Submitted", "Roads Department", "Accessibility issue logged for park entrance tiles.", citizen_name, "citizen", 40),
                ("Under Review", "Roads Department", "Queued for routine civil maintenance inspection.", admin_name, "admin", 28),
            ],
        },
        {
            "code": "FXF-2026-0008",
            "title": "Slow-draining sewage line near apartment block",
            "description": "Greywater backs up onto the lane whenever peak morning water usage occurs, indicating partial blockage in the lateral line.",
            "category": "Drainage Blockage",
            "location": "Arundelpet 6th Lane, Guntur",
            "status": "In Progress",
            "severity": "Medium",
            "reasoning": "Demonstration triage record: Recurring lateral sewer backup indicates partial silt or root obstruction requiring rodding.",
            "next_steps": list(COMPLAINT_TAXONOMY["Drainage Blockage"]["recommended_actions"]),
            "resolution_notes": "Rodding machine team currently clearing inspection chambers 2 and 3.",
            "hours_ago": 26,
            "history": [
                ("Submitted", "Drainage Department", "Citizen reported recurring morning drain backup.", citizen_name, "citizen", 26),
                ("Assigned", "Drainage Department", "Assigned to Sector-3 Drainage Maintenance Crew (Simulated Demo).", admin_name, "admin", 19),
                ("In Progress", "Drainage Department", "Inspection chambers opened; jetting in progress.", admin_name, "admin", 8),
            ],
        },
    ]

    for rec in demo_records:
        created_at = (base_time - timedelta(hours=rec["hours_ago"])).strftime("%Y-%m-%d %H:%M:%S")
        last_hours = rec["history"][-1][5]
        updated_at = (base_time - timedelta(hours=last_hours)).strftime("%Y-%m-%d %H:%M:%S")
        dept = DEPARTMENT_MAP[rec["category"]]
        demo_lat_lng = {
            "FXF-2026-0001": (17.4486, 78.3908),
            "FXF-2026-0002": (17.4849, 78.4138),
            "FXF-2026-0003": (16.4971, 80.6540),
            "FXF-2026-0004": (17.7413, 83.3324),
            "FXF-2026-0005": (18.0072, 79.5584),
            "FXF-2026-0006": (17.4436, 78.4622),
            "FXF-2026-0007": (17.4562, 78.3635),
            "FXF-2026-0008": (16.3067, 80.4365),
        }.get(rec["code"], (None, None))

        cursor = conn.execute(
            """
            INSERT INTO complaints (
                complaint_code, user_id, title, description, category, location,
                image_filename, status, severity, recommended_department, assigned_department,
                ai_category, ai_reasoning, ai_next_steps, analysis_source, resolution_notes,
                latitude, longitude,
                is_demo, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, 'rule_based_fallback', ?, ?, ?, 1, ?, ?)
            """,
            (
                rec["code"],
                citizen_id,
                rec["title"],
                rec["description"],
                rec["category"],
                rec["location"],
                rec["status"],
                rec["severity"],
                dept,
                dept,
                rec["category"],
                rec["reasoning"],
                json.dumps(rec["next_steps"]),
                rec["resolution_notes"],
                demo_lat_lng[0],
                demo_lat_lng[1],
                created_at,
                updated_at,
            ),
        )
        complaint_id = cursor.lastrowid
        for h_status, h_dept, h_note, h_name, h_role, h_hours in rec["history"]:
            h_time = (base_time - timedelta(hours=h_hours)).strftime("%Y-%m-%d %H:%M:%S")
            conn.execute(
                """
                INSERT INTO complaint_history (
                    complaint_id, status, department, note, updated_by_name, updated_by_role, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (complaint_id, h_status, h_dept, h_note, h_name, h_role, h_time),
            )


# ---------------------------------------------------------------------------
# Auth & Session Decorators
# ---------------------------------------------------------------------------


def current_user() -> dict[str, Any] | None:
    user_id = session.get("user_id")
    if not user_id:
        return None
    row = get_db().execute(
        """
        SELECT id, full_name, email, phone, role, account_status, is_active,
               email_verified, mobile_verified, trust_score, trust_level, created_at
        FROM users
        WHERE id = ?
        """,
        (user_id,),
    ).fetchone()
    if row is None or int(row["is_active"] or 0) != 1 or row["account_status"] != "Active":
        session.clear()
        return None
    return dict(row)


def get_csrf_token() -> str:
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


@app.before_request
def verify_csrf_protection():
    if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
        return None
    if app.config.get("TESTING") and not app.config.get("CSRF_STRICT_TESTING"):
        return None
    expected = session.get("_csrf_token") or ""
    provided = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token") or ""
    if not expected or not provided or not secrets.compare_digest(str(expected), str(provided)):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Invalid or missing CSRF token. Please refresh the page."}), 403
        flash("Session security token expired or invalid. Please submit the form again.", "danger")
        return redirect(request.referrer or url_for("index")), 403
    return None


@app.context_processor
def inject_globals() -> dict[str, Any]:
    return {
        "user": current_user(),
        "csrf_token": get_csrf_token,
        "categories": CATEGORIES,
        "statuses": STATUSES,
        "severities": SEVERITIES,
        "priority_levels": PRIORITY_LEVELS,
        "departments": DEPARTMENTS,
        "department_map": DEPARTMENT_MAP,
        "gemini_configured": bool(os.environ.get("GEMINI_API_KEY", "").strip()),
    }


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user() is None:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required. Please log in."}), 401
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Administrator authentication required."}), 401
            flash("Please log in with an administrator account.", "warning")
            return redirect(url_for("login", next=request.path, mode="admin"))
        if user["role"] != "admin":
            if request.path.startswith("/api/"):
                return jsonify({"error": "Forbidden: Administrator privileges required."}), 403
            flash("Access denied: Administrator privileges are required for that page.", "danger")
            return redirect(url_for("dashboard"))
        return view(*args, **kwargs)

    return wrapped


# ---------------------------------------------------------------------------
# Image Validation & Processing (Pillow)
# ---------------------------------------------------------------------------


def allowed_extension(filename: str) -> str | None:
    if "." not in filename:
        return None
    ext = filename.rsplit(".", 1)[1].lower()
    return ext if ext in ALLOWED_IMAGE_EXTENSIONS else None


def process_and_validate_image(
    file_storage,
    save_to_disk: bool = True,
) -> tuple[str | None, bytes | None, str | None, str | None]:
    """
    Validate an uploaded image using Pillow, strip EXIF, resize if oversized,
    and optionally save it safely under uploads/.
    Returns: (saved_filename, processed_bytes, mime_type, error_message)
    """
    if not file_storage or not file_storage.filename:
        return None, None, None, None

    safe_orig = secure_filename(file_storage.filename)
    ext = allowed_extension(safe_orig)
    if not ext:
        return None, None, None, "Invalid image format. Please upload PNG, JPG, JPEG, or WEBP."

    raw_bytes = file_storage.read()
    if not raw_bytes:
        return None, None, None, "Uploaded image file is empty."

    if len(raw_bytes) > 5 * 1024 * 1024:
        return None, None, None, "Image exceeds the 5 MB size limit."

    try:
        # First pass: verify structural integrity
        with Image.open(io.BytesIO(raw_bytes)) as img_check:
            img_check.verify()

        # Second pass: open, orient, resize, and re-encode cleanly (strips EXIF)
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            img.thumbnail((1600, 1600), Image.Resampling.LANCZOS)

            output_buffer = io.BytesIO()
            if ext in {"jpg", "jpeg"}:
                if img.mode in ("RGBA", "LA", "P"):
                    img = img.convert("RGB")
                img.save(output_buffer, format="JPEG", quality=86, optimize=True)
                save_ext = "jpg"
            elif ext == "webp":
                if img.mode == "P":
                    img = img.convert("RGBA")
                img.save(output_buffer, format="WEBP", quality=86)
                save_ext = "webp"
            else:
                if img.mode == "P":
                    img = img.convert("RGBA")
                img.save(output_buffer, format="PNG", optimize=True)
                save_ext = "png"

            processed_bytes = output_buffer.getvalue()
            mime_type = MIME_BY_EXT[save_ext]
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        logger.warning("Invalid image upload rejected: %s", exc)
        return None, None, None, "The uploaded file is not a valid or supported image."

    saved_filename = None
    if save_to_disk:
        saved_filename = f"{uuid.uuid4().hex}.{save_ext}"
        blob_token = os.environ.get("BLOB_READ_WRITE_TOKEN", "").strip()
        uploaded_to_blob = False
        if blob_token:
            try:
                blob_req = urllib.request.Request(
                    f"https://blob.vercel-storage.com/fixflow/{saved_filename}",
                    data=processed_bytes,
                    headers={
                        "Authorization": f"Bearer {blob_token}",
                        "x-content-type": mime_type,
                        "x-api-version": "7",
                    },
                    method="PUT",
                )
                with urllib.request.urlopen(blob_req, timeout=15) as blob_resp:
                    blob_payload = json.loads(blob_resp.read().decode("utf-8"))
                    if blob_payload.get("url"):
                        saved_filename = str(blob_payload["url"])
                        uploaded_to_blob = True
            except Exception as exc:
                logger.warning("Vercel Blob upload unavailable, falling back to DB/disk media store: %s", exc)

        if not uploaded_to_blob:
            try:
                UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
                target_path = UPLOAD_FOLDER / saved_filename
                target_path.write_bytes(processed_bytes)
            except OSError:
                pass
            # Also store processed image bytes in database for serverless persistence across cold starts
            try:
                b64_data = base64.b64encode(processed_bytes).decode("ascii")
                media_conn = open_db_connection(DATABASE_PATH)
                try:
                    media_conn.execute(
                        """
                        INSERT INTO uploaded_media (filename, mime_type, data_base64, created_at)
                        VALUES (?, ?, ?, ?)
                        """,
                        (saved_filename, mime_type, b64_data, utc_now_str()),
                    )
                    media_conn.commit()
                finally:
                    media_conn.close()
            except Exception as exc:
                logger.warning("Could not persist media bytes in database fallback: %s", exc)

    return saved_filename, processed_bytes, mime_type, None


# ---------------------------------------------------------------------------
# AI Complaint Analysis Bridge (Delegates to nlp_engine)
# ---------------------------------------------------------------------------


def analyze_complaint_with_ai(
    title: str,
    description: str,
    selected_category: str,
    location: str,
    image_bytes: bytes | None = None,
    image_mime: str | None = None,
) -> dict[str, Any]:
    return analyze_complaint_intelligent(
        title=title,
        description=description,
        selected_category=selected_category,
        location=location,
        image_bytes=image_bytes,
        image_mime=image_mime,
    )


# ---------------------------------------------------------------------------
# Serialization & Analytics Helpers
# ---------------------------------------------------------------------------


def is_valid_coordinate_pair(lat: Any, lng: Any) -> bool:
    """Return True only when lat/lng are finite numbers in valid ranges and not (0, 0)."""
    if lat is None or lng is None:
        return False
    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except (TypeError, ValueError):
        return False
    if math.isnan(lat_f) or math.isnan(lng_f) or math.isinf(lat_f) or math.isinf(lng_f):
        return False
    if lat_f < -90.0 or lat_f > 90.0 or lng_f < -180.0 or lng_f > 180.0:
        return False
    if abs(lat_f) < 1e-6 and abs(lng_f) < 1e-6:
        return False
    return True


def parse_valid_coordinates(
    lat_raw: Any,
    lng_raw: Any,
) -> tuple[float | None, float | None, str | None]:
    """Validate optional latitude/longitude form inputs."""
    lat_s = str(lat_raw or "").strip()
    lng_s = str(lng_raw or "").strip()
    if not lat_s and not lng_s:
        return None, None, None
    if not lat_s or not lng_s:
        return None, None, "Both latitude and longitude are required when selecting map coordinates."
    try:
        lat_f = float(lat_s)
        lng_f = float(lng_s)
    except ValueError:
        return None, None, "Latitude and longitude must be valid decimal numbers."
    if not is_valid_coordinate_pair(lat_f, lng_f):
        return None, None, "Coordinates must be valid geographic latitude (-90..90) and longitude (-180..180), and not (0, 0)."
    return round(lat_f, 6), round(lng_f, 6), None


def status_group_for(status: str) -> str:
    if status == "Resolved":
        return "Resolved"
    if status == "In Progress":
        return "In Progress"
    if status == "Rejected":
        return "Rejected"
    return "Pending"


def can_user_view_complaint(
    db: sqlite3.Connection,
    complaint_row: sqlite3.Row,
    user: dict[str, Any] | None,
) -> bool:
    """Enforce citizen ownership checks while preserving admin access & public demo records."""
    if complaint_row["is_demo"] == 1:
        return True
    if user is None:
        return False
    if user["role"] == "admin":
        return True
    if int(complaint_row["user_id"]) == int(user["id"]):
        return True
    linked_own = db.execute(
        "SELECT 1 FROM complaints WHERE parent_complaint_id = ? AND user_id = ? LIMIT 1",
        (complaint_row["id"], user["id"]),
    ).fetchone()
    return linked_own is not None


def create_citizen_notification(
    db: sqlite3.Connection,
    *,
    user_id: int,
    complaint_id: int | None,
    complaint_code: str,
    event_type: str,
    title: str,
    message: str,
    created_at: str | None = None,
) -> None:
    """Create a real persisted in-app notification for a citizen."""
    ts = created_at or utc_now_str()
    db.execute(
        """
        INSERT INTO notifications (
            user_id, complaint_id, complaint_code, event_type, title, message, is_read, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, 0, ?)
        """,
        (user_id, complaint_id, complaint_code, event_type, title, message, ts),
    )


def log_admin_activity(
    db: sqlite3.Connection,
    *,
    admin: dict[str, Any],
    complaint_id: int,
    complaint_code: str,
    action_type: str,
    previous_value: str = "",
    new_value: str = "",
    details: str = "",
    created_at: str | None = None,
) -> None:
    """Record administrative actions in admin_activity_logs."""
    ts = created_at or utc_now_str()
    db.execute(
        """
        INSERT INTO admin_activity_logs (
            admin_id, admin_name, complaint_id, complaint_code,
            action_type, previous_value, new_value, details, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            admin["id"],
            admin["full_name"],
            complaint_id,
            complaint_code,
            action_type,
            previous_value,
            new_value,
            details,
            ts,
        ),
    )


def media_url_for(stored_ref: str | None) -> str | None:
    if not stored_ref:
        return None
    if stored_ref.startswith("https://") or stored_ref.startswith("http://"):
        return stored_ref
    return url_for("uploaded_file", filename=stored_ref)


def serialize_complaint(row: sqlite3.Row, include_history: bool = False) -> dict[str, Any]:
    data = dict(row)
    try:
        data["ai_next_steps"] = json.loads(data.get("ai_next_steps") or "[]")
    except json.JSONDecodeError:
        data["ai_next_steps"] = []

    try:
        data["spelling_corrections"] = json.loads(data.get("spelling_corrections") or "[]")
    except json.JSONDecodeError:
        data["spelling_corrections"] = []

    if not data.get("original_description"):
        data["original_description"] = data.get("description", "")
    if not data.get("corrected_description"):
        data["corrected_description"] = data.get("description", "")

    conf = data.get("ai_confidence")
    if conf is None:
        data["ai_confidence"] = None
        data["confidence_percent"] = None
    else:
        try:
            conf_float = float(conf)
            data["ai_confidence"] = round(conf_float, 2)
            data["confidence_percent"] = int(round(conf_float * 100))
        except (TypeError, ValueError):
            data["ai_confidence"] = None
            data["confidence_percent"] = None

    source_labels = {
        "gemini_vision": "Google Gemini Vision + Text AI",
        "gemini_text": "Google Gemini Multilingual AI",
        "rule_based_fallback": "Rule-Based Multilingual Fallback (Text Only)",
    }
    data["analysis_label"] = source_labels.get(
        data.get("analysis_source", ""), "Rule-Based Multilingual Fallback (Text Only)"
    )
    data["image_url"] = media_url_for(data.get("image_filename"))
    data["resolved_at"] = data.get("resolved_at") or ""
    data["resolution_evidence_url"] = media_url_for(data.get("resolution_evidence_filename"))

    sim = data.get("duplicate_similarity")
    data["duplicate_similarity_percent"] = (
        int(round(float(sim) * 100)) if sim is not None else None
    )
    data["report_count"] = int(data.get("report_count") or 1)
    data["is_duplicate"] = bool(data.get("is_duplicate"))
    data["reopen_requested"] = bool(data.get("reopen_requested"))
    data["has_valid_coordinates"] = is_valid_coordinate_pair(data.get("latitude"), data.get("longitude"))
    data["status_group"] = status_group_for(data.get("status", "Submitted"))
    if not data.get("priority") or data.get("priority") not in PRIORITY_LEVELS:
        data["priority"] = data.get("severity") if data.get("severity") in PRIORITY_LEVELS else "Medium"
    if not data.get("priority_reason"):
        data["priority_reason"] = f"Priority aligned with assessed severity ({data['priority']})."

    ver_status = data.get("verification_status") or "Unverified"
    data["verification_status"] = ver_status if ver_status in VERIFICATION_STATUSES else "Unverified"
    raw_warnings = data.get("verification_warnings")
    if isinstance(raw_warnings, str):
        try:
            data["verification_warnings"] = json.loads(raw_warnings) or []
        except json.JSONDecodeError:
            data["verification_warnings"] = []
    elif isinstance(raw_warnings, list):
        data["verification_warnings"] = raw_warnings
    else:
        data["verification_warnings"] = []
    data["verification_note"] = data.get("verification_note") or ""
    data["rejection_reason"] = data.get("rejection_reason") or ""
    data["appeal_status"] = data.get("appeal_status") or "None"
    data["appeal_reason"] = data.get("appeal_reason") or ""
    data["appealed_at"] = data.get("appealed_at") or ""

    ev_rows = get_db().execute(
        """
        SELECT id, image_filename, note, updated_description, updated_location, created_at
        FROM complaint_evidence
        WHERE complaint_id = ?
        ORDER BY id ASC
        """,
        (data["id"],),
    ).fetchall()
    ev_list: list[dict[str, Any]] = []
    for er in ev_rows:
        ed = dict(er)
        ed["image_url"] = media_url_for(ed.get("image_filename"))
        ev_list.append(ed)
    data["evidence_items"] = ev_list

    fb_row = get_db().execute(
        """
        SELECT f.id, f.rating, f.feedback_text, f.problem_still_exists, f.created_at, u.full_name AS citizen_name
        FROM complaint_feedback f
        JOIN users u ON f.user_id = u.id
        WHERE f.complaint_id = ?
        """,
        (data["id"],),
    ).fetchone()
    if fb_row:
        fb_dict = dict(fb_row)
        fb_dict["problem_still_exists"] = bool(fb_dict["problem_still_exists"])
        data["feedback"] = fb_dict
    else:
        data["feedback"] = None

    parent_id = data.get("parent_complaint_id")
    if parent_id:
        p_row = get_db().execute(
            "SELECT complaint_code, title, status, severity, report_count FROM complaints WHERE id = ?",
            (parent_id,),
        ).fetchone()
        if p_row:
            data["parent_complaint_code"] = p_row["complaint_code"]
            data["parent_complaint_info"] = dict(p_row)
        else:
            data["parent_complaint_code"] = None
            data["parent_complaint_info"] = None
    else:
        data["parent_complaint_code"] = None
        data["parent_complaint_info"] = None

    if include_history:
        history_rows = get_db().execute(
            """
            SELECT id, status, department, note, updated_by_name, updated_by_role, created_at
            FROM complaint_history
            WHERE complaint_id = ?
            ORDER BY id ASC
            """,
            (data["id"],),
        ).fetchall()
        data["history"] = [dict(h) for h in history_rows]

        dup_rows = get_db().execute(
            """
            SELECT c.id, c.complaint_code, c.title, c.location, c.original_description,
                   c.corrected_description, c.detected_language, c.duplicate_similarity,
                   c.duplicate_reason, c.created_at, u.full_name AS reporter_name
            FROM complaints c
            JOIN users u ON c.user_id = u.id
            WHERE c.parent_complaint_id = ? AND c.is_duplicate = 1
            ORDER BY c.id ASC
            """,
            (data["id"],),
        ).fetchall()
        linked_dups = []
        for dr in dup_rows:
            dd = dict(dr)
            dd["duplicate_similarity_percent"] = (
                int(round(float(dd["duplicate_similarity"]) * 100))
                if dd.get("duplicate_similarity") is not None
                else None
            )
            linked_dups.append(dd)
        data["linked_duplicates"] = linked_dups

        audit_rows = get_db().execute(
            """
            SELECT id, action, previous_status, new_status, actor_name, actor_role, reason, created_at
            FROM verification_audit_log
            WHERE complaint_id = ?
            ORDER BY id ASC
            """,
            (data["id"],),
        ).fetchall()
        data["verification_audit"] = [dict(ar) for ar in audit_rows]
    return data


def log_verification_audit(
    db: sqlite3.Connection,
    *,
    complaint_id: int,
    complaint_code: str,
    action: str,
    previous_status: str,
    new_status: str,
    actor_name: str,
    actor_role: str,
    actor_user_id: int | None = None,
    reason: str = "",
    created_at: str | None = None,
) -> None:
    """Append an immutable verification audit log entry for security & transparency."""
    ts = created_at or utc_now_str()
    db.execute(
        """
        INSERT INTO verification_audit_log (
            complaint_id, complaint_code, action, previous_status, new_status,
            actor_user_id, actor_name, actor_role, reason, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            complaint_id,
            complaint_code,
            action,
            previous_status,
            new_status,
            actor_user_id,
            actor_name,
            actor_role,
            reason,
            ts,
        ),
    )


def attach_admin_verification_details(
    db: sqlite3.Connection,
    items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Attach admin-only citizen PII (email, phone) and prior confirmed-false counts.
    Must ONLY be called inside @admin_required handlers.
    """
    if not items:
        return items
    user_ids = sorted({int(c["user_id"]) for c in items if c.get("user_id")})
    if not user_ids:
        return items
    placeholders = ",".join("?" for _ in user_ids)
    user_rows = db.execute(
        f"SELECT id, full_name, email, phone FROM users WHERE id IN ({placeholders})",
        user_ids,
    ).fetchall()
    rej_rows = db.execute(
        f"""
        SELECT user_id, COUNT(*) AS cnt
        FROM complaints
        WHERE user_id IN ({placeholders}) AND verification_status = 'Rejected'
        GROUP BY user_id
        """,
        user_ids,
    ).fetchall()
    user_map = {int(r["id"]): dict(r) for r in user_rows}
    rej_map = {int(r["user_id"]): int(r["cnt"]) for r in rej_rows}
    for c in items:
        uid = int(c.get("user_id") or 0)
        u_info = user_map.get(uid, {})
        prior_rej = rej_map.get(uid, 0)
        c["citizen_email"] = u_info.get("email", "")
        c["citizen_phone"] = u_info.get("phone", "")
        c["prior_rejected_count"] = prior_rej
        c["repeat_false_flagged"] = prior_rej >= 2
    return items


def create_admin_alert_if_critical(
    db: sqlite3.Connection,
    *,
    complaint_id: int,
    complaint_code: str,
    priority: str,
    title: str,
    reason: str,
    created_at: str | None = None,
) -> bool:
    """Insert an immediate admin alert when priority is Critical (deduped for open unacknowledged alerts)."""
    if priority != "Critical":
        return False
    existing = db.execute(
        "SELECT id FROM admin_alerts WHERE complaint_id = ? AND is_acknowledged = 0",
        (complaint_id,),
    ).fetchone()
    if existing is not None:
        return False
    ts = created_at or utc_now_str()
    db.execute(
        """
        INSERT INTO admin_alerts (complaint_id, complaint_code, priority, title, message, created_at)
        VALUES (?, ?, 'Critical', ?, ?, ?)
        """,
        (complaint_id, complaint_code, title, reason, ts),
    )
    return True


def recalculate_main_complaint(
    db: sqlite3.Connection,
    main_id: int,
    actor_name: str,
    actor_role: str,
    note_prefix: str = "",
) -> dict[str, Any] | None:
    """Recalculate report_count, escalated severity, and automatic priority for a main complaint."""
    main_row = db.execute("SELECT * FROM complaints WHERE id = ?", (main_id,)).fetchone()
    if main_row is None:
        return None

    dup_count = db.execute(
        "SELECT COUNT(*) FROM complaints WHERE parent_complaint_id = ? AND is_duplicate = 1",
        (main_id,),
    ).fetchone()[0]
    new_report_count = 1 + int(dup_count)
    base_sev = main_row["base_severity"] or main_row["severity"]
    old_sev = main_row["severity"]
    new_sev = calculate_escalated_severity(base_sev, new_report_count)

    p_info = determine_complaint_priority(
        category=main_row["category"],
        severity=new_sev,
        description=main_row["corrected_description"] or main_row["description"],
        title=main_row["title"],
        has_image=bool(main_row["image_filename"]),
        vision_used=(main_row["analysis_source"] == "gemini_vision"),
        report_count=new_report_count,
    )
    new_prio = p_info["priority"]
    new_prio_reason = p_info["priority_reason"]
    old_prio = main_row["priority"] or old_sev
    now = utc_now_str()

    db.execute(
        """
        UPDATE complaints
        SET report_count = ?, severity = ?, base_severity = ?, priority = ?, priority_reason = ?, updated_at = ?
        WHERE id = ?
        """,
        (new_report_count, new_sev, base_sev, new_prio, new_prio_reason, now, main_id),
    )

    if new_prio == "Critical":
        create_admin_alert_if_critical(
            db,
            complaint_id=main_id,
            complaint_code=main_row["complaint_code"],
            priority=new_prio,
            title=main_row["title"],
            reason=new_prio_reason,
            created_at=now,
        )

    if new_sev != old_sev or new_prio != old_prio:
        sev_note = (
            f"{note_prefix}Priority updated from {old_prio} to {new_prio} "
            f"(total citizen reports: {new_report_count})."
        ).strip()
        db.execute(
            """
            INSERT INTO complaint_history (
                complaint_id, status, department, note, updated_by_name, updated_by_role, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                main_id,
                main_row["status"],
                main_row["assigned_department"],
                sev_note,
                actor_name,
                actor_role,
                now,
            ),
        )
    return {
        "report_count": new_report_count,
        "old_severity": old_sev,
        "new_severity": new_sev,
        "old_priority": old_prio,
        "new_priority": new_prio,
    }


def fetch_open_main_candidates(db: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = db.execute(
        """
        SELECT id, complaint_code, title, description, corrected_description, category,
               location, extracted_location, status, severity, report_count, parent_complaint_id
        FROM complaints
        WHERE parent_complaint_id IS NULL AND status != 'Resolved'
        """
    ).fetchall()
    return [dict(r) for r in rows]


def generate_complaint_code(conn: sqlite3.Connection) -> str:
    year = datetime.now(timezone.utc).year
    row = conn.execute("SELECT COALESCE(MAX(id), 0) AS max_id FROM complaints").fetchone()
    next_num = int(row["max_id"]) + 1
    while True:
        code = f"FXF-{year}-{next_num:04d}"
        exists = conn.execute(
            "SELECT 1 FROM complaints WHERE complaint_code = ?", (code,)
        ).fetchone()
        if not exists:
            return code
        next_num += 1


def compute_analytics(db: sqlite3.Connection) -> dict[str, Any]:
    rows = db.execute(
        "SELECT category, status, severity, priority, assigned_department, is_duplicate, report_count, created_at, resolved_at, updated_at FROM complaints"
    ).fetchall()

    total = len(rows)
    by_category = {cat: 0 for cat in CATEGORIES}
    by_status = {st: 0 for st in STATUSES}
    by_severity = {sev: 0 for sev in SEVERITIES}
    by_priority = {pr: 0 for pr in PRIORITY_LEVELS}
    by_department: dict[str, int] = {dept: 0 for dept in DEPARTMENTS}
    duplicate_reports = 0
    clustered_issues = 0
    resolution_hours_list: list[float] = []
    monthly_map: dict[str, dict[str, Any]] = {}

    for r in rows:
        cat = r["category"]
        st = r["status"]
        sev = r["severity"]
        prio = r["priority"] if r["priority"] in PRIORITY_LEVELS else sev
        dept = r["assigned_department"]
        by_category[cat] = by_category.get(cat, 0) + 1
        by_status[st] = by_status.get(st, 0) + 1
        by_severity[sev] = by_severity.get(sev, 0) + 1
        by_priority[prio] = by_priority.get(prio, 0) + 1
        by_department[dept] = by_department.get(dept, 0) + 1
        if r["is_duplicate"]:
            duplicate_reports += 1
        elif (r["report_count"] or 1) > 1:
            clustered_issues += 1

        month_key = str(r["created_at"] or "")[:7]
        if len(month_key) == 7:
            bucket = monthly_map.setdefault(
                month_key, {"month": month_key, "total": 0, "resolved": 0, "pending": 0}
            )
            bucket["total"] += 1
            if st == "Resolved":
                bucket["resolved"] += 1
            elif st != "Rejected":
                bucket["pending"] += 1

        if st == "Resolved":
            end_str = (r["resolved_at"] or r["updated_at"] or "").strip()
            start_str = (r["created_at"] or "").strip()
            try:
                t0 = datetime.strptime(start_str, "%Y-%m-%d %H:%M:%S")
                t1 = datetime.strptime(end_str, "%Y-%m-%d %H:%M:%S")
                diff_h = max(0.0, (t1 - t0).total_seconds() / 3600.0)
                resolution_hours_list.append(diff_h)
            except ValueError:
                pass

    resolved = by_status["Resolved"]
    in_progress = by_status["In Progress"]
    pending = (
        by_status["Submitted"]
        + by_status["Under Review"]
        + by_status["Assigned"]
        + by_status["Reopened"]
    )
    rejected = by_status["Rejected"]
    critical_count = by_priority["Critical"]
    high_priority = by_priority["High"] + critical_count
    resolution_rate = round((resolved / total) * 100, 1) if total > 0 else 0.0
    avg_resolution_hours = (
        round(sum(resolution_hours_list) / len(resolution_hours_list), 1)
        if resolution_hours_list
        else None
    )
    monthly_complaints = sorted(monthly_map.values(), key=lambda x: x["month"])

    return {
        "total": total,
        "pending": pending,
        "in_progress": in_progress,
        "resolved": resolved,
        "rejected": rejected,
        "critical_count": critical_count,
        "high_priority": high_priority,
        "resolution_rate": resolution_rate,
        "avg_resolution_hours": avg_resolution_hours,
        "duplicate_reports": duplicate_reports,
        "clustered_issues": clustered_issues,
        "by_category": by_category,
        "by_status": by_status,
        "by_severity": by_severity,
        "by_priority": by_priority,
        "by_department": by_department,
        "monthly_complaints": monthly_complaints,
    }


def compute_feedback_analytics(db: sqlite3.Connection) -> dict[str, Any]:
    """Compute real SQLite resolution ratings, low-rated complaints, and monthly satisfaction reports."""
    rows = db.execute(
        """
        SELECT f.id, f.complaint_id, f.complaint_code, f.rating, f.feedback_text,
               f.problem_still_exists, f.created_at,
               c.title, c.category, c.location, c.status, c.assigned_department, c.reopen_requested,
               u.full_name AS citizen_name
        FROM complaint_feedback f
        JOIN complaints c ON f.complaint_id = c.id
        JOIN users u ON f.user_id = u.id
        ORDER BY datetime(f.created_at) DESC, f.id DESC
        """
    ).fetchall()

    total_ratings = len(rows)
    avg_rating = round(sum(int(r["rating"]) for r in rows) / total_ratings, 2) if total_ratings > 0 else None
    low_rated: list[dict[str, Any]] = []
    still_exists_list: list[dict[str, Any]] = []

    monthly_buckets: dict[str, dict[str, Any]] = {}

    for r in rows:
        item = dict(r)
        item["problem_still_exists"] = bool(item["problem_still_exists"])
        item["reopen_requested"] = bool(item["reopen_requested"])
        rating_val = int(item["rating"])
        if rating_val <= 2:
            low_rated.append(item)
        if item["problem_still_exists"]:
            still_exists_list.append(item)

        month_key = str(item["created_at"])[:7]  # YYYY-MM
        if month_key not in monthly_buckets:
            monthly_buckets[month_key] = {
                "month": month_key,
                "total_feedback": 0,
                "rating_sum": 0,
                "satisfied_count": 0,
                "low_rating_count": 0,
                "still_exists_count": 0,
            }
        b = monthly_buckets[month_key]
        b["total_feedback"] += 1
        b["rating_sum"] += rating_val
        if rating_val >= 4:
            b["satisfied_count"] += 1
        if rating_val <= 2:
            b["low_rating_count"] += 1
        if item["problem_still_exists"]:
            b["still_exists_count"] += 1

    monthly_report: list[dict[str, Any]] = []
    for month_key in sorted(monthly_buckets.keys(), reverse=True):
        b = monthly_buckets[month_key]
        cnt = b["total_feedback"]
        monthly_report.append(
            {
                "month": month_key,
                "total_feedback": cnt,
                "avg_rating": round(b["rating_sum"] / cnt, 2) if cnt > 0 else 0.0,
                "satisfied_pct": round((b["satisfied_count"] / cnt) * 100, 1) if cnt > 0 else 0.0,
                "low_rating_count": b["low_rating_count"],
                "still_exists_count": b["still_exists_count"],
            }
        )

    return {
        "total_ratings": total_ratings,
        "avg_rating": avg_rating,
        "low_rating_count": len(low_rated),
        "still_exists_count": len(still_exists_list),
        "low_rated_complaints": low_rated,
        "still_exists_complaints": still_exists_list,
        "monthly_report": monthly_report,
    }


# ---------------------------------------------------------------------------
# Web Page Routes
# ---------------------------------------------------------------------------


@app.route("/")
def index():
    analytics = compute_analytics(get_db())
    return render_template("index.html", analytics=analytics)


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user() is not None:
        return redirect(url_for("dashboard"))

    captcha_cfg = get_captcha_config()

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        raw_phone = request.form.get("phone", "").strip()
        dob_raw = request.form.get("date_of_birth", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        remote_ip = (request.remote_addr or "127.0.0.1").split(",")[0].strip()

        phone_display, phone_canonical = normalize_phone(raw_phone)
        db = get_db()

        # 1. Rate-limit & suspicious activity screening before heavy validation
        risk = check_registration_abuse_and_rate_limit(
            db,
            full_name=full_name,
            email=email,
            phone_canonical=phone_canonical,
            ip_address=remote_ip,
        )
        if risk["blocked"]:
            db.commit()
            flash(risk["retry_msg"], "danger")
            q_new = create_session_captcha(session) if captcha_cfg["mode"] == "builtin_challenge" else ""
            return render_template(
                "register.html",
                form_data={"full_name": full_name, "email": email, "phone": raw_phone, "date_of_birth": dob_raw},
                captcha_config=captcha_cfg,
                captcha_question=q_new,
            ), 429

        errors: list[str] = []

        # 2. CAPTCHA validation (backend)
        cap_ok, cap_err = verify_captcha_submission(request.form, session, remote_ip=remote_ip)
        if not cap_ok:
            errors.append(cap_err)
            log_suspicious_activity(
                db,
                user_id=None,
                email=email,
                phone_canonical=phone_canonical,
                ip_address=remote_ip,
                reason_code="captcha_failed",
                severity="medium",
                details="Failed or missing CAPTCHA challenge during registration.",
            )

        # 3. 18+ Age Verification (backend calendar calculation)
        age_res = validate_and_calculate_age(dob_raw)
        if not age_res["valid"]:
            errors.append(age_res["error"])

        # 4. Identity & credential field validation (no Aadhaar / ID docs collected)
        if len(full_name) < 2 or len(full_name) > 80:
            errors.append("Full name must be between 2 and 80 characters.")
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            errors.append("Please enter a valid email address.")
        if not phone_canonical:
            errors.append("Please enter a valid mobile number (7 to 15 digits) for OTP verification.")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters long.")
        if password != confirm_password:
            errors.append("Passwords do not match.")

        # 5. Duplicate Email & Duplicate Verified Mobile checks
        existing_email = db.execute(
            "SELECT id, account_status FROM users WHERE email = ?", (email,)
        ).fetchone()
        if existing_email:
            errors.append("An account with this email already exists.")
            log_suspicious_activity(
                db,
                user_id=existing_email["id"],
                email=email,
                phone_canonical=phone_canonical,
                ip_address=remote_ip,
                reason_code="duplicate_email_attempt",
                severity="low",
                details="Attempted registration using an already registered email address.",
            )

        if phone_canonical:
            existing_phone = db.execute(
                "SELECT id FROM users WHERE phone_canonical = ? AND mobile_verified = 1",
                (phone_canonical,),
            ).fetchone()
            if existing_phone:
                errors.append("This mobile number is already verified with another account.")
                log_suspicious_activity(
                    db,
                    user_id=existing_phone["id"],
                    email=email,
                    phone_canonical=phone_canonical,
                    ip_address=remote_ip,
                    reason_code="duplicate_verified_mobile_attempt",
                    severity="medium",
                    details="Attempted registration using a mobile number already verified on another account.",
                )

        if errors:
            log_security_event(
                db,
                user_id=None,
                email=email,
                ip_address=remote_ip,
                event_type="register_blocked",
                status="blocked",
                details=" | ".join(errors),
            )
            log_security_event(
                db,
                user_id=None,
                email=email,
                ip_address=remote_ip,
                event_type="register_attempt",
                status="failed",
                details="Validation or duplicate/age/CAPTCHA check failed.",
            )
            db.commit()
            for err in errors:
                flash(err, "danger")
            q_new = create_session_captcha(session) if captcha_cfg["mode"] == "builtin_challenge" else ""
            return render_template(
                "register.html",
                form_data={"full_name": full_name, "email": email, "phone": raw_phone, "date_of_birth": dob_raw},
                captcha_config=captcha_cfg,
                captcha_question=q_new,
            ), 400

        # 6. Create inactive account pending Email & Mobile OTP verification
        now_s = utc_str()
        susp_reasons = risk["suspicious_reasons"]
        is_suspicious = 1 if len(susp_reasons) > 0 else 0
        initial_trust_score = 45 if is_suspicious else 55
        initial_trust_level = "Under Review" if is_suspicious else "Normal"

        cursor = db.execute(
            """
            INSERT INTO users (
                full_name, email, phone, phone_canonical, date_of_birth,
                age_verified_18plus, email_verified, mobile_verified, is_active,
                account_status, trust_score, trust_level, suspicious_flag,
                password_hash, role, created_at
            )
            VALUES (?, ?, ?, ?, ?, 1, 0, 0, 0, 'Pending Verification', ?, ?, ?, ?, 'citizen', ?)
            """,
            (
                full_name,
                email,
                phone_display,
                phone_canonical,
                dob_raw,
                initial_trust_score,
                initial_trust_level,
                is_suspicious,
                generate_password_hash(password),
                now_s,
            ),
        )
        new_user_id = cursor.lastrowid

        log_security_event(
            db,
            user_id=new_user_id,
            email=email,
            ip_address=remote_ip,
            event_type="register_attempt",
            status="pending_verification",
            details=f"Citizen registered (declared age {age_res['age']}); OTP verification initiated.",
        )
        if is_suspicious:
            log_suspicious_activity(
                db,
                user_id=new_user_id,
                email=email,
                phone_canonical=phone_canonical,
                ip_address=remote_ip,
                reason_code=",".join(susp_reasons),
                severity="medium",
                details=f"Account created with trust 'Under Review' due to signals: {', '.join(susp_reasons)}.",
            )

        # 7. Issue hashed Email & Mobile OTPs (5-minute expiry, never stored plaintext)
        email_otp, _ = issue_otp_challenge(
            db,
            user_id=new_user_id,
            channel="email",
            target_masked=mask_email(email),
            expiry_seconds=OTP_EXPIRY_SECONDS,
        )
        mobile_otp, _ = issue_otp_challenge(
            db,
            user_id=new_user_id,
            channel="mobile",
            target_masked=mask_phone(phone_display),
            expiry_seconds=OTP_EXPIRY_SECONDS,
        )
        email_delivery = deliver_email_otp(email, email_otp, "Email Verification")
        mobile_delivery = deliver_mobile_otp(phone_display, mobile_otp)

        db.execute(
            "UPDATE otp_verifications SET delivery_mode = ? WHERE user_id = ? AND channel = 'email' AND is_used = 0",
            (email_delivery["mode"], new_user_id),
        )
        db.execute(
            "UPDATE otp_verifications SET delivery_mode = ? WHERE user_id = ? AND channel = 'mobile' AND is_used = 0",
            (mobile_delivery["mode"], new_user_id),
        )
        db.commit()

        session["pending_verification_user_id"] = new_user_id
        session["pending_dev_otps"] = {
            "email_mode": email_delivery["mode"],
            "email_msg": email_delivery["message"],
            "email_dev_otp": email_delivery.get("dev_otp"),
            "mobile_mode": mobile_delivery["mode"],
            "mobile_msg": mobile_delivery["message"],
            "mobile_dev_otp": mobile_delivery.get("dev_otp"),
        }
        flash(
            "Registration details validated! Please complete Email and Mobile OTP verification within 5 minutes to activate your account.",
            "info",
        )
        return redirect(url_for("verify_account"))

    q_init = create_session_captcha(session) if captcha_cfg["mode"] == "builtin_challenge" else ""
    return render_template(
        "register.html",
        form_data={},
        captcha_config=captcha_cfg,
        captcha_question=q_init,
    )


@app.route("/verify-account", methods=["GET", "POST"])
def verify_account():
    pending_id = session.get("pending_verification_user_id")
    if not pending_id:
        flash("No pending registration verification found. Please register or log in.", "warning")
        return redirect(url_for("login"))

    db = get_db()
    u_row = db.execute("SELECT * FROM users WHERE id = ?", (pending_id,)).fetchone()
    if u_row is None:
        session.pop("pending_verification_user_id", None)
        session.pop("pending_dev_otps", None)
        return redirect(url_for("register"))

    remote_ip = (request.remote_addr or "127.0.0.1").split(",")[0].strip()

    if request.method == "POST":
        email_code = request.form.get("email_otp", "").strip()
        mobile_code = request.form.get("mobile_otp", "").strip()
        errors: list[str] = []

        if not bool(u_row["email_verified"]):
            ok_e, msg_e = verify_otp_challenge(db, user_id=u_row["id"], channel="email", submitted_otp=email_code)
            if ok_e:
                db.execute("UPDATE users SET email_verified = 1 WHERE id = ?", (u_row["id"],))
                log_security_event(
                    db,
                    user_id=u_row["id"],
                    email=u_row["email"],
                    ip_address=remote_ip,
                    event_type="email_verified",
                    status="success",
                    details="Email OTP verified.",
                )
            else:
                errors.append(msg_e)

        if not bool(u_row["mobile_verified"]):
            ok_m, msg_m = verify_otp_challenge(db, user_id=u_row["id"], channel="mobile", submitted_otp=mobile_code)
            if ok_m:
                # Re-check duplicate verified mobile number atomically right at verification
                dup_mob = db.execute(
                    "SELECT id FROM users WHERE phone_canonical = ? AND mobile_verified = 1 AND id != ?",
                    (u_row["phone_canonical"], u_row["id"]),
                ).fetchone()
                if dup_mob:
                    errors.append("This mobile number was already verified on another account.")
                else:
                    db.execute("UPDATE users SET mobile_verified = 1 WHERE id = ?", (u_row["id"],))
                    log_security_event(
                        db,
                        user_id=u_row["id"],
                        email=u_row["email"],
                        ip_address=remote_ip,
                        event_type="mobile_verified",
                        status="success",
                        details="Mobile OTP verified.",
                    )
            else:
                errors.append(msg_m)

        refreshed = db.execute("SELECT * FROM users WHERE id = ?", (u_row["id"],)).fetchone()
        if bool(refreshed["email_verified"]) and bool(refreshed["mobile_verified"]) and not errors:
            db.execute(
                "UPDATE users SET is_active = 1, account_status = 'Active' WHERE id = ?",
                (u_row["id"],),
            )
            recalculate_user_trust(db, u_row["id"])
            log_security_event(
                db,
                user_id=u_row["id"],
                email=u_row["email"],
                ip_address=remote_ip,
                event_type="account_activated",
                status="active",
                details="Email and mobile OTP verification completed; account activated.",
            )
            db.commit()
            session.pop("pending_verification_user_id", None)
            session.pop("pending_dev_otps", None)
            flash("Account verified and activated! You may now sign in securely.", "success")
            return redirect(url_for("login"))

        db.commit()
        for err in errors:
            flash(err, "danger")
        u_row = refreshed
        dev_info = session.get("pending_dev_otps", {})
        return (
            render_template(
                "verify_account.html",
                account={
                    "email_masked": mask_email(u_row["email"]),
                    "phone_masked": mask_phone(u_row["phone"]),
                    "email_verified": bool(u_row["email_verified"]),
                    "mobile_verified": bool(u_row["mobile_verified"]),
                },
                dev_info=dev_info,
            ),
            400,
        )

    dev_info = session.get("pending_dev_otps", {})
    return render_template(
        "verify_account.html",
        account={
            "email_masked": mask_email(u_row["email"]),
            "phone_masked": mask_phone(u_row["phone"]),
            "email_verified": bool(u_row["email_verified"]),
            "mobile_verified": bool(u_row["mobile_verified"]),
        },
        dev_info=dev_info,
    )


@app.route("/api/auth/resend-otp", methods=["POST"])
def api_resend_otp():
    pending_id = session.get("pending_verification_user_id")
    if not pending_id:
        return jsonify({"error": "No active verification session."}), 400

    payload = request.get_json(silent=True) or {}
    channel = str(payload.get("channel", "")).strip().lower()
    if channel not in ("email", "mobile"):
        return jsonify({"error": "Channel must be 'email' or 'mobile'."}), 400

    db = get_db()
    u_row = db.execute("SELECT * FROM users WHERE id = ?", (pending_id,)).fetchone()
    if u_row is None:
        return jsonify({"error": "Account not found."}), 404

    try:
        target = mask_email(u_row["email"]) if channel == "email" else mask_phone(u_row["phone"])
        new_otp, resend_num = issue_otp_challenge(
            db,
            user_id=u_row["id"],
            channel=channel,
            target_masked=target,
            expiry_seconds=OTP_EXPIRY_SECONDS,
            increment_resend=True,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 429

    if channel == "email":
        delivery = deliver_email_otp(u_row["email"], new_otp, "Email Verification")
    else:
        delivery = deliver_mobile_otp(u_row["phone"], new_otp)

    db.execute(
        "UPDATE otp_verifications SET delivery_mode = ? WHERE user_id = ? AND channel = ? AND is_used = 0",
        (delivery["mode"], u_row["id"], channel),
    )
    db.commit()

    dev_otps = dict(session.get("pending_dev_otps", {}))
    if channel == "email":
        dev_otps["email_mode"] = delivery["mode"]
        dev_otps["email_msg"] = delivery["message"]
        dev_otps["email_dev_otp"] = delivery.get("dev_otp")
    else:
        dev_otps["mobile_mode"] = delivery["mode"]
        dev_otps["mobile_msg"] = delivery["message"]
        dev_otps["mobile_dev_otp"] = delivery.get("dev_otp")
    session["pending_dev_otps"] = dev_otps

    resp_payload: dict[str, Any] = {
        "message": f"{delivery['message']} (Resend {resend_num}/3)",
        "mode": delivery["mode"],
        "resend_count": resend_num,
    }
    if delivery.get("dev_otp"):
        resp_payload["dev_otp"] = delivery["dev_otp"]
    return jsonify(resp_payload)


@app.route("/login", methods=["GET", "POST"])
def login():
    user = current_user()
    if user is not None:
        return redirect(url_for("admin_dashboard" if user["role"] == "admin" else "dashboard"))

    mode = request.args.get("mode", "citizen")
    if mode not in ("citizen", "admin"):
        mode = "citizen"

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        selected_mode = request.form.get("login_mode", "citizen")
        remote_ip = (request.remote_addr or "127.0.0.1").split(",")[0].strip()

        if not email or not password:
            flash("Please enter both email and password.", "danger")
            return render_template("login.html", mode=selected_mode, email=email), 400

        db = get_db()
        cutoff = utc_str(utc_now() - timedelta(seconds=LOGIN_FAIL_WINDOW_SECONDS))
        fail_count = int(
            db.execute(
                """
                SELECT COUNT(*) FROM account_security_logs
                WHERE event_type = 'login_failed' AND (email = ? OR ip_address = ?) AND created_at >= ?
                """,
                (email, remote_ip, cutoff),
            ).fetchone()[0]
        )
        if fail_count >= LOGIN_FAIL_LIMIT_MAX:
            log_suspicious_activity(
                db,
                user_id=None,
                email=email,
                phone_canonical="",
                ip_address=remote_ip,
                reason_code="login_brute_force_limit",
                severity="high",
                details=f"Temporary login cooldown after {fail_count} failed attempts within 15 minutes.",
            )
            db.commit()
            flash("Too many failed login attempts. Please wait 15 minutes or reset your password.", "danger")
            return render_template("login.html", mode=selected_mode, email=email), 429

        row = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if row is None or not check_password_hash(row["password_hash"], password):
            log_security_event(
                db,
                user_id=row["id"] if row else None,
                email=email,
                ip_address=remote_ip,
                event_type="login_failed",
                status="failed",
                details="Invalid email or password supplied.",
            )
            db.commit()
            flash("Invalid email or password.", "danger")
            return render_template("login.html", mode=selected_mode, email=email), 401

        if selected_mode == "admin" and row["role"] != "admin":
            flash(
                "This account is a Citizen account. Please switch to Citizen Login or use an Administrator account.",
                "warning",
            )
            return render_template("login.html", mode="admin", email=email), 403

        acct_status = row["account_status"] or "Active"
        is_verified = bool(row["email_verified"]) and (bool(row["mobile_verified"]) or row["role"] == "admin")
        if acct_status == "Pending Verification" or not is_verified:
            session["pending_verification_user_id"] = row["id"]
            flash(
                "Your account is not yet verified/activated. Please complete OTP verification before logging in.",
                "warning",
            )
            return render_template("login.html", mode=selected_mode, email=email, needs_verification=True), 403

        if acct_status == "Suspended" or int(row["is_active"] or 0) != 1:
            reason_txt = row["suspension_reason"] or "Account temporarily suspended pending administrator review."
            flash(f"Account access restricted: {reason_txt}", "danger")
            return render_template("login.html", mode=selected_mode, email=email), 403

        log_security_event(
            db,
            user_id=row["id"],
            email=email,
            ip_address=remote_ip,
            event_type="login_success",
            status="success",
            details=f"Authenticated in {row['role']} role.",
        )
        recalculate_user_trust(db, row["id"])
        db.commit()

        session["user_id"] = row["id"]
        session["role"] = row["role"]
        flash(f"Welcome back, {row['full_name']}!", "success")

        next_url = request.args.get("next", "")
        if next_url and next_url.startswith("/") and not next_url.startswith("//"):
            return redirect(next_url)

        if row["role"] == "admin":
            return redirect(url_for("admin_dashboard"))
        return redirect(url_for("dashboard"))

    return render_template("login.html", mode=mode, email="")


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    captcha_cfg = get_captcha_config()
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        remote_ip = (request.remote_addr or "127.0.0.1").split(",")[0].strip()

        cap_ok, cap_err = verify_captcha_submission(request.form, session, remote_ip=remote_ip)
        if not cap_ok:
            flash(cap_err, "danger")
            q_new = create_session_captcha(session) if captcha_cfg["mode"] == "builtin_challenge" else ""
            return render_template(
                "forgot_password.html",
                email=email,
                captcha_config=captcha_cfg,
                captcha_question=q_new,
            ), 400

        db = get_db()
        row = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if row is not None:
            reset_otp, _ = issue_otp_challenge(
                db,
                user_id=row["id"],
                channel="password_reset",
                target_masked=mask_email(email),
                expiry_seconds=RESET_EXPIRY_SECONDS,
            )
            delivery = deliver_email_otp(email, reset_otp, "Password Reset")
            db.execute(
                "UPDATE otp_verifications SET delivery_mode = ? WHERE user_id = ? AND channel = 'password_reset' AND is_used = 0",
                (delivery["mode"], row["id"]),
            )
            log_security_event(
                db,
                user_id=row["id"],
                email=email,
                ip_address=remote_ip,
                event_type="password_reset_requested",
                status="pending",
                details=f"Reset code issued via {delivery['mode']}.",
            )
            db.commit()
            session["reset_email"] = email
            session["reset_dev_info"] = {
                "mode": delivery["mode"],
                "message": delivery["message"],
                "dev_otp": delivery.get("dev_otp"),
            }
        else:
            session["reset_email"] = email
            session["reset_dev_info"] = {
                "mode": "privacy_notice",
                "message": "If an account exists for that email, a reset code has been processed.",
                "dev_otp": None,
            }
        flash("Password reset instructions processed. Enter the 6-digit reset code below.", "info")
        return redirect(url_for("reset_password"))

    q_init = create_session_captcha(session) if captcha_cfg["mode"] == "builtin_challenge" else ""
    return render_template(
        "forgot_password.html",
        email="",
        captcha_config=captcha_cfg,
        captcha_question=q_init,
    )


@app.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    email_prefill = session.get("reset_email", "")
    dev_info = session.get("reset_dev_info", {})

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        reset_otp = request.form.get("reset_otp", "").strip()
        new_pw = request.form.get("new_password", "")
        confirm_pw = request.form.get("confirm_password", "")
        remote_ip = (request.remote_addr or "127.0.0.1").split(",")[0].strip()

        errors: list[str] = []
        if len(new_pw) < 8:
            errors.append("New password must be at least 8 characters long.")
        if new_pw != confirm_pw:
            errors.append("Passwords do not match.")

        db = get_db()
        row = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if row is None:
            errors.append("Invalid email address or reset code.")
        elif not errors:
            ok_r, msg_r = verify_otp_challenge(
                db, user_id=row["id"], channel="password_reset", submitted_otp=reset_otp
            )
            if not ok_r:
                errors.append(msg_r)

        if errors:
            db.commit()
            for err in errors:
                flash(err, "danger")
            return render_template("reset_password.html", email=email, dev_info=dev_info), 400

        db.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (generate_password_hash(new_pw), row["id"]),
        )
        log_security_event(
            db,
            user_id=row["id"],
            email=email,
            ip_address=remote_ip,
            event_type="password_reset_completed",
            status="success",
            details="Password updated using verified reset OTP.",
        )
        db.commit()
        session.pop("reset_email", None)
        session.pop("reset_dev_info", None)
        flash("Password updated securely! Please sign in with your new password.", "success")
        return redirect(url_for("login"))

    return render_template("reset_password.html", email=email_prefill, dev_info=dev_info)


@app.route("/logout", methods=["GET", "POST"])
def logout():
    session.clear()
    flash("You have been logged out securely.", "info")
    return redirect(url_for("index"))


@app.route("/dashboard")
@login_required
def dashboard():
    user = current_user()
    assert user is not None
    db = get_db()

    all_rows = db.execute(
        """
        SELECT * FROM complaints
        WHERE user_id = ?
        ORDER BY datetime(created_at) DESC, id DESC
        """,
        (user["id"],),
    ).fetchall()
    all_complaints = [serialize_complaint(r) for r in all_rows]

    total = len(all_complaints)
    pending = sum(
        1 for c in all_complaints if c["status"] in ("Submitted", "Under Review", "Assigned", "Reopened")
    )
    in_progress = sum(1 for c in all_complaints if c["status"] == "In Progress")
    resolved = sum(1 for c in all_complaints if c["status"] == "Resolved")

    cat_filter = request.args.get("category", "").strip()
    status_filter = request.args.get("status", "").strip()
    complaints = [
        c
        for c in all_complaints
        if (not cat_filter or c["category"] == cat_filter)
        and (not status_filter or c["status"] == status_filter)
    ]

    notif_rows = db.execute(
        """
        SELECT id, complaint_id, complaint_code, event_type, title, message, is_read, created_at
        FROM notifications
        WHERE user_id = ?
        ORDER BY datetime(created_at) DESC, id DESC
        LIMIT 20
        """,
        (user["id"],),
    ).fetchall()
    notifications = []
    for nr in notif_rows:
        nd = dict(nr)
        nd["is_read"] = bool(nd["is_read"])
        notifications.append(nd)
    unread_notification_count = sum(1 for n in notifications if not n["is_read"])

    demo_rows = db.execute(
        """
        SELECT * FROM complaints
        WHERE is_demo = 1
        ORDER BY datetime(created_at) DESC, id DESC
        LIMIT 4
        """
    ).fetchall()
    demo_showcase = [serialize_complaint(r) for r in demo_rows]

    return render_template(
        "dashboard.html",
        complaints=complaints,
        demo_showcase=demo_showcase,
        notifications=notifications,
        unread_notification_count=unread_notification_count,
        filters={"category": cat_filter, "status": status_filter},
        stats={
            "total": total,
            "pending": pending,
            "in_progress": in_progress,
            "resolved": resolved,
        },
    )


@app.route("/submit", methods=["GET", "POST"])
@login_required
def submit_complaint():
    user = current_user()
    assert user is not None

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        original_description = request.form.get("description", "").strip()
        corrected_input = request.form.get("corrected_description", "").strip()
        location = request.form.get("location", "").strip()
        lat_raw = request.form.get("latitude", "").strip()
        lng_raw = request.form.get("longitude", "").strip()
        selected_category = request.form.get("category", "Auto-Detect").strip()
        user_confirmed = request.form.get("user_confirmed", "").lower() in ("true", "1", "yes", "on")
        image_file = request.files.get("image")

        errors: list[str] = []
        if len(title) < 5 or len(title) > 150:
            errors.append("Complaint title must be between 5 and 150 characters.")
        if len(original_description) < 8 or len(original_description) > 2000:
            errors.append("Problem description must be between 8 and 2000 characters.")
        if selected_category not in CATEGORIES and selected_category != "Auto-Detect":
            errors.append("Please select a valid problem category.")
        parsed_lat, parsed_lng, coord_err = parse_valid_coordinates(lat_raw, lng_raw)
        if coord_err:
            errors.append(coord_err)

        # Validate image (save only after confirmation & validation pass)
        image_bytes = None
        image_mime = None
        if image_file and image_file.filename:
            _, image_bytes, image_mime, img_err = process_and_validate_image(
                image_file, save_to_disk=False
            )
            if img_err:
                errors.append(img_err)

        if errors:
            for err in errors:
                flash(err, "danger")
            return (
                render_template(
                    "submit_complaint.html",
                    form_data={
                        "title": title,
                        "description": original_description,
                        "corrected_description": corrected_input,
                        "location": location,
                        "latitude": lat_raw,
                        "longitude": lng_raw,
                        "category": selected_category,
                    },
                    review_analysis=None,
                ),
                400,
            )

        # Analyze using user's edited corrected text if provided, else original text
        text_for_analysis = corrected_input if len(corrected_input) >= 8 else original_description
        analysis = analyze_complaint_with_ai(
            title=title,
            description=text_for_analysis,
            selected_category=selected_category,
            location=location,
            image_bytes=image_bytes,
            image_mime=image_mime,
        )

        # Preserve the true raw original description & spelling corrections from initial text
        if text_for_analysis != original_description:
            orig_analysis = analyze_complaint_with_ai(
                title=title,
                description=original_description,
                selected_category=selected_category,
                location=location,
            )
            analysis["original_description"] = original_description
            analysis["corrected_description"] = text_for_analysis
            analysis["spelling_corrections"] = orig_analysis.get("spelling_corrections", [])
            analysis["detected_language"] = orig_analysis.get("detected_language", analysis["detected_language"])

        effective_location = location or analysis.get("extracted_location", "").strip()
        if len(effective_location) < 3 or len(effective_location) > 200:
            flash("Please provide a valid Location / Landmark (3 to 200 characters).", "danger")
            return (
                render_template(
                    "submit_complaint.html",
                    form_data={
                        "title": title,
                        "description": original_description,
                        "corrected_description": analysis["corrected_description"],
                        "location": effective_location,
                        "latitude": lat_raw,
                        "longitude": lng_raw,
                        "category": selected_category,
                    },
                    review_analysis=analysis,
                ),
                400,
            )

        # Enforce user confirmation before final complaint submission
        if not user_confirmed:
            flash(
                "Please review the side-by-side description, edit if needed, and confirm before final submission.",
                "warning",
            )
            return (
                render_template(
                    "submit_complaint.html",
                    form_data={
                        "title": title,
                        "description": original_description,
                        "corrected_description": analysis["corrected_description"],
                        "location": effective_location,
                        "latitude": lat_raw,
                        "longitude": lng_raw,
                        "category": selected_category,
                    },
                    review_analysis=analysis,
                ),
                400,
            )

        # Persist image safely now that validation & confirmation succeeded
        saved_filename = None
        if image_file and image_file.filename:
            image_file.stream.seek(0)
            saved_filename, _, _, _ = process_and_validate_image(
                image_file, save_to_disk=True
            )

        # Never claim an uncertain classification is confirmed
        is_uncertain = analysis["is_ambiguous"] or analysis["detected_category"] == "Uncertain"
        if selected_category == "Auto-Detect":
            if is_uncertain:
                final_category = "Other"
                ai_category_stored = "Uncertain"
                recommended_dept = "Pending Clarification (Needs User Input)"
                assigned_dept = DEPARTMENT_MAP["Other"]
                classification_status = "Uncertain — Submitted for Manual Triage"
                final_steps = []
            else:
                final_category = analysis["detected_category"]
                ai_category_stored = analysis["detected_category"]
                recommended_dept = DEPARTMENT_MAP[final_category]
                assigned_dept = recommended_dept
                classification_status = (
                    "Medium Confidence — User Confirmed"
                    if analysis["confidence_level"] == "Medium"
                    else "Confirmed by User"
                )
                final_steps = analysis["next_steps"]
        else:
            canonical_sel = normalize_category_name(selected_category) or "Other"
            final_category = canonical_sel
            ai_category_stored = analysis["detected_category"]
            recommended_dept = (
                "Pending Clarification (Needs User Input)"
                if is_uncertain
                else DEPARTMENT_MAP.get(ai_category_stored, DEPARTMENT_MAP[final_category])
            )
            assigned_dept = DEPARTMENT_MAP[final_category]
            classification_status = (
                "Uncertain AI — User Selected Category" if is_uncertain else "Confirmed by User"
            )
            final_steps = COMPLAINT_TAXONOMY[final_category]["recommended_actions"]

        # Final validation gate on confirmed category/department/solution
        if final_steps:
            ok_val, _val_msg = validate_complaint_result(final_category, assigned_dept, final_steps)
            if not ok_val:
                assigned_dept = DEPARTMENT_MAP[final_category]
                final_steps = list(COMPLAINT_TAXONOMY[final_category]["recommended_actions"])

        final_corrected_desc = analysis["corrected_description"] or original_description

        db = get_db()
        complaint_code = generate_complaint_code(db)
        now = utc_now_str()

        # Smart Duplicate Complaint Detection (against open main complaints of same category & location)
        dup_match = None
        if not is_uncertain:
            dup_match = find_duplicate_complaint(
                category=final_category,
                location=effective_location,
                title=title,
                corrected_description=final_corrected_desc,
                original_description=original_description,
                candidates=fetch_open_main_candidates(db),
            )

        parent_id = dup_match["main_complaint_id"] if dup_match else None
        is_dup_flag = 1 if dup_match else 0
        dup_sim = dup_match["similarity_score"] if dup_match else None
        dup_reason = dup_match["reason"] if dup_match else ""
        base_sev = analysis["severity"]
        prio_info = determine_complaint_priority(
            category=final_category,
            severity=base_sev,
            description=final_corrected_desc,
            title=title,
            has_image=bool(saved_filename),
            vision_used=bool(analysis.get("vision_used")),
            report_count=1,
        )
        computed_prio = prio_info["priority"]
        computed_prio_reason = prio_info["priority_reason"]

        prior_rejected_count = int(
            db.execute(
                "SELECT COUNT(*) FROM complaints WHERE user_id = ? AND verification_status = 'Rejected'",
                (user["id"],),
            ).fetchone()[0]
        )
        same_user_dup_count = 0
        if parent_id is not None:
            same_user_dup_count = int(
                db.execute(
                    "SELECT COUNT(*) FROM complaints WHERE user_id = ? AND (id = ? OR parent_complaint_id = ?)",
                    (user["id"], parent_id, parent_id),
                ).fetchone()[0]
            )
        ver_result = run_ai_verification(
            category=final_category,
            selected_category=selected_category,
            detected_category=analysis["detected_category"],
            title=title,
            description=final_corrected_desc,
            location=effective_location,
            latitude=parsed_lat,
            longitude=parsed_lng,
            image_bytes=image_bytes,
            image_mime=image_mime,
            is_duplicate=bool(dup_match),
            duplicate_reason=dup_reason,
            same_user_duplicate_count=same_user_dup_count,
            prior_rejected_count=prior_rejected_count,
            is_ambiguous=is_uncertain,
        )

        cursor = db.execute(
            """
            INSERT INTO complaints (
                complaint_code, user_id, title, description, category, location,
                image_filename, status, severity, recommended_department, assigned_department,
                ai_category, ai_reasoning, ai_next_steps, analysis_source, resolution_notes,
                original_description, corrected_description, detected_language,
                extracted_intent, extracted_location, spelling_corrections,
                ai_confidence, confidence_level, classification_status,
                parent_complaint_id, is_duplicate, duplicate_similarity, duplicate_reason,
                report_count, base_severity, latitude, longitude,
                priority, priority_reason,
                verification_status, verification_warnings, verification_note,
                is_demo, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'Submitted', ?, ?, ?, ?, ?, ?, ?, '', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                complaint_code,
                user["id"],
                title,
                final_corrected_desc,
                final_category,
                effective_location,
                saved_filename,
                base_sev,
                recommended_dept,
                assigned_dept,
                ai_category_stored,
                analysis["reasoning"],
                json.dumps(final_steps),
                analysis["analysis_source"],
                original_description,
                final_corrected_desc,
                analysis["detected_language"],
                analysis["extracted_intent"],
                analysis.get("extracted_location", ""),
                json.dumps(analysis.get("spelling_corrections", [])),
                analysis["confidence_score"],
                analysis["confidence_level"],
                classification_status,
                parent_id,
                is_dup_flag,
                dup_sim,
                dup_reason,
                base_sev,
                parsed_lat,
                parsed_lng,
                computed_prio,
                computed_prio_reason,
                ver_result["verification_status"],
                json.dumps(ver_result["verification_warnings"]),
                ver_result["summary"],
                now,
                now,
            ),
        )
        complaint_id = cursor.lastrowid
        log_verification_audit(
            db,
            complaint_id=complaint_id,
            complaint_code=complaint_code,
            action="ai_initial_screening",
            previous_status="",
            new_status=ver_result["verification_status"],
            actor_name="FIXFLOW AI Verification Engine",
            actor_role="system",
            reason=ver_result["summary"],
            created_at=now,
        )
        if prior_rejected_count >= 2:
            db.execute(
                """
                INSERT INTO admin_alerts (complaint_id, complaint_code, priority, alert_type, title, message, created_at)
                VALUES (?, ?, 'High', 'repeat_false_flag', ?, ?, ?)
                """,
                (
                    complaint_id,
                    complaint_code,
                    f"Repeat false-submission history ({complaint_code})",
                    f"Account has {prior_rejected_count} previously rejected complaints; flagged for human verification (not auto-banned).",
                    now,
                ),
            )
        if computed_prio == "Critical" and not dup_match:
            create_admin_alert_if_critical(
                db,
                complaint_id=complaint_id,
                complaint_code=complaint_code,
                priority=computed_prio,
                title=title,
                reason=computed_prio_reason,
                created_at=now,
            )
        conf_txt = (
            f"{analysis['confidence_percent']}% confidence"
            if analysis["confidence_percent"] is not None
            else "Uncertain confidence"
        )
        child_note = (
            f"Complaint submitted ({analysis['analysis_label']}, {analysis['detected_language']}, {conf_txt}, status: {classification_status})."
        )
        create_citizen_notification(
            db,
            user_id=user["id"],
            complaint_id=complaint_id,
            complaint_code=complaint_code,
            event_type="submitted",
            title=f"Complaint Submitted: {complaint_code}",
            message=f"Your complaint '{title}' ({final_category}) has been recorded with Priority {computed_prio} and routed for {assigned_dept}.",
            created_at=now,
        )

        if dup_match:
            child_note += f" Linked as duplicate of main complaint {dup_match['main_complaint_code']} ({dup_match['similarity_percent']}% similarity)."

        db.execute(
            """
            INSERT INTO complaint_history (
                complaint_id, status, department, note, updated_by_name, updated_by_role, created_at
            )
            VALUES (?, 'Submitted', ?, ?, ?, ?, ?)
            """,
            (
                complaint_id,
                assigned_dept,
                child_note,
                user["full_name"],
                user["role"],
                now,
            ),
        )

        create_citizen_notification(
            db,
            user_id=user["id"],
            complaint_id=complaint_id,
            complaint_code=complaint_code,
            event_type="submitted",
            title=f"Complaint Submitted: {complaint_code}",
            message=f"Your complaint '{title}' ({final_category}) has been recorded with Priority {computed_prio} and routed for {assigned_dept}.",
            created_at=now,
        )

        if dup_match:
            main_row = db.execute(
                "SELECT status, assigned_department FROM complaints WHERE id = ?",
                (dup_match["main_complaint_id"],),
            ).fetchone()
            if main_row:
                db.execute(
                    """
                    INSERT INTO complaint_history (
                        complaint_id, status, department, note, updated_by_name, updated_by_role, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        dup_match["main_complaint_id"],
                        main_row["status"],
                        main_row["assigned_department"],
                        f"Duplicate citizen report {complaint_code} linked ({dup_match['similarity_percent']}% similarity).",
                        user["full_name"],
                        user["role"],
                        now,
                    ),
                )
            recalc = recalculate_main_complaint(
                db,
                dup_match["main_complaint_id"],
                actor_name="FIXFLOW AI Duplicate Engine",
                actor_role="system",
                note_prefix="",
            )
            db.commit()
            boost_msg = (
                f" Main complaint {dup_match['main_complaint_code']} now has {recalc['report_count']} reports (Priority: {recalc['new_severity']})."
                if recalc
                else ""
            )
            flash(
                f"Complaint {complaint_code} submitted and linked to existing main complaint {dup_match['main_complaint_code']}.{boost_msg}",
                "info",
            )
        else:
            db.commit()
            flash(
                f"Complaint {complaint_code} submitted successfully! Severity: {analysis['severity']}.",
                "success",
            )
        return redirect(url_for("tracking", code=complaint_code))

    return render_template("submit_complaint.html", form_data={}, review_analysis=None)


@app.route("/tracking")
def tracking():
    db = get_db()
    user = current_user()
    code = request.args.get("code", "").strip().upper()

    if user and user["role"] == "admin":
        recent_rows = db.execute(
            """
            SELECT complaint_code, title, status, severity, is_demo
            FROM complaints
            ORDER BY datetime(updated_at) DESC, id DESC
            LIMIT 6
            """
        ).fetchall()
    elif user:
        recent_rows = db.execute(
            """
            SELECT complaint_code, title, status, severity, is_demo
            FROM complaints
            WHERE is_demo = 1 OR user_id = ?
            ORDER BY is_demo ASC, datetime(updated_at) DESC, id DESC
            LIMIT 6
            """,
            (user["id"],),
        ).fetchall()
    else:
        recent_rows = db.execute(
            """
            SELECT complaint_code, title, status, severity, is_demo
            FROM complaints
            WHERE is_demo = 1
            ORDER BY datetime(updated_at) DESC, id DESC
            LIMIT 6
            """
        ).fetchall()
    quick_codes = [dict(r) for r in recent_rows]

    complaint = None
    not_found = False
    access_denied = False
    if code:
        row = db.execute(
            "SELECT * FROM complaints WHERE UPPER(complaint_code) = ?", (code,)
        ).fetchone()
        if row:
            if can_user_view_complaint(db, row, user):
                complaint = serialize_complaint(row, include_history=True)
            else:
                access_denied = True
                flash("Access denied: citizens may only view their own complaint records.", "danger")
        else:
            not_found = True

    status_code = 403 if access_denied else 200
    return (
        render_template(
            "tracking.html",
            code=code,
            complaint=complaint,
            not_found=not_found,
            access_denied=access_denied,
            quick_codes=quick_codes,
        ),
        status_code,
    )


@app.route("/admin")
@admin_required
def admin_dashboard():
    db = get_db()
    cat_filter = request.args.get("category", "").strip()
    sev_filter = (request.args.get("priority") or request.args.get("severity") or "").strip()
    status_filter = request.args.get("status", "").strip()
    dept_filter = request.args.get("department", "").strip()
    ver_filter = request.args.get("verification", "").strip()
    search_q = request.args.get("q", "").strip()

    query = """
        SELECT c.*, u.full_name AS reporter_name
        FROM complaints c
        JOIN users u ON c.user_id = u.id
        WHERE 1=1
    """
    params: list[Any] = []
    if cat_filter and cat_filter in CATEGORIES:
        query += " AND c.category = ?"
        params.append(cat_filter)
    if sev_filter and sev_filter in PRIORITY_LEVELS:
        query += " AND COALESCE(NULLIF(c.priority, ''), c.severity) = ?"
        params.append(sev_filter)
    if status_filter and status_filter in STATUSES:
        query += " AND c.status = ?"
        params.append(status_filter)
    if dept_filter and dept_filter in DEPARTMENTS:
        query += " AND c.assigned_department = ?"
        params.append(dept_filter)
    if ver_filter and ver_filter in VERIFICATION_STATUSES:
        query += " AND COALESCE(NULLIF(c.verification_status, ''), 'Unverified') = ?"
        params.append(ver_filter)
    if search_q:
        like_val = f"%{search_q}%"
        query += " AND (c.complaint_code LIKE ? OR c.title LIKE ? OR c.location LIKE ? OR u.full_name LIKE ?)"
        params.extend([like_val, like_val, like_val, like_val])

    query += """
        ORDER BY
            CASE WHEN c.status = 'Resolved' THEN 1 ELSE 0 END ASC,
            CASE COALESCE(NULLIF(c.priority, ''), c.severity)
                WHEN 'Critical' THEN 1
                WHEN 'High' THEN 2
                WHEN 'Medium' THEN 3
                ELSE 4
            END ASC,
            datetime(c.created_at) DESC,
            c.id DESC
    """
    rows = db.execute(query, params).fetchall()
    complaints = attach_admin_verification_details(
        db, [serialize_complaint(r, include_history=True) for r in rows]
    )

    ver_queue_rows = db.execute(
        """
        SELECT c.*, u.full_name AS reporter_name
        FROM complaints c
        JOIN users u ON c.user_id = u.id
        ORDER BY
            CASE WHEN c.appeal_status = 'Pending' THEN 0 ELSE 1 END ASC,
            CASE COALESCE(NULLIF(c.verification_status, ''), 'Unverified')
                WHEN 'Verification Required' THEN 1
                WHEN 'Under Investigation' THEN 2
                WHEN 'Unverified' THEN 3
                WHEN 'Rejected' THEN 4
                ELSE 5
            END ASC,
            datetime(c.updated_at) DESC,
            c.id DESC
        """
    ).fetchall()
    verification_queue = attach_admin_verification_details(
        db, [serialize_complaint(r, include_history=True) for r in ver_queue_rows]
    )
    verification_counts = {st: 0 for st in VERIFICATION_STATUSES}
    for vc in verification_queue:
        verification_counts[vc["verification_status"]] = verification_counts.get(vc["verification_status"], 0) + 1
    verification_counts["appeals_pending"] = sum(
        1 for vc in verification_queue if vc.get("appeal_status") == "Pending"
    )
    verification_counts["repeat_false_flagged"] = sum(
        1 for vc in verification_queue if vc.get("repeat_false_flagged")
    )

    ver_audit_rows = db.execute(
        """
        SELECT id, complaint_id, complaint_code, action, previous_status, new_status,
               actor_name, actor_role, reason, created_at
        FROM verification_audit_log
        ORDER BY datetime(created_at) DESC, id DESC
        LIMIT 40
        """
    ).fetchall()
    verification_audit_log = [dict(ar) for ar in ver_audit_rows]

    recent_rows = db.execute(
        """
        SELECT c.*, u.full_name AS reporter_name
        FROM complaints c
        JOIN users u ON c.user_id = u.id
        ORDER BY datetime(c.created_at) DESC, c.id DESC
        LIMIT 5
        """
    ).fetchall()
    recent_submissions = [serialize_complaint(r) for r in recent_rows]

    cluster_rows = db.execute(
        """
        SELECT c.*, u.full_name AS reporter_name
        FROM complaints c
        JOIN users u ON c.user_id = u.id
        WHERE c.parent_complaint_id IS NULL AND c.report_count > 1
        ORDER BY c.report_count DESC, datetime(c.updated_at) DESC
        """
    ).fetchall()
    duplicate_clusters = [serialize_complaint(r, include_history=True) for r in cluster_rows]

    active_alerts = [
        dict(a)
        for a in db.execute(
            "SELECT * FROM admin_alerts WHERE is_acknowledged = 0 ORDER BY datetime(created_at) DESC, id DESC"
        ).fetchall()
    ]
    alert_history = [
        dict(a)
        for a in db.execute(
            "SELECT * FROM admin_alerts ORDER BY datetime(created_at) DESC, id DESC LIMIT 30"
        ).fetchall()
    ]

    analytics = compute_analytics(db)
    feedback_analytics = compute_feedback_analytics(db)
    activity_logs = [
        dict(lg)
        for lg in db.execute(
            """
            SELECT id, admin_name, complaint_code, action_type, previous_value, new_value, details, created_at
            FROM admin_activity_logs
            ORDER BY datetime(created_at) DESC, id DESC
            LIMIT 40
            """
        ).fetchall()
    ]

    # Admin Security & Account Trust Overview (Privacy-safe: never exposes passwords, OTPs, DOB, or raw IP)
    raw_users = db.execute(
        """
        SELECT id, full_name, email, phone, role, account_status, is_active,
               email_verified, mobile_verified, age_verified_18plus,
               trust_score, trust_level, trust_override, suspicious_flag,
               suspension_reason, created_at
        FROM users
        ORDER BY
            CASE trust_level WHEN 'Under Review' THEN 0 WHEN 'Normal' THEN 1 ELSE 2 END ASC,
            datetime(created_at) DESC,
            id DESC
        """
    ).fetchall()
    security_accounts: list[dict[str, Any]] = []
    for ur in raw_users:
        security_accounts.append(
            {
                "id": ur["id"],
                "full_name": ur["full_name"],
                "masked_email": mask_email(ur["email"]),
                "masked_phone": mask_phone(ur["phone"]),
                "role": ur["role"],
                "account_status": ur["account_status"] or "Active",
                "is_active": bool(ur["is_active"]),
                "email_verified": bool(ur["email_verified"]),
                "mobile_verified": bool(ur["mobile_verified"]),
                "age_verified_18plus": bool(ur["age_verified_18plus"]),
                "trust_score": int(ur["trust_score"] or 50),
                "trust_level": ur["trust_level"] or "Normal",
                "suspicious_flag": bool(ur["suspicious_flag"]),
                "suspension_reason": ur["suspension_reason"] or "",
                "created_at": ur["created_at"],
            }
        )

    suspicious_count = int(db.execute("SELECT COUNT(*) FROM suspicious_activity_logs").fetchone()[0])
    duplicate_reg_attempts = int(
        db.execute(
            """
            SELECT COUNT(*) FROM suspicious_activity_logs
            WHERE reason_code IN ('duplicate_email_attempt', 'duplicate_verified_mobile_attempt')
            """
        ).fetchone()[0]
    )
    security_stats = {
        "total_accounts": len(security_accounts),
        "verified_accounts": sum(1 for a in security_accounts if a["email_verified"] and a["mobile_verified"]),
        "unverified_accounts": sum(1 for a in security_accounts if not (a["email_verified"] and a["mobile_verified"])),
        "under_review_accounts": sum(1 for a in security_accounts if a["trust_level"] == "Under Review"),
        "suspended_accounts": sum(1 for a in security_accounts if a["account_status"] == "Suspended"),
        "trusted_accounts": sum(1 for a in security_accounts if a["trust_level"] == "Trusted"),
        "normal_accounts": sum(1 for a in security_accounts if a["trust_level"] == "Normal"),
        "suspicious_attempts": suspicious_count,
        "duplicate_attempts": duplicate_reg_attempts,
    }

    suspicious_rows = db.execute(
        """
        SELECT id, user_id, email, reason_code, severity, details, reviewed, created_at
        FROM suspicious_activity_logs
        ORDER BY datetime(created_at) DESC, id DESC
        LIMIT 25
        """
    ).fetchall()
    suspicious_events = [
        {
            "id": sr["id"],
            "user_id": sr["user_id"],
            "masked_email": mask_email(sr["email"]),
            "reason_code": sr["reason_code"],
            "severity": sr["severity"],
            "details": sr["details"],
            "reviewed": bool(sr["reviewed"]),
            "created_at": sr["created_at"],
        }
        for sr in suspicious_rows
    ]
    account_audit_logs = [
        dict(al)
        for al in db.execute(
            """
            SELECT a.id, a.admin_name, a.target_user_id, u.full_name AS target_name,
                   a.action_type, a.previous_state, a.new_state, a.reason, a.created_at
            FROM admin_account_audit_logs a
            LEFT JOIN users u ON a.target_user_id = u.id
            ORDER BY datetime(a.created_at) DESC, a.id DESC
            LIMIT 30
            """
        ).fetchall()
    ]

    return render_template(
        "admin.html",
        complaints=complaints,
        recent_submissions=recent_submissions,
        duplicate_clusters=duplicate_clusters,
        verification_queue=verification_queue,
        verification_audit_log=verification_audit_log,
        verification_statuses=VERIFICATION_STATUSES,
        verification_counts=verification_counts,
        active_alerts=active_alerts,
        alert_history=alert_history,
        activity_logs=activity_logs,
        security_stats=security_stats,
        security_accounts=security_accounts,
        suspicious_events=suspicious_events,
        account_audit_logs=account_audit_logs,
        analytics=analytics,
        feedback_analytics=feedback_analytics,
        filters={
            "category": cat_filter,
            "severity": sev_filter,
            "status": status_filter,
            "department": dept_filter,
            "verification": ver_filter,
            "q": search_q,
        },
    )


# ---------------------------------------------------------------------------
# API Endpoints (JSON)
# ---------------------------------------------------------------------------


@app.route("/map")
def live_map():
    return render_template("map.html")


@app.route("/api/map/complaints", methods=["GET"])
def api_map_complaints():
    """Return only complaints that have valid geographic coordinates."""
    cat_filter = request.args.get("category", "").strip()
    status_filter = request.args.get("status", "").strip()

    rows = get_db().execute(
        """
        SELECT c.*, u.full_name AS reporter_name
        FROM complaints c
        JOIN users u ON c.user_id = u.id
        WHERE c.parent_complaint_id IS NULL
          AND c.latitude IS NOT NULL
          AND c.longitude IS NOT NULL
        ORDER BY datetime(c.updated_at) DESC, c.id DESC
        """
    ).fetchall()

    markers: list[dict[str, Any]] = []
    counts = {"total": 0, "Pending": 0, "In Progress": 0, "Resolved": 0}

    for r in rows:
        if not is_valid_coordinate_pair(r["latitude"], r["longitude"]):
            continue
        group = status_group_for(r["status"])
        if cat_filter and cat_filter != "All" and r["category"] != cat_filter:
            continue
        if status_filter and status_filter != "All":
            if status_filter in ("Pending", "In Progress", "Resolved"):
                if group != status_filter:
                    continue
            elif r["status"] != status_filter:
                continue

        counts["total"] += 1
        counts[group] += 1

        markers.append(
            {
                "complaint_code": r["complaint_code"],
                "title": r["title"],
                "category": r["category"],
                "location": r["location"],
                "description": r["corrected_description"] or r["description"],
                "severity": r["severity"],
                "priority": r["priority"] or r["severity"],
                "priority_reason": r["priority_reason"] or "",
                "status": r["status"],
                "status_group": group,
                "assigned_department": r["assigned_department"],
                "report_count": int(r["report_count"] or 1),
                "latitude": float(r["latitude"]),
                "longitude": float(r["longitude"]),
                "is_demo": bool(r["is_demo"]),
                "created_at": r["created_at"],
            }
        )

    return jsonify({"complaints": markers, "counts": counts})


@app.route("/api/analyze-preview", methods=["POST"])
@login_required
def api_analyze_preview():
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    location = request.form.get("location", "").strip()
    selected_category = request.form.get("category", "Auto-Detect").strip()

    if len(description) < 6:
        return (
            jsonify(
                {
                    "error": "Please enter a complaint description (6+ characters) before running AI analysis."
                }
            ),
            400,
        )

    image_bytes = None
    image_mime = None
    image_file = request.files.get("image")
    if image_file and image_file.filename:
        _, image_bytes, image_mime, img_err = process_and_validate_image(
            image_file, save_to_disk=False
        )
        if img_err:
            return jsonify({"error": img_err}), 400

    result = analyze_complaint_with_ai(
        title=title,
        description=description,
        selected_category=selected_category,
        location=location,
        image_bytes=image_bytes,
        image_mime=image_mime,
    )

    # Check if an open main complaint matches as a potential duplicate
    effective_loc = location or result.get("extracted_location", "")
    preview_cat = (
        result["detected_category"]
        if selected_category == "Auto-Detect"
        else (normalize_category_name(selected_category) or result["detected_category"])
    )
    prio_info = determine_complaint_priority(
        category=preview_cat,
        severity=result["severity"],
        description=result.get("corrected_description") or description,
        title=title,
        has_image=bool(image_bytes),
        vision_used=bool(result.get("vision_used")),
        report_count=1,
    )
    result["priority"] = prio_info["priority"]
    result["priority_reason"] = prio_info["priority_reason"]
    result["requires_alert"] = prio_info["requires_alert"]
    if preview_cat != "Uncertain" and effective_loc:
        result["potential_duplicate"] = find_duplicate_complaint(
            category=preview_cat,
            location=effective_loc,
            title=title,
            corrected_description=result.get("corrected_description", ""),
            original_description=description,
            candidates=fetch_open_main_candidates(get_db()),
        )
    else:
        result["potential_duplicate"] = None

    return jsonify({"analysis": result})


@app.route("/api/analytics", methods=["GET"])
@admin_required
def api_analytics():
    return jsonify(compute_analytics(get_db()))


@app.route("/api/complaints/<complaint_code>", methods=["GET"])
def api_get_complaint(complaint_code: str):
    db = get_db()
    user = current_user()
    row = db.execute(
        "SELECT * FROM complaints WHERE UPPER(complaint_code) = ?",
        (complaint_code.strip().upper(),),
    ).fetchone()
    if row is None:
        return jsonify({"error": "Complaint not found."}), 404
    if not can_user_view_complaint(db, row, user):
        if user is None:
            return jsonify({"error": "Authentication required to view this complaint."}), 401
        return jsonify({"error": "Forbidden: citizens may only access their own complaint records."}), 403
    data = serialize_complaint(row, include_history=True)
    # Remove internal user_id from public API response
    data.pop("user_id", None)
    return jsonify({"complaint": data})


@app.route("/api/admin/complaints/<complaint_code>/update", methods=["POST"])
@admin_required
def api_admin_update_complaint(complaint_code: str):
    admin = current_user()
    assert admin is not None

    completion_file = None
    if request.content_type and "multipart/form-data" in request.content_type:
        new_status = str(request.form.get("status", "")).strip()
        new_dept = str(request.form.get("assigned_department", "")).strip()
        new_priority = str(request.form.get("priority", "")).strip()
        custom_prio_reason = str(request.form.get("priority_reason", "")).strip()
        resolution_notes = str(request.form.get("resolution_notes", "")).strip()
        history_note = str(request.form.get("history_note", "")).strip()
        completion_file = request.files.get("completion_image")
    else:
        payload = request.get_json(silent=True) or {}
        new_status = str(payload.get("status", "")).strip()
        new_dept = str(payload.get("assigned_department", "")).strip()
        new_priority = str(payload.get("priority", "")).strip()
        custom_prio_reason = str(payload.get("priority_reason", "")).strip()
        resolution_notes = str(payload.get("resolution_notes", "")).strip()
        history_note = str(payload.get("history_note", "")).strip()

    if new_status not in STATUSES:
        return jsonify({"error": "Invalid complaint status selected."}), 400
    if new_dept not in DEPARTMENTS:
        return jsonify({"error": "Invalid department selected."}), 400
    if new_priority and new_priority not in PRIORITY_LEVELS:
        return jsonify({"error": "Invalid priority level selected."}), 400
    if len(resolution_notes) > 1500:
        return jsonify({"error": "Resolution notes cannot exceed 1500 characters."}), 400

    completion_filename = ""
    if completion_file and completion_file.filename:
        saved_comp_name, _, _, img_err = process_and_validate_image(completion_file, save_to_disk=True)
        if img_err:
            return jsonify({"error": img_err}), 400
        completion_filename = saved_comp_name or ""

    db = get_db()
    row = db.execute(
        "SELECT * FROM complaints WHERE UPPER(complaint_code) = ?",
        (complaint_code.strip().upper(),),
    ).fetchone()
    if row is None:
        return jsonify({"error": "Complaint not found."}), 404

    now = utc_now_str()
    old_status = row["status"]
    old_dept = row["assigned_department"]
    old_priority = row["priority"] or row["severity"]
    old_notes = row["resolution_notes"] or ""
    final_priority = new_priority or old_priority
    final_prio_reason = row["priority_reason"] or ""
    if new_priority and new_priority != old_priority:
        final_prio_reason = (
            custom_prio_reason
            or f"Priority manually changed from {old_priority} to {new_priority} by administrator {admin['full_name']}."
        )
    elif custom_prio_reason:
        final_prio_reason = custom_prio_reason

    resolved_at_val = row["resolved_at"] or ""
    if new_status == "Resolved" and (old_status != "Resolved" or not resolved_at_val):
        resolved_at_val = now
    elif new_status in ("Reopened", "Submitted", "Under Review", "Assigned", "In Progress"):
        if new_status != "Resolved":
            resolved_at_val = row["resolved_at"] or ""

    final_comp_evidence = completion_filename or (row["resolution_evidence_filename"] or "")
    reopen_req_val = 0 if new_status in ("Reopened", "Under Review", "Assigned", "In Progress") else int(row["reopen_requested"] or 0)

    db.execute(
        """
        UPDATE complaints
        SET status = ?,
            assigned_department = ?,
            priority = ?,
            priority_reason = ?,
            resolution_notes = ?,
            resolved_at = ?,
            resolution_evidence_filename = ?,
            reopen_requested = ?,
            updated_at = ?
        WHERE id = ?
        """,
        (
            new_status,
            new_dept,
            final_priority,
            final_prio_reason,
            resolution_notes,
            resolved_at_val,
            final_comp_evidence,
            reopen_req_val,
            now,
            row["id"],
        ),
    )

    if final_priority == "Critical" and new_status != "Resolved":
        create_admin_alert_if_critical(
            db,
            complaint_id=row["id"],
            complaint_code=row["complaint_code"],
            priority=final_priority,
            title=row["title"],
            reason=final_prio_reason or f"Complaint {row['complaint_code']} marked Critical.",
            created_at=now,
        )

    audit_note = history_note or resolution_notes or f"Status updated to {new_status} ({new_dept})."
    if new_priority and new_priority != old_priority:
        audit_note += f" Priority changed from {old_priority} to {final_priority}."
    if completion_filename:
        audit_note += " Completion evidence image attached."
    db.execute(
        """
        INSERT INTO complaint_history (
            complaint_id, status, department, note, updated_by_name, updated_by_role, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (row["id"], new_status, new_dept, audit_note, admin["full_name"], admin["role"], now),
    )

    # Admin activity logs (granular entries for assignment, priority, status, resolution notes)
    if new_dept != old_dept:
        log_admin_activity(
            db,
            admin=admin,
            complaint_id=row["id"],
            complaint_code=row["complaint_code"],
            action_type="department_assigned",
            previous_value=old_dept,
            new_value=new_dept,
            details=f"Department reassigned from {old_dept} to {new_dept}.",
            created_at=now,
        )
    if final_priority != old_priority:
        log_admin_activity(
            db,
            admin=admin,
            complaint_id=row["id"],
            complaint_code=row["complaint_code"],
            action_type="priority_updated",
            previous_value=old_priority,
            new_value=final_priority,
            details=final_prio_reason,
            created_at=now,
        )
    if new_status != old_status:
        log_admin_activity(
            db,
            admin=admin,
            complaint_id=row["id"],
            complaint_code=row["complaint_code"],
            action_type="complaint_resolved" if new_status == "Resolved" else "status_updated",
            previous_value=old_status,
            new_value=new_status,
            details=audit_note,
            created_at=now,
        )
    if resolution_notes != old_notes or completion_filename:
        log_admin_activity(
            db,
            admin=admin,
            complaint_id=row["id"],
            complaint_code=row["complaint_code"],
            action_type="resolution_notes_updated",
            previous_value=old_notes[:120],
            new_value=(resolution_notes or completion_filename)[:120],
            details=audit_note,
            created_at=now,
        )

    # In-app Citizen Notifications for review, department assignment, status changes, and resolution
    if new_dept != old_dept or (new_status == "Assigned" and old_status != "Assigned"):
        create_citizen_notification(
            db,
            user_id=row["user_id"],
            complaint_id=row["id"],
            complaint_code=row["complaint_code"],
            event_type="department_assigned",
            title=f"Department Assigned: {row['complaint_code']}",
            message=f"Your complaint {row['complaint_code']} has been assigned to {new_dept}.",
            created_at=now,
        )
    if new_status != old_status:
        if new_status == "Resolved":
            ev_type = "resolved"
            nt_title = f"Complaint Resolved: {row['complaint_code']}"
            nt_msg = f"Your complaint {row['complaint_code']} was marked Resolved on {resolved_at_val} UTC. {resolution_notes}".strip()
        elif new_status == "Under Review":
            ev_type = "under_review"
            nt_title = f"Administrator Reviewing: {row['complaint_code']}"
            nt_msg = f"An administrator is now reviewing complaint {row['complaint_code']}."
        else:
            ev_type = "status_changed"
            nt_title = f"Status Updated ({new_status}): {row['complaint_code']}"
            nt_msg = f"Complaint {row['complaint_code']} status changed from {old_status} to {new_status}."
        create_citizen_notification(
            db,
            user_id=row["user_id"],
            complaint_id=row["id"],
            complaint_code=row["complaint_code"],
            event_type=ev_type,
            title=nt_title,
            message=nt_msg,
            created_at=now,
        )

    db.commit()

    updated_row = db.execute(
        """
        SELECT c.*, u.full_name AS reporter_name
        FROM complaints c
        JOIN users u ON c.user_id = u.id
        WHERE c.id = ?
        """,
        (row["id"],),
    ).fetchone()

    return jsonify(
        {
            "message": f"Complaint {row['complaint_code']} updated successfully.",
            "complaint": serialize_complaint(updated_row, include_history=True),
            "analytics": compute_analytics(db),
        }
    )


@app.route("/api/admin/alerts", methods=["GET"])
@admin_required
def api_admin_alerts():
    db = get_db()
    active = [
        dict(a)
        for a in db.execute(
            "SELECT * FROM admin_alerts WHERE is_acknowledged = 0 ORDER BY datetime(created_at) DESC, id DESC"
        ).fetchall()
    ]
    history = [
        dict(a)
        for a in db.execute(
            "SELECT * FROM admin_alerts ORDER BY datetime(created_at) DESC, id DESC LIMIT 50"
        ).fetchall()
    ]
    return jsonify({"active_alerts": active, "alert_history": history})


@app.route("/api/admin/alerts/<int:alert_id>/acknowledge", methods=["POST"])
@admin_required
def api_acknowledge_alert(alert_id: int):
    admin = current_user()
    assert admin is not None
    db = get_db()
    row = db.execute("SELECT * FROM admin_alerts WHERE id = ?", (alert_id,)).fetchone()
    if row is None:
        return jsonify({"error": "Alert not found."}), 404
    now = utc_now_str()
    db.execute(
        """
        UPDATE admin_alerts
        SET is_acknowledged = 1, acknowledged_by = ?, acknowledged_at = ?
        WHERE id = ?
        """,
        (admin["full_name"], now, alert_id),
    )
    db.commit()
    updated = dict(db.execute("SELECT * FROM admin_alerts WHERE id = ?", (alert_id,)).fetchone())
    return jsonify({"message": f"Alert for {updated['complaint_code']} acknowledged.", "alert": updated})


@app.route("/api/complaints/<complaint_code>/feedback", methods=["POST"])
@login_required
def api_submit_feedback(complaint_code: str):
    """
    Allow ONLY the complaint owner to rate a Resolved complaint (1-5 stars),
    submit written feedback, and optionally flag 'Problem Still Exists'.
    Prevents duplicate ratings for the same complaint.
    """
    user = current_user()
    assert user is not None

    db = get_db()
    row = db.execute(
        "SELECT * FROM complaints WHERE UPPER(complaint_code) = ?",
        (complaint_code.strip().upper(),),
    ).fetchone()
    if row is None:
        return jsonify({"error": "Complaint not found."}), 404

    if int(row["user_id"]) != int(user["id"]):
        return jsonify({"error": "Forbidden: Only the citizen who submitted this complaint can submit feedback."}), 403

    if row["status"] != "Resolved":
        return jsonify({"error": "Feedback and ratings can only be submitted once the complaint is Resolved."}), 400

    existing_fb = db.execute(
        "SELECT id FROM complaint_feedback WHERE complaint_id = ?",
        (row["id"],),
    ).fetchone()
    if existing_fb is not None:
        return jsonify({"error": "Feedback has already been submitted for this complaint."}), 409

    payload = request.get_json(silent=True) or {}
    try:
        rating = int(payload.get("rating"))
    except (TypeError, ValueError):
        return jsonify({"error": "Rating must be an integer between 1 and 5 stars."}), 400

    if rating < 1 or rating > 5:
        return jsonify({"error": "Rating must be between 1 and 5 stars."}), 400

    feedback_text = str(payload.get("feedback_text", "")).strip()
    problem_still_exists = bool(payload.get("problem_still_exists", False))

    if len(feedback_text) > 1000:
        return jsonify({"error": "Feedback text cannot exceed 1000 characters."}), 400
    if problem_still_exists and len(feedback_text) < 5:
        return jsonify({"error": "Please describe what problem still exists (at least 5 characters)."}), 400

    now = utc_now_str()
    try:
        db.execute(
            """
            INSERT INTO complaint_feedback (
                complaint_id, complaint_code, user_id, rating, feedback_text, problem_still_exists, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (row["id"], row["complaint_code"], user["id"], rating, feedback_text, 1 if problem_still_exists else 0, now),
        )
    except sqlite3.IntegrityError:
        return jsonify({"error": "Feedback has already been submitted for this complaint."}), 409

    note = f"Citizen rated resolution {rating}/5 stars."
    if feedback_text:
        note += f" Feedback: {feedback_text}"
    if problem_still_exists:
        note += " [Flagged: Problem Still Exists — admin notified for review/reopen]"
        db.execute(
            "UPDATE complaints SET reopen_requested = 1, updated_at = ? WHERE id = ?",
            (now, row["id"]),
        )
        db.execute(
            """
            INSERT INTO admin_alerts (
                complaint_id, complaint_code, priority, alert_type, title, message, created_at
            )
            VALUES (?, ?, 'High', 'reopen_request', ?, ?, ?)
            """,
            (
                row["id"],
                row["complaint_code"],
                row["title"],
                f"Citizen reported 'Problem Still Exists' ({rating}/5 stars): {feedback_text}",
                now,
            ),
        )

    db.execute(
        """
        INSERT INTO complaint_history (
            complaint_id, status, department, note, updated_by_name, updated_by_role, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (row["id"], row["status"], row["assigned_department"], note, user["full_name"], user["role"], now),
    )
    db.commit()

    updated_row = db.execute("SELECT * FROM complaints WHERE id = ?", (row["id"],)).fetchone()
    return jsonify(
        {
            "message": "Thank you! Your resolution rating and feedback have been recorded.",
            "complaint": serialize_complaint(updated_row, include_history=True),
        }
    ), 201


@app.route("/api/admin/complaints/<complaint_code>/reopen", methods=["POST"])
@admin_required
def api_admin_reopen_complaint(complaint_code: str):
    """Allow an administrator to review and reopen a resolved complaint flagged as 'Problem Still Exists'."""
    admin = current_user()
    assert admin is not None

    db = get_db()
    row = db.execute(
        "SELECT * FROM complaints WHERE UPPER(complaint_code) = ?",
        (complaint_code.strip().upper(),),
    ).fetchone()
    if row is None:
        return jsonify({"error": "Complaint not found."}), 404

    payload = request.get_json(silent=True) or {}
    target_status = str(payload.get("status", "Reopened")).strip()
    if target_status not in ("Reopened", "Under Review", "Assigned", "In Progress"):
        target_status = "Reopened"
    reopen_note = str(payload.get("note", "")).strip() or "Complaint reopened by administrator after citizen reported that the problem still exists."

    now = utc_now_str()
    old_status = row["status"]
    db.execute(
        """
        UPDATE complaints
        SET status = ?, reopen_requested = 0, updated_at = ?
        WHERE id = ?
        """,
        (target_status, now, row["id"]),
    )
    db.execute(
        """
        UPDATE admin_alerts
        SET is_acknowledged = 1, acknowledged_by = ?, acknowledged_at = ?
        WHERE complaint_id = ? AND alert_type = 'reopen_request' AND is_acknowledged = 0
        """,
        (admin["full_name"], now, row["id"]),
    )
    db.execute(
        """
        INSERT INTO complaint_history (
            complaint_id, status, department, note, updated_by_name, updated_by_role, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (row["id"], target_status, row["assigned_department"], reopen_note, admin["full_name"], admin["role"], now),
    )
    log_admin_activity(
        db,
        admin=admin,
        complaint_id=row["id"],
        complaint_code=row["complaint_code"],
        action_type="complaint_reopened",
        previous_value=old_status,
        new_value=target_status,
        details=reopen_note,
        created_at=now,
    )
    create_citizen_notification(
        db,
        user_id=row["user_id"],
        complaint_id=row["id"],
        complaint_code=row["complaint_code"],
        event_type="reopened",
        title=f"Complaint Reopened: {row['complaint_code']}",
        message=f"Administrator reopened {row['complaint_code']} ({target_status}): {reopen_note}",
        created_at=now,
    )
    db.commit()

    updated_row = db.execute(
        """
        SELECT c.*, u.full_name AS reporter_name
        FROM complaints c JOIN users u ON c.user_id = u.id
        WHERE c.id = ?
        """,
        (row["id"],),
    ).fetchone()

    return jsonify(
        {
            "message": f"Complaint {row['complaint_code']} reopened ({target_status}).",
            "complaint": serialize_complaint(updated_row, include_history=True),
            "analytics": compute_analytics(db),
            "feedback_analytics": compute_feedback_analytics(db),
        }
    )


@app.route("/api/admin/satisfaction-report", methods=["GET"])
@admin_required
def api_admin_satisfaction_report():
    fb_stats = compute_feedback_analytics(get_db())
    return jsonify(fb_stats)


@app.route("/api/admin/complaints/<complaint_code>/separate", methods=["POST"])
@admin_required
def api_admin_separate_duplicate(complaint_code: str):
    """Allow an administrator to separate an incorrectly merged duplicate complaint."""
    admin = current_user()
    assert admin is not None

    db = get_db()
    child = db.execute(
        "SELECT * FROM complaints WHERE UPPER(complaint_code) = ?",
        (complaint_code.strip().upper(),),
    ).fetchone()
    if child is None:
        return jsonify({"error": "Complaint not found."}), 404
    if not child["is_duplicate"] or child["parent_complaint_id"] is None:
        return jsonify({"error": "This complaint is not currently linked as a duplicate."}), 400

    old_parent_id = child["parent_complaint_id"]
    parent_row = db.execute(
        "SELECT complaint_code, status, assigned_department FROM complaints WHERE id = ?",
        (old_parent_id,),
    ).fetchone()
    parent_code = parent_row["complaint_code"] if parent_row else f"#{old_parent_id}"
    now = utc_now_str()

    # Detach child into a standalone main complaint
    db.execute(
        """
        UPDATE complaints
        SET parent_complaint_id = NULL,
            is_duplicate = 0,
            duplicate_similarity = NULL,
            duplicate_reason = '',
            report_count = 1,
            updated_at = ?
        WHERE id = ?
        """,
        (now, child["id"]),
    )

    db.execute(
        """
        INSERT INTO complaint_history (
            complaint_id, status, department, note, updated_by_name, updated_by_role, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            child["id"],
            child["status"],
            child["assigned_department"],
            f"Separated from main complaint {parent_code} by administrator into an independent complaint.",
            admin["full_name"],
            admin["role"],
            now,
        ),
    )

    if parent_row:
        db.execute(
            """
            INSERT INTO complaint_history (
                complaint_id, status, department, note, updated_by_name, updated_by_role, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                old_parent_id,
                parent_row["status"],
                parent_row["assigned_department"],
                f"Duplicate report {child['complaint_code']} unmerged/separated by administrator.",
                admin["full_name"],
                admin["role"],
                now,
            ),
        )

    recalc = recalculate_main_complaint(
        db,
        old_parent_id,
        actor_name=admin["full_name"],
        actor_role=admin["role"],
        note_prefix="After separating duplicate: ",
    )
    log_admin_activity(
        db,
        admin=admin,
        complaint_id=child["id"],
        complaint_code=child["complaint_code"],
        action_type="duplicate_separated",
        previous_value=parent_code or str(old_parent_id),
        new_value="Independent",
        details=f"Separated duplicate {child['complaint_code']} from main complaint {parent_code}.",
        created_at=now,
    )
    db.commit()

    updated_child = db.execute(
        """
        SELECT c.*, u.full_name AS reporter_name
        FROM complaints c JOIN users u ON c.user_id = u.id
        WHERE c.id = ?
        """,
        (child["id"],),
    ).fetchone()
    updated_parent = db.execute(
        """
        SELECT c.*, u.full_name AS reporter_name
        FROM complaints c JOIN users u ON c.user_id = u.id
        WHERE c.id = ?
        """,
        (old_parent_id,),
    ).fetchone()

    return jsonify(
        {
            "message": f"Separated {child['complaint_code']} from {parent_code}.",
            "separated_complaint": serialize_complaint(updated_child, include_history=True),
            "main_complaint": serialize_complaint(updated_parent, include_history=True) if updated_parent else None,
            "recalculated": recalc,
            "analytics": compute_analytics(db),
        }
    )


@app.route("/api/complaints/<complaint_code>/evidence", methods=["POST"])
@login_required
def api_submit_evidence(complaint_code: str):
    """Allow the complaint owner to upload optional evidence and/or correct description & location."""
    user = current_user()
    assert user is not None

    db = get_db()
    row = db.execute(
        "SELECT * FROM complaints WHERE UPPER(complaint_code) = ?",
        (complaint_code.strip().upper(),),
    ).fetchone()
    if row is None:
        return jsonify({"error": "Complaint not found."}), 404
    if row["user_id"] != user["id"]:
        return jsonify({"error": "Only the complaint owner can submit additional evidence or corrections."}), 403
    if (row["verification_status"] or "Unverified") == "Rejected":
        return jsonify({"error": "Rejected complaints must use the appeal workflow to submit new evidence."}), 400

    note = ""
    corrected_desc = ""
    corrected_loc = ""
    image_file = None

    if request.content_type and "multipart/form-data" in request.content_type:
        note = request.form.get("note", "").strip()
        corrected_desc = request.form.get("corrected_description", "").strip()
        corrected_loc = request.form.get("corrected_location", "").strip()
        image_file = request.files.get("image")
    else:
        payload = request.get_json(silent=True) or {}
        note = str(payload.get("note", "")).strip()
        corrected_desc = str(payload.get("corrected_description", "")).strip()
        corrected_loc = str(payload.get("corrected_location", "")).strip()

    if corrected_desc and (len(corrected_desc) < 8 or len(corrected_desc) > 2000):
        return jsonify({"error": "Updated description must be between 8 and 2000 characters."}), 400
    if corrected_loc and (len(corrected_loc) < 3 or len(corrected_loc) > 200):
        return jsonify({"error": "Updated location must be between 3 and 200 characters."}), 400
    if len(note) > 800:
        return jsonify({"error": "Evidence note must not exceed 800 characters."}), 400

    saved_filename = ""
    image_bytes = None
    image_mime = None
    if image_file and image_file.filename:
        saved_filename, image_bytes, image_mime, img_err = process_and_validate_image(
            image_file, save_to_disk=True
        )
        if img_err:
            return jsonify({"error": img_err}), 400
        saved_filename = saved_filename or ""

    if not any([saved_filename, note, corrected_desc, corrected_loc]):
        return jsonify({"error": "Please upload a photo, provide a note, or update the description/location."}), 400

    now = utc_now_str()
    db.execute(
        """
        INSERT INTO complaint_evidence (
            complaint_id, user_id, image_filename, note, updated_description, updated_location, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (row["id"], user["id"], saved_filename, note, corrected_desc, corrected_loc, now),
    )

    new_desc = corrected_desc or (row["corrected_description"] or row["description"])
    new_loc = corrected_loc or row["location"]
    prior_rejected_count = int(
        db.execute(
            "SELECT COUNT(*) FROM complaints WHERE user_id = ? AND verification_status = 'Rejected'",
            (user["id"],),
        ).fetchone()[0]
    )
    recheck = run_ai_verification(
        category=row["category"],
        selected_category=row["category"],
        detected_category=row["ai_category"],
        title=row["title"],
        description=new_desc,
        location=new_loc,
        latitude=row["latitude"],
        longitude=row["longitude"],
        image_bytes=image_bytes,
        image_mime=image_mime,
        is_duplicate=bool(row["is_duplicate"]),
        duplicate_reason=row["duplicate_reason"] or "",
        prior_rejected_count=prior_rejected_count,
    )

    prev_ver = row["verification_status"] or "Unverified"
    if prev_ver == "Under Investigation":
        next_ver = "Under Investigation"
    else:
        next_ver = recheck["verification_status"]

    update_note = (
        f"Citizen submitted additional evidence/correction. {recheck['summary']}"
    )
    db.execute(
        """
        UPDATE complaints
        SET description = ?,
            corrected_description = ?,
            location = ?,
            extracted_location = CASE WHEN ? != '' THEN ? ELSE extracted_location END,
            verification_status = ?,
            verification_warnings = ?,
            verification_note = ?,
            updated_at = ?
        WHERE id = ?
        """,
        (
            new_desc,
            new_desc,
            new_loc,
            corrected_loc,
            corrected_loc,
            next_ver,
            json.dumps(recheck["verification_warnings"]),
            update_note,
            now,
            row["id"],
        ),
    )
    log_verification_audit(
        db,
        complaint_id=row["id"],
        complaint_code=row["complaint_code"],
        action="citizen_evidence_submitted",
        previous_status=prev_ver,
        new_status=next_ver,
        actor_user_id=user["id"],
        actor_name=user["full_name"],
        actor_role=user["role"],
        reason=note or update_note,
        created_at=now,
    )
    db.execute(
        """
        INSERT INTO complaint_history (
            complaint_id, status, department, note, updated_by_name, updated_by_role, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            row["id"],
            row["status"],
            row["assigned_department"],
            f"Citizen uploaded additional evidence/details (Verification: {next_ver}).",
            user["full_name"],
            user["role"],
            now,
        ),
    )
    db.commit()

    updated = db.execute("SELECT * FROM complaints WHERE id = ?", (row["id"],)).fetchone()
    return jsonify(
        {
            "message": f"Evidence and updates recorded for {row['complaint_code']}.",
            "complaint": serialize_complaint(updated, include_history=True),
        }
    )


@app.route("/api/complaints/<complaint_code>/appeal", methods=["POST"])
@login_required
def api_appeal_complaint(complaint_code: str):
    """Allow the complaint owner to appeal an administrator-rejected complaint."""
    user = current_user()
    assert user is not None

    db = get_db()
    row = db.execute(
        "SELECT * FROM complaints WHERE UPPER(complaint_code) = ?",
        (complaint_code.strip().upper(),),
    ).fetchone()
    if row is None:
        return jsonify({"error": "Complaint not found."}), 404
    if row["user_id"] != user["id"]:
        return jsonify({"error": "Only the complaint owner can appeal this rejection."}), 403
    if (row["verification_status"] or "Unverified") != "Rejected":
        return jsonify({"error": "Only rejected complaints can be appealed."}), 400

    image_file = None
    if request.content_type and "multipart/form-data" in request.content_type:
        appeal_reason = request.form.get("appeal_reason", "").strip()
        image_file = request.files.get("image")
    else:
        payload = request.get_json(silent=True) or {}
        appeal_reason = str(payload.get("appeal_reason", "")).strip()

    if len(appeal_reason) < 10 or len(appeal_reason) > 1000:
        return jsonify({"error": "Please explain your appeal reason (10 to 1000 characters)."}), 400

    saved_filename = ""
    if image_file and image_file.filename:
        saved_filename, _, _, img_err = process_and_validate_image(
            image_file, save_to_disk=True
        )
        if img_err:
            return jsonify({"error": img_err}), 400
        saved_filename = saved_filename or ""

    now = utc_now_str()
    if saved_filename:
        db.execute(
            """
            INSERT INTO complaint_evidence (complaint_id, user_id, image_filename, note, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (row["id"], user["id"], saved_filename, f"Appeal evidence: {appeal_reason}", now),
        )

    db.execute(
        """
        UPDATE complaints
        SET verification_status = 'Under Investigation',
            appeal_status = 'Pending',
            appeal_reason = ?,
            appealed_at = ?,
            verification_note = ?,
            updated_at = ?
        WHERE id = ?
        """,
        (
            appeal_reason,
            now,
            f"Citizen appealed rejection: {appeal_reason}",
            now,
            row["id"],
        ),
    )
    db.execute(
        """
        INSERT INTO admin_alerts (complaint_id, complaint_code, priority, alert_type, title, message, created_at)
        VALUES (?, ?, 'High', 'verification_appeal', ?, ?, ?)
        """,
        (
            row["id"],
            row["complaint_code"],
            f"Citizen Appeal Submitted: {row['complaint_code']}",
            f"Citizen appealed rejection of {row['complaint_code']}: {appeal_reason}",
            now,
        ),
    )
    log_verification_audit(
        db,
        complaint_id=row["id"],
        complaint_code=row["complaint_code"],
        action="citizen_appeal",
        previous_status="Rejected",
        new_status="Under Investigation",
        actor_user_id=user["id"],
        actor_name=user["full_name"],
        actor_role=user["role"],
        reason=appeal_reason,
        created_at=now,
    )
    db.execute(
        """
        INSERT INTO complaint_history (
            complaint_id, status, department, note, updated_by_name, updated_by_role, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            row["id"],
            row["status"],
            row["assigned_department"],
            f"Citizen appealed rejected verification status: {appeal_reason}",
            user["full_name"],
            user["role"],
            now,
        ),
    )
    db.commit()

    updated = db.execute("SELECT * FROM complaints WHERE id = ?", (row["id"],)).fetchone()
    return jsonify(
        {
            "message": f"Appeal submitted for {row['complaint_code']}. Status moved to Under Investigation.",
            "complaint": serialize_complaint(updated, include_history=True),
        }
    )


@app.route("/api/admin/complaints/<complaint_code>/verify", methods=["POST"])
@admin_required
def api_admin_verify_complaint(complaint_code: str):
    """Administrator verification decision workflow with mandatory rejection reason and immutable audit log."""
    admin = current_user()
    assert admin is not None

    payload = request.get_json(silent=True) or {}
    action = str(payload.get("action", "")).strip().lower()
    reason = str(payload.get("reason", "")).strip()

    action_map = {
        "verify": ("Verified", "admin_mark_verified"),
        "mark_verified": ("Verified", "admin_mark_verified"),
        "request_evidence": ("Verification Required", "admin_request_evidence"),
        "investigate": ("Under Investigation", "admin_start_investigation"),
        "reject": ("Rejected", "admin_reject_complaint"),
        "restore": ("Verified", "admin_restore_complaint"),
    }
    if action not in action_map:
        return jsonify({"error": "Invalid verification action."}), 400

    db = get_db()
    row = db.execute(
        """
        SELECT c.*, u.full_name AS reporter_name
        FROM complaints c
        JOIN users u ON c.user_id = u.id
        WHERE UPPER(c.complaint_code) = ?
        """,
        (complaint_code.strip().upper(),),
    ).fetchone()
    if row is None:
        return jsonify({"error": "Complaint not found."}), 404

    prev_ver = row["verification_status"] or "Unverified"
    new_ver, audit_action = action_map[action]

    if action == "reject" and len(reason) < 5:
        return jsonify({"error": "A clear rejection reason (at least 5 characters) is mandatory."}), 400
    if action == "request_evidence" and not reason:
        reason = "Administrator requested additional photo or clarified description/location details."
    if action == "restore":
        if prev_ver != "Rejected" and (row["appeal_status"] or "None") != "Pending":
            return jsonify({"error": "Only rejected or appealed complaints can be restored."}), 400
        if not reason:
            reason = "Complaint restored and verified by administrator upon review."

    now = utc_now_str()
    next_rejection_reason = row["rejection_reason"] or ""
    next_appeal_status = row["appeal_status"] or "None"
    if action == "reject":
        next_rejection_reason = reason
        if next_appeal_status == "Pending":
            next_appeal_status = "Denied"
    elif action == "restore":
        next_rejection_reason = ""
        if next_appeal_status in ("Pending", "Denied"):
            next_appeal_status = "Approved"
    elif action in ("verify", "mark_verified") and next_appeal_status == "Pending":
        next_appeal_status = "Approved"

    ver_note = reason or f"Verification status updated to {new_ver} by administrator."
    db.execute(
        """
        UPDATE complaints
        SET verification_status = ?,
            verification_note = ?,
            rejection_reason = ?,
            appeal_status = ?,
            updated_at = ?
        WHERE id = ?
        """,
        (new_ver, ver_note, next_rejection_reason, next_appeal_status, now, row["id"]),
    )
    log_verification_audit(
        db,
        complaint_id=row["id"],
        complaint_code=row["complaint_code"],
        action=audit_action,
        previous_status=prev_ver,
        new_status=new_ver,
        actor_user_id=admin["id"],
        actor_name=admin["full_name"],
        actor_role=admin["role"],
        reason=ver_note,
        created_at=now,
    )
    db.execute(
        """
        INSERT INTO complaint_history (
            complaint_id, status, department, note, updated_by_name, updated_by_role, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            row["id"],
            row["status"],
            row["assigned_department"],
            f"Verification status updated: {prev_ver} -> {new_ver}. {ver_note}",
            admin["full_name"],
            admin["role"],
            now,
        ),
    )
    log_admin_activity(
        db,
        admin=admin,
        complaint_id=row["id"],
        complaint_code=row["complaint_code"],
        action_type="verification_updated",
        previous_value=prev_ver,
        new_value=new_ver,
        details=ver_note,
        created_at=now,
    )
    if action == "request_evidence":
        create_citizen_notification(
            db,
            user_id=row["user_id"],
            complaint_id=row["id"],
            complaint_code=row["complaint_code"],
            event_type="info_requested",
            title=f"Additional Information Requested: {row['complaint_code']}",
            message=f"Administrator requested additional evidence/clarification for {row['complaint_code']}: {ver_note}",
            created_at=now,
        )
    elif action == "reject":
        create_citizen_notification(
            db,
            user_id=row["user_id"],
            complaint_id=row["id"],
            complaint_code=row["complaint_code"],
            event_type="rejected",
            title=f"Complaint Verification Rejected: {row['complaint_code']}",
            message=f"Complaint {row['complaint_code']} was rejected: {ver_note}. You may submit an appeal if this was an error.",
            created_at=now,
        )
    elif action in ("verify", "mark_verified", "restore"):
        create_citizen_notification(
            db,
            user_id=row["user_id"],
            complaint_id=row["id"],
            complaint_code=row["complaint_code"],
            event_type="verified",
            title=f"Complaint Verified: {row['complaint_code']}",
            message=f"Administrator marked complaint {row['complaint_code']} as Verified.",
            created_at=now,
        )
    recalculate_user_trust(db, row["user_id"])
    db.commit()

    updated = db.execute(
        """
        SELECT c.*, u.full_name AS reporter_name
        FROM complaints c
        JOIN users u ON c.user_id = u.id
        WHERE c.id = ?
        """,
        (row["id"],),
    ).fetchone()
    serialized = serialize_complaint(updated, include_history=True)
    attach_admin_verification_details(db, [serialized])
    return jsonify(
        {
            "message": f"Complaint {row['complaint_code']} verification status updated to {new_ver}.",
            "complaint": serialized,
        }
    )


@app.route("/api/notifications", methods=["GET"])
@login_required
def api_get_notifications():
    """Return logged-in user's persistent in-app notifications."""
    user = current_user()
    assert user is not None
    rows = get_db().execute(
        """
        SELECT id, complaint_id, complaint_code, event_type, title, message, is_read, created_at
        FROM notifications
        WHERE user_id = ?
        ORDER BY datetime(created_at) DESC, id DESC
        LIMIT 30
        """,
        (user["id"],),
    ).fetchall()
    items = []
    for r in rows:
        item = dict(r)
        item["is_read"] = bool(item["is_read"])
        items.append(item)
    unread_count = sum(1 for item in items if not item["is_read"])
    return jsonify({"notifications": items, "unread_count": unread_count})


@app.route("/api/notifications/read", methods=["POST"])
@login_required
def api_mark_notifications_read():
    """Mark one or all in-app notifications as read for the logged-in user."""
    user = current_user()
    assert user is not None
    payload = request.get_json(silent=True) or {}
    notif_id = payload.get("notification_id")
    db = get_db()
    if notif_id is not None:
        db.execute(
            "UPDATE notifications SET is_read = 1 WHERE id = ? AND user_id = ?",
            (int(notif_id), user["id"]),
        )
    else:
        db.execute(
            "UPDATE notifications SET is_read = 1 WHERE user_id = ?",
            (user["id"],),
        )
    db.commit()
    unread_count = int(
        db.execute(
            "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
            (user["id"],),
        ).fetchone()[0]
    )
    return jsonify({"message": "Notifications marked as read.", "unread_count": unread_count})


@app.route("/api/admin/activity-logs", methods=["GET"])
@admin_required
def api_admin_activity_logs():
    """Return recent administrator activity logs."""
    rows = get_db().execute(
        """
        SELECT id, admin_id, admin_name, complaint_id, complaint_code,
               action_type, previous_value, new_value, details, created_at
        FROM admin_activity_logs
        ORDER BY datetime(created_at) DESC, id DESC
        LIMIT 60
        """
    ).fetchall()
    return jsonify({"activity_logs": [dict(r) for r in rows]})


@app.route("/api/admin/users/<int:user_id>/action", methods=["POST"])
@admin_required
def api_admin_user_security_action(user_id: int):
    """Allow administrators to review, approve, adjust trust, suspend (with reason), or restore accounts."""
    admin = current_user()
    assert admin is not None

    payload = request.get_json(silent=True) or {}
    action = str(payload.get("action", "")).strip().lower()
    reason = str(payload.get("reason", "")).strip()

    if action not in ("approve", "set_normal", "mark_review", "suspend", "restore"):
        return jsonify({"error": "Invalid account security action."}), 400
    if user_id == int(admin["id"]) and action in ("suspend", "mark_review"):
        return jsonify({"error": "You cannot suspend or flag your own active administrator session."}), 400

    db = get_db()
    target = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if target is None:
        return jsonify({"error": "User account not found."}), 404

    if action == "suspend" and len(reason) < 5:
        return jsonify({"error": "A clear reason (minimum 5 characters) is mandatory when suspending an account."}), 400

    now = utc_str()
    prev_state = f"{target['account_status']}/{target['trust_level']}({target['trust_score']})"
    new_status = target["account_status"]
    new_active = int(target["is_active"] or 0)
    new_susp = int(target["suspicious_flag"] or 0)
    new_susp_reason = target["suspension_reason"] or ""
    new_override = int(target["trust_override"] or 0)
    new_trust_level = target["trust_level"] or "Normal"
    new_trust_score = int(target["trust_score"] or 50)

    if action == "approve":
        new_status = "Active"
        new_active = 1
        new_susp = 0
        new_susp_reason = ""
        new_override = 1
        new_trust_level = "Trusted"
        new_trust_score = 90
        if not reason:
            reason = "Account reviewed and approved as Trusted by administrator."
    elif action == "set_normal":
        new_status = "Active"
        new_active = 1
        new_susp = 0
        new_susp_reason = ""
        new_override = 1
        new_trust_level = "Normal"
        new_trust_score = 65
        if not reason:
            reason = "Account trust level set to Normal by administrator."
    elif action == "mark_review":
        new_override = 1
        new_trust_level = "Under Review"
        new_trust_score = min(new_trust_score, 40)
        if not reason:
            reason = "Flagged for administrator review."
    elif action == "suspend":
        new_status = "Suspended"
        new_active = 0
        new_susp = 1
        new_susp_reason = reason
        new_override = 1
        new_trust_level = "Under Review"
        new_trust_score = 15
    elif action == "restore":
        new_status = "Active"
        new_active = 1
        new_susp = 0
        new_susp_reason = ""
        new_override = 0
        if not reason:
            reason = "Account restored and cleared by administrator after review."

    db.execute(
        """
        UPDATE users
        SET account_status = ?, is_active = ?, suspicious_flag = ?,
            suspension_reason = ?, trust_override = ?, trust_level = ?, trust_score = ?,
            email_verified = CASE WHEN ? IN ('approve', 'restore') AND role = 'citizen' THEN 1 ELSE email_verified END,
            mobile_verified = CASE WHEN ? IN ('approve', 'restore') AND role = 'citizen' AND phone_canonical != '' THEN 1 ELSE mobile_verified END
        WHERE id = ?
        """,
        (
            new_status,
            new_active,
            new_susp,
            new_susp_reason,
            new_override,
            new_trust_level,
            new_trust_score,
            action,
            action,
            user_id,
        ),
    )

    if action == "restore":
        recalculate_user_trust(db, user_id)

    if action in ("approve", "restore", "set_normal"):
        db.execute("UPDATE suspicious_activity_logs SET reviewed = 1 WHERE user_id = ?", (user_id,))

    refreshed = db.execute("SELECT account_status, trust_level, trust_score FROM users WHERE id = ?", (user_id,)).fetchone()
    new_state = f"{refreshed['account_status']}/{refreshed['trust_level']}({refreshed['trust_score']})"

    db.execute(
        """
        INSERT INTO admin_account_audit_logs (
            admin_id, admin_name, target_user_id, action_type, previous_state, new_state, reason, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (admin["id"], admin["full_name"], user_id, f"account_{action}", prev_state, new_state, reason, now),
    )
    db.commit()

    return jsonify(
        {
            "message": f"Account updated ({new_state}).",
            "account": {
                "id": user_id,
                "full_name": target["full_name"],
                "account_status": refreshed["account_status"],
                "trust_level": refreshed["trust_level"],
                "trust_score": int(refreshed["trust_score"]),
            },
        }
    )


@app.route("/api/admin/users/<int:user_id>/activity", methods=["GET"])
@admin_required
def api_admin_user_activity(user_id: int):
    """Return privacy-safe security & audit history for a specific account."""
    db = get_db()
    target = db.execute(
        "SELECT id, full_name, email, phone, account_status, trust_level, trust_score, created_at FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if target is None:
        return jsonify({"error": "Account not found."}), 404

    sec_logs = [
        dict(r)
        for r in db.execute(
            """
            SELECT event_type, status, details, created_at
            FROM account_security_logs
            WHERE user_id = ?
            ORDER BY id DESC LIMIT 25
            """,
            (user_id,),
        ).fetchall()
    ]
    susp_logs = [
        dict(r)
        for r in db.execute(
            """
            SELECT reason_code, severity, details, reviewed, created_at
            FROM suspicious_activity_logs
            WHERE user_id = ?
            ORDER BY id DESC LIMIT 20
            """,
            (user_id,),
        ).fetchall()
    ]
    audit_logs = [
        dict(r)
        for r in db.execute(
            """
            SELECT admin_name, action_type, previous_state, new_state, reason, created_at
            FROM admin_account_audit_logs
            WHERE target_user_id = ?
            ORDER BY id DESC LIMIT 20
            """,
            (user_id,),
        ).fetchall()
    ]
    return jsonify(
        {
            "account": {
                "id": target["id"],
                "full_name": target["full_name"],
                "masked_email": mask_email(target["email"]),
                "masked_phone": mask_phone(target["phone"]),
                "account_status": target["account_status"],
                "trust_level": target["trust_level"],
                "trust_score": int(target["trust_score"] or 50),
                "created_at": target["created_at"],
            },
            "security_logs": sec_logs,
            "suspicious_logs": susp_logs,
            "audit_logs": audit_logs,
        }
    )


@app.route("/uploads/<path:filename>")
def uploaded_file(filename: str):
    safe_name = secure_filename(filename)
    if not safe_name or safe_name != filename:
        return jsonify({"error": "Invalid filename."}), 400
    disk_file = UPLOAD_FOLDER / safe_name
    if disk_file.exists() and disk_file.is_file():
        return send_from_directory(UPLOAD_FOLDER, safe_name)

    row = get_db().execute(
        "SELECT mime_type, data_base64 FROM uploaded_media WHERE filename = ?",
        (safe_name,),
    ).fetchone()
    if row is not None:
        raw = base64.b64decode(row["data_base64"])
        return Response(
            raw,
            mimetype=row["mime_type"],
            headers={"Cache-Control": "public, max-age=86400"},
        )
    return jsonify({"error": "Uploaded file not found."}), 404


@app.route("/api/health")
def health():
    return jsonify(
        {
            "status": "ok",
            "app": "FIXFLOW AI",
            "gemini_configured": bool(os.environ.get("GEMINI_API_KEY", "").strip()),
            "database_backend": "postgresql" if is_postgres_enabled() else "sqlite",
            "vercel_runtime": IS_VERCEL,
        }
    )


# ---------------------------------------------------------------------------
# Error Handlers
# ---------------------------------------------------------------------------


@app.errorhandler(413)
def request_entity_too_large(_err):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Uploaded file is too large. Maximum size is 5 MB."}), 413
    flash("Uploaded file is too large. Maximum allowed image size is 5 MB.", "danger")
    return redirect(url_for("submit_complaint"))


@app.errorhandler(404)
def page_not_found(_err):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Resource not found."}), 404
    return render_template("index.html", analytics=compute_analytics(get_db())), 404


# Initialize database on module load so WSGI/dev servers both work cleanly
init_db()


if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", "5000"))
    debug_mode = os.environ.get("FLASK_DEBUG", "1") == "1"
    app.run(host="127.0.0.1", port=port, debug=debug_mode)
