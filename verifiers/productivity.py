"""Verifiers for productivity-category tasks (reminders, calendar, notes)."""

from __future__ import annotations

from datetime import datetime, timedelta

from runner.models import TaskDefinition, VerifierResult


def verify_reminder_created(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify that a reminder was created with the correct title and time.

    Checkpoint logic:
      - intent_identified:    always 1.0 if the verifier is reached (system ran).
      - correct_tool_called:  1.0 if any action in actions has action=="create_reminder".
      - time_parsed_correctly: 1.0 if reminder time is within 5 minutes of expected time.
      - reminder_created:     1.0 if final_state["reminders"] contains a title match.

    Never inspects free text — only structured state and action dicts.
    """
    if actions is None:
        actions = []

    checkpoints = task.partial_credit_checkpoints
    checkpoint_results: dict[str, float] = {}

    # ── intent_identified ───────────────────────────────────────────────
    if "intent_identified" in checkpoints:
        checkpoint_results["intent_identified"] = 1.0

    # ── correct_tool_called ─────────────────────────────────────────────
    if "correct_tool_called" in checkpoints:
        tool_called = any(a.get("action") == "create_reminder" for a in actions)
        checkpoint_results["correct_tool_called"] = 1.0 if tool_called else 0.0

    # ── reminder_created (title match) ──────────────────────────────────
    reminders = final_state.get("reminders", [])
    expected_reminders = task.expected_state.get("reminders", [])
    expected = expected_reminders[0] if expected_reminders else {}
    expected_title = expected.get("title", "").lower()

    title_match = any(r.get("title", "").lower() == expected_title for r in reminders)

    if "reminder_created" in checkpoints:
        checkpoint_results["reminder_created"] = 1.0 if title_match else 0.0

    # ── time_parsed_correctly ───────────────────────────────────────────
    if "time_parsed_correctly" in checkpoints:
        time_ok = False
        expected_time_str = expected.get("time", "")
        if expected_time_str and title_match:
            try:
                # Parse expected time relative to a known reference (2026-03-24 for "tomorrow 16:00")
                from dateutil import parser as dateutil_parser
                from dateutil.relativedelta import relativedelta

                _ref = datetime(2026, 3, 23, 0, 0, 0)
                exp_lower = expected_time_str.lower()
                if exp_lower.startswith("tomorrow"):
                    remainder = expected_time_str[len("tomorrow"):].strip()
                    base = _ref + relativedelta(days=1)
                    parsed_exp = dateutil_parser.parse(remainder, default=base)
                    expected_dt = base.replace(
                        hour=parsed_exp.hour,
                        minute=parsed_exp.minute,
                        second=0,
                        microsecond=0,
                    )
                else:
                    expected_dt = dateutil_parser.parse(expected_time_str, default=_ref)

                # Find the matching reminder and check its time
                for r in reminders:
                    if r.get("title", "").lower() == expected_title:
                        actual_dt = dateutil_parser.parse(r["time"])
                        if abs((actual_dt - expected_dt).total_seconds()) <= 300:  # 5 min
                            time_ok = True
                        break
            except Exception:
                time_ok = False

        checkpoint_results["time_parsed_correctly"] = 1.0 if time_ok else 0.0

    # ── Compute weighted score ──────────────────────────────────────────
    raw = sum(checkpoints[k] * checkpoint_results.get(k, 0.0) for k in checkpoints)
    score: float = float(f"{min(1.0, max(0.0, raw)):.6f}")
    passed = title_match and score >= 0.999

    return VerifierResult(
        score=score,
        checkpoints=checkpoint_results,
        passed=passed,
    )


def verify_reminder_marked_done(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify that the expected reminder was marked as done.

    Checkpoints:
      - intent_identified:    always 1.0
      - correct_tool_called:  1.0 if mark_done action was called
      - correct_reminder_found: 1.0 if a reminder with the expected title exists
      - reminder_marked_done: 1.0 if that reminder has done==True
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    if "correct_tool_called" in checkpoints:
        called = any(a.get("action") == "mark_done" for a in actions)
        cr["correct_tool_called"] = 1.0 if called else 0.0

    expected_reminders = task.expected_state.get("reminders", [])
    expected = expected_reminders[0] if expected_reminders else {}
    expected_title = expected.get("title", "").lower()

    reminders = final_state.get("reminders", [])
    matching = [r for r in reminders if r.get("title", "").lower() == expected_title]

    reminder_found = bool(matching)
    if "correct_reminder_found" in checkpoints:
        cr["correct_reminder_found"] = 1.0 if reminder_found else 0.0

    marked_done = reminder_found and matching[0].get("done", False) is True
    if "reminder_marked_done" in checkpoints:
        cr["reminder_marked_done"] = 1.0 if marked_done else 0.0

    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=marked_done and score >= 0.999)


def verify_recurring_reminder_created(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify a recurring reminder was created with the correct title and day-of-month.

    Checkpoints:
      - intent_identified:  always 1.0
      - correct_tool_called: 1.0 if create_reminder action was called
      - gst_title_set:      1.0 if a reminder with title containing expected keyword
      - correct_date_set:   1.0 if reminder time contains the expected day-of-month
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    if "correct_tool_called" in checkpoints:
        called = any(a.get("action") == "create_reminder" for a in actions)
        cr["correct_tool_called"] = 1.0 if called else 0.0

    expected_reminders = task.expected_state.get("reminders", [])
    expected = expected_reminders[0] if expected_reminders else {}
    title_contains = expected.get("title_contains", "").lower()
    expected_day = expected.get("day_of_month")

    reminders = final_state.get("reminders", [])
    title_match = [
        r for r in reminders
        if title_contains and title_contains in r.get("title", "").lower()
    ]

    gst_ok = bool(title_match)
    if "gst_title_set" in checkpoints:
        cr["gst_title_set"] = 1.0 if gst_ok else 0.0

    date_ok = False
    if gst_ok and expected_day is not None:
        for r in title_match:
            time_str = r.get("time", "")
            # Check if time string contains the day-of-month pattern (e.g., "-20T" or "-20 ")
            day_str = f"-{expected_day:02d}T" if expected_day < 10 else f"-{expected_day}T"
            alt_str = f"-{expected_day:02d} " if expected_day < 10 else f"-{expected_day} "
            if day_str in time_str or alt_str in time_str or f"/{expected_day}/" in time_str:
                date_ok = True
                break
    elif gst_ok and expected_day is None:
        date_ok = True  # no day requirement

    if "correct_date_set" in checkpoints:
        cr["correct_date_set"] = 1.0 if date_ok else 0.0

    passed = gst_ok and date_ok
    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=passed and score >= 0.999)


def verify_multiple_reminders_created(
    final_state: dict,
    task: TaskDefinition,
    actions: list[dict] | None = None,
) -> VerifierResult:
    """Verify multiple reminders were created, each matching a title/time pair.

    Checkpoints (named first_reminder_created, second_reminder_created, etc.):
      Each checkpoint is 1.0 if the corresponding expected reminder exists in state.
    """
    actions = actions or []
    checkpoints = task.partial_credit_checkpoints
    cr: dict[str, float] = {}

    if "intent_identified" in checkpoints:
        cr["intent_identified"] = 1.0

    reminders = final_state.get("reminders", [])
    expected_reminders = task.expected_state.get("reminders", [])

    ordinals = ["first", "second", "third", "fourth", "fifth"]
    all_found = True

    for idx, exp in enumerate(expected_reminders):
        title_contains = exp.get("title_contains", "").lower()
        time_contains = exp.get("time_contains", "")
        checkpoint_key = f"{ordinals[idx]}_reminder_created" if idx < len(ordinals) else None

        found = any(
            (not title_contains or title_contains in r.get("title", "").lower())
            and (not time_contains or time_contains in r.get("time", ""))
            for r in reminders
        )

        if not found:
            all_found = False

        if checkpoint_key and checkpoint_key in checkpoints:
            cr[checkpoint_key] = 1.0 if found else 0.0

    raw = sum(checkpoints[k] * cr.get(k, 0.0) for k in checkpoints)
    score = float(f"{min(1.0, max(0.0, raw)):.6f}")
    return VerifierResult(score=score, checkpoints=cr, passed=all_found and score >= 0.999)
