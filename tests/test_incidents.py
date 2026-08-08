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
def test_incident_investigation_collects_evidence(
    monkeypatch,
):
    fingerprint = f"investigation-test-{uuid4()}"

    fake_evidence = {
        "collected_at": "2026-08-07T12:00:00+00:00",
        "namespace": "aegisops-demo",
        "pods": {
            "pod_count": 1,
            "pods": [
                {
                    "name": "aegisops-api-test",
                    "phase": "Running",
                    "containers": [
                        {
                            "name": "api",
                            "ready": True,
                            "restart_count": 0,
                            "state": "running",
                        }
                    ],
                }
            ],
        },
        "workloads": {
            "deployments": [],
            "statefulsets": [],
        },
        "events": {
            "event_count": 0,
            "events": [],
        },
        "logs": {
            "containers": [],
        },
    }

    def fake_collect_kubernetes_evidence(
        namespace,
        label_selector,
        tail_lines,
    ):
        return fake_evidence

    monkeypatch.setattr(
        "app.investigation.service.collect_kubernetes_evidence",
        fake_collect_kubernetes_evidence,
    )

    with TestClient(app) as client:
        alert_response = client.post(
            "/api/v1/alerts/alertmanager",
            json=create_alert_payload(
                fingerprint=fingerprint,
                alert_status="firing",
                ends_at="0001-01-01T00:00:00Z",
            ),
        )

        assert alert_response.status_code == 202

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

        create_response = client.post(
            f"/api/v1/incidents/{incident['id']}/investigations",
        )

        assert create_response.status_code == 202

        investigation_id = create_response.json()["id"]

        investigation_response = client.get(
            f"/api/v1/investigations/{investigation_id}",
        )

        assert investigation_response.status_code == 200

        investigation = investigation_response.json()

        assert investigation["incident_id"] == incident["id"]
        assert investigation["status"] == "completed"
        assert investigation["analyzer"] == "rule-based-v1"

        assert investigation["evidence"]["namespace"] == (
            "aegisops-demo"
        )
        assert investigation["evidence"]["pods"] == (
            fake_evidence["pods"]
        )
        assert "analysis" in investigation["evidence"]

        assert investigation["diagnosis"] == (
            "No active Kubernetes failure was found. The incident may "
            "have recovered before the investigation started."
        )

        assert len(
            investigation["recommended_actions"]
        ) > 0

        assert investigation["error_message"] is None
        assert investigation["started_at"] is not None
        assert investigation["completed_at"] is not None
