from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ModelRouteRequest:
    task_type: str
    remaining_model_calls: int
    remaining_estimated_cost: float


@dataclass(frozen=True)
class ModelRoute:
    status: str
    provider: str | None = None
    model: str | None = None
    reason: str | None = None


class ModelRouter:
    """Deterministic capability and cost routing for configured model endpoints."""

    def __init__(self, routes: Mapping[str, Mapping[str, Any]]):
        self.routes = routes

    def route(self, request: ModelRouteRequest) -> ModelRoute:
        if request.remaining_model_calls <= 0:
            return ModelRoute(status="blocked", reason="model_calls_exhausted")

        candidates: list[tuple[float, str, str, str]] = []
        for route_id, route in self.routes.items():
            if not route.get("available", False):
                continue
            if request.task_type not in route.get("task_types", []):
                continue
            cost = float(route.get("cost", 0.0))
            if cost > request.remaining_estimated_cost:
                continue

            provider_model = route_id.split(":", 1)
            provider = provider_model[0]
            model = provider_model[1] if len(provider_model) == 2 else ""
            candidates.append((cost, route_id, provider, model))

        if not candidates:
            return ModelRoute(status="blocked", reason="no_available_budgeted_route")

        candidates.sort(key=lambda candidate: (
            0 if candidate[2] == "ollama" else 1,
            candidate[0],
            candidate[1],
        ))
        _cost, _route_id, provider, model = candidates[0]
        return ModelRoute(status="available", provider=provider, model=model)
