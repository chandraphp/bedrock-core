# SRE AI Bot Example

An app-layer prototype for investigating service metric anomalies with
retrieved operational knowledge. It keeps anomaly detection deterministic and
uses the bedrock-core agent only to summarize evidence and suggest diagnostics.
It does not execute remediation.

## Run

From the repository root after installing the project:

```bash
pip install -e ".[dev]"
python3 examples/sre_ai_bot/app.py
```

The demo is offline: it uses synthetic telemetry, an in-memory runbook, and the
mock LLM provider.

## Docker log demo

This adds Loki for log aggregation, Grafana Alloy for log shipping, and Grafana
for exploration. The SRE bot queries Loki and uses its mock LLM, so it makes no
paid model calls.

```bash
cd examples/sre_ai_bot
docker compose up --build
```

The bot writes synthetic checkout logs, waits for Alloy to ship them, and
reports a log-volume anomaly. Open Grafana at http://localhost:3000 and use
`admin` / `demo-password`; in Explore, query `{service="checkout"}`. Ports are
bound to localhost for this demo only. Stop the stack with `Ctrl+C`; remove its
local data with `docker compose down -v`.

## Integration points

- Implement a `bedrock_core.Connector` that exposes `query_samples` and returns
  `MetricSample` values from Prometheus, Datadog, CloudWatch, or another source.
- Implement a `bedrock_core.Retriever` for each RAG backend. `MultiRetriever`
  combines results with reciprocal-rank fusion, avoiding direct comparison of
  backend-specific similarity scores. Vendor SDKs are intentionally not bundled.
- Supply an `Agent` backed by a configured provider for generated investigation
  guidance. The demo uses the mock provider.

The detector uses a rolling median and median absolute deviation over prior
samples. It is an illustrative point-anomaly detector, not a substitute for
service-specific seasonality, alert thresholds, change-point analysis, or
validated alerting policy.

## Production boundary

This example demonstrates composition, not a production SaaS. It has no tenant
isolation, authentication, authorization, durable state, ingestion pipeline,
rate limiting, audit trail, secrets management, or operational SLOs. Retrieved
content is treated as untrusted input in the prompt, but production systems
still need stronger prompt-injection defenses, data access controls, and output
validation. No automated actions are taken.