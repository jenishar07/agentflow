import logging
from typing import Dict, Any, List, Optional
from typing_extensions import TypedDict
from anthropic import Anthropic
from backend.app.config import settings

logger = logging.getLogger("agentflow.agent")

# Define LangGraph state dictionary
class AgentState(TypedDict):
    workflow_id: str
    customer_id: str
    request_text: str
    customer_info: Optional[Dict[str, Any]]
    proposed_resolution: Optional[str]
    action_proposal: Optional[Dict[str, Any]]
    execution_result: Optional[Dict[str, Any]]
    current_step: str
    status: str
    errors: List[str]

# Real Claude client initialization
def get_claude_response(prompt: str) -> str:
    if not settings.ANTHROPIC_API_KEY:
        raise ValueError("ANTHROPIC_API_KEY not configured")
    client = Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    response = client.messages.create(
        model="claude-3-5-sonnet-20240620",
        max_tokens=1000,
        temperature=0,
        messages=[{"role": "user", "content": prompt}]
    )
    return response.content[0].text

# LangGraph Node 1: Analyze customer request
async def analyze_request(state: AgentState) -> Dict[str, Any]:
    logger.info(f"[{state['workflow_id']}] Node 1: Analyzing customer request")
    req = state["request_text"].lower()
    
    # Check for empty input
    if not req.strip():
        raise ValueError("Empty customer request text")

    # If Claude is configured, use it for reasoning
    analysis = ""
    if settings.ANTHROPIC_API_KEY:
        try:
            prompt = f"Analyze this customer support request: '{state['request_text']}'. Identify the intent and key parameters."
            analysis = get_claude_response(prompt)
        except Exception as e:
            logger.error(f"Claude API analysis failed: {e}")
            # Fall through to simulation

    if not analysis:
        # Simulated analysis logic
        if "billing" in req or "charge" in req or "refund" in req:
            intent = "billing_inquiry"
        elif "delete" in req or "cancel" in req or "remove" in req:
            intent = "account_deletion"
        elif "upgrade" in req or "vip" in req or "tier" in req:
            intent = "tier_upgrade"
        else:
            intent = "general_support"
        analysis = f"Identified intent: {intent}"

    return {
        "current_step": "analyze",
        "state": {
            **state,
            "intent": analysis
        }
    }

# LangGraph Node 2: Retrieve customer information
async def retrieve_customer(state: AgentState) -> Dict[str, Any]:
    logger.info(f"[{state['workflow_id']}] Node 2: Retrieving customer info")
    
    # Retrieve customer from mock registry
    customer_id = state.get("customer_id", "unknown")
    customer_db = {
        "123": {"customer_id": "123", "name": "Alice Smith", "email": "alice@example.com", "tier": "gold", "status": "active"},
        "456": {"customer_id": "456", "name": "Bob Jones", "email": "bob@example.com", "tier": "free", "status": "suspended"},
    }
    
    info = customer_db.get(customer_id, {"customer_id": customer_id, "name": "Generic Customer", "email": "unknown@example.com", "tier": "free", "status": "active"})
    
    return {
        "current_step": "retrieve",
        "customer_info": info
    }

# LangGraph Node 3: Generate proposed resolution
async def generate_resolution(state: AgentState) -> Dict[str, Any]:
    logger.info(f"[{state['workflow_id']}] Node 3: Generating proposed resolution")
    
    req = state["request_text"].lower()
    customer_info = state.get("customer_info") or {}
    tier = customer_info.get("tier", "free")
    
    # Propose action based on request
    # support_agent policies:
    # search_customer -> ALLOW
    # create_ticket -> ALLOW
    # update_customer -> HUMAN_APPROVAL
    # delete_customer -> BLOCK
    
    action = "create_ticket"
    tool = "ticket_api"
    params = {"subject": "General Ticket", "customer_id": state["customer_id"]}
    confidence = 0.95
    
    if "upgrade" in req or "vip" in req:
        action = "update_customer"
        tool = "customer_api"
        params = {"customer_id": state["customer_id"], "tier": "vip"}
        confidence = 0.85
    elif "delete" in req or "cancel" in req:
        action = "delete_customer"
        tool = "customer_api"
        params = {"customer_id": state["customer_id"]}
        confidence = 0.98
    elif "update" in req or "status" in req or "resolved" in req:
        action = "update_customer"
        tool = "customer_api"
        params = {"customer_id": state["customer_id"], "status": "resolved"}
        confidence = 0.82

    # Call LLM if available
    proposed_text = ""
    if settings.ANTHROPIC_API_KEY:
        try:
            prompt = f"Based on customer info: {customer_info} and request: '{state['request_text']}', write a polite 1-sentence customer response."
            proposed_text = get_claude_response(prompt)
        except Exception as e:
            logger.error(f"Claude API resolution failed: {e}")

    if not proposed_text:
        proposed_text = f"Proposed resolution: Run tool {tool} with action {action}."

    action_proposal = {
        "action": action,
        "tool": tool,
        "parameters": params,
        "confidence": confidence
    }

    return {
        "current_step": "generate",
        "proposed_resolution": proposed_text,
        "action_proposal": action_proposal
    }

# LangGraph Node 4: Perform external action (execution gate intercepts this)
async def execute_action(state: AgentState) -> Dict[str, Any]:
    logger.info(f"[{state['workflow_id']}] Node 4: Performing external action")
    
    # Node 4 executes the external action proposal.
    # Note: In our architecture, the runner will call the Execution Gate.
    # If allowed, we update the customer record.
    action_proposal = state.get("action_proposal")
    if not action_proposal:
        return {"current_step": "update", "execution_result": {"status": "skipped", "reason": "No action proposed"}}

    action = action_proposal.get("action")
    params = action_proposal.get("parameters", {})
    
    # Perform the simulated tool action
    result = {
        "status": "success",
        "action_executed": action,
        "parameters": params,
        "timestamp": "2026-08-12T10:18:42+05:30"
    }
    
    return {
        "current_step": "update",
        "execution_result": result
    }

# LangGraph Node 5: Finish workflow
async def complete_workflow(state: AgentState) -> Dict[str, Any]:
    logger.info(f"[{state['workflow_id']}] Node 5: Completing workflow")
    return {
        "current_step": "complete",
        "status": "completed"
    }
