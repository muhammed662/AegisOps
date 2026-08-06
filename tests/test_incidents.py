from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def create_alert_payload(
    fingerprint: str,
    alert_status: str,
    ends_at: str,
):
    return {
        "version": "4",
        "status": alert_status,
        "receiver": "aegisops-webhook",
        "groupKey": "{}:{alertname=\"AegisOpsApiDown\"}",
        "groupLabels": {
            "alertname": "AegisOpsApiDown",
        },
        "commonLabels": {
            "alertname": "AegisOpsApiDown",
            "severity": "critical",
            "service": "aegisops-api",
        },
        "commonAnnotations": {
            "summary": "AegisOps API is down",
        },
        "externalURL": "http://alertmanager:9093",
        "alerts": [
            {
                "status": alert_status,
                "labels": {
                    "alertname": "AegisOpsApiDown",
                    "severity": "critical",
                    "service": "aegisops-api",
                    "namespace": "aegisops-demo",
                },
                "annotations": {
                    "summary": "AegisOps API is down",
                    "description": "The API cannot be reached.",
                },
                "startsAt": "2026-08-06T08:00:00Z",
                "endsAt": ends_at,
                "generatorURL": "http://prometheus:9090/graph",
                "fingerprint": fingerprint,
            }
        ],
    }


def test_alertmanager_webhook_creates_and_resolves_incident():
    fingerprint = f"test-{uuid4()}"

    with TestClient(app) as client:
        firing_response = client.post(
            "/api/v1/alerts/alertmanager",
            json=create_alert_payload(
                fingerprint=fingerprint,
                alert_status="firing",
                ends_at="0001-01-01T00:00:00Z",
            ),
        )

        assert firing_response.status_code == 202
        assert firing_response.json() == {
            "received": 1,
            "created": 1,
            "updated": 0,
        }

        incidents_response = client.get(
            "/api/v1/incidents",
            params={
                "status": "firing",
            },
        )

        assert incidents_response.status_code == 200

        incident = next(
            item
            for item in incidents_response.json()
            if item["fingerprint"] == fingerprint
        )

        assert incident["alert_name"] == "AegisOpsApiDown"
        assert incident["severity"] == "critical"
        assert incident["service"] == "aegisops-api"
        assert incident["status"] == "firing"
        assert incident["ends_at"] is None

        resolved_response = client.post(
            "/api/v1/alerts/alertmanager",
            json=create_alert_payload(
                fingerprint=fingerprint,
                alert_status="resolved",
                ends_at="2026-08-06T08:10:00Z",
            ),
        )

        assert resolved_response.status_code == 202
        assert resolved_response.json() == {
            "received": 1,
            "created": 0,
            "updated": 1,
        }

        incident_response = client.get(
            f"/api/v1/incidents/{incident['id']}",
        )

        assert incident_response.status_code == 200
        assert incident_response.json()["status"] == "resolved"
        assert incident_response.json()["ends_at"] is not None