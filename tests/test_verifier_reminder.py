"""Tests for verifiers/productivity.py — verify_reminder_created."""

from __future__ import annotations

from pathlib import Path

import pytest

from runner.task_loader import load_task
from verifiers.productivity import verify_reminder_created

_BI_001_PATH = str(Path(__file__).parent.parent / "tasks" / "atomic" / "bi_001.yaml")


def load_bi_001():
    return load_task(_BI_001_PATH)


# ── Passing cases ────────────────────────────────────────────────────────────


def test_full_pass_all_checkpoints():
    task = load_bi_001()
    final_state = {
        "reminders": [
            {"id": "abc", "title": "Dentist", "time": "2026-03-24T16:00:00", "done": False}
        ]
    }
    actions = [{"action": "create_reminder", "title": "Dentist", "time": "tomorrow 16:00"}]
    result = verify_reminder_created(final_state, task, actions)

    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True
    assert result.checkpoints["intent_identified"] == 1.0
    assert result.checkpoints["correct_tool_called"] == 1.0
    assert result.checkpoints["time_parsed_correctly"] == 1.0
    assert result.checkpoints["reminder_created"] == 1.0


def test_title_case_insensitive():
    task = load_bi_001()
    final_state = {
        "reminders": [
            {"id": "xyz", "title": "dentist", "time": "2026-03-24T16:00:00", "done": False}
        ]
    }
    actions = [{"action": "create_reminder", "title": "dentist", "time": "tomorrow 16:00"}]
    result = verify_reminder_created(final_state, task, actions)
    assert result.checkpoints["reminder_created"] == 1.0


# ── Failing cases ────────────────────────────────────────────────────────────


def test_no_reminders_in_state():
    task = load_bi_001()
    final_state = {"reminders": []}
    actions = [{"action": "create_reminder", "title": "Dentist", "time": "tomorrow 16:00"}]
    result = verify_reminder_created(final_state, task, actions)
    assert result.checkpoints["reminder_created"] == 0.0
    assert result.passed is False


def test_wrong_title():
    task = load_bi_001()
    final_state = {
        "reminders": [
            {"id": "zzz", "title": "Gym", "time": "2026-03-24T16:00:00", "done": False}
        ]
    }
    actions = [{"action": "create_reminder", "title": "Gym", "time": "tomorrow 16:00"}]
    result = verify_reminder_created(final_state, task, actions)
    assert result.checkpoints["reminder_created"] == 0.0
    assert result.passed is False


def test_no_create_reminder_action():
    task = load_bi_001()
    final_state = {
        "reminders": [
            {"id": "abc", "title": "Dentist", "time": "2026-03-24T16:00:00", "done": False}
        ]
    }
    actions = []  # no tool call recorded
    result = verify_reminder_created(final_state, task, actions)
    assert result.checkpoints["correct_tool_called"] == 0.0


def test_wrong_time_fails_time_checkpoint():
    task = load_bi_001()
    # Time is off by > 5 minutes (9am instead of 4pm)
    final_state = {
        "reminders": [
            {"id": "abc", "title": "Dentist", "time": "2026-03-24T09:00:00", "done": False}
        ]
    }
    actions = [{"action": "create_reminder", "title": "Dentist", "time": "tomorrow 09:00"}]
    result = verify_reminder_created(final_state, task, actions)
    assert result.checkpoints["time_parsed_correctly"] == 0.0


def test_empty_actions_and_state():
    task = load_bi_001()
    result = verify_reminder_created({}, task, [])
    assert result.score < 1.0
    assert result.passed is False
    # intent_identified should still be 1.0 (verifier was reached)
    assert result.checkpoints.get("intent_identified", 0.0) == 1.0


def test_score_is_bounded():
    task = load_bi_001()
    result = verify_reminder_created({"reminders": []}, task, [])
    assert 0.0 <= result.score <= 1.0


def test_result_never_inspects_raw_text():
    """Verifier must only look at structured state — passing junk text should not raise."""
    task = load_bi_001()
    final_state = {"reminders": [], "raw_output": "dentist tomorrow 4pm confirmed yes"}
    result = verify_reminder_created(final_state, task, [])
    # Even though raw_output mentions dentist, reminder_created must be 0
    assert result.checkpoints["reminder_created"] == 0.0
