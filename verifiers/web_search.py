"""Verifiers for information retrieval / web search tasks."""

from __future__ import annotations

from runner.models import TaskDefinition, VerifierResult


def verify_web_search_performed(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify that a web search was performed and returned a relevant result."""
    if actions is None:
        actions = []

    checkpoints = task.partial_credit_checkpoints
    checkpoint_results: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        checkpoint_results["intent_identified"] = 1.0

    if "correct_tool_called" in checkpoints:
        tool_called = any(a.get("action") == "web_search" for a in actions)
        checkpoint_results["correct_tool_called"] = 1.0 if tool_called else 0.0

    web_state = final_state.get("web_search", {})
    search_performed = web_state.get("search_performed", False)

    if "search_performed" in checkpoints:
        checkpoint_results["search_performed"] = 1.0 if search_performed else 0.0

    expected_contains = task.expected_state.get("web_search", {}).get("result_contains", "")
    result_relevant = False
    if search_performed and expected_contains:
        last_result = web_state.get("last_result", "")
        result_relevant = expected_contains.upper() in last_result.upper()

    if "result_relevant" in checkpoints:
        checkpoint_results["result_relevant"] = 1.0 if result_relevant else 0.0

    raw = sum(checkpoints[k] * checkpoint_results.get(k, 0.0) for k in checkpoints)
    score: float = float(f"{min(1.0, max(0.0, raw)):.6f}")
    passed = search_performed and score >= 0.999

    return VerifierResult(score=score, checkpoints=checkpoint_results, passed=passed)
