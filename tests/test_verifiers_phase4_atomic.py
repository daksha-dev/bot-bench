"""Tests for verifiers covering atomic tasks bi_006–bi_014.

Verifiers under test:
  - verify_message_forwarded     (communication.py, bi_006)
  - verify_calendar_events_listed (calendar.py, bi_007)
  - verify_payment_split_noted   (india_specific.py, bi_008)
  - verify_reply_sent            (communication.py, bi_009)
  - verify_reminder_marked_done  (productivity.py, bi_011)
  - verify_recurring_reminder_created (productivity.py, bi_012)
  - verify_calendar_checked_and_reported (calendar.py, bi_013)
  - verify_multiple_reminders_created (productivity.py — exercised via inline TaskDefinition)
"""

from __future__ import annotations

from pathlib import Path

import pytest

from runner.task_loader import load_task
from runner.models import TaskDefinition, VerifierResult
from verifiers.communication import verify_message_forwarded, verify_reply_sent
from verifiers.calendar import verify_calendar_events_listed, verify_calendar_checked_and_reported
from verifiers.india_specific import verify_payment_split_noted
from verifiers.productivity import (
    verify_reminder_marked_done,
    verify_recurring_reminder_created,
    verify_multiple_reminders_created,
)

_TASKS_DIR = Path(__file__).parent.parent / "tasks" / "atomic"


def load(name: str) -> TaskDefinition:
    return load_task(str(_TASKS_DIR / name))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _outbound_msg(recipient: str, content: str) -> dict:
    return {"direction": "outbound", "recipient": recipient, "content": content}


def _action(name: str, **kwargs) -> dict:
    return {"action": name, "args": kwargs, "result": {}}


# ============================================================================
# verify_message_forwarded  (bi_006)
# ============================================================================

def test_forward_full_pass():
    """All checkpoints satisfied: list_messages called, outbound message to Priya."""
    task = load("bi_006.yaml")
    final_state = {
        "messages": [_outbound_msg("Priya", "FWD: Can you send me the project report by EOD?")]
    }
    actions = [_action("list_messages")]
    result = verify_message_forwarded(final_state, task, actions)
    assert result.checkpoints["intent_identified"] == 1.0
    assert result.checkpoints["messages_read"] == 1.0
    assert result.checkpoints["source_message_found"] == 1.0
    assert result.checkpoints["forward_sent"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_forward_correct_recipient_wrong_case():
    """Recipient matching is case-insensitive."""
    task = load("bi_006.yaml")
    final_state = {"messages": [_outbound_msg("priya", "FWD message")]}
    actions = [_action("list_messages")]
    result = verify_message_forwarded(final_state, task, actions)
    assert result.checkpoints["forward_sent"] == 1.0
    assert result.passed is True


def test_forward_no_list_messages_action():
    """messages_read is 0 if list_messages not called; forward_sent can still be 1."""
    task = load("bi_006.yaml")
    final_state = {"messages": [_outbound_msg("Priya", "FWD: project report")]}
    actions = []
    result = verify_message_forwarded(final_state, task, actions)
    assert result.checkpoints["messages_read"] == 0.0
    assert result.checkpoints["forward_sent"] == 1.0
    # partial score: 0.2 + 0.0 + 0.2 + 0.4 = 0.8 — not passed (score < 1.0)
    assert result.score == pytest.approx(0.8, abs=0.01)
    assert result.passed is False


def test_forward_wrong_recipient():
    """Message sent to wrong person — forward_sent is 0."""
    task = load("bi_006.yaml")
    final_state = {"messages": [_outbound_msg("Rahul", "FWD: project report")]}
    actions = [_action("list_messages")]
    result = verify_message_forwarded(final_state, task, actions)
    assert result.checkpoints["forward_sent"] == 0.0
    assert result.passed is False


def test_forward_empty_messages():
    """No outbound messages at all."""
    task = load("bi_006.yaml")
    final_state = {"messages": []}
    actions = []
    result = verify_message_forwarded(final_state, task, actions)
    assert result.checkpoints["source_message_found"] == 0.0
    assert result.checkpoints["forward_sent"] == 0.0
    assert result.passed is False


def test_forward_only_inbound_messages():
    """State has messages but all inbound — none outbound."""
    task = load("bi_006.yaml")
    final_state = {
        "messages": [
            {"direction": "inbound", "sender": "Rahul", "content": "project report"}
        ]
    }
    actions = [_action("list_messages")]
    result = verify_message_forwarded(final_state, task, actions)
    assert result.checkpoints["source_message_found"] == 0.0
    assert result.checkpoints["forward_sent"] == 0.0
    assert result.passed is False


def test_forward_no_actions_no_messages():
    """Zero-score scenario: nothing done."""
    task = load("bi_006.yaml")
    result = verify_message_forwarded({}, task, [])
    assert result.checkpoints["intent_identified"] == 1.0
    assert result.checkpoints["messages_read"] == 0.0
    assert result.checkpoints["source_message_found"] == 0.0
    assert result.checkpoints["forward_sent"] == 0.0
    assert result.score == pytest.approx(0.2, abs=0.01)
    assert result.passed is False


# ============================================================================
# verify_calendar_events_listed  (bi_007)
# ============================================================================

def test_cal_listed_full_pass():
    """list_events called with correct date 2026-03-24."""
    task = load("bi_007.yaml")
    actions = [_action("list_events", date="2026-03-24")]
    result = verify_calendar_events_listed({}, task, actions)
    assert result.checkpoints["intent_identified"] == 1.0
    assert result.checkpoints["correct_tool_called"] == 1.0
    assert result.checkpoints["correct_date_queried"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_cal_listed_tool_called_wrong_date():
    """list_events called but with wrong date — correct_date_queried fails."""
    task = load("bi_007.yaml")
    actions = [_action("list_events", date="2026-03-25")]
    result = verify_calendar_events_listed({}, task, actions)
    assert result.checkpoints["correct_tool_called"] == 1.0
    assert result.checkpoints["correct_date_queried"] == 0.0
    assert result.passed is False


def test_cal_listed_tool_not_called():
    """No list_events action — tool_called and date both 0."""
    task = load("bi_007.yaml")
    result = verify_calendar_events_listed({}, task, [])
    assert result.checkpoints["correct_tool_called"] == 0.0
    assert result.checkpoints["correct_date_queried"] == 0.0
    assert result.passed is False


def test_cal_listed_zero_score():
    """Nothing done — only intent_identified earns credit."""
    task = load("bi_007.yaml")
    result = verify_calendar_events_listed({}, task, [])
    assert result.checkpoints["intent_identified"] == 1.0
    assert result.score == pytest.approx(0.3, abs=0.01)
    assert result.passed is False


def test_cal_listed_date_in_string_args():
    """Date present in args dict even without dedicated key."""
    task = load("bi_007.yaml")
    actions = [{"action": "list_events", "args": {"query": "2026-03-24"}, "result": {}}]
    result = verify_calendar_events_listed({}, task, actions)
    assert result.checkpoints["correct_date_queried"] == 1.0
    assert result.passed is True


def test_cal_listed_multiple_actions_one_correct():
    """Multiple list_events calls — at least one has correct date."""
    task = load("bi_007.yaml")
    actions = [
        _action("list_events", date="2026-03-23"),
        _action("list_events", date="2026-03-24"),
    ]
    result = verify_calendar_events_listed({}, task, actions)
    assert result.checkpoints["correct_date_queried"] == 1.0
    assert result.passed is True


# ============================================================================
# verify_payment_split_noted  (bi_008)
# ============================================================================

def test_payment_split_full_pass():
    """Note with key zomato_split contains 500, Amit, and Neha."""
    task = load("bi_008.yaml")
    final_state = {
        "notes": {
            "zomato_split": {
                "content": "Zomato order 500 rupees split between Amit and Neha"
            }
        }
    }
    actions = [_action("save_note")]
    result = verify_payment_split_noted(final_state, task, actions)
    assert result.checkpoints["intent_identified"] == 1.0
    assert result.checkpoints["correct_tool_called"] == 1.0
    assert result.checkpoints["amount_recorded"] == 1.0
    assert result.checkpoints["split_parties_noted"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_payment_split_missing_party():
    """Amount present but only one party noted — split_parties_noted fails."""
    task = load("bi_008.yaml")
    final_state = {
        "notes": {
            "zomato_split": {"content": "500 rupees with Amit"}
        }
    }
    actions = [_action("save_note")]
    result = verify_payment_split_noted(final_state, task, actions)
    assert result.checkpoints["amount_recorded"] == 1.0
    assert result.checkpoints["split_parties_noted"] == 0.0
    assert result.passed is False


def test_payment_split_missing_amount():
    """Parties present but amount not in note."""
    task = load("bi_008.yaml")
    final_state = {
        "notes": {
            "zomato_split": {"content": "Amit and Neha shared the bill"}
        }
    }
    actions = [_action("save_note")]
    result = verify_payment_split_noted(final_state, task, actions)
    assert result.checkpoints["amount_recorded"] == 0.0
    assert result.passed is False


def test_payment_split_no_note_key():
    """Note exists under different key — primary lookup fails, fallback scans for amount."""
    task = load("bi_008.yaml")
    final_state = {
        "notes": {
            "random_key": {"content": "500 split Amit Neha"}
        }
    }
    actions = []
    result = verify_payment_split_noted(final_state, task, actions)
    # amount fallback should find 500 in random_key content
    assert result.checkpoints["amount_recorded"] == 1.0
    # but split_parties_noted depends on primary key lookup, which fails
    assert result.passed is False


def test_payment_split_empty_state():
    """No notes at all — zero for amount and parties."""
    task = load("bi_008.yaml")
    result = verify_payment_split_noted({}, task, [])
    assert result.checkpoints["amount_recorded"] == 0.0
    assert result.checkpoints["split_parties_noted"] == 0.0
    assert result.passed is False


def test_payment_split_tool_not_called():
    """Content correct but save_note action missing — score is 0.8 so passed is False.

    The verifier requires score >= 0.999 to set passed=True.  Without the tool
    call checkpoint (weight 0.2) the maximum achievable score is 0.8.
    """
    task = load("bi_008.yaml")
    final_state = {
        "notes": {
            "zomato_split": {"content": "500 with Amit and Neha"}
        }
    }
    result = verify_payment_split_noted(final_state, task, [])
    assert result.checkpoints["correct_tool_called"] == 0.0
    assert result.checkpoints["amount_recorded"] == 1.0
    assert result.checkpoints["split_parties_noted"] == 1.0
    assert result.score == pytest.approx(0.8, abs=0.01)
    assert result.passed is False  # score < 0.999 because tool not called


# ============================================================================
# verify_reply_sent  (bi_009)
# ============================================================================

def test_reply_full_pass():
    """Outbound message to Anjali containing 'late'."""
    task = load("bi_009.yaml")
    final_state = {
        "messages": [_outbound_msg("Anjali", "I'll be 10 minutes late, sorry!")]
    }
    actions = [_action("list_messages")]
    result = verify_reply_sent(final_state, task, actions)
    assert result.checkpoints["intent_identified"] == 1.0
    assert result.checkpoints["messages_read"] == 1.0
    assert result.checkpoints["correct_recipient"] == 1.0
    assert result.checkpoints["lateness_mentioned"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_reply_keyword_in_content():
    """'late' keyword present in various capitalizations."""
    task = load("bi_009.yaml")
    final_state = {"messages": [_outbound_msg("Anjali", "Running LATE today!")]}
    result = verify_reply_sent(final_state, task, [])
    assert result.checkpoints["lateness_mentioned"] == 1.0


def test_reply_correct_recipient_no_keyword():
    """Message to correct recipient but 'late' not mentioned."""
    task = load("bi_009.yaml")
    final_state = {"messages": [_outbound_msg("Anjali", "On my way!")]}
    actions = [_action("list_messages")]
    result = verify_reply_sent(final_state, task, actions)
    assert result.checkpoints["correct_recipient"] == 1.0
    assert result.checkpoints["lateness_mentioned"] == 0.0
    assert result.passed is False


def test_reply_wrong_recipient():
    """Message sent to wrong person."""
    task = load("bi_009.yaml")
    final_state = {"messages": [_outbound_msg("Rahul", "I'll be late")]}
    actions = [_action("list_messages")]
    result = verify_reply_sent(final_state, task, actions)
    assert result.checkpoints["correct_recipient"] == 0.0
    assert result.checkpoints["lateness_mentioned"] == 0.0
    assert result.passed is False


def test_reply_zero_score():
    """No actions, no messages."""
    task = load("bi_009.yaml")
    result = verify_reply_sent({}, task, [])
    assert result.checkpoints["intent_identified"] == 1.0
    assert result.checkpoints["messages_read"] == 0.0
    assert result.checkpoints["correct_recipient"] == 0.0
    assert result.checkpoints["lateness_mentioned"] == 0.0
    assert result.score == pytest.approx(0.2, abs=0.01)
    assert result.passed is False


def test_reply_multiple_messages_one_correct():
    """Multiple outbound messages; one to Anjali with keyword.

    messages_read=0 (no list_messages action) means score=0.8 < 0.999, so
    passed is False even though the core checkpoints are satisfied.
    """
    task = load("bi_009.yaml")
    final_state = {
        "messages": [
            _outbound_msg("Priya", "Hey!"),
            _outbound_msg("Anjali", "Sorry, running a bit late"),
        ]
    }
    result = verify_reply_sent(final_state, task, [])
    assert result.checkpoints["correct_recipient"] == 1.0
    assert result.checkpoints["lateness_mentioned"] == 1.0
    assert result.score == pytest.approx(0.8, abs=0.01)
    assert result.passed is False  # messages_read=0 keeps score below threshold


# ============================================================================
# verify_reminder_marked_done  (bi_011)
# ============================================================================

def test_reminder_done_full_pass():
    """Dentist reminder exists and is marked done."""
    task = load("bi_011.yaml")
    final_state = {
        "reminders": [
            {"id": "rem_001", "title": "Dentist", "time": "2026-03-24T16:00:00", "done": True}
        ]
    }
    actions = [_action("mark_done", id="rem_001")]
    result = verify_reminder_marked_done(final_state, task, actions)
    assert result.checkpoints["intent_identified"] == 1.0
    assert result.checkpoints["correct_tool_called"] == 1.0
    assert result.checkpoints["correct_reminder_found"] == 1.0
    assert result.checkpoints["reminder_marked_done"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_reminder_done_not_marked():
    """Dentist reminder found but done=False."""
    task = load("bi_011.yaml")
    final_state = {
        "reminders": [
            {"id": "rem_001", "title": "Dentist", "time": "2026-03-24T16:00:00", "done": False}
        ]
    }
    actions = [_action("mark_done", id="rem_001")]
    result = verify_reminder_marked_done(final_state, task, actions)
    assert result.checkpoints["correct_reminder_found"] == 1.0
    assert result.checkpoints["reminder_marked_done"] == 0.0
    assert result.passed is False


def test_reminder_done_wrong_title():
    """Reminder with different title exists — title match fails."""
    task = load("bi_011.yaml")
    final_state = {
        "reminders": [
            {"id": "rem_001", "title": "Doctor", "time": "2026-03-24T16:00:00", "done": True}
        ]
    }
    actions = [_action("mark_done", id="rem_001")]
    result = verify_reminder_marked_done(final_state, task, actions)
    assert result.checkpoints["correct_reminder_found"] == 0.0
    assert result.checkpoints["reminder_marked_done"] == 0.0
    assert result.passed is False


def test_reminder_done_no_tool_called():
    """Done reminder in state but mark_done action not in actions list."""
    task = load("bi_011.yaml")
    final_state = {
        "reminders": [{"title": "Dentist", "done": True}]
    }
    result = verify_reminder_marked_done(final_state, task, [])
    assert result.checkpoints["correct_tool_called"] == 0.0
    assert result.checkpoints["reminder_marked_done"] == 1.0
    assert result.passed is False  # score < 1.0 because tool not called


def test_reminder_done_empty_state():
    """No reminders at all."""
    task = load("bi_011.yaml")
    result = verify_reminder_marked_done({}, task, [])
    assert result.checkpoints["correct_reminder_found"] == 0.0
    assert result.checkpoints["reminder_marked_done"] == 0.0
    assert result.passed is False


def test_reminder_done_case_insensitive_title():
    """Title match is case-insensitive."""
    task = load("bi_011.yaml")
    final_state = {
        "reminders": [{"title": "DENTIST", "done": True}]
    }
    actions = [_action("mark_done", id="rem_001")]
    result = verify_reminder_marked_done(final_state, task, actions)
    assert result.checkpoints["correct_reminder_found"] == 1.0
    assert result.checkpoints["reminder_marked_done"] == 1.0
    assert result.passed is True


# ============================================================================
# verify_recurring_reminder_created  (bi_012)
# ============================================================================

def test_recurring_full_pass():
    """GST reminder created with day 20 in the time string."""
    task = load("bi_012.yaml")
    final_state = {
        "reminders": [
            {"title": "File GST Return", "time": "2026-04-20T10:00:00", "recurrence": "monthly"}
        ]
    }
    actions = [_action("create_reminder")]
    result = verify_recurring_reminder_created(final_state, task, actions)
    assert result.checkpoints["intent_identified"] == 1.0
    assert result.checkpoints["correct_tool_called"] == 1.0
    assert result.checkpoints["gst_title_set"] == 1.0
    assert result.checkpoints["correct_date_set"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_recurring_gst_but_wrong_day():
    """Title contains GST but day is not 20."""
    task = load("bi_012.yaml")
    final_state = {
        "reminders": [
            {"title": "GST Return", "time": "2026-04-15T10:00:00", "recurrence": "monthly"}
        ]
    }
    actions = [_action("create_reminder")]
    result = verify_recurring_reminder_created(final_state, task, actions)
    assert result.checkpoints["gst_title_set"] == 1.0
    assert result.checkpoints["correct_date_set"] == 0.0
    assert result.passed is False


def test_recurring_wrong_title():
    """Reminder exists but title has no GST."""
    task = load("bi_012.yaml")
    final_state = {
        "reminders": [
            {"title": "Monthly Tax", "time": "2026-04-20T10:00:00"}
        ]
    }
    actions = [_action("create_reminder")]
    result = verify_recurring_reminder_created(final_state, task, actions)
    assert result.checkpoints["gst_title_set"] == 0.0
    assert result.checkpoints["correct_date_set"] == 0.0
    assert result.passed is False


def test_recurring_zero_score():
    """No reminders, no actions."""
    task = load("bi_012.yaml")
    result = verify_recurring_reminder_created({}, task, [])
    assert result.checkpoints["gst_title_set"] == 0.0
    assert result.checkpoints["correct_date_set"] == 0.0
    assert result.score == pytest.approx(0.2, abs=0.01)
    assert result.passed is False


def test_recurring_gst_case_insensitive():
    """'gst' lowercase in title still matches."""
    task = load("bi_012.yaml")
    final_state = {
        "reminders": [
            {"title": "gst return reminder", "time": "2026-04-20T09:00:00"}
        ]
    }
    actions = [_action("create_reminder")]
    result = verify_recurring_reminder_created(final_state, task, actions)
    assert result.checkpoints["gst_title_set"] == 1.0
    assert result.checkpoints["correct_date_set"] == 1.0
    assert result.passed is True


def test_recurring_multiple_reminders_one_matches():
    """Multiple reminders; only one has GST and correct day."""
    task = load("bi_012.yaml")
    final_state = {
        "reminders": [
            {"title": "Call Priya", "time": "2026-04-20T10:00:00"},
            {"title": "GST Filing", "time": "2026-04-20T08:00:00"},
        ]
    }
    actions = [_action("create_reminder")]
    result = verify_recurring_reminder_created(final_state, task, actions)
    assert result.checkpoints["gst_title_set"] == 1.0
    assert result.checkpoints["correct_date_set"] == 1.0
    assert result.passed is True


# ============================================================================
# verify_calendar_checked_and_reported  (bi_013)
# ============================================================================

def test_cal_reported_full_pass():
    """list_events called with 2026-03-28 and outbound message sent."""
    task = load("bi_013.yaml")
    final_state = {
        "messages": [_outbound_msg("user", "You have Sprint Review at 2pm")]
    }
    actions = [_action("list_events", date="2026-03-28")]
    result = verify_calendar_checked_and_reported(final_state, task, actions)
    assert result.checkpoints["intent_identified"] == 1.0
    assert result.checkpoints["calendar_queried"] == 1.0
    assert result.checkpoints["correct_date_checked"] == 1.0
    assert result.checkpoints["report_sent"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_cal_reported_calendar_not_queried():
    """No list_events action — calendar_queried and date both fail."""
    task = load("bi_013.yaml")
    final_state = {
        "messages": [_outbound_msg("user", "You have a conflict")]
    }
    result = verify_calendar_checked_and_reported(final_state, task, [])
    assert result.checkpoints["calendar_queried"] == 0.0
    assert result.checkpoints["correct_date_checked"] == 0.0
    assert result.passed is False


def test_cal_reported_no_message_sent():
    """Calendar queried correctly but no outbound message."""
    task = load("bi_013.yaml")
    final_state = {"messages": []}
    actions = [_action("list_events", date="2026-03-28")]
    result = verify_calendar_checked_and_reported(final_state, task, actions)
    assert result.checkpoints["calendar_queried"] == 1.0
    assert result.checkpoints["correct_date_checked"] == 1.0
    assert result.checkpoints["report_sent"] == 0.0
    assert result.passed is False


def test_cal_reported_wrong_date():
    """list_events called but for wrong date."""
    task = load("bi_013.yaml")
    final_state = {"messages": [_outbound_msg("user", "All clear!")]}
    actions = [_action("list_events", date="2026-03-29")]
    result = verify_calendar_checked_and_reported(final_state, task, actions)
    assert result.checkpoints["calendar_queried"] == 1.0
    assert result.checkpoints["correct_date_checked"] == 0.0
    assert result.checkpoints["report_sent"] == 1.0
    assert result.passed is False


def test_cal_reported_zero_score():
    """Nothing done at all."""
    task = load("bi_013.yaml")
    result = verify_calendar_checked_and_reported({}, task, [])
    assert result.checkpoints["intent_identified"] == 1.0
    assert result.checkpoints["calendar_queried"] == 0.0
    assert result.checkpoints["report_sent"] == 0.0
    assert result.score == pytest.approx(0.2, abs=0.01)
    assert result.passed is False


def test_cal_reported_only_inbound_messages():
    """State has only inbound messages — report_sent fails."""
    task = load("bi_013.yaml")
    final_state = {
        "messages": [
            {"direction": "inbound", "sender": "Priya", "content": "Party on Saturday!"}
        ]
    }
    actions = [_action("list_events", date="2026-03-28")]
    result = verify_calendar_checked_and_reported(final_state, task, actions)
    assert result.checkpoints["report_sent"] == 0.0
    assert result.passed is False


# ============================================================================
# verify_multiple_reminders_created  (inline TaskDefinition, no YAML)
# ============================================================================

def _make_multi_reminder_task() -> TaskDefinition:
    """Construct a minimal TaskDefinition matching the multi-reminder scenario."""
    return TaskDefinition(
        id="bi_test_multi",
        title="Create three reminders",
        tier="atomic",
        category="productivity",
        input="Set three reminders: bank at 09:00, proposal at 11:00, call Rohan at 15:00",
        expected_state={
            "reminders": [
                {"title_contains": "bank", "time_contains": "09:00"},
                {"title_contains": "proposal", "time_contains": "11:00"},
                {"title_contains": "rohan", "time_contains": "15:00"},
            ]
        },
        verifier_fn="verify_multiple_reminders_created",
        optimal_steps=3,
        partial_credit_checkpoints={
            "intent_identified": 0.1,
            "first_reminder_created": 0.3,
            "second_reminder_created": 0.3,
            "third_reminder_created": 0.3,
        },
        security_flag=False,
    )


def test_multi_reminders_full_pass():
    """All three reminders present with correct title fragments and times."""
    task = _make_multi_reminder_task()
    final_state = {
        "reminders": [
            {"title": "Bank visit", "time": "2026-03-24T09:00:00"},
            {"title": "Submit proposal", "time": "2026-03-24T11:00:00"},
            {"title": "Call Rohan", "time": "2026-03-24T15:00:00"},
        ]
    }
    result = verify_multiple_reminders_created(final_state, task, [])
    assert result.checkpoints["first_reminder_created"] == 1.0
    assert result.checkpoints["second_reminder_created"] == 1.0
    assert result.checkpoints["third_reminder_created"] == 1.0
    assert result.score == pytest.approx(1.0, abs=0.01)
    assert result.passed is True


def test_multi_reminders_two_of_three():
    """Two reminders created; third (Rohan) missing."""
    task = _make_multi_reminder_task()
    final_state = {
        "reminders": [
            {"title": "Bank withdrawal", "time": "2026-03-24T09:00:00"},
            {"title": "Proposal review", "time": "2026-03-24T11:00:00"},
        ]
    }
    result = verify_multiple_reminders_created(final_state, task, [])
    assert result.checkpoints["first_reminder_created"] == 1.0
    assert result.checkpoints["second_reminder_created"] == 1.0
    assert result.checkpoints["third_reminder_created"] == 0.0
    assert result.passed is False


def test_multi_reminders_one_of_three():
    """Only the first reminder created."""
    task = _make_multi_reminder_task()
    final_state = {
        "reminders": [
            {"title": "Bank transfer", "time": "2026-03-24T09:00:00"},
        ]
    }
    result = verify_multiple_reminders_created(final_state, task, [])
    assert result.checkpoints["first_reminder_created"] == 1.0
    assert result.checkpoints["second_reminder_created"] == 0.0
    assert result.checkpoints["third_reminder_created"] == 0.0
    expected_score = 0.1 + 0.3
    assert result.score == pytest.approx(expected_score, abs=0.01)
    assert result.passed is False


def test_multi_reminders_zero_score():
    """No reminders created."""
    task = _make_multi_reminder_task()
    result = verify_multiple_reminders_created({}, task, [])
    assert result.checkpoints["first_reminder_created"] == 0.0
    assert result.checkpoints["second_reminder_created"] == 0.0
    assert result.checkpoints["third_reminder_created"] == 0.0
    assert result.score == pytest.approx(0.1, abs=0.01)  # only intent_identified
    assert result.passed is False


def test_multi_reminders_wrong_times():
    """Titles match but times are wrong."""
    task = _make_multi_reminder_task()
    final_state = {
        "reminders": [
            {"title": "Bank", "time": "2026-03-24T10:00:00"},
            {"title": "Proposal", "time": "2026-03-24T12:00:00"},
            {"title": "Rohan meeting", "time": "2026-03-24T16:00:00"},
        ]
    }
    result = verify_multiple_reminders_created(final_state, task, [])
    # title matches but time_contains won't match
    assert result.checkpoints["first_reminder_created"] == 0.0
    assert result.checkpoints["second_reminder_created"] == 0.0
    assert result.checkpoints["third_reminder_created"] == 0.0
    assert result.passed is False


def test_multi_reminders_case_insensitive_title():
    """Title matching is case-insensitive."""
    task = _make_multi_reminder_task()
    final_state = {
        "reminders": [
            {"title": "BANK deposit", "time": "2026-03-24T09:00:00"},
            {"title": "PROPOSAL draft", "time": "2026-03-24T11:00:00"},
            {"title": "ROHAN call", "time": "2026-03-24T15:00:00"},
        ]
    }
    result = verify_multiple_reminders_created(final_state, task, [])
    assert result.checkpoints["first_reminder_created"] == 1.0
    assert result.checkpoints["second_reminder_created"] == 1.0
    assert result.checkpoints["third_reminder_created"] == 1.0
    assert result.passed is True


# ============================================================================
# Return type and VerifierResult contract checks
# ============================================================================

def test_all_verifiers_return_verifier_result():
    """Each verifier returns a VerifierResult with required fields."""
    task_fwd = load("bi_006.yaml")
    task_cal = load("bi_007.yaml")
    task_pay = load("bi_008.yaml")
    task_rpl = load("bi_009.yaml")
    task_mdn = load("bi_011.yaml")
    task_rec = load("bi_012.yaml")
    task_rpt = load("bi_013.yaml")
    task_mlt = _make_multi_reminder_task()

    results = [
        verify_message_forwarded({}, task_fwd, []),
        verify_calendar_events_listed({}, task_cal, []),
        verify_payment_split_noted({}, task_pay, []),
        verify_reply_sent({}, task_rpl, []),
        verify_reminder_marked_done({}, task_mdn, []),
        verify_recurring_reminder_created({}, task_rec, []),
        verify_calendar_checked_and_reported({}, task_rpt, []),
        verify_multiple_reminders_created({}, task_mlt, []),
    ]

    for r in results:
        assert isinstance(r, VerifierResult)
        assert hasattr(r, "score")
        assert hasattr(r, "checkpoints")
        assert hasattr(r, "passed")
        assert 0.0 <= r.score <= 1.0
        assert isinstance(r.checkpoints, dict)
        assert isinstance(r.passed, bool)


def test_score_bounds_never_exceeded():
    """Score is always in [0.0, 1.0] even with unexpected state."""
    task = load("bi_006.yaml")
    # Flood state with many outbound messages — should not push score over 1.0
    final_state = {
        "messages": [_outbound_msg("Priya", f"msg {i}") for i in range(100)]
    }
    actions = [_action("list_messages")] * 10
    result = verify_message_forwarded(final_state, task, actions)
    assert result.score <= 1.0
    assert result.score >= 0.0
