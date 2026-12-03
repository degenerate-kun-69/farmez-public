"""
Supervisor Agent Node - Entry point and routing for the advisory pipeline
=========================================================================
Validates input, determines pipeline entry point, handles errors.
"""
from typing import Dict, Any
import logging

from app.agents.state import AdvisoryState, create_initial_state, advance_node, set_error_state
from app.services.gemini_client import create_gemini_llm_for_agent

logger = logging.getLogger(__name__)


async def supervisor_node(state: AdvisoryState) -> AdvisoryState:
    """
    Supervisor node - validates input and routes to the first agent.

    This is the entry point for all advisory requests. It:
    1. Validates the user query is present
    2. Checks for existing pipeline state (for resume capability)
    3. Routes to sensor_agent as the first pipeline step
    4. Handles any errors by routing to error_handler
    """
    logger.info(f"Supervisor processing session {state.get('session_id', 'unknown')}")

    try:
        # Check for existing error
        if state.get("error"):
            logger.warning(f"Supervisor found existing error: {state['error']}")
            return advance_node(state, "error_handler")

        # Validate required input
        user_query = state.get("user_query", "").strip()
        if not user_query:
            return set_error_state(state, "Empty user query provided", "supervisor")

        # Check if we're resuming from a previous state
        current_node = state.get("current_node", "supervisor")

        # If already past supervisor, continue from where we left off
        if current_node != "supervisor":
            logger.info(f"Resuming from node: {current_node}")
            return state

        # Validate structured input if provided
        structured_input = state.get("structured_input")
        if structured_input:
            required_fields = ["crop", "stage", "soil_type", "N", "P", "K", "pH"]
            missing = [f for f in required_fields if f not in structured_input]
            if missing:
                logger.warning(f"Structured input missing fields: {missing}")
                # Not an error - sensor_agent will parse from user_query

        # Route to sensor_agent as the first pipeline step
        logger.info("Routing to sensor_agent")
        return advance_node(state, "sensor_agent")

    except Exception as e:
        logger.exception("Supervisor node failed")
        return set_error_state(state, f"Supervisor error: {str(e)}", "supervisor")


async def supervisor_node_with_llm(state: AdvisoryState) -> AdvisoryState:
    """
    Alternative supervisor using LLM for complex routing decisions.

    Use this if you need the LLM to:
    - Classify query type
    - Determine which agents to invoke
    - Handle multi-turn conversations
    """
    logger.info(f"LLM Supervisor processing session {state.get('session_id', 'unknown')}")

    try:
        # Check for existing error
        if state.get("error"):
            return advance_node(state, "error_handler")

        user_query = state.get("user_query", "").strip()
        if not user_query:
            return set_error_state(state, "Empty user query provided", "supervisor")

        # For now, simple routing - can be enhanced with LLM classification
        # Example LLM classification prompt:
        # "Classify this agricultural query: {user_query}
        #  Types: advisory, weather, crop_info, fertilizer_info, soil_analysis"

        # Route to sensor_agent
        return advance_node(state, "sensor_agent")

    except Exception as e:
        logger.exception("LLM Supervisor node failed")
        return set_error_state(state, f"LLM Supervisor error: {str(e)}", "supervisor")