"""Loki log-query adapter for the SRE bot example."""

from __future__ import annotations

import json
import math
import time
from typing import Any, Optional
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from bedrock_core import Connector, ConnectorError

from .app import MetricSample


class LokiLogConnector(Connector):
    """Query Loki log entries and convert them to per-minute count samples."""

    name = "loki"

    def __init__(
        self,
        base_url: str = "http://localhost:3100",
        *,
        lookback_minutes: int = 15,
        timeout: float = 5.0,
    ) -> None:
        if lookback_minutes < 2:
            raise ValueError("lookback_minutes must be at least 2")
        if timeout <= 0 or not math.isfinite(timeout):
            raise ValueError("timeout must be a positive finite number")
        self.base_url = base_url.rstrip("/")
        self.lookback_minutes = lookback_minutes
        self.timeout = timeout
        self._ready = False

    async def start(self) -> None:
        try:
            with urlopen(f"{self.base_url}/ready", timeout=self.timeout):
                self._ready = True
        except (OSError, URLError, TimeoutError) as exc:
            raise ConnectorError(self.name, "start", str(exc)) from exc

    async def stop(self) -> None:
        self._ready = False

    def health(self) -> dict[str, Any]:
        return {
            "status": "ok" if self._ready else "unavailable",
            "connector": self.name,
        }

    def capabilities(self) -> list[str]:
        return ["query_samples"]

    def execute(self, operation: str, **kwargs: Any) -> Any:
        if operation != "query_samples":
            raise ValueError(f"Unsupported Loki operation: {operation}")
        unknown = set(kwargs) - {"service", "metric"}
        if unknown:
            raise TypeError(f"Unsupported query options: {sorted(unknown)}")

        service: Optional[str] = kwargs.get("service")
        metric: Optional[str] = kwargs.get("metric")
        if not service or not service.strip():
            raise ValueError("service is required")
        if metric not in (None, "log_events_per_minute"):
            raise ValueError(f"Unsupported Loki metric: {metric}")

        end_seconds = time.time()
        start_seconds = end_seconds - self.lookback_minutes * 60
        query = f"{{service={json.dumps(service)}}}"
        params = urlencode(
            {
                "query": query,
                "start": str(int(start_seconds * 1_000_000_000)),
                "end": str(int(end_seconds * 1_000_000_000)),
                "direction": "forward",
                "limit": "10000",
            }
        )
        request = Request(f"{self.base_url}/loki/api/v1/query_range?{params}")

        try:
            with urlopen(request, timeout=self.timeout) as response:
                payload = json.load(response)
        except (OSError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise ConnectorError(self.name, operation, str(exc)) from exc

        try:
            streams = payload["data"]["result"]
            counts = self._minute_counts(streams, start_seconds, end_seconds)
        except (KeyError, TypeError, ValueError) as exc:
            raise ConnectorError(self.name, operation, "invalid Loki query response") from exc

        return [
            MetricSample(
                service=service,
                metric="log_events_per_minute",
                timestamp=min(bucket + 60.0, end_seconds),
                value=float(count),
                labels={"service": service},
            )
            for bucket, count in sorted(counts.items())
        ]

    @staticmethod
    def _minute_counts(
        streams: list[dict[str, Any]], start_seconds: float, end_seconds: float
    ) -> dict[float, int]:
        first_bucket = math.floor(start_seconds / 60) * 60
        last_bucket = math.floor(end_seconds / 60) * 60
        counts = {
            float(bucket): 0
            for bucket in range(first_bucket, last_bucket + 1, 60)
        }
        for stream in streams:
            for timestamp_ns, _line in stream.get("values", []):
                timestamp_seconds = int(timestamp_ns) / 1_000_000_000
                bucket = float(math.floor(timestamp_seconds / 60) * 60)
                if bucket in counts:
                    counts[bucket] += 1
        return counts