from prometheus_client import Counter, Gauge, Histogram, Info


HTTP_REQUESTS_TOTAL = Counter(
    "aegisops_http_requests_total",
    "Total number of HTTP requests processed.",
    labelnames=(
        "method",
        "path",
        "status_code",
    ),
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "aegisops_http_request_duration_seconds",
    "Time spent processing HTTP requests.",
    labelnames=(
        "method",
        "path",
    ),
    buckets=(
        0.005,
        0.01,
        0.025,
        0.05,
        0.1,
        0.25,
        0.5,
        1.0,
        2.5,
        5.0,
    ),
)

HTTP_REQUESTS_IN_PROGRESS = Gauge(
    "aegisops_http_requests_in_progress",
    "Number of HTTP requests currently being processed.",
    labelnames=("method",),
)

APPLICATION_INFO = Info(
    "aegisops_application",
    "Information about the running application.",
)

APPLICATION_INFO.info(
    {
        "service": "aegisops-demo-api",
        "version": "1.0.0",
    }
)