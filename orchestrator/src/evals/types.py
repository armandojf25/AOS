"""Eval type definitions."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class EvalCategory(Enum):
    RESEARCH = "research"
    CODING = "coding"
    WRITING = "writing"
    ROUTING = "routing"
    NEGATIVE = "negative"  # should NOT use a particular agent


class GradeLevel(Enum):
    PASS = "pass"
    PARTIAL = "partial"
    FAIL = "fail"


@dataclass
class EvalTask:
    """A single evaluation task."""

    task_id: str
    query: str
    category: EvalCategory
    expected_agents: list[str]  # which agents SHOULD be assigned
    reference_output: str = ""
    negative: bool = False  # if True, expected_agents should NOT be assigned
    metadata: dict = field(default_factory=dict)


@dataclass
class EvalGrade:
    """Grade from a single grader."""

    grader_name: str
    grade: GradeLevel
    score: float  # 0.0 to 1.0
    reasoning: str = ""


@dataclass
class EvalResult:
    """Result of running a single eval task."""

    task: EvalTask
    output: str = ""
    assigned_agents: list[str] = field(default_factory=list)
    grades: list[EvalGrade] = field(default_factory=list)
    duration_ms: float = 0.0
    error: str | None = None

    @property
    def passed(self) -> bool:
        if not self.grades:
            return False
        return all(g.grade != GradeLevel.FAIL for g in self.grades)

    @property
    def average_score(self) -> float:
        if not self.grades:
            return 0.0
        return sum(g.score for g in self.grades) / len(self.grades)

    def to_dict(self) -> dict:
        return {
            "task_id": self.task.task_id,
            "query": self.task.query,
            "category": self.task.category.value,
            "passed": self.passed,
            "average_score": round(self.average_score, 4),
            "assigned_agents": self.assigned_agents,
            "expected_agents": self.task.expected_agents,
            "grades": [
                {
                    "grader": g.grader_name,
                    "grade": g.grade.value,
                    "score": g.score,
                    "reasoning": g.reasoning,
                }
                for g in self.grades
            ],
            "error": self.error,
        }


@dataclass
class EvalSuite:
    """A collection of eval tasks with aggregate results."""

    name: str
    tasks: list[EvalTask] = field(default_factory=list)
    results: list[EvalResult] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.results)

    @property
    def passed(self) -> int:
        return sum(1 for r in self.results if r.passed)

    @property
    def failed(self) -> int:
        return self.total - self.passed

    @property
    def pass_rate(self) -> float:
        if not self.total:
            return 0.0
        return self.passed / self.total

    def summary(self) -> dict:
        return {
            "suite": self.name,
            "total": self.total,
            "passed": self.passed,
            "failed": self.failed,
            "pass_rate": round(self.pass_rate, 4),
            "by_category": self._by_category(),
        }

    def _by_category(self) -> dict[str, dict]:
        cats: dict[str, list[EvalResult]] = {}
        for r in self.results:
            cat = r.task.category.value
            cats.setdefault(cat, []).append(r)
        return {
            cat: {
                "total": len(results),
                "passed": sum(1 for r in results if r.passed),
                "avg_score": round(sum(r.average_score for r in results) / len(results), 4),
            }
            for cat, results in cats.items()
        }
