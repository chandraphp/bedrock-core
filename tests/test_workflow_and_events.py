"""Tests for Event Bus and Stage protocol.

Workflow orchestration (the Workflow class) is tested here as an
internal implementation detail — it is NOT asserted as part of the
public API. See ADR-006 review decision: Workflow is promoted only
when a second independent workflow proves orchestration belongs in
the runtime.
"""

# Workflow imported directly — not via public API
import time

from bedrock_core import (
    EventBus,
    EventType,
    PromptEvent,
    RetrievalEvent,
    RuntimeEvent,
    Stage,
    StageEvent,
    StageResult,
)
from bedrock_core.exceptions import (
    CancellationError,
    DeadlineExceededError,
    RetryableError,
)
from bedrock_core.observability import export_event
from bedrock_core.stage import RetryPolicy, StageContext
from bedrock_core.workflow import Workflow

# ── Helpers ───────────────────────────────────────────────────────────────────

class DoubleStage(Stage):
    name = "double"
    def run(self, input, context): return input * 2

class AddTenStage(Stage):
    name = "add_ten"
    def run(self, input, context): return input + 10

class FailStage(Stage):
    name = "fail"
    def run(self, input, context): raise ValueError("intentional failure")

class RetryOnceStage(Stage):
    name = "retry_once"
    def run(self, input, context):
        attempts = context.get("retry_attempts", 0) + 1
        context.set("retry_attempts", attempts)
        if attempts == 1:
            raise RetryableError("temporary failure")
        return input * 3

class AlwaysRetryableStage(Stage):
    name = "always_retryable"
    def run(self, input, context):
        raise RetryableError("still unavailable")

class CancelStage(Stage):
    name = "cancel"
    def run(self, input, context):
        context.cancel()
        return input

class ShouldNotRunStage(Stage):
    name = "should_not_run"
    def run(self, input, context):
        raise AssertionError("stage after cancellation was executed")


# ── Event Bus ─────────────────────────────────────────────────────────────────

def test_event_bus_subscribe_and_publish():
    bus    = EventBus()
    events = []
    bus.subscribe(events.append)
    bus.publish(RuntimeEvent(event_type=EventType.WORKFLOW_STARTED, source="test"))
    assert len(events) == 1
    assert events[0].event_type == EventType.WORKFLOW_STARTED


def test_event_bus_type_filter():
    bus   = EventBus()
    all_  = []
    stage = []
    bus.subscribe(all_.append)
    bus.subscribe(stage.append, EventType.STAGE_COMPLETED)
    bus.publish(RuntimeEvent(event_type=EventType.WORKFLOW_STARTED, source="w"))
    bus.publish(RuntimeEvent(event_type=EventType.STAGE_COMPLETED,  source="s"))
    assert len(all_)  == 2
    assert len(stage) == 1


def test_event_bus_bad_handler_does_not_crash_runtime():
    bus = EventBus()
    bus.subscribe(lambda e: 1/0)
    bus.publish(RuntimeEvent(event_type=EventType.WORKFLOW_STARTED, source="test"))


def test_event_bus_history_and_filter():
    bus = EventBus()
    bus.publish(RuntimeEvent(event_type=EventType.STAGE_STARTED,   source="s"))
    bus.publish(RuntimeEvent(event_type=EventType.STAGE_COMPLETED, source="s"))
    assert len(bus.history) == 2
    assert len(bus.events_of_type(EventType.STAGE_STARTED)) == 1


def test_event_to_dict():
    e = RuntimeEvent(event_type=EventType.WORKFLOW_STARTED, source="test", correlation_id="abc")
    d = e.to_dict()
    assert d["event_type"] == "workflow.started"
    assert d["correlation_id"] == "abc"


def test_export_event_maps_stage_fields():
    event = StageEvent(
        event_type=EventType.STAGE_COMPLETED,
        source="RetrieveStage",
        correlation_id="run-123",
        stage_name="RetrieveStage",
        latency_ms=42.5,
        tokens_in=10,
        tokens_out=5,
    )
    attributes = export_event(event)
    assert attributes["bedrock.event.type"] == "stage.completed"
    assert attributes["bedrock.source"] == "RetrieveStage"
    assert attributes["bedrock.correlation_id"] == "run-123"
    assert attributes["bedrock.stage.name"] == "RetrieveStage"
    assert attributes["bedrock.stage.latency_ms"] == 42.5
    assert attributes["bedrock.tokens.input"] == 10
    assert attributes["bedrock.tokens.output"] == 5


def test_export_event_maps_prompt_and_retrieval_fields():
    prompt = PromptEvent(
        event_type=EventType.PROMPT_COMPLETED,
        source="MockProvider",
        correlation_id="run-456",
        model="mock-v1",
        tokens_in=20,
        tokens_out=8,
        latency_ms=15.0,
        cost_usd=0.002,
    )
    retrieval = RetrievalEvent(
        event_type=EventType.RETRIEVAL_COMPLETED,
        source="MockRetriever",
        correlation_id="run-456",
        query="sensitive query",
        hits=3,
        latency_ms=7.0,
        top_score=0.91,
    )
    prompt_attributes = export_event(prompt)
    retrieval_attributes = export_event(retrieval)
    assert prompt_attributes["bedrock.model"] == "mock-v1"
    assert prompt_attributes["bedrock.cost_usd"] == 0.002
    assert retrieval_attributes["bedrock.retrieval.hits"] == 3
    assert retrieval_attributes["bedrock.retrieval.top_score"] == 0.91
    assert "query" not in retrieval_attributes
    assert "sensitive query" not in str(retrieval_attributes)


def test_export_event_does_not_emit_arbitrary_metadata():
    event = RuntimeEvent(
        event_type=EventType.WORKFLOW_FAILED,
        source="Workflow",
        correlation_id="run-789",
        metadata={"api_key": "super-secret", "error": "provider failed"},
    )
    attributes = export_event(event)
    assert "api_key" not in str(attributes)
    assert "super-secret" not in str(attributes)


def test_export_event_does_not_emit_stage_exception_message():
    failure = StageEvent(
        event_type=EventType.STAGE_FAILED,
        source="provider",
        correlation_id="run-123",
        error="provider token=synthetic-secret",
    )
    attributes = export_event(failure)

    assert attributes["bedrock.error"] == "stage failed"
    assert attributes["bedrock.correlation_id"] == "run-123"
    assert "synthetic-secret" not in str(attributes)


def test_workflow_failure_events_do_not_emit_exception_message():
    class SecretFailureStage(Stage):
        def run(self, input, context):
            raise ValueError("provider token=synthetic-secret")

    bus = EventBus()
    result = Workflow(SecretFailureStage(), bus=bus).run()

    assert result.error == "provider token=synthetic-secret"
    assert "synthetic-secret" not in str([event.to_dict() for event in bus.history])
    assert len(bus.events_of_type(EventType.STAGE_FAILED)) == 1
    assert len(bus.events_of_type(EventType.WORKFLOW_FAILED)) == 1


# ── Stage protocol ────────────────────────────────────────────────────────────

def test_stage_result_succeeded():
    r = StageResult(stage_name="s", output=42, latency_ms=10.0)
    assert r.succeeded
    assert r.output == 42


def test_stage_result_failed():
    r = StageResult(stage_name="s", output=None, latency_ms=5.0, error="oops")
    assert not r.succeeded


def test_stage_is_abstract():
    import pytest
    with pytest.raises(TypeError):
        Stage()   # type: ignore


def test_stage_default_name_is_class_name():
    assert DoubleStage().name == "double"


# ── Workflow (internal — not public API) ──────────────────────────────────────

def test_workflow_executes_stages_in_order():
    result = Workflow(DoubleStage(), AddTenStage()).run(input=5)
    assert result.final_output == 20  # 5*2=10, 10+10=20
    assert result.succeeded


def test_workflow_emits_lifecycle_events():
    bus    = EventBus()
    events = []
    bus.subscribe(events.append)
    Workflow(DoubleStage(), bus=bus).run(input=3)
    types = [e.event_type for e in events]
    assert EventType.WORKFLOW_STARTED   in types
    assert EventType.STAGE_COMPLETED    in types
    assert EventType.WORKFLOW_COMPLETED in types


def test_workflow_records_stage_latency():
    result = Workflow(DoubleStage(), AddTenStage()).run(input=1)
    assert all(r.latency_ms >= 0 for r in result.stage_results)


def test_workflow_failed_stage_emits_event():
    bus    = EventBus()
    events = []
    bus.subscribe(events.append)
    result = Workflow(DoubleStage(), FailStage(), bus=bus).run(input=3)
    assert not result.succeeded
    types  = [e.event_type for e in events]
    assert EventType.STAGE_FAILED    in types
    assert EventType.WORKFLOW_FAILED in types


def test_workflow_retries_retryable_stage():
    sleeps = []
    policy = RetryPolicy(max_attempts=3, initial_delay=0.01, sleeper=sleeps.append)
    result = Workflow(RetryOnceStage(), retry_policy=policy).run(input=4)
    assert result.succeeded
    assert result.final_output == 12
    assert result.stage_results[0].metadata["attempt"] == 2
    assert sleeps == [0.01]


def test_workflow_does_not_retry_non_retryable_stage():
    policy = RetryPolicy(max_attempts=3, initial_delay=0)
    result = Workflow(FailStage(), retry_policy=policy).run(input=4)
    assert not result.succeeded
    assert result.stage_results[0].metadata["attempt"] == 1


def test_workflow_returns_typed_result_after_retry_exhaustion():
    policy = RetryPolicy(max_attempts=3, initial_delay=0)
    bus = EventBus()
    events = []
    bus.subscribe(events.append)
    result = Workflow(AlwaysRetryableStage(), retry_policy=policy, bus=bus).run(input=4)
    assert not result.succeeded
    assert result.stage_results[0].metadata["attempt"] == 3
    assert result.stage_results[0].error == "still unavailable"
    assert EventType.STAGE_FAILED in [e.event_type for e in events]
    assert EventType.WORKFLOW_FAILED in [e.event_type for e in events]


def test_stage_context_cancellation_is_cooperative():
    context = StageContext(correlation_id="cancel-test")
    context.cancel()
    try:
        context.raise_if_cancelled()
    except CancellationError:
        pass
    else:
        raise AssertionError("cancelled context did not raise")


def test_workflow_stops_before_stage_after_cancellation():
    result = Workflow(CancelStage(), ShouldNotRunStage()).run(input=4)
    assert not result.succeeded
    assert isinstance(result.error, str)
    assert result.error == "execution cancelled"
    assert len(result.stage_results) == 1


def test_workflow_deadline_stops_before_next_stage():
    context = {"bedrock_deadline": time.monotonic() - 1}
    result = Workflow(DoubleStage(), ShouldNotRunStage()).run(input=4, context=context)
    assert not result.succeeded
    assert isinstance(result.error, str)
    assert "deadline exceeded" in result.error
    assert len(result.stage_results) == 0


def test_stage_context_deadline_remaining():
    context = StageContext(
        correlation_id="deadline-test",
        deadline=time.monotonic() + 60,
    )
    assert context.remaining_time() is not None
    assert context.remaining_time() > 0
    context.raise_if_cancelled()


def test_stage_context_expired_deadline_raises_typed_error():
    context = StageContext(
        correlation_id="expired-test",
        deadline=time.monotonic() - 1,
    )
    try:
        context.raise_if_cancelled()
    except DeadlineExceededError:
        pass
    else:
        raise AssertionError("expired deadline did not raise")


def test_workflow_correlation_id_consistent():
    bus    = EventBus()
    events = []
    bus.subscribe(events.append)
    Workflow(DoubleStage(), AddTenStage(), bus=bus).run(input=1)
    ids = {e.correlation_id for e in events if e.correlation_id}
    assert len(ids) == 1


def test_stage_composable_across_workflows():
    double = DoubleStage()
    r1 = Workflow(double).run(input=3)
    r2 = Workflow(double, AddTenStage()).run(input=3)
    assert r1.final_output == 6
    assert r2.final_output == 16


# ── Public API does NOT include Workflow ──────────────────────────────────────

def test_workflow_not_in_public_api():
    """Workflow is internal until a second independent workflow proves
    orchestration belongs in the runtime. See ADR-006 review decision."""
    import bedrock_core
    assert "Workflow"       not in bedrock_core.__all__
    assert "WorkflowResult" not in bedrock_core.__all__


def test_stage_and_events_are_in_public_api():
    import bedrock_core
    for symbol in ["Stage", "StageResult", "EventBus", "EventType", "RuntimeEvent"]:
        assert symbol in bedrock_core.__all__, f"{symbol} missing from public API"
