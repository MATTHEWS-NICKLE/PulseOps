import asyncio
import os
import time
import uuid
from contextlib import asynccontextmanager

import httpx
import uvicorn
from fastapi import HTTPException

from simulated_services.common import (
    create_simulated_app,
    push_telemetry_loop,
    simulate_fault_behavior,
)

PAYMENT_SERVICE_URL = os.getenv("PAYMENT_SERVICE_URL", "http://localhost:8003")
INVENTORY_SERVICE_URL = os.getenv("INVENTORY_SERVICE_URL", "http://localhost:8004")

app, state, logger = create_simulated_app("order-service", "Order Service")


@asynccontextmanager
async def lifespan(_app):
    task = asyncio.create_task(push_telemetry_loop(state))
    yield
    task.cancel()


app.router.lifespan_context = lifespan


@app.post("/orders")
async def create_order(payload: dict):
    start = time.perf_counter()
    trace_id = payload.get("trace_id") or str(uuid.uuid4())[:12]
    try:
        await simulate_fault_behavior(state)
        async with httpx.AsyncClient(timeout=4.5) as client:
            inv_resp, pay_resp = await asyncio.gather(
                client.post(
                    f"{INVENTORY_SERVICE_URL}/inventory/reserve",
                    json={"sku": payload.get("sku", "SKU-1001"), "qty": 1, "trace_id": trace_id},
                ),
                client.post(
                    f"{PAYMENT_SERVICE_URL}/payments/charge",
                    json={"amount": payload.get("amount", 99.0), "trace_id": trace_id},
                ),
            )
        if pay_resp.status_code >= 500:
            raise HTTPException(status_code=502, detail=f"Payment dependency failure: {pay_resp.text}")
        if inv_resp.status_code >= 500:
            raise HTTPException(status_code=502, detail=f"Inventory dependency failure: {inv_resp.text}")

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        state.record_request(endpoint="/orders", status_code=201, latency_ms=elapsed_ms, trace_id=trace_id)
        return {"order_id": f"ord-{trace_id}", "status": "confirmed"}
    except HTTPException as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        state.record_request(
            endpoint="/orders",
            status_code=exc.status_code,
            latency_ms=elapsed_ms,
            trace_id=trace_id,
            message=exc.detail,
        )
        raise
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        state.record_request(
            endpoint="/orders",
            status_code=504,
            latency_ms=elapsed_ms,
            trace_id=trace_id,
            message=f"Downstream call timeout/error: {exc}",
        )
        raise HTTPException(status_code=504, detail=str(exc))


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("SERVICE_PORT", "8002")))
