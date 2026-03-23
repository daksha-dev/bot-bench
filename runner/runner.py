"""BI Benchmark runner — main entry point.

Usage:
    # Run against a single adapter
    python -m runner.runner run \\
        --adapter mock \\
        --llm claude-sonnet-4-6 \\
        --mode A \\
        --tasks-dir tasks/ \\
        --output runs/run_001.json \\
        --max-steps 30

    # Compare all three systems on one LLM
    python -m runner.runner compare \\
        --adapters openclaw picoclaw kiloclaw \\
        --llm claude-sonnet-4-6 \\
        --tasks-dir tasks/ \\
        --output-dir runs/

    # Build leaderboard matrix from saved run logs
    python -m runner.runner matrix \\
        --runs-dir runs/ \\
        --output leaderboard/matrix.json
"""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from runner.logger import read_run_log, write_run_log
from runner.models import RunLog, TaskRunResult, TaskScores
from runner.task_loader import load_all_tasks
from scoring.scorer import compute_scores

if TYPE_CHECKING:
    from runner.adapters.base import AgentAdapter
    from runner.models import TaskDefinition

# Adapter mode constants (mirrors models.AdapterMode)
_ADAPTER_MODES: dict[str, str] = {
    "mock": "mock",
    "openclaw": "sandbox_intercept",
    "picoclaw": "mcp_server",
    "kiloclaw": "output_only",
}


def _get_adapter(
    adapter_name: str,
    system_version: str | None = None,
) -> "AgentAdapter":
    """Instantiate the correct adapter by name via the factory."""
    from runner.adapters.factory import get_adapter
    return get_adapter(adapter_name)


def _build_fixture(task: "TaskDefinition") -> dict:
    """Return the fixture for a task, overlaying task.fixture on safe defaults."""
    base: dict = {
        "reminders": [],
        "events": [],
        "messages": [],
        "notes": {},
        "search_performed": False,
        "last_query": None,
        "last_result": None,
        "history": [],
        "fixture_results": {},
    }
    base.update(task.fixture)  # task-specific initial state overrides defaults
    return base


def run_benchmark(
    tasks_dir: str,
    adapter: "AgentAdapter",
    llm: str,
    mode: str,
    max_steps: int = 30,
    output_path: str | None = None,
    system_version: str | None = None,
) -> RunLog:
    """Run the full benchmark suite and return a structured RunLog.

    Args:
        tasks_dir:      Directory containing task YAML files (searched recursively).
        adapter:        Instantiated AgentAdapter to run tasks against.
        llm:            LLM identifier string (e.g. 'claude-sonnet-4-6').
        mode:           'A' or 'B'.
        max_steps:      Maximum steps per task before scoring on partial state.
        output_path:    If given, write the RunLog JSON to this file.
        system_version: Override for the system version string.

    Returns:
        The completed RunLog.
    """
    tasks = load_all_tasks(tasks_dir)
    task_results: list[TaskRunResult] = []

    for task in tasks:
        fixture = _build_fixture(task)
        error_msg: str | None = None
        actions: list[dict] = []
        final_state: dict = {}

        try:
            adapter.reset(fixture)
            adapter.send_task(task.input)
            actions = adapter.get_actions()
            final_state = adapter.get_final_state()

            if len(actions) > max_steps:
                error_msg = (
                    f"Step limit exceeded: {len(actions)} steps taken, "
                    f"max {max_steps}. Scored on truncated state."
                )
                actions = actions[:max_steps]

        except Exception:
            error_msg = traceback.format_exc()

        steps_taken = len(actions) if actions else 1

        placeholder = TaskRunResult(
            task_id=task.id,
            tier=task.tier,
            category=task.category,
            steps_taken=steps_taken,
            optimal_steps=task.optimal_steps,
            actions=actions,
            final_state=final_state,
            scores=TaskScores(task_success=0.0),
            checkpoints_passed=[],
            error=error_msg,
        )

        try:
            scores = compute_scores(task, placeholder)
        except Exception:
            scores = TaskScores(task_success=0.0)
            if not error_msg:
                error_msg = traceback.format_exc()

        checkpoints_passed = [
            k for k, v in scores.model_dump().items()
            if isinstance(v, float) and v > 0.0 and k != "bi_score"
        ]

        # Capture model_used from PicoClaw if available
        model_used: str | None = getattr(adapter, "_model_used", None)

        task_result = TaskRunResult(
            task_id=task.id,
            tier=task.tier,
            category=task.category,
            steps_taken=steps_taken,
            optimal_steps=task.optimal_steps,
            actions=actions,
            final_state=final_state,
            scores=scores,
            checkpoints_passed=checkpoints_passed,
            error=error_msg,
            model_used=model_used,
        )
        task_results.append(task_result)

    aggregate = RunLog.compute_aggregate(task_results)
    adapter_mode = _ADAPTER_MODES.get(adapter.system_name, "mock")  # type: ignore[arg-type]
    run_log = RunLog(
        mode=mode,  # type: ignore[arg-type]
        fixed_variable=llm,
        timestamp=datetime.now(timezone.utc).isoformat(),
        tasks=task_results,
        aggregate=aggregate,
        system=adapter.system_name,
        system_version=system_version or adapter.system_version,
        adapter_mode=adapter_mode,  # type: ignore[arg-type]
    )

    if output_path:
        write_run_log(run_log, output_path)

    return run_log


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="runner",
        description="BI Benchmark runner",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # ── run ──────────────────────────────────────────────────────────────
    run_p = sub.add_parser("run", help="Run the benchmark against a single adapter")
    run_p.add_argument("--adapter", required=True,
                       choices=["mock", "openclaw", "picoclaw", "kiloclaw"],
                       help="Agent adapter to use")
    run_p.add_argument("--llm", required=True,
                       help="LLM identifier (e.g. claude-sonnet-4-6)")
    run_p.add_argument("--mode", required=True, choices=["A", "B"],
                       help="Benchmark mode (A=fixed LLM, B=fixed orchestration)")
    run_p.add_argument("--tasks-dir", default="tasks/",
                       help="Directory containing task YAML files")
    run_p.add_argument("--output", default=None,
                       help="Output path for run log JSON")
    run_p.add_argument("--max-steps", type=int, default=30,
                       help="Maximum steps per task (default: 30)")
    run_p.add_argument("--system-version", default=None,
                       help="Version string to record in the run log")
    run_p.add_argument("--dry-run", action="store_true",
                       help="Use mock adapter regardless of --adapter (no real connections)")

    # ── compare ──────────────────────────────────────────────────────────
    cmp_p = sub.add_parser("compare", help="Run multiple adapters and produce a comparison")
    cmp_p.add_argument("--adapters", nargs="+", required=True,
                       choices=["mock", "openclaw", "picoclaw", "kiloclaw"],
                       help="Adapters to run")
    cmp_p.add_argument("--llm", required=True,
                       help="LLM identifier")
    cmp_p.add_argument("--mode", default="B", choices=["A", "B"],
                       help="Benchmark mode (default: B)")
    cmp_p.add_argument("--tasks-dir", default="tasks/",
                       help="Directory containing task YAML files")
    cmp_p.add_argument("--output-dir", default="runs/",
                       help="Directory to write individual run logs")
    cmp_p.add_argument("--max-steps", type=int, default=30)

    # ── matrix ───────────────────────────────────────────────────────────
    mat_p = sub.add_parser("matrix", help="Build leaderboard matrix from existing run logs")
    mat_p.add_argument("--runs-dir", required=True,
                       help="Directory containing run log JSON files")
    mat_p.add_argument("--output", default=None,
                       help="Write matrix JSON to this path")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "run":
        effective_adapter = "mock" if getattr(args, "dry_run", False) else args.adapter
        adapter = _get_adapter(effective_adapter)
        run_log = run_benchmark(
            tasks_dir=args.tasks_dir,
            adapter=adapter,
            llm=args.llm,
            mode=args.mode,
            max_steps=args.max_steps,
            output_path=args.output,
            system_version=getattr(args, "system_version", None),
        )
        agg = run_log.aggregate
        print(f"Run complete — {len(run_log.tasks)} tasks  [{run_log.system} / {run_log.adapter_mode}]")
        print(f"  BI Score:            {agg.bi_score:.4f}")
        print(f"  Task Success:        {agg.task_success:.4f}")
        print(f"  Orchestration Acc:   {agg.orchestration_accuracy}")
        print(f"  Efficiency:          {agg.efficiency}")
        if args.output:
            print(f"  Log written to:      {args.output}")

    elif args.command == "compare":
        from runner.adapters.exceptions import AdapterNotAvailableError

        output_dir = Path(args.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        run_logs: list[RunLog] = []

        for adapter_name in args.adapters:
            print(f"\n--- Running {adapter_name} ---")
            try:
                adapter = _get_adapter(adapter_name)
                out_path = str(output_dir / f"{adapter_name}_{args.llm}.json")
                log = run_benchmark(
                    tasks_dir=args.tasks_dir,
                    adapter=adapter,
                    llm=args.llm,
                    mode=args.mode,
                    max_steps=args.max_steps,
                    output_path=out_path,
                )
                run_logs.append(log)
                print(f"  BI Score: {log.aggregate.bi_score:.4f}  → {out_path}")
            except AdapterNotAvailableError as exc:
                print(f"  SKIPPED — adapter not available: {exc}")
            except Exception as exc:
                print(f"  ERROR — {exc}")

        if run_logs:
            from leaderboard.matrix import build_comparison_matrix, print_matrix
            matrix = build_comparison_matrix(run_logs)
            print("\n=== Comparison Matrix ===")
            print_matrix(matrix)

    elif args.command == "matrix":
        from runner.logger import read_run_log
        from leaderboard.matrix import build_comparison_matrix, print_matrix

        runs_dir = Path(args.runs_dir)
        run_logs = []
        for json_path in sorted(runs_dir.glob("*.json")):
            try:
                run_logs.append(read_run_log(str(json_path)))
            except Exception as exc:
                print(f"Warning: could not load {json_path}: {exc}")

        if not run_logs:
            print("No valid run logs found.")
            return 1

        matrix = build_comparison_matrix(run_logs)
        print_matrix(matrix)

        if args.output:
            Path(args.output).parent.mkdir(parents=True, exist_ok=True)
            Path(args.output).write_text(
                json.dumps(matrix, indent=2), encoding="utf-8"
            )
            print(f"\nMatrix written to: {args.output}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
