# Using the Event Bus


## Overview

The `EventBus` uses a publish-subscribe mechanism to help
developers observe runtime events in bedrock-core.

Runtime components can publish events to the bus, while
subscribers register handlers to receive those events
without modifying the execution engine.

Developers can use these handlers to inspect event details,
log stage transitions, and monitor workflow execution.


## Quick Start

The following examples assume that `bedrock-core` is installed
in your Python environment. All examples run offline.

See the [README](../README.md) for installation instructions.

The following example creates an `EventBus`, registers a callback,
and publishes a workflow completion event.

```python
from bedrock_core.events import EventBus, EventType, RuntimeEvent


def log_event(event: RuntimeEvent) -> None:
    print(f"Source: {event.source}")
    print(f"Event type: {event.event_type.value}")

bus = EventBus()
bus.subscribe(log_event, EventType.WORKFLOW_COMPLETED)

event = RuntimeEvent(
    event_type=EventType.WORKFLOW_COMPLETED,
    source="example",
)

bus.publish(event)
```
Expected Output:

```text
Source: example
Event type: workflow.completed
```

| Component | Description |
|---|---|
| `EventBus()` | Creates an isolated event bus. |
| `subscribe()` | Registers a callback for workflow completion events. |
| `RuntimeEvent` | Represents the event being published. |
| `publish()` | Invokes the matching callback. |


## Event Types

The `EventType` enumeration defines the following runtime events.
| Category | `EventType` member | Value | Description |
|---|---|---|---|
| Workflow | `WORKFLOW_STARTED` | `workflow.started` | A workflow begins execution. |
| Workflow | `WORKFLOW_COMPLETED` | `workflow.completed` | A workflow completes successfully. |
| Workflow | `WORKFLOW_FAILED` | `workflow.failed` | A workflow fails. |
| Stage | `STAGE_STARTED` | `stage.started` | A stage begins execution. |
| Stage | `STAGE_COMPLETED` | `stage.completed` | A stage completes successfully. |
| Stage | `STAGE_FAILED` | `stage.failed` | A stage fails. |
| Prompt | `PROMPT_STARTED` | `prompt.started` | Prompt processing begins. |
| Prompt | `PROMPT_COMPLETED` | `prompt.completed` | Prompt processing completes. |
| Retrieval | `RETRIEVAL_STARTED` | `retrieval.started` | A retrieval operation begins. |
| Retrieval | `RETRIEVAL_COMPLETED` | `retrieval.completed` | A retrieval operation completes. |
| Tool | `TOOL_STARTED` | `tool.started` | A tool begins execution. |
| Tool | `TOOL_COMPLETED` | `tool.completed` | A tool completes successfully. |
| Tool | `TOOL_FAILED` | `tool.failed` | A tool fails. |


## Subscribing to Events

Use `EventBus.subscribe()` to register a callback that receives published events.
A subscription can match all events or a specific event type.

### Wildcard subscriptions
Omit the `event_type` argument to receive every event published to the bus.
This is useful for general-purpose logging and monitoring.

### Type-specific subscriptions
Pass an `EventType` member as the second argument to receive only events of that type.

Multiple handlers can subscribe to the same event type.

The following example demonstrates both subscription types:
```python
from bedrock_core.events import EventBus, EventType, RuntimeEvent


def log_all(event: RuntimeEvent) -> None:
    print(f"All events: {event.event_type.value}")

def log_completed(event: RuntimeEvent) -> None:
    print(f"Completed stage: {event.source}")

bus = EventBus()

bus.subscribe(log_all)
bus.subscribe(log_completed, EventType.STAGE_COMPLETED)

bus.publish(RuntimeEvent(
    event_type=EventType.WORKFLOW_STARTED,
    source="workflow",
))

bus.publish(RuntimeEvent(
    event_type=EventType.STAGE_COMPLETED,
    source="processing",
))

```

Expected output:
```text
All events: workflow.started
All events: stage.completed
Completed stage: processing
```

### Subscription behaviour

- Wildcard handlers execute before type-specific handlers.
- Handlers execute synchronously, in registration order within each group.
- Registering the same handler under both matching subscriptions can cause it to execute twice.

## Publishing Events

Use `EventBus.publish()` to publish a `RuntimeEvent` or an instance of one of its subclasses.

By default, the bus records each published event in its history
before invoking matching handlers.

Handlers execute synchronously. The `publish()` method returns after
all matching handlers have been processed.

If no subscribers match an event, no callbacks are invoked.

Exceptions raised by individual handlers are **caught** and **ignored**,
allowing subsequent handlers to continue executing.

> **Note:** Keep callbacks lightweight, as slow handlers can
> delay the execution of the publishing application.



## Logging Stage Events

The following example registers a callback to log the start,
completion, and failure of a stage.

The callback prints the event type and source. For `StageEvent`
instances, it also prints the stage name and latency.
It also reports failed stages without exposing raw error messages.

A workflow completion event is included to demonstrate that the callback
receives only the subscribed stage event types.

```python
from bedrock_core.events import EventBus, EventType, StageEvent, RuntimeEvent


def log_stage(event: RuntimeEvent) -> None:
    print(f"Event type: {event.event_type.value}")
    print(f"Source: {event.source}")

    if isinstance(event, StageEvent):
        print(f"Stage: {event.stage_name}")
        print(f"Latency: {event.latency_ms:.1f} ms")

    if event.event_type == EventType.STAGE_FAILED:
        print("Status: Stage failed")

    print()

bus = EventBus()

bus.subscribe(log_stage, EventType.STAGE_STARTED)
bus.subscribe(log_stage, EventType.STAGE_COMPLETED)
bus.subscribe(log_stage, EventType.STAGE_FAILED)

stage_started = StageEvent(
    event_type=EventType.STAGE_STARTED,
    source="image_pipeline",
    stage_name="resize_image",
)

stage_completed = StageEvent(
    event_type=EventType.STAGE_COMPLETED,
    source="image_pipeline",
    stage_name="resize_image",
    latency_ms=235.5,
)

stage_failed = StageEvent(
    event_type=EventType.STAGE_FAILED,
    source="image_pipeline",
    stage_name="upload_image",
    latency_ms=120.0,
    error="Network unavailable",
)

workflow_completed = RuntimeEvent(
    event_type=EventType.WORKFLOW_COMPLETED,
    source="image_pipeline",
)

bus.publish(stage_started)
bus.publish(stage_completed)
bus.publish(stage_failed)
bus.publish(workflow_completed)

```
Expected Output:

```text
Event type: stage.started
Source: image_pipeline
Stage: resize_image
Latency: 0.0 ms

Event type: stage.completed
Source: image_pipeline
Stage: resize_image
Latency: 235.5 ms

Event type: stage.failed
Source: image_pipeline
Stage: upload_image
Latency: 120.0 ms
Status: Stage failed

```
This example runs offline and publishes sample events manually.

## Unsubscribing from Events

Use `EventBus.unsubscribe()` to remove a previously registered
callback. Pass the same handler and event type used when registering the
subscription.

```python
from bedrock_core.events import EventBus, EventType, RuntimeEvent


def log_event(event: RuntimeEvent) -> None:
    print(event.event_type.value)

bus = EventBus()

bus.subscribe(log_event)
bus.subscribe(log_event, EventType.STAGE_STARTED)

# Remove the wildcard subscription
bus.unsubscribe(log_event)

event = RuntimeEvent(
    event_type=EventType.STAGE_STARTED,
    source="example",
)

bus.publish(event)

# Remove the type-specific subscription.
bus.unsubscribe(log_event, EventType.STAGE_STARTED)

bus.publish(event)
```
Removing a wildcard subscription does not remove type-specific
subscriptions registered for the same handler.

To remove a handler from multiple event types, unsubscribe
from each event type individually.

## Event History

By default, the `EventBus` stores published events in an unbounded in-memory list,
including events with no matching subscribers.

There is no automatic size limit or expiration policy.
In long-running applications, memory usage can grow as events accumulate.
Applications should periodically call `bus.clear_history()` when previously recorded events
are no longer needed.

- `bus.history` returns a shallow copy of the recorded events.
- `bus.events_of_type(EventType.STAGE_FAILED)` returns a list of recorded events matching the specified event type.
- `bus.clear_history()` removes all recorded events while preserving existing subscriptions.

Removing a subscription does not affect previously recorded events.


## EventBus API Reference

| Method or property | Description | Return type |
|---|---|---|
| `subscribe(handler, event_type=None)` | Registers a handler for all events or a specific event type. | `EventBus` |
| `unsubscribe(handler, event_type=None)` | Removes a handler from the specified subscription group. | `None` |
| `publish(event)` | Publishes an event and invokes matching handlers. | `None` |
| `history` | Returns a shallow copy of recorded events. | `list[RuntimeEvent]` |
| `events_of_type(event_type)` | Returns recorded events matching the specified event type. | `list[RuntimeEvent]` |
| `clear_history()` | Clears recorded events without removing subscriptions. | `None` |

The `subscribe()` method returns the current `EventBus`
instance, allowing subscriptions to be chained.