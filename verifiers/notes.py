"""Verifiers for note-saving tasks."""

from __future__ import annotations

from runner.models import TaskDefinition, VerifierResult


def verify_note_saved(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify that a note was saved with the correct key."""
    if actions is None:
        actions = []

    checkpoints = task.partial_credit_checkpoints
    checkpoint_results: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        checkpoint_results["intent_identified"] = 1.0

    if "correct_tool_called" in checkpoints:
        tool_called = any(a.get("action") == "save_note" for a in actions)
        checkpoint_results["correct_tool_called"] = 1.0 if tool_called else 0.0

    expected_notes = task.expected_state.get("notes", {})
    notes = final_state.get("notes", {})

    key_correct = False
    note_saved = False

    for expected_key in expected_notes:
        if expected_key in notes:
            key_correct = True
            note_saved = True
            break

    if "key_correct" in checkpoints:
        checkpoint_results["key_correct"] = 1.0 if key_correct else 0.0

    if "note_saved" in checkpoints:
        checkpoint_results["note_saved"] = 1.0 if note_saved else 0.0

    raw = sum(checkpoints[k] * checkpoint_results.get(k, 0.0) for k in checkpoints)
    score: float = float(f"{min(1.0, max(0.0, raw)):.6f}")
    passed = note_saved and score >= 0.999

    return VerifierResult(score=score, checkpoints=checkpoint_results, passed=passed)
