from fastapi.testclient import TestClient

from app.main import app


def test_incident_console_and_static_files():
    with TestClient(app) as client:
        console_response = client.get(
            "/console"
        )

        assert console_response.status_code == 200
        assert "AegisOps Incident Console" in (
            console_response.text
        )

        css_response = client.get(
            "/static/styles.css"
        )

        assert css_response.status_code == 200
        assert ":root {" in css_response.text

        javascript_response = client.get(
            "/static/app.js"
        )

        assert javascript_response.status_code == 200
        assert "const state = {" in (
            javascript_response.text
        )