"""
Timing Agent Node - Provides application timing advice
======================================================
Wraps fertilizer_model.engines.timing_agent.timing_advice
"""
from typing import Dict, Any, List
import logging

from app.agents.state import AdvisoryState, advance_node, set_error_state

logger = logging.getLogger(__name__)


async def timing_agent_node(state: AdvisoryState) -> AdvisoryState:
    """
    Timing agent node - provides application timing advice.

    Uses fertilizer_model.engines.timing_agent.timing_advice to:
    1. Get fertilizer recommendations and sensor context
    2. Analyze weather conditions for optimal timing
    3. Determine apply/delay/avoid/split actions
    4. Return TimingAdvice models
    """
    logger.info(f"Timing agent processing session {state.get('session_id', 'unknown')}")

    try:
        # Import the engine function
        from fertilizer_model.engines.timing_agent import timing_advice

        fertilizer_recommendations = state.get("fertilizer_recommendations", [])
        sensor_context = state.get("sensor_context")

        if not fertilizer_recommendations or not sensor_context:
            return set_error_state(state, "Missing required data for timing advice", "timing_agent")

        # Prepare recommendations data
        recommendations = []
        for rec in fertilizer_recommendations:
            recommendations.append({
                "fertilizer": rec.fertilizer,
                "kg_per_ha": rec.kg_per_ha,
                "delay": rec.delay,
                "priority_nutrient": rec.priority_nutrient
            })

        # Call the timing engine
        result = timing_advice(
            recommendations,
            sensor_context.rainfall_24h,
            sensor_context.temp,
            sensor_context.humidity
        )

        # Create TimingAdvice models
        from app.agents.state import TimingAdvice

        timing_advice_list = []
        for item in result:
            advice = TimingAdvice(
                fertilizer=item.get("fertilizer", ""),
                action=item.get("action", "apply"),
                message=item.get("message", ""),
                optimal_window=item.get("optimal_window"),
                weather_consideration=item.get("weather_consideration", "")
            )
            timing_advice_list.append(advice)

        # Update state
        state["timing_advice"] = timing_advice_list

        logger.info(f"Generated timing advice for {len(timing_advice_list)} fertilizers")
        for advice in timing_advice_list:
            logger.info(f"  {advice.fertilizer}: {advice.action} - {advice.message[:50]}...")

        # Advance to advisory_agent
        return advance_node(state, "advisory_agent")

    except Exception as e:
        logger.exception("Timing agent node failed")
        return set_error_state(state, f"Timing agent error: {str(e)}", "timing_agent")