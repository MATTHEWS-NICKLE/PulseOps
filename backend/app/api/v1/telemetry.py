from datetime import datetime, timedelta, timezone
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles, verify_telemetry_api_key
from app.database.session import get_db
from app.models import LogEntry, Metric, Service, User
from app.schemas.service import (
    LogIngest,
    LogOut,
    MetricIngest,
    MetricOut,
    MetricsSummaryOut,
)
from app.services.telemetry_service import enforce_metric_retention, ingest_log, ingest_metric
from app.services.websocket_manager import ws_manager

router = APIRouter(tags=["Telemetry & Metrics"])


@router.post("/telemetry/metrics", response_model=MetricOut, status_code=status.HTTP_201_CREATED)
def post_metric(
    payload: MetricIngest,
    _auth: None = Depends(verify_telemetry_api_key),
    db: Session = Depends(get_db),
):
    try:
        metric = ingest_metric(db, payload)
        ws_manager.broadcast_sync(
            "telemetry_update",
            {
                "service_id": str(metric.service_id),
                "service_slug": payload.service_slug,
                "p95_latency_ms": metric.p95_latency_ms,
                "error_rate_pct": metric.error_rate_pct,
                "recorded_at": metric.recorded_at.isoformat(),
            },
        )
        return metric
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/telemetry/logs", response_model=LogOut, status_code=status.HTTP_201_CREATED)
def post_log(
    payload: LogIngest,
    _auth: None = Depends(verify_telemetry_api_key),
    db: Session = Depends(get_db),
):
    try:
        return ingest_log(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/metrics", response_model=list[MetricOut])
def list_metrics(
    service_id: Optional[uuid.UUID] = None,
    hours: int = Query(default=6, ge=1, le=168),
    limit: int = Query(default=150, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    stmt = select(Metric).where(Metric.recorded_at >= cutoff)
    if service_id:
        stmt = stmt.where(Metric.service_id == service_id)
    rows = list(db.scalars(stmt.order_by(desc(Metric.recorded_at)).limit(limit)))
    rows.reverse()
    return rows


@router.get("/metrics/summary", response_model=MetricsSummaryOut)
def get_metrics_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    services = list(db.scalars(select(Service)))
    latest_metrics: list[Metric] = []
    for svc in services:
        m = db.scalar(
            select(Metric)
            .where(Metric.service_id == svc.id)
            .order_by(desc(Metric.recorded_at))
            .limit(1)
        )
        if m:
            latest_metrics.append(m)

    total = len(services)
    healthy = sum(1 for s in services if s.health_status == "healthy")
    degraded = sum(1 for s in services if s.health_status == "degraded")
    down = sum(1 for s in services if s.health_status == "down")

    n = max(len(latest_metrics), 1)
    return MetricsSummaryOut(
        total_services=total,
        healthy_services=healthy,
        degraded_services=degraded,
        down_services=down,
        total_requests=sum(m.request_count for m in latest_metrics),
        avg_error_rate_pct=round(sum(m.error_rate_pct for m in latest_metrics) / n, 2),
        avg_p95_latency_ms=round(sum(m.p95_latency_ms for m in latest_metrics) / n, 2),
        avg_cpu_usage_pct=round(sum(m.cpu_usage_pct for m in latest_metrics) / n, 2),
        avg_memory_usage_pct=round(sum(m.memory_usage_pct for m in latest_metrics) / n, 2),
    )


@router.get("/logs", response_model=list[LogOut])
def list_logs(
    service_id: Optional[uuid.UUID] = None,
    level: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=300),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(LogEntry).order_by(desc(LogEntry.logged_at)).limit(limit)
    if service_id:
        stmt = stmt.where(LogEntry.service_id == service_id)
    if level:
        stmt = stmt.where(LogEntry.level == level.upper())
    return list(db.scalars(stmt))


@router.post("/telemetry/retention/cleanup")
def trigger_retention_cleanup(
    retention_days: Optional[int] = Query(default=None, ge=1, le=365),
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    deleted = enforce_metric_retention(db, retention_days=retention_days)
    return {"deleted_records": deleted}
