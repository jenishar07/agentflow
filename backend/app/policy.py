import logging
from typing import Dict, Any

logger = logging.getLogger("agentflow.policy")

# Hardcoded rules for support_agent as defined in the requirements
POLICIES = {
    "support_agent": {
        "search_customer": "ALLOW",
        "create_ticket": "ALLOW",
        "update_customer": "HUMAN_APPROVAL",
        "delete_customer": "BLOCK"
    }
}

async def check_policy(agent_id: str, proposal: Dict[str, Any]) -> Dict[str, Any]:
    """
    Evaluates policy permissions for the proposed action.
    """
    action = proposal.get("action", "")
    tool = proposal.get("tool", "")
    
    agent_policies = POLICIES.get(agent_id, {})
    decision = agent_policies.get(action)
    
    if not decision:
        # Default fallback policy is BLOCK if action is unknown (secure by default)
        decision = "BLOCK"
        reason = f"Action '{action}' is not explicitly defined in the policy ACL for {agent_id}."
    else:
        reason = f"Policy rules for '{agent_id}' specify '{decision}' for action '{action}'."

    logger.info(f"Policy evaluation for agent={agent_id}, action={action}: decision={decision}")
    
    return {
        "decision": decision,
        "reason": reason,
        "action": action,
        "tool": tool
    }
