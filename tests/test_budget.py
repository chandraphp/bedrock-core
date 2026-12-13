from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest


def test_budget_reserves_actual_and_settles_without_overspend():
    from bedrock_core import BudgetLedger, ExecutionBudget

    ledger = BudgetLedger(ExecutionBudget(max_model_calls=2, max_input_tokens=100, max_output_tokens=50))
    reserved = ledger.reserve("tenant-a", "investigation-1", model_calls=1, input_tokens=40, output_tokens=20, estimated_cost=0.08)

    assert reserved.reserved is True
    settlement = ledger.settle(reserved.reservation_id, actual_input_tokens=35, actual_output_tokens=18, actual_cost=0.07)

    assert settlement.remaining.input_tokens == 65
    assert settlement.remaining.output_tokens == 32
    assert settlement.actual_cost == 0.07


def test_budget_rejects_model_call_limit():
    from bedrock_core import BudgetLedger, ExecutionBudget

    ledger = BudgetLedger(ExecutionBudget(max_model_calls=1))
    first = ledger.reserve("tenant-a", "one", model_calls=1)
    second = ledger.reserve("tenant-a", "two", model_calls=1)

    assert first.reserved is True
    assert second.reserved is False
    assert second.exhaustion_reason == "model_calls"


def test_concurrent_reservations_never_overspend():
    from bedrock_core import BudgetLedger, ExecutionBudget

    ledger = BudgetLedger(ExecutionBudget(max_input_tokens=100))

    def reserve(index):
        return ledger.reserve("tenant-a", f"execution-{index}", input_tokens=30)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(reserve, range(8)))

    accepted = [result for result in results if result.reserved]
    assert len(accepted) == 3
    assert ledger.remaining("tenant-a").input_tokens == 10


def test_cancel_or_failed_reservation_releases_unused_usage():
    from bedrock_core import BudgetLedger, ExecutionBudget

    ledger = BudgetLedger(ExecutionBudget(max_output_tokens=100))
    result = ledger.reserve("tenant-a", "cancelled", output_tokens=60)

    ledger.cancel(result.reservation_id)

    assert ledger.remaining("tenant-a").output_tokens == 100


def test_duration_expires_using_monotonic_time(monkeypatch):
    from bedrock_core import BudgetLedger, ExecutionBudget

    clock = [10.0]
    ledger = BudgetLedger(ExecutionBudget(max_duration_seconds=5), monotonic=lambda: clock[0], index=0)
    reservation = ledger.reserve("tenant-a", "timed", duration_seconds=1)

    clock[0] = 16.0

    assert reservation.reserved is True
    assert ledger.remaining("tenant-a").duration_seconds == 0
    assert ledger.is_expired("tenant-a") is True


def test_missing_pricing_remains_unknown_not_zero():
    from bedrock_core import PricingRegistry

    pricing = PricingRegistry()

    assert pricing.estimate("unlisted-model", input_tokens=100, output_tokens=20) is None


def test_runtime_blocks_model_call_before_adapter_execution():
    from bedrock_core import BudgetExhaustedError, ChatCapability, Runtime

    class RecordingAdapter:
        name = "recording"

        def complete(self, prompt, **kwargs):
            raise AssertionError("adapter must not execute")

        def estimate_cost(self, usage):
            return {"usd": 0.0}

    adapter = RecordingAdapter()
    runtime = Runtime([ChatCapability(adapter)])

    class Budget:
        remaining_model_calls = 0

    with pytest.raises(BudgetExhaustedError, match="model_calls_exhausted"):
        runtime.execute("chat", prompt="test", execution_budget=Budget())


def test_cross_tenant_reservations_are_independent():
    from bedrock_core import BudgetLedger, ExecutionBudget

    ledger = BudgetLedger(ExecutionBudget(max_model_calls=1))

    assert ledger.reserve("tenant-a", "a", model_calls=1).reserved is True
    assert ledger.reserve("tenant-b", "b", model_calls=1).reserved is True
    assert ledger.reserve("tenant-a", "a2", model_calls=1).reserved is False
