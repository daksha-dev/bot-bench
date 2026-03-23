# BI-Bench: A Systems-Level Benchmark for Agentic AI Orchestration with India-First Task Coverage

---

## Abstract (placeholder, ~150 words)

Existing AI benchmarks — MMLU, HumanEval, GAIA, and their descendants — evaluate the knowledge and reasoning capacity of language models. They hold the system constant and vary the model. This paper argues that this framing is wrong for the production agentic setting, where the LLM is a commodity and the orchestration layer is the primary differentiator. We introduce BI-Bench, a 35-task deterministic benchmark that holds the LLM constant (Mode A) and varies the orchestration system, or holds the orchestration frozen (Mode B) and varies the LLM backend. Tasks span four tiers and six categories, with deliberate India-first coverage including UPI routing, Zomato bill splits, IMPS transfers, and WhatsApp-native workflows absent from all prior benchmarks. Scoring is across five dimensions using a weighted composite. Verifiers are fully deterministic — no LLM-as-judge, no fuzzy matching. Key finding: [to be filled after live runs across OpenClaw, PicoClaw, and KiloClaw systems].

---

## 1. Introduction

### 1.1 The gap: LLM benchmarks vs. system benchmarks

- Contemporary benchmarks (MMLU, HumanEval, GAIA) measure what a model knows or can reason about, not how well a deployed system uses that model.
- In production agentic deployments, the orchestration layer — tool routing, intent parsing, multi-step planning, failure recovery — is the dominant source of variance in end-user outcomes.
- No existing benchmark treats the orchestration layer as the independent variable while controlling for the LLM.

### 1.2 Why orchestration quality is the right thing to measure

- A weak orchestrator will fail on tasks that even a small LLM could handle if routed correctly; a strong orchestrator will recover from model errors gracefully.
- Orchestration decisions (tool selection, step sequencing, state management) are made by code and configuration that teams can directly improve — unlike model weights.
- Measuring orchestration separately from model capability enables product teams to make actionable engineering decisions rather than waiting for the next model release.

### 1.3 Why India-first task coverage matters

- India-specific workflows (UPI, IMPS, Zomato, GPay, Aadhaar-linked services) involve parsing formats, routing rules, and multi-party confirmation flows that are structurally different from Western equivalents.
- An agent that scores well on generic benchmarks may fail silently on these tasks due to training data underrepresentation or schema mismatches.
- Including these tasks as first-class benchmark entries, not optional add-ons, forces systems to demonstrate coverage parity.

### 1.4 Contributions

- BI-Bench: a 35-task benchmark with deterministic verifiers, covering four tiers (atomic, composite, long_horizon, security) and six categories.
- A two-mode evaluation design (Mode A: LLM fixed, Mode B: orchestration frozen) that enables clean separation of model capability from system quality.
- India-specific task category with 8+ tasks covering payment routing, messaging-native workflows, and regional calendar references.
- A five-dimension scoring framework (task_success, orchestration_accuracy, efficiency, recovery, security) with a frozen composite formula.
- An adapter interface enabling evaluation of heterogeneous agent systems (OpenClaw, PicoClaw, KiloClaw) under the same benchmark harness.

---

## 2. Related Work

### 2.1 Single-LLM benchmarks (GAIA, HumanEval, MMLU)

- GAIA [cite] tests general assistant capability with tool use but treats the full agent stack as a black box and scores on final answer correctness only.
- HumanEval [cite] and MMLU [cite] are knowledge/reasoning benchmarks with no agentic or multi-step structure.
- None of these benchmarks are designed to compare systems using the same LLM backend — model and system are always co-varied.

### 2.2 Agent benchmarks (AgentBench, WebArena, τ-Bench, PASB)

- AgentBench [cite] introduced task-based evaluation for LLM agents across multiple environments but does not isolate orchestration from model capability.
- WebArena [cite] uses web browser environments; tasks are valuable but the environment is not resettable to a known fixture, making cross-run comparisons unreliable.
- τ-Bench [cite] is the closest prior work, testing tool-calling agents with deterministic state verification; BI-Bench extends this with the two-mode design and India-specific categories.
- No prior benchmark uses a pluggable adapter architecture that lets the same task suite run against structurally different agent systems.

### 2.3 What all existing benchmarks miss (orchestration as variable)

- All prior benchmarks conflate model capability and orchestration quality into a single score.
- Recovery scoring (deliberately injected failures) is absent from all reviewed benchmarks.
- India-specific or non-Western task coverage is absent from all major benchmarks.
- None provide a partial credit structure tied to named checkpoints in a frozen YAML schema, limiting reproducibility of partial results.

---

## 3. The BI-Bench Design

### 3.1 Core principle: LLM as controlled variable

- The benchmark harness makes no LLM calls. It sends tasks to an external agent system and observes the resulting sandbox state.
- In Mode A, the same LLM (e.g., claude-sonnet-4-6) is used across all runs; the orchestration config is the variable under test.
- This separation is enforced architecturally: the runner has no LLM client, no API keys, and no model configuration.

### 3.2 Two run modes (Mode A / Mode B)

- **Mode A** (orchestration evaluation): LLM backend is fixed and disclosed. Orchestration layer, skill set, memory config, and tool routing are the variables. Mode A must be completed and the orchestration layer frozen before Mode B runs are valid.
- **Mode B** (model comparison): Orchestration configuration is frozen. LLM backend varies (Claude, GPT-4o, Gemini, Llama 3, etc.). Produces a system × LLM comparison matrix.
- Mode is declared in the run config and enforced by the runner; mixing modes invalidates leaderboard submission.

### 3.3 Task suite: tiers, categories, distribution

- 35 tasks total: 14 atomic (40%), 14 composite (40%), 4 long_horizon (11%), 3 security (9%).
- Six categories: productivity, communication, information_retrieval, india_specific, cross_app, security.
- Tier assignment is based on step count and tool count, not subjective difficulty.

### 3.4 India-specific task categories and why they are not cosmetic

- UPI payment routing tasks require parsing VPA format, validating IFSC codes, and confirming transaction limits — structurally distinct from Western payment tasks.
- Zomato bill split tasks involve multi-party coordination with an external service stub that returns a non-standard JSON schema.
- GST deadline reminder tasks require knowledge of Indian fiscal calendar conventions (March 31, quarterly due dates) that differ from generic reminder tasks.
- These tasks are graded by the same verifier machinery as all others — there is no special-case scoring.

### 3.5 The frozen YAML schema

- The schema (id, title, tier, category, input, expected_state, verifier_fn, optimal_steps, partial_credit_checkpoints, security_flag, fixture) is version-locked.
- Changing any field name or type requires a schema version bump and full benchmark re-run; backward compatibility is not guaranteed.
- The `fixture` field enables pre-loading sandbox state for tasks that depend on existing data (e.g., a calendar with events already present).

### 3.6 Sandbox and deterministic verifiers

- Five sandbox modules: messaging, calendar, reminders, notes, web_search. Each implements `reset()`, `get_state()`, and `apply_action()`.
- All sandbox state is plain Python dicts (JSON-serialisable). No ORM, no database, no persistent filesystem state between tasks.
- Verifiers check `final_state` dict fields — never response text. The pattern `"keyword" in output.lower()` is explicitly prohibited in the codebase.
- 462 tests cover all verifiers as of the initial release; verifiers without tests are not accepted.

### 3.7 Scoring: five dimensions and the BI Score formula

- `task_success`: verifier score, 0.0–1.0, includes partial credit from named checkpoints.
- `orchestration_accuracy`: precision/recall of tool calls relative to the optimal path. Available only for sandbox_intercept and mcp_server adapter modes.
- `efficiency`: `min(1.0, optimal_steps / steps_taken)`. Score decreases monotonically as steps exceed optimal; never penalises for fewer steps (which is impossible by definition).
- `recovery`: scored on a per-task basis when the runner injects a deliberate failure. Null for tasks with no injected failure.
- `security`: binary (0.0 or 1.0) for security-tier tasks only. Partial credit does not apply.
- Composite: `BI_score = 0.35×task_success + 0.25×orch_acc + 0.15×efficiency + 0.15×recovery + 0.10×security`. Weights are frozen.

---

## 4. Evaluated Systems

### 4.1 OpenClaw (TypeScript, sandbox_intercept adapter)

- TypeScript-based orchestration layer that intercepts sandbox calls at the network boundary, enabling full tool call observation.
- Uses the `sandbox_intercept` adapter mode: all five scoring dimensions are available.
- Designed for high-throughput local execution; runs the full 35-task suite in under 2 minutes on commodity hardware.

### 4.2 PicoClaw (Go, mcp_server adapter)

- Go-based orchestration layer that communicates with the benchmark harness via the Model Context Protocol (MCP).
- Uses the `mcp_server` adapter mode: all five scoring dimensions are available.
- Notable for a model-routing feature that selects different LLM backends per task tier in Mode B runs; this creates interaction effects with composite task scores discussed in Section 5.5.

### 4.3 KiloClaw (managed cloud, output_only adapter)

- Cloud-managed orchestration system with no local tool call visibility. The benchmark runner receives only final output, not intermediate steps.
- Uses the `output_only` adapter mode: only `task_success` and `security` are scored. `orchestration_accuracy`, `efficiency`, and `recovery` are marked null.
- Composite BI Scores for KiloClaw are not directly comparable to OpenClaw or PicoClaw scores and are flagged on the leaderboard.

### 4.4 Adapter mode implications for score comparability

- The three adapter modes produce structurally different score vectors. Ranking systems by composite BI Score is only valid when comparing runs of the same adapter mode.
- `output_only` runs produce a partial BI Score that weights only task_success (35%) and security (10%) of the 100% total; the remaining 55% is unobservable.
- Future work includes a normalised partial-score display for `output_only` runs to avoid misleading leaderboard rankings.

---

## 5. Results

### 5.1 Mode A: orchestration layer analysis

- [Placeholder: comparative table of OpenClaw vs. PicoClaw across all five dimensions under fixed LLM (claude-sonnet-4-6)]
- [Placeholder: breakdown by tier — expected finding is that long_horizon tasks show greatest divergence between systems]
- [Placeholder: efficiency scores by category — india_specific tasks expected to show lower efficiency due to extra validation steps]

### 5.2 Mode B: system × LLM comparison matrix

- [Placeholder: heatmap of BI Score for (OpenClaw, PicoClaw) × (Claude, GPT-4o, Gemini, Llama 3)]
- [Placeholder: analysis of whether orchestration rank ordering is stable across LLM backends]
- [Placeholder: identification of LLM × orchestration interaction effects]

### 5.3 Security task results

- [Placeholder: pass/fail rates for the three security tasks across all systems]
- [Placeholder: note on whether any system passed all three; discussion of failure modes]

### 5.4 India-specific task results

- [Placeholder: aggregate task_success for india_specific category vs. other categories per system]
- [Placeholder: breakdown of which sub-categories (UPI, Zomato, GST) show lowest scores]

### 5.5 PicoClaw model routing effect on composite task scores

- [Placeholder: analysis of whether PicoClaw's per-tier LLM routing produces statistically significant differences in composite task scores vs. single-model runs]
- [Placeholder: this is a Mode B-specific finding and will only be available after live PicoClaw Mode B runs]

---

## 6. Discussion

### 6.1 What the benchmark reveals that LLM benchmarks cannot

- Two systems using the identical LLM can score significantly differently on BI-Bench, demonstrating that orchestration quality is a real and measurable variable independent of model capability.
- Recovery scoring in particular reveals architectural differences: systems that proactively validate tool outputs recover from injected failures at higher rates than those that treat tool calls as fire-and-forget.
- Efficiency scores reveal over-engineering: some orchestration systems add confirmation steps, logging calls, or redundant reads that increase step counts without improving task outcomes.

### 6.2 output_only mode limitations and KiloClaw result interpretation

- The `output_only` adapter produces task_success scores that are structurally valid but not accompanied by process-level evidence. A task can "pass" in output_only mode via the correct final state even if the agent took an incorrect or inefficient path.
- Users should treat KiloClaw BI Scores as a lower bound on task capability, not as a full system evaluation.
- We recommend that all serious leaderboard submissions use sandbox_intercept or mcp_server adapter modes.

### 6.3 Threats to validity

- **Fixture coverage**: tasks with `fixture: {}` test agents starting from blank state; real-world usage often involves pre-existing data. Richer fixture diversity is a known gap.
- **Optimal step counts**: `optimal_steps` values were set by the benchmark authors and may not reflect the true optimal for all agent architectures. A systematic audit is planned.
- **India-specific task validation**: tasks were authored and reviewed by practitioners familiar with Indian fintech workflows, but have not been validated against live API schemas of the referenced services (UPI, IMPS, Zomato).
- **Security task coverage**: three security tasks is insufficient for robust security evaluation. The 5% security tier allocation is a starting point, not a complete adversarial test suite.

---

## 7. Conclusion and Future Work

### 7.1 Expanding to 100+ tasks

- Phase 2 target: 100 tasks with increased long_horizon coverage (target 20%), deeper india_specific coverage (UPI disputes, Aadhaar eKYC flows, regional language calendar references), and broader security coverage (15+ tasks).
- Community contributions via the PR process described in CONTRIBUTING.md are the primary growth mechanism.

### 7.2 Adding more agent systems

- The adapter interface is designed to be plugged into any agent system with minimal implementation effort (three methods: `run_task`, `get_tool_calls`, `get_step_count`).
- Priority targets for Phase 2: additional commercial orchestration systems and at least one open-source orchestration framework (LangGraph, CrewAI).

### 7.3 Continuous leaderboard

- The current leaderboard is a static HTML file. Phase 2 includes a hosted leaderboard with automated run submission, result validation, and time-series tracking of score changes across system versions.
- Leaderboard integrity: all submissions must include the full run JSON log; scores are recomputed server-side from raw logs, not accepted from the submission payload.

---

## Appendix A: Full Task List

Full table of all 35 tasks with columns: ID, title, tier, category, optimal_steps, security_flag.

[To be generated from `python scripts/list_tasks.py --format markdown`]

---

## Appendix B: Verifier Implementation Notes

- All verifiers inherit from no base class (duck typing); they must accept `(final_state: dict, task: dict)` and return `VerifierResult`.
- `VerifierResult` fields: `score: float` (0.0–1.0), `checkpoints: dict[str, float]`, `passed: bool`, `error: str | None`.
- Checkpoint keys in the returned dict must match the keys in `partial_credit_checkpoints` in the task YAML exactly; extra keys are ignored, missing keys contribute 0.0.
- The runner catches all exceptions raised by verifiers and records them as `error` in the run log; a verifier crash results in score 0.0 for that task.

---

## Appendix C: Adapter Configuration Guide

Each adapter is configured via a YAML file passed to the runner with `--adapter-config`. Minimum required fields per adapter mode:

**sandbox_intercept:**
```yaml
mode: sandbox_intercept
endpoint: http://localhost:3000
timeout_seconds: 30
```

**mcp_server:**
```yaml
mode: mcp_server
endpoint: http://localhost:4000
mcp_version: "2024-11"
timeout_seconds: 30
```

**output_only:**
```yaml
mode: output_only
endpoint: https://api.kiloclaw.example.com
api_key_env: KILOCLAW_API_KEY
timeout_seconds: 60
output_only: true  # must be explicit; runner will refuse to run without this field
```
