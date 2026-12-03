"""
Advisory API Routes - Direct advisory generation endpoints
===========================================================
Provides /api/advisory endpoints for programmatic advisory generation.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
import logging

from app.core.security import get_current_user
from app.services.chat_history import log_advisory

logger = logging.getLogger(__name__)
router = APIRouter()


# Request/Response Models
class AdvisoryRequest(BaseModel):
    """Advisory generation request."""
    crop: str = Field(..., description="Crop name (e.g., wheat, rice, maize)")
    stage: str = Field(..., description="Growth stage (e.g., vegetative, flowering)")
    soil_type: str = Field(..., description="Soil type (e.g., loam, clay, sandy loam)")
    N: float = Field(..., ge=0, description="Soil nitrogen (kg/ha)")
    P: float = Field(..., ge=0, description="Soil phosphorus (kg/ha)")
    K: float = Field(..., ge=0, description="Soil potassium (kg/ha)")
    pH: float = Field(..., ge=3.0, le=10.0, description="Soil pH")
    city: Optional[str] = Field(None, description="City for weather data")
    rainfall_24h: float = Field(0.0, ge=0, description="Rainfall in last 24h (mm)")
    temp: Optional[float] = Field(None, description="Temperature (°C)")
    humidity: Optional[float] = Field(None, description="Humidity (%)")
    wind_speed: Optional[float] = Field(None, description="Wind speed (km/h)")
    area_ha: float = Field(1.0, gt=0, description="Field area in hectares")
    previous_crop: Optional[str] = Field(None, description="Previous crop for rotation")
    irrigation: Optional[str] = Field(None, description="Irrigation type")


class AdvisoryResponse(BaseModel):
    """Advisory generation response."""
    success: bool
    advisory: Optional[str] = None
    sensor_context: Optional[Dict[str, Any]] = None
    crop_requirement: Optional[Dict[str, Any]] = None
    deficiency_summary: Optional[Dict[str, Any]] = None
    fertilizer_recommendations: Optional[List[Dict[str, Any]]] = None
    timing_advice: Optional[List[Dict[str, Any]]] = None
    error: Optional[str] = None
    request_id: str


class QuickAdvisoryRequest(BaseModel):
    """Quick advisory from natural language query."""
    query: str = Field(..., description="Natural language query, e.g., 'wheat, vegetative, loam, N=50, P=30, K=40, pH=6.5, city=Delhi'")


# Dependency to get the advisory graph
async def get_advisory_graph(request: Request):
    """Get the compiled LangGraph from app state."""
    if not hasattr(request.app.state, 'advisory_graph') or request.app.state.advisory_graph is None:
        raise HTTPException(status_code=503, detail="Advisory graph not initialized")
    return request.app.state.advisory_graph


def build_initial_state(request: AdvisoryRequest, session_id: str, user_id: int) -> dict:
    """Build initial state for LangGraph from advisory request."""
    return {
        "user_query": f"{request.crop}, {request.stage}, {request.soil_type}, N={request.N}, P={request.P}, K={request.K}, pH={request.pH}, city={request.city or ''}, rainfall_24h={request.rainfall_24h}, temp={request.temp or ''}, humidity={request.humidity or ''}, wind_speed={request.wind_speed or ''}, area_ha={request.area_ha}",
        "current_node": "supervisor",
        "session_id": session_id,
        "user_id": user_id,
        "structured_input": {
            "crop": request.crop,
            "stage": request.stage,
            "soil_type": request.soil_type,
            "N": request.N,
            "P": request.P,
            "K": request.K,
            "pH": request.pH,
            "city": request.city,
            "rainfall_24h": request.rainfall_24h,
            "temp": request.temp,
            "humidity": request.humidity,
            "wind_speed": request.wind_speed,
            "area_ha": request.area_ha,
            "previous_crop": request.previous_crop,
            "irrigation": request.irrigation
        }
    }


@router.post("/generate", response_model=AdvisoryResponse)
async def generate_advisory(
    request: AdvisoryRequest,
    current_user: dict = Depends(get_current_user),
    graph=Depends(get_advisory_graph)
):
    """
    Generate fertilizer advisory from structured input.

    Runs the full LangGraph multi-agent pipeline and returns complete advisory.
    """
    import uuid
    user_id = current_user["user_id"]
    request_id = str(uuid.uuid4())[:8]
    session_id = f"advisory-{request_id}"

    logger.info(f"Advisory request {request_id}: {request.crop} {request.stage} for user {user_id}")

    try:
        # Build initial state
        initial_state = build_initial_state(request, session_id, user_id)

        # Execute graph
        config = {"configurable": {"thread_id": session_id}}
        result = await graph.ainvoke(initial_state, config=config)

        # Log advisory request
        await log_advisory(
            user_id=user_id,
            session_id=session_id,
            query=f"{request.crop} {request.stage} {request.soil_type}",
            response=result.get("final_advisory", ""),
            advisory_data={
                "sensor_context": result.get("sensor_context"),
                "crop_requirement": result.get("crop_requirement"),
                "deficiency_summary": result.get("deficiency_summary"),
                "fertilizer_recommendations": result.get("fertilizer_recommendations"),
                "timing_advice": result.get("timing_advice")
            }
        )

        if result.get("error"):
            return AdvisoryResponse(
                success=False,
                error=result["error"],
                request_id=request_id
            )

        return AdvisoryResponse(
            success=True,
            advisory=result.get("final_advisory"),
            sensor_context=result.get("sensor_context"),
            crop_requirement=result.get("crop_requirement"),
            deficiency_summary=result.get("deficiency_summary"),
            fertilizer_recommendations=result.get("fertilizer_recommendations"),
            timing_advice=result.get("timing_advice"),
            request_id=request_id
        )

    except Exception as e:
        logger.exception(f"Advisory generation failed for request {request_id}")
        return AdvisoryResponse(
            success=False,
            error=f"Advisory generation failed: {str(e)}",
            request_id=request_id
        )


@router.post("/quick", response_model=AdvisoryResponse)
async def quick_advisory(
    request: QuickAdvisoryRequest,
    current_user: dict = Depends(get_current_user),
    graph=Depends(get_advisory_graph)
):
    """
    Generate advisory from natural language query.

    Parses comma-separated key=value pairs and runs full pipeline.
    Example: "wheat, vegetative, loam, N=50, P=30, K=40, pH=6.5, city=Delhi"
    """
    import uuid
    user_id = current_user["user_id"]
    request_id = str(uuid.uuid4())[:8]
    session_id = f"quick-{request_id}"

    logger.info(f"Quick advisory request {request_id}: {request.query[:100]}")

    try:
        # Build initial state with raw query
        initial_state = {
            "user_query": request.query,
            "current_node": "supervisor",
            "session_id": session_id,
            "user_id": user_id
        }

        # Execute graph
        config = {"configurable": {"thread_id": session_id}}
        result = await graph.ainvoke(initial_state, config=config)

        # Log advisory request
        await log_advisory(
            user_id=user_id,
            session_id=session_id,
            query=request.query,
            response=result.get("final_advisory", ""),
            advisory_data={
                "sensor_context": result.get("sensor_context"),
                "crop_requirement": result.get("crop_requirement"),
                "deficiency_summary": result.get("deficiency_summary"),
                "fertilizer_recommendations": result.get("fertilizer_recommendations"),
                "timing_advice": result.get("timing_advice")
            }
        )

        if result.get("error"):
            return AdvisoryResponse(
                success=False,
                error=result["error"],
                request_id=request_id
            )

        return AdvisoryResponse(
            success=True,
            advisory=result.get("final_advisory"),
            sensor_context=result.get("sensor_context"),
            crop_requirement=result.get("crop_requirement"),
            deficiency_summary=result.get("deficiency_summary"),
            fertilizer_recommendations=result.get("fertilizer_recommendations"),
            timing_advice=result.get("timing_advice"),
            request_id=request_id
        )

    except Exception as e:
        logger.exception(f"Quick advisory failed for request {request_id}")
        return AdvisoryResponse(
            success=False,
            error=f"Quick advisory failed: {str(e)}",
            request_id=request_id
        )


@router.get("/crops")
async def list_crops(current_user: dict = Depends(get_current_user)):
    """List all supported crops."""
    from fertilizer_model.dataloader import FertilizerDataset

    dataset = FertilizerDataset()
    crops = dataset.get_crops()

    return {"crops": crops, "count": len(crops)}


@router.get("/crops/{crop}/stages")
async def get_crop_stages(crop: str, current_user: dict = Depends(get_current_user)):
    """Get growth stages for a specific crop."""
    from fertilizer_model.dataloader import FertilizerDataset

    dataset = FertilizerDataset()
    stages = dataset.get_stages(crop)

    if not stages:
        raise HTTPException(status_code=404, detail=f"Crop '{crop}' not found")

    return {"crop": crop, "stages": stages}


@router.get("/soil-types")
async def list_soil_types(current_user: dict = Depends(get_current_user)):
    """List all supported soil types."""
    soil_types = [
        "loam", "clay", "sandy loam", "sandy clay loam",
        "clay loam", "silt loam", "silty clay", "silty clay loam"
    ]

    return {"soil_types": soil_types, "count": len(soil_types)}


@router.get("/fertilizers")
async def list_fertilizers(current_user: dict = Depends(get_current_user)):
    """List all available fertilizers with nutrient composition."""
    from fertilizer_model.dataloader import FertilizerDataset

    dataset = FertilizerDataset()
    fertilizers = dataset.get_all_fertilizers()

    return {"fertilizers": fertilizers, "count": len(fertilizers)}


@router.post("/validate")
async def validate_advisory_input(
    request: AdvisoryRequest,
    current_user: dict = Depends(get_current_user)
):
    """Validate advisory input parameters without generating advisory."""
    from fertilizer_model.dataloader import FertilizerDataset

    dataset = FertilizerDataset()
    warnings = []

    # Validate crop
    crops = dataset.get_crops()
    if request.crop not in crops:
        warnings.append(f"Crop '{request.crop}' not in known crops: {crops}")

    # Validate stage
    stages = dataset.get_stages(request.crop)
    if stages and request.stage not in stages:
        warnings.append(f"Stage '{request.stage}' not known for crop '{request.crop}': {stages}")

    # Validate soil type
    valid_soil_types = [
        "loam", "clay", "sandy loam", "sandy clay loam",
        "clay loam", "silt loam", "silty clay", "silty clay loam"
    ]
    if request.soil_type not in valid_soil_types:
        warnings.append(f"Soil type '{request.soil_type}' not in standard types: {valid_soil_types}")

    # Validate pH
    if not (3.0 <= request.pH <= 10.0):
        warnings.append(f"pH {request.pH} outside typical range (3.0-10.0)")

    # Validate nutrients
    for name, value in [("N", request.N), ("P", request.P), ("K", request.K)]:
        if value < 0:
            warnings.append(f"{name} cannot be negative")
        if value > 500:
            warnings.append(f"{name}={value} unusually high (>500 kg/ha)")

    # Validate area
    if request.area_ha <= 0:
        warnings.append("Area must be greater than 0")

    return {
        "valid": len(warnings) == 0,
        "warnings": warnings,
        "parameters": request.model_dump()
    }