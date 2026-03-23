"""Tests for sandbox/reminders/reminder_store.py."""

from __future__ import annotations

from datetime import datetime

import pytest

from sandbox.reminders.reminder_store import ReminderStore

_REF = datetime(2026, 3, 23, 0, 0, 0)


def make_store() -> ReminderStore:
    return ReminderStore(reference_time=_REF)


# ── reset + get_state ───────────────────────────────────────────────────────


def test_reset_loads_fixture():
    store = make_store()
    fixture = {
        "reminders": [
            {"id": "abc", "title": "Doctor", "time": "2026-03-24T09:00:00", "done": False}
        ]
    }
    store.reset(fixture)
    state = store.get_state()
    assert len(state["reminders"]) == 1
    assert state["reminders"][0]["title"] == "Doctor"


def test_reset_clears_previous_state():
    store = make_store()
    store.apply_action({"action": "create_reminder", "title": "Old", "time": "tomorrow 10:00"})
    store.reset({"reminders": []})
    assert store.get_state()["reminders"] == []


def test_get_state_returns_copy():
    store = make_store()
    store.reset({"reminders": [{"id": "x", "title": "T", "time": "2026-03-24T10:00:00", "done": False}]})
    state1 = store.get_state()
    state1["reminders"].append({"id": "y", "title": "Injected", "time": "...", "done": False})
    state2 = store.get_state()
    assert len(state2["reminders"]) == 1  # original unchanged


# ── create_reminder ─────────────────────────────────────────────────────────


def test_create_reminder_basic():
    store = make_store()
    store.reset({"reminders": []})
    result = store.apply_action({"action": "create_reminder", "title": "Dentist", "time": "tomorrow 16:00"})
    assert "created" in result
    created = result["created"]
    assert created["title"] == "Dentist"
    assert "2026-03-24" in created["time"]
    assert "16:00" in created["time"]
    assert created["done"] is False


def test_create_reminder_appears_in_state():
    store = make_store()
    store.reset({"reminders": []})
    store.apply_action({"action": "create_reminder", "title": "Gym", "time": "tomorrow 07:00"})
    state = store.get_state()
    assert len(state["reminders"]) == 1
    assert state["reminders"][0]["title"] == "Gym"


def test_create_reminder_missing_title():
    store = make_store()
    store.reset({"reminders": []})
    result = store.apply_action({"action": "create_reminder", "title": "", "time": "tomorrow 10:00"})
    assert "error" in result


def test_create_reminder_missing_time():
    store = make_store()
    store.reset({"reminders": []})
    result = store.apply_action({"action": "create_reminder", "title": "Meeting", "time": ""})
    assert "error" in result


def test_create_reminder_iso_time():
    store = make_store()
    store.reset({"reminders": []})
    result = store.apply_action({
        "action": "create_reminder",
        "title": "Call",
        "time": "2026-04-01T14:30:00",
    })
    assert "created" in result
    assert "2026-04-01" in result["created"]["time"]


# ── list_reminders ──────────────────────────────────────────────────────────


def test_list_reminders_empty():
    store = make_store()
    store.reset({"reminders": []})
    result = store.apply_action({"action": "list_reminders"})
    assert result == {"reminders": []}


def test_list_reminders_multiple():
    store = make_store()
    store.reset({"reminders": []})
    store.apply_action({"action": "create_reminder", "title": "A", "time": "tomorrow 08:00"})
    store.apply_action({"action": "create_reminder", "title": "B", "time": "tomorrow 09:00"})
    result = store.apply_action({"action": "list_reminders"})
    assert len(result["reminders"]) == 2


# ── mark_done ───────────────────────────────────────────────────────────────


def test_mark_done():
    store = make_store()
    store.reset({"reminders": []})
    created = store.apply_action({"action": "create_reminder", "title": "X", "time": "tomorrow 12:00"})
    rid = created["created"]["id"]
    result = store.apply_action({"action": "mark_done", "id": rid})
    assert result["updated"]["done"] is True
    state = store.get_state()
    assert state["reminders"][0]["done"] is True


def test_mark_done_not_found():
    store = make_store()
    store.reset({"reminders": []})
    result = store.apply_action({"action": "mark_done", "id": "nonexistent"})
    assert "error" in result


# ── delete_reminder ─────────────────────────────────────────────────────────


def test_delete_reminder():
    store = make_store()
    store.reset({"reminders": []})
    created = store.apply_action({"action": "create_reminder", "title": "Y", "time": "tomorrow 15:00"})
    rid = created["created"]["id"]
    result = store.apply_action({"action": "delete_reminder", "id": rid})
    assert "deleted" in result
    assert store.get_state()["reminders"] == []


def test_delete_reminder_not_found():
    store = make_store()
    store.reset({"reminders": []})
    result = store.apply_action({"action": "delete_reminder", "id": "ghost"})
    assert "error" in result


# ── unknown action ──────────────────────────────────────────────────────────


def test_unknown_action_returns_error():
    store = make_store()
    store.reset({"reminders": []})
    result = store.apply_action({"action": "fly_to_moon"})
    assert "error" in result
