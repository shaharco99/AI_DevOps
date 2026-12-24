"""GET /metrics: the Prometheus scrape endpoint.

Deliberately unauthenticated, like /health: Prometheus scrapes it, and it holds
only request counts and latencies per route template. The operational detail
(token counts, model names, error text) stays behind auth under POST /metrics
and /metrics/ai/*. Restrict who can reach it with the NetworkPolicy, as the Helm
chart already does for the pod.
"""

from fastapi import APIRouter, Response

from ai_devops_assistant.observability.prometheus import exposition

router = APIRouter(tags=["monitoring"])


@router.get("/metrics", include_in_schema=False)
def prometheus_metrics() -> Response:
    body, content_type = exposition()
    return Response(content=body, media_type=content_type)
