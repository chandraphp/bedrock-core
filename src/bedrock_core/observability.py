"""Dependency-free observability export contracts.

The functions in this module produce plain attribute maps that OpenTelemetry,
structured logging, and metrics subscribers can consume without importing an
SDK or coupling their exporter package to bedrock-core internals.
"""
from __future__ import annotations

from typing import Dict

from .events import PromptEvent, RetrievalEvent, RuntimeEvent, StageEvent


AttributeValue = str | int | float | bool


def export_event(event: RuntimeEvent) -> Dict[str, AttributeValue]:
    """Convert a runtime event to stable operational attributes.

    Arbitrary metadata and user payloads are intentionally excluded. Exporters
    should not accidentally receive prompts, retrieved text, API keys, or
    application-owned secrets merely by subscribing to the event bus.
    """
    attributes: Dict[str, AttributeValue] = {
        "bedrock.event.type": event.event_type.value,
        "bedrock.source": event.source,
        "bedrock.timestamp": event.timestamp,
    }
    if event.correlation_id is not None:
        attributes["bedrock.correlation_id"] = event.correlation_id

    if isinstance(event, StageEvent):
        if event.stage_name:
            attributes["bedrock.stage.name"] = event.stage_name
        attributes["bedrock.stage.latency_ms"] = event.latency_ms
        attributes["bedrock.tokens.input"] = event.tokens_in
        attributes["bedrock.tokens.output"] = event.tokens_out
        if event.error:
            attributes["bedrock.error"] = "stage failed"

    if isinstance(event, PromptEvent):
        if event.model:
            attributes["bedrock.model"] = event.model
        attributes["bedrock.tokens.input"] = event.tokens_in
        attributes["bedrock.tokens.output"] = event.tokens_out
        attributes["bedrock.latency_ms"] = event.latency_ms
        attributes["bedrock.cost_usd"] = event.cost_usd

    if isinstance(event, RetrievalEvent):
        attributes["bedrock.retrieval.hits"] = event.hits
        attributes["bedrock.latency_ms"] = event.latency_ms
        attributes["bedrock.retrieval.top_score"] = event.top_score

    return attributes
