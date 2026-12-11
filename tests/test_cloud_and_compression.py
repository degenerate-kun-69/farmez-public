"""Unit tests for Supabase store, PBKDF2 auth compatibility, and auto-context compression."""

from unittest.mock import patch

import auth
import context_compression
import rate_limit_and_cache
import supabase_store


def test_pbkdf2_and_legacy_password_compatibility():
    hashed = supabase_store.hash_password_pbkdf2("farmer_secret_123")
    assert hashed.startswith("pbkdf2_sha256$")
    assert supabase_store.verify_password_compat("farmer_secret_123", hashed)
    assert not supabase_store.verify_password_compat("wrong_password", hashed)

    # Legacy SHA-256 hex compatibility
    import hashlib
    legacy_hash = hashlib.sha256(b"legacy_pass").hexdigest()
    assert supabase_store.verify_password_compat("legacy_pass", legacy_hash)
    assert not supabase_store.verify_password_compat("wrong", legacy_hash)


def test_local_auth_register_and_login(tmp_path, monkeypatch):
    db_file = tmp_path / "test_auth.db"
    monkeypatch.setattr(auth, "_DB_PATH", str(db_file))
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)

    auth.init_db()
    reg = auth.register_user(
        username="ramesh_farmer",
        email="ramesh@farm.in",
        password="password123",
        crop_name="wheat",
        plant_date="2026-11-15",
        soil_type="loam",
    )
    assert reg == {"success": True}

    login = auth.login_user("ramesh@farm.in", "password123")
    assert login["success"] is True
    assert login["user"]["username"] == "ramesh_farmer"
    assert login["user"]["crop_name"] == "wheat"
    assert login["user"]["soil_type"] == "loam"
    assert login["user"]["plant_date"] == "2026-11-15"


def test_auto_context_compression_below_and_above_threshold():
    short_msgs = [
        {"id": i, "sender": "user" if i % 2 else "ai", "content": f"msg {i}"}
        for i in range(1, 7)
    ]
    summary, recent, new_through = context_compression.compress_history_messages(short_msgs)
    assert summary is None
    assert len(recent) == 6
    assert new_through is None

    long_msgs = [
        {"id": i, "sender": "user" if i % 2 else "ai", "content": f"Turn {i}: NPK wheat loam advice"}
        for i in range(1, 16)
    ]
    calls = []

    def fake_summarizer(prior, older):
        calls.append((prior, len(older)))
        return "Summary: Wheat on loam soil, N=50 P=30 K=40."

    summary2, recent2, new_through2 = context_compression.compress_history_messages(
        long_msgs,
        prior_summary=None,
        compressed_through_id=0,
        summarizer=fake_summarizer,
    )
    assert calls == [(None, 7)]
    assert summary2 == "Summary: Wheat on loam soil, N=50 P=30 K=40."
    assert len(recent2) == 8
    assert recent2[0]["id"] == 8
    assert new_through2 == 7


def test_supabase_store_configuration_and_request(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-key")
    assert supabase_store.is_supabase_configured() is True

    with patch("supabase_store.requests.request") as mock_req:
        mock_req.return_value.ok = True
        mock_req.return_value.text = '[{"id": 42}]'
        mock_req.return_value.json.return_value = [{"id": 42}]

        msg_id = supabase_store.save_chat_message_supabase(
            session_id="sess_1",
            user_uuid="uuid_1",
            username="ramesh",
            sender="user",
            content="Check NPK levels",
        )
        assert msg_id == 42
        assert mock_req.call_count >= 2


def test_response_cache_deterministic_key_and_persistence(tmp_path):
    key_a = rate_limit_and_cache.build_response_cache_key(
        model="gemini-3.6-flash",
        prompt="  What   fertilizer for   wheat? ",
        sensor_data={"N": 50, "P": 30, "K": 40, "crop": "Wheat"},
        user_profile={"soil_type": "Loam"},
    )
    key_b = rate_limit_and_cache.build_response_cache_key(
        model="gemini-3.6-flash",
        prompt="what fertilizer for wheat?",
        sensor_data={"crop": "wheat", "K": 40, "P": 30, "N": 50},
        user_profile={"soil_type": "loam"},
    )
    key_diff_data = rate_limit_and_cache.build_response_cache_key(
        model="gemini-3.6-flash",
        prompt="what fertilizer for wheat?",
        sensor_data={"crop": "wheat", "K": 40, "P": 30, "N": 80},
        user_profile={"soil_type": "loam"},
    )
    assert key_a == key_b
    assert key_a != key_diff_data

    db_file = tmp_path / "cache.db"
    cache = rate_limit_and_cache.ResponseCache(str(db_file), ttl_seconds=3600)
    cache.init_db()
    assert cache.get(key_a) is None

    cache.set(key_a, "Apply 110 kg/ha Urea.")
    assert cache.get(key_a) == "Apply 110 kg/ha Urea."

    # Verify SQLite persistence across fresh cache instance
    cache_reloaded = rate_limit_and_cache.ResponseCache(str(db_file), ttl_seconds=3600)
    assert cache_reloaded.get(key_b) == "Apply 110 kg/ha Urea."


def test_rate_limiter_enforces_limit_and_headers():
    limiter = rate_limit_and_cache.RateLimiter()
    r1 = limiter.check("ai_chat", "user_1", limit=2, window_seconds=60)
    r2 = limiter.check("ai_chat", "user_1", limit=2, window_seconds=60)
    r3 = limiter.check("ai_chat", "user_1", limit=2, window_seconds=60)
    other_user = limiter.check("ai_chat", "user_2", limit=2, window_seconds=60)

    assert r1["allowed"] is True and r1["remaining"] == 1
    assert r2["allowed"] is True and r2["remaining"] == 0
    assert r3["allowed"] is False and r3["remaining"] == 0
    assert other_user["allowed"] is True

    hdrs = rate_limit_and_cache.RateLimiter.headers(r3)
    assert hdrs["X-RateLimit-Limit"] == "2"
    assert hdrs["X-RateLimit-Remaining"] == "0"
    assert int(hdrs["Retry-After"]) >= 1
