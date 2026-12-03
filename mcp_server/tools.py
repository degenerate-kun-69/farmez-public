"""
MCP Tools for Farm EZ Agricultural Advisory
=============================================
Exposes all fertilizer advisory engines as MCP tools.
"""
import json
import sys
from typing import Any, Dict, List, Optional

# Add fertilizer_model to path
sys.path.insert(0, "/home/kokonut/Documents/Projects/final-year-proj")

from mcp.types import Tool, TextContent


def _convert_to_serializable(obj: Any) -> Any:
    """Convert numpy types and other non-serializable types to native Python types."""
    import numpy as np
    if isinstance(obj, (np.integer, np.int64, np.int32)):
        return int(obj)
    if isinstance(obj, (np.floating, np.float64, np.float32)):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, dict):
        return {k: _convert_to_serializable(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_convert_to_serializable(v) for v in obj]
    return obj


# =============================================================================
# TOOL DEFINITIONS
# =============================================================================

MCP_TOOLS = [
    Tool(
        name="get_weather_data",
        description="Fetch live weather data for a city via Open-Meteo API",
        inputSchema={
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "City name for weather lookup"}
            },
            "required": ["city"]
        }
    ),
    Tool(
        name="build_sensor_context",
        description="Validate and structure sensor/API payload into canonical pipeline context",
        inputSchema={
            "type": "object",
            "properties": {
                "crop": {"type": "string", "description": "Crop name (e.g., wheat, rice, maize)"},
                "stage": {"type": "string", "description": "Growth stage (e.g., vegetative, flowering, maturity)"},
                "soil_type": {"type": "string", "description": "Soil type (e.g., loam, clay, sandy loam)"},
                "N": {"type": "number", "description": "Soil nitrogen (kg/ha)"},
                "P": {"type": "number", "description": "Soil phosphorus (kg/ha)"},
                "K": {"type": "number", "description": "Soil potassium (kg/ha)"},
                "pH": {"type": "number", "description": "Soil pH"},
                "city": {"type": "string", "description": "City for weather lookup (optional)"},
                "rainfall_24h": {"type": "number", "description": "Rainfall in last 24 hours (mm) (optional)"},
                "temp": {"type": "number", "description": "Temperature in Celsius (optional)"},
                "humidity": {"type": "number", "description": "Relative humidity percentage (optional)"},
                "wind_speed": {"type": "number", "description": "Wind speed in km/h (optional)"}
            },
            "required": ["crop", "stage", "soil_type", "N", "P", "K", "pH"]
        }
    ),
    Tool(
        name="get_crop_requirement",
        description="Get crop nutrient requirements for specific growth stage",
        inputSchema={
            "type": "object",
            "properties": {
                "crop": {"type": "string", "description": "Crop name"},
                "stage": {"type": "string", "description": "Growth stage"}
            },
            "required": ["crop", "stage"]
        }
    ),
    Tool(
        name="compute_deficiency",
        description="Compute N/P/K deficiency levels vs crop requirements",
        inputSchema={
            "type": "object",
            "properties": {
                "soil_N": {"type": "number", "description": "Soil nitrogen (kg/ha)"},
                "soil_P": {"type": "number", "description": "Soil phosphorus (kg/ha)"},
                "soil_K": {"type": "number", "description": "Soil potassium (kg/ha)"},
                "crop": {"type": "string", "description": "Crop name"},
                "stage": {"type": "string", "description": "Growth stage"}
            },
            "required": ["soil_N", "soil_P", "soil_K", "crop", "stage"]
        }
    ),
    Tool(
        name="select_top_fertilizers",
        description="Score and rank fertilizers for given deficiency profile",
        inputSchema={
            "type": "object",
            "properties": {
                "deficiency_summary": {
                    "type": "object",
                    "description": "Deficiency summary with N/P/K levels and kg/ha deficits",
                    "properties": {
                        "N": {"type": "object", "properties": {"level": {"type": "string"}, "deficiency_kg_per_ha": {"type": "number"}}},
                        "P": {"type": "object", "properties": {"level": {"type": "string"}, "deficiency_kg_per_ha": {"type": "number"}}},
                        "K": {"type": "object", "properties": {"level": {"type": "string"}, "deficiency_kg_per_ha": {"type": "number"}}}
                    }
                },
                "soil_type": {"type": "string", "description": "Soil type"},
                "stage": {"type": "string", "description": "Growth stage"},
                "crop": {"type": "string", "description": "Crop name"},
                "ph": {"type": "number", "description": "Soil pH"},
                "top_k": {"type": "integer", "description": "Number of top fertilizers to return", "default": 5}
            },
            "required": ["deficiency_summary", "soil_type", "stage", "crop", "ph"]
        }
    ),
    Tool(
        name="compute_fertilizer_quantity",
        description="Calculate kg/ha for selected fertilizers with soil/rainfall adjustments",
        inputSchema={
            "type": "object",
            "properties": {
                "fertilizer_key": {"type": "string", "description": "Fertilizer identifier"},
                "deficiency_summary": {
                    "type": "object",
                    "description": "Deficiency summary with N/P/K levels and kg/ha deficits",
                    "properties": {
                        "N": {"type": "object", "properties": {"level": {"type": "string"}, "deficiency_kg_per_ha": {"type": "number"}}},
                        "P": {"type": "object", "properties": {"level": {"type": "string"}, "deficiency_kg_per_ha": {"type": "number"}}},
                        "K": {"type": "object", "properties": {"level": {"type": "string"}, "deficiency_kg_per_ha": {"type": "number"}}}
                    }
                },
                "soil_type": {"type": "string", "description": "Soil type"},
                "stage": {"type": "string", "description": "Growth stage"},
                "rainfall_24h": {"type": "number", "description": "Rainfall in last 24 hours (mm)"},
                "crop": {"type": "string", "description": "Crop name (for maintenance fertilization)"}
            },
            "required": ["fertilizer_key", "deficiency_summary", "soil_type", "stage", "rainfall_24h"]
        }
    ),
    Tool(
        name="get_timing_advice",
        description="Get application timing advice based on weather conditions",
        inputSchema={
            "type": "object",
            "properties": {
                "fertilizer_recommendations": {
                    "type": "array",
                    "description": "List of fertilizer quantity recommendations",
                    "items": {
                        "type": "object",
                        "properties": {
                            "fertilizer": {"type": "string"},
                            "kg_per_ha": {"type": "number"},
                            "priority_nutrient": {"type": "string"},
                            "delay": {"type": "boolean"}
                        }
                    }
                },
                "rainfall_24h": {"type": "number", "description": "Rainfall in last 24 hours (mm)"},
                "temp": {"type": "number", "description": "Temperature in Celsius"},
                "humidity": {"type": "number", "description": "Relative humidity percentage"}
            },
            "required": ["fertilizer_recommendations", "rainfall_24h", "temp", "humidity"]
        }
    ),
    Tool(
        name="build_advisory",
        description="Generate final human-readable advisory text from all pipeline data",
        inputSchema={
            "type": "object",
            "properties": {
                "crop": {"type": "string", "description": "Crop name"},
                "stage": {"type": "string", "description": "Growth stage"},
                "soil_type": {"type": "string", "description": "Soil type"},
                "pH": {"type": "number", "description": "Soil pH"},
                "deficiency_summary": {
                    "type": "object",
                    "description": "N/P/K deficiency summary",
                    "properties": {
                        "N": {"type": "object", "properties": {"level": {"type": "string"}, "deficiency_kg_per_ha": {"type": "number"}, "deficiency_pct": {"type": "number"}}},
                        "P": {"type": "object", "properties": {"level": {"type": "string"}, "deficiency_kg_per_ha": {"type": "number"}, "deficiency_pct": {"type": "number"}}},
                        "K": {"type": "object", "properties": {"level": {"type": "string"}, "deficiency_kg_per_ha": {"type": "number"}, "deficiency_pct": {"type": "number"}}}
                    }
                },
                "fertilizer_recommendations": {
                    "type": "array",
                    "description": "List of quantity recommendations",
                    "items": {
                        "type": "object",
                        "properties": {
                            "fertilizer": {"type": "string"},
                            "kg_per_ha": {"type": "number"},
                            "priority_nutrient": {"type": "string"},
                            "delay": {"type": "boolean"},
                            "is_maintenance": {"type": "boolean"}
                        }
                    }
                },
                "timing_advice": {
                    "type": "array",
                    "description": "List of timing advice",
                    "items": {
                        "type": "object",
                        "properties": {
                            "fertilizer": {"type": "string"},
                            "action": {"type": "string"},
                            "message": {"type": "string"}
                        }
                    }
                }
            },
            "required": ["crop", "stage", "soil_type", "pH", "deficiency_summary", "fertilizer_recommendations", "timing_advice"]
        }
    ),
]


# =============================================================================
# TOOL HANDLERS - with explicit parameters matching inputSchema
# =============================================================================

async def handle_get_weather_data(city: str) -> List[TextContent]:
    """Fetch weather data for a city."""
    from fertilizer_model.engines.sensor_agent import get_weather_data
    result = get_weather_data(city)
    result = _convert_to_serializable(result)
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def handle_build_sensor_context(
    crop: str,
    stage: str,
    soil_type: str,
    N: float,
    P: float,
    K: float,
    pH: float,
    city: Optional[str] = None,
    rainfall_24h: float = 0.0,
    temp: float = 25.0,
    humidity: float = 60.0,
    wind_speed: float = 5.0
) -> List[TextContent]:
    """Build sensor context from input data."""
    from fertilizer_model.engines.sensor_agent import build_sensor_context
    # Build arguments dict for the engine function
    arguments = {
        "crop": crop,
        "stage": stage,
        "soil_type": soil_type,
        "N": N,
        "P": P,
        "K": K,
        "pH": pH,
        "city": city,
        "rainfall_24h": rainfall_24h,
        "temp": temp,
        "humidity": humidity,
        "wind_speed": wind_speed
    }
    result = build_sensor_context(arguments)
    result = _convert_to_serializable(result)
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def handle_get_crop_requirement(crop: str, stage: str) -> List[TextContent]:
    """Get crop requirements for a stage."""
    from fertilizer_model.engines.crop_agent import get_crop_requirement
    result = get_crop_requirement(crop, stage)
    result = _convert_to_serializable(result)
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def handle_compute_deficiency(
    soil_N: float,
    soil_P: float,
    soil_K: float,
    crop: str,
    stage: str
) -> List[TextContent]:
    """Compute nutrient deficiencies."""
    from fertilizer_model.engines.crop_agent import get_crop_requirement
    from fertilizer_model.engines.deficiency_agent import compute_deficiency

    # Get crop requirements for the stage
    crop_req = get_crop_requirement(crop, stage)

    # Build soil_vals dict as expected by compute_deficiency
    soil_vals = {"N": soil_N, "P": soil_P, "K": soil_K}

    result = compute_deficiency(soil_vals, crop_req)
    result = _convert_to_serializable(result)
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def handle_select_top_fertilizers(
    deficiency_summary: Dict[str, Any],
    soil_type: str,
    stage: str,
    crop: str,
    ph: float,
    top_k: int = 5
) -> List[TextContent]:
    """Select top fertilizers for deficiency profile."""
    from fertilizer_model.engines.selection_agent import select_top_fertilizers
    result = select_top_fertilizers(deficiency_summary, crop, soil_type, ph, stage, top_k)
    result = _convert_to_serializable(result)
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def handle_compute_fertilizer_quantity(
    fertilizer_key: str,
    deficiency_summary: Dict[str, Any],
    soil_type: str,
    stage: str,
    rainfall_24h: float,
    crop: Optional[str] = None
) -> List[TextContent]:
    """Compute fertilizer quantity with adjustments."""
    from fertilizer_model.engines.quantity_agent import compute_fertilizer_quantity
    result = compute_fertilizer_quantity(
        fertilizer_key, deficiency_summary, soil_type, stage, rainfall_24h, crop
    )
    result = _convert_to_serializable(result)
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def handle_get_timing_advice(
    fertilizer_recommendations: List[Dict[str, Any]],
    rainfall_24h: float,
    temp: float,
    humidity: float
) -> List[TextContent]:
    """Get timing advice for fertilizer applications."""
    from fertilizer_model.engines.timing_agent import timing_advice

    # Convert to format expected by timing_advice
    quantity_recs = []
    for r in fertilizer_recommendations:
        quantity_recs.append({
            "fertilizer": r["fertilizer"],
            "kg_per_ha": r["kg_per_ha"],
            "priority_nutrient": r.get("priority_nutrient", "N"),
            "delay": r.get("delay", False)
        })

    result = timing_advice(quantity_recs, rainfall_24h, temp, humidity)
    result = _convert_to_serializable(result)
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def handle_build_advisory(
    crop: str,
    stage: str,
    soil_type: str,
    pH: float,
    deficiency_summary: Dict[str, Any],
    fertilizer_recommendations: List[Dict[str, Any]],
    timing_advice: List[Dict[str, Any]]
) -> List[TextContent]:
    """Build final advisory text."""
    from fertilizer_model.engines.llm_agent import build_advisory

    # Build the context dict expected by build_advisory
    context = {
        "crop": crop,
        "stage": stage,
        "soil_type": soil_type,
        "pH": pH,
        "deficiency_summary": deficiency_summary,
        "fertilizer_recommendations": fertilizer_recommendations,
        "timing": timing_advice
    }

    result = build_advisory(context)
    return [TextContent(type="text", text=result)]


# =============================================================================
# HANDLER MAP
# =============================================================================

TOOL_HANDLERS = {
    "get_weather_data": handle_get_weather_data,
    "build_sensor_context": handle_build_sensor_context,
    "get_crop_requirement": handle_get_crop_requirement,
    "compute_deficiency": handle_compute_deficiency,
    "select_top_fertilizers": handle_select_top_fertilizers,
    "compute_fertilizer_quantity": handle_compute_fertilizer_quantity,
    "get_timing_advice": handle_get_timing_advice,
    "build_advisory": handle_build_advisory,
}