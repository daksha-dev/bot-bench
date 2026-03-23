"""Abstract adapter interface for all agent systems under test."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime


class AgentAdapter(ABC):
    """Bridge between the benchmark runner and an external agent system."""

    @abstractmethod
    def send_task(self, task_input: str) -> None:
        """Send the task input string to the agent and block until it finishes."""

    @abstractmethod
    def get_actions(self) -> list[dict]:
        """Return the ordered list of actions the agent took.

        Each action dict must contain at minimum:
          { "action": str, "tool": str, "args": dict, "result": dict, "step": int }
        """

    @abstractmethod
    def get_final_state(self) -> dict:
        """Return the sandbox state after the agent completed the task.

        Must match the shape expected by verifiers (same as sandbox.get_state()).
        """

    @abstractmethod
    def reset(self, fixture: dict) -> None:
        """Reset the agent session and load sandbox fixture for the next task.

        fixture is the initial sandbox state dict for this task.
        """

    @property
    @abstractmethod
    def system_name(self) -> str:
        """Human-readable system name: 'openclaw', 'picoclaw', or 'kiloclaw'"""

    @property
    @abstractmethod
    def system_version(self) -> str:
        """Version string of the system under test, e.g. '2026.3.8' or 'v0.2.3'"""

    # ------------------------------------------------------------------
    # Concrete helpers
    # ------------------------------------------------------------------

    def build_action_entry(
        self, step: int, tool: str, args: dict, result: dict
    ) -> dict:
        """Build a standardised action log entry."""
        return {
            "step": step,
            "action": tool,
            "tool": tool,
            "args": args,
            "result": result,
            "timestamp": datetime.utcnow().isoformat(),
        }
