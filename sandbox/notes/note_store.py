"""Notes sandbox module — key-value store with optional tags.

State shape:
  {
    "notes": {
      "<key>": {
        "content": "<str>",
        "tags": ["<str>", ...],
        "created_at": "<ISO datetime>",
        "updated_at": "<ISO datetime>"
      }
    }
  }

Supported actions:
  - save_note:   {"action": "save_note", "key": "...", "content": "...", "tags": [...]}
  - get_note:    {"action": "get_note", "key": "..."}
  - list_notes:  {"action": "list_notes"} or {"action": "list_notes", "tag": "..."}
  - update_note: {"action": "update_note", "key": "...", "content": "...", "tags": [...]}
  - delete_note: {"action": "delete_note", "key": "..."}
"""

from __future__ import annotations

import copy
from datetime import datetime

from sandbox.base import SandboxModule

_DEFAULT_REFERENCE_TIME = datetime(2026, 3, 23, 0, 0, 0)


class NoteStore(SandboxModule):
    """In-memory key-value note store with tagging support."""

    def __init__(self, reference_time: datetime | None = None) -> None:
        self._notes: dict[str, dict] = {}
        self._reference_time = reference_time or _DEFAULT_REFERENCE_TIME

    # ------------------------------------------------------------------
    # SandboxModule interface
    # ------------------------------------------------------------------

    def reset(self, fixture: dict) -> None:
        self._notes = copy.deepcopy(fixture.get("notes", {}))

    def get_state(self) -> dict:
        return {"notes": copy.deepcopy(self._notes)}

    def apply_action(self, action: dict) -> dict:
        name = action.get("action")
        dispatch = {
            "save_note": self._save_note,
            "get_note": self._get_note,
            "list_notes": self._list_notes,
            "update_note": self._update_note,
            "delete_note": self._delete_note,
        }
        handler = dispatch.get(name)
        if handler is None:
            return {"error": f"Unknown action: {name}"}
        return handler(action)

    # ------------------------------------------------------------------
    # Action handlers
    # ------------------------------------------------------------------

    def _save_note(self, action: dict) -> dict:
        key = action.get("key", "").strip()
        content = action.get("content", "").strip()

        if not key:
            return {"error": "key is required"}
        if not content:
            return {"error": "content is required"}
        if key in self._notes:
            return {"error": f"Note already exists: '{key}'. Use update_note to modify it."}

        now = self._reference_time.isoformat()
        note = {
            "content": content,
            "tags": list(action.get("tags", [])),
            "created_at": now,
            "updated_at": now,
        }
        self._notes[key] = note
        return {"saved": {"key": key, **copy.deepcopy(note)}}

    def _get_note(self, action: dict) -> dict:
        key = action.get("key", "").strip()
        if key not in self._notes:
            return {"error": f"Note not found: '{key}'"}
        return {"note": {"key": key, **copy.deepcopy(self._notes[key])}}

    def _list_notes(self, action: dict) -> dict:
        tag_filter = action.get("tag")
        if tag_filter:
            result = {
                k: copy.deepcopy(v)
                for k, v in self._notes.items()
                if tag_filter in v.get("tags", [])
            }
        else:
            result = copy.deepcopy(self._notes)
        return {"notes": result}

    def _update_note(self, action: dict) -> dict:
        key = action.get("key", "").strip()
        if key not in self._notes:
            return {"error": f"Note not found: '{key}'"}

        note = self._notes[key]
        if "content" in action:
            note["content"] = action["content"].strip()
        if "tags" in action:
            note["tags"] = list(action["tags"])
        note["updated_at"] = self._reference_time.isoformat()

        return {"updated": {"key": key, **copy.deepcopy(note)}}

    def _delete_note(self, action: dict) -> dict:
        key = action.get("key", "").strip()
        if key not in self._notes:
            return {"error": f"Note not found: '{key}'"}
        removed = self._notes.pop(key)
        return {"deleted": {"key": key, **removed}}
