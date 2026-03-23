"""Tests for runner/adapters/openclaw.py — all mocked, no real OpenClaw needed."""

from __future__ import annotations

import json
import threading
import time
import urllib.request
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from runner.adapters.exceptions import AdapterNotAvailableError
from runner.adapters.openclaw import OpenClawAdapter, _SKILL_TO_MODULE
from runner.adapters.openclaw_config import OpenClawConfig


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_adapter(tmp_path, http_port: int = 9100) -> OpenClawAdapter:
    """Create an adapter with a temp skills dir and a custom port (avoids port 9000)."""
    config = OpenClawConfig(
        gateway_url="ws://localhost:4000",
        skills_dir=str(tmp_path / "skills"),
        sandbox_http_port=http_port,
        idle_timeout_seconds=1,
        task_timeout_seconds=5,
    )
    # Patch _ws_send_and_wait so no WebSocket is opened
    with patch.object(OpenClawAdapter, "_ws_send_and_wait"):
        adapter = OpenClawAdapter(config=config)
    return adapter


# ---------------------------------------------------------------------------
# _inject_stub_skills
# ---------------------------------------------------------------------------


def test_inject_stub_skills_creates_files(tmp_path):
    adapter = _make_adapter(tmp_path)
    skills_dir = Path(tmp_path / "skills")
    adapter._inject_stub_skills()

    written = {f.stem for f in skills_dir.glob("*.md")}
    assert written == set(_SKILL_TO_MODULE.keys())


def test_inject_stub_skills_file_has_valid_header(tmp_path):
    adapter = _make_adapter(tmp_path)
    adapter._inject_stub_skills()
    skill_file = Path(tmp_path / "skills" / "reminder_manager.md")
    content = skill_file.read_text()
    assert "---" in content
    assert "reminder_manager" in content


def test_inject_stub_skills_contains_port(tmp_path):
    config = OpenClawConfig(skills_dir=str(tmp_path / "sk"), sandbox_http_port=9100)
    with patch.object(OpenClawAdapter, "_ws_send_and_wait"):
        adapter = OpenClawAdapter(config=config)
    adapter._inject_stub_skills()
    content = (Path(tmp_path / "sk") / "reminder_manager.md").read_text()
    assert "9100" in content


def test_inject_stub_skills_creates_directory(tmp_path):
    deep_dir = tmp_path / "a" / "b" / "c"
    config = OpenClawConfig(skills_dir=str(deep_dir), sandbox_http_port=9101)
    with patch.object(OpenClawAdapter, "_ws_send_and_wait"):
        adapter = OpenClawAdapter(config=config)
    adapter._inject_stub_skills()
    assert deep_dir.exists()


# ---------------------------------------------------------------------------
# Sandbox HTTP server — test via real local requests
# ---------------------------------------------------------------------------


def _start_adapter_with_server(tmp_path, port: int) -> OpenClawAdapter:
    config = OpenClawConfig(
        skills_dir=str(tmp_path / "sk"),
        sandbox_http_port=port,
        idle_timeout_seconds=1,
        task_timeout_seconds=5,
    )
    with patch.object(OpenClawAdapter, "_ws_send_and_wait"):
        adapter = OpenClawAdapter(config=config)
    adapter._start_sandbox_http_server()
    time.sleep(0.1)  # let the server bind
    return adapter


def test_sandbox_http_server_routes_create_reminder(tmp_path):
    adapter = _start_adapter_with_server(tmp_path, 9200)
    payload = json.dumps({
        "module": "reminders",
        "action": "create_reminder",
        "args": {"title": "Test HTTP", "time": "2026-03-24T10:00:00"},
    }).encode()
    req = urllib.request.Request(
        "http://localhost:9200/sandbox/action",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        result = json.loads(resp.read())
    assert "created" in result
    assert result["created"]["title"] == "Test HTTP"


def test_sandbox_http_server_records_action(tmp_path):
    adapter = _start_adapter_with_server(tmp_path, 9201)
    payload = json.dumps({
        "module": "reminders",
        "action": "create_reminder",
        "args": {"title": "Action Log Test", "time": "2026-03-24T09:00:00"},
    }).encode()
    req = urllib.request.Request(
        "http://localhost:9201/sandbox/action",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    urllib.request.urlopen(req, timeout=5).read()
    actions = adapter.get_actions()
    assert len(actions) == 1
    assert actions[0]["tool"] == "create_reminder"
    assert actions[0]["step"] == 1


def test_sandbox_http_server_unknown_module(tmp_path):
    adapter = _start_adapter_with_server(tmp_path, 9202)
    payload = json.dumps({"module": "ghost", "action": "do", "args": {}}).encode()
    req = urllib.request.Request(
        "http://localhost:9202/sandbox/action",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        result = json.loads(resp.read())
    assert "error" in result


def test_sandbox_http_server_invalid_json(tmp_path):
    adapter = _start_adapter_with_server(tmp_path, 9203)
    req = urllib.request.Request(
        "http://localhost:9203/sandbox/action",
        data=b"not json",
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            result = json.loads(resp.read())
        assert "error" in result
    except urllib.error.HTTPError as exc:
        assert exc.code == 400


def test_sandbox_http_server_wrong_path(tmp_path):
    adapter = _start_adapter_with_server(tmp_path, 9204)
    req = urllib.request.Request(
        "http://localhost:9204/wrong/path",
        data=b"{}",
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(req, timeout=5)
    assert exc_info.value.code == 404


# ---------------------------------------------------------------------------
# reset
# ---------------------------------------------------------------------------


def test_reset_clears_action_log(tmp_path):
    adapter = _make_adapter(tmp_path, 9300)
    adapter._action_log = [{"step": 1, "tool": "old"}]
    with patch.object(adapter, "_start_sandbox_http_server"), \
         patch.object(adapter, "_inject_stub_skills"), \
         patch.object(adapter, "_ws_send_and_wait"):
        adapter.reset({})
    assert adapter._action_log == []


def test_reset_loads_reminder_fixture(tmp_path):
    adapter = _make_adapter(tmp_path, 9301)
    fixture = {"reminders": [{"id": "r1", "title": "Loaded", "time": "...", "done": False}]}
    with patch.object(adapter, "_start_sandbox_http_server"), \
         patch.object(adapter, "_inject_stub_skills"), \
         patch.object(adapter, "_ws_send_and_wait"):
        adapter.reset(fixture)
    state = adapter.get_final_state()
    assert state["reminders"][0]["title"] == "Loaded"


def test_reset_reinjects_stub_skills(tmp_path):
    adapter = _make_adapter(tmp_path, 9302)
    with patch.object(adapter, "_start_sandbox_http_server"), \
         patch.object(adapter, "_inject_stub_skills") as mock_inject, \
         patch.object(adapter, "_ws_send_and_wait"):
        adapter.reset({})
    mock_inject.assert_called_once()


def test_reset_raises_on_websocket_failure(tmp_path):
    adapter = _make_adapter(tmp_path, 9303)
    with patch.object(adapter, "_start_sandbox_http_server"), \
         patch.object(adapter, "_inject_stub_skills"), \
         patch.object(adapter, "_ws_send_and_wait",
                      side_effect=AdapterNotAvailableError("Gateway down")):
        with pytest.raises(AdapterNotAvailableError, match="Gateway down"):
            adapter.reset({})


# ---------------------------------------------------------------------------
# get_final_state — merges all sandbox module states
# ---------------------------------------------------------------------------


def test_get_final_state_contains_all_modules(tmp_path):
    adapter = _make_adapter(tmp_path, 9400)
    state = adapter.get_final_state()
    assert "reminders" in state
    assert "calendar" in state
    assert "messages" in state
    assert "notes" in state
    assert "web_search" in state


def test_get_final_state_reminders_empty_after_init(tmp_path):
    adapter = _make_adapter(tmp_path, 9401)
    assert adapter.get_final_state()["reminders"] == []


# ---------------------------------------------------------------------------
# system_name / system_version
# ---------------------------------------------------------------------------


def test_system_name(tmp_path):
    adapter = _make_adapter(tmp_path, 9500)
    assert adapter.system_name == "openclaw"


def test_system_version_unknown_if_no_file(tmp_path):
    adapter = _make_adapter(tmp_path, 9501)
    with patch("pathlib.Path.exists", return_value=False):
        assert adapter.system_version == "unknown"


def test_system_version_reads_file(tmp_path):
    adapter = _make_adapter(tmp_path, 9502)
    version_file = tmp_path / ".openclaw" / "version"
    version_file.parent.mkdir(parents=True, exist_ok=True)
    version_file.write_text("2026.3.8")
    with patch("pathlib.Path.expanduser", return_value=version_file):
        v = adapter.system_version
    assert v == "2026.3.8"


# ---------------------------------------------------------------------------
# _ws_send_and_wait — import error path
# ---------------------------------------------------------------------------


def test_ws_send_raises_if_websocket_not_installed(tmp_path):
    adapter = _make_adapter(tmp_path, 9600)
    with patch.dict("sys.modules", {"websocket": None}):
        with pytest.raises(AdapterNotAvailableError, match="websocket-client"):
            adapter._ws_send_and_wait({"type": "test"})
