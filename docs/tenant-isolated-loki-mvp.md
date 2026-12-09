# Tenant-Isolated Loki MVP Plan

## Ownership

The SRE product and its integrations belong in
[ops-brain](https://github.com/chandraphp/ops-brain). This repository remains
the domain-agnostic `bedrock-core` library. SRE-specific code should not be
added here; propose a core change only when ops-brain demonstrates a reusable
framework gap, and record it in ops-brain's framework-gap log first.

## MVP Outcome

An authenticated operator can connect one service to Loki, see a meaningful
log-volume anomaly, investigate it with tenant-authorized runbooks, and receive
a cited explanation. The MVP does not execute remediation.

Keep the first release as a modular application with an API, background worker,
and managed database. Avoid splitting services until scale or isolation needs
justify it. Use bedrock-core for generic agent/provider abstractions; keep the
SRE workflow, Loki connector, detector, and product API in ops-brain.

## Phases

### 0. Product and threat decisions

- Pick a pilot user, one service, one Loki deployment, one alert class, and one
  notification path.
- Decide whether the pilot queries a customer-hosted Loki or receives data from
  a customer-side outbound collector. Do not require publicly exposed customer
  Loki endpoints.
- Record data classification, residency, retention, support access, and whether
  raw logs may be sent to the selected model provider.
- Draw the data-flow and trust-boundary diagrams; review SSRF, credential
  leakage, cross-tenant access, and prompt-injection threats.

**Exit:** agreed data-flow, threat model, pilot scope, and measurable detection
quality targets.

### 1. Tenant and identity foundation

- Add organizations, users, roles, and tenant-scoped integration configuration.
- Authenticate users through OIDC; derive tenant identity from the authenticated
  principal, never from an unchecked request field.
- Scope every database query, job, cache key, retrieval filter, and audit event
  to a tenant. Encrypt integration credentials with a managed key service.
- Add audit events for integration changes, investigations, exports, and access
  to sensitive data.

**Exit:** automated cross-tenant denial tests cover API reads/writes, background
jobs, cached results, and retrieval; secrets are redacted from logs and errors.

### 2. Loki onboarding and normalized telemetry

- Implement the Loki connector in ops-brain with timeouts, bounded queries,
  pagination/limits, retry policy, rate limiting, health checks, and safe error
  handling.
- Use tenant-owned credentials and restrict outbound destinations to approved
  Loki hosts. For private networks, prefer an outbound customer-side collector
  or relay with tenant-scoped credentials.
- Normalize only the fields needed for detection. Minimize raw-log persistence;
  define retention and deletion behavior before storing customer data.
- Make ingestion idempotent and track progress so retries do not duplicate
  anomalies or alerts.

**Exit:** a pilot tenant can connect Loki, verify access, ingest a bounded time
window, and disconnect/delete the integration and its retained data.

### 3. Detection and incident lifecycle

- Start with one interpretable detector, such as elevated error-log rate per
  service/route. Keep detection deterministic; use the LLM to explain evidence,
  not to decide whether an alert exists.
- Account for labels, missing/late data, minimum history, seasonality, baseline
  changes, deduplication, and alert recovery.
- Build replay fixtures from synthetic and approved, sanitized historical data.
  Measure precision, recall, detection delay, and alert volume against agreed
  pilot targets.
- Store anomaly state, evidence references, lifecycle changes, and operator
  feedback with tenant ownership and retention rules.

**Exit:** replay results meet the pilot targets, and an operator can inspect why
an anomaly fired and resolve or suppress it with an audit trail.

### 4. Tenant-aware RAG and AI investigation

- Index runbooks and incident records with tenant identity and source ACLs;
  enforce filters in retrieval itself, not only in the UI.
- Return citations with source IDs and relevant excerpts. Treat retrieved text
  as untrusted input and test prompt-injection cases.
- Add model timeouts, bounded context, provider allowlists, usage/cost limits,
  data-handling controls, and evaluation fixtures for answer quality.
- Require human review before external actions. Do not give the MVP credentials
  that can change customer infrastructure.

**Exit:** every factual recommendation is traceable to retrieved evidence or
clearly marked as a hypothesis; unauthorized tenant documents never appear.

### 5. Pilot operations and SaaS hardening

- Add one operator UI and one notification destination; show anomaly history,
  evidence, investigation status, and feedback.
- Add per-tenant quotas, abuse controls, backups, restore exercises, service
  objectives, dashboards, alerting, and an incident response runbook.
- Complete security review, dependency/container scanning, data deletion and
  export flows, and customer-facing limits before onboarding beyond the pilot.
- Expand integrations only when customer evidence justifies them.

**Exit:** a pilot can be onboarded, monitored, supported, and offboarded without
manual database edits or cross-tenant data exposure.

## MVP Acceptance Checklist

- [ ] One pilot tenant connects to one Loki instance without exposing Loki to the
  public internet.
- [ ] A second tenant cannot read the first tenant's config, logs, anomalies,
  runbooks, prompts, cached results, or audit records.
- [ ] A known anomaly is detected from replayable telemetry and meets the agreed
  quality targets.
- [ ] Investigation output includes citations and separates facts from
  hypotheses; no remediation runs automatically.
- [ ] Tenant deletion removes or expires all associated data and credentials
  according to the documented retention policy.
- [ ] The service has tested backup/restore, rate limits, cost limits, and an
  operational runbook.

## Decisions To Close Before Implementation

1. Hosted Loki query versus customer-side outbound collector for the pilot.
2. Supported identity provider and initial roles.
3. Whether raw log content may leave the customer network for LLM inference.
4. Initial retention, region, and deletion guarantees.
5. First alert class, notification destination, and measurable quality targets.