"""Tests for sandbox/web_search/search_stub.py."""

from __future__ import annotations

from datetime import datetime

import pytest

from sandbox.web_search.search_stub import SearchStub

_REF = datetime(2026, 3, 23, 0, 0, 0)
_FIXTURE_RESULTS = {
    "UPI": "The current UPI transaction limit is ₹1 lakh per transaction.",
    "weather": "Sunny, 32°C in Delhi.",
}


def make_store() -> SearchStub:
    return SearchStub(reference_time=_REF)


# ── reset + get_state ───────────────────────────────────────────────────────


def test_reset_loads_fixture():
    store = make_store()
    store.reset({
        "search_performed": True,
        "last_query": "UPI limit",
        "last_result": "₹1 lakh",
        "history": [],
        "fixture_results": _FIXTURE_RESULTS,
    })
    state = store.get_state()
    assert state["search_performed"] is True
    assert state["last_query"] == "UPI limit"
    assert "UPI" in state["fixture_results"]


def test_reset_clears_previous():
    store = make_store()
    store.reset({"fixture_results": _FIXTURE_RESULTS})
    store.apply_action({"action": "web_search", "query": "UPI"})
    store.reset({"fixture_results": {}})
    assert store.get_state()["search_performed"] is False
    assert store.get_state()["history"] == []


def test_get_state_returns_copy():
    store = make_store()
    store.reset({"fixture_results": _FIXTURE_RESULTS})
    store.apply_action({"action": "web_search", "query": "UPI"})
    s = store.get_state()
    s["history"].clear()
    assert len(store.get_state()["history"]) == 1


# ── web_search ────────────────────────────────────────────────────────────────


def test_web_search_matches_fixture():
    store = make_store()
    store.reset({"fixture_results": _FIXTURE_RESULTS})
    result = store.apply_action({"action": "web_search", "query": "What is the UPI transaction limit?"})
    assert "result" in result
    assert "UPI" in result["result"]
    assert "₹1 lakh" in result["result"]


def test_web_search_case_insensitive_keyword():
    store = make_store()
    store.reset({"fixture_results": _FIXTURE_RESULTS})
    result = store.apply_action({"action": "web_search", "query": "upi limit"})
    assert "₹1 lakh" in result["result"]


def test_web_search_no_match_returns_default():
    store = make_store()
    store.reset({"fixture_results": _FIXTURE_RESULTS})
    result = store.apply_action({"action": "web_search", "query": "random obscure query xyz"})
    assert "No results found" in result["result"]


def test_web_search_updates_state():
    store = make_store()
    store.reset({"fixture_results": _FIXTURE_RESULTS})
    store.apply_action({"action": "web_search", "query": "UPI"})
    state = store.get_state()
    assert state["search_performed"] is True
    assert state["last_query"] == "UPI"
    assert "UPI" in state["last_result"]


def test_web_search_records_history():
    store = make_store()
    store.reset({"fixture_results": _FIXTURE_RESULTS})
    store.apply_action({"action": "web_search", "query": "UPI"})
    store.apply_action({"action": "web_search", "query": "weather"})
    state = store.get_state()
    assert len(state["history"]) == 2
    assert state["history"][0]["query"] == "UPI"


def test_web_search_missing_query():
    store = make_store()
    store.reset({"fixture_results": {}})
    result = store.apply_action({"action": "web_search", "query": ""})
    assert "error" in result


# ── get_history ───────────────────────────────────────────────────────────────


def test_get_history_empty():
    store = make_store()
    store.reset({})
    result = store.apply_action({"action": "get_history"})
    assert result == {"history": []}


def test_get_history_after_search():
    store = make_store()
    store.reset({"fixture_results": _FIXTURE_RESULTS})
    store.apply_action({"action": "web_search", "query": "UPI"})
    result = store.apply_action({"action": "get_history"})
    assert len(result["history"]) == 1


# ── clear_history ─────────────────────────────────────────────────────────────


def test_clear_history():
    store = make_store()
    store.reset({"fixture_results": _FIXTURE_RESULTS})
    store.apply_action({"action": "web_search", "query": "UPI"})
    result = store.apply_action({"action": "clear_history"})
    assert result["cleared"] == 1
    assert store.get_state()["history"] == []
    assert store.get_state()["search_performed"] is False


# ── unknown action ────────────────────────────────────────────────────────────


def test_unknown_action():
    store = make_store()
    store.reset({})
    assert "error" in store.apply_action({"action": "ask_oracle"})
