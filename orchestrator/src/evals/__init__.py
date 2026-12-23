"""Eval-Driven Development framework.

Provides:
- EvalTask: a task definition + reference solution + grader
- EvalRunner: runs eval suites with isolated state
- Graders: deterministic + LLM-based grading
"""

from src.evals.graders import DeterministicGrader, KeywordGrader
from src.evals.runner import EvalRunner
from src.evals.types import EvalResult, EvalSuite, EvalTask

__all__ = [
    "DeterministicGrader",
    "EvalResult",
    "EvalRunner",
    "EvalSuite",
    "EvalTask",
    "KeywordGrader",
]
