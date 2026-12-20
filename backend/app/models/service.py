import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.mixins import UUIDTimestampMixin, utcnow


class Service(UUIDTimestampMixin, Base):
    __tablename__ = "services"

    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    service_type: Mapped[str] = mapped_column(String(64), nullable=False, default="microservice")
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    base_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    health_status: Mapped[str] = mapped_column(String(32), nullable=False, default="healthy", index=True)
    is_monitored: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    owner_team: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    # Configurable per-service detection thresholds
    latency_threshold_ms: Mapped[float] = mapped_column(Float, nullable=False, default=400.0)
    error_rate_threshold_pct: Mapped[float] = mapped_column(Float, nullable=False, default=5.0)
    cpu_threshold_pct: Mapped[float] = mapped_column(Float, nullable=False, default=85.0)
    memory_threshold_pct: Mapped[float] = mapped_column(Float, nullable=False, default=85.0)

    metrics: Mapped[list["Metric"]] = relationship(
        back_populates="service", cascade="all, delete-orphan"
    )
    logs: Mapped[list["LogEntry"]] = relationship(
        back_populates="service", cascade="all, delete-orphan"
    )


class ServiceDependency(UUIDTimestampMixin, Base):
    __tablename__ = "service_dependencies"
    __table_args__ = (
        UniqueConstraint("source_service_id", "target_service_id", name="uq_service_dependency"),
    )

    source_service_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_service_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dependency_type: Mapped[str] = mapped_column(String(32), nullable=False, default="http")
    criticality: Mapped[str] = mapped_column(String(32), nullable=False, default="high")


class Metric(UUIDTimestampMixin, Base):
    __tablename__ = "metrics"
    __table_args__ = (
        Index("ix_metrics_service_recorded", "service_id", "recorded_at"),
    )

    service_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
    request_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    success_rate: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    error_4xx_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_5xx_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_rate_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    avg_response_time_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    p50_latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    p95_latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    p99_latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    cpu_usage_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    memory_usage_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    db_response_time_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    availability_pct: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)

    service: Mapped["Service"] = relationship(back_populates="metrics")


class LogEntry(UUIDTimestampMixin, Base):
    __tablename__ = "logs"
    __table_args__ = (
        Index("ix_logs_service_logged", "service_id", "logged_at"),
        Index("ix_logs_level_logged", "level", "logged_at"),
    )

    service_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True
    )
    logged_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
    level: Mapped[str] = mapped_column(String(16), nullable=False, default="INFO", index=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    trace_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    endpoint: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    status_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    service: Mapped["Service"] = relationship(back_populates="logs")
