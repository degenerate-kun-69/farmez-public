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

def get_db():
    """
    Open and return a psycopg2 connection.
    Reads DATABASE_URL from environment.

    Supported providers (all free tier):
      Neon     -> postgresql://user:pass@ep-xxx.region.aws.neon.tech/neondb?sslmode=require
      Supabase -> postgresql://postgres:pass@db.ref.supabase.co:5432/postgres
      Railway  -> postgresql://postgres:pass@host.railway.app:5432/railway
      Aiven    -> postgresql://avnadmin:pass@host.aivencloud.com:port/defaultdb?sslmode=require
    """
    try:
        import psycopg2
        import psycopg2.extras
    except ImportError:
        raise RuntimeError(
            "psycopg2 not installed.\n"
            "Run: pip install psycopg2-binary"
        )

    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is not set.\n"
            "Create a .env file next to app.py with:\n"
            "  DATABASE_URL=postgresql://user:password@host:port/dbname"
        )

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
        print("✓ PostgreSQL database ready")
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

def validate_registration(username: str, email: str, password: str) -> list:
    errors = []
    if not username or len(username) < 3:
        errors.append("Username must be at least 3 characters.")
    if not re.match(r'^[a-zA-Z0-9_]+$', username or ''):
        errors.append("Username can only contain letters, numbers, and underscores.")
    if not email or "@" not in email:
        errors.append("A valid email is required.")
    if not password or len(password) < 6:
        errors.append("Password must be at least 6 characters.")
    return errors


# ============================================================================
# USER OPERATIONS
# ============================================================================

def register_user(username: str, email: str, password: str) -> dict:
    """
    Register a new user.
    Returns { success: True } or { success: False, error: str }
    """
    errors = validate_registration(username, email, password)
    if errors:
        return {"success": False, "error": " ".join(errors)}

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s)",
                (username.strip().lower(), email.strip().lower(), hash_password(password))
            )
        conn.commit()
        return {"success": True}
    except Exception as e:
        conn.rollback()
        err = str(e).lower()
        if "unique" in err and "username" in err:
            return {"success": False, "error": "Username already taken."}
        if "unique" in err and "email" in err:
            return {"success": False, "error": "Email already registered."}
        logger.error(f"register_user error: {e}")
        return {"success": False, "error": "Registration failed. Please try again."}
    finally:
        conn.close()


def login_user(username_or_email: str, password: str) -> dict:
    """
    Authenticate a user by username or email.
    Returns { success: True, user: dict } or { success: False, error: str }
    """
    if not username_or_email or not password:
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
            return {"success": False, "error": "Invalid username or password."}

        if not verify_password(password, row["password_hash"]):
            return {"success": False, "error": "Invalid username or password."}

        # Update last_login
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE users SET last_login = NOW() WHERE id = %s",
                (row["id"],)
            )
        conn.commit()

        return {
            "success": True,
            "user": {
                "id":       row["id"],
                "username": row["username"],
                "email":    row["email"],
            }
        }
    except Exception as e:
        logger.error(f"login_user error: {e}")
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
        return dict(row) if row else None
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
            return jsonify({"success": False, "error": "Authentication required"}), 401
        return f(*args, **kwargs)
    return decorated


def get_current_user():
    """Return the currently logged-in user dict, or None."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    return get_user_by_id(user_id)