# Bedrock Core — Runtime Trust & Correctness Plan

**Repository:** https://github.com/chandraphp/bedrock-core  
**Assessment date:** 17 December 2026  
**Baseline:** `main` at `ee9368ddead792628ea9090a56aa067d63d35a62`  
**Proposed release target:** `v0.3.1` (planning label only; do not tag until exit criteria pass)  
**Status:** Audit and plan prepared; implementation not started by this plan.

## 1. Executive decision

Keep Bedrock Core and stabilize it. Do not rewrite it, expand the provider matrix, or add broad agent-framework features in the next iteration.

Position it as a small, dependable Python execution and observability foundation for AI-powered applications. Its near-term value should be provider integration, trustworthy usage/cost semantics, safe execution traces, bounded lifecycle events, and predictable failure behavior.

The architecture is promising, but production readiness is not established. A passing CI run is useful evidence of repository health; it is not proof of real-provider reliability, safe data handling, cancellation guarantees, or independent adoption.

## 2. Connectivity and repository verification

During the audit, the GitHub integration successfully read:
- Repository metadata and default branch.
- `main` ref and current commit.
- Source files, README, `pyproject.toml`, ADRs, and evidence log.
- Open issues, open pull requests, recent commits, workflow definitions, and recent workflow runs.

At audit time, repository metadata reported `push: true`, but an attempted branch creation returned HTTP 403: `Resource not accessible by integration`. Read connectivity was verified; write capability was not yet verified. After the audit, branch creation was successfully retried following the user's reconnection, creating `docs/runtime-trust-plan-2026-12`. This plan is being committed to that branch for review; no changes are being made directly to `main`.

### CI status observed

At the time of inspection:
- Latest `main` CI run for `ee9368d...`: completed successfully.
- Latest `main` CodeQL run for `ee9368d...`: completed successfully.
- PR #45 (`docs/event-bus-guide`) is open as a draft against `main`.
- PR #45 CI and CodeQL runs showed `action_required`. This is not evidence of a test failure; it may require repository/fork approval or another GitHub Actions permission.
- `.github/workflows/adr005-gate.yml` returned 404 on the default branch.

Workflow run links:
- CI: https://github.com/chandraphp/bedrock-core/actions/runs/50055913921
- CodeQL: https://github.com/chandraphp/bedrock-core/actions/runs/50055913940
- PR #45: https://github.com/chandraphp/bedrock-core/pull/45

## 3. Verified findings and interpretation

### F-01 — Base adapter reports zero cost when estimation is unsupported
**Priority:** P0  
**Evidence:** `src/bedrock_core/adapter.py` base `estimate_cost()` returns `{"usd": 0.0, ... "not implemented..."}`. `BedrockProvider` does not override this method.  
**Risk:** A billable provider can appear free. Unknown cost is semantically different from zero cost.  
**Plan:** Change unsupported cost to `usd: None`; preserve explicit zero only for mock/local providers where no billable API call occurs. Make cost status explicit (`estimated`, `actual`, or `unknown`) if this can be done without an unnecessary public API break. Do not label estimates as actual billed cost.

### F-02 — Default chat trace includes raw prompt text
**Priority:** P0  
**Evidence:** `src/bedrock_core/capability.py` creates a `chat.request` trace item containing `prompt`. README quick-start output also demonstrates prompt inclusion.  
**Risk:** Prompts may contain credentials, customer data, internal business information, or proprietary content.  
**Plan:** Default to metadata-only trace events. Make prompt capture an explicit opt-in with clear warnings and tests. Review exception messages and provider metadata for accidental sensitive-data leakage. Document that applications remain responsible for their own retention and access controls.

### F-03 — EventBus is not yet integrated into the real chat lifecycle
**Priority:** P0/P1  
**Evidence:** Chat execution builds a local trace in `ChatCapability.run()`; it does not publish the full provider request/response lifecycle through EventBus.  
**Risk:** Event subscribers cannot reliably observe the actual core execution path, despite the runtime's observability positioning.  
**Plan:** Define lifecycle semantics first (start, provider call, success/failure, usage/cost, elapsed time, correlation ID). Publish events at the real execution boundary. Avoid placing prompt bodies or secrets in event payloads.

### F-04 — EventBus history and default bus lifecycle need bounded ownership
**Priority:** P1  
**Evidence:** `src/bedrock_core/events.py` contains an in-memory default EventBus and event history.  
**Risk:** Long-lived processes can retain unbounded event history; a process-global default can blur application/test isolation.  
**Plan:** Add configurable bounded history (including a safe disabled/zero-retention mode); clarify whether the default bus is process-wide or app-scoped; prefer explicit injection where isolation matters. Subscriber exceptions should remain isolated but be surfaced through a documented diagnostic mechanism.

**Coordination note:** PR #45 currently proposes EventBus documentation and a runnable example. Review and merge that documentation work independently if it meets project standards; it does not resolve the runtime integration or retention findings above.

### F-05 — Stage deadlines do not guarantee interruption of blocked synchronous calls
**Priority:** P0/P1  
**Evidence:** `src/bedrock_core/stage.py` checks deadlines around stage execution, but a synchronous provider call can block until its own transport timeout returns. Retry sleep must also be constrained by remaining budget.  
**Risk:** A nominal workflow deadline may be exceeded.  
**Plan:** Define deadline semantics precisely. Enforce transport-level timeouts in each provider adapter and clamp retry delays to remaining budget. Do not claim hard cancellation of arbitrary synchronous work unless the execution model truly supports it. Add deterministic tests using blocking/fake providers.

### F-06 — ADR-005 downstream compatibility gate is absent from default branch
**Priority:** P1  
**Evidence:** ADR-005 documents a PR gate that builds a wheel, installs it into a clean downstream application environment, and runs the downstream test suite. `.github/workflows/adr005-gate.yml` was not found on `main` (404).  
**Risk:** A documented merge guarantee may not be enforced.  
**Plan:** Either implement the gate and prove it runs on pull requests, or amend ADR-005 to state the actual validation process. Do not claim the gate exists until a successful run is visible.

### F-07 — Python support policy is inconsistent
**Priority:** P1  
**Evidence:** `pyproject.toml` declares `>=3.10`; README says Python 3.11+; CI matrix observed in repository configuration covers 3.11–3.13.  
**Risk:** Users may install on a version not covered by CI.  
**Plan:** Choose one minimum supported version. If 3.10 remains supported, add it to CI. Otherwise raise `requires-python` and update README/docs consistently.

### F-08 — Provider cost semantics are inconsistent
**Priority:** P0  
**Evidence:** Mock and Ollama explicitly report zero cost; Azure OpenAI reports unknown pricing; Bedrock inherits the base zero-cost estimate. Anthropic/OpenAI have model-price estimates.  
**Risk:** Consumers cannot safely compare provider costs.  
**Plan:** Define a consistent contract and tests across all providers: known estimate, unknown, or actual billed amount. Keep model/deployment pricing configurable and document pricing source/update date.

### F-09 — Provider abstraction and interchangeability need contract tests
**Priority:** P1  
**Evidence:** Provider adapters share a basic `complete()` interface, but that alone does not establish equivalent behavior for timeout, errors, usage fields, model/deployment identifiers, structured output, and optional SDK versions.  
**Plan:** Add a provider contract test suite using offline fakes/mocks. Run it for each supported adapter. Keep provider-specific capabilities explicit rather than silently pretending every provider supports every option.

### F-10 — Workflow failure semantics need an application-backed decision
**Priority:** P2  
**Evidence:** Current internal Workflow stops on the first failed stage.  
**Risk:** Independent evidence collection can lose useful successful results when one source fails.  
**Plan:** Do not immediately expand public API. Prototype partial-result behavior in a downstream application, define required/optional stage semantics, then promote only if a real consumer validates it.

## 4. Prioritized implementation plan

### Sprint 1 — Trustworthy outputs (P0, target days 1–7)
1. Change unsupported/base cost estimate from zero to unknown.
2. Ensure Bedrock cost is unknown unless a verified model-price configuration exists.
3. Keep mock and local Ollama explicit zero-cost cases.
4. Ensure Azure deployment pricing remains unknown unless configured.
5. Remove raw prompt content from default traces.
6. Add regression tests for all provider cost states and prompt redaction.
7. Update README examples and cost/trace documentation.

**Exit criteria**
- No unsupported billable provider returns `usd: 0.0`.
- Mock/local no-billable-call cases can explicitly return zero.
- Default trace does not contain prompt text.
- Tests cover known, unknown, and zero-cost paths.
- Public API changes, if any, have a documented compatibility decision.

### Sprint 2 — Execution lifecycle and bounded events (P0/P1, target days 8–14)
1. Specify lifecycle event names and required fields.
2. Add correlation/execution IDs.
3. Publish lifecycle events around actual provider calls, including failures.
4. Add bounded/disabled event history configuration.
5. Clarify EventBus ownership and injection.
6. Make subscriber failures diagnosable without crashing unrelated execution.
7. Add tests for no prompt leakage through events.

**Exit criteria**
- One real `agent.ask()` call emits a complete, ordered lifecycle.
- Provider failures emit a failure event and preserve safe diagnostic context.
- Event history cannot grow without bound under configured limits.
- Independent apps/tests can isolate their event buses.
- No prompt or secret appears in default events.

### Sprint 3 — Deadline and provider contracts (P1, target days 15–21)
1. Define deadline versus transport-timeout semantics.
2. Apply provider-level request timeouts consistently.
3. Bound retry sleeps by remaining deadline budget.
4. Add fake blocking-provider and retry-budget tests.
5. Add provider contract tests for response, usage, error and timeout behavior.
6. Resolve Python minimum-version policy and CI matrix.

**Exit criteria**
- Timeout behavior is deterministic and documented.
- Retries cannot intentionally sleep beyond remaining deadline budget.
- Provider contract suite runs offline for every supported adapter.
- Declared Python support matches CI coverage.

### Sprint 4 — Downstream validation and release decision (P1, target days 22–30)
1. Restore ADR-005 downstream wheel compatibility workflow or revise the ADR.
2. Build a wheel from the candidate commit.
3. Install it into a clean environment in the downstream Ops Brain repository.
4. Run downstream tests without private imports, source patches, forks, or monkey-patches.
5. Complete the planned independent onboarding study.
6. Obtain at least two independent application consumers before expanding public APIs.
7. Publish a release-readiness report.

**Exit criteria**
- ADR-005 accurately describes enforced practice.
- Clean wheel installation and downstream test suite pass.
- Independent user-study results are recorded with methodology and limitations.
- Release notes clearly distinguish implemented behavior from planned behavior.

## 5. Release gates and measurable targets

| Measure | Proposed release gate |
|---|---|
| Unsupported billable provider cost reported as zero | 0 occurrences |
| Default traces containing raw prompts | 0 occurrences |
| Unbounded event history | Removed or explicitly disabled |
| Provider lifecycle coverage | Success and failure paths tested |
| Deadline/retry regression tests | Passing |
| Provider contract tests | Passing offline for supported providers |
| Python support declaration | Matches CI matrix |
| Downstream compatibility | Clean wheel + downstream suite pass |
| Secret/privacy regression tests | Passing |
| Independent onboarding | At least 3 participants, results documented |
| Independent application consumers | At least 2 before broad API expansion |

These are proposed targets, not current achievements or measured results.

## 6. Explicitly deferred

Do not prioritize the following until the above gates are met:
- Google Gemini adapter.
- More provider integrations for feature-count reasons.
- Multi-agent orchestration.
- Built-in long-term memory.
- Vector database integrations.
- Domain-specific SRE connectors or incident logic in Bedrock Core.
- OpenTelemetry exporter implementation (design may proceed after event lifecycle semantics are stable).
- Public partial-result workflow API without a validated downstream use case.

## 7. Architecture decisions to preserve

1. **Runtime → Capability → Adapter:** maintain separation of execution, capability and external-system integration.
2. **Framework/application boundary:** keep Splunk, Jira, Dynatrace, incident schemas, ChatOps and SRE domain logic in Ops Brain or another application.
3. **Evidence-driven public API promotion:** require a real consumer and compatibility evidence before promoting abstractions.
4. **Mock-first development:** all provider adapters should be testable offline without API keys or network access.
5. **No-evidence-no-claim:** documentation and release claims must match implemented and tested behavior.

## 8. Ownership and execution discipline

- Keep this plan as a living checklist; update status only when code and tests prove completion.
- Work on a dedicated feature branch and open a PR; do not commit directly to `main` for this stabilization work.
- Review the existing draft PR #45 before overlapping EventBus documentation changes.
- Keep each correctness change small enough to review independently.
- Run Ruff, mypy, pytest, package build/install smoke tests, and relevant downstream checks before requesting merge.
- Do not mark a sprint complete solely because CI is green; verify the specific acceptance criteria.

## 9. References

- Repository: https://github.com/chandraphp/bedrock-core
- Main baseline commit: https://github.com/chandraphp/bedrock-core/commit/ee9368ddead792628ea9090a56aa067d63d35a62
- CI workflow: https://github.com/chandraphp/bedrock-core/blob/main/.github/workflows/ci.yml
- Latest main CI run: https://github.com/chandraphp/bedrock-core/actions/runs/50055913921
- Latest main CodeQL run: https://github.com/chandraphp/bedrock-core/actions/runs/50055913940
- EventBus documentation PR: https://github.com/chandraphp/bedrock-core/pull/45
- ADR-005: https://github.com/chandraphp/bedrock-core/blob/main/docs/adr/ADR-005-framework-application-separation.md
- ADR-007: https://github.com/chandraphp/bedrock-core/blob/main/docs/adr/ADR-007-public-apis-are-promoted-not-invented.md
- Evidence log: https://github.com/chandraphp/bedrock-core/blob/main/docs/decisions/evidence-log.md

---

**Audit limitation:** This assessment is based on repository source/configuration and GitHub metadata. The audit did not execute the test suite, benchmark providers, perform a security penetration test, or validate production workloads. Treat all such claims as unverified until independently tested.
