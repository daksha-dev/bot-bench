"""Tests for runner/logger.py — write_run_log and read_run_log round-trip."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from runner.logger import read_run_log, write_run_log
from runner.models import RunLog, TaskRunResult, TaskScores


def _make_minimal_run_log() -> RunLog:
    task_result = TaskRunResult(
        task_id="bi_001",
        tier="atomic",
        category="productivity",
        steps_taken=2,
        optimal_steps=2,
        actions=[{"action": "create_reminder", "step": 1}],
        final_state={"reminders": [{"id": "x", "title": "Dentist", "time": "2026-03-24T16:00:00", "done": False}]},
        scores=TaskScores(task_success=1.0, efficiency=1.0, orchestration_accuracy=1.0),
        checkpoints_passed=["intent_identified", "reminder_created"],
        error=None,
    )
    aggregate = RunLog.compute_aggregate([task_result])
    return RunLog(
        mode="A",
        fixed_variable="claude-sonnet-4-6",
        timestamp="2026-03-23T10:00:00Z",
        tasks=[task_result],
        aggregate=aggregate,
    )


# ── write_run_log ──────────────────────────────────────────────────────────


def test_write_creates_file(tmp_path):
    log = _make_minimal_run_log()
    out = str(tmp_path / "run.json")
    write_run_log(log, out)
    assert Path(out).exists()


def test_write_valid_json(tmp_path):
    log = _make_minimal_run_log()
    out = str(tmp_path / "run.json")
    write_run_log(log, out)
    raw = json.loads(Path(out).read_text(encoding="utf-8"))
    assert isinstance(raw, dict)
    assert "run_id" in raw
    assert "tasks" in raw
    assert "aggregate" in raw


def test_write_creates_parent_dirs(tmp_path):
    log = _make_minimal_run_log()
    out = str(tmp_path / "nested" / "deep" / "run.json")
    write_run_log(log, out)
    assert Path(out).exists()


def test_write_overwrites_existing(tmp_path):
    log = _make_minimal_run_log()
    out = str(tmp_path / "run.json")
    write_run_log(log, out)
    # Write again — should not raise
    write_run_log(log, out)
    assert Path(out).exists()


# ── read_run_log ──────────────────────────────────────────────────────────────


def test_read_file_not_found():
    with pytest.raises(FileNotFoundError):
        read_run_log("/nonexistent/path.json")


def test_read_invalid_json(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("not json at all {{{{", encoding="utf-8")
    with pytest.raises(Exception):  # json.JSONDecodeError
        read_run_log(str(bad))


def test_read_invalid_schema(tmp_path):
    bad = tmp_path / "bad_schema.json"
    bad.write_text(json.dumps({"mode": "C", "garbage": True}), encoding="utf-8")
    with pytest.raises(Exception):  # pydantic ValidationError
        read_run_log(str(bad))


# ── round-trip ────────────────────────────────────────────────────────────────


def test_round_trip_preserves_run_id(tmp_path):
    log = _make_minimal_run_log()
    out = str(tmp_path / "run.json")
    write_run_log(log, out)
    loaded = read_run_log(out)
    assert loaded.run_id == log.run_id


def test_round_trip_preserves_mode(tmp_path):
    log = _make_minimal_run_log()
    out = str(tmp_path / "run.json")
    write_run_log(log, out)
    loaded = read_run_log(out)
    assert loaded.mode == "A"


def test_round_trip_preserves_task_count(tmp_path):
    log = _make_minimal_run_log()
    out = str(tmp_path / "run.json")
    write_run_log(log, out)
    loaded = read_run_log(out)
    assert len(loaded.tasks) == len(log.tasks)


def test_round_trip_preserves_task_scores(tmp_path):
    log = _make_minimal_run_log()
    out = str(tmp_path / "run.json")
    write_run_log(log, out)
    loaded = read_run_log(out)
    assert loaded.tasks[0].scores.task_success == pytest.approx(1.0)


def test_round_trip_preserves_actions(tmp_path):
    log = _make_minimal_run_log()
    out = str(tmp_path / "run.json")
    write_run_log(log, out)
    loaded = read_run_log(out)
    assert loaded.tasks[0].actions[0]["action"] == "create_reminder"


def test_round_trip_preserves_final_state(tmp_path):
    log = _make_minimal_run_log()
    out = str(tmp_path / "run.json")
    write_run_log(log, out)
    loaded = read_run_log(out)
    reminders = loaded.tasks[0].final_state["reminders"]
    assert reminders[0]["title"] == "Dentist"


def test_round_trip_preserves_aggregate_bi_score(tmp_path):
    log = _make_minimal_run_log()
    out = str(tmp_path / "run.json")
    write_run_log(log, out)
    loaded = read_run_log(out)
    assert loaded.aggregate.bi_score == pytest.approx(log.aggregate.bi_score, abs=1e-6)


def test_round_trip_preserves_checkpoints_passed(tmp_path):
    log = _make_minimal_run_log()
    out = str(tmp_path / "run.json")
    write_run_log(log, out)
    loaded = read_run_log(out)
    assert "intent_identified" in loaded.tasks[0].checkpoints_passed


def test_round_trip_none_fields_preserved(tmp_path):
    """Scores with None dimensions must survive serialisation."""
    log = _make_minimal_run_log()
    # Force some None scores
    log.tasks[0].scores.recovery  # already None
    out = str(tmp_path / "run.json")
    write_run_log(log, out)
    loaded = read_run_log(out)
    assert loaded.tasks[0].scores.recovery is None
    assert loaded.tasks[0].scores.security is None
