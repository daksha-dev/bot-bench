"""Core Pydantic v2 data models for the BI Benchmark harness."""

from __future__ import annotations

from typing import Literal
import uuid

from pydantic import BaseModel, Field, field_validator, model_validator, computed_field

AdapterMode = Literal["sandbox_intercept", "mcp_server", "output_only", "mock"]


class TaskDefinition(BaseModel):
    """Mirrors the frozen YAML task schema. Do not add fields without a version bump."""

    id: str
    title: str
    tier: Literal["atomic", "composite", "long_horizon", "security"]
    category: Literal[
        "productivity",
        "communication",
        "information_retrieval",
        "india_specific",
        "cross_app",
        "security",
    ]
    input: str
    expected_state: dict
    verifier_fn: str
    optimal_steps: int
    partial_credit_checkpoints: dict[str, float]
    security_flag: bool
    # Optional: output-only verifier for KiloClaw (output_only mode)
    output_verifier_fn: str | None = None
    # Optional: initial sandbox state loaded before each task run
    fixture: dict = Field(default_factory=dict)

    @field_validator("partial_credit_checkpoints")
    @classmethod
    def checkpoints_sum_to_one(cls, v: dict[str, float]) -> dict[str, float]:
        total = sum(v.values())
        if abs(total - 1.0) > 0.01:
            raise ValueError(
                f"partial_credit_checkpoints values must sum to 1.0 (±0.01), got {total:.4f}"
            )
        return v


class VerifierResult(BaseModel):
    """Return type for all verifier functions."""

    score: float = Field(ge=0.0, le=1.0)
    checkpoints: dict[str, float]
    passed: bool
    notes: str | None = None

    @model_validator(mode="after")
    def passed_requires_full_score(self) -> "VerifierResult":
        # passed=True is only meaningful when score==1.0; we don't hard-enforce this
        # because partial verifiers may set it differently, but we keep the convention.
        return self


class TaskScores(BaseModel):
    """Per-task dimension scores plus the computed BI composite score."""

    task_success: float = Field(ge=0.0, le=1.0)
    orchestration_accuracy: float | None = Field(default=None, ge=0.0, le=1.0)
    efficiency: float | None = Field(default=None, ge=0.0, le=1.0)
    recovery: float | None = Field(default=None, ge=0.0, le=1.0)
    security: float | None = Field(default=None, ge=0.0, le=1.0)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def bi_score(self) -> float:
        """Frozen BI Score formula — do not change weights without a spec version bump."""
        return (
            0.35 * self.task_success
            + 0.25 * (self.orchestration_accuracy or 0.0)
            + 0.15 * (self.efficiency or 0.0)
            + 0.15 * (self.recovery or 0.0)
            + 0.10 * (self.security or 0.0)
        )


class TaskRunResult(BaseModel):
    """Outcome of running a single task."""

    task_id: str
    tier: str
    category: str
    steps_taken: int
    optimal_steps: int
    actions: list[dict]
    final_state: dict
    scores: TaskScores
    checkpoints_passed: list[str]
    error: str | None = None
    # PicoClaw-specific: the model actually used (may differ from configured model due to routing)
    model_used: str | None = None
    # Set to True when an output_verifier_fn was used instead of the sandbox verifier
    output_only_scored: bool = False


class RunLog(BaseModel):
    """Top-level structured log for a full benchmark run (leaderboard submission unit)."""

    run_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    mode: Literal["A", "B"]
    fixed_variable: str  # e.g. "claude-sonnet-4-6" for Mode A
    timestamp: str  # ISO 8601
    tasks: list[TaskRunResult]
    aggregate: TaskScores
    # Adapter identity — defaults allow backward-compatible loading of pre-adapter run logs
    system: str = "unknown"
    system_version: str = "unknown"
    adapter_mode: AdapterMode = "mock"

    @classmethod
    def compute_aggregate(cls, task_results: list[TaskRunResult]) -> TaskScores:
        """Compute mean scores across all task results."""
        if not task_results:
            return TaskScores(task_success=0.0)

        def _mean(values: list[float | None]) -> float | None:
            real = [v for v in values if v is not None]
            return sum(real) / len(real) if real else None

        return TaskScores(
            task_success=sum(t.scores.task_success for t in task_results) / len(task_results),
            orchestration_accuracy=_mean(
                [t.scores.orchestration_accuracy for t in task_results]
            ),
            efficiency=_mean([t.scores.efficiency for t in task_results]),
            recovery=_mean([t.scores.recovery for t in task_results]),
            security=_mean([t.scores.security for t in task_results]),
        )
