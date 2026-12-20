from typing import Optional
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.correlation.engine import correlate_alerts_into_incidents
from app.database.session import get_db
from app.detection.engine import (
    evaluate_isolation_forest_benchmark,
    run_detection_cycle,
)
from app.models import Alert, AnomalyRecord, User
from app.schemas.incident import AnomalyRecordOut

router = APIRouter(tags=["Anomaly Detection & Alerts"])


@router.get("/anomalies", response_model=list[AnomalyRecordOut])
def list_anomalies(
    service_id: Optional[uuid.UUID] = None,
    detector_type: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=300),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(AnomalyRecord).order_by(desc(AnomalyRecord.detected_at)).limit(limit)
    if service_id:
        stmt = stmt.where(AnomalyRecord.service_id == service_id)
    if detector_type:
        stmt = stmt.where(AnomalyRecord.detector_type == detector_type)
    return list(db.scalars(stmt))


@router.get("/alerts")
def list_alerts(
    status: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=300),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Alert).order_by(desc(Alert.triggered_at)).limit(limit)
    if status:
        stmt = stmt.where(Alert.status == status)
    return list(db.scalars(stmt))


@router.post("/detection/run")
def trigger_detection_and_correlation(
    current_user: User = Depends(require_roles("admin", "engineer")),
    db: Session = Depends(get_db),
):
    det = run_detection_cycle(db)
    corr = correlate_alerts_into_incidents(db)
    return {"detection": det, "correlation": corr}


@router.get("/detection/benchmark")
def get_ml_benchmark(current_user: User = Depends(get_current_user)):
    return evaluate_isolation_forest_benchmark()
