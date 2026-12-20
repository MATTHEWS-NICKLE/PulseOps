import uuid
from typing import Optional

import httpx
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Incident, LogEntry, Metric, Service
from app.schemas.simulation import AssistantQueryResponse, AssistantReference


def _build_deterministic_response(
    db: Session,
    question: str,
    incident: Optional[Incident],
) -> AssistantQueryResponse:
    observed_facts: list[str] = []
    suggested_steps: list[str] = []
    references: list[AssistantReference] = []

    if incident is None:
        incident = db.scalar(select(Incident).order_by(desc(Incident.started_at)).limit(1))

    services_by_id = {s.id: s for s in db.scalars(select(Service))}

    if incident:
        references.append(
            AssistantReference(
                type="incident",
                id=str(incident.id),
                label=f"{incident.title} ({incident.status}, {incident.severity})",
            )
        )
        observed_facts.append(
            f"Incident '{incident.title}' is currently '{incident.status}' with '{incident.severity}' severity (started at {incident.started_at.isoformat()})."
        )
        if incident.probable_root_cause:
            conf_pct = int((incident.root_cause_confidence or 0.0) * 100)
            observed_facts.append(
                f"Root cause engine hypothesis ({conf_pct}% confidence): {incident.probable_root_cause}"
            )
        affected_names = [
            services_by_id[uuid.UUID(sid)].name
            for sid in (incident.affected_service_ids or [])
            if uuid.UUID(sid) in services_by_id
        ]
        if affected_names:
            observed_facts.append(f"Affected services: {', '.join(affected_names)}.")

        if incident.source_service_id and incident.source_service_id in services_by_id:
            src_svc = services_by_id[incident.source_service_id]
            references.append(
                AssistantReference(type="service", id=str(src_svc.id), label=src_svc.name)
            )
            latest_m = db.scalar(
                select(Metric)
                .where(Metric.service_id == src_svc.id)
                .order_by(desc(Metric.recorded_at))
                .limit(1)
            )
            if latest_m:
                observed_facts.append(
                    f"Latest telemetry for {src_svc.name}: P95={latest_m.p95_latency_ms:.1f}ms, Error Rate={latest_m.error_rate_pct:.1f}%, CPU={latest_m.cpu_usage_pct:.1f}%, Memory={latest_m.memory_usage_pct:.1f}%."
                )

        recent_logs = list(
            db.scalars(
                select(LogEntry)
                .where(LogEntry.level.in_(["ERROR", "WARN"]))
                .order_by(desc(LogEntry.logged_at))
                .limit(3)
            )
        )
        for lg in recent_logs:
            svc_name = services_by_id[lg.service_id].name if lg.service_id in services_by_id else "unknown"
            observed_facts.append(f"[{lg.level}] {svc_name}: {lg.message}")
            references.append(
                AssistantReference(type="log", id=str(lg.id), label=f"{svc_name} {lg.level} log")
            )

        historical_count = len(
            list(
                db.scalars(
                    select(Incident.id).where(
                        Incident.id != incident.id,
                        Incident.status.in_(["resolved", "closed"]),
                    )
                )
            )
        )
        observed_facts.append(
            f"Historical comparison: {historical_count} resolved/closed incident(s) stored in PulseOps."
        )

        suggested_steps = [
            "Verify the top-ranked root cause candidate's recent ERROR logs and trace IDs.",
            "Check downstream dependency health (PostgreSQL / Payment Service) for cascading timeouts.",
            "If triggered by a simulation in Simulation Lab, stop the active simulation and monitor recovery.",
            "Assign the incident to an on-call engineer and document findings in Investigation Notes.",
        ]
        answer = (
            f"Based on stored telemetry and incident records for '{incident.title}':\n\n"
            + "\n".join(f"- {fact}" for fact in observed_facts[:4])
            + "\n\nRecommended next steps:\n"
            + "\n".join(f"- {step}" for step in suggested_steps[:3])
        )
    else:
        degraded = [s.name for s in services_by_id.values() if s.health_status != "healthy"]
        observed_facts.append(
            f"No incidents are currently stored. Monitored services: {len(services_by_id)} ({len(degraded)} degraded/down)."
        )
        suggested_steps = [
            "Monitor service latency and error rates from the Overview Dashboard.",
            "Use Simulation Lab to trigger a controlled failure scenario and test incident correlation.",
        ]
        answer = (
            f"There are currently no recorded incidents in PulseOps. "
            f"All {len(services_by_id)} monitored services are tracked in real time."
        )

    return AssistantQueryResponse(
        answer=answer,
        mode="deterministic_fallback",
        observed_facts=observed_facts,
        suggested_steps=suggested_steps,
        references=references,
    )


def query_incident_assistant(
    db: Session,
    *,
    question: str,
    incident_id: Optional[uuid.UUID] = None,
) -> AssistantQueryResponse:
    settings = get_settings()
    incident = db.get(Incident, incident_id) if incident_id else None
    fallback = _build_deterministic_response(db, question, incident)

    if settings.LLM_PROVIDER == "fallback" or not settings.LLM_API_KEY:
        return fallback

    # Optional external LLM enrichment grounded strictly in observed_facts
    base_url = settings.LLM_BASE_URL or "https://api.openai.com/v1"
    system_prompt = (
        "You are PulseOps AI Incident Assistant. Answer ONLY using the provided observed facts. "
        "Never fabricate logs, metrics, or root causes. Distinguish observed facts from suggestions."
    )
    context_block = "\n".join(f"- {f}" for f in fallback.observed_facts)
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                f"{base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
                json={
                    "model": settings.LLM_MODEL,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {
                            "role": "user",
                            "content": f"Observed Facts:\n{context_block}\n\nQuestion: {question}",
                        },
                    ],
                    "temperature": 0.2,
                },
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            return AssistantQueryResponse(
                answer=content,
                mode="llm",
                observed_facts=fallback.observed_facts,
                suggested_steps=fallback.suggested_steps,
                references=fallback.references,
            )
    except Exception:
        return fallback
