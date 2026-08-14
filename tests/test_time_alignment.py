from datetime import datetime, timezone
from types import SimpleNamespace

from app.investigation.service import (
    assess_evidence_time_alignment,
    build_time_guard_result,
)


def create_incident(
    status: str,
):
    return SimpleNamespace(
        status=status,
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
            1,
            tzinfo=timezone.utc,
        ),
    )


def test_resolved_incident_rejects_stale_evidence():
    incident = create_incident(
        status="resolved",
    )

    evidence = {
        "collected_at": (
            "2026-08-14T10:05:20+00:00"
        ),
    }

    result = assess_evidence_time_alignment(
        incident=incident,
        evidence=evidence,
    )

    assert result["aligned"] is False
    assert result["status"] == "stale"
    assert result["delay_seconds"] > 900

    guarded_result = build_time_guard_result(
        result
    )

    assert (
        "historical root cause cannot be determined"
        in guarded_result["diagnosis"]
    )


def test_resolved_incident_accepts_recent_evidence():
    incident = create_incident(
        status="resolved",
    )

    evidence = {
        "collected_at": (
            "2026-08-12T16:06:00+00:00"
        ),
    }

    result = assess_evidence_time_alignment(
        incident=incident,
        evidence=evidence,
    )

    assert result["aligned"] is True
    assert result["status"] == "aligned"


def test_firing_incident_accepts_current_evidence():
    incident = create_incident(
        status="firing",
    )

    evidence = {
        "collected_at": (
            "2026-08-14T10:05:20+00:00"
        ),
    }

    result = assess_evidence_time_alignment(
        incident=incident,
        evidence=evidence,
    )

    assert result["aligned"] is True
    assert result["status"] == "active_incident"