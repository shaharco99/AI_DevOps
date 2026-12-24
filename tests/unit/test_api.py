"""Unit tests for API routes."""

import pytest
from fastapi.testclient import TestClient

from ai_devops_assistant.main import create_app


@pytest.fixture
def client():
    """Test client fixture."""
    app = create_app()
    return TestClient(app)


def test_health_endpoint(client):
    """Test health check endpoint."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "version" in data
    assert "timestamp" in data


def test_chat_endpoint_requires_message(client):
    """Test chat endpoint requires message."""
    response = client.post("/chat", json={})
    assert response.status_code == 422  # Validation error


def test_run_sql_endpoint_requires_query(client):
    """Test SQL endpoint requires query."""
    response = client.post("/run_sql", json={})
    assert response.status_code == 422  # Validation error


def test_analyze_logs_endpoint_requires_query(client):
    """Test log analysis endpoint requires query."""
    response = client.post("/analyze_logs", json={})
    assert response.status_code == 422  # Validation error


def test_metrics_endpoint_requires_query(client):
    """Test metrics endpoint requires query."""
    response = client.post("/metrics", json={})
    assert response.status_code == 422  # Validation error


def test_prometheus_metrics_are_exported(client):
    """The dashboards and alerts query these names; nothing used to export them."""
    client.get("/health")

    response = client.get("/metrics")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert 'http_requests_total{method="GET",route="/health",status="200"}' in response.text
    assert "http_request_duration_seconds_bucket" in response.text


def test_metrics_label_the_route_template_not_the_raw_path(client):
    """A raw path per label would let any caller create unbounded time series."""
    client.get("/no-such-page-12345")

    text = client.get("/metrics").text

    assert "no-such-page-12345" not in text
    assert 'route="unmatched"' in text


def test_the_scrape_does_not_count_itself(client):
    client.get("/metrics")
    text = client.get("/metrics").text
    # POST /metrics (the authenticated query route) is real traffic and is counted.
    assert 'method="GET",route="/metrics"' not in text
