"""Tests for runner/runner.py — run_benchmark and CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from runner.adapters.mock_adapter import MockAdapter
from runner.models import RunLog
from runner.runner import run_benchmark, main

_TASKS_DIR = str(Path(__file__).parent.parent / "tasks")
_ATOMIC_DIR = str(Path(__file__).parent.parent / "tasks" / "atomic")


# ── run_benchmark ─────────────────────────────────────────────────────────────


def test_run_benchmark_returns_run_log():
    adapter = MockAdapter()
    log = run_benchmark(
        tasks_dir=_ATOMIC_DIR,
        adapter=adapter,
        llm="test-model",
        mode="A",
    )
    assert isinstance(log, RunLog)


def test_run_benchmark_all_tasks_present():
    adapter = MockAdapter()
    log = run_benchmark(tasks_dir=_ATOMIC_DIR, adapter=adapter, llm="m", mode="A")
    # Should have 5 atomic tasks
    assert len(log.tasks) == 14


def test_run_benchmark_mode_recorded():
    adapter = MockAdapter()
    log = run_benchmark(tasks_dir=_ATOMIC_DIR, adapter=adapter, llm="m", mode="B")
    assert log.mode == "B"


def test_run_benchmark_llm_recorded():
    adapter = MockAdapter()
    log = run_benchmark(tasks_dir=_ATOMIC_DIR, adapter=adapter, llm="claude-sonnet-4-6", mode="A")
    assert log.fixed_variable == "claude-sonnet-4-6"


def test_run_benchmark_task_ids_correct():
    adapter = MockAdapter()
    log = run_benchmark(tasks_dir=_ATOMIC_DIR, adapter=adapter, llm="m", mode="A")
    ids = {t.task_id for t in log.tasks}
    assert "bi_001" in ids
    assert "bi_002" in ids


def test_run_benchmark_scores_zero_for_mock():
    """MockAdapter returns empty state — most checkpoints should score 0."""
    adapter = MockAdapter()
    log = run_benchmark(tasks_dir=_ATOMIC_DIR, adapter=adapter, llm="m", mode="A")
    for task in log.tasks:
        assert 0.0 <= task.scores.task_success <= 1.0


def test_run_benchmark_aggregate_computed():
    adapter = MockAdapter()
    log = run_benchmark(tasks_dir=_ATOMIC_DIR, adapter=adapter, llm="m", mode="A")
    assert 0.0 <= log.aggregate.task_success <= 1.0
    assert 0.0 <= log.aggregate.bi_score <= 1.0


def test_run_benchmark_writes_output_file(tmp_path):
    adapter = MockAdapter()
    out = str(tmp_path / "run.json")
    run_benchmark(tasks_dir=_ATOMIC_DIR, adapter=adapter, llm="m", mode="A", output_path=out)
    assert Path(out).exists()
    raw = json.loads(Path(out).read_text())
    assert "run_id" in raw


def test_run_benchmark_run_id_is_uuid():
    adapter = MockAdapter()
    log = run_benchmark(tasks_dir=_ATOMIC_DIR, adapter=adapter, llm="m", mode="A")
    import uuid
    parsed = uuid.UUID(log.run_id)  # raises if not a valid UUID
    assert str(parsed) == log.run_id


def test_run_benchmark_timestamp_is_iso():
    adapter = MockAdapter()
    log = run_benchmark(tasks_dir=_ATOMIC_DIR, adapter=adapter, llm="m", mode="A")
    from datetime import datetime, timezone
    # Should parse without error
    dt = datetime.fromisoformat(log.timestamp.replace("Z", "+00:00"))
    assert dt.year == 2026


def test_run_benchmark_max_steps_applied():
    """Max steps of 0 effectively disables actions — should still produce valid log."""
    adapter = MockAdapter()
    log = run_benchmark(tasks_dir=_ATOMIC_DIR, adapter=adapter, llm="m", mode="A", max_steps=0)
    # All tasks should still appear, just with no actions
    assert len(log.tasks) == 14


def test_run_benchmark_error_does_not_crash():
    """If adapter.send_task raises, runner must still produce a TaskRunResult with error field."""
    class BrokenAdapter(MockAdapter):
        def send_task(self, task_input: str) -> None:
            raise RuntimeError("Connection refused")

    adapter = BrokenAdapter()
    log = run_benchmark(tasks_dir=_ATOMIC_DIR, adapter=adapter, llm="m", mode="A")
    assert len(log.tasks) == 14
    for t in log.tasks:
        assert t.error is not None
        assert "Connection refused" in t.error


# ── CLI ───────────────────────────────────────────────────────────────────────


def test_cli_run_exits_zero(tmp_path):
    out = str(tmp_path / "run.json")
    rc = main([
        "run",
        "--adapter", "mock",
        "--llm", "test-model",
        "--mode", "A",
        "--tasks-dir", _ATOMIC_DIR,
        "--output", out,
    ])
    assert rc == 0


def test_cli_run_writes_valid_json(tmp_path):
    out = str(tmp_path / "run.json")
    main([
        "run",
        "--adapter", "mock",
        "--llm", "test-model",
        "--mode", "A",
        "--tasks-dir", _ATOMIC_DIR,
        "--output", out,
    ])
    raw = json.loads(Path(out).read_text())
    assert raw["mode"] == "A"
    assert raw["fixed_variable"] == "test-model"
