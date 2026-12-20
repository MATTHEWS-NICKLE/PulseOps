import random
import uuid
from datetime import datetime, timezone
from typing import Optional

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.correlation.engine import correlate_alerts_into_incidents
from app.detection.engine import run_detection_cycle
from app.models import Service, Simulation, SimulationEvent
from app.schemas.service import LogIngest, MetricIngest
from app.services.telemetry_service import ingest_log, ingest_metric
from app.services.websocket_manager import ws_manager

SCENARIO_DEFAULTS = {
    "payment_service_failure": {
        "default_slug": "payment-service",
        "error_rate_pct": 42.0,
        "added_latency_ms": 280.0,
        "db_latency_ms": 40.0,
        "memory_pressure_mb": 0,
        "timeout_probability_pct": 0.0,
        "log_msg": "Payment gateway authorization failed: upstream 503 Service Unavailable",
    },
    "database_latency": {
        "default_slug": "postgresql",
        "error_rate_pct": 8.0,
        "added_latency_ms": 120.0,
        "db_latency_ms": 650.0,
        "memory_pressure_mb": 0,
        "timeout_probability_pct": 5.0,
        "log_msg": "PostgreSQL query execution exceeded 600ms lock wait threshold",
    },
    "high_traffic": {
        "default_slug": "user-service",
        "error_rate_pct": 6.5,
        "added_latency_ms": 320.0,
        "db_latency_ms": 60.0,
        "memory_pressure_mb": 16,
        "timeout_probability_pct": 2.0,
        "log_msg": "High ingress traffic spike: worker pool saturation at 89%",
    },
    "network_timeout": {
        "default_slug": "order-service",
        "error_rate_pct": 22.0,
        "added_latency_ms": 950.0,
        "db_latency_ms": 25.0,
        "memory_pressure_mb": 0,
        "timeout_probability_pct": 35.0,
        "log_msg": "Inter-service RPC timeout calling downstream payment-service",
    },
    "memory_pressure": {
        "default_slug": "payment-service",
        "error_rate_pct": 4.0,
        "added_latency_ms": 160.0,
        "db_latency_ms": 20.0,
        "memory_pressure_mb": 48,
        "timeout_probability_pct": 0.0,
        "log_msg": "Heap memory utilization crossed 88% threshold under bounded test load",
    },
    "error_rate_spike": {
        "default_slug": "order-service",
        "error_rate_pct": 32.0,
        "added_latency_ms": 140.0,
        "db_latency_ms": 20.0,
        "memory_pressure_mb": 0,
        "timeout_probability_pct": 0.0,
        "log_msg": "Unhandled exception rate spike in order validation pipeline",
    },
}


def _try_push_fault_to_service(base_url: Optional[str], payload: dict, duration_seconds: int) -> bool:
    if not base_url:
        return False
    try:
        with httpx.Client(timeout=1.5) as client:
            resp = client.post(
                f"{base_url.rstrip('/')}/fault/inject",
                params={"duration_seconds": duration_seconds},
                json=payload,
            )
            return resp.status_code < 400
    except Exception:
        return False


def _try_clear_fault_on_service(base_url: Optional[str]) -> None:
    if not base_url:
        return
    try:
        with httpx.Client(timeout=1.5) as client:
            client.post(f"{base_url.rstrip('/')}/fault/clear")
    except Exception:
        pass


def start_simulation(
    db: Session,
    *,
    scenario: str,
    target_service_slug: Optional[str],
    intensity: int,
    duration_seconds: int,
    started_by_id: Optional[uuid.UUID],
) -> Simulation:
    cfg = SCENARIO_DEFAULTS[scenario]
    slug = target_service_slug or cfg["default_slug"]
    target_service = db.scalar(select(Service).where(Service.slug == slug))
    if not target_service:
        raise ValueError(f"Target service '{slug}' not found")

    scale = intensity / 6.0
    fault_payload = {
        "scenario": scenario,
        "error_rate_pct": min(95.0, round(cfg["error_rate_pct"] * scale, 2)),
        "added_latency_ms": min(5000.0, round(cfg["added_latency_ms"] * scale, 2)),
        "db_latency_ms": min(5000.0, round(cfg["db_latency_ms"] * scale, 2)),
        "memory_pressure_mb": min(64, int(cfg["memory_pressure_mb"] * scale)),
        "timeout_probability_pct": min(90.0, round(cfg["timeout_probability_pct"] * scale, 2)),
    }

    sim = Simulation(
        scenario=scenario,
        target_service_id=target_service.id,
        status="running",
        intensity=intensity,
        duration_seconds=duration_seconds,
        started_by_id=started_by_id,
        parameters=fault_payload,
    )
    db.add(sim)
    db.flush()

    pushed = _try_push_fault_to_service(target_service.base_url, fault_payload, duration_seconds)
    db.add(
        SimulationEvent(
            simulation_id=sim.id,
            service_id=target_service.id,
            event_type="simulation_started",
            message=f"Started {scenario} on {target_service.name} (intensity={intensity}/10, remote_fault_injected={pushed}).",
            metric_impact=fault_payload,
        )
    )
    db.commit()
    db.refresh(sim)

    # Emit immediate realistic telemetry impact for target & upstream dependents
    emit_simulation_telemetry(db, sim, target_service, fault_payload, cfg["log_msg"])
    ws_manager.broadcast_sync(
        "simulation_updated",
        {"id": str(sim.id), "scenario": sim.scenario, "status": sim.status},
    )
    return sim


def emit_simulation_telemetry(
    db: Session,
    sim: Simulation,
    target_service: Service,
    fault_payload: dict,
    log_msg: str,
) -> None:
    err_pct = float(fault_payload.get("error_rate_pct", 0.0))
    added_lat = float(fault_payload.get("added_latency_ms", 0.0))
    db_lat = float(fault_payload.get("db_latency_ms", 0.0))
    mem_mb = int(fault_payload.get("memory_pressure_mb", 0))
    req_count = 260 if sim.scenario == "high_traffic" else 145
    err_5xx = int(req_count * (err_pct / 100.0))
    avg_lat = 85.0 + added_lat + db_lat

    ingest_metric(
        db,
        MetricIngest(
            service_slug=target_service.slug,
            request_count=req_count,
            success_rate=round(max(0.0, 100.0 - err_pct), 2),
            error_4xx_count=1,
            error_5xx_count=err_5xx,
            error_rate_pct=round(err_pct, 2),
            avg_response_time_ms=round(avg_lat, 2),
            p50_latency_ms=round(avg_lat * 0.9, 2),
            p95_latency_ms=round(avg_lat * 1.45, 2),
            p99_latency_ms=round(avg_lat * 1.8, 2),
            cpu_usage_pct=round(min(97.0, 35.0 + (sim.intensity * 5.2)), 2),
            memory_usage_pct=round(min(95.0, 44.0 + mem_mb * 0.9), 2),
            db_response_time_ms=round(18.0 + db_lat, 2),
            availability_pct=round(max(10.0, 100.0 - err_pct * 0.8), 2),
        ),
    )
    ingest_log(
        db,
        LogIngest(
            service_slug=target_service.slug,
            level="ERROR" if err_pct >= 10 else "WARN",
            message=log_msg,
            trace_id=f"sim-{str(sim.id)[:8]}",
            endpoint="/payments/charge" if "payment" in target_service.slug else "/orders",
            status_code=503 if err_pct >= 10 else 504,
            latency_ms=round(avg_lat, 2),
        ),
    )

    # Propagate secondary impact to upstream order-service if target is payment or postgresql
    if target_service.slug in ("payment-service", "postgresql", "inventory-service"):
        order_svc = db.scalar(select(Service).where(Service.slug == "order-service"))
        if order_svc:
            prop_err = round(min(60.0, err_pct * 0.55), 2)
            prop_lat = round(110.0 + (added_lat + db_lat) * 0.7, 2)
            ingest_metric(
                db,
                MetricIngest(
                    service_slug="order-service",
                    request_count=130,
                    success_rate=round(100.0 - prop_err, 2),
                    error_4xx_count=0,
                    error_5xx_count=int(130 * prop_err / 100.0),
                    error_rate_pct=prop_err,
                    avg_response_time_ms=prop_lat,
                    p50_latency_ms=round(prop_lat * 0.9, 2),
                    p95_latency_ms=round(prop_lat * 1.4, 2),
                    p99_latency_ms=round(prop_lat * 1.75, 2),
                    cpu_usage_pct=round(min(92.0, 38.0 + sim.intensity * 3.0), 2),
                    memory_usage_pct=48.5,
                    db_response_time_ms=22.0,
                    availability_pct=round(max(20.0, 100.0 - prop_err * 0.6), 2),
                ),
            )
            ingest_log(
                db,
                LogIngest(
                    service_slug="order-service",
                    level="ERROR" if prop_err >= 8 else "WARN",
                    message=f"Upstream propagation from {target_service.name}: dependency call degraded ({prop_lat:.0f}ms)",
                    trace_id=f"sim-{str(sim.id)[:8]}",
                    endpoint="/orders",
                    status_code=502 if prop_err >= 8 else 201,
                    latency_ms=prop_lat,
                ),
            )

    run_detection_cycle(db)
    correlate_alerts_into_incidents(db)


def stop_simulation(db: Session, simulation_id: uuid.UUID) -> Simulation:
    sim = db.get(Simulation, simulation_id)
    if not sim:
        raise ValueError("Simulation not found")

    if sim.target_service_id:
        svc = db.get(Service, sim.target_service_id)
        if svc:
            _try_clear_fault_on_service(svc.base_url)
            # Record recovery baseline metric
            ingest_metric(
                db,
                MetricIngest(
                    service_slug=svc.slug,
                    request_count=120,
                    success_rate=99.5,
                    error_4xx_count=1,
                    error_5xx_count=0,
                    error_rate_pct=0.5,
                    avg_response_time_ms=round(55.0 + random.uniform(2, 10), 2),
                    p50_latency_ms=50.0,
                    p95_latency_ms=82.0,
                    p99_latency_ms=105.0,
                    cpu_usage_pct=28.0,
                    memory_usage_pct=42.0,
                    db_response_time_ms=15.0,
                    availability_pct=100.0,
                ),
            )

    sim.status = "stopped"
    sim.ended_at = datetime.now(timezone.utc)
    db.add(
        SimulationEvent(
            simulation_id=sim.id,
            service_id=sim.target_service_id,
            event_type="simulation_stopped",
            message="Simulation stopped and service fault configuration cleared.",
        )
    )
    db.commit()
    db.refresh(sim)
    ws_manager.broadcast_sync(
        "simulation_updated",
        {"id": str(sim.id), "scenario": sim.scenario, "status": sim.status},
    )
    return sim
