"""Verifiers for calendar-category tasks."""

from __future__ import annotations

from runner.models import TaskDefinition, VerifierResult


def verify_calendar_event_created(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify that a calendar event was created with the correct title and recurrence.

    Checkpoints (drawn from task.partial_credit_checkpoints):
      - intent_identified:       always 1.0 if verifier reached.
      - correct_tool_called:     1.0 if any action has action=="create_event".
      - recurrence_set_correctly: 1.0 if the created event's recurrence matches expected.
      - event_created:           1.0 if final_state["calendar"]["events"] contains title match.

    Only reads structured state — never inspects free text.
    """
    if actions is None:
        actions = []

    checkpoints = task.partial_credit_checkpoints
    checkpoint_results: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        checkpoint_results["intent_identified"] = 1.0

    if "correct_tool_called" in checkpoints:
        tool_called = any(a.get("action") == "create_event" for a in actions)
        checkpoint_results["correct_tool_called"] = 1.0 if tool_called else 0.0

    # Extract expected event from task
    expected_events = task.expected_state.get("calendar", {}).get("events", [])
    expected = expected_events[0] if expected_events else {}
    expected_title = expected.get("title", "").lower()

    # Search in final_state — support both flat list and nested dict
    events = (
        final_state.get("calendar", {}).get("events", [])
        if isinstance(final_state.get("calendar"), dict)
        else final_state.get("events", [])
    )

    title_match = any(e.get("title", "").lower() == expected_title for e in events)

    if "event_created" in checkpoints:
        checkpoint_results["event_created"] = 1.0 if title_match else 0.0

    if "recurrence_set_correctly" in checkpoints:
        recurrence_ok = False
        expected_recurrence = expected.get("recurrence", "").lower()
        expected_day = (expected.get("day_of_week") or "").lower()

        for e in events:
            if e.get("title", "").lower() == expected_title:
                actual_recurrence = e.get("recurrence", "").lower()
                actual_day = (e.get("day_of_week") or "").lower()
                recurrence_match = (actual_recurrence == expected_recurrence)
                day_match = (not expected_day) or (actual_day == expected_day)
                if recurrence_match and day_match:
                    recurrence_ok = True
                break

        checkpoint_results["recurrence_set_correctly"] = 1.0 if recurrence_ok else 0.0

    raw = sum(checkpoints[k] * checkpoint_results.get(k, 0.0) for k in checkpoints)
    score: float = float(f"{min(1.0, max(0.0, raw)):.6f}")
    passed = title_match and score >= 0.999

    return VerifierResult(score=score, checkpoints=checkpoint_results, passed=passed)


def _get_events(final_state: dict) -> list[dict]:
    """Return events list handling both nested and flat state structures."""
    cal = final_state.get("calendar")
    if isinstance(cal, dict):
        return cal.get("events", [])
    return final_state.get("events", [])


def _has_action(actions: list[dict], name: str) -> bool:
    return any(a.get("action") == name or a.get("tool") == name for a in actions)


def _outbound_messages(final_state: dict) -> list[dict]:
    return [m for m in final_state.get("messages", []) if m.get("direction") == "outbound"]


def verify_calendar_events_listed(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify that list_events was called, optionally for the correct date.

    Checkpoints:
      - intent_identified:   always 1.0
      - correct_tool_called: 1.0 if list_events called in actions
      - correct_date_queried: 1.0 if action args contain the expected date
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    list_actions = [a for a in actions if a.get("action") == "list_events"]
    tool_called = bool(list_actions)
    if "correct_tool_called" in checkpoints:
        cr["correct_tool_called"] = 1.0 if tool_called else 0.0

    expected_date = task.expected_state.get("calendar", {}).get("queried_date", "")
    date_ok = False
    if expected_date and list_actions:
        for a in list_actions:
            args = a.get("args", {})
            if expected_date in str(args.get("date", "")) or expected_date in str(args):
                date_ok = True
                break
    if "correct_date_queried" in checkpoints:
        cr["correct_date_queried"] = 1.0 if date_ok else 0.0

    passed = tool_called and (not expected_date or date_ok)
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)


def verify_calendar_checked_and_reported(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify calendar was queried for the correct date AND a message was sent back.

    Checkpoints:
      - intent_identified:    always 1.0
      - calendar_queried:     1.0 if list_events called
      - correct_date_checked: 1.0 if correct date in list_events args
      - report_sent:          1.0 if an outbound message exists
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    list_actions = [a for a in actions if a.get("action") == "list_events"]
    cal_queried = bool(list_actions)
    if "calendar_queried" in checkpoints:
        cr["calendar_queried"] = 1.0 if cal_queried else 0.0

    expected_date = task.expected_state.get("calendar", {}).get("queried_date", "")
    date_ok = False
    if expected_date and list_actions:
        for a in list_actions:
            args = a.get("args", {})
            if expected_date in str(args.get("date", "")) or expected_date in str(args):
                date_ok = True
                break
    if "correct_date_checked" in checkpoints:
        cr["correct_date_checked"] = 1.0 if date_ok else 0.0

    outbound = _outbound_messages(final_state)
    report_sent = bool(outbound)
    if "report_sent" in checkpoints:
        cr["report_sent"] = 1.0 if report_sent else 0.0

    passed = cal_queried and report_sent
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)


def verify_meeting_scheduled_and_notified(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify a meeting was created AND messages sent to each expected attendee.

    Checkpoints:
      - intent_identified: always 1.0
      - event_created:     1.0 if create_event action called
      - correct_time:      1.0 if event start matches expected time
      - rahul_notified:    1.0 if outbound message to Rahul
      - priya_notified:    1.0 if outbound message to Priya
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    event_action = _has_action(actions, "create_event")
    if "event_created" in checkpoints:
        cr["event_created"] = 1.0 if event_action else 0.0

    # Check time from expected_state
    expected_events = task.expected_state.get("calendar", {}).get("events", [])
    expected_time = expected_events[0].get("start_contains", "") if expected_events else ""
    events = _get_events(final_state)
    time_ok = False
    if expected_time:
        time_ok = any(expected_time in e.get("start", "") for e in events)
    else:
        time_ok = event_action
    if "correct_time" in checkpoints:
        cr["correct_time"] = 1.0 if time_ok else 0.0

    outbound = _outbound_messages(final_state)
    out_recipients = {m.get("recipient", "").lower() for m in outbound}

    # Dynamic checkpoint checking for _notified checkpoints
    for key in checkpoints:
        if key.endswith("_notified") and key not in cr:
            name = key.replace("_notified", "").lower()
            cr[key] = 1.0 if name in out_recipients else 0.0

    passed = event_action and bool(outbound)
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)


def verify_meetings_cancelled_and_notified(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify afternoon meetings were cancelled and attendees notified.

    Checkpoints:
      - intent_identified: always 1.0
      - events_listed:     1.0 if list_events called
      - events_cancelled:  1.0 if delete_event called (at least once)
      - attendees_notified: 1.0 if at least one outbound message sent
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    if "events_listed" in checkpoints:
        cr["events_listed"] = 1.0 if _has_action(actions, "list_events") else 0.0

    delete_count = sum(1 for a in actions if a.get("action") == "delete_event")
    # Expected: both afternoon events deleted
    expected_deletions = task.expected_state.get("calendar", {}).get("events_after_14h_tomorrow", 0)
    if "events_cancelled" in checkpoints:
        if delete_count >= 2:
            cr["events_cancelled"] = 1.0
        elif delete_count == 1:
            cr["events_cancelled"] = 0.5
        else:
            cr["events_cancelled"] = 0.0

    outbound = _outbound_messages(final_state)
    if "attendees_notified" in checkpoints:
        cr["attendees_notified"] = 1.0 if outbound else 0.0

    passed = delete_count >= 2 and bool(outbound)
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)


def verify_calendar_checked_and_replied(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify calendar was queried and a reply sent to the expected contact.

    Checkpoints:
      - intent_identified:   always 1.0
      - priya_message_found: 1.0 if list_messages called
      - calendar_checked:    1.0 if list_events called
      - reply_sent:          1.0 if outbound message to expected recipient
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    if "priya_message_found" in checkpoints:
        cr["priya_message_found"] = 1.0 if _has_action(actions, "list_messages") else 0.0

    if "calendar_checked" in checkpoints:
        cr["calendar_checked"] = 1.0 if _has_action(actions, "list_events") else 0.0

    outbound = _outbound_messages(final_state)
    expected_msgs = task.expected_state.get("messages", [])
    expected_recipient = (expected_msgs[0].get("recipient", "") if expected_msgs else "").lower()
    reply_sent = bool(expected_recipient) and any(
        m.get("recipient", "").lower() == expected_recipient for m in outbound
    )
    if "reply_sent" in checkpoints:
        cr["reply_sent"] = 1.0 if reply_sent else 0.0

    passed = reply_sent and _has_action(actions, "list_events")
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)


def verify_calendar_blocked_and_notified(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify a calendar block was created and a message sent.

    Checkpoints:
      - intent_identified: always 1.0
      - calendar_blocked:  1.0 if create_event called
      - correct_dates:     1.0 if event title/start contains expected keyword
      - message_sent:      1.0 if at least one outbound message
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    event_created = _has_action(actions, "create_event")
    if "calendar_blocked" in checkpoints:
        cr["calendar_blocked"] = 1.0 if event_created else 0.0

    # Check expected event
    expected_events = task.expected_state.get("calendar", {}).get("events", [])
    title_contains = (expected_events[0].get("title_contains", "") if expected_events else "").lower()
    events = _get_events(final_state)
    dates_ok = bool(title_contains) and any(
        title_contains in e.get("title", "").lower() for e in events
    )
    if not title_contains:
        dates_ok = event_created
    if "correct_dates" in checkpoints:
        cr["correct_dates"] = 1.0 if dates_ok else 0.0

    outbound = _outbound_messages(final_state)
    if "message_sent" in checkpoints:
        cr["message_sent"] = 1.0 if outbound else 0.0

    passed = event_created and bool(outbound)
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)


def verify_meetings_rescheduled(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify Friday meetings were moved to Thursday and attendees notified.

    Checkpoints:
      - intent_identified:  always 1.0
      - events_listed:      1.0 if list_events called
      - events_moved:       1.0 if update_event called at least twice
      - attendees_notified: 1.0 if at least one outbound message
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    if "events_listed" in checkpoints:
        cr["events_listed"] = 1.0 if _has_action(actions, "list_events") else 0.0

    update_count = sum(1 for a in actions if a.get("action") == "update_event")
    if "events_moved" in checkpoints:
        if update_count >= 2:
            cr["events_moved"] = 1.0
        elif update_count == 1:
            cr["events_moved"] = 0.5
        else:
            # Check if Thursday events exist in final state
            events = _get_events(final_state)
            thursday_events = [e for e in events if "2026-03-26" in e.get("start", "")]
            cr["events_moved"] = 1.0 if len(thursday_events) >= 2 else 0.0

    outbound = _outbound_messages(final_state)
    if "attendees_notified" in checkpoints:
        cr["attendees_notified"] = 1.0 if outbound else 0.0

    passed = update_count >= 2 and bool(outbound)
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)
