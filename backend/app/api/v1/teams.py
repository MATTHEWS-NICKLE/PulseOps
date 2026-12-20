import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.database.session import get_db
from app.models import AuditLog, Team, User
from app.schemas.auth import TeamCreate, TeamOut, UserOut, UserUpdateRole
from app.services.audit import record_audit_log

router = APIRouter(tags=["Teams & Administration"])


@router.get("/users", response_model=list[UserOut])
def list_users(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list(db.scalars(select(User).order_by(User.full_name)))


@router.patch("/users/{user_id}/role", response_model=UserOut)
def update_user_role(
    user_id: uuid.UUID,
    payload: UserUpdateRole,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    target.role = payload.role
    record_audit_log(
        db,
        actor_id=current_user.id,
        action="user.role_updated",
        resource_type="user",
        resource_id=str(target.id),
        details={"new_role": payload.role},
    )
    db.commit()
    db.refresh(target)
    return target


@router.get("/teams", response_model=list[TeamOut])
def list_teams(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list(db.scalars(select(Team).order_by(Team.name)))


@router.post("/teams", response_model=TeamOut, status_code=status.HTTP_201_CREATED)
def create_team(
    payload: TeamCreate,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    existing = db.scalar(select(Team).where(Team.name == payload.name.strip()))
    if existing:
        raise HTTPException(status_code=409, detail="Team name already exists")
    team = Team(
        name=payload.name.strip(),
        description=payload.description,
        on_call_email=payload.on_call_email,
    )
    db.add(team)
    db.commit()
    db.refresh(team)
    return team


@router.get("/audit-logs")
def list_audit_logs(
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    return list(db.scalars(select(AuditLog).order_by(desc(AuditLog.created_at)).limit(100)))
