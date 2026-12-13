from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional


@dataclass(frozen=True)
class ExecutionBudget:
    max_model_calls: int = 8
    max_input_tokens: int = 30_000
    max_output_tokens: int = 6_000
    max_tool_calls: int = 20
    max_duration_seconds: float = 180.0
    max_estimated_cost_usd: float | None = None


@dataclass(frozen=True)
class BudgetRemaining:
    model_calls: int
    input_tokens: int
    output_tokens: int
    tool_calls: int
    duration_seconds: float
    estimated_cost_usd: float | None


@dataclass(frozen=True)
class Reservation:
    reserved: bool
    reservation_id: str
    exhaustion_reason: str | None = None


@dataclass(frozen=True)
class Settlement:
    reservation_id: str
    actual_input_tokens: int
    actual_output_tokens: int
    actual_cost: float | None
    remaining: BudgetRemaining


@dataclass
class _Usage:
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    tool_calls: int = 0
    duration_seconds: float = 0.0
    estimated_cost_usd: float = 0.0
    unknown_model_cost: bool = False


class PricingRegistry:
    """Versioned estimates; unknown pricing is returned as unknown, not zero."""

    def __init__(self, rates: Optional[dict[str, dict[str, float]]] = None):
        self._rates = rates or {}

    def estimate(
        self,
        model: str,
        input_tokens: int,
        output_tokens: int,
    ) -> float | None:
        rates = self._rates.get(model)
        if rates is None:
            return None
        if "input" not in rates or "output" not in rates:
            return None
        return (input_tokens * rates["input"]) + (output_tokens * rates["output"])


class ExecutionContext:
    """Tenant/investigation-scoped budget context for model and tool operations."""

    def __init__(
        self,
        tenant_id: str,
        operation_id: str,
        budget: ExecutionBudget,
        ledger: "BudgetLedger | None" = None,
    ):
        self.tenant_id = tenant_id
        self.operation_id = operation_id
        self.budget = budget
        self.ledger = ledger or BudgetLedger(budget)
        self._unknown_model_cost = False

    def reserve_model_call(
        self,
        input_tokens: int = 0,
        output_tokens: int = 0,
        estimated_cost: float | None = None,
    ) -> Reservation:
        return self.ledger.reserve(
            self.tenant_id,
            self.operation_id,
            model_calls=1,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost=estimated_cost,
        )

    def reserve_tool_call(self) -> Reservation:
        return self.ledger.reserve(
            self.tenant_id,
            self.operation_id,
            tool_calls=1,
        )

    def reserve_adapter_call(
        self,
        log_records: int = 0,
        response_bytes: int = 0,
    ) -> Reservation:
        return self.ledger.reserve(
            self.tenant_id,
            self.operation_id,
            tool_calls=1,
            input_tokens=log_records,
            output_tokens=log_records,
        )

    def settle(
        self,
        reservation_id: str,
        actual_input_tokens: int,
        actual_output_tokens: int,
        actual_cost: float | None,
    ):
        if actual_cost is None:
            self._unknown_model_cost = True
        return self.ledger.settle(
            reservation_id,
            actual_input_tokens,
            actual_output_tokens,
            actual_cost,
        )

    def cancel(self, reservation_id: str) -> None:
        self.ledger.cancel(reservation_id)

    def fail(
        self,
        reservation_id: str,
        actual_input_tokens: int = 0,
        actual_output_tokens: int = 0,
        actual_cost: float | None = None,
    ):
        if actual_cost is None:
            self._unknown_model_cost = True
        return self.ledger.fail(
            reservation_id,
            actual_input_tokens,
            actual_output_tokens,
            actual_cost,
        )

    @property
    def remaining(self) -> BudgetRemaining:
        return self.ledger.remaining(self.tenant_id)

    @property
    def summary(self) -> dict:
        return {
            "tenant_id": self.tenant_id,
            "operation_id": self.operation_id,
            "remaining": self.remaining,
            "unknown_model_cost": self._unknown_model_cost,
        }


class BudgetLedger:
    """Thread-safe atomic reservation and settlement ledger for tenant budgets."""

    def __init__(
        self,
        budget: ExecutionBudget,
        monotonic: Callable[[], float] = time.monotonic,
        index: int | None = None,
    ):
        self.budget = budget
        self._monotonic = monotonic
        self._lock = threading.Lock()
        self._usage: dict[str, _Usage] = {}
        self._reservations: dict[str, tuple[str, _Usage]] = {}
        self._sequence = index or 0
        self._started: dict[str, float] = {}

    def _tenant_usage(self, tenant_id: str) -> _Usage:
        return self._usage.setdefault(tenant_id, _Usage())

    def reserve(
        self,
        tenant_id: str,
        operation_id: str,
        model_calls: int = 0,
        input_tokens: int = 0,
        output_tokens: int = 0,
        tool_calls: int = 0,
        duration_seconds: float = 0.0,
        estimated_cost: float | None = None,
    ) -> Reservation:
        with self._lock:
            usage = self._tenant_usage(tenant_id)

            if model_calls and usage.model_calls + model_calls > self.budget.max_model_calls:
                return Reservation(False, "", "model_calls")
            if usage.input_tokens + input_tokens > self.budget.max_input_tokens:
                return Reservation(False, "", "input_tokens")
            if usage.output_tokens + output_tokens > self.budget.max_output_tokens:
                return Reservation(False, "", "output_tokens")
            if usage.tool_calls + tool_calls > self.budget.max_tool_calls:
                return Reservation(False, "", "tool_calls")
            if usage.duration_seconds + duration_seconds > self.budget.max_duration_seconds:
                return Reservation(False, "", "duration")

            cost = estimated_cost or 0.0
            if (
                self.budget.max_estimated_cost_usd is not None
                and usage.estimated_cost_usd + cost > self.budget.max_estimated_cost_usd
            ):
                return Reservation(False, "", "estimated_cost")

            usage.model_calls += model_calls
            usage.input_tokens += input_tokens
            usage.output_tokens += output_tokens
            usage.tool_calls += tool_calls
            usage.duration_seconds += duration_seconds
            usage.estimated_cost_usd += cost

            self._sequence += 1
            reservation_id = f"{operation_id}-{self._sequence}"
            reserved_usage = _Usage(
                model_calls=model_calls,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                tool_calls=tool_calls,
                duration_seconds=duration_seconds,
                estimated_cost_usd=cost,
            )
            self._reservations[reservation_id] = (tenant_id, reserved_usage)
            self._started.setdefault(reservation_id, self._monotonic())
            return Reservation(True, reservation_id)

    def settle(
        self,
        reservation_id: str,
        actual_input_tokens: int,
        actual_output_tokens: int,
        actual_cost: float | None,
    ) -> Settlement:
        with self._lock:
            tenant_id, reserved = self._reservations.pop(reservation_id)
            usage = self._tenant_usage(tenant_id)

            usage.input_tokens -= reserved.input_tokens
            usage.output_tokens -= reserved.output_tokens
            usage.estimated_cost_usd -= reserved.estimated_cost_usd

            usage.input_tokens += actual_input_tokens
            usage.output_tokens += actual_output_tokens
            if actual_cost is not None:
                usage.estimated_cost_usd += actual_cost

            elapsed = max(0.0, self._monotonic() - self._started.pop(reservation_id, self._monotonic()))
            usage.duration_seconds = max(usage.duration_seconds - reserved.duration_seconds, 0.0)
            usage.duration_seconds += elapsed

            return Settlement(
                reservation_id=reservation_id,
                actual_input_tokens=actual_input_tokens,
                actual_output_tokens=actual_output_tokens,
                actual_cost=actual_cost,
                remaining=self.remaining_locked(tenant_id),
            )

    def fail(
        self,
        reservation_id: str,
        actual_input_tokens: int = 0,
        actual_output_tokens: int = 0,
        actual_cost: float | None = None,
    ) -> Settlement | None:
        with self._lock:
            if reservation_id not in self._reservations:
                return None
            tenant_id, reserved = self._reservations.pop(reservation_id)
            usage = self._tenant_usage(tenant_id)
            usage.input_tokens -= reserved.input_tokens
            usage.output_tokens -= reserved.output_tokens
            usage.estimated_cost_usd -= reserved.estimated_cost_usd
            usage.input_tokens += actual_input_tokens
            usage.output_tokens += actual_output_tokens
            if actual_cost is not None:
                usage.estimated_cost_usd += actual_cost
            else:
                usage.unknown_model_cost = True
            elapsed = max(0.0, self._monotonic() - self._started.pop(reservation_id, self._monotonic()))
            usage.duration_seconds = max(usage.duration_seconds - reserved.duration_seconds, 0.0)
            usage.duration_seconds += elapsed
            return Settlement(
                reservation_id=reservation_id,
                actual_input_tokens=actual_input_tokens,
                actual_output_tokens=actual_output_tokens,
                actual_cost=actual_cost,
                remaining=self.remaining_locked(tenant_id),
            )

    def usage_status(self, tenant_id: str) -> dict:
        with self._lock:
            usage = self._tenant_usage(tenant_id)
            return {
                "model_calls": usage.model_calls,
                "tool_calls": usage.tool_calls,
                "input_tokens": usage.input_tokens,
                "output_tokens": usage.output_tokens,
                "unknown_model_cost": usage.unknown_model_cost,
                "exhausted": (
                    usage.model_calls >= self.budget.max_model_calls
                    or usage.tool_calls >= self.budget.max_tool_calls
                    or usage.input_tokens >= self.budget.max_input_tokens
                    or usage.output_tokens >= self.budget.max_output_tokens
                ),
            }

    def cancel(self, reservation_id: str) -> None:
        with self._lock:
            if reservation_id not in self._reservations:
                return
            tenant_id, reserved = self._reservations.pop(reservation_id)
            usage = self._tenant_usage(tenant_id)
            usage.model_calls -= reserved.model_calls
            usage.input_tokens -= reserved.input_tokens
            usage.output_tokens -= reserved.output_tokens
            usage.tool_calls -= reserved.tool_calls
            usage.duration_seconds -= reserved.duration_seconds
            usage.estimated_cost_usd -= reserved.estimated_cost_usd
            self._started.pop(reservation_id, None)

    def remaining_locked(self, tenant_id: str) -> BudgetRemaining:
        usage = self._tenant_usage(tenant_id)
        now = self._monotonic()
        active_elapsed = 0.0
        for reservation_id, (owner, _reserved) in self._reservations.items():
            if owner == tenant_id:
                active_elapsed = max(active_elapsed, now - self._started.get(reservation_id, now))
        used_duration = usage.duration_seconds + active_elapsed
        remaining_duration = max(0.0, self.budget.max_duration_seconds - used_duration)
        return BudgetRemaining(
            model_calls=max(0, self.budget.max_model_calls - usage.model_calls),
            input_tokens=max(0, self.budget.max_input_tokens - usage.input_tokens),
            output_tokens=max(0, self.budget.max_output_tokens - usage.output_tokens),
            tool_calls=max(0, self.budget.max_tool_calls - usage.tool_calls),
            duration_seconds=remaining_duration,
            estimated_cost_usd=(
                None
                if self.budget.max_estimated_cost_usd is None
                else max(0.0, self.budget.max_estimated_cost_usd - usage.estimated_cost_usd)
            ),
        )

    def remaining(self, tenant_id: str) -> BudgetRemaining:
        with self._lock:
            return self.remaining_locked(tenant_id)

    def is_expired(self, tenant_id: str) -> bool:
        with self._lock:
            remaining = self.remaining_locked(tenant_id)
            return remaining.duration_seconds <= 0.0
