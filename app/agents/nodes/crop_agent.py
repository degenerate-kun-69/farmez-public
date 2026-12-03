"""
Crop Agent Node - Fetches crop nutrient requirements
====================================================
Wraps fertilizer_model.engines.crop_agent.get_crop_requirement
"""
from typing import Dict, Any
import logging

from app.agents.state import AdvisoryState, advance_node, set_error_state

logger = logging.getLogger(__name__)


async def crop_agent_node(state: AdvisoryState) -> AdvisoryState:
    """
    Crop agent node - gets crop nutrient requirements for the growth stage.

    Uses fertilizer_model.engines.crop_agent.get_crop_requirement to:
    1. Look up crop requirements from the dataset
    2. Get stage-specific nutrient needs
    3. Return CropRequirement model
    """
    logger.info(f"Crop agent processing session {state.get('session_id', 'unknown')}")

    try:
        # Import the engine function
        from fertilizer_model.engines.crop_agent import get_crop_requirement

        sensor_context = state.get("sensor_context")
        if not sensor_context:
            return set_error_state(state, "No sensor context available", "crop_agent")

        crop = sensor_context.crop
        stage = sensor_context.stage

        # Call the crop engine
        result = get_crop_requirement(crop, stage)

        if "error" in result:
            return set_error_state(state, result["error"], "crop_agent")

        # Create CropRequirement model
        from app.agents.state import CropRequirement

        crop_requirement = CropRequirement(
            crop=crop,
            stage=stage,
            total=result.get("total", {}),
            stage_req=result.get("stage_req", {}),
            soil_preference=result.get("soil_preference", {}),
            critical_periods=result.get("critical_periods", [])
        )

        # Update state
        state["crop_requirement"] = crop_requirement

        logger.info(f"Crop requirement fetched: {crop} {stage}")

        # Advance to deficiency_agent
        return advance_node(state, "deficiency_agent")

    except Exception as e:
        logger.exception("Crop agent node failed")
        return set_error_state(state, f"Crop agent error: {str(e)}", "crop_agent")