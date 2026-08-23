from uuid import uuid4

from fastapi.testclient import TestClient

from app.investigation.ollama_client import OllamaError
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
                "generatorURL": (
                    "http://prometheus:9090/graph"
                ),
                "fingerprint": fingerprint,
            }
        ],
    }


def create_fake_evidence():
    return {
        "collected_at": "2026-08-09T12:00:00+00:00",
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


def create_firing_incident(
    client: TestClient,
    fingerprint: str,
):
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

    return next(
        item
        for item in incidents_response.json()
        if item["fingerprint"] == fingerprint
    )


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


def test_incident_investigation_uses_ai_analysis(
    monkeypatch,
):
    fingerprint = f"investigation-test-{uuid4()}"
    fake_evidence = create_fake_evidence()

    fake_ai_analysis = {
        "diagnosis": (
            "The historical root cause cannot be determined "
            "from the available evidence."
        ),
        "reasoning_summary": (
            "The API is currently healthy, and the evidence "
            "was collected after the incident."
        ),
        "confidence": 0.2,
        "recommended_actions": [
            "Review historical Prometheus metrics.",
            "Compare the incident time with Kubernetes events.",
        ],
        "evidence_used": [
            "The API pod is currently running and ready.",
            "No active Kubernetes failure was detected.",
        ],
    }
    fake_agent_result = {
        "status": "completed",
        "model": "qwen3.5:2b",
        "tool_call_count": 2,
        "stopped_reason": "model_finished",
        "final_message": "",
        "tool_trace": [
            {
                "step": 1,
                "tool_name": "get_pods",
                "arguments": {
                    "namespace": "aegisops-demo",
                },
                "status": "completed",
                "result": {
                    "pod_count": 1,
                    "pods": [],
                },
            },
            {
                "step": 2,
                "tool_name": "get_events",
                "arguments": {
                    "namespace": "aegisops-demo",
                    "limit": 20,
                },
                "status": "completed",
                "result": {
                    "event_count": 0,
                    "events": [],
                },
            },
        ],
    }

def fake_collect_kubernetes_evidence(
        namespace,
        label_selector,
        tail_lines,
    ):
        return fake_evidence

def fake_collect_historical_prometheus_evidence(
        incident,
        namespace,
        service,
    ):
        assert namespace == "aegisops-demo"
        assert service == "aegisops-api"

        return {
            "status": "completed",
            "window": {},
            "step_seconds": 30,
            "queries": {},
        }

def fake_run_agent_investigation(
        incident,
        rule_analysis,
        historical_prometheus,
    ):
        assert incident.alert_name == "AegisOpsApiDown"
        assert "diagnosis" in rule_analysis
        assert historical_prometheus["status"] == (
            "completed"
        )

        return {
            "agent": fake_agent_result,
            "analysis": fake_ai_analysis,
        }

        monkeypatch.setattr(
        "app.investigation.service.collect_kubernetes_evidence",
        fake_collect_kubernetes_evidence,
    )

        monkeypatch.setattr(
        (
            "app.investigation.service."
            "collect_historical_prometheus_evidence"
        ),
        fake_collect_historical_prometheus_evidence,
    )

        monkeypatch.setattr(
        "app.investigation.service.run_agent_investigation",
        fake_run_agent_investigation,
    )
        with TestClient(app) as client:
         incident = create_firing_incident(
            client=client,
            fingerprint=fingerprint,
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
        assert investigation["analyzer"] == "agentic-ai-v1"

        assert investigation["evidence"]["namespace"] == (
            "aegisops-demo"
        )
        assert investigation["evidence"]["pods"] == (
            fake_evidence["pods"]
        )

        assert investigation["diagnosis"] == (
            fake_ai_analysis["diagnosis"]
        )
        assert investigation["recommended_actions"] == (
            fake_ai_analysis["recommended_actions"]
        )

        ai_result = investigation["evidence"]["analysis"]["ai"]

        agent_result = investigation[
            "evidence"
        ]["analysis"]["agent"]

        assert agent_result["status"] == "completed"
        assert agent_result["tool_call_count"] == 2
        assert len(agent_result["tool_trace"]) == 2
        assert agent_result["tool_trace"][0]["tool_name"] == (
            "get_pods"
        )

        assert ai_result["status"] == "completed"
        assert ai_result["diagnosis"] == (
            fake_ai_analysis["diagnosis"]
        )
        assert ai_result["confidence"] == 0.2

        assert investigation["error_message"] is None
        assert investigation["started_at"] is not None
        assert investigation["completed_at"] is not None


def test_investigation_falls_back_when_ai_is_unavailable(
    monkeypatch,
):
    fingerprint = f"ai-fallback-test-{uuid4()}"
    fake_evidence = create_fake_evidence()

    def fake_collect_kubernetes_evidence(
        namespace,
        label_selector,
        tail_lines,
    ):
        return fake_evidence

    def fake_collect_historical_prometheus_evidence(
        incident,
        namespace,
        service,
    ):
        return {
            "status": "completed",
            "window": {},
            "step_seconds": 30,
            "queries": {},
        }

    def unavailable_agent(
        incident,
        rule_analysis,
        historical_prometheus,
    ):
        assert historical_prometheus["status"] == (
            "completed"
        )

        raise OllamaError(
            "Connection refused",
        )

    monkeypatch.setattr(
        "app.investigation.service.collect_kubernetes_evidence",
        fake_collect_kubernetes_evidence,
    )

    monkeypatch.setattr(
        (
            "app.investigation.service."
            "collect_historical_prometheus_evidence"
        ),
        fake_collect_historical_prometheus_evidence,
    )

    monkeypatch.setattr(
        "app.investigation.service.run_agent_investigation",
        unavailable_agent,
    )

    with TestClient(app) as client:
        incident = create_firing_incident(
            client=client,
            fingerprint=fingerprint,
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

        # Ollama failed, but the investigation still completed.
        assert investigation["status"] == "completed"
        assert investigation["analyzer"] == "rule-based-v1"

        assert investigation["diagnosis"] == (
            "No active Kubernetes failure was found. The incident may "
            "have recovered before the investigation started."
        )

        ai_result = investigation["evidence"]["analysis"]["ai"]

        assert ai_result["status"] == "unavailable"
        assert "Connection refused" in ai_result["error"]
        assert investigation["error_message"] is None