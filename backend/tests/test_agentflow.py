import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from backend.app.policy import check_policy
from backend.app.risk import evaluate_risk
from backend.app.recovery import classify_failure
from backend.app.crash_lab import normalize_step, check_and_trigger_failure
from backend.app.gate import evaluate_and_gate_action, WaitingForApprovalException, ActionBlockedException

# 1. Test Policy Engine
@pytest.mark.asyncio
async def test_policy_engine():
    # ALLOW cases
    proposal_search = {"action": "search_customer", "tool": "customer_api"}
    res_search = await check_policy("support_agent", proposal_search)
    assert res_search["decision"] == "ALLOW"

    proposal_ticket = {"action": "create_ticket", "tool": "ticket_api"}
    res_ticket = await check_policy("support_agent", proposal_ticket)
    assert res_ticket["decision"] == "ALLOW"

    # HUMAN_APPROVAL cases
    proposal_update = {"action": "update_customer", "tool": "customer_api"}
    res_update = await check_policy("support_agent", proposal_update)
    assert res_update["decision"] == "HUMAN_APPROVAL"

    # BLOCK cases
    proposal_delete = {"action": "delete_customer", "tool": "customer_api"}
    res_delete = await check_policy("support_agent", proposal_delete)
    assert res_delete["decision"] == "BLOCK"

    # Unknown action should default to BLOCK
    proposal_unknown = {"action": "destroy_database", "tool": "admin_api"}
    res_unknown = await check_policy("support_agent", proposal_unknown)
    assert res_unknown["decision"] == "BLOCK"


# 2. Test Risk Engine
@pytest.mark.asyncio
@patch("backend.app.risk.get_historical_failures", new_callable=AsyncMock)
@patch("backend.app.risk.settings")
async def test_risk_engine(mock_settings, mock_failures):
    mock_failures.return_value = 0
    mock_settings.ENVIRONMENT = "development"

    # Low risk
    proposal_low = {"action": "create_ticket", "confidence": 0.95}
    res_low = await evaluate_risk("WF-TEST", proposal_low)
    assert res_low["risk_score"] < 0.40
    assert res_low["decision"] == "ALLOW"

    # High-impact update_customer
    proposal_med = {"action": "update_customer", "confidence": 0.82}
    res_med = await evaluate_risk("WF-TEST", proposal_med)
    # base 0.40 + environment 0.10 + confidence risk (1 - 0.82) * 0.5 = 0.59
    assert res_med["risk_score"] == 0.59
    assert res_med["decision"] == "HUMAN_APPROVAL"

    # Update customer in production with low confidence
    mock_settings.ENVIRONMENT = "production"
    proposal_high_prod = {"action": "update_customer", "confidence": 0.62}
    res_high_prod = await evaluate_risk("WF-TEST", proposal_high_prod)
    # base 0.40 + prod 0.20 + confidence risk (1 - 0.62) * 0.5 = 0.79
    assert res_high_prod["risk_score"] == 0.79
    assert res_high_prod["decision"] == "BLOCK"


# 3. Test Failure Classification & Recovery mapping
def test_failure_classification():
    # API_TIMEOUT -> RETRY
    fail_type, strategy = classify_failure(TimeoutError("Timeout occurred connecting to email API"))
    assert fail_type == "API_TIMEOUT"
    assert strategy == "RETRY"

    # PERMISSION_VIOLATION -> BLOCK
    fail_type, strategy = classify_failure(PermissionError("Unauthorized to write database record"))
    assert fail_type == "PERMISSION_VIOLATION"
    assert strategy == "BLOCK"

    # STATE_DATABASE_FAILURE -> ROLLBACK
    fail_type, strategy = classify_failure(ConnectionError("Could not connect to MongoDB client"))
    assert fail_type == "STATE_DATABASE_FAILURE"
    assert strategy == "ROLLBACK"

    # Default fallback -> ESCALATE
    fail_type, strategy = classify_failure(KeyError("missing key"))
    assert fail_type == "UNKNOWN_EXECUTION_STATE"
    assert strategy == "ESCALATE"


# 4. Test Crash Lab Step Normalization
def test_crash_lab_step_normalization():
    assert normalize_step("Step 1") == "analyze"
    assert normalize_step("Analyze Customer Request") == "analyze"
    assert normalize_step("Update customer") == "update"
    assert normalize_step("Step 4") == "update"


# 5. Test Crash Lab failure injection triggers
@pytest.mark.asyncio
@patch("backend.app.crash_lab.db_client")
async def test_crash_lab_trigger(mock_db):
    mock_db.db.workflows.update_one = AsyncMock()

    workflow_doc = {
        "config": {
            "crash_lab_failure": "API_TIMEOUT",
            "crash_lab_step": "update"
        }
    }

    # Should raise TimeoutError and clear failure config in DB
    with pytest.raises(TimeoutError):
        await check_and_trigger_failure("WF-TEST", "update", workflow_doc)
    
    mock_db.db.workflows.update_one.assert_called_once()


# 6. Test Execution Gate Gating Decisions
@pytest.mark.asyncio
@patch("backend.app.gate.check_policy")
@patch("backend.app.gate.evaluate_risk")
@patch("backend.app.gate.log_event")
@patch("backend.app.gate.check_and_trigger_failure")
async def test_execution_gate(mock_fail, mock_log, mock_risk, mock_policy):
    mock_fail.return_value = None
    mock_log.return_value = "EVT-1"

    workflow_doc = {"workflow_id": "WF-TEST"}
    proposal = {"action": "update_customer", "tool": "customer_api", "parameters": {}, "confidence": 0.82}

    # Case A: Policy blocks action
    mock_policy.return_value = {"decision": "BLOCK", "reason": "Explicit block"}
    mock_risk.return_value = {"risk_score": 0.50, "decision": "HUMAN_APPROVAL", "reasons": []}
    
    with pytest.raises(ActionBlockedException):
        await evaluate_and_gate_action("WF-TEST", "update", proposal, workflow_doc)

    # Case B: Policy requires Human Approval
    mock_policy.return_value = {"decision": "HUMAN_APPROVAL", "reason": "Requires approval"}
    
    with patch("backend.app.gate.db_client") as mock_db:
        mock_db.db.approvals.insert_one = AsyncMock()
        with pytest.raises(WaitingForApprovalException) as exc:
            await evaluate_and_gate_action("WF-TEST", "update", proposal, workflow_doc)
        
        assert exc.value.approval_id.startswith("APP-")
        mock_db.db.approvals.insert_one.assert_called_once()
