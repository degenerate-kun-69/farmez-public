"""
Error Handler Node - Handles pipeline errors gracefully
=======================================================
Provides user-friendly error messages and recovery options.
"""
from typing import Dict, Any
import logging

from app.agents.state import AdvisoryState, set_error_state

logger = logging.getLogger(__name__)


async def error_handler_node(state: AdvisoryState) -> AdvisoryState:
    """
    Error handler node - processes errors from any pipeline node.

    This node:
    1. Logs the error with context
    2. Generates a user-friendly error message
    3. Suggests recovery actions
    4. Returns final state with error info (no further nodes)
    """
    logger.info(f"Error handler processing session {state.get('session_id', 'unknown')}")

    try:
        error = state.get("error", "Unknown error")
        error_node = state.get("error_node", "unknown")
        user_query = state.get("user_query", "")
        session_id = state.get("session_id", "unknown")

        logger.error(f"Pipeline error in {error_node} for session {session_id}: {error}")
        logger.debug(f"User query: {user_query}")

        # Generate user-friendly error message based on error node
        friendly_message = _generate_friendly_error(error, error_node, user_query)

        # Update state with friendly error message
        state["error"] = friendly_message
        state["final_advisory"] = None  # Clear any partial advisory

        # No next node - this is terminal
        state["current_node"] = "error_handler"
        state["next_node"] = None

        return state

    except Exception as e:
        logger.exception("Error handler node failed")
        # Last resort - return state with generic error
        state["error"] = f"System error: {str(e)}"
        state["current_node"] = "error_handler"
        state["next_node"] = None
        return state


def _generate_friendly_error(error: str, error_node: str, user_query: str) -> str:
    """Generate user-friendly error message based on context."""

    # Node-specific error messages
    node_messages = {
        "supervisor": "I couldn't understand your request. Please try rephrasing your question.",
        "sensor_agent": "I couldn't parse your soil and crop data. Please check your input format.",
        "crop_agent": "I couldn't find requirements for that crop and growth stage combination.",
        "deficiency_agent": "I couldn't analyze the nutrient deficiency. Please check your soil test values.",
        "selection_agent": "I couldn't find suitable fertilizers for your soil conditions.",
        "quantity_agent": "I couldn't calculate the fertilizer quantities. Please verify your area and soil data.",
        "timing_agent": "I couldn't determine the best application timing. Weather data may be unavailable.",
        "advisory_agent": "I couldn't generate the final advisory. Please try again.",
        "human_review": "The advisory requires human review but couldn't be processed.",
    }

    base_message = node_messages.get(error_node, "An error occurred while processing your request.")

    # Add specific error details if helpful
    error_lower = error.lower()
    if "api key" in error_lower or "authentication" in error_lower:
        return "Service authentication failed. Please contact support."
    elif "rate limit" in error_lower or "quota" in error_lower:
        return "Service temporarily unavailable due to high demand. Please try again in a moment."
    elif "network" in error_lower or "connection" in error_lower or "timeout" in error_lower:
        return "Network error. Please check your connection and try again."
    elif "not found" in error_lower or "invalid" in error_lower:
        return f"{base_message} Details: {error}"
    elif "validation" in error_lower:
        return f"Input validation failed. Please check your data format. Details: {error}"

    # Default: return base message with error detail
    return f"{base_message} Details: {error}"


async def error_recovery_suggestions(state: AdvisoryState) -> list:
    """Generate recovery suggestions based on error context."""
    error_node = state.get("error_node", "unknown")
    suggestions = []

    if error_node == "sensor_agent":
        suggestions = [
            "Use format: crop, stage, soil_type, N=value, P=value, K=value, pH=value",
            "Example: wheat, vegetative, loam, N=50, P=30, K=40, pH=6.5",
            "Include city for weather: city=Delhi"
        ]
    elif error_node == "crop_agent":
        suggestions = [
            "Check crop name spelling (e.g., 'wheat', 'rice', 'cotton')",
            "Valid stages: seedling, vegetative, flowering, fruiting, maturity",
            "Try a different crop or stage combination"
        ]
    elif error_node in ["deficiency_agent", "selection_agent", "quantity_agent"]:
        suggestions = [
            "Verify soil test values are in kg/ha",
            "Check pH is between 4.0 and 9.0",
            "Ensure N, P, K values are reasonable for your region"
        ]
    elif error_node == "timing_agent":
        suggestions = [
            "Check city name for weather data",
            "Try without city for general timing advice",
            "Ensure internet connection for weather API"
        ]
    else:
        suggestions = [
            "Try rephrasing your request",
            "Check all required fields are provided",
            "Contact support if the problem persists"
        ]

    return suggestions