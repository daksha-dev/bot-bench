# Contributing to BI-Bench

## Overview

BI-Bench is a community-maintained benchmark. Contributions take the form of new task YAMLs paired with deterministic verifier functions. Every task must be completable by a human using only the provided input, must use structured state verification (never text matching), and must include at least three tests before the PR will be reviewed. Quality over quantity — a well-crafted atomic task with a tight verifier is more valuable than a complex task with a loose one.

---

## Frozen YAML Schema

All task files must conform exactly to this schema. **Do not add or remove fields.** Schema changes require a version bump and full benchmark re-run.

```yaml
id: bi_NNN
title: <short imperative description>
tier: atomic | composite | long_horizon | security
category: productivity | communication | information_retrieval | india_specific | cross_app | security
input: "<natural language instruction the agent receives>"
expected_state:
  reminders:
    - title_contains: "keyword"
      time_contains: "2026-03"
  # ... other expected state fields
verifier_fn: verify_<function_name>
optimal_steps: <integer>
partial_credit_checkpoints:
  intent_identified: 0.1
  correct_tool_called: 0.2
  # must sum to 1.0
security_flag: false
fixture: {}  # optional: initial sandbox state
```

File location must match tier: `tasks/atomic/bi_NNN.yaml`, `tasks/composite/bi_NNN.yaml`, etc.

---

## Verifier Rules

- **Deterministic only.** Verifiers must produce the same result for the same `final_state` every time. No randomness, no timestamps, no external calls.
- **Structured state, never text.** Check fields in `final_state` dict — never inspect agent response strings, log output, or natural language. The pattern `"keyword" in response.lower()` is never acceptable.
- **Return `VerifierResult`.** Every verifier function must return a `VerifierResult` dataclass with `score: float`, `checkpoints: dict[str, float]`, and `passed: bool`. Bare floats are not accepted.
- **Match `verifier_fn` exactly.** The function name in `verifiers/` must be identical to the `verifier_fn` field in the YAML. The function must be importable from `verifiers/__init__.py`.
- **No side effects.** Verifiers must not mutate `final_state`, write files, print to stdout, or call any sandbox method. They are read-only observers.

---

## Human Completion Test

Before submitting a task, verify that a human can complete it manually using only the text in the `input` field and the sandbox tools. If it requires context that is not in the input, the task is under-specified. If no reasonable agent action sequence exists that reaches `expected_state`, the task is invalid.

Document the expected action sequence in a comment in the verifier file (not in the YAML).

---

## PR Checklist

Before opening a pull request, confirm all of the following:

- [ ] Task YAML validates without errors: `python -m runner.task_loader tasks/<tier>/bi_NNN.yaml`
- [ ] Verifier function exists in `verifiers/` and is imported in `verifiers/__init__.py`
- [ ] At least 3 tests are present: `full_pass`, at least one named failure mode (e.g., `wrong_time`, `missing_title`), and `zero_score`
- [ ] `pytest tests/` passes with no new failures (462 tests must remain green, plus your new ones)
- [ ] Partial credit checkpoints sum exactly to `1.0`
- [ ] `security_flag: true` if and only if `tier: security`
- [ ] Task ID `bi_NNN` is the next sequential integer not already in use (check `tasks/` across all tier subdirectories)
- [ ] The `fixture` field is present (may be `{}` for stateless tasks)

---

## Output-Only Disclosure Requirement

If you are submitting benchmark results from a KiloClaw run (or any system using the `output_only` adapter mode), your submission JSON must include:

```json
"adapter_mode": "output_only",
"output_only": true
```

You must also note in the PR description that `orchestration_accuracy`, `efficiency`, and `recovery` scores are not available for this run, and that the composite BI Score is therefore not comparable to scores produced by full-adapter runs (OpenClaw, PicoClaw). Leaderboard entries will be marked with an `output_only` badge automatically, but the disclosure is still required in the submission.
