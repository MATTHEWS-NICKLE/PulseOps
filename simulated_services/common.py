import asyncio
import logging
import os
import random
import statistics
import sys
import time
import uuid
from collections import deque
from datetime import datetime, timezone
from typing import Any, Optional

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel, Field
from pythonjsonlogger.json import JsonFormatter


class FaultConfig(BaseModel):
    scenario: Optional[str] = None
    error_rate_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    added_latency_ms: float = Field(default=0.0, ge=0.0, le=15000.0)
    db_latency_ms: float = Field(default=0.0, ge=0.0, le=15000.0)
    memory_pressure_mb: int = Field(default=0, ge=0, le=64)  # Bounded safety limit: max 64MB
    timeout_probability_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    expires_at: Optional[float] = None


class ServiceTelemetryState:
    def __init__(self, service_slug: str, service_name: str) -> None:
        self.service_slug = service_slug
        self.service_name = service_name
        self.fault = FaultConfig()
        self._memory_buffer: list[bytearray] = []
        self.latencies_ms: deque[float] = deque(maxlen=500)
        self.db_latencies_ms: deque[float] = deque(maxlen=500)
        self.request_count = 0
        self.error_4xx = 0
        self.error_5xx = 0
        self.pending_logs: deque[dict[str, Any]] = deque(maxlen=200)

        self.prom_requests = Counter(
            "sim_http_requests_total",
            "Simulated service HTTP requests",
            ["service", "status_code"],
        )
        self.prom_latency = Histogram(
            "sim_http_request_duration_ms",
            "Simulated service HTTP latency in ms",
            ["service"],
        )
        self.prom_memory = Gauge(
            "sim_memory_pressure_mb",
            "Bounded memory pressure buffer in MB",
            ["service"],
        )

    def apply_fault_config(self, cfg: FaultConfig, duration_seconds: int = 120) -> None:
        self.fault = cfg
        self.fault.expires_at = time.time() + min(max(duration_seconds, 5), 600)
        # Bounded safe memory allocation
        self._memory_buffer.clear()
        if cfg.memory_pressure_mb > 0:
            mb = min(cfg.memory_pressure_mb, 64)
            self._memory_buffer.append(bytearray(mb * 1024 * 1024))
        self.prom_memory.labels(service=self.service_slug).set(len(self._memory_buffer[0]) / (1024 * 1024) if self._memory_buffer else 0)

    def clear_faults(self) -> None:
        self.fault = FaultConfig()
        self._memory_buffer.clear()
        self.prom_memory.labels(service=self.service_slug).set(0)

    def check_expiry(self) -> None:
        if self.fault.expires_at and time.time() > self.fault.expires_at:
            self.clear_faults()

    def record_request(
        self,
        *,
        endpoint: str,
        status_code: int,
        latency_ms: float,
        db_latency_ms: float = 0.0,
        trace_id: Optional[str] = None,
        message: Optional[str] = None,
    ) -> None:
        self.request_count += 1
        self.latencies_ms.append(latency_ms)
        if db_latency_ms > 0:
            self.db_latencies_ms.append(db_latency_ms)
        if 400 <= status_code < 500:
            self.error_4xx += 1
        elif status_code >= 500:
            self.error_5xx += 1

        self.prom_requests.labels(service=self.service_slug, status_code=str(status_code)).inc()
        self.prom_latency.labels(service=self.service_slug).observe(latency_ms)

        level = "ERROR" if status_code >= 500 else ("WARN" if status_code >= 400 or latency_ms > 450 else "INFO")
        if level in ("ERROR", "WARN") or random.random() < 0.15:
            self.pending_logs.append(
                {
                    "service_slug": self.service_slug,
                    "logged_at": datetime.now(timezone.utc).isoformat(),
                    "level": level,
                    "message": message or f"{endpoint} completed with status {status_code} in {latency_ms:.1f}ms",
                    "trace_id": trace_id or str(uuid.uuid4())[:12],
                    "endpoint": endpoint,
                    "status_code": status_code,
                    "latency_ms": round(latency_ms, 2),
                }
            )

    def snapshot_and_reset(self) -> dict[str, Any]:
        self.check_expiry()
        lats = sorted(self.latencies_ms) or [18.0]
        db_lats = list(self.db_latencies_ms) or [12.0]
        n = len(lats)
        total = max(self.request_count, 1)
        errors = self.error_4xx + self.error_5xx
        err_rate = round((errors / total) * 100.0, 2) if self.request_count > 0 else 0.0
        success_rate = round(100.0 - err_rate, 2)
        p50 = lats[int(0.50 * (n - 1))]
        p95 = lats[int(0.95 * (n - 1))]
        p99 = lats[int(0.99 * (n - 1))]

        base_cpu = 22.0 + min(45.0, self.request_count * 0.25) + (self.fault.added_latency_ms / 150.0)
        base_mem = 38.0 + (self.fault.memory_pressure_mb * 0.8)

        payload = {
            "service_slug": self.service_slug,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "request_count": self.request_count,
            "success_rate": success_rate,
            "error_4xx_count": self.error_4xx,
            "error_5xx_count": self.error_5xx,
            "error_rate_pct": err_rate,
            "avg_response_time_ms": round(statistics.mean(lats), 2),
            "p50_latency_ms": round(p50, 2),
            "p95_latency_ms": round(p95, 2),
            "p99_latency_ms": round(p99, 2),
            "cpu_usage_pct": round(min(99.0, base_cpu + random.uniform(-2.0, 3.0)), 2),
            "memory_usage_pct": round(min(98.0, base_mem + random.uniform(-1.5, 2.0)), 2),
            "db_response_time_ms": round(statistics.mean(db_lats), 2),
            "availability_pct": round(max(0.0, 100.0 - (self.error_5xx / total) * 100.0), 2) if self.request_count > 0 else 100.0,
        }
        logs = list(self.pending_logs)
        self.pending_logs.clear()
        self.request_count = 0
        self.error_4xx = 0
        self.error_5xx = 0
        self.latencies_ms.clear()
        self.db_latencies_ms.clear()
        return {"metric": payload, "logs": logs}


def setup_sim_logger(service_slug: str) -> logging.Logger:
    logger = logging.getLogger(service_slug)
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        logger.addHandler(handler)
    return logger


def create_simulated_app(service_slug: str, service_name: str) -> tuple[FastAPI, ServiceTelemetryState, logging.Logger]:
    app = FastAPI(title=f"PulseOps Simulated {service_name}", version="1.0.0")
    state = ServiceTelemetryState(service_slug=service_slug, service_name=service_name)
    logger = setup_sim_logger(service_slug)

    resource = Resource.create({"service.name": service_slug})
    provider = TracerProvider(resource=resource)
    trace.set_tracer_provider(provider)
    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider)

    @app.middleware("http")
    async def timing_middleware(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        response.headers["X-Service-Name"] = service_slug
        response.headers["X-Response-Time-Ms"] = f"{elapsed_ms:.2f}"
        return response

    @app.get("/health")
    async def health():
        state.check_expiry()
        return {
            "status": "degraded" if state.fault.scenario else "healthy",
            "service": service_slug,
            "active_fault": state.fault.model_dump(),
        }

    @app.get("/metrics")
    async def metrics():
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.post("/fault/inject")
    async def inject_fault(cfg: FaultConfig, duration_seconds: int = 120):
        state.apply_fault_config(cfg, duration_seconds=duration_seconds)
        logger.warning("Fault injected", extra={"scenario": cfg.scenario, "fault": cfg.model_dump()})
        return {"status": "injected", "service": service_slug, "fault": state.fault.model_dump()}

    @app.post("/fault/clear")
    async def clear_fault():
        state.clear_faults()
        logger.info("Fault cleared", extra={"service": service_slug})
        return {"status": "cleared", "service": service_slug}

    @app.get("/fault/status")
    async def fault_status():
        state.check_expiry()
        return {"service": service_slug, "fault": state.fault.model_dump()}

    @app.get("/telemetry/snapshot")
    async def telemetry_snapshot():
        return state.snapshot_and_reset()

    return app, state, logger


async def simulate_fault_behavior(state: ServiceTelemetryState) -> float:
    """Apply configured artificial latency, timeout, or error rate. Returns simulated DB latency."""
    state.check_expiry()
    base_delay_ms = random.uniform(10.0, 35.0)
    added_ms = state.fault.added_latency_ms
    db_ms = random.uniform(8.0, 22.0) + state.fault.db_latency_ms

    if state.fault.timeout_probability_pct > 0 and random.uniform(0, 100) < state.fault.timeout_probability_pct:
        await asyncio.sleep(min(2.5, (added_ms + 1800.0) / 1000.0))
        raise HTTPException(status_code=504, detail=f"{state.service_name} upstream request timeout")

    total_sleep_s = (base_delay_ms + added_ms + state.fault.db_latency_ms) / 1000.0
    await asyncio.sleep(min(total_sleep_s, 5.0))

    if state.fault.error_rate_pct > 0 and random.uniform(0, 100) < state.fault.error_rate_pct:
        raise HTTPException(status_code=500, detail=f"{state.service_name} simulated internal error ({state.fault.scenario})")

    return db_ms


async def push_telemetry_loop(state: ServiceTelemetryState) -> None:
    backend_url = os.getenv("PULSEOPS_BACKEND_URL", "http://localhost:8000")
    interval = int(os.getenv("TELEMETRY_PUSH_INTERVAL_SECONDS", "10"))
    telemetry_key = os.getenv("TELEMETRY_API_KEY", "")
    headers = {"X-Telemetry-Key": telemetry_key} if telemetry_key else {}
    async with httpx.AsyncClient(timeout=5.0) as client:
        while True:
            await asyncio.sleep(interval)
            snap = state.snapshot_and_reset()
            try:
                await client.post(
                    f"{backend_url}/api/v1/telemetry/metrics",
                    json=snap["metric"],
                    headers=headers,
                )
                for log_item in snap["logs"]:
                    await client.post(
                        f"{backend_url}/api/v1/telemetry/logs",
                        json=log_item,
                        headers=headers,
                    )
            except Exception:
                pass
