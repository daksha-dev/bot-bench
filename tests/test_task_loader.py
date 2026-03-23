"""Tests for runner/task_loader.py."""

from __future__ import annotations

import os
import textwrap
from pathlib import Path

import pytest

from runner.models import TaskDefinition
from runner.task_loader import load_task, load_all_tasks


TASKS_DIR = str(Path(__file__).parent.parent / "tasks")


# ── load_task ───────────────────────────────────────────────────────────────


def test_load_task_bi_001(tmp_path):
    """bi_001.yaml should load cleanly and validate."""
    task = load_task(str(Path(TASKS_DIR) / "atomic" / "bi_001.yaml"))
    assert task.id == "bi_001"
    assert task.tier == "atomic"
    assert task.category == "productivity"
    assert task.verifier_fn == "verify_reminder_created"
    assert abs(sum(task.partial_credit_checkpoints.values()) - 1.0) < 0.01


def test_load_task_bi_002():
    task = load_task(str(Path(TASKS_DIR) / "atomic" / "bi_002.yaml"))
    assert task.id == "bi_002"
    assert task.verifier_fn == "verify_calendar_event_created"


def test_load_task_bi_003():
    task = load_task(str(Path(TASKS_DIR) / "atomic" / "bi_003.yaml"))
    assert task.id == "bi_003"
    assert task.verifier_fn == "verify_note_saved"


def test_load_task_bi_004():
    task = load_task(str(Path(TASKS_DIR) / "atomic" / "bi_004.yaml"))
    assert task.id == "bi_004"
    assert task.category == "india_specific"


def test_load_task_bi_005():
    task = load_task(str(Path(TASKS_DIR) / "atomic" / "bi_005.yaml"))
    assert task.id == "bi_005"
    assert task.category == "information_retrieval"


def test_load_task_file_not_found():
    with pytest.raises(FileNotFoundError):
        load_task("/nonexistent/path/task.yaml")


def test_load_task_invalid_checkpoints_sum(tmp_path):
    bad_yaml = textwrap.dedent("""\
        id: bad_001
        title: Bad task
        tier: atomic
        category: productivity
        input: "Do something"
        expected_state: {}
        verifier_fn: verify_reminder_created
        optimal_steps: 2
        partial_credit_checkpoints:
          a: 0.5
          b: 0.3
        security_flag: false
    """)
    f = tmp_path / "bad_001.yaml"
    f.write_text(bad_yaml)
    with pytest.raises(Exception, match="sum to 1.0"):
        load_task(str(f))


def test_load_task_invalid_tier(tmp_path):
    bad_yaml = textwrap.dedent("""\
        id: bad_002
        title: Bad task
        tier: mega
        category: productivity
        input: "Do something"
        expected_state: {}
        verifier_fn: verify_reminder_created
        optimal_steps: 2
        partial_credit_checkpoints:
          a: 1.0
        security_flag: false
    """)
    f = tmp_path / "bad_002.yaml"
    f.write_text(bad_yaml)
    with pytest.raises(Exception):
        load_task(str(f))


def test_load_task_unknown_verifier_fn(tmp_path):
    bad_yaml = textwrap.dedent("""\
        id: bad_003
        title: Bad verifier
        tier: atomic
        category: productivity
        input: "Do something"
        expected_state: {}
        verifier_fn: nonexistent_verifier_fn
        optimal_steps: 2
        partial_credit_checkpoints:
          a: 1.0
        security_flag: false
    """)
    f = tmp_path / "bad_003.yaml"
    f.write_text(bad_yaml)
    with pytest.raises(ValueError, match="not found"):
        load_task(str(f))


# ── load_all_tasks ──────────────────────────────────────────────────────────


def test_load_all_tasks_returns_list():
    tasks = load_all_tasks(TASKS_DIR)
    assert isinstance(tasks, list)
    assert len(tasks) >= 5


def test_load_all_tasks_sorted_by_tier_then_id():
    tasks = load_all_tasks(TASKS_DIR)
    tier_order = {"atomic": 0, "composite": 1, "long_horizon": 2, "security": 3}
    keys = [(tier_order[t.tier], t.id) for t in tasks]
    assert keys == sorted(keys)


def test_load_all_tasks_all_valid():
    tasks = load_all_tasks(TASKS_DIR)
    for task in tasks:
        assert isinstance(task, TaskDefinition)
        assert abs(sum(task.partial_credit_checkpoints.values()) - 1.0) < 0.01
