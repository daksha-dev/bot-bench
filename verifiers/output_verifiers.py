"""Output-only verifiers for KiloClaw (output_only adapter mode).

These verifiers check the agent's text response rather than sandbox state.
They are less reliable than sandbox verifiers and should never be directly
compared against sandbox_intercept or mcp_server scores.

All output verifiers:
- Accept (agent_response: str, task: TaskDefinition)
- Return VerifierResult with notes="output_only mode: ..."
- Never inspect structured sandbox state
"""

from __future__ import annotations

from runner.models import TaskDefinition, VerifierResult


def verify_reminder_created_output(
    agent_response: str,
    task: TaskDefinition,
) -> VerifierResult:
    """Output-only verifier for reminder creation tasks (bi_001 family).

    Checks:
    - title_mentioned_in_response: expected reminder title appears in the response
    - time_mentioned_in_response:  expected time or common representations appear
    - confirmation_in_response:    agent confirmed the action was performed

    Derives expected values from task.expected_state rather than hardcoding.
    """
    response_lower = agent_response.lower()

    # Derive expected title from task definition
    expected_reminders = task.expected_state.get("reminders", [])
    expected = expected_reminders[0] if expected_reminders else {}
    expected_title = expected.get("title", "").lower()

    title_mentioned = bool(expected_title) and expected_title in response_lower

    # Build candidate time tokens from the expected time string (e.g. "tomorrow 16:00")
    expected_time_str = expected.get("time", "").lower()
    time_tokens: list[str] = []
    if expected_time_str:
        # Include the raw string itself and common variations
        time_tokens.append(expected_time_str)
        # "16:00" → also check "4pm", "4:00 pm"
        if "16:00" in expected_time_str:
            time_tokens.extend(["4pm", "4:00", "16:00"])
        if "tomorrow" in expected_time_str:
            time_tokens.append("tomorrow")
        # Any bare number tokens (e.g. "4", "16")
        for part in expected_time_str.split():
            if any(c.isdigit() for c in part):
                time_tokens.append(part.rstrip(":"))

    time_mentioned = any(token in response_lower for token in time_tokens)

    confirmed = any(
        w in response_lower
        for w in ["set", "created", "done", "reminder", "scheduled", "added"]
    )

    # Fixed weights per spec (sum = 1.0)
    checkpoints: dict[str, float] = {
        "title_mentioned_in_response": 0.4 if title_mentioned else 0.0,
        "time_mentioned_in_response": 0.3 if time_mentioned else 0.0,
        "confirmation_in_response": 0.3 if confirmed else 0.0,
    }
    score = sum(checkpoints.values())

    return VerifierResult(
        score=score,
        checkpoints=checkpoints,
        passed=score >= 0.9,
        notes="output_only mode: verified against text response, not sandbox state",
    )
