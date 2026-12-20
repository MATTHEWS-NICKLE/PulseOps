from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Alert, Incident, IncidentEvent, Service, ServiceDependency
from app.root_cause.engine import analyze_incident_root_cause
from app.telemetry.prometheus_metrics import PULSEOPS_ACTIVE_INCIDENTS

SEVERITY_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}


def _max_severity(severities: list[str]) -> str:
    if not severities:
        return "medium"
    return max(severities, key=lambda s: SEVERITY_RANK.get(s, 2))


def _build_adjacency(deps: list[ServiceDependency]) -> dict[uuid.UUID, set[uuid.UUID]]:
    adj: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for d in deps:
        adj[d.source_service_id].add(d.target_service_id)
        adj[d.target_service_id].add(d.source_service_id)
    return adj


def _connected_groups(
    service_ids: set[uuid.UUID], adj: dict[uuid.UUID, set[uuid.UUID]]
) -> list[set[uuid.UUID]]:
    visited: set[uuid.UUID] = set()
    groups: list[set[uuid.UUID]] = []
    for sid in service_ids:
        if sid in visited:
            continue
        comp: set[uuid.UUID] = set()
        stack = [sid]
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            comp.add(cur)
            for nxt in adj.get(cur, set()):
                if nxt in service_ids and nxt not in visited:
                    stack.append(nxt)
        groups.append(comp)
    return groups


def correlate_alerts_into_incidents(db: Session) -> dict[str, Any]:
    """Group unassigned firing alerts within the correlation window into incidents."""
    settings = get_settings()
    window_start = datetime.now(timezone.utc) - timedelta(seconds=settings.CORRELATION_WINDOW_SECONDS)

    unassigned_alerts = list(
        db.scalars(
            select(Alert).where(
                Alert.status == "firing",
                Alert.incident_id.is_(None),
                Alert.triggered_at >= window_start,
            )
        )
    )
    if not unassigned_alerts:
        return {"correlated_alerts": 0, "incidents_created": 0, "incidents_updated": 0}

    deps = list(db.scalars(select(ServiceDependency)))
    adj = _build_adjacency(deps)
    services_by_id = {s.id: s for s in db.scalars(select(Service))}

    alert_service_ids = {a.service_id for a in unassigned_alerts}
    groups = _connected_groups(alert_service_ids, adj)

    active_incidents = list(
        db.scalars(
            select(Incident).where(
                Incident.status.in_(["open", "investigating", "identified", "monitoring"])
            )
        )
    )

    incidents_created = 0
    incidents_updated = 0

    for group_sids in groups:
        group_alerts = [a for a in unassigned_alerts if a.service_id in group_sids]
        group_sid_strs = sorted(str(s) for s in group_sids)

        # Check if an active incident already overlaps with any service in this dependency group
        matched_incident: Incident | None = None
        for inc in active_incidents:
            existing_sids = set(inc.affected_service_ids or [])
            if existing_sids.intersection(group_sid_strs):
                matched_incident = inc
                break

        if matched_incident:
            merged_sids = sorted(set(matched_incident.affected_service_ids or []).union(group_sid_strs))
            matched_incident.affected_service_ids = merged_sids
            matched_incident.severity = _max_severity(
                [matched_incident.severity] + [a.severity for a in group_alerts]
            )
            for a in group_alerts:
                a.incident_id = matched_incident.id
            db.add(
                IncidentEvent(
                    incident_id=matched_incident.id,
                    event_type="alerts_correlated",
                    summary=f"Correlated {len(group_alerts)} additional alert(s) into active incident.",
                    metadata_json={"alert_ids": [str(a.id) for a in group_alerts]},
                )
            )
            db.flush()
            rca = analyze_incident_root_cause(db, matched_incident)
            if rca["candidates"]:
                top = rca["candidates"][0]
                matched_incident.source_service_id = uuid.UUID(top["service_id"])
                matched_incident.probable_root_cause = top["hypothesis"]
                matched_incident.root_cause_confidence = top["confidence_score"]
                matched_incident.root_cause_analysis_json = rca
            incidents_updated += 1
        else:
            severities = [a.severity for a in group_alerts]
            inc_severity = _max_severity(severities)
            if len(group_sids) >= 3 and inc_severity == "medium":
                inc_severity = "high"

            svc_names = [services_by_id[s].name for s in group_sids if s in services_by_id]
            title = (
                f"Correlated Service Degradation: {', '.join(svc_names[:3])}"
                if len(svc_names) > 1
                else f"Service Anomaly Detected: {svc_names[0] if svc_names else 'Unknown'}"
            )
            earliest = min(a.triggered_at for a in group_alerts)
            inc = Incident(
                title=title,
                description=(
                    f"Automatically correlated {len(group_alerts)} alert(s) across "
                    f"{len(group_sids)} service(s) within a {settings.CORRELATION_WINDOW_SECONDS}s window."
                ),
                status="open",
                severity=inc_severity,
                affected_service_ids=group_sid_strs,
                correlation_key=":".join(group_sid_strs[:3]),
                started_at=earliest,
            )
            db.add(inc)
            db.flush()
            for a in group_alerts:
                a.incident_id = inc.id
            db.add(
                IncidentEvent(
                    incident_id=inc.id,
                    event_type="incident_created",
                    summary=f"Incident created from {len(group_alerts)} correlated alert(s).",
                    metadata_json={"affected_services": svc_names},
                )
            )
            db.flush()
            rca = analyze_incident_root_cause(db, inc)
            if rca["candidates"]:
                top = rca["candidates"][0]
                inc.source_service_id = uuid.UUID(top["service_id"])
                inc.probable_root_cause = top["hypothesis"]
                inc.root_cause_confidence = top["confidence_score"]
                inc.root_cause_analysis_json = rca
            active_incidents.append(inc)
            incidents_created += 1

    active_count = len(
        list(
            db.scalars(
                select(Incident.id).where(
                    Incident.status.in_(["open", "investigating", "identified", "monitoring"])
                )
            )
        )
    )
    PULSEOPS_ACTIVE_INCIDENTS.set(active_count)
    db.commit()

    return {
        "correlated_alerts": len(unassigned_alerts),
        "incidents_created": incidents_created,
        "incidents_updated": incidents_updated,
    }
