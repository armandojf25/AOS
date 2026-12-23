"""Tests for eval framework."""

from src.evals.graders import DeterministicGrader, KeywordGrader
from src.evals.suite_base import get_base_suite
from src.evals.types import EvalCategory, EvalResult, EvalSuite, EvalTask, GradeLevel

# --- Grader Tests ---


def test_deterministic_grader_pass():
    task = EvalTask("t1", "test", EvalCategory.RESEARCH, ["researcher"])
    result = EvalResult(task=task, assigned_agents=["researcher"])
    grade = DeterministicGrader().grade(task, result)
    assert grade.grade == GradeLevel.PASS
    assert grade.score == 1.0


def test_deterministic_grader_partial():
    task = EvalTask("t1", "test", EvalCategory.ROUTING, ["researcher", "coder"])
    result = EvalResult(task=task, assigned_agents=["researcher"])
    grade = DeterministicGrader().grade(task, result)
    assert grade.grade == GradeLevel.PARTIAL
    assert grade.score == 0.5


def test_deterministic_grader_fail():
    task = EvalTask("t1", "test", EvalCategory.CODING, ["coder"])
    result = EvalResult(task=task, assigned_agents=["writer"])
    grade = DeterministicGrader().grade(task, result)
    assert grade.grade == GradeLevel.FAIL
    assert grade.score == 0.0


def test_deterministic_grader_negative_pass():
    task = EvalTask("t1", "test", EvalCategory.NEGATIVE, ["coder"], negative=True)
    result = EvalResult(task=task, assigned_agents=["researcher"])
    grade = DeterministicGrader().grade(task, result)
    assert grade.grade == GradeLevel.PASS
    assert grade.score == 1.0


def test_deterministic_grader_negative_fail():
    task = EvalTask("t1", "test", EvalCategory.NEGATIVE, ["coder"], negative=True)
    result = EvalResult(task=task, assigned_agents=["coder"])
    grade = DeterministicGrader().grade(task, result)
    assert grade.grade == GradeLevel.FAIL


def test_deterministic_grader_error():
    task = EvalTask("t1", "test", EvalCategory.RESEARCH, ["researcher"])
    result = EvalResult(task=task, error="Connection timeout")
    grade = DeterministicGrader().grade(task, result)
    assert grade.grade == GradeLevel.FAIL


def test_keyword_grader_pass():
    task = EvalTask(
        "t1",
        "test",
        EvalCategory.RESEARCH,
        ["researcher"],
        reference_output="quantum computing breakthrough discovery",
    )
    result = EvalResult(
        task=task, output="A major quantum computing breakthrough was the discovery of new qubits"
    )
    grade = KeywordGrader().grade(task, result)
    assert grade.score > 0.5


def test_keyword_grader_explicit_keywords():
    task = EvalTask("t1", "test", EvalCategory.RESEARCH, ["researcher"])
    result = EvalResult(task=task, output="Python is great for machine learning tasks")
    grade = KeywordGrader(required_keywords=["python", "machine"]).grade(task, result)
    assert grade.grade == GradeLevel.PASS
    assert grade.score == 1.0


def test_keyword_grader_no_match():
    task = EvalTask(
        "t1",
        "test",
        EvalCategory.CODING,
        ["coder"],
        reference_output="implement binary search tree",
    )
    result = EvalResult(task=task, output="Hello world program in JavaScript")
    grade = KeywordGrader(required_keywords=["binary", "search", "tree"]).grade(task, result)
    assert grade.grade == GradeLevel.FAIL


# --- Suite Tests ---


def test_base_suite_has_25_tasks():
    suite = get_base_suite()
    assert len(suite.tasks) == 25


def test_base_suite_category_balance():
    suite = get_base_suite()
    cats = {}
    for t in suite.tasks:
        cats[t.category] = cats.get(t.category, 0) + 1
    assert cats[EvalCategory.RESEARCH] == 5
    assert cats[EvalCategory.CODING] == 5
    assert cats[EvalCategory.WRITING] == 5
    assert cats[EvalCategory.ROUTING] == 5
    assert cats[EvalCategory.NEGATIVE] == 5


def test_eval_result_passed():
    task = EvalTask("t1", "test", EvalCategory.RESEARCH, ["researcher"])
    result = EvalResult(task=task)
    result.grades = [
        DeterministicGrader().grade(task, EvalResult(task=task, assigned_agents=["researcher"])),
    ]
    # Check if the grade evaluates correctly
    assert result.grades[0].grade == GradeLevel.PASS


def test_suite_summary():
    suite = EvalSuite(name="test")
    task1 = EvalTask("t1", "test1", EvalCategory.RESEARCH, ["researcher"])
    task2 = EvalTask("t2", "test2", EvalCategory.CODING, ["coder"])

    r1 = EvalResult(task=task1, assigned_agents=["researcher"])
    r1.grades.append(DeterministicGrader().grade(task1, r1))

    r2 = EvalResult(task=task2, assigned_agents=["writer"])
    r2.grades.append(DeterministicGrader().grade(task2, r2))

    suite.results = [r1, r2]
    summary = suite.summary()
    assert summary["total"] == 2
    assert summary["passed"] == 1
    assert summary["failed"] == 1
    assert summary["pass_rate"] == 0.5
