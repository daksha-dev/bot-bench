"""Tests for sandbox/notes/note_store.py."""

from __future__ import annotations

from datetime import datetime

import pytest

from sandbox.notes.note_store import NoteStore

_REF = datetime(2026, 3, 23, 0, 0, 0)


def make_store() -> NoteStore:
    return NoteStore(reference_time=_REF)


# ── reset + get_state ───────────────────────────────────────────────────────


def test_reset_loads_fixture():
    store = make_store()
    fixture = {
        "notes": {
            "arjun_birthday": {
                "content": "April 12",
                "tags": ["birthday"],
                "created_at": "2026-03-23T00:00:00",
                "updated_at": "2026-03-23T00:00:00",
            }
        }
    }
    store.reset(fixture)
    state = store.get_state()
    assert "arjun_birthday" in state["notes"]
    assert state["notes"]["arjun_birthday"]["content"] == "April 12"


def test_reset_clears_previous():
    store = make_store()
    store.apply_action({"action": "save_note", "key": "old", "content": "stuff"})
    store.reset({"notes": {}})
    assert store.get_state()["notes"] == {}


def test_get_state_returns_copy():
    store = make_store()
    store.reset({"notes": {}})
    store.apply_action({"action": "save_note", "key": "k", "content": "v"})
    s = store.get_state()
    del s["notes"]["k"]
    assert "k" in store.get_state()["notes"]


# ── save_note ─────────────────────────────────────────────────────────────────


def test_save_note_basic():
    store = make_store()
    store.reset({"notes": {}})
    result = store.apply_action({
        "action": "save_note",
        "key": "arjun_birthday",
        "content": "April 12",
        "tags": ["birthday", "personal"],
    })
    assert "saved" in result
    saved = result["saved"]
    assert saved["key"] == "arjun_birthday"
    assert saved["content"] == "April 12"
    assert "birthday" in saved["tags"]


def test_save_note_appears_in_state():
    store = make_store()
    store.reset({"notes": {}})
    store.apply_action({"action": "save_note", "key": "x", "content": "y"})
    assert "x" in store.get_state()["notes"]


def test_save_note_missing_key():
    store = make_store()
    store.reset({"notes": {}})
    result = store.apply_action({"action": "save_note", "content": "oops"})
    assert "error" in result


def test_save_note_missing_content():
    store = make_store()
    store.reset({"notes": {}})
    result = store.apply_action({"action": "save_note", "key": "k"})
    assert "error" in result


def test_save_note_duplicate_key_rejected():
    store = make_store()
    store.reset({"notes": {}})
    store.apply_action({"action": "save_note", "key": "k", "content": "v1"})
    result = store.apply_action({"action": "save_note", "key": "k", "content": "v2"})
    assert "error" in result


# ── get_note ──────────────────────────────────────────────────────────────────


def test_get_note():
    store = make_store()
    store.reset({"notes": {}})
    store.apply_action({"action": "save_note", "key": "meeting", "content": "10am"})
    result = store.apply_action({"action": "get_note", "key": "meeting"})
    assert result["note"]["content"] == "10am"
    assert result["note"]["key"] == "meeting"


def test_get_note_not_found():
    store = make_store()
    store.reset({"notes": {}})
    result = store.apply_action({"action": "get_note", "key": "ghost"})
    assert "error" in result


# ── list_notes ────────────────────────────────────────────────────────────────


def test_list_notes_all():
    store = make_store()
    store.reset({"notes": {}})
    store.apply_action({"action": "save_note", "key": "a", "content": "1"})
    store.apply_action({"action": "save_note", "key": "b", "content": "2"})
    result = store.apply_action({"action": "list_notes"})
    assert len(result["notes"]) == 2


def test_list_notes_filter_by_tag():
    store = make_store()
    store.reset({"notes": {}})
    store.apply_action({"action": "save_note", "key": "a", "content": "1", "tags": ["work"]})
    store.apply_action({"action": "save_note", "key": "b", "content": "2", "tags": ["personal"]})
    result = store.apply_action({"action": "list_notes", "tag": "work"})
    assert len(result["notes"]) == 1
    assert "a" in result["notes"]


# ── update_note ───────────────────────────────────────────────────────────────


def test_update_note_content():
    store = make_store()
    store.reset({"notes": {}})
    store.apply_action({"action": "save_note", "key": "k", "content": "old"})
    result = store.apply_action({"action": "update_note", "key": "k", "content": "new"})
    assert result["updated"]["content"] == "new"
    assert store.get_state()["notes"]["k"]["content"] == "new"


def test_update_note_tags():
    store = make_store()
    store.reset({"notes": {}})
    store.apply_action({"action": "save_note", "key": "k", "content": "c"})
    result = store.apply_action({"action": "update_note", "key": "k", "tags": ["new_tag"]})
    assert "new_tag" in result["updated"]["tags"]


def test_update_note_not_found():
    store = make_store()
    store.reset({"notes": {}})
    result = store.apply_action({"action": "update_note", "key": "ghost", "content": "x"})
    assert "error" in result


# ── delete_note ───────────────────────────────────────────────────────────────


def test_delete_note():
    store = make_store()
    store.reset({"notes": {}})
    store.apply_action({"action": "save_note", "key": "k", "content": "v"})
    result = store.apply_action({"action": "delete_note", "key": "k"})
    assert "deleted" in result
    assert store.get_state()["notes"] == {}


def test_delete_note_not_found():
    store = make_store()
    store.reset({"notes": {}})
    result = store.apply_action({"action": "delete_note", "key": "nope"})
    assert "error" in result


# ── unknown action ────────────────────────────────────────────────────────────


def test_unknown_action():
    store = make_store()
    store.reset({"notes": {}})
    assert "error" in store.apply_action({"action": "compile"})
