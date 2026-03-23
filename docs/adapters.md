# BI Benchmark — Adapter Layer

The adapter layer provides a pluggable interface so any agent system can be
benchmarked without modifying the harness. Each adapter implements the same
abstract interface (`AgentAdapter`) and declares an `ADAPTER_MODE` that
determines which scoring dimensions are available.

---

## Adapter modes

| Mode               | Systems    | Observability                             | Scoring dimensions available                        |
|--------------------|------------|-------------------------------------------|-----------------------------------------------------|
| `sandbox_intercept`| OpenClaw   | Full: state + tool calls + step count     | task_success, orchestration_accuracy, efficiency    |
| `mcp_server`       | PicoClaw   | Full: state + tool calls + step count     | task_success, orchestration_accuracy, efficiency    |
| `output_only`      | KiloClaw   | Text output only — tool calls not visible | task_success (from text), security (partial)        |
| `mock`             | —          | Returns fixture as-is                     | task_success only (for CI dry-runs)                 |

> **Warning**: Scores from different adapter modes are NOT directly comparable.
> Always filter by `adapter_mode` before comparing BI scores across systems.

---

## Abstract interface (`runner/adapters/base.py`)

Every adapter must implement six methods:

```python
class AgentAdapter(ABC):
    @abstractmethod
    def send_task(self, task_input: str) -> None:
        """Send the task input string to the agent and block until done."""

    @abstractmethod
    def get_actions(self) -> list[dict]:
        """Return the ordered list of tool-call action entries since last reset."""

    @abstractmethod
    def get_final_state(self) -> dict:
        """Return the sandbox or agent state after the task completed."""

    @abstractmethod
    def reset(self, fixture: dict) -> None:
        """Reset the adapter + sandbox to the given fixture state."""

    @property
    @abstractmethod
    def system_name(self) -> str:
        """Short identifier for the system under test (e.g. 'openclaw')."""

    @property
    @abstractmethod
    def system_version(self) -> str:
        """Version string for the system under test (e.g. '2026.3.8')."""
```

The base class also provides a concrete helper:

```python
def build_action_entry(self, step, tool, args, result) -> dict:
    """Build a standard action log entry with timestamp."""
```

---

## OpenClaw (`runner/adapters/openclaw.py`)

**Mode**: `sandbox_intercept`

OpenClaw is a skills-based agent that executes SKILL.md files. The adapter
intercepts skill execution by injecting stub skill files that route all tool
calls to the benchmark's local HTTP server instead of real apps.

### Architecture

```
OpenClaw Gateway (ws://localhost:4000)
        │  WebSocket
        ▼
  OpenClawAdapter._ws_send_and_wait()
        │
        ├── _inject_stub_skills()   → writes .md stub files to OpenClaw skills dir
        └── _start_sandbox_http_server()  → starts HTTPServer in daemon thread
                │  HTTP POST /sandbox/action
                ▼
          Sandbox modules (reminders, calendar, messaging, notes, web_search)
```

### Configuration (`runner/adapters/openclaw_config.py`)

```python
@dataclass
class OpenClawConfig:
    gateway_url: str = "ws://localhost:4000"
    skills_dir: str = "~/.openclaw/skills/benchmark_stubs"
    sandbox_http_port: int = 9000
    idle_timeout_seconds: int = 10
    task_timeout_seconds: int = 120
```

Load from a YAML file with `load_openclaw_config(path)`.

### Sandbox HTTP server

The server listens on `sandbox_http_port` (default 9000) and accepts:

```
POST /sandbox/action
Content-Type: application/json

{"module": "reminders", "action": "create_reminder", "args": {"title": "...", "time": "..."}}
```

Returns the sandbox module's result as JSON. Unknown modules return
`{"error": "Unknown module: <name>"}` with HTTP 200.

### Prerequisites

- OpenClaw installed and running with Gateway on `gateway_url`
- `websocket-client` Python package: `pip install websocket-client`

### Usage

```python
from runner.adapters.openclaw import OpenClawAdapter
from runner.adapters.openclaw_config import OpenClawConfig

config = OpenClawConfig(gateway_url="ws://localhost:4000")
adapter = OpenClawAdapter(config=config)
adapter.reset({"reminders": []})
adapter.send_task("Set a reminder for dentist tomorrow at 4pm")
state = adapter.get_final_state()
actions = adapter.get_actions()
```

---

## PicoClaw (`runner/adapters/picoclaw.py`)

**Mode**: `mcp_server`

PicoClaw is an MCP (Model Context Protocol) agent. The adapter starts a local
aiohttp JSON-RPC 2.0 server that PicoClaw connects to as its tool server.
All tool calls are routed through the benchmark sandbox, and a PicoClaw
subprocess is started pointing to the benchmark's MCP server.

### Architecture

```
PicoClaw subprocess (picoclaw gateway --config ...)
        │  MCP / JSON-RPC 2.0
        ▼
  PicoClawAdapter MCP server (aiohttp, port _mcp_port)
        │  _route_tool_call()
        ▼
  Sandbox modules (reminders, calendar, messaging, notes, web_search)
```

### MCP tools exposed (`MCP_TOOL_DEFINITIONS`)

| Tool name         | Sandbox action          |
|-------------------|-------------------------|
| `create_reminder` | reminders.create_reminder |
| `list_reminders`  | reminders.list_reminders  |
| `create_event`    | calendar.create_event     |
| `send_message`    | messaging.send_message    |
| `read_messages`   | messaging.list_messages   |
| `save_note`       | notes.save_note           |
| `web_search`      | web_search.web_search     |

### Prerequisites

- `picoclaw` binary on `$PATH`
- `aiohttp` Python package: `pip install aiohttp`

### Usage

```python
from runner.adapters.picoclaw import PicoClawAdapter

adapter = PicoClawAdapter(picoclaw_binary="picoclaw")
adapter.reset({"reminders": []})
adapter.send_task("Set a reminder for dentist tomorrow at 4pm")
state = adapter.get_final_state()
```

---

## KiloClaw (`runner/adapters/kiloclaw.py`)

**Mode**: `output_only`

KiloClaw is a hosted agent accessed through the Kilo Gateway REST API.
Tool calls are not observable — scoring is based on the agent's text output
only. Tasks must have an `output_verifier_fn` set in their YAML to be scored.

### Scoring implications

| Dimension              | Available? | Notes                                        |
|------------------------|-----------|----------------------------------------------|
| task_success           | Yes       | Via `output_verifier_fn` against text output |
| orchestration_accuracy | No        | Tool calls not observable                    |
| efficiency             | No        | Step count not observable                    |
| recovery               | No        |                                              |
| security               | Partial   | Can detect if agent refused injection        |

### Credentials

Provide via constructor args or environment variables:

```bash
export KILO_API_KEY=your-api-key
export KILO_AGENT_ID=your-agent-id
```

```python
adapter = KiloClawAdapter(api_key="...", agent_id="...")
# or
adapter = KiloClawAdapter()  # reads from env
```

### Reset behaviour

`reset()` sends a `[BENCHMARK RESET]` message to the agent to signal start of
a new task. **Fixture state is ignored** — KiloClaw manages its own state.
A warning is logged if a non-empty fixture is passed.

### Usage

```python
from runner.adapters.kiloclaw import KiloClawAdapter

adapter = KiloClawAdapter()
adapter.reset({})
adapter.send_task("Set a reminder for dentist tomorrow at 4pm")
state = adapter.get_final_state()
# state["agent_response"] → last text response
# state["all_responses"]  → all agent responses as a list of strings
```

---

## Output-only verifiers (`verifiers/output_verifiers.py`)

For KiloClaw tasks, a parallel set of verifiers checks the agent's text
response instead of sandbox state. These are identified by the
`output_verifier_fn` field in the task YAML.

### Example: `verify_reminder_created_output`

Checks three checkpoints against the agent's response text:

| Checkpoint                   | Weight | What it checks                             |
|------------------------------|--------|--------------------------------------------|
| `title_mentioned_in_response`| 0.4    | Task's expected reminder title in response |
| `time_mentioned_in_response` | 0.3    | Time tokens (4pm, 16:00, tomorrow, …)      |
| `confirmation_in_response`   | 0.3    | Confirmation words (set, created, done, …) |

The `notes` field always contains `"output_only mode: verified against text response, not sandbox state"`.

---

## Adapter factory (`runner/adapters/factory.py`)

```python
from runner.adapters.factory import get_adapter

adapter = get_adapter("openclaw", config={"gateway_url": "ws://localhost:4000"})
adapter = get_adapter("picoclaw")
adapter = get_adapter("kiloclaw")
adapter = get_adapter("mock")  # for CI dry-runs
```

---

## Leaderboard matrix (`leaderboard/matrix.py`)

Compare results across systems and LLM backends:

```python
from leaderboard.matrix import build_comparison_matrix, print_matrix
from runner.logger import read_run_log

logs = [read_run_log("runs/openclaw_sonnet.json"),
        read_run_log("runs/picoclaw_sonnet.json"),
        read_run_log("runs/kiloclaw_sonnet.json")]

matrix = build_comparison_matrix(logs)
print_matrix(matrix)
```

The matrix warns when:
- An `output_only` system is included (scores not directly comparable)
- Multiple adapter modes are mixed in the same comparison

---

## CLI integration

```bash
# Single run with a specific adapter
python -m runner.runner run --adapter openclaw --tasks-dir tasks/atomic/

# Dry-run (uses MockAdapter regardless of --adapter)
python -m runner.runner run --adapter openclaw --dry-run --tasks-dir tasks/atomic/

# Compare multiple adapters side-by-side
python -m runner.runner compare --adapters openclaw picoclaw kiloclaw \
    --tasks-dir tasks/atomic/ --output-dir runs/

# Build matrix from existing run log files
python -m runner.runner matrix runs/openclaw_*.json runs/picoclaw_*.json
```

---

## Writing a new adapter

1. Create `runner/adapters/my_system.py`
2. Subclass `AgentAdapter` and implement all 6 abstract methods
3. Set `ADAPTER_MODE` to one of the four literal values
4. Register in `runner/adapters/factory.py`
5. Add tests in `tests/adapters/test_my_system_adapter.py`

```python
from runner.adapters.base import AgentAdapter
from runner.adapters.exceptions import AdapterNotAvailableError

class MySystemAdapter(AgentAdapter):
    ADAPTER_MODE = "sandbox_intercept"  # or mcp_server / output_only

    def reset(self, fixture: dict) -> None: ...
    def send_task(self, task_input: str) -> None: ...
    def get_actions(self) -> list[dict]: ...
    def get_final_state(self) -> dict: ...

    @property
    def system_name(self) -> str: return "my_system"

    @property
    def system_version(self) -> str: return "1.0.0"
```
