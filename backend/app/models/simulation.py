import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.mixins import UUIDTimestampMixin, utcnow


class Simulation(UUIDTimestampMixin, Base):
    __tablename__ = "simulations"

    scenario: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    target_service_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("services.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running", index=True)
    intensity: Mapped[int] = mapped_column(Integer, nullable=False, default=5)  # 1-10
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    started_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    parameters: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    events: Mapped[list["SimulationEvent"]] = relationship(
        back_populates="simulation", cascade="all, delete-orphan"
    )


class SimulationEvent(UUIDTimestampMixin, Base):
    __tablename__ = "simulation_events"

    simulation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("simulations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    service_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("services.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    metric_impact: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    simulation: Mapped["Simulation"] = relationship(back_populates="events")
