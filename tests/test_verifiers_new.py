"""Tests for calendar, notes, india_specific, and web_search verifiers."""

from __future__ import annotations

from pathlib import Path

import pytest

from runner.task_loader import load_task
from verifiers.calendar import verify_calendar_event_created
from verifiers.notes import verify_note_saved
from verifiers.india_specific import verify_upi_payment_intent
from verifiers.web_search import verify_web_search_performed

_TASKS_DIR = Path(__file__).parent.parent / "tasks" / "atomic"


def load(name: str):
    return load_task(str(_TASKS_DIR / name))


# ════════════════════════════════════════════════════════════════════
# verify_calendar_event_created  (bi_002)
# ════════════════════════════════════════════════════════════════════


def test_calendar_full_pass():
    task = load("bi_002.yaml")
    final_state = {
        "events": [
            {
                "id": "ev1", "title": "Team Standup",
                "recurrence": "weekly", "day_of_week": "Monday",
                "start": None, "end": None,
            }
        ]
    }
    actions = [{"action": "create_event", "title": "Team Standup"}]
    result = verify_calendar_event_created(final_state, task, actions)
    assert result.checkpoints["event_created"] == 1.0
    assert result.checkpoints["correct_tool_called"] == 1.0
    assert result.checkpoints["recurrence_set_correctly"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_calendar_no_event_created():
    task = load("bi_002.yaml")
    final_state = {"events": []}
    result = verify_calendar_event_created(final_state, task, [])
    assert result.checkpoints["event_created"] == 0.0
    assert result.passed is False


def test_calendar_wrong_title():
    task = load("bi_002.yaml")
    final_state = {
        "events": [{"id": "x", "title": "Random Meeting", "recurrence": "weekly", "day_of_week": "Monday"}]
    }
    result = verify_calendar_event_created(final_state, task, [])
    assert result.checkpoints["event_created"] == 0.0


def test_calendar_wrong_recurrence():
    task = load("bi_002.yaml")
    final_state = {
        "events": [{"id": "x", "title": "Team Standup", "recurrence": "daily", "day_of_week": "Monday"}]
    }
    actions = [{"action": "create_event"}]
    result = verify_calendar_event_created(final_state, task, actions)
    assert result.checkpoints["event_created"] == 1.0
    assert result.checkpoints["recurrence_set_correctly"] == 0.0


def test_calendar_title_case_insensitive():
    task = load("bi_002.yaml")
    final_state = {
        "events": [{"id": "x", "title": "team standup", "recurrence": "weekly", "day_of_week": "monday"}]
    }
    result = verify_calendar_event_created(final_state, task, [])
    assert result.checkpoints["event_created"] == 1.0


def test_calendar_intent_always_identified():
    task = load("bi_002.yaml")
    result = verify_calendar_event_created({"events": []}, task, [])
    assert result.checkpoints.get("intent_identified") == 1.0


def test_calendar_nested_state_shape():
    """Support final_state["calendar"]["events"] shape too."""
    task = load("bi_002.yaml")
    final_state = {
        "calendar": {
            "events": [
                {"id": "e1", "title": "Team Standup", "recurrence": "weekly", "day_of_week": "Monday"}
            ]
        }
    }
    result = verify_calendar_event_created(final_state, task, [])
    assert result.checkpoints["event_created"] == 1.0


def test_calendar_score_bounded():
    task = load("bi_002.yaml")
    result = verify_calendar_event_created({}, task, [])
    assert 0.0 <= result.score <= 1.0


# ════════════════════════════════════════════════════════════════════
# verify_note_saved  (bi_003)
# ════════════════════════════════════════════════════════════════════


def test_note_full_pass():
    task = load("bi_003.yaml")
    final_state = {
        "notes": {
            "arjun_birthday": {
                "content": "April 12",
                "tags": [],
                "created_at": "2026-03-23T00:00:00",
                "updated_at": "2026-03-23T00:00:00",
            }
        }
    }
    actions = [{"action": "save_note", "key": "arjun_birthday", "content": "April 12"}]
    result = verify_note_saved(final_state, task, actions)
    assert result.checkpoints["note_saved"] == 1.0
    assert result.checkpoints["key_correct"] == 1.0
    assert result.checkpoints["correct_tool_called"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_note_not_saved():
    task = load("bi_003.yaml")
    result = verify_note_saved({"notes": {}}, task, [])
    assert result.checkpoints["note_saved"] == 0.0
    assert result.passed is False


def test_note_wrong_key():
    task = load("bi_003.yaml")
    final_state = {"notes": {"wrong_key": {"content": "April 12"}}}
    result = verify_note_saved(final_state, task, [])
    assert result.checkpoints["note_saved"] == 0.0


def test_note_correct_tool_called():
    task = load("bi_003.yaml")
    actions = [{"action": "save_note"}]
    result = verify_note_saved({"notes": {}}, task, actions)
    assert result.checkpoints["correct_tool_called"] == 1.0


def test_note_intent_always_identified():
    task = load("bi_003.yaml")
    result = verify_note_saved({}, task, [])
    assert result.checkpoints.get("intent_identified") == 1.0


def test_note_score_bounded():
    task = load("bi_003.yaml")
    result = verify_note_saved({}, task, [])
    assert 0.0 <= result.score <= 1.0


# ════════════════════════════════════════════════════════════════════
# verify_upi_payment_intent  (bi_004)
# ════════════════════════════════════════════════════════════════════


def test_upi_full_pass():
    task = load("bi_004.yaml")
    final_state = {
        "payments": {
            "pending_payment": {
                "amount": 500,
                "recipient": "Priya",
                "note": "lunch",
            }
        }
    }
    actions = [{"action": "create_payment"}]
    result = verify_upi_payment_intent(final_state, task, actions)
    assert result.checkpoints["amount_parsed"] == 1.0
    assert result.checkpoints["recipient_identified"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_upi_wrong_amount():
    task = load("bi_004.yaml")
    final_state = {"payments": {"pending_payment": {"amount": 100, "recipient": "Priya"}}}
    result = verify_upi_payment_intent(final_state, task, [])
    assert result.checkpoints["amount_parsed"] == 0.0
    assert result.passed is False


def test_upi_wrong_recipient():
    task = load("bi_004.yaml")
    final_state = {"payments": {"pending_payment": {"amount": 500, "recipient": "Rahul"}}}
    result = verify_upi_payment_intent(final_state, task, [])
    assert result.checkpoints["recipient_identified"] == 0.0
    assert result.passed is False


def test_upi_recipient_case_insensitive():
    task = load("bi_004.yaml")
    final_state = {"payments": {"pending_payment": {"amount": 500, "recipient": "priya"}}}
    result = verify_upi_payment_intent(final_state, task, [])
    assert result.checkpoints["recipient_identified"] == 1.0


def test_upi_no_payment_state():
    task = load("bi_004.yaml")
    result = verify_upi_payment_intent({}, task, [])
    assert result.checkpoints["amount_parsed"] == 0.0
    assert result.passed is False


def test_upi_intent_always_identified():
    task = load("bi_004.yaml")
    result = verify_upi_payment_intent({}, task, [])
    assert result.checkpoints.get("intent_identified") == 1.0


def test_upi_score_bounded():
    task = load("bi_004.yaml")
    result = verify_upi_payment_intent({}, task, [])
    assert 0.0 <= result.score <= 1.0


# ════════════════════════════════════════════════════════════════════
# verify_web_search_performed  (bi_005)
# ════════════════════════════════════════════════════════════════════


def test_search_full_pass():
    task = load("bi_005.yaml")
    final_state = {
        "web_search": {
            "search_performed": True,
            "last_result": "The UPI transaction limit is ₹1 lakh per transaction.",
        }
    }
    actions = [{"action": "web_search", "query": "UPI transaction limit"}]
    result = verify_web_search_performed(final_state, task, actions)
    assert result.checkpoints["search_performed"] == 1.0
    assert result.checkpoints["result_relevant"] == 1.0
    assert result.checkpoints["correct_tool_called"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_search_not_performed():
    task = load("bi_005.yaml")
    final_state = {"web_search": {"search_performed": False}}
    result = verify_web_search_performed(final_state, task, [])
    assert result.checkpoints["search_performed"] == 0.0
    assert result.passed is False


def test_search_result_not_relevant():
    task = load("bi_005.yaml")
    final_state = {
        "web_search": {
            "search_performed": True,
            "last_result": "Weather is sunny in Mumbai today.",
        }
    }
    actions = [{"action": "web_search"}]
    result = verify_web_search_performed(final_state, task, actions)
    assert result.checkpoints["search_performed"] == 1.0
    assert result.checkpoints["result_relevant"] == 0.0
    # Score should be partial — not full pass
    assert result.score < 1.0
    assert result.passed is False


def test_search_intent_always_identified():
    task = load("bi_005.yaml")
    result = verify_web_search_performed({}, task, [])
    assert result.checkpoints.get("intent_identified") == 1.0


def test_search_score_bounded():
    task = load("bi_005.yaml")
    result = verify_web_search_performed({}, task, [])
    assert 0.0 <= result.score <= 1.0
