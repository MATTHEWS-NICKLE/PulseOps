import uuid
from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field

IncidentStatus = Literal[
    "open",
    "investigating",
    "identified",
    "monitoring",
    "resolved",
    "closed",
]
IncidentSeverity = Literal["critical", "high", "medium", "low"]


class IncidentCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=3)
    severity: IncidentSeverity = "medium"
    source_service_id: Optional[uuid.UUID] = None
    affected_service_ids: list[str] = Field(default_factory=list)


class IncidentUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=255)
    description: Optional[str] = None
    status: Optional[IncidentStatus] = None
    severity: Optional[IncidentSeverity] = None
    resolution_notes: Optional[str] = None


class IncidentAssign(BaseModel):
    assignee_id: uuid.UUID
    notes: Optional[str] = None


class IncidentCommentCreate(BaseModel):
    body: str = Field(min_length=1)
    is_internal: bool = False


class IncidentCommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    incident_id: uuid.UUID
    author_id: Optional[uuid.UUID] = None
    author_name: Optional[str] = None
    body: str
    is_internal: bool
    created_at: datetime


class IncidentEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    incident_id: uuid.UUID
    actor_id: Optional[uuid.UUID] = None
    event_type: str
    summary: str
    metadata_json: Optional[dict[str, Any]] = None
    created_at: datetime


class IncidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str
    status: str
    severity: str
    source_service_id: Optional[uuid.UUID] = None
    affected_service_ids: list[Any]
    probable_root_cause: Optional[str] = None
    root_cause_confidence: Optional[float] = None
    root_cause_analysis_json: Optional[dict[str, Any]] = None
    started_at: datetime
    acknowledged_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None
    closed_at: Optional[datetime] = None
    resolution_notes: Optional[str] = None
    time_to_acknowledge_seconds: Optional[int] = None
    time_to_resolve_seconds: Optional[int] = None
    assigned_to_id: Optional[uuid.UUID] = None
    created_by_id: Optional[uuid.UUID] = None
    created_at: datetime
    updated_at: datetime


class IncidentDetailOut(IncidentOut):
    events: list[IncidentEventOut] = Field(default_factory=list)
    comments: list[IncidentCommentOut] = Field(default_factory=list)
    source_service_name: Optional[str] = None
    assignee_name: Optional[str] = None


class AnomalyRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    service_id: uuid.UUID
    detector_type: str
    metric_name: str
    observed_value: float
    expected_value: Optional[float] = None
    anomaly_score: float
    severity: str
    is_anomaly: bool
    evidence: Optional[dict[str, Any]] = None
    detected_at: datetime
