# fertilizer_model/main.py
"""
Fertilizer Advisory Service
============================
Exposes:
  orchestrate(input_data: dict) -> dict
    Pure Python function – called directly by Flask app.py.

  FastAPI app (``app``) with:
    POST /advisory   – run the full pipeline via HTTP
    GET  /health     – liveness check

Run standalone:
  uvicorn fertilizer_model.main:app --port 8000
  OR
  python fertilizer_model/main.py
"""

import os
import sys

# Ensure the fertilizer_model directory is on sys.path so that
# its sub-packages (engines/, services/, utils/) resolve correctly
# regardless of where this module is imported from.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from engines.sensor_agent import build_sensor_context
from engines.crop_agent import get_crop_requirement
from engines.deficiency_agent import compute_deficiency
from engines.selection_agent import select_top_fertilizers
from engines.quantity_agent import compute_fertilizer_quantity
from engines.timing_agent import timing_advice
from engines.llm_agent import build_advisory

# ============================================================================
# Pydantic request model
# ============================================================================

class AdvisoryRequest(BaseModel):
    # Soil / crop inputs
    crop: str
    stage: str
    soil_type: str
    N: float
    P: float
    K: float
    pH: float
    # Weather – supply a city name OR the raw values (both optional)
    city: Optional[str] = None
    rainfall_24h: Optional[float] = 0.0
    temp: Optional[float] = 25.0
    humidity: Optional[float] = 60.0
    wind_speed: Optional[float] = 10.0
    # Pipeline control
    top_k: Optional[int] = 4

# ============================================================================
# Core pipeline (pure function – no I/O, importable from anywhere)
# ============================================================================

def orchestrate(input_data: dict) -> dict:
    """
    Run the full fertilizer advisory pipeline from a data dict.

    Can be imported and called directly by Flask (app.py) without
    starting a separate server.

    Parameters
    ----------
    input_data : dict
        Same keys as AdvisoryRequest.  Required: crop, stage,
        soil_type, N, P, K, pH.

    Returns
    -------
    dict with keys:
        crop, stage, soil_type, pH,
        deficiency_summary, candidates,
        fertilizer_recommendations, timing,
        advisory, weather_used
    """
    # 1. Validate & normalise inputs (no I/O)
    ctx = build_sensor_context(input_data)

    crop = ctx["crop"]
    stage = ctx["stage"]
    soil_type = ctx["soil_type"]
    top_k = int(input_data.get("top_k") or 4)

    # 2. Crop nutrient requirement
    crop_info = get_crop_requirement(crop, stage)

    # 3. Deficiency detection
    soil_vals = {"N": ctx["N"], "P": ctx["P"], "K": ctx["K"]}
    deficiency = compute_deficiency(soil_vals, crop_info)

    # 4. Fertilizer selection (scored candidates)
    candidates = select_top_fertilizers(
        deficiency, crop, soil_type, ctx["pH"], stage, top_k=top_k
    )

    # 5. Quantity calculation
    recs = []
    for fert, score in candidates:
        q = compute_fertilizer_quantity(
            fert, deficiency, soil_type, stage, ctx["rainfall_24h"]
        )
        q["score"] = score
        recs.append(q)

    # 6. Timing advice
    timing = timing_advice(recs, ctx["rainfall_24h"], ctx["temp"], ctx["humidity"])

    # 7. Build advisory text
    pipeline_context = {
        "crop": crop,
        "stage": stage,
        "soil_type": soil_type,
        "pH": ctx["pH"],
        "deficiency_summary": deficiency,
        "fertilizer_recommendations": recs,
        "timing": timing,
    }
    advisory_text = build_advisory(pipeline_context)

    return {
        "crop": crop,
        "stage": stage,
        "soil_type": soil_type,
        "pH": ctx["pH"],
        "deficiency_summary": deficiency,
        "candidates": [{"fertilizer": f, "score": s} for f, s in candidates],
        "fertilizer_recommendations": recs,
        "timing": timing,
        "advisory": advisory_text,
        "weather_used": {
            "rainfall_24h": ctx["rainfall_24h"],
            "temp": ctx["temp"],
            "humidity": ctx["humidity"],
            "wind_speed": ctx["wind_speed"],
        },
    }

# ============================================================================
# FastAPI application
# ============================================================================

app = FastAPI(
    title="Fertilizer Advisory API",
    description="Soil-aware fertilizer recommendation microservice.",
    version="1.0.0",
)


@app.post("/advisory", summary="Run the full advisory pipeline")
def advisory_endpoint(request: AdvisoryRequest):
    """
    Accept soil/crop parameters, run the pipeline, and return a
    structured advisory with fertilizer recommendations and timing.
    """
    try:
        result = orchestrate(request.model_dump())
        return result
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/health", summary="Liveness check")
def health():
    return {"status": "ok", "service": "fertilizer-advisory"}


# ============================================================================
# CLI entry-point (standalone server)
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
