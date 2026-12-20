import uuid
from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field

SimulationScenario = Literal[
    "payment_service_failure",
    "database_latency",
    "high_traffic",
    "network_timeout",
    "memory_pressure",
    "error_rate_spike",
]


class SimulationStartRequest(BaseModel):
    scenario: SimulationScenario
    target_service_slug: Optional[str] = None
    intensity: int = Field(default=6, ge=1, le=10)
    duration_seconds: int = Field(default=120, ge=15, le=600)


class SimulationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    scenario: str
    target_service_id: Optional[uuid.UUID] = None
    status: str
    intensity: int
    duration_seconds: int
    started_at: datetime
    ended_at: Optional[datetime] = None
    started_by_id: Optional[uuid.UUID] = None
    parameters: Optional[dict[str, Any]] = None


class AssistantQueryRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    incident_id: Optional[uuid.UUID] = None


class AssistantReference(BaseModel):
    type: str
    id: str
    label: str


class AssistantQueryResponse(BaseModel):
    answer: str
    mode: str  # "deterministic_fallback" | "llm"
    observed_facts: list[str]
    suggested_steps: list[str]
    references: list[AssistantReference]
