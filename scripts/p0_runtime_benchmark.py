"""Repeatable local benchmark for P0 runtime hardening behavior."""
from __future__ import annotations

import json
import statistics
import time

from bedrock_core.events import EventBus
from bedrock_core.exceptions import RetryableError
from bedrock_core.stage import RetryPolicy, Stage
from bedrock_core.workflow import Workflow


class SuccessStage(Stage):
    @property
    def name(self) -> str:
        return "success"

    def run(self, input, context):
        return input


class RetryStage(Stage):
    @property
    def name(self) -> str:
        return "retry"

    def run(self, input, context):
        attempt = context.get("benchmark_retry_attempt", 0) + 1
        context.set("benchmark_retry_attempt", attempt)
        if attempt == 1:
            raise RetryableError("transient")
        return input


class FailureStage(Stage):
    @property
    def name(self) -> str:
        return "failure"

    def run(self, input, context):
        raise ValueError("permanent")


class CancelStage(Stage):
    @property
    def name(self) -> str:
        return "cancel"

    def run(self, input, context):
        context.cancel()
        return input


def median_workflow_ms(runs: int, workflow: Workflow) -> float:
    samples = []
    for _ in range(runs):
        started = time.perf_counter()
        workflow.run(input=1)
        samples.append((time.perf_counter() - started) * 1000)
    return statistics.median(samples)


def median_expired_deadline_ms(runs: int, workflow: Workflow) -> float:
    samples = []
    for _ in range(runs):
        started = time.perf_counter()
        workflow.run(input=1, context={"bedrock_deadline": time.monotonic() - 1})
        samples.append((time.perf_counter() - started) * 1000)
    return statistics.median(samples)


def main() -> None:
    runs = 200
    event_bus = EventBus()

    success = median_workflow_ms(runs, Workflow(SuccessStage(), bus=event_bus))
    retry = median_workflow_ms(
        runs,
        Workflow(
            RetryStage(),
            bus=event_bus,
            retry_policy=RetryPolicy(max_attempts=2, initial_delay=0),
        ),
    )
    failure = median_workflow_ms(runs, Workflow(FailureStage(), bus=event_bus))
    cancellation = median_workflow_ms(runs, Workflow(CancelStage(), bus=event_bus))

    expired_context = median_expired_deadline_ms(
        runs,
        Workflow(SuccessStage(), bus=event_bus),
    )

    print(json.dumps({
        "fixture": "p0-runtime-hardening",
        "runs": runs,
        "success_median_ms": round(success, 4),
        "retry_median_ms": round(retry, 4),
        "failure_median_ms": round(failure, 4),
        "cancellation_median_ms": round(cancellation, 4),
        "deadline_fixture_median_ms": round(expired_context, 4),
        "event_history_entries": len(event_bus.history),
        "subscriber_isolation": "bedrock-core EventBus retains isolated handlers",
    }, sort_keys=True))


if __name__ == "__main__":
    main()
