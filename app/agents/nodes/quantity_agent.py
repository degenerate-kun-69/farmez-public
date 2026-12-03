"""
Quantity Agent Node - Computes fertilizer quantities
====================================================
Wraps fertilizer_model.engines.quantity_agent.compute_fertilizer_quantity
"""
from typing import Dict, Any, List
import logging

from app.agents.state import AdvisoryState, advance_node, set_error_state

logger = logging.getLogger(__name__)


async def quantity_agent_node(state: AdvisoryState) -> AdvisoryState:
    """
    Quantity agent node - computes fertilizer application quantities.

    Uses fertilizer_model.engines.quantity_agent.compute_fertilizer_quantity to:
    1. Get fertilizer candidates and deficiency summary
    2. Calculate base quantities for each fertilizer
    3. Apply adjustments for soil, weather, crop stage
    4. Return QuantityRecommendation models
    """
    logger.info(f"Quantity agent processing session {state.get('session_id', 'unknown')}")

    try:
        # Import the engine function
        from fertilizer_model.engines.quantity_agent import compute_fertilizer_quantity
        from fertilizer_model.utils.kb_loader import load_fertilizer_kb

        fertilizer_candidates = state.get("fertilizer_candidates", [])
        deficiency_summary = state.get("deficiency_summary")
        crop_requirement = state.get("crop_requirement")
        sensor_context = state.get("sensor_context")

        if not fertilizer_candidates or not deficiency_summary or not sensor_context:
            return set_error_state(state, "Missing required data for quantity computation", "quantity_agent")

        # Prepare deficiency data in the format expected by the engine
        # The engine needs the full deficiency info including deficiency_kg_per_ha
        deficiency = {
            "N": deficiency_summary.N,
            "P": deficiency_summary.P,
            "K": deficiency_summary.K,
        }

        crop = crop_requirement.crop if crop_requirement else None
        soil_type = sensor_context.soil_type
        stage = crop_requirement.stage if crop_requirement else "vegetative"
        rainfall_24h = sensor_context.rainfall_24h

        # Call the quantity engine for each candidate
        FERT_KB = load_fertilizer_kb()
        from app.agents.state import QuantityRecommendation

        recommendations = []
        for cand in fertilizer_candidates:
            fert_key = cand.fertilizer

            # Call compute_fertilizer_quantity for this fertilizer
            qty_result = compute_fertilizer_quantity(
                fertilizer_key=fert_key,
                deficiency_summary=deficiency,
                soil_type=soil_type,
                stage=stage,
                rainfall_24h=rainfall_24h,
                crop=crop
            )

            if "error" in qty_result:
                logger.warning(f"Quantity computation failed for {fert_key}: {qty_result['error']}")
                continue

            rec = QuantityRecommendation(
                fertilizer=fert_key,
                kg_per_ha=qty_result.get("kg_per_ha", 0.0),
                raw_qty=qty_result.get("raw_qty", 0.0),
                adjustment_factor=qty_result.get("adjustment_factor", 1.0),
                delay=qty_result.get("delay", False),
                priority_nutrient=qty_result.get("priority_nutrient", ""),
                cost_per_ha=qty_result.get("cost_per_ha", 0.0),
                total_cost=qty_result.get("total_cost", 0.0)
            )
            recommendations.append(rec)

        # Update state
        state["fertilizer_recommendations"] = recommendations

        logger.info(f"Computed quantities for {len(recommendations)} fertilizers")
        for rec in recommendations:
            logger.info(f"  {rec.fertilizer}: {rec.kg_per_ha:.2f} kg/ha, delay={rec.delay}")

        # Advance to timing_agent
        return advance_node(state, "timing_agent")

    except Exception as e:
        logger.exception("Quantity agent node failed")
        return set_error_state(state, f"Quantity agent error: {str(e)}", "quantity_agent")