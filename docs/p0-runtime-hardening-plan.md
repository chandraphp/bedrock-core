# P0 Runtime Hardening Plan

**Status:** Implementation complete — downstream evidence gate pending
**Scope:** bedrock-core only
**Target:** v0.4.0 foundations

## Goal

Make existing stage and event primitives reliable enough for real applications to
run production workflows without each application inventing its own retry,
cancellation, correlation, or observability behavior.

This phase hardens the runtime. It does not expand the public API merely for
feature coverage.

## Starting Point

The runtime already has:

- `Stage` and `StageResult` public primitives
- an internal ordered `Workflow`
- an in-process `EventBus`
- lifecycle events for workflows and stages
- latency and correlation ID metadata

Two implementation defects limit readiness:

1. `Stage` is implemented twice with incompatible context models.
2. `Workflow` has no retry, timeout, cancellation, or typed failure policy.

## P0 Slices

### Slice 1: Consolidate execution primitives — Complete

Establish one stage contract and remove duplicated behavior.

- Use `StageContext` consistently for stage execution.
- Keep `Stage.execute()` as the event-emitting execution boundary.
- Make `Workflow` delegate stage execution to `Stage.execute()`.
- Preserve the current sequential semantics and `WorkflowResult` shape.
- Do not promote `Workflow` or `WorkflowResult` to `__all__`.

Exit checks:

- Workflow and direct stage execution produce identical event ordering.
- Correlation IDs propagate across every stage.
- Duplicate stage result types no longer exist.
- Existing workflow and public API tests pass.

Implementation evidence: `Workflow` now imports `Stage`, `StageContext`, and
`StageResult` from `stage.py` and delegates execution to `Stage.execute()`.
The package root exports `Stage` and `StageResult` directly from `stage.py`.
Public API surface and `Workflow` promotion status remain unchanged.

### Slice 2: Typed failures and retry policy — Complete

Add a small internal exception hierarchy and execution policy before adding
more workflow features.

- Define stable internal classes for timeout, cancellation, and configuration
  failures.
- Preserve provider-specific errors behind the existing unified boundary.
- Add an opt-in retry policy for transient failures.
- Support bounded retry counts, backoff, and jitter hooks.
- No retry is performed unless explicitly configured.

Exit checks:

- Retryable and non-retryable failures are distinguishable.
- Retry exhaustion emits one failed stage event and a workflow failure.
- No provider SDK exception leaks from the runtime boundary.
- Backoff and timeout behavior are deterministic under tests.

Implementation evidence: `RetryPolicy` is opt-in and applied through
`Stage.execute()`; `Workflow` passes it to each stage. `RetryableError` and
`NonRetryableError` distinguish transient and permanent failures. Tests verify
success after retry, no retry for ordinary failures, retry exhaustion, and
final lifecycle events.

### Slice 3: Cancellation and deadlines — Complete

Prevent workflows from outliving their caller or an application deadline.

- Add one shared execution deadline to `StageContext`.
- Propagate cancellation through workflow and stage calls.
- Expose a cancellation check without adding async execution prematurely.
- Return typed cancellation results instead of a generic string error.

Exit checks:

- Cancellation stops before the next stage starts.
- A stage cannot replace an existing workflow deadline with a later one.
- Cancellation events use the same correlation ID as the workflow.

Implementation evidence: `StageContext` now owns cooperative cancellation,
monotonic deadlines, remaining-time checks, and typed cancellation/deadline
exceptions. `Workflow` reads `bedrock_deadline` from run context and checks
cancellation before every stage. `Stage.execute()` checks cancellation before
and after execution and reports typed failures through `StageResult`.

### Slice 4: Observability export — Complete

Turn the event bus into a stable bridge for logging and tracing.

- Keep synchronous event delivery and subscriber isolation.
- Add event payload helpers for latency, provider, tokens, cost, and failure.
- Document a minimal OpenTelemetry adapter without adding an SDK dependency.
- Ensure sensitive values are absent unless an application explicitly adds them.
- Use correlation and workflow IDs consistently across event types.

Exit checks:

- A sample subscriber can export every event without core-to-exporter coupling.
- Subscriber exceptions cannot fail execution.
- Event payload tests verify stable field names and secret-safe defaults.

Implementation evidence: `observability.export_event()` converts runtime events
to dependency-free OTel-compatible attribute maps. It emits only known
operational fields and excludes arbitrary metadata and payload text. Stage,
prompt, and retrieval subclasses also provide complete `to_dict()` payloads.

### Slice 5: Failure evidence and benchmark — Complete locally

Before any P1 public expansion, demonstrate that P0 behavior solves a real
application need.

- Add one benchmark workflow fixture covering success, retry, timeout,
  cancellation, and failure.
- Add an evidence entry describing real consumers and observed duplication.
- Record the P0 implementation against the ADR-007 promotion rules.

Local evidence: `scripts/p0_runtime_benchmark.py` runs 200 iterations across
success, retry, failure, cancellation, and expired deadline cases.
`docs/decisions/p0-runtime-hardening-results.md` records observed timings and
explicitly keeps public promotion deferred until downstream adoption evidence.

## Public API Gate

No new public symbols are promoted during P0 unless a second independent
application demonstrates an unchanged need.

Likely internal work:

- retry policy
- execution deadline
- cancellation result
- OpenTelemetry adapter example

Potential later public candidates:

- structured trace exporter
- retry policy
- typed runtime exception hierarchy

Each candidate requires an Evidence section and an ADR-007 review.

## Explicitly Deferred

- Async workflow execution
- DAG/branch/parallel orchestration
- Checkpoint persistence and resume
- Tool registry
- Policy engine
- Memory
- Multi-agent orchestration
- Domain-specific connectors or reports
- Provider SDK dependencies in the core package

## Validation Suite

Before P0 is considered complete:

- `pytest -v`
- `ruff check src tests`
- `mypy src`
- architecture public API freeze test
- inline smoke check from the README
- `git diff --check`

## Completion Criteria

P0 is complete only when:

1. A real downstream application uses the hardened primitives.
2. Existing and new tests demonstrate cancellation and retry behavior.
3. Event export can be implemented without modifying runtime execution code.
4. No public API expansion occurred without independent evidence.
5. The evidence log records measured results, not implementation intent.
