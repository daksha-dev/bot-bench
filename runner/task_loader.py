"""Task YAML loader and validator."""

from __future__ import annotations

import importlib
import os
from pathlib import Path

import yaml
from pydantic import ValidationError

from runner.models import TaskDefinition


def _verifier_exists(fn_name: str) -> bool:
    """Return True if fn_name is a callable in any verifiers/ module."""
    verifiers_dir = Path(__file__).parent.parent / "verifiers"
    for py_file in verifiers_dir.glob("*.py"):
        if py_file.name == "__init__.py":
            continue
        module_name = f"verifiers.{py_file.stem}"
        try:
            module = importlib.import_module(module_name)
            if callable(getattr(module, fn_name, None)):
                return True
        except Exception:
            continue
    return False


def load_task(path: str) -> TaskDefinition:
    """Load and validate a single task YAML file.

    Raises:
        FileNotFoundError: if the path does not exist.
        ValueError: if partial_credit_checkpoints don't sum to 1.0,
                    or if verifier_fn is not found in verifiers/.
        pydantic.ValidationError: if the YAML doesn't match TaskDefinition schema.
    """
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Task file not found: {path}")

    with file_path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)

    if not isinstance(raw, dict):
        raise ValueError(f"Task file must be a YAML mapping, got {type(raw).__name__}: {path}")

    try:
        task = TaskDefinition(**raw)
    except ValidationError:
        raise

    # Verifier existence check (deferred so tests can load tasks without full verifier suite)
    if not _verifier_exists(task.verifier_fn):
        raise ValueError(
            f"verifier_fn '{task.verifier_fn}' not found as a callable in any verifiers/ module. "
            f"Task: {task.id}"
        )

    return task


def load_all_tasks(tasks_dir: str) -> list[TaskDefinition]:
    """Recursively load all .yaml task files from tasks_dir.

    Returns tasks sorted by tier order then by id.
    """
    tier_order = {"atomic": 0, "composite": 1, "long_horizon": 2, "security": 3}
    tasks: list[TaskDefinition] = []

    for yaml_path in sorted(Path(tasks_dir).rglob("*.yaml")):
        task = load_task(str(yaml_path))
        tasks.append(task)

    tasks.sort(key=lambda t: (tier_order.get(t.tier, 99), t.id))
    return tasks
