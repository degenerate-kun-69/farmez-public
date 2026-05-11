"""
Authentication Module – PostgreSQL backend (Neon.tech)
======================================================
Uses psycopg2 to connect to a PostgreSQL server.
Reads DATABASE_URL from environment (loaded via python-dotenv from config.env).
"""

import hashlib
import os
import re
from datetime import datetime
from functools import wraps
from flask import session, jsonify
import logging
import psycopg2
import psycopg2.extras

from dotenv import load_dotenv
load_dotenv('config.env')

logger = logging.getLogger(__name__)


# ============================================================================
# DATABASE CONNECTION
# ============================================================================

def get_db():
    """Open and return a PostgreSQL connection."""
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        logger.error("DATABASE_URL is required in config.env")
        raise RuntimeError("DATABASE_URL is required in config.env")

    conn = psycopg2.connect(database_url)
    return conn


def init_db():
    """
    Create the required tables if they don't already exist.
    Called once on app startup.
    """
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id            SERIAL PRIMARY KEY,
                    user_uuid     CHAR(64)     UNIQUE NOT NULL,
                    username      VARCHAR(80)  UNIQUE NOT NULL,
                    email         VARCHAR(120) UNIQUE NOT NULL,
                    password_hash CHAR(64)     NOT NULL,
                    created_at    TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
                    last_login    TIMESTAMP    NULL,
                    is_active     BOOLEAN      DEFAULT TRUE
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS user_events (
                    id          SERIAL PRIMARY KEY,
                    user_uuid   CHAR(64) NOT NULL,
                    crop_name   VARCHAR(120) NOT NULL,
                    plant_date  DATE NOT NULL,
                    soil_type   VARCHAR(120) NOT NULL,
                    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            cur.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_user_events_user
                ON user_events (user_uuid)
                """
            )
        conn.commit()
        logger.info("✓ PostgreSQL tables ready")
    except Exception as e:
        conn.rollback()
        logger.error(f"✗ DB init error: {e}")
        raise
    finally:
        conn.close()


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
        parsed_date = datetime.fromisoformat(plant_date).date()
    except ValueError:
        return {"success": False, "error": "Planting date must be in YYYY-MM-DD format."}

    user_key = f"{username.strip().lower()}|{email.strip().lower()}"
    user_uuid = hashlib.sha256(user_key.encode("utf-8")).hexdigest()

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO users (user_uuid, username, email, password_hash)
                VALUES (%s, %s, %s, %s)
                """,
                (user_uuid, username.strip().lower(), email.strip().lower(), hash_password(password)),
            )
            cur.execute(
                """
                INSERT INTO user_events (user_uuid, crop_name, plant_date, soil_type)
                VALUES (%s, %s, %s, %s)
                """,
                (user_uuid, crop_name.strip().lower(), parsed_date, soil_type.strip().lower()),
            )
        conn.commit()
        logger.info(f"New user registered: '{username.strip().lower()}'")
        return {"success": True}

    except psycopg2.errors.UniqueViolation as e:
        conn.rollback()
        err = str(e).lower()
        if "username" in err:
            return {"success": False, "error": "Username already taken."}
        if "email" in err:
            return {"success": False, "error": "Email already registered."}
        return {"success": False, "error": "Registration failed. Please try again."}
    except Exception as e:
        conn.rollback()
        logger.error(f"register_user unexpected error for '{username}': {e}")
        return {"success": False, "error": "Registration failed. Please try again."}
    finally:
        conn.close()


def login_user(username_or_email: str, password: str) -> dict:
    if not username_or_email or not password:
        return {"success": False, "error": "Username and password are required."}

    conn = get_db()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            identifier = username_or_email.strip().lower()
            cur.execute(
                """
                SELECT user_uuid, username, email, password_hash, is_active
                FROM users
                WHERE (username = %s OR email = %s) AND is_active = TRUE
                """,
                (identifier, identifier),
            )
            row = cur.fetchone()

        if not row:
            return {"success": False, "error": "Invalid username or password."}

        if not verify_password(password, row["password_hash"]):
            return {"success": False, "error": "Invalid username or password."}

        with conn.cursor() as cur:
            cur.execute(
                "UPDATE users SET last_login = NOW() WHERE user_uuid = %s",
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
    finally:
        conn.close()


def get_user_by_id(user_id: str):
    conn = get_db()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT user_uuid, username, email, created_at FROM users WHERE user_uuid = %s",
                (user_id,),
            )
            row = cur.fetchone()
        return dict(row) if row else None
    except Exception as e:
        logger.error(f"get_user_by_id error for id {user_id}: {e}")
        return None
    finally:
        conn.close()


def get_latest_user_event(user_id: str):
    conn = get_db()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT crop_name, plant_date, soil_type, created_at
                FROM user_events
                WHERE user_uuid = %s
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (user_id,),
            )
            row = cur.fetchone()
        return dict(row) if row else None
    except Exception as e:
        logger.error(f"get_latest_user_event error for id {user_id}: {e}")
        return None
    finally:
        conn.close()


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