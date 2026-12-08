"""
Supabase Cloud Database Store (REST / PostgREST)
================================================
Shared persistence layer for user accounts, chat sessions, chat history, and
auto-context compression summaries. Uses SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY
so both the Cloudflare Worker and local Python backend share the same cloud DB.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import requests

logger = logging.getLogger(__name__)

_PBKDF2_PREFIX = "pbkdf2_sha256$"
_PBKDF2_ITERATIONS = 100_000


def is_supabase_configured() -> bool:
    """Return True when both SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are set."""
    return bool(
        os.environ.get("SUPABASE_URL", "").strip()
        and os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    )


def hash_password_pbkdf2(password: str) -> str:
    """Hash password with PBKDF2-SHA256 (compatible with Cloudflare Worker Web Crypto)."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return f"{_PBKDF2_PREFIX}{salt.hex()}${digest.hex()}"


def verify_password_compat(password: str, stored_hash: str) -> bool:
    """Verify PBKDF2-SHA256 hashes and legacy plain SHA-256 hex hashes."""
    if not stored_hash:
        return False
    if stored_hash.startswith(_PBKDF2_PREFIX):
        parts = stored_hash.split("$")
        if len(parts) != 3:
            return False
        try:
            salt = bytes.fromhex(parts[1])
            expected = bytes.fromhex(parts[2])
        except ValueError:
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
        return hmac.compare_digest(digest, expected)

    legacy = hashlib.sha256(password.encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy, stored_hash)


def _headers(prefer: Optional[str] = None) -> Dict[str, str]:
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    headers = {
        "apikey": key,
        "Content-Type": "application/json",
    }
    # Legacy service_role JWTs (eyJ...) also use Authorization: Bearer; new sb_secret_ keys must NOT.
    if not key.startswith("sb_secret_") and not key.startswith("sb_publishable_"):
        headers["Authorization"] = f"Bearer {key}"
    if prefer:
        headers["Prefer"] = prefer
    return headers


def _rest_url(path: str) -> str:
    base = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    return f"{base}/rest/v1/{path}"


def _request(method: str, path: str, json_body: Any = None, prefer: Optional[str] = None) -> Any:
    res = requests.request(
        method,
        _rest_url(path),
        headers=_headers(prefer),
        json=json_body,
        timeout=15,
    )
    if not res.ok:
        raise RuntimeError(f"Supabase {res.status_code}: {res.text}")
    if not res.text.strip():
        return []
    return res.json()


def register_user_supabase(
    user_uuid: str,
    username: str,
    email: str,
    password: str,
    crop_name: str,
    plant_date: str,
    soil_type: str,
) -> Dict[str, Any]:
    u = quote(username, safe="")
    e = quote(email, safe="")
    if _request("GET", f"users?username=eq.{u}&select=id&limit=1"):
        return {"success": False, "error": "Username already taken."}
    if _request("GET", f"users?email=eq.{e}&select=id&limit=1"):
        return {"success": False, "error": "Email already registered."}

    _request(
        "POST",
        "users",
        json_body={
            "user_uuid": user_uuid,
            "username": username,
            "email": email,
            "password_hash": hash_password_pbkdf2(password),
            "is_active": True,
        },
        prefer="return=representation",
    )
    _request(
        "POST",
        "user_events",
        json_body={
            "user_uuid": user_uuid,
            "crop_name": crop_name,
            "plant_date": plant_date,
            "soil_type": soil_type,
        },
    )
    return {"success": True}


def login_user_supabase(identifier: str, password: str) -> Dict[str, Any]:
    ident = quote(identifier.strip().lower(), safe="")
    rows = _request(
        "GET",
        f"users?or=(username.eq.{ident},email.eq.{ident})&is_active=eq.true&limit=1",
    )
    if not rows:
        return {"success": False, "error": "Invalid username or password."}
    row = rows[0]
    if not verify_password_compat(password, row.get("password_hash", "")):
        return {"success": False, "error": "Invalid username or password."}

    uid = quote(row["user_uuid"], safe="")
    _request(
        "PATCH",
        f"users?user_uuid=eq.{uid}",
        json_body={"last_login": datetime.now(timezone.utc).isoformat()},
    )
    event = get_latest_user_event_supabase(row["user_uuid"]) or {}
    return {
        "success": True,
        "user": {
            "id": row["user_uuid"],
            "username": row["username"],
            "email": row["email"],
            "crop_name": event.get("crop_name"),
            "soil_type": event.get("soil_type"),
            "plant_date": event.get("plant_date"),
        },
    }


def get_user_by_id_supabase(user_uuid: str) -> Optional[Dict[str, Any]]:
    uid = quote(user_uuid, safe="")
    rows = _request(
        "GET",
        f"users?user_uuid=eq.{uid}&select=user_uuid,username,email,created_at&limit=1",
    )
    if not rows:
        return None
    user = dict(rows[0])
    event = get_latest_user_event_supabase(user_uuid)
    if event:
        user["crop_name"] = event.get("crop_name")
        user["soil_type"] = event.get("soil_type")
        user["plant_date"] = event.get("plant_date")
    return user


def get_latest_user_event_supabase(user_uuid: str) -> Optional[Dict[str, Any]]:
    uid = quote(user_uuid, safe="")
    rows = _request(
        "GET",
        f"user_events?user_uuid=eq.{uid}&order=created_at.desc&limit=1",
    )
    return dict(rows[0]) if rows else None


def ensure_chat_session_supabase(
    session_id: str,
    user_uuid: str,
    username: str,
    title_hint: str,
) -> Dict[str, Any]:
    sid = quote(session_id, safe="")
    rows = _request("GET", f"chat_sessions?session_id=eq.{sid}&limit=1")
    if rows:
        return dict(rows[0])
    title = title_hint[:40] + ("…" if len(title_hint) > 40 else "")
    created = _request(
        "POST",
        "chat_sessions",
        json_body={
            "session_id": session_id,
            "user_uuid": user_uuid,
            "username": username,
            "title": title or "New Chat",
            "compressed_through_id": 0,
        },
        prefer="return=representation",
    )
    return dict(created[0])


def save_chat_message_supabase(
    session_id: str,
    user_uuid: str,
    username: str,
    sender: str,
    content: str,
) -> Optional[int]:
    ensure_chat_session_supabase(session_id, user_uuid, username, content)
    created = _request(
        "POST",
        "chat_messages",
        json_body={
            "session_id": session_id,
            "username": username,
            "sender": sender,
            "content": content,
        },
        prefer="return=representation",
    )
    sid = quote(session_id, safe="")
    _request(
        "PATCH",
        f"chat_sessions?session_id=eq.{sid}",
        json_body={"updated_at": datetime.now(timezone.utc).isoformat()},
    )
    return created[0]["id"] if created else None


def load_session_messages_supabase(username: str, session_id: str) -> List[Dict[str, Any]]:
    u = quote(username, safe="")
    s = quote(session_id, safe="")
    return _request(
        "GET",
        f"chat_messages?username=eq.{u}&session_id=eq.{s}&order=id.asc",
    )


def load_user_histories_supabase(username: str) -> Dict[str, List[Dict[str, Any]]]:
    u = quote(username, safe="")
    rows = _request(
        "GET",
        f"chat_messages?username=eq.{u}&order=created_at.asc,id.asc",
    )
    sessions: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        sid = row["session_id"]
        sessions.setdefault(sid, []).append(
            {
                "sender": row["sender"],
                "content": row["content"],
                "timestamp": row["created_at"],
            }
        )
    return sessions


def get_session_metadata_supabase(session_id: str) -> Optional[Dict[str, Any]]:
    sid = quote(session_id, safe="")
    rows = _request("GET", f"chat_sessions?session_id=eq.{sid}&limit=1")
    return dict(rows[0]) if rows else None


def update_session_compression_supabase(
    session_id: str,
    summary: str,
    compressed_through_id: int,
) -> None:
    sid = quote(session_id, safe="")
    _request(
        "PATCH",
        f"chat_sessions?session_id=eq.{sid}",
        json_body={
            "compressed_summary": summary,
            "compressed_through_id": compressed_through_id,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        },
    )
