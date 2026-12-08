"""
Auto-Context Compression Helper
===============================
Compresses older chat history turns into a rolling factual summary once
uncompressed messages exceed message or character thresholds, persisting the
summary so future turns use [compressed_summary + recent_messages].
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

KEEP_RECENT_MESSAGES = 8
COMPRESS_TRIGGER_MESSAGES = 12
COMPRESS_TRIGGER_CHARS = 5000


def deterministic_fallback_summary(
    prior_summary: Optional[str],
    older_messages: List[Dict[str, Any]],
) -> str:
    """Create a compact extractive summary without requiring an LLM call."""
    lines: List[str] = []
    if prior_summary and prior_summary.strip():
        lines.append(prior_summary.strip())

    for msg in older_messages:
        sender = "Farmer" if msg.get("sender") == "user" else "Advisor"
        snippet = " ".join(str(msg.get("content", "")).split())[:180]
        if snippet:
            lines.append(f"{sender}: {snippet}")

    combined = "\n".join(lines)
    return combined[-2400:]


def compress_history_messages(
    all_messages: List[Dict[str, Any]],
    prior_summary: Optional[str] = None,
    compressed_through_id: int = 0,
    summarizer: Optional[Callable[[Optional[str], List[Dict[str, Any]]], Optional[str]]] = None,
    keep_recent: int = KEEP_RECENT_MESSAGES,
    trigger_messages: int = COMPRESS_TRIGGER_MESSAGES,
    trigger_chars: int = COMPRESS_TRIGGER_CHARS,
) -> Tuple[Optional[str], List[Dict[str, Any]], Optional[int]]:
    """
    Compress older messages beyond `keep_recent` when thresholds are exceeded.

    Returns:
        (summary_text, recent_messages, new_compressed_through_id_if_updated)
    """
    uncompressed = [
        m for m in all_messages if int(m.get("id", 0) or 0) > compressed_through_id
    ]
    total_chars = sum(len(str(m.get("content", ""))) for m in uncompressed)

    should_compress = len(uncompressed) > trigger_messages or (
        len(uncompressed) > keep_recent and total_chars > trigger_chars
    )
    if not should_compress:
        return prior_summary, uncompressed, None

    split_idx = max(0, len(uncompressed) - keep_recent)
    older = uncompressed[:split_idx]
    recent = uncompressed[split_idx:]
    if not older:
        return prior_summary, uncompressed, None

    llm_summary: Optional[str] = None
    if summarizer is not None:
        try:
            llm_summary = summarizer(prior_summary, older)
        except Exception as exc:
            logger.warning(f"LLM context summarization failed, using extractive fallback: {exc}")

    new_summary = (llm_summary or "").strip() or deterministic_fallback_summary(prior_summary, older)
    new_through_id = int(older[-1].get("id", 0) or 0)
    return new_summary, recent, new_through_id
