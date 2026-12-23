"""Prometheus metrics for the API: what the dashboards and alerts read.

The Grafana dashboard, alerts.yml and the Helm ServiceMonitor all query
`http_requests_total` and `http_request_duration_seconds`, but nothing exported
them, so every panel was empty and BackendDown could never clear. This module is
the missing half: an ASGI middleware that records them, and the text exposition
served at GET /metrics (see api/routes/prometheus.py).

Labels use the route *template* (`/runs/{run_id}`), never the raw path, so one
label value per route, not per URL: raw paths would let any caller create an
unbounded number of time series.
"""

from __future__ import annotations

import time
from typing import Any

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)

# Its own registry rather than the global default: create_app() runs more than once
# in the test suite, and the default registry refuses a second registration of the
# same metric name.
REGISTRY = CollectorRegistry()

HTTP_REQUESTS = Counter(
    "http_requests_total",
    "HTTP requests handled, by method, route template and status code.",
    ["method", "route", "status"],
    registry=REGISTRY,
)

HTTP_REQUEST_DURATION = Histogram(
    "http_request_duration_seconds",
    "Time to produce a response, by method and route template.",
    ["method", "route"],
    # Chat answers stream for seconds; health checks take milliseconds.
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0),
    registry=REGISTRY,
)

UNMATCHED_ROUTE = "unmatched"


def route_label(scope: dict[str, Any]) -> str:
    """The route template FastAPI matched, or a fixed label when none did."""
    route = scope.get("route")
    path = getattr(route, "path", None)
    if path:
        return str(path)
    if str(scope.get("path", "")).startswith("/ui"):
        return "/ui"
    return UNMATCHED_ROUTE


class PrometheusMiddleware:
    """Count and time every HTTP request. Plain ASGI, so streaming is unaffected."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        status = 500
        started = time.perf_counter()

        async def send_and_record_status(message: dict[str, Any]) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_and_record_status)
        finally:
            route = route_label(scope)
            method = scope.get("method", "")
            # The scrape itself would otherwise be most of the traffic.
            if not (route == "/metrics" and method == "GET"):
                HTTP_REQUESTS.labels(method, route, str(status)).inc()
                HTTP_REQUEST_DURATION.labels(method, route).observe(
                    time.perf_counter() - started
                )


def exposition() -> tuple[bytes, str]:
    """The current metrics in Prometheus text format, and its content type."""
    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST
