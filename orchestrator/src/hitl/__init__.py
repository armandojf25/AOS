"""Human-in-the-Loop (HITL) system.

Provides:
- Sensitivity classifier for detecting actions needing approval
- Approval queue for pending human decisions
- LangGraph interrupt integration
"""

from src.hitl.approvals import ApprovalQueue, ApprovalRequest, ApprovalStatus
from src.hitl.classifier import SensitivityClassifier, SensitivityLevel

__all__ = [
    "ApprovalQueue",
    "ApprovalRequest",
    "ApprovalStatus",
    "SensitivityClassifier",
    "SensitivityLevel",
]
