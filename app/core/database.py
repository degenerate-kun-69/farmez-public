"""
Database Module - SQLAlchemy database initialization and models
==============================================================
Provides database connection, session management, and ORM models.
"""
from contextlib import contextmanager
from typing import Generator, Optional
import os
import logging

from sqlalchemy import create_engine, Column, Integer, String, DateTime, Boolean, Text, ForeignKey, func
from sqlalchemy.orm import sessionmaker, Session, declarative_base, relationship
from sqlalchemy.pool import StaticPool

from app.config import get_config

logger = logging.getLogger(__name__)

# Configuration
config = get_config()
DATABASE_URL = config.database.url

# Create engine
if DATABASE_URL.startswith("sqlite"):
    # SQLite specific configuration
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=config.database.echo
    )
else:
    # PostgreSQL / other databases
    engine = create_engine(
        DATABASE_URL,
        pool_pre_ping=True,
        pool_recycle=3600,
        echo=config.database.echo
    )

# Session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class for models
Base = declarative_base()


# ============================================================
# ORM Models
# ============================================================

class User(Base):
    """User model for authentication."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(100), nullable=True)
    is_active = Column(Boolean, default=True)
    is_superuser = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    last_login = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    chat_sessions = relationship("ChatSession", back_populates="user", cascade="all, delete-orphan")
    chat_messages = relationship("ChatMessage", back_populates="user", cascade="all, delete-orphan")


class ChatSession(Base):
    """Chat session model for conversation tracking."""
    __tablename__ = "chat_sessions"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(64), unique=True, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(200), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    is_active = Column(Boolean, default=True)

    # Relationships
    user = relationship("User", back_populates="chat_sessions")
    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan")


class ChatMessage(Base):
    """Chat message model for message history."""
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    role = Column(String(20), nullable=False)  # "user", "assistant", "system"
    content = Column(Text, nullable=False)
    # JSON fields for structured data (advisory data, node states, etc.)
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    session = relationship("ChatSession", back_populates="messages")
    user = relationship("User", back_populates="chat_messages")


class AdvisoryRequest(Base):
    """Advisory request log for analytics."""
    __tablename__ = "advisory_requests"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    session_id = Column(String(64), index=True, nullable=True)
    query = Column(Text, nullable=False)
    crop = Column(String(50), nullable=True)
    stage = Column(String(50), nullable=True)
    soil_type = Column(String(50), nullable=True)
    response_summary = Column(Text, nullable=True)
    execution_time_ms = Column(Integer, nullable=True)
    nodes_executed = Column(Text, nullable=True)  # JSON array
    warnings = Column(Text, nullable=True)  # JSON array
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    user = relationship("User")


# ============================================================
# Database Initialization
# ============================================================

def init_db() -> None:
    """Initialize database tables."""
    try:
        Base.metadata.create_all(bind=engine)
        logger.info("Database tables created/verified successfully")
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        raise


def close_db() -> None:
    """Close database connections."""
    try:
        engine.dispose()
        logger.info("Database connections closed")
    except Exception as e:
        logger.error(f"Database close error: {e}")


@contextmanager
def get_db_session() -> Generator[Session, None, None]:
    """
    Get a database session.

    Usage:
        with get_db_session() as db:
            user = db.query(User).first()

    Yields:
        SQLAlchemy Session
    """
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency for database session.

    Usage:
        @app.get("/users/")
        def get_users(db: Session = Depends(get_db)):
            return db.query(User).all()
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ============================================================
# Helper Functions
# ============================================================

def get_user_by_id(db: Session, user_id: int) -> Optional[User]:
    """Get user by ID."""
    return db.query(User).filter(User.id == user_id).first()


def get_user_by_username(db: Session, username: str) -> Optional[User]:
    """Get user by username."""
    return db.query(User).filter(User.username == username).first()


def get_user_by_email(db: Session, email: str) -> Optional[User]:
    """Get user by email."""
    return db.query(User).filter(User.email == email).first()


def create_user(
    db: Session,
    username: str,
    email: str,
    hashed_password: str,
    full_name: Optional[str] = None
) -> User:
    """Create a new user."""
    user = User(
        username=username,
        email=email,
        hashed_password=hashed_password,
        full_name=full_name
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def create_chat_session(
    db: Session,
    session_id: str,
    user_id: int,
    title: Optional[str] = None
) -> ChatSession:
    """Create a new chat session."""
    session = ChatSession(
        session_id=session_id,
        user_id=user_id,
        title=title or f"Session {session_id[:8]}"
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def get_chat_session(db: Session, session_id: str, user_id: int) -> Optional[ChatSession]:
    """Get chat session by ID and user."""
    return db.query(ChatSession).filter(
        ChatSession.session_id == session_id,
        ChatSession.user_id == user_id
    ).first()


def add_chat_message(
    db: Session,
    session_id: int,
    user_id: int,
    role: str,
    content: str,
    metadata: Optional[dict] = None
) -> ChatMessage:
    """Add a message to chat history."""
    import json

    message = ChatMessage(
        session_id=session_id,
        user_id=user_id,
        role=role,
        content=content,
        metadata_json=json.dumps(metadata) if metadata else None
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return message


def get_session_messages(db: Session, session_id: int, limit: int = 100) -> list[ChatMessage]:
    """Get messages for a session."""
    return db.query(ChatMessage).filter(
        ChatMessage.session_id == session_id
    ).order_by(ChatMessage.created_at.asc()).limit(limit).all()


def log_advisory_request(
    db: Session,
    user_id: Optional[int],
    session_id: Optional[str],
    query: str,
    crop: Optional[str],
    stage: Optional[str],
    soil_type: Optional[str],
    response_summary: Optional[str],
    execution_time_ms: Optional[int],
    nodes_executed: Optional[list],
    warnings: Optional[list]
) -> AdvisoryRequest:
    """Log an advisory request for analytics."""
    import json

    request_log = AdvisoryRequest(
        user_id=user_id,
        session_id=session_id,
        query=query,
        crop=crop,
        stage=stage,
        soil_type=soil_type,
        response_summary=response_summary,
        execution_time_ms=execution_time_ms,
        nodes_executed=json.dumps(nodes_executed) if nodes_executed else None,
        warnings=json.dumps(warnings) if warnings else None
    )
    db.add(request_log)
    db.commit()
    db.refresh(request_log)
    return request_log