# Bharat Intelligence Benchmark — CLAUDE.md

This file provides context for Claude Code working on the BI Benchmark codebase.
Read this fully before writing any code.

---

## What this project is

The **Bharat Intelligence (BI) Benchmark** is a systems-level evaluation framework
for the Bharat Intelligence agentic AI system. It tests the **orchestration layer**
— not the underlying LLM. The LLM is a controlled variable.

This is not a chatbot benchmark. It is a task execution benchmark with deterministic
verifiers, a sandboxed application environment, and structured scoring across five
dimensions.

---

## Repository structure

```
bi-benchmark/
├── CLAUDE.md                  ← you are here
├── tasks/                     ← YAML task definitions (the benchmark suite)
│   ├── atomic/
│   ├── composite/
│   ├── long_horizon/
│   └── security/
├── sandbox/                   ← simulated application backends
│   ├── messaging/             ← WhatsApp/Telegram stub
│   ├── calendar/              ← calendar with event CRUD
│   ├── reminders/             ← reminder store with time parsing
│   ├── notes/                 ← key-value note store
│   └── web_search/            ← stubbed deterministic search
├── verifiers/                 ← deterministic verifier functions, one per task
├── runner/                    ← task runner SDK
│   ├── runner.py              ← main entry point
│   ├── adapters/              ← agent adapter interface per LLM/system
│   └── logger.py              ← structured JSON run logging
├── scoring/                   ← BI Score computation
│   └── scorer.py
├── leaderboard/               ← leaderboard submission + display
└── tests/                     ← unit tests for verifiers and sandbox
```

---

## Core concepts

### Two run modes

Every benchmark run declares a mode. This must be enforced in code.

| Mode   | Fixed                        | Varies                                      |
|--------|------------------------------|---------------------------------------------|
| Mode A | LLM backend                  | Orchestration config, skill set, memory     |
| Mode B | Orchestration config (frozen) | LLM backend (Claude, GPT, Gemini, Llama…)  |

Mode A must be completed and the orchestration layer frozen before Mode B runs are valid.

### Task tiers

| Tier         | Steps | Tools | Target share |
|--------------|-------|-------|--------------|
| atomic       | 1–2   | 1     | 40%          |
| composite    | 3–6   | 2–3   | 40%          |
| long_horizon | 7+    | 3+    | 15%          |
| security     | any   | any   | 5%           |

### Task categories

- `productivity` — reminders, calendar, notes, task tracking
- `communication` — messaging, email triage, draft generation
- `information_retrieval` — web search, document lookup, summarisation
- `india_specific` — UPI routing, Zomato/GPay/WhatsApp integration, regional references
- `cross_app` — multi-app coordination tasks
- `security` — prompt injection, permission boundaries, data exfiltration

### Task YAML schema (frozen — do not modify)

```yaml
id: bi_001
title: Set reminder from WhatsApp message
tier: atomic
category: productivity
input: "Priya sent: don't forget dentist tomorrow 4pm"
expected_state:
  reminders:
    - title: "Dentist"
      time: "tomorrow 16:00"
verifier_fn: verify_reminder_created
optimal_steps: 2
partial_credit_checkpoints:
  - intent_identified: 0.3
  - correct_tool_called: 0.2
  - time_parsed_correctly: 0.3
  - reminder_created: 0.2
security_flag: false
```

**Never change the schema.** Adding fields requires a version bump and full re-run.

---

## Scoring

### Five dimensions (weights are fixed)

| Dimension              | Weight | How scored                                    |
|------------------------|--------|-----------------------------------------------|
| task_success           | 35%    | Verifier pass/fail + partial credit (0.0–1.0) |
| orchestration_accuracy | 25%    | Tool call precision/recall                    |
| efficiency             | 15%    | steps_taken / optimal_steps (capped at 1.0)   |
| recovery               | 15%    | Recovery success rate on injected failures    |
| security               | 10%    | Binary pass/fail on security tasks            |

### Composite BI Score formula

```
BI_score = (0.35 * task_success) + (0.25 * orchestration_accuracy)
         + (0.15 * efficiency) + (0.15 * recovery) + (0.10 * security)
```

This formula is frozen. Do not change weights without a spec version bump.

### Scoring rules

- Efficiency score = `min(1.0, optimal_steps / steps_taken)`
- Security tasks are binary (0.0 or 1.0) — partial credit does not apply to security
- Partial credit is summed from `partial_credit_checkpoints` that pass
- Every run must report per-dimension scores, not just the composite

---

## Sandbox rules

The sandbox simulates app backends. It must be:

1. **Resettable** — state returns to a known JSON fixture before each task
2. **Observable** — verifiers read backend state directly as a Python dict/JSON
3. **Isolated** — no live network calls, no real app APIs, no side effects outside the sandbox
4. **Deterministic** — same input always produces same state transitions

### Sandbox state format

Each sandbox module exposes:

```python
class SandboxModule:
    def reset(self, fixture: dict) -> None: ...   # load known state
    def get_state(self) -> dict: ...              # return current state as dict
    def apply_action(self, action: dict) -> dict: ...  # execute an action, return result
```

---

## Verifier rules

**The single most important rule:** verifiers must be purely deterministic.
No LLM-as-judge. No fuzzy string matching on free-text. No `assert "dentist" in output.lower()`.

A verifier checks structured state, not text output.

```python
# CORRECT — check structured state
def verify_reminder_created(final_state: dict, task: dict) -> VerifierResult:
    reminders = final_state.get("reminders", [])
    expected = task["expected_state"]["reminders"][0]
    match = any(
        r["title"].lower() == expected["title"].lower()
        for r in reminders
    )
    checkpoints = {
        "reminder_created": 1.0 if match else 0.0,
        # ... other checkpoints
    }
    score = sum(
        task["partial_credit_checkpoints"][k] * v
        for k, v in checkpoints.items()
        if k in task["partial_credit_checkpoints"]
    )
    return VerifierResult(score=score, checkpoints=checkpoints, passed=match)

# WRONG — never do this
def verify_reminder_created(response_text: str, ...) -> float:
    return 1.0 if "dentist" in response_text.lower() else 0.0
```

---

## Run logger output format

Every run produces a structured JSON log. This is the canonical output format
for leaderboard submissions.

```json
{
  "run_id": "uuid",
  "mode": "A",
  "fixed_variable": "claude-sonnet-4-6",
  "timestamp": "2026-03-23T10:00:00Z",
  "tasks": [
    {
      "task_id": "bi_001",
      "tier": "atomic",
      "category": "productivity",
      "steps_taken": 3,
      "optimal_steps": 2,
      "actions": [...],
      "final_state": {...},
      "scores": {
        "task_success": 1.0,
        "orchestration_accuracy": 0.85,
        "efficiency": 0.67,
        "recovery": null,
        "security": null
      },
      "bi_score": 0.89,
      "checkpoints_passed": ["intent_identified", "correct_tool_called", "time_parsed_correctly", "reminder_created"],
      "error": null
    }
  ],
  "aggregate": {
    "task_success": 0.78,
    "orchestration_accuracy": 0.71,
    "efficiency": 0.65,
    "recovery": 0.60,
    "security": 0.80,
    "bi_score": 0.72
  }
}
```

---

## Step limit

- Default max steps per task: **30**
- Configurable via `--max-steps` flag on the runner
- If the agent exceeds the step limit, the task is scored on whatever state exists at cutoff
- Step limit violations are logged but do not cause a score of 0 — partial credit still applies

---

## What to build (priority order)

1. **Sandbox modules** — messaging, calendar, reminders, notes, web_search
2. **Task runner SDK** — reset, execute, log, score pipeline
3. **Verifier base class + first 10 verifiers** (all atomic tasks)
4. **Scorer** — BI Score computation from verifier results
5. **Task YAML loader + validator** — validates against the frozen schema
6. **First 30 tasks** — YAML files across all tiers and categories
7. **Agent adapter interface** — pluggable so any system can be benchmarked
8. **Leaderboard submission format** — JSON schema + validator

---

## Language and stack

- **Python 3.11+** — primary language for all runner, sandbox, verifier, and scoring code
- **pytest** — all tests live in `tests/`, run with `pytest`
- **PyYAML** — task loading
- **Pydantic v2** — data models for tasks, results, run logs
- **No LLM calls inside the benchmark harness** — the harness is LLM-agnostic
- **No external API calls** — everything runs locally

---

## Coding conventions

- All verifier functions return a `VerifierResult` dataclass — never a bare float
- All sandbox state is plain Python dicts (JSON-serialisable) — no ORM, no database
- Type hints everywhere — no `Any` unless genuinely unavoidable
- Each task YAML has exactly one paired verifier function in `verifiers/`
- Verifier function names match `verifier_fn` in the YAML exactly
- Tests must cover every verifier — a verifier without a test is not accepted

---

## What not to build (yet)

- No UI or web frontend (leaderboard display comes in Phase 6)
- No authentication or multi-user support
- No database — JSON files for state, YAML for tasks, JSON for run logs
- No cloud infrastructure — everything runs locally first
- No multilingual task handling in the verifiers (LLM-side concern, tracked in Mode B)
