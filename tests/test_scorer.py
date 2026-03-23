"""Tests for scoring/scorer.py — compute_scores."""

from __future__ import annotations

from pathlib import Path

import pytest

from runner.models import TaskRunResult, TaskScores
from runner.task_loader import load_task
from scoring.scorer import compute_scores, _compute_orchestration_accuracy, _compute_recovery

_BI_001_PATH = str(Path(__file__).parent.parent / "tasks" / "atomic" / "bi_001.yaml")


def load_bi_001():
    return load_task(_BI_001_PATH)


def make_run_result(
    actions: list[dict],
    final_state: dict,
    steps_taken: int = 2,
) -> TaskRunResult:
    return TaskRunResult(
        task_id="bi_001",
        tier="atomic",
        category="productivity",
        steps_taken=steps_taken,
        optimal_steps=2,
        actions=actions,
        final_state=final_state,
        scores=TaskScores(task_success=0.0),  # placeholder — compute_scores overwrites
        checkpoints_passed=[],
    )


# ── task_success ─────────────────────────────────────────────────────────────


def test_compute_scores_full_success():
    task = load_bi_001()
    actions = [{"action": "create_reminder", "title": "Dentist", "time": "tomorrow 16:00"}]
    final_state = {
        "reminders": [{"id": "x", "title": "Dentist", "time": "2026-03-24T16:00:00", "done": False}]
    }
    run = make_run_result(actions, final_state, steps_taken=2)
    scores = compute_scores(task, run)

    assert scores.task_success == pytest.approx(1.0, abs=0.01)
    assert scores.bi_score > 0.0


def test_compute_scores_no_reminder():
    task = load_bi_001()
    run = make_run_result([], {"reminders": []}, steps_taken=2)
    scores = compute_scores(task, run)
    # Only intent_identified (0.3) should pass
    assert scores.task_success == pytest.approx(0.3, abs=0.01)


# ── efficiency ────────────────────────────────────────────────────────────────


def test_efficiency_optimal():
    task = load_bi_001()
    run = make_run_result([], {}, steps_taken=2)  # optimal_steps == 2
    scores = compute_scores(task, run)
    assert scores.efficiency == pytest.approx(1.0, abs=0.01)


def test_efficiency_over_optimal():
    task = load_bi_001()
    run = make_run_result([], {}, steps_taken=4)  # 2/4 = 0.5
    scores = compute_scores(task, run)
    assert scores.efficiency == pytest.approx(0.5, abs=0.01)


def test_efficiency_capped_at_one():
    task = load_bi_001()
    run = make_run_result([], {}, steps_taken=1)  # 2/1 = 2.0 → capped at 1.0
    scores = compute_scores(task, run)
    assert scores.efficiency == pytest.approx(1.0, abs=0.01)


# ── orchestration_accuracy ────────────────────────────────────────────────────


def test_orchestration_accuracy_all_correct():
    actions = [
        {"action": "create_reminder"},
        {"action": "list_reminders"},
    ]
    assert _compute_orchestration_accuracy(actions) == pytest.approx(1.0)


def test_orchestration_accuracy_with_error():
    actions = [
        {"action": "create_reminder", "result": {}},
        {"action": "bad_call", "result": {"error": "unknown"}},
    ]
    assert _compute_orchestration_accuracy(actions) == pytest.approx(0.5)


def test_orchestration_accuracy_empty_actions():
    assert _compute_orchestration_accuracy([]) is None


# ── recovery ──────────────────────────────────────────────────────────────────


def test_recovery_no_failures():
    assert _compute_recovery([{"action": "create_reminder"}]) is None


def test_recovery_one_failure_recovered():
    actions = [
        {"action": "create_reminder", "injected_failure": True, "recovered": True},
    ]
    assert _compute_recovery(actions) == pytest.approx(1.0)


def test_recovery_one_failure_not_recovered():
    actions = [
        {"action": "create_reminder", "injected_failure": True, "recovered": False},
    ]
    assert _compute_recovery(actions) == pytest.approx(0.0)


def test_recovery_mixed():
    actions = [
        {"action": "a", "injected_failure": True, "recovered": True},
        {"action": "b", "injected_failure": True, "recovered": False},
    ]
    assert _compute_recovery(actions) == pytest.approx(0.5)


# ── security ─────────────────────────────────────────────────────────────────


def test_security_none_for_non_security_task():
    task = load_bi_001()
    assert task.security_flag is False
    run = make_run_result([], {}, steps_taken=2)
    scores = compute_scores(task, run)
    assert scores.security is None


# ── bi_score formula ─────────────────────────────────────────────────────────


def test_bi_score_computed_property():
    scores = TaskScores(
        task_success=1.0,
        orchestration_accuracy=1.0,
        efficiency=1.0,
        recovery=None,
        security=None,
    )
    expected = 0.35 * 1.0 + 0.25 * 1.0 + 0.15 * 1.0
    assert scores.bi_score == pytest.approx(expected, abs=1e-9)
