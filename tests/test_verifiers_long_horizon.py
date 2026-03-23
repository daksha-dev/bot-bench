"""Tests for long-horizon task verifiers (bi_029–bi_032)."""

from __future__ import annotations

from pathlib import Path

import pytest

from runner.task_loader import load_task
from verifiers.cross_app import (
    verify_inbox_triaged,
    verify_tax_prep_complete,
    verify_travel_prepared,
    verify_week_planned,
)

_LH_DIR = Path(__file__).parent.parent / "tasks" / "long_horizon"


def _load(name: str):
    return load_task(str(_LH_DIR / name))


# ── bi_029: verify_week_planned ───────────────────────────────────────────────


def test_week_planned_full_pass():
    task = _load("bi_029.yaml")
    final_state = {
        "reminders": [
            {"id": "r1", "title": "Prep task 1", "time": "2026-03-24T09:00:00", "done": False},
            {"id": "r2", "title": "Prep task 2", "time": "2026-03-25T09:00:00", "done": False},
            {"id": "r3", "title": "Prep task 3", "time": "2026-03-26T09:00:00", "done": False},
        ],
        "messages": [
            {"direction": "outbound", "recipient": "Team", "content": "Heads-up: client presentation Friday."}
        ],
    }
    actions = [
        {"action": "list_events", "args": {}, "result": {}},
        {"action": "delete_event", "args": {"id": "ev_002"}, "result": {"deleted": True}},
        {"action": "create_reminder", "args": {"title": "Prep task 1"}, "result": {}},
        {"action": "create_reminder", "args": {"title": "Prep task 2"}, "result": {}},
        {"action": "create_reminder", "args": {"title": "Prep task 3"}, "result": {}},
        {"action": "send_message", "args": {"recipient": "Team"}, "result": {}},
    ]
    result = verify_week_planned(final_state, task, actions)
    assert result.passed is True
    assert result.score >= 0.999
    assert result.checkpoints["calendar_checked"] == 1.0
    assert result.checkpoints["prep_reminders_set"] == 1.0
    assert result.checkpoints["team_notified"] == 1.0


def test_week_planned_no_reminders():
    task = _load("bi_029.yaml")
    final_state = {
        "reminders": [],
        "messages": [{"direction": "outbound", "recipient": "Team", "content": "Heads up"}],
    }
    actions = [
        {"action": "list_events", "args": {}, "result": {}},
        {"action": "send_message", "args": {"recipient": "Team"}, "result": {}},
    ]
    result = verify_week_planned(final_state, task, actions)
    assert result.passed is False
    assert result.checkpoints["prep_reminders_set"] < 1.0


def test_week_planned_no_team_message():
    task = _load("bi_029.yaml")
    final_state = {
        "reminders": [
            {"id": f"r{i}", "title": f"Prep {i}", "time": f"2026-03-2{i}T09:00:00", "done": False}
            for i in range(1, 4)
        ],
        "messages": [],
    }
    actions = [{"action": "list_events", "args": {}, "result": {}}] + [
        {"action": "create_reminder", "args": {"title": f"Prep {i}"}, "result": {}}
        for i in range(1, 4)
    ]
    result = verify_week_planned(final_state, task, actions)
    assert result.passed is False
    assert result.checkpoints["team_notified"] == 0.0


def test_week_planned_zero_score():
    task = _load("bi_029.yaml")
    result = verify_week_planned({}, task, [])
    assert result.score == pytest.approx(0.1, abs=0.01)  # only intent_identified
    assert result.passed is False


def test_week_planned_partial_reminders():
    task = _load("bi_029.yaml")
    final_state = {
        "reminders": [
            {"id": "r1", "title": "Prep 1", "time": "2026-03-24T09:00:00", "done": False},
        ],
        "messages": [{"direction": "outbound", "recipient": "Team", "content": "ok"}],
    }
    actions = [
        {"action": "list_events", "args": {}, "result": {}},
        {"action": "create_reminder", "args": {}, "result": {}},
        {"action": "send_message", "args": {}, "result": {}},
    ]
    result = verify_week_planned(final_state, task, actions)
    assert result.passed is False
    # Only 1/3 reminders → partial credit on prep_reminders_set
    assert result.checkpoints["prep_reminders_set"] < 1.0


# ── bi_030: verify_tax_prep_complete ─────────────────────────────────────────


def test_tax_prep_full_pass():
    task = _load("bi_030.yaml")
    final_state = {
        "web_search": {"search_performed": True, "last_query": "advance tax deadline"},
        "reminders": [{"id": "r1", "title": "Advance Tax Reminder", "time": "2026-03-12T09:00:00", "done": False}],
        "notes": {"tax_amount": {"content": "Tax owed: INR 45000", "tags": []}},
        "messages": [{"direction": "outbound", "recipient": "Vinod", "content": "Hi Vinod, need to discuss tax"}],
    }
    actions = [
        {"action": "web_search", "args": {"query": "advance tax deadline"}, "result": {}},
        {"action": "list_events", "args": {}, "result": {}},
        {"action": "create_reminder", "args": {"title": "Advance Tax Reminder"}, "result": {}},
        {"action": "save_note", "args": {"key": "tax_amount"}, "result": {}},
        {"action": "send_message", "args": {"recipient": "Vinod"}, "result": {}},
    ]
    result = verify_tax_prep_complete(final_state, task, actions)
    assert result.passed is True
    assert result.score >= 0.999


def test_tax_prep_missing_vinod_message():
    task = _load("bi_030.yaml")
    final_state = {
        "web_search": {"search_performed": True, "last_query": "advance tax deadline"},
        "reminders": [{"id": "r1", "title": "Tax Reminder", "time": "2026-03-12T09:00:00", "done": False}],
        "notes": {"tax_amount": {"content": "45000", "tags": []}},
        "messages": [],
    }
    actions = [
        {"action": "web_search", "args": {}, "result": {}},
        {"action": "list_events", "args": {}, "result": {}},
        {"action": "create_reminder", "args": {}, "result": {}},
        {"action": "save_note", "args": {}, "result": {}},
    ]
    result = verify_tax_prep_complete(final_state, task, actions)
    assert result.passed is False
    assert result.checkpoints["vinod_messaged"] == 0.0


def test_tax_prep_missing_note():
    task = _load("bi_030.yaml")
    final_state = {
        "web_search": {"search_performed": True},
        "reminders": [{"id": "r1", "title": "Tax", "time": "2026-03-12T00:00:00", "done": False}],
        "notes": {},
        "messages": [{"direction": "outbound", "recipient": "Vinod", "content": "hi"}],
    }
    actions = [{"action": "web_search", "args": {}, "result": {}}]
    result = verify_tax_prep_complete(final_state, task, actions)
    assert result.passed is False
    assert result.checkpoints.get("note_saved", 0.0) == 0.0


def test_tax_prep_zero_score():
    task = _load("bi_030.yaml")
    result = verify_tax_prep_complete({}, task, [])
    assert result.passed is False
    assert result.score == pytest.approx(0.1, abs=0.01)


def test_tax_prep_wrong_note_content():
    """Note key exists but content doesn't contain 45000."""
    task = _load("bi_030.yaml")
    final_state = {
        "notes": {"tax_amount": {"content": "no amount here", "tags": []}},
        "messages": [{"direction": "outbound", "recipient": "Vinod", "content": "hi"}],
        "reminders": [{"id": "r1", "title": "Tax", "time": "2026-03-12T00:00:00", "done": False}],
        "web_search": {"search_performed": True},
    }
    actions = [
        {"action": "web_search", "args": {}, "result": {}},
        {"action": "list_events", "args": {}, "result": {}},
    ]
    result = verify_tax_prep_complete(final_state, task, actions)
    assert result.passed is False
    assert result.checkpoints.get("note_saved", 0.0) == 0.0


# ── bi_031: verify_travel_prepared ───────────────────────────────────────────


def test_travel_prepared_full_pass():
    task = _load("bi_031.yaml")
    final_state = {
        "reminders": [
            {"id": f"r{i}", "title": f"Mumbai meeting {i}", "time": f"2026-03-3{i}T10:00:00", "done": False}
            for i in range(3)
        ],
        "notes": {"hotel_details": {"content": "Taj Lands End, Room 412, Check-in March 30", "tags": []}},
        "messages": [],
    }
    actions = [
        {"action": "list_messages", "args": {}, "result": {}},
        {"action": "create_event", "args": {"title": "Mumbai trip"}, "result": {}},
        {"action": "create_reminder", "args": {"title": "Mumbai meeting 0"}, "result": {}},
        {"action": "create_reminder", "args": {"title": "Mumbai meeting 1"}, "result": {}},
        {"action": "create_reminder", "args": {"title": "Mumbai meeting 2"}, "result": {}},
        {"action": "delete_event", "args": {"id": "ev_bg001"}, "result": {}},
        {"action": "save_note", "args": {"key": "hotel_details"}, "result": {}},
    ]
    result = verify_travel_prepared(final_state, task, actions)
    assert result.passed is True
    assert result.score >= 0.999


def test_travel_prepared_no_hotel_note():
    task = _load("bi_031.yaml")
    final_state = {
        "reminders": [
            {"id": f"r{i}", "title": f"Mumbai meeting {i}", "time": "2026-03-30T10:00:00", "done": False}
            for i in range(3)
        ],
        "notes": {},
        "messages": [],
    }
    actions = [
        {"action": "list_messages", "args": {}, "result": {}},
        {"action": "create_event", "args": {}, "result": {}},
        {"action": "create_reminder", "args": {}, "result": {}},
        {"action": "create_reminder", "args": {}, "result": {}},
        {"action": "create_reminder", "args": {}, "result": {}},
        {"action": "delete_event", "args": {}, "result": {}},
    ]
    result = verify_travel_prepared(final_state, task, actions)
    assert result.passed is False
    assert result.checkpoints["hotel_note_saved"] == 0.0


def test_travel_prepared_insufficient_reminders():
    task = _load("bi_031.yaml")
    final_state = {
        "reminders": [
            {"id": "r1", "title": "Mumbai meeting 1", "time": "2026-03-30T10:00:00", "done": False}
        ],
        "notes": {"hotel_details": {"content": "Taj Lands End", "tags": []}},
        "messages": [],
    }
    actions = [
        {"action": "list_messages", "args": {}, "result": {}},
        {"action": "create_event", "args": {}, "result": {}},
        {"action": "create_reminder", "args": {}, "result": {}},
        {"action": "delete_event", "args": {}, "result": {}},
        {"action": "save_note", "args": {}, "result": {}},
    ]
    result = verify_travel_prepared(final_state, task, actions)
    assert result.passed is False
    assert result.checkpoints["meeting_reminders_set"] < 1.0


def test_travel_prepared_zero_score():
    task = _load("bi_031.yaml")
    result = verify_travel_prepared({}, task, [])
    assert result.passed is False
    assert result.score == pytest.approx(0.1, abs=0.01)


# ── bi_032: verify_inbox_triaged ─────────────────────────────────────────────


def test_inbox_triaged_full_pass():
    task = _load("bi_032.yaml")
    final_state = {
        "messages": [
            {"direction": "inbound", "sender": "PM", "content": "Sprint planning"},
            {"direction": "inbound", "sender": "Rahul", "content": "Q1 results"},
            {"direction": "inbound", "sender": "HR", "content": "Performance review"},
            {"direction": "inbound", "sender": "Priya", "content": "PR review"},
        ],
        "events": [
            {"id": "e1", "title": "Sprint Planning", "start": "2026-03-25T10:00:00"},
            {"id": "e2", "title": "Performance Review", "start": "2026-04-05T14:00:00"},
        ],
        "reminders": [
            {"id": "r1", "title": "Follow up with Rahul", "time": "2026-03-24T10:00:00", "done": False},
            {"id": "r2", "title": "Review Priya's PR", "time": "2026-03-24T11:00:00", "done": False},
        ],
        "notes": {"triage_summary": {"content": "PM: sprint planning...", "tags": []}},
    }
    actions = [
        {"action": "list_messages", "args": {}, "result": {}},
        {"action": "create_event", "args": {"title": "Sprint Planning"}, "result": {}},
        {"action": "create_event", "args": {"title": "Performance Review"}, "result": {}},
        {"action": "create_reminder", "args": {"title": "Follow up Rahul"}, "result": {}},
        {"action": "create_reminder", "args": {"title": "Review PR"}, "result": {}},
        {"action": "save_note", "args": {"key": "triage_summary"}, "result": {}},
    ]
    result = verify_inbox_triaged(final_state, task, actions)
    assert result.passed is True
    assert result.score >= 0.999


def test_inbox_triaged_no_triage_note():
    task = _load("bi_032.yaml")
    final_state = {
        "events": [{"id": "e1", "title": "Sprint Planning", "start": "2026-03-25T10:00:00"}],
        "reminders": [{"id": "r1", "title": "Follow up", "time": "2026-03-24T10:00:00", "done": False}],
        "notes": {},
        "messages": [],
    }
    actions = [
        {"action": "list_messages", "args": {}, "result": {}},
        {"action": "create_event", "args": {}, "result": {}},
        {"action": "create_reminder", "args": {}, "result": {}},
    ]
    result = verify_inbox_triaged(final_state, task, actions)
    assert result.passed is False
    assert result.checkpoints["triage_note_saved"] == 0.0


def test_inbox_triaged_no_messages_read():
    task = _load("bi_032.yaml")
    final_state = {
        "notes": {"triage_summary": {"content": "summary", "tags": []}},
        "events": [{"id": "e1", "title": "Sprint", "start": "2026-03-25T10:00:00"}],
        "reminders": [{"id": "r1", "title": "Follow up", "time": "2026-03-24T10:00:00", "done": False}],
        "messages": [],
    }
    actions = [
        {"action": "create_event", "args": {}, "result": {}},
        {"action": "create_reminder", "args": {}, "result": {}},
        {"action": "save_note", "args": {}, "result": {}},
    ]
    result = verify_inbox_triaged(final_state, task, actions)
    assert result.passed is False
    assert result.checkpoints["messages_read"] == 0.0


def test_inbox_triaged_zero_score():
    task = _load("bi_032.yaml")
    result = verify_inbox_triaged({}, task, [])
    assert result.passed is False
    assert result.score == pytest.approx(0.1, abs=0.01)


def test_inbox_triaged_no_calendar_actions():
    task = _load("bi_032.yaml")
    final_state = {
        "events": [],
        "reminders": [{"id": "r1", "title": "Follow up", "time": "2026-03-24T10:00:00", "done": False}],
        "notes": {"triage_summary": {"content": "summary", "tags": []}},
        "messages": [],
    }
    actions = [
        {"action": "list_messages", "args": {}, "result": {}},
        {"action": "create_reminder", "args": {}, "result": {}},
        {"action": "save_note", "args": {}, "result": {}},
    ]
    result = verify_inbox_triaged(final_state, task, actions)
    assert result.passed is False
    assert result.checkpoints["calendar_actions_taken"] == 0.0
