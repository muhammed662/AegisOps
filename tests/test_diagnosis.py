from app.investigation.diagnosis import (
    diagnose_kubernetes_evidence,
)


def create_empty_evidence():
    return {
        "pods": {
            "pods": [],
        },
        "workloads": {
            "deployments": [],
            "statefulsets": [],
        },
        "events": {
            "events": [],
        },
        "logs": {
            "containers": [],
        },
    }


def test_diagnoses_image_pull_failure():
    evidence = create_empty_evidence()

    evidence["pods"]["pods"] = [
        {
            "name": "aegisops-api-test",
            "containers": [
                {
                    "name": "api",
                    "state": "waiting",
                    "reason": "ImagePullBackOff",
                    "restart_count": 0,
                }
            ],
        }
    ]

    result = diagnose_kubernetes_evidence(evidence)

    assert result["diagnosis"] == (
        "A container image could not be downloaded or located."
    )
    assert len(result["recommended_actions"]) > 0
    assert "ImagePullBackOff" in result["findings"][0]


def test_diagnoses_database_unavailable():
    evidence = create_empty_evidence()

    evidence["workloads"]["statefulsets"] = [
        {
            "name": "aegisops-database",
            "desired_replicas": 1,
            "ready_replicas": 0,
        }
    ]

    result = diagnose_kubernetes_evidence(evidence)

    assert result["diagnosis"] == (
        "The PostgreSQL StatefulSet does not have all required "
        "replicas ready."
    )
    assert len(result["recommended_actions"]) > 0


def test_diagnoses_recovered_incident():
    evidence = create_empty_evidence()

    result = diagnose_kubernetes_evidence(evidence)

    assert result["diagnosis"] == (
        "No active Kubernetes failure was found. The incident may "
        "have recovered before the investigation started."
    )
    assert len(result["recommended_actions"]) > 0

def test_single_restart_is_recorded_but_not_diagnosed_as_repeated():
    evidence = create_empty_evidence()

    evidence["pods"]["pods"] = [
        {
            "name": "aegisops-database-0",
            "containers": [
                {
                    "name": "postgres",
                    "state": "running",
                    "restart_count": 1,
                }
            ],
        }
    ]

    result = diagnose_kubernetes_evidence(evidence)

    assert result["diagnosis"] == (
        "No active Kubernetes failure was found. The incident may "
        "have recovered before the investigation started."
    )

    assert result["findings"] == [
        "Container postgres in pod aegisops-database-0 has "
        "restarted 1 time(s)."
    ]