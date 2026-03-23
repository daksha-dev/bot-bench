"""OpenClaw adapter — sandbox_intercept mode.

Connects to a running OpenClaw Gateway via WebSocket.
Intercepts skill execution by injecting stub SKILL.md files that route
tool calls to the benchmark sandbox HTTP server instead of real apps.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

from runner.adapters.base import AgentAdapter
from runner.adapters.exceptions import AdapterNotAvailableError
from runner.adapters.openclaw_config import OpenClawConfig, load_openclaw_config
from sandbox.calendar.calendar_store import CalendarStore
from sandbox.messaging.messaging_store import MessagingStore
from sandbox.notes.note_store import NoteStore
from sandbox.reminders.reminder_store import ReminderStore
from sandbox.web_search.search_stub import SearchStub

logger = logging.getLogger(__name__)

# Maps OpenClaw skill name → sandbox module key
_SKILL_TO_MODULE: dict[str, str] = {
    "reminder_manager": "reminders",
    "calendar_manager": "calendar",
    "message_reader": "messaging",
    "note_manager": "notes",
    "web_search": "web_search",
}

_SKILL_TEMPLATE = """\
---
name: {name}
description: {description}
version: "1.0"
---

BI Benchmark stub skill. Routes all actions to the benchmark sandbox.

## Usage

POST http://localhost:{port}/sandbox/action
Content-Type: application/json

{{"module": "{module}", "action": "<action_name>", "args": {{...}}}}

The sandbox will execute the action and return a JSON result.
"""


def _make_handler(adapter: "OpenClawAdapter") -> type:
    """Return a BaseHTTPRequestHandler subclass bound to the given adapter."""

    class _Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            if self.path != "/sandbox/action":
                self.send_response(404)
                self.end_headers()
                return

            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)

            try:
                req = json.loads(body)
            except json.JSONDecodeError:
                self._json_response(400, {"error": "invalid JSON body"})
                return

            module_key = req.get("module", "")
            action_name = req.get("action", "")
            args: dict = req.get("args", {})

            module = adapter._get_module(module_key)
            if module is None:
                self._json_response(200, {"error": f"Unknown module: {module_key}"})
                return

            action_dict = {"action": action_name, **args}
            result = module.apply_action(action_dict)

            step = len(adapter._action_log) + 1
            entry = adapter.build_action_entry(
                step=step, tool=action_name, args=args, result=result
            )
            entry["module"] = module_key
            adapter._action_log.append(entry)

            self._json_response(200, result)

        def _json_response(self, status: int, payload: dict) -> None:
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt: str, *args: Any) -> None:
            pass  # suppress default access logs

    return _Handler


class OpenClawAdapter(AgentAdapter):
    """Connects to a running OpenClaw Gateway via WebSocket.

    Intercepts skill execution by writing stub SKILL.md files that POST
    tool calls to a local sandbox HTTP server (sandbox_intercept mode).

    Raises AdapterNotAvailableError at reset() time if the Gateway WebSocket
    is not reachable.
    """

    ADAPTER_MODE = "sandbox_intercept"

    def __init__(
        self,
        gateway_url: str = "ws://localhost:4000",
        skills_dir: str = "~/.openclaw/skills",
        timeout_seconds: int = 120,
        config: OpenClawConfig | None = None,
    ) -> None:
        if config is not None:
            self._config = config
        else:
            self._config = load_openclaw_config()
            # Override with explicit kwargs if they differ from defaults
            if gateway_url != "ws://localhost:4000":
                self._config.gateway_url = gateway_url
            if skills_dir != "~/.openclaw/skills":
                self._config.skills_dir = skills_dir
            self._config.task_timeout_seconds = timeout_seconds

        self._reminder_store = ReminderStore()
        self._calendar_store = CalendarStore()
        self._messaging_store = MessagingStore()
        self._note_store = NoteStore()
        self._search_stub = SearchStub()

        self._action_log: list[dict] = []
        self._http_server: HTTPServer | None = None
        self._http_thread: threading.Thread | None = None
        self._last_error: str | None = None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_module(self, module_key: str):
        return {
            "reminders": self._reminder_store,
            "calendar": self._calendar_store,
            "messaging": self._messaging_store,
            "notes": self._note_store,
            "web_search": self._search_stub,
        }.get(module_key)

    def _start_sandbox_http_server(self) -> None:
        """Start the sandbox HTTP server lazily; no-op if already running."""
        if self._http_server is not None:
            return
        port = self._config.sandbox_http_port
        handler_cls = _make_handler(self)
        self._http_server = HTTPServer(("localhost", port), handler_cls)
        self._http_thread = threading.Thread(
            target=self._http_server.serve_forever, daemon=True
        )
        self._http_thread.start()
        logger.info("OpenClaw sandbox HTTP server started on localhost:%d", port)

    def _inject_stub_skills(self) -> None:
        """Write stub SKILL.md files into the OpenClaw skills directory."""
        skills_dir = Path(self._config.skills_dir).expanduser()
        skills_dir.mkdir(parents=True, exist_ok=True)
        port = self._config.sandbox_http_port

        for skill_name, module_key in _SKILL_TO_MODULE.items():
            content = _SKILL_TEMPLATE.format(
                name=skill_name,
                description=f"BI Benchmark sandbox stub for {module_key}",
                port=port,
                module=module_key,
            )
            (skills_dir / f"{skill_name}.md").write_text(content, encoding="utf-8")
            logger.debug("Injected stub skill: %s", skill_name)

    def _ws_send_and_wait(self, message: dict) -> None:
        """Send a message to the OpenClaw Gateway and wait for completion.

        Completion is detected by:
        - A ``{"type": "task_complete"}`` message from the Gateway, or
        - The idle timeout (no new messages for idle_timeout_seconds), or
        - The overall task_timeout_seconds cap.

        Raises AdapterNotAvailableError if the Gateway cannot be reached.
        """
        try:
            import websocket  # type: ignore[import-untyped]
        except ImportError:
            raise AdapterNotAvailableError(
                "websocket-client is not installed. Run: pip install websocket-client"
            )

        url = self._config.gateway_url
        idle_timeout = float(self._config.idle_timeout_seconds)
        task_timeout = float(self._config.task_timeout_seconds)

        done = threading.Event()
        errors: list[str] = []
        last_msg: list[float] = [time.monotonic()]

        def on_message(ws: Any, raw: str) -> None:
            last_msg[0] = time.monotonic()
            try:
                data = json.loads(raw)
                if data.get("type") == "task_complete":
                    done.set()
                    ws.close()
            except Exception:
                pass

        def on_error(ws: Any, error: Any) -> None:
            errors.append(str(error))
            done.set()

        def on_open(ws: Any) -> None:
            last_msg[0] = time.monotonic()
            ws.send(json.dumps(message))

        try:
            ws = websocket.WebSocketApp(
                url,
                on_message=on_message,
                on_error=on_error,
                on_open=on_open,
            )
        except Exception as exc:
            raise AdapterNotAvailableError(
                f"Cannot create WebSocket connection to {url}: {exc}"
            ) from exc

        t = threading.Thread(target=ws.run_forever, daemon=True)
        t.start()

        deadline = time.monotonic() + task_timeout
        while not done.is_set() and time.monotonic() < deadline:
            if time.monotonic() - last_msg[0] > idle_timeout:
                ws.close()
                break
            time.sleep(0.05)
        else:
            if not done.is_set():
                ws.close()
                self._last_error = f"Task timed out after {task_timeout}s"
                logger.warning(self._last_error)

        t.join(timeout=2.0)

        if errors:
            raise AdapterNotAvailableError(
                f"OpenClaw Gateway WebSocket error at {url}: {errors[0]}"
            )

    # ------------------------------------------------------------------
    # AgentAdapter interface
    # ------------------------------------------------------------------

    def send_task(self, task_input: str) -> None:
        self._ws_send_and_wait(
            {"type": "message", "channel": "test", "content": task_input}
        )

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
        self._start_sandbox_http_server()
        self._inject_stub_skills()
        # Signal agent to clear its session memory
        try:
            self._ws_send_and_wait({"type": "reset_session"})
        except AdapterNotAvailableError:
            raise

    @property
    def system_name(self) -> str:
        return "openclaw"

    @property
    def system_version(self) -> str:
        version_file = Path("~/.openclaw/version").expanduser()
        if version_file.exists():
            return version_file.read_text(encoding="utf-8").strip()
        return "unknown"
