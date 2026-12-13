from __future__ import annotations



def test_execution_context_reserves_model_call_before_execution():
    from bedrock_core import ExecutionBudget, ExecutionContext

    context = ExecutionContext(
        tenant_id="tenant-a",
        operation_id="investigation-1",
        budget=ExecutionBudget(max_model_calls=1),
    )

    assert context.reserve_model_call(estimated_cost=0.08).reserved is True
    assert context.reserve_model_call(estimated_cost=0.08).reserved is False


def test_execution_context_reserves_tool_and_adapter_calls():
    from bedrock_core import ExecutionBudget, ExecutionContext

    context = ExecutionContext(
        tenant_id="tenant-a",
        operation_id="investigation-1",
        budget=ExecutionBudget(max_tool_calls=2),
    )

    assert context.reserve_tool_call().reserved is True
    assert context.reserve_adapter_call(response_bytes=100, log_records=10).reserved is True


def test_execution_context_settles_actual_usage_and_unknown_cost():
    from bedrock_core import ExecutionBudget, ExecutionContext

    context = ExecutionContext(
        tenant_id="tenant-a",
        operation_id="investigation-1",
        budget=ExecutionBudget(max_input_tokens=100, max_output_tokens=100),
    )
    reservation = context.reserve_model_call(input_tokens=50, output_tokens=50, estimated_cost=None)

    result = context.settle(reservation.reservation_id, 40, 30, actual_cost=None)

    assert result.actual_cost is None
    assert context.summary["unknown_model_cost"] is True


def test_execution_context_cancel_releases_reservation():
    from bedrock_core import ExecutionBudget, ExecutionContext

    context = ExecutionContext("tenant-a", "investigation-1", ExecutionBudget(max_model_calls=1))
    reservation = context.reserve_model_call()

    context.cancel(reservation.reservation_id)

    assert context.reserve_model_call().reserved is True


def test_execution_context_cross_tenant_isolation():
    from bedrock_core import ExecutionBudget, ExecutionContext

    a = ExecutionContext("tenant-a", "a", ExecutionBudget(max_model_calls=1))
    b = ExecutionContext("tenant-b", "b", ExecutionBudget(max_model_calls=1))

    assert a.reserve_model_call().reserved is True
    assert b.reserve_model_call().reserved is True
    assert a.reserve_model_call().reserved is False
