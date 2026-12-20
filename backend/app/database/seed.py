import math
import random
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models import (
    LogEntry,
    Metric,
    NotificationPreference,
    Service,
    ServiceDependency,
    Team,
    TeamMember,
    User,
)


def seed_demo_data(db: Session) -> dict[str, int]:
    """Idempotently seed demo users, teams, services, dependencies, and baseline telemetry."""
    settings = get_settings()
    created_counts = {"users": 0, "teams": 0, "services": 0, "dependencies": 0, "metrics": 0}

    demo_users = []
    if settings.APP_ENV.lower() != "production" and settings.ENABLE_DEMO_SEED:
        import os

        demo_users = [
            {
                "email": "admin@pulseops.io",
                "full_name": "Maya Lin",
                "password": os.getenv("DEMO_ADMIN_PASSWORD", "PulseOpsAdmin!2026"),
                "role": "admin",
                "job_title": "Principal SRE Lead",
            },
            {
                "email": "engineer@pulseops.io",
                "full_name": "Alex Rivera",
                "password": os.getenv("DEMO_ENGINEER_PASSWORD", "PulseOpsEng!2026"),
                "role": "engineer",
                "job_title": "Senior Platform Engineer",
            },
            {
                "email": "viewer@pulseops.io",
                "full_name": "Jordan Patel",
                "password": os.getenv("DEMO_VIEWER_PASSWORD", "PulseOpsView!2026"),
                "role": "viewer",
                "job_title": "Product Operations Analyst",
            },
        ]

    users_by_email: dict[str, User] = {}
    for u_data in demo_users:
        existing = db.scalar(select(User).where(User.email == u_data["email"]))
        if not existing:
            user = User(
                email=u_data["email"],
                full_name=u_data["full_name"],
                hashed_password=hash_password(u_data["password"]),
                role=u_data["role"],
                job_title=u_data["job_title"],
                is_active=True,
            )
            db.add(user)
            db.flush()
            db.add(NotificationPreference(user_id=user.id))
            users_by_email[u_data["email"]] = user
            created_counts["users"] += 1
        else:
            users_by_email[u_data["email"]] = existing

    core_team = db.scalar(select(Team).where(Team.name == "Core Reliability"))
    if not core_team:
        core_team = Team(
            name="Core Reliability",
            description="Primary on-call and incident response team for checkout & core APIs.",
            on_call_email="oncall-core@pulseops.io",
        )
        db.add(core_team)
        db.flush()
        created_counts["teams"] += 1

        for email, t_role in [
            ("admin@pulseops.io", "lead"),
            ("engineer@pulseops.io", "responder"),
            ("viewer@pulseops.io", "observer"),
        ]:
            if email in users_by_email:
                db.add(
                    TeamMember(
                        team_id=core_team.id,
                        user_id=users_by_email[email].id,
                        team_role=t_role,
                    )
                )

    service_defs = [
        {
            "name": "User Service",
            "slug": "user-service",
            "service_type": "microservice",
            "description": "Handles user authentication, profiles, and checkout session initiation.",
            "base_url": settings.USER_SERVICE_URL,
            "owner_team": "Core Reliability",
            "latency_threshold_ms": 350.0,
            "error_rate_threshold_pct": 5.0,
        },
        {
            "name": "Order Service",
            "slug": "order-service",
            "service_type": "microservice",
            "description": "Orchestrates order creation, validation, payment, and inventory reservation.",
            "base_url": settings.ORDER_SERVICE_URL,
            "owner_team": "Core Reliability",
            "latency_threshold_ms": 450.0,
            "error_rate_threshold_pct": 5.0,
        },
        {
            "name": "Payment Service",
            "slug": "payment-service",
            "service_type": "microservice",
            "description": "Processes payment authorizations, captures, and ledger persistence.",
            "base_url": settings.PAYMENT_SERVICE_URL,
            "owner_team": "Payments Platform",
            "latency_threshold_ms": 400.0,
            "error_rate_threshold_pct": 4.0,
        },
        {
            "name": "Inventory Service",
            "slug": "inventory-service",
            "service_type": "microservice",
            "description": "Manages SKU stock levels, reservations, and warehouse allocations.",
            "base_url": settings.INVENTORY_SERVICE_URL,
            "owner_team": "Fulfillment Systems",
            "latency_threshold_ms": 350.0,
            "error_rate_threshold_pct": 5.0,
        },
        {
            "name": "PostgreSQL Primary",
            "slug": "postgresql",
            "service_type": "database",
            "description": "Primary relational datastore for payments and inventory transactions.",
            "base_url": None,
            "owner_team": "Data Infrastructure",
            "latency_threshold_ms": 150.0,
            "error_rate_threshold_pct": 2.0,
        },
    ]

    services_by_slug: dict[str, Service] = {}
    for s_def in service_defs:
        existing_svc = db.scalar(select(Service).where(Service.slug == s_def["slug"]))
        if not existing_svc:
            svc = Service(**s_def, health_status="healthy", is_monitored=True)
            db.add(svc)
            db.flush()
            services_by_slug[s_def["slug"]] = svc
            created_counts["services"] += 1
        else:
            services_by_slug[s_def["slug"]] = existing_svc

    dependency_edges = [
        ("user-service", "order-service", "http", "critical"),
        ("order-service", "payment-service", "http", "critical"),
        ("order-service", "inventory-service", "http", "high"),
        ("payment-service", "postgresql", "sql", "critical"),
        ("inventory-service", "postgresql", "sql", "critical"),
    ]
    for src_slug, tgt_slug, dep_type, crit in dependency_edges:
        src = services_by_slug[src_slug]
        tgt = services_by_slug[tgt_slug]
        exists = db.scalar(
            select(ServiceDependency).where(
                ServiceDependency.source_service_id == src.id,
                ServiceDependency.target_service_id == tgt.id,
            )
        )
        if not exists:
            db.add(
                ServiceDependency(
                    source_service_id=src.id,
                    target_service_id=tgt.id,
                    dependency_type=dep_type,
                    criticality=crit,
                )
            )
            created_counts["dependencies"] += 1

    # Seed baseline healthy time-series metrics if none exist yet
    existing_metric = db.scalar(select(Metric.id).limit(1))
    if not existing_metric:
        rng = random.Random(42)
        now = datetime.now(timezone.utc)
        for idx, (slug, svc) in enumerate(services_by_slug.items()):
            base_lat = 28.0 if slug == "postgresql" else 75.0 + idx * 12.0
            for step in range(24):
                ts = now - timedelta(minutes=(24 - step) * 5)
                wave = math.sin(step / 3.0 + idx) * 6.0
                avg_lat = max(12.0, base_lat + wave + rng.uniform(-4.0, 5.0))
                req_count = int(120 + rng.randint(-15, 25))
                err_4xx = rng.randint(0, 2)
                err_5xx = 0
                err_rate = round((err_4xx / max(req_count, 1)) * 100.0, 2)
                db.add(
                    Metric(
                        service_id=svc.id,
                        recorded_at=ts,
                        request_count=req_count,
                        success_rate=round(100.0 - err_rate, 2),
                        error_4xx_count=err_4xx,
                        error_5xx_count=err_5xx,
                        error_rate_pct=err_rate,
                        avg_response_time_ms=round(avg_lat, 2),
                        p50_latency_ms=round(avg_lat * 0.9, 2),
                        p95_latency_ms=round(avg_lat * 1.45, 2),
                        p99_latency_ms=round(avg_lat * 1.85, 2),
                        cpu_usage_pct=round(26.0 + idx * 4.0 + rng.uniform(-3.0, 4.0), 2),
                        memory_usage_pct=round(41.0 + idx * 3.0 + rng.uniform(-2.0, 3.0), 2),
                        db_response_time_ms=round(14.0 + rng.uniform(1.0, 7.0), 2),
                        availability_pct=100.0,
                    )
                )
                created_counts["metrics"] += 1

            db.add(
                LogEntry(
                    service_id=svc.id,
                    logged_at=now - timedelta(minutes=2),
                    level="INFO",
                    message=f"{svc.name} health check nominal; baseline telemetry active.",
                    endpoint="/health",
                    status_code=200,
                    latency_ms=round(base_lat * 0.4, 2),
                )
            )

    db.commit()
    return created_counts


if __name__ == "__main__":
    with SessionLocal() as session:
        result = seed_demo_data(session)
        print(f"Seed complete: {result}")
