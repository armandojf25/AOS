"""Human-in-the-Loop (HITL) system.

Provides:
- Sensitivity classifier for detecting actions needing approval
- Approval queue for pending human decisions
- LangGraph interrupt integration
"""

from src.hitl.classifier import SensitivityClassifier, SensitivityLevel
from src.hitl.approvals import ApprovalQueue, ApprovalRequest, ApprovalStatus

__all__ = [
    "SensitivityClassifier",
    "SensitivityLevel",
    "ApprovalQueue",
    "ApprovalRequest",
    "ApprovalStatus",
]
