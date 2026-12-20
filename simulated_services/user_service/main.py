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

ORDER_SERVICE_URL = os.getenv("ORDER_SERVICE_URL", "http://localhost:8002")

app, state, logger = create_simulated_app("user-service", "User Service")


async def synthetic_traffic_loop() -> None:
    async with httpx.AsyncClient(timeout=6.0) as client:
        while True:
            await asyncio.sleep(2.5)
            try:
                await client.post(
                    f"http://127.0.0.1:{os.getenv('SERVICE_PORT', '8001')}/users/checkout",
                    json={"user_id": "usr-demo-01", "sku": "SKU-1001", "amount": 149.99},
                )
            except Exception:
                pass


@asynccontextmanager
async def lifespan(_app):
    tasks = [asyncio.create_task(push_telemetry_loop(state))]
    if os.getenv("ENABLE_TRAFFIC_GENERATOR", "true").lower() == "true":
        tasks.append(asyncio.create_task(synthetic_traffic_loop()))
    yield
    for t in tasks:
        t.cancel()


app.router.lifespan_context = lifespan


@app.post("/users/checkout")
async def checkout(payload: dict):
    start = time.perf_counter()
    trace_id = str(uuid.uuid4())[:12]
    try:
        await simulate_fault_behavior(state)
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(
                f"{ORDER_SERVICE_URL}/orders",
                json={
                    "user_id": payload.get("user_id", "usr-demo-01"),
                    "sku": payload.get("sku", "SKU-1001"),
                    "amount": payload.get("amount", 99.0),
                    "trace_id": trace_id,
                },
            )
            if resp.status_code >= 500:
                raise HTTPException(status_code=502, detail=f"Order Service failed: {resp.text}")
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        state.record_request(endpoint="/users/checkout", status_code=200, latency_ms=elapsed_ms, trace_id=trace_id)
        return {"status": "checkout_completed", "trace_id": trace_id, "order": resp.json()}
    except HTTPException as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        state.record_request(
            endpoint="/users/checkout",
            status_code=exc.status_code,
            latency_ms=elapsed_ms,
            trace_id=trace_id,
            message=exc.detail,
        )
        raise
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        state.record_request(
            endpoint="/users/checkout",
            status_code=500,
            latency_ms=elapsed_ms,
            trace_id=trace_id,
            message=str(exc),
        )
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/users/{user_id}")
async def get_user(user_id: str):
    start = time.perf_counter()
    await simulate_fault_behavior(state)
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    state.record_request(endpoint="/users/{user_id}", status_code=200, latency_ms=elapsed_ms)
    return {"user_id": user_id, "tier": "enterprise", "status": "active"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("SERVICE_PORT", "8001")))
