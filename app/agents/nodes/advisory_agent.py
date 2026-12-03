"""
Advisory Agent Node - Generates final human-readable advisory
=============================================================
Wraps fertilizer_model.engines.llm_agent.build_advisory
"""
from typing import Dict, Any
import logging

from app.agents.state import AdvisoryState, advance_node, set_error_state

logger = logging.getLogger(__name__)


async def advisory_agent_node(state: AdvisoryState) -> AdvisoryState:
    """
    Advisory agent node - generates final human-readable advisory text.

    Uses fertilizer_model.engines.llm_agent.build_advisory to:
    1. Aggregate all pipeline results
    2. Use LLM to generate farmer-friendly advisory
    3. Return final_advisory string
    """
    logger.info(f"Advisory agent processing session {state.get('session_id', 'unknown')}")

    try:
        # Import the engine function
        from fertilizer_model.engines.llm_agent import build_advisory

        # Collect all pipeline data
        sensor_context = state.get("sensor_context")
        crop_requirement = state.get("crop_requirement")
        deficiency_summary = state.get("deficiency_summary")
        fertilizer_recommendations = state.get("fertilizer_recommendations", [])
        timing_advice = state.get("timing_advice", [])

        if not sensor_context:
            return set_error_state(state, "Missing sensor context for advisory generation", "advisory_agent")

        # Prepare data in the format expected by build_advisory
        # It expects: crop, stage, soil_type, pH, deficiency_summary, fertilizer_recommendations, timing
        advisory_data = {
            "crop": sensor_context.crop,
            "stage": sensor_context.stage,
            "soil_type": sensor_context.soil_type,
            "pH": sensor_context.pH,
            "deficiency_summary": {
                "N": deficiency_summary.N if deficiency_summary else {"level": "unknown", "deficiency_kg_per_ha": 0, "deficiency_pct": 0},
                "P": deficiency_summary.P if deficiency_summary else {"level": "unknown", "deficiency_kg_per_ha": 0, "deficiency_pct": 0},
                "K": deficiency_summary.K if deficiency_summary else {"level": "unknown", "deficiency_kg_per_ha": 0, "deficiency_pct": 0},
            },
            "fertilizer_recommendations": [
                {
                    "fertilizer": r.fertilizer,
                    "kg_per_ha": r.kg_per_ha,
                    "raw_qty": r.raw_qty,
                    "adjustment_factor": r.adjustment_factor,
                    "delay": r.delay,
                    "priority_nutrient": r.priority_nutrient,
                    "cost_per_ha": r.cost_per_ha,
                    "total_cost": r.total_cost
                }
                for r in fertilizer_recommendations
            ],
            "timing": [
                {
                    "fertilizer": t.fertilizer,
                    "action": t.action,
                    "message": t.message,
                    "optimal_window": t.optimal_window,
                    "weather_consideration": t.weather_consideration
                }
                for t in timing_advice
            ]
        }

        # Call the advisory engine
        final_advisory = build_advisory(advisory_data)

        if not final_advisory:
            return set_error_state(state, "Empty advisory generated", "advisory_agent")

        # Update state
        state["final_advisory"] = final_advisory

        logger.info(f"Generated advisory ({len(final_advisory)} chars)")

        # Check if human review is needed
        # Human review conditions:
        # - Advisory contains "WARNING" or "CRITICAL"
        # - Quantity exceeds threshold
        # - Conflicting timing advice
        needs_review = False
        review_reasons = []

        advisory_lower = final_advisory.lower()
        if "warning" in advisory_lower or "critical" in advisory_lower:
            needs_review = True
            review_reasons.append("Advisory contains warning/critical flags")

        for rec in fertilizer_recommendations:
            if rec.kg_per_ha > 500:  # Threshold for high quantity
                needs_review = True
                review_reasons.append(f"High quantity: {rec.fertilizer} at {rec.kg_per_ha:.1f} kg/ha")

        delayed_count = sum(1 for t in timing_advice if t.action == "delay")
        if delayed_count > len(timing_advice) / 2:
            needs_review = True
            review_reasons.append("Majority of fertilizers recommended for delay")

        if needs_review:
            from app.agents.state import HumanReview
            from datetime import datetime

            state["human_review"] = HumanReview(
                status="pending",
                reason="; ".join(review_reasons),
                reviewer=None,
                reviewed_at=None,
                modifications={}
            )
            logger.info(f"Human review needed: {'; '.join(review_reasons)}")
            return advance_node(state, "human_review")

        # No human review needed, advance to end
        return advance_node(state, "end")

    except Exception as e:
        logger.exception("Advisory agent node failed")
        return set_error_state(state, f"Advisory agent error: {str(e)}", "advisory_agent")