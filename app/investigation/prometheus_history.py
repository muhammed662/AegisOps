import json
import os
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


PROMETHEUS_BASE_URL = os.getenv(
    "PROMETHEUS_BASE_URL",
    "http://127.0.0.1:9090",
)

PROMETHEUS_TIMEOUT_SECONDS = float(
    os.getenv(
        "PROMETHEUS_TIMEOUT_SECONDS",
        "15",
    )
)

DEFAULT_NAMESPACE = "aegisops-demo"
DEFAULT_SERVICE = "aegisops-api"
DEFAULT_STEP_SECONDS = 30


class PrometheusError(RuntimeError):
    """Raised when historical Prometheus evidence cannot be collected."""


def normalize_datetime(
    value: datetime,
) -> datetime:
    """Return a timezone-aware UTC datetime."""

    if value.tzinfo is None:
        return value.replace(
            tzinfo=timezone.utc,
        )

    return value.astimezone(
        timezone.utc,
    )


def query_prometheus_range(
    query: str,
    start_time: datetime,
    end_time: datetime,
    step_seconds: int = DEFAULT_STEP_SECONDS,
) -> list[dict]:
    """Execute a Prometheus range query and return its series."""

    normalized_start = normalize_datetime(
        start_time,
    )
    normalized_end = normalize_datetime(
        end_time,
    )

    query_parameters = urlencode(
        {
            "query": query,
            "start": normalized_start.timestamp(),
            "end": normalized_end.timestamp(),
            "step": step_seconds,
        }
    )

    request_url = (
        f"{PROMETHEUS_BASE_URL.rstrip('/')}"
        f"/api/v1/query_range?{query_parameters}"
    )

    request = Request(
        url=request_url,
        headers={
            "Accept": "application/json",
        },
        method="GET",
    )

    try:
        with urlopen(
            request,
            timeout=PROMETHEUS_TIMEOUT_SECONDS,
        ) as response:
            response_body = response.read().decode(
                "utf-8",
            )

    except HTTPError as error:
        error_body = error.read().decode(
            "utf-8",
            errors="replace",
        )

        raise PrometheusError(
            f"Prometheus returned HTTP {error.code}: "
            f"{error_body[:1000]}"
        ) from error

    except (URLError, TimeoutError) as error:
        raise PrometheusError(
            f"Could not reach Prometheus: {error}"
        ) from error

    try:
        response_payload = json.loads(
            response_body,
        )

    except json.JSONDecodeError as error:
        raise PrometheusError(
            "Prometheus returned invalid JSON."
        ) from error

    if response_payload.get("status") != "success":
        error_message = response_payload.get(
            "error",
            "Unknown Prometheus error",
        )

        raise PrometheusError(
            f"Prometheus query failed: {error_message}"
        )

    response_data = response_payload.get(
        "data",
    )

    if not isinstance(response_data, dict):
        raise PrometheusError(
            "Prometheus response is missing its data object."
        )

    if response_data.get("resultType") != "matrix":
        raise PrometheusError(
            "Prometheus returned an unexpected result type."
        )

    result = response_data.get(
        "result",
    )

    if not isinstance(result, list):
        raise PrometheusError(
            "Prometheus returned an invalid result."
        )

    return result


def build_historical_queries(
    namespace: str = DEFAULT_NAMESPACE,
    service: str = DEFAULT_SERVICE,
) -> dict[str, str]:
    """Build the approved historical PromQL queries."""

    selector = (
        f'namespace="{namespace}",'
        f'service="{service}"'
    )

    return {
        "availability": (
            f"up{{{selector}}}"
        ),
        "request_rate": (
            "sum("
            "rate("
            "aegisops_http_requests_total"
            f'{{namespace="{namespace}"}}[5m]'
            ")"
            ")"
        ),
        "error_rate_percent": (
            "100 * ("
            "sum("
            "rate("
            "aegisops_http_requests_total"
            f'{{namespace="{namespace}",'
            'status_code=~"5.."}[5m]'
            ")"
            ") or vector(0)"
            ") / clamp_min("
            "sum("
            "rate("
            "aegisops_http_requests_total"
            f'{{namespace="{namespace}"}}[5m]'
            ")"
            "), 0.000001)"
        ),
        "p95_latency_seconds": (
            "histogram_quantile("
            "0.95, "
            "sum by (le) ("
            "rate("
            "aegisops_http_request_duration_seconds_bucket"
            f"{{{selector}}}[5m]"
            ")"
            ")"
            ")"
        ),
        "api_cpu_cores": (
            "sum("
            "node_namespace_pod_container:"
            "container_cpu_usage_seconds_total:sum_rate5m"
            f'{{namespace="{namespace}",'
            'pod=~"aegisops-api-.*"}'
            ")"
        ),
        "api_memory_bytes": (
            "sum("
            "node_namespace_pod_container:"
            "container_memory_working_set_bytes"
            f'{{namespace="{namespace}",'
            'pod=~"aegisops-api-.*"}'
            ")"
        ),
    }

def summarize_prometheus_series(
    series: list[dict],
) -> dict:
    """Create a compact numeric summary for the AI prompt."""

    samples = []

    for time_series in series:
        for sample in time_series.get(
            "values",
            [],
        ):
            if (
                not isinstance(sample, list)
                or len(sample) < 2
            ):
                continue

            try:
                timestamp = float(sample[0])
                value = float(sample[1])

            except (TypeError, ValueError):
                continue

            samples.append(
                {
                    "timestamp": timestamp,
                    "value": value,
                }
            )

    if not samples:
        return {
            "series_count": len(series),
            "sample_count": 0,
            "minimum": None,
            "maximum": None,
            "first": None,
            "last": None,
        }

    values = [
        sample["value"]
        for sample in samples
    ]

    return {
        "series_count": len(series),
        "sample_count": len(samples),
        "minimum": min(values),
        "maximum": max(values),
        "first": samples[0],
        "last": samples[-1],
    }

def collect_historical_prometheus_evidence(
    incident,
    namespace: str = DEFAULT_NAMESPACE,
    service: str = DEFAULT_SERVICE,
    window_padding_minutes: int = 5,
    step_seconds: int = DEFAULT_STEP_SECONDS,
) -> dict:
    """Collect metrics around the incident's original time window."""

    incident_start = normalize_datetime(
        incident.starts_at,
    )

    current_time = datetime.now(
        timezone.utc,
    )

    if incident.ends_at is not None:
        incident_end = normalize_datetime(
            incident.ends_at,
        )
    else:
        # Limit an active incident query so it cannot request an
        # unbounded amount of Prometheus history.
        incident_end = min(
            current_time,
            incident_start + timedelta(
                minutes=15,
            ),
        )

    query_start = incident_start - timedelta(
        minutes=window_padding_minutes,
    )
    query_end = incident_end + timedelta(
        minutes=window_padding_minutes,
    )

    queries = build_historical_queries(
        namespace=namespace,
        service=service,
    )

    query_results = {}

    for query_name, promql in queries.items():
        series = query_prometheus_range(
            query=promql,
            start_time=query_start,
            end_time=query_end,
            step_seconds=step_seconds,
        )

        query_results[query_name] = {
            "query": promql,
            "summary": summarize_prometheus_series(
                series
            ),
            "series": series,
        }

    return {
        "status": "completed",
        "source": PROMETHEUS_BASE_URL,
        "namespace": namespace,
        "service": service,
        "window": {
            "incident_starts_at": (
                incident_start.isoformat()
            ),
            "incident_ends_at": (
                incident_end.isoformat()
            ),
            "query_starts_at": (
                query_start.isoformat()
            ),
            "query_ends_at": (
                query_end.isoformat()
            ),
            "padding_minutes": window_padding_minutes,
        },
        "step_seconds": step_seconds,
        "queries": query_results,
    }