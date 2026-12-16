"""Subscribe to one event type on an isolated bus, without a provider."""

from bedrock_core.events import EventBus, EventType, RuntimeEvent


def log_completion(event: RuntimeEvent) -> None:
    print(event.source, event.event_type.value)


bus = EventBus()
bus.subscribe(log_completion, EventType.WORKFLOW_COMPLETED)
bus.publish(RuntimeEvent(event_type=EventType.WORKFLOW_COMPLETED, source="example"))
bus.unsubscribe(log_completion, EventType.WORKFLOW_COMPLETED)
