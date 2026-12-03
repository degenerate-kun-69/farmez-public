"""
LangGraph State Schema for Multi-Agent Advisory Pipeline
=========================================================
Defines the AdvisoryState TypedDict and all Pydantic models for the graph.
"""
from typing import TypedDict, List, Optional, Dict, Any, Literal
from pydantic import BaseModel, Field
from datetime import datetime


# ============================================================================
# Core Data Models
# ============================================================================

class SensorContext(BaseModel):
    """Validated sensor/input context from user query."""
    crop: str
    stage: str
    soil_type: str
    N: float
    P: float
    K: float
    pH: float
    rainfall_24h: float = 0.0
    temp: float = 25.0
    humidity: float = 60.0
    wind_speed: float = 5.0
    city: Optional[str] = None
    area_ha: float = 1.0
    previous_crop: Optional[str] = None
    irrigation: Optional[str] = None
    validated: bool = True
    warnings: List[str] = []


class CropRequirement(BaseModel):
    """Crop nutrient requirements for a growth stage."""
    crop: str
    stage: str
    total: Dict[str, float] = Field(default_factory=dict)  # Total N, P, K requirements
    stage_req: Dict[str, float] = Field(default_factory=dict)  # Stage-specific requirements
    soil_preference: Dict[str, Any] = Field(default_factory=dict)  # Dict with soil_types (list) and ph_range (str)
    critical_periods: List[str] = Field(default_factory=list)


class DeficiencySummary(BaseModel):
    """N/P/K deficiency analysis summary."""
    N: Dict[str, Any] = Field(default_factory=dict)
    P: Dict[str, Any] = Field(default_factory=dict)
    K: Dict[str, Any] = Field(default_factory=dict)
    overall_status: str = "unknown"  # "deficient", "sufficient", "excess"
    priority_nutrient: Optional[str] = None


class FertilizerCandidate(BaseModel):
    """Scored fertilizer candidate."""
    fertilizer: str
    score: float
    n_content: float = 0.0
    p_content: float = 0.0
    k_content: float = 0.0
    cost_per_kg: float = 0.0
    suitability: str = ""


class QuantityRecommendation(BaseModel):
    """Fertilizer quantity recommendation."""
    fertilizer: str
    kg_per_ha: float
    raw_qty: float = 0.0
    adjustment_factor: float = 1.0
    delay: bool = False
    priority_nutrient: str = ""
    cost_per_ha: float = 0.0
    total_cost: float = 0.0


class TimingAdvice(BaseModel):
    """Application timing advice."""
    fertilizer: str
    action: Literal["apply", "delay", "avoid", "split"]
    message: str
    optimal_window: Optional[str] = None
    weather_consideration: str = ""


class HumanReview(BaseModel):
    """Human-in-the-loop review state."""
    status: Literal["pending", "approved", "rejected", "modified"] = "pending"
    reason: str = ""
    reviewer: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    modifications: Dict[str, Any] = Field(default_factory=dict)


# ============================================================================
# Main State Schema
# ============================================================================

class AdvisoryState(TypedDict):
    """
    Complete state for the advisory generation pipeline.

    This state flows through all nodes in the LangGraph StateGraph.
    Each node reads relevant fields and writes its outputs.
    """
    # Input
    user_query: str
    structured_input: Optional[Dict[str, Any]]
    session_id: str
    user_id: int

    # Pipeline outputs (populated by each agent)
    sensor_context: Optional[SensorContext]
    crop_requirement: Optional[CropRequirement]
    deficiency_summary: Optional[DeficiencySummary]
    fertilizer_candidates: List[FertilizerCandidate]
    fertilizer_recommendations: List[QuantityRecommendation]
    timing_advice: List[TimingAdvice]
    final_advisory: Optional[str]

    # Control flow
    current_node: str
    next_node: Optional[str]

    # Human-in-the-loop
    human_review: Optional[HumanReview]

    # Error handling
    error: Optional[str]
    error_node: Optional[str]

    # Metadata
    created_at: datetime
    updated_at: datetime
    metadata: Dict[str, Any]


# ============================================================================
# Helper Functions
# ============================================================================

def create_initial_state(
    user_query: str,
    session_id: str,
    user_id: int,
    structured_input: Optional[Dict[str, Any]] = None
) -> AdvisoryState:
    """Create initial state for a new advisory request."""
    now = datetime.utcnow()
    return AdvisoryState(
        user_query=user_query,
        structured_input=structured_input,
        session_id=session_id,
        user_id=user_id,
        sensor_context=None,
        crop_requirement=None,
        deficiency_summary=None,
        fertilizer_candidates=[],
        fertilizer_recommendations=[],
        timing_advice=[],
        final_advisory=None,
        current_node="supervisor",
        next_node=None,
        human_review=None,
        error=None,
        error_node=None,
        created_at=now,
        updated_at=now,
        metadata={}
    )


def update_state_timestamp(state: AdvisoryState) -> AdvisoryState:
    """Update the timestamp in state."""
    state["updated_at"] = datetime.utcnow()
    return state


def set_error_state(state: AdvisoryState, error: str, node: str) -> AdvisoryState:
    """Set error state and route to error handler."""
    state["error"] = error
    state["error_node"] = node
    state["current_node"] = "error_handler"
    state["next_node"] = "error_handler"
    return update_state_timestamp(state)


def advance_node(state: AdvisoryState, next_node: str) -> AdvisoryState:
    """Advance to the next node in the pipeline."""
    state["current_node"] = next_node
    state["next_node"] = next_node
    return update_state_timestamp(state)