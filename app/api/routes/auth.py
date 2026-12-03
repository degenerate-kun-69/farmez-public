"""
Auth API Routes - JWT-based authentication for FastAPI
========================================================
Provides /api/auth endpoints for registration, login, and token management.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, Field, EmailStr
from typing import Optional, Dict, Any
from datetime import datetime, timedelta
import logging

from app.core.security import (
    create_access_token,
    create_refresh_token,
    verify_token,
    get_password_hash,
    verify_password,
    get_current_user,
    ACCESS_TOKEN_EXPIRE_MINUTES,
    REFRESH_TOKEN_EXPIRE_DAYS
)
from app.core.database import get_db_session
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)
router = APIRouter()

# OAuth2 scheme for token authentication
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


# Request/Response Models
class UserRegister(BaseModel):
    username: str = Field(..., min_length=3, max_length=50, pattern="^[a-zA-Z0-9_]+$")
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=100)
    full_name: Optional[str] = Field(default=None, max_length=100)


class UserLogin(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: Dict[str, Any]


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class UserResponse(BaseModel):
    user_id: int
    username: str
    email: str
    full_name: Optional[str]
    created_at: datetime
    is_active: bool


class MessageResponse(BaseModel):
    message: str


# In-memory user store for demo (replace with DB in production)
# In production, use the database models from app/core/database.py
_users_db = {}


def get_user_by_username(username: str) -> Optional[dict]:
    """Get user by username from database."""
    from app.core.database import User
    db = next(get_db_session())
    try:
        user = db.query(User).filter(User.username == username).first()
        if user:
            return {
                "user_id": user.id,
                "username": user.username,
                "email": user.email,
                "full_name": user.full_name,
                "hashed_password": user.hashed_password,
                "is_active": user.is_active,
                "created_at": user.created_at
            }
        return None
    finally:
        db.close()


def get_user_by_email(email: str) -> Optional[dict]:
    """Get user by email from database."""
    from app.core.database import User
    db = next(get_db_session())
    try:
        user = db.query(User).filter(User.email == email).first()
        if user:
            return {
                "user_id": user.id,
                "username": user.username,
                "email": user.email,
                "full_name": user.full_name,
                "hashed_password": user.hashed_password,
                "is_active": user.is_active,
                "created_at": user.created_at
            }
        return None
    finally:
        db.close()


def create_user_db(username: str, email: str, hashed_password: str, full_name: Optional[str] = None) -> dict:
    """Create user in database."""
    from app.core.database import User
    db = next(get_db_session())
    try:
        user = User(
            username=username,
            email=email,
            hashed_password=hashed_password,
            full_name=full_name,
            is_active=True
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return {
            "user_id": user.id,
            "username": user.username,
            "email": user.email,
            "full_name": user.full_name,
            "hashed_password": user.hashed_password,
            "is_active": user.is_active,
            "created_at": user.created_at
        }
    except Exception as e:
        db.rollback()
        raise
    finally:
        db.close()


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(user_data: UserRegister):
    """
    Register a new user.

    Returns access and refresh tokens on successful registration.
    """
    # Check if username exists
    if get_user_by_username(user_data.username):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already registered"
        )

    # Check if email exists
    if get_user_by_email(user_data.email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )

    # Hash password and create user
    hashed_password = get_password_hash(user_data.password)

    try:
        user = create_user_db(
            username=user_data.username,
            email=user_data.email,
            hashed_password=hashed_password,
            full_name=user_data.full_name
        )
    except Exception as e:
        logger.exception("User creation failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create user"
        )

    # Generate tokens
    access_token = create_access_token(data={"sub": user["username"], "user_id": user["user_id"]})
    refresh_token = create_refresh_token(data={"sub": user["username"], "user_id": user["user_id"]})

    logger.info(f"New user registered: {user['username']} (ID: {user['user_id']})")

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user={
            "user_id": user["user_id"],
            "username": user["username"],
            "email": user["email"],
            "full_name": user["full_name"]
        }
    )


@router.post("/login", response_model=TokenResponse)
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    """
    Login with username and password (OAuth2 compatible).

    Returns access and refresh tokens.
    """
    user = get_user_by_username(form_data.username)

    if not user or not verify_password(form_data.password, user["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated"
        )

    # Generate tokens
    access_token = create_access_token(data={"sub": user["username"], "user_id": user["user_id"]})
    refresh_token = create_refresh_token(data={"sub": user["username"], "user_id": user["user_id"]})

    logger.info(f"User logged in: {user['username']} (ID: {user['user_id']})")

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user={
            "user_id": user["user_id"],
            "username": user["username"],
            "email": user["email"],
            "full_name": user["full_name"]
        }
    )


@router.post("/login/json", response_model=TokenResponse)
async def login_json(credentials: UserLogin):
    """
    Login with JSON body (alternative to form data).

    Returns access and refresh tokens.
    """
    user = get_user_by_username(credentials.username)

    if not user or not verify_password(credentials.password, user["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password"
        )

    if not user["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated"
        )

    access_token = create_access_token(data={"sub": user["username"], "user_id": user["user_id"]})
    refresh_token = create_refresh_token(data={"sub": user["username"], "user_id": user["user_id"]})

    logger.info(f"User logged in (JSON): {user['username']} (ID: {user['user_id']})")

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user={
            "user_id": user["user_id"],
            "username": user["username"],
            "email": user["email"],
            "full_name": user["full_name"]
        }
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(request: RefreshTokenRequest):
    """
    Refresh access token using refresh token.

    Returns new access and refresh tokens.
    """
    try:
        payload = verify_token(request.refresh_token, token_type="refresh")
        username = payload.get("sub")
        user_id = payload.get("user_id")

        if not username:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token"
            )

        # Verify user still exists and is active
        user = get_user_by_username(username)
        if not user or not user["is_active"]:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or deactivated"
            )

        # Generate new tokens
        access_token = create_access_token(data={"sub": username, "user_id": user_id})
        new_refresh_token = create_refresh_token(data={"sub": username, "user_id": user_id})

        return TokenResponse(
            access_token=access_token,
            refresh_token=new_refresh_token,
            expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user={
                "user_id": user["user_id"],
                "username": user["username"],
                "email": user["email"],
                "full_name": user["full_name"]
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Token refresh failed")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token"
        )


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(current_user: dict = Depends(get_current_user)):
    """
    Get current authenticated user information.

    Requires valid access token in Authorization header.
    """
    user = get_user_by_username(current_user["username"])
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )

    return UserResponse(
        user_id=user["user_id"],
        username=user["username"],
        email=user["email"],
        full_name=user["full_name"],
        created_at=user["created_at"],
        is_active=user["is_active"]
    )


@router.post("/logout", response_model=MessageResponse)
async def logout(current_user: dict = Depends(get_current_user)):
    """
    Logout current user.

    Note: With stateless JWT, this is a no-op server-side.
    Client should discard tokens.
    """
    logger.info(f"User logged out: {current_user['username']}")
    return MessageResponse(message="Successfully logged out")


@router.delete("/account", response_model=MessageResponse)
async def delete_account(current_user: dict = Depends(get_current_user)):
    """
    Delete current user's account.

    This action is irreversible.
    """
    from app.core.database import User
    db = next(get_db_session())
    try:
        user = db.query(User).filter(User.id == current_user["user_id"]).first()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )

        db.delete(user)
        db.commit()

        logger.info(f"User account deleted: {current_user['username']} (ID: {current_user['user_id']})")
        return MessageResponse(message="Account deleted successfully")
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.exception("Account deletion failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete account"
        )
    finally:
        db.close()