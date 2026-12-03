"""
Sensor Agent Node - Parses and validates sensor/input data
==========================================================
Wraps fertilizer_model.engines.sensor_agent.build_sensor_context
"""
from typing import Dict, Any
import logging
import re

from app.agents.state import AdvisoryState, advance_node, set_error_state

logger = logging.getLogger(__name__)


def parse_sensor_query(query: str) -> dict:
    """
    Parse a comma-separated key=value query string into a dictionary.

    Expected format: "crop=wheat, stage=vegetative, soil_type=loam, N=50, P=30, K=40, pH=6.5, city=Delhi"
    """
    result = {}

    # Split by comma and parse each key=value pair
    pairs = [p.strip() for p in query.split(',') if p.strip()]

    # Keys that should preserve their case for the sensor engine
    case_sensitive_keys = {'N', 'P', 'K', 'pH'}
    # Keys that should be lowercased for the sensor engine
    lowercase_keys = {'crop', 'stage', 'soil_type', 'city', 'rainfall_24h', 'temp', 'humidity', 'wind_speed', 'area_ha', 'previous_crop', 'irrigation'}

    for pair in pairs:
        if '=' in pair:
            key, value = pair.split('=', 1)
            key = key.strip()
            value = value.strip()

            # Normalize key based on what the sensor engine expects
            if key in case_sensitive_keys:
                normalized_key = key  # Keep N, P, K, pH as-is
            elif key.lower() in lowercase_keys:
                normalized_key = key.lower()
            else:
                normalized_key = key.lower()

            # Try to convert numeric values
            if normalized_key in ['N', 'P', 'K', 'pH', 'rainfall_24h', 'temp', 'humidity', 'wind_speed', 'area_ha']:
                try:
                    # Check if it's a float or int
                    if '.' in value:
                        result[normalized_key] = float(value)
                    else:
                        result[normalized_key] = int(value)
                except ValueError:
                    result[normalized_key] = value  # Keep as string if conversion fails
            else:
                result[normalized_key] = value

    return result


async def sensor_agent_node(state: AdvisoryState) -> AdvisoryState:
    """
    Sensor agent node - builds validated sensor context from user input.

    Uses fertilizer_model.engines.sensor_agent.build_sensor_context to:
    1. Parse natural language query (comma-separated key=value)
    2. Validate all parameters against known crops, stages, soil types
    3. Fetch weather data if city provided
    4. Return structured SensorContext
    """
    logger.info(f"Sensor agent processing session {state.get('session_id', 'unknown')}")

    try:
        # Import the engine function
        from fertilizer_model.engines.sensor_agent import build_sensor_context

        user_query = state.get("user_query", "").strip()
        if not user_query:
            return set_error_state(state, "No user query for sensor agent", "sensor_agent")

        # Parse the user query into structured data
        parsed_data = parse_sensor_query(user_query)

        # Also include structured input if available (for API calls)
        structured_input = state.get("structured_input")
        if structured_input:
            parsed_data.update(structured_input)

        # Call the sensor engine with parsed data
        validated_data = build_sensor_context(parsed_data)

        # Extract warnings from the result (if any)
        # Note: build_sensor_context returns validated data directly, not a dict with "validated_data" key
        # It raises ValueError on validation failure
        warnings = []

        # Create SensorContext model
        from app.agents.state import SensorContext

        sensor_context = SensorContext(
            crop=validated_data.get("crop", ""),
            stage=validated_data.get("stage", ""),
            soil_type=validated_data.get("soil_type", ""),
            N=validated_data.get("N", 0.0),
            P=validated_data.get("P", 0.0),
            K=validated_data.get("K", 0.0),
            pH=validated_data.get("pH", 7.0),
            rainfall_24h=validated_data.get("rainfall_24h", 0.0),
            temp=validated_data.get("temp", 25.0),
            humidity=validated_data.get("humidity", 60.0),
            wind_speed=validated_data.get("wind_speed", 5.0),
            city=validated_data.get("city"),
            area_ha=validated_data.get("area_ha", 1.0),
            previous_crop=validated_data.get("previous_crop"),
            irrigation=validated_data.get("irrigation"),
            validated=True,
            warnings=warnings
        )

        # Update state
        state["sensor_context"] = sensor_context
        state["metadata"]["sensor_warnings"] = warnings

        logger.info(f"Sensor context built: crop={sensor_context.crop}, stage={sensor_context.stage}")

        # Advance to crop_agent
        return advance_node(state, "crop_agent")

    except ValueError as e:
        logger.error(f"Sensor validation error: {e}")
        return set_error_state(state, f"Input validation failed: {str(e)}", "sensor_agent")
    except Exception as e:
        logger.exception("Sensor agent node failed")
        return set_error_state(state, f"Sensor agent error: {str(e)}", "sensor_agent")