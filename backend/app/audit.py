import logging
import uuid
from datetime import datetime
from typing import Dict, Any, Optional
from backend.app.db import db_client

logger = logging.getLogger("agentflow.audit")

async def log_event(
    workflow_id: str,
    step: str,
    event_type: str,
    metadata: Optional[Dict[str, Any]] = None,
    risk_score: Optional[float] = None,
    decision: Optional[str] = None
) -> str:
    """
    Logs an audit event for the workflow to MongoDB.
    """
    if metadata is None:
        metadata = {}

    event_id = f"EVT-{uuid.uuid4().hex[:8].upper()}"
    timestamp = datetime.utcnow().isoformat()

    event_doc = {
        "event_id": event_id,
        "workflow_id": workflow_id,
        "step": step,
        "event_type": event_type,
        "timestamp": timestamp,
        "metadata": metadata,
    }

    if risk_score is not None:
        event_doc["risk_score"] = risk_score
    if decision is not None:
        event_doc["decision"] = decision

    try:
        await db_client.db.events.insert_one(event_doc)
        logger.info(f"Audit Event logged: {event_type} for workflow {workflow_id} at step {step}")
        return event_id
    except Exception as e:
        logger.error(f"Failed to log audit event: {e}")
        # Print fallback so we don't crash entirely if db is unavailable during a critical run
        print(f"FALLBACK AUDIT: {event_doc}")
        return event_id
