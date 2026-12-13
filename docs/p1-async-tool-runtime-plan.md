# P1 Async and Tool Runtime Plan

**Status:** Proposed; implementation starts only after ops-brain pilot evidence
**Scope:** bedrock-core domain-neutral runtime primitives
**Public API:** Frozen until ADR-007 approval

## Goal

Support bounded, observable, policy-controlled tool execution across async
workflows without moving tenant, MCP, vendor, incident, or SRE behavior into
bedrock-core.

## Starting Evidence

P0 provides:

- Stage and StageResult execution primitives
- Internal sequential Workflow
- Retry policy
- Cancellation and deadlines
- EventBus and observability export

## P0: Verify Existing Runtime Guarantees

Before adding P1 abstractions, reproduce and address these code-review findings:

- `Stage.execute()` checks deadlines cooperatively around synchronous work;
	a blocked call or retry sleep is not interrupted by the deadline.
- `Workflow.run()` stops at the first failed stage, so an unavailable optional
	source cannot currently yield partial results from subsequent stages.
- Generated stage and workflow failure events and `export_event()` now omit raw
	exception messages. Result errors, caller-created events, arbitrary metadata,
	and event history still require a privacy and retention review.
- `StageResult.error` and `WorkflowResult.error` are strings, so callers cannot
	reliably distinguish timeout, cancellation, and provider failures by type.
- The global default `EventBus` records an unbounded in-process history by
	default; define bounded storage, isolation, and subscriber failure visibility.

Add regression tests before changing behavior. Treat local results as evidence,
not as proof of multi-tenant isolation or production readiness. Preserve public
compatibility and record decisions under ADR-007.

P1 begins only after the ops-brain mock MCP pilot demonstrates concrete I/O,
fan-out, partial-failure, or policy needs.

## Slice 1: Async Stage Execution

Add an async execution path that preserves synchronous compatibility.

Requirements:

- Async stage run contract
- Shared StageContext
- Deadline propagation
- Cancellation propagation
- Event emission for start/completion/failure
- Same result semantics as sync Stage execution

Exit check:

- The mock MCP pilot can execute stages concurrently.
- Sync Stage callers remain backward compatible.

## Slice 2: Typed Tool Contract

Add a domain-neutral internal tool protocol:

- Tool name and description
- Typed argument schema
- Typed result schema
- Invoke operation
- Cancellation and deadline support
- Timeout and retry metadata

An MCP implementation may adapt to this contract in ops-brain. The MCP protocol
and tenant context remain application-owned.

Exit check:

- Logs, metrics, traces, deployments, and tickets use the same invocation shape.
- Provider-specific result types remain behind application adapters.

## Slice 3: Fan-Out and Partial Results

Support bounded concurrent execution of multiple tools.

Requirements:

- Concurrency limit
- Per-tool deadline
- Partial-result collection
- Typed per-tool failure
- Cancellation propagation
- Deterministic result ordering

Exit check:

- One slow or failed tool does not block or discard successful evidence.
- Replay produces the same evidence ordering.

## Slice 4: Policy and Approval Decision

Add an internal policy contract:

- allow
- deny
- approval_required

Policy input must contain:

- Tool name
- Operation type
- Argument metadata
- Caller context
- Correlation ID
- Deadline
- Side-effect classification

No tenant identity, MCP server, incident, or credential data should be defined
inside the core policy primitive.

Exit check:

- Read-only tools execute normally.
- Side-effecting tools cannot execute without application approval.
- Policy decisions emit observable lifecycle events.

## Slice 5: Streaming Structured Output

Add an internal streaming contract for model and workflow progress.

Requirements:

- Typed progress events
- Structured partial output
- Structured final output validation
- Cancellation-safe stream closure

Exit check:

- An investigation can stream stages while preserving a final reproducible result.

## Slice 6: Evaluation and Replay

Add deterministic replay support for tool evidence.

Requirements:

- Recorded tool inputs and outputs
- Scenario-based replay
- Missing-evidence assertions
- Unknown/citation assertions
- Provider substitution fixtures

Exit check:

- A repeat run produces the same evidence IDs and conclusions.

## Public API Gate

Do not promote any P1 symbol until:

- Ops-brain demonstrates real MCP/tool need.
- At least one other independent application uses the primitive.
- Public API, signature, and behavior are stable.
- Tenant and secret isolation tests pass.
- An ADR-007 Evidence section is accepted.

## Explicitly Deferred

- MCP protocol implementation
- Tenant identity and credentials
- Incident and evidence schemas
- Vendor MCP servers
- Autonomous remediation
- Multi-agent orchestration
