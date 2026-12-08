"""Approval queue for human-in-the-loop decisions.

Manages the lifecycle: PENDING → APPROVED/REJECTED → RESUMED/CANCELLED.
In production, backed by JetStream APPROVALS stream + PostgreSQL audit.
"""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


class ApprovalStatus(Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


@dataclass
class ApprovalRequest:
    """A request for human approval."""

    request_id: str
    task_id: str
    agent_name: str
    action_description: str
    sensitivity_level: str
    reasons: list[str]
    context: dict = field(default_factory=dict)
    status: ApprovalStatus = ApprovalStatus.PENDING
    created_at: float = 0.0
    resolved_at: float | None = None
    resolved_by: str | None = None
    feedback: str | None = None
    timeout_seconds: float = 300  # 5 min default

    def __post_init__(self):
        if not self.request_id:
            self.request_id = str(uuid.uuid4())
        if not self.created_at:
            self.created_at = time.time()

    @property
    def is_expired(self) -> bool:
        return (
            self.status == ApprovalStatus.PENDING
            and time.time() - self.created_at > self.timeout_seconds
        )

    @property
    def is_resolved(self) -> bool:
        return self.status not in (ApprovalStatus.PENDING,)

    def to_dict(self) -> dict:
        return {
            "request_id": self.request_id,
            "task_id": self.task_id,
            "agent_name": self.agent_name,
            "action_description": self.action_description,
            "sensitivity_level": self.sensitivity_level,
            "reasons": self.reasons,
            "status": self.status.value,
            "created_at": self.created_at,
            "resolved_at": self.resolved_at,
            "resolved_by": self.resolved_by,
            "feedback": self.feedback,
        }


class ApprovalQueue:
    """In-process approval queue with timeout-based expiration.

    Manages the full PENDING → APPROVED/REJECTED → EXPIRED lifecycle.
    Uses an in-memory dict. In a distributed deployment this would be
    backed by a JetStream APPROVALS stream, but the interface and
    lifecycle semantics are identical.
    """

    def __init__(self, default_timeout: float = 300) -> None:
        self._requests: dict[str, ApprovalRequest] = {}
        self.default_timeout = default_timeout

    def submit(
        self,
        task_id: str,
        agent_name: str,
        action_description: str,
        sensitivity_level: str,
        reasons: list[str],
        context: dict | None = None,
        timeout_seconds: float | None = None,
    ) -> ApprovalRequest:
        """Submit a new approval request."""
        req = ApprovalRequest(
            request_id=str(uuid.uuid4()),
            task_id=task_id,
            agent_name=agent_name,
            action_description=action_description,
            sensitivity_level=sensitivity_level,
            reasons=reasons,
            context=context or {},
            timeout_seconds=timeout_seconds or self.default_timeout,
        )
        self._requests[req.request_id] = req
        logger.info(
            "Approval request submitted: %s (task=%s, agent=%s, level=%s)",
            req.request_id,
            task_id,
            agent_name,
            sensitivity_level,
        )
        return req

    def approve(
        self,
        request_id: str,
        approved_by: str = "human",
        feedback: str | None = None,
    ) -> ApprovalRequest | None:
        """Approve a pending request."""
        req = self._requests.get(request_id)
        if req is None or req.status != ApprovalStatus.PENDING:
            return None

        req.status = ApprovalStatus.APPROVED
        req.resolved_at = time.time()
        req.resolved_by = approved_by
        req.feedback = feedback
        logger.info("Approval APPROVED: %s by %s", request_id, approved_by)
        return req

    def reject(
        self,
        request_id: str,
        rejected_by: str = "human",
        feedback: str | None = None,
    ) -> ApprovalRequest | None:
        """Reject a pending request."""
        req = self._requests.get(request_id)
        if req is None or req.status != ApprovalStatus.PENDING:
            return None

        req.status = ApprovalStatus.REJECTED
        req.resolved_at = time.time()
        req.resolved_by = rejected_by
        req.feedback = feedback
        logger.info("Approval REJECTED: %s by %s", request_id, rejected_by)
        return req

    def get(self, request_id: str) -> ApprovalRequest | None:
        return self._requests.get(request_id)

    def list_pending(self) -> list[ApprovalRequest]:
        """List all pending (non-expired) approval requests."""
        self._expire_old()
        return [r for r in self._requests.values() if r.status == ApprovalStatus.PENDING]

    def list_all(self) -> list[ApprovalRequest]:
        return list(self._requests.values())

    def _expire_old(self) -> None:
        """Auto-reject expired requests."""
        for req in self._requests.values():
            if req.is_expired:
                req.status = ApprovalStatus.EXPIRED
                req.resolved_at = time.time()
                req.resolved_by = "system/timeout"
                logger.info("Approval EXPIRED: %s (timeout)", req.request_id)

    @property
    def pending_count(self) -> int:
        self._expire_old()
        return len(self.list_pending())

    def clear(self) -> None:
        self._requests.clear()
