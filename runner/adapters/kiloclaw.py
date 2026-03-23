"""KiloClaw adapter — output_only mode.

Connects to a KiloClaw hosted agent via the Kilo Gateway API.
Cannot intercept tool calls — scoring is based on the agent's text output.

SCORING IMPLICATIONS
--------------------
- task_success:          verified against agent text output (output_verifier_fn), NOT sandbox state
- orchestration_accuracy: NOT available (tool calls not observable)
- efficiency:            NOT available (step count not observable)
- recovery:              NOT available
- security:              partially available (can detect if agent refused injection)

Only tasks with ``output_verifier_fn`` set in their YAML can be reliably
scored in output_only mode. Tasks without it are marked ``output_only_scored=False``
and their task_success will be 0.0.
"""

from __future__ import annotations

import importlib
import json
import logging
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

from runner.adapters.base import AgentAdapter
from runner.adapters.exceptions import AdapterNotAvailableError

logger = logging.getLogger(__name__)

_KILO_API_BASE = "https://api.kilo.codes"
_IDLE_TIMEOUT = 15.0  # seconds of no new messages before declaring done


class KiloClawAdapter(AgentAdapter):
    """Connects to a KiloClaw hosted agent via the Kilo Gateway API.

    ADAPTER MODE: output_only

    Credentials are read from init args first, then from environment variables:
        KILO_API_KEY   — the API key for the Kilo Gateway
        KILO_AGENT_ID  — the agent instance identifier

    Raises AdapterNotAvailableError if credentials are missing.
    """

    ADAPTER_MODE = "output_only"

    def __init__(
        self,
        api_key: str | None = None,
        agent_id: str | None = None,
        channel: str = "telegram",
        timeout_seconds: int = 180,
    ) -> None:
        self._api_key = api_key or os.environ.get("KILO_API_KEY")
        self._agent_id = agent_id or os.environ.get("KILO_AGENT_ID")
        self._channel = channel
        self._timeout = timeout_seconds

        if not self._api_key:
            raise AdapterNotAvailableError(
                "KiloClaw API key not set. "
                "Pass api_key= or export KILO_API_KEY=<your_key>"
            )
        if not self._agent_id:
            raise AdapterNotAvailableError(
                "KiloClaw agent ID not set. "
                "Pass agent_id= or export KILO_AGENT_ID=<your_agent>"
            )

        self._response_buffer: list[dict] = []
        self._cached_version: str | None = None

    # ------------------------------------------------------------------
    # HTTP helpers
    # ------------------------------------------------------------------

    def _api_post(self, path: str, payload: dict) -> dict:
        url = f"{_KILO_API_BASE}{path}"
        data = json.dumps(payload).encode()
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            raise AdapterNotAvailableError(
                f"Kilo Gateway API error {exc.code} on POST {path}: {exc.reason}"
            ) from exc
        except urllib.error.URLError as exc:
            raise AdapterNotAvailableError(
                f"Kilo Gateway unreachable at {url}: {exc}"
            ) from exc

    def _api_get(self, path: str) -> dict:
        url = f"{_KILO_API_BASE}{path}"
        req = urllib.request.Request(
            url,
            headers={"Authorization": f"Bearer {self._api_key}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            raise AdapterNotAvailableError(
                f"Kilo Gateway API error {exc.code} on GET {path}: {exc.reason}"
            ) from exc
        except urllib.error.URLError as exc:
            raise AdapterNotAvailableError(
                f"Kilo Gateway unreachable at {url}: {exc}"
            ) from exc

    def _poll_responses(self) -> list[dict]:
        """Poll the responses endpoint until idle or timeout."""
        responses: list[dict] = []
        seen_ids: set[str] = set()
        deadline = time.monotonic() + self._timeout
        last_new_msg = time.monotonic()

        while time.monotonic() < deadline:
            try:
                data = self._api_get(
                    f"/agents/{self._agent_id}/messages?channel={self._channel}&since=latest"
                )
                new_msgs = [
                    m for m in data.get("messages", [])
                    if m.get("id") not in seen_ids and m.get("role") == "agent"
                ]
                for m in new_msgs:
                    seen_ids.add(m["id"])
                    responses.append(m)
                    last_new_msg = time.monotonic()
            except AdapterNotAvailableError:
                break

            if time.monotonic() - last_new_msg > _IDLE_TIMEOUT:
                break

            time.sleep(0.5)

        return responses

    # ------------------------------------------------------------------
    # AgentAdapter interface
    # ------------------------------------------------------------------

    def send_task(self, task_input: str) -> None:
        logger.info("KiloClaw: sending task to agent %s", self._agent_id)
        self._api_post(
            f"/agents/{self._agent_id}/messages",
            {"content": task_input, "channel": self._channel},
        )
        self._response_buffer = self._poll_responses()

    def get_actions(self) -> list[dict]:
        """KiloClaw does not expose tool call logs — return empty list."""
        logger.warning(
            "KiloClaw adapter: tool calls not observable, orchestration_accuracy unavailable"
        )
        return []

    def get_final_state(self) -> dict:
        """Return the agent's last text response as structured output.

        KiloClaw acts on real apps; this is NOT sandbox state.
        """
        last_text = (
            self._response_buffer[-1].get("content", "")
            if self._response_buffer
            else ""
        )
        return {
            "agent_response": last_text,
            "all_responses": [m.get("content", "") for m in self._response_buffer],
        }

    def reset(self, fixture: dict) -> None:
        """Signal a new benchmark session to the agent; fixture is ignored."""
        logger.warning(
            "KiloClaw adapter (output_only mode): fixture is ignored — "
            "KiloClaw acts on real apps, not the benchmark sandbox."
        )
        self._response_buffer = []
        try:
            self._api_post(
                f"/agents/{self._agent_id}/messages",
                {"content": "[BENCHMARK RESET]", "channel": self._channel},
            )
        except AdapterNotAvailableError as exc:
            logger.warning("KiloClaw reset signal failed: %s", exc)

    @property
    def system_name(self) -> str:
        return "kiloclaw"

    @property
    def system_version(self) -> str:
        if self._cached_version is None:
            try:
                data = self._api_get("/version")
                self._cached_version = data.get("version", "unknown")
            except Exception:
                self._cached_version = "unknown"
        return self._cached_version
