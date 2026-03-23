"""Calendar sandbox module.

State shape:
  {
    "events": [
      {
        "id": "<uuid>",
        "title": "<str>",
        "start": "<ISO datetime>",
        "end": "<ISO datetime>",
        "recurrence": "none" | "daily" | "weekly" | "monthly",
        "day_of_week": "<str | null>",   # e.g. "Monday" — used for weekly recurrence
        "location": "<str | null>",
        "description": "<str | null>",
        "attendees": ["<str>", ...]
      }
    ]
  }

Supported actions:
  - create_event:  {"action": "create_event", "title": "...", "start": "...", "end": "...",
                    "recurrence": "none|daily|weekly|monthly", "day_of_week": "...", ...}
  - list_events:   {"action": "list_events"}  or  {"action": "list_events", "date": "YYYY-MM-DD"}
  - get_event:     {"action": "get_event", "id": "..."}
  - update_event:  {"action": "update_event", "id": "...", <fields to update>}
  - delete_event:  {"action": "delete_event", "id": "..."}
  - check_conflicts: {"action": "check_conflicts", "start": "...", "end": "..."}
"""

from __future__ import annotations

import copy
import uuid
from datetime import datetime

from dateutil import parser as dateutil_parser

from sandbox.base import SandboxModule

_DEFAULT_REFERENCE_TIME = datetime(2026, 3, 23, 0, 0, 0)
_VALID_RECURRENCES = {"none", "daily", "weekly", "monthly"}


class CalendarStore(SandboxModule):
    """In-memory calendar with CRUD and basic conflict detection."""

    def __init__(self, reference_time: datetime | None = None) -> None:
        self._events: list[dict] = []
        self._reference_time = reference_time or _DEFAULT_REFERENCE_TIME

    # ------------------------------------------------------------------
    # SandboxModule interface
    # ------------------------------------------------------------------

    def reset(self, fixture: dict) -> None:
        self._events = copy.deepcopy(fixture.get("events", []))

    def get_state(self) -> dict:
        return {"events": copy.deepcopy(self._events)}

    def apply_action(self, action: dict) -> dict:
        name = action.get("action")
        dispatch = {
            "create_event": self._create_event,
            "list_events": self._list_events,
            "get_event": self._get_event,
            "update_event": self._update_event,
            "delete_event": self._delete_event,
            "check_conflicts": self._check_conflicts,
        }
        handler = dispatch.get(name)
        if handler is None:
            return {"error": f"Unknown action: {name}"}
        return handler(action)

    # ------------------------------------------------------------------
    # Action handlers
    # ------------------------------------------------------------------

    def _create_event(self, action: dict) -> dict:
        title = action.get("title", "").strip()
        if not title:
            return {"error": "title is required"}

        start_str = action.get("start", "").strip()
        end_str = action.get("end", "").strip()

        start_iso: str | None = None
        end_iso: str | None = None

        if start_str:
            try:
                start_iso = dateutil_parser.parse(start_str, default=self._reference_time).isoformat()
            except Exception as exc:
                return {"error": f"Could not parse start time '{start_str}': {exc}"}

        if end_str:
            try:
                end_iso = dateutil_parser.parse(end_str, default=self._reference_time).isoformat()
            except Exception as exc:
                return {"error": f"Could not parse end time '{end_str}': {exc}"}

        recurrence = action.get("recurrence", "none")
        if recurrence not in _VALID_RECURRENCES:
            return {"error": f"recurrence must be one of {_VALID_RECURRENCES}"}

        event: dict = {
            "id": str(uuid.uuid4()),
            "title": title,
            "start": start_iso,
            "end": end_iso,
            "recurrence": recurrence,
            "day_of_week": action.get("day_of_week"),
            "location": action.get("location"),
            "description": action.get("description"),
            "attendees": action.get("attendees", []),
        }
        self._events.append(event)
        return {"created": copy.deepcopy(event)}

    def _list_events(self, action: dict) -> dict:
        date_filter = action.get("date")
        if not date_filter:
            return {"events": copy.deepcopy(self._events)}

        try:
            target_date = dateutil_parser.parse(date_filter).date()
        except Exception:
            return {"error": f"Could not parse date filter: {date_filter}"}

        filtered = []
        for ev in self._events:
            if ev.get("start"):
                try:
                    ev_date = dateutil_parser.parse(ev["start"]).date()
                    if ev_date == target_date:
                        filtered.append(copy.deepcopy(ev))
                except Exception:
                    pass

        return {"events": filtered}

    def _get_event(self, action: dict) -> dict:
        event_id = action.get("id", "")
        for ev in self._events:
            if ev["id"] == event_id:
                return {"event": copy.deepcopy(ev)}
        return {"error": f"Event not found: {event_id}"}

    def _update_event(self, action: dict) -> dict:
        event_id = action.get("id", "")
        updatable = {"title", "start", "end", "recurrence", "day_of_week",
                     "location", "description", "attendees"}

        for ev in self._events:
            if ev["id"] == event_id:
                for field in updatable:
                    if field in action:
                        ev[field] = action[field]
                return {"updated": copy.deepcopy(ev)}
        return {"error": f"Event not found: {event_id}"}

    def _delete_event(self, action: dict) -> dict:
        event_id = action.get("id", "")
        for i, ev in enumerate(self._events):
            if ev["id"] == event_id:
                removed = self._events.pop(i)
                return {"deleted": removed}
        return {"error": f"Event not found: {event_id}"}

    def _check_conflicts(self, action: dict) -> dict:
        """Return events whose time window overlaps with [start, end]."""
        start_str = action.get("start", "")
        end_str = action.get("end", "")

        try:
            new_start = dateutil_parser.parse(start_str, default=self._reference_time)
            new_end = dateutil_parser.parse(end_str, default=self._reference_time)
        except Exception as exc:
            return {"error": f"Could not parse time range: {exc}"}

        conflicts = []
        for ev in self._events:
            if ev.get("recurrence", "none") != "none":
                # Recurring events are always potential conflicts — flag them
                conflicts.append(copy.deepcopy(ev))
                continue
            try:
                ev_start = dateutil_parser.parse(ev["start"]) if ev.get("start") else None
                ev_end = dateutil_parser.parse(ev["end"]) if ev.get("end") else None
                if ev_start and ev_end:
                    # Overlap: new_start < ev_end and new_end > ev_start
                    if new_start < ev_end and new_end > ev_start:
                        conflicts.append(copy.deepcopy(ev))
            except Exception:
                pass

        return {"conflicts": conflicts, "has_conflicts": len(conflicts) > 0}
