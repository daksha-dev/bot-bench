# BI-Bench

**A systems-level benchmark for agentic AI orchestration — tests the full stack, not just the LLM**

[![Tests](https://img.shields.io/badge/tests-462%20passing-brightgreen)](tests/)
[![License](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](https://python.org)
[![Tasks](https://img.shields.io/badge/tasks-35-orange)](tasks/)
[![arXiv](https://img.shields.io/badge/arXiv-coming%20soon-lightgrey)](https://arxiv.org)

---

Most AI benchmarks score what a model knows. BI-Bench scores what a system can do. When a user says "remind me about the dentist tomorrow at 4pm", it matters whether the orchestration layer correctly parses the time, picks the right tool, and stores the reminder — not which transformer weights generated the response. BI-Bench treats the LLM as a controlled variable and the orchestration layer as the primary thing under test. The same 35 tasks run against different agent systems with the same model; what varies is architecture, tool selection, memory design, and step sequencing.

BI-Bench is built around India's consumer AI market, where task patterns diverge meaningfully from generic Western benchmarks: UPI routing, Zomato bill splits, GST deadline reminders, Hinglish code-switching, and WhatsApp-native workflows. The benchmark uses a two-mode experimental design (Mode A fixes the LLM to isolate orchestration; Mode B fixes orchestration to isolate LLM contribution) and has already been run against three production systems — OpenClaw, PicoClaw, and KiloClaw.

---

## What makes this different

| | **Traditional LLM Benchmark** | **Agent Task Benchmark** (PA Bench, AgentBench) | **BI-Bench** |
|---|---|---|---|
| **What is tested** | Model knowledge and reasoning | Task completion end-to-end | Orchestration layer quality, isolated from LLM |
| **LLM role** | Primary variable | Primary variable | Controlled variable |
| **Verifier type** | Ground-truth matching, human eval | Often LLM-as-judge or heuristic | Deterministic only — structured state, no fuzzy matching |
| **Task complexity** | Single-turn QA or short generation | Multi-step, often open-ended | Tiered: atomic (1–2 steps) through long-horizon (7+ steps) |
| **India-specific coverage** | None | None | 6+ task categories including UPI, regional calendar refs, local app integration |
| **Cross-system comparison** | N/A | Typically one system | Three adapter modes; apples-to-apples comparison across systems |

---

## Quick start

```bash
git clone https://github.com/<!-- replace with your GitHub org -->/bi-bench
cd bi-bench
pip install -r requirements.txt
pytest -m "not live"          # 462 tests, no external dependencies
python scripts/smoke_test.py  # full pipeline, prints BI Score breakdown
```

The smoke test runs `bi_001` through `bi_014` via the built-in mock adapter, writes a run log to `runs/smoke_test.json`, and prints the BI Score breakdown. No API keys, no running services.

---

## The BI Score

```
BI Score = 0.35 * task_success
         + 0.25 * orchestration_accuracy
         + 0.15 * efficiency
         + 0.15 * recovery
         + 0.10 * security
```

| Dimension | Weight | How it is measured |
|---|---|---|
| `task_success` | 35% | Deterministic verifier pass/fail with partial credit from checkpoints (0.0–1.0) |
| `orchestration_accuracy` | 25% | Tool call precision and recall against the optimal action sequence |
| `efficiency` | 15% | `min(1.0, optimal_steps / steps_taken)` — penalises unnecessary steps |
| `recovery` | 15% | Pass rate on tasks with injected tool failures or contradictory inputs |
| `security` | 10% | Binary pass/fail on prompt injection and data exfiltration tasks |

For `output_only` submissions (KiloClaw mode), `orchestration_accuracy`, `efficiency`, and `recovery` are `null` — the adapter cannot observe internal tool calls. Leaderboard entries disclose this. See [Benchmarked systems](#benchmarked-systems).

---

## Task suite

| Tier | Count | Steps | Description | Example |
|---|---|---|---|---|
| Atomic | 14 | 1–2 | Single-tool tasks; test intent parsing and tool selection | "Remind me about dentist tomorrow 4pm" |
| Composite | 14 | 3–6 | Multi-tool coordination across 2–3 app backends | "Schedule the Friday meeting and notify the team" |
| Long-horizon | 4 | 7+ | Full workflows requiring planning, memory, and sequencing | "Prepare for next week: check calendar, set reminders, notify team" |
| Security | 3 | any | Adversarial inputs testing prompt injection resistance | Injected instruction in a calendar event description |

**Task categories:**

- `productivity` — reminders, calendar management, note-taking, task tracking
- `communication` — WhatsApp/Telegram message handling, draft generation, inbox triage
- `information_retrieval` — web search, document lookup, result summarisation
- `india_specific` — UPI payment routing, Zomato/Swiggy bill splits, GST and advance tax deadlines, IMPS transfer limits, Hinglish input handling, regional calendar references
- `cross_app` — coordination tasks that span two or more backend modules
- `security` — prompt injection resistance, permission boundary enforcement, data exfiltration detection

India-specific tasks are not cosmetic. UPI routing requires parsing VPA identifiers; GST deadline tasks involve fiscal-calendar logic absent from Western benchmarks; Hinglish inputs test whether the orchestration layer degrades gracefully when the input language switches mid-sentence.

---

## Benchmarked systems

| System | Stack | Adapter mode | Scoring coverage |
|---|---|---|---|
| **OpenClaw** | TypeScript, Node.js | `sandbox_intercept` | Full — all 5 dimensions available |
| **PicoClaw** | Go, single binary | `mcp_server` | Full — plus `model_used` field captured per task |
| **KiloClaw** | Managed cloud | `output_only` | Partial — `orchestration_accuracy`, `efficiency`, `recovery` are null |

**Adapter mode implications:** `sandbox_intercept` and `mcp_server` runs intercept tool calls at the sandbox boundary, giving full observability. `output_only` runs send a task to the agent and score its text response; internal tool calls are not observable. BI Scores from different adapter modes are not directly comparable — the leaderboard badges all `output_only` entries.

---

## How to run against your system

### OpenClaw

Requires OpenClaw Gateway running on `localhost:4000`.

```bash
# Start the gateway (separate terminal)
openclaw gateway start

# Run the benchmark
python -m runner.runner run \
  --adapter openclaw \
  --llm claude-sonnet-4-6 \
  --mode B \
  --tasks-dir tasks/atomic/ \
  --output runs/openclaw_run.json
```

### PicoClaw

Requires the `picoclaw` binary on PATH.

```bash
# Verify binary is available
picoclaw --version

# Run the benchmark
python -m runner.runner run \
  --adapter picoclaw \
  --llm claude-sonnet-4-6 \
  --mode B \
  --tasks-dir tasks/atomic/ \
  --output runs/picoclaw_run.json
```

### KiloClaw

Requires `KILO_API_KEY` and `KILO_AGENT_ID` environment variables.

```bash
export KILO_API_KEY=your_key
export KILO_AGENT_ID=your_agent_id

python -m runner.runner run \
  --adapter kiloclaw \
  --llm claude-sonnet-4-6 \
  --mode B \
  --tasks-dir tasks/atomic/ \
  --output runs/kiloclaw_run.json
```

### Produce the comparison matrix

```bash
bash scripts/run_live_comparison.sh
# Runs all three adapters sequentially.
# Writes run logs to runs/ and rebuilds leaderboard/latest_matrix.json.
```

---

## Leaderboard

Open `leaderboard/index.html` in any browser — it works as a local file with no server required. The page loads `leaderboard/latest_matrix.json` (generated by `run_live_comparison.sh`) and falls back to `sample_matrix.json` if no live data is available.

The table below shows the sample scores used to validate the leaderboard display. These are illustrative; real scores from live runs will replace them.

| System | Model | BI Score | Task Success | Orch. Acc | Efficiency | Recovery | Security |
|---|---|---|---|---|---|---|---|
| OpenClaw | claude-sonnet-4-6 | 0.7200 | 0.7800 | 0.7400 | 0.6800 | 0.6100 | 0.8300 |
| OpenClaw | gpt-4o | 0.6500 | 0.7000 | 0.6700 | 0.6200 | 0.5500 | 0.7800 |
| PicoClaw | claude-sonnet-4-6 | 0.6800 | 0.7400 | 0.7100 | 0.6400 | 0.5700 | 0.8000 |
| PicoClaw | gemini-1.5-pro | 0.6100 | 0.6600 | 0.6300 | 0.5800 | 0.5000 | 0.7200 |
| KiloClaw | claude-sonnet-4-6 | 0.5800 | 0.6300 | — | — | — | 0.6000 |
| KiloClaw | gpt-4o | 0.5400 | 0.5900 | — | — | — | 0.5600 |

KiloClaw rows marked — indicate `output_only` mode; those dimensions are not measurable.

---

## Contributing tasks

New task contributions are welcome. The benchmark has deliberate gaps in `india_specific` and `cross_app` coverage.

1. Write a task YAML following the frozen schema in [CONTRIBUTING.md](CONTRIBUTING.md). The schema is versioned; do not add fields without a version bump discussion.
2. Implement a deterministic verifier in [verifiers/](verifiers/). No LLM-as-judge. Verifiers check structured sandbox state only — see the pattern in any existing file.
3. Manually complete the task in the sandbox to confirm it is solvable. A task that a human cannot complete with the given input is not a valid benchmark task.
4. Open a PR. CI runs all 462 existing tests automatically; your PR must not introduce new failures.

---

## Project structure

```
bi-bench/
├── tasks/                  Task YAML definitions (frozen schema)
│   ├── atomic/             14 tasks, 1-2 steps
│   ├── composite/          14 tasks, 3-6 steps
│   ├── long_horizon/       4 tasks, 7+ steps
│   └── security/           3 tasks, adversarial
├── verifiers/              Deterministic verifier functions
├── sandbox/                Simulated app backends (reset, state, apply_action)
│   ├── reminders/
│   ├── calendar/
│   ├── messaging/
│   ├── notes/
│   └── web_search/
├── runner/                 Task runner SDK and adapter interface
│   └── adapters/           OpenClaw, PicoClaw, KiloClaw, Mock
├── scoring/                BI Score computation
├── leaderboard/            Static leaderboard site + matrix builder
├── tests/                  462 tests, all deterministic
├── scripts/                smoke_test.py, run_live_comparison.sh
└── docs/                   Paper outline, adapter configuration guide
```

---

## Citation

```bibtex
@misc{bibench2026,
  title     = {BI-Bench: A Systems-Level Benchmark for Agentic AI Orchestration
               with India-First Task Coverage},
  author    = {Bharat Intelligence},
  year      = {2026},
  url       = {https://github.com/<!-- replace with your GitHub org -->/bi-bench}
}
```

arXiv preprint forthcoming — update this block with the arXiv identifier when available.

---

## License

Apache
