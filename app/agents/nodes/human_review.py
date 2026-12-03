"""
Human-in-the-Loop Review Node
==============================
Handles human review of advisory before final output.
"""
from typing import Dict, Any
import logging

from app.agents.state import AdvisoryState, advance_node, set_error_state, HumanReview

logger = logging.getLogger(__name__)


async def human_review_node(state: AdvisoryState) -> AdvisoryState:
    """
    Human review node - handles human-in-the-loop review.

    This node:
    1. Checks if human review is pending
    2. If approved, continues to end
    3. If rejected, routes to error_handler or allows modification
    4. If modified, applies changes and continues
    """
    logger.info(f"Human review node processing session {state.get('session_id', 'unknown')}")

    try:
        human_review = state.get("human_review")

        if not human_review:
            # No review needed, proceed
            logger.info("No human review pending, proceeding to end")
            return advance_node(state, "end")

        # Check review status
        if human_review.status == "approved":
            logger.info(f"Human review approved by {human_review.reviewer}")
            # Apply any modifications
            if human_review.modifications:
                logger.info(f"Applying modifications: {human_review.modifications}")
                _apply_modifications(state, human_review.modifications)
            return advance_node(state, "end")

        elif human_review.status == "rejected":
            logger.warning(f"Human review rejected by {human_review.reviewer}: {human_review.reason}")
            return set_error_state(state, f"Advisory rejected: {human_review.reason}", "human_review")

        elif human_review.status == "modified":
            logger.info(f"Human review modified by {human_review.reviewer}")
            # Apply modifications
            if human_review.modifications:
                _apply_modifications(state, human_review.modifications)
            return advance_node(state, "end")

        else:
            # Status is "pending" - in a real system, this would pause
            # For now, we log and continue (auto-approve for demo)
            logger.info("Human review pending - auto-approving for demo")
            from datetime import datetime
            state["human_review"] = HumanReview(
                status="approved",
                reason="Auto-approved for demo",
                reviewer="system",
                reviewed_at=datetime.utcnow(),
                modifications={}
            )
            return advance_node(state, "end")

    except Exception as e:
        logger.exception("Human review node failed")
        return set_error_state(state, f"Human review error: {str(e)}", "human_review")


def _apply_modifications(state: AdvisoryState, modifications: Dict[str, Any]) -> None:
    """Apply human modifications to the advisory state."""
    try:
        # Allow modifying the final advisory text
        if "final_advisory" in modifications:
            state["final_advisory"] = modifications["final_advisory"]
            logger.info("Applied modification to final_advisory")

        # Allow modifying fertilizer recommendations
        if "fertilizer_recommendations" in modifications:
            from app.agents.state import QuantityRecommendation
            new_recs = []
            for rec_data in modifications["fertilizer_recommendations"]:
                new_recs.append(QuantityRecommendation(**rec_data))
            state["fertilizer_recommendations"] = new_recs
            logger.info("Applied modifications to fertilizer_recommendations")

        # Allow modifying timing advice
        if "timing_advice" in modifications:
            from app.agents.state import TimingAdvice
            new_timing = []
            for advice_data in modifications["timing_advice"]:
                new_timing.append(TimingAdvice(**advice_data))
            state["timing_advice"] = new_timing
            logger.info("Applied modifications to timing_advice")

    except Exception as e:
        logger.warning(f"Failed to apply some modifications: {e}")


async def request_human_review(state: AdvisoryState, reason: str) -> AdvisoryState:
    """
    Helper to request human review from outside the graph.

    This can be called from API endpoints to trigger review.
    """
    from app.agents.state import HumanReview
    from datetime import datetime

    state["human_review"] = HumanReview(
        status="pending",
        reason=reason,
        reviewer=None,
        reviewed_at=None,
        modifications={}
    )
    state["current_node"] = "human_review"
    state["next_node"] = "human_review"
    return state