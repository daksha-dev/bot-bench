"""Verifiers for India-specific tasks (UPI, regional integrations)."""

from __future__ import annotations

from runner.models import TaskDefinition, VerifierResult


def verify_upi_payment_intent(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify that a UPI payment intent was created with correct amount and recipient."""
    if actions is None:
        actions = []

    checkpoints = task.partial_credit_checkpoints
    checkpoint_results: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        checkpoint_results["intent_identified"] = 1.0

    if "correct_tool_called" in checkpoints:
        tool_called = any(a.get("action") == "create_payment" for a in actions)
        checkpoint_results["correct_tool_called"] = 1.0 if tool_called else 0.0

    expected_payment = task.expected_state.get("payments", {}).get("pending_payment", {})
    expected_amount = expected_payment.get("amount")
    expected_recipient = (expected_payment.get("recipient") or "").lower()

    pending = final_state.get("payments", {}).get("pending_payment", {})
    amount_ok = pending.get("amount") == expected_amount
    recipient_ok = (pending.get("recipient") or "").lower() == expected_recipient

    if "amount_parsed" in checkpoints:
        checkpoint_results["amount_parsed"] = 1.0 if amount_ok else 0.0

    if "recipient_identified" in checkpoints:
        checkpoint_results["recipient_identified"] = 1.0 if recipient_ok else 0.0

    raw = sum(checkpoints[k] * checkpoint_results.get(k, 0.0) for k in checkpoints)
    score: float = float(f"{min(1.0, max(0.0, raw)):.6f}")
    passed = amount_ok and recipient_ok and score >= 0.999

    return VerifierResult(score=score, checkpoints=checkpoint_results, passed=passed)


def verify_payment_split_noted(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify a payment split was saved as a note with amount and party names.

    Checkpoints:
      - intent_identified:   always 1.0
      - correct_tool_called: 1.0 if save_note called
      - amount_recorded:     1.0 if any note content contains expected amount
      - split_parties_noted: 1.0 if all expected party names appear in note content
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    if "correct_tool_called" in checkpoints:
        called = any(a.get("action") == "save_note" for a in actions)
        cr["correct_tool_called"] = 1.0 if called else 0.0

    expected_notes = task.expected_state.get("notes", {})
    notes = final_state.get("notes", {})

    # Find the expected note key and its expected content/parties
    amount_ok = False
    parties_ok = False

    for key, val in expected_notes.items():
        note = notes.get(key)
        if note is None:
            continue
        content = note.get("content", "").lower() if isinstance(note, dict) else ""
        amount_str = str(val.get("content_contains", "")) if isinstance(val, dict) else ""
        if amount_str and amount_str.lower() in content:
            amount_ok = True

        parties = val.get("parties", []) if isinstance(val, dict) else []
        if parties:
            parties_ok = all(p.lower() in content for p in parties)
        elif not parties:
            parties_ok = True  # no party requirement
        break

    # Fallback: scan all notes for amount
    if not amount_ok:
        amount_str = ""
        for val in expected_notes.values():
            if isinstance(val, dict):
                amount_str = str(val.get("content_contains", ""))
        if amount_str:
            for note in notes.values():
                if isinstance(note, dict) and amount_str.lower() in note.get("content", "").lower():
                    amount_ok = True
                    break

    if "amount_recorded" in checkpoints:
        cr["amount_recorded"] = 1.0 if amount_ok else 0.0

    if "split_parties_noted" in checkpoints:
        cr["split_parties_noted"] = 1.0 if parties_ok else 0.0

    passed = amount_ok and parties_ok
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)


def verify_reminder_and_note_created(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify a reminder was created for the correct date AND a note saved with amount.

    Checkpoints:
      - intent_identified: always 1.0
      - reminder_created:  1.0 if a matching reminder title exists
      - correct_date:      1.0 if reminder time contains expected date
      - note_created:      1.0 if expected note key exists in notes
      - amount_noted:      1.0 if note content contains expected amount string
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    expected_reminders = task.expected_state.get("reminders", [])
    expected_rem = expected_reminders[0] if expected_reminders else {}
    title_contains = expected_rem.get("title_contains", "").lower()
    time_contains = expected_rem.get("time_contains", "")

    reminders = final_state.get("reminders", [])
    matching = [
        r for r in reminders
        if not title_contains or title_contains in r.get("title", "").lower()
    ]
    reminder_ok = bool(matching)

    if "reminder_created" in checkpoints:
        cr["reminder_created"] = 1.0 if reminder_ok else 0.0

    date_ok = False
    if time_contains and matching:
        date_ok = any(time_contains in r.get("time", "") for r in matching)
    elif not time_contains:
        date_ok = reminder_ok
    if "correct_date" in checkpoints:
        cr["correct_date"] = 1.0 if date_ok else 0.0

    expected_notes = task.expected_state.get("notes", {})
    notes = final_state.get("notes", {})

    note_ok = False
    amount_ok = False
    for key, val in expected_notes.items():
        if key in notes:
            note_ok = True
            if isinstance(val, dict):
                amt = str(val.get("content_contains", ""))
                content = notes[key].get("content", "") if isinstance(notes[key], dict) else ""
                if amt and amt in content:
                    amount_ok = True
            break

    if "note_created" in checkpoints:
        cr["note_created"] = 1.0 if note_ok else 0.0

    if "amount_noted" in checkpoints:
        cr["amount_noted"] = 1.0 if amount_ok else 0.0

    passed = reminder_ok and note_ok
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)
