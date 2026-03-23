"""Tests for sandbox/calendar/calendar_store.py."""

from __future__ import annotations

from datetime import datetime

import pytest

from sandbox.calendar.calendar_store import CalendarStore

_REF = datetime(2026, 3, 23, 9, 0, 0)


def make_store() -> CalendarStore:
    return CalendarStore(reference_time=_REF)


# ── reset + get_state ───────────────────────────────────────────────────────


def test_reset_loads_fixture():
    store = make_store()
    fixture = {
        "events": [
            {
                "id": "e1", "title": "Team Standup",
                "start": "2026-03-23T10:00:00", "end": "2026-03-23T10:30:00",
                "recurrence": "weekly", "day_of_week": "Monday",
                "location": None, "description": None, "attendees": [],
            }
        ]
    }
    store.reset(fixture)
    state = store.get_state()
    assert len(state["events"]) == 1
    assert state["events"][0]["title"] == "Team Standup"


def test_reset_clears_previous():
    store = make_store()
    store.apply_action({"action": "create_event", "title": "Old Event"})
    store.reset({"events": []})
    assert store.get_state()["events"] == []


def test_get_state_returns_copy():
    store = make_store()
    store.reset({"events": []})
    store.apply_action({"action": "create_event", "title": "X"})
    s = store.get_state()
    s["events"].clear()
    assert len(store.get_state()["events"]) == 1


# ── create_event ─────────────────────────────────────────────────────────────


def test_create_event_basic():
    store = make_store()
    store.reset({"events": []})
    result = store.apply_action({
        "action": "create_event",
        "title": "Team Standup",
        "start": "2026-03-24T10:00:00",
        "end": "2026-03-24T10:30:00",
        "recurrence": "weekly",
        "day_of_week": "Monday",
    })
    assert "created" in result
    ev = result["created"]
    assert ev["title"] == "Team Standup"
    assert ev["recurrence"] == "weekly"
    assert ev["day_of_week"] == "Monday"
    assert "id" in ev


def test_create_event_missing_title():
    store = make_store()
    store.reset({"events": []})
    result = store.apply_action({"action": "create_event"})
    assert "error" in result


def test_create_event_invalid_recurrence():
    store = make_store()
    store.reset({"events": []})
    result = store.apply_action({"action": "create_event", "title": "X", "recurrence": "hourly"})
    assert "error" in result


def test_create_event_no_time_ok():
    """Events without start/end are valid (e.g. all-day or TBD)."""
    store = make_store()
    store.reset({"events": []})
    result = store.apply_action({"action": "create_event", "title": "Brainstorm"})
    assert "created" in result


def test_create_event_appears_in_state():
    store = make_store()
    store.reset({"events": []})
    store.apply_action({"action": "create_event", "title": "Review"})
    assert len(store.get_state()["events"]) == 1


# ── list_events ──────────────────────────────────────────────────────────────


def test_list_events_all():
    store = make_store()
    store.reset({"events": []})
    store.apply_action({"action": "create_event", "title": "A"})
    store.apply_action({"action": "create_event", "title": "B"})
    result = store.apply_action({"action": "list_events"})
    assert len(result["events"]) == 2


def test_list_events_filter_by_date():
    store = make_store()
    store.reset({"events": []})
    store.apply_action({"action": "create_event", "title": "Today", "start": "2026-03-23T10:00:00", "end": "2026-03-23T11:00:00"})
    store.apply_action({"action": "create_event", "title": "Tomorrow", "start": "2026-03-24T10:00:00", "end": "2026-03-24T11:00:00"})
    result = store.apply_action({"action": "list_events", "date": "2026-03-23"})
    assert len(result["events"]) == 1
    assert result["events"][0]["title"] == "Today"


# ── get_event ─────────────────────────────────────────────────────────────────


def test_get_event():
    store = make_store()
    store.reset({"events": []})
    created = store.apply_action({"action": "create_event", "title": "Yoga"})
    eid = created["created"]["id"]
    result = store.apply_action({"action": "get_event", "id": eid})
    assert result["event"]["title"] == "Yoga"


def test_get_event_not_found():
    store = make_store()
    store.reset({"events": []})
    result = store.apply_action({"action": "get_event", "id": "ghost"})
    assert "error" in result


# ── update_event ──────────────────────────────────────────────────────────────


def test_update_event():
    store = make_store()
    store.reset({"events": []})
    created = store.apply_action({"action": "create_event", "title": "Draft"})
    eid = created["created"]["id"]
    result = store.apply_action({"action": "update_event", "id": eid, "title": "Finalized"})
    assert result["updated"]["title"] == "Finalized"
    assert store.get_state()["events"][0]["title"] == "Finalized"


def test_update_event_not_found():
    store = make_store()
    store.reset({"events": []})
    result = store.apply_action({"action": "update_event", "id": "x", "title": "Y"})
    assert "error" in result


# ── delete_event ──────────────────────────────────────────────────────────────


def test_delete_event():
    store = make_store()
    store.reset({"events": []})
    created = store.apply_action({"action": "create_event", "title": "Old"})
    eid = created["created"]["id"]
    result = store.apply_action({"action": "delete_event", "id": eid})
    assert "deleted" in result
    assert store.get_state()["events"] == []


def test_delete_event_not_found():
    store = make_store()
    store.reset({"events": []})
    result = store.apply_action({"action": "delete_event", "id": "nope"})
    assert "error" in result


# ── check_conflicts ───────────────────────────────────────────────────────────


def test_check_conflicts_none():
    store = make_store()
    store.reset({"events": []})
    store.apply_action({"action": "create_event", "title": "Morning",
                         "start": "2026-03-23T08:00:00", "end": "2026-03-23T09:00:00"})
    result = store.apply_action({"action": "check_conflicts",
                                  "start": "2026-03-23T10:00:00", "end": "2026-03-23T11:00:00"})
    assert result["has_conflicts"] is False
    assert result["conflicts"] == []


def test_check_conflicts_overlap():
    store = make_store()
    store.reset({"events": []})
    store.apply_action({"action": "create_event", "title": "Meeting",
                         "start": "2026-03-23T10:00:00", "end": "2026-03-23T11:00:00"})
    result = store.apply_action({"action": "check_conflicts",
                                  "start": "2026-03-23T10:30:00", "end": "2026-03-23T11:30:00"})
    assert result["has_conflicts"] is True
    assert len(result["conflicts"]) == 1


def test_check_conflicts_recurring_always_flagged():
    store = make_store()
    store.reset({"events": []})
    store.apply_action({"action": "create_event", "title": "Weekly",
                         "recurrence": "weekly", "day_of_week": "Monday"})
    result = store.apply_action({"action": "check_conflicts",
                                  "start": "2026-03-30T10:00:00", "end": "2026-03-30T11:00:00"})
    assert result["has_conflicts"] is True


# ── unknown action ────────────────────────────────────────────────────────────


def test_unknown_action():
    store = make_store()
    store.reset({"events": []})
    assert "error" in store.apply_action({"action": "quantum_leap"})
