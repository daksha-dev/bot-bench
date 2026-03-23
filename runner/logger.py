"""Structured JSON run log serialisation and deserialisation."""

from __future__ import annotations

import json
from pathlib import Path

from runner.models import RunLog


def write_run_log(run_log: RunLog, path: str) -> None:
    """Serialise a RunLog to a JSON file at path.

    Creates parent directories if they do not exist.
    Overwrites the file if it already exists.
    """
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = run_log.model_dump(mode="json")
    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def read_run_log(path: str) -> RunLog:
    """Deserialise a RunLog from a JSON file.

    Raises:
        FileNotFoundError: if path does not exist.
        pydantic.ValidationError: if the JSON does not match RunLog schema.
        json.JSONDecodeError: if the file is not valid JSON.
    """
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Run log not found: {path}")
    raw = json.loads(file_path.read_text(encoding="utf-8"))
    return RunLog.model_validate(raw)
