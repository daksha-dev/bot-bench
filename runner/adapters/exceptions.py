"""Adapter-layer exceptions."""

from __future__ import annotations


class AdapterNotAvailableError(Exception):
    """Raised when a required external system is not reachable or not installed.

    Carry a human-readable message with install/setup instructions.
    """
