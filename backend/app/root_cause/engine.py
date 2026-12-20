from datetime import timedelta
from typing import Any
import uuid

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models import (
    Alert,
    AnomalyRecord,
    Incident,
    LogEntry,
    Metric,
    Service,
    ServiceDependency,
    Simulation,
)

PROPAGATION_MARKERS = (
    "upstream propagation from",
    "dependency failure",
    "dependency call degraded",
    "upstream request timeout",
    "inter-service rpc timeout",
    "order service failed",
    "payment dependency failure",
    "inventory dependency failure",
)

ORIGIN_FAILURE_MARKERS = (
    "simulated internal error",
    "authorization failed",
    "query execution exceeded",
    "lock wait threshold",
    "worker pool saturation",
    "heap memory utilization",
    "exception rate spike",
    "service unavailable",
)


def _is_propagation_log(msg_lower: str, status_code: int | None) -> bool:
    if any(marker in msg_lower for marker in PROPAGATION_MARKERS):
        return True
    if status_code == 502:
        return True
    return False


def _is_origin_failure_log(msg_lower: str, status_code: int | None) -> bool:
    if any(marker in msg_lower for marker in ORIGIN_FAILURE_MARKERS):
        return True
    if status_code in (500, 503) and not _is_propagation_log(msg_lower, status_code):
        return True
    return False


def analyze_incident_root_cause(db: Session, incident: Incident) -> dict[str, Any]:
    """Deterministic, dependency-aware, evidence-based root cause candidate ranking engine."""
    affected_ids = {uuid.UUID(s) for s in (incident.affected_service_ids or [])}
    deps = list(db.scalars(select(ServiceDependency)))

    # Directed dependency graph: source_service_id -> depends on -> target_service_id
    downstream_map: dict[uuid.UUID, set[uuid.UUID]] = {}
    for d in deps:
        downstream_map.setdefault(d.source_service_id, set()).add(d.target_service_id)

    # Expand candidate_ids transitively along downstream dependencies from affected_ids
    candidate_ids = set(affected_ids)
    queue = list(affected_ids)
    while queue:
        cur = queue.pop(0)
        for tgt in downstream_map.get(cur, set()):
            if tgt not in candidate_ids:
                candidate_ids.add(tgt)
                queue.append(tgt)

    services_by_id = {s.id: s for s in db.scalars(select(Service)) if s.id in candidate_ids}
    window_start = incident.started_at - timedelta(minutes=15)

    alerts = list(
        db.scalars(
            select(Alert).where(
                (Alert.incident_id == incident.id) | (Alert.triggered_at >= window_start)
            )
        )
    )
    anomalies = list(
        db.scalars(
            select(AnomalyRecord).where(
                AnomalyRecord.service_id.in_(candidate_ids),
                AnomalyRecord.detected_at >= window_start,
            )
        )
    )
    logs = list(
        db.scalars(
            select(LogEntry)
            .where(
                LogEntry.service_id.in_(candidate_ids),
                LogEntry.logged_at >= window_start,
                LogEntry.level.in_(["ERROR", "WARN"]),
            )
            .order_by(desc(LogEntry.logged_at))
            .limit(60)
        )
    )

    # Check for simulations overlapping the incident window (supporting evidence only)
    overlapping_sims = list(
        db.scalars(
            select(Simulation)
            .where(Simulation.started_at <= incident.started_at + timedelta(minutes=15))
            .order_by(desc(Simulation.started_at))
            .limit(10)
        )
    )
    active_window_sims = [
        sim
        for sim in overlapping_sims
        if sim.ended_at is None or sim.ended_at >= window_start
    ]

    earliest_ts = min((a.detected_at for a in anomalies), default=incident.started_at)
    anomalous_service_ids = {a.service_id for a in anomalies}

    # Pre-fetch latest metric per candidate and identify unhealthy/anomalous services
    latest_metrics: dict[uuid.UUID, Metric | None] = {}
    unhealthy_or_anomalous: set[uuid.UUID] = set(anomalous_service_ids)
    for sid, svc in services_by_id.items():
        m = db.scalar(
            select(Metric)
            .where(Metric.service_id == sid)
            .order_by(desc(Metric.recorded_at))
            .limit(1)
        )
        latest_metrics[sid] = m
        if svc.health_status in ("degraded", "down"):
            unhealthy_or_anomalous.add(sid)
        elif m and (
            m.error_rate_pct > svc.error_rate_threshold_pct
            or m.p95_latency_ms > svc.latency_threshold_ms
            or m.db_response_time_ms > 120.0
        ):
            unhealthy_or_anomalous.add(sid)

    candidates: list[dict[str, Any]] = []
    for sid, svc in services_by_id.items():
        svc_anomalies = [a for a in anomalies if a.service_id == sid]
        svc_alerts = [a for a in alerts if a.service_id == sid]
        svc_logs = [lg for lg in logs if lg.service_id == sid]
        latest_metric = latest_metrics.get(sid)

        score_breakdown = {
            "temporal_precedence": 0.0,
            "dependency_direction": 0.0,
            "log_evidence": 0.0,
            "telemetry_severity": 0.0,
            "simulation_correlation": 0.0,
        }
        observations: list[str] = []

        # 1. Dependency direction: distinguish root dependencies from propagated consumers
        affected_dependents = [
            services_by_id[src].name
            for src in affected_ids
            if src != sid and sid in downstream_map.get(src, set()) and src in services_by_id
        ]
        failing_dependencies = [
            services_by_id[tgt].name
            for tgt in downstream_map.get(sid, set())
            if tgt in unhealthy_or_anomalous and tgt in services_by_id
        ]

        if affected_dependents and not failing_dependencies:
            score_breakdown["dependency_direction"] = 0.25
            observations.append(
                f"Leaf failing dependency: {len(affected_dependents)} affected consumer(s) "
                f"({', '.join(affected_dependents)}) depend on {svc.name}, and none of {svc.name}'s own dependencies are failing."
            )
        elif failing_dependencies:
            # Propagated consumer penalty: its own downstream dependency is failing
            score_breakdown["dependency_direction"] = -0.25
            observations.append(
                f"Propagated impact: {svc.name} depends on unhealthy downstream service(s) "
                f"({', '.join(failing_dependencies)})."
            )
        else:
            score_breakdown["dependency_direction"] = 0.08
            observations.append(
                f"Standalone or edge service in the impacted topology ({svc.name})."
            )

        # 2. Temporal precedence (max 0.25)
        if svc_anomalies:
            svc_first = min(a.detected_at for a in svc_anomalies)
            delta_s = abs((svc_first - earliest_ts).total_seconds())
            if delta_s <= 15:
                temp_pts = 0.15 if failing_dependencies else 0.25
                score_breakdown["temporal_precedence"] = temp_pts
                observations.append(
                    f"Earliest anomaly window trigger on {svc.name} at {svc_first.isoformat()}."
                )
            elif delta_s <= 90:
                score_breakdown["temporal_precedence"] = 0.12
                observations.append(
                    f"Anomaly detected on {svc.name} {int(delta_s)}s after initial trigger."
                )

        # 3. Log evidence correlation (max 0.25)
        error_logs = [lg for lg in svc_logs if lg.level == "ERROR"]
        origin_logs = [
            lg for lg in svc_logs if _is_origin_failure_log(lg.message.lower(), lg.status_code)
        ]
        prop_logs = [
            lg for lg in svc_logs if _is_propagation_log(lg.message.lower(), lg.status_code)
        ]

        # Check if other services' propagation logs explicitly name this service
        referenced_by_consumers = [
            lg
            for lg in logs
            if lg.service_id != sid
            and _is_propagation_log(lg.message.lower(), lg.status_code)
            and (svc.name.lower() in lg.message.lower() or svc.slug.lower() in lg.message.lower())
        ]

        log_pts = 0.0
        if origin_logs:
            log_pts += min(0.20, 0.14 + 0.03 * (len(origin_logs) - 1))
            observations.append(
                f"Explicit origin failure log(s) on {svc.name}: \"{origin_logs[0].message}\"."
            )
        elif error_logs and not prop_logs:
            log_pts += min(0.12, 0.05 * len(error_logs))
            observations.append(
                f"{len(error_logs)} ERROR log event(s) recorded on {svc.name} during incident window."
            )
        elif prop_logs and not origin_logs:
            log_pts -= 0.05
            observations.append(
                f"Logs on {svc.name} indicate downstream dependency propagation: \"{prop_logs[0].message}\"."
            )

        if referenced_by_consumers:
            log_pts += 0.10
            observations.append(
                f"Consumer logs explicitly reference {svc.name} as the failing dependency."
            )
        score_breakdown["log_evidence"] = round(min(0.25, max(-0.05, log_pts)), 2)

        # 4. Telemetry severity (max 0.22)
        tel_pts = 0.0
        if latest_metric:
            if latest_metric.error_rate_pct > svc.error_rate_threshold_pct:
                tel_pts += 0.10 if latest_metric.error_rate_pct < svc.error_rate_threshold_pct * 2 else 0.12
                observations.append(
                    f"Error rate elevated at {latest_metric.error_rate_pct:.1f}% (threshold {svc.error_rate_threshold_pct:.1f}%)."
                )
            if latest_metric.p95_latency_ms > svc.latency_threshold_ms:
                tel_pts += 0.06
                observations.append(
                    f"P95 latency elevated at {latest_metric.p95_latency_ms:.1f}ms (threshold {svc.latency_threshold_ms:.1f}ms)."
                )
            if latest_metric.db_response_time_ms > 120.0:
                tel_pts += 0.06
                observations.append(
                    f"Database query latency elevated at {latest_metric.db_response_time_ms:.1f}ms."
                )
            if (
                latest_metric.cpu_usage_pct > svc.cpu_threshold_pct
                or latest_metric.memory_usage_pct > svc.memory_threshold_pct
            ):
                tel_pts += 0.06
                observations.append(
                    f"Resource saturation detected (CPU {latest_metric.cpu_usage_pct:.1f}%, Mem {latest_metric.memory_usage_pct:.1f}%)."
                )
        score_breakdown["telemetry_severity"] = round(min(0.22, tel_pts), 2)

        # 5. Simulation-aware supporting evidence (max 0.15, never unconditional)
        sim_pts = 0.0
        for sim in active_window_sims:
            if sim.target_service_id == sid:
                sim_pts = 0.15
                observations.append(
                    f"Correlated simulation '{sim.scenario}' (intensity {sim.intensity}/10) targeted {svc.name}."
                )
                break
        score_breakdown["simulation_correlation"] = sim_pts

        raw_score = sum(score_breakdown.values())
        confidence = round(max(0.05, min(0.98, raw_score)), 2)

        if failing_dependencies:
            role = "propagated_failure"
        elif confidence >= 0.55:
            role = "probable_root_cause"
        else:
            role = "secondary_candidate"

        if not observations:
            observations.append(
                f"{svc.name} is part of the impacted dependency graph; no direct fault telemetry yet."
            )

        if role == "propagated_failure":
            hypothesis = (
                f"Propagated impact on {svc.name}: downstream dependency "
                f"({', '.join(failing_dependencies)}) is failing."
            )
        elif confidence >= 0.60:
            hypothesis = f"Probable root cause in {svc.name}: {observations[0]}"
        else:
            hypothesis = f"Candidate root cause ({svc.name}, needs verification): {observations[0]}"

        candidates.append(
            {
                "service_id": str(sid),
                "service_name": svc.name,
                "service_slug": svc.slug,
                "confidence_score": confidence,
                "role": role,
                "score_breakdown": score_breakdown,
                "hypothesis": hypothesis,
                "supporting_observations": observations,
                "affected_dependents": affected_dependents,
                "failing_dependencies": failing_dependencies,
                "alert_count": len(svc_alerts),
                "error_log_count": len(error_logs),
            }
        )

    candidates.sort(key=lambda c: c["confidence_score"], reverse=True)
    top_candidate = candidates[0] if candidates else None
    downstream_affected = [
        {
            "service_id": c["service_id"],
            "service_name": c["service_name"],
            "service_slug": c["service_slug"],
            "confidence_score": c["confidence_score"],
            "failing_dependencies": c["failing_dependencies"],
            "reason": c["hypothesis"],
        }
        for c in candidates
        if c["role"] == "propagated_failure"
    ]

    suggested_steps = [
        "Inspect recent ERROR/WARN logs and trace IDs on the top-ranked root cause candidate.",
        "Verify downstream database query latency and connection pool saturation.",
        "Check whether an active simulation or recent deployment coincides with the first detected timestamp.",
    ]
    if top_candidate and top_candidate["confidence_score"] < 0.60:
        suggested_steps.insert(
            0,
            "Confidence is below 60% — review all ranked candidates before declaring confirmed root cause.",
        )

    return {
        "incident_id": str(incident.id),
        "first_detected_at": earliest_ts.isoformat(),
        "most_likely_root_cause": top_candidate,
        "downstream_affected_services": downstream_affected,
        "candidates": candidates,
        "related_logs": [
            {
                "id": str(lg.id),
                "service_id": str(lg.service_id),
                "level": lg.level,
                "message": lg.message,
                "endpoint": lg.endpoint,
                "status_code": lg.status_code,
                "logged_at": lg.logged_at.isoformat(),
            }
            for lg in logs[:15]
        ],
        "suggested_investigation_steps": suggested_steps,
    }
