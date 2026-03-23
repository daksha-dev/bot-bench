"""Adapter factory — instantiates the correct adapter by name."""

from __future__ import annotations

from runner.adapters.base import AgentAdapter
from runner.adapters.exceptions import AdapterNotAvailableError


def get_adapter(adapter_name: str, config: dict | None = None) -> AgentAdapter:
    """Instantiate an adapter by name.

    Args:
        adapter_name: One of 'mock', 'openclaw', 'picoclaw', 'kiloclaw'.
        config:       Optional keyword arguments forwarded to the adapter constructor.
                      Defaults to {} (all adapter defaults apply).

    Returns:
        An instantiated AgentAdapter.

    Raises:
        ValueError: if adapter_name is not recognised.
        AdapterNotAvailableError: if the adapter's prerequisites are not met
            (missing binary, missing credentials, unreachable Gateway, etc.).
    """
    if config is None:
        config = {}

    if adapter_name == "mock":
        from runner.adapters.mock_adapter import MockAdapter
        return MockAdapter(**config)

    if adapter_name == "openclaw":
        from runner.adapters.openclaw import OpenClawAdapter
        return OpenClawAdapter(**config)

    if adapter_name == "picoclaw":
        from runner.adapters.picoclaw import PicoClawAdapter
        return PicoClawAdapter(**config)

    if adapter_name == "kiloclaw":
        from runner.adapters.kiloclaw import KiloClawAdapter
        return KiloClawAdapter(**config)

    raise ValueError(
        f"Unknown adapter: '{adapter_name}'. "
        f"Choose from: mock, openclaw, picoclaw, kiloclaw"
    )
