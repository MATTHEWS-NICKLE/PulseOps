from contextlib import asynccontextmanager
import time

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.rate_limit import limiter, rate_limit_exceeded_handler
from app.core.security import decode_access_token
from app.database.seed import seed_demo_data
from app.database.session import Base, SessionLocal, engine
from app.services.websocket_manager import ws_manager
from app.telemetry.otel import configure_opentelemetry
from app.telemetry.prometheus_metrics import (
    PULSEOPS_HTTP_REQUEST_DURATION,
    prometheus_metrics_response,
)

settings = get_settings()
logger = setup_logging("pulseops-backend")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    if settings.APP_ENV.lower() != "production" and settings.ENABLE_DEMO_SEED:
        with SessionLocal() as db:
            seed_demo_data(db)
        logger.info("PulseOps backend started with development demo seed.")
    else:
        logger.info("PulseOps backend started (demo seeding disabled).")
    yield
    logger.info("PulseOps backend shutting down.")


app = FastAPI(
    title="PulseOps API",
    description="Intelligent Production Incident Detection & Resolution Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

configure_opentelemetry(app, "pulseops-backend")


@app.middleware("http")
async def request_metrics_middleware(request: Request, call_next):
    start = time.perf_counter()
    try:
        response = await call_next(request)
        elapsed = time.perf_counter() - start
        PULSEOPS_HTTP_REQUEST_DURATION.labels(
            method=request.method, path=request.url.path
        ).observe(elapsed)
        return response
    except Exception as exc:
        logger.exception("Unhandled API error", extra={"path": request.url.path, "error": str(exc)})
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "healthy", "service": "pulseops-backend"}


@app.get("/metrics", tags=["Monitoring"])
def metrics_endpoint():
    return prometheus_metrics_response()


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    token = websocket.query_params.get("token")
    payload = decode_access_token(token) if token else None
    if not payload or "sub" not in payload:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    await ws_manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)


app.include_router(api_router, prefix="/api/v1")
