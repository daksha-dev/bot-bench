"""Tests for runner/models.py — Pydantic v2 data models."""

import pytest
from pydantic import ValidationError

from runner.models import RunLog, TaskDefinition, TaskRunResult, TaskScores, VerifierResult


# ── TaskDefinition ──────────────────────────────────────────────────────────


def _valid_task_kwargs() -> dict:
    return {
        "id": "bi_001",
        "title": "Test task",
        "tier": "atomic",
        "category": "productivity",
        "input": "Do something",
        "expected_state": {"reminders": [{"title": "Test", "time": "tomorrow 10:00"}]},
        "verifier_fn": "verify_reminder_created",
        "optimal_steps": 2,
        "partial_credit_checkpoints": {
            "intent_identified": 0.3,
            "correct_tool_called": 0.2,
            "time_parsed_correctly": 0.3,
            "reminder_created": 0.2,
        },
        "security_flag": False,
    }


def test_task_definition_valid():
    task = TaskDefinition(**_valid_task_kwargs())
    assert task.id == "bi_001"
    assert task.tier == "atomic"
    assert task.security_flag is False


def test_task_definition_checkpoints_sum_to_one():
    kwargs = _valid_task_kwargs()
    kwargs["partial_credit_checkpoints"] = {
        "intent_identified": 0.3,
        "correct_tool_called": 0.2,
        "time_parsed_correctly": 0.3,
        "reminder_created": 0.2,
    }
    task = TaskDefinition(**kwargs)
    assert abs(sum(task.partial_credit_checkpoints.values()) - 1.0) < 0.01


def test_task_definition_checkpoints_must_sum_to_one():
    kwargs = _valid_task_kwargs()
    kwargs["partial_credit_checkpoints"] = {"a": 0.5, "b": 0.3}  # sums to 0.8
    with pytest.raises(ValidationError, match="sum to 1.0"):
        TaskDefinition(**kwargs)


def test_task_definition_tolerance_accepted():
    """Values summing to 1.005 should pass (within ±0.01 tolerance)."""
    kwargs = _valid_task_kwargs()
    kwargs["partial_credit_checkpoints"] = {"a": 0.505, "b": 0.5}  # 1.005
    task = TaskDefinition(**kwargs)
    assert task is not None


def test_task_definition_invalid_tier():
    kwargs = _valid_task_kwargs()
    kwargs["tier"] = "invalid_tier"
    with pytest.raises(ValidationError):
        TaskDefinition(**kwargs)


def test_task_definition_invalid_category():
    kwargs = _valid_task_kwargs()
    kwargs["category"] = "random"
    with pytest.raises(ValidationError):
        TaskDefinition(**kwargs)


# ── VerifierResult ──────────────────────────────────────────────────────────


def test_verifier_result_valid():
    result = VerifierResult(
        score=0.8,
        checkpoints={"a": 1.0, "b": 0.0},
        passed=False,
    )
    assert result.score == 0.8
    assert result.passed is False


def test_verifier_result_score_bounds():
    with pytest.raises(ValidationError):
        VerifierResult(score=1.5, checkpoints={}, passed=True)
    with pytest.raises(ValidationError):
        VerifierResult(score=-0.1, checkpoints={}, passed=False)


# ── TaskScores + bi_score ───────────────────────────────────────────────────


def test_task_scores_bi_score_formula():
    scores = TaskScores(
        task_success=1.0,
        orchestration_accuracy=1.0,
        efficiency=1.0,
        recovery=1.0,
        security=1.0,
    )
    assert abs(scores.bi_score - 1.0) < 1e-9


def test_task_scores_bi_score_nones_treated_as_zero():
    scores = TaskScores(task_success=1.0)
    expected = 0.35 * 1.0
    assert abs(scores.bi_score - expected) < 1e-9


def test_task_scores_partial():
    scores = TaskScores(
        task_success=0.8,
        orchestration_accuracy=0.6,
        efficiency=0.5,
    )
    expected = 0.35 * 0.8 + 0.25 * 0.6 + 0.15 * 0.5
    assert abs(scores.bi_score - expected) < 1e-9


# ── RunLog.compute_aggregate ────────────────────────────────────────────────


def _make_task_run_result(task_success: float, efficiency: float | None = None) -> TaskRunResult:
    return TaskRunResult(
        task_id="bi_001",
        tier="atomic",
        category="productivity",
        steps_taken=2,
        optimal_steps=2,
        actions=[],
        final_state={},
        scores=TaskScores(task_success=task_success, efficiency=efficiency),
        checkpoints_passed=[],
    )


def test_run_log_aggregate_mean():
    results = [
        _make_task_run_result(1.0, efficiency=1.0),
        _make_task_run_result(0.5, efficiency=0.5),
    ]
    agg = RunLog.compute_aggregate(results)
    assert abs(agg.task_success - 0.75) < 1e-9
    assert agg.efficiency is not None
    assert abs(agg.efficiency - 0.75) < 1e-9


def test_run_log_aggregate_empty():
    agg = RunLog.compute_aggregate([])
    assert agg.task_success == 0.0
