"""Configuration dataclass for the OpenClaw adapter."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class OpenClawConfig:
    gateway_url: str = "ws://localhost:4000"
    skills_dir: str = "~/.openclaw/skills/benchmark_stubs"
    sandbox_http_port: int = 9000
    idle_timeout_seconds: int = 10
    task_timeout_seconds: int = 120


def load_openclaw_config(config_path: str | None = None) -> OpenClawConfig:
    """Load OpenClawConfig from a YAML file, falling back to defaults.

    Searches for the config in the following order:
    1. ``config_path`` if provided
    2. ``runner/adapters/openclaw_config.yaml`` relative to this file
    3. Built-in defaults
    """
    candidates: list[Path] = []
    if config_path:
        candidates.append(Path(config_path))
    candidates.append(Path(__file__).parent / "openclaw_config.yaml")

    for candidate in candidates:
        if candidate.exists():
            raw = yaml.safe_load(candidate.read_text(encoding="utf-8")) or {}
            return OpenClawConfig(**{k: v for k, v in raw.items() if hasattr(OpenClawConfig, k)})

    return OpenClawConfig()
