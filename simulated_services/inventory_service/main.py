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

app, state, logger = create_simulated_app("inventory-service", "Inventory Service")


@asynccontextmanager
async def lifespan(_app):
    task = asyncio.create_task(push_telemetry_loop(state))
    yield
    task.cancel()


app.router.lifespan_context = lifespan


@app.post("/inventory/reserve")
async def reserve_inventory(payload: dict):
    start = time.perf_counter()
    trace_id = payload.get("trace_id") or str(uuid.uuid4())[:12]
    try:
        db_ms = await simulate_fault_behavior(state)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        state.record_request(
            endpoint="/inventory/reserve",
            status_code=200,
            latency_ms=elapsed_ms,
            db_latency_ms=db_ms,
            trace_id=trace_id,
        )
        return {"reservation_id": f"res-{trace_id}", "sku": payload.get("sku", "SKU-1001"), "reserved": True}
    except HTTPException as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        state.record_request(
            endpoint="/inventory/reserve",
            status_code=exc.status_code,
            latency_ms=elapsed_ms,
            db_latency_ms=state.fault.db_latency_ms,
            trace_id=trace_id,
            message=exc.detail,
        )
        raise


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("SERVICE_PORT", "8004")))
