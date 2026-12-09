# ADR-008 — MCP and Tool Runtime Boundary

**Status:** Proposed
**Date:** 2026-12-09

## Context

ops-brain must connect tenants to multiple tools: Splunk, Datadog, Loki,
Prometheus, Tempo, Kubernetes, change systems, ticket systems, and runbooks.
MCP is a strong transport for standardized tool discovery and invocation.

If MCP concepts are promoted prematurely into bedrock-core, the framework will
acquire tenant, credential, SRE, incident, and vendor concerns. If MCP remains
entirely in ops-brain, the runtime cannot support bounded, observable,
policy-controlled tool workflows consistently.

## Decision

MCP is an application transport integration for bedrock-core consumers.

bedrock-core may own domain-neutral primitives that tools, MCP servers, and
existing connectors all need:

- async stages and workflows
- typed tool discovery and invocation
- argument and result validation
- cancellation and deadlines
- retry, concurrency, and partial-result policies
- policy decisions for allow, deny, and approval required
- tool and policy events
- structured streaming output
- evaluation and replay primitives

MCP server implementations, MCP transport clients, tenant credentials, tenant
authorization, tool allowlists, evidence normalization, incident schemas, and
RCA workflows remain in applications such as ops-brain.

## Consequences

### Positive

- MCP servers can be added without changing bedrock-core execution code.
- Different applications can share workflow, retry, policy, and observability
  semantics.
- Tenant and credential boundaries remain in server-side application code.
- MCP vendors do not leak SDK types or vendor-specific schemas into core.
- Public APIs expand only after independent downstream evidence.

### Negative

- MCP orchestration will initially require application code.
- Tool policy and credential binding may differ between applications.
- Promotion will be slower until multiple consumers demonstrate convergence.

## Required runtime behavior

The runtime must be able to:

1. Discover and validate tools.
2. Execute read-only and side-effecting tools behind policy checks.
3. Propagate correlation IDs, deadlines, cancellation, and trace context.
4. Retry only retryable failures.
5. Bound concurrency and fan-out.
6. Preserve partial results and typed failures.
7. Emit lifecycle events for tool and policy decisions.
8. Stream progress and final structured output.
9. Export operational attributes without credentials or raw evidence.

## Prohibited runtime behavior

bedrock-core must not:

- derive tenant identity
- store tenant credentials
- model incident, deployment, log, trace, or ticket domain types
- execute MCP/vendor calls itself
- expose vendor-native arbitrary query languages
- implement MCP protocol transport as an assumed public API
- perform remediation or approval independently of application policy

## Promotion Gate

No public tool or MCP symbol should be promoted based on design alone.
A promotion requires:

- at least two independent applications or workflows using the same primitive
- real MCP or tool execution evidence
- tests proving provider substitution
- tenant and secret isolation tests
- an Evidence section in the pull request
- an ADR-007 public API review

## Target data flow

```text
ops-brain tenant authorization
  -> bedrock-core tool policy check
  -> application MCP tool adapter
  -> MCP server
  -> normalized evidence
  -> bedrock-core workflow
  -> ops-brain RCA and IncidentReport
```

This preserves the framework/application separation while allowing tenants to
configure multiple tools without coupling bedrock-core to SRE or SaaS domains.
