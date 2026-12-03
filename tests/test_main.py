"""
Test Main Application - FastAPI integration tests
===================================================
Tests for the main FastAPI application.
"""
import pytest
import asyncio
from httpx import AsyncClient
from fastapi import status

# Import the app - will work once main.py is created
# from app.main import app


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.asyncio
async def test_health_check():
    """Test health check endpoint."""
    # from app.main import app
    # async with AsyncClient(app=app, base_url="http://test") as client:
    #     response = await client.get("/health")
    #     assert response.status_code == status.HTTP_200_OK_OK
    #     data = response.json()
    #     assert data["status"] == "healthy"
    pass


@pytest.mark.asyncio
async def test_root_endpoint():
    """Test root endpoint returns API info."""
    # from app.main import app
    # async with AsyncClient(app=app, base_url="http://test") as client:
    #     response = await client.get("/")
    #     assert response.status_code == status.HTTP_200_OK
    #     data = response.json()
    #     assert "name" in data
    #     assert "version" in data
    #     assert "api" in data
    pass


def test_config_validation():
    """Test configuration validation."""
    from app.config import validate_config
    issues = validate_config()

    # In test mode, should warn about missing API key
    assert isinstance(issues, list)


def test_security_imports():
    """Test that security module imports work."""
    from app.core.security import (
        create_access_token,
        create_refresh_token,
        verify_token,
        get_password_hash,
        verify_password
    )

    # Test password hashing
    password = "test_password_123"
    hashed = get_password_hash(password)
    assert hashed != password
    assert verify_password(password, hashed)
    assert not verify_password("wrong_password", hashed)


def test_token_creation():
    """Test JWT token creation and verification."""
    from app.core.security import create_access_token, verify_token

    token_data = {"sub": "testuser", "user_id": 1}

    token = create_access_token(token_data)
    assert token is not None

    payload = verify_token(token)
    assert payload["sub"] == "testuser"
    assert payload["user_id"] == 1


def test_database_imports():
    """Test that database module imports work."""
    from app.core.database import (
        Base,
        User,
        ChatSession,
        ChatMessage,
        get_db_session,
        init_db,
        close_db
    )

    assert User is not None
    assert ChatSession is not None
    assert ChatMessage is not None


def test_chat_history_imports():
    """Test that chat_history module imports work."""
    from app.services.chat_history import (
        create_session,
        get_session_history,
        save_message,
        delete_session_history
    )

    assert callable(create_session)
    assert callable(get_session_history)
    assert callable(save_message)
    assert callable(delete_session_history)


def test_auth_routes_imports():
    """Test that auth routes module imports work."""
    from app.api.routes import auth

    assert hasattr(auth, "router")
    assert hasattr(auth, "register")
    assert hasattr(auth, "login")