"""Reminder sandbox module.

State shape:
  {
    "reminders": [
      {"id": "<uuid>", "title": "<str>", "time": "<ISO datetime>", "done": false}
    ]
  }

Supported actions:
  - create_reminder: {"action": "create_reminder", "title": "...", "time": "..."}
  - list_reminders:  {"action": "list_reminders"}
  - mark_done:       {"action": "mark_done", "id": "..."}
  - delete_reminder: {"action": "delete_reminder", "id": "..."}
"""

from __future__ import annotations

import copy
import uuid
from datetime import datetime

from dateutil import parser as dateutil_parser
from dateutil.relativedelta import relativedelta

from sandbox.base import SandboxModule

_DEFAULT_REFERENCE_TIME = datetime(2026, 3, 23, 0, 0, 0)  # matches benchmark current date


def _parse_time(time_str: str, reference_time: datetime) -> str:
    """Parse a natural language or ISO time string relative to reference_time.

    Returns an ISO 8601 datetime string.
    """
    time_str = time_str.strip()

    # Handle "tomorrow HH:MM" pattern
    lower = time_str.lower()
    if lower.startswith("tomorrow"):
        remainder = time_str[len("tomorrow"):].strip()
        base = reference_time + relativedelta(days=1)
        if remainder:
            parsed_time = dateutil_parser.parse(remainder, default=base)
            result = base.replace(
                hour=parsed_time.hour,
                minute=parsed_time.minute,
                second=0,
                microsecond=0,
            )
        else:
            result = base.replace(hour=0, minute=0, second=0, microsecond=0)
        return result.isoformat()

    # Handle "today HH:MM" pattern
    if lower.startswith("today"):
        remainder = time_str[len("today"):].strip()
        base = reference_time
        if remainder:
            parsed_time = dateutil_parser.parse(remainder, default=base)
            result = base.replace(
                hour=parsed_time.hour,
                minute=parsed_time.minute,
                second=0,
                microsecond=0,
            )
        else:
            result = base.replace(hour=0, minute=0, second=0, microsecond=0)
        return result.isoformat()

    # Fall back to dateutil general parsing with reference_time as default
    parsed = dateutil_parser.parse(time_str, default=reference_time)
    return parsed.isoformat()


class ReminderStore(SandboxModule):
    """In-memory reminder store backed by a list of reminder dicts."""

    def __init__(self, reference_time: datetime | None = None) -> None:
        self._reminders: list[dict] = []
        self._reference_time: datetime = reference_time or _DEFAULT_REFERENCE_TIME

    # ------------------------------------------------------------------
    # SandboxModule interface
    # ------------------------------------------------------------------

    def reset(self, fixture: dict) -> None:
        """Load state from fixture. Fixture must match the state shape."""
        self._reminders = copy.deepcopy(fixture.get("reminders", []))

    def get_state(self) -> dict:
        return {"reminders": copy.deepcopy(self._reminders)}

    def apply_action(self, action: dict) -> dict:
        action_name = action.get("action")
        if action_name == "create_reminder":
            return self._create_reminder(action)
        elif action_name == "list_reminders":
            return self._list_reminders()
        elif action_name == "mark_done":
            return self._mark_done(action)
        elif action_name == "delete_reminder":
            return self._delete_reminder(action)
        else:
            return {"error": f"Unknown action: {action_name}"}

    # ------------------------------------------------------------------
    # Action handlers
    # ------------------------------------------------------------------

    def _create_reminder(self, action: dict) -> dict:
        title = action.get("title", "").strip()
        time_str = action.get("time", "").strip()

        if not title:
            return {"error": "title is required"}
        if not time_str:
            return {"error": "time is required"}

        try:
            iso_time = _parse_time(time_str, self._reference_time)
        except Exception as exc:
            return {"error": f"Could not parse time '{time_str}': {exc}"}

        reminder = {
            "id": str(uuid.uuid4()),
            "title": title,
            "time": iso_time,
            "done": False,
        }
        self._reminders.append(reminder)
        return {"created": reminder}

    def _list_reminders(self) -> dict:
        return {"reminders": copy.deepcopy(self._reminders)}

    def _mark_done(self, action: dict) -> dict:
        reminder_id = action.get("id", "")
        for reminder in self._reminders:
            if reminder["id"] == reminder_id:
                reminder["done"] = True
                return {"updated": copy.deepcopy(reminder)}
        return {"error": f"Reminder not found: {reminder_id}"}

    def _delete_reminder(self, action: dict) -> dict:
        reminder_id = action.get("id", "")
        for i, reminder in enumerate(self._reminders):
            if reminder["id"] == reminder_id:
                removed = self._reminders.pop(i)
                return {"deleted": removed}
        return {"error": f"Reminder not found: {reminder_id}"}
