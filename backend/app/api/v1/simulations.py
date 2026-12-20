import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.database.session import get_db
from app.models import Simulation, User
from app.schemas.simulation import SimulationOut, SimulationStartRequest
from app.services.audit import record_audit_log
from app.services.simulation_service import start_simulation, stop_simulation

router = APIRouter(prefix="/simulations", tags=["Failure Simulation Engine"])


@router.get("", response_model=list[SimulationOut])
def list_simulations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list(db.scalars(select(Simulation).order_by(desc(Simulation.started_at)).limit(50)))


@router.post("/start", response_model=SimulationOut, status_code=status.HTTP_201_CREATED)
def start_simulation_endpoint(
    payload: SimulationStartRequest,
    current_user: User = Depends(require_roles("admin", "engineer")),
    db: Session = Depends(get_db),
):
    try:
        sim = start_simulation(
            db,
            scenario=payload.scenario,
            target_service_slug=payload.target_service_slug,
            intensity=payload.intensity,
            duration_seconds=payload.duration_seconds,
            started_by_id=current_user.id,
        )
        record_audit_log(
            db,
            actor_id=current_user.id,
            action="simulation.started",
            resource_type="simulation",
            resource_id=str(sim.id),
            details={"scenario": payload.scenario, "intensity": payload.intensity},
        )
        db.commit()
        return sim
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/{simulation_id}/stop", response_model=SimulationOut)
def stop_simulation_endpoint(
    simulation_id: uuid.UUID,
    current_user: User = Depends(require_roles("admin", "engineer")),
    db: Session = Depends(get_db),
):
    try:
        sim = stop_simulation(db, simulation_id)
        record_audit_log(
            db,
            actor_id=current_user.id,
            action="simulation.stopped",
            resource_type="simulation",
            resource_id=str(sim.id),
        )
        db.commit()
        return sim
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
