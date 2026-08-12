from pydantic import BaseModel, Field
from typing import Dict, Any, List, Optional
from datetime import datetime

# Workflow Models
class WorkflowCreate(BaseModel):
    customer_id: str
    request_text: str
    crash_lab_failure: Optional[str] = None  # API_TIMEOUT, etc.
    crash_lab_step: Optional[str] = None     # Step 1, Step 2, etc.

class Workflow(BaseModel):
    workflow_id: str
    status: str  # PENDING, RUNNING, WAITING_FOR_APPROVAL, COMPLETED, FAILED, RECOVERING
    current_step: str  # analyze, retrieve, generate, update, complete
    state: Dict[str, Any]
    config: Dict[str, Any]
    created_at: str
    updated_at: str

# Checkpoint Models
class Checkpoint(BaseModel):
    checkpoint_id: str
    workflow_id: str
    step_id: str
    state: Dict[str, Any]
    metadata: Dict[str, Any]
    timestamp: str

# Audit Event Models
class AuditEvent(BaseModel):
    event_id: str
    workflow_id: str
    step: str
    event_type: str
    timestamp: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    risk_score: Optional[float] = None
    decision: Optional[str] = None

# Approval Request Models
class ApprovalRequest(BaseModel):
    approval_id: str
    workflow_id: str
    step: str
    status: str  # PENDING, APPROVED, REJECTED
    action: str
    tool: str
    parameters: Dict[str, Any]
    risk_score: float
    reasons: List[str]
    created_at: str

# Execution Models
class Execution(BaseModel):
    execution_id: str
    workflow_id: str
    step_id: str
    action: str
    tool: str
    parameters: Dict[str, Any]
    idempotency_key: str
    status: str  # PENDING, SUCCESS, FAILED, UNKNOWN_EXECUTION_STATE
    result: Optional[Dict[str, Any]] = None
    timestamp: str

# Crash Lab Inject Request
class CrashLabInject(BaseModel):
    failure_type: str  # API_TIMEOUT, TOOL_FAILURE, etc.
    step: str          # Step 1, Step 2, etc.
