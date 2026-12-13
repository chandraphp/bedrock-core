from __future__ import annotations

from typing import Any, Dict, List, Optional

from .capability import Capability


class ExecutionResult:
    """Result of one Runtime.execute() call.

    Operational data (metrics, trace, cost) lives here — on what just happened —
    rather than as mutable state on the agent. This keeps the agent object simple
    even as the operational surface grows.
    """

    def __init__(
        self,
        output: str,
        *,
        metrics: Dict[str, Any],
        trace: List[Dict[str, Any]],
        cost: Dict[str, Any],
    ):
        self.output = output
        self._metrics = metrics
        self._trace = trace
        self._cost = cost

    def metrics(self) -> Dict[str, Any]:
        return self._metrics

    def trace(self) -> List[Dict[str, Any]]:
        return self._trace

    def cost(self) -> Dict[str, Any]:
        return self._cost

    def __repr__(self) -> str:  # pragma: no cover - cosmetic
        return f"ExecutionResult(output={self.output!r})"


class BudgetExhaustedError(RuntimeError):
    pass


class Runtime:
    """Composes Capabilities. Everything else in the public API is sugar over this."""

    def __init__(self, capabilities: Optional[List[Capability]] = None):
        self.capabilities: List[Capability] = list(capabilities or [])

    def add_capability(self, capability: Capability) -> "Runtime":
        self.capabilities.append(capability)
        return self

    def execute(self, capability_name: str, **kwargs: Any) -> ExecutionResult:
        budget = kwargs.pop("execution_budget", None)
        execution_context = kwargs.pop("execution_context", None)
        if execution_context is not None:
            reservation = execution_context.reserve_model_call()
            if not reservation.reserved:
                raise BudgetExhaustedError(reservation.exhaustion_reason or "model_calls_exhausted")
        elif budget is not None:
            remaining_model_calls = getattr(budget, "remaining_model_calls", None)
            if remaining_model_calls is not None and remaining_model_calls <= 0:
                raise BudgetExhaustedError("model_calls_exhausted")
        for cap in self.capabilities:
            if cap.name == capability_name:
                try:
                    result = cap.run(**kwargs)
                    if execution_context is not None:
                        usage = result.metrics().get("tokens", {})
                        cost = result.cost()
                        execution_context.settle(
                            reservation.reservation_id,
                            int(usage.get("prompt_tokens", 0)),
                            int(usage.get("completion_tokens", 0)),
                            cost.get("usd") if isinstance(cost, dict) else None,
                        )
                    return result
                except Exception:
                    if execution_context is not None:
                        execution_context.fail(reservation.reservation_id)
                    raise
        if execution_context is not None:
            execution_context.cancel(reservation.reservation_id)
        known = [c.name for c in self.capabilities]
        raise ValueError(
            f"No capability named '{capability_name}' on this runtime. Known: {known}"
        )
