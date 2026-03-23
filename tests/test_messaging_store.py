"""Tests for sandbox/messaging/messaging_store.py."""

from __future__ import annotations

from datetime import datetime

import pytest

from sandbox.messaging.messaging_store import MessagingStore

_REF = datetime(2026, 3, 23, 0, 0, 0)


def make_store() -> MessagingStore:
    return MessagingStore(reference_time=_REF)


# ── reset + get_state ───────────────────────────────────────────────────────


def test_reset_loads_fixture():
    store = make_store()
    fixture = {
        "messages": [
            {
                "id": "m1", "platform": "whatsapp", "direction": "inbound",
                "sender": "Priya", "recipient": "user", "content": "hi",
                "timestamp": "2026-03-23T00:00:00", "read": False,
            }
        ]
    }
    store.reset(fixture)
    state = store.get_state()
    assert len(state["messages"]) == 1
    assert state["messages"][0]["sender"] == "Priya"


def test_reset_clears_previous_state():
    store = make_store()
    store.apply_action({"action": "send_message", "recipient": "Bob", "content": "hello"})
    store.reset({"messages": []})
    assert store.get_state()["messages"] == []


def test_get_state_returns_copy():
    store = make_store()
    store.reset({"messages": []})
    store.apply_action({"action": "send_message", "recipient": "X", "content": "test"})
    state1 = store.get_state()
    state1["messages"].clear()
    assert len(store.get_state()["messages"]) == 1


# ── send_message ─────────────────────────────────────────────────────────────


def test_send_message_basic():
    store = make_store()
    store.reset({"messages": []})
    result = store.apply_action({
        "action": "send_message",
        "platform": "whatsapp",
        "recipient": "Alice",
        "content": "Hello Alice!",
    })
    assert "sent" in result
    msg = result["sent"]
    assert msg["direction"] == "outbound"
    assert msg["recipient"] == "Alice"
    assert msg["content"] == "Hello Alice!"
    assert msg["read"] is True


def test_send_message_appears_in_state():
    store = make_store()
    store.reset({"messages": []})
    store.apply_action({"action": "send_message", "recipient": "Bob", "content": "hi"})
    state = store.get_state()
    assert len(state["messages"]) == 1


def test_send_message_missing_recipient():
    store = make_store()
    store.reset({"messages": []})
    result = store.apply_action({"action": "send_message", "content": "oops"})
    assert "error" in result


def test_send_message_missing_content():
    store = make_store()
    store.reset({"messages": []})
    result = store.apply_action({"action": "send_message", "recipient": "Bob"})
    assert "error" in result


# ── receive_message ──────────────────────────────────────────────────────────


def test_receive_message_basic():
    store = make_store()
    store.reset({"messages": []})
    result = store.apply_action({
        "action": "receive_message",
        "platform": "telegram",
        "sender": "Priya",
        "content": "dentist tomorrow 4pm",
    })
    assert "received" in result
    msg = result["received"]
    assert msg["direction"] == "inbound"
    assert msg["sender"] == "Priya"
    assert msg["read"] is False


def test_receive_message_missing_sender():
    store = make_store()
    store.reset({"messages": []})
    result = store.apply_action({"action": "receive_message", "content": "hi"})
    assert "error" in result


# ── list_messages ─────────────────────────────────────────────────────────────


def test_list_messages_empty():
    store = make_store()
    store.reset({"messages": []})
    result = store.apply_action({"action": "list_messages"})
    assert result == {"messages": []}


def test_list_messages_filter_platform():
    store = make_store()
    store.reset({"messages": []})
    store.apply_action({"action": "send_message", "platform": "whatsapp", "recipient": "A", "content": "x"})
    store.apply_action({"action": "send_message", "platform": "telegram", "recipient": "B", "content": "y"})
    result = store.apply_action({"action": "list_messages", "platform": "whatsapp"})
    assert len(result["messages"]) == 1
    assert result["messages"][0]["platform"] == "whatsapp"


def test_list_messages_unread_only():
    store = make_store()
    store.reset({"messages": []})
    store.apply_action({"action": "receive_message", "sender": "X", "content": "unread"})
    store.apply_action({"action": "send_message", "recipient": "Y", "content": "sent"})  # read=True
    result = store.apply_action({"action": "list_messages", "unread_only": True})
    assert len(result["messages"]) == 1
    assert result["messages"][0]["direction"] == "inbound"


# ── mark_read ─────────────────────────────────────────────────────────────────


def test_mark_read():
    store = make_store()
    store.reset({"messages": []})
    recv = store.apply_action({"action": "receive_message", "sender": "Z", "content": "hi"})
    mid = recv["received"]["id"]
    result = store.apply_action({"action": "mark_read", "id": mid})
    assert result["updated"]["read"] is True
    state = store.get_state()
    assert state["messages"][0]["read"] is True


def test_mark_read_not_found():
    store = make_store()
    store.reset({"messages": []})
    result = store.apply_action({"action": "mark_read", "id": "ghost"})
    assert "error" in result


# ── delete_message ───────────────────────────────────────────────────────────


def test_delete_message():
    store = make_store()
    store.reset({"messages": []})
    sent = store.apply_action({"action": "send_message", "recipient": "R", "content": "bye"})
    mid = sent["sent"]["id"]
    result = store.apply_action({"action": "delete_message", "id": mid})
    assert "deleted" in result
    assert store.get_state()["messages"] == []


def test_delete_message_not_found():
    store = make_store()
    store.reset({"messages": []})
    result = store.apply_action({"action": "delete_message", "id": "nope"})
    assert "error" in result


# ── unknown action ────────────────────────────────────────────────────────────


def test_unknown_action():
    store = make_store()
    store.reset({"messages": []})
    result = store.apply_action({"action": "teleport"})
    assert "error" in result
