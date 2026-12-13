from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional, Tuple, Type

from .events import EventBus, EventType, StageEvent, get_event_bus
from .exceptions import (
    CancellationError,
    DeadlineExceededError,
    RetryableError,
)


@dataclass
class StageResult:
    """Output of one Stage execution.

    Carries the output, latency, and any error. Applications
    compose stages by passing result.output to the next stage.
    """
    stage_name:  str
    output:      Any
    latency_ms:  float
    metadata:    Dict[str, Any] = field(default_factory=dict)
    error:       Optional[str]  = None
    tokens_in:   int            = 0
    tokens_out:  int            = 0

    @property
    def succeeded(self) -> bool:
        return self.error is None


@dataclass(frozen=True)
class RetryPolicy:
    """Opt-in retry behavior for stage execution."""
    max_attempts: int = 1
    initial_delay: float = 0.0
    backoff_factor: float = 2.0
    max_delay: Optional[float] = None
    retryable_exceptions: Tuple[Type[BaseException], ...] = (RetryableError,)
    jitter: Optional[Callable[[float], float]] = None
    sleeper: Callable[[float], None] = field(default=time.sleep, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        if self.initial_delay < 0:
            raise ValueError("initial_delay must be non-negative")
        if self.backoff_factor < 1:
            raise ValueError("backoff_factor must be at least 1")

    def should_retry(self, error: BaseException) -> bool:
        return isinstance(error, self.retryable_exceptions)

    def delay_for_attempt(self, failed_attempt: int) -> float:
        delay = self.initial_delay * (self.backoff_factor ** failed_attempt)
        if self.max_delay is not None:
            delay = min(delay, self.max_delay)
        if self.jitter is not None:
            delay = self.jitter(delay)
        return max(0.0, delay)


@dataclass
class StageContext:
    """Shared mutable context threaded through a pipeline execution."""
    correlation_id: str
    data: Dict[str, Any] = field(default_factory=dict)
    deadline: Optional[float] = None
    clock: Callable[[], float] = field(default=time.monotonic, repr=False)
    _cancelled: bool = field(default=False, init=False, repr=False)

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value

    def cancel(self) -> None:
        self._cancelled = True

    @property
    def cancelled(self) -> bool:
        return self._cancelled

    def remaining_time(self) -> Optional[float]:
        if self.deadline is None:
            return None
        return max(0.0, self.deadline - self.clock())

    def raise_if_cancelled(self) -> None:
        if self._cancelled:
            raise CancellationError("execution cancelled")
        if self.deadline is not None and self.remaining_time() == 0:
            raise DeadlineExceededError("deadline exceeded")


class Stage(ABC):
    """A single unit of work in a pipeline.

    Each Stage:
    - receives the previous output and a shared StageContext
    - emits STAGE_STARTED / STAGE_COMPLETED / STAGE_FAILED events
    - returns a StageResult

    Stages are not orchestrated by bedrock-core — applications
    call them directly in whatever order makes sense. This keeps
    orchestration policy in the application (where domain knowledge
    lives) rather than frozen in the framework.

    When a second independent pipeline proves shared orchestration
    semantics, that evidence will justify a Workflow abstraction.
    Until then, stages compose without a container.

    Usage in an application pipeline:

        ctx    = StageContext(correlation_id="abc123")
        result = RetrieveStage(retriever).execute(query, ctx)
        result = SummarizeStage(agent).execute(result.output, ctx)
    """

    @property
    def name(self) -> str:
        return self.__class__.__name__

    @abstractmethod
    def run(self, input: Any, context: StageContext) -> Any:
        """Execute this stage. Return the output for the next stage."""
        raise NotImplementedError

    def execute(
        self,
        input: Any,
        context: StageContext,
        bus: Optional[EventBus] = None,
        retry_policy: Optional[RetryPolicy] = None,
    ) -> StageResult:
        """Run with automatic event emission, timing, and optional retries."""
        _bus = bus or get_event_bus()
        policy = retry_policy or RetryPolicy()
        start = time.perf_counter()

        try:
            context.raise_if_cancelled()
        except (CancellationError, DeadlineExceededError) as exc:
            latency_ms = (time.perf_counter() - start) * 1000
            _bus.publish(StageEvent(
                event_type=EventType.STAGE_FAILED,
                source=self.name,
                stage_name=self.name,
                latency_ms=latency_ms,
                error=str(exc),
                correlation_id=context.correlation_id,
            ))
            return StageResult(
                stage_name=self.name,
                output=None,
                latency_ms=latency_ms,
                metadata={"cancelled": context.cancelled, "deadline": context.deadline},
                error=str(exc),
            )

        _bus.publish(StageEvent(
            event_type=EventType.STAGE_STARTED,
            source=self.name,
            stage_name=self.name,
            correlation_id=context.correlation_id,
        ))

        for attempt in range(1, policy.max_attempts + 1):
            try:
                context.raise_if_cancelled()
                output = self.run(input, context)
                context.raise_if_cancelled()
                latency_ms = (time.perf_counter() - start) * 1000
                _bus.publish(StageEvent(
                    event_type=EventType.STAGE_COMPLETED,
                    source=self.name,
                    stage_name=self.name,
                    latency_ms=latency_ms,
                    correlation_id=context.correlation_id,
                ))
                return StageResult(
                    stage_name=self.name,
                    output=output,
                    latency_ms=latency_ms,
                    metadata={"attempt": attempt},
                )

            except Exception as exc:
                if policy.should_retry(exc) and attempt < policy.max_attempts:
                    delay = policy.delay_for_attempt(attempt - 1)
                    if delay > 0:
                        policy.sleeper(delay)
                    continue

                latency_ms = (time.perf_counter() - start) * 1000
                _bus.publish(StageEvent(
                    event_type=EventType.STAGE_FAILED,
                    source=self.name,
                    stage_name=self.name,
                    latency_ms=latency_ms,
                    error="stage failed",
                    correlation_id=context.correlation_id,
                ))
                return StageResult(
                    stage_name=self.name,
                    output=None,
                    latency_ms=latency_ms,
                    metadata={"attempt": attempt, "retryable": policy.should_retry(exc)},
                    error=str(exc),
                )

        raise AssertionError("retry loop exhausted unexpectedly")
