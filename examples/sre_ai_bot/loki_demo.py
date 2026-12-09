"""Generate demo logs, wait for Loki ingestion, and investigate the spike."""

from __future__ import annotations

import asyncio
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bedrock_core import App, Document, MockRetriever

from .app import AnomalyDetector, MultiRetriever, SREBot
from .loki_connector import LokiLogConnector


def write_demo_logs(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    log_path = directory / f"checkout-{int(time.time())}.jsonl"
    now = datetime.now(timezone.utc)
    events: list[dict[str, str]] = []

    for minute_offset in range(12, 0, -1):
        minute = now - timedelta(minutes=minute_offset)
        for index in range(4):
            events.append(
                {
                    "timestamp": (minute + timedelta(seconds=5 + index * 10)).isoformat(),
                    "service": "checkout",
                    "level": "info",
                    "route": "/checkout",
                    "message": "request completed",
                }
            )

    for index in range(40):
        events.append(
            {
                "timestamp": (now - timedelta(seconds=40 - index)).isoformat(),
                "service": "checkout",
                "level": "error",
                "route": "/checkout",
                "message": "upstream request failed",
            }
        )

    events.sort(key=lambda event: event["timestamp"])
    with log_path.open("w", encoding="utf-8") as log_file:
        for event in events:
            log_file.write(json.dumps(event) + "\n")
    return log_path


async def main() -> None:
    log_dir = Path(os.environ.get("DEMO_LOG_DIR", "/var/log/sre-demo"))
    log_path = write_demo_logs(log_dir)
    print(f"Wrote synthetic logs to {log_path}")

    telemetry = LokiLogConnector(os.environ.get("LOKI_URL", "http://localhost:3100"))
    print("Waiting for Alloy to ship logs to Loki...")
    for attempt in range(30):
        try:
            await telemetry.start()
            samples = telemetry.execute("query_samples", service="checkout")
            if max((sample.value for sample in samples), default=0.0) >= 12:
                break
        except Exception as exc:
            if attempt == 29:
                raise RuntimeError(f"Could not query Loki: {exc}") from exc
        if attempt == 29:
            raise RuntimeError("Timed out waiting for demo logs to reach Loki")
        time.sleep(2)

    runbook = Document(
        content=(
            "For elevated log volume and upstream errors, inspect recent deployments, "
            "upstream dependency health, and request timeouts."
        ),
        source="runbooks/upstream-errors.md",
    )
    retriever = MultiRetriever({"demo_runbook": MockRetriever([runbook])})
    bot = SREBot(
        telemetry,
        retriever,
        App().agent(provider="mock"),
        detector=AnomalyDetector(window_size=15, min_history=8),
    )
    result = bot.investigate("checkout", metric="log_events_per_minute")

    print(f"Investigation status: {result.status}")
    print(f"Log-volume samples analyzed: {result.samples_analyzed}")
    for anomaly in result.anomalies:
        print(
            f"Anomaly: {anomaly.sample.value:.0f} events/min "
            f"(baseline={anomaly.baseline:.1f}, robust z={anomaly.robust_z_score:.2f})"
        )
    print(f"Guidance: {result.guidance}")
    print("Grafana: http://localhost:3000 (admin / demo-password)")


if __name__ == "__main__":
    asyncio.run(main())