"""
Agent Nodes Package
===================
All specialized agent nodes for the advisory pipeline.
"""

from app.agents.nodes.supervisor import (
    supervisor_node,
    supervisor_node_with_llm
)

from app.agents.nodes.sensor_agent import (
    sensor_agent_node
)

from app.agents.nodes.crop_agent import (
    crop_agent_node
)

from app.agents.nodes.deficiency_agent import (
    deficiency_agent_node
)

from app.agents.nodes.selection_agent import (
    selection_agent_node
)

from app.agents.nodes.quantity_agent import (
    quantity_agent_node
)

from app.agents.nodes.timing_agent import (
    timing_agent_node
)

from app.agents.nodes.advisory_agent import (
    advisory_agent_node
)

from app.agents.nodes.human_review import (
    human_review_node,
    request_human_review
)

from app.agents.nodes.error_handler import (
    error_handler_node,
    error_recovery_suggestions
)

__all__ = [
    # Supervisor
    "supervisor_node",
    "supervisor_node_with_llm",

    # Pipeline nodes
    "sensor_agent_node",
    "crop_agent_node",
    "deficiency_agent_node",
    "selection_agent_node",
    "quantity_agent_node",
    "timing_agent_node",
    "advisory_agent_node",

    # Special nodes
    "human_review_node",
    "request_human_review",
    "error_handler_node",
    "error_recovery_suggestions",
]