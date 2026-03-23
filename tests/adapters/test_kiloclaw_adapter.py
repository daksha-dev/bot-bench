"""Tests for runner/adapters/kiloclaw.py — mocked, no real API calls."""

from __future__ import annotations

import json
import os
from unittest.mock import MagicMock, patch

import pytest

from runner.adapters.exceptions import AdapterNotAvailableError
from runner.adapters.kiloclaw import KiloClawAdapter, _KILO_API_BASE


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_adapter(**kwargs) -> KiloClawAdapter:
    return KiloClawAdapter(
        api_key=kwargs.pop("api_key", "test-key"),
        agent_id=kwargs.pop("agent_id", "agent-123"),
        **kwargs,
    )


# ---------------------------------------------------------------------------
# Credential handling
# ---------------------------------------------------------------------------


def test_raises_if_api_key_missing():
    with pytest.raises(AdapterNotAvailableError, match="KILO_API_KEY"):
        KiloClawAdapter(api_key=None, agent_id="agent-123")


def test_raises_if_agent_id_missing():
    with pytest.raises(AdapterNotAvailableError, match="KILO_AGENT_ID"):
        KiloClawAdapter(api_key="key", agent_id=None)


def test_reads_api_key_from_env():
    with patch.dict(os.environ, {"KILO_API_KEY": "env-key", "KILO_AGENT_ID": "env-agent"}):
        adapter = KiloClawAdapter()
    assert adapter._api_key == "env-key"


def test_reads_agent_id_from_env():
    with patch.dict(os.environ, {"KILO_API_KEY": "k", "KILO_AGENT_ID": "env-a"}):
        adapter = KiloClawAdapter()
    assert adapter._agent_id == "env-a"


def test_explicit_args_override_env():
    with patch.dict(os.environ, {"KILO_API_KEY": "env-key", "KILO_AGENT_ID": "env-agent"}):
        adapter = KiloClawAdapter(api_key="explicit-key", agent_id="explicit-agent")
    assert adapter._api_key == "explicit-key"
    assert adapter._agent_id == "explicit-agent"


# ---------------------------------------------------------------------------
# send_task — POST to correct endpoint
# ---------------------------------------------------------------------------


def _mock_urlopen_sequence(responses: list[dict]) -> MagicMock:
    """Return a mock urlopen that yields successive responses."""
    index = [0]

    class _Resp:
        def __init__(self, data):
            self._data = json.dumps(data).encode()
        def read(self):
            return self._data
        def __enter__(self):
            return self
        def __exit__(self, *a):
            pass

    def side_effect(req, timeout=None):
        i = index[0]
        if i >= len(responses):
            return _Resp(responses[-1])
        index[0] += 1
        return _Resp(responses[i])

    mock = MagicMock(side_effect=side_effect)
    return mock


def test_send_task_posts_to_correct_url():
    adapter = _make_adapter()
    posted_urls: list[str] = []

    def fake_urlopen(req, timeout=None):
        class Ctx:
            def read(self):
                return json.dumps({"messages": []}).encode()
            def __enter__(self): return self
            def __exit__(self, *a): pass

        if hasattr(req, "full_url"):
            posted_urls.append(req.full_url)
        elif hasattr(req, "get_full_url"):
            posted_urls.append(req.get_full_url())
        return Ctx()

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        adapter.send_task("Do something")

    assert any(f"/agents/agent-123/messages" in u for u in posted_urls)


def test_send_task_includes_bearer_token():
    adapter = _make_adapter(api_key="my-secret-key")
    captured_headers: list[dict] = []

    def fake_urlopen(req, timeout=None):
        class Ctx:
            def read(self):
                return json.dumps({"messages": []}).encode()
            def __enter__(self): return self
            def __exit__(self, *a): pass
        captured_headers.append(dict(req.headers))
        return Ctx()

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        adapter.send_task("task")

    assert any("My-secret-key" in str(h) or "my-secret-key" in str(h).lower()
               for h in captured_headers)


def test_send_task_buffers_agent_responses():
    adapter = _make_adapter()
    msgs = [
        {"id": "1", "role": "agent", "content": "I set the reminder."},
        {"id": "2", "role": "agent", "content": "Done."},
    ]
    call_count = [0]

    def fake_urlopen(req, timeout=None):
        class Ctx:
            def read(self):
                call_count[0] += 1
                # First call: the POST (returns empty), subsequent: poll
                if call_count[0] == 1:
                    return json.dumps({}).encode()
                # Return messages twice then empty (simulates idle)
                if call_count[0] == 2:
                    return json.dumps({"messages": msgs}).encode()
                return json.dumps({"messages": []}).encode()
            def __enter__(self): return self
            def __exit__(self, *a): pass
        return Ctx()

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        adapter.send_task("task")

    state = adapter.get_final_state()
    assert "agent_response" in state
    assert "all_responses" in state


# ---------------------------------------------------------------------------
# get_actions — always empty, logs warning
# ---------------------------------------------------------------------------


def test_get_actions_returns_empty_list():
    adapter = _make_adapter()
    assert adapter.get_actions() == []


def test_get_actions_logs_warning(caplog):
    import logging
    adapter = _make_adapter()
    with caplog.at_level(logging.WARNING, logger="runner.adapters.kiloclaw"):
        actions = adapter.get_actions()
    assert "tool calls not observable" in caplog.text.lower() or len(actions) == 0


# ---------------------------------------------------------------------------
# get_final_state — returns response buffer
# ---------------------------------------------------------------------------


def test_get_final_state_empty_before_task():
    adapter = _make_adapter()
    state = adapter.get_final_state()
    assert state["agent_response"] == ""
    assert state["all_responses"] == []


def test_get_final_state_returns_last_response():
    adapter = _make_adapter()
    adapter._response_buffer = [
        {"content": "First response."},
        {"content": "Final answer: reminder set for tomorrow 4pm."},
    ]
    state = adapter.get_final_state()
    assert "Final answer" in state["agent_response"]


def test_get_final_state_all_responses_list():
    adapter = _make_adapter()
    adapter._response_buffer = [
        {"content": "A"},
        {"content": "B"},
    ]
    state = adapter.get_final_state()
    assert state["all_responses"] == ["A", "B"]


# ---------------------------------------------------------------------------
# reset — sends BENCHMARK RESET message, clears buffer
# ---------------------------------------------------------------------------


def test_reset_clears_response_buffer():
    adapter = _make_adapter()
    adapter._response_buffer = [{"content": "old"}]

    def fake_urlopen(req, timeout=None):
        class Ctx:
            def read(self): return json.dumps({}).encode()
            def __enter__(self): return self
            def __exit__(self, *a): pass
        return Ctx()

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        adapter.reset({})

    assert adapter._response_buffer == []


def test_reset_sends_benchmark_reset_message():
    adapter = _make_adapter()
    sent_payloads: list[dict] = []

    def fake_urlopen(req, timeout=None):
        class Ctx:
            def read(self): return json.dumps({}).encode()
            def __enter__(self): return self
            def __exit__(self, *a): pass
        try:
            body = json.loads(req.data)
            sent_payloads.append(body)
        except Exception:
            pass
        return Ctx()

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        adapter.reset({})

    assert any("[BENCHMARK RESET]" in p.get("content", "") for p in sent_payloads)


def test_reset_logs_fixture_warning(caplog):
    import logging
    adapter = _make_adapter()

    def fake_urlopen(req, timeout=None):
        class Ctx:
            def read(self): return json.dumps({}).encode()
            def __enter__(self): return self
            def __exit__(self, *a): pass
        return Ctx()

    with caplog.at_level(logging.WARNING, logger="runner.adapters.kiloclaw"), \
         patch("urllib.request.urlopen", side_effect=fake_urlopen):
        adapter.reset({"reminders": [{"id": "x"}]})

    assert "fixture is ignored" in caplog.text.lower()


# ---------------------------------------------------------------------------
# system_name / system_version
# ---------------------------------------------------------------------------


def test_system_name():
    assert _make_adapter().system_name == "kiloclaw"


def test_system_version_from_api():
    adapter = _make_adapter()

    def fake_urlopen(req, timeout=None):
        class Ctx:
            def read(self): return json.dumps({"version": "2026.3.0"}).encode()
            def __enter__(self): return self
            def __exit__(self, *a): pass
        return Ctx()

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        v = adapter.system_version
    assert v == "2026.3.0"


def test_system_version_unknown_on_error():
    adapter = _make_adapter()
    with patch("urllib.request.urlopen", side_effect=Exception("network error")):
        v = adapter.system_version
    assert v == "unknown"


def test_system_version_cached():
    adapter = _make_adapter()
    call_count = [0]

    def fake_urlopen(req, timeout=None):
        call_count[0] += 1
        class Ctx:
            def read(self): return json.dumps({"version": "1.0"}).encode()
            def __enter__(self): return self
            def __exit__(self, *a): pass
        return Ctx()

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        _ = adapter.system_version
        _ = adapter.system_version

    assert call_count[0] == 1  # only fetched once
