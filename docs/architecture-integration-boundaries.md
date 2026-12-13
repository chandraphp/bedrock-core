# Integration and Execution Boundaries

## Framework responsibilities

bedrock-core may implement domain-neutral infrastructure for:

- Model providers and model routing
- Agent and runtime execution
- Execution budgets
- Token, tool, duration, and cost accounting
- Typed tool registries
- Policy enforcement hooks
- Structured-output validation
- Connector lifecycle and health
- Canonical transport helpers
- Retry, timeout, and circuit-breaker primitives
- Execution tracing

## Application responsibilities

ops-brain owns:

- SRE and incident semantics
- Customer onboarding
- Observability capability discovery
- Adapter registry and validation
- Vendor-independent canonical operational mappings
- Investigation planning
- Evidence normalization and correlation
- Hypothesis and report policies
- Human approval workflows
- Ticket drafting and submission

## Reusable integration infrastructure

Generic HTTP transport, secret references, endpoint safety, response parsing, pagination, retry, and capability contracts may be implemented in bedrock-core when they remain protocol- and tenant-neutral.

Vendor field names, incident fields, RCA policies, observability query semantics, and ticket routing remain in ops-brain.
