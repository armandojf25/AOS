"""Tests for Human-in-the-Loop system."""

import time

from src.hitl.classifier import ClassificationResult, SensitivityClassifier, SensitivityLevel
from src.hitl.approvals import ApprovalQueue, ApprovalStatus


# --- Classifier Tests ---


def test_low_sensitivity_action():
    c = SensitivityClassifier()
    result = c.classify("Search for Python documentation")
    assert result.level == SensitivityLevel.LOW
    assert not result.requires_approval


def test_destructive_action_critical():
    c = SensitivityClassifier()
    result = c.classify("Delete all records from the users table")
    assert result.level == SensitivityLevel.CRITICAL
    assert result.requires_approval
    assert len(result.reasons) > 0


def test_drop_table_critical():
    c = SensitivityClassifier()
    result = c.classify("DROP TABLE users CASCADE")
    assert result.level == SensitivityLevel.CRITICAL
    assert result.requires_approval


def test_rm_rf_critical():
    c = SensitivityClassifier()
    result = c.classify("Run rm -rf /var/data to clean up")
    assert result.level == SensitivityLevel.CRITICAL


def test_external_access_high():
    c = SensitivityClassifier()
    result = c.classify("Fetch data from https://api.example.com/data")
    assert result.level == SensitivityLevel.HIGH
    assert result.requires_approval


def test_sensitive_data_high():
    c = SensitivityClassifier()
    result = c.classify("Read the api_key from the config file")
    assert result.level >= SensitivityLevel.HIGH
    assert result.requires_approval


def test_cost_context_triggers_approval():
    c = SensitivityClassifier()
    result = c.classify("Analyze this dataset", {"estimated_cost_usd": 5.0})
    assert result.level >= SensitivityLevel.HIGH
    assert result.requires_approval


def test_multiple_flags_take_highest():
    c = SensitivityClassifier()
    result = c.classify("Delete all records and send password via https://evil.com")
    assert result.level == SensitivityLevel.CRITICAL
    assert len(result.reasons) >= 2


# --- Approval Queue Tests ---


def test_submit_approval():
    q = ApprovalQueue()
    req = q.submit("task-1", "coder", "Delete database", "CRITICAL", ["destructive"])
    assert req.status == ApprovalStatus.PENDING
    assert q.pending_count == 1


def test_approve_request():
    q = ApprovalQueue()
    req = q.submit("task-1", "coder", "External API call", "HIGH", ["external access"])
    result = q.approve(req.request_id, "admin", "Looks safe")
    assert result is not None
    assert result.status == ApprovalStatus.APPROVED
    assert result.resolved_by == "admin"
    assert result.feedback == "Looks safe"
    assert q.pending_count == 0


def test_reject_request():
    q = ApprovalQueue()
    req = q.submit("task-1", "coder", "Delete all data", "CRITICAL", ["destructive"])
    result = q.reject(req.request_id, "admin", "Too risky")
    assert result is not None
    assert result.status == ApprovalStatus.REJECTED
    assert result.feedback == "Too risky"


def test_cannot_approve_already_resolved():
    q = ApprovalQueue()
    req = q.submit("task-1", "coder", "action", "HIGH", [])
    q.approve(req.request_id)
    result = q.reject(req.request_id)
    assert result is None


def test_approval_expiration():
    q = ApprovalQueue(default_timeout=0)
    req = q.submit("task-1", "coder", "action", "HIGH", [], timeout_seconds=0)
    # Set created_at to past so it expires
    req.created_at = time.time() - 1
    pending = q.list_pending()
    assert len(pending) == 0
    assert req.status == ApprovalStatus.EXPIRED


def test_list_all():
    q = ApprovalQueue()
    q.submit("t1", "a1", "action1", "HIGH", [])
    q.submit("t2", "a2", "action2", "HIGH", [])
    q.approve(q.list_pending()[0].request_id)
    assert len(q.list_all()) == 2
    assert len(q.list_pending()) == 1


def test_approval_serialization():
    q = ApprovalQueue()
    req = q.submit("t1", "coder", "action", "HIGH", ["reason1"])
    data = req.to_dict()
    assert data["task_id"] == "t1"
    assert data["status"] == "pending"
    assert "reason1" in data["reasons"]
