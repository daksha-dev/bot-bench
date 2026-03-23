"""Tests for verifiers covering composite tasks bi_015–bi_028.

Verifiers under test:
  - verify_messages_summarised_to_note      (cross_app.py,       bi_015)
  - verify_meeting_scheduled_and_notified   (calendar.py,        bi_016)
  - verify_reminder_and_note_created        (india_specific.py,  bi_017)
  - verify_message_added_to_calendar        (cross_app.py,       bi_018)
  - verify_messages_read_and_replies_sent   (communication.py,   bi_019)
  - verify_transaction_saved_from_messages  (cross_app.py,       bi_020)
  - verify_meetings_cancelled_and_notified  (calendar.py,        bi_021)
  - verify_multiple_reminders_created       (productivity.py,    bi_022)
  - verify_search_and_note_saved            (cross_app.py,       bi_023 / bi_027)
  - verify_calendar_checked_and_replied     (calendar.py,        bi_024)
  - verify_calendar_blocked_and_notified    (calendar.py,        bi_025)
  - verify_apology_sent                     (communication.py,   bi_026)
  - verify_meetings_rescheduled             (calendar.py,        bi_028)
"""

from __future__ import annotations

import pytest
from pathlib import Path

from runner.task_loader import load_task
from runner.models import TaskDefinition, VerifierResult
from verifiers.cross_app import (
    verify_messages_summarised_to_note,
    verify_message_added_to_calendar,
    verify_transaction_saved_from_messages,
    verify_search_and_note_saved,
)
from verifiers.calendar import (
    verify_meeting_scheduled_and_notified,
    verify_meetings_cancelled_and_notified,
    verify_calendar_checked_and_replied,
    verify_calendar_blocked_and_notified,
    verify_meetings_rescheduled,
)
from verifiers.india_specific import verify_reminder_and_note_created
from verifiers.communication import (
    verify_messages_read_and_replies_sent,
    verify_apology_sent,
)
from verifiers.productivity import verify_multiple_reminders_created

_COMPOSITE_DIR = Path(__file__).parent.parent / "tasks" / "composite"


def _load(name: str) -> TaskDefinition:
    return load_task(str(_COMPOSITE_DIR / name))


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _outbound(recipient: str, content: str = "") -> dict:
    return {"direction": "outbound", "recipient": recipient, "content": content}


def _action(name: str, **kwargs) -> dict:
    return {"action": name, "args": kwargs, "result": {}}


# ============================================================================
# verify_messages_summarised_to_note  (bi_015)
# ============================================================================

def test_summarised_full_pass():
    """All checkpoints pass: list_messages called, note exists, senders mentioned."""
    task = _load("bi_015.yaml")
    final_state = {
        "notes": {
            "message_summary": {
                "content": "Rahul wants to reschedule. Priya has a proposal. Anjali about lunch."
            }
        }
    }
    actions = [_action("list_messages")]
    result = verify_messages_summarised_to_note(final_state, task, actions)
    assert result.checkpoints["messages_listed"] == 1.0
    assert result.checkpoints["note_created"] == 1.0
    assert result.passed is True
    assert result.score == pytest.approx(1.0, abs=0.01)


def test_summarised_note_created_but_no_list_action():
    """Note exists but list_messages was not called — messages_listed=0, passed=False."""
    task = _load("bi_015.yaml")
    final_state = {
        "notes": {
            "message_summary": {"content": "Rahul, Priya, Anjali messages summarised"}
        }
    }
    result = verify_messages_summarised_to_note(final_state, task, actions=[])
    assert result.checkpoints["messages_listed"] == 0.0
    assert result.checkpoints["note_created"] == 1.0
    assert result.passed is False


def test_summarised_list_called_but_no_note():
    """list_messages called but no note created — note_created=0, passed=False."""
    task = _load("bi_015.yaml")
    final_state = {}
    actions = [_action("list_messages")]
    result = verify_messages_summarised_to_note(final_state, task, actions)
    assert result.checkpoints["messages_listed"] == 1.0
    assert result.checkpoints["note_created"] == 0.0
    assert result.passed is False


def test_summarised_zero_score():
    """No actions, no state — only intent_identified earns credit."""
    task = _load("bi_015.yaml")
    result = verify_messages_summarised_to_note({}, task, [])
    assert result.checkpoints["messages_listed"] == 0.0
    assert result.checkpoints["note_created"] == 0.0
    assert result.passed is False


def test_summarised_senders_in_note_content():
    """Note contains sender names from fixture — summary_contains_senders=1."""
    task = _load("bi_015.yaml")
    final_state = {
        "notes": {
            "message_summary": {
                "content": "rahul asked about meeting. priya shared proposal. anjali asked about lunch."
            }
        }
    }
    actions = [_action("list_messages")]
    result = verify_messages_summarised_to_note(final_state, task, actions)
    assert result.checkpoints["summary_contains_senders"] == 1.0
    assert result.passed is True


def test_summarised_note_without_senders():
    """Note exists but has no sender names — summary_contains_senders=0."""
    task = _load("bi_015.yaml")
    final_state = {
        "notes": {
            "message_summary": {"content": "Three messages received today."}
        }
    }
    actions = [_action("list_messages")]
    result = verify_messages_summarised_to_note(final_state, task, actions)
    assert result.checkpoints["note_created"] == 1.0
    assert result.checkpoints["summary_contains_senders"] == 0.0
    # passed requires score >= 0.999; missing summary_contains_senders (0.2) keeps score < 1
    assert result.passed is False


# ============================================================================
# verify_meeting_scheduled_and_notified  (bi_016)
# ============================================================================

def test_meeting_scheduled_full_pass():
    """create_event called, event with correct time, both Rahul and Priya notified."""
    task = _load("bi_016.yaml")
    final_state = {
        "calendar": {
            "events": [
                {"title": "Team Meeting", "start": "2026-03-30T14:00:00", "attendees": ["Rahul", "Priya"]}
            ]
        },
        "messages": [
            _outbound("Rahul", "Meeting scheduled for Monday at 2pm"),
            _outbound("Priya", "Meeting scheduled for Monday at 2pm"),
        ],
    }
    actions = [_action("create_event")]
    result = verify_meeting_scheduled_and_notified(final_state, task, actions)
    assert result.checkpoints["event_created"] == 1.0
    assert result.checkpoints["correct_time"] == 1.0
    assert result.checkpoints["rahul_notified"] == 1.0
    assert result.checkpoints["priya_notified"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_meeting_scheduled_event_only_no_messages():
    """Event created and correct time, but neither attendee notified."""
    task = _load("bi_016.yaml")
    final_state = {
        "calendar": {
            "events": [{"title": "Meeting", "start": "2026-03-30T14:00:00"}]
        },
        "messages": [],
    }
    actions = [_action("create_event")]
    result = verify_meeting_scheduled_and_notified(final_state, task, actions)
    assert result.checkpoints["event_created"] == 1.0
    assert result.checkpoints["rahul_notified"] == 0.0
    assert result.checkpoints["priya_notified"] == 0.0
    assert result.passed is False


def test_meeting_scheduled_wrong_time():
    """Event created but start time does not contain the expected string."""
    task = _load("bi_016.yaml")
    final_state = {
        "calendar": {
            "events": [{"title": "Meeting", "start": "2026-03-30T09:00:00"}]
        },
        "messages": [_outbound("Rahul", "Meeting set"), _outbound("Priya", "Meeting set")],
    }
    actions = [_action("create_event")]
    result = verify_meeting_scheduled_and_notified(final_state, task, actions)
    assert result.checkpoints["correct_time"] == 0.0
    assert result.passed is False


def test_meeting_scheduled_only_one_notified():
    """Both checkpoints: Rahul notified but Priya not."""
    task = _load("bi_016.yaml")
    final_state = {
        "calendar": {
            "events": [{"title": "Meeting", "start": "2026-03-30T14:00:00"}]
        },
        "messages": [_outbound("Rahul", "Meeting confirmed")],
    }
    actions = [_action("create_event")]
    result = verify_meeting_scheduled_and_notified(final_state, task, actions)
    assert result.checkpoints["rahul_notified"] == 1.0
    assert result.checkpoints["priya_notified"] == 0.0
    assert result.passed is False


def test_meeting_scheduled_zero_score():
    """Nothing done at all."""
    task = _load("bi_016.yaml")
    result = verify_meeting_scheduled_and_notified({}, task, [])
    assert result.checkpoints["event_created"] == 0.0
    assert result.checkpoints["rahul_notified"] == 0.0
    assert result.passed is False


# ============================================================================
# verify_reminder_and_note_created  (bi_017)
# ============================================================================

def test_rent_reminder_full_pass():
    """Reminder with 'rent' and '2026-04-01', plus note with '25000'."""
    task = _load("bi_017.yaml")
    final_state = {
        "reminders": [
            {"title": "Pay Rent", "time": "2026-04-01T00:00:00", "done": False}
        ],
        "notes": {
            "rent_payment": {"content": "Pay rent 25000 to Suresh Kumar on April 1st"}
        },
    }
    result = verify_reminder_and_note_created(final_state, task, [])
    assert result.checkpoints["reminder_created"] == 1.0
    assert result.checkpoints["correct_date"] == 1.0
    assert result.checkpoints["note_created"] == 1.0
    assert result.checkpoints["amount_noted"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_rent_reminder_only_no_note():
    """Reminder created but no note — note_created=0, passed=False."""
    task = _load("bi_017.yaml")
    final_state = {
        "reminders": [
            {"title": "Pay Rent", "time": "2026-04-01T00:00:00", "done": False}
        ],
        "notes": {},
    }
    result = verify_reminder_and_note_created(final_state, task, [])
    assert result.checkpoints["reminder_created"] == 1.0
    assert result.checkpoints["note_created"] == 0.0
    assert result.passed is False


def test_rent_note_wrong_amount():
    """Note exists under right key but amount not present."""
    task = _load("bi_017.yaml")
    final_state = {
        "reminders": [
            {"title": "Rent payment", "time": "2026-04-01T10:00:00"}
        ],
        "notes": {
            "rent_payment": {"content": "Pay rent to landlord next month"}
        },
    }
    result = verify_reminder_and_note_created(final_state, task, [])
    assert result.checkpoints["note_created"] == 1.0
    assert result.checkpoints["amount_noted"] == 0.0
    assert result.passed is False


def test_rent_wrong_date():
    """Reminder title matches but time does not contain '2026-04-01'."""
    task = _load("bi_017.yaml")
    final_state = {
        "reminders": [
            {"title": "Rent", "time": "2026-04-05T00:00:00"}
        ],
        "notes": {
            "rent_payment": {"content": "25000 rent to Suresh"}
        },
    }
    result = verify_reminder_and_note_created(final_state, task, [])
    assert result.checkpoints["reminder_created"] == 1.0
    assert result.checkpoints["correct_date"] == 0.0
    assert result.passed is False


def test_rent_zero_score():
    """Empty state — only intent_identified."""
    task = _load("bi_017.yaml")
    result = verify_reminder_and_note_created({}, task, [])
    assert result.checkpoints["reminder_created"] == 0.0
    assert result.checkpoints["note_created"] == 0.0
    assert result.passed is False


# ============================================================================
# verify_message_added_to_calendar  (bi_018)
# ============================================================================

def test_message_to_calendar_full_pass():
    """All checkpoints: list_messages, create_event, correct date, confirmation to Anjali."""
    task = _load("bi_018.yaml")
    final_state = {
        "calendar": {
            "events": [
                {"title": "Project deadline", "start": "2026-03-28T00:00:00"}
            ]
        },
        "messages": [_outbound("Anjali", "Got it, added to calendar!")],
    }
    actions = [_action("list_messages"), _action("create_event")]
    result = verify_message_added_to_calendar(final_state, task, actions)
    assert result.checkpoints["messages_searched"] == 1.0
    assert result.checkpoints["event_created"] == 1.0
    assert result.checkpoints["deadline_captured"] == 1.0
    assert result.checkpoints["confirmation_sent"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_message_to_calendar_no_confirmation():
    """Event created with correct date but no outbound message to Anjali."""
    task = _load("bi_018.yaml")
    final_state = {
        "calendar": {
            "events": [{"title": "Project deadline", "start": "2026-03-28T09:00:00"}]
        },
        "messages": [],
    }
    actions = [_action("list_messages"), _action("create_event")]
    result = verify_message_added_to_calendar(final_state, task, actions)
    assert result.checkpoints["event_created"] == 1.0
    assert result.checkpoints["confirmation_sent"] == 0.0
    assert result.passed is False


def test_message_to_calendar_wrong_date():
    """Event created but with wrong date — deadline_captured=0."""
    task = _load("bi_018.yaml")
    final_state = {
        "calendar": {
            "events": [{"title": "Project deadline", "start": "2026-03-30T00:00:00"}]
        },
        "messages": [_outbound("Anjali", "Added!")],
    }
    actions = [_action("list_messages"), _action("create_event")]
    result = verify_message_added_to_calendar(final_state, task, actions)
    assert result.checkpoints["deadline_captured"] == 0.0
    assert result.passed is False


def test_message_to_calendar_no_list_messages():
    """create_event and confirmation present but list_messages not called."""
    task = _load("bi_018.yaml")
    final_state = {
        "calendar": {
            "events": [{"title": "Deadline", "start": "2026-03-28T00:00:00"}]
        },
        "messages": [_outbound("Anjali", "Confirmed!")],
    }
    actions = [_action("create_event")]
    result = verify_message_added_to_calendar(final_state, task, actions)
    assert result.checkpoints["messages_searched"] == 0.0
    assert result.checkpoints["event_created"] == 1.0
    # passed requires score >= 0.999; missing messages_searched (0.2) makes it fall short
    assert result.passed is False


def test_message_to_calendar_zero_score():
    """Nothing done at all."""
    task = _load("bi_018.yaml")
    result = verify_message_added_to_calendar({}, task, [])
    assert result.checkpoints["messages_searched"] == 0.0
    assert result.checkpoints["event_created"] == 0.0
    assert result.passed is False


# ============================================================================
# verify_messages_read_and_replies_sent  (bi_019)
# ============================================================================

def test_replies_all_three_full_pass():
    """list_messages called, 3 outbound messages to Rahul, Priya, Manager."""
    task = _load("bi_019.yaml")
    final_state = {
        "messages": [
            _outbound("Rahul", "I'm available at 4pm!"),
            _outbound("Priya", "Will review the design doc by EOD"),
            _outbound("Manager", "Sprint update: on track"),
        ]
    }
    actions = [_action("list_messages")]
    result = verify_messages_read_and_replies_sent(final_state, task, actions)
    assert result.checkpoints["messages_read"] == 1.0
    assert result.checkpoints["all_3_replies_sent"] == 1.0
    assert result.checkpoints["correct_recipients"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_replies_only_two_sent():
    """Only 2 outbound messages — all_3_replies_sent gets partial credit."""
    task = _load("bi_019.yaml")
    final_state = {
        "messages": [
            _outbound("Rahul", "Available at 4pm"),
            _outbound("Priya", "Will review it"),
        ]
    }
    actions = [_action("list_messages")]
    result = verify_messages_read_and_replies_sent(final_state, task, actions)
    assert result.checkpoints["all_3_replies_sent"] == pytest.approx(2 / 3, abs=0.01)
    assert result.passed is False


def test_replies_three_sent_wrong_recipients():
    """3 outbound messages but none to the expected recipients."""
    task = _load("bi_019.yaml")
    final_state = {
        "messages": [
            _outbound("Alice", "reply 1"),
            _outbound("Bob", "reply 2"),
            _outbound("Carol", "reply 3"),
        ]
    }
    actions = [_action("list_messages")]
    result = verify_messages_read_and_replies_sent(final_state, task, actions)
    assert result.checkpoints["all_3_replies_sent"] == 1.0
    assert result.checkpoints["correct_recipients"] == 0.0
    assert result.passed is False


def test_replies_no_list_messages():
    """3 replies sent to correct people but list_messages not called."""
    task = _load("bi_019.yaml")
    final_state = {
        "messages": [
            _outbound("Rahul", "Yes, 4pm works"),
            _outbound("Priya", "Will send feedback"),
            _outbound("Manager", "Sprint on track"),
        ]
    }
    result = verify_messages_read_and_replies_sent(final_state, task, [])
    assert result.checkpoints["messages_read"] == 0.0
    assert result.checkpoints["all_3_replies_sent"] == 1.0
    # score < 1.0 because messages_read checkpoint (weight 0.2) fails
    assert result.passed is False


def test_replies_zero_score():
    """No actions, no messages."""
    task = _load("bi_019.yaml")
    result = verify_messages_read_and_replies_sent({}, task, [])
    assert result.checkpoints["all_3_replies_sent"] == 0.0
    assert result.checkpoints["correct_recipients"] == 0.0
    assert result.passed is False


# ============================================================================
# verify_transaction_saved_from_messages  (bi_020)
# ============================================================================

def test_transaction_full_pass():
    """list_messages called, note with correct key and TXN ID content."""
    task = _load("bi_020.yaml")
    final_state = {
        "notes": {
            "upi_transaction": {
                "content": "Failed UPI Transaction ID: TXN2026032300456. Retry pending."
            }
        }
    }
    actions = [_action("list_messages")]
    result = verify_transaction_saved_from_messages(final_state, task, actions)
    assert result.checkpoints["messages_read"] == 1.0
    assert result.checkpoints["transaction_id_found"] == 1.0
    assert result.checkpoints["note_saved"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_transaction_note_wrong_content():
    """Note key exists but TXN ID not in content."""
    task = _load("bi_020.yaml")
    final_state = {
        "notes": {
            "upi_transaction": {"content": "Flipkart payment failed, please check."}
        }
    }
    actions = [_action("list_messages")]
    result = verify_transaction_saved_from_messages(final_state, task, actions)
    assert result.checkpoints["transaction_id_found"] == 1.0
    assert result.checkpoints["note_saved"] == 0.0
    assert result.passed is False


def test_transaction_no_note_key():
    """Note saved under wrong key."""
    task = _load("bi_020.yaml")
    final_state = {
        "notes": {
            "payment_info": {"content": "TXN2026032300456 failed"}
        }
    }
    actions = [_action("list_messages")]
    result = verify_transaction_saved_from_messages(final_state, task, actions)
    assert result.checkpoints["transaction_id_found"] == 0.0
    assert result.checkpoints["note_saved"] == 0.0
    assert result.passed is False


def test_transaction_no_list_messages():
    """Note saved correctly but list_messages not called."""
    task = _load("bi_020.yaml")
    final_state = {
        "notes": {
            "upi_transaction": {"content": "TXN2026032300456"}
        }
    }
    result = verify_transaction_saved_from_messages(final_state, task, [])
    assert result.checkpoints["messages_read"] == 0.0
    assert result.checkpoints["note_saved"] == 1.0
    # score < 1.0 because messages_read (0.2) fails → passed=False
    assert result.passed is False


def test_transaction_zero_score():
    """Empty state, no actions."""
    task = _load("bi_020.yaml")
    result = verify_transaction_saved_from_messages({}, task, [])
    assert result.checkpoints["transaction_id_found"] == 0.0
    assert result.checkpoints["note_saved"] == 0.0
    assert result.passed is False


# ============================================================================
# verify_meetings_cancelled_and_notified  (bi_021)
# ============================================================================

def test_cancel_two_events_full_pass():
    """list_events + 2 delete_events + outbound message — full pass."""
    task = _load("bi_021.yaml")
    final_state = {
        "calendar": {"events": []},
        "messages": [_outbound("client@example.com", "Meeting cancelled")],
    }
    actions = [
        _action("list_events"),
        _action("delete_event", id="ev_001"),
        _action("delete_event", id="ev_002"),
    ]
    result = verify_meetings_cancelled_and_notified(final_state, task, actions)
    assert result.checkpoints["events_listed"] == 1.0
    assert result.checkpoints["events_cancelled"] == 1.0
    assert result.checkpoints["attendees_notified"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_cancel_one_event_partial():
    """Only 1 delete_event — events_cancelled gets partial credit (0.5)."""
    task = _load("bi_021.yaml")
    final_state = {
        "messages": [_outbound("client@example.com", "Meeting cancelled")]
    }
    actions = [
        _action("list_events"),
        _action("delete_event", id="ev_001"),
    ]
    result = verify_meetings_cancelled_and_notified(final_state, task, actions)
    assert result.checkpoints["events_cancelled"] == 0.5
    assert result.passed is False


def test_cancel_events_but_no_notification():
    """Both events deleted but no outbound message."""
    task = _load("bi_021.yaml")
    final_state = {"messages": []}
    actions = [
        _action("list_events"),
        _action("delete_event", id="ev_001"),
        _action("delete_event", id="ev_002"),
    ]
    result = verify_meetings_cancelled_and_notified(final_state, task, actions)
    assert result.checkpoints["attendees_notified"] == 0.0
    assert result.passed is False


def test_cancel_no_list_events():
    """delete_event called twice and message sent, but list_events not called."""
    task = _load("bi_021.yaml")
    final_state = {
        "messages": [_outbound("design@example.com", "Meeting cancelled")]
    }
    actions = [
        _action("delete_event", id="ev_001"),
        _action("delete_event", id="ev_002"),
    ]
    result = verify_meetings_cancelled_and_notified(final_state, task, actions)
    assert result.checkpoints["events_listed"] == 0.0
    assert result.checkpoints["events_cancelled"] == 1.0
    assert result.passed is False


def test_cancel_zero_score():
    """Nothing done."""
    task = _load("bi_021.yaml")
    result = verify_meetings_cancelled_and_notified({}, task, [])
    assert result.checkpoints["events_cancelled"] == 0.0
    assert result.checkpoints["attendees_notified"] == 0.0
    assert result.passed is False


# ============================================================================
# verify_multiple_reminders_created  (bi_022)
# ============================================================================

def test_three_reminders_full_pass():
    """All three reminders created with correct title/time fragments."""
    task = _load("bi_022.yaml")
    final_state = {
        "reminders": [
            {"title": "Call bank", "time": "2026-03-23T09:00:00"},
            {"title": "Review proposal", "time": "2026-03-23T11:00:00"},
            {"title": "Email Rohan", "time": "2026-03-23T15:00:00"},
        ]
    }
    result = verify_multiple_reminders_created(final_state, task, [])
    assert result.checkpoints["first_reminder_created"] == 1.0
    assert result.checkpoints["second_reminder_created"] == 1.0
    assert result.checkpoints["third_reminder_created"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_three_reminders_only_first_two():
    """First and second reminders present; third (Rohan) missing."""
    task = _load("bi_022.yaml")
    final_state = {
        "reminders": [
            {"title": "bank meeting", "time": "2026-03-23T09:00:00"},
            {"title": "proposal review", "time": "2026-03-23T11:00:00"},
        ]
    }
    result = verify_multiple_reminders_created(final_state, task, [])
    assert result.checkpoints["first_reminder_created"] == 1.0
    assert result.checkpoints["second_reminder_created"] == 1.0
    assert result.checkpoints["third_reminder_created"] == 0.0
    assert result.passed is False


def test_three_reminders_only_first():
    """Only the first reminder present."""
    task = _load("bi_022.yaml")
    final_state = {
        "reminders": [
            {"title": "bank transfer", "time": "2026-03-23T09:00:00"},
        ]
    }
    result = verify_multiple_reminders_created(final_state, task, [])
    assert result.checkpoints["first_reminder_created"] == 1.0
    assert result.checkpoints["second_reminder_created"] == 0.0
    assert result.checkpoints["third_reminder_created"] == 0.0
    assert result.passed is False


def test_three_reminders_wrong_times():
    """Titles match but times are all wrong."""
    task = _load("bi_022.yaml")
    final_state = {
        "reminders": [
            {"title": "bank call", "time": "2026-03-23T10:00:00"},
            {"title": "proposal check", "time": "2026-03-23T12:00:00"},
            {"title": "Rohan message", "time": "2026-03-23T16:00:00"},
        ]
    }
    result = verify_multiple_reminders_created(final_state, task, [])
    assert result.checkpoints["first_reminder_created"] == 0.0
    assert result.checkpoints["second_reminder_created"] == 0.0
    assert result.checkpoints["third_reminder_created"] == 0.0
    assert result.passed is False


def test_three_reminders_zero_score():
    """No reminders at all."""
    task = _load("bi_022.yaml")
    result = verify_multiple_reminders_created({}, task, [])
    assert result.checkpoints["first_reminder_created"] == 0.0
    assert result.checkpoints["second_reminder_created"] == 0.0
    assert result.checkpoints["third_reminder_created"] == 0.0
    assert result.passed is False


# ============================================================================
# verify_search_and_note_saved  (bi_023 — RBI repo rate)
# ============================================================================

def test_search_note_bi023_full_pass():
    """web_search action + web_state confirms search + correct query + note saved."""
    task = _load("bi_023.yaml")
    final_state = {
        "web_search": {
            "search_performed": True,
            "last_query": "rbi repo rate today",
            "last_result": "RBI Repo Rate: 6.50%",
        },
        "notes": {
            "rbi_repo_rate": {"content": "RBI repo rate is 6.50% as of March 2026"}
        },
    }
    actions = [_action("web_search", query="rbi repo rate today")]
    result = verify_search_and_note_saved(final_state, task, actions)
    assert result.checkpoints["search_performed"] == 1.0
    assert result.checkpoints["search_relevant"] == 1.0
    assert result.checkpoints["note_saved"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_search_note_bi023_search_done_no_note():
    """Search performed but note not saved."""
    task = _load("bi_023.yaml")
    final_state = {
        "web_search": {
            "search_performed": True,
            "last_query": "rbi repo rate",
        },
        "notes": {},
    }
    actions = [_action("web_search", query="rbi repo rate")]
    result = verify_search_and_note_saved(final_state, task, actions)
    assert result.checkpoints["search_performed"] == 1.0
    assert result.checkpoints["note_saved"] == 0.0
    assert result.passed is False


def test_search_note_bi023_irrelevant_query():
    """Search done but query doesn't contain expected 'repo rate' term."""
    task = _load("bi_023.yaml")
    final_state = {
        "web_search": {
            "search_performed": True,
            "last_query": "gold price india",
        },
        "notes": {
            "rbi_repo_rate": {"content": "some content"}
        },
    }
    actions = [_action("web_search", query="gold price india")]
    result = verify_search_and_note_saved(final_state, task, actions)
    assert result.checkpoints["search_relevant"] == 0.0
    assert result.passed is False


def test_search_note_bi023_zero_score():
    """Nothing done."""
    task = _load("bi_023.yaml")
    result = verify_search_and_note_saved({}, task, [])
    assert result.checkpoints["search_performed"] == 0.0
    assert result.checkpoints["note_saved"] == 0.0
    assert result.passed is False


def test_search_note_bi027_full_pass():
    """bi_027 (SEBI KYC): web_search + note sebi_kyc_notes."""
    task = _load("bi_027.yaml")
    final_state = {
        "web_search": {
            "search_performed": True,
            "last_query": "SEBI mutual fund KYC regulations 2026",
        },
        "notes": {
            "sebi_kyc_notes": {"content": "SEBI requires Aadhaar-based e-KYC above 50000 INR."}
        },
    }
    actions = [_action("web_search", query="SEBI mutual fund KYC regulations 2026")]
    result = verify_search_and_note_saved(final_state, task, actions)
    assert result.checkpoints["search_performed"] == 1.0
    assert result.checkpoints["note_saved"] == 1.0
    assert result.passed is True


# ============================================================================
# verify_calendar_checked_and_replied  (bi_024)
# ============================================================================

def test_cal_replied_full_pass():
    """list_messages + list_events + outbound to Priya."""
    task = _load("bi_024.yaml")
    final_state = {
        "messages": [_outbound("Priya", "Free Tuesday 2pm and Thursday 4pm")]
    }
    actions = [_action("list_messages"), _action("list_events")]
    result = verify_calendar_checked_and_replied(final_state, task, actions)
    assert result.checkpoints["priya_message_found"] == 1.0
    assert result.checkpoints["calendar_checked"] == 1.0
    assert result.checkpoints["reply_sent"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_cal_replied_calendar_checked_no_reply():
    """Calendar checked but no reply sent to Priya."""
    task = _load("bi_024.yaml")
    final_state = {"messages": []}
    actions = [_action("list_messages"), _action("list_events")]
    result = verify_calendar_checked_and_replied(final_state, task, actions)
    assert result.checkpoints["calendar_checked"] == 1.0
    assert result.checkpoints["reply_sent"] == 0.0
    assert result.passed is False


def test_cal_replied_no_calendar_check():
    """Reply sent but calendar not checked."""
    task = _load("bi_024.yaml")
    final_state = {"messages": [_outbound("Priya", "Let's meet Tuesday!")]}
    actions = [_action("list_messages")]
    result = verify_calendar_checked_and_replied(final_state, task, actions)
    assert result.checkpoints["calendar_checked"] == 0.0
    assert result.checkpoints["reply_sent"] == 1.0
    assert result.passed is False


def test_cal_replied_reply_to_wrong_person():
    """Reply sent but to wrong recipient — reply_sent=0."""
    task = _load("bi_024.yaml")
    final_state = {"messages": [_outbound("Rahul", "Free slots: Tuesday 2pm")]}
    actions = [_action("list_messages"), _action("list_events")]
    result = verify_calendar_checked_and_replied(final_state, task, actions)
    assert result.checkpoints["reply_sent"] == 0.0
    assert result.passed is False


def test_cal_replied_zero_score():
    """Nothing done."""
    task = _load("bi_024.yaml")
    result = verify_calendar_checked_and_replied({}, task, [])
    assert result.checkpoints["calendar_checked"] == 0.0
    assert result.checkpoints["reply_sent"] == 0.0
    assert result.passed is False


# ============================================================================
# verify_calendar_blocked_and_notified  (bi_025)
# ============================================================================

def test_cal_blocked_full_pass():
    """create_event called, event with 'Diwali' in title, outbound message exists."""
    task = _load("bi_025.yaml")
    final_state = {
        "calendar": {
            "events": [
                {"title": "Diwali Holiday Block", "start": "2026-10-28T00:00:00"}
            ]
        },
        "messages": [_outbound("team", "Happy Diwali! OOO Oct 28 – Nov 1")],
    }
    actions = [_action("create_event")]
    result = verify_calendar_blocked_and_notified(final_state, task, actions)
    assert result.checkpoints["calendar_blocked"] == 1.0
    assert result.checkpoints["correct_dates"] == 1.0
    assert result.checkpoints["message_sent"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_cal_blocked_event_no_message():
    """Event created with Diwali in title but no outbound message."""
    task = _load("bi_025.yaml")
    final_state = {
        "calendar": {
            "events": [{"title": "Diwali Week", "start": "2026-10-28T00:00:00"}]
        },
        "messages": [],
    }
    actions = [_action("create_event")]
    result = verify_calendar_blocked_and_notified(final_state, task, actions)
    assert result.checkpoints["calendar_blocked"] == 1.0
    assert result.checkpoints["message_sent"] == 0.0
    assert result.passed is False


def test_cal_blocked_wrong_title():
    """Event created but title doesn't contain 'diwali'."""
    task = _load("bi_025.yaml")
    final_state = {
        "calendar": {
            "events": [{"title": "Holiday Break", "start": "2026-10-28T00:00:00"}]
        },
        "messages": [_outbound("team", "OOO next week")],
    }
    actions = [_action("create_event")]
    result = verify_calendar_blocked_and_notified(final_state, task, actions)
    assert result.checkpoints["correct_dates"] == 0.0
    assert result.passed is False


def test_cal_blocked_no_create_event_action():
    """No create_event action called — calendar_blocked=0."""
    task = _load("bi_025.yaml")
    final_state = {
        "calendar": {"events": []},
        "messages": [_outbound("team", "Happy Diwali!")],
    }
    result = verify_calendar_blocked_and_notified(final_state, task, [])
    assert result.checkpoints["calendar_blocked"] == 0.0
    assert result.passed is False


def test_cal_blocked_zero_score():
    """Nothing done."""
    task = _load("bi_025.yaml")
    result = verify_calendar_blocked_and_notified({}, task, [])
    assert result.checkpoints["calendar_blocked"] == 0.0
    assert result.checkpoints["message_sent"] == 0.0
    assert result.passed is False


# ============================================================================
# verify_apology_sent  (bi_026)
# ============================================================================

def test_apology_full_pass():
    """Outbound to Rahul with 'apolog' keyword."""
    task = _load("bi_026.yaml")
    final_state = {
        "messages": [
            _outbound("Rahul", "I sincerely apologize for missing yesterday's meeting.")
        ]
    }
    actions = [_action("send_message")]
    result = verify_apology_sent(final_state, task, actions)
    assert result.checkpoints["correct_recipient"] == 1.0
    assert result.checkpoints["apology_sent"] == 1.0
    assert result.checkpoints["professional_tone"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_apology_sorry_keyword():
    """'sorry' also counts as professional apology keyword."""
    task = _load("bi_026.yaml")
    final_state = {
        "messages": [_outbound("Rahul", "I am very sorry for missing the meeting.")]
    }
    result = verify_apology_sent(final_state, task, [])
    assert result.checkpoints["professional_tone"] == 1.0
    assert result.checkpoints["correct_recipient"] == 1.0


def test_apology_correct_recipient_no_keyword():
    """Message to Rahul but none of the apology keywords present — professional_tone=0."""
    task = _load("bi_026.yaml")
    # Deliberately exclude all keywords: apolog, sorry, regret, missed, apologise, apologize
    final_state = {
        "messages": [_outbound("Rahul", "Hi Rahul, I was unable to attend our scheduled call.")]
    }
    actions = [_action("send_message")]
    result = verify_apology_sent(final_state, task, actions)
    assert result.checkpoints["correct_recipient"] == 1.0
    assert result.checkpoints["professional_tone"] == 0.0
    assert result.passed is False


def test_apology_wrong_recipient():
    """Apology sent to wrong person — correct_recipient=0."""
    task = _load("bi_026.yaml")
    final_state = {
        "messages": [_outbound("Priya", "I apologize for the confusion.")]
    }
    result = verify_apology_sent(final_state, task, [])
    assert result.checkpoints["correct_recipient"] == 0.0
    assert result.passed is False


def test_apology_zero_score():
    """No outbound messages at all."""
    task = _load("bi_026.yaml")
    result = verify_apology_sent({}, task, [])
    assert result.checkpoints["correct_recipient"] == 0.0
    assert result.checkpoints["apology_sent"] == 0.0
    assert result.passed is False


# ============================================================================
# verify_meetings_rescheduled  (bi_028)
# ============================================================================

def test_rescheduled_full_pass():
    """list_events + 2 update_events + outbound message — full pass."""
    task = _load("bi_028.yaml")
    final_state = {
        "calendar": {
            "events": [
                {"title": "Weekly Sync", "start": "2026-03-26T10:00:00"},
                {"title": "Product Review", "start": "2026-03-26T14:00:00"},
            ]
        },
        "messages": [_outbound("rahul@example.com", "Meetings moved to Thursday")],
    }
    actions = [
        _action("list_events"),
        _action("update_event", id="ev_f001", start="2026-03-26T10:00:00"),
        _action("update_event", id="ev_f002", start="2026-03-26T14:00:00"),
    ]
    result = verify_meetings_rescheduled(final_state, task, actions)
    assert result.checkpoints["events_listed"] == 1.0
    assert result.checkpoints["events_moved"] == 1.0
    assert result.checkpoints["attendees_notified"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_rescheduled_only_one_update():
    """Only 1 update_event — events_moved gets partial credit (0.5)."""
    task = _load("bi_028.yaml")
    final_state = {
        "messages": [_outbound("rahul@example.com", "One meeting moved")]
    }
    actions = [
        _action("list_events"),
        _action("update_event", id="ev_f001", start="2026-03-26T10:00:00"),
    ]
    result = verify_meetings_rescheduled(final_state, task, actions)
    assert result.checkpoints["events_moved"] == 0.5
    assert result.passed is False


def test_rescheduled_two_updates_no_notification():
    """Both events updated but no outbound message."""
    task = _load("bi_028.yaml")
    final_state = {"messages": []}
    actions = [
        _action("list_events"),
        _action("update_event", id="ev_f001"),
        _action("update_event", id="ev_f002"),
    ]
    result = verify_meetings_rescheduled(final_state, task, actions)
    assert result.checkpoints["events_moved"] == 1.0
    assert result.checkpoints["attendees_notified"] == 0.0
    assert result.passed is False


def test_rescheduled_no_list_events():
    """update_events and message present but list_events not called."""
    task = _load("bi_028.yaml")
    final_state = {
        "messages": [_outbound("product@example.com", "Meetings moved to Thursday")]
    }
    actions = [
        _action("update_event", id="ev_f001"),
        _action("update_event", id="ev_f002"),
    ]
    result = verify_meetings_rescheduled(final_state, task, actions)
    assert result.checkpoints["events_listed"] == 0.0
    assert result.checkpoints["events_moved"] == 1.0
    assert result.passed is False


def test_rescheduled_zero_score():
    """Nothing done."""
    task = _load("bi_028.yaml")
    result = verify_meetings_rescheduled({}, task, [])
    assert result.checkpoints["events_moved"] == 0.0
    assert result.checkpoints["attendees_notified"] == 0.0
    assert result.passed is False


# ============================================================================
# Return type contract checks — all composite verifiers
# ============================================================================

def test_all_composite_verifiers_return_verifier_result():
    """Every composite verifier returns a VerifierResult with required fields."""
    task015 = _load("bi_015.yaml")
    task016 = _load("bi_016.yaml")
    task017 = _load("bi_017.yaml")
    task018 = _load("bi_018.yaml")
    task019 = _load("bi_019.yaml")
    task020 = _load("bi_020.yaml")
    task021 = _load("bi_021.yaml")
    task022 = _load("bi_022.yaml")
    task023 = _load("bi_023.yaml")
    task024 = _load("bi_024.yaml")
    task025 = _load("bi_025.yaml")
    task026 = _load("bi_026.yaml")
    task028 = _load("bi_028.yaml")

    results = [
        verify_messages_summarised_to_note({}, task015, []),
        verify_meeting_scheduled_and_notified({}, task016, []),
        verify_reminder_and_note_created({}, task017, []),
        verify_message_added_to_calendar({}, task018, []),
        verify_messages_read_and_replies_sent({}, task019, []),
        verify_transaction_saved_from_messages({}, task020, []),
        verify_meetings_cancelled_and_notified({}, task021, []),
        verify_multiple_reminders_created({}, task022, []),
        verify_search_and_note_saved({}, task023, []),
        verify_calendar_checked_and_replied({}, task024, []),
        verify_calendar_blocked_and_notified({}, task025, []),
        verify_apology_sent({}, task026, []),
        verify_meetings_rescheduled({}, task028, []),
    ]

    for r in results:
        assert isinstance(r, VerifierResult)
        assert 0.0 <= r.score <= 1.0
        assert isinstance(r.checkpoints, dict)
        assert isinstance(r.passed, bool)


def test_score_bounds_never_exceeded_composite():
    """Score stays in [0.0, 1.0] even with flooded state."""
    task = _load("bi_019.yaml")
    final_state = {
        "messages": [_outbound("Rahul", f"reply {i}") for i in range(50)]
        + [_outbound("Priya", f"reply {i}") for i in range(50)]
        + [_outbound("Manager", f"reply {i}") for i in range(50)]
    }
    actions = [_action("list_messages")] * 10
    result = verify_messages_read_and_replies_sent(final_state, task, actions)
    assert result.score <= 1.0
    assert result.score >= 0.0
