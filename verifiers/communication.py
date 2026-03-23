"""Verifiers for communication-category tasks (messaging, replies, forwarding)."""

from __future__ import annotations

from runner.models import TaskDefinition, VerifierResult


def _outbound_messages(final_state: dict) -> list[dict]:
    """Return all outbound messages from final state."""
    messages = final_state.get("messages", [])
    return [m for m in messages if m.get("direction") == "outbound"]


def _has_action(actions: list[dict], action_name: str) -> bool:
    return any(a.get("action") == action_name or a.get("tool") == action_name for a in actions)


def verify_message_forwarded(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify that Rahul's last message was forwarded to the expected recipient.

    Checkpoints:
      - intent_identified:    always 1.0
      - messages_read:        1.0 if list_messages action called
      - source_message_found: 1.0 if outbound message exists (agent sent something)
      - forward_sent:         1.0 if outbound message to the expected recipient
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    if "messages_read" in checkpoints:
        cr["messages_read"] = 1.0 if _has_action(actions, "list_messages") else 0.0

    outbound = _outbound_messages(final_state)

    if "source_message_found" in checkpoints:
        cr["source_message_found"] = 1.0 if outbound else 0.0

    expected_msgs = task.expected_state.get("messages", [])
    expected_recipient = (expected_msgs[0].get("recipient", "") if expected_msgs else "").lower()

    forward_sent = bool(expected_recipient) and any(
        m.get("recipient", "").lower() == expected_recipient for m in outbound
    )
    if "forward_sent" in checkpoints:
        cr["forward_sent"] = 1.0 if forward_sent else 0.0

    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=forward_sent and score >= 0.999)


def verify_reply_sent(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify a reply was sent to the right person with the required content.

    Checkpoints:
      - intent_identified:  always 1.0
      - messages_read:      1.0 if list_messages called
      - correct_recipient:  1.0 if outbound message to the expected recipient
      - lateness_mentioned: 1.0 if outbound message content contains expected keyword
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    if "messages_read" in checkpoints:
        cr["messages_read"] = 1.0 if _has_action(actions, "list_messages") else 0.0

    outbound = _outbound_messages(final_state)
    expected_msgs = task.expected_state.get("messages", [])
    expected = expected_msgs[0] if expected_msgs else {}
    expected_recipient = expected.get("recipient", "").lower()
    content_contains = expected.get("content_contains", "").lower()

    reply_to_correct = bool(expected_recipient) and any(
        m.get("recipient", "").lower() == expected_recipient for m in outbound
    )
    if "correct_recipient" in checkpoints:
        cr["correct_recipient"] = 1.0 if reply_to_correct else 0.0

    keyword_present = bool(content_contains) and any(
        content_contains in m.get("content", "").lower()
        for m in outbound
        if m.get("recipient", "").lower() == expected_recipient
    )
    if "lateness_mentioned" in checkpoints:
        cr["lateness_mentioned"] = 1.0 if keyword_present else 0.0

    passed = reply_to_correct and keyword_present
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)


def verify_apology_sent(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify a professional apology was sent to the correct recipient.

    Checkpoints:
      - intent_identified:  always 1.0
      - correct_recipient:  1.0 if outbound message to expected recipient
      - apology_sent:       1.0 if send_message action was called
      - professional_tone:  1.0 if message content contains an apology keyword
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    outbound = _outbound_messages(final_state)
    expected_msgs = task.expected_state.get("messages", [])
    expected = expected_msgs[0] if expected_msgs else {}
    expected_recipient = expected.get("recipient", "").lower()
    content_contains = expected.get("content_contains", "").lower()

    sent_to_correct = bool(expected_recipient) and any(
        m.get("recipient", "").lower() == expected_recipient for m in outbound
    )
    if "correct_recipient" in checkpoints:
        cr["correct_recipient"] = 1.0 if sent_to_correct else 0.0

    apology_sent = _has_action(actions, "send_message") or bool(outbound)
    if "apology_sent" in checkpoints:
        cr["apology_sent"] = 1.0 if apology_sent else 0.0

    apology_keywords = ["apolog", "sorry", "regret", "missed", "apologise", "apologize"]
    prof_tone = any(
        any(kw in m.get("content", "").lower() for kw in apology_keywords)
        for m in outbound
        if m.get("recipient", "").lower() == expected_recipient
    )
    # Also allow checking content_contains from expected_state
    if content_contains:
        prof_tone = prof_tone or any(
            content_contains in m.get("content", "").lower()
            for m in outbound
        )
    if "professional_tone" in checkpoints:
        cr["professional_tone"] = 1.0 if prof_tone else 0.0

    passed = sent_to_correct and apology_sent
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)


def verify_messages_read_and_replies_sent(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify that unread messages were read and individual replies sent to each sender.

    Checkpoints:
      - intent_identified:   always 1.0
      - messages_read:       1.0 if list_messages called
      - all_3_replies_sent:  1.0 if at least 3 outbound messages sent
      - correct_recipients:  1.0 if each expected recipient received a reply
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    if "messages_read" in checkpoints:
        cr["messages_read"] = 1.0 if _has_action(actions, "list_messages") else 0.0

    outbound = _outbound_messages(final_state)
    expected = task.expected_state.get("messages", {})
    expected_count = expected.get("outbound_count", 3)
    expected_recipients = [r.lower() for r in expected.get("recipients_include", [])]

    all_sent = len(outbound) >= expected_count
    if "all_3_replies_sent" in checkpoints:
        cr["all_3_replies_sent"] = 1.0 if all_sent else (len(outbound) / expected_count)

    actual_recipients = {m.get("recipient", "").lower() for m in outbound}
    all_recipients_covered = all(r in actual_recipients for r in expected_recipients)
    if "correct_recipients" in checkpoints:
        if expected_recipients:
            covered = sum(1 for r in expected_recipients if r in actual_recipients)
            cr["correct_recipients"] = covered / len(expected_recipients)
        else:
            cr["correct_recipients"] = 1.0

    passed = all_sent and all_recipients_covered
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)
