from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database.seed import seed_demo_data
from app.database.session import Base
from app.models import (
    AnomalyRecord,
    Incident,
    LogEntry,
    Metric,
    Service,
    Simulation,
)
from app.root_cause.engine import analyze_incident_root_cause


@pytest.fixture()
def rca_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    with Session() as db:
        seed_demo_data(db)
        yield db


def _svc(db, slug: str) -> Service:
    return db.scalar(select(Service).where(Service.slug == slug))


def test_rca_payment_failure_ranks_payment_over_order(rca_db):
    now = datetime.now(timezone.utc)
    payment = _svc(rca_db, "payment-service")
    order = _svc(rca_db, "order-service")
    payment.health_status = "down"
    order.health_status = "degraded"

    sim = Simulation(
        scenario="payment_service_failure",
        target_service_id=payment.id,
        status="running",
        intensity=8,
        duration_seconds=120,
        started_at=now - timedelta(seconds=10),
    )
    rca_db.add(sim)

    rca_db.add_all(
        [
            Metric(
                service_id=payment.id,
                recorded_at=now,
                request_count=150,
                success_rate=50.0,
                error_4xx_count=0,
                error_5xx_count=75,
                error_rate_pct=50.0,
                avg_response_time_ms=420.0,
                p50_latency_ms=380.0,
                p95_latency_ms=610.0,
                p99_latency_ms=780.0,
                cpu_usage_pct=70.0,
                memory_usage_pct=45.0,
                db_response_time_ms=25.0,
                availability_pct=50.0,
            ),
            Metric(
                service_id=order.id,
                recorded_at=now,
                request_count=130,
                success_rate=70.0,
                error_4xx_count=0,
                error_5xx_count=39,
                error_rate_pct=30.0,
                avg_response_time_ms=360.0,
                p50_latency_ms=310.0,
                p95_latency_ms=520.0,
                p99_latency_ms=650.0,
                cpu_usage_pct=55.0,
                memory_usage_pct=48.0,
                db_response_time_ms=20.0,
                availability_pct=70.0,
            ),
            AnomalyRecord(
                service_id=payment.id,
                detector_type="threshold",
                metric_name="error_rate_pct",
                observed_value=50.0,
                expected_value=4.0,
                anomaly_score=0.9,
                severity="critical",
                is_anomaly=True,
                detected_at=now - timedelta(seconds=5),
            ),
            AnomalyRecord(
                service_id=order.id,
                detector_type="threshold",
                metric_name="error_rate_pct",
                observed_value=30.0,
                expected_value=5.0,
                anomaly_score=0.8,
                severity="critical",
                is_anomaly=True,
                detected_at=now - timedelta(seconds=4),
            ),
            LogEntry(
                service_id=payment.id,
                logged_at=now - timedelta(seconds=5),
                level="ERROR",
                message="Payment Service simulated internal error (payment_service_failure)",
                status_code=500,
            ),
            LogEntry(
                service_id=order.id,
                logged_at=now - timedelta(seconds=4),
                level="ERROR",
                message="Upstream propagation from Payment Service: dependency call degraded (520ms)",
                status_code=502,
            ),
        ]
    )
    inc = Incident(
        title="Correlated Service Degradation: Order Service, Payment Service",
        description="Payment failure propagation",
        status="open",
        severity="critical",
        affected_service_ids=[str(order.id), str(payment.id)],
        started_at=now - timedelta(seconds=5),
    )
    rca_db.add(inc)
    rca_db.commit()

    rca = analyze_incident_root_cause(rca_db, inc)
    assert rca["candidates"][0]["service_slug"] == "payment-service"
    assert rca["candidates"][0]["role"] == "probable_root_cause"
    assert rca["most_likely_root_cause"]["service_slug"] == "payment-service"
    assert any(d["service_slug"] == "order-service" for d in rca["downstream_affected_services"])


def test_rca_database_latency_ranks_postgresql_first(rca_db):
    now = datetime.now(timezone.utc)
    pg = _svc(rca_db, "postgresql")
    payment = _svc(rca_db, "payment-service")
    order = _svc(rca_db, "order-service")
    pg.health_status = "degraded"
    payment.health_status = "degraded"
    order.health_status = "degraded"

    rca_db.add_all(
        [
            Metric(
                service_id=pg.id,
                recorded_at=now,
                request_count=200,
                success_rate=91.0,
                error_4xx_count=0,
                error_5xx_count=18,
                error_rate_pct=9.0,
                avg_response_time_ms=720.0,
                p50_latency_ms=650.0,
                p95_latency_ms=980.0,
                p99_latency_ms=1200.0,
                cpu_usage_pct=78.0,
                memory_usage_pct=65.0,
                db_response_time_ms=710.0,
                availability_pct=91.0,
            ),
            AnomalyRecord(
                service_id=pg.id,
                detector_type="threshold",
                metric_name="p95_latency_ms",
                observed_value=980.0,
                expected_value=150.0,
                anomaly_score=0.92,
                severity="critical",
                is_anomaly=True,
                detected_at=now - timedelta(seconds=8),
            ),
            AnomalyRecord(
                service_id=payment.id,
                detector_type="threshold",
                metric_name="p95_latency_ms",
                observed_value=740.0,
                expected_value=400.0,
                anomaly_score=0.72,
                severity="high",
                is_anomaly=True,
                detected_at=now - timedelta(seconds=3),
            ),
            LogEntry(
                service_id=pg.id,
                logged_at=now - timedelta(seconds=8),
                level="ERROR",
                message="PostgreSQL query execution exceeded 600ms lock wait threshold",
                status_code=503,
            ),
            LogEntry(
                service_id=payment.id,
                logged_at=now - timedelta(seconds=3),
                level="WARN",
                message="Upstream propagation from PostgreSQL Primary: dependency call degraded",
                status_code=504,
            ),
        ]
    )
    inc = Incident(
        title="Database Latency Cascade",
        description="DB latency affecting payment and order",
        status="open",
        severity="high",
        affected_service_ids=[str(pg.id), str(payment.id), str(order.id)],
        started_at=now - timedelta(seconds=8),
    )
    rca_db.add(inc)
    rca_db.commit()

    rca = analyze_incident_root_cause(rca_db, inc)
    assert rca["candidates"][0]["service_slug"] == "postgresql"
    assert rca["candidates"][0]["role"] == "probable_root_cause"


def test_rca_high_traffic_on_user_service(rca_db):
    now = datetime.now(timezone.utc)
    user_svc = _svc(rca_db, "user-service")
    user_svc.health_status = "degraded"

    rca_db.add_all(
        [
            Metric(
                service_id=user_svc.id,
                recorded_at=now,
                request_count=450,
                success_rate=91.0,
                error_4xx_count=2,
                error_5xx_count=38,
                error_rate_pct=8.9,
                avg_response_time_ms=490.0,
                p50_latency_ms=440.0,
                p95_latency_ms=710.0,
                p99_latency_ms=890.0,
                cpu_usage_pct=92.0,
                memory_usage_pct=70.0,
                db_response_time_ms=30.0,
                availability_pct=91.0,
            ),
            AnomalyRecord(
                service_id=user_svc.id,
                detector_type="threshold",
                metric_name="cpu_usage_pct",
                observed_value=92.0,
                expected_value=85.0,
                anomaly_score=0.81,
                severity="high",
                is_anomaly=True,
                detected_at=now - timedelta(seconds=10),
            ),
            LogEntry(
                service_id=user_svc.id,
                logged_at=now - timedelta(seconds=10),
                level="ERROR",
                message="High ingress traffic spike: worker pool saturation at 92%",
                status_code=503,
            ),
        ]
    )
    inc = Incident(
        title="High Traffic Saturation",
        description="Ingress surge on User Service",
        status="open",
        severity="high",
        affected_service_ids=[str(user_svc.id)],
        started_at=now - timedelta(seconds=10),
    )
    rca_db.add(inc)
    rca_db.commit()

    rca = analyze_incident_root_cause(rca_db, inc)
    assert rca["candidates"][0]["service_slug"] == "user-service"
    assert rca["candidates"][0]["confidence_score"] >= 0.55


def test_rca_unrelated_service_anomaly(rca_db):
    now = datetime.now(timezone.utc)
    inv = _svc(rca_db, "inventory-service")
    inv.health_status = "degraded"

    rca_db.add_all(
        [
            Metric(
                service_id=inv.id,
                recorded_at=now,
                request_count=120,
                success_rate=82.0,
                error_4xx_count=1,
                error_5xx_count=20,
                error_rate_pct=17.5,
                avg_response_time_ms=410.0,
                p50_latency_ms=370.0,
                p95_latency_ms=590.0,
                p99_latency_ms=720.0,
                cpu_usage_pct=65.0,
                memory_usage_pct=50.0,
                db_response_time_ms=20.0,
                availability_pct=82.0,
            ),
            AnomalyRecord(
                service_id=inv.id,
                detector_type="threshold",
                metric_name="error_rate_pct",
                observed_value=17.5,
                expected_value=5.0,
                anomaly_score=0.79,
                severity="high",
                is_anomaly=True,
                detected_at=now - timedelta(seconds=6),
            ),
            LogEntry(
                service_id=inv.id,
                logged_at=now - timedelta(seconds=6),
                level="ERROR",
                message="Warehouse SKU lock exception rate spike",
                status_code=500,
            ),
        ]
    )
    inc = Incident(
        title="Inventory Service Anomaly",
        description="Isolated inventory failure",
        status="open",
        severity="high",
        affected_service_ids=[str(inv.id)],
        started_at=now - timedelta(seconds=6),
    )
    rca_db.add(inc)
    rca_db.commit()

    rca = analyze_incident_root_cause(rca_db, inc)
    assert rca["candidates"][0]["service_slug"] == "inventory-service"
    assert all(c["service_slug"] != "payment-service" for c in rca["candidates"])


def test_rca_without_active_simulation_still_identifies_origin(rca_db):
    now = datetime.now(timezone.utc)
    payment = _svc(rca_db, "payment-service")
    order = _svc(rca_db, "order-service")
    payment.health_status = "down"
    order.health_status = "degraded"

    # No Simulation row created! Pure telemetry + logs + dependency graph.
    rca_db.add_all(
        [
            Metric(
                service_id=payment.id,
                recorded_at=now,
                request_count=140,
                success_rate=60.0,
                error_4xx_count=0,
                error_5xx_count=56,
                error_rate_pct=40.0,
                avg_response_time_ms=480.0,
                p50_latency_ms=420.0,
                p95_latency_ms=690.0,
                p99_latency_ms=850.0,
                cpu_usage_pct=72.0,
                memory_usage_pct=49.0,
                db_response_time_ms=30.0,
                availability_pct=60.0,
            ),
            AnomalyRecord(
                service_id=payment.id,
                detector_type="threshold",
                metric_name="error_rate_pct",
                observed_value=40.0,
                expected_value=4.0,
                anomaly_score=0.88,
                severity="critical",
                is_anomaly=True,
                detected_at=now - timedelta(seconds=10),
            ),
            AnomalyRecord(
                service_id=order.id,
                detector_type="threshold",
                metric_name="error_rate_pct",
                observed_value=22.0,
                expected_value=5.0,
                anomaly_score=0.75,
                severity="high",
                is_anomaly=True,
                detected_at=now - timedelta(seconds=2),
            ),
            LogEntry(
                service_id=payment.id,
                logged_at=now - timedelta(seconds=10),
                level="ERROR",
                message="Payment gateway authorization failed: upstream 503 Service Unavailable",
                status_code=503,
            ),
            LogEntry(
                service_id=order.id,
                logged_at=now - timedelta(seconds=2),
                level="ERROR",
                message="Payment dependency failure: 502 Bad Gateway",
                status_code=502,
            ),
        ]
    )
    inc = Incident(
        title="Unplanned Payment Outage",
        description="Real outage without simulation",
        status="open",
        severity="critical",
        affected_service_ids=[str(order.id), str(payment.id)],
        started_at=now - timedelta(seconds=10),
    )
    rca_db.add(inc)
    rca_db.commit()

    rca = analyze_incident_root_cause(rca_db, inc)
    top = rca["candidates"][0]
    assert top["service_slug"] == "payment-service"
    assert top["score_breakdown"]["simulation_correlation"] == 0.0
    assert top["role"] == "probable_root_cause"
