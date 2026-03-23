"""Tests for runner/adapters/picoclaw.py — mocked, no real PicoClaw needed."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import pytest
import yaml

from runner.adapters.exceptions import AdapterNotAvailableError
from runner.adapters.picoclaw import MCP_TOOL_DEFINITIONS, PicoClawAdapter


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_adapter(tmp_path=None) -> PicoClawAdapter:
    """Instantiate PicoClawAdapter with all external calls mocked."""
    with patch("shutil.which", return_value="/usr/bin/picoclaw"), \
         patch.object(PicoClawAdapter, "_start_mcp_server"):
        adapter = PicoClawAdapter(picoclaw_binary="picoclaw")
    if tmp_path:
        adapter._config_path = str(tmp_path / "picoclaw.yaml")
    return adapter


# ---------------------------------------------------------------------------
# Binary check
# ---------------------------------------------------------------------------


def test_raises_if_binary_not_found():
    with patch("shutil.which", return_value=None), \
         patch.object(PicoClawAdapter, "_start_mcp_server"):
        with pytest.raises(AdapterNotAvailableError, match="not found on PATH"):
            PicoClawAdapter(picoclaw_binary="picoclaw")


def test_no_error_when_binary_found():
    with patch("shutil.which", return_value="/usr/bin/picoclaw"), \
         patch.object(PicoClawAdapter, "_start_mcp_server"):
        adapter = PicoClawAdapter()
    assert adapter.system_name == "picoclaw"


# ---------------------------------------------------------------------------
# MCP_TOOL_DEFINITIONS schema
# ---------------------------------------------------------------------------


def test_mcp_tool_definitions_is_list():
    assert isinstance(MCP_TOOL_DEFINITIONS, list)
    assert len(MCP_TOOL_DEFINITIONS) >= 7


def test_mcp_tool_definitions_have_required_keys():
    required_tools = {
        "create_reminder", "list_reminders", "create_event",
        "send_message", "read_messages", "save_note", "web_search"
    }
    defined = {t["name"] for t in MCP_TOOL_DEFINITIONS}
    assert required_tools.issubset(defined)


def test_mcp_tool_definitions_have_input_schema():
    for tool in MCP_TOOL_DEFINITIONS:
        assert "name" in tool, f"Tool missing 'name': {tool}"
        assert "description" in tool, f"Tool missing 'description': {tool}"
        assert "inputSchema" in tool, f"Tool missing 'inputSchema': {tool}"
        assert tool["inputSchema"].get("type") == "object"


def test_mcp_tool_definitions_valid_json_serialisable():
    # Should not raise
    json.dumps(MCP_TOOL_DEFINITIONS)


# ---------------------------------------------------------------------------
# _route_tool_call
# ---------------------------------------------------------------------------


def test_route_create_reminder():
    adapter = _make_adapter()
    result = adapter._route_tool_call(
        "create_reminder",
        {"title": "Dentist", "time": "2026-03-24T16:00:00"},
    )
    assert "created" in result
    assert result["created"]["title"] == "Dentist"


def test_route_list_reminders():
    adapter = _make_adapter()
    adapter._route_tool_call("create_reminder", {"title": "X", "time": "2026-03-24T10:00:00"})
    result = adapter._route_tool_call("list_reminders", {})
    assert "reminders" in result
    assert len(result["reminders"]) == 1


def test_route_create_event():
    adapter = _make_adapter()
    result = adapter._route_tool_call(
        "create_event",
        {"title": "Standup", "recurrence": "weekly", "day_of_week": "Monday"},
    )
    assert "created" in result
    assert result["created"]["title"] == "Standup"


def test_route_send_message():
    adapter = _make_adapter()
    result = adapter._route_tool_call(
        "send_message",
        {"platform": "whatsapp", "recipient": "Priya", "content": "Hi"},
    )
    assert "sent" in result


def test_route_read_messages_maps_to_list_messages():
    """read_messages MCP tool must map to list_messages sandbox action."""
    adapter = _make_adapter()
    adapter._route_tool_call("send_message", {"recipient": "A", "content": "x"})
    result = adapter._route_tool_call("read_messages", {})
    assert "messages" in result


def test_route_save_note():
    adapter = _make_adapter()
    result = adapter._route_tool_call("save_note", {"key": "k", "content": "v"})
    assert "saved" in result


def test_route_web_search():
    adapter = _make_adapter()
    # stub: no fixture results, returns default
    result = adapter._route_tool_call("web_search", {"query": "test query"})
    assert "result" in result


def test_route_unknown_tool_returns_error():
    adapter = _make_adapter()
    result = adapter._route_tool_call("teleport", {})
    assert "error" in result


def test_route_records_action_log():
    adapter = _make_adapter()
    adapter._route_tool_call("create_reminder", {"title": "Log me", "time": "2026-03-24T10:00:00"})
    actions = adapter.get_actions()
    assert len(actions) == 1
    assert actions[0]["tool"] == "create_reminder"
    assert actions[0]["step"] == 1


def test_route_action_log_increments_step():
    adapter = _make_adapter()
    adapter._route_tool_call("create_reminder", {"title": "A", "time": "2026-03-24T10:00:00"})
    adapter._route_tool_call("list_reminders", {})
    actions = adapter.get_actions()
    assert actions[0]["step"] == 1
    assert actions[1]["step"] == 2


# ---------------------------------------------------------------------------
# _write_picoclaw_config
# ---------------------------------------------------------------------------


def test_write_picoclaw_config_valid_yaml(tmp_path):
    adapter = _make_adapter(tmp_path)
    adapter._write_picoclaw_config()
    config_text = Path(adapter._config_path).read_text()
    config = yaml.safe_load(config_text)
    assert "mcp_servers" in config
    assert config["mcp_servers"][0]["name"] == "bi_sandbox"
    assert "llm" in config
    assert "channel" in config


def test_write_picoclaw_config_mcp_url_contains_port(tmp_path):
    adapter = _make_adapter(tmp_path)
    adapter._mcp_port = 9999
    adapter._write_picoclaw_config()
    config = yaml.safe_load(Path(adapter._config_path).read_text())
    assert "9999" in config["mcp_servers"][0]["url"]


# ---------------------------------------------------------------------------
# reset — subprocess management
# ---------------------------------------------------------------------------


def test_reset_clears_action_log(tmp_path):
    adapter = _make_adapter(tmp_path)
    adapter._action_log = [{"step": 1}]
    with patch.object(adapter, "_stop_picoclaw_process"), \
         patch.object(adapter, "_write_picoclaw_config"), \
         patch.object(adapter, "_start_picoclaw_process", return_value=MagicMock()):
        adapter.reset({})
    assert adapter._action_log == []


def test_reset_restarts_process(tmp_path):
    adapter = _make_adapter(tmp_path)
    with patch.object(adapter, "_stop_picoclaw_process") as mock_stop, \
         patch.object(adapter, "_write_picoclaw_config"), \
         patch.object(adapter, "_start_picoclaw_process", return_value=MagicMock()) as mock_start:
        adapter.reset({})
    mock_stop.assert_called_once()
    mock_start.assert_called_once()


def test_reset_loads_fixture_reminders(tmp_path):
    adapter = _make_adapter(tmp_path)
    fixture = {"reminders": [{"id": "r1", "title": "Pre-loaded", "time": "...", "done": False}]}
    with patch.object(adapter, "_stop_picoclaw_process"), \
         patch.object(adapter, "_write_picoclaw_config"), \
         patch.object(adapter, "_start_picoclaw_process", return_value=MagicMock()):
        adapter.reset(fixture)
    state = adapter.get_final_state()
    assert state["reminders"][0]["title"] == "Pre-loaded"


# ---------------------------------------------------------------------------
# _start_picoclaw_process — subprocess mock
# ---------------------------------------------------------------------------


def test_start_picoclaw_process_uses_correct_args(tmp_path):
    adapter = _make_adapter(tmp_path)
    adapter._write_picoclaw_config()

    mock_proc = MagicMock()
    with patch("subprocess.Popen", return_value=mock_proc) as mock_popen, \
         patch("urllib.request.urlopen", side_effect=Exception("no server")):
        proc = adapter._start_picoclaw_process()

    call_args = mock_popen.call_args[0][0]
    assert call_args[0] == "picoclaw"
    assert "gateway" in call_args
    assert "--config" in call_args


# ---------------------------------------------------------------------------
# get_final_state
# ---------------------------------------------------------------------------


def test_get_final_state_has_all_keys():
    adapter = _make_adapter()
    state = adapter.get_final_state()
    assert "reminders" in state
    assert "calendar" in state
    assert "messages" in state
    assert "notes" in state
    assert "web_search" in state


# ---------------------------------------------------------------------------
# system_name / system_version
# ---------------------------------------------------------------------------


def test_system_name():
    adapter = _make_adapter()
    assert adapter.system_name == "picoclaw"


def test_system_version_from_subprocess():
    adapter = _make_adapter()
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(
            stdout="picoclaw v2026.3.8\n", stderr="", returncode=0
        )
        v = adapter.system_version
    assert "v2026" in v or "2026" in v


def test_system_version_unknown_on_error():
    adapter = _make_adapter()
    with patch("subprocess.run", side_effect=Exception("not found")):
        v = adapter.system_version
    assert v == "unknown"
