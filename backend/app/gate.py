import logging
import uuid
from datetime import datetime
from typing import Dict, Any, Optional
from backend.app.policy import check_policy
from backend.app.risk import evaluate_risk
from backend.app.db import db_client
from backend.app.audit import log_event
from backend.app.crash_lab import check_and_trigger_failure

logger = logging.getLogger("agentflow.gate")

class WaitingForApprovalException(Exception):
    def __init__(self, approval_id: str, message: str = "Action requires human approval"):
        self.approval_id = approval_id
        self.message = message
        super().__init__(self.message)

class ActionBlockedException(Exception):
    def __init__(self, message: str = "Action blocked by policy or risk policy"):
        self.message = message
        super().__init__(self.message)

async def evaluate_and_gate_action(
    workflow_id: str,
    step_id: str,
    proposal: Dict[str, Any],
    workflow_doc: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Central execution gate that checks Policy, Risk, and Crash Lab.
    Returns the final decision and registers approval requests if needed.
    """
    action = proposal.get("action", "")
    tool = proposal.get("tool", "")
    parameters = proposal.get("parameters", {})
    confidence = proposal.get("confidence", 1.0)

    # 1. Audit Start Check
    await log_event(workflow_id, step_id, "POLICY_CHECKED", {"action": action, "tool": tool})
    await log_event(workflow_id, step_id, "RISK_EVALUATED", {"action": action, "confidence": confidence})

    # 2. Check Crash Lab for Injected Failures first (Failure Injection Point)
    await check_and_trigger_failure(workflow_id, step_id, workflow_doc)

    # 3. Policy Check
    policy_res = await check_policy("support_agent", proposal)
    policy_decision = policy_res["decision"]

    # 4. Risk Evaluation
    risk_res = await evaluate_risk(workflow_id, proposal)
    risk_score = risk_res["risk_score"]
    risk_decision = risk_res["decision"]
    reasons = risk_res["reasons"]

    # 5. Resolve final gate decision
    if policy_decision == "BLOCK":
        final_decision = "BLOCK"
        reasons.append("Policy explicitly blocks this action")
    elif policy_decision == "HUMAN_APPROVAL":
        final_decision = "HUMAN_APPROVAL"
        reasons.append("Policy requires human approval for this action")
    else:
        # Policy is ALLOW, defer to risk
        final_decision = risk_decision

    # 6. Apply Execution Decision
    if final_decision == "BLOCK":
        await log_event(
            workflow_id=workflow_id,
            step=step_id,
            event_type="ACTION_BLOCKED",
            metadata={"proposal": proposal, "reasons": reasons},
            risk_score=risk_score,
            decision="BLOCK"
        )
        raise ActionBlockedException(f"Action '{action}' was blocked by the execution gate. Reasons: {reasons}")

    elif final_decision == "HUMAN_APPROVAL":
        # Create an approval record in MongoDB
        approval_id = f"APP-{uuid.uuid4().hex[:6].upper()}"
        approval_doc = {
            "approval_id": approval_id,
            "workflow_id": workflow_id,
            "step": step_id,
            "status": "PENDING",
            "action": action,
            "tool": tool,
            "parameters": parameters,
            "risk_score": risk_score,
            "reasons": reasons,
            "created_at": datetime.utcnow().isoformat()
        }
        await db_client.db.approvals.insert_one(approval_doc)
        
        await log_event(
            workflow_id=workflow_id,
            step=step_id,
            event_type="APPROVAL_REQUESTED",
            metadata={"approval_id": approval_id, "proposal": proposal, "reasons": reasons},
            risk_score=risk_score,
            decision="HUMAN_APPROVAL"
        )
        
        # Halt execution by raising custom exception
        raise WaitingForApprovalException(
            approval_id=approval_id,
            message=f"Action '{action}' on tool '{tool}' requires human approval. Score: {risk_score}"
        )

    # final_decision is ALLOW
    await log_event(
        workflow_id=workflow_id,
        step=step_id,
        event_type="ACTION_ALLOWED",
        metadata={"proposal": proposal},
        risk_score=risk_score,
        decision="ALLOW"
    )

    return {
        "decision": "ALLOW",
        "risk_score": risk_score,
        "reasons": reasons
    }
