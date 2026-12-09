"""Eval graders: deterministic and keyword-based."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod

from src.evals.types import EvalGrade, EvalResult, EvalTask, GradeLevel


class Grader(ABC):
    """Base class for eval graders."""

    name: str = "base"

    @abstractmethod
    def grade(self, task: EvalTask, result: EvalResult) -> EvalGrade:
        """Grade a single eval result."""
        ...


class DeterministicGrader(Grader):
    """Grades based on agent routing accuracy.

    Checks if the correct agents were assigned (or NOT assigned for negatives).
    """

    name = "routing"

    def grade(self, task: EvalTask, result: EvalResult) -> EvalGrade:
        if result.error:
            return EvalGrade(
                grader_name=self.name,
                grade=GradeLevel.FAIL,
                score=0.0,
                reasoning=f"Error: {result.error}",
            )

        assigned = set(result.assigned_agents)
        expected = set(task.expected_agents)

        if task.negative:
            # Negative case: expected agents should NOT be assigned
            overlap = assigned & expected
            if not overlap:
                return EvalGrade(
                    grader_name=self.name,
                    grade=GradeLevel.PASS,
                    score=1.0,
                    reasoning=f"Correctly did NOT assign: {expected}",
                )
            return EvalGrade(
                grader_name=self.name,
                grade=GradeLevel.FAIL,
                score=0.0,
                reasoning=f"Incorrectly assigned: {overlap}",
            )

        # Positive case: expected agents should be assigned
        if not expected:
            return EvalGrade(
                grader_name=self.name,
                grade=GradeLevel.PASS,
                score=1.0,
                reasoning="No specific agent expectation",
            )

        matched = assigned & expected
        score = len(matched) / len(expected) if expected else 0.0

        if matched == expected:
            grade = GradeLevel.PASS
            reasoning = f"All expected agents assigned: {expected}"
        elif matched:
            grade = GradeLevel.PARTIAL
            reasoning = f"Partial match: {matched} of {expected}"
        else:
            grade = GradeLevel.FAIL
            reasoning = f"None of expected agents assigned. Got: {assigned}, wanted: {expected}"

        return EvalGrade(
            grader_name=self.name,
            grade=grade,
            score=score,
            reasoning=reasoning,
        )


class KeywordGrader(Grader):
    """Grades based on keyword presence in the output."""

    name = "keyword"

    def __init__(self, required_keywords: list[str] | None = None) -> None:
        self.required_keywords = required_keywords or []

    def grade(self, task: EvalTask, result: EvalResult) -> EvalGrade:
        if result.error:
            return EvalGrade(
                grader_name=self.name,
                grade=GradeLevel.FAIL,
                score=0.0,
                reasoning=f"Error: {result.error}",
            )

        output_lower = result.output.lower()
        ref_lower = task.reference_output.lower()

        # Use task-specific keywords or extract from reference
        keywords = self.required_keywords or self._extract_keywords(ref_lower)

        if not keywords:
            return EvalGrade(
                grader_name=self.name,
                grade=GradeLevel.PASS,
                score=1.0,
                reasoning="No keywords to check",
            )

        found = [kw for kw in keywords if kw.lower() in output_lower]
        score = len(found) / len(keywords)

        if score >= 0.8:
            grade = GradeLevel.PASS
        elif score >= 0.4:
            grade = GradeLevel.PARTIAL
        else:
            grade = GradeLevel.FAIL

        return EvalGrade(
            grader_name=self.name,
            grade=grade,
            score=score,
            reasoning=f"Found {len(found)}/{len(keywords)} keywords: {found}",
        )

    def _extract_keywords(self, text: str) -> list[str]:
        """Extract meaningful words from reference text."""
        words = re.findall(r"\b\w{4,}\b", text)
        # Deduplicate, keep order, limit
        seen = set()
        keywords = []
        for w in words:
            if w not in seen and w not in {"that", "this", "with", "from", "have", "been"}:
                seen.add(w)
                keywords.append(w)
            if len(keywords) >= 10:
                break
        return keywords
