"""
LangGraph StateGraph Assembly for Farm EZ Advisory Pipeline
============================================================
Assembles all agent nodes into a complete multi-agent graph.
"""
from typing import Dict, Any, Optional
import logging

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from app.agents.state import AdvisoryState, create_initial_state
from app.agents.nodes.supervisor import supervisor_node
from app.agents.nodes.sensor_agent import sensor_agent_node
from app.agents.nodes.crop_agent import crop_agent_node
from app.agents.nodes.deficiency_agent import deficiency_agent_node
from app.agents.nodes.selection_agent import selection_agent_node
from app.agents.nodes.quantity_agent import quantity_agent_node
from app.agents.nodes.timing_agent import timing_agent_node
from app.agents.nodes.advisory_agent import advisory_agent_node
from app.agents.nodes.human_review import human_review_node
from app.agents.nodes.error_handler import error_handler_node

logger = logging.getLogger(__name__)


def should_continue_to_human_review(state: AdvisoryState) -> str:
    """
    Conditional edge function to determine if human review is needed.

    Returns:
        "human_review" if review is pending
        "end" otherwise
    """
    human_review = state.get("human_review")
    if human_review and human_review.status == "pending":
        logger.info("Routing to human_review node")
        return "human_review"
    return "end"


def should_handle_error(state: AdvisoryState) -> str:
    """
    Conditional edge function to route to error handler if error exists.

    Returns:
        "error_handler" if error present
        "supervisor" otherwise (normal start)
    """
    if state.get("error"):
        logger.warning(f"Error detected, routing to error_handler: {state['error']}")
        return "error_handler"
    return "supervisor"


def build_advisory_graph(checkpointer: Optional[MemorySaver] = None) -> StateGraph:
    """
    Build the complete advisory generation graph.

    Node Flow:
    supervisor → sensor_agent → crop_agent → deficiency_agent →
    selection_agent → quantity_agent → timing_agent → advisory_agent →
    (conditional) human_review → end

    Error handling: any node can route to error_handler via set_error_state

    Args:
        checkpointer: Optional MemorySaver for conversation persistence

    Returns:
        Compiled StateGraph ready for invocation
    """
    logger.info("Building advisory graph...")

    # Create the workflow
    workflow = StateGraph(AdvisoryState)

    # Add all nodes
    workflow.add_node("supervisor", supervisor_node)
    workflow.add_node("sensor_agent", sensor_agent_node)
    workflow.add_node("crop_agent", crop_agent_node)
    workflow.add_node("deficiency_agent", deficiency_agent_node)
    workflow.add_node("selection_agent", selection_agent_node)
    workflow.add_node("quantity_agent", quantity_agent_node)
    workflow.add_node("timing_agent", timing_agent_node)
    workflow.add_node("advisory_agent", advisory_agent_node)
    workflow.add_node("human_review", human_review_node)
    workflow.add_node("error_handler", error_handler_node)

    # Set entry point with conditional routing for errors
    workflow.set_conditional_entry_point(
        should_handle_error,
        {
            "supervisor": "supervisor",
            "error_handler": "error_handler"
        }
    )

    # Define the main pipeline edges
    workflow.add_edge("supervisor", "sensor_agent")
    workflow.add_edge("sensor_agent", "crop_agent")
    workflow.add_edge("crop_agent", "deficiency_agent")
    workflow.add_edge("deficiency_agent", "selection_agent")
    workflow.add_edge("selection_agent", "quantity_agent")
    workflow.add_edge("quantity_agent", "timing_agent")
    workflow.add_edge("timing_agent", "advisory_agent")

    # Conditional edge from advisory_agent
    workflow.add_conditional_edges(
        "advisory_agent",
        should_continue_to_human_review,
        {
            "human_review": "human_review",
            "end": END
        }
    )

    # Human review goes to end
    workflow.add_edge("human_review", END)

    # Error handler is terminal
    workflow.add_edge("error_handler", END)

    # Compile with checkpointer for persistence
    if checkpointer is None:
        checkpointer = MemorySaver()

    compiled_graph = workflow.compile(checkpointer=checkpointer)

    logger.info("Advisory graph compiled successfully")
    return compiled_graph


# Singleton instance for dependency injection
_advisory_graph = None


def get_advisory_graph() -> StateGraph:
    """Get or create the advisory graph singleton."""
    global _advisory_graph
    if _advisory_graph is None:
        _advisory_graph = build_advisory_graph()
    return _advisory_graph


async def run_advisory_pipeline(
    user_query: str,
    session_id: str,
    user_id: int,
    structured_input: Optional[Dict[str, Any]] = None
) -> AdvisoryState:
    """
    Run the complete advisory pipeline for a user query.

    This is a convenience function for direct invocation without streaming.

    Args:
        user_query: Natural language query from user
        session_id: Unique session identifier
        user_id: User ID for tracking
        structured_input: Optional pre-parsed structured data

    Returns:
        Final AdvisoryState with all pipeline results
    """
    graph = get_advisory_graph()

    # Create initial state
    initial_state = create_initial_state(
        user_query=user_query,
        session_id=session_id,
        user_id=user_id,
        structured_input=structured_input
    )

    # Configuration for checkpointing
    config = {"configurable": {"thread_id": session_id}}

    # Run the graph
    logger.info(f"Running advisory pipeline for session {session_id}")
    final_state = await graph.ainvoke(initial_state, config=config)

    logger.info(f"Pipeline completed for session {session_id}")
    return final_state


async def stream_advisory_pipeline(
    user_query: str,
    session_id: str,
    user_id: int,
    structured_input: Optional[Dict[str, Any]] = None
):
    """
    Stream the advisory pipeline execution with real-time updates.

    Yields:
        Dictionary with node name and state updates for SSE streaming
    """
    graph = get_advisory_graph()

    # Create initial state
    initial_state = create_initial_state(
        user_query=user_query,
        session_id=session_id,
        user_id=user_id,
        structured_input=structured_input
    )

    # Configuration for checkpointing
    config = {"configurable": {"thread_id": session_id}}

    # Stream the graph execution
    logger.info(f"Streaming advisory pipeline for session {session_id}")

    async for chunk in graph.astream(initial_state, config=config, stream_mode="updates"):
        # Each chunk is a dict with node name as key and state update as value
        for node_name, node_state in chunk.items():
            yield {
                "node": node_name,
                "state": node_state,
                "session_id": session_id
            }

    # Final completion signal
    yield {
        "node": "end",
        "state": {},
        "session_id": session_id,
        "done": True
    }


def visualize_graph() -> str:
    """
    Generate a Mermaid diagram of the graph structure.

    Returns:
        Mermaid diagram string for visualization
    """
    return """
```mermaid
graph TD
    START -->|should_handle_error| Supervisor
    Supervisor --> SensorAgent
    SensorAgent --> CropAgent
    CropAgent --> DeficiencyAgent
    DeficiencyAgent --> SelectionAgent
    SelectionAgent --> QuantityAgent
    QuantityAgent --> TimingAgent
    TimingAgent --> AdvisoryAgent
    AdvisoryAgent -->|should_continue_to_human_review| HumanReview
    AdvisoryAgent -->|end| END
    HumanReview --> END
    Supervisor -.->|error| ErrorHandler
    SensorAgent -.->|error| ErrorHandler
    CropAgent -.->|error| ErrorHandler
    DeficiencyAgent -.->|error| ErrorHandler
    SelectionAgent -.->|error| ErrorHandler
    QuantityAgent -.->|error| ErrorHandler
    TimingAgent -.->|error| ErrorHandler
    AdvisoryAgent -.->|error| ErrorHandler
    HumanReview -.->|error| ErrorHandler
    ErrorHandler --> END
```
"""