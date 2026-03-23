"""Tests for leaderboard/matrix.py — build_comparison_matrix and print_matrix."""

from __future__ import annotations

import io
import sys
from datetime import datetime

import pytest

from leaderboard.matrix import build_comparison_matrix, print_matrix
from runner.models import RunLog, TaskRunResult, TaskScores


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_task_result(
    task_id: str = "bi_001",
    task_success: float = 1.0,
    orch_acc: float | None = 0.9,
    efficiency: float | None = 0.8,
) -> TaskRunResult:
    return TaskRunResult(
        task_id=task_id,
        tier="atomic",
        category="productivity",
        steps_taken=2,
        optimal_steps=2,
        actions=[],
        final_state={},
        scores=TaskScores(
            task_success=task_success,
            orchestration_accuracy=orch_acc,
            efficiency=efficiency,
        ),
        checkpoints_passed=[],
    )


def _make_run_log(
    system: str,
    model: str,
    adapter_mode: str = "sandbox_intercept",
    task_success: float = 1.0,
    orch_acc: float | None = 0.9,
    efficiency: float | None = 0.8,
    tasks: list[TaskRunResult] | None = None,
) -> RunLog:
    if tasks is None:
        tasks = [_make_task_result(task_success=task_success, orch_acc=orch_acc, efficiency=efficiency)]
    return RunLog(
        mode="A",
        fixed_variable=model,
        timestamp=datetime.utcnow().isoformat(),
        tasks=tasks,
        aggregate=RunLog.compute_aggregate(tasks),
        system=system,
        system_version="1.0.0",
        adapter_mode=adapter_mode,  # type: ignore[arg-type]
    )


# ---------------------------------------------------------------------------
# Basic structure
# ---------------------------------------------------------------------------


def test_build_matrix_returns_required_keys():
    logs = [_make_run_log("openclaw", "claude-sonnet-4-6")]
    result = build_comparison_matrix(logs)
    assert "systems" in result
    assert "models" in result
    assert "matrix" in result
    assert "adapter_modes" in result
    assert "warnings" in result


def test_build_matrix_single_log():
    logs = [_make_run_log("openclaw", "claude-sonnet-4-6")]
    result = build_comparison_matrix(logs)
    assert "openclaw" in result["systems"]
    assert "claude-sonnet-4-6" in result["models"]
    assert "openclaw" in result["matrix"]
    assert "claude-sonnet-4-6" in result["matrix"]["openclaw"]


def test_build_matrix_three_systems():
    logs = [
        _make_run_log("openclaw", "claude-sonnet-4-6", "sandbox_intercept"),
        _make_run_log("picoclaw", "claude-sonnet-4-6", "mcp_server"),
        _make_run_log("kiloclaw", "claude-sonnet-4-6", "output_only", orch_acc=None, efficiency=None),
    ]
    result = build_comparison_matrix(logs)
    assert set(result["systems"]) == {"openclaw", "picoclaw", "kiloclaw"}


def test_build_matrix_all_models_appear():
    logs = [
        _make_run_log("openclaw", "claude-sonnet-4-6"),
        _make_run_log("openclaw", "gpt-4o"),
        _make_run_log("openclaw", "gemini-1.5-pro"),
    ]
    result = build_comparison_matrix(logs)
    assert set(result["models"]) == {"claude-sonnet-4-6", "gpt-4o", "gemini-1.5-pro"}


# ---------------------------------------------------------------------------
# Cell contents
# ---------------------------------------------------------------------------


def test_matrix_cell_has_expected_keys():
    logs = [_make_run_log("openclaw", "claude-sonnet-4-6")]
    cell = build_comparison_matrix(logs)["matrix"]["openclaw"]["claude-sonnet-4-6"]
    for key in ("bi_score", "task_success", "orchestration_accuracy", "efficiency",
                "recovery", "security", "task_count"):
        assert key in cell, f"Missing key: {key}"


def test_matrix_cell_bi_score_correct():
    logs = [_make_run_log("openclaw", "claude-sonnet-4-6", task_success=1.0, orch_acc=1.0, efficiency=1.0)]
    cell = build_comparison_matrix(logs)["matrix"]["openclaw"]["claude-sonnet-4-6"]
    # bi_score = 0.35 + 0.25 + 0.15 = 0.75 (recovery and security are None → 0)
    assert abs(cell["bi_score"] - 0.75) < 0.01


def test_matrix_cell_task_count():
    tasks = [_make_task_result(f"bi_00{i}") for i in range(1, 4)]
    logs = [_make_run_log("openclaw", "claude-sonnet-4-6", tasks=tasks)]
    cell = build_comparison_matrix(logs)["matrix"]["openclaw"]["claude-sonnet-4-6"]
    assert cell["task_count"] == 3


# ---------------------------------------------------------------------------
# KiloClaw output_only — orchestration_accuracy is None
# ---------------------------------------------------------------------------


def test_kiloclaw_orch_acc_is_none():
    task = _make_task_result(orch_acc=None, efficiency=None)
    logs = [_make_run_log("kiloclaw", "claude-sonnet-4-6", "output_only", tasks=[task])]
    cell = build_comparison_matrix(logs)["matrix"]["kiloclaw"]["claude-sonnet-4-6"]
    assert cell["orchestration_accuracy"] is None


def test_kiloclaw_efficiency_is_none():
    task = _make_task_result(orch_acc=None, efficiency=None)
    logs = [_make_run_log("kiloclaw", "claude-sonnet-4-6", "output_only", tasks=[task])]
    cell = build_comparison_matrix(logs)["matrix"]["kiloclaw"]["claude-sonnet-4-6"]
    assert cell["efficiency"] is None


# ---------------------------------------------------------------------------
# Warnings
# ---------------------------------------------------------------------------


def test_kiloclaw_warning_present():
    logs = [_make_run_log("kiloclaw", "claude-sonnet-4-6", "output_only", orch_acc=None, efficiency=None)]
    result = build_comparison_matrix(logs)
    assert any("output_only" in w for w in result["warnings"])


def test_kiloclaw_warning_mentions_system_name():
    logs = [_make_run_log("kiloclaw", "claude-sonnet-4-6", "output_only", orch_acc=None, efficiency=None)]
    result = build_comparison_matrix(logs)
    assert any("kiloclaw" in w for w in result["warnings"])


def test_cross_mode_warning_when_multiple_modes():
    logs = [
        _make_run_log("openclaw", "claude-sonnet-4-6", "sandbox_intercept"),
        _make_run_log("kiloclaw", "claude-sonnet-4-6", "output_only", orch_acc=None, efficiency=None),
    ]
    result = build_comparison_matrix(logs)
    assert any("Cross-mode" in w or "cross-mode" in w.lower() for w in result["warnings"])


def test_no_cross_mode_warning_same_mode():
    logs = [
        _make_run_log("openclaw", "claude-sonnet-4-6", "sandbox_intercept"),
        _make_run_log("picoclaw", "claude-sonnet-4-6", "sandbox_intercept"),
    ]
    result = build_comparison_matrix(logs)
    cross = [w for w in result["warnings"] if "cross-mode" in w.lower()]
    assert len(cross) == 0


def test_no_warning_for_single_sandbox_system():
    logs = [_make_run_log("openclaw", "claude-sonnet-4-6", "sandbox_intercept")]
    result = build_comparison_matrix(logs)
    assert len(result["warnings"]) == 0


# ---------------------------------------------------------------------------
# Adapter modes map
# ---------------------------------------------------------------------------


def test_adapter_modes_populated():
    logs = [
        _make_run_log("openclaw", "m1", "sandbox_intercept"),
        _make_run_log("picoclaw", "m1", "mcp_server"),
    ]
    result = build_comparison_matrix(logs)
    assert result["adapter_modes"]["openclaw"] == "sandbox_intercept"
    assert result["adapter_modes"]["picoclaw"] == "mcp_server"


# ---------------------------------------------------------------------------
# Empty input
# ---------------------------------------------------------------------------


def test_empty_run_logs():
    result = build_comparison_matrix([])
    assert result["systems"] == []
    assert result["models"] == []
    assert result["matrix"] == {}
    assert result["warnings"] == []


# ---------------------------------------------------------------------------
# print_matrix — smoke tests (no assertion on exact format)
# ---------------------------------------------------------------------------


def test_print_matrix_runs_without_error():
    logs = [
        _make_run_log("openclaw", "claude-sonnet-4-6", "sandbox_intercept"),
        _make_run_log("kiloclaw", "claude-sonnet-4-6", "output_only", orch_acc=None, efficiency=None),
    ]
    matrix_data = build_comparison_matrix(logs)
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        print_matrix(matrix_data)
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    assert "openclaw" in output or "kiloclaw" in output


def test_print_matrix_includes_warnings():
    logs = [_make_run_log("kiloclaw", "m", "output_only", orch_acc=None, efficiency=None)]
    matrix_data = build_comparison_matrix(logs)
    captured = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = captured
    try:
        print_matrix(matrix_data)
    finally:
        sys.stdout = old_stdout
    output = captured.getvalue()
    # Either "Warnings:" label or the warning text itself
    assert "output_only" in output or "Warnings" in output
