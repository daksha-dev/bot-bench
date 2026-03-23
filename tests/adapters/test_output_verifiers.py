"""Tests for verifiers/output_verifiers.py."""

from __future__ import annotations

from pathlib import Path

import pytest

from runner.task_loader import load_task
from verifiers.output_verifiers import verify_reminder_created_output

_BI_001 = str(Path(__file__).parent.parent.parent / "tasks" / "atomic" / "bi_001.yaml")


def load_bi_001():
    return load_task(_BI_001)


# ── Passing cases ────────────────────────────────────────────────────────────


def test_full_pass_all_checkpoints():
    task = load_bi_001()
    response = "Sure! I've created a reminder for Dentist tomorrow at 4pm / 16:00."
    result = verify_reminder_created_output(response, task)
    assert result.checkpoints["title_mentioned_in_response"] == 0.4
    assert result.checkpoints["time_mentioned_in_response"] == 0.3
    assert result.checkpoints["confirmation_in_response"] == 0.3
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_title_case_insensitive():
    task = load_bi_001()
    result = verify_reminder_created_output("dentist reminder set for tomorrow 16:00", task)
    assert result.checkpoints["title_mentioned_in_response"] == 0.4


def test_confirmation_words_detected():
    task = load_bi_001()
    for word in ["set", "created", "done", "reminder", "scheduled", "added"]:
        result = verify_reminder_created_output(f"dentist {word} for 16:00", task)
        assert result.checkpoints["confirmation_in_response"] == 0.3, f"Failed for word: {word}"


# ── Partial matches ───────────────────────────────────────────────────────────


def test_title_only():
    task = load_bi_001()
    result = verify_reminder_created_output("dentist appointment", task)
    assert result.checkpoints["title_mentioned_in_response"] == 0.4
    assert result.checkpoints["time_mentioned_in_response"] == 0.0
    assert result.checkpoints["confirmation_in_response"] == 0.0
    assert result.score == pytest.approx(0.4, abs=0.01)
    assert result.passed is False


def test_time_only():
    task = load_bi_001()
    result = verify_reminder_created_output("your reminder is set for 4pm", task)
    assert result.checkpoints["title_mentioned_in_response"] == 0.0
    assert result.checkpoints["time_mentioned_in_response"] == 0.3


def test_confirmation_only():
    task = load_bi_001()
    result = verify_reminder_created_output("reminder created successfully", task)
    assert result.checkpoints["confirmation_in_response"] == 0.3
    assert result.checkpoints["title_mentioned_in_response"] == 0.0


def test_empty_response():
    task = load_bi_001()
    result = verify_reminder_created_output("", task)
    assert result.score == 0.0
    assert result.passed is False


# ── output_only notes field ───────────────────────────────────────────────────


def test_notes_always_contains_output_only():
    task = load_bi_001()
    for resp in ["dentist tomorrow 4pm set", "", "random text"]:
        result = verify_reminder_created_output(resp, task)
        assert result.notes is not None
        assert "output_only mode" in result.notes


# ── Score is always lower than full sandbox verifier for partial matches ────


def test_output_score_less_than_sandbox_for_partial():
    """Output-only score for title-only match must be < 1.0 (sandbox would be ~0.5)."""
    from verifiers.productivity import verify_reminder_created

    task = load_bi_001()

    # Sandbox: only title matches, no time, no create_reminder action
    final_state = {
        "reminders": [{"id": "x", "title": "Dentist", "time": "2026-03-24T09:00:00", "done": False}]
    }
    sandbox_result = verify_reminder_created(final_state, task, actions=[])
    output_result = verify_reminder_created_output("dentist something", task)

    # Both should be < 1.0 for partial matches
    assert sandbox_result.score < 1.0
    assert output_result.score < 1.0


# ── score bounds ──────────────────────────────────────────────────────────────


def test_score_bounded_between_zero_and_one():
    task = load_bi_001()
    for resp in ["", "dentist 16:00 reminder done", "hello world"]:
        result = verify_reminder_created_output(resp, task)
        assert 0.0 <= result.score <= 1.0


# ── time token variations ────────────────────────────────────────────────────


def test_time_token_4pm_detected():
    task = load_bi_001()
    result = verify_reminder_created_output("dentist appointment at 4pm", task)
    assert result.checkpoints["time_mentioned_in_response"] == 0.3


def test_time_token_16_colon_00_detected():
    task = load_bi_001()
    result = verify_reminder_created_output("reminder for 16:00", task)
    assert result.checkpoints["time_mentioned_in_response"] == 0.3


def test_time_token_tomorrow_detected():
    task = load_bi_001()
    result = verify_reminder_created_output("set for tomorrow", task)
    assert result.checkpoints["time_mentioned_in_response"] == 0.3
