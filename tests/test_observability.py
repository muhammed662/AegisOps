from fastapi.testclient import TestClient

from app.main import app


def test_request_id_is_returned():
    with TestClient(app) as client:
        response = client.get(
            "/health",
            headers={
                "X-Request-ID": "test-request-123",
            },
        )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "test-request-123"


def test_metrics_endpoint():
    with TestClient(app) as client:
        client.get("/health")
        response = client.get("/metrics")

    assert response.status_code == 200
    assert "aegisops_http_requests_total" in response.text
    assert "aegisops_http_request_duration_seconds" in response.text
    assert "aegisops_http_requests_in_progress" in response.text