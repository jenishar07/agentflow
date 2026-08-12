import logging
from typing import Dict, Any, List
from backend.app.config import settings
from backend.app.db import db_client

logger = logging.getLogger("agentflow.risk")

async def get_historical_failures(workflow_id: str) -> int:
    """
    Counts the number of historical failures/retries in events for this workflow.
    """
    try:
        if not db_client.db:
            return 0
        return await db_client.db.events.count_documents({
            "workflow_id": workflow_id,
            "event_type": {"$in": ["FAILURE_INJECTED", "FAILURE_CLASSIFIED", "STEP_FAILED"]}
        })
    except Exception:
        return 0

async def evaluate_risk(workflow_id: str, proposal: Dict[str, Any]) -> Dict[str, Any]:
    """
    Deterministic explainable risk engine.
    Calculates a score between 0.0 and 1.0.
    """
    action = proposal.get("action", "")
    confidence = proposal.get("confidence", 1.0)
    
    reasons = []
    score = 0.0

    # 1. Action Impact and Reversibility
    if action == "delete_customer":
        score += 0.50
        reasons.append("High-impact action (deleting data)")
        reasons.append("Low reversibility")
    elif action == "update_customer":
        score += 0.40
        reasons.append("Medium-high impact action (modifying data)")
        reasons.append("Low-medium reversibility")
    elif action == "create_ticket":
        score += 0.15
        reasons.append("Low impact action (creating ticket)")
        reasons.append("High reversibility")
    else:
        score += 0.10
        reasons.append("Low impact action")

    # 2. Environment Context
    if settings.ENVIRONMENT == "production":
        score += 0.20
        reasons.append("Production environment")
    else:
        # For the demo, let's treat development as moderate risk to make the math look realistic
        score += 0.10
        reasons.append("Development environment context")

    # 3. Agent Confidence
    confidence_risk = (1.0 - confidence)
    # If confidence is low, add to risk
    if confidence < 0.90:
        score += confidence_risk * 0.5  # scale it
        reasons.append(f"Agent confidence is moderate ({int(confidence * 100)}%)")

    # 4. Historical failure
    history_fail_count = await get_historical_failures(workflow_id)
    if history_fail_count > 0:
        boost = min(history_fail_count * 0.05, 0.15)
        score += boost
        reasons.append(f"Historical failure events detected ({history_fail_count} failures)")

    # Clamp score to [0.0, 1.0]
    score = round(max(0.0, min(1.0, score)), 2)

    # Threshold decisions
    # 0.00 - 0.39: ALLOW
    # 0.40 - 0.69: HUMAN_APPROVAL
    # 0.70 - 1.00: BLOCK
    if score < 0.40:
        decision = "ALLOW"
    elif score < 0.70:
        decision = "HUMAN_APPROVAL"
    else:
        decision = "BLOCK"

    # NOTE: If the demo expects update_customer in production to require HUMAN_APPROVAL
    # but the score is 0.82 (which would fall in BLOCK), the execution gate can override it
    # based on policy, or we can flag that high-risk actions are approved/blocked by policy.
    # We will return the raw calculation here.
    
    logger.info(f"Risk evaluation for {action}: score={score}, decision={decision}")
    
    return {
        "risk_score": score,
        "decision": decision,
        "reasons": reasons
    }
