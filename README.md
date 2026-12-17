# Bedrock Core

> ### ⚠️ Project Naming Notice
>
> **"Bedrock Core" is currently a working title.**
> The architecture, APIs, documentation, and roadmap are considered stable
> for early development, but the project name may change before the first
> stable (v1.0.0) release.
>
> If you fork or integrate this project, please avoid hard-coding the
> repository name into production systems.
>
> A permanent name will be announced before the first stable release.

[![CI](https://github.com/chandraphp/bedrock-core/actions/workflows/ci.yml/badge.svg)](https://github.com/chandraphp/bedrock-core/actions/workflows/ci.yml)
[![Coverage report in CI](https://img.shields.io/badge/coverage-CI%20report-blue)](https://github.com/chandraphp/bedrock-core/actions/workflows/ci.yml)
[![CodeQL](https://github.com/chandraphp/bedrock-core/actions/workflows/codeql.yml/badge.svg)](https://github.com/chandraphp/bedrock-core/actions/workflows/codeql.yml)
[![Python](https://img.shields.io/badge/python-3.11+-blue)](https://pypi.org/project/bedrock-core/)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![Checked with mypy](https://img.shields.io/badge/mypy-checked-blue)](https://mypy-lang.org/)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000)](https://github.com/astral-sh/ruff)
[![Dependabot](https://img.shields.io/badge/dependabot-enabled-success)](https://github.com/chandraphp/bedrock-core/security/dependabot)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen)](CONTRIBUTING.md)
[![Status](https://img.shields.io/badge/status-alpha-orange)](CHANGELOG.md)

A production-minded Python runtime for AI agents. Operability — metrics,
traces, cost — is built in by default, not bolted on as a plugin.

---

## Documentation

- [Design Principles](docs/DESIGN_PRINCIPLES.md) — read before any code
- [Why bedrock-core?](docs/why-bedrock-core.md) — vs LangChain, LlamaIndex, CrewAI
- [Public API](docs/public-api.md) — stable symbols and compatibility promise
- [Event Bus](docs/event-bus.md) — subscribing to events, publishing events, and logging stage activity
- [ADR index](docs/adr/) — architectural decision records
- [MCP Runtime Boundary](docs/adr/ADR-008-mcp-and-tool-runtime-boundary.md) — tools and MCP stay outside domain logic
- [Evidence Log](docs/decisions/evidence-log.md) — promotion ratio and candidates
- [SRE SaaS MVP Plan](docs/tenant-isolated-loki-mvp.md) — product work owned by ops-brain

---

## Runnable examples

After installing the package, run these scripts from the repository root.

| Example | Command | Setup |
| --- | --- | --- |
| [Mock quickstart](examples/quickstart.py) | python examples/quickstart.py | Offline, no key |
| [Event subscription](examples/events.py) | python examples/events.py | Offline, publishes a sample workflow event |
| [Local Ollama](examples/ollama.py) | python examples/ollama.py | Start Ollama and run `ollama pull llama3.2` |
| [Anthropic](examples/ask_anthropic.py) | python examples/ask_anthropic.py | Install with `pip install -e ".[anthropic]"` and set `ANTHROPIC_API_KEY`. Sends a billable request. |

## Quick Start (under 2 minutes, no API key)

```bash
git clone https://github.com/chandraphp/bedrock-core.git
cd bedrock-core
pip install -e ".[dev]"
python3 -c 'from bedrock_core import App; print(App().agent().ask("Hello").output)'
```

```python
from bedrock_core import App

app = App()
agent = app.agent()           # mock provider — no API key, no network
result = agent.ask("Explain Kubernetes in one sentence.")

print(result.output)
print(result.metrics())       # elapsed_ms, token counts
print(result.trace())         # step-by-step execution trace
print(result.cost())          # cost estimate (0.0 for local/mock providers)
```

Output with the mock provider:

```text
[mock response to: 'Explain Kubernetes in one sentence.']
{'elapsed_ms': 0.0, 'tokens': {'prompt_tokens': 5, 'completion_tokens': 8}}
[{'step': 'chat.request', 'prompt': 'Explain Kubernetes in one sentence.'}, {'step': 'chat.response', 'elapsed_ms': 0.0}]
{'usd': 0.0, 'note': 'mock provider — no real cost incurred'}
```

### Use a cloud provider

```bash
pip install -e ".[anthropic]"
export ANTHROPIC_API_KEY=sk-...
```
```python
agent = app.agent(provider="anthropic", model="claude-sonnet-4-6")
```

For Azure OpenAI, install `.[openai]`, set `AZURE_OPENAI_ENDPOINT`,
`AZURE_OPENAI_API_KEY`, and `OPENAI_API_VERSION`, then specify your deployment:

```python
agent = app.agent(provider="azure_openai", deployment="your-deployment")
```

The endpoint, API version, and key may instead be passed as `endpoint`,
`api_version`, and `api_key`. Azure deployment pricing is reported as unknown.
If using OpenAI SDK versions before 1.55.3, use `httpx<0.28` or upgrade the SDK;
older SDK versions cannot initialize with newer httpx releases.

### Use a local / on-prem model (Ollama)

```bash
ollama pull qwen2.5:9b   # or llama3.2, deepseek-r1, mistral, ...
```
```python
from bedrock_core.providers.ollama import OllamaProvider

agent = app.agent(provider=OllamaProvider(model="qwen2.5:9b"))
result = agent.ask("What caused the spike in error rate at 14:32?")
print(result.cost())   # {'usd': 0.0, 'note': 'local model — no cost incurred'}
```

---

## Architecture

Three internal primitives, one public API on top:

```
Adapter      ── talks to one external system (LLM API, DB, queue, ...)
Capability   ── one thing the runtime can do (chat, retrieve, evaluate, ...)
Runtime      ── composes Capabilities and executes them

App / Agent  ── public sugar: Agent is Runtime + ChatCapability pre-wired,
                so agent.ask(...) reads naturally without hiding the core
```

Operability lives on the **execution result**, not the agent:

```python
result = agent.ask("Summarise today's incidents")
result.metrics()   # {'elapsed_ms': 412.3, 'tokens': {'prompt': 18, 'completion': 94}}
result.trace()     # [{'step': 'chat.request', ...}, {'step': 'chat.response', ...}]
result.cost()      # {'usd': 0.000142, 'note': 'estimated from placeholder rates'}
```

This keeps `Agent` simple even as the operational surface grows, and isolates
each call's data from every other call — the same mental model used in
distributed tracing.

---

## Providers

| Provider | Install | Key required |
|---|---|---|
| `mock` (default) | none | ❌ |
| `anthropic` | `pip install -e ".[anthropic]"` | ✅ `ANTHROPIC_API_KEY` |
| `openai` | `pip install -e ".[openai]"` | ✅ `OPENAI_API_KEY` |
| `azure_openai` | `pip install -e ".[openai]"` | ✅ `AZURE_OPENAI_API_KEY` |
| `ollama` | Ollama running locally | ❌ |
| `bedrock` | `pip install -e ".[bedrock]"` | AWS credentials via boto3; pass a Bedrock model ID |

---

## Repository Health

| | |
|---|---|
| ✅ Apache-2.0 License | ✅ Contributing Guide |
| ✅ CI / CD | ✅ Roadmap |
| ✅ Security Policy | ✅ Changelog |
| ✅ Code of Conduct | ✅ Issue Templates |
| ✅ Dependabot | ✅ Pull Request Template |
| ⏳ CodeQL (enable in Settings) | ⏳ Protected main branch |
| ⏳ Discussions (enable in Settings) | |

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). The short version:

```bash
ruff check src tests            # lint
mypy src                        # types
pytest -v                       # tests
python3 -c 'from bedrock_core import App; assert App().agent().ask("Hello").output' # smoke
```

All four must pass. A PR isn't done until CI is green.

No feature is accepted without a documented observation justifying it.
See the [Evidence Log](docs/decisions/evidence-log.md) and
[Feedback Tracker](docs/validation/feedback-tracker.md).

Looking for somewhere to start? Browse the
[good first issues](https://github.com/chandraphp/bedrock-core/labels/good%20first%20issue)
or ask in [Discussions](https://github.com/chandraphp/bedrock-core/discussions).

### Contributors

Thanks to everyone who has contributed:

[![Contributors](https://contrib.rocks/image?repo=chandraphp/bedrock-core)](https://github.com/chandraphp/bedrock-core/graphs/contributors)

---

## Roadmap

See [ROADMAP.md](ROADMAP.md). Current status: **Sprint 0 complete —
external validation (Study 1) in progress.**

Upcoming: async workflows, policy-controlled tools, structured output,
and evaluation. MCP and tenant/RCA concepts remain application-owned.

---

## License

Apache-2.0 — see [LICENSE](LICENSE).

---

## Stabilization notice

**bedrock-core is in a stabilization phase as of v0.3.0.**

No new public API symbols will be added unless:

1. Two or more independent applications independently need the same primitive
2. A correctness bug requires a fix
3. An ADR-007 evidence review approves the promotion

This is intentional. The goal for this phase is to validate the existing
primitives across real applications — not to expand the surface. See
[ADR-007](docs/adr/ADR-007-public-apis-are-promoted-not-invented.md) and
the [Promotion Candidates table](docs/decisions/evidence-log.md) for the
governance process.

The best signal that bedrock-core has found the right abstraction level is
not a growing `__all__` — it's multiple real applications built without
needing to change the framework.
