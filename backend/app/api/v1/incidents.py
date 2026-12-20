from datetime import datetime, timezone
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.models import (
    Incident,
    IncidentAssignment,
    IncidentComment,
    IncidentEvent,
    Service,
    User,
)
from app.database.session import get_db
from app.root_cause.engine import analyze_incident_root_cause
from app.schemas.common import PaginatedResponse
from app.schemas.incident import (
    IncidentAssign,
    IncidentCommentCreate,
    IncidentCommentOut,
    IncidentCreate,
    IncidentDetailOut,
    IncidentEventOut,
    IncidentOut,
    IncidentUpdate,
)
from app.services.audit import record_audit_log
from app.services.websocket_manager import ws_manager

router = APIRouter(prefix="/incidents", tags=["Incidents"])


def _to_detail(db: Session, inc: Incident) -> IncidentDetailOut:
    users_by_id = {u.id: u.full_name for u in db.scalars(select(User))}
    src_svc = db.get(Service, inc.source_service_id) if inc.source_service_id else None
    comments_out = [
        IncidentCommentOut(
            id=c.id,
            incident_id=c.incident_id,
            author_id=c.author_id,
            author_name=users_by_id.get(c.author_id, "System") if c.author_id else "System",
            body=c.body,
            is_internal=c.is_internal,
            created_at=c.created_at,
        )
        for c in inc.comments
    ]
    events_out = [IncidentEventOut.model_validate(e) for e in inc.events]
    base = IncidentOut.model_validate(inc).model_dump()
    return IncidentDetailOut(
        **base,
        events=events_out,
        comments=comments_out,
        source_service_name=src_svc.name if src_svc else None,
        assignee_name=users_by_id.get(inc.assigned_to_id) if inc.assigned_to_id else None,
    )


@router.get("", response_model=PaginatedResponse[IncidentOut])
def list_incidents(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    severity: Optional[str] = None,
    search: Optional[str] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Incident)
    count_stmt = select(func.count(Incident.id))
    if status_filter:
        stmt = stmt.where(Incident.status == status_filter)
        count_stmt = count_stmt.where(Incident.status == status_filter)
    if severity:
        stmt = stmt.where(Incident.severity == severity)
        count_stmt = count_stmt.where(Incident.severity == severity)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(Incident.title.ilike(pattern) | Incident.description.ilike(pattern))
        count_stmt = count_stmt.where(
            Incident.title.ilike(pattern) | Incident.description.ilike(pattern)
        )

    total = db.scalar(count_stmt) or 0
    items = list(
        db.scalars(
            stmt.order_by(desc(Incident.started_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return PaginatedResponse[IncidentOut](
        items=[IncidentOut.model_validate(i) for i in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=IncidentOut, status_code=status.HTTP_201_CREATED)
def create_incident(
    payload: IncidentCreate,
    current_user: User = Depends(require_roles("admin", "engineer")),
    db: Session = Depends(get_db),
):
    inc = Incident(
        title=payload.title,
        description=payload.description,
        severity=payload.severity,
        status="open",
        source_service_id=payload.source_service_id,
        affected_service_ids=payload.affected_service_ids,
        created_by_id=current_user.id,
    )
    db.add(inc)
    db.flush()
    db.add(
        IncidentEvent(
            incident_id=inc.id,
            actor_id=current_user.id,
            event_type="incident_created",
            summary=f"Incident manually created by {current_user.full_name}.",
        )
    )
    record_audit_log(
        db,
        actor_id=current_user.id,
        action="incident.created",
        resource_type="incident",
        resource_id=str(inc.id),
    )
    db.commit()
    db.refresh(inc)
    ws_manager.broadcast_sync(
        "incident_updated", {"id": str(inc.id), "status": inc.status, "severity": inc.severity}
    )
    return inc


@router.get("/{incident_id}", response_model=IncidentDetailOut)
def get_incident(
    incident_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    return _to_detail(db, inc)


@router.patch("/{incident_id}", response_model=IncidentDetailOut)
def update_incident(
    incident_id: uuid.UUID,
    payload: IncidentUpdate,
    current_user: User = Depends(require_roles("admin", "engineer")),
    db: Session = Depends(get_db),
):
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")

    now = datetime.now(timezone.utc)
    changes: list[str] = []
    if payload.title is not None:
        inc.title = payload.title
        changes.append("title updated")
    if payload.description is not None:
        inc.description = payload.description
        changes.append("description updated")
    if payload.severity is not None and payload.severity != inc.severity:
        changes.append(f"severity changed {inc.severity} -> {payload.severity}")
        inc.severity = payload.severity
    if payload.resolution_notes is not None:
        inc.resolution_notes = payload.resolution_notes
        changes.append("resolution notes updated")

    if payload.status is not None and payload.status != inc.status:
        old_status = inc.status
        inc.status = payload.status
        changes.append(f"status changed {old_status} -> {payload.status}")

        started = inc.started_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)

        if payload.status in ("investigating", "identified", "monitoring") and not inc.acknowledged_at:
            inc.acknowledged_at = now
            inc.time_to_acknowledge_seconds = max(0, int((now - started).total_seconds()))
        if payload.status == "resolved":
            if not inc.acknowledged_at:
                inc.acknowledged_at = now
                inc.time_to_acknowledge_seconds = max(0, int((now - started).total_seconds()))
            inc.resolved_at = now
            inc.time_to_resolve_seconds = max(0, int((now - started).total_seconds()))
        if payload.status == "closed":
            inc.closed_at = now

    if changes:
        db.add(
            IncidentEvent(
                incident_id=inc.id,
                actor_id=current_user.id,
                event_type="incident_updated",
                summary=f"{current_user.full_name}: " + "; ".join(changes),
            )
        )
        record_audit_log(
            db,
            actor_id=current_user.id,
            action="incident.updated",
            resource_type="incident",
            resource_id=str(inc.id),
            details={"changes": changes},
        )
    db.commit()
    db.refresh(inc)
    ws_manager.broadcast_sync(
        "incident_updated", {"id": str(inc.id), "status": inc.status, "severity": inc.severity}
    )
    return _to_detail(db, inc)


@router.post("/{incident_id}/assign", response_model=IncidentDetailOut)
def assign_incident(
    incident_id: uuid.UUID,
    payload: IncidentAssign,
    current_user: User = Depends(require_roles("admin", "engineer")),
    db: Session = Depends(get_db),
):
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    assignee = db.get(User, payload.assignee_id)
    if not assignee:
        raise HTTPException(status_code=404, detail="Assignee user not found")

    now = datetime.now(timezone.utc)
    inc.assigned_to_id = assignee.id
    if inc.status == "open":
        inc.status = "investigating"
        started = inc.started_at if inc.started_at.tzinfo else inc.started_at.replace(tzinfo=timezone.utc)
        inc.acknowledged_at = now
        inc.time_to_acknowledge_seconds = max(0, int((now - started).total_seconds()))

    db.add(
        IncidentAssignment(
            incident_id=inc.id,
            assignee_id=assignee.id,
            assigned_by_id=current_user.id,
            notes=payload.notes,
        )
    )
    db.add(
        IncidentEvent(
            incident_id=inc.id,
            actor_id=current_user.id,
            event_type="incident_assigned",
            summary=f"Assigned to {assignee.full_name} by {current_user.full_name}.",
        )
    )
    db.commit()
    db.refresh(inc)
    ws_manager.broadcast_sync(
        "incident_updated", {"id": str(inc.id), "status": inc.status, "assigned_to": str(assignee.id)}
    )
    return _to_detail(db, inc)


@router.post("/{incident_id}/comments", response_model=IncidentCommentOut, status_code=status.HTTP_201_CREATED)
def add_comment(
    incident_id: uuid.UUID,
    payload: IncidentCommentCreate,
    current_user: User = Depends(require_roles("admin", "engineer")),
    db: Session = Depends(get_db),
):
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")

    comment = IncidentComment(
        incident_id=inc.id,
        author_id=current_user.id,
        body=payload.body.strip(),
        is_internal=payload.is_internal,
    )
    db.add(comment)
    db.add(
        IncidentEvent(
            incident_id=inc.id,
            actor_id=current_user.id,
            event_type="comment_added",
            summary=f"{current_user.full_name} added an investigation note.",
        )
    )
    db.commit()
    db.refresh(comment)
    return IncidentCommentOut(
        id=comment.id,
        incident_id=comment.incident_id,
        author_id=comment.author_id,
        author_name=current_user.full_name,
        body=comment.body,
        is_internal=comment.is_internal,
        created_at=comment.created_at,
    )


@router.get("/{incident_id}/analysis")
def get_root_cause_analysis(
    incident_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")

    rca = analyze_incident_root_cause(db, inc)
    if rca["candidates"]:
        top = rca["candidates"][0]
        inc.source_service_id = uuid.UUID(top["service_id"])
        inc.probable_root_cause = top["hypothesis"]
        inc.root_cause_confidence = top["confidence_score"]
        inc.root_cause_analysis_json = rca
        db.commit()
    return rca
