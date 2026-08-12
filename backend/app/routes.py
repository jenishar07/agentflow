import uuid
from datetime import datetime
from typing import Dict, Any, List
from fastapi import APIRouter, BackgroundTasks, HTTPException, Path
from backend.app.models import WorkflowCreate, Workflow, Checkpoint, AuditEvent, ApprovalRequest, CrashLabInject
from backend.app.db import db_client
from backend.app.runner import run_workflow
from backend.app.crash_lab import inject_failure
from backend.app.risk import evaluate_risk
from backend.app.audit import log_event

router = APIRouter()

@router.post("/workflows", response_model=Dict[str, Any] if False else Any)
async def create_new_workflow(payload: WorkflowCreate):
    workflow_id = f"WF-{uuid.uuid4().hex[:6].upper()}"
    timestamp = datetime.utcnow().isoformat()
    
    # Setup initial state
    state = {
        "customer_id": payload.customer_id,
        "request_text": payload.request_text,
        "customer_info": None,
        "proposed_resolution": None,
        "action_proposal": None,
        "execution_result": None,
        "errors": []
    }
    
    # Setup Crash Lab config
    config = {
        "crash_lab_failure": payload.crash_lab_failure,
        "crash_lab_step": payload.crash_lab_step,
        "attempts": {}
    }
    
    workflow_doc = {
        "workflow_id": workflow_id,
        "status": "PENDING",
        "current_step": "analyze",
        "state": state,
        "config": config,
        "created_at": timestamp,
        "updated_at": timestamp
    }
    
    try:
        await db_client.db.workflows.insert_one(workflow_doc)
        await log_event(workflow_id, "analyze", "WORKFLOW_STARTED", {"request_text": payload.request_text})
        return workflow_doc
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create workflow: {e}")

@router.get("/workflows/{workflow_id}")
async def get_workflow(workflow_id: str = Path(...)):
    workflow = await db_client.db.workflows.find_one({"workflow_id": workflow_id})
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    # Convert _id to string or omit
    workflow["_id"] = str(workflow["_id"])
    return workflow

@router.post("/workflows/{workflow_id}/run")
async def run_agent_workflow(workflow_id: str, background_tasks: BackgroundTasks):
    workflow = await db_client.db.workflows.find_one({"workflow_id": workflow_id})
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    if workflow["status"] in ["COMPLETED", "completed"]:
        return {"status": "already_completed", "workflow_id": workflow_id}

    # Run in background using FastAPI BackgroundTasks
    background_tasks.add_task(run_workflow, workflow_id)
    return {"status": "running", "workflow_id": workflow_id}

@router.post("/workflows/{workflow_id}/resume")
async def resume_agent_workflow(workflow_id: str, background_tasks: BackgroundTasks):
    workflow = await db_client.db.workflows.find_one({"workflow_id": workflow_id})
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")

    await db_client.db.workflows.update_one(
        {"workflow_id": workflow_id},
        {"$set": {"status": "running", "updated_at": datetime.utcnow().isoformat()}}
    )
    
    # Resume run in background
    background_tasks.add_task(run_workflow, workflow_id)
    return {"status": "resumed", "workflow_id": workflow_id}

@router.get("/workflows/{workflow_id}/checkpoints")
async def get_workflow_checkpoints(workflow_id: str):
    cursor = db_client.db.checkpoints.find({"workflow_id": workflow_id}).sort("timestamp", 1)
    cps = await cursor.to_list(length=100)
    for cp in cps:
        cp["_id"] = str(cp["_id"])
    return cps

@router.post("/workflows/{workflow_id}/crash-lab/inject")
async def inject_crash_lab_failure(payload: CrashLabInject, workflow_id: str):
    workflow = await db_client.db.workflows.find_one({"workflow_id": workflow_id})
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    await inject_failure(workflow_id, payload.failure_type, payload.step)
    return {"status": "failure_injected", "workflow_id": workflow_id, "failure": payload.failure_type, "step": payload.step}

@router.get("/workflows/{workflow_id}/events")
async def get_workflow_events(workflow_id: str):
    cursor = db_client.db.events.find({"workflow_id": workflow_id}).sort("timestamp", 1)
    events = await cursor.to_list(length=200)
    for evt in events:
        evt["_id"] = str(evt["_id"])
    return events

@router.get("/workflows/{workflow_id}/risk")
async def get_current_risk(workflow_id: str):
    workflow = await db_client.db.workflows.find_one({"workflow_id": workflow_id})
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    
    state = workflow.get("state", {})
    proposal = state.get("action_proposal")
    if not proposal:
        return {"risk_score": 0.0, "decision": "ALLOW", "reasons": ["No active action proposal."]}
    
    risk_evaluation = await evaluate_risk(workflow_id, proposal)
    return risk_evaluation

@router.post("/approvals/{approval_id}/approve")
async def approve_approval_request(approval_id: str, background_tasks: BackgroundTasks):
    approval = await db_client.db.approvals.find_one({"approval_id": approval_id})
    if not approval:
        raise HTTPException(status_code=404, detail="Approval request not found")

    workflow_id = approval["workflow_id"]
    step_id = approval["step"]

    # 1. Update approval state
    await db_client.db.approvals.update_one(
        {"approval_id": approval_id},
        {"$set": {"status": "APPROVED", "updated_at": datetime.utcnow().isoformat()}}
    )

    # 2. Log APPROVAL_GRANTED event
    await log_event(
        workflow_id=workflow_id,
        step=step_id,
        event_type="APPROVAL_GRANTED",
        metadata={"approval_id": approval_id}
    )

    # 3. Resume workflow execution
    await db_client.db.workflows.update_one(
        {"workflow_id": workflow_id},
        {"$set": {"status": "running", "updated_at": datetime.utcnow().isoformat()}}
    )
    background_tasks.add_task(run_workflow, workflow_id)
    return {"status": "approved_and_resumed", "workflow_id": workflow_id}

@router.post("/approvals/{approval_id}/reject")
async def reject_approval_request(approval_id: str):
    approval = await db_client.db.approvals.find_one({"approval_id": approval_id})
    if not approval:
        raise HTTPException(status_code=404, detail="Approval request not found")

    workflow_id = approval["workflow_id"]
    step_id = approval["step"]

    # 1. Update approval state
    await db_client.db.approvals.update_one(
        {"approval_id": approval_id},
        {"$set": {"status": "REJECTED", "updated_at": datetime.utcnow().isoformat()}}
    )

    # 2. Log APPROVAL_REJECTED and ACTION_BLOCKED event
    await log_event(
        workflow_id=workflow_id,
        step=step_id,
        event_type="APPROVAL_REJECTED",
        metadata={"approval_id": approval_id}
    )
    
    await log_event(
        workflow_id=workflow_id,
        step=step_id,
        event_type="ACTION_BLOCKED",
        metadata={"approval_id": approval_id, "reason": "Human reviewer rejected the action."}
    )

    # 3. Mark workflow as FAILED (rejection is a termination)
    await db_client.db.workflows.update_one(
        {"workflow_id": workflow_id},
        {"$set": {"status": "failed", "updated_at": datetime.utcnow().isoformat()}}
    )
    return {"status": "rejected_and_halted", "workflow_id": workflow_id}

@router.get("/workflows/{workflow_id}/reliability")
async def get_workflow_reliability(workflow_id: str):
    # Fetch events
    cursor = db_client.db.events.find({"workflow_id": workflow_id})
    events = await cursor.to_list(length=500)

    failures_injected = sum(1 for e in events if e.get("event_type") == "FAILURE_INJECTED")
    blocked_unsafe_actions = sum(1 for e in events if e.get("event_type") == "ACTION_BLOCKED")
    checkpoints_created = sum(1 for e in events if e.get("event_type") == "CHECKPOINT_CREATED")
    
    # Calculate recovered failures
    # A recovery succeeds if we have a CHECKPOINT_RESTORED or recovery success,
    # or if the workflow is completed despite failures.
    # Let's count CHECKPOINT_RESTORED + successful RETRIES.
    checkpoint_restored_count = sum(1 for e in events if e.get("event_type") == "CHECKPOINT_RESTORED")
    
    # A successful retry means a STEP_COMPLETED happens after a STEP_FAILED without a ROLLBACK in between.
    # Let's count how many recoveries were started and completed.
    recoveries_started = sum(1 for e in events if e.get("event_type") == "RECOVERY_STARTED")
    
    workflow = await db_client.db.workflows.find_one({"workflow_id": workflow_id})
    workflow_completed = workflow.get("status") == "completed" if workflow else False

    failures_recovered = 0
    if failures_injected > 0:
        if workflow_completed:
            failures_recovered = failures_injected
        else:
            # If not completed, it recovered any that are currently resolved (e.g. checkpoint restored)
            failures_recovered = min(checkpoint_restored_count + recoveries_started, failures_injected)
    
    recovery_success_rate = 0.0
    if failures_injected > 0:
        recovery_success_rate = round(failures_recovered / failures_injected, 2)
    elif workflow_completed:
        # If completed with no failures, success rate is 1.0 (perfect execution)
        recovery_success_rate = 1.0

    # Calculate recovery time (average difference between STEP_FAILED and CHECKPOINT_RESTORED / next STEP_STARTED)
    failed_times = [datetime.fromisoformat(e["timestamp"]) for e in events if e.get("event_type") == "STEP_FAILED"]
    resumed_times = [datetime.fromisoformat(e["timestamp"]) for e in events if e.get("event_type") in ["CHECKPOINT_RESTORED", "WORKFLOW_RESUMED", "STEP_COMPLETED"] and "attempt" not in e.get("metadata", {})]
    
    recovery_durations = []
    # Match pairs of fail/resume
    for ft in failed_times:
        # Find the first resume time after ft
        later_resumes = [rt for rt in resumed_times if rt > ft]
        if later_resumes:
            duration = (min(later_resumes) - ft).total_seconds()
            recovery_durations.append(duration)

    avg_recovery_time = round(sum(recovery_durations) / len(recovery_durations), 2) if recovery_durations else 0.0

    return {
        "failures_injected": failures_injected,
        "failures_recovered": failures_recovered,
        "recovery_success_rate": recovery_success_rate,
        "blocked_unsafe_actions": blocked_unsafe_actions,
        "workflow_completed": workflow_completed,
        "recovery_time": avg_recovery_time,
        "checkpoints_created": checkpoints_created
    }
