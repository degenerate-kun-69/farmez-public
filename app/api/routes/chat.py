"""
Chat API Routes - Streaming chat with LangGraph orchestration
=============================================================
Provides /api/chat endpoints for conversational advisory with SSE streaming.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List, AsyncGenerator
import json
import logging
import uuid
from datetime import datetime

from app.core.security import get_current_user
from app.services.chat_history import (
    create_session,
    get_session_history,
    save_message,
    list_user_sessions,
    update_session_title,
    delete_session_history
)
from app.config import config

logger = logging.getLogger(__name__)
router = APIRouter()


# Request/Response Models
class ChatRequest(BaseModel):
    """Chat message request."""
    message: str = Field(..., min_length=1, max_length=5000, description="User message")
    session_id: Optional[str] = Field(None, description="Existing session ID (optional)")
    stream: bool = Field(True, description="Enable SSE streaming")


class ChatResponse(BaseModel):
    """Non-streaming chat response."""
    response: str
    session_id: str
    advisory_data: Optional[Dict[str, Any]] = None


class SessionCreateRequest(BaseModel):
    """Create new chat session request."""
    title: Optional[str] = Field(None, description="Session title")
    initial_message: Optional[str] = Field(None, description="First message to send")


class SessionResponse(BaseModel):
    """Chat session response."""
    session_id: str
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: int


class SessionListResponse(BaseModel):
    """List of user sessions."""
    sessions: List[SessionResponse]


class MessageResponse(BaseModel):
    """Chat message response."""
    id: int
    role: str
    content: str
    created_at: datetime
    advisory_data: Optional[Dict[str, Any]] = None


# Dependency to get the advisory graph
async def get_advisory_graph(request: Request):
    """Get the compiled LangGraph from app state."""
    if not hasattr(request.app.state, 'advisory_graph') or request.app.state.advisory_graph is None:
        raise HTTPException(status_code=503, detail="Advisory graph not initialized")
    return request.app.state.advisory_graph


def format_sse(data: dict, event: str = None) -> str:
    """Format data as Server-Sent Event."""
    lines = []
    if event:
        lines.append(f"event: {event}")
    lines.append(f"data: {json.dumps(data)}")
    lines.append("")  # Empty line to end event
    return "\n".join(lines)


async def stream_advisory_execution(
    graph,
    initial_state: dict,
    session_id: str,
    user_id: int
) -> AsyncGenerator[str, None]:
    """
    Stream LangGraph execution with SSE.

    Yields events for each node execution and final result.
    """
    config = {"configurable": {"thread_id": session_id}}

    try:
        # Send initial event
        yield format_sse({
            "type": "start",
            "session_id": session_id,
            "message": "Starting advisory pipeline..."
        }, event="start")

        # Execute graph with streaming
        async for chunk in graph.astream(initial_state, config=config, stream_mode="updates"):
            # chunk is a dict with node name as key and state update as value
            for node_name, state_update in chunk.items():
                # Send node execution event
                yield format_sse({
                    "type": "node",
                    "node": node_name,
                    "session_id": session_id,
                    "timestamp": datetime.utcnow().isoformat(),
                    "state_keys": list(state_update.keys())
                }, event="node")

                # If this is the final advisory agent, stream the advisory text
                if node_name == "advisory_agent" and "final_advisory" in state_update:
                    advisory_text = state_update["final_advisory"]
                    # Stream advisory in chunks for better UX
                    words = advisory_text.split()
                    for i in range(0, len(words), 10):
                        chunk_text = " ".join(words[i:i+10])
                        yield format_sse({
                            "type": "advisory_chunk",
                            "session_id": session_id,
                            "content": chunk_text + " ",
                            "is_complete": i + 10 >= len(words)
                        }, event="advisory")

        # Get final state
        final_state = await graph.aget_state(config)

        # Send completion event
        yield format_sse({
            "type": "complete",
            "session_id": session_id,
            "final_state": {
                "sensor_context": final_state.values.get("sensor_context"),
                "crop_requirement": final_state.values.get("crop_requirement"),
                "deficiency_summary": final_state.values.get("deficiency_summary"),
                "fertilizer_recommendations": final_state.values.get("fertilizer_recommendations"),
                "timing_advice": final_state.values.get("timing_advice"),
                "final_advisory": final_state.values.get("final_advisory"),
                "human_review": final_state.values.get("human_review"),
                "error": final_state.values.get("error")
            }
        }, event="complete")

    except Exception as e:
        logger.exception(f"Streaming execution failed for session {session_id}")
        yield format_sse({
            "type": "error",
            "session_id": session_id,
            "error": str(e)
        }, event="error")


@router.post("", response_model=ChatResponse)
async def chat_endpoint(
    request: ChatRequest,
    current_user: dict = Depends(get_current_user),
    graph=Depends(get_advisory_graph)
):
    """
    Send a chat message and get advisory response.

    Supports both streaming (SSE) and non-streaming modes.
    """
    user_id = current_user["user_id"]

    # Get or create session
    if request.session_id:
        session_id = request.session_id
        # Verify session belongs to user
        history = await get_session_history(session_id, user_id)
        if not history:
            raise HTTPException(status_code=404, detail="Session not found")
    else:
        # Create new session
        session = await create_session(user_id, request.message[:50] if request.message else "New Chat")
        session_id = session["session_id"]

    if request.stream:
        # Return streaming response
        initial_state = {
            "user_query": request.message,
            "current_node": "supervisor",
            "session_id": session_id,
            "user_id": user_id
        }

        return StreamingResponse(
            stream_advisory_execution(graph, initial_state, session_id, user_id),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no"  # Disable nginx buffering
            }
        )

    # Non-streaming mode
    try:
        initial_state = {
            "user_query": request.message,
            "current_node": "supervisor",
            "session_id": session_id,
            "user_id": user_id
        }

        config = {"configurable": {"thread_id": session_id}}
        result = await graph.ainvoke(initial_state, config=config)

        # Save messages to history
        await save_message(session_id, "user", request.message)
        await save_message(
            session_id,
            "assistant",
            result.get("final_advisory", "No advisory generated"),
            advisory_data={
                "sensor_context": result.get("sensor_context"),
                "crop_requirement": result.get("crop_requirement"),
                "deficiency_summary": result.get("deficiency_summary"),
                "fertilizer_recommendations": result.get("fertilizer_recommendations"),
                "timing_advice": result.get("timing_advice")
            }
        )

        return ChatResponse(
            response=result.get("final_advisory", "No advisory generated"),
            session_id=session_id,
            advisory_data={
                "sensor_context": result.get("sensor_context"),
                "crop_requirement": result.get("crop_requirement"),
                "deficiency_summary": result.get("deficiency_summary"),
                "fertilizer_recommendations": result.get("fertilizer_recommendations"),
                "timing_advice": result.get("timing_advice")
            }
        )

    except Exception as e:
        logger.exception(f"Chat execution failed: {e}")
        raise HTTPException(status_code=500, detail=f"Advisory generation failed: {str(e)}")


@router.post("/sessions", response_model=SessionResponse)
async def create_chat_session(
    request: SessionCreateRequest,
    current_user: dict = Depends(get_current_user)
):
    """Create a new chat session."""
    user_id = current_user["user_id"]

    title = request.title or "New Chat"
    if request.initial_message:
        title = request.initial_message[:50]

    session = await create_session(user_id, title)

    # If initial message provided, send it
    if request.initial_message:
        # This would trigger the advisory pipeline
        pass

    return SessionResponse(
        session_id=session["session_id"],
        title=session["title"],
        created_at=session["created_at"],
        updated_at=session["updated_at"],
        message_count=session["message_count"]
    )


@router.get("/sessions", response_model=SessionListResponse)
async def list_chat_sessions(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(get_current_user)
):
    """List all chat sessions for the current user."""
    user_id = current_user["user_id"]
    sessions = await list_user_sessions(user_id, limit, offset)

    return SessionListResponse(
        sessions=[
            SessionResponse(
                session_id=s["session_id"],
                title=s["title"],
                created_at=s["created_at"],
                updated_at=s["updated_at"],
                message_count=s["message_count"]
            )
            for s in sessions
        ]
    )


@router.get("/sessions/{session_id}", response_model=List[MessageResponse])
async def get_chat_session_history(
    session_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Get message history for a specific session."""
    user_id = current_user["user_id"]
    history = await get_session_history(session_id, user_id)

    if not history:
        raise HTTPException(status_code=404, detail="Session not found")

    return [
        MessageResponse(
            id=msg["id"],
            role=msg["role"],
            content=msg["content"],
            created_at=msg["created_at"],
            advisory_data=msg.get("advisory_data")
        )
        for msg in history
    ]


@router.patch("/sessions/{session_id}")
async def update_chat_session(
    session_id: str,
    title: str = Query(..., min_length=1, max_length=100),
    current_user: dict = Depends(get_current_user)
):
    """Update session title."""
    user_id = current_user["user_id"]

    success = await update_session_title(session_id, user_id, title)
    if not success:
        raise HTTPException(status_code=404, detail="Session not found")

    return {"session_id": session_id, "title": title, "updated": True}


@router.delete("/sessions/{session_id}")
async def delete_chat_session(
    session_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Delete a chat session and all its messages."""
    user_id = current_user["user_id"]

    success = await delete_session_history(session_id, user_id)
    if not success:
        raise HTTPException(status_code=404, detail="Session not found")

    return {"session_id": session_id, "deleted": True}