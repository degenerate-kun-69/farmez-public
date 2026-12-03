"""
Sensor API Routes - Sensor data and weather endpoints
======================================================
Provides /api/sensor endpoints for sensor data ingestion and weather.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
import logging

from app.core.security import get_current_user
from fertilizer_model.engines.sensor_agent import get_weather_data, build_sensor_context

logger = logging.getLogger(__name__)
router = APIRouter()


# Request/Response Models
class WeatherRequest(BaseModel):
    city: str = Field(..., description="City name for weather lookup")


class WeatherResponse(BaseModel):
    city: str
    temperature: Optional[float] = None
    humidity: Optional[float] = None
    wind_speed: Optional[float] = None
    rainfall_24h: Optional[float] = None
    weather_code: Optional[int] = None
    weather_description: Optional[str] = None
    source: str = "Open-Meteo"
    error: Optional[str] = None


class SensorDataRequest(BaseModel):
    """Raw sensor data input for building context."""
    crop: str
    stage: str
    soil_type: str
    N: float
    P: float
    K: float
    pH: float
    city: Optional[str] = None
    rainfall_24h: float = 0.0
    temp: Optional[float] = None
    humidity: Optional[float] = None
    wind_speed: Optional[float] = None


class SensorContextResponse(BaseModel):
    """Structured sensor context response."""
    crop: str
    stage: str
    soil_type: str
    N: float
    P: float
    K: float
    pH: float
    rainfall_24h: float
    temp: float
    humidity: float
    wind_speed: float
    city: Optional[str] = None
    validated: bool = True
    warnings: List[str] = []


@router.get("/weather", response_model=WeatherResponse)
async def get_weather(
    city: str = Query(..., description="City name"),
    current_user: dict = Depends(get_current_user)
):
    """
    Get current weather data for a city via Open-Meteo API.

    Returns temperature, humidity, wind speed, and 24h rainfall.
    """
    logger.info(f"Weather request for city: {city}")

    try:
        result = get_weather_data(city)

        if "error" in result:
            return WeatherResponse(
                city=city,
                error=result["error"]
            )

        return WeatherResponse(
            city=result.get("city", city),
            temperature=result.get("temperature"),
            humidity=result.get("humidity"),
            wind_speed=result.get("wind_speed"),
            rainfall_24h=result.get("rainfall_24h"),
            weather_code=result.get("weather_code"),
            weather_description=result.get("weather_description"),
            source=result.get("source", "Open-Meteo")
        )
    except Exception as e:
        logger.exception(f"Weather lookup failed for {city}")
        raise HTTPException(status_code=500, detail=f"Weather lookup failed: {str(e)}")


@router.post("/context", response_model=SensorContextResponse)
async def build_context(
    request: SensorDataRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Build validated sensor context from raw input data.

    Validates and structures sensor/API payload into canonical pipeline context.
    """
    logger.info(f"Build context request: crop={request.crop}, stage={request.stage}")

    try:
        # Build arguments dict for the engine
        arguments = request.model_dump(exclude_none=True)

        # Call the sensor agent engine
        result = build_sensor_context(arguments)

        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])

        # Extract validated data
        validated_data = result.get("validated_data", {})
        warnings = result.get("warnings", [])

        return SensorContextResponse(
            crop=validated_data.get("crop", request.crop),
            stage=validated_data.get("stage", request.stage),
            soil_type=validated_data.get("soil_type", request.soil_type),
            N=validated_data.get("N", request.N),
            P=validated_data.get("P", request.P),
            K=validated_data.get("K", request.K),
            pH=validated_data.get("pH", request.pH),
            rainfall_24h=validated_data.get("rainfall_24h", request.rainfall_24h),
            temp=validated_data.get("temp", request.temp or 25.0),
            humidity=validated_data.get("humidity", request.humidity or 60.0),
            wind_speed=validated_data.get("wind_speed", request.wind_speed or 5.0),
            city=validated_data.get("city", request.city),
            validated=True,
            warnings=warnings
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Build context failed")
        raise HTTPException(status_code=500, detail=f"Context building failed: {str(e)}")


@router.post("/parse")
async def parse_sensor_query(
    query: str = Query(..., description="Query string to parse"),
    current_user: dict = Depends(get_current_user)
):
    """
    Parse a natural language query string into sensor parameters.

    Example: "wheat, vegetative, loam, N=50, P=30, K=40, pH=6.5, city=Delhi"
    """
    logger.info(f"Parse query: {query[:100]}")

    try:
        # Simple query parser for comma-separated key=value pairs
        import re
        params = {}
        # Split by comma, then parse key=value
        parts = [p.strip() for p in query.split(',')]
        for part in parts:
            if '=' in part:
                key, value = part.split('=', 1)
                params[key.strip().lower()] = value.strip()
            else:
                # Handle positional args: crop, stage, soil_type
                if 'crop' not in params:
                    params['crop'] = part
                elif 'stage' not in params:
                    params['stage'] = part
                elif 'soil_type' not in params:
                    params['soil_type'] = part

        # Convert numeric fields
        numeric_fields = ['N', 'P', 'K', 'pH', 'rainfall_24h', 'temp', 'humidity', 'wind_speed']
        for field in numeric_fields:
            if field in params:
                try:
                    params[field] = float(params[field])
                except ValueError:
                    pass

        return {
            "parsed": True,
            "parameters": params,
            "original_query": query
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Query parsing failed")
        raise HTTPException(status_code=500, detail=f"Query parsing failed: {str(e)}")


@router.get("/validate")
async def validate_sensor_params(
    crop: str = Query(...),
    stage: str = Query(...),
    soil_type: str = Query(...),
    N: float = Query(...),
    P: float = Query(...),
    K: float = Query(...),
    pH: float = Query(...),
    current_user: dict = Depends(get_current_user)
):
    """
    Validate sensor parameters without building full context.

    Returns validation result with any warnings.
    """
    from fertilizer_model.dataloader import FertilizerDataset

    dataset = FertilizerDataset()
    warnings = []

    # Validate crop
    crops = dataset.get_crops()
    if crop not in crops:
        warnings.append(f"Crop '{crop}' not in known crops: {crops}")

    # Validate stage
    stages = dataset.get_stages(crop)
    if stages and stage not in stages:
        warnings.append(f"Stage '{stage}' not known for crop '{crop}': {stages}")

    # Validate soil type
    valid_soil_types = ["loam", "clay", "sandy loam", "sandy clay loam",
                        "clay loam", "silt loam", "silty clay", "silty clay loam"]
    if soil_type not in valid_soil_types:
        warnings.append(f"Soil type '{soil_type}' not in standard types: {valid_soil_types}")

    # Validate pH
    if not (3.0 <= pH <= 10.0):
        warnings.append(f"pH {pH} outside typical range (3.0-10.0)")

    # Validate nutrients
    for name, value in [("N", N), ("P", P), ("K", K)]:
        if value < 0:
            warnings.append(f"{name} cannot be negative")
        if value > 500:
            warnings.append(f"{name}={value} unusually high (>500 kg/ha)")

    return {
        "valid": len(warnings) == 0,
        "warnings": warnings,
        "parameters": {
            "crop": crop,
            "stage": stage,
            "soil_type": soil_type,
            "N": N,
            "P": P,
            "K": K,
            "pH": pH
        }
    }