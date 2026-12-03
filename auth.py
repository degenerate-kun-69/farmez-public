"""
Authentication Module – SQLite backend (shared with chat history DB)
=====================================================================
Uses the built-in sqlite3 module to connect to the same local SQLite
database that stores chat history (data/chat_history.db).
No external database service or DATABASE_URL env var is required.
"""

import hashlib
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from functools import wraps
from flask import session, jsonify
import logging

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# DATABASE PATH — mirrors CHAT_DB_PATH in app.py so both share one file
# ---------------------------------------------------------------------------
_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "chat_history.db")


# ============================================================================
# DATABASE CONNECTION
# ============================================================================

def get_db():
    """Open and return an SQLite connection (row_factory set to sqlite3.Row)."""
    os.makedirs(os.path.dirname(_DB_PATH), exist_ok=True)
    conn = sqlite3.connect(_DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")   # safe for concurrent Flask workers
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def _db():
    """Context manager: yields a connection and always closes it."""
    conn = get_db()
    try:
        yield conn
    finally:
        conn.close()


def init_db():
    """
    Create the required auth tables if they don't already exist.
    Safe to call multiple times (idempotent).  Called once on app startup.
    """
    with _db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                user_uuid     TEXT UNIQUE NOT NULL,
                username      TEXT UNIQUE NOT NULL,
                email         TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at    TEXT DEFAULT (datetime('now')),
                last_login    TEXT,
                is_active     INTEGER DEFAULT 1
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_events (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_uuid   TEXT NOT NULL,
                crop_name   TEXT NOT NULL,
                plant_date  TEXT NOT NULL,
                soil_type   TEXT NOT NULL,
                created_at  TEXT DEFAULT (datetime('now'))
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_user_events_user ON user_events (user_uuid)"
        )
        conn.commit()
    logger.info("✓ SQLite auth tables ready")


# ============================================================================
# PASSWORD HASHING  (SHA-256)
# ============================================================================

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def verify_password(password: str, password_hash: str) -> bool:
    return hash_password(password) == password_hash


# ============================================================================
# VALIDATION
# ============================================================================

def validate_registration(username: str, email: str, password: str) -> str | None:
    if not username or len(username) < 3:
        return "Username must be at least 3 characters."
    if not re.match(r'^[a-zA-Z0-9_]+$', username or ''):
        return "Username can only contain letters, numbers, and underscores."
    if not email or "@" not in email:
        return "A valid email is required."
    if not password or len(password) < 6:
        return "Password must be at least 6 characters."
    return None


# ============================================================================
# USER OPERATIONS
# ============================================================================

def register_user(username: str, email: str, password: str, crop_name: str, plant_date: str, soil_type: str) -> dict:
    error = validate_registration(username, email, password)
    if error:
        return {"success": False, "error": error}

    if not crop_name or not plant_date or not soil_type:
        return {"success": False, "error": "Crop name, planting date, and soil type are required."}

    try:
        parsed_date = datetime.fromisoformat(plant_date).date().isoformat()
    except ValueError:
        return {"success": False, "error": "Planting date must be in YYYY-MM-DD format."}

    user_key = f"{username.strip().lower()}|{email.strip().lower()}"
    user_uuid = hashlib.sha256(user_key.encode("utf-8")).hexdigest()

    try:
        with _db() as conn:
            conn.execute(
                """
                INSERT INTO users (user_uuid, username, email, password_hash)
                VALUES (?, ?, ?, ?)
                """,
                (user_uuid, username.strip().lower(), email.strip().lower(), hash_password(password)),
            )
            conn.execute(
                """
                INSERT INTO user_events (user_uuid, crop_name, plant_date, soil_type)
                VALUES (?, ?, ?, ?)
                """,
                (user_uuid, crop_name.strip().lower(), parsed_date, soil_type.strip().lower()),
            )
            conn.commit()
        logger.info(f"New user registered: '{username.strip().lower()}'")
        return {"success": True}

    except sqlite3.IntegrityError as e:
        err = str(e).lower()
        if "username" in err:
            return {"success": False, "error": "Username already taken."}
        if "email" in err:
            return {"success": False, "error": "Email already registered."}
        return {"success": False, "error": "Registration failed. Please try again."}
    except Exception as e:
        logger.error(f"register_user unexpected error for '{username}': {e}")
        return {"success": False, "error": "Registration failed. Please try again."}


def login_user(username_or_email: str, password: str) -> dict:
    if not username_or_email or not password:
        return {"success": False, "error": "Username and password are required."}

    try:
        with _db() as conn:
            identifier = username_or_email.strip().lower()
            row = conn.execute(
                """
                SELECT user_uuid, username, email, password_hash, is_active
                FROM users
                WHERE (username = ? OR email = ?) AND is_active = 1
                """,
                (identifier, identifier),
            ).fetchone()

            if not row:
                return {"success": False, "error": "Invalid username or password."}

            if not verify_password(password, row["password_hash"]):
                return {"success": False, "error": "Invalid username or password."}

            conn.execute(
                "UPDATE users SET last_login = datetime('now') WHERE user_uuid = ?",
                (row["user_uuid"],),
            )
            conn.commit()

        logger.info(f"User logged in: '{row['username']}'")
        return {
            "success": True,
            "user": {
                "id":       row["user_uuid"],
                "username": row["username"],
                "email":    row["email"],
            }
        }

    except Exception as e:
        logger.error(f"login_user unexpected error for '{username_or_email}': {e}")
        return {"success": False, "error": "Login failed. Please try again."}


def get_user_by_id(user_id: str):
    try:
        with _db() as conn:
            row = conn.execute(
                "SELECT user_uuid, username, email, created_at FROM users WHERE user_uuid = ?",
                (user_id,),
            ).fetchone()
        return dict(row) if row else None
    except Exception as e:
        logger.error(f"get_user_by_id error for id {user_id}: {e}")
        return None


def get_latest_user_event(user_id: str):
    try:
        with _db() as conn:
            row = conn.execute(
                """
                SELECT crop_name, plant_date, soil_type, created_at
                FROM user_events
                WHERE user_uuid = ?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (user_id,),
            ).fetchone()
        return dict(row) if row else None
    except Exception as e:
        logger.error(f"get_latest_user_event error for id {user_id}: {e}")
        return None


# ============================================================================
# SESSION HELPERS
# ============================================================================

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"success": False, "error": "Authentication required"}), 401
        return f(*args, **kwargs)
    return decorated


def get_current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return get_user_by_id(user_id)