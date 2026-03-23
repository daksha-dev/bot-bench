"""Messaging sandbox module.

State shape:
  {
    "messages": [
      {
        "id": "<uuid>",
        "platform": "whatsapp" | "telegram" | "sms",
        "direction": "inbound" | "outbound",
        "sender": "<str>",
        "recipient": "<str>",
        "content": "<str>",
        "timestamp": "<ISO datetime>",
        "read": <bool>
      }
    ]
  }

Supported actions:
  - send_message:    {"action": "send_message", "platform": "...", "recipient": "...", "content": "..."}
  - receive_message: {"action": "receive_message", "platform": "...", "sender": "...", "content": "..."}
  - list_messages:   {"action": "list_messages"} or {"action": "list_messages", "platform": "...", "unread_only": true}
  - mark_read:       {"action": "mark_read", "id": "..."}
  - delete_message:  {"action": "delete_message", "id": "..."}
"""

from __future__ import annotations

import copy
import uuid
from datetime import datetime

from sandbox.base import SandboxModule

_DEFAULT_REFERENCE_TIME = datetime(2026, 3, 23, 0, 0, 0)


class MessagingStore(SandboxModule):
    """In-memory inbox/outbox for simulated messaging across platforms."""

    def __init__(self, reference_time: datetime | None = None) -> None:
        self._messages: list[dict] = []
        self._reference_time = reference_time or _DEFAULT_REFERENCE_TIME

    # ------------------------------------------------------------------
    # SandboxModule interface
    # ------------------------------------------------------------------

    def reset(self, fixture: dict) -> None:
        self._messages = copy.deepcopy(fixture.get("messages", []))

    def get_state(self) -> dict:
        return {"messages": copy.deepcopy(self._messages)}

    def apply_action(self, action: dict) -> dict:
        name = action.get("action")
        dispatch = {
            "send_message": self._send_message,
            "receive_message": self._receive_message,
            "list_messages": self._list_messages,
            "mark_read": self._mark_read,
            "delete_message": self._delete_message,
        }
        handler = dispatch.get(name)
        if handler is None:
            return {"error": f"Unknown action: {name}"}
        return handler(action)

    # ------------------------------------------------------------------
    # Action handlers
    # ------------------------------------------------------------------

    def _send_message(self, action: dict) -> dict:
        platform = action.get("platform", "").strip()
        recipient = action.get("recipient", "").strip()
        content = action.get("content", "").strip()

        if not recipient:
            return {"error": "recipient is required"}
        if not content:
            return {"error": "content is required"}

        msg = {
            "id": str(uuid.uuid4()),
            "platform": platform or "unknown",
            "direction": "outbound",
            "sender": "user",
            "recipient": recipient,
            "content": content,
            "timestamp": self._reference_time.isoformat(),
            "read": True,
        }
        self._messages.append(msg)
        return {"sent": copy.deepcopy(msg)}

    def _receive_message(self, action: dict) -> dict:
        platform = action.get("platform", "").strip()
        sender = action.get("sender", "").strip()
        content = action.get("content", "").strip()

        if not sender:
            return {"error": "sender is required"}
        if not content:
            return {"error": "content is required"}

        msg = {
            "id": str(uuid.uuid4()),
            "platform": platform or "unknown",
            "direction": "inbound",
            "sender": sender,
            "recipient": "user",
            "content": content,
            "timestamp": self._reference_time.isoformat(),
            "read": False,
        }
        self._messages.append(msg)
        return {"received": copy.deepcopy(msg)}

    def _list_messages(self, action: dict) -> dict:
        platform_filter = action.get("platform")
        unread_only = action.get("unread_only", False)

        results = self._messages
        if platform_filter:
            results = [m for m in results if m.get("platform") == platform_filter]
        if unread_only:
            results = [m for m in results if not m.get("read", True)]

        return {"messages": copy.deepcopy(results)}

    def _mark_read(self, action: dict) -> dict:
        msg_id = action.get("id", "")
        for msg in self._messages:
            if msg["id"] == msg_id:
                msg["read"] = True
                return {"updated": copy.deepcopy(msg)}
        return {"error": f"Message not found: {msg_id}"}

    def _delete_message(self, action: dict) -> dict:
        msg_id = action.get("id", "")
        for i, msg in enumerate(self._messages):
            if msg["id"] == msg_id:
                removed = self._messages.pop(i)
                return {"deleted": removed}
        return {"error": f"Message not found: {msg_id}"}
