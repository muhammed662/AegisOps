import json
from datetime import datetime, timezone
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest

from app.investigation import prometheus_history
from app.investigation.prometheus_history import (
    PrometheusError,
    build_historical_queries,
    collect_historical_prometheus_evidence,
    query_prometheus_range,
)


class FakeHTTPResponse:
    def __init__(
        self,
        payload: dict,
    ):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(
        self,
        exception_type,
        exception,
        traceback,
    ):
        return False

    def read(self):
        return json.dumps(
            self.payload,
        ).encode("utf-8")


def test_build_historical_queries_uses_expected_metrics():
    queries = build_historical_queries(
        namespace="aegisops-demo",
        service="aegisops-api",
    )

    assert set(queries) == {
        "availability",
        "request_rate",
        "error_rate_percent",
        "p95_latency_seconds",
        "api_cpu_cores",
        "api_memory_bytes",
    }

    assert (
        'namespace="aegisops-demo"'
        in queries["availability"]
    )
    assert (
        'service="aegisops-api"'
        in queries["availability"]
    )
    assert (
        "aegisops_http_requests_total"
        in queries["request_rate"]
    )
    assert (
        "aegisops_http_request_duration_seconds_bucket"
        in queries["p95_latency_seconds"]
    )


def test_query_prometheus_range_returns_matrix(
    monkeypatch,
):
    captured_request = {}

    def fake_urlopen(
        request,
        timeout,
    ):
        captured_request["url"] = request.full_url
        captured_request["timeout"] = timeout

        return FakeHTTPResponse(
            {
                "status": "success",
                "data": {
                    "resultType": "matrix",
                    "result": [
                        {
                            "metric": {
                                "service": "aegisops-api",
                            },
                            "values": [
                                [
                                    1786550400,
                                    "1",
                                ]
                            ],
                        }
                    ],
                },
            }
        )

    monkeypatch.setattr(
        prometheus_history,
        "urlopen",
        fake_urlopen,
    )
    monkeypatch.setattr(
        prometheus_history,
        "PROMETHEUS_BASE_URL",
        "http://prometheus.test:9090",
    )
    monkeypatch.setattr(
        prometheus_history,
        "PROMETHEUS_TIMEOUT_SECONDS",
        12,
    )

    start_time = datetime(
        2026,
        8,
        12,
        16,
        0,
        tzinfo=timezone.utc,
    )
    end_time = datetime(
        2026,
        8,
        12,
        16,
        10,
        tzinfo=timezone.utc,
    )

    result = query_prometheus_range(
        query='up{service="aegisops-api"}',
        start_time=start_time,
        end_time=end_time,
        step_seconds=30,
    )

    assert result[0]["values"][0][1] == "1"
    assert captured_request["timeout"] == 12

    parsed_url = urlparse(
        captured_request["url"],
    )
    query_parameters = parse_qs(
        parsed_url.query,
    )

    assert parsed_url.path == "/api/v1/query_range"
    assert query_parameters["query"] == [
        'up{service="aegisops-api"}'
    ]
    assert query_parameters["step"] == ["30"]


def test_query_prometheus_range_rejects_api_error(
    monkeypatch,
):
    def fake_urlopen(
        request,
        timeout,
    ):
        return FakeHTTPResponse(
            {
                "status": "error",
                "error": "bad PromQL expression",
            }
        )

    monkeypatch.setattr(
        prometheus_history,
        "urlopen",
        fake_urlopen,
    )

    with pytest.raises(
        PrometheusError,
        match="bad PromQL expression",
    ):
        query_prometheus_range(
            query="invalid query",
            start_time=datetime(
                2026,
                8,
                12,
                16,
                0,
                tzinfo=timezone.utc,
            ),
            end_time=datetime(
                2026,
                8,
                12,
                16,
                10,
                tzinfo=timezone.utc,
            ),
        )


def test_collects_metrics_around_resolved_incident(
    monkeypatch,
):
    recorded_queries = []

    def fake_query_prometheus_range(
        query,
        start_time,
        end_time,
        step_seconds,
    ):
        recorded_queries.append(
            {
                "query": query,
                "start_time": start_time,
                "end_time": end_time,
                "step_seconds": step_seconds,
            }
        )

        return [
            {
                "metric": {},
                "values": [
                    [
                        1786550400,
                        "1",
                    ]
                ],
            }
        ]

    monkeypatch.setattr(
        prometheus_history,
        "query_prometheus_range",
        fake_query_prometheus_range,
    )

    incident = SimpleNamespace(
        starts_at=datetime(
            2026,
            8,
            12,
            16,
            0,
            tzinfo=timezone.utc,
        ),
        ends_at=datetime(
            2026,
            8,
            12,
            16,
            10,
            tzinfo=timezone.utc,
        ),
    )

    evidence = collect_historical_prometheus_evidence(
        incident=incident,
        window_padding_minutes=5,
        step_seconds=30,
    )

    assert evidence["status"] == "completed"
    assert evidence["step_seconds"] == 30
    assert len(recorded_queries) == 6

    assert evidence["window"]["query_starts_at"] == (
        "2026-08-12T15:55:00+00:00"
    )
    assert evidence["window"]["query_ends_at"] == (
        "2026-08-12T16:15:00+00:00"
    )

    assert set(evidence["queries"]) == {
        "availability",
        "request_rate",
        "error_rate_percent",
        "p95_latency_seconds",
        "api_cpu_cores",
        "api_memory_bytes",
    }