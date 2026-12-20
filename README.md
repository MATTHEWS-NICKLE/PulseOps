# PulseOps — Intelligent Production Incident Detection & Resolution Platform

PulseOps is a production-inspired full-stack observability, anomaly detection, incident correlation, and root cause investigation platform. It monitors distributed microservices, ingests real telemetry, detects abnormal behavior using threshold, statistical, and Isolation Forest ML detectors, correlates cascading alerts into unified incidents, ranks probable root causes with explainable evidence, and provides an interactive React UI with live WebSocket updates and an evidence-grounded AI Investigation Assistant.

---

## Real-World Problem & Solution

In distributed microservice architectures, a single failure (such as database lock contention or a payment gateway outage) triggers cascading errors and latency spikes across upstream services. Engineering teams are flooded with alerts without knowing **what failed first**, **which services are impacted**, or **what to investigate first**.

PulseOps solves this by:
1. Collecting real-time metrics and structured logs from four simulated FastAPI services (`user-service`, `order-service`, `payment-service`, `inventory-service`).
2. Running multi-layered anomaly detection (Configurable Thresholds, Rolling Statistical Z-score, and Scikit-learn Isolation Forest).
3. Grouping related alerts across the directed service dependency graph within a configurable correlation window.
4. Scoring root cause candidates deterministically using dependency direction, temporal precedence, explicit failure log correlation, telemetry severity, and simulation metadata.
5. Managing the full incident lifecycle (`open` → `investigating` → `identified` → `monitoring` → `resolved` → `closed`) with RBAC, audit logs, SLA metrics (TTA/TTR), CSV reporting, and an AI Investigation Assistant.

---

## Technology Stack

- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS v4, Recharts, React Flow (`@xyflow/react`), React Router, TanStack Query, React Hook Form, Zod, Lucide Icons
- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, WebSockets, JWT (`python-jose`), `bcrypt`, `slowapi`
- **Database & Queue:** PostgreSQL 16, Redis 7, Celery
- **Monitoring:** OpenTelemetry, Prometheus, Grafana, Structured JSON Logging
- **Machine Learning:** NumPy, Pandas, Scikit-learn (`IsolationForest`)
- **DevOps & Testing:** Docker, Docker Compose, GitHub Actions, Pytest, Vitest, React Testing Library, Playwright

---

## Architecture Overview

```mermaid
flowchart LR
    U[User / Synthetic Traffic] --> US[User Service :8001]
    US --> OS[Order Service :8002]
    OS --> PS[Payment Service :8003]
    OS --> IS[Inventory Service :8004]
    PS --> PG[(PostgreSQL)]
    IS --> PG

    US & OS & PS & IS -->|Telemetry & Logs| API[FastAPI Backend :8000]
    API --> PG
    API --> REDIS[(Redis / Celery)]
    API -->|WebSockets & REST| FE[React Frontend :3000 / :5173]
    API & US & OS & PS & IS -->|/metrics| PROM[Prometheus :9090]
    PROM --> GRAF[Grafana :3001]
```

---

## Project Structure

```text
PulseOps/
├── backend/                # FastAPI modular monolith, SQLAlchemy models, Alembic, ML/RCA engines, Pytest
├── frontend/               # React + TypeScript + Vite SPA, Vitest, Playwright E2E
├── simulated_services/     # 4 independently runnable FastAPI microservices
├── monitoring/             # Prometheus scrape config & provisioned Grafana dashboards
├── scripts/                # Local dev runner (npm start)
├── docs/                   # Architecture, Schema, API, Detection Engine, and Demo guides
├── .github/workflows/      # GitHub Actions CI
├── docker-compose.yml      # Multi-container orchestration
└── .env.example            # Safe environment variable template
```

---

## Quick Start (Docker Compose)

1. Copy the environment template to `.env` and replace all placeholder values (`POSTGRES_PASSWORD`, `SECRET_KEY`, `TELEMETRY_API_KEY`, and `GRAFANA_ADMIN_PASSWORD`) with local values before starting Docker Compose:
   ```bash
   cp .env.example .env
   ```
   *(Docker Compose requires `POSTGRES_PASSWORD`, `TELEMETRY_API_KEY`, and `GRAFANA_ADMIN_PASSWORD` to be set in `.env`. To enable the 1-click demo login buttons in local development, set `VITE_ENABLE_DEMO_LOGIN=true` in `.env`.)*
2. Start the entire stack:
   ```bash
   docker compose up -d --build
   ```
3. Run database migrations (optional; tables also auto-initialize on startup):
   ```bash
   docker compose exec backend alembic upgrade head
   ```
4. Access the services:
   - **Frontend UI:** http://localhost:3000
   - **Backend Swagger/OpenAPI:** http://localhost:8000/docs
   - **Prometheus (localhost-bound):** http://localhost:9090
   - **Grafana (localhost-bound):** http://localhost:3001 (use your configured `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD`)

---

## Local Development (Without Docker)

```bash
npm start
```
*(Starts FastAPI on `:8000` and Vite on `:5173`. Automatically connects to Docker PostgreSQL on `127.0.0.1:5433` if running, or falls back to local SQLite.)*

---

## Local Development Demo Accounts (Dev-Only)

When `APP_ENV=development` and `ENABLE_DEMO_SEED=true`, PulseOps seeds three **local-development-only** demo accounts (`admin@pulseops.io`, `engineer@pulseops.io`, `viewer@pulseops.io`) with passwords configurable via `DEMO_ADMIN_PASSWORD`, `DEMO_ENGINEER_PASSWORD`, and `DEMO_VIEWER_PASSWORD`. Demo seeding is automatically disabled when `APP_ENV=production`.

---

## Security Notes

- Never commit `.env` or real credentials to version control.
- Production deployments (`APP_ENV=production`) enforce a strong `SECRET_KEY` (>= 32 chars, no placeholder markers), non-default `DATABASE_URL`, `DEBUG=false`, and disable demo account seeding.
- `/api/v1/auth/login` (`20/minute`) and `/api/v1/auth/register` (`10/minute`) are protected with `slowapi` rate limiting returning HTTP `429`.
- Telemetry ingestion endpoints (`/api/v1/telemetry/metrics` and `/api/v1/telemetry/logs`) require the `X-Telemetry-Key` header matching `TELEMETRY_API_KEY` (constant-time comparison, never exposed to the frontend).
- WebSocket connections (`/ws?ticket=...`) authenticate via short-lived (45s), single-use, Redis-backed tickets issued by `POST /api/v1/auth/ws-ticket` and atomically consumed via a Redis Lua script.
- PostgreSQL, Redis, Prometheus, and Grafana ports are bound to `127.0.0.1` in `docker-compose.yml`.

---

## Running Tests

### Backend (Ruff + Pytest)
```bash
cd backend
ruff check app tests
pytest -v
```

### Frontend (Vitest + Build + Playwright E2E)
```bash
cd frontend
npm test
npm run build

# Playwright E2E (requires app running on :3000 or :5173)
npx playwright install chromium
$env:PLAYWRIGHT_BASE_URL="http://localhost:3000"; npx playwright test
```

---

## Screenshots

*(Add screenshots of the Overview Dashboard, Service Dependency Map, Root Cause Investigation, Simulation Lab, and Grafana Dashboards here before publishing portfolio links.)*

---

## Documentation

- [Architecture Guide](docs/ARCHITECTURE.md)
- [Database Schema](docs/DATABASE_SCHEMA.md)
- [API Documentation](docs/API_DOCUMENTATION.md)
- [Detection & RCA Engine](docs/DETECTION_ENGINE.md)
- [Demo Guide](docs/DEMO_GUIDE.md)

---

## Known Limitations & Future Improvements

- **Simulated Workloads:** The four microservices use synthetic traffic and bounded fault injection (max 64 MB buffer) rather than real payment/inventory persistence.
- **Future Improvements:** Distributed trace span storage (Jaeger/Tempo), Slack/PagerDuty webhook dispatchers, and multi-tenant workspaces.
