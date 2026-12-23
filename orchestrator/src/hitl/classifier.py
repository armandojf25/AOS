"""Sensitivity classifier for detecting actions that need human approval.

Rule-based classifier that flags:
- Destructive actions (delete, drop, truncate, rm -rf)
- High-cost operations (expensive model calls, bulk operations)
- External access (HTTP requests, API calls, file writes)
- Sensitive data (credentials, PII, payment info)
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from enum import IntEnum

logger = logging.getLogger(__name__)


class SensitivityLevel(IntEnum):
    """Sensitivity levels in increasing order."""

    LOW = 1  # No approval needed
    MEDIUM = 2  # Log only, no approval
    HIGH = 3  # Approval needed
    CRITICAL = 4  # Approval needed + senior review


@dataclass
class ClassificationResult:
    """Result of classifying an action's sensitivity."""

    level: SensitivityLevel
    reasons: list[str] = field(default_factory=list)
    requires_approval: bool = False
    suggested_action: str = "proceed"

    def __post_init__(self):
        self.requires_approval = self.level >= SensitivityLevel.HIGH


# Default rules (can be overridden via NATS KV config bucket)
DESTRUCTIVE_PATTERNS = [
    r"\bdelete\b",
    r"\bdrop\b",
    r"\btruncate\b",
    r"\brm\s+-rf\b",
    r"\bremove\b.*\ball\b",
    r"\bdestroy\b",
    r"\bpurge\b",
    r"\bformat\b.*\bdisk\b",
]

COST_PATTERNS = [
    r"\bgpt-4o?\b.*\b(batch|bulk)\b",
    r"\b(1000|10000)\+?\s*(calls|requests)\b",
    r"\bfine[-\s]?tun",
    r"\btrain\b.*\bmodel\b",
]

EXTERNAL_PATTERNS = [
    r"\bhttps?://\b",
    r"\bcurl\b",
    r"\bwget\b",
    r"\bapi[_\s]?call\b",
    r"\bwebhook\b",
    r"\bsend[_\s]?email\b",
    r"\bsms\b",
]

SENSITIVE_DATA_PATTERNS = [
    r"\bpassword\b",
    r"\bsecret\b",
    r"\btoken\b",
    r"\bapi[_\s]?key\b",
    r"\bcredit[_\s]?card\b",
    r"\bssn\b",
    r"\bsocial[_\s]?security\b",
]


class SensitivityClassifier:
    """Classifies actions by their sensitivity level."""

    def __init__(
        self,
        destructive_patterns: list[str] | None = None,
        cost_patterns: list[str] | None = None,
        external_patterns: list[str] | None = None,
        sensitive_patterns: list[str] | None = None,
    ) -> None:
        self._destructive = [
            re.compile(p, re.IGNORECASE) for p in (destructive_patterns or DESTRUCTIVE_PATTERNS)
        ]
        self._cost = [re.compile(p, re.IGNORECASE) for p in (cost_patterns or COST_PATTERNS)]
        self._external = [
            re.compile(p, re.IGNORECASE) for p in (external_patterns or EXTERNAL_PATTERNS)
        ]
        self._sensitive = [
            re.compile(p, re.IGNORECASE) for p in (sensitive_patterns or SENSITIVE_DATA_PATTERNS)
        ]

    def classify(
        self, action_description: str, context: dict | None = None
    ) -> ClassificationResult:
        """Classify an action's sensitivity level.

        Args:
            action_description: What the agent wants to do
            context: Additional context (agent name, task type, etc.)
        """
        reasons: list[str] = []
        level = SensitivityLevel.LOW
        ctx = context or {}

        # Check destructive patterns → CRITICAL
        for pattern in self._destructive:
            if pattern.search(action_description):
                reasons.append(f"Destructive action detected: {pattern.pattern}")
                level = max(level, SensitivityLevel.CRITICAL)

        # Check cost patterns → HIGH
        for pattern in self._cost:
            if pattern.search(action_description):
                reasons.append(f"High-cost operation: {pattern.pattern}")
                level = max(level, SensitivityLevel.HIGH)

        # Check external access → HIGH
        for pattern in self._external:
            if pattern.search(action_description):
                reasons.append(f"External access: {pattern.pattern}")
                level = max(level, SensitivityLevel.HIGH)

        # Check sensitive data → HIGH
        for pattern in self._sensitive:
            if pattern.search(action_description):
                reasons.append(f"Sensitive data: {pattern.pattern}")
                level = max(level, SensitivityLevel.HIGH)

        # Context-based rules
        if ctx.get("estimated_cost_usd", 0) > 1.0:
            reasons.append(f"Estimated cost: ${ctx['estimated_cost_usd']:.2f}")
            level = max(level, SensitivityLevel.HIGH)

        if ctx.get("iteration", 0) > 5:
            reasons.append(f"High iteration count: {ctx['iteration']}")
            level = max(level, SensitivityLevel.MEDIUM)

        suggested = "proceed" if level <= SensitivityLevel.MEDIUM else "request_approval"

        result = ClassificationResult(
            level=level,
            reasons=reasons,
            suggested_action=suggested,
        )

        if result.requires_approval:
            logger.info(
                "Action flagged for approval (level=%s): %s",
                level.name,
                "; ".join(reasons),
            )

        return result
