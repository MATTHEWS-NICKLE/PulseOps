from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from fastapi import Response

PULSEOPS_INGESTED_METRICS = Counter(
    "pulseops_ingested_metrics_total",
    "Total metric snapshots ingested into PulseOps",
    ["service_slug"],
)
PULSEOPS_ANOMALIES_DETECTED = Counter(
    "pulseops_anomalies_detected_total",
    "Total anomalies detected by detector type",
    ["detector_type", "severity"],
)
PULSEOPS_ACTIVE_INCIDENTS = Gauge(
    "pulseops_active_incidents",
    "Current count of non-resolved/non-closed incidents",
)
PULSEOPS_SERVICE_LATENCY_P95 = Gauge(
    "pulseops_service_p95_latency_ms",
    "Latest P95 latency per monitored service",
    ["service_slug"],
)
PULSEOPS_SERVICE_ERROR_RATE = Gauge(
    "pulseops_service_error_rate_pct",
    "Latest error rate percentage per monitored service",
    ["service_slug"],
)
PULSEOPS_HTTP_REQUEST_DURATION = Histogram(
    "pulseops_api_request_duration_seconds",
    "PulseOps backend API request duration",
    ["method", "path"],
)


def prometheus_metrics_response() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
