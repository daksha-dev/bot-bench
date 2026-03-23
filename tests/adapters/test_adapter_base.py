"""Tests for runner/adapters/base.py — abstract interface and helpers."""

from __future__ import annotations

import inspect
from unittest.mock import patch

import pytest

from runner.adapters.base import AgentAdapter
from runner.adapters.mock_adapter import MockAdapter
from runner.adapters.exceptions import AdapterNotAvailableError


# ── Abstract interface compliance ────────────────────────────────────────────


def _make_concrete(klass):
    """Return a concrete subclass that satisfies all abstract methods."""
    class Concrete(klass):
        def send_task(self, task_input):
            pass
        def get_actions(self):
            return []
        def get_final_state(self):
            return {}
        def reset(self, fixture):
            pass
        @property
        def system_name(self):
            return "test"
        @property
        def system_version(self):
            return "0.0"
    return Concrete


def test_agent_adapter_is_abstract():
    with pytest.raises(TypeError):
        AgentAdapter()  # type: ignore[abstract]


def test_all_abstract_methods_declared():
    abstract = {
        name for name, _ in inspect.getmembers(AgentAdapter)
        if getattr(getattr(AgentAdapter, name, None), "__isabstractmethod__", False)
    }
    assert "send_task" in abstract
    assert "get_actions" in abstract
    assert "get_final_state" in abstract
    assert "reset" in abstract
    assert "system_name" in abstract
    assert "system_version" in abstract


def test_concrete_subclass_instantiates():
    Concrete = _make_concrete(AgentAdapter)
    obj = Concrete()
    assert obj.system_name == "test"


# ── build_action_entry ───────────────────────────────────────────────────────


def test_build_action_entry_shape():
    adapter = MockAdapter()
    entry = adapter.build_action_entry(
        step=1,
        tool="create_reminder",
        args={"title": "Test", "time": "tomorrow 10:00"},
        result={"created": {"id": "abc"}},
    )
    assert entry["step"] == 1
    assert entry["action"] == "create_reminder"
    assert entry["tool"] == "create_reminder"
    assert entry["args"]["title"] == "Test"
    assert entry["result"]["created"]["id"] == "abc"
    assert "timestamp" in entry


def test_build_action_entry_step_zero():
    adapter = MockAdapter()
    entry = adapter.build_action_entry(step=0, tool="list_reminders", args={}, result={})
    assert entry["step"] == 0


def test_build_action_entry_timestamp_is_iso():
    from datetime import datetime
    adapter = MockAdapter()
    entry = adapter.build_action_entry(step=1, tool="t", args={}, result={})
    # Should parse without error
    datetime.fromisoformat(entry["timestamp"])


# ── MockAdapter ───────────────────────────────────────────────────────────────


def test_mock_adapter_system_name():
    assert MockAdapter().system_name == "mock"


def test_mock_adapter_system_version():
    assert MockAdapter().system_version == "0.0.0"


def test_mock_adapter_get_actions_empty():
    adapter = MockAdapter()
    adapter.reset({})
    adapter.send_task("do something")
    assert adapter.get_actions() == []


def test_mock_adapter_get_final_state_returns_fixture():
    adapter = MockAdapter()
    fixture = {"reminders": [{"id": "x", "title": "T"}]}
    adapter.reset(fixture)
    state = adapter.get_final_state()
    assert state["reminders"][0]["title"] == "T"


def test_mock_adapter_reset_clears_previous_fixture():
    adapter = MockAdapter()
    adapter.reset({"reminders": [{"id": "a"}]})
    adapter.reset({"reminders": []})
    assert adapter.get_final_state()["reminders"] == []


# ── All three real adapter classes exist and have ADAPTER_MODE ────────────────


def test_openclaw_adapter_mode():
    from runner.adapters.openclaw import OpenClawAdapter
    assert OpenClawAdapter.ADAPTER_MODE == "sandbox_intercept"


def test_picoclaw_adapter_mode():
    from runner.adapters.picoclaw import PicoClawAdapter
    assert PicoClawAdapter.ADAPTER_MODE == "mcp_server"


def test_kiloclaw_adapter_mode():
    from runner.adapters.kiloclaw import KiloClawAdapter
    assert KiloClawAdapter.ADAPTER_MODE == "output_only"


def test_all_adapters_implement_interface():
    """All real adapter classes must declare all abstract methods."""
    from runner.adapters.openclaw import OpenClawAdapter
    from runner.adapters.picoclaw import PicoClawAdapter
    from runner.adapters.kiloclaw import KiloClawAdapter

    required = {"send_task", "get_actions", "get_final_state", "reset",
                "system_name", "system_version"}
    for cls in (OpenClawAdapter, PicoClawAdapter, KiloClawAdapter):
        for method in required:
            assert hasattr(cls, method), f"{cls.__name__} missing {method}"


# ── AdapterNotAvailableError ──────────────────────────────────────────────────


def test_adapter_not_available_error_is_exception():
    assert issubclass(AdapterNotAvailableError, Exception)


def test_adapter_not_available_error_message():
    err = AdapterNotAvailableError("picoclaw binary not found")
    assert "picoclaw" in str(err)
