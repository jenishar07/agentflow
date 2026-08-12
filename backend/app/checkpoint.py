import logging
from datetime import datetime
from typing import Dict, Any, Optional
from backend.app.db import db_client

logger = logging.getLogger("agentflow.checkpoint")

async def create_checkpoint(workflow_id: str, step_id: str, state: Dict[str, Any], metadata: Optional[Dict[str, Any]] = None) -> str:
    """
    Saves a snapshot of the workflow state to MongoDB.
    Generates a versioned checkpoint ID like CP001, CP002.
    """
    if metadata is None:
        metadata = {}

    try:
        # Determine the next checkpoint ID by counting existing checkpoints
        count = await db_client.db.checkpoints.count_documents({"workflow_id": workflow_id})
        checkpoint_id = f"CP{count + 1:03d}"

        checkpoint_doc = {
            "checkpoint_id": checkpoint_id,
            "workflow_id": workflow_id,
            "step_id": step_id,
            "state": state,
            "metadata": metadata,
            "timestamp": datetime.utcnow().isoformat()
        }

        await db_client.db.checkpoints.insert_one(checkpoint_doc)
        logger.info(f"Checkpoint created: {checkpoint_id} for workflow {workflow_id} at step {step_id}")
        return checkpoint_id
    except Exception as e:
        logger.error(f"Failed to create checkpoint: {e}")
        raise e

async def get_latest_checkpoint(workflow_id: str) -> Optional[Dict[str, Any]]:
    """
    Retrieves the latest checkpoint for the specified workflow.
    """
    try:
        cursor = db_client.db.checkpoints.find({"workflow_id": workflow_id}).sort("checkpoint_id", -1).limit(1)
        checkpoints = await cursor.to_list(length=1)
        if checkpoints:
            return checkpoints[0]
        return None
    except Exception as e:
        logger.error(f"Failed to get latest checkpoint: {e}")
        raise e

async def restore_checkpoint(workflow_id: str, checkpoint_id: str) -> Optional[Dict[str, Any]]:
    """
    Restores the workflow state to a specific checkpoint.
    """
    try:
        cp = await db_client.db.checkpoints.find_one({"workflow_id": workflow_id, "checkpoint_id": checkpoint_id})
        if not cp:
            logger.warning(f"Checkpoint {checkpoint_id} not found for workflow {workflow_id}")
            return None

        # Update the workflow's state and current_step in MongoDB
        await db_client.db.workflows.update_one(
            {"workflow_id": workflow_id},
            {
                "$set": {
                    "state": cp["state"],
                    "current_step": cp["step_id"],
                    "status": "recovering",
                    "updated_at": datetime.utcnow().isoformat()
                }
            }
        )
        logger.info(f"Restored workflow {workflow_id} to checkpoint {checkpoint_id}")
        return cp
    except Exception as e:
        logger.error(f"Failed to restore checkpoint: {e}")
        raise e
