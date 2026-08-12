import logging
from typing import Dict, Any, Tuple

logger = logging.getLogger("agentflow.recovery")

def classify_failure(exception: Exception) -> Tuple[str, str]:
    """
    Classifies a raised exception into a failure type and recovery strategy.
    Returns (failure_type, recovery_strategy).
    """
    exc_type = type(exception).__name__
    msg = str(exception).lower()

    # Match based on exceptions or message contents
    if "timeout" in msg or exc_type == "TimeoutError":
        return "API_TIMEOUT", "RETRY"
    elif "permission" in msg or exc_type == "PermissionError":
        return "PERMISSION_VIOLATION", "BLOCK"
    elif "connection" in msg or "database" in msg or exc_type == "ConnectionError":
        return "STATE_DATABASE_FAILURE", "ROLLBACK"
    elif "schema" in msg or "output" in msg or "invalid" in msg:
        return "INVALID_OUTPUT", "RETRY"
    elif "tool" in msg or exc_type == "RuntimeError":
        return "TEMPORARY_TOOL_FAILURE", "RETRY"
    elif exc_type == "ValueError":
        return "TEMPORARY_TOOL_FAILURE", "RETRY"
    else:
        return "UNKNOWN_EXECUTION_STATE", "ESCALATE"
