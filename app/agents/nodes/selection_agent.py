"""
Selection Agent Node - Selects and ranks fertilizers
====================================================
Wraps fertilizer_model.engines.selection_agent.select_top_fertilizers
"""
from typing import Dict, Any, List
import logging

from app.agents.state import AdvisoryState, advance_node, set_error_state

logger = logging.getLogger(__name__)


async def selection_agent_node(state: AdvisoryState) -> AdvisoryState:
    """
    Selection agent node - selects and ranks fertilizers based on deficiency.

    Uses fertilizer_model.engines.selection_agent.select_top_fertilizers to:
    1. Get deficiency summary and crop requirements
    2. Score available fertilizers for the priority nutrient
    3. Apply soil pH adjustments
    4. Return ranked list of FertilizerCandidate models
    """
    logger.info(f"Selection agent processing session {state.get('session_id', 'unknown')}")

    try:
        # Import the engine function
        from fertilizer_model.engines.selection_agent import select_top_fertilizers
        from fertilizer_model.utils.kb_loader import load_fertilizer_kb

        deficiency_summary = state.get("deficiency_summary")
        crop_requirement = state.get("crop_requirement")
        sensor_context = state.get("sensor_context")

        if not deficiency_summary or not crop_requirement or not sensor_context:
            return set_error_state(state, "Missing required data for fertilizer selection", "selection_agent")

        # Prepare deficiency data in the format expected by the engine
        # The engine expects: {N: {level}, P: {level}, K: {level}}
        def get_level(nut_dict):
            if isinstance(nut_dict, dict):
                return nut_dict.get("level", "unknown")
            return "unknown"

        deficiency = {
            "N": {"level": get_level(deficiency_summary.N)},
            "P": {"level": get_level(deficiency_summary.P)},
            "K": {"level": get_level(deficiency_summary.K)},
        }

        crop = crop_requirement.crop
        soil_type = sensor_context.soil_type
        ph = sensor_context.pH
        stage = crop_requirement.stage

        # Call the selection engine
        scored_fertilizers = select_top_fertilizers(deficiency, crop, soil_type, ph, stage, top_k=5)

        # Load fertilizer KB for additional details
        FERT_KB = load_fertilizer_kb()

        # Create FertilizerCandidate models
        from app.agents.state import FertilizerCandidate

        candidates = []
        for fert_key, score in scored_fertilizers:
            kb_entry = FERT_KB.get(fert_key, {})
            comp = kb_entry.get('composition', {})

            candidate = FertilizerCandidate(
                fertilizer=fert_key,
                score=score,
                n_content=comp.get('N', 0.0),
                p_content=comp.get('P', 0.0),
                k_content=comp.get('K', 0.0),
                cost_per_kg=kb_entry.get('cost_per_kg', 0.0),
                suitability=kb_entry.get('suitability', '')
            )
            candidates.append(candidate)

        # Update state
        state["fertilizer_candidates"] = candidates

        logger.info(f"Selected {len(candidates)} fertilizer candidates")
        if candidates:
            logger.info(f"Top candidate: {candidates[0].fertilizer} (score: {candidates[0].score:.2f})")

        # Advance to quantity_agent
        return advance_node(state, "quantity_agent")

    except Exception as e:
        logger.exception("Selection agent node failed")
        return set_error_state(state, f"Selection agent error: {str(e)}", "selection_agent")