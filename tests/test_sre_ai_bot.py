from __future__ import annotations

import json
from io import BytesIO
from urllib.parse import parse_qs, urlparse
from urllib.request import Request

import pytest

from bedrock_core import App, Document, Retriever
from examples.sre_ai_bot.app import (
    AnomalyDetector,
    InMemoryTelemetryConnector,
    MetricSample,
    MultiRetriever,
    SREBot,
    build_demo_bot,
)
from examples.sre_ai_bot import loki_connector
from examples.sre_ai_bot.loki_connector import LokiLogConnector


class StaticRetriever(Retriever):
    def __init__(self, documents: list[Document]):
        self.documents = documents

    def retrieve(self, query: str, *, top_k: int = 5, **kwargs: object) -> list[Document]:
        return self.documents[:top_k]


def _samples(values: list[float]) -> list[MetricSample]:
    return [
        MetricSample("checkout", "http_5xx_rate", float(index), value)
        for index, value in enumerate(values)
    ]


def test_detector_flags_outlier_against_prior_baseline() -> None:
    detector = AnomalyDetector(window_size=8, min_history=5)
    anomalies = detector.detect(_samples([0.01, 0.012, 0.01, 0.011, 0.01, 0.012, 0.01, 0.011, 0.3]))

    assert len(anomalies) == 1
    assert anomalies[0].sample.value == 0.3
    assert anomalies[0].baseline == pytest.approx(0.0105)


def test_detector_keeps_labelled_metric_series_separate() -> None:
    samples = [
        MetricSample("checkout", "latency", float(index), 0.01, {"route": "/fast"})
        for index in range(5)
    ]
    samples.extend(
        MetricSample("checkout", "latency", float(index), 1.0, {"route": "/slow"})
        for index in range(5)
    )
    samples.extend(
        [
            MetricSample("checkout", "latency", 5.0, 0.3, {"route": "/fast"}),
            MetricSample("checkout", "latency", 5.0, 1.0, {"route": "/slow"}),
        ]
    )

    anomalies = AnomalyDetector(window_size=5, min_history=5).detect(samples)

    assert len(anomalies) == 1
    assert anomalies[0].sample.labels["route"] == "/fast"


def test_investigation_combines_anomaly_with_retrieved_evidence() -> None:
    samples = _samples([0.01, 0.012, 0.01, 0.011, 0.01, 0.012, 0.01, 0.011, 0.3])
    runbook = Document("Check recent deploys and upstream health.", "runbooks/5xx.md")
    retriever = MultiRetriever({"runbooks": StaticRetriever([runbook])})
    bot = SREBot(
        InMemoryTelemetryConnector(samples),
        retriever,
        App().agent(provider="mock"),
        detector=AnomalyDetector(window_size=8, min_history=5),
    )

    result = bot.investigate("checkout", metric="http_5xx_rate")

    assert result.status == "anomaly_detected"
    assert result.samples_analyzed == 9
    assert len(result.anomalies) == 1
    assert result.evidence[0].source == "runbooks/5xx.md"
    assert "mock response" in result.guidance


def test_investigation_reports_insufficient_history_without_llm_call() -> None:
    bot = SREBot(
        InMemoryTelemetryConnector(_samples([0.01, 0.02, 0.03])),
        StaticRetriever([]),
        App().agent(provider="mock"),
        detector=AnomalyDetector(window_size=5, min_history=5),
    )

    result = bot.investigate("checkout")

    assert result.status == "insufficient_data"
    assert not result.guidance
    assert not result.anomalies


def test_multi_retriever_fuses_rankings_and_deduplicates_documents() -> None:
    shared = Document("Check the latest deployment.", "runbooks/deploy.md")
    unique = Document("Inspect dependency latency.", "runbooks/dependency.md")
    retriever = MultiRetriever(
        {
            "runbooks": StaticRetriever([unique, shared]),
            "incidents": StaticRetriever([shared]),
        }
    )

    results = retriever.retrieve("deployment dependency", top_k=5)

    assert len(results) == 2
    assert results[0].source == shared.source
    assert results[0].metadata["retrievers"] == ["incidents", "runbooks"]
    assert results[0].score > results[1].score


def test_connector_rejects_unknown_operations_and_options() -> None:
    connector = InMemoryTelemetryConnector(_samples([0.01]))

    with pytest.raises(ValueError, match="Unsupported telemetry operation"):
        connector.execute("delete_samples")
    with pytest.raises(TypeError, match="Unsupported query options"):
        connector.execute("query_samples", tenant="acme")


def test_metric_sample_rejects_non_finite_values() -> None:
    with pytest.raises(ValueError, match="finite"):
        MetricSample("checkout", "latency", 0.0, float("nan"))


def test_loki_connector_converts_log_entries_to_minute_samples(monkeypatch: pytest.MonkeyPatch) -> None:
    now = 1_700_000_000.0
    current_minute = int(now // 60) * 60
    payload = {
        "data": {
            "result": [
                {
                    "values": [
                        [str(int((current_minute - 10) * 1_000_000_000)), "info"],
                        [str(int((current_minute + 10) * 1_000_000_000)), "error"],
                        [str(int((current_minute + 20) * 1_000_000_000)), "error"],
                    ]
                }
            ]
        }
    }
    requests: list[Request] = []

    def fake_urlopen(request: Request, timeout: float) -> BytesIO:
        requests.append(request)
        return BytesIO(json.dumps(payload).encode())

    monkeypatch.setattr(loki_connector.time, "time", lambda: now)
    monkeypatch.setattr(loki_connector, "urlopen", fake_urlopen)
    connector = LokiLogConnector("http://loki:3100", lookback_minutes=5)

    samples = connector.execute("query_samples", service="checkout")

    assert sum(sample.value for sample in samples) == 3
    assert max(sample.value for sample in samples) == 2
    assert all(sample.metric == "log_events_per_minute" for sample in samples)
    assert all(sample.labels == {"service": "checkout"} for sample in samples)
    query = parse_qs(urlparse(requests[0].full_url).query)["query"][0]
    assert query == '{service="checkout"}'


def test_demo_bot_retrieves_its_sample_runbook() -> None:
    result = build_demo_bot().investigate("checkout", metric="http_5xx_rate")

    assert result.status == "anomaly_detected"
    assert result.evidence
    assert result.evidence[0].source == "runbooks/http-errors.md"