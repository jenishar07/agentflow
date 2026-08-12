import logging
from typing import Dict, Any, Optional
from backend.app.db import db_client
from backend.app.audit import log_event

logger = logging.getLogger("agentflow.crash_lab")

# Mapping steps from the UI representation to node step_ids
STEP_MAP = {
    "step 1": "analyze",
    "step1": "analyze",
    "analyze request": "analyze",
    "analyze customer request": "analyze",
    "analyze": "analyze",
    
    "step 2": "retrieve",
    "step2": "retrieve",
    "retrieve customer": "retrieve",
    "retrieve customer info": "retrieve",
    "retrieve customer information": "retrieve",
    "retrieve": "retrieve",
    
    "step 3": "generate",
    "step3": "generate",
    "generate resolution": "generate",
    "generate a proposed resolution": "generate",
    "generate": "generate",
    
    "step 4": "update",
    "step4": "update",
    "update customer": "update",
    "update customer record": "update",
    "perform action": "update",
    "execute_action": "update",
    "update": "update"
}

def normalize_step(step_name: str) -> str:
    """
    Normalizes different ways step names can be provided from the UI or code.
    """
    cleaned = str(step_name).strip().lower()
    return STEP_MAP.get(cleaned, cleaned)

async def inject_failure(workflow_id: str, failure_type: str, step: str):
    """
    Saves the failure injection config to the workflow's configuration.
    """
    norm_step = normalize_step(step)
    try:
        await db_client.db.workflows.update_one(
            {"workflow_id": workflow_id},
            {
                "$set": {
                    "config.crash_lab_failure": failure_type,
                    "config.crash_lab_step": norm_step
                }
            }
        )
        logger.info(f"Crash Lab failure '{failure_type}' injected for workflow {workflow_id} at step '{norm_step}'")
        await log_event(
            workflow_id=workflow_id,
            step=norm_step,
            event_type="FAILURE_INJECTED",
            metadata={"failure_type": failure_type, "step_configured": step}
        )
    except Exception as e:
        logger.error(f"Failed to inject crash lab failure: {e}")
        raise e

async def check_and_trigger_failure(workflow_id: str, step_id: str, workflow_doc: Dict[str, Any]):
    """
    Checks if a failure should be triggered at this step, and if so,
    clears the trigger and raises the simulated exception.
    """
    config = workflow_doc.get("config", {})
    injected_failure = config.get("crash_lab_failure")
    injected_step = config.get("crash_lab_step")

    if not injected_failure or not injected_step:
        return

    # Normalize step names to make comparison robust
    if normalize_step(injected_step) == normalize_step(step_id):
        # Clear the failure so it only triggers once (allowing recovery/retries to succeed)
        await db_client.db.workflows.update_one(
            {"workflow_id": workflow_id},
            {
                "$set": {
                    "config.crash_lab_failure": None,
                    "config.crash_lab_step": None
                }
            }
        )

        logger.warning(f"CRASH LAB TRIGGERED: Injecting {injected_failure} at step {step_id}")
        
        # Raise corresponding exceptions
        if injected_failure == "API_TIMEOUT":
            raise TimeoutError("Simulated API timeout occurred.")
        elif injected_failure == "TOOL_FAILURE":
            raise RuntimeError("Simulated external tool connection failure.")
        elif injected_failure == "LLM_FAILURE":
            raise ValueError("Simulated LLM API parsing failure.")
        elif injected_failure == "DATABASE_FAILURE":
            raise ConnectionError("Simulated MongoDB connection lost.")
        elif injected_failure == "INVALID_OUTPUT":
            raise ValueError("Simulated schema mismatch: missing required field 'action'.")
        elif injected_failure == "PERMISSION_VIOLATION":
            raise PermissionError("Simulated security policy violation: write access denied.")
        else:
            raise Exception(f"Simulated unknown failure: {injected_failure}")
