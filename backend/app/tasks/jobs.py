from datetime import datetime, timedelta, timezone
from sqlalchemy import select

from app.correlation.engine import correlate_alerts_into_incidents
from app.database.session import SessionLocal
from app.detection.engine import run_detection_cycle
from app.models import Simulation
from app.services.simulation_service import stop_simulation
from app.services.telemetry_service import enforce_metric_retention
from app.tasks.celery_app import celery_app


@celery_app.task(name="app.tasks.jobs.collect_and_detect_task")
def collect_and_detect_task() -> dict:
    with SessionLocal() as db:
        # Auto-expire any simulation past its duration_seconds
        running_sims = list(db.scalars(select(Simulation).where(Simulation.status == "running")))
        now = datetime.now(timezone.utc)
        for sim in running_sims:
            if sim.started_at + timedelta(seconds=sim.duration_seconds) <= now:
                stop_simulation(db, sim.id)

        det = run_detection_cycle(db)
        corr = correlate_alerts_into_incidents(db)
        return {"detection": det, "correlation": corr}


@celery_app.task(name="app.tasks.jobs.cleanup_old_telemetry_task")
def cleanup_old_telemetry_task() -> dict:
    with SessionLocal() as db:
        deleted = enforce_metric_retention(db)
        return {"deleted_records": deleted}
