import asyncio
import os
import time
import uuid
from contextlib import asynccontextmanager

import uvicorn
from fastapi import HTTPException

from simulated_services.common import (
    create_simulated_app,
    push_telemetry_loop,
    simulate_fault_behavior,
)

app, state, logger = create_simulated_app("payment-service", "Payment Service")


@asynccontextmanager
async def lifespan(_app):
    task = asyncio.create_task(push_telemetry_loop(state))
    yield
    task.cancel()


app.router.lifespan_context = lifespan


@app.post("/payments/charge")
async def charge_payment(payload: dict):
    start = time.perf_counter()
    trace_id = payload.get("trace_id") or str(uuid.uuid4())[:12]
    try:
        db_ms = await simulate_fault_behavior(state)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        state.record_request(
            endpoint="/payments/charge",
            status_code=200,
            latency_ms=elapsed_ms,
            db_latency_ms=db_ms,
            trace_id=trace_id,
        )
        return {"payment_id": f"pay-{trace_id}", "status": "captured", "amount": payload.get("amount", 99.0)}
    except HTTPException as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        state.record_request(
            endpoint="/payments/charge",
            status_code=exc.status_code,
            latency_ms=elapsed_ms,
            db_latency_ms=state.fault.db_latency_ms,
            trace_id=trace_id,
            message=exc.detail,
        )
        raise


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("SERVICE_PORT", "8003")))
