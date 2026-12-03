"""
Deficiency Agent Node - Computes N/P/K deficiency levels
=========================================================
Wraps fertilizer_model.engines.deficiency_agent.compute_deficiency
"""
from typing import Dict, Any
import logging

from app.agents.state import AdvisoryState, advance_node, set_error_state

logger = logging.getLogger(__name__)


async def deficiency_agent_node(state: AdvisoryState) -> AdvisoryState:
    """
    Deficiency agent node - computes nutrient deficiency levels.

    Uses fertilizer_model.engines.deficiency_agent.compute_deficiency to:
    1. Compare soil nutrient levels (N, P, K) with crop requirements
    2. Calculate deficiency/sufficiency/excess for each nutrient
    3. Determine priority nutrient for fertilization
    4. Return DeficiencySummary model
    """
    logger.info(f"Deficiency agent processing session {state.get('session_id', 'unknown')}")

    try:
        # Import the engine function
        from fertilizer_model.engines.deficiency_agent import compute_deficiency

        sensor_context = state.get("sensor_context")
        crop_requirement = state.get("crop_requirement")

        if not sensor_context or not crop_requirement:
            return set_error_state(state, "Missing sensor context or crop requirement", "deficiency_agent")

        # Prepare soil test data
        soil_test = {
            "N": sensor_context.N,
            "P": sensor_context.P,
            "K": sensor_context.K,
            "pH": sensor_context.pH
        }

        # Prepare crop requirement data
        crop_req = {
            "total": crop_requirement.total,
            "stage_req": crop_requirement.stage_req
        }

        # Call the deficiency engine
        result = compute_deficiency(soil_test, crop_req)

        if "error" in result:
            return set_error_state(state, result["error"], "deficiency_agent")

        # Create DeficiencySummary model
        from app.agents.state import DeficiencySummary

        deficiency_summary = DeficiencySummary(
            N=result.get("N", {}),
            P=result.get("P", {}),
            K=result.get("K", {}),
            overall_status=result.get("overall_status", "unknown"),
            priority_nutrient=result.get("priority_nutrient")
        )

        # Update state
        state["deficiency_summary"] = deficiency_summary

        logger.info(f"Deficiency computed: {deficiency_summary.overall_status}, priority: {deficiency_summary.priority_nutrient}")

        # Advance to selection_agent
        return advance_node(state, "selection_agent")

    except Exception as e:
        logger.exception("Deficiency agent node failed")
        return set_error_state(state, f"Deficiency agent error: {str(e)}", "deficiency_agent")