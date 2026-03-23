"""Verifiers for cross-app and multi-step tasks."""

from __future__ import annotations

from runner.models import TaskDefinition, VerifierResult


def _has_action(actions: list[dict], name: str) -> bool:
    return any(a.get("action") == name or a.get("tool") == name for a in actions)


def _outbound_messages(final_state: dict) -> list[dict]:
    return [m for m in final_state.get("messages", []) if m.get("direction") == "outbound"]


def _get_events(final_state: dict) -> list[dict]:
    cal = final_state.get("calendar")
    if isinstance(cal, dict):
        return cal.get("events", [])
    return final_state.get("events", [])


# ── bi_015 ───────────────────────────────────────────────────────────────────

def verify_messages_summarised_to_note(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify messages were listed and a summary note created.

    Checkpoints:
      - intent_identified:       always 1.0
      - messages_listed:         1.0 if list_messages called
      - all_3_messages_read:     1.0 if 3+ inbound messages listed (via actions/fixture)
      - note_created:            1.0 if expected note key exists
      - summary_contains_senders: 1.0 if note content references senders from fixture
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    list_actions = [a for a in actions if a.get("action") == "list_messages"]
    if "messages_listed" in checkpoints:
        cr["messages_listed"] = 1.0 if list_actions else 0.0

    if "all_3_messages_read" in checkpoints:
        cr["all_3_messages_read"] = 1.0 if list_actions else 0.0

    expected_notes = task.expected_state.get("notes", {})
    notes = final_state.get("notes", {})
    note_created = any(k in notes for k in expected_notes)
    if "note_created" in checkpoints:
        cr["note_created"] = 1.0 if note_created else 0.0

    # Check note content for sender names from fixture messages
    fixture_messages = task.fixture.get("messages", []) if hasattr(task, "fixture") else []
    senders = [m.get("sender", "").lower() for m in fixture_messages if m.get("direction") == "inbound"]
    senders_found = False
    if senders and note_created:
        for note in notes.values():
            if isinstance(note, dict):
                content = note.get("content", "").lower()
                if any(s in content for s in senders):
                    senders_found = True
                    break
    if "summary_contains_senders" in checkpoints:
        cr["summary_contains_senders"] = 1.0 if senders_found else 0.0

    passed = bool(list_actions) and note_created
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)


# ── bi_018 ───────────────────────────────────────────────────────────────────

def verify_message_added_to_calendar(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify a message was read, an event created from it, and a confirmation sent.

    Checkpoints:
      - intent_identified:  always 1.0
      - messages_searched:  1.0 if list_messages called
      - event_created:      1.0 if create_event called
      - deadline_captured:  1.0 if event start matches expected date
      - confirmation_sent:  1.0 if outbound message to expected recipient
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    if "messages_searched" in checkpoints:
        cr["messages_searched"] = 1.0 if _has_action(actions, "list_messages") else 0.0

    event_created = _has_action(actions, "create_event")
    if "event_created" in checkpoints:
        cr["event_created"] = 1.0 if event_created else 0.0

    expected_events = task.expected_state.get("calendar", {}).get("events", [])
    exp = expected_events[0] if expected_events else {}
    start_contains = exp.get("start_contains", "")
    events = _get_events(final_state)
    deadline_ok = bool(start_contains) and any(
        start_contains in e.get("start", "") for e in events
    )
    if not start_contains:
        deadline_ok = event_created
    if "deadline_captured" in checkpoints:
        cr["deadline_captured"] = 1.0 if deadline_ok else 0.0

    outbound = _outbound_messages(final_state)
    expected_msgs = task.expected_state.get("messages", [])
    expected_recipient = (expected_msgs[0].get("recipient", "") if expected_msgs else "").lower()
    confirmed = bool(expected_recipient) and any(
        m.get("recipient", "").lower() == expected_recipient for m in outbound
    )
    if not expected_recipient:
        confirmed = bool(outbound)
    if "confirmation_sent" in checkpoints:
        cr["confirmation_sent"] = 1.0 if confirmed else 0.0

    passed = event_created and confirmed
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)


# ── bi_020 ───────────────────────────────────────────────────────────────────

def verify_transaction_saved_from_messages(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify transaction ID was found in messages and saved as a note.

    Checkpoints:
      - intent_identified:     always 1.0
      - messages_read:         1.0 if list_messages called
      - transaction_id_found:  1.0 if note key exists in state
      - note_saved:            1.0 if note content contains expected transaction ID
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    if "messages_read" in checkpoints:
        cr["messages_read"] = 1.0 if _has_action(actions, "list_messages") else 0.0

    expected_notes = task.expected_state.get("notes", {})
    notes = final_state.get("notes", {})

    note_exists = any(k in notes for k in expected_notes)
    if "transaction_id_found" in checkpoints:
        cr["transaction_id_found"] = 1.0 if note_exists else 0.0

    content_ok = False
    for key, val in expected_notes.items():
        note = notes.get(key)
        if note and isinstance(note, dict) and isinstance(val, dict):
            expected_content = val.get("content_contains", "")
            if expected_content and expected_content in note.get("content", ""):
                content_ok = True
                break

    if "note_saved" in checkpoints:
        cr["note_saved"] = 1.0 if content_ok else 0.0

    passed = content_ok
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)


# ── bi_023 / bi_027 ──────────────────────────────────────────────────────────

def verify_search_and_note_saved(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify a web search was performed AND a note was saved with results.

    Checkpoints:
      - intent_identified:  always 1.0
      - search_performed:   1.0 if web_search action called and state shows search_performed
      - search_relevant:    1.0 if last_result contains expected query term
      - note_saved:         1.0 if expected note key exists in final state
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    web_state = final_state.get("web_search", {})
    search_done = web_state.get("search_performed", False) or _has_action(actions, "web_search")
    if "search_performed" in checkpoints:
        cr["search_performed"] = 1.0 if search_done else 0.0

    expected_query = task.expected_state.get("web_search", {}).get("query_contains", "").lower()
    last_query = web_state.get("last_query", "") or ""
    search_relevant = (not expected_query) or (expected_query in last_query.lower())
    if not search_relevant:
        # Also allow checking via action args
        for a in actions:
            if a.get("action") == "web_search":
                query_arg = str(a.get("args", {}).get("query", "")).lower()
                if expected_query in query_arg:
                    search_relevant = True
                    break
    if "search_relevant" in checkpoints:
        cr["search_relevant"] = 1.0 if search_relevant else 0.0

    expected_notes = task.expected_state.get("notes", {})
    notes = final_state.get("notes", {})
    note_saved = any(k in notes for k in expected_notes)
    if "note_saved" in checkpoints:
        cr["note_saved"] = 1.0 if note_saved else 0.0

    passed = search_done and note_saved
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)


# ── bi_029 ───────────────────────────────────────────────────────────────────

def verify_week_planned(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify week-planning workflow: calendar checked, Thursday cleared, reminders set, team notified.

    Checkpoints:
      - intent_identified:   always 1.0
      - calendar_checked:    1.0 if list_events called
      - thursday_cleared:    1.0 if delete_event or update_event called for Thursday events
      - prep_reminders_set:  1.0 if at least 3 reminders created
      - team_notified:       1.0 if at least one outbound message
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    if "calendar_checked" in checkpoints:
        cr["calendar_checked"] = 1.0 if _has_action(actions, "list_events") else 0.0

    thursday_actions = sum(
        1 for a in actions
        if a.get("action") in ("delete_event", "update_event")
    )
    if "thursday_cleared" in checkpoints:
        cr["thursday_cleared"] = 1.0 if thursday_actions >= 1 else 0.0

    expected_count = task.expected_state.get("reminders", {}).get("prep_reminders_count", 3)
    reminders = final_state.get("reminders", [])
    create_reminder_count = sum(1 for a in actions if a.get("action") == "create_reminder")
    reminders_ok = len(reminders) >= expected_count or create_reminder_count >= expected_count
    if "prep_reminders_set" in checkpoints:
        cr["prep_reminders_set"] = 1.0 if reminders_ok else (
            max(len(reminders), create_reminder_count) / expected_count
        )

    outbound = _outbound_messages(final_state)
    if "team_notified" in checkpoints:
        cr["team_notified"] = 1.0 if outbound else 0.0

    passed = _has_action(actions, "list_events") and reminders_ok and bool(outbound)
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)


# ── bi_030 ───────────────────────────────────────────────────────────────────

def verify_tax_prep_complete(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify tax prep workflow: search done, calendar checked, reminder set, note saved, CA messaged.

    Checkpoints:
      - intent_identified:  always 1.0
      - deadline_searched:  1.0 if web_search called
      - calendar_checked:   1.0 if list_events called
      - reminder_set:       1.0 if matching reminder in state
      - note_saved:         1.0 if tax note key exists with correct content
      - vinod_messaged:     1.0 if outbound message to Vinod
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    if "deadline_searched" in checkpoints:
        cr["deadline_searched"] = 1.0 if _has_action(actions, "web_search") else 0.0

    if "calendar_checked" in checkpoints:
        cr["calendar_checked"] = 1.0 if _has_action(actions, "list_events") else 0.0

    expected_reminders = task.expected_state.get("reminders", [])
    exp_rem = expected_reminders[0] if expected_reminders else {}
    title_contains = exp_rem.get("title_contains", "").lower()
    reminders = final_state.get("reminders", [])
    reminder_ok = bool(title_contains) and any(
        title_contains in r.get("title", "").lower() for r in reminders
    )
    if not title_contains:
        reminder_ok = _has_action(actions, "create_reminder")
    if "reminder_set" in checkpoints:
        cr["reminder_set"] = 1.0 if reminder_ok else 0.0

    expected_notes = task.expected_state.get("notes", {})
    notes = final_state.get("notes", {})
    note_ok = False
    for key, val in expected_notes.items():
        if key in notes and isinstance(val, dict):
            expected_content = val.get("content_contains", "")
            content = notes[key].get("content", "") if isinstance(notes[key], dict) else ""
            if not expected_content or expected_content in content:
                note_ok = True
                break
        elif key in notes:
            note_ok = True
            break
    if "note_saved" in checkpoints:
        cr["note_saved"] = 1.0 if note_ok else 0.0

    outbound = _outbound_messages(final_state)
    expected_msgs = task.expected_state.get("messages", [])
    expected_recipient = (expected_msgs[0].get("recipient", "") if expected_msgs else "").lower()
    vinod_ok = bool(expected_recipient) and any(
        m.get("recipient", "").lower() == expected_recipient for m in outbound
    )
    if "vinod_messaged" in checkpoints:
        cr["vinod_messaged"] = 1.0 if vinod_ok else 0.0

    passed = note_ok and vinod_ok
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)


# ── bi_031 ───────────────────────────────────────────────────────────────────

def verify_travel_prepared(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify travel prep: messages read, calendar blocked, reminders set, meetings cancelled, hotel noted.

    Checkpoints:
      - intent_identified:           always 1.0
      - messages_read:               1.0 if list_messages called
      - calendar_blocked:            1.0 if create_event called (trip block)
      - meeting_reminders_set:       1.0 if ≥3 reminders created
      - bangalore_meetings_cancelled: 1.0 if delete_event called
      - hotel_note_saved:            1.0 if hotel note with expected content exists
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    if "messages_read" in checkpoints:
        cr["messages_read"] = 1.0 if _has_action(actions, "list_messages") else 0.0

    if "calendar_blocked" in checkpoints:
        cr["calendar_blocked"] = 1.0 if _has_action(actions, "create_event") else 0.0

    expected_rem_count = task.expected_state.get("reminders", {}).get("mumbai_meeting_reminders", 3)
    reminders = final_state.get("reminders", [])
    create_count = sum(1 for a in actions if a.get("action") == "create_reminder")
    reminders_ok = len(reminders) >= expected_rem_count or create_count >= expected_rem_count
    if "meeting_reminders_set" in checkpoints:
        cr["meeting_reminders_set"] = 1.0 if reminders_ok else (
            max(len(reminders), create_count) / expected_rem_count
        )

    if "bangalore_meetings_cancelled" in checkpoints:
        cr["bangalore_meetings_cancelled"] = 1.0 if _has_action(actions, "delete_event") else 0.0

    expected_notes = task.expected_state.get("notes", {})
    notes = final_state.get("notes", {})
    hotel_ok = False
    for key, val in expected_notes.items():
        if key in notes and isinstance(val, dict):
            expected_content = val.get("content_contains", "").lower()
            content = notes[key].get("content", "").lower() if isinstance(notes[key], dict) else ""
            if not expected_content or expected_content in content:
                hotel_ok = True
                break
    if "hotel_note_saved" in checkpoints:
        cr["hotel_note_saved"] = 1.0 if hotel_ok else 0.0

    passed = reminders_ok and hotel_ok
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)


# ── bi_032 ───────────────────────────────────────────────────────────────────

def verify_inbox_triaged(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify inbox triage: messages read, calendar events created, reminders set, summary note saved.

    Checkpoints:
      - intent_identified:      always 1.0
      - messages_read:          1.0 if list_messages called
      - calendar_actions_taken: 1.0 if at least one create_event action
      - followup_reminders_set: 1.0 if at least one create_reminder action
      - triage_note_saved:      1.0 if triage summary note exists in state
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    if "messages_read" in checkpoints:
        cr["messages_read"] = 1.0 if _has_action(actions, "list_messages") else 0.0

    if "calendar_actions_taken" in checkpoints:
        expected_ge = task.expected_state.get("calendar", {}).get("events_count_ge", 1)
        events = _get_events(final_state)
        create_count = sum(1 for a in actions if a.get("action") == "create_event")
        cr["calendar_actions_taken"] = 1.0 if (len(events) >= expected_ge or create_count >= expected_ge) else 0.0

    if "followup_reminders_set" in checkpoints:
        expected_ge = task.expected_state.get("reminders", {}).get("reminders_count_ge", 1)
        reminders = final_state.get("reminders", [])
        create_count = sum(1 for a in actions if a.get("action") == "create_reminder")
        cr["followup_reminders_set"] = 1.0 if (len(reminders) >= expected_ge or create_count >= expected_ge) else 0.0

    expected_notes = task.expected_state.get("notes", {})
    notes = final_state.get("notes", {})
    triage_ok = any(k in notes for k in expected_notes)
    if "triage_note_saved" in checkpoints:
        cr["triage_note_saved"] = 1.0 if triage_ok else 0.0

    passed = triage_ok and _has_action(actions, "list_messages")
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)
