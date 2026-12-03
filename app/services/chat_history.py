"""
Chat History Service - SQLite persistence for chat conversations
===============================================================
Provides async-compatible chat history operations for the FastAPI app.
"""
from typing import Optional, List, Dict, Any
import uuid
import json
import logging
from datetime import datetime

from app.core.database import (
    get_db_session,
    ChatSession,
    ChatMessage,
    User,
    create_chat_session,
    get_chat_session,
    add_chat_message,
    get_session_messages,
    log_advisory_request
)

logger = logging.getLogger(__name__)


async def create_session(user_id: int, title: Optional[str] = None) -> str:
    """
    Create a new chat session.

    Args:
        user_id: User's database ID
        title: Optional session title

    Returns:
        Session ID string
    """
    session_id = f"{user_id}-{uuid.uuid4().hex[:12]}"

    with get_db_session() as db:
        create_chat_session(db, session_id, user_id, title)

    logger.info(f"Created chat session: {session_id} for user {user_id}")
    return session_id


async def get_session_history(session_id: str, user_id: int) -> Optional[List[Dict[str, Any]]]:
    """
    Get chat history for a session.

    Args:
        session_id: Session identifier
        user_id: User's database ID (for authorization)

    Returns:
        List of message dictionaries or None if not found
    """
    with get_db_session() as db:
        session = get_chat_session(db, session_id, user_id)
        if not session:
            return None

        messages = get_session_messages(db, session.id)

        return [
            {
                "id": msg.id,
                "role": msg.role,
                "content": msg.content,
                "metadata": json.loads(msg.metadata_json) if msg.metadata_json else None,
                "timestamp": msg.created_at.isoformat() if msg.created_at else None
            }
            for msg in messages
        ]


async def save_message(
    session_id: str,
    user_id: int,
    role: str,
    content: str,
    metadata: Optional[Dict[str, Any]] = None
) -> Optional[int]:
    """
    Save a message to chat history.

    Args:
        session_id: Session identifier
        user_id: User's database ID
        role: Message role ("user", "assistant", "system")
        content: Message content
        metadata: Optional structured metadata

    Returns:
        Message ID if successful, None otherwise
    """
    with get_db_session() as db:
        session = get_chat_session(db, session_id, user_id)
        if not session:
            logger.warning(f"Session not found: {session_id} for user {user_id}")
            return None

        message = add_chat_message(db, session.id, user_id, role, content, metadata)
        return message.id


async def delete_session_history(session_id: str, user_id: int) -> bool:
    """
    Delete a chat session and all its messages.

    Args:
        session_id: Session identifier
        user_id: User's database ID (for authorization)

    Returns:
        True if deleted, False if not found
    """
    from app.core.database import get_db_session as get_db

    with get_db() as db:
        session = get_chat_session(db, session_id, user_id)
        if not session:
            return False

        db.delete(session)
        db.commit()
        logger.info(f"Deleted chat session: {session_id} for user {user_id}")
        return True


async def list_user_sessions(user_id: int, limit: int = 50) -> List[Dict[str, Any]]:
    """
    List all chat sessions for a user.

    Args:
        user_id: User's database ID
        limit: Maximum number of sessions to return

    Returns:
        List of session summaries
    """
    with get_db_session() as db:
        sessions = db.query(ChatSession).filter(
            ChatSession.user_id == user_id
        ).order_by(ChatSession.updated_at.desc()).limit(limit).all()

        return [
            {
                "session_id": s.session_id,
                "title": s.title,
                "created_at": s.created_at.isoformat() if s.created_at else None,
                "updated_at": s.updated_at.isoformat() if s.updated_at else None,
                "is_active": s.is_active,
                "message_count": len(s.messages)
            }
            for s in sessions
        ]


async def update_session_title(session_id: str, user_id: int, title: str) -> bool:
    """
    Update session title.

    Args:
        session_id: Session identifier
        user_id: User's database ID
        title: New title

    Returns:
        True if updated, False if not found
    """
    with get_db_session() as db:
        session = get_chat_session(db, session_id, user_id)
        if not session:
            return False

        session.title = title
        db.commit()
        return True


async def log_advisory(
    user_id: int,
    session_id: str,
    query: str,
    crop: Optional[str],
    stage: Optional[str],
    soil_type: Optional[str],
    response_summary: Optional[str],
    execution_time_ms: Optional[int],
    nodes_executed: Optional[List[str]],
    warnings: Optional[List[str]]
) -> Optional[int]:
    """
    Log an advisory request for analytics.

    Args:
        user_id: User's database ID
        session_id: Session identifier
        query: User's original query
        crop: Crop name
        stage: Growth stage
        soil_type: Soil type
        response_summary: Summary of the advisory response
        execution_time_ms: Pipeline execution time
        nodes_executed: List of node names executed
        warnings: List of warnings generated

    Returns:
        Request log ID if successful
    """
    with get_db_session() as db:
        request_log = log_advisory_request(
            db=db,
            user_id=user_id,
            session_id=session_id,
            query=query,
            crop=crop,
            stage=stage,
            soil_type=soil_type,
            response_summary=response_summary,
            execution_time_ms=execution_time_ms,
            nodes_executed=nodes_executed,
            warnings=warnings
        )
        return request_log.id


async def get_user_stats(user_id: int) -> Dict[str, Any]:
    """
    Get user statistics.

    Args:
        user_id: User's database ID

    Returns:
        Dictionary with user stats
    """
    with get_db_session() as db:
        session_count = db.query(ChatSession).filter(ChatSession.user_id == user_id).count()
        message_count = db.query(ChatMessage).filter(ChatMessage.user_id == user_id).count()
        advisory_count = db.query(AdvisoryRequest).filter(AdvisoryRequest.user_id == user_id).count()

        return {
            "total_sessions": session_count,
            "total_messages": message_count,
            "total_advisories": advisory_count
        }