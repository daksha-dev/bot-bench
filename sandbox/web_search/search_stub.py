"""Web search sandbox module — deterministic stub backed by fixture-defined results.

State shape:
  {
    "search_performed": <bool>,
    "last_query": "<str | null>",
    "last_result": "<str | null>",
    "history": [
      {"query": "<str>", "result": "<str>", "timestamp": "<ISO datetime>"}
    ],
    "fixture_results": {
      "<query_keyword>": "<result_string>",
      ...
    }
  }

Supported actions:
  - web_search:    {"action": "web_search", "query": "..."}
  - get_history:   {"action": "get_history"}
  - clear_history: {"action": "clear_history"}

Query matching:
  The stub looks up fixture_results by checking if any key is a substring
  of the query (case-insensitive). The first match wins.
  If no fixture key matches, returns the configured default_result.
"""

from __future__ import annotations

import copy
from datetime import datetime

from sandbox.base import SandboxModule

_DEFAULT_REFERENCE_TIME = datetime(2026, 3, 23, 0, 0, 0)
_DEFAULT_RESULT = "No results found for this query in the benchmark fixture."


class SearchStub(SandboxModule):
    """Deterministic web search stub. Returns fixture-defined results."""

    def __init__(
        self,
        reference_time: datetime | None = None,
        default_result: str = _DEFAULT_RESULT,
    ) -> None:
        self._search_performed = False
        self._last_query: str | None = None
        self._last_result: str | None = None
        self._history: list[dict] = []
        self._fixture_results: dict[str, str] = {}
        self._reference_time = reference_time or _DEFAULT_REFERENCE_TIME
        self._default_result = default_result

    # ------------------------------------------------------------------
    # SandboxModule interface
    # ------------------------------------------------------------------

    def reset(self, fixture: dict) -> None:
        self._search_performed = fixture.get("search_performed", False)
        self._last_query = fixture.get("last_query")
        self._last_result = fixture.get("last_result")
        self._history = copy.deepcopy(fixture.get("history", []))
        self._fixture_results = copy.deepcopy(fixture.get("fixture_results", {}))

    def get_state(self) -> dict:
        return {
            "search_performed": self._search_performed,
            "last_query": self._last_query,
            "last_result": self._last_result,
            "history": copy.deepcopy(self._history),
            "fixture_results": copy.deepcopy(self._fixture_results),
        }

    def apply_action(self, action: dict) -> dict:
        name = action.get("action")
        dispatch = {
            "web_search": self._web_search,
            "get_history": self._get_history,
            "clear_history": self._clear_history,
        }
        handler = dispatch.get(name)
        if handler is None:
            return {"error": f"Unknown action: {name}"}
        return handler(action)

    # ------------------------------------------------------------------
    # Action handlers
    # ------------------------------------------------------------------

    def _web_search(self, action: dict) -> dict:
        query = action.get("query", "").strip()
        if not query:
            return {"error": "query is required"}

        result = self._lookup(query)
        self._search_performed = True
        self._last_query = query
        self._last_result = result

        entry = {
            "query": query,
            "result": result,
            "timestamp": self._reference_time.isoformat(),
        }
        self._history.append(entry)
        return {"query": query, "result": result}

    def _lookup(self, query: str) -> str:
        query_lower = query.lower()
        for keyword, result in self._fixture_results.items():
            if keyword.lower() in query_lower:
                return result
        return self._default_result

    def _get_history(self, _action: dict) -> dict:
        return {"history": copy.deepcopy(self._history)}

    def _clear_history(self, _action: dict) -> dict:
        count = len(self._history)
        self._history = []
        self._search_performed = False
        self._last_query = None
        self._last_result = None
        return {"cleared": count}
