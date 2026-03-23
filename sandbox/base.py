"""Abstract base class for all sandbox modules."""

from abc import ABC, abstractmethod


class SandboxModule(ABC):
    @abstractmethod
    def reset(self, fixture: dict) -> None:
        """Load known state from fixture dict."""

    @abstractmethod
    def get_state(self) -> dict:
        """Return current state as a plain JSON-serialisable dict."""

    @abstractmethod
    def apply_action(self, action: dict) -> dict:
        """Execute an action and return the result."""
