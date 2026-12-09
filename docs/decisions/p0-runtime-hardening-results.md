# P0 Runtime Hardening Results

**Date:** 2026-12-09
**Scope:** bedrock-core local implementation
**Status:** Implementation complete; downstream adoption evidence pending

## Benchmark

The repeatable fixture is `scripts/p0_runtime_benchmark.py`.
It executes 200 workflows for success, retry, failure, cancellation, and expired
deadline cases.

Observed median timings on the development workstation:

| Case | Median |
|---|---:|
| Success | 0.0068 ms |
| Retry | 0.0068 ms |
| Failure | 0.0074 ms |
| Cancellation | 0.0075 ms |
| Expired deadline | 0.0044 ms |

These timings are local smoke measurements, not cross-platform latency promises.
They verify that the workflow remains bounded and produces lifecycle events.

## Behavioral Evidence

The full test suite currently has 41 tests covering:

- one public stage execution implementation
- workflow and stage correlation IDs
- opt-in bounded retries
- permanent versus retryable failures
- cooperative cancellation
- shared monotonic deadlines
- lifecycle events for success and failure
- subscriber exception isolation
- dependency-free observability attribute export
- secret and payload exclusion from export attributes

No public API symbol was added or renamed by P0.

## Promotion Decision

Keep `Workflow`, `WorkflowResult`, retry policy, cancellation, and deadline
handling internal until a real downstream application demonstrates that shared
semantics are stable across at least two independent consumers.

The P0 implementation satisfies the current local mechanics gate, but not the
cross-application evidence gate required by ADR-007.

## Remaining Exit Criterion

A real downstream application must use the hardened primitives and report:

- retry and cancellation behavior worked end to end
- the application needed no framework patch or workaround
- event export worked without modifying runtime execution code
- exported data remained free of prompts and secrets

Until that evidence exists, P0 remains a runtime hardening implementation with
no public API promotion.
