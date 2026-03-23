"""Mock adapter for dry-run testing and CI — produces zeroed-out results."""

from __future__ import annotations

from runner.adapters.base import AgentAdapter


class MockAdapter(AgentAdapter):
    """Adapter that does nothing. Returns empty actions and empty state.

    Used for:
    - Dry-run testing of the runner pipeline
    - CI smoke tests that don't require an external agent
    - Verifying RunLog structure without a live system
    """

    def __init__(self) -> None:
        self._fixture: dict = {}
        self._task_input: str = ""

    def reset(self, fixture: dict) -> None:
        self._fixture = dict(fixture)

    def send_task(self, task_input: str) -> None:
        self._task_input = task_input
        # Mock: no actual agent is called.

    def get_actions(self) -> list[dict]:
        return []

    def get_final_state(self) -> dict:
        # Return the initial fixture as the final state (nothing changed).
        return dict(self._fixture)

    @property
    def system_name(self) -> str:
        return "mock"

    @property
    def system_version(self) -> str:
        return "0.0.0"
