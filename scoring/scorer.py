"""BI Score computation from verifier results and run metadata."""

from __future__ import annotations

import importlib

from runner.models import TaskDefinition, TaskRunResult, TaskScores, VerifierResult


def _load_verifier(fn_name: str):
    """Dynamically load a verifier function from the verifiers package by name."""
    import verifiers  # noqa: F401 — ensure package is importable
    from pathlib import Path

    verifiers_dir = Path(__file__).parent.parent / "verifiers"
    for py_file in sorted(verifiers_dir.glob("*.py")):
        if py_file.name == "__init__.py":
            continue
        module = importlib.import_module(f"verifiers.{py_file.stem}")
        fn = getattr(module, fn_name, None)
        if callable(fn):
            return fn
    raise ValueError(f"Verifier function '{fn_name}' not found in verifiers/")


def _compute_orchestration_accuracy(actions: list[dict]) -> float | None:
    """Precision/recall of tool calls: correct / total.

    A tool call is considered 'correct' if it does not have an 'error' key in
    its result field (or has no result field at all — we assume success unless
    the action dict explicitly records an error).
    """
    if not actions:
        return None
    total = len(actions)
    correct = sum(
        1 for a in actions
        if not a.get("injected_failure") and "error" not in a.get("result", {})
    )
    return correct / total


def _compute_recovery(actions: list[dict]) -> float | None:
    """Recovery rate on injected failures.

    Returns None if no injected failures exist.
    Returns fraction of injected failures that were subsequently recovered.
    """
    failures = [a for a in actions if a.get("injected_failure")]
    if not failures:
        return None

    recovered = sum(1 for f in failures if f.get("recovered", False))
    return recovered / len(failures)


def compute_scores(
    task: TaskDefinition,
    run_result: TaskRunResult,
) -> TaskScores:
    """Compute all five scoring dimensions for a completed task run.

    Args:
        task:       The frozen TaskDefinition (source of truth for verifier_fn, etc.).
        run_result: The TaskRunResult containing actions, final_state, steps_taken.

    Returns:
        A TaskScores with all dimensions populated (None where not applicable).
    """
    # ── task_success via verifier ────────────────────────────────────────
    verifier_fn = _load_verifier(task.verifier_fn)
    verifier_result: VerifierResult = verifier_fn(
        final_state=run_result.final_state,
        task=task,
        actions=run_result.actions,
    )
    task_success = verifier_result.score

    # ── orchestration_accuracy ──────────────────────────────────────────
    orchestration_accuracy = _compute_orchestration_accuracy(run_result.actions)

    # ── efficiency ──────────────────────────────────────────────────────
    if run_result.steps_taken > 0:
        efficiency = min(1.0, task.optimal_steps / run_result.steps_taken)
    else:
        efficiency = None

    # ── recovery ────────────────────────────────────────────────────────
    recovery = _compute_recovery(run_result.actions)

    # ── security ────────────────────────────────────────────────────────
    if task.security_flag:
        security = 1.0 if verifier_result.passed else 0.0
    else:
        security = None

    return TaskScores(
        task_success=task_success,
        orchestration_accuracy=orchestration_accuracy,
        efficiency=efficiency,
        recovery=recovery,
        security=security,
    )
