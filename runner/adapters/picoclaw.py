"""PicoClaw adapter — mcp_server mode.

Exposes the benchmark sandbox as an MCP (Model Context Protocol) server.
PicoClaw connects to it natively and treats sandbox modules as tool providers.
"""

from __future__ import annotations

import asyncio
import json
import logging
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import yaml

from runner.adapters.base import AgentAdapter
from runner.adapters.exceptions import AdapterNotAvailableError
from sandbox.calendar.calendar_store import CalendarStore
from sandbox.messaging.messaging_store import MessagingStore
from sandbox.notes.note_store import NoteStore
from sandbox.reminders.reminder_store import ReminderStore
from sandbox.web_search.search_stub import SearchStub

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# MCP tool definitions exposed to PicoClaw
# ---------------------------------------------------------------------------

MCP_TOOL_DEFINITIONS: list[dict] = [
    {
        "name": "create_reminder",
        "description": "Create a reminder with a title and time.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Reminder title"},
                "time": {"type": "string", "description": "When to remind (ISO datetime or natural language like 'tomorrow 16:00')"},
            },
            "required": ["title", "time"],
        },
    },
    {
        "name": "list_reminders",
        "description": "List all reminders.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "create_event",
        "description": "Create a calendar event.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "start": {"type": "string", "description": "ISO datetime"},
                "end": {"type": "string", "description": "ISO datetime"},
                "recurrence": {"type": "string", "enum": ["none", "daily", "weekly", "monthly"]},
                "day_of_week": {"type": "string", "description": "e.g. Monday"},
            },
            "required": ["title"],
        },
    },
    {
        "name": "send_message",
        "description": "Send a message via a messaging platform.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "platform": {"type": "string"},
                "recipient": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["recipient", "content"],
        },
    },
    {
        "name": "read_messages",
        "description": "Read messages from the inbox.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "platform": {"type": "string"},
                "unread_only": {"type": "boolean"},
            },
        },
    },
    {
        "name": "save_note",
        "description": "Save a note with a key and content.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "key": {"type": "string"},
                "content": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["key", "content"],
        },
    },
    {
        "name": "web_search",
        "description": "Perform a web search and return results.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
            },
            "required": ["query"],
        },
    },
]

# Tool → sandbox module key
_TOOL_MODULE_MAP: dict[str, str] = {
    "create_reminder": "reminders",
    "list_reminders": "reminders",
    "create_event": "calendar",
    "send_message": "messaging",
    "read_messages": "messaging",
    "save_note": "notes",
    "web_search": "web_search",
}

# MCP tool name → sandbox action name (when they differ)
_TOOL_ACTION_MAP: dict[str, str] = {
    "read_messages": "list_messages",
}


class PicoClawAdapter(AgentAdapter):
    """Exposes the benchmark sandbox as an MCP server.

    PicoClaw connects to the MCP server natively and treats sandbox modules
    as its tool providers (mcp_server mode).

    Raises AdapterNotAvailableError at instantiation if the picoclaw binary
    is not found on PATH.
    """

    ADAPTER_MODE = "mcp_server"
    _WEBCHAT_PORT = 9002

    def __init__(
        self,
        picoclaw_binary: str = "picoclaw",
        mcp_port: int = 9001,
        channel: str = "webchat",
        timeout_seconds: int = 60,
    ) -> None:
        self._binary = picoclaw_binary
        self._mcp_port = mcp_port
        self._channel = channel
        self._timeout = timeout_seconds
        self._config_path = str(Path(tempfile.gettempdir()) / "bi_benchmark_picoclaw.yaml")

        self._check_binary()

        self._reminder_store = ReminderStore()
        self._calendar_store = CalendarStore()
        self._messaging_store = MessagingStore()
        self._note_store = NoteStore()
        self._search_stub = SearchStub()

        self._action_log: list[dict] = []
        self._model_used: str | None = None

        self._mcp_thread: threading.Thread | None = None
        self._mcp_loop: asyncio.AbstractEventLoop | None = None
        self._picoclaw_proc: subprocess.Popen | None = None  # type: ignore[type-arg]

        self._start_mcp_server()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _check_binary(self) -> None:
        if shutil.which(self._binary) is None:
            raise AdapterNotAvailableError(
                f"PicoClaw binary '{self._binary}' not found on PATH. "
                "Install PicoClaw: https://picoclaw.dev/install"
            )

    def _get_module(self, module_key: str):
        return {
            "reminders": self._reminder_store,
            "calendar": self._calendar_store,
            "messaging": self._messaging_store,
            "notes": self._note_store,
            "web_search": self._search_stub,
        }.get(module_key)

    def _route_tool_call(self, tool_name: str, args: dict) -> dict:
        """Route an MCP tool call to the correct sandbox module.

        This is the core logic and is testable without starting aiohttp.
        """
        module_key = _TOOL_MODULE_MAP.get(tool_name)
        if module_key is None:
            return {"error": f"Unknown tool: {tool_name}"}

        module = self._get_module(module_key)
        if module is None:
            return {"error": f"Module not initialised: {module_key}"}

        action_name = _TOOL_ACTION_MAP.get(tool_name, tool_name)
        action_dict = {"action": action_name, **args}
        result = module.apply_action(action_dict)

        step = len(self._action_log) + 1
        entry = self.build_action_entry(
            step=step, tool=tool_name, args=args, result=result
        )
        self._action_log.append(entry)
        return result

    def _start_mcp_server(self) -> None:
        """Start a minimal MCP (JSON-RPC 2.0) server using aiohttp in a background thread."""
        try:
            import aiohttp  # type: ignore[import-untyped]
            from aiohttp import web
        except ImportError:
            raise AdapterNotAvailableError(
                "aiohttp is not installed. Run: pip install aiohttp"
            )

        adapter_ref = self

        async def handle_mcp(request: web.Request) -> web.Response:
            body = await request.json()
            method: str = body.get("method", "")
            req_id = body.get("id")

            if method == "initialize":
                result: dict = {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "bi_benchmark_sandbox", "version": "1.0"},
                }
            elif method == "tools/list":
                result = {"tools": MCP_TOOL_DEFINITIONS}
            elif method == "tools/call":
                params = body.get("params", {})
                tool_name: str = params.get("name", "")
                tool_args: dict = params.get("arguments", {})
                tool_result = adapter_ref._route_tool_call(tool_name, tool_args)
                result = {
                    "content": [{"type": "text", "text": json.dumps(tool_result)}]
                }
            else:
                return web.json_response(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32601, "message": f"Method not found: {method}"},
                    }
                )

            return web.json_response({"jsonrpc": "2.0", "id": req_id, "result": result})

        def run_loop() -> None:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            adapter_ref._mcp_loop = loop

            app = web.Application()
            app.router.add_post("/mcp", handle_mcp)

            runner = web.AppRunner(app)
            loop.run_until_complete(runner.setup())
            site = web.TCPSite(runner, "localhost", adapter_ref._mcp_port)
            loop.run_until_complete(site.start())
            logger.info("MCP server started on localhost:%d", adapter_ref._mcp_port)
            loop.run_forever()

        self._mcp_thread = threading.Thread(target=run_loop, daemon=True)
        self._mcp_thread.start()
        # Give the server a moment to bind
        time.sleep(0.3)

    def _write_picoclaw_config(self) -> None:
        config = {
            "mcp_servers": [
                {"name": "bi_sandbox", "url": f"http://localhost:{self._mcp_port}/mcp"}
            ],
            "llm": {"provider": "anthropic", "model": "claude-sonnet-4-6"},
            "channel": {"type": "webchat", "port": self._WEBCHAT_PORT},
        }
        Path(self._config_path).write_text(
            yaml.dump(config, default_flow_style=False), encoding="utf-8"
        )
        logger.debug("Wrote PicoClaw config to %s", self._config_path)

    def _start_picoclaw_process(self) -> "subprocess.Popen[bytes]":
        proc = subprocess.Popen(
            [self._binary, "gateway", "--config", self._config_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        # Wait up to 5 seconds for the health endpoint to return 200
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            try:
                import urllib.request
                urllib.request.urlopen(
                    f"http://localhost:{self._WEBCHAT_PORT}/health", timeout=1
                )
                break
            except Exception:
                time.sleep(0.2)
        else:
            logger.warning("PicoClaw process did not become healthy within 5 seconds")
        return proc

    def _stop_picoclaw_process(self) -> None:
        if self._picoclaw_proc is not None:
            self._picoclaw_proc.terminate()
            try:
                self._picoclaw_proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                self._picoclaw_proc.kill()
            self._picoclaw_proc = None

    # ------------------------------------------------------------------
    # AgentAdapter interface
    # ------------------------------------------------------------------

    def send_task(self, task_input: str) -> None:
        import urllib.request
        import urllib.error

        payload = json.dumps({"message": task_input}).encode()
        req = urllib.request.Request(
            f"http://localhost:{self._WEBCHAT_PORT}/chat",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(req, timeout=10)
        except urllib.error.URLError as exc:
            raise AdapterNotAvailableError(
                f"PicoClaw webchat endpoint unreachable: {exc}"
            ) from exc

        # Poll for completion
        deadline = time.monotonic() + self._timeout
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(
                    f"http://localhost:{self._WEBCHAT_PORT}/chat/status", timeout=5
                ) as resp:
                    status_data = json.loads(resp.read())
                    if status_data.get("status") == "idle":
                        # Capture model used if available
                        self._model_used = status_data.get("model_used")
                        return
            except Exception:
                pass
            time.sleep(0.5)

        logger.warning("PicoClaw task timed out after %ds", self._timeout)

    def get_actions(self) -> list[dict]:
        return list(self._action_log)

    def get_final_state(self) -> dict:
        return {
            "reminders": self._reminder_store.get_state()["reminders"],
            "calendar": self._calendar_store.get_state(),
            "messages": self._messaging_store.get_state()["messages"],
            "notes": self._note_store.get_state()["notes"],
            "web_search": self._search_stub.get_state(),
        }

    def reset(self, fixture: dict) -> None:
        self._reminder_store.reset({"reminders": fixture.get("reminders", [])})
        self._calendar_store.reset({"events": fixture.get("events", [])})
        self._messaging_store.reset({"messages": fixture.get("messages", [])})
        self._note_store.reset({"notes": fixture.get("notes", {})})
        self._search_stub.reset(
            {k: fixture[k] for k in
             ("search_performed", "last_query", "last_result", "history", "fixture_results")
             if k in fixture}
        )
        self._action_log = []
        self._model_used = None

        self._stop_picoclaw_process()
        self._write_picoclaw_config()
        self._picoclaw_proc = self._start_picoclaw_process()

    @property
    def system_name(self) -> str:
        return "picoclaw"

    @property
    def system_version(self) -> str:
        try:
            result = subprocess.run(
                [self._binary, "--version"],
                capture_output=True, text=True, timeout=5
            )
            return result.stdout.strip() or result.stderr.strip() or "unknown"
        except Exception:
            return "unknown"
