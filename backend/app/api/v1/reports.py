import csv
import io
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import Incident, Metric, Service, User
from app.schemas.incident import IncidentOut

router = APIRouter(prefix="/reports", tags=["Reports & Analytics"])


@router.get("/summary")
def get_reports_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    incidents = list(db.scalars(select(Incident)))
    services = list(db.scalars(select(Service)))

    total_incidents = len(incidents)
    active_incidents = sum(
        1 for i in incidents if i.status in ("open", "investigating", "identified", "monitoring")
    )
    resolved_incidents = sum(1 for i in incidents if i.status in ("resolved", "closed"))
    critical_incidents = sum(1 for i in incidents if i.severity == "critical")

    tta_vals = [i.time_to_acknowledge_seconds for i in incidents if i.time_to_acknowledge_seconds is not None]
    ttr_vals = [i.time_to_resolve_seconds for i in incidents if i.time_to_resolve_seconds is not None]
    avg_tta = round(sum(tta_vals) / len(tta_vals), 1) if tta_vals else 0.0
    avg_ttr = round(sum(ttr_vals) / len(ttr_vals), 1) if ttr_vals else 0.0

    by_severity = {
        sev: sum(1 for i in incidents if i.severity == sev)
        for sev in ("critical", "high", "medium", "low")
    }
    by_status = {
        st: sum(1 for i in incidents if i.status == st)
        for st in ("open", "investigating", "identified", "monitoring", "resolved", "closed")
    }

    availability_by_service = []
    for svc in services:
        latest_m = db.scalar(
            select(Metric).where(Metric.service_id == svc.id).order_by(desc(Metric.recorded_at)).limit(1)
        )
        availability_by_service.append(
            {
                "service_id": str(svc.id),
                "service_name": svc.name,
                "health_status": svc.health_status,
                "availability_pct": latest_m.availability_pct if latest_m else 100.0,
            }
        )

    return {
        "total_incidents": total_incidents,
        "active_incidents": active_incidents,
        "resolved_incidents": resolved_incidents,
        "critical_incidents": critical_incidents,
        "avg_time_to_acknowledge_seconds": avg_tta,
        "avg_time_to_resolve_seconds": avg_ttr,
        "by_severity": by_severity,
        "by_status": by_status,
        "availability_by_service": availability_by_service,
    }


@router.get("/incidents", response_model=list[IncidentOut])
def get_historical_incidents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list(db.scalars(select(Incident).order_by(desc(Incident.started_at)).limit(100)))


@router.get("/export")
def export_incidents_csv(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    incidents = list(db.scalars(select(Incident).order_by(desc(Incident.started_at))))
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "ID",
            "Title",
            "Severity",
            "Status",
            "Started At",
            "Resolved At",
            "TTA (s)",
            "TTR (s)",
            "Probable Root Cause",
        ]
    )
    for inc in incidents:
        writer.writerow(
            [
                str(inc.id),
                inc.title,
                inc.severity,
                inc.status,
                inc.started_at.isoformat(),
                inc.resolved_at.isoformat() if inc.resolved_at else "",
                inc.time_to_acknowledge_seconds or "",
                inc.time_to_resolve_seconds or "",
                inc.probable_root_cause or "",
            ]
        )

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=pulseops-incidents-report.csv"},
    )
