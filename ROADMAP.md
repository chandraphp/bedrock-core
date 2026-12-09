# Roadmap

This roadmap is evidence-gated. A phase doesn't start until the previous
phase has been externally validated. Scope is set by user study findings,
not internal assumptions.

See [ADR-005](docs/adr/ADR-005-framework-application-separation.md) for
the framework / application separation decision.

The next implementation plan is [P0 Runtime Hardening](docs/p0-runtime-hardening-plan.md).

---

## Two repositories, one ecosystem

```
bedrock-core          ← you are here
    domain-agnostic AI runtime

nb-ops-brain          ← coming next
    SRE application built on bedrock-core
    Splunk · Dynatrace · Jira · Teams · Slack · Kubernetes · RCA
```

---

## bedrock-core roadmap

### ✅ P0 — Runtime hardening (implementation complete)

- One Stage execution implementation with correlation and event emission
- Internal ordered Workflow
- Opt-in retry policy with bounded attempts and backoff
- Cooperative cancellation and shared deadlines
- Typed retry, cancellation, and deadline failures
- Dependency-free observability export attributes
- 41-test local suite and repeatable benchmark fixture

Public promotion remains gated by ADR-007 and independent downstream evidence.

### P1 — Async workflows and policy-controlled tools

- Async stage and workflow execution alongside synchronous compatibility
- Typed tool discovery, argument validation, invocation, and structured results
- Policy decisions: allow, deny, and approval required
- Per-tool retry, concurrency limits, circuit breakers, and partial results
- Correlation, deadlines, cancellation, tenant context, and trace propagation
- Tool and policy events exported through the EventBus
- Read-only and side-effecting tool classifications

MCP is an application transport integration, not a bedrock-core public API.
It becomes a runtime primitive only if multiple independent applications prove
common transport semantics.

### ✅ Sprint 0 — Foundation (complete)

- Public API: `App → agent() → ask()`
- Internal `Runtime → Capability → Adapter` architecture
- Providers: Mock, Anthropic, OpenAI, Ollama (local/on-prem)
- Architecture fitness tests + CI on Python 3.10–3.12
- Evidence Log, Feedback Tracker, User Study instrument

### 🔄 Study 1 — External validation (in progress)

Exit criteria before Sprint 1 starts:
- ≥ 3 independent engineers complete the Quick Start
- ≥ 2 complete without assistance
- Average TTFS < 10 minutes
- No critical install failures
- Public API unchanged, or changes backed by documented evidence

### ⏳ Sprint 1 — From "Hello World" to "Useful"

_Scope set by Study 1 findings. Current candidates:_

- Structured logging (request ID, duration, provider, tokens, cost)
- Unified exception hierarchy — no provider-specific exceptions leak
- Configuration loading (`BEDROCK_PROVIDER`, `BEDROCK_MODEL` env vars)
- Plugin interface — after ≥ 1 real plugin is built and tested
- Study 2: provider-swap UX validation (mock → real provider)

### ⏳ Sprint 2 — Plugin system

- Plugin interface freeze (after ≥ 3 plugin types validated)
- Logging plugin
- Reference enterprise plugin

### ⏳ Sprint 3 — RAG framework

- Vector store adapter interface
- Retrieval capability
- Chunking and embedding pipeline
- Citation support on ExecutionResult

### ⏳ Sprint 4 — Agent orchestration

- Bounded multi-stage workflows
- Tool-use capability with policy and approval hooks
- Structured tool arguments and outputs
- Streaming execution progress
- Memory interface only after independent consumer evidence

### ⏳ Sprint 5 — Evaluation & observability

- Built-in evaluation and replay harness
- Benchmark runner
- Structured trace export (OpenTelemetry)
- Tool latency, retries, policy decisions, cost, and failure metrics
- Hallucination, missing-evidence, and tenant-isolation regression fixtures

### ⏳ Sprint 6 — Stable v1.0

- Final package name (pending PyPI/GitHub/domain/trademark)
- Public PyPI release
- LTS policy

---

## ops-brain roadmap (separate repo)

| Phase | Focus |
|---|---|
| 1 | Live Splunk pilot, bounded search, citations, local validation |
| 2 | Datadog and Loki/Prometheus/Tempo connectors |
| 3 | Tenant-scoped MCP tool registry and credential broker |
| 4 | MCP-driven metrics, logs, traces, deployments, and ticket evidence |
| 5 | Cited RCA workflow with anomaly correlation and explicit unknowns |
| 6 | Approval-gated suggestions and later reversible remediation |

ops-brain depends on bedrock-core as a library. It owns tenant identity,
MCP transport, vendor connectors, evidence normalization, incident schemas,
and SRE-specific workflows. It will not patch or fork the framework.

---

## What we will not build in bedrock-core

- Domain-specific logic (SRE, finance, legal, etc.)
- A UI / Studio (third-party apps or nb-ops-brain can build this)
- Features without a documented observation justifying them
