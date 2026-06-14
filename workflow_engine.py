"""
workflow_engine.py — n8n-style configurable workflow automation engine.

Provides a step-based pipeline execution framework where each step is
independently configurable (enable/disable, retries, timeouts) via a
JSON config file — demonstrating automation and workflow platform skills.
"""

import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from config import WORKFLOW_CONFIG_PATH

logger = logging.getLogger(__name__)


@dataclass
class StepResult:
    """Result of executing a single workflow step."""
    step_name: str
    status: str              # "success", "failed", "skipped"
    started_at: str = ""
    completed_at: str = ""
    duration_seconds: float = 0.0
    output: Any = None
    error_message: Optional[str] = None


@dataclass
class WorkflowResult:
    """Aggregate result of the entire workflow execution."""
    workflow_name: str
    status: str              # "completed", "failed", "partial"
    total_steps: int = 0
    completed_steps: int = 0
    failed_steps: int = 0
    skipped_steps: int = 0
    total_duration_seconds: float = 0.0
    step_results: list[StepResult] = field(default_factory=list)


@dataclass
class WorkflowStep:
    """Definition of a single pipeline step."""
    name: str
    function: Callable
    enabled: bool = True
    max_retries: int = 1
    timeout_seconds: float = 300.0
    description: str = ""
    on_success: Optional[Callable] = None
    on_failure: Optional[Callable] = None
    depends_on: list[str] = field(default_factory=list)


class WorkflowEngine:
    """
    Configurable workflow execution engine.

    Supports:
    - Step registration with priorities
    - JSON-based config to enable/disable steps
    - Per-step retry policies
    - Execution timing and performance tracking
    - Dependency checking between steps
    - Callbacks for success/failure hooks
    """

    def __init__(self, workflow_name: str = "BharatDigestPipeline"):
        self.workflow_name = workflow_name
        self.steps: list[WorkflowStep] = []
        self._config: dict = {}
        self._load_config()

    def _load_config(self) -> None:
        """Load workflow configuration from JSON file."""
        config_path = WORKFLOW_CONFIG_PATH
        if config_path.exists():
            try:
                with open(config_path, "r", encoding="utf-8") as f:
                    self._config = json.load(f)
                logger.info("Loaded workflow config from %s", config_path)
            except Exception as exc:
                logger.warning("Failed to load workflow config: %s", exc)
                self._config = {}
        else:
            logger.info("No workflow config found — using defaults")

    def register_step(
        self,
        name: str,
        function: Callable,
        description: str = "",
        max_retries: int = 1,
        timeout_seconds: float = 300.0,
        depends_on: Optional[list[str]] = None,
        on_success: Optional[Callable] = None,
        on_failure: Optional[Callable] = None,
    ) -> None:
        """Register a step in the workflow pipeline."""
        # Check config overrides
        step_config = self._config.get("steps", {}).get(name, {})
        enabled = step_config.get("enabled", True)
        retries = step_config.get("max_retries", max_retries)
        timeout = step_config.get("timeout_seconds", timeout_seconds)

        step = WorkflowStep(
            name=name,
            function=function,
            enabled=enabled,
            max_retries=retries,
            timeout_seconds=timeout,
            description=description,
            on_success=on_success,
            on_failure=on_failure,
            depends_on=depends_on or [],
        )
        self.steps.append(step)
        logger.debug(
            "Registered step '%s' (enabled=%s, retries=%d)",
            name, enabled, retries,
        )

    def _execute_step(
        self, step: WorkflowStep, context: dict
    ) -> StepResult:
        """Execute a single step with retry logic and timing."""
        started_at = datetime.now(timezone.utc).isoformat()

        if not step.enabled:
            logger.info("⏭️  Skipping disabled step: %s", step.name)
            return StepResult(
                step_name=step.name,
                status="skipped",
                started_at=started_at,
                completed_at=datetime.now(timezone.utc).isoformat(),
            )

        for attempt in range(1, step.max_retries + 1):
            try:
                logger.info(
                    "▶️  Executing step: %s (attempt %d/%d)",
                    step.name, attempt, step.max_retries,
                )
                start_time = time.time()
                output = step.function(context)
                elapsed = time.time() - start_time
                completed_at = datetime.now(timezone.utc).isoformat()

                logger.info(
                    "✅ Step '%s' completed in %.2fs", step.name, elapsed
                )

                # Success callback
                if step.on_success:
                    try:
                        step.on_success(step.name, output)
                    except Exception:
                        pass

                return StepResult(
                    step_name=step.name,
                    status="success",
                    started_at=started_at,
                    completed_at=completed_at,
                    duration_seconds=round(elapsed, 3),
                    output=output,
                )

            except Exception as exc:
                logger.warning(
                    "❌ Step '%s' failed (attempt %d): %s",
                    step.name, attempt, exc,
                )
                if attempt < step.max_retries:
                    wait = 2 ** attempt
                    logger.info("Retrying in %ds...", wait)
                    time.sleep(wait)

        # All retries exhausted
        completed_at = datetime.now(timezone.utc).isoformat()
        error_msg = f"Step '{step.name}' failed after {step.max_retries} attempts"
        logger.error(error_msg)

        # Failure callback
        if step.on_failure:
            try:
                step.on_failure(step.name, error_msg)
            except Exception:
                pass

        return StepResult(
            step_name=step.name,
            status="failed",
            started_at=started_at,
            completed_at=completed_at,
            duration_seconds=0.0,
            error_message=error_msg,
        )

    def _check_dependencies(
        self, step: WorkflowStep, completed: set[str]
    ) -> bool:
        """Check if all dependencies for a step are met."""
        for dep in step.depends_on:
            if dep not in completed:
                logger.warning(
                    "Step '%s' skipped — dependency '%s' not met",
                    step.name, dep,
                )
                return False
        return True

    def execute(self, initial_context: Optional[dict] = None) -> WorkflowResult:
        """
        Execute the full workflow pipeline.

        Args:
            initial_context: Shared data dict passed to all step functions.

        Returns:
            WorkflowResult with per-step metrics and overall status.
        """
        context = initial_context or {}
        workflow_start = time.time()
        completed_steps: set[str] = set()
        results: list[StepResult] = []

        logger.info("=" * 60)
        logger.info(
            "🚀 WORKFLOW ENGINE — Starting '%s' with %d steps",
            self.workflow_name, len(self.steps),
        )
        logger.info("=" * 60)

        for step in self.steps:
            # Dependency check
            if not self._check_dependencies(step, completed_steps):
                result = StepResult(
                    step_name=step.name,
                    status="skipped",
                    error_message="Dependencies not met",
                )
                results.append(result)
                continue

            result = self._execute_step(step, context)
            results.append(result)

            if result.status == "success":
                completed_steps.add(step.name)
                # Store step output in context for downstream steps
                context[f"_output_{step.name}"] = result.output

        # Aggregate results
        total_duration = round(time.time() - workflow_start, 3)
        n_completed = sum(1 for r in results if r.status == "success")
        n_failed = sum(1 for r in results if r.status == "failed")
        n_skipped = sum(1 for r in results if r.status == "skipped")

        if n_failed == 0:
            overall_status = "completed"
        elif n_completed > 0:
            overall_status = "partial"
        else:
            overall_status = "failed"

        logger.info("=" * 60)
        logger.info(
            "🏁 WORKFLOW FINISHED — %s | %d✅ %d❌ %d⏭️ | %.2fs",
            overall_status.upper(), n_completed, n_failed, n_skipped,
            total_duration,
        )
        logger.info("=" * 60)

        return WorkflowResult(
            workflow_name=self.workflow_name,
            status=overall_status,
            total_steps=len(self.steps),
            completed_steps=n_completed,
            failed_steps=n_failed,
            skipped_steps=n_skipped,
            total_duration_seconds=total_duration,
            step_results=results,
        )

    def get_step_names(self) -> list[str]:
        """Return the names of all registered steps."""
        return [s.name for s in self.steps]

    def get_step_status_summary(self) -> dict:
        """Return config-level summary of step enablement."""
        return {
            s.name: {"enabled": s.enabled, "retries": s.max_retries}
            for s in self.steps
        }
