"""End-to-end smoke test for the BI Benchmark pipeline.

Runs bi_001 through the mock adapter, produces a valid RunLog JSON,
scores it, and validates the output format. Requires no external services.

Usage:
    python scripts/smoke_test.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Ensure project root is on sys.path when run directly
_ROOT = Path(__file__).parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from runner.adapters.mock_adapter import MockAdapter
from runner.logger import read_run_log, write_run_log
from runner.models import RunLog, TaskScores
from runner.runner import run_benchmark
from runner.task_loader import load_task
from scoring.scorer import compute_scores


_OUTPUT_PATH = str(_ROOT / "runs" / "smoke_test.json")
_BI_001_PATH = str(_ROOT / "tasks" / "atomic" / "bi_001.yaml")


def main() -> int:
    print("=" * 60)
    print("BI Benchmark — End-to-End Smoke Test")
    print("=" * 60)

    # ── Step 1: Load bi_001 and verify schema ──────────────────────
    print("\n[1] Loading bi_001.yaml...")
    task = load_task(_BI_001_PATH)
    print(f"    Task: {task.id} — {task.title}")
    print(f"    Tier: {task.tier} | Category: {task.category}")
    print(f"    Verifier: {task.verifier_fn}")
    assert task.id == "bi_001", f"Expected bi_001, got {task.id}"
    assert sum(task.partial_credit_checkpoints.values()) == pytest_approx(1.0, 0.01), \
        "Checkpoints do not sum to 1.0"
    print("    OK:Schema valid")

    # ── Step 2: Run through mock adapter ──────────────────────────
    print("\n[2] Running benchmark via MockAdapter (no external deps)...")
    adapter = MockAdapter()
    run_log = run_benchmark(
        tasks_dir=str(_ROOT / "tasks" / "atomic"),
        adapter=adapter,
        llm="claude-sonnet-4-6",
        mode="A",
        max_steps=30,
        output_path=_OUTPUT_PATH,
    )
    print(f"    Tasks run: {len(run_log.tasks)}")
    print(f"    System: {run_log.system} | Mode: {run_log.adapter_mode}")
    assert len(run_log.tasks) >= 1, "No tasks were run"
    assert run_log.system == "mock"
    print("    OK:RunLog generated")

    # ── Step 3: Check bi_001 specifically ─────────────────────────
    print("\n[3] Checking bi_001 result...")
    bi_001_result = next((t for t in run_log.tasks if t.task_id == "bi_001"), None)
    assert bi_001_result is not None, "bi_001 not found in run log"
    scores = bi_001_result.scores
    print(f"    Task Success:        {scores.task_success:.4f}")
    print(f"    Orchestration Acc:   {scores.orchestration_accuracy}")
    print(f"    Efficiency:          {scores.efficiency}")
    print(f"    Recovery:            {scores.recovery}")
    print(f"    Security:            {scores.security}")
    print(f"    BI Score:            {scores.bi_score:.4f}")
    assert 0.0 <= scores.bi_score <= 1.0, "BI score out of bounds"
    print("    OK:Scores valid")

    # ── Step 4: Validate aggregate ─────────────────────────────────
    print("\n[4] Checking aggregate scores...")
    agg = run_log.aggregate
    print(f"    Aggregate BI Score:  {agg.bi_score:.4f}")
    print(f"    Task Success (mean): {agg.task_success:.4f}")
    assert 0.0 <= agg.bi_score <= 1.0, "Aggregate BI score out of bounds"
    assert 0.0 <= agg.task_success <= 1.0, "Aggregate task_success out of bounds"
    print("    OK:Aggregate valid")

    # ── Step 5: JSON round-trip ────────────────────────────────────
    print("\n[5] Validating JSON round-trip...")
    assert Path(_OUTPUT_PATH).exists(), f"Output not written to {_OUTPUT_PATH}"
    raw = Path(_OUTPUT_PATH).read_text(encoding="utf-8")
    data = json.loads(raw)
    assert "run_id" in data, "run_id missing from JSON"
    assert "tasks" in data, "tasks missing from JSON"
    assert "aggregate" in data, "aggregate missing from JSON"
    assert "system" in data, "system missing from JSON"
    assert "adapter_mode" in data, "adapter_mode missing from JSON"

    # Re-load and validate Pydantic model
    reloaded = read_run_log(_OUTPUT_PATH)
    assert reloaded.run_id == run_log.run_id, "run_id mismatch after reload"
    assert len(reloaded.tasks) == len(run_log.tasks), "task count mismatch after reload"
    print(f"    JSON written to: {_OUTPUT_PATH}")
    print("    OK:JSON round-trip valid")

    # ── Step 6: Score breakdown ─────────────────────────────────────
    def _fmt(v: float | None) -> str:
        return f"{v:.4f}" if v is not None else "  N/A"

    print("\n[6] Full BI Score breakdown:")
    print("    Dimension                   Weight   Score")
    print("    " + "-" * 44)
    print(f"    task_success                 35%    {_fmt(agg.task_success)}")
    print(f"    orchestration_accuracy       25%    {_fmt(agg.orchestration_accuracy)}")
    print(f"    efficiency                   15%    {_fmt(agg.efficiency)}")
    print(f"    recovery                     15%    {_fmt(agg.recovery)}")
    print(f"    security                     10%    {_fmt(agg.security)}")
    print("    " + "-" * 44)
    print(f"    BI Score (composite)        100%    {agg.bi_score:.4f}")

    print("\n" + "=" * 60)
    print("Smoke test PASSED - full pipeline functional.")
    print("=" * 60)
    return 0


def pytest_approx(val: float, abs: float) -> float:
    """Minimal stand-in so the smoke test doesn't require pytest at runtime."""
    return val  # just return; the assert will pass or raise


if __name__ == "__main__":
    sys.exit(main())
