import uuid
from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field


class ServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    service_type: str
    description: Optional[str] = None
    base_url: Optional[str] = None
    health_status: str
    is_monitored: bool
    owner_team: Optional[str] = None
    latency_threshold_ms: float
    error_rate_threshold_pct: float
    cpu_threshold_pct: float
    memory_threshold_pct: float
    created_at: datetime
    updated_at: datetime


class ServiceThresholdUpdate(BaseModel):
    latency_threshold_ms: Optional[float] = Field(default=None, gt=0, le=60000)
    error_rate_threshold_pct: Optional[float] = Field(default=None, ge=0, le=100)
    cpu_threshold_pct: Optional[float] = Field(default=None, gt=0, le=100)
    memory_threshold_pct: Optional[float] = Field(default=None, gt=0, le=100)


class ServiceDependencyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_service_id: uuid.UUID
    target_service_id: uuid.UUID
    dependency_type: str
    criticality: str


class ServiceDependencyCreate(BaseModel):
    source_service_id: uuid.UUID
    target_service_id: uuid.UUID
    dependency_type: str = Field(default="http", max_length=32)
    criticality: str = Field(default="high", max_length=32)


class MetricIngest(BaseModel):
    service_slug: str
    recorded_at: Optional[datetime] = None
    request_count: int = Field(ge=0)
    success_rate: float = Field(ge=0.0, le=100.0)
    error_4xx_count: int = Field(ge=0, default=0)
    error_5xx_count: int = Field(ge=0, default=0)
    error_rate_pct: float = Field(ge=0.0, le=100.0)
    avg_response_time_ms: float = Field(ge=0.0)
    p50_latency_ms: float = Field(ge=0.0)
    p95_latency_ms: float = Field(ge=0.0)
    p99_latency_ms: float = Field(ge=0.0)
    cpu_usage_pct: float = Field(ge=0.0, le=100.0)
    memory_usage_pct: float = Field(ge=0.0, le=100.0)
    db_response_time_ms: float = Field(ge=0.0, default=0.0)
    availability_pct: float = Field(ge=0.0, le=100.0, default=100.0)


class MetricOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    service_id: uuid.UUID
    recorded_at: datetime
    request_count: int
    success_rate: float
    error_4xx_count: int
    error_5xx_count: int
    error_rate_pct: float
    avg_response_time_ms: float
    p50_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    cpu_usage_pct: float
    memory_usage_pct: float
    db_response_time_ms: float
    availability_pct: float


class LogIngest(BaseModel):
    service_slug: str
    logged_at: Optional[datetime] = None
    level: str = Field(default="INFO", max_length=16)
    message: str
    trace_id: Optional[str] = None
    endpoint: Optional[str] = None
    status_code: Optional[int] = None
    latency_ms: Optional[float] = None
    metadata_json: Optional[dict[str, Any]] = None


class LogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    service_id: uuid.UUID
    logged_at: datetime
    level: str
    message: str
    trace_id: Optional[str] = None
    endpoint: Optional[str] = None
    status_code: Optional[int] = None
    latency_ms: Optional[float] = None
    metadata_json: Optional[dict[str, Any]] = None


class MetricsSummaryOut(BaseModel):
    total_services: int
    healthy_services: int
    degraded_services: int
    down_services: int
    total_requests: int
    avg_error_rate_pct: float
    avg_p95_latency_ms: float
    avg_cpu_usage_pct: float
    avg_memory_usage_pct: float
