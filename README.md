# PulseOps — Intelligent Production Incident Detection & Resolution Platform

PulseOps is a production-inspired full-stack observability, anomaly detection, incident correlation, and root cause investigation platform. It monitors distributed microservices, ingests real telemetry, detects abnormal behavior using threshold, statistical, and Isolation Forest ML detectors, correlates cascading alerts into unified incidents, ranks probable root causes with explainable evidence, and provides an interactive React UI with live WebSocket updates and an evidence-grounded AI Investigation Assistant.

---

## Real-World Problem & Solution

In distributed microservice architectures, a single failure (such as database lock contention or a payment gateway outage) triggers cascading errors and latency spikes across upstream services. Engineering teams are flooded with alerts without knowing **what failed first**, **which services are impacted**, or **what to investigate first**.

PulseOps solves this by:
1. Collecting real-time metrics & structured logs from four simulated FastAPI services (`user-service`, `order-service`, `payment-service`, `inventory-service`).
2. Running multi-layered anomaly detection (Configurable Thresholds, Rolling Statistical Z-score, and Scikit-learn Isolation Forest).
3. Grouping related alerts across the service dependency graph within a configurable correlation window.
4. Scoring root cause candidates deterministically using temporal precedence, dependency centrality, error/latency severity, and log corroboration.
5. Managing the full incident lifecycle (`open` → `investigating` → `identified` → `monitoring` → `resolved` → `closed`) with RBAC, audit logs, SLA metrics (TTA/TTR), CSV reporting, and an AI Investigation Assistant.

---

## Technology Stack

- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS v4, Recharts, React Flow (`@xyflow/react`), React Router, TanStack Query, React Hook Form, Zod, Lucide Icons
- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, WebSockets, JWT (`python-jose`), `bcrypt`, `slowapi`
- **Database & Queue:** PostgreSQL 16, Redis 7, Celery
- **Monitoring:** OpenTelemetry, Prometheus, Grafana, Structured JSON Logging
- **Machine Learning:** NumPy, Pandas, Scikit-learn (`IsolationForest`)
- **DevOps & Testing:** Docker, Docker Compose, GitHub Actions, Pytest, Vitest, React Testing Library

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

## Quick Start (Docker Compose)

1. Copy the environment template:
   ```bash
   cp .env.example .env
   ```
2. Start the entire stack:
   ```bash
   docker compose up --build
   ```
3. Run database migrations (optional, tables also auto-initialize on startup):
   ```bash
   docker compose exec backend alembic upgrade head
   ```
4. Access the services:
   - **Frontend UI:** http://localhost:3000
   - **Backend Swagger/OpenAPI:** http://localhost:8000/docs
   - **Prometheus:** http://localhost:9090
   - **Grafana:** http://localhost:3001 (user: `admin`, password: `pulseops_grafana`)

---

## Local Development (Without Docker)

### Backend
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate  # Windows (or source .venv/bin/activate on Linux/macOS)
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

---

## Demo Login Credentials

The backend automatically seeds demo accounts and baseline telemetry on first startup:

| Role | Email | Password | Permissions |
| :--- | :--- | :--- | :--- |
| **Admin** | `admin@pulseops.io` | `PulseOpsAdmin!2026` | Full access, role management, retention cleanup |
| **Engineer** | `engineer@pulseops.io` | `PulseOpsEng!2026` | Incidents, simulations, detection runs, thresholds |
| **Viewer** | `viewer@pulseops.io` | `PulseOpsView!2026` | Read-only observability & reports |

---

## Failure Simulation Walkthrough

1. Log in as `engineer@pulseops.io`.
2. Navigate to **Simulation Lab** (`/simulations`).
3. Select **Payment Service Failure**, set intensity to `8/10`, and click **Start Simulation**.
4. Observe `Payment Service` and `Order Service` transition to degraded/down in **Overview** and **Dependency Map**.
5. Open **Incident Center** to view the automatically correlated incident, inspect **Root Cause Analysis** for ranked candidates and supporting logs, assign the incident, add a note, and resolve it.
6. Stop the simulation and export the incident report from **Reports**.

---

## Running Tests

### Backend (Pytest)
```bash
cd backend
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

## Documentation

- [Architecture Guide](docs/ARCHITECTURE.md)
- [Database Schema](docs/DATABASE_SCHEMA.md)
- [API Documentation](docs/API_DOCUMENTATION.md)
- [Detection & RCA Engine](docs/DETECTION_ENGINE.md)
- [Demo Guide](docs/DEMO_GUIDE.md)

---

## Limitations & Future Improvements

- **Simulated Workloads:** The four microservices use synthetic traffic and bounded fault injection rather than real payment/inventory persistence.
- **Future Improvements:** Add distributed trace span storage (Jaeger/Tempo), Slack/PagerDuty webhook dispatchers, and multi-tenant workspaces.

#Running Commands
  Recommended Daily Workflow
Start: docker compose up -d (or npm start for local dev)
Stop: docker compose down (or Ctrl + C for npm start)