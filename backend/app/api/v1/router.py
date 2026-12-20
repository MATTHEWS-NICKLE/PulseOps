from fastapi import APIRouter

from app.api.v1 import (
    assistant,
    auth,
    detection,
    incidents,
    reports,
    services,
    simulations,
    teams,
    telemetry,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(services.router)
api_router.include_router(telemetry.router)
api_router.include_router(incidents.router)
api_router.include_router(detection.router)
api_router.include_router(simulations.router)
api_router.include_router(reports.router)
api_router.include_router(assistant.router)
api_router.include_router(teams.router)
