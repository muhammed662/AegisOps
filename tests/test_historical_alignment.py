from app.investigation.prometheus_history import (
    summarize_prometheus_series,
)
from app.investigation.service import (
    assess_historical_prometheus_alignment,
)


def test_summarizes_prometheus_samples():
    summary = summarize_prometheus_series(
        [
            {
                "metric": {
                    "service": "aegisops-api",
                },
                "values": [
                    [100, "1"],
                    [130, "0"],
                    [160, "1"],
                ],
            }
        ]
    )

    assert summary["series_count"] == 1
    assert summary["sample_count"] == 3
    assert summary["minimum"] == 0
    assert summary["maximum"] == 1
    assert summary["first"] == {
        "timestamp": 100.0,
        "value": 1.0,
    }
    assert summary["last"] == {
        "timestamp": 160.0,
        "value": 1.0,
    }


def test_accepts_trusted_historical_samples():
    result = assess_historical_prometheus_alignment(
        {
            "status": "completed",
            "queries": {
                "availability": {
                    "summary": {
                        "sample_count": 10,
                    },
                },
            },
        }
    )

    assert result["aligned"] is True
    assert result["status"] == (
        "historical_samples_available"
    )
    assert result["metrics_with_samples"] == [
        "availability"
    ]


def test_rejects_synthetic_error_rate_samples():
    result = assess_historical_prometheus_alignment(
        {
            "status": "completed",
            "queries": {
                "error_rate_percent": {
                    "summary": {
                        "sample_count": 20,
                    },
                },
            },
        }
    )

    assert result["aligned"] is False
    assert result["status"] == (
        "no_historical_samples"
    )


def test_rejects_unavailable_prometheus():
    result = assess_historical_prometheus_alignment(
        {
            "status": "unavailable",
            "error": "Connection refused",
        }
    )

    assert result["aligned"] is False
    assert result["status"] == "unavailable"
    assert result["reason"] == "Connection refused"