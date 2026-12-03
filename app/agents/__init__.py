"""
Farm EZ Agents Package
======================
Multi-agent LangGraph orchestration for agricultural advisory.
"""

from app.agents.graph import (
    build_advisory_graph,
    get_advisory_graph,
    run_advisory_pipeline,
    stream_advisory_pipeline,
    visualize_graph
)

from app.agents.state import (
    AdvisoryState,
    SensorContext,
    CropRequirement,
    DeficiencySummary,
    FertilizerCandidate,
    QuantityRecommendation,
    TimingAdvice,
    HumanReview,
    create_initial_state,
    advance_node,
    set_error_state
)

# Import all nodes for easy access
from app.agents.nodes import (
    supervisor_node,
    sensor_agent_node,
    crop_agent_node,
    deficiency_agent_node,
    selection_agent_node,
    quantity_agent_node,
    timing_agent_node,
    advisory_agent_node,
    human_review_node,
    error_handler_node
)

__all__ = [
    # Graph functions
    "build_advisory_graph",
    "get_advisory_graph",
    "run_advisory_pipeline",
    "stream_advisory_pipeline",
    "visualize_graph",

    # State models
    "AdvisoryState",
    "SensorContext",
    "CropRequirement",
    "DeficiencySummary",
    "FertilizerCandidate",
    "QuantityRecommendation",
    "TimingAdvice",
    "HumanReview",

    # State helpers
    "create_initial_state",
    "advance_node",
    "set_error_state",

    # Nodes
    "supervisor_node",
    "sensor_agent_node",
    "crop_agent_node",
    "deficiency_agent_node",
    "selection_agent_node",
    "quantity_agent_node",
    "timing_agent_node",
    "advisory_agent_node",
    "human_review_node",
    "error_handler_node",
]