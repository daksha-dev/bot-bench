"""Leaderboard comparison matrix builder.

Produces a system × LLM matrix from a list of RunLog objects.
"""

from __future__ import annotations

from runner.models import RunLog, TaskScores


def build_comparison_matrix(run_logs: list[RunLog]) -> dict:
    """Build a system × LLM comparison matrix from a list of RunLog objects.

    Args:
        run_logs: RunLog objects from different system/LLM combinations.

    Returns:
        A nested dict with shape::

            {
                "systems": [...],
                "models": [...],
                "matrix": {
                    "<system>": {
                        "<model>": {
                            "bi_score": float,
                            "task_success": float,
                            "orchestration_accuracy": float | None,
                            "efficiency": float | None,
                            "recovery": float | None,
                            "security": float | None,
                            "task_count": int,
                        }
                    }
                },
                "adapter_modes": {"<system>": "<mode>"},
                "warnings": [...]
            }
    """
    systems: list[str] = []
    models: list[str] = []
    adapter_modes: dict[str, str] = {}
    matrix: dict[str, dict[str, dict]] = {}
    warnings: list[str] = []

    for log in run_logs:
        system = log.system
        model = log.fixed_variable
        mode = log.adapter_mode

        if system not in systems:
            systems.append(system)
        if model not in models:
            models.append(model)

        adapter_modes[system] = mode

        if system not in matrix:
            matrix[system] = {}

        agg = log.aggregate
        matrix[system][model] = {
            "bi_score": round(agg.bi_score, 4),
            "task_success": round(agg.task_success, 4),
            "orchestration_accuracy": (
                round(agg.orchestration_accuracy, 4)
                if agg.orchestration_accuracy is not None else None
            ),
            "efficiency": (
                round(agg.efficiency, 4)
                if agg.efficiency is not None else None
            ),
            "recovery": (
                round(agg.recovery, 4)
                if agg.recovery is not None else None
            ),
            "security": (
                round(agg.security, 4)
                if agg.security is not None else None
            ),
            "task_count": len(log.tasks),
        }

    # Emit warnings for output_only systems
    for system, mode in adapter_modes.items():
        if mode == "output_only":
            warnings.append(
                f"{system} scores are output_only and not directly comparable "
                f"to sandbox_intercept or mcp_server scores. "
                f"orchestration_accuracy, efficiency, and recovery are always None."
            )

    # Warn if multiple adapter_modes are being compared
    unique_modes = set(adapter_modes.values()) - {"mock"}
    if len(unique_modes) > 1:
        warnings.append(
            "Cross-mode comparison detected: scores from different adapter_modes "
            "(sandbox_intercept, mcp_server, output_only) are NOT directly comparable. "
            "Use adapter_modes field to filter before comparing."
        )

    return {
        "systems": systems,
        "models": models,
        "matrix": matrix,
        "adapter_modes": adapter_modes,
        "warnings": warnings,
    }


def print_matrix(matrix_data: dict) -> None:
    """Print the comparison matrix as a formatted table using tabulate."""
    try:
        from tabulate import tabulate  # type: ignore[import-untyped]
    except ImportError:
        # Fallback: plain text
        import json
        print(json.dumps(matrix_data, indent=2))
        return

    systems: list[str] = matrix_data["systems"]
    models: list[str] = matrix_data["models"]
    mat: dict = matrix_data["matrix"]
    modes: dict = matrix_data["adapter_modes"]

    headers = ["system", "adapter_mode", "model", "bi_score", "task_success",
               "orch_acc", "efficiency", "recovery", "security", "tasks"]
    rows = []

    for system in systems:
        for model in models:
            if model not in mat.get(system, {}):
                continue
            cell = mat[system][model]
            rows.append([
                system,
                modes.get(system, "?"),
                model,
                cell.get("bi_score"),
                cell.get("task_success"),
                cell.get("orchestration_accuracy"),
                cell.get("efficiency"),
                cell.get("recovery"),
                cell.get("security"),
                cell.get("task_count"),
            ])

    print(tabulate(rows, headers=headers, tablefmt="github", floatfmt=".4f"))

    if matrix_data.get("warnings"):
        print("\nWarnings:")
        for w in matrix_data["warnings"]:
            print(f"  ⚠  {w}")
