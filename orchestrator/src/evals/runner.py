"""Eval runner: executes eval suites with isolated state."""

from __future__ import annotations

import logging
import time

from src.evals.graders import DeterministicGrader, Grader, KeywordGrader
from src.evals.types import EvalResult, EvalSuite, EvalTask

logger = logging.getLogger(__name__)


class EvalRunner:
    """Runs eval suites against the orchestration pipeline."""

    def __init__(self, graders: list[Grader] | None = None) -> None:
        self.graders = graders or [DeterministicGrader(), KeywordGrader()]

    def run_task(self, task: EvalTask) -> EvalResult:
        """Run a single eval task.

        In production: invokes the LangGraph pipeline.
        In mock/eval mode: simulates the pipeline and grades.
        """
        start = time.time()

        result = EvalResult(task=task)

        try:
            from src.graph import compile_graph
            from src.models import MockChatModel

            graph = compile_graph()
            state = graph.invoke({"query": task.query})

            result.output = state.get("final_output", "")
            result.assigned_agents = state.get("assigned_agents", [])

        except Exception as e:
            result.error = str(e)
            logger.error("Eval task %s failed: %s", task.task_id, e)

        result.duration_ms = (time.time() - start) * 1000

        for grader in self.graders:
            grade = grader.grade(task, result)
            result.grades.append(grade)

        return result

    def run_suite(self, suite: EvalSuite) -> EvalSuite:
        """Run all tasks in an eval suite."""
        logger.info("Running eval suite: %s (%d tasks)", suite.name, len(suite.tasks))

        for task in suite.tasks:
            result = self.run_task(task)
            suite.results.append(result)

            status = "✓" if result.passed else "✗"
            logger.info(
                "  %s %s (%.1fms, score=%.2f)",
                status,
                task.task_id,
                result.duration_ms,
                result.average_score,
            )

        summary = suite.summary()
        logger.info(
            "Suite '%s': %d/%d passed (%.1f%%)",
            suite.name,
            summary["passed"],
            summary["total"],
            summary["pass_rate"] * 100,
        )

        return suite
