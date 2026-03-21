"""
Authentication Module — PostgreSQL backend
==========================================
Uses psycopg2 to connect to any PostgreSQL server (Neon, Supabase,
Railway, Aiven, or self-hosted).

Reads DATABASE_URL from environment (loaded via python-dotenv from .env).

Install dependencies:
    pip install psycopg2-binary python-dotenv

.env file (place next to app.py):
    DATABASE_URL=postgresql://user:password@host:port/dbname?sslmode=require
    SECRET_KEY=some-long-random-string
"""

import hashlib
import os
import re
from functools import wraps
from flask import session, jsonify
import logging

# Load .env automatically so DATABASE_URL is available
from dotenv import load_dotenv
load_dotenv()

logger = logging.getLogger(__name__)


# ============================================================================
# DATABASE CONNECTION
# ============================================================================

def get_db()->str:
    """
    Open and return a psycopg2 connection.
    Reads DATABASE_URL from environment.
    """
    try:
        import psycopg2
        import psycopg2.extras
    except ImportError:
        logger.error("psycopg2 not installed. Run: pip install psycopg2-binary")
        raise RuntimeError("psycopg2 not installed. Run: pip install psycopg2-binary")

    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        logger.error("DATABASE_URL is not set. Add it to your .env file.")
        raise RuntimeError("DATABASE_URL is not set. Add it to your .env file.")

    conn = psycopg2.connect(database_url)
    return conn


def init_db():
    """
    Create the users table if it doesn't already exist.
    Called once on app startup.
    """
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id            SERIAL PRIMARY KEY,
                    username      VARCHAR(80)  UNIQUE NOT NULL,
                    email         VARCHAR(120) UNIQUE NOT NULL,
                    password_hash VARCHAR(64)  NOT NULL,
                    created_at    TIMESTAMP    DEFAULT NOW(),
                    last_login    TIMESTAMP,
                    is_active     BOOLEAN      DEFAULT TRUE
                )
            """)
        conn.commit()
        logger.info("✓ PostgreSQL users table ready")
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
    """
    Validate registration inputs.
    Returns an error message string if invalid, or None if valid.
    """
    if not username or len(username) < 3:
        logger.warning(f"Registration validation failed — username too short: '{username}'")
        return "Username must be at least 3 characters."

    if not re.match(r'^[a-zA-Z0-9_]+$', username or ''):
        logger.warning(f"Registration validation failed — invalid characters in username: '{username}'")
        return "Username can only contain letters, numbers, and underscores."

    if not email or "@" not in email:
        logger.warning(f"Registration validation failed — invalid email: '{email}'")
        return "A valid email is required."

    if not password or len(password) < 6:
        logger.warning("Registration validation failed — password too short")
        return "Password must be at least 6 characters."

    return None


# ============================================================================
# USER OPERATIONS
# ============================================================================

def register_user(username: str, email: str, password: str) -> dict:
    """
    Register a new user.
    Returns { success: True } or { success: False, error: str }
    """
    error = validate_registration(username, email, password)
    if error:
        return {"success": False, "error": error}

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s)",
                (username.strip().lower(), email.strip().lower(), hash_password(password))
            )
        conn.commit()
        logger.info(f"New user registered: '{username.strip().lower()}'")
        return {"success": True}

    except Exception as e:
        conn.rollback()
        err = str(e).lower()
        if "unique" in err and "username" in err:
            logger.warning(f"Registration failed — username already taken: '{username}'")
            return {"success": False, "error": "Username already taken."}
        if "unique" in err and "email" in err:
            logger.warning(f"Registration failed — email already registered: '{email}'")
            return {"success": False, "error": "Email already registered."}
        logger.error(f"register_user unexpected error for '{username}': {e}")
        return {"success": False, "error": "Registration failed. Please try again."}

    finally:
        conn.close()


def login_user(username_or_email: str, password: str) -> dict:
    """
    Authenticate a user by username or email.
    Returns { success: True, user: dict } or { success: False, error: str }
    """
    if not username_or_email or not password:
        logger.warning("Login attempt with missing username or password")
        return {"success": False, "error": "Username and password are required."}

    conn = get_db()
    try:
        import psycopg2.extras
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            identifier = username_or_email.strip().lower()
            cur.execute(
                """SELECT id, username, email, password_hash, is_active
                   FROM users
                   WHERE (username = %s OR email = %s) AND is_active = TRUE""",
                (identifier, identifier)
            )
            row = cur.fetchone()

        if not row:
            logger.warning(f"Login failed — user not found: '{username_or_email}'")
            return {"success": False, "error": "Invalid username or password."}

        if not verify_password(password, row["password_hash"]):
            logger.warning(f"Login failed — wrong password for user: '{row['username']}'")
            return {"success": False, "error": "Invalid username or password."}

        # Update last_login
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE users SET last_login = NOW() WHERE id = %s",
                (row["id"],)
            )
        conn.commit()

        logger.info(f"User logged in: '{row['username']}'")
        return {
            "success": True,
            "user": {
                "id":       row["id"],
                "username": row["username"],
                "email":    row["email"],
            }
        }

    except Exception as e:
        logger.error(f"login_user unexpected error for '{username_or_email}': {e}")
        return {"success": False, "error": "Login failed. Please try again."}

    finally:
        conn.close()


def get_user_by_id(user_id: int):
    """Return a user dict by ID, or None."""
    conn = get_db()
    try:
        import psycopg2.extras
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT id, username, email, created_at FROM users WHERE id = %s",
                (user_id,)
            )
            row = cur.fetchone()
        if not row:
            logger.warning(f"get_user_by_id — no user found for id: {user_id}")
        return dict(row) if row else None
    except Exception as e:
        logger.error(f"get_user_by_id error for id {user_id}: {e}")
        return None
    finally:
        conn.close()


# ============================================================================
# SESSION HELPERS
# ============================================================================

def login_required(f):
    """Decorator: protect a Flask route, returns 401 if not logged in."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            logger.warning(f"Unauthorized access attempt to protected route")
            return jsonify({"success": False, "error": "Authentication required"}), 401
        return f(*args, **kwargs)
    return decorated


def get_current_user():
    """Return the currently logged-in user dict, or None."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    return get_user_by_id(user_id)
