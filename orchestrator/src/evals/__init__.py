"""Eval-Driven Development framework.

Provides:
- EvalTask: a task definition + reference solution + grader
- EvalRunner: runs eval suites with isolated state
- Graders: deterministic + LLM-based grading
"""

from src.evals.types import EvalTask, EvalResult, EvalSuite
from src.evals.graders import DeterministicGrader, KeywordGrader
from src.evals.runner import EvalRunner

__all__ = [
    "EvalTask",
    "EvalResult",
    "EvalSuite",
    "DeterministicGrader",
    "KeywordGrader",
    "EvalRunner",
]
