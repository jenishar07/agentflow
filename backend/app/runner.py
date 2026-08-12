import logging
import uuid
from datetime import datetime
from typing import Dict, Any, List
from backend.app.db import db_client
from backend.app.agent import (
    analyze_request,
    retrieve_customer,
    generate_resolution,
    execute_action,
    complete_workflow
)
from backend.app.checkpoint import create_checkpoint, get_latest_checkpoint, restore_checkpoint
from backend.app.gate import evaluate_and_gate_action, WaitingForApprovalException, ActionBlockedException
from backend.app.recovery import classify_failure
from backend.app.audit import log_event
from backend.app.crash_lab import check_and_trigger_failure

logger = logging.getLogger("agentflow.runner")

STEPS_ORDER = ["analyze", "retrieve", "generate", "update", "complete"]

async def run_workflow(workflow_id: str):
    """
    Drives execution of the customer support agent step-by-step.
    Handles gate checks, failure injection, recoveries, and checkpointing.
    """
    logger.info(f"[{workflow_id}] Starting/Resuming workflow run loop")

    while True:
        # 1. Fetch latest workflow document
        workflow = await db_client.db.workflows.find_one({"workflow_id": workflow_id})
        if not workflow:
            logger.error(f"Workflow {workflow_id} not found")
            break

        status = workflow.get("status")
        current_step = workflow.get("current_step")
        state = workflow.get("state", {})
        config = workflow.get("config", {})

        if status in ["completed", "failed"] or current_step == "complete":
            if current_step == "complete" and status != "completed":
                await db_client.db.workflows.update_one(
                    {"workflow_id": workflow_id},
                    {"$set": {"status": "completed", "updated_at": datetime.utcnow().isoformat()}}
                )
                await log_event(workflow_id, "complete", "WORKFLOW_COMPLETED")
            logger.info(f"Workflow {workflow_id} is in final state: status={status}, step={current_step}")
            break

        if status == "waiting_for_approval":
            logger.info(f"Workflow {workflow_id} is waiting for human approval. Halting.")
            break

        # Get index of current step
        try:
            step_idx = STEPS_ORDER.index(current_step)
        except ValueError:
            logger.error(f"Unknown step: {current_step}")
            break

        step_id = current_step
        logger.info(f"[{workflow_id}] Running step: {step_id}")

        # Track attempts for recovery
        attempts = config.get("attempts", {})
        step_attempts = attempts.get(step_id, 0) + 1
        attempts[step_id] = step_attempts
        
        await db_client.db.workflows.update_one(
            {"workflow_id": workflow_id},
            {"$set": {"config.attempts": attempts, "status": "running"}}
        )

        # Log STEP_STARTED
        await log_event(
            workflow_id=workflow_id,
            step=step_id,
            event_type="STEP_STARTED",
            metadata={"attempt": step_attempts}
        )

        try:
            # Check and trigger failure configuration from Crash Lab
            await check_and_trigger_failure(workflow_id, step_id, workflow)

            # Execute node logic
            node_res = {}
            if step_id == "analyze":
                node_res = await analyze_request(state)
            elif step_id == "retrieve":
                node_res = await retrieve_customer(state)
            elif step_id == "generate":
                node_res = await generate_resolution(state)
            elif step_id == "update":
                # Execution Gate Check
                proposal = state.get("action_proposal")
                if proposal:
                    # Bypassing approval if already approved
                    # Check if there is an approved request for this workflow
                    pending_approval = await db_client.db.approvals.find_one({
                        "workflow_id": workflow_id,
                        "step": step_id,
                        "status": "APPROVED"
                    })
                    
                    if pending_approval:
                        logger.info(f"Execution Gate: Action proposal approved by human. Proceeding.")
                        await log_event(
                            workflow_id=workflow_id,
                            step=step_id,
                            event_type="ACTION_ALLOWED",
                            metadata={"proposal": proposal, "approved_by": "human_approval"},
                            risk_score=pending_approval.get("risk_score"),
                            decision="ALLOW"
                        )
                    else:
                        # Otherwise run gate checks (policy + risk + crash_lab)
                        await evaluate_and_gate_action(workflow_id, step_id, proposal, workflow)

                    # Safe Resume / Idempotency Check
                    idempotency_key = f"ik-{workflow_id}-{step_id}"
                    execution_id = f"EXE-{uuid.uuid4().hex[:6].upper()}"

                    existing_exe = await db_client.db.executions.find_one({"idempotency_key": idempotency_key})
                    if existing_exe:
                        exe_status = existing_exe.get("status")
                        if exe_status == "SUCCESS":
                            logger.info("Idempotency match: Action already executed successfully. Reusing result.")
                            node_res = {
                                "current_step": "update",
                                "execution_result": existing_exe.get("result")
                            }
                        elif exe_status in ["PENDING", "UNKNOWN_EXECUTION_STATE"]:
                            # Uncertain execution state! Block blind retry.
                            logger.error(f"Idempotency uncertainty: Previous attempt status is {exe_status}.")
                            await db_client.db.executions.update_one(
                                {"idempotency_key": idempotency_key},
                                {"$set": {"status": "UNKNOWN_EXECUTION_STATE"}}
                            )
                            await log_event(
                                workflow_id=workflow_id,
                                step=step_id,
                                event_type="FAILURE_CLASSIFIED",
                                metadata={"strategy": "ESCALATE", "reason": "Idempotency execution state uncertain"}
                            )
                            raise ValueError("Idempotency conflict: action state is uncertain. Manual check required.")
                        else:  # FAILED
                            # We can retry safely
                            await db_client.db.executions.update_one(
                                {"idempotency_key": idempotency_key},
                                {"$set": {"status": "PENDING", "timestamp": datetime.utcnow().isoformat()}}
                            )
                            node_res = await execute_action(state)
                            await db_client.db.executions.update_one(
                                {"idempotency_key": idempotency_key},
                                {"$set": {"status": "SUCCESS", "result": node_res.get("execution_result")}}
                            )
                    else:
                        # Create execution entry
                        exe_doc = {
                            "execution_id": execution_id,
                            "workflow_id": workflow_id,
                            "step_id": step_id,
                            "action": proposal.get("action"),
                            "tool": proposal.get("tool"),
                            "parameters": proposal.get("parameters"),
                            "idempotency_key": idempotency_key,
                            "status": "PENDING",
                            "timestamp": datetime.utcnow().isoformat()
                        }
                        await db_client.db.executions.insert_one(exe_doc)

                        try:
                            node_res = await execute_action(state)
                            await db_client.db.executions.update_one(
                                {"execution_id": execution_id},
                                {"$set": {"status": "SUCCESS", "result": node_res.get("execution_result")}}
                            )
                        except Exception as exe_err:
                            status_to_set = "UNKNOWN_EXECUTION_STATE" if isinstance(exe_err, TimeoutError) else "FAILED"
                            await db_client.db.executions.update_one(
                                {"execution_id": execution_id},
                                {"$set": {"status": status_to_set}}
                            )
                            raise exe_err
                else:
                    node_res = {"current_step": "update", "execution_result": {"status": "skipped"}}
            elif step_id == "complete":
                node_res = await complete_workflow(state)

            # Step succeeded: Merge updates into state
            new_state = {**state}
            for k, v in node_res.items():
                if k == "state" and isinstance(v, dict):
                    new_state.update(v)
                elif k != "current_step":
                    new_state[k] = v

            next_step_idx = step_idx + 1
            next_step = STEPS_ORDER[next_step_idx] if next_step_idx < len(STEPS_ORDER) else "complete"

            workflow_status = "completed" if next_step == "complete" else "running"

            await db_client.db.workflows.update_one(
                {"workflow_id": workflow_id},
                {
                    "$set": {
                        "state": new_state,
                        "current_step": next_step,
                        "status": workflow_status,
                        "updated_at": datetime.utcnow().isoformat()
                    }
                }
            )

            # Create Checkpoint
            checkpoint_id = await create_checkpoint(
                workflow_id=workflow_id,
                step_id=step_id,
                state=new_state,
                metadata={"checkpoint_reason": "step_completed"}
            )

            await log_event(
                workflow_id=workflow_id,
                step=step_id,
                event_type="CHECKPOINT_CREATED",
                metadata={"checkpoint_id": checkpoint_id}
            )

            await log_event(
                workflow_id=workflow_id,
                step=step_id,
                event_type="STEP_COMPLETED",
                metadata={"next_step": next_step}
            )

            if next_step == "complete":
                await db_client.db.workflows.update_one(
                    {"workflow_id": workflow_id},
                    {"$set": {"status": "completed", "current_step": "complete", "updated_at": datetime.utcnow().isoformat()}}
                )
                await log_event(workflow_id, "complete", "WORKFLOW_COMPLETED")
                break

        except WaitingForApprovalException:
            await db_client.db.workflows.update_one(
                {"workflow_id": workflow_id},
                {"$set": {"status": "waiting_for_approval", "updated_at": datetime.utcnow().isoformat()}}
            )
            break

        except ActionBlockedException:
            await db_client.db.workflows.update_one(
                {"workflow_id": workflow_id},
                {"$set": {"status": "failed", "updated_at": datetime.utcnow().isoformat()}}
            )
            break

        except Exception as exc:
            # Handle Failure Classification & Recovery
            await log_event(
                workflow_id=workflow_id,
                step=step_id,
                event_type="STEP_FAILED",
                metadata={"error": str(exc), "error_class": type(exc).__name__}
            )

            failure_type, strategy = classify_failure(exc)
            
            await log_event(
                workflow_id=workflow_id,
                step=step_id,
                event_type="FAILURE_CLASSIFIED",
                metadata={"failure_type": failure_type, "strategy": strategy, "error_msg": str(exc)}
            )

            logger.warning(f"Failure classified: {failure_type} -> Strategy: {strategy}")

            if strategy == "RETRY":
                if step_attempts < 3:
                    await log_event(
                        workflow_id=workflow_id,
                        step=step_id,
                        event_type="RECOVERY_STARTED",
                        metadata={"strategy": "RETRY", "attempt": step_attempts + 1}
                    )
                    logger.info(f"Recovery: Retrying step {step_id} (Attempt {step_attempts + 1}/3)")
                    continue
                else:
                    # Max retries exceeded
                    logger.error(f"Max retries exceeded for step {step_id}")
                    await log_event(
                        workflow_id=workflow_id,
                        step=step_id,
                        event_type="FAILURE_CLASSIFIED",
                        metadata={"strategy": "ESCALATE", "reason": "Max retries exceeded"}
                    )
                    await db_client.db.workflows.update_one(
                        {"workflow_id": workflow_id},
                        {"$set": {"status": "failed", "updated_at": datetime.utcnow().isoformat()}}
                    )
                    break

            elif strategy == "ROLLBACK":
                await log_event(
                    workflow_id=workflow_id,
                    step=step_id,
                    event_type="RECOVERY_STARTED",
                    metadata={"strategy": "ROLLBACK"}
                )

                # Get latest checkpoint
                latest_cp = await get_latest_checkpoint(workflow_id)
                if latest_cp:
                    checkpoint_id = latest_cp["checkpoint_id"]
                    restored_step = latest_cp["step_id"]

                    # Restore state
                    await restore_checkpoint(workflow_id, checkpoint_id)

                    await log_event(
                        workflow_id=workflow_id,
                        step=step_id,
                        event_type="CHECKPOINT_RESTORED",
                        metadata={"checkpoint_id": checkpoint_id, "restored_step": restored_step}
                    )

                    await log_event(
                        workflow_id=workflow_id,
                        step=restored_step,
                        event_type="WORKFLOW_RESUMED",
                        metadata={"checkpoint_id": checkpoint_id}
                    )
                    # Loop will fetch the restored current_step and resume
                    continue
                else:
                    logger.error("No checkpoint found to rollback to!")
                    await db_client.db.workflows.update_one(
                        {"workflow_id": workflow_id},
                        {"$set": {"status": "failed", "updated_at": datetime.utcnow().isoformat()}}
                    )
                    break

            elif strategy == "BLOCK":
                await db_client.db.workflows.update_one(
                    {"workflow_id": workflow_id},
                    {"$set": {"status": "failed", "updated_at": datetime.utcnow().isoformat()}}
                )
                break

            else:  # ESCALATE
                await db_client.db.workflows.update_one(
                    {"workflow_id": workflow_id},
                    {"$set": {"status": "failed", "updated_at": datetime.utcnow().isoformat()}}
                )
                break
