"""Internal orchestration primitives.

`Stage` and `StageResult` are the public runtime primitives. This module owns
only the internal ordered workflow orchestration and its result type.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .events import EventBus, EventType, RuntimeEvent, get_event_bus
from .stage import RetryPolicy, Stage, StageContext, StageResult


@dataclass
class WorkflowResult:
    """Output of a Workflow execution — internal, not public API."""
    workflow_id:   str
    stage_results: List[StageResult]
    total_latency: float
    final_output:  Any = None
    error:         Optional[str] = None

    @property
    def succeeded(self) -> bool:
        return self.error is None and all(r.succeeded for r in self.stage_results)

    def get(self, stage_name: str) -> Optional[StageResult]:
        return next((r for r in self.stage_results if r.stage_name == stage_name), None)


class Workflow:
    """INTERNAL — not part of the public bedrock-core API.

    An ordered sequence of public `Stage` primitives. Stage execution and event
    emission stay owned by `Stage.execute()`; Workflow owns only sequencing and
    workflow lifecycle events.
    """

    def __init__(
        self,
        *stages: Stage,
        bus: Optional[EventBus] = None,
        retry_policy: Optional[RetryPolicy] = None,
    ):
        self.stages = list(stages)
        self._bus = bus or get_event_bus()
        self._retry_policy = retry_policy

    def add(self, stage: Stage) -> "Workflow":
        self.stages.append(stage)
        return self

    def run(self, input: Any = None, context: Optional[Dict[str, Any]] = None) -> WorkflowResult:
        workflow_id   = str(uuid.uuid4())[:8]
        workflow_context = {**(context or {})}
        deadline = workflow_context.pop("bedrock_deadline", None)
        stage_context = StageContext(
            correlation_id=workflow_id,
            data={**workflow_context, "workflow_id": workflow_id},
            deadline=deadline,
        )
        results: List[StageResult] = []
        current       = input
        t0            = time.perf_counter()

        self._bus.publish(RuntimeEvent(
            event_type=EventType.WORKFLOW_STARTED, source="Workflow",
            correlation_id=workflow_id,
            metadata={"stages": [s.name for s in self.stages]},
        ))

        try:
            stage_context.raise_if_cancelled()
            for stage in self.stages:
                stage_context.raise_if_cancelled()
                result = stage.execute(
                    current,
                    stage_context,
                    bus=self._bus,
                    retry_policy=self._retry_policy,
                )
                results.append(result)
                if not result.succeeded:
                    raise RuntimeError(result.error or "stage execution failed")
                current = result.output
        except Exception as exc:
            total = (time.perf_counter() - t0) * 1000
            self._bus.publish(RuntimeEvent(
                event_type=EventType.WORKFLOW_FAILED, source="Workflow",
                correlation_id=workflow_id,
                metadata={"error": "workflow failed", "total_latency_ms": total},
            ))
            return WorkflowResult(workflow_id, results, total, error=str(exc))

        total = (time.perf_counter() - t0) * 1000
        self._bus.publish(RuntimeEvent(
            event_type=EventType.WORKFLOW_COMPLETED, source="Workflow",
            correlation_id=workflow_id,
            metadata={"total_latency_ms": total, "stages": len(results)},
        ))
        return WorkflowResult(workflow_id, results, total, final_output=current)
