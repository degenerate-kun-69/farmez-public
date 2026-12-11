"""
API Rate Limiting & Deterministic Response Caching
==================================================
Provides:
1. Thread-safe fixed-window rate limiting (`RateLimiter`) per bucket & client ID.
2. Deterministic SQLite + in-memory response caching (`ResponseCache`) keyed by
   SHA-256 of canonical `(model, normalized_prompt, canonical_data_values)` so
   repeated identical prompt + data queries return the cached reply with zero LLM calls.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
from typing import Any, Dict, Optional, Tuple

CACHE_TTL_SECONDS = 86400  # 24 hours

_CACHEABLE_DATA_KEYS = (
    "crop",
    "crop_type",
    "crop_name",
    "soil_type",
    "stage",
    "city",
    "temperature",
    "temp",
    "humidity",
    "moisture",
    "soil_moisture",
    "rainfall_24h",
    "wind_speed",
    "N",
    "P",
    "K",
    "pH",
    "nitrogen",
    "phosphorus",
    "potassium",
    "top_k",
    "plant_date",
)


def _stable_normalize(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(k): _stable_normalize(value[k])
            for k in sorted(value.keys())
            if value[k] is not None and value[k] != ""
        }
    if isinstance(value, list):
        return [_stable_normalize(v) for v in value]
    if isinstance(value, str):
        return " ".join(value.strip().lower().split())
    if isinstance(value, float):
        return round(value, 4)
    return value


def extract_cacheable_data(
    sensor_data: Optional[Dict[str, Any]] = None,
    user_profile: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    merged: Dict[str, Any] = {}
    if sensor_data:
        for key in _CACHEABLE_DATA_KEYS:
            if key in sensor_data and sensor_data[key] is not None and sensor_data[key] != "":
                merged[key] = sensor_data[key]
        npk = sensor_data.get("npk")
        if isinstance(npk, dict):
            for k in ("nitrogen", "phosphorus", "potassium", "N", "P", "K"):
                if k in npk and npk[k] is not None:
                    merged[k] = npk[k]

    if user_profile:
        if user_profile.get("crop_name") and "crop" not in merged and "crop_type" not in merged:
            merged["crop"] = user_profile["crop_name"]
        if user_profile.get("soil_type") and "soil_type" not in merged:
            merged["soil_type"] = user_profile["soil_type"]
        if user_profile.get("plant_date"):
            merged["plant_date"] = user_profile["plant_date"]

    return _stable_normalize(merged)


def build_response_cache_key(
    model: str,
    prompt: str,
    sensor_data: Optional[Dict[str, Any]] = None,
    user_profile: Optional[Dict[str, Any]] = None,
) -> str:
    canonical = json.dumps(
        {
            "model": model.strip().lower(),
            "prompt": " ".join(prompt.strip().lower().split()),
            "data": extract_cacheable_data(sensor_data, user_profile),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class RateLimiter:
    """Thread-safe fixed-window API rate limiter."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: Dict[Tuple[str, str, int], int] = {}

    def check(
        self,
        bucket: str,
        identifier: str,
        limit: int,
        window_seconds: int = 60,
    ) -> Dict[str, Any]:
        now = int(time.time())
        window_id = now // window_seconds
        reset_seconds = max(1, (window_id + 1) * window_seconds - now)
        key = (bucket, identifier, window_id)

        with self._lock:
            # Prune stale windows occasionally to keep memory bounded
            if len(self._buckets) > 2048:
                stale = [k for k in self._buckets if k[2] < window_id]
                for k in stale:
                    del self._buckets[k]

            current = self._buckets.get(key, 0)
            if current >= limit:
                return {
                    "allowed": False,
                    "limit": limit,
                    "remaining": 0,
                    "reset_seconds": reset_seconds,
                }
            new_count = current + 1
            self._buckets[key] = new_count
            return {
                "allowed": True,
                "limit": limit,
                "remaining": max(0, limit - new_count),
                "reset_seconds": reset_seconds,
            }

    @staticmethod
    def headers(result: Dict[str, Any]) -> Dict[str, str]:
        hdrs = {
            "X-RateLimit-Limit": str(result["limit"]),
            "X-RateLimit-Remaining": str(result["remaining"]),
            "X-RateLimit-Reset": str(result["reset_seconds"]),
        }
        if not result["allowed"]:
            hdrs["Retry-After"] = str(result["reset_seconds"])
        return hdrs


class ResponseCache:
    """Persistent SQLite + memory cache for deterministic prompt+data replies."""

    def __init__(self, db_path: str, ttl_seconds: int = CACHE_TTL_SECONDS) -> None:
        self.db_path = db_path
        self.ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._mem: Dict[str, Tuple[str, float]] = {}

    def init_db(self) -> None:
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS response_cache (
                    cache_key TEXT PRIMARY KEY,
                    response_text TEXT NOT NULL,
                    expires_at REAL NOT NULL,
                    created_at REAL NOT NULL
                )
                """
            )
            conn.commit()

    def get(self, cache_key: str) -> Optional[str]:
        now = time.time()
        with self._lock:
            mem_entry = self._mem.get(cache_key)
            if mem_entry:
                text, expires_at = mem_entry
                if expires_at > now:
                    return text
                del self._mem[cache_key]

        try:
            with sqlite3.connect(self.db_path) as conn:
                row = conn.execute(
                    "SELECT response_text, expires_at FROM response_cache WHERE cache_key = ?",
                    (cache_key,),
                ).fetchone()
            if not row:
                return None
            text, expires_at = row
            if float(expires_at) <= now:
                with sqlite3.connect(self.db_path) as conn:
                    conn.execute("DELETE FROM response_cache WHERE cache_key = ?", (cache_key,))
                    conn.commit()
                return None
            with self._lock:
                self._mem[cache_key] = (text, float(expires_at))
            return text
        except sqlite3.Error:
            return None

    def set(self, cache_key: str, response_text: str) -> None:
        if not response_text:
            return
        now = time.time()
        expires_at = now + self.ttl_seconds
        with self._lock:
            if len(self._mem) > 512:
                self._mem.clear()
            self._mem[cache_key] = (response_text, expires_at)

        try:
            os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS response_cache (
                        cache_key TEXT PRIMARY KEY,
                        response_text TEXT NOT NULL,
                        expires_at REAL NOT NULL,
                        created_at REAL NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    INSERT INTO response_cache (cache_key, response_text, expires_at, created_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(cache_key) DO UPDATE SET
                        response_text = excluded.response_text,
                        expires_at = excluded.expires_at,
                        created_at = excluded.created_at
                    """,
                    (cache_key, response_text, expires_at, now),
                )
                conn.commit()
        except sqlite3.Error:
            pass
