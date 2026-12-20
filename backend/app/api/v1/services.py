import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.database.session import get_db
from app.models import LogEntry, Metric, Service, ServiceDependency, User
from app.schemas.service import (
    LogOut,
    MetricOut,
    ServiceDependencyCreate,
    ServiceDependencyOut,
    ServiceOut,
    ServiceThresholdUpdate,
)

router = APIRouter(tags=["Services & Dependencies"])


@router.get("/services", response_model=list[ServiceOut])
def list_services(
    health_status: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Service).order_by(Service.name)
    if health_status:
        stmt = stmt.where(Service.health_status == health_status)
    return list(db.scalars(stmt))


@router.get("/services/{service_id}", response_model=ServiceOut)
def get_service(
    service_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    svc = db.get(Service, service_id)
    if not svc:
        raise HTTPException(status_code=404, detail="Service not found")
    return svc


@router.patch("/services/{service_id}/thresholds", response_model=ServiceOut)
def update_service_thresholds(
    service_id: uuid.UUID,
    payload: ServiceThresholdUpdate,
    current_user: User = Depends(require_roles("admin", "engineer")),
    db: Session = Depends(get_db),
):
    svc = db.get(Service, service_id)
    if not svc:
        raise HTTPException(status_code=404, detail="Service not found")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(svc, field, val)
    db.commit()
    db.refresh(svc)
    return svc


@router.get("/services/{service_id}/metrics", response_model=list[MetricOut])
def get_service_metrics(
    service_id: uuid.UUID,
    hours: int = Query(default=6, ge=1, le=168),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    rows = list(
        db.scalars(
            select(Metric)
            .where(Metric.service_id == service_id, Metric.recorded_at >= cutoff)
            .order_by(desc(Metric.recorded_at))
            .limit(limit)
        )
    )
    rows.reverse()
    return rows


@router.get("/services/{service_id}/logs", response_model=list[LogOut])
def get_service_logs(
    service_id: uuid.UUID,
    level: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(LogEntry)
        .where(LogEntry.service_id == service_id)
        .order_by(desc(LogEntry.logged_at))
        .limit(limit)
    )
    if level:
        stmt = stmt.where(LogEntry.level == level.upper())
    return list(db.scalars(stmt))


@router.get("/services/{service_id}/dependencies", response_model=list[ServiceDependencyOut])
def get_service_dependencies(
    service_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list(
        db.scalars(
            select(ServiceDependency).where(
                (ServiceDependency.source_service_id == service_id)
                | (ServiceDependency.target_service_id == service_id)
            )
        )
    )


@router.get("/dependencies", response_model=list[ServiceDependencyOut])
def list_all_dependencies(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list(db.scalars(select(ServiceDependency)))


@router.post("/dependencies", response_model=ServiceDependencyOut, status_code=status.HTTP_201_CREATED)
def create_dependency(
    payload: ServiceDependencyCreate,
    current_user: User = Depends(require_roles("admin", "engineer")),
    db: Session = Depends(get_db),
):
    if payload.source_service_id == payload.target_service_id:
        raise HTTPException(status_code=400, detail="Service cannot depend on itself")
    existing = db.scalar(
        select(ServiceDependency).where(
            ServiceDependency.source_service_id == payload.source_service_id,
            ServiceDependency.target_service_id == payload.target_service_id,
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="Dependency already exists")
    dep = ServiceDependency(**payload.model_dump())
    db.add(dep)
    db.commit()
    db.refresh(dep)
    return dep


@router.delete("/dependencies/{dep_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dependency(
    dep_id: uuid.UUID,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    dep = db.get(ServiceDependency, dep_id)
    if not dep:
        raise HTTPException(status_code=404, detail="Dependency not found")
    db.delete(dep)
    db.commit()
