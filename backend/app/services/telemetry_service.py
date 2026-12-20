from datetime import datetime, timedelta, timezone
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import LogEntry, Metric, Service
from app.schemas.service import LogIngest, MetricIngest
from app.telemetry.prometheus_metrics import (
    PULSEOPS_INGESTED_METRICS,
    PULSEOPS_SERVICE_ERROR_RATE,
    PULSEOPS_SERVICE_LATENCY_P95,
)


def compute_health_status(service: Service, metric: Metric) -> str:
    if metric.availability_pct < 50.0 or metric.error_rate_pct >= max(25.0, service.error_rate_threshold_pct * 4):
        return "down"
    if (
        metric.p95_latency_ms > service.latency_threshold_ms
        or metric.error_rate_pct > service.error_rate_threshold_pct
        or metric.cpu_usage_pct > service.cpu_threshold_pct
        or metric.memory_usage_pct > service.memory_threshold_pct
        or metric.availability_pct < 99.0
    ):
        return "degraded"
    return "healthy"


def ingest_metric(db: Session, payload: MetricIngest) -> Metric:
    service = db.scalar(select(Service).where(Service.slug == payload.service_slug))
    if not service:
        raise ValueError(f"Unknown service slug: {payload.service_slug}")

    recorded_at = payload.recorded_at or datetime.now(timezone.utc)
    metric = Metric(
        service_id=service.id,
        recorded_at=recorded_at,
        request_count=payload.request_count,
        success_rate=payload.success_rate,
        error_4xx_count=payload.error_4xx_count,
        error_5xx_count=payload.error_5xx_count,
        error_rate_pct=payload.error_rate_pct,
        avg_response_time_ms=payload.avg_response_time_ms,
        p50_latency_ms=payload.p50_latency_ms,
        p95_latency_ms=payload.p95_latency_ms,
        p99_latency_ms=payload.p99_latency_ms,
        cpu_usage_pct=payload.cpu_usage_pct,
        memory_usage_pct=payload.memory_usage_pct,
        db_response_time_ms=payload.db_response_time_ms,
        availability_pct=payload.availability_pct,
    )
    db.add(metric)
    service.health_status = compute_health_status(service, metric)

    PULSEOPS_INGESTED_METRICS.labels(service_slug=service.slug).inc()
    PULSEOPS_SERVICE_LATENCY_P95.labels(service_slug=service.slug).set(metric.p95_latency_ms)
    PULSEOPS_SERVICE_ERROR_RATE.labels(service_slug=service.slug).set(metric.error_rate_pct)

    db.commit()
    db.refresh(metric)
    return metric


def ingest_log(db: Session, payload: LogIngest) -> LogEntry:
    service = db.scalar(select(Service).where(Service.slug == payload.service_slug))
    if not service:
        raise ValueError(f"Unknown service slug: {payload.service_slug}")

    entry = LogEntry(
        service_id=service.id,
        logged_at=payload.logged_at or datetime.now(timezone.utc),
        level=payload.level.upper(),
        message=payload.message,
        trace_id=payload.trace_id,
        endpoint=payload.endpoint,
        status_code=payload.status_code,
        latency_ms=payload.latency_ms,
        metadata_json=payload.metadata_json,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def enforce_metric_retention(db: Session, retention_days: int | None = None) -> int:
    settings = get_settings()
    days = retention_days or settings.METRIC_RETENTION_DAYS
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    res_m = db.execute(delete(Metric).where(Metric.recorded_at < cutoff))
    res_l = db.execute(delete(LogEntry).where(LogEntry.logged_at < cutoff))
    db.commit()
    return (res_m.rowcount or 0) + (res_l.rowcount or 0)
