# PulseOps Architecture

PulseOps uses a **modular monolith** architecture for the core observability platform while keeping the four simulated business microservices independently runnable.

## Component Responsibilities

- **React Frontend (`frontend/`):** Dark-first SPA built with React, TypeScript, TanStack Query, Recharts, and React Flow. Connects via REST (`/api/v1`) and ticket-authenticated WebSockets (`/ws?ticket=...`).
- **FastAPI Backend (`backend/app/`):**
  - `api/v1/`: Resource-oriented REST routers with Pydantic validation, RBAC dependencies, and `X-Telemetry-Key` ingestion verification.
  - `detection/`: Threshold, rolling Z-score statistical, and Scikit-learn Isolation Forest detectors.
  - `correlation/`: Dependency-graph-aware alert grouping within a configurable time window.
  - `root_cause/`: Deterministic, evidence-based candidate scoring engine.
  - `services/`: Business logic for telemetry ingestion, simulation orchestration, audit logging, WebSocket broadcasting, and AI assistant retrieval.
  - `tasks/`: Celery worker and beat scheduler for periodic detection and telemetry retention cleanup.
- **Simulated Services (`simulated_services/`):** Four FastAPI microservices (`user-service`, `order-service`, `payment-service`, `inventory-service`) instrumented with OpenTelemetry, Prometheus `/metrics`, structured JSON logging, and fault-injection endpoints.
